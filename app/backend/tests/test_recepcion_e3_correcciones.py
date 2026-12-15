"""Entrega 3 de Recepcion, REQ017 (DEC-AJ-90).

- F1: con la recepcion confirmada y hasta la entrega se corrigen la falla
  declarada, el estado fisico y las observaciones del ingreso, con motivo,
  una version con cada dato anterior y nuevo, y el paso en el historial.
- F5: si la Orden de Recepcion vigente muestra un dato ya corregido, la
  Orden lo informa y ofrece emitir una version nueva; la emitida no cambia.
"""

import pytest

from tests.fixtures.api_salidas import (
    BATERIA,
    COORDINADOR,
    RECEPCION,
    TECNICO,
    aprobar,
    archivo,
    cancelar_orden,
    cliente_http,
    conflicto,
    definida,
    ejecutar,
    notificar_pagar_entregar,
    ok,
    tomada,
)
from tests.test_imei_no_disponible import _registrar_imei
from tests.test_ingreso_sin_trabajos import _crear, _ingreso

ACCION = "CORREGIR_DATOS_INGRESO"


@pytest.fixture
def cliente(tmp_path):
    with cliente_http(tmp_path) as test_client:
        yield test_client


def _orden(cliente, orden_id) -> dict:
    return ok(cliente.get(f"/api/orders/{orden_id}"))


def _corregir(
    cliente, orden_id, usuario=RECEPCION, motivo="Mal cargado.", **datos
):
    return cliente.put(
        f"/api/orders/{orden_id}/reception/correction",
        json={"usuario_id": usuario, "motivo": motivo, **datos},
    )


def _acciones(orden) -> set[str]:
    return {a["codigo"] for a in orden["acciones_custodia"]}


def _emitir(cliente, orden_id, motivo="Correccion del ingreso"):
    return cliente.post(
        f"/api/orders/{orden_id}/documents/reception-receipt",
        json={"usuario_id": RECEPCION, "motivo": motivo},
    )


def test_corrige_falla_y_observaciones_con_la_recepcion_confirmada(cliente):
    orden_id = definida(cliente, BATERIA)
    antes = _orden(cliente, orden_id)
    assert antes["custodia"]["estado"] == "EN_CUSTODIA"
    assert ACCION in _acciones(antes)
    assert antes["custodia"]["orden_recepcion_desactualizada"] == []
    falla_antes = antes["equipo"]["falla_reportada"]

    orden = ok(
        _corregir(
            cliente,
            orden_id,
            falla_reportada="No carga ni enciende",
            observaciones="Pantalla rayada en la esquina",
        )
    )

    assert orden["equipo"]["falla_reportada"] == "No carga ni enciende"
    assert orden["recepcion"]["datos"]["observaciones"] == (
        "Pantalla rayada en la esquina"
    )
    version = orden["recepcion"]["versiones_anteriores"][-1]
    assert version["motivo"] == "Mal cargado."
    assert version["reemplazado_por"] == RECEPCION
    assert version["reemplazado_en"]
    cambios = {
        (c["campo"], c["anterior"], c["nuevo"]) for c in version["cambios"]
    }
    assert (
        "equipo.falla_reportada",
        falla_antes,
        "No carga ni enciende",
    ) in cambios
    assert any(c[0] == "observaciones" for c in cambios)
    paso = orden["historial"][-1]
    assert paso["accion"] == ACCION
    assert paso["usuario_id"] == RECEPCION
    assert "Motivo: Mal cargado" in paso["observacion"]
    assert "No carga ni enciende" in paso["observacion"]
    # Lo demas no cambia: equipo, custodia, proceso y comprobantes.
    assert orden["equipo"]["modelo"] == antes["equipo"]["modelo"]
    assert orden["custodia"]["estado"] == "EN_CUSTODIA"
    assert (
        orden["recepcion"]["confirmacion"]
        == antes["recepcion"]["confirmacion"]
    )
    assert orden["estado_workflow"] == antes["estado_workflow"]
    assert orden["documentos_emitidos"] == antes["documentos_emitidos"]


def test_la_orden_de_recepcion_queda_desactualizada_y_se_reemite(cliente):
    orden_id = definida(cliente, BATERIA)
    antes = _orden(cliente, orden_id)
    emitidos_antes = antes["documentos_emitidos"]
    assert emitidos_antes, "la Orden definida ya tiene la Orden de Recepcion"

    orden = ok(_corregir(cliente, orden_id, falla_reportada="Otra falla"))

    desactualizada = orden["custodia"]["orden_recepcion_desactualizada"]
    assert desactualizada
    assert "EMITIR_COMPROBANTE_RECEPCION" in _acciones(orden)

    reemitida = ok(_emitir(cliente, orden_id))
    assert reemitida["custodia"]["orden_recepcion_desactualizada"] == []
    # La version anterior se conserva tal como se emitio.
    assert len(reemitida["documentos_emitidos"]) == len(emitidos_antes) + 1
    for documento in emitidos_antes:
        assert documento["id"] in {
            d["id"] for d in reemitida["documentos_emitidos"]
        }


