"""REQ023 (DEC-AJ-99): correcciones sin equivalente en el circuito operativo.

Las demas correcciones de una Orden entregada reutilizan los servicios de
siempre bajo el override (``edicion_administrativa``). Estas cuatro no
tienen uno, porque el circuito operativo las registra de otra forma (con
una Ejecucion, una reserva o la salida del equipo) y una correccion no debe
inventar esos registros:

- **T-02** ``registrar_trabajo_realizado``: un trabajo que se hizo y no se
  cargo. Nace COMPLETO, marcado como registrado por la correccion, sin
  Ejecucion, sin control tecnico y sin autorizacion del cliente (no hay
  ninguna decision que registrar: el trabajo ya se hizo y se entrego).
- **T-03** ``anular_trabajo``: un trabajo cargado por error. Reutiliza la
  cancelacion del Detalle (``cancelaciones._cancelar`` y el recalculo de
  ajustes) con el origen ``CORRECCION_ADMINISTRATIVA``, sin el paso
  PROC-REP-300: la Orden no vuelve al circuito. 16.11: tambien con una
  Garantia RMA vinculada (con aviso); las relaciones se conservan.
- **I-03** ``registrar_repuesto_usado``: un repuesto que se uso y no se
  registro. Un movimiento ``CONSUMO_POR_CORRECCION`` sin Ejecucion ni
  reserva. 16.8: nunca deja el stock negativo (primero se regulariza el
  inventario con sus servicios).
- **D-01 y D-02** ``corregir_entrega``: la fecha efectiva y los datos de
  quien retiro, sin tocar la entrega registrada (16.7).

Todas exigen el override vigente para la Orden y el permiso
``ORDEN_ENTREGADA_EDITAR``.
"""

from datetime import datetime
from decimal import Decimal

from app.domain.models import (
    CorreccionEntrega,
    EstadoReparacionDetail,
    Insumo,
    MovimientoInsumo,
    OrdenReparacion,
    OrigenCancelacion,
    OrigenDiagnostico,
    TipoMovimientoInsumo,
    TipoReparacion,
    Usuario,
)
from app.domain.models.lotes import ControlInsumo, SaldosDeInsumo

from . import permisos
from .autorizacion import validar_actor
from .cancelaciones import _cancelar, _recalcular_ajustes
from .compatibilidad import exigir_compatible
from .custodia import checkin_de
from .edicion_administrativa import (
    ACCION_EDICION_ADMINISTRATIVA,
    override_vigente,
    override_vigente_para,
)
from .exceptions import EntidadNoEncontradaError, PrecondicionInvalidaError
from .identificadores import nuevo_id
from .lotes import validar_salidas
from .precio_trabajo import PrecioManual, modelo_de, resolver_precio
from .reparaciones import _descripcion_para, _detalle_con_snapshot
from .workflow import registrar_accion_funcional

CERO = Decimal("0")


def _exigir_override(orden: OrdenReparacion, usuario: Usuario) -> str:
    """Valida el override y el permiso; devuelve el id de la edicion."""
    validar_actor(usuario, permisos.ORDEN_ENTREGADA_EDITAR)
    vigente = override_vigente()
    if (
        vigente is None
        or not override_vigente_para(orden)
        or vigente.usuario_id != usuario.id
    ):
        raise PrecondicionInvalidaError(
            "Esta correccion solo se registra dentro de la edicion "
            "administrativa de una Orden entregada."
        )
    return vigente.edicion_id


def _detalle(orden: OrdenReparacion, detalle_id: str):
    detalle = next(
        (d for d in orden.reparaciones_detail if d.id == detalle_id), None
    )
    if detalle is None:
        raise EntidadNoEncontradaError(
            f"La Orden {orden.id} no tiene el Detalle {detalle_id}."
        )
    return detalle


