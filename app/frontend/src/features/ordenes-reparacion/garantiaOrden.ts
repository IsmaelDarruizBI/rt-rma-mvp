/**
 * REQ015 y REQ007.3 (DEC-AJ-93 y 94): garantía única por Orden y check-in
 * OK / NO OK con su causa.
 *
 * - El check-in tiene dos opciones principales, «Check-in OK» y «Check-in
 *   NO OK»; con NO OK la causa es obligatoria (presenta fallas o no se pudo
 *   comprobar). Las dos causas comparten la garantía de NO OK (D-G2, D-G4).
 * - Los registros anteriores (sin resultado) conservan su significado: se
 *   muestran como «registro anterior» y nunca como «NO OK por falla» (D-G16).
 * - Sin check-in, la garantía de la Orden está «a definir según check-in»
 *   (D-G3, D-G18).
 */

import type {
  GarantiaOrden,
  GarantiaOrdenEnDocumento,
  Orden,
  RegistroCheckin,
  ResultadoCheckin,
} from "../../types/api";

/** D-G16: los textos del resultado del check-in. */
export const TEXTO_RESULTADO_CHECKIN: Record<ResultadoCheckin, string> = {
  OK: "Check-in OK",
  FALLA: "Check-in NO OK: presenta fallas",
  NO_COMPROBABLE: "Check-in NO OK: no se pudo comprobar",
};

/** Lo que se muestra en un documento sin plazo definido (D-G18). */
export const GARANTIA_A_DEFINIR = "Garantía a definir según check-in";
/** Una Garantía RMA sin vencimiento original de referencia (sin check-in). */
export const GARANTIA_RMA_SIN_REFERENCIA = "Sin garantía de referencia";

/** La elección del formulario: las dos opciones principales. */
export type EleccionCheckin = "" | "OK" | "NO_OK";
/** La causa obligatoria del NO OK. */
export type CausaNoOk = "" | "FALLA" | "NO_COMPROBABLE";

export const CAUSAS_NO_OK: { valor: Exclude<CausaNoOk, "">; texto: string }[] = [
  { valor: "FALLA", texto: "Presenta fallas" },
  { valor: "NO_COMPROBABLE", texto: "No se pudo comprobar el funcionamiento" },
];

/** El resultado a enviar, o `null` si falta elegir (o falta la causa). */
export function resultadoDeEleccion(
  eleccion: EleccionCheckin,
  causa: CausaNoOk,
): ResultadoCheckin | null {
  if (eleccion === "OK") return "OK";
  if (eleccion === "NO_OK" && causa !== "") return causa;
  return null;
}

/** La elección y la causa que corresponden a un resultado ya registrado. */
export function eleccionDeResultado(
  resultado: ResultadoCheckin | null | undefined,
): { eleccion: EleccionCheckin; causa: CausaNoOk } {
  if (resultado === "OK") return { eleccion: "OK", causa: "" };
  if (resultado === "FALLA" || resultado === "NO_COMPROBABLE") {
    return { eleccion: "NO_OK", causa: resultado };
  }
  return { eleccion: "", causa: "" };
}

/**
 * El texto de un registro del check-in: el resultado si lo tiene; uno
 * anterior, con su significado de siempre (D-G16).
 */
export function textoRegistroCheckin(
  registro: Pick<RegistroCheckin, "realizado" | "resultado">,
): string {
  if (registro.resultado) return TEXTO_RESULTADO_CHECKIN[registro.resultado];
  return registro.realizado
    ? "Realizado (registro anterior)"
    : "No realizado: no se pudo comprobar (registro anterior)";
}

/** El resultado vigente de la Orden (el del último registro), si lo hay. */
export function resultadoVigente(orden: Orden): ResultadoCheckin | null {
  const registros = orden.recepcion?.registros_checkin ?? [];
  return registros.length ? (registros[registros.length - 1].resultado ?? null) : null;
}

export function esPorOrden(orden: Pick<Orden, "modelo_garantia" | "garantia">): boolean {
  return orden.modelo_garantia === "POR_ORDEN" && !!orden.garantia;
}

function fecha(iso: string): string {
  const [anio, mes, dia] = iso.slice(0, 10).split("-");
  return `${dia}/${mes}/${anio}`;
}

/**
 * La garantía de la Orden en una línea: «Garantía a definir según check-in»,
 * «90 días desde la entrega» o, entregada, «90 días (vence 15/03/2027)».
 */
export function textoGarantia(
  garantia: Pick<GarantiaOrden | GarantiaOrdenEnDocumento, "pendiente" | "dias" | "vence"> & {
    vence_referencia?: string | null;
    rma?: boolean;
  },
): string {
  if (garantia.pendiente || garantia.dias === null || garantia.dias === undefined) {
    // D-G14: una Garantía RMA no tiene check-in; al entregarla quedan los
    // días hasta el vencimiento de la garantía original.
    if (garantia.vence_referencia) {
      return `Hasta el vencimiento de la garantía original (${fecha(garantia.vence_referencia)})`;
    }
    // Sin referencia, una Garantía RMA tampoco se define por check-in.
    if (garantia.rma) return GARANTIA_RMA_SIN_REFERENCIA;
    return GARANTIA_A_DEFINIR;
  }
  if (garantia.dias === 0) {
    // D-G14: Garantía RMA entregada el último día de la original.
    if (garantia.vence) return `Hasta el ${fecha(garantia.vence)} (vencimiento de la garantía original)`;
    return "Sin garantía";
  }
  const dias = `${garantia.dias} ${garantia.dias === 1 ? "día" : "días"}`;
  return garantia.vence ? `${dias} (vence ${fecha(garantia.vence)})` : `${dias} desde la entrega`;
}

/** D-G14: la referencia de una Garantía RMA. */
export function textoVencimientoOriginal(vence: string | null | undefined): string | null {
  return vence ? `Vencimiento de la garantía original: ${fecha(vence)}` : null;
}

/**
 * La garantía que sugiere el check-in con los parámetros vigentes (alta):
 * `null` sin check-in (a definir).
 */
export function garantiaSugerida(
  resultado: ResultadoCheckin | null,
  parametros: { dias_ok: number; dias_no_ok: number },
): number | null {
  if (resultado === null) return null;
  return resultado === "OK" ? parametros.dias_ok : parametros.dias_no_ok;
}
