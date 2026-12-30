"""Casos de uso del dashboard operativo (REQ022, DEC-AJ-95).

Solo lectura. Los conteos vienen de ``ReportesRepository`` (consultas
agregadas en PostgreSQL; en modo JSON, la referencia en Python). Lo unico
que se calcula aca es la situacion operativa de las Ordenes ABIERTAS
(A4 y C1), con ``situacion_de_orden``, la misma que muestra el listado de
Ordenes: no se crea ningun estado ni se persiste nada.

La situacion necesita el agregado completo de cada Orden abierta; se
guarda en un cache que se invalida en cuanto cambia alguna Orden abierta
(``huella_abiertas``: cantidad y version de cada una) y, como tope, a los
60 segundos.
"""

from __future__ import annotations

import csv
import io
import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.application.situacion import CodigoSituacion, situacion_de_orden
from app.domain.models import RolUsuario
from app.domain.retiro import fecha_lista_para_retirar
from app.repositories.reportes import (
    TRAMOS_ANTIGUEDAD,
    ColumnaOrden,
    ConteosHoy,
    FilaHistorico,
    Filtros,
    PaginaHistorico,
    Profundizacion,
    ReportesRepository,
    ResumenPeriodo,
    TipoCierre,
    TipoProfundizacion,
    Ventana,
)

from ..contexto import ApplicationContext
from .definiciones import (
    ZONA_CORDOBA,
    Balde,
    Granularidad,
    antiguedad_dias,
    baldes,
    dia_de,
    granularidad_para,
    hechos_de,
    inicio_del_dia,
    ventana_de_dias,
)
from .etapas import ETAPAS, ETAPAS_DE_TRANSICION, etapa_de, etapa_por_clave
from .referencia import ReportesEnMemoria

DIAS_MINIGRAFICO = 7
# Tope del rango personalizado: dos años de baldes mensuales.
MAXIMO_DIAS_PERIODO = 731
MAXIMO_POR_PAGINA = 100
VIGENCIA_CACHE_S = 60.0

_TRAMITE_PREVIO = (
    CodigoSituacion.PENDIENTE_NOTIFICACION,
    CodigoSituacion.PENDIENTE_COBRO,
    CodigoSituacion.PENDIENTE_CHECKIN,
)


class ConsultaDashboardInvalida(ValueError):
    """Parametros fuera de rango (fechas, pagina, drill-down)."""


# Fechas admitidas en los parametros: fuera de este rango no hay Ordenes y
# la aritmetica de calendario desbordaria (por ejemplo 9999-12-31 + 1).
DIA_MINIMO = date(2000, 1, 1)
DIA_MAXIMO = date(2100, 12, 31)
MAXIMA_PAGINA = 10_000


def _validar_dias(*dias: date | None) -> None:
    for dia in dias:
        if dia is not None and not DIA_MINIMO <= dia <= DIA_MAXIMO:
            raise ConsultaDashboardInvalida(
                f"Fecha fuera de rango ({DIA_MINIMO} a {DIA_MAXIMO})."
            )


def _validar_instante(instante: datetime) -> None:
    """Un instante sin zona es ambiguo (en PostgreSQL dependeria del
    TimeZone de la sesion): se rechaza en los dos modos."""
    if instante.tzinfo is None or instante.utcoffset() is None:
        raise ConsultaDashboardInvalida(
            "El instante tiene que indicar la zona horaria "
            "(por ejemplo 2026-12-15T03:00:00-03:00)."
        )
    _validar_dias(instante.date())


# --- Repositorio -------------------------------------------------------------


def repositorio(contexto: ApplicationContext) -> ReportesRepository:
    """El de PostgreSQL si esta configurado; si no (modo JSON), la
    referencia en Python sobre las Ordenes cargadas."""
    if contexto.reportes is not None:
        return contexto.reportes
    return ReportesEnMemoria(
        lambda: [hechos_de(o) for o in contexto.ordenes.listar()],
        lambda: _nombres(contexto),
    )