def registrar_trabajo_realizado(
    orden: OrdenReparacion,
    *,
    detalle_id: str,
    tipo_reparacion: TipoReparacion,
    usuario: Usuario,
    fecha: datetime,
    observaciones: str | None = None,
    descripcion: str | None = None,
    precio_manual: PrecioManual | None = None,
) -> OrdenReparacion:
    """T-02: agrega un trabajo que se realizo y no se registro.

    Mismo snapshot que un trabajo agregado (precio por ``resolver_precio``,
    garantia segun el check-in o la de la Orden) y compatible con el
    equipo. Nace COMPLETO; no tiene Ejecucion, control ni autorizacion. El
    precio se cobra como cualquier otro: el saldo resultante queda a la
    vista (16.6).
    """
    edicion_id = _exigir_override(orden, usuario)
    if not tipo_reparacion.activo:
        raise PrecondicionInvalidaError(
            f"El Tipo de Reparacion {tipo_reparacion.id} no esta activo."
        )
    exigir_compatible(tipo_reparacion, orden)
    if any(detalle.id == detalle_id for detalle in orden.reparaciones_detail):
        raise PrecondicionInvalidaError(
            f"La Orden ya tiene un Detalle con id {detalle_id}."
        )
    precio = resolver_precio(
        tipo_reparacion,
        modelo_equipo_id=modelo_de(orden),
        usuario=usuario,
        fecha=fecha,
        manual=precio_manual,
    )
    nueva = registrar_accion_funcional(
        orden,
        accion_id=ACCION_EDICION_ADMINISTRATIVA,
        accion="REGISTRAR_TRABAJO_REALIZADO",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle_id,
        observacion="Trabajo realizado registrado por correccion",
    )
    detalle = _detalle_con_snapshot(
        detalle_id=detalle_id,
        tipo_reparacion=tipo_reparacion,
        precio=precio,
        observaciones=observaciones,
        detalle_origen_id=None,
        checkin=checkin_de(orden),
        orden=orden,
        descripcion=_descripcion_para(tipo_reparacion, descripcion),
        origen_diagnostico=OrigenDiagnostico.RECEPCION,
    )
    nueva.reparaciones_detail.append(
        detalle.model_copy(
            update={
                "estado": EstadoReparacionDetail.COMPLETO,
                "registrado_por_correccion": edicion_id,
            }
        )
    )
    return nueva


def anular_trabajo(
    orden: OrdenReparacion,
    *,
    detalle_id: str,
    usuario: Usuario,
    motivo: str,
    fecha: datetime,
) -> OrdenReparacion:
    """T-03: anula un trabajo cargado por error (no realizado).

    Deja de cobrarse; los ajustes vigentes se recalculan como en cualquier
    cancelacion. Los repuestos consumidos no vuelven solos al stock: si
    corresponde, se devuelven con I-01. La Ejecucion, si la hubo, se
    conserva. 16.11: una Garantia RMA que lo referencie conserva el vinculo
    (``avisos_de_anulacion`` lo informa antes de guardar).
    """
    _exigir_override(orden, usuario)
    detalle = _detalle(orden, detalle_id)
    if detalle.estado is EstadoReparacionDetail.CANCELADO:
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle_id} ya esta cancelado."
        )
    motivo = (motivo or "").strip()
    if not motivo:
        raise PrecondicionInvalidaError("Anular un trabajo exige un motivo.")
    nueva = registrar_accion_funcional(
        orden,
        accion_id=ACCION_EDICION_ADMINISTRATIVA,
        accion="ANULAR_TRABAJO",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle_id,
        observacion=f"Motivo: {motivo}",
    )
    _cancelar(
        nueva,
        detalle_id,
        usuario=usuario,
        motivo=motivo,
        fecha=fecha,
        origen=OrigenCancelacion.CORRECCION_ADMINISTRATIVA,
    )
    return _recalcular_ajustes(orden, nueva, usuario, fecha)


def avisos_de_anulacion(
    orden: OrdenReparacion,
    detalle_id: str,
    relacionadas: list[OrdenReparacion],
) -> list[str]:
    """16.11: las Garantias RMA que referencian el trabajo a anular."""
    codigos = sorted(
        relacionada.id
        for relacionada in relacionadas
        if relacionada.orden_origen_id == orden.id
        and any(
            d.detalle_origen_id == detalle_id
            for d in relacionada.reparaciones_detail
        )
    )
    if not codigos:
        return []
    return [
        f"El trabajo {detalle_id} tiene una Garantia RMA vinculada "
        f"({', '.join(codigos)}): el vinculo se conserva."
    ]


