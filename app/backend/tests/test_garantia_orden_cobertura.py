"""Cobertura del modelo nuevo (POR_ORDEN) para las pruebas anteriores que
pasaron al modelo por trabajo (revision independiente del 16/12/2026).

- Permisos del check-in: 403 sin el permiso; Administracion lo registra.
- Correccion del check-in en la entrega: sin motivo 422, con motivo se
  entrega.
- Garantia de la Orden en el alta: valida, sin motivo (422) y fuera de
  rango (422); alta completa con precio manual, sena, resultado y
  comprobante.
- Los parametros se copian al crear la Orden: cambiarlos despues no altera
  una Orden ya creada.
- Vencimiento exacto: dia local de la entrega mas los dias.
"""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.application import ingreso
from app.core.config import Settings
from app.domain.garantia import ParametrosGarantia
from app.main import create_app
from tests.fixtures.api_salidas import (
    ADMINISTRADOR,
    BATERIA,
    COORDINADOR,
    PANTALLA,
    RECEPCION,
    TECNICO,
    invalido,
    ok,
    sembrar,
    sin_permiso,
)
from tests.fixtures.custodia import RECEPTOR
from tests.fixtures.ingreso_inicial import del_tipo, ingresada
from tests.test_documentos_custodia_entrega import INICIO, Reloj
from tests.test_garantia_checkin import _lista, _notificar_y_pagar
from tests.test_uat_entrega2_alta import _alta, _precio_configurado

MOTIVO = "Se probo de nuevo con otro cargador."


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


def _checkin(cliente, orden_id, resultado, usuario=RECEPCION, motivo=None):
    return cliente.post(
        f"/api/orders/{orden_id}/checkin",
        json={"usuario_id": usuario, "resultado": resultado, "motivo": motivo},
    )


# --- Permisos del check-in ---------------------------------------------------


@pytest.mark.parametrize("usuario", [TECNICO, COORDINADOR])
def test_checkin_sin_permiso_es_403(cliente, usuario):
    orden_id = ingresada(cliente, BATERIA)

    sin_permiso(_checkin(cliente, orden_id, "OK", usuario=usuario))

    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["recepcion"]["registros_checkin"] == []
    assert orden["garantia"]["pendiente"] is True


def test_administracion_registra_el_checkin(cliente):
    orden_id = ingresada(cliente, BATERIA)

    orden = ok(_checkin(cliente, orden_id, "OK", usuario=ADMINISTRADOR))

    (registro,) = orden["recepcion"]["registros_checkin"]
    assert (registro["resultado"], registro["usuario_id"]) == (
        "OK",
        ADMINISTRADOR,
    )
    assert orden["garantia"]["dias"] == 90


# --- Correccion en la entrega ------------------------------------------------


def test_corregir_el_checkin_en_la_entrega_exige_motivo(cliente):
    orden_id = ingresada(cliente, BATERIA)
    ok(_checkin(cliente, orden_id, "OK"))
    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)
    entrega = {
        "usuario_id": RECEPCION,
        "checkin_resultado": "FALLA",
        **RECEPTOR,
    }

    respuesta = cliente.post(f"/api/orders/{orden_id}/deliver", json=entrega)

    assert "motivo" in invalido(respuesta)
    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["estado_workflow"] != "ENTREGADA"
    assert [
        r["resultado"] for r in orden["recepcion"]["registros_checkin"]
    ] == ["OK"]

    orden = ok(
        cliente.post(
            f"/api/orders/{orden_id}/deliver",
            json={**entrega, "checkin_motivo": MOTIVO},
        )
    )
    registros = orden["recepcion"]["registros_checkin"]
    assert [(r["resultado"], r["motivo"]) for r in registros] == [
        ("OK", None),
        ("FALLA", MOTIVO),
    ]
    assert orden["garantia"]["dias"] == 30
    # Corregir no es registrar el que faltaba: no hay 269.
    assert "PROC-REP-269" not in [p["process_id"] for p in orden["historial"]]


# --- Alta --------------------------------------------------------------------


def test_alta_con_garantia_de_la_orden_valida(cliente):
    orden = ok(
        _alta(
            cliente,
            trabajos=[{"tipo_reparacion_id": BATERIA}],
            checkin={"resultado": "OK"},
            garantia={"dias": 180, "motivo": "Acuerdo comercial."},
        )
    )

    assert orden["modelo_garantia"] == "POR_ORDEN"
    assert orden["garantia"]["dias"] == 180
    assert orden["garantia"]["dias_sugeridos"] == 90
    (ajuste,) = orden["garantia"]["ajustes"]
    assert (ajuste["dias_nuevos"], ajuste["motivo"]) == (
        180,
        "Acuerdo comercial.",
    )
    assert {d["garantia_dias"] for d in orden["reparaciones_detail"]} == {180}


