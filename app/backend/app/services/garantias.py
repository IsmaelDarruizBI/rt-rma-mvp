"""Plazo de garantia por Detalle: check-in y ajuste manual (MVP v2).

El plazo SUGERIDO lo fija el check-in (``app.domain.garantia``): la
verificacion de funciones basicas que Recepcion registra antes de
entregar el equipo, con la reparacion terminada y aprobada (UAT-009).
Hasta entonces rige el plazo del Tipo. Un empleado autorizado puede
cambiar el plazo DEFINITIVO de un Detalle con su motivo: se conservan el
sugerido, el definitivo y cada ajuste (quien, cuando, de cuanto a cuanto y
por que), y el check-in nunca pisa un ajuste. El vencimiento se sigue
calculando desde la entrega del equipo.
"""

from datetime import datetime

from app.domain.garantia import GARANTIA_MAXIMA_DIAS
from app.domain.models import (
    AjusteGarantia,
    EstadoControl,
    EstadoReparacionDetail,
    EstadoWorkflow,
    OrdenReparacion,
    RegistroCheckin,
    ResultadoCheckin,
    Usuario,
)
from app.domain.politicas import politica_de

from . import garantia_orden, permisos
from .autorizacion import validar_permiso
from .custodia import checkin_de
from .edicion_administrativa import (
    admite_cambios,
    admite_cambios_tras_la_entrega,
    override_vigente_para,
)
from .exceptions import DatosInvalidosError, PrecondicionInvalidaError
from .reparaciones import reaplicar_garantia_sugerida
from .tomas import buscar_detalle

ROLES_AJUSTE_GARANTIA = permisos.GARANTIA_AJUSTAR

# D-G16 (DEC-AJ-94): los textos del resultado del check-in.
TEXTO_RESULTADO_CHECKIN = {
    ResultadoCheckin.OK: "Check-in OK",
    ResultadoCheckin.FALLA: "Check-in NO OK: presenta fallas",
    ResultadoCheckin.NO_COMPROBABLE: "Check-in NO OK: no se pudo comprobar",
}
# Los mismos que entregan el equipo: el check-in es el paso previo.
ROLES_CHECKIN = permisos.CHECKIN


def _con_trabajos_realizados(orden: OrdenReparacion) -> bool:
    """Algun Detalle terminado y aprobado en control: tiene garantia."""
    return any(
        detalle.estado is EstadoReparacionDetail.COMPLETO
        and detalle.control_estado is EstadoControl.APROBADO
        for detalle in orden.reparaciones_detail
    )


def tiene_garantia(detalle) -> bool:
    """Un trabajo con garantia mayor a cero (DEC-MI-01): el plazo ajustado
    a mano si lo hay, o alguno de los plazos de su politica."""
    if detalle.ajustes_garantia:
        return detalle.garantia_dias > 0
    con = (
        90
        if detalle.garantia_con_checkin is None
        else detalle.garantia_con_checkin
    )
    sin = (
        30
        if detalle.garantia_sin_checkin is None
        else detalle.garantia_sin_checkin
    )
    return max(con, sin) > 0


def _con_trabajos_con_garantia(orden: OrdenReparacion) -> bool:
    """DEC-MI-01 (cierra ABI-37): algun trabajo realizado con garantia
    mayor a cero. Solo entonces el check-in se exige para entregar.

    D-G6 (DEC-AJ-93): en una Orden POR_ORDEN, la garantia de la Orden a
    definir o mayor a cero; a definir tambien exige el check-in."""
    if garantia_orden.es_por_orden(orden):
        return garantia_orden.tiene_garantia(orden)
    return any(
        tiene_garantia(d)
        for d in orden.reparaciones_detail
        if d.estado is EstadoReparacionDetail.COMPLETO
        and d.control_estado is EstadoControl.APROBADO
    )


_TERMINADAS = (EstadoWorkflow.ENTREGADA, EstadoWorkflow.CANCELADA)


