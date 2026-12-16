"""REQ015 y REQ007.3 (DEC-AJ-93 y 94): garantia unica por Orden y check-in
OK / NO OK con su causa.

- La Orden nueva guarda los parametros generales (OK 90, NO OK 30) y nace
  con la garantia «a definir segun check-in» (D-G1 a D-G3, D-G18).
- El check-in define la garantia de la Orden; cada trabajo guarda una copia
  sincronizada (D-G4, D-G10). Corregirlo, tambien la causa, exige motivo;
  nunca pisa un ajuste manual (D-G5).
- Ajuste manual por Orden con GARANTIA_AJUSTAR, 0 a 730, motivo y registro
  inalterable (D-G7). El control del check-in antes de entregar sigue (D-G6).
- RT interno sin garantia (D-G12); Garantia RMA con el vencimiento original
  y solo trabajos elegibles (D-G13, D-G14).
"""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.garantia import ParametrosGarantia
from app.domain.models import (
    EstadoReparacionDetail,
    ModeloGarantia,
    OrigenOrden,
)
from app.main import create_app
from app.services import garantia_orden
from tests.fixtures.api_salidas import (
    BATERIA,
    PANTALLA,
    RECEPCION,
    TECNICO,
    agregar,
    conflicto,
    invalido,
    ok,
    sembrar,
    sin_permiso,
)
from tests.fixtures.custodia import RECEPTOR
from tests.fixtures.ingreso_inicial import (
    complementarias,
    crear_con_recepcion,
    del_tipo,
    ingresada,
)
from tests.test_api_hp_rep_002 import _crear_orden_rt
from tests.test_documentos_custodia_entrega import INICIO, Reloj
from tests.test_garantia_checkin import _lista, _notificar_y_pagar

MOTIVO = "Acuerdo comercial con el cliente."


@pytest.fixture
def reloj():
    return Reloj(INICIO)


@pytest.fixture
def cliente(tmp_path, reloj):
    sembrar(tmp_path, "10")
    app = create_app(Settings(data_dir=tmp_path))
    app.state.contexto = replace(app.state.contexto, ahora=reloj)
    with TestClient(app) as test_client:
        yield test_client


def _checkin(cliente, orden_id, resultado, motivo=None, usuario=RECEPCION):
    return cliente.post(
        f"/api/orders/{orden_id}/checkin",
        json={"usuario_id": usuario, "resultado": resultado, "motivo": motivo},
    )


def _ajustar(cliente, orden_id, dias, motivo=MOTIVO, usuario=RECEPCION):
    return cliente.post(
        f"/api/orders/{orden_id}/warranty",
        json={"usuario_id": usuario, "dias": dias, "motivo": motivo},
    )


def _copias(orden) -> set[int]:
    return {
        d["garantia_dias"]
        for d in orden["reparaciones_detail"]
        if d["estado"] != "CANCELADO"
    }


# --- Alta --------------------------------------------------------------------


def test_la_orden_nueva_nace_por_orden_y_a_definir(cliente):
    orden_id = crear_con_recepcion(cliente)
    orden = agregar(cliente, orden_id, BATERIA)

    assert orden["modelo_garantia"] == "POR_ORDEN"
    garantia = orden["garantia"]
    assert garantia["pendiente"] is True
    assert garantia["dias"] is None
    assert (garantia["dias_ok"], garantia["dias_no_ok"]) == (90, 30)
    assert garantia["ajustes"] == []
    # La copia en el trabajo: 0 mientras esta a definir.
    assert _copias(orden) == {0}


def test_los_parametros_se_publican_para_el_alta(cliente):
    parametros = ok(cliente.get("/api/orders/warranty-parameters"))
    assert parametros == {"dias_ok": 90, "dias_no_ok": 30}


def test_rt_interno_sin_garantia_comercial(cliente):
    orden_id = _crear_orden_rt(cliente)
    orden = agregar(cliente, orden_id, PANTALLA)

    assert orden["modelo_garantia"] == "POR_ORDEN"
    assert orden["garantia"]["dias"] == 0
    assert orden["garantia"]["pendiente"] is False
    assert _copias(orden) == {0}


# --- Check-in OK / NO OK -----------------------------------------------------


@pytest.mark.parametrize(
    ("resultado", "dias", "realizado"),
    [("OK", 90, True), ("FALLA", 30, False), ("NO_COMPROBABLE", 30, False)],
)
def test_el_checkin_define_la_garantia_de_la_orden(
    cliente, resultado, dias, realizado
):
    orden_id = ingresada(cliente, BATERIA, PANTALLA)

    orden = ok(_checkin(cliente, orden_id, resultado))

    assert orden["garantia"]["dias"] == dias
    assert orden["garantia"]["dias_sugeridos"] == dias
    assert orden["garantia"]["pendiente"] is False
    assert _copias(orden) == {dias}
    (registro,) = orden["recepcion"]["registros_checkin"]
    assert registro["resultado"] == resultado
    assert registro["realizado"] is realizado
    assert orden["recepcion"]["datos"]["checkin"] is realizado


