/**
 * Dashboard operativo (REQ022, DEC-AJ-95): tipos de la API, parámetros y
 * formato. Funciones puras, sin React ni pedidos, para probarlas con
 * `node --test`. Las definiciones de los indicadores viven en el backend
 * (`application/reporting/definiciones.py`); acá solo se presentan.
 */

export type OrigenOrden = "CLIENTE_EXTERNO" | "RT_INTERNO" | "RMA_GARANTIA_REPARACION";
export type TipoCierre = "ENTREGADA" | "ENTREGADA_SIN_REPARACION" | "DEVUELTA_RT" | "CANCELADA";
export type Granularidad = "dia" | "semana" | "mes";
export type ColumnaOrden = "codigo" | "creada_en" | "antiguedad" | "cerrada_en" | "resolucion";

/** Filtros de dimensión: valen para todos los bloques. */
export interface FiltrosDashboard {
  origen: OrigenOrden | "";
  tecnico: string;
  tipo: string;
  /** REQ024 (DEC-AJ-100): «Es una garantía» ("true", "false" o "" = todas). */
  garantia?: "" | "true" | "false";
}

export const SIN_FILTROS: FiltrosDashboard = { origen: "", tecnico: "", tipo: "", garantia: "" };

export interface Cierres {
  total: number;
  entregadas: number;
  sin_reparacion: number;
  devueltas_rt: number;
  canceladas: number;
  exitosas: number;
}

export interface ResumenDashboard {
  generado_en: string;
  hoy: string;
  /** Fin de la ventana de «ayer»: el mismo horario transcurrido (D-E5-07). */
  ayer_hasta: string;
  ingresadas_hoy: number;
  ingresadas_ayer: number;
  cierres_hoy: Cierres;
  cierres_ayer: Cierres;
  anuladas_hoy: number;
  pendientes: number;
  pendientes_ayer: number;
  minigrafico: { dias: string[]; ingresadas: number[]; cerradas: number[] };
  listas_para_entregar: {
    cantidad: number;
    de_equipos_rt: number;
    con_tramite_previo: number;
    mas_antigua_dias: number | null;
  };
}

export interface PuntoSerie {
  clave: string;
  desde: string;
  hasta: string;
  /** Instante del final del balde (drill-down de los pendientes). */
  fin: string;
  ingresadas: number;
  cerradas: number;
  entregadas: number;
  sin_reparacion: number;
  devueltas_rt: number;
  canceladas: number;
  pendientes_al_final: number;
}

export interface SerieDashboard {
  desde: string;
  hasta: string;
  granularidad: Granularidad;
  puntos: PuntoSerie[];
  resumen: {
    ingresadas: number;
    cierres: Cierres;
    cierres_por_ingreso: number | null;
    mediana_resolucion_dias: number | null;
    promedio_resolucion_dias: number | null;
    resueltas_para_mediana: number;
    mediana_hasta_lista_dias: number | null;
    ingresadas_ya_cerradas: number;
    proporcion_ya_cerradas: number | null;
  };
}

export interface BarraDashboard {
  clave: string;
  nombre: string;
  cantidad: number;
}

export interface EtapasDashboard {
  generado_en: string;
  pendientes: number;
  etapas: BarraDashboard[];
  antiguedad: BarraDashboard[];
}

export interface FilaHistorico {
  codigo: string;
  origen: OrigenOrden;
  /** REQ024 (DEC-AJ-100): marcada o Garantía RMA. */
  indicador_garantia?: boolean;
  estado_workflow: string;
  creada_en: string;
  cerrada_en: string | null;
  tipo_cierre: TipoCierre | null;
  equipo: string;
  situacion: string | null;
  /** D-E5-14: el titular de la última Ejecución. */
  tecnico_ultima_ejecucion: string | null;
  antiguedad_dias: number | null;
  resolucion_dias: number | null;
}