@pytest.mark.parametrize(
    ("garantia", "codigo"),
    [
        ({"dias": 180, "motivo": "   "}, "DATOS_INVALIDOS"),
        ({"dias": 180}, "DATOS_INVALIDOS"),
        ({"dias": 731, "motivo": "Acuerdo."}, "REQUEST_INVALIDO"),
        ({"dias": -1, "motivo": "Acuerdo."}, "REQUEST_INVALIDO"),
    ],
    ids=["motivo-en-blanco", "sin-motivo", "731", "negativo"],
)
def test_alta_con_garantia_invalida_no_crea_nada(cliente, garantia, codigo):
    respuesta = _alta(
        cliente,
        trabajos=[{"tipo_reparacion_id": BATERIA}],
        checkin={"resultado": "OK"},
        garantia=garantia,
    )

    invalido(respuesta, codigo)
    # La numeracion no avanzo: no quedo ninguna Orden.
    assert ok(_alta(cliente))["id"].endswith("0001")


def test_precio_sin_motivo_no_crea_nada(cliente):
    """El precio distinto del configurado sin motivo sigue siendo 409 (no
    es una accion de garantia) tambien en una Orden nueva."""
    respuesta = _alta(
        cliente, trabajos=[{"tipo_reparacion_id": BATERIA, "precio": "1"}]
    )

    assert respuesta.status_code == 409, respuesta.text
    error = respuesta.json()["error"]
    assert error["codigo"] == "PRECONDICION_INVALIDA"
    assert "motivo" in error["mensaje"].lower()
    assert ok(_alta(cliente))["id"].endswith("0001")


def test_alta_completa_por_orden(cliente):
    configurado = _precio_configurado(cliente, BATERIA)
    acordado = configurado - Decimal("500")

    orden = ok(
        _alta(
            cliente,
            trabajos=[
                {
                    "tipo_reparacion_id": BATERIA,
                    "precio": str(acordado),
                    "precio_motivo": "Promocion del local.",
                },
                {"tipo_reparacion_id": PANTALLA},
            ],
            checkin={"resultado": "OK", "observaciones": "Enciende."},
            sena={"monto": "1000", "metodo": "EFECTIVO"},
        )
    )

    bateria, pantalla = orden["reparaciones_detail"]
    assert Decimal(bateria["precio"]) == acordado
    # Una garantia para la Orden; cada trabajo, su copia.
    assert orden["garantia"]["dias"] == 90
    assert (bateria["garantia_dias"], pantalla["garantia_dias"]) == (90, 90)
    assert orden["recepcion"]["confirmacion"] is not None
    (registro,) = orden["recepcion"]["registros_checkin"]
    assert (registro["resultado"], registro["observaciones"]) == (
        "OK",
        "Enciende.",
    )
    (ingreso_doc,) = del_tipo(cliente, orden["id"], "COMPROBANTE_INGRESO")
    contenido = ingreso_doc["contenido"]
    assert contenido["garantia_orden"]["dias"] == 90
    assert contenido["resultado_checkin"] == "OK"
    assert Decimal(contenido["trabajos"][0]["precio"]) == acordado
    assert Decimal(contenido["pagado"]) == Decimal("1000")
    total = Decimal(contenido["total"])
    assert Decimal(contenido["saldo"]) == total - Decimal("1000")
    acciones = [paso["accion"] for paso in orden["historial"]]
    assert "MODIFICAR_PRECIO_TRABAJO" in acciones
    assert orden["prioridad"] == 4


# --- Parametros copiados al crear la Orden -----------------------------------


def test_cambiar_los_parametros_no_altera_una_orden_ya_creada(
    cliente, monkeypatch
):
    anterior = ingresada(cliente, BATERIA)
    monkeypatch.setattr(
        ingreso,
        "parametros_garantia",
        lambda contexto: ParametrosGarantia(dias_ok=120, dias_no_ok=45),
    )
    nueva = ingresada(cliente, BATERIA)

    orden_anterior = ok(_checkin(cliente, anterior, "OK"))
    orden_nueva = ok(_checkin(cliente, nueva, "OK"))

    assert (
        orden_anterior["garantia"]["dias_ok"],
        orden_anterior["garantia"]["dias_no_ok"],
        orden_anterior["garantia"]["dias"],
    ) == (90, 30, 90)
    assert (
        orden_nueva["garantia"]["dias_ok"],
        orden_nueva["garantia"]["dias_no_ok"],
        orden_nueva["garantia"]["dias"],
    ) == (120, 45, 120)


# --- Vencimiento exacto ------------------------------------------------------


@pytest.mark.parametrize(("resultado", "dias"), [("OK", 90), ("FALLA", 30)])
def test_vence_el_dia_local_de_la_entrega_mas_los_dias(
    cliente, reloj, resultado, dias
):
    orden_id = ingresada(cliente, BATERIA)
    _lista(cliente, orden_id, BATERIA)
    _notificar_y_pagar(cliente, orden_id)
    # 01:30 UTC del 2 de octubre: todavia 1 de octubre en el negocio.
    reloj.ahora = datetime(2026, 10, 2, 1, 30, tzinfo=timezone.utc)

    orden = ok(
        cliente.post(
            f"/api/orders/{orden_id}/deliver",
            json={
                "usuario_id": RECEPCION,
                "checkin_resultado": resultado,
                **RECEPTOR,
            },
        )
    )

    esperado = date(2026, 10, 1) + timedelta(days=dias)
    assert orden["garantia"]["vence"] == esperado.isoformat()
    (comprobante,) = del_tipo(cliente, orden_id, "COMPROBANTE_ENTREGA")
    assert comprobante["contenido"]["garantia_orden"]["vence"] == (
        esperado.isoformat()
    )