def test_cambiar_la_causa_es_una_correccion_con_motivo(cliente):
    orden_id = ingresada(cliente, BATERIA)
    ok(_checkin(cliente, orden_id, "FALLA"))

    invalido(_checkin(cliente, orden_id, "NO_COMPROBABLE"))
    orden = ok(
        _checkin(cliente, orden_id, "NO_COMPROBABLE", motivo="Era otra causa.")
    )

    registros = orden["recepcion"]["registros_checkin"]
    assert [r["resultado"] for r in registros] == ["FALLA", "NO_COMPROBABLE"]
    assert registros[-1]["motivo"] == "Era otra causa."
    # Las dos causas comparten el plazo.
    assert orden["garantia"]["dias"] == 30


@pytest.mark.parametrize("realizado", [True, False])
def test_un_cliente_anterior_sin_resultado_se_rechaza(cliente, realizado):
    """DEC-AJ-94 (decision del PO del 16/12/2026): una Orden con garantia
    unica exige el resultado explicito. «realizado» solo (un cliente
    anterior) no se interpreta como OK: 422 y no se registra nada."""
    orden_id = ingresada(cliente, BATERIA)

    respuesta = cliente.post(
        f"/api/orders/{orden_id}/checkin",
        json={"usuario_id": RECEPCION, "realizado": realizado},
    )

    assert "resultado" in invalido(respuesta)
    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["recepcion"]["registros_checkin"] == []
    assert orden["garantia"]["pendiente"] is True
    assert orden["garantia"]["dias"] is None


def test_resultado_y_realizado_contradictorios_se_rechazan(cliente):
    orden_id = ingresada(cliente, BATERIA)
    respuesta = cliente.post(
        f"/api/orders/{orden_id}/checkin",
        json={
            "usuario_id": RECEPCION,
            "realizado": True,
            "resultado": "FALLA",
        },
    )
    invalido(respuesta)


# --- Ajuste manual por Orden -------------------------------------------------


def test_ajuste_manual_por_orden_y_el_checkin_no_lo_pisa(cliente):
    orden_id = ingresada(cliente, BATERIA, PANTALLA)

    orden = ok(_ajustar(cliente, orden_id, 180))
    assert orden["garantia"]["dias"] == 180
    (ajuste,) = orden["garantia"]["ajustes"]
    assert ajuste["dias_anteriores"] is None
    assert ajuste["dias_nuevos"] == 180
    assert ajuste["motivo"] == MOTIVO
    assert ajuste["usuario_id"] == RECEPCION
    assert _copias(orden) == {180}

    orden = ok(_checkin(cliente, orden_id, "FALLA"))
    assert orden["garantia"]["dias"] == 180
    assert orden["garantia"]["dias_sugeridos"] == 30
    assert _copias(orden) == {180}


@pytest.mark.parametrize(
    ("dias", "motivo"), [(731, MOTIVO), (-1, MOTIVO), (60, "  ")]
)
def test_ajuste_fuera_de_rango_o_sin_motivo(cliente, dias, motivo):
    orden_id = ingresada(cliente, BATERIA)
    respuesta = _ajustar(cliente, orden_id, dias, motivo)
    # Fuera de rango lo rechaza el esquema (REQUEST_INVALIDO); el motivo en
    # blanco, la regla (DATOS_INVALIDOS). Los dos son 422.
    assert respuesta.status_code == 422, respuesta.text
    assert respuesta.json()["error"]["codigo"] == (
        "DATOS_INVALIDOS" if motivo.strip() == "" else "REQUEST_INVALIDO"
    )


def test_ajuste_sin_permiso(cliente):
    orden_id = ingresada(cliente, BATERIA)
    respuesta = _ajustar(cliente, orden_id, 60, usuario=TECNICO)
    sin_permiso(respuesta)
    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["garantia"]["ajustes"] == []


def test_el_ajuste_por_trabajo_ya_no_aplica(cliente):
    orden_id = ingresada(cliente, BATERIA)
    respuesta = cliente.post(
        f"/api/orders/{orden_id}/details/DET-001/warranty",
        json={"usuario_id": RECEPCION, "dias": 60, "motivo": MOTIVO},
    )
    conflicto(respuesta)


def test_la_accion_es_una_sola_por_orden(cliente):
    orden_id = ingresada(cliente, BATERIA, PANTALLA)
    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    codigos = [codigo for codigo, _ in complementarias(orden)]
    assert codigos.count("AJUSTAR_GARANTIA_ORDEN") == 1
    assert "AJUSTAR_GARANTIA" not in codigos


# --- Trabajos agregados, entrega y documentos --------------------------------


