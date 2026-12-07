/**
 * El flujo de una conciliación en la pantalla: vista previa, invalidación,
 * errores y reintentos (QA etapa 4, F1; DEC-AJ-70). Sin React: se prueba con
 * `node --test` (`tests/flujo-conciliacion.test.ts`).
 *
 * Reglas que protege:
 *
 * - los errores de la VISTA PREVIA y los de APLICAR van por separado: un
 *   fallo de la vista previa solo ofrece reintentar la vista previa, que no
 *   aplica nada;
 * - reintentar una APLICACIÓN reenvía exactamente lo que se envió (misma
 *   ruta y archivo: la misma clave de idempotencia), y solo después de un
 *   resultado incierto (sin respuesta o 5xx);
 * - una vista previa nueva, o cualquier cambio de fecha, motivo o
 *   exclusiones, invalida la anterior y lo pendiente de aplicar;
 * - aplicar (o reintentar) exige las dos confirmaciones, ninguna excepción
 *   bloqueante y la vista previa al día.
 */

import type { ParametrosRecuento } from "../../api/rutasConciliacion.ts";
import type { ErrorInterpretado } from "./conciliacion.ts";

/** Lo que se envió al aplicar: un reintento reenvía exactamente esto. */
export interface EnvioAplicar {
  parametros: ParametrosRecuento;
  huella: string;
}

export interface EstadoFlujo {
  /** La vista previa vigente (sus parámetros y su huella). */
  vista: EnvioAplicar | null;
  aplicable: boolean;
  desactualizada: boolean;
  calculando: boolean;
  aplicando: boolean;
  errorVista: ErrorInterpretado | null;
  errorAplicar: ErrorInterpretado | null;
  /** La aplicación enviada con resultado incierto, para reenviarla igual. */
  pendiente: EnvioAplicar | null;
}

export const FLUJO_INICIAL: EstadoFlujo = {
  vista: null,
  aplicable: false,
  desactualizada: false,
  calculando: false,
  aplicando: false,
  errorVista: null,
  errorAplicar: null,
  pendiente: null,
};

export type EventoFlujo =
  | { tipo: "VISTA_INICIADA" }
  | { tipo: "VISTA_LISTA"; vista: EnvioAplicar; aplicable: boolean }
  | { tipo: "VISTA_FALLIDA"; error: ErrorInterpretado }
  /** Cambió la fecha, el motivo o una exclusión: la vista ya no vale. */
  | { tipo: "DATOS_CAMBIADOS" }
  | { tipo: "APLICACION_INICIADA"; envio: EnvioAplicar }
  | { tipo: "APLICACION_LISTA" }
  | { tipo: "APLICACION_FALLIDA"; error: ErrorInterpretado }
  | { tipo: "REINICIADO" };

export function transicion(estado: EstadoFlujo, evento: EventoFlujo): EstadoFlujo {
  switch (evento.tipo) {
    case "VISTA_INICIADA":
      // Una vista previa nueva: lo pendiente de aplicar ya no vale.
      return { ...estado, calculando: true, errorVista: null, errorAplicar: null, pendiente: null };
    case "VISTA_LISTA":
      return {
        ...estado,
        vista: evento.vista,
        aplicable: evento.aplicable,
        desactualizada: false,
        calculando: false,
      };
    case "VISTA_FALLIDA":
      return {
        ...estado,
        calculando: false,
        errorVista: evento.error,
        // Si había una vista previa, ya no refleja lo que se quiso calcular.
        desactualizada: estado.vista !== null || estado.desactualizada,
      };
    case "DATOS_CAMBIADOS":
      return estado.vista ? { ...estado, desactualizada: true, errorAplicar: null, pendiente: null } : estado;
    case "APLICACION_INICIADA":
      return { ...estado, aplicando: true, errorAplicar: null, pendiente: evento.envio };
    case "APLICACION_LISTA":
      return { ...FLUJO_INICIAL };
    case "APLICACION_FALLIDA":
      return {
        ...estado,
        aplicando: false,
        errorAplicar: evento.error,
        // Solo un resultado incierto conserva el envío para reenviarlo igual.
        pendiente: evento.error.accion === "reintentar_mismo_envio" ? estado.pendiente : null,
        desactualizada: evento.error.accion === "recalcular" || estado.desactualizada,
      };
    case "REINICIADO":
      return { ...FLUJO_INICIAL };
  }
}

export interface Confirmaciones {
  recuentoCompleto: boolean;
  operacion: boolean;
}

/** Aplicar (o reintentar) solo así. */
export function puedeAplicar(estado: EstadoFlujo, confirmaciones: Confirmaciones): boolean {
  return (
    estado.vista !== null &&
    estado.aplicable &&
    !estado.desactualizada &&
    !estado.calculando &&
    !estado.aplicando &&
    confirmaciones.recuentoCompleto &&
    confirmaciones.operacion
  );
}

/**
 * Qué se envía al aplicar: un reintento reenvía lo pendiente (la misma
 * clave); un envío nuevo, la vista previa vigente. `null`: no se envía.
 */
export function envioParaAplicar(
  estado: EstadoFlujo,
  confirmaciones: Confirmaciones,
  reintento: boolean,
): EnvioAplicar | null {
  if (!puedeAplicar(estado, confirmaciones)) return null;
  if (reintento) {
    return estado.errorAplicar?.accion === "reintentar_mismo_envio" ? estado.pendiente : null;
  }
  return estado.vista;
}

export type Reintento = "vista" | "aplicacion" | null;

/** Qué reintento ofrece la pantalla, según de dónde vino el error. */
export function reintentoOfrecido(
  estado: EstadoFlujo,
  confirmaciones: Confirmaciones,
): Reintento {
  if (estado.errorVista) {
    const accion = estado.errorVista.accion;
    return accion === "reintentar_vista" || accion === "reintentar_luego" ? "vista" : null;
  }
  if (
    estado.errorAplicar?.accion === "reintentar_mismo_envio" &&
    envioParaAplicar(estado, confirmaciones, true) !== null
  ) {
    return "aplicacion";
  }
  return null;
}
