/**
 * REQ004 (DEC-AJ-84): la Orden de Recepción, sin React.
 *
 * Los comprobantes de recepción y de ingreso emitidos desde la Entrega 2
 * llevan `formato` y se presentan como «Orden de Recepción» (check-in,
 * garantía de cada trabajo, seña, saldo y firmas). Los emitidos antes se
 * siguen viendo como siempre. El comprobante de autorización ya no se
 * emite y no figura en la sección operativa de Documentos (los emitidos se
 * conservan).
 */

export const FORMATO_ORDEN_RECEPCION = "orden-recepcion-1";
export const TITULO_ORDEN_RECEPCION = "Orden de Recepción";

interface ConTipo {
  tipo: string;
}

export function esOrdenDeRecepcion(contenido: { formato?: string | null }): boolean {
  return contenido.formato === FORMATO_ORDEN_RECEPCION;
}

/** Los documentos de la sección: todos menos el comprobante de autorización. */
export function documentosOperativos<T extends ConTipo>(emitidos: readonly T[]): T[] {
  return emitidos.filter((documento) => documento.tipo !== "COMPROBANTE_AUTORIZACION");
}

/** Se descarga como PDF y se comparte: el ingreso y la Orden de Recepción
 * (también sin reparaciones). */
export function tienePdf(documento: {
  tipo: string;
  contenido: { formato?: string | null };
}): boolean {
  if (documento.tipo === "COMPROBANTE_INGRESO") return true;
  if (documento.tipo === "COMPROBANTE_AUTORIZACION") return true;
  return documento.tipo === "COMPROBANTE_RECEPCION" && esOrdenDeRecepcion(documento.contenido);
}

/** «90 días», «1 día», «Sin garantía» o «—» (documento anterior). */
export function textoDiasGarantia(dias: number | null | undefined): string {
  if (dias === null || dias === undefined) return "—";
  if (dias === 0) return "Sin garantía";
  return `${dias} día${dias === 1 ? "" : "s"}`;
}
