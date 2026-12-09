"""Ajustes del UAT, entrega 1.1 (P-41): anulacion en un paso (REQ001.1) y
«Editar datos del equipo» (REQ005.1). «Ver solicitud» (REQ010.1) es solo
de la pantalla: ``frontend/tests/uat-entrega1-1.test.ts``."""

import pytest

from tests.fixtures.api_salidas import (
    BATERIA,
    COORDINADOR,
    RECEPCION,
    TECNICO,
    aprobar,
    archivo,
    cliente_http,
    conflicto,
    crear,
    definida,
    ejecutar,
    notificar_pagar_entregar,
    ok,
    tomada,
)
from tests.test_precio_por_modelo import (
    CON_PRECIO,
    SIN_PRECIO,
    _agregar,
    _crear,
    _ingreso,
    directorio,  # noqa: F401
)
from tests.test_precio_por_modelo import (  # noqa: F401
    cliente as cliente_por_modelo,
)

PREDETERMINADO = "CANC-CLIENTE"
NOMBRE = "Cliente confirma y luego cancela"
IMEI = "356789012345678"


@pytest.fixture
def cliente(tmp_path):
    with cliente_http(tmp_path) as test_client:
        yield test_client


def _orden(cliente, orden_id) -> dict:
    return ok(cliente.get(f"/api/orders/{orden_id}"))


def _anular(cliente, orden_id, motivo="", codigo=PREDETERMINADO):
    return cliente.post(
        f"/api/orders/{orden_id}/cancel",
        json={
            "usuario_id": RECEPCION,
            "motivo": motivo,
            "motivo_codigo": codigo,
            "solicitada_por": "CLIENTE",
        },
    )


def _editar(
    cliente, orden_id, usuario=RECEPCION, motivo="Mal cargado.", **equipo
):
    datos = {"marca": "Apple", "modelo": "iPhone 15", **equipo}
    confirmado = datos.pop("confirmado", False)
    return cliente.put(
        f"/api/orders/{orden_id}/equipment",
        json={
            "usuario_id": usuario,
            "equipo": datos,
            "motivo": motivo,
            "confirmado": confirmado,
        },
    )


def _acciones(orden) -> set[str]:
    return {a["codigo"] for a in orden["acciones_custodia"]}


# --- REQ001.1 ----------------------------------------------------------------


def test_el_motivo_predeterminado_va_primero_y_no_exige_descripcion(cliente):
    motivos = ok(cliente.get("/api/catalogs/reasons?tipo=CANCELACION"))
    primero = motivos[0]
    assert primero["codigo"] == PREDETERMINADO
    assert primero["nombre"] == NOMBRE
    assert primero["activo"] is True
    assert primero["requiere_descripcion"] is False
    # Los demas motivos siguen.
    assert "CANC-OTRO" in {m["codigo"] for m in motivos}


def test_anular_con_el_motivo_sin_observaciones_lo_registra(cliente):
    orden_id = definida(cliente, BATERIA)

    orden = ok(_anular(cliente, orden_id))

    assert orden["estado_workflow"] == "CANCELADA"
    assert any(NOMBRE in (p["observacion"] or "") for p in orden["historial"])
    reporte = ok(
        cliente.get(
            "/api/reports/operational", params={"usuario_id": COORDINADOR}
        )
    )
    fila = next(
        a for a in reporte["ordenes_anuladas"] if a["orden_id"] == orden_id
    )
    assert fila["motivo"] == NOMBRE
    assert fila["solicitada_por"] == "CLIENTE"


def test_anular_con_observaciones_las_agrega_al_motivo(cliente):
    orden_id = definida(cliente, BATERIA)
    ok(_anular(cliente, orden_id, motivo="  Lo pensó mejor.  "))
    reporte = ok(
        cliente.get(
            "/api/reports/operational", params={"usuario_id": COORDINADOR}
        )
    )
    fila = next(
        a for a in reporte["ordenes_anuladas"] if a["orden_id"] == orden_id
    )
    assert fila["motivo"] == f"{NOMBRE}: Lo pensó mejor."


def test_otro_sigue_exigiendo_descripcion(cliente):
    orden_id = definida(cliente, BATERIA)
    conflicto(_anular(cliente, orden_id, codigo="CANC-OTRO"))
    assert _orden(cliente, orden_id)["estado_workflow"] != "CANCELADA"


# --- REQ005.1 ----------------------------------------------------------------


