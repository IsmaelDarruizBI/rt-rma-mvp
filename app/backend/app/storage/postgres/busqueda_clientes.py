"""Buscador de clientes y equipos en PostgreSQL (REQ013).

Dos consultas de solo lectura, sin cargar Ordenes enteras:

1. ``clientes``: los Clientes registrados (``rma.cliente``, con o sin
   Ordenes) que coinciden con el criterio, con sus datos ACTUALES, la
   cantidad de Ordenes y la fecha de la mas reciente; el de Orden mas
   reciente primero y ``limite`` como tope.
2. ``equipos``: de esos Clientes, un renglon por Equipo distinto
   (``DISTINCT ON``) con los datos de la Orden mas reciente con ese Equipo
   y la Orden abierta mas reciente con el mismo Equipo (mismo ID, IMEI o
   numero de serie), de cualquier Cliente (D-2 ampliado el 13/12/2026).

Orden abierta: el mismo criterio que ``FILTRO_ABIERTAS`` y
``OrdenReparacion.esta_cerrada`` (E1): no ENTREGADA y sin terminar su
proceso (EVT-REP-999).

La comparacion de nombres usa ``lower(translate(...))`` con las mismas
letras que ``app.domain.busqueda_clientes.ACENTOS``: igual que en JSON.
"""

from collections import defaultdict
from typing import LiteralString

from app.domain.busqueda_clientes import (
    ACENTOS,
    SIN_ACENTOS,
    ClienteEncontrado,
    CriterioBusqueda,
    CriterioInterpretado,
    EquipoDeCliente,
    ordenar_clientes,
)

from .consultas import LECTURA, consulta
from .ejecutor import LectorSql

_FILTRO_DNI: LiteralString = """
    (d.numero_normalizado = %(valor)s
     OR EXISTS (SELECT 1 FROM rma.orden o
                 WHERE o.cliente_id = c.id
                   AND o.cliente_documento_numero = %(valor)s))
"""
_FILTRO_IMEI: LiteralString = """
    EXISTS (SELECT 1 FROM rma.orden o
              JOIN rma.equipo e ON e.id = o.equipo_id
             WHERE o.cliente_id = c.id
               AND (regexp_replace(coalesce(o.equipo_imei, ''), '\\D', '',
                                   'g') = %(valor)s
                    OR e.identificador_provisional = %(valor)s))
"""
_FILTRO_NOMBRE: LiteralString = """
    NOT EXISTS (
        SELECT 1 FROM unnest(%(palabras)s::text[]) AS p(palabra)
         WHERE position(p.palabra IN
                        lower(translate(c.nombre, %(acentos)s,
                                        %(sin_acentos)s))) = 0)
"""


def _sql_clientes(filtro: LiteralString) -> LiteralString:
    return (
        """
    WITH candidatos AS (
        SELECT c.id, c.codigo, c.nombre,
               coalesce(c.telefono, '') AS telefono, c.email,
               d.numero_normalizado AS dni
          FROM rma.cliente c
          LEFT JOIN rma.documento_cliente d
            ON d.cliente_id = c.id AND d.vigente_hasta IS NULL
           AND d.tipo_documento_id =
               (SELECT id FROM rma.tipo_documento WHERE codigo = 'DNI')
         WHERE """
        + filtro
        + """
    ), resumen AS (
        SELECT k.codigo, k.nombre, k.telefono, k.email, k.dni,
               count(o.id) AS ordenes, max(o.creada_en) AS ultima_orden_en
          FROM candidatos k
          LEFT JOIN rma.orden o ON o.cliente_id = k.id
         GROUP BY k.codigo, k.nombre, k.telefono, k.email, k.dni
    )
    SELECT codigo, nombre, telefono, email, dni, ordenes, ultima_orden_en
      FROM resumen
     ORDER BY ultima_orden_en DESC NULLS LAST,
              CASE WHEN ultima_orden_en IS NOT NULL THEN codigo END DESC,
              lower(nombre), codigo
     LIMIT %(limite)s
    """
    )


_POR_DNI = consulta(
    "busqueda_clientes.por_dni", _sql_clientes(_FILTRO_DNI), modo=LECTURA
)
_POR_IMEI = consulta(
    "busqueda_clientes.por_imei", _sql_clientes(_FILTRO_IMEI), modo=LECTURA
)
_POR_NOMBRE = consulta(
    "busqueda_clientes.por_nombre",
    _sql_clientes(_FILTRO_NOMBRE),
    modo=LECTURA,
)

_EQUIPOS = consulta(
    "busqueda_clientes.equipos",
    """
    SELECT DISTINCT ON (c.codigo, e.codigo)
           c.codigo AS cliente, e.codigo AS equipo,
           o.equipo_imei AS imei, e.identificador_provisional,
           o.equipo_numero_serie AS numero_serie,
           coalesce(o.equipo_marca, '') AS marca,
           coalesce(o.equipo_modelo, '') AS modelo,
           o.equipo_variante AS variante, o.equipo_color AS color,
           o.codigo AS orden, o.creada_en,
           nullif(upper(regexp_replace(o.equipo_imei, '\\s', '', 'g')), '')
               AS imei_normalizado,
           nullif(upper(regexp_replace(o.equipo_numero_serie, '\\s', '',
                                       'g')), '') AS serie_normalizada
      FROM rma.orden o
      JOIN rma.cliente c ON c.id = o.cliente_id
      JOIN rma.equipo e ON e.id = o.equipo_id
     WHERE c.codigo = ANY(%(clientes)s)
     ORDER BY c.codigo, e.codigo, o.creada_en DESC, o.codigo DESC
    """,
    modo=LECTURA,
)


