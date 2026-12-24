"""VAL-15 y VAL-16 (DEC-AJ-23 y 24): autorizacion segun quien agrega el
trabajo y Recepcion finaliza la definicion. Modo JSON, por HTTP.

- El trabajo que agrega Recepcion en Cliente Externo queda autorizado al
  agregarlo, al crear la Orden o despues, con su origen, usuario y fecha
  (ACC-REP-086). Sin precio no: P-19 (DEC-AJ-97), definido el precio, lo
  autoriza el cliente.
- El trabajo que agrega el Taller queda pendiente de la autorizacion de
  Recepcion, que lo autoriza o rechaza una sola vez; mientras tanto no se
  inicia.
- Recepcion cierra la carga EN_REVISION, sin el tecnico; la evaluacion
  tecnica de los trabajos de Recepcion sigue antes de ejecutarlos.
- RT Interno y Garantia RMA no cambian.
"""

import pytest

from tests.fixtures import api_salidas as f
from tests.test_ingreso_sin_trabajos import _crear, _enviar
from tests.test_precio_por_modelo import (
    CON_PRECIO,
    POR_MODELO,
    SIN_PRECIO,
    _escribir_tipos,
    _precio,
)
from tests.test_precio_por_modelo import _crear as _crear_con_modelo

pytestmark = pytest.mark.v14_evaluacion

AUTOMATICA = "ACC-REP-086"


@pytest.fixture
def cliente(tmp_path):
    with f.cliente_http(tmp_path, "10") as test_client:
        yield test_client


@pytest.fixture
def cliente_precios(tmp_path):
    """El catalogo de ``test_precio_por_modelo``: TR-010 sin precio para
    el iPhone 11."""
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    f.sembrar(tmp_path, "10")
    _escribir_tipos(tmp_path, {CON_PRECIO: "60000"})
    with TestClient(create_app(Settings(data_dir=tmp_path))) as http:
        yield http


def _orden(cliente, orden_id) -> dict:
    return f.ok(cliente.get(f"/api/orders/{orden_id}"))


def _autorizacion(detalle: dict) -> dict:
    (registro,) = detalle["autorizaciones"]
    return registro


def _decision_ofrecida(orden) -> bool:
    return "REGISTRAR_DECISION_CLIENTE" in [
        a["codigo"] for a in orden["acciones_autorizacion"]
    ]


def _recepcion_agrega(cliente, orden_id, tipo=f.BATERIA):
    return f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/reception",
            json={"usuario_id": f.RECEPCION, "tipo_reparacion_id": tipo},
        )
    )


def _finalizar(cliente, orden_id, usuario=f.RECEPCION):
    return cliente.post(
        f"/api/orders/{orden_id}/definition/finalize",
        json={"usuario_id": usuario},
    )


# --- A. Trabajo agregado por Recepcion ---------------------------------------


def test_al_crear_con_trabajo_queda_autorizado_con_origen_usuario_y_fecha(
    cliente,
):
    orden = f.ok(_crear(cliente, trabajo_inicial=f.BATERIA))

    (detalle,) = orden["reparaciones_detail"]
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    registro = _autorizacion(detalle)
    assert registro["origen"] == "TRABAJO_DE_RECEPCION"
    assert registro["usuario_id"] == f.RECEPCION
    assert registro["canal"] is None
    assert registro["fecha"]
    paso = orden["historial"][-1]
    assert (paso["referencia_id"], paso["reparacion_detail_id"]) == (
        AUTOMATICA,
        detalle["id"],
    )
    # La etapa «Autorizacion» ya figura completa con la carga abierta.
    etapas = {e["codigo"]: e["estado"] for e in orden["situacion"]["etapas"]}
    assert etapas["AUTORIZACION"] == "COMPLETA"
    # El comprobante de ingreso no registra otra autorizacion (046).
    orden = f.generar_ingreso(cliente, orden["id"])
    assert "PROC-REP-046" not in f.ids(orden)
    assert len(f.detalle(orden, detalle["id"])["autorizaciones"]) == 1
    assert orden["estado_workflow"] == "EN_COLA"


