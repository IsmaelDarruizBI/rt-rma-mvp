"""Dashboard operativo (REQ022, DEC-AJ-95): contrato de lectura.

Lo que el dashboard le pide a la persistencia: conteos y una pagina de
filas, nunca las Ordenes completas. PostgreSQL lo resuelve con consultas
agregadas (``app.storage.postgres.reporting``); en modo JSON, la
implementacion de referencia en Python
(``app.application.reporting.referencia``) calcula lo mismo sobre las
Ordenes cargadas. Las dos aplican las mismas reglas (R1 a R6 del
diccionario, ``docs/reportes-diccionario-indicadores.md``):

- R1. Una Orden se cuenta una sola vez: los filtros por tecnico o por tipo
  de reparacion eligen Ordenes con ``EXISTS``, nunca multiplican filas.
- R2. Los dias se cortan en ``America/Argentina/Cordoba`` (UTC-3 fijo, sin
  horario de verano). La capa de aplicacion pasa los limites de cada dia
  como instantes UTC; PostgreSQL agrupa por dia con ``AT TIME ZONE``.
- R3. Cerrada = fin del proceso: ``rma.orden.cerrada_en`` no nulo.
- R4. Tipo de cierre derivado de datos existentes (``TipoCierre``).
- R5. Una Garantia RMA es un ingreso nuevo (otra Orden).
- R6. Las cancelaciones se informan como tipo de cierre; no se restan.

Solo lectura: nada de esto escribe.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from enum import StrEnum
from typing import Protocol

# R2. Cordoba no tiene horario de verano desde 2009: UTC-3 fijo. En SQL se
# usa el nombre de la zona (``ZONA_SQL``), no el desfase.
ZONA_SQL = "America/Argentina/Cordoba"
ZONA_CORDOBA = timezone(timedelta(hours=-3), ZONA_SQL)


class TipoCierre(StrEnum):
    """R4: como termino el proceso de una Orden cerrada."""

    ENTREGADA = "ENTREGADA"
    ENTREGADA_SIN_REPARACION = "ENTREGADA_SIN_REPARACION"
    DEVUELTA_RT = "DEVUELTA_RT"
    CANCELADA = "CANCELADA"


# D-E5-02: cierre exitoso = reparada y entregada, o devuelta a Gestion RT.
CIERRE_EXITOSO = (TipoCierre.ENTREGADA, TipoCierre.DEVUELTA_RT)


@dataclass(frozen=True)
class Tramo:
    """Tramo de antiguedad (dias corridos desde el ingreso): ``minimo``
    incluido, ``maximo`` excluido (``None``: sin tope). D-E5-08: son
    descriptivos, no definen demora."""

    clave: str
    nombre: str
    minimo: int
    maximo: int | None


TRAMOS_ANTIGUEDAD = (
    Tramo("0-2", "0 a 2 días", 0, 3),
    Tramo("3-7", "3 a 7 días", 3, 8),
    Tramo("8-14", "8 a 14 días", 8, 15),
    Tramo("15-30", "15 a 30 días", 15, 31),
    Tramo("31+", "Más de 30 días", 31, None),
)


def tramo(clave: str) -> Tramo:
    for candidato in TRAMOS_ANTIGUEDAD:
        if candidato.clave == clave:
            return candidato
    raise KeyError(clave)


@dataclass(frozen=True)
class Filtros:
    """Filtros de dimension, validos para todos los bloques.

    ``tecnico``: codigo de un usuario con alguna Ejecucion en la Orden.
    ``tipo``: codigo de un Tipo de reparacion de algun trabajo vigente (no
    cancelado) de la Orden. ``origen``: el de la Orden. ``garantia``
    (REQ024, DEC-AJ-100): el indicador «Es una garantia» (marcado, o una
    Garantia RMA por su Origen); ``None`` no filtra.
    """

    origen: str | None = None
    tecnico: str | None = None
    tipo: str | None = None
    garantia: bool | None = None


class TipoProfundizacion(StrEnum):
    """Que conjunto de Ordenes muestra el historico (drill-down).

    Cada uno es el MISMO predicado con el que se calculo el numero en que
    se hizo clic.
    """

    TODAS = "todas"
    INGRESADAS = "ingresadas"  # creada_en en [inicio, fin)
    CERRADAS = "cerradas"  # cerrada_en en [inicio, fin), opcional por tipo
    ANULADAS = "anuladas"  # anulacion registrada en [inicio, fin)
    PENDIENTES = "pendientes"  # abiertas ahora
    PENDIENTES_AL = "pendientes_al"  # abiertas en el instante ``inicio``
    CODIGOS = "codigos"  # abiertas con esos codigos (situacion, etapa)
    TRAMO = "tramo"  # abiertas con esa antiguedad


@dataclass(frozen=True)
class Profundizacion:
    tipo: TipoProfundizacion = TipoProfundizacion.TODAS
    inicio: datetime | None = None
    fin: datetime | None = None
    cierres: tuple[TipoCierre, ...] = ()
    codigos: tuple[str, ...] = ()
    tramo: str | None = None


class ColumnaOrden(StrEnum):
    CODIGO = "codigo"
    CREADA_EN = "creada_en"
    ANTIGUEDAD = "antiguedad"
    CERRADA_EN = "cerrada_en"
    RESOLUCION = "resolucion"


@dataclass(frozen=True)
class Ventana:
    """Un intervalo [inicio, fin) de instantes UTC."""

    inicio: datetime
    fin: datetime


@dataclass(frozen=True)
class Cierres:
    total: int = 0
    entregadas: int = 0
    sin_reparacion: int = 0
    devueltas_rt: int = 0
    canceladas: int = 0

    @property
    def exitosas(self) -> int:
        return self.entregadas + self.devueltas_rt


@dataclass(frozen=True)
class ConteosHoy:
    """A1, A2, A2b y A3 con la comparacion de D-E5-07 (ayer, mismo horario
    transcurrido)."""

    ingresadas_hoy: int
    ingresadas_ayer: int
    cierres_hoy: Cierres
    cierres_ayer: Cierres
    anuladas_hoy: int
    pendientes: int
    pendientes_ayer: int
    ingresos_por_dia: tuple[int, ...]
    cierres_por_dia: tuple[int, ...]


@dataclass(frozen=True)
class ConteoDia:
    ingresadas: int = 0
    cierres: Cierres = field(default_factory=Cierres)


@dataclass(frozen=True)
class ResumenPeriodo:
    """E2 a E5 y los totales del periodo."""

    ingresadas: int
    cierres: Cierres
    mediana_resolucion_dias: float | None
    promedio_resolucion_dias: float | None
    resueltas_para_mediana: int
    mediana_hasta_lista_dias: float | None
    ingresadas_ya_cerradas: int


@dataclass(frozen=True)
class FilaHistorico:
    """Una fila del historico. Sin datos del cliente, IMEI, PIN ni
    importes (D-E5-11)."""

    codigo: str
    origen: str
    estado_workflow: str
    creada_en: datetime
    cerrada_en: datetime | None
    tipo_cierre: TipoCierre | None
    equipo: str
    tecnico_id: str | None
    tecnico_nombre: str | None
    # REQ024 (DEC-AJ-100): informativo.
    indicador_garantia: bool = False


@dataclass(frozen=True)
class PaginaHistorico:
    total: int
    filas: tuple[FilaHistorico, ...]


class ReportesRepository(Protocol):
    """Consultas agregadas del dashboard (solo PostgreSQL)."""

    def conteos_hoy(
        self,
        filtros: Filtros,
        *,
        hoy: Ventana,
        ayer: Ventana,
        dias: tuple[Ventana, ...],
    ) -> ConteosHoy:
        """``hoy`` y ``ayer`` terminan en el mismo horario transcurrido;
        ``dias``, los ultimos dias completos para el minigrafico."""
        ...

    def conteos_por_dia(
        self, filtros: Filtros, periodo: Ventana
    ) -> dict[date, ConteoDia]:
        """Ingresos y cierres por dia de Cordoba dentro del periodo."""
        ...

    def pendientes_en(
        self, filtros: Filtros, instantes: tuple[datetime, ...]
    ) -> tuple[int, ...]:
        """B3: Ordenes creadas antes de cada instante y no cerradas en el."""
        ...

    def resumen_periodo(
        self, filtros: Filtros, periodo: Ventana
    ) -> ResumenPeriodo: ...

    def antiguedad(self, filtros: Filtros, ahora: datetime) -> dict[str, int]:
        """E1: abiertas por tramo (clave de ``TRAMOS_ANTIGUEDAD``)."""
        ...

    def abiertas(self, filtros: Filtros) -> tuple[str, ...]:
        """Codigos de las Ordenes abiertas que cumplen los filtros."""
        ...

    def huella_abiertas(self) -> str:
        """Cambia cada vez que cambia alguna Orden abierta (o el conjunto):
        valida el cache de las situaciones."""
        ...

    def historico(
        self,
        filtros: Filtros,
        profundizacion: Profundizacion,
        *,
        ahora: datetime,
        busqueda: str | None,
        columna: ColumnaOrden,
        descendente: bool,
        limite: int | None,
        desplazamiento: int,
    ) -> PaginaHistorico:
        """Las Ordenes del predicado, ordenadas y paginadas en la base
        (``limite`` ``None``: todas, para el CSV)."""
        ...
