/**
 * Conciliación de inventario con el PDF del recuento (DEC-AJ-59 a 68).
 *
 * El backend lee el PDF, calcula el plan, los indicadores y las
 * excepciones, y aplica todo o nada. Acá solo se arman los pedidos y se
 * declaran los tipos de lo que responde: la pantalla no recalcula nada.
 */

import { get, getArchivo, post, postArchivo, put } from "./client";
import {
  BASE_CONCILIACIONES as BASE,
  consulta,
  type ParametrosRecuento,
  rutaAplicar,
  rutaVistaPrevia,
} from "./rutasConciliacion";

export type { ParametrosRecuento };

export type EstadoLinea =
  | "SIN_DIFERENCIA"
  | "AJUSTE_POSITIVO"
  | "AJUSTE_NEGATIVO"
  | "EXCLUIDA"
  /** Sin ajuste: se resuelve después (DEC-AJ-74). */
  | "EXCEPCION";

/** Una línea del plan (vista previa) o del snapshot (historial). */
export interface LineaConciliacion {
  numero: number;
  estado: EstadoLinea;
  presente_en_archivo: boolean;
  fila_archivo: number | null;
  sku_archivo: string | null;
  nombre_archivo: string | null;
  categoria_archivo: string | null;
  producto_id: string | null;
  producto_codigo: string | null;
  producto_nombre: string | null;
  clase: string | null;
  categoria: string | null;
  subcategoria: string | null;
  marca_fabricante: string | null;
  activo: boolean | null;
  control: string | null;
  creado_despues_del_corte: boolean | null;
  contada: string | null;
  teorico_al_corte: string | null;
  diferencia: string | null;
  diferencia_porcentual: string | null;
  movimientos_posteriores: string | null;
  fisico_antes: string | null;
  reservado: string | null;
  disponible_antes: string | null;
  fisico_despues: string | null;
  cero_por_ausencia: boolean;
  cero_explicito: boolean;
  exclusion_sku: string | null;
  exclusion_motivo: string | null;
  /** Códigos y, en el mismo orden, sus motivos (líneas EXCEPCION). */
  excepciones?: string[];
  motivos?: string[];
  /** Movimientos de la línea: en el historial. */
  movimientos?: string[];
  movimientos_vinculados?: string[];
}

export interface ExcepcionPlan {
  codigo: string;
  mensaje: string;
  sugerencia: string;
  fila: number | null;
  sku: string | null;
  producto: string | null;
  /** Impide aplicar; si no, solo deja sin ajustar lo que nombra. */
  bloqueante: boolean;
}

/** Los indicadores tal como los calcula el backend (§9 del diseño). */
export interface Indicadores {
  version_formulas: number;
  /** DEC-AJ-74: qué parte se concilió; la exactitud es solo de esa parte. */
  productos_del_inventario: number;
  productos_en_excepcion: number;
  filas_pendientes: number;
  unidades_pendientes: string;
  unidades_en_excepcion: string;
  cobertura_por_producto: string | null;
  cobertura_en_unidades: string | null;
  /** Si todo lo que quedó en excepción estuviera mal. */
  exactitud_minima: string | null;
  productos_conciliados: number;
  productos_sin_existencias: number;
  productos_relevantes: number;
  productos_sin_diferencias: number;
  exactitud_por_producto: string | null;
  exactitud_incluyendo_sin_existencias: string | null;
  productos_con_diferencias: number;
  porcentaje_con_diferencias: string | null;
  productos_con_ajuste_positivo: number;
  productos_con_ajuste_negativo: number;
  unidades_ajuste_positivo: string;
  unidades_ajuste_negativo: string;
  diferencia_neta: string;
  diferencia_absoluta: string;
  unidades_teoricas: string;
  exactitud_en_unidades: string | null;
  excepciones: Record<string, number>;
  filas_excluidas: number;
  unidades_excluidas: string;
  valorizacion: unknown;
  /** En el historial, guardadas con los indicadores. */
  ausencias?: Ausencias;
}

export interface Ausencias {
  productos_ausentes: number;
  /** No figuran en el PDF y no se llevan a cero (DEC-AJ-74). */
  ausentes_en_excepcion?: number;
  ausentes_con_ajuste_negativo: number;
  unidades_por_ausencia: string;
  ausentes_que_quedan_en_cero: number;
  productos_que_quedan_en_cero: number;
  ceros_explicitos: number;
  ceros_por_ausencia: number;
}