def registrar_repuesto_usado(
    orden: OrdenReparacion,
    *,
    detalle_id: str,
    insumo: Insumo,
    cantidad: Decimal,
    usuario: Usuario,
    fecha: datetime,
    motivo: str | None = None,
    reservado: Decimal = CERO,
    lote_id: str | None = None,
    lotes: SaldosDeInsumo | None = None,
) -> OrdenReparacion:
    """I-03: registra un repuesto usado y no registrado.

    ``insumo`` es el del catalogo con el stock vigente (leido con el
    bloqueo de la transaccion) y ``reservado``, lo que reservan las demas
    Ordenes: cuenta el disponible. 16.8: si no alcanza, no se registra; el
    inventario se regulariza primero con sus servicios. El caller baja el
    stock fisico (como en un consumo).

    ``lote_id`` y ``lotes`` (saldos del insumo, ``application.lotes.
    estado_de_lotes``): en un insumo controlado por lote o serie la salida
    se valida como cualquier otra (``services.lotes.validar_salidas``): de
    un lote con saldo o del stock sin lote identificado.
    """
    _exigir_override(orden, usuario)
    detalle = _detalle(orden, detalle_id)
    if detalle.estado is EstadoReparacionDetail.CANCELADO:
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle_id} esta cancelado: no se le registran "
            "repuestos."
        )
    if cantidad <= CERO:
        raise PrecondicionInvalidaError("La cantidad es mayor que cero.")
    disponible = insumo.stock_fisico - reservado
    if disponible - cantidad < CERO:
        raise PrecondicionInvalidaError(
            f"El stock disponible de {insumo.nombre} ({disponible}, con "
            f"{reservado} reservado) no alcanza para registrar {cantidad}: "
            "primero se regulariza el inventario."
        )
    if lotes is not None and (
        lote_id is not None or insumo.control is not ControlInsumo.SIN_LOTE
    ):
        validar_salidas(insumo, lotes, [(lote_id, cantidad)])
    nueva = orden.model_copy(deep=True)
    nueva.movimientos_insumo.append(
        MovimientoInsumo(
            id=nuevo_id("MOV"),
            tipo=TipoMovimientoInsumo.CONSUMO_POR_CORRECCION,
            insumo_id=insumo.id,
            reparacion_detail_id=detalle_id,
            ejecucion_id=None,
            cantidad=cantidad,
            usuario_id=usuario.id,
            fecha=fecha,
            observacion=motivo,
            lote_id=lote_id,
        )
    )
    nueva.updated_at = fecha
    return nueva


def corregir_entrega(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    fecha: datetime,
    fecha_efectiva: datetime | None = None,
    recibido_por: str | None = None,
    identificacion_receptor: str | None = None,
    telefono_receptor: str | None = None,
    retira_otra_persona: bool | None = None,
    observaciones: str | None = None,
    motivo: str | None = None,
) -> OrdenReparacion:
    """D-01 y D-02: corrige la fecha efectiva y los datos de quien retiro.

    La entrega registrada se conserva tal cual; la correccion queda aparte,
    con su fecha. 16.7: la fecha efectiva es la que usan la garantia y los
    indicadores; no es una entrega nueva. No puede ser futura ni anterior
    al ingreso de la Orden.
    """
    edicion_id = _exigir_override(orden, usuario)
    if orden.entrega is None:
        raise PrecondicionInvalidaError(
            "La Orden no tiene una entrega registrada que corregir."
        )
    if fecha_efectiva is not None:
        if fecha_efectiva > fecha:
            raise PrecondicionInvalidaError(
                "La fecha efectiva de la entrega no puede ser futura."
            )
        if fecha_efectiva < orden.created_at:
            raise PrecondicionInvalidaError(
                "La fecha efectiva de la entrega no puede ser anterior al "
                "ingreso de la Orden."
            )
    textos = {
        "recibido_por": recibido_por,
        "identificacion_receptor": identificacion_receptor,
        "telefono_receptor": telefono_receptor,
        "observaciones": observaciones,
    }
    textos = {
        campo: (valor.strip() or None) if isinstance(valor, str) else None
        for campo, valor in textos.items()
    }
    if fecha_efectiva is None and retira_otra_persona is None and not any(
        textos.values()
    ):
        raise PrecondicionInvalidaError(
            "La correccion de la entrega no cambia nada."
        )
    nueva = registrar_accion_funcional(
        orden,
        accion_id=ACCION_EDICION_ADMINISTRATIVA,
        accion="CORREGIR_ENTREGA",
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=(
            "Entrega corregida"
            if fecha_efectiva is None
            else f"Fecha efectiva de la entrega: {fecha_efectiva.isoformat()}"
        ),
    )
    nueva.correcciones_entrega.append(
        CorreccionEntrega(
            id=nuevo_id("CEN"),
            edicion_id=edicion_id,
            fecha_efectiva=fecha_efectiva,
            retira_otra_persona=retira_otra_persona,
            usuario_id=usuario.id,
            fecha=fecha,
            motivo=(motivo or "").strip() or None,
            **textos,
        )
    )
    return nueva
