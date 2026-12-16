"""Ajustes del UAT, Entrega 2, sobre PostgreSQL (migracion 20261210000100).

- REQ002 (DEC-AJ-85): el PIN se guarda cifrado en
  ``rma.orden_pin_desbloqueo`` (nunca en claro), se relee y se elimina; el
  historial registra la operacion sin el contenido.
- REQ007 y REQ004 (DEC-AJ-83 y 84): el alta completa se guarda en una sola
  transaccion, con la Orden de Recepcion (formato, sena y saldo) releida.
- REQ006 (DEC-AJ-86): un repuesto agregado fuera de la configuracion se
  guarda en ``rma.detalle_pieza`` (sin requisito) y se relee.
"""

from dataclasses import replace
from decimal import Decimal

import pytest

pytest.importorskip("psycopg_pool")

from fastapi.testclient import TestClient  # noqa: E402

from app.application.piezas import agregar_pieza_adicional  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.storage.postgres.acciones import (  # noqa: E402
    PostgresRegistroDeAcciones,
)
from app.storage.postgres.catalogos import (  # noqa: E402
    PostgresCatalogosRepository,
)
from app.storage.postgres.pines import PostgresPinesRepository  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres import test_reservas_postgres as reservas_pg  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla

PIN = "Clave 7391-xq"


@pytest.fixture
def cliente(armar, tmp_path):
    f.sembrar(tmp_path)
    app = create_app(Settings(data_dir=tmp_path, fotos_dir=tmp_path / "fotos"))
    repo, unidad = armar(pool_max=6)
    app.state.contexto = replace(
        app.state.contexto,
        ordenes=repo,
        catalogos=PostgresCatalogosRepository(unidad),
        unidad_de_trabajo=unidad,
        acciones=PostgresRegistroDeAcciones(unidad),
        pines=PostgresPinesRepository(unidad),
    )
    with TestClient(app) as http:
        yield http


def _alta(cliente, **extra):
    return cliente.post(
        "/api/orders",
        json={
            "usuario_id": f.RECEPCION,
            "cliente": {"nombre_apellido": "Ana Gomez", "telefono": "341"},
            "equipo": {
                "marca": "Apple",
                "modelo": "iPhone 14",
                "falla_reportada": "La bateria dura poco.",
                "imei": "356789012345678",
            },
            "recepcion": {
                "estado_fisico": "Sin marcas.",
                "funcionalidades_verificadas": True,
            },
            "ingreso_completo": True,
            **extra,
        },
    )


def test_el_pin_se_guarda_cifrado_y_se_elimina(cliente, base):
    orden_id = f.definida(cliente, f.BATERIA)
    ruta = f"/api/orders/{orden_id}/unlock-pin"
    f.ok(cliente.put(ruta, json={"usuario_id": f.RECEPCION, "pin": PIN}))

    filas = _sql(
        base,
        "select p.cifrado from rma.orden_pin_desbloqueo p "
        "join rma.orden o on o.id = p.orden_id where o.codigo = %s",
        (orden_id,),
    )
    assert len(filas) == 1
    assert filas[0][0].startswith("v1:")
    assert PIN not in filas[0][0]
    valor = f.ok(
        cliente.get(f"{ruta}/value", params={"usuario_id": f.RECEPCION})
    )
    assert valor["pin"] == PIN
    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert PIN not in str(orden)
    assert orden["historial"][-1]["observacion"] == "PIN de desbloqueo cargado"
    # En ninguna otra tabla queda en claro.
    for (texto,) in _sql(
        base,
        "select coalesce(observacion, '') || datos::text "
        "from rma.evento_negocio",
    ):
        assert PIN not in texto

    respuesta = cliente.delete(ruta, params={"usuario_id": f.RECEPCION})
    assert respuesta.status_code == 200, respuesta.text
    assert (
        _sql(
            base,
            "select count(*) from rma.orden_pin_desbloqueo p "
            "join rma.orden o on o.id = p.orden_id where o.codigo = %s",
            (orden_id,),
        )[0][0]
        == 0
    )


# D-G15: Orden anterior a REQ015 (garantia por trabajo), como su par en
# tests/test_uat_entrega2_alta.py.
@pytest.mark.usefixtures("ordenes_por_detalle")
def test_el_alta_completa_se_guarda_y_se_relee(cliente):
    creada = f.ok(
        _alta(
            cliente,
            trabajos=[{"tipo_reparacion_id": f.BATERIA}],
            checkin={"realizado": True},
            sena={"monto": "1000", "metodo": "EFECTIVO"},
        )
    )

    orden = f.ok(cliente.get(f"/api/orders/{creada['id']}"))
    assert orden["reparaciones_detail"][0]["garantia_dias"] == 90
    documentos = f.ok(cliente.get(f"/api/orders/{creada['id']}/documents"))
    (ingreso,) = [
        d
        for d in documentos["emitidos"]
        if d["tipo"] == "COMPROBANTE_INGRESO"
    ]
    contenido = ingreso["contenido"]
    assert contenido["formato"] == "orden-recepcion-1"
    assert contenido["checkin"] is True
    assert Decimal(contenido["pagado"]) == Decimal("1000")
    assert Decimal(contenido["saldo"]) == (
        Decimal(contenido["total"]) - Decimal("1000")
    )


