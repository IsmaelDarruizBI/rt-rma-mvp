"""Reclasificacion de una Orden de Garantia RMA como Cliente Externo
(REQ025, P-54, DEC-AJ-101).

La revision tecnica concluye que el problema no esta cubierto por la
garantia. La MISMA Orden, con el mismo identificador, pasa a Cliente
Externo:

- cuando: con la revision tecnica realizada (PROC-REP-065) y antes de
  que empiece la ejecucion de cualquier trabajo: sin Ejecuciones (ni
  interrumpidas) ni trabajos realizados. La definicion puede estar
  abierta (EN_REVISION) o cerrada (HABILITADA o EN_COLA; D1 del PO,
  29/12/2026). Si un tecnico la tiene tomada, primero se libera con la
  liberacion de siempre (PROC-REP-213), que no es de Recepcion;
- que conserva: la referencia a la Orden original y a sus trabajos
  (``orden_origen_id``, ``detalles_origen_ids``, la vigencia evaluada al
  crearla), el historial, los documentos emitidos y la recepcion;
- trabajos: cancela los de garantia pendientes con el servicio de
  cancelacion de siempre (PROC-REP-300, ``cancelar_detalle``), que exige
  que no tengan Ejecucion ni reservas abiertas. Las reservas de insumos
  nacen solo al iniciar una Ejecucion (PROC-REP-185, y los repuestos de
  una Ejecucion en curso), asi que sin Ejecucion no hay reservas que
  liberar; una reserva abierta sin Ejecucion seria una inconsistencia del
  inventario y la reclasificacion se rechaza sin guardar nada. Los
  trabajos cobrables se agregan despues con las operaciones de siempre,
  ya con las reglas de Cliente Externo (autorizacion automatica,
  DEC-AJ-98, y precio pendiente admitido, P-50): con la definicion
  abierta, el tecnico desde la revision (PROC-REP-075) y despues cierra
  la definicion; con la definicion cerrada, Recepcion con «Agregar un
  trabajo» (VAL-07), que sigue a su factibilidad (PROC-REP-080). Mientras
  tanto la Orden no esta disponible para ejecutar: no se prioriza ni entra
  a la cola (PROC-REP-170 rechaza una Orden sin trabajos vigentes) ni se
  toma (PROC-REP-172 exige un Detalle trabajable); si ya estaba en cola,
  conserva el hito y su prioridad, y vuelve a poder tomarse cuando el
  trabajo nuevo supera su factibilidad (cierre del PO, 30/12/2026);
- garantia de la Orden: deja de tener el vencimiento de la garantia
  original como referencia y sigue la regla de Cliente Externo (a definir
  segun el check-in); un ajuste manual autorizado se conserva;
- indicador «Es una garantia» (REQ024): se desmarca siempre (D4 del PO,
  29/12/2026); el historial conserva el valor anterior;
- registro: ``ReclasificacionOrden`` (origen anterior y nuevo, usuario,
  fecha, motivo opcional, trabajos cancelados) y el paso ACC-REP-089 en el
  historial.

No crea Ordenes, movimientos ni ejecuciones. La transaccion es la del
comando: si algo falla, no se guarda nada.
"""

from datetime import datetime

from app.domain.models import (
    EstadoReparacionDetail,
    EstadoWorkflow,
    OrdenReparacion,
    OrigenOrden,
    ReclasificacionOrden,
    Usuario,
)

from . import garantia_orden, permisos
from .autorizacion import validar_actor
from .autorizacion_cliente import NODO_ESPERA_AUTORIZACION
from .cancelaciones import cancelar_detalle
from .exceptions import PrecondicionInvalidaError
from .indicador_garantia import texto_indicador
from .inventario import hay_reservas_activas
from .revisiones import finalizada_sin_reparacion, revision_tecnica_realizada
from .tomas import toma_activa
from .workflow import registrar_accion_funcional

ACCION_RECLASIFICACION = "ACC-REP-089"
ACCION_RECLASIFICAR_ORDEN = "RECLASIFICAR_ORDEN"
MOTIVO_CANCELACION = "Reclasificación de la Orden a cliente externo"
_EJECUTADOS = (
    EstadoReparacionDetail.EN_PROGRESO,
    EstadoReparacionDetail.COMPLETO,
)
# Sin Ejecucion: la definicion abierta (EN_REVISION) o cerrada, antes de
# iniciar (HABILITADA o EN_COLA). EN_REPARACION lo fija PROC-REP-185.
ESTADOS_RECLASIFICABLES = (
    EstadoWorkflow.EN_REVISION,
    EstadoWorkflow.HABILITADA,
    EstadoWorkflow.EN_COLA,
)


#: Contingencia del despliegue conjunto: ``RMA_RECLASIFICACION=false`` la
#: apaga. Las reclasificaciones ya registradas se siguen leyendo y mostrando.
_HABILITADA = True


def configurar_reclasificacion(activa: bool) -> None:
    """Lo llama el arranque con ``RMA_RECLASIFICACION``."""
    global _HABILITADA
    _HABILITADA = activa


def reclasificacion_habilitada() -> bool:
    return _HABILITADA


