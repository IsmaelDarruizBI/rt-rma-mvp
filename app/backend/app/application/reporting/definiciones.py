"""Definiciones del dashboard operativo (REQ022, DEC-AJ-95).

Fuente unica de lo que significa cada indicador, para el backend y para el
diccionario (``docs/reportes-diccionario-indicadores.md``). Las mismas
definiciones alimentan el numero y su drill-down. Las reglas comunes (R1 a
R6) estan en ``app.repositories.reportes``.

- ``INDICADORES``: catalogo (nombre, definicion, alcance, confiabilidad).
- ``hechos_de``: los datos de una Orden que usan los indicadores, sacados
  del agregado de dominio. Es la definicion de referencia: la implementacion
  en Python (modo JSON) la usa, y las pruebas de PostgreSQL comparan el SQL
  contra ella.
- Calendario de Cordoba: dias, ventanas y baldes del periodo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from enum import StrEnum

from app.domain.models import (
    EstadoReparacionDetail,
    EstadoWorkflow,
    OrdenReparacion,
    OrigenOrden,
    TipoReferenciaHistorial,
)
from app.repositories.reportes import (
    CIERRE_EXITOSO,
    TRAMOS_ANTIGUEDAD,
    ZONA_CORDOBA,
    TipoCierre,
    Ventana,
)
from app.services.edicion_administrativa import (
    fecha_efectiva_corregida,
    tecnico_vigente,
)

__all__ = [
    "CIERRE_EXITOSO",
    "INDICADORES",
    "TRAMOS_ANTIGUEDAD",
    "ZONA_CORDOBA",
    "Granularidad",
    "HechosOrden",
    "Indicador",
    "balde_de",
    "baldes",
    "dia_de",
    "granularidad_para",
    "hechos_de",
    "inicio_del_dia",
    "ventana_de_dias",
]


class Alcance(StrEnum):
    HOY = "hoy"  # flujo del dia calendario de Cordoba
    INSTANTE = "instante"  # foto de la situacion actual
    PERIODO = "periodo"  # flujo del rango elegido


class Confiabilidad(StrEnum):
    CONFIABLE = "confiable"
    CON_LIMITACIONES = "con_limitaciones"


@dataclass(frozen=True)
class Indicador:
    clave: str
    nombre: str
    definicion: str
    alcance: Alcance
    confiabilidad: Confiabilidad
    drill: str | None  # TipoProfundizacion que lista sus Ordenes


INDICADORES: tuple[Indicador, ...] = (
    Indicador(
        "A1",
        "Ingresadas hoy",
        "Órdenes creadas hoy (creada_en), comparadas con las creadas ayer "
        "hasta el mismo horario.",
        Alcance.HOY,
        Confiabilidad.CONFIABLE,
        "ingresadas",
    ),
    Indicador(
        "A2",
        "Cerradas hoy",
        "Órdenes que terminaron su proceso hoy (cerrada_en), con el tipo "
        "de cierre: entregadas, sin reparación, devueltas a Gestión RT y "
        "canceladas.",
        Alcance.HOY,
        Confiabilidad.CONFIABLE,
        "cerradas",
    ),
    Indicador(
        "A2b",
        "Anuladas hoy",
        "Órdenes cuya anulación se registró hoy, aunque el equipo siga en "
        "el local.",
        Alcance.HOY,
        Confiabilidad.CONFIABLE,
        "anuladas",
    ),
    Indicador(
        "A3",
        "Pendientes",
        "Órdenes abiertas ahora (cerrada_en vacío), incluidas las listas "
        "para entregar y las canceladas a devolver.",
        Alcance.INSTANTE,
        Confiabilidad.CONFIABLE,
        "pendientes",
    ),
    Indicador(
        "A4",
        "Listas para entregar",
        "Órdenes abiertas con la situación operativa LISTA_PARA_ENTREGAR. "
        "En Equipos RT: listas para devolver a Gestión RT.",
        Alcance.INSTANTE,
        Confiabilidad.CON_LIMITACIONES,
        "codigos",
    ),
    Indicador(
        "B1",
        "Ingresadas por período",
        "Órdenes creadas en cada día, semana o mes del período.",
        Alcance.PERIODO,
        Confiabilidad.CONFIABLE,
        "ingresadas",
    ),
    Indicador(
        "B2",
        "Cerradas por período",
        "Órdenes cerradas en cada día, semana o mes del período.",
        Alcance.PERIODO,
        Confiabilidad.CONFIABLE,
        "cerradas",
    ),
    Indicador(
        "B3",
        "Pendientes al cierre de cada balde",
        "Órdenes creadas antes del fin del balde y no cerradas en ese "
        "instante. Se reconstruye con creada_en y cerrada_en, nunca con el "
        "estado actual.",
        Alcance.PERIODO,
        Confiabilidad.CONFIABLE,
        "pendientes_al",
    ),
    Indicador(
        "C1",
        "Pendientes por etapa",
        "Cada Orden abierta en una sola etapa, la de su situación "
        "operativa principal.",
        Alcance.INSTANTE,
        Confiabilidad.CON_LIMITACIONES,
        "codigos",
    ),
    Indicador(
        "D1",
        "Histórico de Órdenes",
        "Lista paginada con los mismos predicados que cada número.",
        Alcance.PERIODO,
        Confiabilidad.CONFIABLE,
        "todas",
    ),
    Indicador(
        "E1",
        "Pendientes por antigüedad",
        "Días corridos desde el ingreso, en tramos descriptivos (sin "
        "umbral de demora).",
        Alcance.INSTANTE,
        Confiabilidad.CONFIABLE,
        "tramo",
    ),
    Indicador(
        "E2",
        "Tiempo de resolución (mediana)",
        "Días de la creación al cierre exitoso, para los cierres exitosos "
        "del período.",
        Alcance.PERIODO,
        Confiabilidad.CONFIABLE,
        None,
    ),
    Indicador(
        "E3",
        "Tiempo hasta «reparación lista» (mediana)",
        "Días de la creación al último paso PROC-REP-240, para las "
        "Órdenes que quedaron listas en el período.",
        Alcance.PERIODO,
        Confiabilidad.CON_LIMITACIONES,
        None,
    ),
    Indicador(
        "E4",
        "Cierres por ingreso",
        "Cerradas del período dividido ingresadas del período (flujo, no "
        "cohorte).",
        Alcance.PERIODO,
        Confiabilidad.CONFIABLE,
        None,
    ),
    Indicador(
        "E5",
        "Ingresadas ya cerradas",
        "De las ingresadas en el período, la parte que ya cerró.",
        Alcance.PERIODO,
        Confiabilidad.CONFIABLE,
        None,
    ),
)


# --- Hechos de una Orden (definicion de referencia) -------------------------

_ANULACION = (("PROC-REP-308", "PROC-REP-306"), ("PROC-REP-305",))


@dataclass(frozen=True)
class HechosOrden:
    codigo: str
    origen: str
    estado_workflow: str
    creada_en: datetime
    cerrada_en: datetime | None
    tipo_cierre: TipoCierre | None
    anulada_en: datetime | None
    lista_en: datetime | None
    equipo: str
    tecnicos: frozenset[str]
    tecnico_ultimo: str | None
    tipos: frozenset[str]
    # REQ024 (DEC-AJ-100).
    indicador_garantia: bool = False


def _ultimo_paso(orden: OrdenReparacion, *nodos: str) -> datetime | None:
    fechas = [
        paso.fecha
        for paso in orden.historial
        if paso.tipo_referencia is TipoReferenciaHistorial.PROCESS_NODE
        and paso.referencia_id in nodos
    ]
    return max(fechas, default=None)


def tipo_de_cierre(orden: OrdenReparacion) -> TipoCierre | None:
    """R4. ``None`` si la Orden sigue abierta."""
    if not orden.esta_cerrada:
        return None
    if orden.estado_workflow is EstadoWorkflow.CANCELADA:
        return TipoCierre.CANCELADA
    if orden.origen is OrigenOrden.RT_INTERNO:
        return TipoCierre.DEVUELTA_RT
    if _ultimo_paso(orden, "PROC-REP-069") is not None:
        return TipoCierre.ENTREGADA_SIN_REPARACION
    return TipoCierre.ENTREGADA


def anulada_en(orden: OrdenReparacion) -> datetime | None:
    """La anulacion de una Orden CANCELADA (PROC-REP-308/306; antes de
    REQ001, PROC-REP-305): la misma regla que ``anulacion_de``."""
    if orden.estado_workflow is not EstadoWorkflow.CANCELADA:
        return None
    for nodos in _ANULACION:
        fecha = _ultimo_paso(orden, *nodos)
        if fecha is not None:
            return fecha
    return None


def cerrada_en(orden: OrdenReparacion) -> datetime | None:
    """La fecha de cierre de los reportes, la misma que PostgreSQL.

    PostgreSQL guarda en ``rma.orden.cerrada_en`` el instante del primer
    guardado con la Orden cerrada (``updated_at``) y no lo cambia despues.
    REQ023 (DEC-AJ-99, 16.7): con la entrega corregida rige su fecha
    efectiva; una edicion administrativa no es un cierre nuevo. Una Orden
    editada siempre esta ENTREGADA y su cierre fue el registro de la
    entrega: ``entrega.fecha`` es ese instante (el comando usa la misma
    fecha para la entrega, sus pasos y ``updated_at``).
    """
    if not orden.esta_cerrada:
        return None
    efectiva = fecha_efectiva_corregida(orden)
    if efectiva is not None:
        return efectiva
    if orden.ediciones_administrativas and orden.entrega is not None:
        return orden.entrega.fecha
    return orden.updated_at


def hechos_de(orden: OrdenReparacion) -> HechosOrden:
    ultima = max(
        orden.ejecuciones, key=lambda e: (e.inicio, e.id), default=None
    )
    return HechosOrden(
        codigo=orden.id,
        origen=orden.origen.value,
        estado_workflow=orden.estado_workflow.value,
        creada_en=orden.created_at,
        cerrada_en=cerrada_en(orden),
        tipo_cierre=tipo_de_cierre(orden),
        anulada_en=anulada_en(orden),
        lista_en=_ultimo_paso(orden, "PROC-REP-240"),
        equipo=f"{orden.equipo.marca} {orden.equipo.modelo}".strip(),
        # REQ023 (T-05): el tecnico vigente, con la correccion aplicada.
        tecnicos=frozenset(
            tecnico_vigente(orden, e) for e in orden.ejecuciones
        ),
        tecnico_ultimo=tecnico_vigente(orden, ultima) if ultima else None,
        tipos=frozenset(
            d.tipo_reparacion_id
            for d in orden.reparaciones_detail
            if d.estado is not EstadoReparacionDetail.CANCELADO
        ),
        indicador_garantia=orden.indicador_garantia,
    )


# --- Calendario de Cordoba ---------------------------------------------------


def dia_de(instante: datetime) -> date:
    """R2: el dia calendario de Cordoba de un instante."""
    return instante.astimezone(ZONA_CORDOBA).date()


def inicio_del_dia(dia: date) -> datetime:
    """Las 00:00 de Cordoba de ese dia, como instante UTC."""
    return datetime.combine(dia, time(0), ZONA_CORDOBA).astimezone(
        timezone.utc
    )


def ventana_de_dias(desde: date, hasta: date) -> Ventana:
    """Los dias ``desde`` a ``hasta`` (incluidos) de Cordoba."""
    return Ventana(inicio_del_dia(desde), inicio_del_dia(hasta + timedelta(1)))


class Granularidad(StrEnum):
    DIA = "dia"
    SEMANA = "semana"
    MES = "mes"


def granularidad_para(desde: date, hasta: date) -> Granularidad:
    """Dia hasta 45 dias; semana hasta 180; mes por encima."""
    dias = (hasta - desde).days + 1
    if dias <= 45:
        return Granularidad.DIA
    if dias <= 180:
        return Granularidad.SEMANA
    return Granularidad.MES


def balde_de(dia: date, granularidad: Granularidad) -> date:
    """El dia, el lunes de su semana o el primer dia del mes."""
    if granularidad is Granularidad.DIA:
        return dia
    if granularidad is Granularidad.MES:
        return dia.replace(day=1)
    return dia - timedelta(days=dia.weekday())


@dataclass(frozen=True)
class Balde:
    clave: date
    desde: date
    hasta: date


def baldes(
    desde: date, hasta: date, granularidad: Granularidad
) -> tuple[Balde, ...]:
    """Los baldes del periodo, recortados a ``desde`` y ``hasta``."""
    resultado: list[Balde] = []
    dia = desde
    while dia <= hasta:
        clave = balde_de(dia, granularidad)
        if resultado and resultado[-1].clave == clave:
            resultado[-1] = Balde(clave, resultado[-1].desde, dia)
        else:
            resultado.append(Balde(clave, dia, dia))
        dia += timedelta(days=1)
    return tuple(resultado)


def es_exitoso(tipo: TipoCierre | None) -> bool:
    return tipo in CIERRE_EXITOSO


def tramo_de(dias: int) -> str:
    for candidato in TRAMOS_ANTIGUEDAD:
        if dias >= candidato.minimo and (
            candidato.maximo is None or dias < candidato.maximo
        ):
            return candidato.clave
    return TRAMOS_ANTIGUEDAD[0].clave


def antiguedad_dias(creada_en: datetime, ahora: datetime) -> int:
    """Dias corridos (periodos de 24 h) desde el ingreso."""
    return max(0, int((ahora - creada_en).total_seconds() // 86400))
