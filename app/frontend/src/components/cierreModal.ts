/**
 * VAL-12 (DEC-AJ-25): qué hace un modal ante un intento de cierre.
 *
 * - Un clic en el fondo no cierra un modal con `cerrarConFondo` en `false`
 *   (Nueva Orden): solo la cruz, Escape o una acción explícita.
 * - Con datos cargados sin guardar, cerrar pide confirmación antes de
 *   descartarlos. Mientras se pregunta, Escape vuelve al formulario.
 */

export type OrigenCierre = "fondo" | "cruz" | "escape" | "accion";

export type ResultadoCierre =
  /** No hace nada (clic en el fondo de un modal que no se cierra así). */
  | "ignorar"
  /** Pregunta si se descartan los datos cargados. */
  | "confirmar"
  /** Vuelve al formulario (Escape durante la confirmación). */
  | "seguir"
  /** Cierra el modal. */
  | "cerrar";

export function resolverCierre({
  origen,
  cerrarConFondo,
  cambiosSinGuardar,
  confirmando,
}: {
  origen: OrigenCierre;
  cerrarConFondo: boolean;
  cambiosSinGuardar: boolean;
  confirmando: boolean;
}): ResultadoCierre {
  if (origen === "fondo" && !cerrarConFondo) return "ignorar";
  if (confirmando) return origen === "escape" ? "seguir" : "ignorar";
  return cambiosSinGuardar ? "confirmar" : "cerrar";
}

export const TEXTO_DESCARTAR =
  "Hay datos cargados que todavía no se guardaron. ¿Descartarlos y cerrar?";