export interface HistoricoDashboard {
  generado_en: string;
  total: number;
  pagina: number;
  por_pagina: number;
  filas: FilaHistorico[];
}

export interface OpcionesDashboard {
  tecnicos: { valor: string; nombre: string }[];
  tipos: { valor: string; nombre: string }[];
}

/** El drill-down: qué Órdenes muestra el histórico. */
export type Profundizacion =
  | { tipo: "ingresadas" | "cerradas" | "anuladas"; desde: string; hasta: string; cierres?: TipoCierre[]; etiqueta: string }
  | { tipo: "pendientes"; etiqueta: string }
  | { tipo: "pendientes_al"; instante: string; etiqueta: string }
  | { tipo: "codigos"; etapa?: string; situaciones?: string[]; etiqueta: string }
  | { tipo: "tramo"; tramo: string; etiqueta: string };

export interface PedidoHistorico {
  profundizacion: Profundizacion | null;
  busqueda: string;
  orden: ColumnaOrden;
  descendente: boolean;
  pagina: number;
  porPagina: number;
}

/** Los filtros como parámetros (sin los vacíos). */
export function parametrosDeFiltros(filtros: FiltrosDashboard): URLSearchParams {
  const p = new URLSearchParams();
  if (filtros.origen) p.set("origen", filtros.origen);
  if (filtros.tecnico) p.set("tecnico", filtros.tecnico);
  if (filtros.tipo) p.set("tipo", filtros.tipo);
  if (filtros.garantia) p.set("garantia", filtros.garantia);
  return p;
}

/** Filtros, drill-down, búsqueda y orden del histórico como parámetros. */
export function parametrosDeHistorico(
  filtros: FiltrosDashboard,
  pedido: Omit<PedidoHistorico, "pagina" | "porPagina">,
): URLSearchParams {
  const p = parametrosDeFiltros(filtros);
  const d = pedido.profundizacion;
  if (d) {
    p.set("drill", d.tipo);
    switch (d.tipo) {
      case "ingresadas":
      case "cerradas":
      case "anuladas":
        p.set("desde", d.desde);
        p.set("hasta", d.hasta);
        for (const c of d.cierres ?? []) p.append("cierre", c);
        break;
      case "pendientes_al":
        p.set("instante", d.instante);
        break;
      case "codigos":
        if (d.etapa) p.set("etapa", d.etapa);
        for (const s of d.situaciones ?? []) p.append("situacion", s);
        break;
      case "tramo":
        p.set("tramo", d.tramo);
        break;
      case "pendientes":
        break;
    }
  }
  if (pedido.busqueda.trim()) p.set("q", pedido.busqueda.trim());
  p.set("orden", pedido.orden);
  p.set("descendente", String(pedido.descendente));
  return p;
}


// --- Presentación ----------------------------------------------------------

export const ZONA_HORARIA = "America/Argentina/Cordoba";

export const CIERRE_ETIQUETA: Record<TipoCierre, string> = {
  ENTREGADA: "Entregada",
  ENTREGADA_SIN_REPARACION: "Entregada sin reparación",
  DEVUELTA_RT: "Devuelta a Gestión RT",
  CANCELADA: "Cancelada",
};

export type Rango = "7" | "30" | "90" | "custom";

/** Suma días a un AAAA-MM-DD (aritmética de calendario, sin horas). */
export function sumarDias(dia: string, cantidad: number): string {
  const fecha = new Date(`${dia}T12:00:00Z`);
  fecha.setUTCDate(fecha.getUTCDate() + cantidad);
  return fecha.toISOString().slice(0, 10);
}

/** El período de un rango predefinido, con hoy incluido. */
export function periodoDe(rango: Exclude<Rango, "custom">, hoy: string): { desde: string; hasta: string } {
  return { desde: sumarDias(hoy, -(Number(rango) - 1)), hasta: hoy };
}

export const fechaCorta = (dia: string) => `${dia.slice(8, 10)}/${dia.slice(5, 7)}`;
export const fechaLarga = (dia: string) => `${dia.slice(8, 10)}/${dia.slice(5, 7)}/${dia.slice(0, 4)}`;

