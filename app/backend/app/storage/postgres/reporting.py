"""Dashboard operativo en PostgreSQL (REQ022, DEC-AJ-95).

Consultas de solo lectura y agregadas: la base devuelve conteos, medianas y
una pagina de filas; nunca se cargan Ordenes completas. Todas parten del
mismo conjunto ``h`` (``_HECHOS``): una fila por Orden (R1), con los
filtros de dimension aplicados con ``EXISTS`` y el tipo de cierre derivado
(R4). Los predicados de cada indicador se escriben UNA vez (funciones
``_ingresada``, ``_cerrada``...) y se usan tanto en el conteo como en el
drill-down del historico: el numero y su lista salen del mismo texto.

La referencia en Python es ``app.application.reporting.referencia``;
``tests/postgres/test_reportes_dashboard_postgres.py`` compara las dos.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import LiteralString

from app.repositories.reportes import (
    TRAMOS_ANTIGUEDAD,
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
    tramo,
)

from .consultas import LECTURA, Consulta, consulta
from .transaccion import UnidadDeTrabajoPostgres

# --- Conjunto base: una fila por Orden ---------------------------------------

# REQ023 (16.7): cerrada_en es la fecha efectiva de la entrega corregida, si la
# hay (rma.correccion_entrega); una edicion no es una entrega nueva.

_HECHOS: LiteralString = """
    SELECT o.id, o.codigo, o.origen, o.estado_workflow, o.creada_en,
           (o.es_garantia OR o.origen = 'RMA_GARANTIA_REPARACION')
             AS indicador_garantia,
           coalesce((SELECT ce.fecha_efectiva FROM rma.correccion_entrega ce
                      WHERE ce.orden_id = o.id
                        AND ce.fecha_efectiva IS NOT NULL
                      ORDER BY ce.posicion DESC
                      LIMIT 1), o.cerrada_en) AS cerrada_en,
           btrim(o.equipo_marca || ' ' || o.equipo_modelo) AS equipo,
           CASE
             WHEN o.cerrada_en IS NULL THEN NULL
             WHEN o.estado_workflow = 'CANCELADA' THEN 'CANCELADA'
             WHEN o.origen = 'RT_INTERNO' THEN 'DEVUELTA_RT'
             WHEN EXISTS (
               SELECT 1 FROM rma.evento_negocio ev
                WHERE ev.orden_id = o.id
                  AND ev.historial_tipo_referencia = 'PROCESS_NODE'
                  AND ev.historial_referencia_id = 'PROC-REP-069')
               THEN 'ENTREGADA_SIN_REPARACION'
             ELSE 'ENTREGADA'
           END AS tipo_cierre,
           CASE WHEN o.estado_workflow = 'CANCELADA' THEN coalesce(
             (SELECT max(ev.ocurrido_en) FROM rma.evento_negocio ev
               WHERE ev.orden_id = o.id
                 AND ev.historial_tipo_referencia = 'PROCESS_NODE'
                 AND ev.historial_referencia_id
                     IN ('PROC-REP-308', 'PROC-REP-306')),
             (SELECT max(ev.ocurrido_en) FROM rma.evento_negocio ev
               WHERE ev.orden_id = o.id
                 AND ev.historial_tipo_referencia = 'PROCESS_NODE'
                 AND ev.historial_referencia_id = 'PROC-REP-305'))
           END AS anulada_en
      FROM rma.orden o
     WHERE (%(origen)s::text IS NULL OR o.origen = %(origen)s::text)
       AND (%(garantia)s::boolean IS NULL
            OR (o.es_garantia OR o.origen = 'RMA_GARANTIA_REPARACION')
               = %(garantia)s::boolean)
       AND (%(tecnico)s::text IS NULL OR EXISTS (
             SELECT 1 FROM rma.ejecucion e
               JOIN rma.usuario u ON u.id = e.usuario_id
              WHERE e.orden_id = o.id
                AND coalesce((SELECT c->>'nuevo'
                                FROM rma.edicion_administrativa ea
                                CROSS JOIN LATERAL
                                      jsonb_array_elements(ea.cambios) c
                               WHERE ea.orden_id = e.orden_id
                                 AND c->>'operacion' = 'CORREGIR_EJECUCION'
                                 AND c->>'entidad_id' = e.codigo
                                 AND c->>'campo' = 'usuario_id'
                               ORDER BY ea.posicion DESC LIMIT 1),
                             u.codigo) = %(tecnico)s::text))
       AND (%(tipo)s::text IS NULL OR EXISTS (
             SELECT 1 FROM rma.detalle d
               JOIN rma.detalle_version v ON v.detalle_id = d.id
               JOIN rma.tipo_reparacion t ON t.id = v.tipo_reparacion_id
              WHERE d.orden_id = o.id
                AND d.estado <> 'CANCELADO'
                AND t.codigo = %(tipo)s::text
                AND v.numero = (SELECT max(v2.numero)
                                  FROM rma.detalle_version v2
                                 WHERE v2.detalle_id = d.id)))