def test_un_trabajo_agregado_hereda_la_garantia(cliente):
    orden_id = crear_con_recepcion(cliente)
    agregar(cliente, orden_id, BATERIA)
    ok(_checkin(cliente, orden_id, "OK"))

    orden = agregar(cliente, orden_id, PANTALLA)

    assert orden["garantia"]["dias"] == 90
    assert _copias(orden) == {90}


def test_pendiente_no_permite_entregar_sin_checkin(cliente):
    """D-G6: la garantia a definir no elude el control del check-in."""
    orden_id = ingresada(cliente, BATERIA)
    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)

    respuesta = cliente.post(
        f"/api/orders/{orden_id}/deliver",
        json={"usuario_id": RECEPCION, **RECEPTOR},
    )
    conflicto(respuesta)
    assert "check-in" in respuesta.text


def test_entrega_con_checkin_y_comprobante_con_la_garantia_de_la_orden(
    cliente,
):
    orden_id = ingresada(cliente, BATERIA, PANTALLA)
    _lista(cliente, orden_id, BATERIA, PANTALLA)
    _notificar_y_pagar(cliente, orden_id)

    orden = ok(
        cliente.post(
            f"/api/orders/{orden_id}/deliver",
            json={
                "usuario_id": RECEPCION,
                "checkin_resultado": "FALLA",
                **RECEPTOR,
            },
        )
    )

    assert orden["estado_workflow"] == "ENTREGADA"
    assert orden["garantia"]["dias"] == 30
    assert orden["garantia"]["vence"] is not None
    (entrega,) = del_tipo(cliente, orden_id, "COMPROBANTE_ENTREGA")
    contenido = entrega["contenido"]
    assert contenido["resultado_checkin"] == "FALLA"
    assert contenido["garantia_orden"]["dias"] == 30
    assert contenido["garantia_orden"]["pendiente"] is False
    assert contenido["garantia_orden"]["vence"] is not None
    # Entregada: ya no se sugiere reemitir la Orden de Recepcion.
    assert orden["garantia"]["documento_desactualizado"] is False


def test_orden_de_recepcion_lleva_la_garantia_a_definir(cliente):
    orden_id = ingresada(cliente, BATERIA)
    (ingreso,) = del_tipo(cliente, orden_id, "COMPROBANTE_INGRESO")
    assert ingreso["contenido"]["garantia_orden"]["pendiente"] is True
    assert ingreso["contenido"]["resultado_checkin"] is None

    orden = ok(_checkin(cliente, orden_id, "OK"))
    # D-G5: el documento emitido muestra otra garantia: se avisa.
    assert orden["garantia"]["documento_desactualizado"] is True


# --- Servicios: RMA y elegibilidad ------------------------------------------


def test_garantia_rma_conserva_el_vencimiento_original():
    garantia = garantia_orden.garantia_inicial(
        OrigenOrden.CLIENTE_EXTERNO, ParametrosGarantia()
    )
    assert garantia.pendiente
    assert (garantia.dias_ok, garantia.dias_no_ok) == (90, 30)
    interna = garantia_orden.garantia_inicial(
        OrigenOrden.RT_INTERNO, ParametrosGarantia()
    )
    assert interna.dias == 0
    assert garantia_orden.campos_por_orden(
        OrigenOrden.CLIENTE_EXTERNO, None
    ) == {}
    campos = garantia_orden.campos_por_orden(
        OrigenOrden.CLIENTE_EXTERNO, ParametrosGarantia(dias_ok=100)
    )
    assert campos["modelo_garantia"] is ModeloGarantia.POR_ORDEN
    assert campos["garantia"].dias_ok == 100


def test_trabajo_cancelado_o_no_realizado_no_es_elegible():
    """D-G13 en POR_ORDEN: terminado y aprobado. B3: una POR_DETALLE
    conserva el criterio de siempre (terminado, sin exigir el control)."""
    from app.services.ordenes import trabajo_con_garantia_elegible

    class _D:
        def __init__(self, estado, control):
            self.estado = estado
            self.control_estado = control

    class _O:
        def __init__(self, modelo):
            self.modelo_garantia = modelo

    from app.domain.models import EstadoControl

    por_orden = _O(ModeloGarantia.POR_ORDEN)
    por_detalle = _O(ModeloGarantia.POR_DETALLE)
    completo_aprobado = _D(
        EstadoReparacionDetail.COMPLETO, EstadoControl.APROBADO
    )
    completo_sin_control = _D(EstadoReparacionDetail.COMPLETO, None)
    cancelado = _D(EstadoReparacionDetail.CANCELADO, EstadoControl.APROBADO)

    assert trabajo_con_garantia_elegible(por_orden, completo_aprobado)
    assert not trabajo_con_garantia_elegible(por_orden, completo_sin_control)
    assert not trabajo_con_garantia_elegible(por_orden, cancelado)
    assert trabajo_con_garantia_elegible(por_detalle, completo_aprobado)
    assert trabajo_con_garantia_elegible(por_detalle, completo_sin_control)
    assert not trabajo_con_garantia_elegible(por_detalle, cancelado)
