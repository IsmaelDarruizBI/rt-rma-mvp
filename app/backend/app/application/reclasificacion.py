"""REQ025 (P-54, DEC-AJ-101): reclasificar una Orden de Garantia RMA como
Cliente Externo. Una sola transaccion: ``orden_para_modificar`` carga la
Orden en su seccion critica y la guarda una vez; si algo falla no queda
nada (ni la cancelacion de los trabajos ni el cambio de origen)."""

from app.domain.models import OrdenReparacion
from app.services.exceptions import PrecondicionInvalidaError
from app.services.identificadores import nuevo_id
from app.services.reclasificacion import (
    reclasificacion_habilitada,
    reclasificar_orden,
)

from .contexto import ApplicationContext
from .modificacion import orden_para_modificar


class ReclasificacionDesactivadaError(PrecondicionInvalidaError):
    """La reclasificacion esta desactivada (contingencia, 409)."""

    codigo = "RECLASIFICACION_DESACTIVADA"


def reclasificar_como_cliente_externo(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    motivo: str | None = None,
) -> OrdenReparacion:
    if not reclasificacion_habilitada():
        raise ReclasificacionDesactivadaError(
            "La reclasificacion de Ordenes esta desactivada."
        )
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    with orden_para_modificar(contexto, orden_id) as orden:
        orden = reclasificar_orden(
            orden,
            reclasificacion_id=nuevo_id("REC"),
            usuario=usuario,
            fecha=fecha,
            motivo=motivo,
        )
        contexto.ordenes.guardar(orden)
    return orden