"""


def _con_hechos(*resto: LiteralString) -> LiteralString:
    texto: LiteralString = "WITH h AS (" + _HECHOS + ")"
    for parte in resto:
        texto = texto + parte
    return texto


# --- Predicados: una sola definicion por indicador ---------------------------


def _ingresada(inicio: LiteralString, fin: LiteralString) -> LiteralString:
    """A1/B1: creada en [inicio, fin)."""
    return "(h.creada_en >= " + inicio + " AND h.creada_en < " + fin + ")"


def _cerrada(inicio: LiteralString, fin: LiteralString) -> LiteralString:
    """A2/B2: cerrada (R3) en [inicio, fin)."""
    return "(h.cerrada_en >= " + inicio + " AND h.cerrada_en < " + fin + ")"


def _anulada(inicio: LiteralString, fin: LiteralString) -> LiteralString:
    """A2b: anulacion registrada en [inicio, fin)."""
    return "(h.anulada_en >= " + inicio + " AND h.anulada_en < " + fin + ")"


_PENDIENTE: LiteralString = "(h.cerrada_en IS NULL)"


def _pendiente_al(instante: LiteralString) -> LiteralString:
    """B3: creada antes del instante y no cerrada en el."""
    return (
        "(h.creada_en < "
        + instante
        + " AND (h.cerrada_en IS NULL OR h.cerrada_en >= "
        + instante
        + "))"
    )


# Dias corridos (24 h) desde el ingreso: igual que ``antiguedad_dias``.
_DIAS: LiteralString = (
    "greatest(0, floor(extract(epoch FROM (%(ahora)s::timestamptz"
    " - h.creada_en)) / 86400))::int"
)


def _de_tipo(tipo: LiteralString) -> LiteralString:
    return "h.tipo_cierre = '" + tipo + "'"


_EXITOSO: LiteralString = "h.tipo_cierre IN ('ENTREGADA', 'DEVUELTA_RT')"


def _desglose(prefijo: LiteralString, ventana: LiteralString) -> LiteralString:
    """Los cinco conteos de cierre (R4) de una ventana con parametros
    ``%(<ventana>_ini)s`` y ``%(<ventana>_fin)s``."""
    ini: LiteralString = "%(" + ventana + "_ini)s::timestamptz"
    fin: LiteralString = "%(" + ventana + "_fin)s::timestamptz"
    cerrada = _cerrada(ini, fin)
    return (
        "count(*) FILTER (WHERE " + cerrada + ") AS " + prefijo + "_total, "
        "count(*) FILTER (WHERE "
        + cerrada
        + " AND "
        + _de_tipo("ENTREGADA")
        + ") AS "
        + prefijo
        + "_entregadas, "
        "count(*) FILTER (WHERE "
        + cerrada
        + " AND "
        + _de_tipo("ENTREGADA_SIN_REPARACION")
        + ") AS "
        + prefijo
        + "_sin_reparacion, "
        "count(*) FILTER (WHERE "
        + cerrada
        + " AND "
        + _de_tipo("DEVUELTA_RT")
        + ") AS "
        + prefijo
        + "_devueltas_rt, "
        "count(*) FILTER (WHERE "
        + cerrada
        + " AND "
        + _de_tipo("CANCELADA")
        + ") AS "
        + prefijo
        + "_canceladas"
    )


# --- Consultas ---------------------------------------------------------------

_CONTEOS_HOY = consulta(
    "reporting.conteos_hoy",
    _con_hechos(
        " SELECT count(*) FILTER (WHERE "
        + _ingresada("%(hoy_ini)s::timestamptz", "%(hoy_fin)s::timestamptz")
        + ") AS ingresadas_hoy, count(*) FILTER (WHERE "
        + _ingresada("%(ayer_ini)s::timestamptz", "%(ayer_fin)s::timestamptz")
        + ") AS ingresadas_ayer, "
        + _desglose("hoy", "hoy")
        + ", "
        + _desglose("ayer", "ayer")
        + ", count(*) FILTER (WHERE "
        + _anulada("%(hoy_ini)s::timestamptz", "%(hoy_fin)s::timestamptz")
        + ") AS anuladas_hoy, count(*) FILTER (WHERE "
        + _PENDIENTE
        + ") AS pendientes, count(*) FILTER (WHERE "
        + _pendiente_al("%(ayer_fin)s::timestamptz")
        + ") AS pendientes_ayer FROM h"
    ),
    modo=LECTURA,
)

_CONTEOS_DIAS = consulta(
    "reporting.conteos_dias",
    _con_hechos(
        ", d AS (SELECT * FROM unnest(%(inicios)s::timestamptz[],"
        " %(fines)s::timestamptz[]) WITH ORDINALITY AS d(ini, fin, n))"
        " SELECT d.n, count(h.id) FILTER (WHERE "
        + _ingresada("d.ini", "d.fin")
        + ") AS ingresadas, count(h.id) FILTER (WHERE "
        + _cerrada("d.ini", "d.fin")
        + ") AS cerradas FROM d LEFT JOIN h ON true GROUP BY d.n ORDER BY d.n"
    ),
    modo=LECTURA,
)

_POR_DIA = consulta(
    "reporting.por_dia",
    _con_hechos(
        " SELECT x.dia, count(*) FILTER (WHERE x.ingreso) AS ingresadas,"
        " count(*) FILTER (WHERE NOT x.ingreso) AS cerradas,"
        " count(*) FILTER (WHERE x.tipo_cierre = 'ENTREGADA') AS entregadas,"
        " count(*) FILTER (WHERE x.tipo_cierre = 'ENTREGADA_SIN_REPARACION')"
        " AS sin_reparacion,"
        " count(*) FILTER (WHERE x.tipo_cierre = 'DEVUELTA_RT')"
        " AS devueltas_rt,"
        " count(*) FILTER (WHERE x.tipo_cierre = 'CANCELADA') AS canceladas"
        " FROM ("
        " SELECT (h.creada_en AT TIME ZONE 'America/Argentina/Cordoba')::date"
        " AS dia, true AS ingreso, NULL::text AS tipo_cierre FROM h WHERE "
        + _ingresada("%(p_ini)s::timestamptz", "%(p_fin)s::timestamptz")
        + " UNION ALL"
        " SELECT"
        " (h.cerrada_en AT TIME ZONE 'America/Argentina/Cordoba')::date,"
        " false, h.tipo_cierre FROM h WHERE "
        + _cerrada("%(p_ini)s::timestamptz", "%(p_fin)s::timestamptz")
        + ") x GROUP BY x.dia ORDER BY x.dia"
    ),
    modo=LECTURA,
)

_PENDIENTES_EN = consulta(
    "reporting.pendientes_en",
    _con_hechos(
        ", t AS (SELECT * FROM unnest(%(instantes)s::timestamptz[])"
        " WITH ORDINALITY AS t(instante, n))"
        " SELECT t.n, count(h.id) FILTER (WHERE "
        + _pendiente_al("t.instante")
        + ") AS pendientes FROM t LEFT JOIN h ON true"
        " GROUP BY t.n ORDER BY t.n"
    ),
    modo=LECTURA,
)

_RESOLUCION: LiteralString = (
    "(extract(epoch FROM (h.cerrada_en - h.creada_en)) / 86400)::float8"
)
_CERRADA_P = _cerrada("%(p_ini)s::timestamptz", "%(p_fin)s::timestamptz")
_INGRESADA_P = _ingresada("%(p_ini)s::timestamptz", "%(p_fin)s::timestamptz")

_RESUMEN_PERIODO = consulta(
    "reporting.resumen_periodo",
    _con_hechos(
        ", lista AS (SELECT h.creada_en,"
        " (SELECT max(ev.ocurrido_en) FROM rma.evento_negocio ev"
        "   WHERE ev.orden_id = h.id"
        "     AND ev.historial_tipo_referencia = 'PROCESS_NODE'"
        "     AND ev.historial_referencia_id = 'PROC-REP-240') AS lista_en"
        " FROM h WHERE h.creada_en < %(p_fin)s::timestamptz)"
        " SELECT a.*, b.mediana_hasta_lista FROM (SELECT"
        " count(*) FILTER (WHERE "
        + _INGRESADA_P
        + ") AS ingresadas, "
        + _desglose("c", "p")
        + ", percentile_cont(0.5) WITHIN GROUP (ORDER BY "
        + _RESOLUCION
        + ") FILTER (WHERE "
        + _CERRADA_P
        + " AND "
        + _EXITOSO
        + ") AS mediana_resolucion, avg("
        + _RESOLUCION
        + ") FILTER (WHERE "
        + _CERRADA_P
        + " AND "
        + _EXITOSO
        + ") AS promedio_resolucion, count(*) FILTER (WHERE "
        + _CERRADA_P
        + " AND "
        + _EXITOSO
        + ") AS resueltas, count(*) FILTER (WHERE "
        + _INGRESADA_P
        + " AND h.cerrada_en IS NOT NULL) AS ya_cerradas FROM h) a"
        " CROSS JOIN (SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY"
        " (extract(epoch FROM (l.lista_en - l.creada_en)) / 86400)::float8)"
        " AS mediana_hasta_lista FROM lista l"
        " WHERE l.lista_en >= %(p_ini)s::timestamptz"
        " AND l.lista_en < %(p_fin)s::timestamptz) b"
    ),
    modo=LECTURA,
)

# E1. Los limites tienen que coincidir con ``TRAMOS_ANTIGUEDAD`` (lo
# verifica ``tests/test_reportes_dashboard.py``).
_ANTIGUEDAD = consulta(
    "reporting.antiguedad",
    _con_hechos(
        " SELECT CASE WHEN x.dias < 3 THEN '0-2' WHEN x.dias < 8 THEN '3-7'"
        " WHEN x.dias < 15 THEN '8-14' WHEN x.dias < 31 THEN '15-30'"
        " ELSE '31+' END AS tramo, count(*) AS cantidad"
        " FROM (SELECT "
        + _DIAS
        + " AS dias FROM h WHERE "
        + _PENDIENTE
        + ") x GROUP BY 1"
    ),
    modo=LECTURA,
)

_ABIERTAS = consulta(
    "reporting.abiertas",
    _con_hechos(
        " SELECT h.codigo FROM h WHERE " + _PENDIENTE + " ORDER BY h.codigo"
    ),
    modo=LECTURA,
)

_HUELLA = consulta(
    "reporting.huella_abiertas",
    """
    SELECT count(*) AS cantidad,
           coalesce(md5(string_agg(o.codigo || ':' || o.version::text, ','
                                   ORDER BY o.codigo)), '') AS huella
      FROM rma.orden o
     WHERE o.cerrada_en IS NULL
    """,
    modo=LECTURA,
)

# Drill-down: el mismo predicado de cada numero, elegido por parametro.
_PROFUNDIZACION: LiteralString = (
    "(%(d_tipo)s::text = 'todas'"
    " OR (%(d_tipo)s::text = 'ingresadas' AND "
    + _ingresada("%(d_ini)s::timestamptz", "%(d_fin)s::timestamptz")
    + ") OR (%(d_tipo)s::text = 'cerradas' AND "
    + _cerrada("%(d_ini)s::timestamptz", "%(d_fin)s::timestamptz")
    + " AND (cardinality(%(d_cierres)s::text[]) = 0"
    " OR h.tipo_cierre = ANY(%(d_cierres)s::text[])))"
    " OR (%(d_tipo)s::text = 'anuladas' AND "
    + _anulada("%(d_ini)s::timestamptz", "%(d_fin)s::timestamptz")
    + ") OR (%(d_tipo)s::text = 'pendientes' AND "
    + _PENDIENTE
    + ") OR (%(d_tipo)s::text = 'pendientes_al' AND "
    + _pendiente_al("%(d_ini)s::timestamptz")
    + ") OR (%(d_tipo)s::text = 'codigos' AND "
    + _PENDIENTE
    + " AND h.codigo = ANY(%(d_codigos)s::text[]))"
    " OR (%(d_tipo)s::text = 'tramo' AND "
    + _PENDIENTE
    + " AND "
    + _DIAS
    + " >= %(d_min)s::int AND (%(d_max)s::int IS NULL OR "
    + _DIAS
    + " < %(d_max)s::int)))"
)

_BUSQUEDA: LiteralString = (
    "(%(q)s::text IS NULL"
    " OR position(lower(%(q)s::text) IN lower(h.codigo)) > 0"
    " OR position(lower(%(q)s::text) IN lower(h.equipo)) > 0)"
)

_EXPRESION_ORDEN: dict[ColumnaOrden, LiteralString] = {
    ColumnaOrden.CODIGO: "f.codigo",
    ColumnaOrden.CREADA_EN: "f.creada_en",
    ColumnaOrden.CERRADA_EN: "f.cerrada_en",
    ColumnaOrden.ANTIGUEDAD: (
        "CASE WHEN f.cerrada_en IS NULL"
        " THEN %(ahora)s::timestamptz - f.creada_en END"
    ),
    ColumnaOrden.RESOLUCION: "(f.cerrada_en - f.creada_en)",
}


def _orden_por(
    expresion: LiteralString, sentido: LiteralString
) -> LiteralString:
    return (
        " ORDER BY "
        + expresion
        + " "
        + sentido
        + " NULLS LAST, f.codigo "
        + sentido
    )


def _historico(columna: ColumnaOrden, sentido: LiteralString) -> LiteralString:
    orden = _orden_por(_EXPRESION_ORDEN[columna], sentido)
    pagina_orden = orden.replace("f.", "p.")
    return _con_hechos(
        ", f AS (SELECT h.* FROM h WHERE "
        + _PROFUNDIZACION
        + " AND "
        + _BUSQUEDA
        + "), pagina AS (SELECT f.* FROM f"
        + orden
        + " LIMIT %(limite)s OFFSET %(desplazamiento)s)"
        " SELECT (SELECT count(*) FROM f) AS total, p.codigo, p.origen,"
        " p.estado_workflow, p.creada_en, p.cerrada_en, p.tipo_cierre,"
        " p.equipo, p.indicador_garantia,"
        " tec.codigo AS tecnico_id, tec.nombre AS tecnico_nombre"
        " FROM (SELECT 1) uno LEFT JOIN pagina p ON true"
        " LEFT JOIN LATERAL (SELECT u.codigo, u.nombre FROM rma.ejecucion e"
        " JOIN rma.usuario r ON r.id = e.usuario_id"
        " JOIN rma.usuario u ON u.codigo = coalesce((SELECT c->>'nuevo'"
        " FROM rma.edicion_administrativa ea"
        " CROSS JOIN LATERAL jsonb_array_elements(ea.cambios) c"
        " WHERE ea.orden_id = e.orden_id"
        " AND c->>'operacion' = 'CORREGIR_EJECUCION'"
        " AND c->>'entidad_id' = e.codigo AND c->>'campo' = 'usuario_id'"
        " ORDER BY ea.posicion DESC LIMIT 1), r.codigo)"
        " WHERE e.orden_id = p.id ORDER BY e.inicio DESC, e.codigo DESC"
        " LIMIT 1) tec ON true" + pagina_orden  # type: ignore[operator]
    )


_HISTORICO: dict[tuple[ColumnaOrden, bool], Consulta] = {}
for _columna in ColumnaOrden:
    _HISTORICO[(_columna, True)] = consulta(
        f"reporting.historico.{_columna.value}.desc",
        _historico(_columna, "DESC"),
        modo=LECTURA,
    )
    _HISTORICO[(_columna, False)] = consulta(
        f"reporting.historico.{_columna.value}.asc",
        _historico(_columna, "ASC"),
        modo=LECTURA,
    )


# --- Repositorio -------------------------------------------------------------


def _filtros(filtros: Filtros) -> dict:
    return {
        "origen": filtros.origen,
        "tecnico": filtros.tecnico,
        "tipo": filtros.tipo,
        "garantia": filtros.garantia,
    }


def _ventana(prefijo: str, ventana: Ventana) -> dict:
    return {f"{prefijo}_ini": ventana.inicio, f"{prefijo}_fin": ventana.fin}


def _cierres(fila, prefijo: str) -> Cierres:
    return Cierres(
        total=getattr(fila, f"{prefijo}_total"),
        entregadas=getattr(fila, f"{prefijo}_entregadas"),
        sin_reparacion=getattr(fila, f"{prefijo}_sin_reparacion"),
        devueltas_rt=getattr(fila, f"{prefijo}_devueltas_rt"),
        canceladas=getattr(fila, f"{prefijo}_canceladas"),
    )


def _flotante(valor) -> float | None:
    return None if valor is None else float(valor)


class PostgresReportesRepository:
    """``ReportesRepository`` con consultas agregadas (solo lectura)."""

    def __init__(self, unidad: UnidadDeTrabajoPostgres) -> None:
        self._unidad = unidad

    def conteos_hoy(
        self,
        filtros: Filtros,
        *,
        hoy: Ventana,
        ayer: Ventana,
        dias: tuple[Ventana, ...],
    ) -> ConteosHoy:
        parametros = {
            **_filtros(filtros),
            **_ventana("hoy", hoy),
            **_ventana("ayer", ayer),
        }
        with self._unidad.lectura() as lector:
            fila = lector.fila(_CONTEOS_HOY, parametros)
            por_dia = lector.filas(
                _CONTEOS_DIAS,
                {
                    **_filtros(filtros),
                    "inicios": [d.inicio for d in dias],
                    "fines": [d.fin for d in dias],
                },
            )
        return ConteosHoy(
            ingresadas_hoy=fila.ingresadas_hoy,
            ingresadas_ayer=fila.ingresadas_ayer,
            cierres_hoy=_cierres(fila, "hoy"),
            cierres_ayer=_cierres(fila, "ayer"),
            anuladas_hoy=fila.anuladas_hoy,
            pendientes=fila.pendientes,
            pendientes_ayer=fila.pendientes_ayer,
            ingresos_por_dia=tuple(f.ingresadas for f in por_dia),
            cierres_por_dia=tuple(f.cerradas for f in por_dia),
        )

    def conteos_por_dia(
        self, filtros: Filtros, periodo: Ventana
    ) -> dict[date, ConteoDia]:
        with self._unidad.lectura() as lector:
            filas = lector.filas(
                _POR_DIA, {**_filtros(filtros), **_ventana("p", periodo)}
            )
        return {
            f.dia: ConteoDia(
                ingresadas=f.ingresadas,
                cierres=Cierres(
                    total=f.cerradas,
                    entregadas=f.entregadas,
                    sin_reparacion=f.sin_reparacion,
                    devueltas_rt=f.devueltas_rt,
                    canceladas=f.canceladas,
                ),
            )
            for f in filas
        }

    def pendientes_en(
        self, filtros: Filtros, instantes: tuple[datetime, ...]
    ) -> tuple[int, ...]:
        if not instantes:
            return ()
        with self._unidad.lectura() as lector:
            filas = lector.filas(
                _PENDIENTES_EN,
                {**_filtros(filtros), "instantes": list(instantes)},
            )
        return tuple(f.pendientes for f in filas)

    def resumen_periodo(
        self, filtros: Filtros, periodo: Ventana
    ) -> ResumenPeriodo:
        with self._unidad.lectura() as lector:
            fila = lector.fila(
                _RESUMEN_PERIODO,
                {**_filtros(filtros), **_ventana("p", periodo)},
            )
        return ResumenPeriodo(
            ingresadas=fila.ingresadas,
            cierres=_cierres(fila, "c"),
            mediana_resolucion_dias=_flotante(fila.mediana_resolucion),
            promedio_resolucion_dias=_flotante(fila.promedio_resolucion),
            resueltas_para_mediana=fila.resueltas,
            mediana_hasta_lista_dias=_flotante(fila.mediana_hasta_lista),
            ingresadas_ya_cerradas=fila.ya_cerradas,
        )

    def antiguedad(self, filtros: Filtros, ahora: datetime) -> dict[str, int]:
        with self._unidad.lectura() as lector:
            filas = lector.filas(
                _ANTIGUEDAD, {**_filtros(filtros), "ahora": ahora}
            )
        return {f.tramo: f.cantidad for f in filas}

    def abiertas(self, filtros: Filtros) -> tuple[str, ...]:
        with self._unidad.lectura() as lector:
            filas = lector.filas(_ABIERTAS, _filtros(filtros))
        return tuple(f.codigo for f in filas)

    def huella_abiertas(self) -> str:
        with self._unidad.lectura() as lector:
            fila = lector.fila(_HUELLA)
        return f"{fila.cantidad}:{fila.huella}"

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
        p = profundizacion
        minimo = maximo = None
        if p.tipo is TipoProfundizacion.TRAMO and p.tramo is not None:
            elegido = tramo(p.tramo)
            minimo, maximo = elegido.minimo, elegido.maximo
        parametros = {
            **_filtros(filtros),
            "ahora": ahora,
            "d_tipo": p.tipo.value,
            "d_ini": p.inicio,
            "d_fin": p.fin,
            "d_cierres": [c.value for c in p.cierres],
            "d_codigos": list(p.codigos),
            "d_min": minimo,
            "d_max": maximo,
            "q": (busqueda or "").strip() or None,
            "limite": limite,
            "desplazamiento": desplazamiento,
        }
        with self._unidad.lectura() as lector:
            filas = lector.filas(
                _HISTORICO[(columna, descendente)], parametros
            )
        total = filas[0].total if filas else 0
        return PaginaHistorico(
            total=total,
            filas=tuple(
                FilaHistorico(
                    codigo=f.codigo,
                    origen=f.origen,
                    estado_workflow=f.estado_workflow,
                    creada_en=f.creada_en,
                    cerrada_en=f.cerrada_en,
                    tipo_cierre=(
                        TipoCierre(f.tipo_cierre) if f.tipo_cierre else None
                    ),
                    equipo=f.equipo,
                    tecnico_id=f.tecnico_id,
                    tecnico_nombre=f.tecnico_nombre,
                    indicador_garantia=bool(f.indicador_garantia),
                )
                for f in filas
                if f.codigo is not None
            ),
        )


__all__ = ["TRAMOS_ANTIGUEDAD", "PostgresReportesRepository"]
