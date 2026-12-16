"""Plazo de garantia sugerido por Detalle segun el check-in (MVP v2).

El check-in es la verificacion de funciones basicas del equipo. Se
registra antes de entregarlo, con la reparacion terminada y aprobada
(UAT-009; antes se registraba al recibirlo). Si se pudieron verificar, el
taller sugiere la garantia completa; si no, una reducida. El plazo se
asigna a CADA Detalle y un empleado autorizado puede cambiarlo (un ajuste
manual nunca se pisa); el vencimiento siempre se cuenta desde la entrega
del equipo al cliente.

Sin check-in registrado (todavia no se hizo, RT interno o garantia RMA)
rige el plazo del Tipo de Reparacion, como hasta ahora.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo

GARANTIA_CON_CHECKIN_DIAS = 90
GARANTIA_SIN_CHECKIN_DIAS = 30
# Tope de un ajuste manual: evita un plazo cargado por error (dias de mas).
GARANTIA_MAXIMA_DIAS = 730


@dataclass(frozen=True)
class ParametrosGarantia:
    """DEC-AJ-93 (D-G1, D-G2, D-G11): los parametros generales de garantia
    segun el resultado del check-in. Valores iniciales aprobados por el PO:
    OK 90 dias, NO OK 30 dias (las dos causas de NO OK comparten el plazo).
    Se configuran en Configuracion; cada Orden nueva copia los vigentes al
    crearse."""

    dias_ok: int = GARANTIA_CON_CHECKIN_DIAS
    dias_no_ok: int = GARANTIA_SIN_CHECKIN_DIAS


def garantia_sugerida(
    checkin: bool | None,
    dias_del_tipo: int,
    con_checkin: int | None = None,
    sin_checkin: int | None = None,
) -> int:
    """Dias sugeridos para un Detalle segun el check-in.

    DEC-MI-01: los plazos con y sin check-in son los del Tipo de
    Reparacion (``None`` en un Detalle anterior: 90 y 30). Sin check-in
    rige el plazo del Tipo (ABI-39 sigue abierto).
    """
    if checkin is True:
        return (
            GARANTIA_CON_CHECKIN_DIAS if con_checkin is None else con_checkin
        )
    if checkin is False:
        return (
            GARANTIA_SIN_CHECKIN_DIAS if sin_checkin is None else sin_checkin
        )
    return dias_del_tipo


def vencimiento_garantia(
    fecha_inicio: datetime | None,
    garantia_dias: int,
    zona_horaria: tzinfo,
) -> date | None:
    """Ultimo dia de garantia: el dia (local) de la entrega + el plazo.

    ``None`` sin entrega todavia o con un plazo de 0 dias (sin garantia).
    Es el mismo calculo del comprobante de garantia y de la validacion de
    vigencia de una garantia RMA (PROC-REP-036, BR-REP-041).
    """
    if fecha_inicio is None or garantia_dias <= 0:
        return None
    dia_entrega = fecha_inicio.astimezone(zona_horaria).date()
    return dia_entrega + timedelta(days=garantia_dias)
