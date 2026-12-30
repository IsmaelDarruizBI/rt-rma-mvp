"""Alta de Recepcion en una sola pantalla (REQ007, DEC-AJ-83).

    ingresar_orden   crea la Orden de Cliente Externo con sus reparaciones
                     (precio y garantia de la configuracion, editables con
                     motivo), el check-in, la sena y la Orden de Recepcion

Compone, en una sola transaccion y con un solo guardado, los mismos pasos
que Recepcion hacia de a uno: crear la Orden, agregar cada trabajo
(PROC-REP-070, «Agregar un trabajo»), registrar el check-in (VAL-30),
ajustar la garantia y el precio (REQ011), cada uno con su motivo,
registrar el pago de la sena y completar el ingreso (comprobante de
ingreso y cola) o, sin reparaciones, recibir el equipo para el
diagnostico (VAL-20). Cada paso conserva sus permisos, validaciones e
historial; si alguno falla no queda nada. Los trabajos quedan autorizados
por el cliente, con el precio acordado, al completar el ingreso.

No toca el diagnostico, los trabajos adicionales ni la autorizacion de lo
que se agregue despues. El PIN de desbloqueo (REQ002) se guarda aparte,
despues de crear la Orden: nunca viaja en un comando idempotente.
"""

from dataclasses import dataclass
from decimal import Decimal

from app.domain.models import (
    TIPO_REPARACION_OTROS,
    Cliente,
    DatosRecepcion,
    Equipo,
    OrdenReparacion,
    ResultadoCheckin,
)
from app.services import (
    PrecondicionInvalidaError,
    ajustar_garantia_de_orden,
    ajustar_garantia_detalle,
    definir_reparacion_detail,
    exigir_imei_coherente,
    permisos,
    registrar_checkin_de_entrega,
    registrar_pago,
    validar_actor,
)
from app.services.garantia_orden import es_por_orden
from app.services.precio_trabajo import modificar_precio

from .catalogo_equipos import equipo_desde_catalogo
from .contexto import ApplicationContext
from .identificadores import siguiente_detalle_id
from .ingreso import (
    nueva_orden_cliente_externo,
    recibir_en_el_alta,
    tipo_para_detalle,
)
from .ingreso_inicial import completar_ingreso_inicial
from .piezas import conciliar


@dataclass(frozen=True)
class TrabajoDelAlta:
    """Una reparacion del alta. ``precio``: el que acordo el cliente (sin
    el, el de la configuracion); distinto del configurado exige
    ``precio_motivo``. En «Otros», su precio y su descripcion. Igual con
    ``garantia_dias`` y ``garantia_motivo``."""

    tipo_reparacion_id: str
    descripcion: str | None = None
    observaciones: str | None = None
    precio: Decimal | None = None
    precio_motivo: str | None = None
    garantia_dias: int | None = None
    garantia_motivo: str | None = None


@dataclass(frozen=True)
class CheckinDelAlta:
    """DEC-AJ-94: ``resultado`` OK, FALLA o NO_COMPROBABLE; ``realizado``
    (un cliente anterior) se deriva de el."""

    realizado: bool | None = None
    observaciones: str | None = None
    resultado: ResultadoCheckin | None = None


@dataclass(frozen=True)
class GarantiaDelAlta:
    """D-G7 (DEC-AJ-93): la garantia de la Orden distinta de la sugerida,
    con su motivo (ajuste manual con ``GARANTIA_AJUSTAR``)."""

    dias: int
    motivo: str | None = None


@dataclass(frozen=True)
class SenaDelAlta:
    monto: Decimal
    metodo: str
    referencia: str | None = None


