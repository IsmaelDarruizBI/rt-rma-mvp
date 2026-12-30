"""Implementacion de referencia del dashboard, en Python (REQ022).

Cumple ``ReportesRepository`` calculando sobre los ``HechosOrden`` de las
Ordenes cargadas. Se usa:

- en modo JSON (desarrollo y pruebas sin PostgreSQL), donde no hay
  consultas agregadas; y
- como oraculo en ``tests/postgres``: el SQL de
  ``app.storage.postgres.reporting`` tiene que dar lo mismo sobre los mismos
  datos.

Carga todas las Ordenes: no es para PostgreSQL ni para volumen.
"""

from __future__ import annotations

import statistics
from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime

from app.repositories.reportes import (
    Cierres,
    ColumnaOrden,
    ConteoDia,
    ConteosHoy,
    FilaHistorico,
    Filtros,
    PaginaHistorico,
    Profundizacion,
    ResumenPeriodo,
    TipoCierre,
    TipoProfundizacion,
    Ventana,
)

from .definiciones import (
    HechosOrden,
    antiguedad_dias,
    dia_de,
    es_exitoso,
    tramo_de,
)

_DIA = 86400.0


def cumple(h: HechosOrden, filtros: Filtros) -> bool:
    """R1: la Orden cumple los filtros de dimension (una vez)."""
    return (
        (filtros.origen is None or h.origen == filtros.origen)
        and (filtros.tecnico is None or filtros.tecnico in h.tecnicos)
        and (filtros.tipo is None or filtros.tipo in h.tipos)
        and (
            filtros.garantia is None
            or h.indicador_garantia == filtros.garantia
        )
    )


def _en(instante: datetime | None, ventana: Ventana) -> bool:
    return instante is not None and ventana.inicio <= instante < ventana.fin


def abierta_en(h: HechosOrden, instante: datetime) -> bool:
    """B3: creada antes del instante y no cerrada en el."""
    return h.creada_en < instante and (
        h.cerrada_en is None or h.cerrada_en >= instante
    )


def _cierres(hechos: Iterable[HechosOrden]) -> Cierres:
    tipos = [h.tipo_cierre for h in hechos]
    return Cierres(
        total=len(tipos),
        entregadas=tipos.count(TipoCierre.ENTREGADA),
        sin_reparacion=tipos.count(TipoCierre.ENTREGADA_SIN_REPARACION),
        devueltas_rt=tipos.count(TipoCierre.DEVUELTA_RT),
        canceladas=tipos.count(TipoCierre.CANCELADA),
    )


def en_profundizacion(
    h: HechosOrden, p: Profundizacion, ahora: datetime
) -> bool:
    """El predicado de cada drill-down (el mismo que el numero)."""
    t = p.tipo
    if t is TipoProfundizacion.TODAS:
        return True
    if t is TipoProfundizacion.INGRESADAS:
        return _en(h.creada_en, Ventana(p.inicio, p.fin))
    if t is TipoProfundizacion.CERRADAS:
        return _en(h.cerrada_en, Ventana(p.inicio, p.fin)) and (
            not p.cierres or h.tipo_cierre in p.cierres
        )
    if t is TipoProfundizacion.ANULADAS:
        return _en(h.anulada_en, Ventana(p.inicio, p.fin))
    if t is TipoProfundizacion.PENDIENTES:
        return h.cerrada_en is None
    if t is TipoProfundizacion.PENDIENTES_AL:
        return abierta_en(h, p.inicio)
    if t is TipoProfundizacion.CODIGOS:
        return h.cerrada_en is None and h.codigo in p.codigos
    if t is TipoProfundizacion.TRAMO:
        return (
            h.cerrada_en is None
            and tramo_de(antiguedad_dias(h.creada_en, ahora)) == p.tramo
        )
    raise ValueError(t)


def _clave_orden(h: HechosOrden, columna: ColumnaOrden, ahora: datetime):
    """Misma semantica que el ORDER BY de PostgreSQL: los vacios al final
    en los dos sentidos, desempate por codigo."""
    if columna is ColumnaOrden.CODIGO:
        return h.codigo
    if columna is ColumnaOrden.CREADA_EN:
        return h.creada_en
    if columna is ColumnaOrden.CERRADA_EN:
        return h.cerrada_en
    if columna is ColumnaOrden.ANTIGUEDAD:
        return None if h.cerrada_en else (ahora - h.creada_en)
    if columna is ColumnaOrden.RESOLUCION:
        return (h.cerrada_en - h.creada_en) if h.cerrada_en else None
    raise ValueError(columna)


def ordenar(
    filas: list[HechosOrden],
    columna: ColumnaOrden,
    descendente: bool,
    ahora: datetime,
) -> list[HechosOrden]:
    por_codigo = sorted(filas, key=lambda h: h.codigo, reverse=descendente)
    con_valor = [
        h for h in por_codigo if _clave_orden(h, columna, ahora) is not None
    ]
    vacias = [h for h in por_codigo if _clave_orden(h, columna, ahora) is None]
    con_valor.sort(
        key=lambda h: _clave_orden(h, columna, ahora), reverse=descendente
    )
    return con_valor + vacias


def coincide_busqueda(h: HechosOrden, busqueda: str | None) -> bool:
    texto = (busqueda or "").strip().lower()
    return not texto or texto in h.codigo.lower() or texto in h.equipo.lower()