def test_varios_trabajos_de_recepcion_ninguno_espera_al_cliente(cliente):
    orden_id = f.crear(cliente)
    f.agregar(cliente, orden_id, f.BATERIA)
    orden = f.agregar(cliente, orden_id, f.PANTALLA)

    estados = [d["estado_autorizacion"] for d in orden["reparaciones_detail"]]
    assert estados == ["AUTORIZADO", "AUTORIZADO"]
    orden = f.finalizar(cliente, orden_id)
    assert not _decision_ofrecida(orden)
    assert "PROC-REP-129" not in f.ids(orden)
    assert all(
        len(d["autorizaciones"]) == 1 for d in orden["reparaciones_detail"]
    )


def test_sin_trabajo_y_despues_recepcion_lo_agrega_autorizado(cliente):
    orden_id = f.ok(_crear(cliente))["id"]
    f.ok(_enviar(cliente, orden_id))

    orden = _recepcion_agrega(cliente, orden_id)
    orden = _recepcion_agrega(cliente, orden_id, f.PANTALLA)

    assert all(
        d["estado_autorizacion"] == "AUTORIZADO"
        and _autorizacion(d)["origen"] == "TRABAJO_DE_RECEPCION"
        for d in orden["reparaciones_detail"]
    )


# --- VAL-16: Recepcion finaliza la definicion --------------------------------


def test_recepcion_finaliza_en_revision_sin_el_tecnico(cliente):
    orden_id = f.ok(_crear(cliente))["id"]
    f.ok(_enviar(cliente, orden_id))
    orden = _recepcion_agrega(cliente, orden_id)
    finalizar = next(
        a
        for a in orden["acciones_disponibles"]
        if a["codigo"] == "FINALIZAR_DEFINICION"
    )
    assert "RECEPCION" in finalizar["roles"]

    orden = f.ok(_finalizar(cliente, orden_id))

    # Sin revision (065) y sin espera del cliente (129). VAL-18: entra sola
    # a la cola, con el comprobante de ingreso.
    assert "PROC-REP-065" not in f.ids(orden)
    assert "PROC-REP-129" not in f.ids(orden)
    assert orden["estado_workflow"] == "EN_COLA"
    # No se finaliza dos veces.
    f.conflicto(_finalizar(cliente, orden_id))
    # La confirmacion tecnica sigue: sin evaluar, no se inicia.
    f.tomada(cliente, orden_id)
    respuesta = cliente.post(
        f"/api/orders/{orden_id}/details/DET-001/start",
        json={"usuario_id": f.TECNICO},
    )
    assert "evalu" in f.conflicto(respuesta).lower()
    f.iniciar(cliente, orden_id)


@pytest.mark.usefixtures("autorizacion_anterior_a_dec_aj_98")
def test_el_taller_finaliza_y_sus_trabajos_esperan_a_recepcion(cliente):
    # Lo revisa, define (075) y finaliza el Taller: sus trabajos esperan la
    # autorizacion de Recepcion (129), una sola.
    orden_id = f.por_revision(cliente)
    orden = _orden(cliente, orden_id)
    assert "PROC-REP-068" in f.ids(orden)
    assert orden["current_process"] == "PROC-REP-129"
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "PENDIENTE"
    orden = f.ok(f.decidir(cliente, orden_id, {"DET-001": "AUTORIZADO"}))
    assert orden["estado_workflow"] == "HABILITADA"
    assert not _decision_ofrecida(orden)


# --- B. Trabajo agregado por el Taller ---------------------------------------