def _nombres(contexto: ApplicationContext) -> dict[str, str]:
    return {u.id: u.nombre for u in contexto.catalogos.listar_usuarios()}


# --- Situacion de las abiertas (con cache) -----------------------------------


@dataclass(frozen=True)
class SituacionAbierta:
    codigo: str
    origen: str
    situacion: str
    lista_desde: datetime | None


_cache_lock = threading.Lock()
_cache: dict[int, tuple[str, float, dict[str, SituacionAbierta]]] = {}
# Un candado por clave: /summary, /stages y /orders llegan juntos al abrir
# el dashboard y no deben calcular las situaciones tres veces.
_calculo_locks: dict[int, threading.Lock] = {}


def _calcular(orden) -> SituacionAbierta:
    return SituacionAbierta(
        codigo=orden.id,
        origen=orden.origen.value,
        situacion=situacion_de_orden(orden).codigo,
        lista_desde=fecha_lista_para_retirar(orden),
    )


def situaciones_abiertas(
    contexto: ApplicationContext, repo: ReportesRepository
) -> dict[str, SituacionAbierta]:
    """La situacion de cada Orden abierta, por codigo."""
    huella = repo.huella_abiertas()
    clave = id(contexto.ordenes)
    if not huella:
        return _calcular_abiertas(contexto)
    vigente = _vigente(clave, huella)
    if vigente is not None:
        return vigente
    with _cache_lock:
        candado = _calculo_locks.setdefault(clave, threading.Lock())
    with candado:
        # Otro pedido pudo calcularlas mientras se esperaba el candado.
        vigente = _vigente(clave, huella)
        if vigente is not None:
            return vigente
        resultado = _calcular_abiertas(contexto)
        with _cache_lock:
            _cache[clave] = (huella, time.monotonic(), resultado)
        return resultado


def _vigente(clave: int, huella: str) -> dict[str, SituacionAbierta] | None:
    with _cache_lock:
        guardado = _cache.get(clave)
    if (
        guardado is not None
        and guardado[0] == huella
        and time.monotonic() - guardado[1] < VIGENCIA_CACHE_S
    ):
        return guardado[2]
    return None


def _calcular_abiertas(
    contexto: ApplicationContext,
) -> dict[str, SituacionAbierta]:
    with contexto.lectura():
        return {
            orden.id: _calcular(orden)
            for orden in contexto.ordenes.listar_abiertas()
        }


def vaciar_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _de_codigos(
    contexto: ApplicationContext,
    situaciones: dict[str, SituacionAbierta],
    codigos: Iterable[str],
) -> list[SituacionAbierta]:
    """Las situaciones de esos codigos; una Orden abierta despues de leer
    el cache se calcula aparte."""
    resultado = []
    for codigo in codigos:
        encontrada = situaciones.get(codigo)
        if encontrada is None:
            orden = contexto.ordenes.obtener(codigo)
            if orden.esta_cerrada:
                continue
            encontrada = _calcular(orden)
        resultado.append(encontrada)
    return resultado


# --- Calendario del pedido ---------------------------------------------------


@dataclass(frozen=True)
class Calendario:
    ahora: datetime
    hoy: date
    ventana_hoy: Ventana
    ventana_ayer: Ventana


def calendario(contexto: ApplicationContext) -> Calendario:
    """D-E5-07: hoy completo; ayer, hasta el mismo horario transcurrido."""
    ahora = contexto.ahora()
    hoy = dia_de(ahora)
    inicio_hoy = inicio_del_dia(hoy)
    inicio_ayer = inicio_del_dia(hoy - timedelta(days=1))
    return Calendario(
        ahora=ahora,
        hoy=hoy,
        ventana_hoy=ventana_de_dias(hoy, hoy),
        ventana_ayer=Ventana(inicio_ayer, inicio_ayer + (ahora - inicio_hoy)),
    )


