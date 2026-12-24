"""Ajustes del UAT, entrega 1: anular la Orden (REQ001), Historial
(REQ003), datos del cliente (REQ005) y precio de un trabajo (REQ011)."""

from decimal import Decimal

import pytest

from app.services import permisos
from app.services.inventario import reservas_activas
from tests.fixtures.api_salidas import (
    ADMINISTRADOR,
    BATERIA,
    COORDINADOR,
    MOTIVO,
    PANTALLA,
    RECEPCION,
    TECNICO,
    aprobar,
    archivo,
    autorizar_todo,
    cancelar_orden,
    cerrar_ejecucion,
    cliente_http,
    conflicto,
    crear,
    definida,
    detalle,
    devolver,
    ejecutar,
    iniciar,
    notificar_pagar_entregar,
    ok,
    repo_ordenes,
    stock,
    tomada,
)

DNI = "30111222"


@pytest.fixture
def cliente(tmp_path):
    with cliente_http(tmp_path) as test_client:
        yield test_client


def _orden(cliente, orden_id) -> dict:
    return ok(cliente.get(f"/api/orders/{orden_id}"))


def anular(cliente, orden_id, quien="CLIENTE", usuario=RECEPCION):
    return cliente.post(
        f"/api/orders/{orden_id}/cancel",
        json={
            "usuario_id": usuario,
            "motivo": MOTIVO,
            "solicitada_por": quien,
        },
    )


def pagar(cliente, orden_id, monto):
    return ok(
        cliente.post(
            f"/api/orders/{orden_id}/payments",
            json={
                "usuario_id": RECEPCION,
                "monto": monto,
                "metodo": "EFECTIVO",
            },
        )
    )


def reintegrar(cliente, orden_id, pago_id, monto):
    return ok(
        cliente.post(
            f"/api/orders/{orden_id}/refunds",
            json={
                "usuario_id": RECEPCION,
                "pago_id": pago_id,
                "monto": monto,
                "medio": "EFECTIVO",
                "motivo": "Anulada.",
            },
        )
    )


def precio(
    cliente,
    orden_id,
    valor,
    *,
    motivo="Acuerdo con el cliente.",
    canal=None,
    usuario=RECEPCION,
    detalle_id="DET-001",
):
    return cliente.post(
        f"/api/orders/{orden_id}/details/{detalle_id}/price-change",
        json={
            "usuario_id": usuario,
            "precio": valor,
            "motivo": motivo,
            "canal_aceptacion": canal,
        },
    )


def editar(cliente, orden_id, usuario=RECEPCION, **datos):
    return cliente.put(
        f"/api/orders/{orden_id}/client",
        json={
            "usuario_id": usuario,
            "nombre_apellido": "Ana Corregida",
            "telefono": "341-9",
            "email": "ana@example.com",
            **datos,
        },
    )


def alta(cliente, **datos):
    return cliente.post(
        "/api/orders",
        json={
            "usuario_id": RECEPCION,
            "cliente": {
                "nombre_apellido": "Ana",
                "telefono": "341-1",
                "dni": DNI,
                **datos,
            },
            "equipo": {
                "marca": "Apple",
                "modelo": "iPhone 14",
                "falla_reportada": "No carga.",
            },
        },
    )


def _en_bandejas(cliente, ruta, usuario) -> dict[str, set[str]]:
    datos = ok(
        cliente.get(f"/api/work/{ruta}", params={"usuario_id": usuario})
    )
    return {
        b["codigo"]: {i["orden"]["id"] for i in b["ordenes"]}
        for b in datos["bandejas"]
    }


# --- REQ001 ------------------------------------------------------------------


