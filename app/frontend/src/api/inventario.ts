/**
 * Llamadas a la API de inventario operativo.
 *
 * El backend calcula reservado y disponible y valida rol, motivo,
 * duplicados y confirmaciones; acá solo se arma el request.
 */

import type {
  DetalleInsumo,
  MovimientoInventario,
  ResultadoMovimientoStock,
  ResultadoRevalidacion,
  SituacionInsumo,
  TipoMovimientoInsumo,
} from "../types/api";
import type { CambioConfiguracion } from "./configuracion";
import { get, post } from "./client";

function consulta(parametros: Record<string, string | null | undefined>) {
  const valores = Object.entries(parametros).filter(
    (par): par is [string, string] => Boolean(par[1]),
  );
  return valores.length ? `?${new URLSearchParams(valores)}` : "";
}

export function listarInventario(
  buscar: string | null,
  soloFaltantes: boolean,
  bajoMinimo = false,
): Promise<SituacionInsumo[]> {
  return get<SituacionInsumo[]>(
    `/api/inventory${consulta({
      buscar,
      solo_faltantes: soloFaltantes ? "true" : null,
      // DEC-AJ-11: bajo el mínimo (con o sin reposición solicitada).
      bajo_minimo: bajoMinimo ? "true" : null,
    })}`,
  );
}

export function obtenerInsumo(insumoId: string): Promise<DetalleInsumo> {
  return get<DetalleInsumo>(`/api/inventory/${insumoId}`);
}

export function listarMovimientos(
  insumoId: string | null,
  tipo: TipoMovimientoInsumo | null,
): Promise<MovimientoInventario[]> {
  return get<MovimientoInventario[]>(
    `/api/inventory/movements${consulta({ insumo_id: insumoId, tipo })}`,
  );
}

/** REQ020: filtros de la vista global (días `AAAA-MM-DD`, los dos incluidos). */
export interface FiltrosMovimientos {
  insumoId?: string | null;
  tipo?: TipoMovimientoInsumo | null;
  usuarioId?: string | null;
  desde?: string | null;
  hasta?: string | null;
}

/** REQ020: el libro de movimientos, con filtros (del más antiguo al más reciente). */
export function consultarMovimientos(filtros: FiltrosMovimientos): Promise<MovimientoInventario[]> {
  return get<MovimientoInventario[]>(
    `/api/inventory/movements${consulta({
      insumo_id: filtros.insumoId,
      tipo: filtros.tipo,
      usuario_id: filtros.usuarioId,
      desde: filtros.desde,
      hasta: filtros.hasta,
    })}`,
  );
}

/**
 * REQ020: altas y modificaciones de Productos, Categorías y Marcas (la
 * auditoría existente), la más reciente primero. Sin edición.
 */
export function listarCambiosCatalogo(
  filtros: Omit<FiltrosMovimientos, "tipo" | "insumoId"> & { clave?: string | null },
): Promise<CambioConfiguracion[]> {
  return get<CambioConfiguracion[]>(
    `/api/inventory/catalog-changes${consulta({
      clave: filtros.clave,
      usuario_id: filtros.usuarioId,
      desde: filtros.desde,
      hasta: filtros.hasta,
    })}`,
  );
}

export interface DatosMovimientoStock {
  motivo: string;
  referencia: string | null;
  /** Clave del envío: un reintento no se aplica dos veces. */
  operacion_id: string;
  /** DEC-MI-10: número de lote o serie de un ingreso. */
  lote?: string | null;
  /** DEC-MI-10: lote existente de un ajuste ("" o null: sin lote). */
  lote_id?: string | null;
}

/** Ingreso de existencias (Administración o Coordinación). */
export function registrarIngreso(
  insumoId: string,
  usuarioId: string,
  cantidad: string,
  datos: DatosMovimientoStock,
): Promise<ResultadoMovimientoStock> {
  return post<ResultadoMovimientoStock>(`/api/inventory/${insumoId}/receipts`, {
    usuario_id: usuarioId,
    cantidad,
    ...datos,
  });
}

/**
 * Ajuste como diferencia de unidades (+ suma, − resta). `confirmado` es la
 * confirmación explícita que el backend exige en todo ajuste negativo.
 */
export function registrarAjuste(
  insumoId: string,
  usuarioId: string,
  diferencia: string,
  datos: DatosMovimientoStock,
  confirmado: boolean,
): Promise<ResultadoMovimientoStock> {
  return post<ResultadoMovimientoStock>(
    `/api/inventory/${insumoId}/adjustments`,
    { usuario_id: usuarioId, diferencia, confirmado, ...datos },
  );
}

/**
 * DEC-AJ-73: ajuste por la cantidad física contada (productos sin lote ni
 * serie). El cuerpo lo arma `cuerpoAjusteConteo`; si el físico cambió, el
 * backend responde 409 `STOCK_CAMBIADO` con los valores actuales.
 */
export function registrarAjusteConteo(
  insumoId: string,
  cuerpo: Record<string, unknown>,
): Promise<ResultadoMovimientoStock> {
  return post<ResultadoMovimientoStock>(`/api/inventory/${insumoId}/adjustments`, cuerpo);
}

/** Revalida las Órdenes que esperan recursos con el stock actual. */
export function revalidarOrdenes(
  usuarioId: string,
): Promise<ResultadoRevalidacion> {
  return post<ResultadoRevalidacion>("/api/inventory/revalidate-orders", {
    usuario_id: usuarioId,
  });
}
