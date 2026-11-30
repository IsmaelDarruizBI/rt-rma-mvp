/**
 * VAL-40 (DEC-AJ-50): identidad visual de Rosario Tecno en los documentos.
 *
 * Los mismos valores que el PDF del servidor (`app/backend/app/core/marca.py`):
 *
 * - **Logo:** el oficial todavía no está. Cuando llegue, se deja el archivo
 *   en `public/marca/` y se completa `LOGO_URL`; mientras tanto la cabecera
 *   muestra el nombre de la empresa como logotipo tipográfico (provisional,
 *   sin inventar un isotipo).
 * - **Colores:** negro y blanco con un solo acento, el violeta
 *   institucional; mientras no haya un valor oficial confirmado es
 *   PROVISIONAL (`#6D28D9`), el mismo que `ACENTO_HEX` del backend.
 */

import type { ContenidoDocumento } from "../../types/api.ts";

/** La plantilla de los documentos emitidos desde VAL-40. */
export const PLANTILLA_INSTITUCIONAL = "institucional-1";

export const NEGRO = "#121212";
/** El acento (franja, borde y rótulos): violeta institucional, PROVISIONAL hasta el valor oficial. */
export const ACENTO = "#6D28D9";
export const GRIS_SUAVE = "#575757";
export const FONDO_SUAVE = "#F6F6F6";

/** El logo oficial (por ejemplo `/marca/logo.png`); `null`: todavía no está. */
export const LOGO_URL: string | null = null;

type Empresa = ContenidoDocumento["empresa"];

/**
 * Con la cabecera institucional: lo emitido con esa plantilla y las vistas
 * previas (se dibujan como se emitirían hoy). Lo emitido antes conserva su
 * cabecera.
 */
export function usaPlantillaInstitucional(
  documento: { contenido: { plantilla?: string | null } } | null,
): boolean {
  if (documento === null) return true;
  return documento.contenido.plantilla === PLANTILLA_INSTITUCIONAL;
}

/** Domicilio, teléfono y email, y horario: lo que va bajo el logo. */
export function contactoDeEmpresa(empresa: Empresa): string[] {
  const telefonoEmail = [
    empresa.telefono ? `Tel. ${empresa.telefono}` : null,
    empresa.email ?? null,
  ]
    .filter(Boolean)
    .join(" · ");
  return [
    empresa.direccion ?? null,
    telefonoEmail || null,
    empresa.horario ? `Horario: ${empresa.horario}` : null,
  ].filter((dato): dato is string => Boolean(dato));
}

/** Razón social y CUIT: la identificación fiscal, junto al comprobante. */
export function fiscalesDeEmpresa(empresa: Empresa): string[] {
  return [
    empresa.razon_social ?? null,
    empresa.cuit ? `CUIT ${empresa.cuit}` : null,
  ].filter((dato): dato is string => Boolean(dato));
}
