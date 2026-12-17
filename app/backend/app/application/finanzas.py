"""Tramo financiero: anulacion de pagos, devolucion de dinero y consultas.

    anular_pago_de_orden            correccion administrativa (ACC-REP-021)
    aplicar_descuento_de_orden      ajuste comercial sobre los trabajos
                                    (MVP v2): aplicar, cambiar o quitar
    revertir_ajuste_de_orden        DEC-AJ-10: revertir el ajuste vigente
    corregir_ajuste_de_orden        DEC-AJ-10: revertir y registrar el
                                    correcto en una sola operacion
    registrar_devolucion_de_dinero  devolucion de dinero (ACC-REP-022, V1.4
                                    PROC-REP-267)
    movimientos_financieros         lectura: pagos, anulaciones y
                                    devoluciones en orden cronologico
    listar_medios_pago              lectura: catalogo de medios

Registrar un Pago sigue en ``application.cierre`` (capacidad transversal
de siempre). Los tres movimientos comparten ``reevaluar_tras_movimiento``:
si la Orden ya esta en la condicion de entrega (PROC-REP-265/266) se
revalida, y si es una Orden CANCELADA que ya no espera la devolucion
fisica del equipo se verifica si puede terminar (PROC-REP-268). Ningun
movimiento cierra ni reabre una Orden por fuera de esos puntos.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum

from app.domain.models import (
    ClaseAjuste,
    MedioPago,
    OrdenReparacion,
    TipoDescuento,
)
from app.services import (
    anular_pago,
    aplicar_descuento,
    cerrar_cancelada_si_corresponde,
    corregir_ajuste,
    es_cobrable,
    registrar_devolucion_dinero,
    registrar_saldo_pendiente,
    revertir_ajuste,
    validar_condicion_entrega,
)

from .contexto import ApplicationContext
from .modificacion import orden_para_modificar

# Nodos en los que la Orden ya esta en Completar Cobro (BR-REP-017-B).
NODOS_DE_CONDICION_DE_ENTREGA = frozenset({"PROC-REP-265", "PROC-REP-266"})


def reevaluar_tras_movimiento(
    orden: OrdenReparacion,
    *,
    fecha: datetime,
) -> tuple[OrdenReparacion, bool]:
    """Que sigue despues de un movimiento de dinero real.

    - En la condicion de entrega (265/266): se revalida PROC-REP-265 y, si
      todavia hay saldo pendiente, PROC-REP-266. Devuelve si ya puede
      entregarse.
    - Orden CANCELADA cuyo equipo ya no condiciona el cierre (devuelto o
      registrado como no recibido): PROC-REP-268 (sin saldo a favor,
      termina). Con la custodia sin definir o el equipo en el local, sigue
      abierta.
    - En cualquier otro punto el movimiento no mueve el proceso.

    Solo se invoca tras un movimiento real (Pago, anulacion o devolucion):
    no hay revalidaciones sin accion financiera (BR-REP-038).
    """
    if orden.current_process in NODOS_DE_CONDICION_DE_ENTREGA:
        orden, puede_entregar = validar_condicion_entrega(orden, fecha=fecha)
        if not puede_entregar and orden.saldo > 0:
            orden = registrar_saldo_pendiente(orden, fecha=fecha)
        return orden, puede_entregar
    return cerrar_cancelada_si_corresponde(orden, fecha=fecha), False


def anular_pago_de_orden(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    pago_id: str,
    usuario_id: str,
    motivo: str,
) -> tuple[OrdenReparacion, bool]:
    """Un Administrador anula un Pago registrado por error.

    El Pago se conserva con su anulacion; deja de contar como pagado. No
    reabre nada: una Orden cerrada no admite la anulacion (E1).
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        orden = anular_pago(
            orden,
            pago_id=pago_id,
            usuario=usuario,
            motivo=motivo,
            fecha=fecha,
        )
        orden, puede_entregar = reevaluar_tras_movimiento(orden, fecha=fecha)
        contexto.ordenes.guardar(orden)
    return orden, puede_entregar


