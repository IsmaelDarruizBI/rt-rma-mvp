/**
 * REQ007.5 (DEC-AJ-91): origen con que abre el formulario general de Nueva
 * Orden. Sin dependencias del DOM: se prueba con `npm test`.
 *
 * El alta manual solo ofrece Cliente externo (los Equipos RT se crean desde
 * Equipos RT y la Garantía RMA nace de una Orden entregada). Abre con ese
 * origen elegido si el usuario puede crear Órdenes de clientes externos
 * (`ORDEN_CREAR`); si no, sin origen, como antes. Se puede cambiar antes de
 * crear la Orden. No cambia permisos, validaciones ni Órdenes existentes.
 */

/** Orígenes del alta manual; "" es «Seleccioná un origen...». */
export type OrigenAlta = "" | "CLIENTE_EXTERNO";

export const ORIGEN_ALTA_PREDETERMINADO: OrigenAlta = "CLIENTE_EXTERNO";

export function origenInicialAlta(puedeCrearClienteExterno: boolean): OrigenAlta {
  return puedeCrearClienteExterno ? ORIGEN_ALTA_PREDETERMINADO : "";
}
