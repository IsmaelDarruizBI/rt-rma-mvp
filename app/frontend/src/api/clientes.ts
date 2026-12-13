/**
 * Búsqueda de clientes por DNI (UAT-010). Solo lee: primero nuestras
 * Órdenes y, si hay una fuente externa autorizada configurada, esa fuente.
 * El resultado se revisa antes de usarlo; nunca se guarda solo.
 */

import type { BusquedaCliente, BusquedaClientes } from "../types/api";
import { get } from "./client";

/**
 * REQ013: clientes y sus Equipos por DNI, IMEI o nombre (Recepción, permiso
 * `CLIENTE_BUSCAR`). Solo nuestra base; una consulta corta responde con
 * criterio `INSUFICIENTE` y sin resultados.
 */
export function buscarClientes(q: string, usuarioId: string): Promise<BusquedaClientes> {
  const consulta = new URLSearchParams({ q, usuario_id: usuarioId });
  return get<BusquedaClientes>(`/api/clients/search?${consulta}`);
}

export function buscarClientePorDni(
  dni: string,
  usuarioId: string,
  /** `false`: solo nuestra base (la comprobación previa al alta). */
  externa = true,
): Promise<BusquedaCliente> {
  const consulta = new URLSearchParams({
    dni,
    usuario_id: usuarioId,
    externa: String(externa),
  });
  return get<BusquedaCliente>(`/api/clients/lookup?${consulta}`);
}
