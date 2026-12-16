"""Check-in sin resultado y vuelta atras (decision del PO del 16/12/2026).

Reglas que se prueban:

- POR_DETALLE (Ordenes historicas): el check-in booleano de siempre.
- POR_ORDEN operada con la version nueva: el resultado es obligatorio
  (OK, o NO OK con su causa); «realizado» solo se rechaza con 422.
- POR_ORDEN operada con el backend anterior durante una vuelta atras: su
  check-in queda como «registro anterior», sin resultado, y nunca se
  reinterpreta como OK:
  * abierta: la garantia queda a definir (salvo un ajuste manual) y la
    entrega pide el resultado; registrarlo agrega un registro nuevo y
    conserva los anteriores;
  * entregada por el backend anterior: la garantia es la que ese backend
    aplico y documento, calculada al leerla (una Orden cerrada no se
    guarda) y sin tocar sus registros ni documentos.
"""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.models import ModeloGarantia
from app.main import create_app
from app.services.custodia import DatosRetiro
from app.services.entrega import entregar_al_cliente
from app.services.garantias import registrar_checkin_de_entrega
from tests.fixtures.api_salidas import (
    BATERIA,
    RECEPCION,
    conflicto,
    invalido,
    ok,
    sembrar,
)
from tests.fixtures.custodia import RECEPTOR, registrar_checkin
from tests.fixtures.ingreso_inicial import del_tipo, ingresada
from tests.test_documentos_custodia_entrega import INICIO, Reloj
from tests.test_garantia_checkin import _lista, _notificar_y_pagar

MOTIVO = "Se volvio a probar con otro cargador."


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


def _checkin(cliente, orden_id, resultado, motivo=None):
    return cliente.post(
        f"/api/orders/{orden_id}/checkin",
        json={
            "usuario_id": RECEPCION,
            "resultado": resultado,
            "motivo": motivo,
        },
    )


def _registros(orden) -> list[tuple]:
    return [
        (r["resultado"], r["realizado"], r["motivo"])
        for r in orden["recepcion"]["registros_checkin"]
    ]


def _copias(orden) -> set[int]:
    return {
        d["garantia_dias"]
        for d in orden["reparaciones_detail"]
        if d["estado"] != "CANCELADO"
    }


def _como_el_backend_anterior(cliente, orden_id, cambio) -> None:
    """Escribe la Orden como el backend anterior: no conoce el modelo ni la
    garantia de la Orden (el almacenamiento conserva sus columnas) y aplica
    sus reglas por trabajo, con el check-in booleano."""
    contexto = cliente.app.state.contexto
    orden = contexto.ordenes.obtener(orden_id)
    usuario = contexto.catalogos.obtener_usuario(RECEPCION)
    anterior = orden.model_copy(
        update={
            "modelo_garantia": ModeloGarantia.POR_DETALLE,
            "garantia": None,
        },
        deep=True,
    )
    anterior = cambio(anterior, usuario, contexto.ahora())
    contexto.ordenes.guardar(
        anterior.model_copy(
            update={
                "modelo_garantia": ModeloGarantia.POR_ORDEN,
                "garantia": orden.garantia,
            }
        )
    )


def _checkin_del_anterior(realizado, motivo=None):
    def cambio(orden, usuario, fecha):
        return registrar_checkin_de_entrega(
            orden,
            realizado=realizado,
            usuario=usuario,
            fecha=fecha,
            motivo=motivo,
        )

    return cambio


def _checkin_y_entrega_del_anterior(realizado, motivo=None):
    def cambio(orden, usuario, fecha):
        orden = _checkin_del_anterior(realizado, motivo)(orden, usuario, fecha)
        return entregar_al_cliente(
            orden, usuario=usuario, fecha=fecha, retiro=DatosRetiro()
        )

    return cambio


# --- POR_ORDEN operada con la version nueva ----------------------------------


@pytest.mark.parametrize("realizado", [True, False])
def test_la_entrega_sin_resultado_se_rechaza(cliente, realizado):
    """La entrega que trae el check-in solo con «realizado» no lo registra
    ni entrega: 422."""
    orden_id = ingresada(cliente, BATERIA)
    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)

    respuesta = cliente.post(
        f"/api/orders/{orden_id}/deliver",
        json={"usuario_id": RECEPCION, "checkin": realizado, **RECEPTOR},
    )

    assert "resultado" in invalido(respuesta)
    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["estado_workflow"] != "ENTREGADA"
    assert orden["recepcion"]["registros_checkin"] == []


