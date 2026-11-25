/**
 * VAL-10: las pestañas de Compras y su orden. Se entra por «Órdenes de
 * compra»; cambia solo el orden, no lo que hace cada pestaña ni sus permisos.
 *
 * Sin React ni DOM: se prueba con node --test.
 */

export type PestanaCompras = "ordenes" | "costos" | "solicitudes";

export const PESTANAS_COMPRAS: readonly (readonly [PestanaCompras, string])[] = [
  ["ordenes", "Órdenes de compra"],
  ["costos", "Costos"],
  ["solicitudes", "Solicitudes"],
];

/** La pestaña con la que abre Compras. */
export const PESTANA_INICIAL_COMPRAS: PestanaCompras = PESTANAS_COMPRAS[0][0];
