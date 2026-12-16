"""REQ015 y REQ007.3 (DEC-AJ-93 y 94): correcciones de la revision de la
Entrega 4.

- M1: un cliente anterior (frontend en cache) que manda el check-in solo con
  ``realizado`` no borra la causa vigente: el mismo valor que un resultado
  explicito vigente es un reintento; cualquier otro pedido sin resultado se
  rechaza con 422. «realizado» nunca se interpreta como OK (decision del PO
  del 16/12/2026).
- M2: una Orden interna RT no admite un ajuste manual (D-G12).
- M3: con un ajuste manual, la copia en los trabajos deja los dos plazos y
  el sugerido en los dias ajustados: el backend anterior recalcula lo mismo.
- M4: vuelta atras y nuevo despliegue: lo que escribe el backend anterior en
  una Orden POR_ORDEN (ajuste por trabajo, trabajo agregado) se incorpora al
  leerla y se persiste en el proximo cambio; su check-in sin resultado no
  define la garantia y la entrega pide el resultado (los casos completos,
  en test_garantia_orden_compatibilidad.py).
- B1: una Garantia RMA sin referencia no dice «a definir segun check-in».
- B5: un parametro con digitos no ASCII se rechaza (no 500).
"""

from dataclasses import replace
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.application.documentos_pdf import texto_garantia_orden
from app.core.config import Settings
from app.domain.models import GarantiaOrdenEnDocumento, ModeloGarantia
from app.main import create_app
from app.services import garantia_orden
from app.services.exceptions import PrecondicionInvalidaError
from app.services.garantias import (
    ajustar_garantia_detalle,
    registrar_checkin_de_entrega,
)
from app.services.operativa import cambio_de_parametro
from app.services.reparaciones import reaplicar_garantia_sugerida
from tests.fixtures.api_salidas import (
    ADMINISTRADOR,
    BATERIA,
    RECEPCION,
    conflicto,
    invalido,
    ok,
    sembrar,
)
from tests.fixtures.custodia import RECEPTOR
from tests.fixtures.ingreso_inicial import (
    complementarias,
    del_tipo,
    ingresada,
)
from tests.test_api_hp_rep_002 import _crear_orden_rt
from tests.test_documentos_custodia_entrega import INICIO, Reloj
from tests.test_garantia_checkin import _lista, _notificar_y_pagar
from tests.test_uat_entrega2_alta import _cuerpo

MOTIVO = "Acuerdo comercial con el cliente."
MOTIVO_ANTERIOR = "Ajuste cargado con el backend anterior."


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


def _checkin_anterior(cliente, orden_id, realizado):
    """El pedido de un frontend anterior: sin ``resultado``."""
    return cliente.post(
        f"/api/orders/{orden_id}/checkin",
        json={"usuario_id": RECEPCION, "realizado": realizado},
    )


def _ajustar(cliente, orden_id, dias, motivo=MOTIVO):
    return cliente.post(
        f"/api/orders/{orden_id}/warranty",
        json={"usuario_id": RECEPCION, "dias": dias, "motivo": motivo},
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


# --- M1: cliente anterior sin resultado --------------------------------------


def test_m1_el_mismo_valor_es_un_reintento_y_conserva_la_causa(cliente):
    orden_id = ingresada(cliente, BATERIA)
    ok(_checkin(cliente, orden_id, "FALLA"))

    orden = ok(_checkin_anterior(cliente, orden_id, False))

    assert _registros(orden) == [("FALLA", False, None)]
    assert orden["garantia"]["dias"] == 30


def test_m1_pasar_a_no_ok_sin_causa_se_rechaza(cliente):
    orden_id = ingresada(cliente, BATERIA)
    ok(_checkin(cliente, orden_id, "OK"))

    respuesta = _checkin_anterior(cliente, orden_id, False)

    invalido(respuesta)
    assert "causa" in respuesta.text
    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert _registros(orden) == [("OK", True, None)]
    assert orden["garantia"]["dias"] == 90


def test_m1_primer_checkin_no_ok_sin_causa_se_rechaza(cliente):
    orden_id = ingresada(cliente, BATERIA)

    invalido(_checkin_anterior(cliente, orden_id, False))

    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["recepcion"]["registros_checkin"] == []
    assert orden["garantia"]["pendiente"] is True


def test_m1_entrega_de_un_cliente_anterior_no_borra_la_causa(cliente):
    orden_id = ingresada(cliente, BATERIA)
    ok(_checkin(cliente, orden_id, "FALLA"))
    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)

    orden = ok(
        cliente.post(
            f"/api/orders/{orden_id}/deliver",
            json={"usuario_id": RECEPCION, "checkin": False, **RECEPTOR},
        )
    )

    assert orden["estado_workflow"] == "ENTREGADA"
    assert _registros(orden) == [("FALLA", False, None)]
    assert orden["garantia"]["dias"] == 30


