"""Integracion de las Entregas 3 y 4: los dos avisos de Orden de Recepcion
desactualizada ofrecen la misma accion.

- REQ017 (F5, DEC-AJ-90): un dato del ingreso corregido despues de emitirla.
- D-G5 (DEC-AJ-93 y 94): en una Orden con garantia unica, la garantia o el
  resultado del check-in cambiaron despues de emitirla.

En los dos casos, con el comprobante de ingreso ya emitido, se ofrece emitir
una version nueva (a pedido, con motivo); la emitida no cambia.
"""

from tests.fixtures.api_salidas import BATERIA, RECEPCION, ok
from tests.fixtures.ingreso_inicial import del_tipo, ingresada
from tests.test_garantia_orden import _checkin, cliente, reloj  # noqa: F401

EMITIR = "EMITIR_COMPROBANTE_RECEPCION"


def _orden(cliente, orden_id) -> dict:  # noqa: F811
    return ok(cliente.get(f"/api/orders/{orden_id}"))


def _acciones(orden) -> set[str]:
    return {a["codigo"] for a in orden["acciones_custodia"]}


def test_sin_cambios_no_se_ofrece_otra_version(cliente):  # noqa: F811
    orden_id = ingresada(cliente, BATERIA)
    orden = _orden(cliente, orden_id)
    assert orden["garantia"]["documento_desactualizado"] is False
    assert orden["custodia"]["orden_recepcion_desactualizada"] == []
    assert EMITIR not in _acciones(orden)


def test_el_check_in_posterior_ofrece_la_version_nueva(cliente):  # noqa: F811
    orden_id = ingresada(cliente, BATERIA)
    (emitido,) = del_tipo(cliente, orden_id, "COMPROBANTE_INGRESO")

    orden = ok(_checkin(cliente, orden_id, "OK"))
    assert orden["garantia"]["documento_desactualizado"] is True
    # Ningun dato del ingreso cambio: el aviso de REQ017 sigue vacio.
    assert (
        _orden(cliente, orden_id)["custodia"]["orden_recepcion_desactualizada"]
        == []
    )
    assert EMITIR in _acciones(_orden(cliente, orden_id))

    reemitida = ok(
        cliente.post(
            f"/api/orders/{orden_id}/documents/reception-receipt",
            json={"usuario_id": RECEPCION, "motivo": "Check-in registrado"},
        )
    )
    assert reemitida["garantia"]["documento_desactualizado"] is False
    assert EMITIR not in _acciones(reemitida)
    versiones = del_tipo(cliente, orden_id, "COMPROBANTE_INGRESO")
    assert len(versiones) == 2
    # La version anterior se conserva tal como se emitio.
    assert versiones[0]["contenido"] == emitido["contenido"]
    assert versiones[-1]["contenido"]["resultado_checkin"] == "OK"
    assert versiones[-1]["contenido"]["garantia_orden"]["dias"] == 90
