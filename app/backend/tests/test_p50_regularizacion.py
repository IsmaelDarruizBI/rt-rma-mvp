"""P-50 (DEC-AJ-98, opcion B): regularizacion de las Ordenes abiertas que
esperan la decision del cliente. Vista previa sin cambios, aplicacion con
origen AUTOMATICA e idempotencia."""

import pytest

from app.application.regularizacion_autorizaciones import (
    regularizar_autorizaciones_pendientes,
)
from app.domain.politicas import configurar_autorizacion_automatica
from tests.fixtures import api_salidas as f


@pytest.fixture
def cliente(tmp_path, autorizacion_anterior_a_dec_aj_98):
    with f.cliente_http(tmp_path) as test_client:
        yield test_client


def test_vista_previa_aplicacion_e_idempotencia(cliente, tmp_path):
    # Orden anterior al corte: el trabajo del Taller espera al cliente.
    orden_id = f.definida(cliente, autorizar=False)
    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["reparaciones_detail"][0]["estado_autorizacion"] == (
        "PENDIENTE"
    )
    contexto = cliente.app.state.contexto
    antes = f.archivo(tmp_path, orden_id)

    previa = regularizar_autorizaciones_pendientes(
        contexto, usuario_id=f.ADMINISTRADOR
    )
    assert [o.orden_id for o in previa.ordenes] == [orden_id]
    assert previa.trabajos_con_precio == 1
    assert f.archivo(tmp_path, orden_id) == antes

    with pytest.raises(Exception):
        # Con la regla anterior activa no se regulariza.
        regularizar_autorizaciones_pendientes(
            contexto, usuario_id=f.ADMINISTRADOR, aplicar=True
        )

    configurar_autorizacion_automatica(True)
    aplicada = regularizar_autorizaciones_pendientes(
        contexto, usuario_id=f.ADMINISTRADOR, aplicar=True
    )
    assert aplicada.autorizados == {orden_id: ("DET-001",)}
    despues = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    detalle = despues["reparaciones_detail"][0]
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    assert detalle["autorizaciones"][-1]["origen"] == "AUTOMATICA"
    assert despues["estado_workflow"] != "EN_REVISION" or despues[
        "current_process"
    ] != "PROC-REP-129"

    repetida = regularizar_autorizaciones_pendientes(
        contexto, usuario_id=f.ADMINISTRADOR, aplicar=True
    )
    assert repetida.ordenes == []
    assert repetida.autorizados == {}