def test_m1_entrega_de_un_cliente_anterior_no_pasa_a_no_ok_sin_causa(
    cliente,
):
    orden_id = ingresada(cliente, BATERIA)
    ok(_checkin(cliente, orden_id, "OK"))
    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)

    respuesta = cliente.post(
        f"/api/orders/{orden_id}/deliver",
        json={
            "usuario_id": RECEPCION,
            "checkin": False,
            "checkin_motivo": MOTIVO,
            **RECEPTOR,
        },
    )

    invalido(respuesta)
    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["estado_workflow"] != "ENTREGADA"
    assert _registros(orden) == [("OK", True, None)]


def test_m1_alta_de_un_cliente_anterior(cliente):
    """El cuerpo del alta del frontend anterior: ``checkin`` con
    ``realizado`` y sin garantia por trabajo."""
    sin_checkin = ok(
        cliente.post(
            "/api/orders",
            json=_cuerpo(trabajos=[{"tipo_reparacion_id": BATERIA}]),
        )
    )
    assert sin_checkin["modelo_garantia"] == "POR_ORDEN"
    assert sin_checkin["garantia"]["pendiente"] is True

    # Con «realizado» y sin resultado no se crea la Orden: ni verdadero se
    # interpreta como OK (se pide actualizar la pagina).
    antes = len(ok(cliente.get("/api/orders")))
    for realizado in (True, False):
        respuesta = cliente.post(
            "/api/orders",
            json=_cuerpo(
                trabajos=[{"tipo_reparacion_id": BATERIA}],
                checkin={"realizado": realizado},
            ),
        )
        assert "resultado" in invalido(respuesta)
    assert len(ok(cliente.get("/api/orders"))) == antes


# --- M2: RT interno ----------------------------------------------------------


def test_m2_una_orden_rt_interna_no_se_ajusta(cliente):
    orden_id = _crear_orden_rt(cliente)
    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["garantia"]["dias"] == 0
    codigos = [codigo for codigo, _ in complementarias(orden)]
    assert "AJUSTAR_GARANTIA_ORDEN" not in codigos
    assert "AJUSTAR_GARANTIA" not in codigos

    respuesta = _ajustar(cliente, orden_id, 180)

    conflicto(respuesta)
    assert "interna RT" in respuesta.text
    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["garantia"]["dias"] == 0
    assert orden["garantia"]["ajustes"] == []


# --- M3: copia para el backend anterior --------------------------------------


