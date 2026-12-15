/**
 * PROTOTIPO REQ022 — definiciones de los indicadores, en funciones puras.
 *
 * Cada función implementa una entrada del diccionario de
 * `docs/reportes-dashboard-propuesta.md` sobre las filas ficticias. En la
 * versión definitiva estas fórmulas se trasladan a consultas SQL
 * agregadas (el frontend recibe números, no Órdenes); acá sirven para
 * validar las definiciones con el PO y para probarlas con `node --test`.
 *
 * Reglas comunes:
 * - Una Orden se cuenta una sola vez (nunca por trabajo, técnico o repuesto).
 * - Los días se cortan en la zona America/Argentina/Cordoba.
 * - «Cerrada» = fin del proceso (`cerrada_en`). Una anulación sin
 *   devolución todavía no cierra: sigue pendiente.
 */

import {
  type CodigoSituacion,
  ETAPAS,
  type OrdenReporte,
  type Origen,
  type TipoCierre,
  ZONA_HORARIA,
  etapaDe,
} from "./modelo.ts";

const DIA_MS = 86_400_000;

const formatoDia = new Intl.DateTimeFormat("en-CA", {
  timeZone: ZONA_HORARIA,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** Día calendario de Córdoba (AAAA-MM-DD) de un instante. */
export function diaLocal(instante: string | number | Date): string {
  return formatoDia.format(new Date(instante));
}

/** Suma días a un AAAA-MM-DD (aritmética de calendario, sin horas). */
export function sumarDias(dia: string, cantidad: number): string {
  const fecha = new Date(`${dia}T12:00:00Z`);
  fecha.setUTCDate(fecha.getUTCDate() + cantidad);
  return fecha.toISOString().slice(0, 10);
}

/**
 * Fin de un día de Córdoba como instante UTC. Córdoba no tiene horario de
 * verano (UTC-3 fijo); en SQL se usa `AT TIME ZONE` y no se asume.
 */
export function finDelDia(dia: string): number {
  return Date.parse(`${dia}T23:59:59.999-03:00`);
}

export function diasEntre(desde: string | number, hasta: string | number): number {
  return (new Date(hasta).getTime() - new Date(desde).getTime()) / DIA_MS;
}

// --- Filtros de dimensión ---------------------------------------------------

export interface FiltrosDimension {
  origen: Origen | "";
  tecnico: string;
  tipo: string;
}

export const SIN_FILTROS: FiltrosDimension = { origen: "", tecnico: "", tipo: "" };

/**
 * Filtros que valen para todos los bloques. Técnico: la Orden en la que
 * participó (alguna Ejecución). Tipo: algún trabajo vigente de ese tipo.
 * En ambos la Orden se cuenta una vez aunque coincida varias veces.
 */
export function filtrarDimensiones(
  ordenes: OrdenReporte[],
  filtros: FiltrosDimension,
): OrdenReporte[] {
  return ordenes.filter(
    (o) =>
      (!filtros.origen || o.origen === filtros.origen) &&
      (!filtros.tecnico || o.tecnicos.includes(filtros.tecnico)) &&
      (!filtros.tipo || o.tipos.includes(filtros.tipo)),
  );
}

// --- Bloque A: KPIs ---------------------------------------------------------

export const CIERRE_EXITOSO: TipoCierre[] = ["ENTREGADA", "DEVUELTA_RT"];

export interface Cierres {
  total: number;
  exitosas: number;
  sinReparacion: number;
  canceladas: number;
}

export function contarCierres(ordenes: OrdenReporte[], dia: string): Cierres {
  const cerradas = ordenes.filter((o) => o.cerrada_en && diaLocal(o.cerrada_en) === dia);
  return {
    total: cerradas.length,
    exitosas: cerradas.filter((o) => CIERRE_EXITOSO.includes(o.tipo_cierre as TipoCierre)).length,
    sinReparacion: cerradas.filter((o) => o.tipo_cierre === "ENTREGADA_SIN_REPARACION").length,
    canceladas: cerradas.filter((o) => o.tipo_cierre === "CANCELADA").length,
  };
}

export function ingresadasEn(ordenes: OrdenReporte[], dia: string): number {
  return ordenes.filter((o) => diaLocal(o.creada_en) === dia).length;
}

/** Pendientes al final de un día: creadas hasta entonces y no cerradas. */
export function backlogAl(ordenes: OrdenReporte[], instante: number): number {
  return ordenes.filter(
    (o) =>
      Date.parse(o.creada_en) <= instante &&
      (o.cerrada_en === null || Date.parse(o.cerrada_en) > instante),
  ).length;
}

export function abiertas(ordenes: OrdenReporte[]): OrdenReporte[] {
  return ordenes.filter((o) => o.cerrada_en === null);
}

const TRAMITE_PREVIO_A_ENTREGA: CodigoSituacion[] = [
  "PENDIENTE_NOTIFICACION",
  "PENDIENTE_COBRO",
  "PENDIENTE_CHECKIN",
];

export interface KpisHoy {
  hoy: string;
  ingresadasHoy: number;
  ingresadasAyer: number;
  cierresHoy: Cierres;
  cierresAyer: Cierres;
  /** Anulaciones registradas hoy (pueden no estar cerradas todavía). */
  anuladasHoy: number;
  pendientes: number;
  pendientesAyer: number;
  listas: number;
  listasConTramite: number;
  listaMasAntiguaDias: number | null;
  ingresos7: number[];
  cierres7: number[];
}

export function kpisHoy(ordenes: OrdenReporte[], ahora: string): KpisHoy {
  const hoy = diaLocal(ahora);
  const ayer = sumarDias(hoy, -1);
  const abiertasHoy = abiertas(ordenes);
  const listas = abiertasHoy.filter((o) => o.situacion === "LISTA_PARA_ENTREGAR");
  const antiguedades = listas
    .filter((o) => o.lista_en)
    .map((o) => diasEntre(o.lista_en as string, ahora));
  const ultimos7 = Array.from({ length: 7 }, (_, i) => sumarDias(hoy, i - 6));
  return {
    hoy,
    ingresadasHoy: ingresadasEn(ordenes, hoy),
    ingresadasAyer: ingresadasEn(ordenes, ayer),
    cierresHoy: contarCierres(ordenes, hoy),
    cierresAyer: contarCierres(ordenes, ayer),
    anuladasHoy: ordenes.filter((o) => o.anulada_en && diaLocal(o.anulada_en) === hoy).length,
    pendientes: abiertasHoy.length,
    pendientesAyer: backlogAl(ordenes, finDelDia(ayer)),
    listas: listas.length,
    listasConTramite: abiertasHoy.filter((o) => TRAMITE_PREVIO_A_ENTREGA.includes(o.situacion)).length,
    listaMasAntiguaDias: antiguedades.length ? Math.floor(Math.max(...antiguedades)) : null,
    ingresos7: ultimos7.map((d) => ingresadasEn(ordenes, d)),
    cierres7: ultimos7.map((d) => contarCierres(ordenes, d).total),
  };
}

// --- Bloque B: evolución temporal --------------------------------------------

export type Granularidad = "dia" | "semana" | "mes";

/** Día hasta 45 días; semana hasta 180; mes por encima. */
export function granularidadPara(desde: string, hasta: string): Granularidad {
  const dias = diasEntre(`${desde}T00:00:00Z`, `${hasta}T00:00:00Z`) + 1;
  if (dias <= 45) return "dia";
  if (dias <= 180) return "semana";
  return "mes";
}

/** Clave del balde: el día, el lunes de su semana o el primer día del mes. */
export function baldeDe(dia: string, granularidad: Granularidad): string {
  if (granularidad === "dia") return dia;
  if (granularidad === "mes") return `${dia.slice(0, 7)}-01`;
  const fecha = new Date(`${dia}T12:00:00Z`);
  const desdeLunes = (fecha.getUTCDay() + 6) % 7;
  return sumarDias(dia, -desdeLunes);
}

export interface PuntoSerie {
  clave: string;
  desde: string;
  hasta: string;
  ingresadas: number;
  cerradas: number;
  exitosas: number;
  canceladas: number;
  /** Pendientes al final del balde (reconstruido con fechas, no estados). */
  pendientesAlFinal: number;
}

export function serieTemporal(
  ordenes: OrdenReporte[],
  desde: string,
  hasta: string,
  granularidad: Granularidad = granularidadPara(desde, hasta),
): PuntoSerie[] {
  const puntos = new Map<string, PuntoSerie>();
  for (let dia = desde; dia <= hasta; dia = sumarDias(dia, 1)) {
    const clave = baldeDe(dia, granularidad);
    const punto = puntos.get(clave);
    if (punto) punto.hasta = dia;
    else
      puntos.set(clave, {
        clave,
        desde: dia,
        hasta: dia,
        ingresadas: 0,
        cerradas: 0,
        exitosas: 0,
        canceladas: 0,
        pendientesAlFinal: 0,
      });
  }
  for (const o of ordenes) {
    const ingreso = diaLocal(o.creada_en);
    if (ingreso >= desde && ingreso <= hasta) {
      const punto = puntos.get(baldeDe(ingreso, granularidad));
      if (punto) punto.ingresadas += 1;
    }
    if (o.cerrada_en) {
      const cierre = diaLocal(o.cerrada_en);
      if (cierre >= desde && cierre <= hasta) {
        const punto = puntos.get(baldeDe(cierre, granularidad));
        if (punto) {
          punto.cerradas += 1;
          if (CIERRE_EXITOSO.includes(o.tipo_cierre as TipoCierre)) punto.exitosas += 1;
          if (o.tipo_cierre === "CANCELADA") punto.canceladas += 1;
        }
      }
    }
  }
  const lista = [...puntos.values()];
  for (const punto of lista) punto.pendientesAlFinal = backlogAl(ordenes, finDelDia(punto.hasta));
  return lista;
}

// --- Bloque C: estado operativo ----------------------------------------------

export interface BarraEtapa {
  clave: string;
  nombre: string;
  cantidad: number;
}

/**
 * Distribución de las Órdenes abiertas por etapa. Una Orden = una barra:
 * su situación operativa principal (la que ya calcula el backend por
 * precedencia) decide la etapa; los bloqueos secundarios no suman.
 */
export function distribucionPorEtapa(ordenes: OrdenReporte[]): BarraEtapa[] {
  const cuenta = new Map<string, number>(ETAPAS.map((e) => [e.clave, 0]));
  for (const o of abiertas(ordenes)) {
    const etapa = etapaDe(o.situacion);
    const clave = etapa ? etapa.clave : "OTRAS";
    cuenta.set(clave, (cuenta.get(clave) ?? 0) + 1);
  }
  return ETAPAS.map((e) => ({ clave: e.clave, nombre: e.nombre, cantidad: cuenta.get(e.clave) ?? 0 }));
}

// --- Bloque E: secundarios ----------------------------------------------------

export interface Tramo {
  clave: string;
  nombre: string;
  min: number;
  max: number;
}

/** Tramos descriptivos, sin umbral de demora (no hay SLA aprobado). */
export const TRAMOS_ANTIGUEDAD: Tramo[] = [
  { clave: "0-2", nombre: "0 a 2 días", min: 0, max: 3 },
  { clave: "3-7", nombre: "3 a 7 días", min: 3, max: 8 },
  { clave: "8-14", nombre: "8 a 14 días", min: 8, max: 15 },
  { clave: "15-30", nombre: "15 a 30 días", min: 15, max: 31 },
  { clave: "31+", nombre: "Más de 30 días", min: 31, max: Number.POSITIVE_INFINITY },
];

export function antiguedadDias(o: OrdenReporte, ahora: string): number {
  return Math.floor(diasEntre(o.creada_en, ahora));
}

export function tramoDe(dias: number): Tramo {
  return TRAMOS_ANTIGUEDAD.find((t) => dias >= t.min && dias < t.max) ?? TRAMOS_ANTIGUEDAD[0];
}

export function distribucionPorAntiguedad(ordenes: OrdenReporte[], ahora: string): BarraEtapa[] {
  const pendientes = abiertas(ordenes);
  return TRAMOS_ANTIGUEDAD.map((t) => ({
    clave: t.clave,
    nombre: t.nombre,
    cantidad: pendientes.filter((o) => tramoDe(antiguedadDias(o, ahora)).clave === t.clave).length,
  }));
}

export function mediana(valores: number[]): number | null {
  if (!valores.length) return null;
  const orden = [...valores].sort((a, b) => a - b);
  const medio = Math.floor(orden.length / 2);
  return orden.length % 2 ? orden[medio] : (orden[medio - 1] + orden[medio]) / 2;
}

export interface ResumenPeriodo {
  ingresadas: number;
  cerradas: number;
  exitosas: number;
  canceladas: number;
  /** Cerradas / ingresadas del mismo período (flujo, no cohorte). */
  ratioCierreIngreso: number | null;
  /** Días corridos de creación a cierre, cierres exitosos del período. */
  medianaResolucion: number | null;
  promedioResolucion: number | null;
  /** Días de creación a «reparación lista» (sin la espera del retiro). */
  medianaHastaLista: number | null;
  /** De las ingresadas en el período, qué parte ya terminó (cohorte). */
  cohorteResuelta: number | null;
}

export function resumenPeriodo(ordenes: OrdenReporte[], desde: string, hasta: string): ResumenPeriodo {
  const enRango = (instante: string | null) =>
    instante !== null && diaLocal(instante) >= desde && diaLocal(instante) <= hasta;
  const ingresadas = ordenes.filter((o) => enRango(o.creada_en));
  const cerradas = ordenes.filter((o) => enRango(o.cerrada_en));
  const exitosas = cerradas.filter((o) => CIERRE_EXITOSO.includes(o.tipo_cierre as TipoCierre));
  const resolucion = exitosas.map((o) => diasEntre(o.creada_en, o.cerrada_en as string));
  const hastaLista = ordenes
    .filter((o) => enRango(o.lista_en))
    .map((o) => diasEntre(o.creada_en, o.lista_en as string));
  return {
    ingresadas: ingresadas.length,
    cerradas: cerradas.length,
    exitosas: exitosas.length,
    canceladas: cerradas.filter((o) => o.tipo_cierre === "CANCELADA").length,
    ratioCierreIngreso: ingresadas.length ? cerradas.length / ingresadas.length : null,
    medianaResolucion: mediana(resolucion),
    promedioResolucion: resolucion.length ? resolucion.reduce((s, v) => s + v, 0) / resolucion.length : null,
    medianaHastaLista: mediana(hastaLista),
    cohorteResuelta: ingresadas.length
      ? ingresadas.filter((o) => o.cerrada_en !== null).length / ingresadas.length
      : null,
  };
}

// --- Bloque D: histórico y drill-down ------------------------------------------

/** Lo que un clic en un KPI, una barra o un punto agrega al histórico. */
export type Profundizacion =
  | { tipo: "ingresadas"; desde: string; hasta: string; etiqueta: string }
  | { tipo: "cerradas"; desde: string; hasta: string; etiqueta: string; soloCanceladas?: boolean }
  | { tipo: "pendientes"; etiqueta: string }
  | { tipo: "situaciones"; situaciones: CodigoSituacion[]; etiqueta: string }
  | { tipo: "tramo"; clave: string; etiqueta: string };

export function aplicarProfundizacion(
  ordenes: OrdenReporte[],
  p: Profundizacion | null,
  ahora: string,
): OrdenReporte[] {
  if (!p) return ordenes;
  switch (p.tipo) {
    case "ingresadas":
      return ordenes.filter((o) => {
        const d = diaLocal(o.creada_en);
        return d >= p.desde && d <= p.hasta;
      });
    case "cerradas":
      return ordenes.filter((o) => {
        if (!o.cerrada_en) return false;
        const d = diaLocal(o.cerrada_en);
        return d >= p.desde && d <= p.hasta && (!p.soloCanceladas || o.tipo_cierre === "CANCELADA");
      });
    case "pendientes":
      return abiertas(ordenes);
    case "situaciones":
      return abiertas(ordenes).filter((o) => p.situaciones.includes(o.situacion));
    case "tramo":
      return abiertas(ordenes).filter((o) => tramoDe(antiguedadDias(o, ahora)).clave === p.clave);
  }
}

export type ColumnaOrden = "id" | "creada_en" | "antiguedad" | "cerrada_en" | "resolucion";

export function resolucionDias(o: OrdenReporte): number | null {
  return o.cerrada_en ? diasEntre(o.creada_en, o.cerrada_en) : null;
}

export function ordenarHistorico(
  filas: OrdenReporte[],
  columna: ColumnaOrden,
  descendente: boolean,
  ahora: string,
): OrdenReporte[] {
  const valor = (o: OrdenReporte): number | string => {
    switch (columna) {
      case "id":
        return o.id;
      case "creada_en":
        return o.creada_en;
      case "antiguedad":
        return o.cerrada_en ? -1 : antiguedadDias(o, ahora);
      case "cerrada_en":
        return o.cerrada_en ?? "";
      case "resolucion":
        return resolucionDias(o) ?? -1;
    }
  };
  const signo = descendente ? -1 : 1;
  return [...filas].sort((a, b) => {
    const va = valor(a);
    const vb = valor(b);
    return va < vb ? -signo : va > vb ? signo : a.id.localeCompare(b.id);
  });
}

export function buscarTexto(filas: OrdenReporte[], texto: string): OrdenReporte[] {
  const t = texto.trim().toLowerCase();
  if (!t) return filas;
  return filas.filter((o) => o.id.toLowerCase().includes(t) || o.equipo.toLowerCase().includes(t));
}

/** CSV con `;` (Excel en es-AR) y comillas cuando hacen falta. */
export function aCsv(encabezados: string[], filas: (string | number | null)[][]): string {
  const celda = (v: string | number | null) => {
    const texto = v === null ? "" : String(v);
    return /[";\n]/.test(texto) ? `"${texto.replace(/"/g, '""')}"` : texto;
  };
  return [encabezados, ...filas].map((f) => f.map(celda).join(";")).join("\r\n");
}
