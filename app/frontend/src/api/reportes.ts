/**
 * Dashboard operativo (REQ022, DEC-AJ-95): endpoints de solo lectura.
 *
 * El servidor agrega en PostgreSQL y devuelve números y una página de
 * filas: el frontend nunca baja todas las Órdenes. Sin datos del cliente,
 * IMEI, PIN ni importes. Permiso: `REPORTES_CONSULTAR`. Los tipos y la
 * forma de los parámetros están en `features/reportes/dashboard/modelo.ts`
 * (funciones puras, probadas con `node --test`).
 */

import {
  type EtapasDashboard,
  type FiltrosDashboard,
  type HistoricoDashboard,
  type OpcionesDashboard,
  type PedidoHistorico,
  type ResumenDashboard,
  type SerieDashboard,
  parametrosDeFiltros,
  parametrosDeHistorico,
} from "../features/reportes/dashboard/modelo";
import { get, getArchivo } from "./client";

const BASE = "/api/reports/dashboard";

const conConsulta = (ruta: string, p: URLSearchParams) => {
  const texto = p.toString();
  return texto ? `${ruta}?${texto}` : ruta;
};

export function obtenerOpcionesDashboard(): Promise<OpcionesDashboard> {
  return get<OpcionesDashboard>(`${BASE}/options`);
}

export function obtenerResumenDashboard(filtros: FiltrosDashboard): Promise<ResumenDashboard> {
  return get<ResumenDashboard>(conConsulta(`${BASE}/summary`, parametrosDeFiltros(filtros)));
}

export function obtenerSerieDashboard(
  filtros: FiltrosDashboard,
  desde: string,
  hasta: string,
): Promise<SerieDashboard> {
  const p = parametrosDeFiltros(filtros);
  p.set("desde", desde);
  p.set("hasta", hasta);
  return get<SerieDashboard>(conConsulta(`${BASE}/series`, p));
}

export function obtenerEtapasDashboard(filtros: FiltrosDashboard): Promise<EtapasDashboard> {
  return get<EtapasDashboard>(conConsulta(`${BASE}/stages`, parametrosDeFiltros(filtros)));
}

export function obtenerHistoricoDashboard(
  filtros: FiltrosDashboard,
  pedido: PedidoHistorico,
): Promise<HistoricoDashboard> {
  const p = parametrosDeHistorico(filtros, pedido);
  p.set("pagina", String(pedido.pagina));
  p.set("por_pagina", String(pedido.porPagina));
  return get<HistoricoDashboard>(conConsulta(`${BASE}/orders`, p));
}

/** D-E5-11: el histórico completo del drill-down, en CSV, sin datos personales. */
export function descargarCsvDashboard(
  filtros: FiltrosDashboard,
  pedido: Omit<PedidoHistorico, "pagina" | "porPagina">,
): Promise<Blob> {
  return getArchivo(conConsulta(`${BASE}/orders.csv`, parametrosDeHistorico(filtros, pedido)));
}