def impedimento_reclasificacion(orden: OrdenReparacion) -> str | None:
    """Por que la Orden no se puede reclasificar ahora; ``None`` si se
    puede. Lo usan el comando y las acciones disponibles."""
    if orden.origen is not OrigenOrden.RMA_GARANTIA_REPARACION:
        return "Solo se reclasifica una Orden de Garantía RMA."
    if orden.reclasificaciones:
        return "La Orden ya fue reclasificada."
    if orden.esta_cerrada or orden.estado_workflow is EstadoWorkflow.CANCELADA:
        return "La Orden está cerrada o anulada: no se reclasifica."
    if not revision_tecnica_realizada(orden):
        return "Se reclasifica después de la revisión técnica (PROC-REP-065)."
    if finalizada_sin_reparacion(orden):
        return "La Orden ya finalizó sin reparación: no se reclasifica."
    if (
        orden.ejecuciones
        or any(d.estado in _EJECUTADOS for d in orden.reparaciones_detail)
        or orden.estado_workflow not in ESTADOS_RECLASIFICABLES
    ):
        return (
            "Ya comenzó la ejecución de un trabajo: la Orden no se "
            "reclasifica."
        )
    toma = toma_activa(orden)
    if toma is not None:
        return (
            f"La Orden la tiene tomada {toma.usuario_id}: primero hay que "
            "liberarla (el técnico o Coordinación)."
        )
    if hay_reservas_activas(orden.movimientos_insumo):
        return (
            "La Orden tiene reservas de insumos sin Ejecución: revisar el "
            "inventario antes de reclasificar."
        )
    return None


def espera_trabajos_cobrables(orden: OrdenReparacion) -> bool:
    """Reclasificada, abierta, sin Ejecuciones, con todos sus trabajos
    cancelados y sin haber cerrado la definicion despues de reclasificar:
    faltan los trabajos cobrables. Si despues se cierra la definicion sin
    agregar nada, rige DC31 (sin trabajos vigentes)."""
    if (
        not orden.reclasificaciones
        or orden.esta_cerrada
        or orden.estado_workflow is EstadoWorkflow.CANCELADA
        or orden.ejecuciones
        or any(
            d.estado is not EstadoReparacionDetail.CANCELADO
            for d in orden.reparaciones_detail
        )
    ):
        return False
    pasos = orden.historial
    desde = max(
        (
            i
            for i, p in enumerate(pasos)
            if p.accion == ACCION_RECLASIFICAR_ORDEN
        ),
        default=None,
    )
    if desde is None:
        return False
    return not any(
        p.process_id in ("PROC-REP-080", NODO_ESPERA_AUTORIZACION)
        for p in pasos[desde + 1 :]
    )


def reclasificar_orden(
    orden: OrdenReparacion,
    *,
    reclasificacion_id: str,
    usuario: Usuario,
    fecha: datetime,
    motivo: str | None = None,
) -> OrdenReparacion:
    """Garantia RMA -> Cliente Externo, en memoria (lo guarda el caller)."""
    validar_actor(usuario, permisos.ORDEN_RECLASIFICAR)
    impedimento = impedimento_reclasificacion(orden)
    if impedimento is not None:
        raise PrecondicionInvalidaError(impedimento)
    motivo = (motivo or "").strip() or None

    nueva = orden
    cancelados: list[str] = []
    for detalle in orden.reparaciones_detail:
        if detalle.estado is EstadoReparacionDetail.CANCELADO:
            continue
        nueva = cancelar_detalle(
            nueva,
            detalle_id=detalle.id,
            usuario=usuario,
            motivo=(
                f"{MOTIVO_CANCELACION}. {motivo}"
                if motivo
                else MOTIVO_CANCELACION
            ),
            fecha=fecha,
            # El permiso de la reclasificacion es el que habilita.
            exigir_rol=False,
        )
        cancelados.append(detalle.id)

    indicador_anterior = orden.indicador_garantia
    nueva = nueva.model_copy(deep=True)
    nueva.origen = OrigenOrden.CLIENTE_EXTERNO
    nueva.es_garantia = False
    nueva.updated_at = fecha
    if nueva.garantia is not None:
        nueva.garantia.vence_referencia = None
    nueva.reclasificaciones.append(
        ReclasificacionOrden(
            id=reclasificacion_id,
            origen_anterior=orden.origen.value,
            origen_nuevo=nueva.origen.value,
            usuario_id=usuario.id,
            fecha=fecha,
            motivo=motivo,
            detalles_cancelados=cancelados,
            es_garantia=False,
        )
    )
    # La garantia sigue la regla de Cliente Externo (check-in); un ajuste
    # manual no se pisa. Copia la garantia a los trabajos.
    nueva = garantia_orden.aplicar_checkin(nueva)

    observacion = (
        "Reclasificada de Garantía RMA a cliente externo "
        f"(Orden original {orden.orden_origen_id}). "
        f"Trabajos de garantía cancelados: "
        f"{', '.join(cancelados) if cancelados else 'ninguno'}. "
        "Indicador «Es una garantía»: "
        f"{texto_indicador(indicador_anterior)}"
        f"{' (Garantía RMA, por su origen)' if indicador_anterior else ''}"
        " -> No"
    )
    if motivo:
        observacion += f". Motivo: {motivo.rstrip('.')}"
    return registrar_accion_funcional(
        nueva,
        accion_id=ACCION_RECLASIFICACION,
        accion=ACCION_RECLASIFICAR_ORDEN,
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=observacion,
    )
