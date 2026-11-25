/**
 * VAL-07 (DEC-AJ-19): Recepción agrega un trabajo a una Orden ya creada.
 *
 * Cuándo se puede lo decide el backend (la acción AGREGAR_TRABAJO_RECEPCION
 * llega en `acciones_complementarias`); acá solo se explica qué pasa con el
 * trabajo después de agregarlo. Agregar no es autorizar ni ejecutar.
 *
 * Sin React ni DOM: se prueba con node --test.
 */

import type { Orden } from "../../types/api";

/** La carga de trabajos ya se cerró (factibilidad o espera del cliente). */
export function definicionCerrada(orden: Orden): boolean {
  return orden.historial.some(
    (paso) =>
      paso.referencia_id === "PROC-REP-080" ||
      paso.referencia_id === "PROC-REP-129",
  );
}

export function explicacionTrabajoRecepcion(orden: Orden): string {
  const evaluacion =
    "El técnico lo evalúa antes de iniciarlo; no se reserva nada hasta entonces.";
  if (orden.estado_workflow === "EN_REVISION" && !definicionCerrada(orden)) {
    return (
      "El trabajo se suma a la revisión técnica: el técnico revisa el " +
      "equipo, puede agregar otros y cierra la carga; después el cliente " +
      `decide. ${evaluacion}`
    );
  }
  return (
    "El trabajo queda pendiente de la decisión del cliente; los trabajos " +
    `ya autorizados o en curso no cambian. ${evaluacion}`
  );
}