def test_anular_sale_del_taller_y_se_cierra_al_devolver(cliente):
    orden_id = definida(cliente, BATERIA, PANTALLA)
    tomada(cliente, orden_id)

    orden = ok(anular(cliente, orden_id))

    assert orden["estado_workflow"] == "CANCELADA"
    assert orden["cerrada"] is False
    assert {d["estado"] for d in orden["reparaciones_detail"]} == {"CANCELADO"}
    assert all(
        d["cancelacion"]["origen"] == "DESISTIMIENTO_CLIENTE"
        and d["cancelacion"]["motivo"] == MOTIVO
        and d["cancelacion"]["usuario_id"] == RECEPCION
        for d in orden["reparaciones_detail"]
    )
    taller = _en_bandejas(cliente, "workshop", TECNICO)
    assert all(orden_id not in ids for ids in taller.values())
    for usuario in (TECNICO, COORDINADOR):
        bandejas = _en_bandejas(cliente, "inbox", usuario)
        assert all(orden_id not in ids for ids in bandejas.values())
    recepcion = _en_bandejas(cliente, "inbox", RECEPCION)
    assert [b for b, ids in recepcion.items() if orden_id in ids] == [
        "DEVOLUCION_EQUIPO"
    ]

    orden = ok(devolver(cliente, orden_id))
    assert orden["cerrada"] is True
    assert orden["estado_workflow"] == "CANCELADA"
    recepcion = _en_bandejas(cliente, "inbox", RECEPCION)
    assert all(orden_id not in ids for ids in recepcion.values())


@pytest.mark.parametrize("dinero_primero", [True, False])
def test_anular_con_anticipo_se_cierra_con_equipo_y_dinero(
    cliente, dinero_primero
):
    orden_id = definida(cliente, BATERIA)
    pago_id = pagar(cliente, orden_id, "10000")["pagos"][-1]["id"]
    ok(anular(cliente, orden_id))
    recepcion = _en_bandejas(cliente, "inbox", RECEPCION)
    assert any(orden_id in ids for ids in recepcion.values())

    pasos = [
        lambda: reintegrar(cliente, orden_id, pago_id, "10000"),
        lambda: ok(devolver(cliente, orden_id)),
    ]
    if not dinero_primero:
        pasos.reverse()
    assert pasos[0]()["cerrada"] is False
    recepcion = _en_bandejas(cliente, "inbox", RECEPCION)
    assert any(orden_id in ids for ids in recepcion.values())
    orden = pasos[1]()
    assert orden["cerrada"] is True
    assert len(orden["pagos"]) == 1


def test_anular_despues_de_interrumpir_libera_la_reserva(cliente, tmp_path):
    orden_id = definida(cliente, BATERIA)
    tomada(cliente, orden_id)
    ejecucion = iniciar(cliente, orden_id)
    antes = archivo(tmp_path, orden_id)
    assert "Ejecucion activa" in conflicto(anular(cliente, orden_id))
    assert archivo(tmp_path, orden_id) == antes

    ok(
        cerrar_ejecucion(
            cliente, orden_id, ejecucion, accion="interrupt", cantidad=None
        )
    )
    orden = repo_ordenes(tmp_path).obtener(orden_id)
    movimientos = len(orden.movimientos_insumo)
    disponible = stock(tmp_path)
    ok(anular(cliente, orden_id))
    orden = repo_ordenes(tmp_path).obtener(orden_id)
    assert not reservas_activas(orden.movimientos_insumo)
    assert len(orden.movimientos_insumo) == movimientos
    assert stock(tmp_path) == disponible


def test_anular_exige_rol_y_un_cliente_si_la_pide_el_cliente(cliente):
    orden_id = definida(cliente, BATERIA)
    conflicto(anular(cliente, orden_id, usuario=TECNICO))
    rt = ok(
        cliente.post(
            "/api/orders/rt-interno",
            json={
                "usuario_id": RECEPCION,
                "equipo": {
                    "marca": "Apple",
                    "modelo": "iPhone 13",
                    "falla_reportada": "No enciende.",
                },
                "referencia_rt": "RT-0001",
            },
        )
    )["id"]
    assert "cliente" in conflicto(anular(cliente, rt, "CLIENTE"))
    ok(anular(cliente, rt, "INTERNA"))