const formatoFechaHora = new Intl.DateTimeFormat("es-AR", {
  timeZone: ZONA_HORARIA,
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});
const formatoDia = new Intl.DateTimeFormat("en-CA", {
  timeZone: ZONA_HORARIA,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});
const formatoHora = new Intl.DateTimeFormat("es-AR", {
  timeZone: ZONA_HORARIA,
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

/** Fecha y hora de Córdoba de un instante ISO. */
export const fechaHora = (iso: string) => formatoFechaHora.format(new Date(iso));
/** Día de Córdoba (AAAA-MM-DD) de un instante ISO. */
export const diaLocal = (iso: string) => formatoDia.format(new Date(iso));
/** Hora de Córdoba (HH:MM) de un instante ISO. */
export const horaLocal = (iso: string) => formatoHora.format(new Date(iso));

export const unDecimal = (v: number | null) =>
  v === null ? "—" : v.toLocaleString("es-AR", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
export const porcentaje = (v: number | null) => (v === null ? "—" : `${Math.round(v * 100)} %`);

/** Rótulo largo de un balde de la serie. */
export function etiquetaBalde(p: { desde: string; hasta: string }, granularidad: Granularidad): string {
  if (granularidad === "dia") return fechaLarga(p.desde);
  if (granularidad === "semana") return `Semana del ${fechaCorta(p.desde)} al ${fechaCorta(p.hasta)}`;
  return `Mes de ${p.desde.slice(5, 7)}/${p.desde.slice(0, 4)}`;
}

export const NOMBRE_GRANULARIDAD: Record<Granularidad, string> = { dia: "día", semana: "semana", mes: "mes" };

export function filtrosActivos(filtros: FiltrosDashboard): number {
  return [filtros.origen, filtros.tecnico, filtros.tipo, filtros.garantia].filter(Boolean).length;
}

/** Diferencia contra la referencia (ayer al mismo horario). */
export function variacion(actual: number, anterior: number): { signo: "sube" | "baja" | "igual"; valor: number } {
  const diferencia = actual - anterior;
  return { signo: diferencia > 0 ? "sube" : diferencia < 0 ? "baja" : "igual", valor: Math.abs(diferencia) };
}

/** Clave estable de un drill-down, para marcar el KPI o la barra activa. */
export function claveDe(p: Profundizacion | null): string {
  if (!p) return "";
  switch (p.tipo) {
    case "ingresadas":
    case "cerradas":
    case "anuladas":
      return `${p.tipo}:${p.desde}:${p.hasta}:${(p.cierres ?? []).join(",")}`;
    case "pendientes":
      return "pendientes";
    case "pendientes_al":
      return `pendientes_al:${p.instante}`;
    case "codigos":
      return `codigos:${p.etapa ?? ""}:${(p.situaciones ?? []).join(",")}`;
    case "tramo":
      return `tramo:${p.tramo}`;
  }
}

/** Desglose de los cierres para el pie del KPI y el tooltip. */
export function desgloseCierres(c: Cierres): string {
  const partes = [`${c.entregadas} entregadas`];
  if (c.devueltas_rt) partes.push(`${c.devueltas_rt} devueltas a Gestión RT`);
  if (c.sin_reparacion) partes.push(`${c.sin_reparacion} sin reparación`);
  partes.push(`${c.canceladas} canceladas`);
  return partes.join(" · ");
}

/** Pie de «Listas para entregar»: la espera de la más antigua. */
export function textoEspera(l: ResumenDashboard["listas_para_entregar"]): string {
  if (l.cantidad === 0) return "Ninguna esperando";
  if (l.mas_antigua_dias === null) return "Sin fecha de «lista» registrada";
  return `La más antigua espera ${l.mas_antigua_dias} ${l.mas_antigua_dias === 1 ? "día" : "días"}`;
}