class ReportesEnMemoria:
    """``ReportesRepository`` sobre una lista de hechos."""

    def __init__(
        self,
        hechos: Callable[[], list[HechosOrden]],
        nombres: Callable[[], Mapping[str, str]] = dict,
    ) -> None:
        self._hechos = hechos
        self._nombres = nombres

    def _filtradas(self, filtros: Filtros) -> list[HechosOrden]:
        return [h for h in self._hechos() if cumple(h, filtros)]

    def conteos_hoy(
        self,
        filtros: Filtros,
        *,
        hoy: Ventana,
        ayer: Ventana,
        dias: tuple[Ventana, ...],
    ) -> ConteosHoy:
        filas = self._filtradas(filtros)
        return ConteosHoy(
            ingresadas_hoy=sum(_en(h.creada_en, hoy) for h in filas),
            ingresadas_ayer=sum(_en(h.creada_en, ayer) for h in filas),
            cierres_hoy=_cierres(h for h in filas if _en(h.cerrada_en, hoy)),
            cierres_ayer=_cierres(h for h in filas if _en(h.cerrada_en, ayer)),
            anuladas_hoy=sum(_en(h.anulada_en, hoy) for h in filas),
            pendientes=sum(h.cerrada_en is None for h in filas),
            pendientes_ayer=sum(abierta_en(h, ayer.fin) for h in filas),
            ingresos_por_dia=tuple(
                sum(_en(h.creada_en, d) for h in filas) for d in dias
            ),
            cierres_por_dia=tuple(
                sum(_en(h.cerrada_en, d) for h in filas) for d in dias
            ),
        )

    def conteos_por_dia(
        self, filtros: Filtros, periodo: Ventana
    ) -> dict[date, ConteoDia]:
        filas = self._filtradas(filtros)
        dias: set[date] = set()
        for h in filas:
            if _en(h.creada_en, periodo):
                dias.add(dia_de(h.creada_en))
            if _en(h.cerrada_en, periodo):
                dias.add(dia_de(h.cerrada_en))
        resultado: dict[date, ConteoDia] = {}
        for dia in dias:
            resultado[dia] = ConteoDia(
                ingresadas=sum(
                    _en(h.creada_en, periodo) and dia_de(h.creada_en) == dia
                    for h in filas
                ),
                cierres=_cierres(
                    h
                    for h in filas
                    if _en(h.cerrada_en, periodo)
                    and dia_de(h.cerrada_en) == dia
                ),
            )
        return resultado

    def pendientes_en(
        self, filtros: Filtros, instantes: tuple[datetime, ...]
    ) -> tuple[int, ...]:
        filas = self._filtradas(filtros)
        return tuple(sum(abierta_en(h, t) for h in filas) for t in instantes)

    def resumen_periodo(
        self, filtros: Filtros, periodo: Ventana
    ) -> ResumenPeriodo:
        filas = self._filtradas(filtros)
        ingresadas = [h for h in filas if _en(h.creada_en, periodo)]
        cerradas = [h for h in filas if _en(h.cerrada_en, periodo)]
        resolucion = [
            (h.cerrada_en - h.creada_en).total_seconds() / _DIA
            for h in cerradas
            if es_exitoso(h.tipo_cierre)
        ]
        hasta_lista = [
            (h.lista_en - h.creada_en).total_seconds() / _DIA
            for h in filas
            if _en(h.lista_en, periodo)
        ]
        return ResumenPeriodo(
            ingresadas=len(ingresadas),
            cierres=_cierres(cerradas),
            mediana_resolucion_dias=(
                statistics.median(resolucion) if resolucion else None
            ),
            promedio_resolucion_dias=(
                statistics.fmean(resolucion) if resolucion else None
            ),
            resueltas_para_mediana=len(resolucion),
            mediana_hasta_lista_dias=(
                statistics.median(hasta_lista) if hasta_lista else None
            ),
            ingresadas_ya_cerradas=sum(
                h.cerrada_en is not None for h in ingresadas
            ),
        )

    def antiguedad(self, filtros: Filtros, ahora: datetime) -> dict[str, int]:
        resultado: dict[str, int] = {}
        for h in self._filtradas(filtros):
            if h.cerrada_en is None:
                clave = tramo_de(antiguedad_dias(h.creada_en, ahora))
                resultado[clave] = resultado.get(clave, 0) + 1
        return resultado

    def abiertas(self, filtros: Filtros) -> tuple[str, ...]:
        return tuple(
            sorted(
                h.codigo
                for h in self._filtradas(filtros)
                if h.cerrada_en is None
            )
        )

    def huella_abiertas(self) -> str:
        # Sin cache en memoria: cada pedido recalcula.
        return ""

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
        filas = [
            h
            for h in self._filtradas(filtros)
            if en_profundizacion(h, profundizacion, ahora)
            and coincide_busqueda(h, busqueda)
        ]
        ordenadas = ordenar(filas, columna, descendente, ahora)
        fin = None if limite is None else desplazamiento + limite
        nombres = self._nombres()
        return PaginaHistorico(
            total=len(filas),
            filas=tuple(
                FilaHistorico(
                    codigo=h.codigo,
                    origen=h.origen,
                    estado_workflow=h.estado_workflow,
                    creada_en=h.creada_en,
                    cerrada_en=h.cerrada_en,
                    tipo_cierre=h.tipo_cierre,
                    equipo=h.equipo,
                    tecnico_id=h.tecnico_ultimo,
                    tecnico_nombre=(
                        nombres.get(h.tecnico_ultimo, h.tecnico_ultimo)
                        if h.tecnico_ultimo
                        else None
                    ),
                    indicador_garantia=h.indicador_garantia,
                )
                for h in ordenadas[desplazamiento:fin]
            ),
        )
