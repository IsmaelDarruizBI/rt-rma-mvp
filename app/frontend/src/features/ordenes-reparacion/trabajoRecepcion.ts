/**
 * VAL-07 (DEC-AJ-19): Recepción agrega un trabajo a una Orden ya creada.
 * VAL-15 (DEC-AJ-23): el trabajo que agrega Recepción queda autorizado al
 * agregarlo; el que agrega el Taller espera la autorización de Recepción.
 * P-19 (DEC-AJ-97): el que se agrega sin precio lo autoriza el cliente
 * cuando se define el precio.
 * VAL-16 (DEC-AJ-24): Recepción también cierra la carga de trabajos.
 *
 * Cuándo se puede lo decide el backend (la acción AGREGAR_TRABAJO_RECEPCION
 * llega en `acciones_complementarias`); acá solo se explica qué pasa con el
 * trabajo después de agregarlo y cómo quedó autorizado.
 *
 * Sin React ni DOM: se prueba con node --test.
 */

import type { AutorizacionCliente, Orden } from "../../types/api";

/** Texto de la autorización en un comprobante: el canal o, VAL-15, que lo
 * agregó Recepción. */
export function autorizacionEnComprobante(
  canal: string | null,
  nombreCanal: (valor: string) => string,
): string {
  return canal ? nombreCanal(canal) : "Agregado por Recepción";
}

/** La carga de trabajos ya se cerró (factibilidad o espera de Recepción). */
export function definicionCerrada(orden: Orden): boolean {
  return orden.historial.some(
    (paso) =>
      paso.referencia_id === "PROC-REP-080" ||
      paso.referencia_id === "PROC-REP-129",
  );
}

export function explicacionTrabajoRecepcion(orden: Orden): string {
  const autorizado =
    orden.origen === "CLIENTE_EXTERNO"
      ? "Queda autorizado al agregarlo (lo agrega Recepción) si tiene precio; sin precio, queda pendiente de definición y, cuando se define, lo autoriza el cliente. "
      : "";
  const evaluacion =
    "El técnico lo evalúa antes de iniciarlo; no se reserva nada hasta entonces.";
  if (orden.estado_workflow === "EN_REVISION" && !definicionCerrada(orden)) {
    return (
      `${autorizado}El trabajo se suma a la revisión técnica; la carga la ` +
      `cierra Recepción o el técnico con «Finalizar la definición». ${evaluacion}`
    );
  }
  return (
    `${autorizado}Los trabajos ya autorizados o en curso no cambian. ` +
    evaluacion
  );
}

/**
 * Cómo quedó autorizado (o rechazado) un trabajo, para mostrarlo:
 * agregado por Recepción (sin canal), autorizado o rechazado por Recepción
 * con el canal, o la autorización inicial del comprobante de ingreso.
 */
export function textoDeLaDecision(
  decision: AutorizacionCliente,
  canal: (valor: string) => string,
  enIngreso = false,
): string {
  if (decision.origen === "TRABAJO_DE_RECEPCION") {
    return "Autorizado: lo agregó Recepción";
  }
  const medio = decision.canal ? ` (${canal(decision.canal)})` : "";
  if (enIngreso) {
    return `Autorizado con el comprobante de ingreso${medio}`;
  }
  return `${decision.resultado === "AUTORIZADO" ? "Autorizado" : "Rechazado"} por Recepción${medio}`;
}