def test_reporte_distingue_quien_pidio_la_anulacion(cliente):
    del_cliente, interna = definida(cliente), definida(cliente)
    sin_dato = definida(cliente)
    ok(anular(cliente, del_cliente, "CLIENTE"))
    ok(anular(cliente, interna, "INTERNA"))
    ok(cancelar_orden(cliente, sin_dato))

    reporte = ok(
        cliente.get(
            "/api/reports/operational", params={"usuario_id": COORDINADOR}
        )
    )

    assert reporte["cancelaciones"] == {
        "ordenes_pedidas_por_el_cliente": 1,
        "ordenes_internas": 1,
        "ordenes_sin_clasificar": 1,
        "trabajos_cancelados_por_el_cliente": 1,
    }
    fila = next(
        a for a in reporte["ordenes_anuladas"] if a["orden_id"] == del_cliente
    )
    assert fila["solicitada_por"] == "CLIENTE"
    assert fila["motivo"] == MOTIVO
    assert fila["usuario_id"] == RECEPCION
    assert fila["fecha"]
    sin_clasificar = next(
        a for a in reporte["ordenes_anuladas"] if a["orden_id"] == sin_dato
    )
    assert sin_clasificar["solicitada_por"] is None


# --- REQ003 ------------------------------------------------------------------


def test_recepcion_no_consulta_el_historial_en_pantalla():
    roles = {r.value for r in permisos.HISTORIAL_ORDEN_CONSULTAR}
    assert roles == {"TECNICO", "COORDINADOR_RMA", "ADMINISTRADOR"}


# --- REQ005 ------------------------------------------------------------------


def test_editar_el_cliente_de_una_orden_abierta(cliente, tmp_path):
    orden_id = ok(alta(cliente))["id"]

    orden = ok(editar(cliente, orden_id, email=" ana@example.com "))

    assert orden["cliente"]["nombre_apellido"] == "Ana Corregida"
    assert orden["cliente"]["telefono"] == "341-9"
    assert orden["cliente"]["email"] == "ana@example.com"
    assert orden["cliente"]["dni"] == DNI
    paso = orden["historial"][-1]
    assert paso["referencia_id"] == "ACC-REP-087"
    assert paso["usuario_id"] == RECEPCION
    assert "341-1 -> 341-9" in paso["observacion"]
    antes = archivo(tmp_path, orden_id)
    ok(editar(cliente, orden_id))  # sin cambios no registra nada
    assert archivo(tmp_path, orden_id) == antes


def test_editar_el_cliente_valida_y_respeta_permisos(cliente, tmp_path):
    orden_id = ok(alta(cliente))["id"]
    antes = archivo(tmp_path, orden_id)
    conflicto(editar(cliente, orden_id, usuario=TECNICO))
    for malo in (
        {"nombre_apellido": " "},
        {"telefono": " "},
        {"email": "sin-arroba"},
    ):
        assert editar(cliente, orden_id, **malo).status_code in (409, 422)
    assert archivo(tmp_path, orden_id) == antes
    # El DNI no se edita.
    assert editar(cliente, orden_id, dni="1").status_code in (200, 422)
    assert _orden(cliente, orden_id)["cliente"]["dni"] == DNI


def test_editar_en_ejecucion_y_anulada(cliente):
    orden_id = definida(cliente, BATERIA)
    tomada(cliente, orden_id)
    iniciar(cliente, orden_id)
    assert ok(editar(cliente, orden_id))["cliente"]["telefono"] == "341-9"
    anulada = crear(cliente)
    ok(anular(cliente, anulada))
    assert ok(editar(cliente, anulada))["cliente"]["telefono"] == "341-9"


def test_reutilizar_un_cliente_sin_email_no_lo_borra(cliente):
    primera = ok(alta(cliente, email="ana@example.com"))

    segunda = ok(alta(cliente, id=primera["cliente"]["id"]))

    assert segunda["cliente"]["id"] == primera["cliente"]["id"]
    assert segunda["cliente"]["email"] == "ana@example.com"


# --- REQ011 ------------------------------------------------------------------