def test_editar_el_equipo_con_la_recepcion_confirmada(cliente, tmp_path):
    orden_id = definida(cliente, BATERIA)
    tomada(cliente, orden_id)
    antes = _orden(cliente, orden_id)
    assert antes["custodia"]["estado"] == "EN_CUSTODIA"
    assert "EDITAR_DATOS_EQUIPO" in _acciones(antes)
    # REGISTRAR_DATOS_RECEPCION ya no se ofrece: la recepcion se confirmo.
    assert "REGISTRAR_DATOS_RECEPCION" not in _acciones(antes)

    orden = ok(
        _editar(
            cliente,
            orden_id,
            imei=IMEI,
            numero_serie="SN-1",
            color="Negro",
        )
    )

    equipo = orden["equipo"]
    assert (equipo["marca"], equipo["modelo"]) == ("Apple", "iPhone 15")
    assert (equipo["imei"], equipo["numero_serie"]) == (IMEI, "SN-1")
    assert equipo["color"] == "Negro"
    assert equipo["id"] == antes["equipo"]["id"]
    assert equipo["falla_reportada"] == antes["equipo"]["falla_reportada"]
    version = orden["recepcion"]["versiones_anteriores"][-1]
    assert version["motivo"] == "Mal cargado."
    assert version["reemplazado_por"] == RECEPCION
    assert version["reemplazado_en"]
    assert version["equipo"]["modelo"] == "iPhone 14"
    assert {
        (c["campo"], c["anterior"], c["nuevo"]) for c in version["cambios"]
    } == {
        ("equipo.modelo", "iPhone 14", "iPhone 15"),
        ("equipo.imei", None, IMEI),
        ("equipo.numero_serie", None, "SN-1"),
        ("equipo.color", None, "Negro"),
    }
    paso = orden["historial"][-1]
    assert paso["accion"] == "EDITAR_DATOS_EQUIPO"
    assert paso["usuario_id"] == RECEPCION
    assert "equipo.modelo: iPhone 14 -> iPhone 15" in paso["observacion"]
    # P1-18: el IMEI no va en el historial.
    assert IMEI not in paso["observacion"]
    # Los comprobantes emitidos no cambian; el estado del proceso tampoco.
    assert orden["documentos_emitidos"] == antes["documentos_emitidos"]
    assert orden["estado_workflow"] == antes["estado_workflow"]
    assert orden["current_process"] == antes["current_process"]

    # Sin cambios no registra nada.
    guardado = archivo(tmp_path, orden_id)
    ok(
        _editar(
            cliente,
            orden_id,
            imei=IMEI,
            numero_serie="SN-1",
            color="Negro",
        )
    )
    assert archivo(tmp_path, orden_id) == guardado


def test_editar_el_equipo_valida_y_respeta_permisos(cliente, tmp_path):
    orden_id = definida(cliente, BATERIA)
    antes = archivo(tmp_path, orden_id)
    conflicto(_editar(cliente, orden_id, usuario=TECNICO))
    conflicto(_editar(cliente, orden_id, motivo="  "))
    assert _editar(cliente, orden_id, modelo=" ").status_code in (409, 422)
    conflicto(_editar(cliente, orden_id, imei="00" + "1" * 13))
    assert archivo(tmp_path, orden_id) == antes
    # Coordinacion RMA y Administracion tambien pueden.
    ok(_editar(cliente, orden_id, usuario=COORDINADOR))


def test_un_imei_de_otro_equipo_pide_confirmacion(cliente):
    primera, segunda = crear(cliente), crear(cliente)
    ok(_editar(cliente, primera, imei=IMEI))

    conflicto(_editar(cliente, segunda, imei=IMEI), "CONFIRMACION_REQUERIDA")
    assert _orden(cliente, segunda)["equipo"]["imei"] is None

    orden = ok(_editar(cliente, segunda, imei=IMEI, confirmado=True))
    assert orden["equipo"]["imei"] == IMEI
    assert orden["equipo"]["id"] != _orden(cliente, primera)["equipo"]["id"]
    assert "sin vincular" in orden["historial"][-1]["observacion"]


def test_despues_de_la_entrega_no_se_edita(cliente):
    orden_id = definida(cliente, BATERIA)
    tomada(cliente, orden_id)
    ejecutar(cliente, orden_id)
    ok(aprobar(cliente, orden_id, "DET-001"))
    entregada = notificar_pagar_entregar(cliente, orden_id)
    assert "EDITAR_DATOS_EQUIPO" not in _acciones(entregada)
    assert _editar(cliente, orden_id).status_code == 409


def test_otro_modelo_redetermina_lo_pendiente_de_autorizar(
    cliente_por_modelo,  # noqa: F811
):
    http = cliente_por_modelo
    orden_id = ok(_crear(http, CON_PRECIO))["id"]
    ok(_agregar(http, orden_id))
    (detalle,) = _orden(http, orden_id)["reparaciones_detail"]
    assert detalle["precio"] == "60000"

    orden = ok(
        http.put(
            f"/api/orders/{orden_id}/equipment",
            json={
                "usuario_id": RECEPCION,
                "equipo": {"modelo_tecnico_id": SIN_PRECIO},
                "motivo": "Era otro modelo.",
            },
        )
    )

    (detalle,) = orden["reparaciones_detail"]
    assert detalle["origen_precio"] == "PENDIENTE"
    assert detalle["modelo_equipo_id"] == SIN_PRECIO
    assert orden["equipo"]["modelo_tecnico_id"] == SIN_PRECIO
    # Queda informado en el historial, despues de la edicion.
    acciones = [p["accion"] for p in orden["historial"]]
    assert acciones[-2:] == [
        "EDITAR_DATOS_EQUIPO",
        "REDETERMINAR_PRECIO_POR_CAMBIO_DE_MODELO",
    ]


def test_lo_autorizado_conserva_su_precio(cliente_por_modelo):  # noqa: F811
    http = cliente_por_modelo
    orden_id = ok(_crear(http, CON_PRECIO))["id"]
    ok(_agregar(http, orden_id))
    ok(_ingreso(http, orden_id))

    orden = ok(
        http.put(
            f"/api/orders/{orden_id}/equipment",
            json={
                "usuario_id": RECEPCION,
                "equipo": {"modelo_tecnico_id": SIN_PRECIO},
                "motivo": "Era otro modelo.",
            },
        )
    )

    (detalle,) = orden["reparaciones_detail"]
    assert (detalle["precio"], detalle["origen_precio"]) == (
        "60000",
        "CATALOGO_MODELO",
    )
    assert orden["equipo"]["modelo_tecnico_id"] == SIN_PRECIO
    # La pantalla lo marca «Precio de otro modelo».
    assert detalle["precio_de_otro_modelo"] is True
