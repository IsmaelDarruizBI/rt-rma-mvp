# ruff: noqa: E501  (SQL)
"""Configuracion v2, CFG-06 (DF-1 y DF-2): la pantalla de Tipos muestra solo
los plazos con y sin check-in.

- DEC-AJ-45: un Tipo nuevo nace dentro de su Categoria y Variante, con 90 y
  30 dias y el plazo generico (el que rige sin check-in registrado: RT
  interno, garantia RMA y el provisorio) igual al de con check-in; la
  politica RMA queda sin definir. El alta de un Tipo suelto se rechaza.
- Edicion sin esos campos: se conservan los valores del Tipo (DF-1: no se
  pisan los existentes; DF-2: la politica RMA se conserva).
- Un cliente anterior que manda todo en la edicion se respeta.
- Lo historico no cambia: las versiones de definicion guardan su copia.
"""

from dataclasses import replace

import pytest

pytest.importorskip("psycopg_pool")

from app.storage.postgres.catalogos import (  # noqa: E402
    PostgresCatalogosRepository,
)
from app.storage.postgres.configuracion import (  # noqa: E402
    PostgresConfiguracionRepository,
)
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.datos_anteriores import (  # noqa: E402
    SIN_CATEGORIA,
    tipo_heredado,
    variante,
)
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402

pytestmark = pytest.mark.postgres

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api


@pytest.fixture
def cliente(api):
    app, cliente = api
    contexto = app.state.contexto
    unidad = contexto.unidad_de_trabajo
    app.state.contexto = replace(
        contexto,
        configuracion=PostgresConfiguracionRepository(unidad),
        catalogos=PostgresCatalogosRepository(unidad),
    )
    return cliente


def _alta(cliente, **campos):
    return cliente.post(
        "/api/admin/repair-types",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "nombre": "Cambio de pin de carga",
            "precio": "30000",
            "puntaje": 3,
            **campos,
        },
    )


def _nuevo(cliente, base, nombre="Cambio de pin de carga"):
    """DEC-AJ-45: un Tipo nuevo, dentro de su Categoria (Apple)."""
    variante(base)
    clase = f.ok(
        cliente.post(
            "/api/admin/repair-classes",
            json={"usuario_id": f.ADMINISTRADOR, "nombre": nombre},
        )
    )
    return f.ok(
        cliente.post(
            f"/api/admin/repair-classes/{clase['id']}/variants",
            json={"usuario_id": f.ADMINISTRADOR, "variante_id": "APPLE"},
        )
    )


def _plazos(base, codigo):
    return _sql(
        base,
        "select garantia_dias, garantia_con_checkin, garantia_sin_checkin, politica_garantia_rma"
        " from rma.tipo_reparacion where codigo = %s",
        (codigo,),
    )[0]


def test_un_tipo_nuevo_nace_en_su_categoria_con_90_y_30(cliente, base):
    tipos = "select count(*) from rma.tipo_reparacion"
    ((antes,),) = _sql(base, tipos)
    # DEC-AJ-45: el alta suelta se rechaza, con o sin plazos, sin crear nada.
    for campos in ({}, {"garantia_con_checkin": 120}, {"codigo": "TR-931"}):
        assert "Categoria" in f.conflicto(
            _alta(cliente, **campos), SIN_CATEGORIA
        )
    assert _sql(base, tipos) == [(antes,)]
    nuevo = _nuevo(cliente, base)
    assert _plazos(base, nuevo["id"]) == (90, 90, 30, None)


def test_la_edicion_conserva_lo_que_la_pantalla_no_muestra(cliente, base):
    tipo = tipo_heredado(
        base,
        "TR-930",
        "Cambio de pin de carga",
        precio="30000",
        puntaje=3,
        garantia_dias=60,
        garantia_con_checkin=90,
        garantia_sin_checkin=30,
        politica_garantia_rma="SIN_GARANTIA",
    )
    # La pantalla nueva manda solo los plazos con y sin check-in.
    f.ok(
        cliente.put(
            f"/api/admin/repair-types/{tipo}",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": "Cambio de pin de carga USB-C",
                "precio": "30000",
                "puntaje": 3,
                "garantia_con_checkin": 180,
                "garantia_sin_checkin": 60,
            },
        )
    )
    assert _plazos(base, tipo) == (60, 180, 60, "SIN_GARANTIA")
    # La auditoria registra solo lo que cambio.
    campos = {
        r[0]
        for r in _sql(
            base,
            "select campo from rma.cambio_configuracion where entidad = 'TIPO_REPARACION'"
            " and clave = %s and valor_anterior is not null",
            (tipo,),
        )
    }
    assert campos == {"nombre", "garantia_con_checkin", "garantia_sin_checkin"}
    # Un cliente anterior puede seguir cambiando la politica, y null es
    # «sin definir», como antes.
    f.ok(
        cliente.put(
            f"/api/admin/repair-types/{tipo}",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": "Cambio de pin de carga USB-C",
                "precio": "30000",
                "puntaje": 3,
                "politica_garantia_rma": None,
            },
        )
    )
    assert _plazos(base, tipo) == (60, 180, 60, None)


def test_los_tipos_existentes_no_cambian(cliente, base):
    antes = _sql(
        base,
        "select codigo, garantia_dias, garantia_con_checkin, garantia_sin_checkin,"
        " politica_garantia_rma from rma.tipo_reparacion order by codigo",
    )
    _nuevo(cliente, base)
    despues = {
        fila[0]: fila
        for fila in _sql(
            base,
            "select codigo, garantia_dias, garantia_con_checkin, garantia_sin_checkin,"
            " politica_garantia_rma from rma.tipo_reparacion order by codigo",
        )
    }
    for fila in antes:
        assert despues[fila[0]] == fila


def test_editar_un_tipo_no_cambia_los_detalles_ya_definidos(cliente, base):
    # QA C, menor 3: el Detalle guardo su copia de los plazos al definirse.
    orden_id = f.definida(cliente)
    copia = """
        select dv.garantia_dias, d.garantia_con_checkin, d.garantia_sin_checkin
          from rma.detalle d
          join rma.orden o on o.id = d.orden_id
          join rma.detalle_version dv on dv.detalle_id = d.id
         where o.codigo = %s
    """
    antes = _sql(base, copia, (orden_id,))
    assert antes
    f.ok(
        cliente.put(
            f"/api/admin/repair-types/{f.BATERIA}",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": "Cambio de bateria",
                "precio": "80000",
                "puntaje": 10,
                "garantia_con_checkin": 200,
                "garantia_sin_checkin": 77,
            },
        )
    )
    assert _sql(base, copia, (orden_id,)) == antes
    # El Tipo cambio; su plazo generico se conservo (DF-1).
    assert _plazos(base, f.BATERIA)[1:3] == (200, 77)