# --- A: KPIs -----------------------------------------------------------------


@dataclass(frozen=True)
class ListasParaEntregar:
    cantidad: int
    de_equipos_rt: int
    con_tramite_previo: int
    mas_antigua_dias: int | None


@dataclass(frozen=True)
class ResumenDashboard:
    generado_en: datetime
    hoy: date
    ayer_hasta: datetime
    conteos: ConteosHoy
    dias_minigrafico: tuple[date, ...]
    listas: ListasParaEntregar


def resumen_dashboard(
    contexto: ApplicationContext, filtros: Filtros
) -> ResumenDashboard:
    repo = repositorio(contexto)
    cal = calendario(contexto)
    dias = tuple(
        cal.hoy - timedelta(days=DIAS_MINIGRAFICO - 1 - i)
        for i in range(DIAS_MINIGRAFICO)
    )
    conteos = repo.conteos_hoy(
        filtros,
        hoy=cal.ventana_hoy,
        ayer=cal.ventana_ayer,
        dias=tuple(ventana_de_dias(d, d) for d in dias),
    )
    abiertas = _de_codigos(
        contexto, situaciones_abiertas(contexto, repo), repo.abiertas(filtros)
    )
    listas = [
        a
        for a in abiertas
        if a.situacion == CodigoSituacion.LISTA_PARA_ENTREGAR
    ]
    esperas = [
        antiguedad_dias(a.lista_desde, cal.ahora)
        for a in listas
        if a.lista_desde is not None
    ]
    return ResumenDashboard(
        generado_en=cal.ahora,
        hoy=cal.hoy,
        ayer_hasta=cal.ventana_ayer.fin,
        conteos=conteos,
        dias_minigrafico=dias,
        listas=ListasParaEntregar(
            cantidad=len(listas),
            de_equipos_rt=sum(a.origen == "RT_INTERNO" for a in listas),
            con_tramite_previo=sum(
                a.situacion in _TRAMITE_PREVIO for a in abiertas
            ),
            mas_antigua_dias=max(esperas, default=None),
        ),
    )


# --- B: evolucion ------------------------------------------------------------


@dataclass(frozen=True)
class PuntoSerie:
    balde: Balde
    ingresadas: int
    cerradas: int
    entregadas: int
    sin_reparacion: int
    devueltas_rt: int
    canceladas: int
    pendientes_al_final: int
    fin: datetime  # instante del final del balde (drill de B3)


@dataclass(frozen=True)
class SerieDashboard:
    desde: date
    hasta: date
    granularidad: Granularidad
    puntos: tuple[PuntoSerie, ...]
    resumen: ResumenPeriodo


def periodo(
    contexto: ApplicationContext, desde: date | None, hasta: date | None
) -> tuple[date, date]:
    """Por defecto, los ultimos 30 dias (hoy incluido)."""
    _validar_dias(desde, hasta)
    hoy = dia_de(contexto.ahora())
    hasta = hasta or hoy
    desde = desde or hasta - timedelta(days=29)
    if desde > hasta:
        raise ConsultaDashboardInvalida(
            "La fecha «desde» es posterior a «hasta»."
        )
    if hasta > hoy:
        raise ConsultaDashboardInvalida(
            "El período no puede terminar después de hoy."
        )
    if (hasta - desde).days + 1 > MAXIMO_DIAS_PERIODO:
        raise ConsultaDashboardInvalida(
            f"El período no puede superar {MAXIMO_DIAS_PERIODO} días."
        )
    return desde, hasta