def test_un_alta_que_falla_no_deja_nada(cliente, base):
    antes = _sql(base, "select count(*) from rma.orden")[0][0]
    respuesta = _alta(
        cliente,
        trabajos=[{"tipo_reparacion_id": f.BATERIA, "precio": "1"}],
        sena={"monto": "1000", "metodo": "EFECTIVO"},
    )
    assert respuesta.status_code == 409, respuesta.text
    assert _sql(base, "select count(*) from rma.orden")[0][0] == antes


def test_un_repuesto_agregado_se_guarda_sin_requisito(cliente, base):
    orden_id = f.definida(cliente, f.BATERIA)

    respuesta = cliente.post(
        f"/api/orders/{orden_id}/details/DET-001/pieces/additional",
        json={
            "usuario_id": f.TECNICO,
            "insumo_id": f.INSUMO_PANTALLA,
            "cantidad": "1",
            "motivo": "Se rompio el conector al abrir.",
        },
    )
    assert respuesta.status_code == 200, respuesta.text

    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    agregados = [
        r
        for r in f.detalle(orden, "DET-001")["requisitos_insumo"]
        if r["adicional"]
    ]
    assert [r["insumo_id"] for r in agregados] == [f.INSUMO_PANTALLA]
    filas = _sql(
        base,
        "select p.requisito_id, p.adicional, p.causa "
        "from rma.detalle_pieza p "
        "join rma.detalle d on d.id = p.detalle_id "
        "join rma.orden o on o.id = d.orden_id "
        "where o.codigo = %s and p.adicional is not null",
        (orden_id,),
    )
    assert len(filas) == 1
    requisito, adicional, causa = filas[0]
    assert requisito is None and adicional and causa == "ADICIONAL"


# --- Concurrencia: repuestos agregados con el trabajo en curso -------------

taller = reservas_pg.taller


def _agregar_en_curso(contexto, orden_id, tecnico):
    return agregar_pieza_adicional(
        contexto,
        orden_id=orden_id,
        detalle_id="DET-001",
        insumo_id=f.INSUMO_PANTALLA,
        cantidad=Decimal("1"),
        usuario_id=tecnico,
        motivo="Prueba de concurrencia.",
    )


def test_la_ultima_unidad_agregada_la_reserva_uno_solo(
    taller, base, monkeypatch
):
    """DEC-AJ-86: dos tecnicos agregan a la vez la ultima unidad de un
    repuesto a trabajos en curso. Con el insumo bloqueado, uno la reserva y
    el otro recibe «sin disponible»: nunca hay sobrerreserva."""
    import threading
    import time

    from app.application import piezas as piezas_app
    from app.services import RecursoNoDisponibleError

    repo, _, contexto, tomadas = taller
    for orden_id, tecnico in tomadas:
        reservas_pg._iniciar(contexto, orden_id, tecnico)
    reservas_pg._fijar(base, 1, f.INSUMO_PANTALLA)

    original = piezas_app.cargar_reservas_externas

    def lenta(*argumentos, **nombrados):
        # Sin el bloqueo, los dos leerian el mismo disponible.
        externas = original(*argumentos, **nombrados)
        time.sleep(0.3)
        return externas

    monkeypatch.setattr(piezas_app, "cargar_reservas_externas", lenta)
    barrera = threading.Barrier(len(tomadas))
    resultados, errores = {}, []

    def agregar(orden_id, tecnico):
        barrera.wait(10)
        try:
            resultados[orden_id] = _agregar_en_curso(
                contexto, orden_id, tecnico
            )
        except Exception as error:  # noqa: BLE001
            errores.append(error)

    hilos = [threading.Thread(target=agregar, args=t) for t in tomadas]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(30)

    assert len(resultados) == 1, (resultados, errores)
    assert len(errores) == 1
    assert isinstance(errores[0], RecursoNoDisponibleError), errores
    assert reservas_pg._stock(base, f.INSUMO_PANTALLA) == (
        Decimal("1"),
        Decimal("1"),
    )
    assert reservas_pg._integridad(base) == []
    # La perdedora quedo como estaba: sin el agregado ni movimientos nuevos.
    (perdedora,) = [o for o, _ in tomadas if o not in resultados]
    assert not any(
        m.insumo_id == f.INSUMO_PANTALLA
        for m in repo.obtener(perdedora).movimientos_insumo
    )