def registrar_devolucion_de_dinero(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    pago_id: str,
    usuario_id: str,
    monto: Decimal,
    medio: str,
    motivo: str,
    referencia: str | None = None,
    operacion_id: str | None = None,
) -> tuple[OrdenReparacion, bool]:
    """Recepcion o Administracion devuelve dinero al cliente desde un Pago.

    Con la devolucion total del saldo a favor: en el cierre comercial se
    revalida la entrega (PROC-REP-265); en una Orden CANCELADA cuyo equipo
    ya se devolvio (o no quedo en custodia), la Orden termina
    (PROC-REP-268 -> EVT-REP-999).
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        orden = registrar_devolucion_dinero(
            orden,
            pago_id=pago_id,
            monto=monto,
            medio=medio,
            usuario=usuario,
            motivo=motivo,
            fecha=fecha,
            medios=contexto.catalogos.listar_medios_pago(),
            referencia=referencia,
            operacion_id=operacion_id,
        )
        orden, puede_entregar = reevaluar_tras_movimiento(orden, fecha=fecha)
        contexto.ordenes.guardar(orden)
    return orden, puede_entregar


def aplicar_descuento_de_orden(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    tipo: TipoDescuento | None,
    valor: Decimal | None,
    motivo: str,
    clase: ClaseAjuste = ClaseAjuste.DESCUENTO,
    detalle_id: str | None = None,
) -> tuple[OrdenReparacion, bool]:
    """Recepcion, Coordinacion RMA o Administracion aplica, cambia o quita
    un descuento o una cortesia (cada clase con su permiso, DEC-AJ-10).

    El total cambia, asi que si la Orden ya esta en la condicion de
    entrega se revalida igual que tras un pago.
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        orden = aplicar_descuento(
            orden,
            tipo=tipo,
            valor=valor,
            motivo=motivo,
            usuario=usuario,
            fecha=fecha,
            clase=clase,
            detalle_id=detalle_id,
        )
        orden, puede_entregar = reevaluar_tras_movimiento(orden, fecha=fecha)
        contexto.ordenes.guardar(orden)
    return orden, puede_entregar