@pytest.mark.parametrize("dias", [200, 0])
def test_m3_con_ajuste_el_backend_anterior_recalcula_lo_mismo(cliente, dias):
    orden_id = ingresada(cliente, BATERIA)
    ok(_checkin(cliente, orden_id, "OK"))

    ok(_ajustar(cliente, orden_id, dias))

    contexto = cliente.app.state.contexto
    orden = contexto.ordenes.obtener(orden_id)
    (detalle,) = orden.reparaciones_detail
    assert (
        detalle.garantia_dias,
        detalle.garantia_dias_sugerida,
        detalle.garantia_con_checkin,
        detalle.garantia_sin_checkin,
    ) == (dias, dias, dias, dias)
    # El backend anterior no conoce la garantia de la Orden: recalcula el
    # trabajo con el check-in (OK y NO OK) y obtiene los mismos dias.
    anterior = orden.model_copy(
        update={
            "modelo_garantia": ModeloGarantia.POR_DETALLE,
            "garantia": None,
        },
        deep=True,
    )
    for realizado in (True, False):
        anterior.recepcion.datos.checkin = realizado
        recalculada = reaplicar_garantia_sugerida(anterior)
        assert recalculada.reparaciones_detail[0].garantia_dias == dias


# --- M4: vuelta atras y nuevo despliegue -------------------------------------


def _como_el_backend_anterior(cliente, orden_id, cambio) -> None:
    """Escribe la Orden como el backend anterior: no conoce el modelo ni la
    garantia de la Orden (el almacenamiento los conserva tal cual) y aplica
    sus reglas por trabajo."""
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


def _checkin_del_anterior(realizado):
    def cambio(orden, usuario, fecha):
        return registrar_checkin_de_entrega(
            orden, realizado=realizado, usuario=usuario, fecha=fecha
        )

    return cambio


def test_m4_un_checkin_del_backend_anterior_no_define_la_garantia(cliente):
    orden_id = ingresada(cliente, BATERIA)
    _como_el_backend_anterior(cliente, orden_id, _checkin_del_anterior(False))
    guardada = cliente.app.state.contexto.ordenes.obtener(orden_id)
    assert guardada.garantia.dias is None  # tal como lo dejo

    # Al leerla sigue a definir: el registro sin resultado no se interpreta.
    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["garantia"]["pendiente"] is True
    assert orden["garantia"]["dias"] is None
    assert orden["garantia"]["dias_sugeridos"] is None
    assert _registros(orden) == [(None, False, None)]

    # La entrega pide el resultado.
    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)
    respuesta = cliente.post(
        f"/api/orders/{orden_id}/deliver",
        json={"usuario_id": RECEPCION, **RECEPTOR},
    )
    assert "sin resultado" in conflicto(respuesta)

    # Con el resultado en la misma entrega (misma lectura de «realizado»:
    # no es una correccion) se entrega con su plazo.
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
    assert _registros(orden) == [(None, False, None), ("FALLA", False, None)]
    assert orden["garantia"]["dias"] == 30
    (entrega,) = del_tipo(cliente, orden_id, "COMPROBANTE_ENTREGA")
    assert entrega["contenido"]["garantia_orden"]["dias"] == 30
    assert entrega["contenido"]["resultado_checkin"] == "FALLA"


def test_m4_ajuste_y_trabajo_del_backend_anterior_pasan_a_la_orden(
    cliente, reloj
):
    orden_id = ingresada(cliente, BATERIA)
    ok(_checkin(cliente, orden_id, "OK"))
    reloj.avanzar(minutes=5)

    def ajuste_y_trabajo(orden, usuario, fecha):
        orden = ajustar_garantia_detalle(
            orden,
            detalle_id="DET-001",
            dias=200,
            motivo=MOTIVO_ANTERIOR,
            usuario=usuario,
            fecha=fecha,
        )
        # Un trabajo agregado con los plazos de su Tipo.
        agregado = orden.reparaciones_detail[0].model_copy(
            update={
                "id": "DET-002",
                "garantia_dias": 90,
                "garantia_dias_sugerida": 90,
                "garantia_con_checkin": 90,
                "garantia_sin_checkin": 30,
                "ajustes_garantia": [],
            },
            deep=True,
        )
        orden.reparaciones_detail.append(agregado)
        return orden

    _como_el_backend_anterior(cliente, orden_id, ajuste_y_trabajo)

    for _ in range(2):  # leerla dos veces no duplica nada
        orden = ok(cliente.get(f"/api/orders/{orden_id}"))
        assert orden["garantia"]["dias"] == 200
        (ajuste,) = orden["garantia"]["ajustes"]
        assert (ajuste["dias_anteriores"], ajuste["dias_nuevos"]) == (90, 200)
        assert ajuste["motivo"] == MOTIVO_ANTERIOR
        assert _copias(orden) == {200}

    # Un cambio con el backend nuevo: el ajuste no se pisa y queda guardado.
    reloj.avanzar(minutes=5)
    orden = ok(_checkin(cliente, orden_id, "FALLA", motivo=MOTIVO))
    assert orden["garantia"]["dias"] == 200
    assert orden["garantia"]["dias_sugeridos"] == 30
    guardada = cliente.app.state.contexto.ordenes.obtener(orden_id)
    assert guardada.garantia.dias == 200
    assert len(guardada.garantia.ajustes) == 1
    assert {
        (d.id, d.garantia_dias, d.garantia_con_checkin, d.garantia_sin_checkin)
        for d in guardada.reparaciones_detail
    } == {("DET-001", 200, 200, 200), ("DET-002", 200, 200, 200)}