def serie_dashboard(
    contexto: ApplicationContext,
    filtros: Filtros,
    desde: date | None,
    hasta: date | None,
) -> SerieDashboard:
    repo = repositorio(contexto)
    desde, hasta = periodo(contexto, desde, hasta)
    granularidad = granularidad_para(desde, hasta)
    ventana = ventana_de_dias(desde, hasta)
    por_dia = repo.conteos_por_dia(filtros, ventana)
    lista = baldes(desde, hasta, granularidad)
    fines = tuple(inicio_del_dia(b.hasta + timedelta(days=1)) for b in lista)
    pendientes = repo.pendientes_en(filtros, fines)
    puntos = []
    for balde, fin, pendientes_al_final in zip(
        lista, fines, pendientes, strict=True
    ):
        dias = [por_dia[d] for d in por_dia if balde.desde <= d <= balde.hasta]
        puntos.append(
            PuntoSerie(
                balde=balde,
                ingresadas=sum(c.ingresadas for c in dias),
                cerradas=sum(c.cierres.total for c in dias),
                entregadas=sum(c.cierres.entregadas for c in dias),
                sin_reparacion=sum(c.cierres.sin_reparacion for c in dias),
                devueltas_rt=sum(c.cierres.devueltas_rt for c in dias),
                canceladas=sum(c.cierres.canceladas for c in dias),
                pendientes_al_final=pendientes_al_final,
                fin=fin,
            )
        )
    return SerieDashboard(
        desde=desde,
        hasta=hasta,
        granularidad=granularidad,
        puntos=tuple(puntos),
        resumen=repo.resumen_periodo(filtros, ventana),
    )


# --- C y E: etapas y antiguedad ----------------------------------------------


@dataclass(frozen=True)
class Barra:
    clave: str
    nombre: str
    cantidad: int


@dataclass(frozen=True)
class EtapasDashboard:
    generado_en: datetime
    pendientes: int
    etapas: tuple[Barra, ...]
    antiguedad: tuple[Barra, ...]


def etapas_dashboard(
    contexto: ApplicationContext, filtros: Filtros
) -> EtapasDashboard:
    repo = repositorio(contexto)
    ahora = contexto.ahora()
    abiertas = _de_codigos(
        contexto, situaciones_abiertas(contexto, repo), repo.abiertas(filtros)
    )
    cuenta: dict[str, int] = {e.clave: 0 for e in ETAPAS}
    for abierta in abiertas:
        cuenta[etapa_de(abierta.situacion).clave] += 1
    tramos = repo.antiguedad(filtros, ahora)
    return EtapasDashboard(
        generado_en=ahora,
        pendientes=len(abiertas),
        etapas=tuple(
            Barra(e.clave, e.nombre, cuenta[e.clave])
            for e in ETAPAS
            if e.clave not in ETAPAS_DE_TRANSICION or cuenta[e.clave]
        ),
        antiguedad=tuple(
            Barra(t.clave, t.nombre, tramos.get(t.clave, 0))
            for t in TRAMOS_ANTIGUEDAD
        ),
    )


# --- D: historico ------------------------------------------------------------


@dataclass(frozen=True)
class PedidoProfundizacion:
    """El drill-down tal como llega de la API (antes de resolverlo)."""

    tipo: TipoProfundizacion = TipoProfundizacion.TODAS
    desde: date | None = None
    hasta: date | None = None
    instante: datetime | None = None
    cierres: tuple[TipoCierre, ...] = ()
    situaciones: tuple[str, ...] = ()
    etapa: str | None = None
    tramo: str | None = None
    hoy: bool = False