def test_valida_y_respeta_permisos(cliente, tmp_path):
    orden_id = definida(cliente, BATERIA)
    guardado = archivo(tmp_path, orden_id)
    conflicto(
        _corregir(cliente, orden_id, usuario=TECNICO, falla_reportada="X")
    )
    conflicto(_corregir(cliente, orden_id, motivo="  ", falla_reportada="X"))
    # Cliente Externo sigue exigiendo la falla declarada.
    conflicto(_corregir(cliente, orden_id, falla_reportada="  "))
    assert archivo(tmp_path, orden_id) == guardado
    # Sin cambios no registra nada.
    actual = _orden(cliente, orden_id)
    ok(
        _corregir(
            cliente,
            orden_id,
            falla_reportada=actual["equipo"]["falla_reportada"],
        )
    )
    assert archivo(tmp_path, orden_id) == guardado
    # Coordinacion RMA tambien puede.
    ok(_corregir(cliente, orden_id, usuario=COORDINADOR, falla_reportada="Y"))


def test_despues_de_la_entrega_no_se_corrige(cliente):
    orden_id = definida(cliente, BATERIA)
    tomada(cliente, orden_id)
    ejecutar(cliente, orden_id)
    ok(aprobar(cliente, orden_id, "DET-001"))
    entregada = notificar_pagar_entregar(cliente, orden_id)
    assert ACCION not in _acciones(entregada)
    assert entregada["custodia"]["orden_recepcion_desactualizada"] == []
    assert (
        _corregir(cliente, orden_id, falla_reportada="Tarde").status_code
        == 409
    )


def test_corregir_el_cliente_tambien_desactualiza_la_orden_de_recepcion(
    cliente,
):
    orden_id = definida(cliente, BATERIA)
    antes = _orden(cliente, orden_id)
    orden = ok(
        cliente.put(
            f"/api/orders/{orden_id}/client",
            json={
                "usuario_id": RECEPCION,
                "nombre_apellido": "Nombre Corregido",
                "telefono": antes["cliente"]["telefono"],
                "email": antes["cliente"].get("email"),
            },
        )
    )
    assert (
        "datos del cliente"
        in orden["custodia"]["orden_recepcion_desactualizada"]
    )


def test_orden_cancelada_avisa_sin_ofrecer_una_version_que_no_se_emite(
    cliente,
):
    """Revision E3, hallazgo 1: sin trabajos autorizados vigentes la version
    nueva de la Orden de Recepcion se rechaza; no se ofrece."""
    orden_id = definida(cliente, BATERIA)
    ok(cancelar_orden(cliente, orden_id))
    orden = ok(_corregir(cliente, orden_id, falla_reportada="Otra falla"))
    assert orden["custodia"]["orden_recepcion_desactualizada"]
    assert "EMITIR_COMPROBANTE_RECEPCION" not in _acciones(orden)


def test_con_el_texto_unico_falla_y_observaciones_se_corrigen_juntas(
    cliente,
):
    """Revision E3, hallazgo 2 (DEC-UX-03)."""
    orden_id = ok(_crear(cliente, trabajo_inicial=BATERIA))["id"]
    ok(_ingreso(cliente, orden_id))
    orden = ok(_corregir(cliente, orden_id, observaciones="Solo esto"))
    assert orden["equipo"]["falla_reportada"] == "Solo esto"
    assert orden["recepcion"]["datos"]["observaciones"] == "Solo esto"
    assert "mismo texto" in conflicto(
        _corregir(
            cliente, orden_id, falla_reportada="Uno", observaciones="Otro"
        )
    )


def test_registrar_el_imei_real_desactualiza_sin_obligar_a_reemitir(cliente):
    """PO, 15/12/2026: la Orden de Recepcion emitida con «IMEI no
    disponible» queda desactualizada al registrar el IMEI real. Se avisa;
    el documento emitido no cambia y la version nueva no es obligatoria."""
    orden_id = ok(
        _crear(cliente, imei_no_disponible=True, trabajo_inicial=BATERIA)
    )["id"]
    antes = ok(_ingreso(cliente, orden_id))
    assert antes["custodia"]["orden_recepcion_desactualizada"] == []
    orden = ok(_registrar_imei(cliente, orden_id))
    assert orden["custodia"]["orden_recepcion_desactualizada"] == [
        "datos del equipo"
    ]
    # Se ofrece la version nueva, pero nada la exige: el documento emitido
    # sigue igual y la Orden sigue su curso.
    assert "EMITIR_COMPROBANTE_RECEPCION" in _acciones(orden)
    assert orden["documentos_emitidos"] == antes["documentos_emitidos"]


def test_una_orden_anterior_sin_datos_en_el_documento_no_avisa(
    cliente, tmp_path
):
    """PO, 15/12/2026: un documento emitido sin un dato (una Orden
    anterior) y completado sin una correccion registrada no es una
    modificacion posterior. Con la correccion registrada, si avisa."""
    from app.services import cambios_sin_reflejar_en_orden_de_recepcion
    from tests.fixtures.api_salidas import repo_ordenes

    orden_id = definida(cliente, BATERIA)
    orden = repo_ordenes(tmp_path).obtener(orden_id)
    documento = orden.documentos.emitidos[-1]
    # Como se emitian antes: sin estado fisico ni observaciones, y con el
    # cliente tal como se habia cargado entonces.
    documento.contenido.estado_fisico = None
    documento.contenido.observaciones = None
    documento.contenido.cliente.telefono = "0000000000"
    assert cambios_sin_reflejar_en_orden_de_recepcion(orden) == []

    ok(_corregir(cliente, orden_id, estado_fisico="Golpe en el marco"))
    corregida = repo_ordenes(tmp_path).obtener(orden_id)
    corregida.documentos.emitidos[-1] = documento
    assert cambios_sin_reflejar_en_orden_de_recepcion(corregida) == [
        "estado fisico"
    ]
