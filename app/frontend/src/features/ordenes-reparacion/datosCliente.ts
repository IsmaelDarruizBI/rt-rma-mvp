/**
 * REQ005: editar nombre, teléfono y email del cliente desde una Orden en
 * cualquier estado (no el DNI). Sin React: se prueba con node --test.
 */

import { puede, type ConRoles } from "../../lib/roles.ts";
import type { Cliente } from "../../types/api";

export type DatosCliente = Pick<Cliente, "nombre_apellido" | "telefono" | "email">;

export const EDITAN_CLIENTE: readonly string[] = [
  "RECEPCION",
  "COORDINADOR_RMA",
  "ADMINISTRADOR",
];

export function puedeEditarCliente(actor: ConRoles | null): boolean {
  return puede(actor, "INGRESO_CORREGIR", EDITAN_CLIENTE);
}

/** Qué impide guardar (`null`: se puede). */
export function errorDeCliente(datos: DatosCliente): string | null {
  if (!datos.nombre_apellido.trim()) return "Falta el nombre y apellido.";
  if (!datos.telefono.trim()) return "Falta el teléfono.";
  const email = (datos.email ?? "").trim();
  if (email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
    return "El email no es válido.";
  }
  return null;
}

/** Si los datos de hoy difieren de la copia de la Orden. */
export function difiereDeLaOrden(vigente: DatosCliente, copia: DatosCliente): boolean {
  return (
    vigente.nombre_apellido !== copia.nombre_apellido ||
    vigente.telefono !== copia.telefono ||
    (vigente.email ?? null) !== (copia.email ?? null)
  );
}