def resolver(
    contexto: ApplicationContext,
    repo: ReportesRepository,
    filtros: Filtros,
    pedido: PedidoProfundizacion,
) -> Profundizacion:
    t = pedido.tipo
    if t in (
        TipoProfundizacion.INGRESADAS,
        TipoProfundizacion.CERRADAS,
        TipoProfundizacion.ANULADAS,
    ):
        if pedido.desde is None or pedido.hasta is None:
            raise ConsultaDashboardInvalida(
                "El drill-down por fecha necesita «desde» y «hasta»."
            )
        _validar_dias(pedido.desde, pedido.hasta)
        if pedido.desde > pedido.hasta:
            raise ConsultaDashboardInvalida(
                "La fecha «desde» es posterior a «hasta»."
            )
        ventana = ventana_de_dias(pedido.desde, pedido.hasta)
        return Profundizacion(
            tipo=t,
            inicio=ventana.inicio,
            fin=ventana.fin,
            cierres=pedido.cierres if t is TipoProfundizacion.CERRADAS else (),
        )
    if t is TipoProfundizacion.PENDIENTES_AL:
        if pedido.instante is None:
            raise ConsultaDashboardInvalida(
                "El drill-down de pendientes de un período necesita el "
                "instante."
            )
        _validar_instante(pedido.instante)
        return Profundizacion(tipo=t, inicio=pedido.instante)
    if t is TipoProfundizacion.TRAMO:
        if pedido.tramo not in {tr.clave for tr in TRAMOS_ANTIGUEDAD}:
            raise ConsultaDashboardInvalida("Tramo de antigüedad desconocido.")
        return Profundizacion(tipo=t, tramo=pedido.tramo)
    if t is TipoProfundizacion.CODIGOS:
        situaciones = set(pedido.situaciones)
        if pedido.etapa:
            try:
                situaciones |= set(etapa_por_clave(pedido.etapa).situaciones)
            except KeyError:
                raise ConsultaDashboardInvalida("Etapa desconocida.") from None
        if not situaciones:
            raise ConsultaDashboardInvalida(
                "El drill-down por situación necesita una etapa o situación."
            )
        abiertas = _de_codigos(
            contexto,
            situaciones_abiertas(contexto, repo),
            repo.abiertas(filtros),
        )
        if pedido.etapa:
            elegidas = [
                a.codigo
                for a in abiertas
                if etapa_de(a.situacion).clave == pedido.etapa
                or a.situacion in pedido.situaciones
            ]
        else:
            elegidas = [
                a.codigo for a in abiertas if a.situacion in situaciones
            ]
        return Profundizacion(tipo=t, codigos=tuple(elegidas))
    return Profundizacion(tipo=t)


@dataclass(frozen=True)
class FilaDashboard:
    fila: FilaHistorico
    situacion: str | None
    antiguedad_dias: int | None
    resolucion_dias: float | None


@dataclass(frozen=True)
class HistoricoDashboard:
    generado_en: datetime
    total: int
    pagina: int
    por_pagina: int
    filas: tuple[FilaDashboard, ...]


def _completar(
    contexto: ApplicationContext,
    repo: ReportesRepository,
    pagina: PaginaHistorico,
    ahora: datetime,
) -> list[FilaDashboard]:
    abiertas_en_pagina = [
        f.codigo for f in pagina.filas if f.cerrada_en is None
    ]
    situaciones = {}
    if abiertas_en_pagina:
        situaciones = {
            a.codigo: a.situacion
            for a in _de_codigos(
                contexto,
                situaciones_abiertas(contexto, repo),
                abiertas_en_pagina,
            )
        }
    return [
        FilaDashboard(
            fila=f,
            situacion=situaciones.get(f.codigo)
            if f.cerrada_en is None
            else None,
            antiguedad_dias=(
                antiguedad_dias(f.creada_en, ahora)
                if f.cerrada_en is None
                else None
            ),
            resolucion_dias=(
                (f.cerrada_en - f.creada_en).total_seconds() / 86400
                if f.cerrada_en
                else None
            ),
        )
        for f in pagina.filas
    ]