# D-2 ampliado: las Ordenes abiertas con alguno de esos Equipos (mismo ID,
# IMEI o numero de serie), de cualquier Cliente, en UNA sola pasada por
# rma.orden. El codigo del Cliente solo se usa para saber si es otro; no se
# devuelve.
_ABIERTAS = consulta(
    "busqueda_clientes.abiertas",
    """
    SELECT a.codigo, c.codigo AS cliente, e.codigo AS equipo,
           nullif(upper(regexp_replace(a.equipo_imei, '\\s', '', 'g')), '')
               AS imei_normalizado,
           nullif(upper(regexp_replace(a.equipo_numero_serie, '\\s', '',
                                       'g')), '') AS serie_normalizada,
           a.creada_en
      FROM rma.orden a
      LEFT JOIN rma.cliente c ON c.id = a.cliente_id
      JOIN rma.equipo e ON e.id = a.equipo_id
     WHERE a.estado_workflow <> 'ENTREGADA'
       AND a.posicion_proceso IS DISTINCT FROM 'EVT-REP-999'
       AND (e.codigo = ANY(%(equipos)s)
            OR upper(regexp_replace(a.equipo_imei, '\\s', '', 'g'))
               = ANY(%(imeis)s)
            OR upper(regexp_replace(a.equipo_numero_serie, '\\s', '', 'g'))
               = ANY(%(series)s))
    """,
    modo=LECTURA,
)


def _orden_abierta(fila, abiertas):
    """La Orden abierta mas reciente con el mismo Equipo (ID, IMEI o
    serie), o ``None``."""
    candidatas = [
        a
        for a in abiertas
        if a.equipo == fila.equipo
        or (
            fila.imei_normalizado is not None
            and a.imei_normalizado == fila.imei_normalizado
        )
        or (
            fila.serie_normalizada is not None
            and a.serie_normalizada == fila.serie_normalizada
        )
    ]
    return max(candidatas, key=lambda a: (a.creada_en, a.codigo), default=None)


def buscar_clientes(
    lector: LectorSql, criterio: CriterioInterpretado, limite: int
) -> list[ClienteEncontrado]:
    parametros = {
        "valor": criterio.valor,
        "palabras": list(criterio.palabras),
        "acentos": ACENTOS,
        "sin_acentos": SIN_ACENTOS,
        "limite": limite,
    }
    # Constantes registradas, una por criterio: el SQL queda enumerable y
    # revisado por la prueba estatica (test_e3_sql_y_ajustes).
    if criterio.criterio == CriterioBusqueda.DNI:
        filas = lector.filas(_POR_DNI, parametros)
    elif criterio.criterio == CriterioBusqueda.IMEI:
        filas = lector.filas(_POR_IMEI, parametros)
    elif criterio.criterio == CriterioBusqueda.NOMBRE:
        filas = lector.filas(_POR_NOMBRE, parametros)
    else:
        return []
    if not filas:
        return []
    equipos: dict[str, list[EquipoDeCliente]] = defaultdict(list)
    filas_equipos = lector.filas(
        _EQUIPOS, {"clientes": [f.codigo for f in filas]}
    )
    abiertas = lector.filas(
        _ABIERTAS,
        {
            "equipos": [f.equipo for f in filas_equipos],
            "imeis": [
                f.imei_normalizado for f in filas_equipos if f.imei_normalizado
            ],
            "series": [
                f.serie_normalizada
                for f in filas_equipos
                if f.serie_normalizada
            ],
        },
    )
    for f in filas_equipos:
        abierta = _orden_abierta(f, abiertas)
        equipos[f.cliente].append(
            EquipoDeCliente(
                equipo_id=f.equipo,
                imei=f.imei,
                identificador_provisional=f.identificador_provisional,
                numero_serie=f.numero_serie,
                marca=f.marca,
                modelo=f.modelo,
                variante=f.variante,
                color=f.color,
                ultima_orden_id=f.orden,
                ultima_orden_en=f.creada_en,
                orden_abierta_id=None if abierta is None else abierta.codigo,
                orden_abierta_otro_cliente=(
                    abierta is not None and abierta.cliente != f.cliente
                ),
                hay_orden_abierta=abierta is not None,
            )
        )
    return ordenar_clientes(
        [
            ClienteEncontrado(
                cliente_id=f.codigo,
                nombre_apellido=f.nombre,
                dni=f.dni,
                telefono=f.telefono,
                email=f.email,
                ordenes=f.ordenes,
                ultima_orden_en=f.ultima_orden_en,
                equipos=tuple(
                    sorted(
                        equipos[f.codigo],
                        key=lambda e: (e.ultima_orden_en, e.ultima_orden_id),
                        reverse=True,
                    )
                ),
            )
            for f in filas
        ]
    )
