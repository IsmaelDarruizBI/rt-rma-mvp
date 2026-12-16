"""Garantia: ajuste manual del plazo (MVP v2) y de la Orden (DEC-AJ-93).

ajustar_garantia         cambia el plazo definitivo de UN Detalle de una
                         Orden anterior a la garantia unica (POR_DETALLE),
                         con motivo (el sugerido se conserva)
ajustar_garantia_orden   cambia la garantia de una Orden POR_ORDEN, con
                         motivo; se copia a sus trabajos (D-G7)
"""

from app.domain.models import OrdenReparacion
from app.services import ajustar_garantia_de_orden, ajustar_garantia_detalle

from .contexto import ApplicationContext
from .modificacion import orden_para_modificar


def ajustar_garantia(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    detalle_id: str,
    usuario_id: str,
    dias: int,
    motivo: str,
) -> OrdenReparacion:
    """Cambia el plazo de garantia de un Detalle antes de la entrega."""
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        orden = ajustar_garantia_detalle(
            orden,
            detalle_id=detalle_id,
            dias=dias,
            motivo=motivo,
            usuario=usuario,
            fecha=fecha,
        )
        contexto.ordenes.guardar(orden)
    return orden


def ajustar_garantia_orden(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    dias: int,
    motivo: str,
) -> OrdenReparacion:
    """Cambia la garantia de la Orden antes de la entrega (D-G7)."""
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        orden = ajustar_garantia_de_orden(
            orden,
            dias=dias,
            motivo=motivo,
            usuario=usuario,
            fecha=fecha,
        )
        contexto.ordenes.guardar(orden)
    return orden
