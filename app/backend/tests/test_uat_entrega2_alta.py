"""Entrega 2 del UAT, D5 (REQ007, DEC-AJ-83): el alta en una sola pantalla.

``POST /api/orders`` con ``ingreso_completo`` crea la Orden con sus
reparaciones (precio y garantia de la configuracion, editables con
motivo), el check-in, la sena y la Orden de Recepcion emitida, en una sola
operacion: si algo falla no queda nada. Sin reparaciones, la Orden queda
recibida para el diagnostico tecnico. Sin ``ingreso_completo``, el alta de
siempre.
"""

from decimal import Decimal

import pytest

from tests.fixtures.api_salidas import (
    BATERIA,
    PANTALLA,
    RECEPCION,
    TECNICO,
    cliente_http,
    conflicto,
    ok,
)
from tests.fixtures.ingreso_inicial import del_tipo


@pytest.fixture
def cliente(tmp_path):
    with cliente_http(tmp_path) as test_client:
        yield test_client


def _cuerpo(usuario=RECEPCION, **extra) -> dict:
    return {
        "usuario_id": usuario,
        "cliente": {"nombre_apellido": "Ana Gomez", "telefono": "341-555"},
        "equipo": {
            "marca": "Apple",
            "modelo": "iPhone 14",
            "falla_reportada": "La bateria dura poco.",
            "imei": "356789012345678",
        },
        "recepcion": {
            "estado_fisico": "Pantalla con un rayon leve.",
            "observaciones": "Sin funda.",
            "funcionalidades_verificadas": True,
        },
        "ingreso_completo": True,
        **extra,
    }


def _alta(cliente, **extra):
    return cliente.post("/api/orders", json=_cuerpo(**extra))


def _precio_configurado(cliente, tipo) -> Decimal:
    """El precio que pone la configuracion (un alta sin editarlo)."""
    orden = ok(_alta(cliente, trabajos=[{"tipo_reparacion_id": tipo}]))
    return Decimal(orden["reparaciones_detail"][0]["precio"])


# D-G15: Orden anterior a REQ015 (garantia por trabajo).
@pytest.mark.usefixtures("ordenes_por_detalle")
def test_alta_completa_con_reparaciones_checkin_y_sena(cliente):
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
                {
                    "tipo_reparacion_id": PANTALLA,
                    "garantia_dias": 180,
                    "garantia_motivo": "Pantalla original.",
                },
            ],
            checkin={"realizado": True, "observaciones": "Enciende."},
            sena={"monto": "1000", "metodo": "EFECTIVO"},
        )
    )

    bateria, pantalla = orden["reparaciones_detail"]
    assert Decimal(bateria["precio"]) == acordado
    assert bateria["garantia_dias"] == 90
    assert pantalla["garantia_dias"] == 180
    assert orden["recepcion"]["confirmacion"] is not None
    assert orden["recepcion"]["datos"]["checkin"] is True
    (ingreso,) = del_tipo(cliente, orden["id"], "COMPROBANTE_INGRESO")
    contenido = ingreso["contenido"]
    assert contenido["formato"] == "orden-recepcion-1"
    assert [t["garantia_dias"] for t in contenido["trabajos"]] == [90, 180]
    assert Decimal(contenido["trabajos"][0]["precio"]) == acordado
    assert Decimal(contenido["pagado"]) == Decimal("1000")
    total = Decimal(contenido["total"])
    assert Decimal(contenido["saldo"]) == total - Decimal("1000")
    # Cada paso, con su historial de siempre.
    acciones = [paso["accion"] for paso in orden["historial"]]
    assert "MODIFICAR_PRECIO_TRABAJO" in acciones
    # Entra a la cola como el ingreso de siempre.
    assert orden["prioridad"] == 4


def test_sin_reparaciones_queda_recibida_para_el_diagnostico(cliente):
    orden = ok(_alta(cliente, sena={"monto": "2000", "metodo": "EFECTIVO"}))

    assert orden["reparaciones_detail"] == []
    assert orden["estado_workflow"] == "REQUERIMIENTO"
    assert orden["recepcion"]["confirmacion"] is not None
    (recepcion,) = del_tipo(cliente, orden["id"], "COMPROBANTE_RECEPCION")
    assert recepcion["contenido"]["formato"] == "orden-recepcion-1"
    assert Decimal(recepcion["contenido"]["pagado"]) == Decimal("2000")
    assert del_tipo(cliente, orden["id"], "COMPROBANTE_INGRESO") == []
    pdf = cliente.get(
        f"/api/orders/{orden['id']}/documents/{recepcion['id']}/pdf"
    )
    assert pdf.status_code == 200, pdf.text
    assert b"Sin reparaciones definidas" in pdf.content


# D-G15: Orden anterior a REQ015 (garantia por trabajo).
@pytest.mark.usefixtures("ordenes_por_detalle")
@pytest.mark.parametrize(
    ("trabajo", "status", "codigo"),
    [
        (
            {"tipo_reparacion_id": BATERIA, "precio": "1"},
            409,
            "PRECONDICION_INVALIDA",
        ),
        # El ajuste de garantia sin motivo es un dato incompleto: 422
        # (decision del PO del 16/12/2026).
        (
            {"tipo_reparacion_id": BATERIA, "garantia_dias": 10},
            422,
            "DATOS_INVALIDOS",
        ),
    ],
    ids=["precio-sin-motivo", "garantia-sin-motivo"],
)
def test_un_cambio_sin_motivo_no_crea_nada(cliente, trabajo, status, codigo):
    respuesta = _alta(cliente, trabajos=[trabajo])

    assert respuesta.status_code == status, respuesta.text
    error = respuesta.json()["error"]
    assert error["codigo"] == codigo, error
    assert "motivo" in error["mensaje"].lower()
    # La numeracion no avanzo: no quedo ninguna Orden.
    orden = ok(_alta(cliente))
    assert orden["id"].endswith("0001")


def test_sena_con_un_medio_inexistente_no_crea_nada(cliente):
    respuesta = _alta(
        cliente,
        trabajos=[{"tipo_reparacion_id": BATERIA}],
        sena={"monto": "100", "metodo": "TRUEQUE"},
    )
    assert respuesta.status_code in (404, 409, 422), respuesta.text
    assert ok(_alta(cliente))["id"].endswith("0001")


def test_el_tecnico_no_da_de_alta(cliente):
    respuesta = _alta(cliente, usuario=TECNICO)
    assert respuesta.status_code in (403, 409), respuesta.text


def test_sin_ingreso_completo_el_alta_de_siempre(cliente):
    respuesta = cliente.post(
        "/api/orders",
        json=_cuerpo(
            ingreso_completo=False,
            trabajos=[{"tipo_reparacion_id": BATERIA}],
        ),
    )
    assert "ingreso_completo" in conflicto(respuesta)

    orden = ok(
        cliente.post("/api/orders", json=_cuerpo(ingreso_completo=False))
    )
    assert orden["reparaciones_detail"] == []
    assert orden["recepcion"]["confirmacion"] is None


def test_el_catalogo_informa_la_garantia_segun_el_checkin(cliente):
    """El alta muestra la garantia que aplica el backend (DEC-AJ-83)."""
    tipos = ok(cliente.get("/api/catalogs/repair-types"))
    bateria = next(t for t in tipos if t["id"] == BATERIA)
    assert bateria["garantia_con_checkin"] == 90
    assert bateria["garantia_sin_checkin"] == 30