def test_recepcion_modifica_el_precio_y_queda_registrado(cliente):
    orden_id = definida(cliente, BATERIA)

    orden = ok(precio(cliente, orden_id, "90000", canal="WHATSAPP"))

    trabajo = detalle(orden, "DET-001")
    assert Decimal(trabajo["precio"]) == Decimal("90000")
    assert trabajo["estado_autorizacion"] == "AUTORIZADO"
    assert Decimal(orden["resumen"]["total"]) == Decimal("90000")
    paso = next(
        p
        for p in reversed(orden["historial"])
        if p["accion"] == "MODIFICAR_PRECIO_TRABAJO"
    )
    assert paso["usuario_id"] == RECEPCION and paso["fecha"]
    assert "80000 -> 90000" in paso["observacion"]
    assert "Acuerdo con el cliente." in paso["observacion"]


@pytest.mark.usefixtures("autorizacion_anterior_a_dec_aj_98")
def test_sin_aceptacion_el_trabajo_sin_empezar_espera_al_cliente(cliente):
    orden_id = definida(cliente, BATERIA)

    orden = ok(precio(cliente, orden_id, "90000"))

    assert detalle(orden, "DET-001")["estado_autorizacion"] == "PENDIENTE"
    orden = autorizar_todo(cliente, orden_id)
    assert detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"
    tomada(cliente, orden_id)
    ejecutar(cliente, orden_id)


def test_en_ejecucion_terminado_y_con_pagos(cliente):
    orden_id = definida(cliente, BATERIA)
    tomada(cliente, orden_id)
    ejecutar(cliente, orden_id)
    ok(precio(cliente, orden_id, "85000"))
    ok(aprobar(cliente, orden_id, "DET-001"))
    pagar(cliente, orden_id, "85000")

    # Sube: aparece un saldo y no se entrega hasta cobrarlo.
    orden = ok(precio(cliente, orden_id, "95000", canal="WHATSAPP"))
    assert Decimal(orden["resumen"]["saldo"]) == Decimal("10000")
    assert len(orden["pagos"]) == 1
    # Baja: queda dinero a favor del cliente.
    orden = ok(precio(cliente, orden_id, "80000", canal="WHATSAPP"))
    assert Decimal(orden["resumen"]["credito_a_favor"]) == Decimal("5000")
    assert detalle(orden, "DET-001")["estado"] == "COMPLETO"


def test_en_ejecucion_no_la_detiene(cliente):
    orden_id = definida(cliente, BATERIA)
    tomada(cliente, orden_id)
    iniciar(cliente, orden_id)
    orden = ok(precio(cliente, orden_id, "85000"))
    assert detalle(orden, "DET-001")["estado"] == "EN_PROGRESO"


def test_la_aceptacion_se_registra_despues(cliente):
    orden_id = definida(cliente, BATERIA)
    tomada(cliente, orden_id)
    ejecutar(cliente, orden_id)
    orden = ok(precio(cliente, orden_id, "90000"))
    antes = detalle(orden, "DET-001")
    assert antes["estado_autorizacion"] == "SIN_DECISION"
    conflicto(precio(cliente, orden_id, "90000"))

    orden = ok(precio(cliente, orden_id, "90000", canal="WHATSAPP"))

    despues = detalle(orden, "DET-001")
    assert despues["estado_autorizacion"] == "AUTORIZADO"
    assert despues["version_definicion"] == antes["version_definicion"]
    assert despues["estado"] == "COMPLETO"


def test_precio_rechazos(cliente, tmp_path):
    orden_id = definida(cliente, BATERIA)
    antes = archivo(tmp_path, orden_id)
    conflicto(precio(cliente, orden_id, "90000", usuario=TECNICO))
    conflicto(precio(cliente, orden_id, "80000"))
    assert precio(cliente, orden_id, "90000", motivo=" ").status_code >= 400
    assert precio(cliente, orden_id, "-1").status_code >= 400
    assert archivo(tmp_path, orden_id) == antes
    for usuario in (COORDINADOR, ADMINISTRADOR):
        valor = "81000" if usuario == COORDINADOR else "82000"
        ok(precio(cliente, orden_id, valor, canal="WHATSAPP", usuario=usuario))