export interface ArchivoLeido {
  nombre: string | null;
  huella: string;
  bytes: number;
  paginas: number;
  formato: string;
  fuente: string;
  /** Hora del negocio, sin zona (como dice el PDF). */
  generado_en: string | null;
  filas: number;
  unidades: number;
  sku_distintos: number;
}

export interface VistaPrevia {
  archivo: ArchivoLeido;
  requiere_confirmar_recuento_completo: boolean;
  huella_archivo: string;
  corte: string;
  generado_en: string | null;
  corte_motivo: string | null;
  aplicable: boolean;
  lineas: LineaConciliacion[];
  excepciones: ExcepcionPlan[];
  indicadores: Indicadores | Record<string, never>;
  ausencias: Ausencias | Record<string, never>;
  conciliacion_aplicada: string | null;
  huella: string;
}

export interface ConciliacionAplicada {
  codigo: string;
  fuente: string;
  ya_registrada: boolean;
  movimientos: number;
  huella: string;
  corte: string;
  indicadores: Indicadores;
  ausencias: Ausencias;
}

export interface ResumenConciliacion {
  codigo: string;
  fuente: "PDF_RECUENTO" | "CARGA_INICIAL" | string;
  archivo_nombre: string;
  archivo_sha256: string;
  archivo_bytes: number;
  archivo_paginas: number;
  generado_en: string | null;
  corte: string;
  corte_motivo: string | null;
  filas_archivo: number;
  unidades_archivo: string;
  indicadores: Indicadores;
  huella_plan: string;
  usuario_id: string;
  usuario_nombre: string;
  aplicada_en: string;
  lineas: number;
  movimientos: number;
}

export interface DetalleConciliacion extends ResumenConciliacion {
  detalle: LineaConciliacion[];
}

export interface MovimientoConciliacion {
  linea: number;
  codigo: string;
  tipo: string;
  producto_id: string;
  cantidad: string;
  fisico_anterior: string;
  fisico_resultante: string;
  reservado: string;
  referencia: string | null;
  motivo: string | null;
  registrado_en: string;
}

export interface ExclusionInventario {
  id: string;
  sku: string;
  tipo: string;
  motivo: string;
  activo: boolean;
  creado_por: string;
  creado_en: string;
  modificado_en: string;
}

export function previsualizar(
  archivo: File,
  parametros: ParametrosRecuento,
): Promise<VistaPrevia> {
  return postArchivo<VistaPrevia>(rutaVistaPrevia(parametros), archivo);
}

export function aplicar(
  archivo: File,
  parametros: ParametrosRecuento,
  huella: string,
  recuentoCompleto: boolean,
): Promise<ConciliacionAplicada> {
  return postArchivo<ConciliacionAplicada>(
    rutaAplicar(parametros, huella, recuentoCompleto),
    archivo,
  );
}

export function listarConciliaciones(
  usuarioId: string,
): Promise<ResumenConciliacion[]> {
  return get(`${BASE}${consulta({ usuario_id: usuarioId })}`);
}

export function obtenerConciliacion(
  codigo: string,
  usuarioId: string,
): Promise<DetalleConciliacion> {
  return get(
    `${BASE}/${encodeURIComponent(codigo)}${consulta({ usuario_id: usuarioId })}`,
  );
}

export function movimientosDeConciliacion(
  codigo: string,
  usuarioId: string,
): Promise<MovimientoConciliacion[]> {
  return get(
    `${BASE}/${encodeURIComponent(codigo)}/movements${consulta({
      usuario_id: usuarioId,
    })}`,
  );
}

export function documentoDeConciliacion(
  codigo: string,
  usuarioId: string,
): Promise<Blob> {
  return getArchivo(
    `${BASE}/${encodeURIComponent(codigo)}/document${consulta({
      usuario_id: usuarioId,
    })}`,
  );
}

export function listarExclusiones(
  usuarioId: string,
): Promise<ExclusionInventario[]> {
  return get(`/api/inventory/exclusions${consulta({ usuario_id: usuarioId })}`);
}

export function crearExclusion(
  usuarioId: string,
  sku: string,
  motivo: string,
): Promise<ExclusionInventario> {
  return post("/api/inventory/exclusions", {
    usuario_id: usuarioId,
    sku,
    motivo,
  });
}

export function modificarExclusion(
  usuarioId: string,
  id: string,
  cambios: { motivo?: string; activo?: boolean },
): Promise<ExclusionInventario> {
  return put(`/api/inventory/exclusions/${encodeURIComponent(id)}`, {
    usuario_id: usuarioId,
    ...cambios,
  });
}
