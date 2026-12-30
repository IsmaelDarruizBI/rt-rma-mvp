/**
 * REQ024 (DEC-AJ-100) y REQ027 (DEC-AJ-103): reglas de presentación, sin
 * React, para probarlas con `node --test`.
 */

import type { DocumentoResumen, Orden } from "../../types/api";

/** Lo que se muestra en «Es una garantía». */
export function textoIndicadorGarantia(
  orden: Pick<Orden, "origen" | "es_garantia" | "indicador_garantia">,
): string {
  if (orden.origen === "RMA_GARANTIA_REPARACION") return "Sí (Garantía RMA, por su origen)";
  return orden.es_garantia || orden.indicador_garantia ? "Sí" : "No";
}

/** La versión vigente de la Orden de Recepción (DEC-AJ-84), como la elige
 * el backend: el último comprobante de ingreso; si no hay, el último de
 * recepción. */
export function ordenDeRecepcionVigente<D extends Pick<DocumentoResumen, "id" | "tipo">>(
  documentos: readonly D[],
): D | null {
  const ultimo = (tipo: DocumentoResumen["tipo"]) =>
    [...documentos].reverse().find((documento) => documento.tipo === tipo) ?? null;
  return ultimo("COMPROBANTE_INGRESO") ?? ultimo("COMPROBANTE_RECEPCION");
}

/** REQ027 (D2 y D5): solo la impresión de la VERSIÓN VIGENTE del
 * comprobante de ingreso (o de la Orden de Recepción que lo reemplaza,
 * DEC-AJ-84) lleva el PIN. Las versiones anteriores se reimprimen sin él. */
export function llevaPinAlImprimir(
  documento: Pick<DocumentoResumen, "id" | "tipo">,
  documentos: readonly Pick<DocumentoResumen, "id" | "tipo">[],
): boolean {
  return ordenDeRecepcionVigente(documentos)?.id === documento.id;
}

/** REQ027: la advertencia junto a «Imprimir», sin confirmación obligatoria. */
export const AVISO_PIN_EN_IMPRESION =
  "La copia impresa incluye el PIN de desbloqueo del equipo. Entregala solo al cliente. La descarga y el envío por WhatsApp no lo incluyen.";

/** REQ027 (D5): una versión anterior nunca lleva el PIN. */
export const AVISO_PIN_VERSION_ANTERIOR =
  "Versión anterior: se imprime sin el PIN de desbloqueo. Solo la versión vigente de la Orden de Recepción lo incluye.";

/** REQ027: la Orden de Recepción vigente sin PDF se imprime desde el
 * navegador, y el PIN solo lo agrega el backend al PDF. */
export const AVISO_PIN_SIN_PDF =
  "Este documento se imprime desde el navegador, sin el PIN de desbloqueo: solo la impresión del comprobante en PDF lo incluye.";

const TIPOS_CON_PIN: readonly DocumentoResumen["tipo"][] = [
  "COMPROBANTE_INGRESO",
  "COMPROBANTE_RECEPCION",
];

/** Lo que la pantalla sabe del PIN (solo si el usuario puede verlo). */
export interface EstadoPinParaAviso {
  registrado: boolean;
  puede_ver: boolean;
  equipo_en_servicio: boolean;
}

/** REQ027 (D2 y D5): qué se le dice a quien imprime sobre el PIN de esta
 * copia, o `null` si no corresponde decir nada. Sin estado (el usuario no
 * puede ver el PIN, o no se pudo consultar) no se dice nada: avisar
 * revelaría que el equipo tiene PIN. El PIN ilegible lo avisa la respuesta
 * de la impresión (`AVISO_PIN_ILEGIBLE`). */
export function avisoPinAlImprimir({
  documento,
  vigente,
  conPdf,
  estado,
}: {
  documento: Pick<DocumentoResumen, "tipo">;
  vigente: boolean;
  conPdf: boolean;
  estado: EstadoPinParaAviso | null;
}): string | null {
  if (!TIPOS_CON_PIN.includes(documento.tipo)) return null;
  if (!estado || !estado.puede_ver || !estado.registrado || !estado.equipo_en_servicio) {
    return null;
  }
  if (!vigente) return AVISO_PIN_VERSION_ANTERIOR;
  if (!conPdf) return AVISO_PIN_SIN_PDF;
  return AVISO_PIN_EN_IMPRESION;
}

/** Si conviene consultar el estado del PIN para esta copia. */
export function consultaPinParaImprimir(documento: Pick<DocumentoResumen, "tipo">): boolean {
  return TIPOS_CON_PIN.includes(documento.tipo);
}

/** REQ027: el equipo tiene PIN pero no se pudo leer (sin clave o con una
 * clave rotada): la impresión salió sin él. */
export const AVISO_PIN_ILEGIBLE =
  "El equipo tiene PIN, pero no se pudo recuperar para la impresión: la copia salió sin el PIN. Avisá a Administración.";