def test_precio_no_cambia_entregada_ni_anulada(cliente):
    entregada = definida(cliente, BATERIA)
    tomada(cliente, entregada)
    ejecutar(cliente, entregada)
    ok(aprobar(cliente, entregada, "DET-001"))
    notificar_pagar_entregar(cliente, entregada)
    conflicto(precio(cliente, entregada, "1"), "ORDEN_CERRADA")
    anulada = definida(cliente, BATERIA)
    ok(anular(cliente, anulada))
    conflicto(precio(cliente, anulada, "1"))


def test_descuento_fijo_no_supera_el_precio_nuevo(cliente, tmp_path):
    orden_id = definida(cliente, BATERIA)
    ok(
        cliente.post(
            f"/api/orders/{orden_id}/discount",
            json={
                "usuario_id": ADMINISTRADOR,
                "tipo": "IMPORTE",
                "valor": "50000",
                "motivo": "Promo.",
            },
        )
    )
    antes = archivo(tmp_path, orden_id)
    conflicto(precio(cliente, orden_id, "40000", canal="WHATSAPP"))
    assert archivo(tmp_path, orden_id) == antes


def test_circuito_economico_completo_al_modificar_el_precio(cliente):
    """Aprobacion de la entrega 1: la aceptacion anterior no vale para el
    importe nuevo, Recepcion la registra despues, los pagos no se tocan,
    el saldo se recalcula, el dinero a favor sale por el reintegro de
    siempre y no se pierde historial ni documentos."""
    orden_id = definida(cliente, BATERIA)
    orden = _orden(cliente, orden_id)
    assert detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"
    tomada(cliente, orden_id)
    ejecutar(cliente, orden_id)
    ok(aprobar(cliente, orden_id, "DET-001"))
    pago = pagar(cliente, orden_id, "80000")["pagos"][0]
    historial_previo = _orden(cliente, orden_id)["historial"]

    # Sube sin aceptacion: la del precio anterior no se traslada.
    orden = ok(precio(cliente, orden_id, "95000"))
    assert detalle(orden, "DET-001")["estado_autorizacion"] == "SIN_DECISION"
    assert Decimal(orden["resumen"]["saldo"]) == Decimal("15000")
    assert orden["pagos"] == [pago]

    # Recepcion registra despues la aceptacion del cliente.
    orden = ok(precio(cliente, orden_id, "95000", canal="WHATSAPP"))
    assert detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"

    # Baja: el dinero a favor queda visible y se reintegra como siempre.
    orden = ok(precio(cliente, orden_id, "70000", canal="WHATSAPP"))
    assert Decimal(orden["resumen"]["credito_a_favor"]) == Decimal("10000")
    # El saldo negativo es como el sistema ya expresa el dinero a favor.
    assert Decimal(orden["resumen"]["saldo"]) == Decimal("-10000")
    assert orden["pagos"] == [pago]
    orden = reintegrar(cliente, orden_id, pago["id"], "10000")
    assert Decimal(orden["resumen"]["credito_a_favor"]) == Decimal("0")
    assert Decimal(orden["resumen"]["saldo"]) == Decimal("0")

    notificar_pagar_entregar(cliente, orden_id)
    final = _orden(cliente, orden_id)
    # Nada del historial anterior se pierde; cada cambio queda registrado.
    assert final["historial"][: len(historial_previo)] == historial_previo
    cambios = [
        p for p in final["historial"]
        if p["accion"] == "MODIFICAR_PRECIO_TRABAJO"
    ]
    assert [c["usuario_id"] for c in cambios] == [RECEPCION] * 2
    assert any(
        p["accion"] == "ACEPTACION_PRECIO_TRABAJO" for p in final["historial"]
    )
    assert final["documentos"]["comprobante_recepcion"]["generado"] is True
    assert final["pagos"][0]["id"] == pago["id"]
    assert Decimal(final["pagos"][0]["monto"]) == Decimal("80000")