def revertir_ajuste_de_orden(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    ajuste_id: str,
    usuario_id: str,
    motivo: str,
) -> tuple[OrdenReparacion, bool]:
    """Revierte el ajuste comercial vigente de un destino (DEC-AJ-10).

    Vuelve a regir el anterior; los pagos y las devoluciones no cambian. El
    total cambia, asi que en la condicion de entrega se revalida.
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        orden = revertir_ajuste(
            orden,
            ajuste_id=ajuste_id,
            usuario=usuario,
            motivo=motivo,
            fecha=fecha,
        )
        orden, puede_entregar = reevaluar_tras_movimiento(orden, fecha=fecha)
        contexto.ordenes.guardar(orden)
    return orden, puede_entregar


def corregir_ajuste_de_orden(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    ajuste_id: str,
    usuario_id: str,
    tipo: TipoDescuento,
    valor: Decimal,
    clase: ClaseAjuste,
    motivo: str,
) -> tuple[OrdenReparacion, bool]:
    """Revierte el ajuste vigente y registra el correcto, enlazados, en la
    misma transaccion (DEC-AJ-10)."""
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        orden = corregir_ajuste(
            orden,
            ajuste_id=ajuste_id,
            tipo=tipo,
            valor=valor,
            clase=clase,
            usuario=usuario,
            motivo=motivo,
            fecha=fecha,
        )
        orden, puede_entregar = reevaluar_tras_movimiento(orden, fecha=fecha)
        contexto.ordenes.guardar(orden)
    return orden, puede_entregar


def listar_medios_pago(contexto: ApplicationContext) -> list[MedioPago]:
    """Catalogo de medios de pago (los configurados o los predeterminados)."""
    return contexto.catalogos.listar_medios_pago()


class SituacionFinanciera(str, Enum):
    """Lectura de la cuenta de la Orden para la UI (derivada).

    ``NO_COBRABLE``: sin circuito comercial (RT_INTERNO, garantia).
    ``SALDO_PENDIENTE``: el cliente debe. ``SALDO_A_FAVOR``: hay que
    devolverle dinero (devolucion pendiente). ``SALDADA``: hubo importes y
    la cuenta da cero, sin precios pendientes. ``SALDO_PARCIAL_CERO``
    (P-50): lo definido esta cubierto (hubo importes o pagos y el saldo
    parcial da cero), pero faltan precios por definir: no es una cuenta
    saldada. ``SIN_MOVIMIENTOS``: todavia no hay nada que cobrar ni
    cobrado.
    """

    NO_COBRABLE = "NO_COBRABLE"
    SALDO_PENDIENTE = "SALDO_PENDIENTE"
    SALDO_A_FAVOR = "SALDO_A_FAVOR"
    SALDADA = "SALDADA"
    SALDO_PARCIAL_CERO = "SALDO_PARCIAL_CERO"
    SIN_MOVIMIENTOS = "SIN_MOVIMIENTOS"


def situacion_financiera(orden: OrdenReparacion) -> SituacionFinanciera:
    """La situacion de la cuenta de la Orden."""
    if not es_cobrable(orden):
        return SituacionFinanciera.NO_COBRABLE
    if orden.saldo > 0:
        return SituacionFinanciera.SALDO_PENDIENTE
    if orden.saldo < 0:
        return SituacionFinanciera.SALDO_A_FAVOR
    hubo_importes = orden.total > 0 or bool(orden.resumen_pago.pagos)
    if orden.tiene_precios_pendientes:
        # P-50 (REQ007.6): con precios pendientes de definicion el saldo es
        # parcial; un saldo parcial en cero no es una cuenta saldada.
        return (
            SituacionFinanciera.SALDO_PARCIAL_CERO
            if hubo_importes
            else SituacionFinanciera.SIN_MOVIMIENTOS
        )
    if hubo_importes:
        return SituacionFinanciera.SALDADA
    return SituacionFinanciera.SIN_MOVIMIENTOS


class TipoMovimiento(str, Enum):
    PAGO = "PAGO"
    ANULACION = "ANULACION"
    DEVOLUCION = "DEVOLUCION"


@dataclass(frozen=True)
class MovimientoFinanciero:
    """Un movimiento de dinero, para la lista cronologica (solo lectura).

    ``efecto`` es como mueve el saldo: un Pago lo baja, su anulacion lo
    vuelve a subir y una devolucion lo sube (sale dinero hacia el
    cliente).
    """

    fecha: datetime
    tipo: TipoMovimiento
    id: str
    pago_id: str
    monto: Decimal
    efecto: Decimal
    medio: str | None
    usuario_id: str
    detalle: str


def movimientos_financieros(
    orden: OrdenReparacion,
) -> list[MovimientoFinanciero]:
    """Pagos, anulaciones y devoluciones de la Orden, del mas antiguo al
    mas reciente."""
    movimientos: list[MovimientoFinanciero] = []
    for pago in orden.resumen_pago.pagos:
        detalle = pago.tipo_pago.value
        if pago.referencia:
            detalle += f" · ref. {pago.referencia}"
        movimientos.append(
            MovimientoFinanciero(
                fecha=pago.fecha,
                tipo=TipoMovimiento.PAGO,
                id=pago.id,
                pago_id=pago.id,
                monto=pago.monto,
                efecto=-pago.monto,
                medio=pago.metodo,
                usuario_id=pago.usuario_id,
                detalle=detalle,
            )
        )
        if pago.anulacion is not None:
            movimientos.append(
                MovimientoFinanciero(
                    fecha=pago.anulacion.fecha,
                    tipo=TipoMovimiento.ANULACION,
                    id=f"{pago.id}-ANULACION",
                    pago_id=pago.id,
                    monto=pago.monto,
                    efecto=pago.monto,
                    medio=None,
                    usuario_id=pago.anulacion.usuario_id,
                    detalle=pago.anulacion.motivo,
                )
            )
    for devolucion in orden.resumen_pago.devoluciones:
        detalle = devolucion.motivo
        if devolucion.referencia:
            detalle += f" · ref. {devolucion.referencia}"
        movimientos.append(
            MovimientoFinanciero(
                fecha=devolucion.fecha,
                tipo=TipoMovimiento.DEVOLUCION,
                id=devolucion.id,
                pago_id=devolucion.pago_id,
                monto=devolucion.monto,
                efecto=devolucion.monto,
                medio=devolucion.medio,
                usuario_id=devolucion.usuario_id,
                detalle=detalle,
            )
        )
    return sorted(movimientos, key=lambda movimiento: movimiento.fecha)
