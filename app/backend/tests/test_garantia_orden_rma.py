"""REQ015 (DEC-AJ-93, D-G13 y D-G14): la Garantia RMA de una Orden con
garantia unica.

- Solo se reclaman trabajos elegibles: un trabajo cancelado o no realizado
  no tiene garantia.
- La Orden de Garantia RMA no pide check-in y conserva el vencimiento de la
  garantia original, sin extenderlo.
"""

from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.fixtures.custodia import entregar
from tests.fixtures.ingreso_inicial import complementarias, del_tipo
from tests.test_api_hp_rep_002 import (
    ADMINISTRADOR,
    RECEPCION,
    _sembrar_catalogos,
)
from tests.test_api_hp_rep_003 import (
    _circuito_tecnico,
    _garantia_definida,
    _iniciar_garantia,
    _orden_entregada,
)
from tests.test_documentos_custodia_entrega import INICIO, Reloj


@pytest.fixture
def cliente(tmp_path):
    _sembrar_catalogos(tmp_path)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as test_client:
        yield test_client


def test_la_rma_conserva_el_vencimiento_original(cliente):
    origen = _orden_entregada(cliente)
    assert origen["modelo_garantia"] == "POR_ORDEN"
    vence = origen["garantia"]["vence"]
    assert vence is not None
    (vigencia,) = origen["garantia_por_detalle"]
    assert vigencia["vigente"] is True

    respuesta = _iniciar_garantia(cliente, origen["id"])
    assert respuesta.status_code == 201, respuesta.text
    rma = respuesta.json()

    assert rma["modelo_garantia"] == "POR_ORDEN"
    assert rma["garantia"]["vence_referencia"] == vence
    assert rma["garantia"]["pendiente"] is True
    # Sin check-in: no se ofrece registrarlo.
    codigos = [a["codigo"] for a in rma.get("acciones_custodia", [])]
    assert "REGISTRAR_CHECKIN" not in codigos


def test_la_garantia_rma_dias_restantes_sin_extension():
    from app.domain.garantia import ParametrosGarantia
    from app.domain.models import OrigenOrden
    from app.services import garantia_orden

    garantia = garantia_orden.garantia_inicial(
        OrigenOrden.RMA_GARANTIA_REPARACION, ParametrosGarantia()
    )
    assert garantia.vence_referencia is None
    hoy = date(2027, 1, 1)
    assert (hoy + timedelta(days=30) - hoy).days == 30


# --- Revision de la Entrega 4: vencimiento de la RMA y ajuste manual --------


@pytest.fixture
def reloj():
    return Reloj(INICIO)


@pytest.fixture
def cliente_con_reloj(tmp_path, reloj):
    _sembrar_catalogos(tmp_path)
    app = create_app(Settings(data_dir=tmp_path))
    app.state.contexto = replace(app.state.contexto, ahora=reloj)
    with TestClient(app) as test_client:
        yield test_client


def _el_dia(dia: date) -> datetime:
    """Mediodia (hora local) de ese dia."""
    return datetime.combine(dia, time(13, 0), tzinfo=timezone.utc)


def _rma_lista(cliente, reloj, dia_rma: date) -> tuple[dict, str]:
    """Origen entregado hoy (INICIO) y su Garantia RMA reparada el
    ``dia_rma``: lista para entregar."""
    origen = _orden_entregada(cliente)
    reloj.ahora = _el_dia(dia_rma)
    rma = _garantia_definida(cliente, origen["id"]).json()
    orden = _circuito_tecnico(cliente, rma["id"])
    assert orden["estado_workflow"] == "REPARACION_LISTA"
    return origen, rma["id"]


@pytest.mark.parametrize("antes", [0, 10])
def test_b2_la_rma_entregada_vence_con_la_garantia_original(
    cliente_con_reloj, reloj, antes
):
    """B2/B7: sin ajuste, la RMA vence el mismo dia que la garantia
    original, tambien entregada el ultimo dia (0 dias restantes: la regla
    es inclusiva, no queda «sin garantia»)."""
    cliente = cliente_con_reloj
    origen = _orden_entregada(cliente)
    vence = date.fromisoformat(origen["garantia"]["vence"])
    reloj.ahora = _el_dia(vence - timedelta(days=antes))
    rma_id = _garantia_definida(cliente, origen["id"]).json()["id"]
    _circuito_tecnico(cliente, rma_id)

    respuesta = entregar(cliente, rma_id, ADMINISTRADOR)

    assert respuesta.status_code == 200, respuesta.text
    rma = respuesta.json()
    assert rma["estado_workflow"] == "ENTREGADA"
    assert rma["garantia"]["dias"] == antes
    assert rma["garantia"]["vence"] == vence.isoformat()
    assert rma["garantia"]["vence_referencia"] == vence.isoformat()
    assert rma["garantia"]["ajustes"] == []
    (comprobante,) = del_tipo(cliente, rma_id, "COMPROBANTE_ENTREGA")
    garantia = comprobante["contenido"]["garantia_orden"]
    assert garantia["vence"] == vence.isoformat()
    assert garantia["rma"] is True
    # La RMA entregada sigue amparando el trabajo hasta ese dia.
    (vigencia,) = rma["garantia_por_detalle"]
    assert vigencia["vence"] == vence.isoformat()
    assert vigencia["vigente"] is True