def test_el_reintento_sin_resultado_no_agrega_ni_reinterpreta(cliente):
    """Con un resultado explicito vigente, el mismo «realizado» es un
    reintento: no se registra nada y la causa se conserva."""
    orden_id = ingresada(cliente, BATERIA)
    ok(_checkin(cliente, orden_id, "NO_COMPROBABLE"))

    anterior = {"como_cliente_anterior": True}
    orden = ok(registrar_checkin(cliente, orden_id, False, **anterior))

    assert _registros(orden) == [("NO_COMPROBABLE", False, None)]
    # El otro valor no es un reintento: 422, sin registrar.
    invalido(
        registrar_checkin(cliente, orden_id, True, motivo=MOTIVO, **anterior)
    )
    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert _registros(orden) == [("NO_COMPROBABLE", False, None)]
    assert orden["garantia"]["dias"] == 30


# --- POR_DETALLE: comportamiento anterior ------------------------------------


@pytest.mark.usefixtures("ordenes_por_detalle")
def test_por_detalle_conserva_el_checkin_booleano(cliente):
    orden_id = ingresada(cliente, BATERIA)

    orden = ok(registrar_checkin(cliente, orden_id, realizado=True))

    assert orden["modelo_garantia"] == "POR_DETALLE"
    assert _registros(orden) == [(None, True, None)]
    assert _copias(orden) == {90}


# --- Vuelta atras: Orden abierta ---------------------------------------------


def test_el_checkin_del_anterior_no_pisa_el_resultado_explicito(cliente):
    """Un resultado explicito y despues una correccion del backend anterior:
    los dos registros quedan como estan, la garantia vuelve a quedar a
    definir y la entrega pide el resultado. Registrarlo agrega un tercero."""
    orden_id = ingresada(cliente, BATERIA)
    ok(_checkin(cliente, orden_id, "OK"))
    _como_el_backend_anterior(
        cliente, orden_id, _checkin_del_anterior(False, motivo=MOTIVO)
    )

    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert _registros(orden) == [("OK", True, None), (None, False, MOTIVO)]
    assert orden["garantia"]["pendiente"] is True
    assert orden["garantia"]["dias"] is None
    assert _copias(orden) == {0}

    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)
    entrega = {"usuario_id": RECEPCION, **RECEPTOR}
    assert "sin resultado" in conflicto(
        cliente.post(f"/api/orders/{orden_id}/deliver", json=entrega)
    )

    # NO OK por falla: «realizado» sigue en falso, no es una correccion.
    orden = ok(_checkin(cliente, orden_id, "FALLA"))
    assert _registros(orden) == [
        ("OK", True, None),
        (None, False, MOTIVO),
        ("FALLA", False, None),
    ]
    assert orden["garantia"]["dias"] == 30
    orden = ok(cliente.post(f"/api/orders/{orden_id}/deliver", json=entrega))
    assert orden["garantia"]["dias"] == 30


def test_contradecir_el_registro_anterior_exige_motivo(cliente):
    """El backend anterior dejo «realizado»; registrar NO OK es una
    correccion de lo registrado y exige motivo (422 sin el)."""
    orden_id = ingresada(cliente, BATERIA)
    _como_el_backend_anterior(cliente, orden_id, _checkin_del_anterior(True))

    assert "motivo" in invalido(_checkin(cliente, orden_id, "NO_COMPROBABLE"))
    orden = ok(_checkin(cliente, orden_id, "NO_COMPROBABLE", motivo=MOTIVO))

    assert _registros(orden) == [
        (None, True, None),
        ("NO_COMPROBABLE", False, MOTIVO),
    ]
    assert orden["garantia"]["dias"] == 30