@pytest.mark.usefixtures("autorizacion_anterior_a_dec_aj_98")
def test_trabajo_del_taller_espera_a_recepcion_y_se_autoriza_una_vez(cliente):
    orden_id = f.definida(cliente, f.BATERIA)
    f.tomada(cliente, orden_id)
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/additional",
            json={"usuario_id": f.TECNICO, "tipo_reparacion_id": f.PANTALLA},
        )
    )

    adicional = f.detalle(orden, "DET-002")
    assert adicional["estado_autorizacion"] == "PENDIENTE"
    assert adicional["autorizaciones"] == []
    assert _decision_ofrecida(orden)
    # En la bandeja de Recepcion.
    bandejas = f.ok(
        cliente.get("/api/work/inbox", params={"usuario_id": f.RECEPCION})
    )["bandejas"]
    autorizar = next(b for b in bandejas if b["codigo"] == "AUTORIZACION")
    assert orden_id in [item["orden"]["id"] for item in autorizar["ordenes"]]
    # Mientras siga pendiente no se inicia.
    respuesta = cliente.post(
        f"/api/orders/{orden_id}/details/DET-002/start",
        json={"usuario_id": f.TECNICO},
    )
    assert "autoriz" in f.conflicto(respuesta).lower()

    orden = f.ok(f.decidir(cliente, orden_id, {"DET-002": "AUTORIZADO"}))

    adicional = f.detalle(orden, "DET-002")
    assert adicional["estado_autorizacion"] == "AUTORIZADO"
    assert _autorizacion(adicional)["origen"] == "DECISION_REGISTRADA"
    assert _autorizacion(adicional)["usuario_id"] == f.RECEPCION
    # Ninguna otra autorizacion pendiente: puede continuar.
    assert not _decision_ofrecida(orden)
    f.iniciar(cliente, orden_id, "DET-002")


@pytest.mark.usefixtures("autorizacion_anterior_a_dec_aj_98")
def test_recepcion_rechaza_el_trabajo_del_taller(cliente):
    orden_id = f.definida(cliente, f.BATERIA)
    f.tomada(cliente, orden_id)
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/additional",
            json={"usuario_id": f.TECNICO, "tipo_reparacion_id": f.PANTALLA},
        )
    )
    orden = f.ok(f.decidir(cliente, orden_id, {"DET-002": "RECHAZADO"}))
    assert f.detalle(orden, "DET-002")["estado"] == "CANCELADO"
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"


# --- C. Reglas que se conservan ----------------------------------------------


def test_rt_interno_no_registra_autorizaciones(cliente):
    orden = f.ok(
        cliente.post(
            "/api/orders/rt-interno",
            json={
                "usuario_id": f.RECEPCION,
                "referencia_rt": "RT-1",
                "equipo": {
                    "marca": "Apple",
                    "modelo": "iPhone 13",
                    "falla_reportada": "No enciende.",
                },
                "trabajo_inicial": f.BATERIA,
            },
        )
    )
    (detalle,) = orden["reparaciones_detail"]
    assert detalle["estado_autorizacion"] == "NO_REQUERIDA"
    assert detalle["autorizaciones"] == []
    assert AUTOMATICA not in f.ids(orden)


def test_sin_precio_se_autoriza_al_definirlo(cliente_precios):
    """DEC-AJ-98 (20/12/2026, reemplaza DEC-AJ-97): definido el precio, el
    trabajo de Recepcion queda autorizado (ACC-REP-086), sin esperar la
    decision del cliente."""
    cliente = cliente_precios
    orden_id = f.ok(_crear_con_modelo(cliente, SIN_PRECIO))["id"]
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details",
            json={"usuario_id": f.RECEPCION, "tipo_reparacion_id": POR_MODELO},
        )
    )
    detalle = f.detalle(orden, "DET-001")
    assert detalle["origen_precio"] == "PENDIENTE"
    assert detalle["autorizaciones"] == []

    orden = f.ok(
        _precio(
            cliente,
            orden_id,
            usuario=f.COORDINADOR,
            precio="50000",
            motivo="Cotizado",
        )
    )

    detalle = f.detalle(orden, "DET-001")
    assert detalle["version_definicion"] == 2
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    (registro,) = detalle["autorizaciones"]
    assert registro["version_definicion"] == 2
    assert registro["origen"] == "TRABAJO_DE_RECEPCION"
    assert AUTOMATICA in f.ids(orden)