def checkin_registrable(orden: OrdenReparacion) -> bool:
    """Se puede registrar (o corregir) el check-in ahora.

    VAL-30 (DEC-AJ-39): «Registrar Check-in» desde el Equipo de la Orden,
    en el Origen que lo usa para la garantia (``requiere_checkin_en_entrega``),
    en cualquier momento despues del alta y antes de la entrega: ya no
    espera a que la reparacion este lista (UAT-009 lo habia llevado al
    cierre). Notificar y cobrar no lo condicionan.
    """
    return (
        politica_de(orden.origen).requiere_checkin_en_entrega
        and orden.recepcion is not None
        and (
            # REQ023 (16.4): corregir el check-in de una Orden entregada.
            override_vigente_para(orden)
            or (
                orden.estado_workflow not in _TERMINADAS
                and not orden.esta_cerrada
                and orden.entrega is None
            )
        )
    )


def checkin_exigible_para_entrega(orden: OrdenReparacion) -> bool:
    """La entrega exige el check-in (DEC-MI-01, sin cambios con VAL-30): en
    el Origen que lo exige, con la reparacion lista y algun trabajo
    realizado con garantia mayor a cero."""
    return (
        checkin_registrable(orden)
        and orden.estado_workflow is EstadoWorkflow.REPARACION_LISTA
        and _con_trabajos_realizados(orden)
        and _con_trabajos_con_garantia(orden)
    )


def checkin_pendiente_para_entrega(orden: OrdenReparacion) -> bool:
    """Hay trabajos con garantia y todavia no hay check-in: no se entrega.

    Un check-in registrado antes (desde la Orden o, en una Orden anterior,
    el del ingreso) cumple. Sin trabajos realizados (sin reparacion) no hay
    garantia que definir.

    En una Orden POR_ORDEN solo cumple un check-in con resultado explicito
    (DEC-AJ-94): un registro sin resultado (lo deja solo el backend
    anterior, durante una vuelta atras) no se interpreta y la entrega pide
    registrar el resultado.
    """
    if not checkin_exigible_para_entrega(orden):
        return False
    if garantia_orden.es_por_orden(orden):
        return garantia_orden.resultado_vigente(orden) is None
    return checkin_de(orden) is None


def exigir_checkin_para_entrega(orden: OrdenReparacion) -> None:
    if checkin_pendiente_para_entrega(orden) and checkin_de(orden) is not None:
        # POR_ORDEN con un check-in del backend anterior (sin resultado).
        raise PrecondicionInvalidaError(
            "El check-in vigente es un registro anterior, sin resultado: "
            "registra el resultado (OK o NO OK, con su causa) antes de "
            "entregar."
        )
    if checkin_pendiente_para_entrega(orden):
        raise PrecondicionInvalidaError(
            "Falta registrar el check-in antes de entregar: indica si es "
            "OK o NO OK, con su causa (define la garantia)."
        )
    # DEC-AJ-93: una Orden POR_ORDEN con garantia no se entrega con la
    # garantia todavia a definir (p. ej. un check-in que dejo el backend
    # anterior sin reconciliar).
    if (
        garantia_orden.es_por_orden(orden)
        and checkin_exigible_para_entrega(orden)
        and orden.garantia.dias is None
    ):
        raise PrecondicionInvalidaError(
            "La garantia de la Orden sigue a definir: registra el check-in "
            "(OK o NO OK, con su causa) antes de entregar."
        )


def resultado_de(
    realizado: bool | None, resultado: ResultadoCheckin | None
) -> tuple[bool, ResultadoCheckin | None]:
    """DEC-AJ-94: ``realizado`` se deriva del resultado (verdadero solo con
    OK). Sin resultado vale el booleano de siempre, que solo admite una
    Orden POR_DETALLE (``registrar_checkin_de_entrega``). Datos faltantes
    o contradictorios: 422."""
    if resultado is None:
        if realizado is None:
            raise DatosInvalidosError(
                "Falta el resultado del check-in: OK o NO OK con su causa."
            )
        return realizado, None
    derivado = resultado is ResultadoCheckin.OK
    if realizado is not None and realizado is not derivado:
        raise DatosInvalidosError(
            "El resultado del check-in no coincide con «realizado»."
        )
    return derivado, resultado