def test_con_ajuste_manual_la_garantia_se_conserva_pero_se_pide_el_resultado(
    cliente,
):
    orden_id = ingresada(cliente, BATERIA)
    ok(
        cliente.post(
            f"/api/orders/{orden_id}/warranty",
            json={"usuario_id": RECEPCION, "dias": 180, "motivo": MOTIVO},
        )
    )
    _como_el_backend_anterior(cliente, orden_id, _checkin_del_anterior(True))

    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["garantia"]["dias"] == 180  # el ajuste nunca se pisa
    assert orden["garantia"]["dias_sugeridos"] is None
    assert _copias(orden) == {180}

    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)
    entrega = {"usuario_id": RECEPCION, **RECEPTOR}
    assert "sin resultado" in conflicto(
        cliente.post(f"/api/orders/{orden_id}/deliver", json=entrega)
    )
    orden = ok(
        cliente.post(
            f"/api/orders/{orden_id}/deliver",
            json={**entrega, "checkin_resultado": "OK"},
        )
    )
    assert orden["garantia"]["dias"] == 180
    assert orden["garantia"]["dias_sugeridos"] == 90


# --- Vuelta atras: Orden entregada por el backend anterior -------------------


@pytest.mark.parametrize(("realizado", "dias"), [(True, 90), (False, 30)])
def test_la_entregada_por_el_anterior_conserva_el_plazo_que_documento(
    cliente, realizado, dias
):
    """La Orden quedo cerrada por el backend anterior con su check-in sin
    resultado: al leerla, la garantia es el plazo que ese backend aplico
    (su regla sobre la copia de la Orden), sin resultado inventado y sin
    guardar nada."""
    orden_id = ingresada(cliente, BATERIA)
    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)
    _como_el_backend_anterior(
        cliente, orden_id, _checkin_y_entrega_del_anterior(realizado)
    )
    guardada = cliente.app.state.contexto.ordenes.obtener(orden_id)
    assert guardada.estado_workflow.value == "ENTREGADA"
    assert guardada.garantia.dias is None
    # Lo que aplico el backend anterior en los trabajos.
    assert {d.garantia_dias for d in guardada.reparaciones_detail} == {dias}

    for _ in range(2):  # leerla dos veces no cambia nada
        orden = ok(cliente.get(f"/api/orders/{orden_id}"))
        assert orden["garantia"]["pendiente"] is False
        assert orden["garantia"]["dias"] == dias
        assert orden["garantia"]["vence"] is not None
        assert orden["garantia"]["ajustes"] == []
        assert _registros(orden) == [(None, realizado, None)]
        assert _copias(orden) == {dias}

    # No se guardo: la Orden cerrada queda como la dejo el backend anterior.
    assert cliente.app.state.contexto.ordenes.obtener(orden_id) == guardada


def test_la_entregada_por_el_anterior_tras_un_resultado_explicito(cliente):
    """Resultado OK con la version nueva; durante la vuelta atras, el
    backend anterior lo corrige a «no realizado» y entrega (su comprobante
    dice 30 dias). Al volver, rige lo que entrego, no el OK anterior, y el
    registro OK se conserva."""
    orden_id = ingresada(cliente, BATERIA)
    ok(_checkin(cliente, orden_id, "OK"))
    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)
    _como_el_backend_anterior(
        cliente,
        orden_id,
        _checkin_y_entrega_del_anterior(False, motivo=MOTIVO),
    )
    assert (
        cliente.app.state.contexto.ordenes.obtener(orden_id).garantia.dias
        == 90
    )

    orden = ok(cliente.get(f"/api/orders/{orden_id}"))

    assert orden["garantia"]["dias"] == 30
    assert _registros(orden) == [("OK", True, None), (None, False, MOTIVO)]
    assert _copias(orden) == {30}


def test_la_entregada_con_la_version_nueva_no_se_reinterpreta(cliente):
    """Control: una Orden entregada aca con resultado explicito conserva su
    garantia y su comprobante al leerla."""
    orden_id = ingresada(cliente, BATERIA)
    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)
    entregada = ok(
        cliente.post(
            f"/api/orders/{orden_id}/deliver",
            json={
                "usuario_id": RECEPCION,
                "checkin_resultado": "OK",
                **RECEPTOR,
            },
        )
    )

    orden = ok(cliente.get(f"/api/orders/{orden_id}"))

    assert orden["garantia"] == entregada["garantia"]
    (comprobante,) = del_tipo(cliente, orden_id, "COMPROBANTE_ENTREGA")
    assert comprobante["contenido"]["garantia_orden"]["dias"] == 90
    assert comprobante["contenido"]["resultado_checkin"] == "OK"