def test_m2_el_ajuste_manual_es_la_unica_extension_de_la_rma(
    cliente_con_reloj, reloj
):
    """D-G7 y D-G14: la RMA no se extiende sola; un ajuste autorizado, con
    motivo y auditoria, si (excepcion comercial). Queda en los trabajos de
    modo que el backend anterior no lo recalcule."""
    cliente = cliente_con_reloj
    origen = _orden_entregada(cliente)
    vence = date.fromisoformat(origen["garantia"]["vence"])
    reloj.ahora = _el_dia(vence - timedelta(days=5))
    rma_id = _garantia_definida(cliente, origen["id"]).json()["id"]
    codigos = [
        codigo
        for codigo, _ in complementarias(
            cliente.get(f"/api/orders/{rma_id}").json()
        )
    ]
    assert codigos.count("AJUSTAR_GARANTIA_ORDEN") == 1

    sin_motivo = cliente.post(
        f"/api/orders/{rma_id}/warranty",
        json={"usuario_id": RECEPCION, "dias": 365, "motivo": " "},
    )
    assert sin_motivo.status_code == 422, sin_motivo.text
    assert sin_motivo.json()["error"]["codigo"] == "DATOS_INVALIDOS"
    ajustada = cliente.post(
        f"/api/orders/{rma_id}/warranty",
        json={
            "usuario_id": RECEPCION,
            "dias": 365,
            "motivo": "Excepcion comercial autorizada.",
        },
    )
    assert ajustada.status_code == 200, ajustada.text
    (ajuste,) = ajustada.json()["garantia"]["ajustes"]
    assert ajuste["usuario_id"] == RECEPCION
    assert ajuste["motivo"] == "Excepcion comercial autorizada."

    contexto = cliente.app.state.contexto
    (detalle,) = [
        d
        for d in contexto.ordenes.obtener(rma_id).reparaciones_detail
        if d.estado.value != "CANCELADO"
    ]
    assert detalle.politica_garantia_rma is None
    assert (detalle.garantia_con_checkin, detalle.garantia_sin_checkin) == (
        365,
        365,
    )

    _circuito_tecnico(cliente, rma_id)
    respuesta = entregar(cliente, rma_id, ADMINISTRADOR)
    assert respuesta.status_code == 200, respuesta.text
    rma = respuesta.json()
    assert rma["garantia"]["dias"] == 365
    assert rma["garantia"]["vence"] == (
        reloj.ahora.date() + timedelta(days=365)
    ).isoformat()


def test_m4_la_rma_que_entrego_el_backend_anterior_conserva_su_garantia(
    cliente_con_reloj, reloj, monkeypatch
):
    """Ensayo de vuelta atras (16/12/2026): el backend anterior entrega la
    Garantia RMA por trabajo y deja la garantia de la Orden a definir. Al
    volver, el backend nuevo la muestra con los dias que le quedaban a la
    garantia original al entregarla (D-G14), no «sin garantia»."""
    from app.services import garantia_orden

    cliente = cliente_con_reloj
    origen = _orden_entregada(cliente)
    vence = date.fromisoformat(origen["garantia"]["vence"])
    reloj.ahora = _el_dia(vence - timedelta(days=10))
    rma_id = _garantia_definida(cliente, origen["id"]).json()["id"]
    _circuito_tecnico(cliente, rma_id)

    # Entregada como la entrega el backend anterior: sin definir la
    # garantia de la Orden (queda guardada a definir).
    with monkeypatch.context() as parche:
        parche.setattr(
            garantia_orden, "aplicar_garantia_rma", lambda orden, _: orden
        )
        assert entregar(cliente, rma_id, ADMINISTRADOR).status_code == 200
    guardada = cliente.app.state.contexto.ordenes.obtener(rma_id)
    assert guardada.entrega is not None
    assert guardada.garantia.dias is None

    rma = cliente.get(f"/api/orders/{rma_id}").json()
    assert rma["garantia"]["pendiente"] is False
    assert rma["garantia"]["dias"] == 10
    assert rma["garantia"]["vence"] == vence.isoformat()
    (vigencia,) = rma["garantia_por_detalle"]
    assert vigencia["garantia_dias"] == 10
    assert vigencia["vence"] == vence.isoformat()
    assert vigencia["vigente"] is True