def historico_dashboard(
    contexto: ApplicationContext,
    filtros: Filtros,
    pedido: PedidoProfundizacion,
    *,
    busqueda: str | None = None,
    columna: ColumnaOrden = ColumnaOrden.CREADA_EN,
    descendente: bool = True,
    pagina: int = 1,
    por_pagina: int = 25,
) -> HistoricoDashboard:
    if not 1 <= pagina <= MAXIMA_PAGINA or not (
        1 <= por_pagina <= MAXIMO_POR_PAGINA
    ):
        raise ConsultaDashboardInvalida(
            f"Página de 1 a {MAXIMA_PAGINA} y hasta {MAXIMO_POR_PAGINA} "
            "filas por página."
        )
    repo = repositorio(contexto)
    ahora = contexto.ahora()
    profundizacion = resolver(contexto, repo, filtros, pedido)
    resultado = repo.historico(
        filtros,
        profundizacion,
        ahora=ahora,
        busqueda=busqueda,
        columna=columna,
        descendente=descendente,
        limite=por_pagina,
        desplazamiento=(pagina - 1) * por_pagina,
    )
    return HistoricoDashboard(
        generado_en=ahora,
        total=resultado.total,
        pagina=pagina,
        por_pagina=por_pagina,
        filas=tuple(_completar(contexto, repo, resultado, ahora)),
    )


# --- CSV (D-E5-11) -----------------------------------------------------------

ORIGEN = {
    "CLIENTE_EXTERNO": "Cliente externo",
    "RT_INTERNO": "Equipos RT",
    "RMA_GARANTIA_REPARACION": "Garantía RMA",
}
ESTADO = {
    "REQUERIMIENTO": "Ingresada",
    "EN_REVISION": "En revisión técnica",
    "HABILITADA": "Habilitada",
    "EN_COLA": "En cola",
    "EN_REPARACION": "En reparación",
    "REPARACION_LISTA": "Reparación lista",
    "ENTREGADA": "Entregada",
    "CANCELADA": "Cancelada",
}
CIERRE = {
    TipoCierre.ENTREGADA: "Entregada",
    TipoCierre.ENTREGADA_SIN_REPARACION: "Entregada sin reparación",
    TipoCierre.DEVUELTA_RT: "Devuelta a Gestión RT",
    TipoCierre.CANCELADA: "Cancelada",
}
COLUMNAS_CSV = (
    "Orden",
    "Ingreso",
    "Equipo",
    "Origen",
    "Estado",
    "Situación operativa",
    "Técnico de la última ejecución",
    "Antigüedad (días)",
    "Cierre",
    "Tipo de cierre",
    "Resolución (días)",
    # REQ024 (DEC-AJ-100): al final, para no correr las columnas de
    # siempre en las planillas que ya las usan.
    "Es una garantía",
)


# Las mismas etiquetas que ``etiquetas.ts`` (SITUACION) del frontend.
SITUACION = {
    "PENDIENTE_RECEPCION": "Pendiente de recepción",
    "PENDIENTE_DEFINICION": "Pendiente de definición",
    "REQUIERE_AGREGAR_TRABAJOS": "Requiere agregar trabajos",
    "ESPERANDO_AUTORIZACION": "Esperando autorización",
    "PRECIO_PENDIENTE": "Precio pendiente de definición",
    "ESPERANDO_RECURSOS": "Esperando repuestos",
    "PENDIENTE_PRIORIDAD": "Pendiente de prioridad",
    "EN_COLA": "En cola",
    "TOMADA": "Tomada por el técnico",
    "EN_REPARACION": "En reparación",
    "REQUIERE_REVISION_TECNICA": "Requiere revisión técnica",
    "CONTROL_TECNICO": "Control de la reparación",
    "PENDIENTE_NOTIFICACION": "Pendiente de aviso",
    "PENDIENTE_COBRO": "Pendiente de cobro",
    "PENDIENTE_CHECKIN": "Pendiente de verificación de funciones básicas",
    "LISTA_PARA_ENTREGAR": "Lista para entregar",
    "SIN_TRABAJOS_VIGENTES": "Sin trabajos vigentes",
    "CANCELADA_PENDIENTE_DEVOLUCION": "Cancelada, pendiente de devolución",
    "CERRADA": "Cerrada",
    "SIN_TAREAS": "Sin tareas pendientes",
}


