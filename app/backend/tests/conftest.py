"""Fixtures compartidas por los tests del dominio."""

import pytest

from app.domain.models import OrdenReparacion
from app.services import reparaciones
from tests.fixtures.hp_rep_001 import construir_orden_hp_rep_001


@pytest.fixture
def orden_hp_rep_001() -> OrdenReparacion:
    """Orden en el estado final del escenario HP-REP-001."""
    return construir_orden_hp_rep_001()


@pytest.fixture(autouse=True)
def diagnostico_anterior_a_la_evaluacion(request, monkeypatch):
    """BR-REP-035 (evaluacion tecnica) llego despues de estos tests.

    Sin la marca ``v14_evaluacion``, los Detalles se crean sin
    ``origen_diagnostico``: es como el producto trata los datos
    anteriores a la evaluacion (no la exigen). Los tests de la evaluacion
    llevan la marca y ejercitan el recorrido V1.4 completo
    (181 -> 182 -> 183 -> 184 -> 182 -> 174).
    """
    if request.node.get_closest_marker("v14_evaluacion"):
        return
    original = reparaciones._detalle_con_snapshot

    def sin_origen(*args, **kwargs):
        detalle = original(*args, **kwargs)
        detalle.origen_diagnostico = None
        return detalle

    monkeypatch.setattr(reparaciones, "_detalle_con_snapshot", sin_origen)


@pytest.fixture
def comprobante_autorizacion_historico(monkeypatch):
    """DEC-AJ-84: el comprobante de autorizacion ya no se emite. Las
    pruebas de sus reglas (que siguen vigentes para los emitidos) lo
    vuelven a habilitar para armar esos documentos."""
    from app.application import documentos

    monkeypatch.setattr(documentos, "EMISION_COMPROBANTE_AUTORIZACION", True)


@pytest.fixture
def ordenes_por_detalle(monkeypatch):
    """REQ015 (DEC-AJ-93, D-G15): las Ordenes se crean con el modelo
    anterior, la garantia por trabajo (POR_DETALLE), como las que ya
    existen al desplegar. Lo usan las pruebas de ese modelo, que sigue
    vigente para ellas."""
    from app.application import ingreso

    monkeypatch.setattr(ingreso, "parametros_garantia", lambda contexto: None)


@pytest.fixture(params=["POR_DETALLE", "POR_ORDEN"])
def modelo_garantia(request, monkeypatch) -> str:
    """Corre la prueba con los dos modelos de garantia (D-G15): las
    Ordenes anteriores (POR_DETALLE) y las nuevas (POR_ORDEN). Para los
    recorridos que no tratan la garantia salvo en algun control."""
    if request.param == "POR_DETALLE":
        from app.application import ingreso

        monkeypatch.setattr(
            ingreso, "parametros_garantia", lambda contexto: None
        )
    return request.param


@pytest.fixture
def autorizacion_anterior_a_dec_aj_98(monkeypatch):
    """DEC-AJ-98 (P-50): las Ordenes nuevas de Cliente Externo ya no esperan
    la decision del cliente (todo trabajo con precio queda autorizado al
    definirse). Las pruebas del circuito de la decision (autorizar,
    rechazar, desistir, el comprobante de autorizacion), que sigue vigente
    para las Ordenes anteriores con trabajos que la esperan, crean las
    Ordenes con la regla anterior (DEC-AJ-23 y DEC-AJ-97), como las que ya
    existen al desplegar."""
    from dataclasses import replace

    from app.domain import politicas
    from app.domain.models import OrigenOrden

    anterior = replace(
        politicas._POLITICAS[OrigenOrden.CLIENTE_EXTERNO],
        autoriza_trabajos_al_definirse=False,
    )
    monkeypatch.setitem(
        politicas._POLITICAS, OrigenOrden.CLIENTE_EXTERNO, anterior
    )
    # La app que arme el test vuelve a leer el ajuste al crearse
    # (``create_app``, contingencia RMA_AUTORIZACION_AUTOMATICA).
    monkeypatch.setenv("RMA_AUTORIZACION_AUTOMATICA", "false")
