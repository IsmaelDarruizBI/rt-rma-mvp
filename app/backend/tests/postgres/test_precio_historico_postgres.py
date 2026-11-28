"""VAL-31: el precio de cada trabajo es una copia historica (PostgreSQL).

La regla ya estaba implementada (DEC-AJ-12, D-12.4): el precio se copia en
la version del Detalle al definir el trabajo y nada lo vuelve a leer del
catalogo. Estas pruebas de regresion cubren lo que faltaba demostrar con el
precio POR MODELO (Tipo + Variante + Modelo):

- un trabajo creado con el precio A conserva A cuando el catalogo pasa a B,
  por la edicion de precios o por la importacion de una planilla;
- un trabajo nuevo toma B;
- el comprobante ya emitido, los pagos y el saldo no cambian;
- la version del trabajo no se reescribe ni se duplica.
"""

import json
from dataclasses import replace
from decimal import Decimal

import pytest

pytest.importorskip("psycopg_pool")

from app.storage.postgres.configuracion import (  # noqa: E402
    PostgresConfiguracionRepository,
)
from app.storage.postgres.modelos_equipo import (  # noqa: E402
    PostgresModelosEquipoRepository,
)
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402

pytestmark = pytest.mark.postgres

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api

TIPO = "TR-900"
MODELO = "MOD-0001"


@pytest.fixture
def admin(api):
    app, cliente = api
    contexto = app.state.contexto
    unidad = contexto.unidad_de_trabajo
    app.state.contexto = replace(
        contexto,
        configuracion=PostgresConfiguracionRepository(unidad),
        modelos_equipo=PostgresModelosEquipoRepository(unidad),
    )
    f.ok(
        cliente.post(
            "/api/admin/repair-types",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "codigo": TIPO,
                "nombre": "Cambio de bateria",
                "precio": "1",
                "puntaje": 5,
                "precio_por_modelo": True,
            },
        )
    )
    _precio_de_catalogo(cliente, "50000")
    return cliente


def _precio_de_catalogo(cliente, precio):
    f.ok(
        cliente.put(
            f"/api/admin/repair-types/{TIPO}/model-prices",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "precios": [{"modelo_equipo_id": MODELO, "precio": precio}],
            },
        )
    )


def _orden_con_trabajo(cliente) -> str:
    orden_id = f.ok(
        cliente.post(
            "/api/orders",
            json={
                "usuario_id": f.RECEPCION,
                "cliente": {"nombre_apellido": "Ana", "telefono": "341-1"},
                "equipo": {
                    "modelo_tecnico_id": MODELO,
                    "falla_reportada": "La bateria dura poco.",
                },
                "recepcion": {
                    "estado_fisico": "Sin golpes.",
                    "funcionalidades_verificadas": True,
                },
            },
        )
    )["id"]
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details",
            json={"usuario_id": f.RECEPCION, "tipo_reparacion_id": TIPO},
        )
    )
    return orden_id


def _registrado(base, orden_id):
    """Lo que no puede cambiar: cada version del trabajo y cada documento."""
    versiones = _sql(
        base,
        """
        select v.numero, v.precio, v.origen_precio, m.codigo
          from rma.detalle_version v
          join rma.detalle d on d.id = v.detalle_id
          join rma.orden o on o.id = d.orden_id
          left join rma.modelo_equipo m on m.id = v.modelo_equipo_id
         where o.codigo = %s order by v.numero
        """,
        (orden_id,),
    )
    documentos = _sql(
        base,
        """
        select d.tipo, d.version, d.contenido::text
          from rma.documento_emitido d join rma.orden o on o.id = d.orden_id
         where o.codigo = %s order by d.tipo, d.version
        """,
        (orden_id,),
    )
    return versiones, documentos


def test_un_cambio_del_precio_por_modelo_no_toca_lo_registrado(admin, base):
    orden_id = _orden_con_trabajo(admin)
    orden = f.ok(
        admin.post(
            f"/api/orders/{orden_id}/documents/intake-receipt",
            json={"usuario_id": f.RECEPCION},
        )
    )
    detalle = f.detalle(orden, "DET-001")
    assert (detalle["precio"], detalle["origen_precio"]) == (
        "50000",
        "CATALOGO_MODELO",
    )
    assert detalle["modelo_equipo_id"] == MODELO
    f.ok(
        admin.post(
            f"/api/orders/{orden_id}/payments",
            json={
                "usuario_id": f.RECEPCION,
                "monto": "20000",
                "metodo": "EFECTIVO",
            },
        )
    )
    antes = _registrado(base, orden_id)
    (ingreso,) = [d for d in antes[1] if d[0] == "COMPROBANTE_INGRESO"]
    assert "50000" in ingreso[2]

    # El catalogo pasa de A (50000) a B (65000).
    _precio_de_catalogo(admin, "65000")

    orden = f.ok(admin.get(f"/api/orders/{orden_id}"))
    detalle = f.detalle(orden, "DET-001")
    assert (detalle["precio"], detalle["origen_precio"]) == (
        "50000",
        "CATALOGO_MODELO",
    )
    assert detalle["definiciones_anteriores"] == []
    assert Decimal(orden["resumen"]["total"]) == Decimal("50000")
    assert Decimal(orden["resumen"]["saldo"]) == Decimal("30000")
    assert _registrado(base, orden_id) == antes
    finanzas = f.ok(admin.get(f"/api/orders/{orden_id}/finances"))
    assert json.dumps(finanzas).count("65000") == 0

    # Un trabajo nuevo toma B.
    nueva = _orden_con_trabajo(admin)
    detalle = f.detalle(f.ok(admin.get(f"/api/orders/{nueva}")), "DET-001")
    assert (detalle["precio"], detalle["origen_precio"]) == (
        "65000",
        "CATALOGO_MODELO",
    )


def test_la_importacion_de_precios_no_toca_lo_registrado(admin, base):
    orden_id = _orden_con_trabajo(admin)
    antes = _registrado(base, orden_id)
    lista = (
        f"Modelo;Nombre del modelo;{TIPO} · Cambio de bateria\n"
        f"{MODELO};iPhone 8;70.000\n"
    )
    resultado = f.ok(
        admin.post(
            "/api/admin/model-prices/import",
            params={"usuario_id": f.ADMINISTRADOR, "nombre": "lista.csv"},
            content=lista.encode(),
            headers={"Content-Type": "text/csv"},
        )
    )
    assert resultado["importacion"]["actualizados"] == 1
    assert _registrado(base, orden_id) == antes
    detalle = f.detalle(f.ok(admin.get(f"/api/orders/{orden_id}")), "DET-001")
    assert detalle["precio"] == "50000"
    nueva = _orden_con_trabajo(admin)
    detalle = f.detalle(f.ok(admin.get(f"/api/orders/{nueva}")), "DET-001")
    assert detalle["precio"] == "70000"
