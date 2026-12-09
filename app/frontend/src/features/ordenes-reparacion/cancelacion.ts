/**
 * Cancelación de la Orden (DC31): qué se muestra antes de confirmarla.
 *
 * Cancelar un trabajo nunca cancela la Orden. Anular la Orden (REQ001) es
 * una sola acción definitiva: cancela los trabajos pendientes y la saca del
 * taller; se cierra en el acto o al devolver el equipo y el dinero. Con
 * trabajo en ejecución o terminado, el backend publica la acción con
 * `bloqueo` y el motivo. Acá solo se arma el texto: la regla es del backend.
 */

import type { Accion, Orden } from "../../types/api";

/** Los trabajos pendientes que la cancelación de la Orden va a cancelar. */
export function trabajosACancelar(
  orden: Pick<Orden, "reparaciones_detail">,
): string[] {
  return orden.reparaciones_detail
    .filter((detalle) => detalle.estado === "DEFINIDO")
    .map((detalle) => detalle.tipo_reparacion_nombre ?? detalle.id);
}

/** Quién pidió anular la Orden (REQ001). */
export type SolicitanteAnulacion = "CLIENTE" | "INTERNA";

export const SOLICITANTE: Record<SolicitanteAnulacion, string> = {
  CLIENTE: "El cliente",
  INTERNA: "Rosario Tecno (decisión interna)",
};

/** Lo que pasa al confirmar (REQ001): siempre definitivo. */
export function avisoCancelacionOrden(
  orden: Pick<Orden, "reparaciones_detail"> & {
    custodia?: { estado: string };
    resumen?: { pagado: string; devuelto?: string };
  },
): string {
  const cantidad = trabajosACancelar(orden).length;
  const pendientes: string[] = [];
  const custodia = orden.custodia?.estado;
  if (custodia === "EN_CUSTODIA") pendientes.push("devolver el equipo");
  if (custodia === "PENDIENTE_CONFIRMACION" || custodia === "SIN_REGISTRO") {
    pendientes.push("definir si el equipo está en el local");
  }
  if (Number(orden.resumen?.pagado ?? 0) - Number(orden.resumen?.devuelto ?? 0) > 0) {
    pendientes.push("devolver el dinero pagado");
  }
  const definitiva =
    pendientes.length > 0
      ? "La Orden queda CANCELADA y sale del taller. Se cierra sola al " +
        `${pendientes.join(" y ")}.`
      : "La Orden queda CANCELADA y cerrada: después no admite ninguna acción, " +
        "solo consultar su información, documentos e historial.";
  if (cantidad === 0) return definitiva;
  return (
    `Se cancela${cantidad === 1 ? "" : "n"} ${cantidad} trabajo` +
    `${cantidad === 1 ? "" : "s"} pendiente${cantidad === 1 ? "" : "s"}. ` +
    definitiva
  );
}

/**
 * Los motivos del bloqueo, uno por línea. El backend los manda juntos:
 * «No se puede cancelar todavia: motivo; motivo.»
 */
export function motivosDeBloqueo(bloqueo: Accion["bloqueo"]): string[] {
  if (!bloqueo) return [];
  const sinPrefijo = bloqueo.replace(/^No se puede (?:cancelar|anular) todav[ií]a:\s*/i, "");
  return sinPrefijo
    .replace(/\.\s*$/, "")
    .split(";")
    .map((motivo) => motivo.trim())
    .filter((motivo) => motivo !== "")
    .map((motivo) => motivo.charAt(0).toUpperCase() + motivo.slice(1));
}