def test_m4_nunca_se_entrega_con_la_garantia_a_definir(cliente, monkeypatch):
    """Aunque no se reconciliara (p. ej. una lectura que no pasa por
    ``normalizar``), la entrega exige la garantia definida."""
    orden_id = ingresada(cliente, BATERIA)
    _como_el_backend_anterior(cliente, orden_id, _checkin_del_anterior(True))
    monkeypatch.setattr(garantia_orden, "normalizar", lambda orden, *_: orden)
    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)

    respuesta = cliente.post(
        f"/api/orders/{orden_id}/deliver",
        json={"usuario_id": RECEPCION, **RECEPTOR},
    )

    assert "sin resultado" in conflicto(respuesta)


def test_m4_una_orden_por_detalle_no_se_toca():
    class _Orden:
        modelo_garantia = ModeloGarantia.POR_DETALLE
        garantia = None

    orden = _Orden()
    assert garantia_orden.normalizar(orden) is orden


# --- B1: textos de la Garantia RMA -------------------------------------------


def test_b1_garantia_rma_sin_referencia_no_se_define_por_checkin():
    assert (
        texto_garantia_orden(
            GarantiaOrdenEnDocumento(pendiente=True, rma=True)
        )
        == "Sin garantía de referencia"
    )
    assert (
        texto_garantia_orden(GarantiaOrdenEnDocumento(pendiente=True))
        == "Garantía a definir según check-in"
    )
    assert texto_garantia_orden(
        GarantiaOrdenEnDocumento(
            pendiente=False, dias=0, vence=date(2027, 3, 1), rma=True
        )
    ) == "Hasta el 01/03/2027 (vencimiento de la garantía original)"


# --- B5: parametros con digitos no ASCII -------------------------------------


@pytest.mark.parametrize("valor", ["²", "٣٠", "１２"])
def test_b5_parametro_de_garantia_con_digitos_no_ascii(cliente, valor):
    """``str.isdigit`` los acepta e ``int`` falla con alguno: antes era un
    500. Ahora es el rechazo funcional de siempre. (En el modo JSON la
    configuracion es de solo lectura: se prueba el servicio.)"""
    contexto = cliente.app.state.contexto
    usuario = contexto.catalogos.obtener_usuario(ADMINISTRADOR)
    with pytest.raises(PrecondicionInvalidaError, match="cantidad entera"):
        cambio_de_parametro(
            "GARANTIA_CHECKIN_OK_DIAS",
            "90",
            valor,
            usuario=usuario,
            fecha=contexto.ahora(),
        )
    cambio = cambio_de_parametro(
        "GARANTIA_CHECKIN_OK_DIAS",
        "90",
        " 0120 ",
        usuario=usuario,
        fecha=contexto.ahora(),
    )
    assert cambio.valor_nuevo == "120"
