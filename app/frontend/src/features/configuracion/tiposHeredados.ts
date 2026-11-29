/**
 * VAL-35 (DEC-AJ-42 y 43): los Tipos de Reparación heredados (anteriores al
 * catálogo Tipo general → Variante → Modelo) en Configuración.
 *
 * Lógica sin dependencias del DOM (se prueba con `npm test`):
 *
 * - Ya no hay una sección «Tipos sin clasificar» ni alta de tipos sueltos:
 *   todo se administra por Tipo general y Variante.
 * - Un heredado ACTIVO no se oculta: queda en «Pendientes de migrar», con
 *   sus acciones, hasta que se migre, se desactive o se depure.
 * - Los inactivos y «Otros» (TR-OTROS, reservado) quedan en una consulta
 *   administrativa: lo histórico se puede ver, no se ofrece.
 * - Eliminar un Tipo también lo quita de los Tipos habilitados de cada
 *   Mesa. Antes quedaba en la lista guardada en pantalla y el siguiente
 *   guardado de la Mesa enviaba un código que ya no existía (el error de
 *   TR-002).
 */

import type { TipoReparacion } from "../../types/api";

/** «Otros», reservado (el mismo de `api/ordenes`, que no se importa aquí: depende de `fetch`). */
export const TIPO_REPARACION_OTROS = "TR-OTROS";

export type HeredadosEnConfiguracion = {
  /** Activos sin Tipo general ni Variante (no TR-OTROS): se siguen ofreciendo. */
  pendientes: TipoReparacion[];
  /** Inactivos sin clasificar y TR-OTROS: solo consulta. */
  consulta: TipoReparacion[];
};

/** Un heredado: sin Tipo general ni Variante. */
export function esHeredado(tipo: Pick<TipoReparacion, "clase_id" | "variante_id">): boolean {
  return !tipo.clase_id && !tipo.variante_id;
}

export function heredadosEnConfiguracion(tipos: readonly TipoReparacion[]): HeredadosEnConfiguracion {
  const heredados = tipos.filter(esHeredado);
  const porCodigo = (a: TipoReparacion, b: TipoReparacion) => a.id.localeCompare(b.id);
  return {
    pendientes: heredados
      .filter((t) => t.id !== TIPO_REPARACION_OTROS && t.activo !== false)
      .sort(porCodigo),
    consulta: heredados
      .filter((t) => t.id === TIPO_REPARACION_OTROS || t.activo === false)
      .sort(porCodigo),
  };
}

/** Las Mesas sin el Tipo eliminado (solo cambia la que lo tenía). */
export function mesasSinTipo<M extends { tipos: string[] }>(mesas: readonly M[], codigo: string): M[] {
  return mesas.map((mesa) =>
    mesa.tipos.includes(codigo) ? { ...mesa, tipos: mesa.tipos.filter((t) => t !== codigo) } : mesa,
  );
}

/**
 * Los Tipos de una Mesa que se envían al guardar: solo los que existen en el
 * catálogo cargado. Un código que ya no existe no se envía (la API lo
 * rechazaría con «No existen los Tipos de Reparación …»).
 */
export function tiposExistentes(
  tiposDeLaMesa: readonly string[],
  catalogo: readonly Pick<TipoReparacion, "id">[],
): string[] {
  const existentes = new Set(catalogo.map((t) => t.id));
  return tiposDeLaMesa.filter((t) => existentes.has(t));
}

/** Por qué un Tipo está en la consulta (no se ofrece o es reservado). */
export function motivoDeConsulta(tipo: Pick<TipoReparacion, "id" | "activo">): string {
  if (tipo.id === TIPO_REPARACION_OTROS) return "Reservado: «Otros», para trabajos no tipificados.";
  return "No vigente: no se ofrece; se conserva por los trabajos ya registrados.";
}