# D-E5-11: tope de filas del CSV (unos 3 años a 300 Ordenes por mes).
# Mas filas: 422, para que se acote con filtros o con el drill-down.
TOPE_CSV = 10_000

_INICIO_DE_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _celda(valor: object) -> object:
    """Texto que una planilla no interprete como formula (inyeccion CSV):
    se antepone un apostrofo a lo que empieza con = + - @ tab o \\r."""
    if isinstance(valor, str) and valor.startswith(_INICIO_DE_FORMULA):
        return "'" + valor
    return valor


def _fecha(instante: datetime | None) -> str:
    if instante is None:
        return ""
    return instante.astimezone(ZONA_CORDOBA).strftime("%d/%m/%Y %H:%M")


def csv_dashboard(
    contexto: ApplicationContext,
    filtros: Filtros,
    pedido: PedidoProfundizacion,
    *,
    busqueda: str | None = None,
    columna: ColumnaOrden = ColumnaOrden.CREADA_EN,
    descendente: bool = True,
) -> str:
    """El historico completo del predicado, sin datos personales del
    cliente, IMEI, PIN ni importes. Separador ``;`` (Excel en es-AR)."""
    repo = repositorio(contexto)
    ahora = contexto.ahora()
    profundizacion = resolver(contexto, repo, filtros, pedido)
    resultado = repo.historico(
        filtros,
        profundizacion,
        ahora=ahora,
        busqueda=busqueda,
        columna=columna,
        descendente=descendente,
        limite=TOPE_CSV,
        desplazamiento=0,
    )
    if resultado.total > TOPE_CSV:
        raise ConsultaDashboardInvalida(
            f"El CSV admite hasta {TOPE_CSV} Ordenes y la consulta tiene "
            f"{resultado.total}: acotala con los filtros o el drill-down."
        )
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(COLUMNAS_CSV)
    for fila in _completar(contexto, repo, resultado, ahora):
        f = fila.fila
        escritor.writerow(
            [
                _celda(v)
                for v in (
                    f.codigo,
                    _fecha(f.creada_en),
                    f.equipo,
                    ORIGEN.get(f.origen, f.origen),
                    (
                        CIERRE[f.tipo_cierre]
                        if f.tipo_cierre
                        else ESTADO.get(f.estado_workflow, f.estado_workflow)
                    ),
                    SITUACION.get(fila.situacion, fila.situacion or ""),
                    f.tecnico_nombre or "",
                    ""
                    if fila.antiguedad_dias is None
                    else fila.antiguedad_dias,
                    _fecha(f.cerrada_en),
                    CIERRE[f.tipo_cierre] if f.tipo_cierre else "",
                    ""
                    if fila.resolucion_dias is None
                    else f"{fila.resolucion_dias:.1f}".replace(".", ","),
                    "Sí" if f.indicador_garantia else "No",
                )
            ]
        )
    return salida.getvalue()


# --- Opciones de los filtros -------------------------------------------------


@dataclass(frozen=True)
class Opcion:
    valor: str
    nombre: str


@dataclass(frozen=True)
class OpcionesDashboard:
    tecnicos: tuple[Opcion, ...]
    tipos: tuple[Opcion, ...]


def opciones_dashboard(contexto: ApplicationContext) -> OpcionesDashboard:
    """Tecnicos (usuarios con el rol) y tipos de reparacion del catalogo."""
    usuarios = contexto.catalogos.listar_usuarios()
    tecnicos = sorted(
        (
            Opcion(u.id, u.nombre)
            for u in usuarios
            if RolUsuario.TECNICO in (u.roles or (u.rol,))
        ),
        key=lambda o: o.nombre.lower(),
    )
    tipos = sorted(
        (
            Opcion(t.id, t.nombre)
            for t in contexto.catalogos.listar_tipos_reparacion()
        ),
        key=lambda o: o.nombre.lower(),
    )
    return OpcionesDashboard(tecnicos=tuple(tecnicos), tipos=tuple(tipos))