def ingresar_orden(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    cliente: Cliente,
    equipo: Equipo,
    datos_recepcion: DatosRecepcion | None,
    cliente_reutilizado: bool = False,
    trabajos: list[TrabajoDelAlta] = (),
    checkin: CheckinDelAlta | None = None,
    sena: SenaDelAlta | None = None,
    garantia: GarantiaDelAlta | None = None,
    es_garantia: bool = False,
) -> OrdenReparacion:
    """La Orden ingresada, con su Orden de Recepcion emitida.
    ``es_garantia``: REQ024 (DEC-AJ-100), informativo."""
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    equipo = equipo_desde_catalogo(contexto, equipo)
    exigir_imei_coherente(equipo, datos_recepcion)
    validar_actor(usuario, permisos.DETALLE_DEFINIR_RECEPCION)

    with contexto.transaccion():
        orden = nueva_orden_cliente_externo(
            contexto,
            usuario=usuario,
            fecha=fecha,
            cliente=cliente,
            equipo=equipo,
            datos_recepcion=datos_recepcion,
            cliente_reutilizado=cliente_reutilizado,
            es_garantia=es_garantia,
        )
        agregados: list[tuple[str, TrabajoDelAlta]] = []
        for trabajo in trabajos:
            orden, detalle_id = _agregar(
                contexto, orden, trabajo, usuario=usuario, fecha=fecha
            )
            agregados.append((detalle_id, trabajo))
        if agregados:
            orden = conciliar(
                contexto, orden, usuario_id=usuario.id, fecha=fecha
            )
        if checkin is not None:
            orden = registrar_checkin_de_entrega(
                orden,
                realizado=checkin.realizado,
                resultado=checkin.resultado,
                usuario=usuario,
                fecha=fecha,
                observaciones=checkin.observaciones,
            )
        if garantia is not None and (
            orden.garantia is None or garantia.dias != orden.garantia.dias
        ):
            orden = ajustar_garantia_de_orden(
                orden,
                dias=garantia.dias,
                motivo=garantia.motivo or "",
                usuario=usuario,
                fecha=fecha,
            )
        for detalle_id, trabajo in agregados:
            orden = _con_garantia(
                orden, detalle_id, trabajo, usuario=usuario, fecha=fecha
            )
            orden = _con_precio(
                orden, detalle_id, trabajo, usuario=usuario, fecha=fecha
            )
        if sena is not None:
            orden = registrar_pago(
                orden,
                monto=sena.monto,
                metodo=sena.metodo,
                usuario=usuario,
                fecha=fecha,
                medios=contexto.catalogos.listar_medios_pago(),
                referencia=sena.referencia,
            )
        if agregados:
            orden = completar_ingreso_inicial(
                contexto, orden, usuario=usuario, fecha=fecha
            )
        else:
            # Sin reparaciones: queda para el diagnostico tecnico.
            orden = recibir_en_el_alta(
                contexto, orden, usuario=usuario, fecha=fecha
            )
        contexto.ordenes.guardar(orden)
    return orden


def _agregar(
    contexto: ApplicationContext,
    orden: OrdenReparacion,
    trabajo: TrabajoDelAlta,
    *,
    usuario,
    fecha,
) -> tuple[OrdenReparacion, str]:
    """Agrega el trabajo con el precio de la configuracion. Si el modelo
    no tiene precio configurado y se informo uno, es un precio manual
    (DEC-AJ-12: con motivo y el permiso ``PRECIO_MANUAL``)."""
    otros = trabajo.tipo_reparacion_id == TIPO_REPARACION_OTROS
    detalle_id = siguiente_detalle_id(orden)

    def con(precio, motivo):
        tipo, manual = tipo_para_detalle(
            contexto, trabajo.tipo_reparacion_id, precio, motivo
        )
        return definir_reparacion_detail(
            orden,
            detalle_id=detalle_id,
            tipo_reparacion=tipo,
            usuario=usuario,
            fecha=fecha,
            observaciones=trabajo.observaciones,
            descripcion=trabajo.descripcion,
            precio_manual=manual,
        )

    if otros:
        return con(trabajo.precio, None), detalle_id
    nueva = con(None, None)
    detalle = _detalle(nueva, detalle_id)
    if detalle.precio_pendiente and trabajo.precio is not None:
        nueva = con(trabajo.precio, trabajo.precio_motivo)
    return nueva, detalle_id


def _con_garantia(
    orden: OrdenReparacion, detalle_id: str, trabajo, *, usuario, fecha
) -> OrdenReparacion:
    if trabajo.garantia_dias is None:
        return orden
    if es_por_orden(orden):
        # DEC-AJ-93: la garantia es de la Orden; un cliente anterior que la
        # manda por trabajo tiene que actualizarse (no se descarta).
        raise PrecondicionInvalidaError(
            "La garantia ahora es de la Orden: actualiza la pagina y cargala "
            "en «Garantia de la Orden»."
        )
    if _detalle(orden, detalle_id).garantia_dias == trabajo.garantia_dias:
        return orden
    return ajustar_garantia_detalle(
        orden,
        detalle_id=detalle_id,
        dias=trabajo.garantia_dias,
        motivo=trabajo.garantia_motivo or "",
        usuario=usuario,
        fecha=fecha,
    )


def _con_precio(
    orden: OrdenReparacion, detalle_id: str, trabajo, *, usuario, fecha
) -> OrdenReparacion:
    """Un precio acordado distinto del configurado (REQ011), con motivo.
    Se aplica antes de completar el ingreso, que autoriza el trabajo con
    este precio (DEC-AJ-98: con precio, queda autorizado al definirse)."""
    if trabajo.precio is None:
        return orden
    detalle = _detalle(orden, detalle_id)
    if detalle.precio_pendiente or detalle.precio == trabajo.precio:
        return orden
    return modificar_precio(
        orden,
        detalle_id=detalle_id,
        precio=trabajo.precio,
        motivo=trabajo.precio_motivo or "",
        usuario=usuario,
        fecha=fecha,
    )


def _detalle(orden: OrdenReparacion, detalle_id: str):
    for detalle in orden.reparaciones_detail:
        if detalle.id == detalle_id:
            return detalle
    raise PrecondicionInvalidaError(f"No se agrego el trabajo {detalle_id}.")
