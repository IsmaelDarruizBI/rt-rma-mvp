"""Dashboard operativo (REQ022, DEC-AJ-95): endpoints de solo lectura.

    GET /api/reports/dashboard/options     tecnicos y tipos para los filtros
    GET /api/reports/dashboard/summary     A1 a A4 (hoy y situacion actual)
    GET /api/reports/dashboard/series      B1 a B3 y el resumen del periodo
    GET /api/reports/dashboard/stages      C1 (etapas) y E1 (antiguedad)
    GET /api/reports/dashboard/orders      D1, paginado, con el drill-down
    GET /api/reports/dashboard/orders.csv  D1 completo (D-E5-11)

Todos con ``REPORTES_CONSULTAR`` (configurable, DC27B), el mismo permiso
del reporte operativo: no se crea ninguno. No devuelven datos del cliente,
IMEI, PIN ni importes. Filtros comunes: ``origen``, ``tecnico`` (codigo de
usuario) y ``tipo`` (codigo de Tipo de reparacion).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse, Response

from app.application.reporting.dashboard import (
    ConsultaDashboardInvalida,
    PedidoProfundizacion,
    csv_dashboard,
    etapas_dashboard,
    historico_dashboard,
    opciones_dashboard,
    resumen_dashboard,
    serie_dashboard,
)
from app.application.reporting.definiciones import dia_de
from app.domain.models import OrigenOrden
from app.repositories.reportes import (
    Cierres,
    ColumnaOrden,
    Filtros,
    TipoCierre,
    TipoProfundizacion,
)
from app.services import permisos

from .dependencias import ContextoDep
from .seguridad import exigir_rol

router = APIRouter(prefix="/api/reports/dashboard", tags=["reportes"])
_consulta = [exigir_rol(permisos.REPORTES_CONSULTAR)]


def _filtros(
    origen: OrigenOrden | None,
    tecnico: str | None,
    tipo: str | None,
    garantia: bool | None = None,
) -> Filtros:
    return Filtros(
        origen=origen.value if origen else None,
        tecnico=(tecnico or "").strip() or None,
        tipo=(tipo or "").strip() or None,
        garantia=garantia,
    )


def _invalida(error: ConsultaDashboardInvalida) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "error": {"codigo": "CONSULTA_INVALIDA", "mensaje": str(error)}
        },
    )


def _cierres(c: Cierres) -> dict:
    return {
        "total": c.total,
        "entregadas": c.entregadas,
        "sin_reparacion": c.sin_reparacion,
        "devueltas_rt": c.devueltas_rt,
        "canceladas": c.canceladas,
        "exitosas": c.exitosas,
    }


Origen = Annotated[OrigenOrden | None, Query()]
Texto = Annotated[str | None, Query(max_length=80)]
# REQ024 (DEC-AJ-100): el indicador «Es una garantia».
Garantia = Annotated[bool | None, Query()]


@router.get("/options", dependencies=_consulta)
def get_opciones(contexto: ContextoDep) -> dict:
    opciones = opciones_dashboard(contexto)
    return {
        "tecnicos": [
            {"valor": o.valor, "nombre": o.nombre} for o in opciones.tecnicos
        ],
        "tipos": [
            {"valor": o.valor, "nombre": o.nombre} for o in opciones.tipos
        ],
    }


@router.get("/summary", dependencies=_consulta)
def get_resumen(
    contexto: ContextoDep,
    origen: Origen = None,
    tecnico: Texto = None,
    tipo: Texto = None,
    garantia: Garantia = None,
) -> dict:
    r = resumen_dashboard(contexto, _filtros(origen, tecnico, tipo, garantia))
    c = r.conteos
    return {
        "generado_en": r.generado_en,
        "hoy": r.hoy,
        "ayer_hasta": r.ayer_hasta,
        "ingresadas_hoy": c.ingresadas_hoy,
        "ingresadas_ayer": c.ingresadas_ayer,
        "cierres_hoy": _cierres(c.cierres_hoy),
        "cierres_ayer": _cierres(c.cierres_ayer),
        "anuladas_hoy": c.anuladas_hoy,
        "pendientes": c.pendientes,
        "pendientes_ayer": c.pendientes_ayer,
        "minigrafico": {
            "dias": list(r.dias_minigrafico),
            "ingresadas": list(c.ingresos_por_dia),
            "cerradas": list(c.cierres_por_dia),
        },
        "listas_para_entregar": {
            "cantidad": r.listas.cantidad,
            "de_equipos_rt": r.listas.de_equipos_rt,
            "con_tramite_previo": r.listas.con_tramite_previo,
            "mas_antigua_dias": r.listas.mas_antigua_dias,
        },
    }


@router.get("/series", dependencies=_consulta)
def get_serie(
    contexto: ContextoDep,
    desde: date | None = None,
    hasta: date | None = None,
    origen: Origen = None,
    tecnico: Texto = None,
    tipo: Texto = None,
    garantia: Garantia = None,
):
    try:
        s = serie_dashboard(
            contexto, _filtros(origen, tecnico, tipo, garantia), desde, hasta
        )
    except ConsultaDashboardInvalida as error:
        return _invalida(error)
    r = s.resumen
    return {
        "desde": s.desde,
        "hasta": s.hasta,
        "granularidad": s.granularidad.value,
        "puntos": [
            {
                "clave": p.balde.clave,
                "desde": p.balde.desde,
                "hasta": p.balde.hasta,
                "fin": p.fin,
                "ingresadas": p.ingresadas,
                "cerradas": p.cerradas,
                "entregadas": p.entregadas,
                "sin_reparacion": p.sin_reparacion,
                "devueltas_rt": p.devueltas_rt,
                "canceladas": p.canceladas,
                "pendientes_al_final": p.pendientes_al_final,
            }
            for p in s.puntos
        ],
        "resumen": {
            "ingresadas": r.ingresadas,
            "cierres": _cierres(r.cierres),
            "cierres_por_ingreso": (
                r.cierres.total / r.ingresadas if r.ingresadas else None
            ),
            "mediana_resolucion_dias": r.mediana_resolucion_dias,
            "promedio_resolucion_dias": r.promedio_resolucion_dias,
            "resueltas_para_mediana": r.resueltas_para_mediana,
            "mediana_hasta_lista_dias": r.mediana_hasta_lista_dias,
            "ingresadas_ya_cerradas": r.ingresadas_ya_cerradas,
            "proporcion_ya_cerradas": (
                r.ingresadas_ya_cerradas / r.ingresadas
                if r.ingresadas
                else None
            ),
        },
    }


@router.get("/stages", dependencies=_consulta)
def get_etapas(
    contexto: ContextoDep,
    origen: Origen = None,
    tecnico: Texto = None,
    tipo: Texto = None,
    garantia: Garantia = None,
) -> dict:
    e = etapas_dashboard(contexto, _filtros(origen, tecnico, tipo, garantia))
    return {
        "generado_en": e.generado_en,
        "pendientes": e.pendientes,
        "etapas": [
            {"clave": b.clave, "nombre": b.nombre, "cantidad": b.cantidad}
            for b in e.etapas
        ],
        "antiguedad": [
            {"clave": b.clave, "nombre": b.nombre, "cantidad": b.cantidad}
            for b in e.antiguedad
        ],
    }


def _pedido(
    drill: TipoProfundizacion,
    desde: date | None,
    hasta: date | None,
    instante: datetime | None,
    cierre: list[TipoCierre] | None,
    situacion: list[str] | None,
    etapa: str | None,
    tramo: str | None,
) -> PedidoProfundizacion:
    return PedidoProfundizacion(
        tipo=drill,
        desde=desde,
        hasta=hasta,
        instante=instante,
        cierres=tuple(cierre or ()),
        situaciones=tuple(situacion or ()),
        etapa=etapa,
        tramo=tramo,
    )


@router.get("/orders", dependencies=_consulta)
def get_historico(
    contexto: ContextoDep,
    drill: TipoProfundizacion = TipoProfundizacion.TODAS,
    desde: date | None = None,
    hasta: date | None = None,
    instante: datetime | None = None,
    cierre: Annotated[list[TipoCierre] | None, Query()] = None,
    situacion: Annotated[list[str] | None, Query()] = None,
    etapa: Texto = None,
    tramo: Texto = None,
    q: Texto = None,
    orden: ColumnaOrden = ColumnaOrden.CREADA_EN,
    descendente: bool = True,
    pagina: Annotated[int, Query(ge=1, le=10_000)] = 1,
    por_pagina: Annotated[int, Query(ge=1, le=100)] = 25,
    origen: Origen = None,
    tecnico: Texto = None,
    tipo: Texto = None,
    garantia: Garantia = None,
):
    try:
        h = historico_dashboard(
            contexto,
            _filtros(origen, tecnico, tipo, garantia),
            _pedido(
                drill, desde, hasta, instante, cierre, situacion, etapa, tramo
            ),
            busqueda=q,
            columna=orden,
            descendente=descendente,
            pagina=pagina,
            por_pagina=por_pagina,
        )
    except ConsultaDashboardInvalida as error:
        return _invalida(error)
    return {
        "generado_en": h.generado_en,
        "total": h.total,
        "pagina": h.pagina,
        "por_pagina": h.por_pagina,
        "filas": [
            {
                "codigo": f.fila.codigo,
                "origen": f.fila.origen,
                "indicador_garantia": f.fila.indicador_garantia,
                "estado_workflow": f.fila.estado_workflow,
                "creada_en": f.fila.creada_en,
                "cerrada_en": f.fila.cerrada_en,
                "tipo_cierre": f.fila.tipo_cierre,
                "equipo": f.fila.equipo,
                "situacion": f.situacion,
                "tecnico_ultima_ejecucion": f.fila.tecnico_nombre,
                "antiguedad_dias": f.antiguedad_dias,
                "resolucion_dias": f.resolucion_dias,
            }
            for f in h.filas
        ],
    }


@router.get("/orders.csv", dependencies=_consulta)
def get_historico_csv(
    contexto: ContextoDep,
    drill: TipoProfundizacion = TipoProfundizacion.TODAS,
    desde: date | None = None,
    hasta: date | None = None,
    instante: datetime | None = None,
    cierre: Annotated[list[TipoCierre] | None, Query()] = None,
    situacion: Annotated[list[str] | None, Query()] = None,
    etapa: Texto = None,
    tramo: Texto = None,
    q: Texto = None,
    orden: ColumnaOrden = ColumnaOrden.CREADA_EN,
    descendente: bool = True,
    origen: Origen = None,
    tecnico: Texto = None,
    tipo: Texto = None,
    garantia: Garantia = None,
):
    try:
        texto = csv_dashboard(
            contexto,
            _filtros(origen, tecnico, tipo, garantia),
            _pedido(
                drill, desde, hasta, instante, cierre, situacion, etapa, tramo
            ),
            busqueda=q,
            columna=orden,
            descendente=descendente,
        )
    except ConsultaDashboardInvalida as error:
        return _invalida(error)
    hoy = dia_de(contexto.ahora()).isoformat()
    return Response(
        content="﻿" + texto,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="ordenes-{hoy}.csv"',
            "Cache-Control": "no-store",
        },
    )
