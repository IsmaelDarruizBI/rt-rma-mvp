"""Indicador informativo «Es una garantia» (REQ024, P-53, DEC-AJ-100).

Una marca de la Orden, sin efecto operativo: no cambia el Origen, los
precios, los pagos, las autorizaciones, la garantia, los estados ni la
factibilidad, y no lleva numero ni fecha de venta. Se marca al crear la
Orden o despues, con el permiso de corregir el ingreso
(``INGRESO_CORREGIR``); en una Orden entregada, dentro de la edicion
administrativa (REQ023), donde alcanza ``ORDEN_ENTREGADA_EDITAR``
(DEC-AJ-99: ``INGRESO_CORREGIR`` esta en ``PERMISOS_DEL_OVERRIDE``; fuera
de esa edicion no amplia nada). Cada cambio queda en el historial
(ACC-REP-023, la accion de los datos de la recepcion).

Una Orden de Garantia RMA es una garantia por su Origen
(``OrdenReparacion.indicador_garantia``): no se marca ni se desmarca.
"""

from datetime import datetime

from app.domain.models import OrdenReparacion, OrigenOrden, Usuario

from . import permisos
from .autorizacion import validar_actor
from .custodia import ACCION_DATOS_RECEPCION
from .exceptions import PrecondicionInvalidaError
from .workflow import registrar_accion_funcional

ACCION_INDICADOR_GARANTIA = "MARCAR_INDICADOR_GARANTIA"


def texto_indicador(valor: bool) -> str:
    return "Sí" if valor else "No"


def cambiar_indicador_garantia(
    orden: OrdenReparacion,
    *,
    es_garantia: bool,
    usuario: Usuario,
    fecha: datetime,
    motivo: str | None = None,
) -> OrdenReparacion:
    """Marca o desmarca «Es una garantia» y lo deja en el historial."""
    validar_actor(usuario, permisos.INGRESO_CORREGIR)
    if orden.origen is OrigenOrden.RMA_GARANTIA_REPARACION:
        raise PrecondicionInvalidaError(
            "Una Orden de Garantía RMA es una garantía por su origen: el "
            "indicador no se modifica."
        )
    if orden.es_garantia == es_garantia:
        raise PrecondicionInvalidaError(
            "El indicador «Es una garantía» ya tiene ese valor."
        )
    nueva = orden.model_copy(deep=True)
    nueva.es_garantia = es_garantia
    nueva.updated_at = fecha
    observacion = (
        "Indicador «Es una garantía»: "
        f"{texto_indicador(orden.es_garantia)} -> "
        f"{texto_indicador(es_garantia)}"
    )
    motivo = (motivo or "").strip()
    if motivo:
        observacion += f". Motivo: {motivo.rstrip('.')}"
    return registrar_accion_funcional(
        nueva,
        accion_id=ACCION_DATOS_RECEPCION,
        accion=ACCION_INDICADOR_GARANTIA,
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=observacion,
    )
