"""Cancelacion de Detalles y de la Orden, y devolucion del equipo.

Nodos cubiertos: PROC-REP-300 (cancelar Detalle), PROC-REP-305 (cancelar
Orden / trabajos pendientes), PROC-REP-306 (cancelar una Orden sin
Detalles, V1.4) y PROC-REP-270 en su contexto de devolucion fisica de un
equipo de una Orden CANCELADA (V1.4). Regla: BR-REP-014.

Cancelar NUNCA borra: un Detalle CANCELADO conserva Tipo, precio
snapshot, Ejecuciones, movimientos e historial, y registra quien, cuando y
por que. Lo ya realizado (COMPLETO) no se cancela, y con una Ejecucion
activa no se cancela nada: primero se interrumpe o completa
(PROC-REP-200), lo que concilia sus insumos (PROC-REP-210). Que sigue
despues de cancelar Detalles lo decide el resolver (PROC-REP-211, lo
compone la capa de aplicacion): con trabajo realizado, el cierre normal;
con todos CANCELADO, la Orden sigue ABIERTA sin trabajos vigentes
(PROC-REP-307).

DC31 (09/11/2026), simplificada por REQ001 (PO, 08/12/2026): anular la
ORDEN es una unica accion explicita (PROC-REP-308, o 306 sin Detalles), con
motivo y con quien la pidio (el cliente o la organizacion). Se rechaza solo
con trabajo en ejecucion o terminado, que conservan sus mecanismos. Cancela
los Detalles pendientes, cierra la toma y fija CANCELADA: la Orden sale del
taller. Sin nada pendiente se cierra en el mismo acto (EVT-REP-999); con el
equipo en el local, la custodia sin definir o dinero a favor del cliente
queda CANCELADA y abierta -a la vista de Recepcion- y se cierra sola al
completar esas operaciones (``cerrar_cancelada_si_corresponde``).

Una Orden CANCELADA no es una Orden ENTREGADA. Si el equipo esta en
custodia, su devolucion fisica se registra con
``registrar_devolucion_equipo`` -sin cobro, comprobante final ni garantia-.
El proceso termina (EVT-REP-999) cuando el equipo ya no esta pendiente de
devolucion Y no queda dinero a favor del cliente: la devolucion de DINERO
de un anticipo (V1.4 PROC-REP-267/268, ``services.pagos``) puede
registrarse antes o despues de la fisica.

QUIEN puede cancelar no esta definido por negocio (V1.3 omite el actor de
300/305): el MVP lo restringe a Recepcion y Coordinacion RMA
(``ROLES_CANCELACION``), a confirmar.

El rechazo del cliente y su desistimiento posterior (PROC-REP-047,
``services.decision_cliente``) cancelan con estas mismas funciones y las
mismas protecciones: lo unico que cambia es el ``origen`` que queda en
``RegistroCancelacion`` (``RECHAZO_CLIENTE`` o ``DESISTIMIENTO_CLIENTE`` en
vez de ``INTERNA``).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from app.domain.models import (
    CausaRecalculo,
    DevolucionEquipo,
    EstadoEjecucion,
    EstadoReparacionDetail,
    EstadoTomaOrden,
    EstadoWorkflow,
    OrdenReparacion,
    OrigenCancelacion,
    RegistroCancelacion,
    ReparacionDetail,
    SolicitanteAnulacion,
    TipoEntrega,
    Usuario,
)

from . import permisos
from .autorizacion import validar_alguno_de
from .descuentos import registrar_recalculos
from .exceptions import EntidadNoEncontradaError, PrecondicionInvalidaError
from .inventario import reservas_activas
from .ordenes import (
    ROLES_ENTREGA,
    equipo_bajo_custodia,
    marcar_orden_cancelada,
    verificar_fin_financiero,
)
from .revisiones import finalizada_sin_reparacion, lista_para_cierre
from .tomas import hay_ejecucion_activa, toma_activa
from .workflow import registrar_paso

# Pendiente de definicion de negocio (V1.3/V1.4 no declaran actor).
ROLES_CANCELACION = permisos.CANCELACION


def _motivo_obligatorio(motivo: str, que: str) -> str:
    if not motivo.strip():
        raise PrecondicionInvalidaError(f"{que} exige un motivo (BR-REP-014).")
    return motivo.strip()


def exigir_orden_cancelable(orden: OrdenReparacion) -> None:
    """La Orden todavia tiene un proceso que cancelar."""
    if orden.estado_workflow is EstadoWorkflow.CANCELADA:
        raise PrecondicionInvalidaError(
            f"La Orden {orden.id} ya esta CANCELADA."
        )
    if finalizada_sin_reparacion(orden):
        raise PrecondicionInvalidaError(
            f"La Orden {orden.id} ya finalizo SIN_REPARACION: sigue el "
            "cierre (notificar y entregar el equipo)."
        )
    if lista_para_cierre(orden):
        raise PrecondicionInvalidaError(
            f"La Orden {orden.id} ya tiene la reparacion lista: no quedan "
            "trabajos pendientes que cancelar."
        )


def tiene_ejecucion_activa(orden: OrdenReparacion, detalle_id: str) -> bool:
    """El Detalle esta EN_PROGRESO o tiene una Ejecucion en curso."""
    detalle = next(
        (d for d in orden.reparaciones_detail if d.id == detalle_id), None
    )
    return (
        detalle is not None
        and detalle.estado is EstadoReparacionDetail.EN_PROGRESO
    ) or any(
        ejecucion.reparacion_detail_id == detalle_id
        and ejecucion.estado is EstadoEjecucion.EN_PROGRESO
        for ejecucion in orden.ejecuciones
    )


def tiene_reservas_sin_conciliar(
    orden: OrdenReparacion,
    detalle_id: str,
) -> bool:
    """El Detalle conserva reservas de insumos sin conciliar (PROC-REP-210)."""
    return any(
        reserva.reparacion_detail_id == detalle_id
        for reserva in reservas_activas(orden.movimientos_insumo)
    )


def _sin_reservas_activas(orden: OrdenReparacion, detalle_id: str) -> None:
    """Defensa: un Detalle nunca termina CANCELADO con reservas abiertas."""
    if tiene_reservas_sin_conciliar(orden, detalle_id):
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle_id} tiene reservas de insumos sin "
            "conciliar: no se cancela."
        )


def _cancelar(
    orden: OrdenReparacion,
    detalle_id: str,
    *,
    usuario: Usuario,
    motivo: str,
    fecha: datetime,
    origen: OrigenCancelacion,
) -> None:
    """Pasa el Detalle a CANCELADO, sobre una Orden que ya es copia."""
    detalle = next(d for d in orden.reparaciones_detail if d.id == detalle_id)
    detalle.estado = EstadoReparacionDetail.CANCELADO
    detalle.cancelacion = RegistroCancelacion(
        usuario_id=usuario.id, fecha=fecha, motivo=motivo, origen=origen
    )


def _recalcular_ajustes(
    antes: OrdenReparacion,
    despues: OrdenReparacion,
    usuario: Usuario,
    fecha: datetime,
) -> OrdenReparacion:
    """DEC-AJ-10 (D-10.4): evidencia de los ajustes vigentes cuyo importe
    cambia porque se cancelaron trabajos (el del trabajo deja de contar y
    el de la Orden se aplica sobre lo que queda)."""
    return registrar_recalculos(
        antes,
        despues,
        causa=CausaRecalculo.CANCELACION,
        usuario_id=usuario.id,
        fecha=fecha,
    )


def validar_cancelacion_detalle(
    orden: OrdenReparacion,
    *,
    detalle_id: str,
    usuario: Usuario,
    motivo: str,
    exigir_rol: bool = True,
) -> None:
    """Precondiciones de PROC-REP-300, sin registrar nada.

    Las comparte el registro de la decision del cliente: valida todos los
    rechazos antes de cancelar el primero, para que una operacion mixta
    no quede a medias.
    """
    if exigir_rol:
        validar_alguno_de(usuario, ROLES_CANCELACION)
    _motivo_obligatorio(motivo, "Cancelar un Detalle")
    exigir_orden_cancelable(orden)

    detalle = next(
        (d for d in orden.reparaciones_detail if d.id == detalle_id), None
    )
    if detalle is None:
        raise EntidadNoEncontradaError(
            f"La Orden {orden.id} no tiene el Detalle {detalle_id}."
        )
    if detalle.estado is EstadoReparacionDetail.CANCELADO:
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle_id} ya esta CANCELADO."
        )
    if detalle.estado is EstadoReparacionDetail.COMPLETO:
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle_id} esta COMPLETO: el trabajo realizado no "
            "se cancela."
        )
    if tiene_ejecucion_activa(orden, detalle_id):
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle_id} tiene una Ejecucion activa: primero "
            "hay que interrumpirla o completarla (PROC-REP-200), para "
            "conciliar sus insumos, y recien despues se puede cancelar."
        )
    _sin_reservas_activas(orden, detalle_id)


def cancelar_detalle(
    orden: OrdenReparacion,
    *,
    detalle_id: str,
    usuario: Usuario,
    motivo: str,
    fecha: datetime,
    origen: OrigenCancelacion = OrigenCancelacion.INTERNA,
    exigir_rol: bool = True,
) -> OrdenReparacion:
    """PROC-REP-300: cancela UN Detalle PENDIENTE (BR-REP-014).

    Solo un Detalle DEFINIDO (la representacion de PENDIENTE), sin
    Ejecucion activa ni reservas abiertas. No cancela los demas Detalles.
    Recalcular la Orden (PROC-REP-211) es del caller. ``origen`` dice si
    lo cancela la organizacion, el rechazo o el desistimiento del cliente.
    """
    validar_cancelacion_detalle(
        orden,
        detalle_id=detalle_id,
        usuario=usuario,
        motivo=motivo,
        exigir_rol=exigir_rol,
    )
    motivo = motivo.strip()

    nueva_orden = registrar_paso(
        orden,
        process_id="PROC-REP-300",
        accion="CANCELAR_DETALLE",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle_id,
        observacion=f"Motivo: {motivo}",
    )
    _cancelar(
        nueva_orden,
        detalle_id,
        usuario=usuario,
        motivo=motivo,
        fecha=fecha,
        origen=origen,
    )
    return _recalcular_ajustes(orden, nueva_orden, usuario, fecha)


def desistimiento_pendiente(detalle: ReparacionDetail) -> bool:
    """DC07: el cliente pidio desistir y el Detalle todavia no se cancelo."""
    return (
        detalle.solicitud_desistimiento is not None
        and detalle.estado is not EstadoReparacionDetail.CANCELADO
    )


def resolver_desistimiento_solicitado(
    orden: OrdenReparacion,
    *,
    detalle_id: str,
    usuario: Usuario,
    fecha: datetime,
) -> OrdenReparacion:
    """PROC-REP-211 -> 300 (VAR-REP-042): cancelacion efectiva de un
    desistimiento ya solicitado, con la Ejecucion ya resuelta.

    Se registra aparte de la solicitud, con su propio usuario y fecha/hora
    (DC07): el de quien resolvio la Ejecucion. No exige el permiso de
    cancelacion: la decision la tomo el cliente y Recepcion ya la
    registro; aqui solo se aplica, con las mismas precondiciones de 300
    (sin Ejecucion activa ni reservas abiertas).
    """
    detalle = next(d for d in orden.reparaciones_detail if d.id == detalle_id)
    solicitud = detalle.solicitud_desistimiento
    if solicitud is None or not desistimiento_pendiente(detalle):
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle_id} no tiene un desistimiento pendiente."
        )
    return cancelar_detalle(
        orden,
        detalle_id=detalle_id,
        usuario=usuario,
        # Quien y cuando lo pidio quedan en la solicitud; aca, el motivo.
        motivo=f"Desistimiento solicitado por el cliente: {solicitud.motivo}",
        fecha=fecha,
        origen=OrigenCancelacion.DESISTIMIENTO_CLIENTE,
        exigir_rol=False,
    )


def resolver_desistimientos_pendientes(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    fecha: datetime,
) -> OrdenReparacion:
    """PROC-REP-211 -> 300/305 (VAR-REP-042/043): cancelacion efectiva de
    todo lo que el cliente pidio desistir, ya sin Ejecucion activa.

    Se registra aparte de las solicitudes, con el usuario que resolvio la
    Ejecucion (DEC-IT1-05). Si lo pedido son todos los trabajos pendientes
    es 305 (desistimiento total, DC07C); si no, 300 por Detalle. Origen por
    Detalle: RECHAZO_CLIENTE si estaba pendiente de autorizacion,
    DESISTIMIENTO_CLIENTE si estaba autorizado. Sin solicitudes pendientes
    no hace nada. DC31: nunca cancela la Orden.
    """
    from .autorizacion_cliente import pendiente_de_autorizacion

    pedidos = [
        d for d in orden.reparaciones_detail if desistimiento_pendiente(d)
    ]
    if not pedidos or hay_ejecucion_activa(orden):
        return orden
    origenes = {
        d.id: (
            OrigenCancelacion.RECHAZO_CLIENTE
            if pendiente_de_autorizacion(orden, d)
            else OrigenCancelacion.DESISTIMIENTO_CLIENTE
        )
        for d in pedidos
    }
    if len(pedidos) > 1 and set(origenes) == set(_pendientes(orden)):
        solicitud = pedidos[0].solicitud_desistimiento
        return cancelar_trabajos_pendientes(
            orden,
            usuario=usuario,
            motivo=(
                "Desistimiento total solicitado por el cliente: "
                f"{solicitud.motivo}"
            ),
            fecha=fecha,
            origenes=origenes,
            exigir_rol=False,
        )
    nueva_orden = orden
    for detalle in pedidos:
        nueva_orden = resolver_desistimiento_solicitado(
            nueva_orden, detalle_id=detalle.id, usuario=usuario, fecha=fecha
        )
    return nueva_orden


def sin_trabajos_vigentes(orden: OrdenReparacion) -> bool:
    """DC31: la Orden sigue abierta pero no le queda trabajo (PROC-REP-307).

    Todos sus Detalles quedaron CANCELADO, o no tiene Detalles y el equipo
    ya se devolvio. No es un estado de workflow: se deriva. No habilita
    trabajo tecnico; solo resolver custodia, devolucion y dinero, y
    cancelar la Orden.

    REQ025 (DEC-AJ-101): una Orden recien reclasificada a cliente externo
    tiene sus trabajos de garantia cancelados, pero la definicion sigue
    abierta para agregar los trabajos cobrables: no esta sin trabajos.
    """
    if orden.esta_cerrada or orden.estado_workflow is EstadoWorkflow.CANCELADA:
        return False
    if espera_trabajos_tras_reclasificar(orden):
        return False
    if orden.reparaciones_detail:
        return all(
            detalle.estado is EstadoReparacionDetail.CANCELADO
            for detalle in orden.reparaciones_detail
        )
    return orden.devolucion is not None


def espera_trabajos_tras_reclasificar(orden: OrdenReparacion) -> bool:
    """REQ025 (DEC-AJ-101): reclasificada, en revision, con la definicion
    abierta y sin ejecuciones: falta agregar los trabajos cobrables."""
    from .reparaciones import definicion_finalizada

    return (
        bool(orden.reclasificaciones)
        and orden.estado_workflow is EstadoWorkflow.EN_REVISION
        and not orden.ejecuciones
        and not definicion_finalizada(orden)
    )


def admite_devolucion_sin_reparar(orden: OrdenReparacion) -> bool:
    """DC31: la devolucion fisica se puede registrar con la Orden activa.

    Sin trabajos pendientes de ejecucion (todos los Detalles CANCELADO, o
    ninguno), con el equipo en el local, sin Ejecucion, toma ni reservas, y
    sin una devolucion previa. Corresponde finalizar sin reparar: no hay
    nada COMPLETO que entregar.

    Es la devolucion previa a cancelar: una Orden con resultado
    (``lista_para_cierre``: SIN_REPARACION por PROC-REP-069 o la reparacion
    lista) ya no se cancela (``exigir_orden_cancelable``) y devuelve el
    equipo en su propio cierre (notificar y entregar, o informar a Gestion
    RT y devolver), sin saltear esos pasos.
    """
    return (
        not orden.esta_cerrada
        and orden.estado_workflow is not EstadoWorkflow.CANCELADA
        and not lista_para_cierre(orden)
        and all(
            detalle.estado is EstadoReparacionDetail.CANCELADO
            for detalle in orden.reparaciones_detail
        )
        and orden.devolucion is None
        and equipo_bajo_custodia(orden)
        and not hay_ejecucion_activa(orden)
        and toma_activa(orden) is None
        and not reservas_activas(orden.movimientos_insumo)
    )


def _pendientes(orden: OrdenReparacion) -> list[str]:
    return [
        detalle.id
        for detalle in orden.reparaciones_detail
        if detalle.estado is EstadoReparacionDetail.DEFINIDO
    ]


def impedimentos_cancelacion(orden: OrdenReparacion) -> list[str]:
    """REQ001: por que la Orden no se puede anular (vacio: se puede).

    Solo el trabajo en ejecucion o terminado. El equipo en el local, la
    custodia sin definir y el dinero a favor no lo impiden: se resuelven
    despues, y la Orden se cierra al completarlos.
    """
    motivos: list[str] = []
    if hay_ejecucion_activa(orden):
        motivos.append(
            "hay una Ejecucion activa: primero hay que interrumpirla o "
            "completarla"
        )
    elif reservas_activas(orden.movimientos_insumo):
        motivos.append("hay reservas de insumos sin conciliar")
    if any(
        detalle.estado is EstadoReparacionDetail.COMPLETO
        for detalle in orden.reparaciones_detail
    ):
        motivos.append(
            "hay trabajos COMPLETOS: siguen el cierre normal (control, cobro "
            "y entrega)"
        )
    return motivos


def cancelar_trabajos_pendientes(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    motivo: str,
    fecha: datetime,
    origen: OrigenCancelacion = OrigenCancelacion.INTERNA,
    origenes: Mapping[str, OrigenCancelacion] | None = None,
    exigir_rol: bool = True,
) -> OrdenReparacion:
    """PROC-REP-305: cancela los Detalles PENDIENTE; NO cancela la Orden.

    Es la cascada de "Rechaza todos los trabajos" y del desistimiento total
    (DC31): lo COMPLETO y lo ya CANCELADO quedan como estan, nunca con una
    Ejecucion activa ni con reservas por conciliar. El caller invoca el
    resolver (PROC-REP-211): con trabajo realizado sigue el cierre normal y
    con todo CANCELADO la Orden queda abierta sin trabajos vigentes
    (PROC-REP-307). Cancelar la Orden es ``cancelar_orden``.

    ``exigir_rol=False``: la cancelacion efectiva de un desistimiento total
    ya solicitado (DC07C), que aplica el tecnico al interrumpir.
    """
    if exigir_rol:
        validar_alguno_de(usuario, ROLES_CANCELACION)
    motivo = _motivo_obligatorio(motivo, "Cancelar los trabajos pendientes")
    exigir_orden_cancelable(orden)
    if hay_ejecucion_activa(orden):
        raise PrecondicionInvalidaError(
            "La Orden tiene una Ejecucion activa: primero hay que "
            "interrumpirla o completarla (PROC-REP-200) para conciliar sus "
            "insumos. No se cancelo nada."
        )
    pendientes = _pendientes(orden)
    if not pendientes:
        raise PrecondicionInvalidaError(
            "No hay trabajos pendientes que cancelar: los Detalles ya "
            "estan COMPLETO o CANCELADO."
        )
    for detalle_id in pendientes:
        _sin_reservas_activas(orden, detalle_id)
    nueva_orden = registrar_paso(
        orden,
        process_id="PROC-REP-305",
        accion="CANCELAR_TRABAJOS_PENDIENTES",
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=(
            f"Motivo: {motivo}. Detalles cancelados: {', '.join(pendientes)}"
        ),
    )
    for detalle_id in pendientes:
        _cancelar(
            nueva_orden,
            detalle_id,
            usuario=usuario,
            motivo=motivo,
            fecha=fecha,
            origen=(origenes or {}).get(detalle_id, origen),
        )
    nueva_orden.updated_at = fecha
    return _recalcular_ajustes(orden, nueva_orden, usuario, fecha)


@dataclass(frozen=True)
class AnulacionDeOrden:
    """REQ001: quien pidio anular la Orden, por que, quien lo registro y
    cuando (del historial). ``solicitada_por`` es None si no se informo:
    queda sin clasificar, no se asume interna."""

    solicitada_por: SolicitanteAnulacion | None
    motivo: str
    usuario_id: str | None
    fecha: datetime


_MOTIVO = re.compile(
    r"Motivo: (.*?)(?:\. Detalles cancelados: .*)?$", re.DOTALL
)
_POR_CLIENTE = (
    OrigenCancelacion.RECHAZO_CLIENTE,
    OrigenCancelacion.DESISTIMIENTO_CLIENTE,
)


def cancelada_por_el_cliente(detalle: ReparacionDetail) -> bool:
    """El cliente rechazo el trabajo o desistio de el."""
    return (
        detalle.estado is EstadoReparacionDetail.CANCELADO
        and detalle.cancelacion is not None
        and detalle.cancelacion.origen in _POR_CLIENTE
    )


def anulacion_de(orden: OrdenReparacion) -> AnulacionDeOrden | None:
    """La anulacion de una Orden CANCELADA. Si no se informo quien la pidio
    (anteriores a REQ001 o un cliente de la API sin el dato), queda sin
    clasificar."""
    if orden.estado_workflow is not EstadoWorkflow.CANCELADA:
        return None
    paso = None
    for nodos in (("PROC-REP-308", "PROC-REP-306"), ("PROC-REP-305",)):
        paso = next(
            (p for p in reversed(orden.historial) if p.process_id in nodos),
            None,
        )
        if paso is not None:
            break
    if paso is None:
        return None
    solicitante = None
    if paso.accion.endswith("_CLIENTE"):
        solicitante = SolicitanteAnulacion.CLIENTE
    elif paso.accion.endswith("_INTERNA"):
        solicitante = SolicitanteAnulacion.INTERNA
    texto = paso.observacion or ""
    motivo = _MOTIVO.search(texto)
    return AnulacionDeOrden(
        solicitada_por=solicitante,
        motivo=motivo.group(1) if motivo else texto,
        usuario_id=paso.usuario_id,
        fecha=paso.fecha,
    )


def _origenes_de(
    orden: OrdenReparacion,
    pendientes: list[str],
    solicitada_por: SolicitanteAnulacion | None,
) -> dict[str, OrigenCancelacion]:
    from .autorizacion_cliente import pendiente_de_autorizacion

    if solicitada_por is not SolicitanteAnulacion.CLIENTE:
        return dict.fromkeys(pendientes, OrigenCancelacion.INTERNA)
    return {
        detalle.id: (
            OrigenCancelacion.RECHAZO_CLIENTE
            if pendiente_de_autorizacion(orden, detalle)
            else OrigenCancelacion.DESISTIMIENTO_CLIENTE
        )
        for detalle in orden.reparaciones_detail
        if detalle.id in pendientes
    }


def cancelar_orden(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    motivo: str,
    fecha: datetime,
    solicitada_por: SolicitanteAnulacion | None = None,
) -> OrdenReparacion:
    """Anular la Orden (DC31, REQ001): una sola accion, atomica.

    PROC-REP-308 con Detalles, PROC-REP-306 sin Detalles. Exige que
    ``impedimentos_cancelacion`` este vacio; si no, rechaza con todos los
    motivos y no cambia nada. Cancela los Detalles pendientes (DEFINIDO ->
    CANCELADO, conservando lo ya CANCELADO y todo el historial), cierra la
    toma, registra usuario, fecha, motivo y quien la pidio, y fija
    CANCELADA. Sin nada pendiente cierra en el mismo acto (PROC-REP-268 ->
    EVT-REP-999); si no, queda abierta hasta devolver el equipo y el dinero.
    """
    validar_alguno_de(usuario, ROLES_CANCELACION)
    motivo = _motivo_obligatorio(motivo, "Cancelar la Orden")
    exigir_orden_cancelable(orden)
    if (
        solicitada_por is SolicitanteAnulacion.CLIENTE
        and orden.cliente is None
    ):
        raise PrecondicionInvalidaError(
            f"La Orden {orden.id} es de un Equipo RT: no tiene un cliente "
            "que pida anularla."
        )
    motivos = impedimentos_cancelacion(orden)
    if motivos:
        raise PrecondicionInvalidaError(
            f"No se puede cancelar la Orden {orden.id}: "
            + "; ".join(motivos)
            + ". No se cancelo nada."
        )
    pendientes = _pendientes(orden)
    for detalle_id in pendientes:
        _sin_reservas_activas(orden, detalle_id)
    origenes = _origenes_de(orden, pendientes, solicitada_por)
    # Quien la pidio queda en la accion del historial.
    sufijo = f"_{solicitada_por.value}" if solicitada_por else ""
    observacion = f"Motivo: {motivo}"
    if pendientes:
        observacion += f". Detalles cancelados: {', '.join(pendientes)}"
    con_detalles = bool(orden.reparaciones_detail)
    nueva_orden = registrar_paso(
        orden,
        process_id="PROC-REP-308" if con_detalles else "PROC-REP-306",
        accion=(
            "CANCELAR_ORDEN" if con_detalles else "CANCELAR_ORDEN_SIN_DETALLES"
        )
        + sufijo,
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=observacion,
    )
    for detalle_id in pendientes:
        _cancelar(
            nueva_orden,
            detalle_id,
            usuario=usuario,
            motivo=motivo,
            fecha=fecha,
            origen=origenes[detalle_id],
        )
    nueva_orden = _recalcular_ajustes(orden, nueva_orden, usuario, fecha)
    for toma in nueva_orden.tomas:
        if toma.estado is EstadoTomaOrden.ACTIVA:
            toma.estado = EstadoTomaOrden.CERRADA
            toma.fin = fecha
    return marcar_orden_cancelada(nueva_orden, fecha=fecha)


def registrar_devolucion_equipo(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    recibido_por: str,
    fecha: datetime,
    observaciones: str | None = None,
    identificacion_receptor: str | None = None,
) -> OrdenReparacion:
    """PROC-REP-270: devolucion fisica del equipo sin reparar.

    Con la Orden ACTIVA y sin trabajos pendientes
    (``admite_devolucion_sin_reparar``) no la cierra ni cambia su estado. En
    una Orden anulada (CANCELADA y abierta, REQ001) verifica el saldo y, sin
    dinero a favor del cliente, la cierra.

    Mismos actores que la entrega (``ROLES_ENTREGA``). No es una entrega
    comercial: no pasa por notificacion, cobro ni comprobante final, no
    emite garantia y la Orden sigue CANCELADA -nunca ENTREGADA-. Registra
    quien entrega, quien recibe y cuando; despues pasa por la verificacion
    financiera (PROC-REP-268): sin saldo a favor del cliente el proceso
    termina (EVT-REP-999) y la Orden queda cerrada; con saldo a favor sigue
    abierta hasta devolver el dinero. No se registra una segunda
    devolucion. Exige la custodia confirmada: sin recepcion confirmada no
    hay equipo que devolver.
    """
    validar_alguno_de(usuario, ROLES_ENTREGA)

    heredada = orden.estado_workflow is EstadoWorkflow.CANCELADA
    if orden.esta_cerrada:
        raise PrecondicionInvalidaError(
            f"La Orden {orden.id} esta cerrada: no admite cambios."
        )
    if not heredada and lista_para_cierre(orden):
        raise PrecondicionInvalidaError(
            f"La Orden {orden.id} ya tiene un resultado: el equipo se "
            "devuelve en su cierre (notificar y entregar, o informar a "
            "Gestion RT y devolver), no con la devolucion previa a cancelar."
        )
    if not heredada and any(
        detalle.estado is not EstadoReparacionDetail.CANCELADO
        for detalle in orden.reparaciones_detail
    ):
        raise PrecondicionInvalidaError(
            "La devolucion sin reparar se registra cuando la Orden no tiene "
            "trabajos pendientes ni completos: primero cancela los trabajos "
            "pendientes."
        )
    if not equipo_bajo_custodia(orden):
        raise PrecondicionInvalidaError(
            f"El equipo de la Orden {orden.id} no esta en custodia "
            "confirmada: no hay nada que devolver."
        )
    if orden.devolucion is not None:
        raise PrecondicionInvalidaError(
            f"La devolucion del equipo ya se registro el "
            f"{orden.devolucion.fecha:%Y-%m-%d %H:%M}: no se registra dos "
            "veces."
        )
    if hay_ejecucion_activa(orden) or toma_activa(orden) is not None:
        raise PrecondicionInvalidaError(
            "No se devuelve el equipo con trabajo tecnico abierto."
        )
    if reservas_activas(orden.movimientos_insumo):
        raise PrecondicionInvalidaError(
            "No se devuelve el equipo con reservas de insumos activas."
        )
    if not recibido_por.strip():
        raise PrecondicionInvalidaError(
            "La devolucion exige indicar quien recibe el equipo."
        )

    observacion = f"Recibido por: {recibido_por.strip()}"
    if identificacion_receptor and identificacion_receptor.strip():
        observacion += f" ({identificacion_receptor.strip()})"
    if observaciones and observaciones.strip():
        observacion += f". Observaciones: {observaciones.strip()}"

    nueva_orden = registrar_paso(
        orden,
        process_id="PROC-REP-270",
        accion="DEVOLVER_EQUIPO_SIN_REPARAR",
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=observacion,
    )
    nueva_orden.devolucion = DevolucionEquipo(
        tipo=TipoEntrega.DEVOLUCION_SIN_REPARACION,
        entregado_por=usuario.id,
        recibido_por=recibido_por.strip(),
        identificacion_receptor=(identificacion_receptor or "").strip()
        or None,
        fecha=fecha,
        observaciones=(observaciones or "").strip() or None,
    )
    if not heredada:
        # DC31: la Orden sigue abierta sin trabajos vigentes (270 -> 307);
        # la cancelacion explicita la cierra.
        return nueva_orden
    # Circuito anterior (PROC-REP-270 -> 268): con un anticipo sin devolver,
    # la Orden sigue abierta hasta la devolucion de dinero.
    return verificar_fin_financiero(nueva_orden, fecha=fecha)
