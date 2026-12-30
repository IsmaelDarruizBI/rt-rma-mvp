"""REQ024 (P-53, DEC-AJ-100): «Es una garantia» desde la Orden.

Como los demas comandos, carga la Orden por ``orden_para_modificar``: con
la Orden abierta, o entregada solo dentro de la edicion administrativa
(REQ023, operacion ``MARCAR_INDICADOR_GARANTIA``).
"""

from app.domain.models import OrdenReparacion
from app.services.indicador_garantia import cambiar_indicador_garantia

from .contexto import ApplicationContext
from .modificacion import orden_para_modificar


def marcar_indicador_garantia(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    es_garantia: bool,
    motivo: str | None = None,
) -> OrdenReparacion:
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    with orden_para_modificar(contexto, orden_id) as orden:
        orden = cambiar_indicador_garantia(
            orden,
            es_garantia=es_garantia,
            usuario=usuario,
            fecha=fecha,
            motivo=motivo,
        )
        contexto.ordenes.guardar(orden)
    return orden