def registrar_checkin_de_entrega(
    orden: OrdenReparacion,
    *,
    realizado: bool | None = None,
    usuario: Usuario,
    fecha: datetime,
    motivo: str | None = None,
    observaciones: str | None = None,
    resultado: ResultadoCheckin | None = None,
) -> OrdenReparacion:
    """Registra el check-in antes de la entrega y reasigna la garantia.

    VAL-30: desde la Orden en cualquier momento despues del alta, con una
    observacion opcional. Los efectos sobre la garantia son los de siempre.

    DEC-MI-05 (cierra ABI-32): cambiar un resultado ya registrado es una
    correccion y exige motivo; todos los registros se conservan y rige el
    ultimo. El comprobante final se genera al entregar, con el vigente.

    DEC-AJ-94 (REQ007.3): ``resultado`` OK, FALLA (NO OK: presenta fallas)
    o NO_COMPROBABLE (NO OK: no se pudo comprobar); ``realizado`` se deriva.
    Pasar de una causa de NO OK a la otra tambien es una correccion.

    ``realizado``: si se pudieron verificar las funciones basicas. Queda
    en ``DatosRecepcion.checkin`` (el mismo dato de siempre) con quien y
    cuando en ``registros_checkin``. En una Orden POR_DETALLE cada Detalle
    no cancelado recibe la garantia sugerida (90 o 30 dias); en una
    POR_ORDEN, la Orden (DEC-AJ-93) y su copia en los trabajos. El
    definitivo la sigue salvo que haya un ajuste manual. Se puede volver a
    registrar antes de entregar; repetir el mismo resultado no agrega nada
    (reintento).
    """
    validar_permiso(usuario, ROLES_CHECKIN)
    realizado, resultado = resultado_de(realizado, resultado)
    if not checkin_registrable(orden):
        raise PrecondicionInvalidaError(
            "El check-in se registra en una Orden de Cliente Externo abierta, "
            "antes de entregar el equipo."
        )
    if resultado is None and garantia_orden.es_por_orden(orden):
        # Una Orden POR_ORDEN exige el resultado explicito (DEC-AJ-94):
        # «realizado» solo (un cliente anterior, frontend en cache) no se
        # interpreta como OK. Si coincide con un resultado explicito ya
        # vigente es un reintento: no se registra nada ni se pierde la
        # causa. Cualquier otro caso se rechaza (422).
        vigente = garantia_orden.resultado_vigente(orden)
        if vigente is not None and checkin_de(orden) is realizado:
            return orden
        raise DatosInvalidosError(
            "Falta el resultado del check-in: OK o NO OK, con su causa "
            "(presenta fallas o no se pudo comprobar). Actualiza la pagina "
            "y volve a registrarlo."
        )

    observaciones = (observaciones or "").strip() or None
    registros = orden.recepcion.registros_checkin
    ultimo = registros[-1] if registros else None
    if (
        ultimo is not None
        and ultimo.realizado is realizado
        and ultimo.resultado == resultado
        and checkin_de(orden) is realizado
        and observaciones in (None, ultimo.observaciones)
    ):
        return orden

    motivo = (motivo or "").strip() or None
    anterior = checkin_de(orden)
    corrige = anterior is not None and (
        anterior is not realizado
        or (
            ultimo is not None
            and ultimo.resultado is not None
            and resultado is not None
            and ultimo.resultado is not resultado
        )
    )
    if corrige and motivo is None:
        raise DatosInvalidosError(
            "Corregir el check-in ya registrado exige un motivo."
        )
    nueva_orden = orden.model_copy(deep=True)
    nueva_orden.recepcion.datos.checkin = realizado
    nueva_orden.recepcion.registros_checkin.append(
        RegistroCheckin(
            realizado=realizado,
            resultado=resultado,
            usuario_id=usuario.id,
            fecha=fecha,
            motivo=motivo if anterior is not None else None,
            observaciones=observaciones,
        )
    )
    nueva_orden.updated_at = fecha
    if garantia_orden.es_por_orden(nueva_orden):
        return garantia_orden.aplicar_checkin(nueva_orden)
    return reaplicar_garantia_sugerida(nueva_orden)


def garantia_ajustable(orden: OrdenReparacion) -> bool:
    """La Orden admite ajustar plazos: abierta, sin cancelar ni entregar."""
    return (
        admite_cambios(orden)
        and orden.estado_workflow is not EstadoWorkflow.CANCELADA
        and admite_cambios_tras_la_entrega(orden)
    )


def ajustar_garantia_detalle(
    orden: OrdenReparacion,
    *,
    detalle_id: str,
    dias: int,
    motivo: str,
    usuario: Usuario,
    fecha: datetime,
) -> OrdenReparacion:
    """Cambia el plazo definitivo de garantia de UN Detalle.

    Antes de la entrega (despues, la garantia ya se emitio con su plazo).
    El sugerido no se toca; en un Detalle anterior a esta regla se
    conserva como sugerido el plazo que tenia.
    """
    validar_permiso(usuario, ROLES_AJUSTE_GARANTIA)
    if not garantia_ajustable(orden):
        raise PrecondicionInvalidaError(
            "La garantia solo se ajusta antes de entregar el equipo, en una "
            "Orden abierta y no cancelada."
        )
    if garantia_orden.es_por_orden(orden):
        raise PrecondicionInvalidaError(
            "La garantia es de la Orden (DEC-AJ-93): se ajusta en la Orden, "
            "no en cada trabajo."
        )
    detalle = buscar_detalle(orden, detalle_id)
    if detalle.estado is EstadoReparacionDetail.CANCELADO:
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle_id} esta cancelado: no tiene garantia."
        )
    if dias < 0 or dias > GARANTIA_MAXIMA_DIAS:
        raise DatosInvalidosError(
            f"El plazo de garantia debe estar entre 0 y "
            f"{GARANTIA_MAXIMA_DIAS} dias."
        )
    motivo = (motivo or "").strip()
    if not motivo:
        raise DatosInvalidosError(
            "Ajustar la garantia exige indicar el motivo."
        )
    if dias == detalle.garantia_dias:
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle_id} ya tiene {dias} dias de garantia."
        )

    nueva_orden = orden.model_copy(deep=True)
    ajustado = buscar_detalle(nueva_orden, detalle_id)
    if ajustado.garantia_dias_sugerida is None:
        ajustado.garantia_dias_sugerida = ajustado.garantia_dias
    ajustado.ajustes_garantia.append(
        AjusteGarantia(
            dias_anteriores=ajustado.garantia_dias,
            dias_nuevos=dias,
            motivo=motivo,
            usuario_id=usuario.id,
            fecha=fecha,
        )
    )
    ajustado.garantia_dias = dias
    nueva_orden.updated_at = fecha
    return nueva_orden


def ajustar_garantia_de_orden(
    orden: OrdenReparacion,
    *,
    dias: int,
    motivo: str,
    usuario: Usuario,
    fecha: datetime,
) -> OrdenReparacion:
    """D-G7 (DEC-AJ-93): cambia la garantia definitiva de la Orden.

    Con ``GARANTIA_AJUSTAR`` (configurable desde Roles y permisos), antes de
    la entrega, de 0 a 730 dias y con motivo; queda auditado (append-only)
    y se copia a los trabajos. El check-in posterior no lo pisa."""
    validar_permiso(usuario, ROLES_AJUSTE_GARANTIA)
    if not garantia_ajustable(orden):
        raise PrecondicionInvalidaError(
            "La garantia solo se ajusta antes de entregar el equipo, en una "
            "Orden abierta y no cancelada."
        )
    return garantia_orden.ajustar(
        orden, dias=dias, motivo=motivo, usuario=usuario, fecha=fecha
    )
