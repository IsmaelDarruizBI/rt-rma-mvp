/**
 * Entrega 2 del UAT: PIN de desbloqueo (REQ002, DEC-AJ-85) y repuestos
 * fuera de la configuración del trabajo (REQ006, DEC-AJ-86).
 *
 * El PIN tiene rutas propias, fuera de la vista de la Orden: su valor solo
 * se pide al tocar «Ver» y nunca se guarda (ni en la URL ni en el
 * almacenamiento del navegador). Los repuestos agregados usan las mismas
 * claves de idempotencia que los demás comandos.
 */

import type { Orden } from "../types/api";
import { eliminar, get, post, put } from "./client";

// --- PIN de desbloqueo (REQ002) ----------------------------------------------

export interface EstadoPin {
  registrado: boolean;
  actualizado_por: string | null;
  actualizado_en: string | null;
  puede_ver: boolean;
  puede_gestionar: boolean;
  equipo_en_servicio: boolean;
}

function rutaPin(ordenId: string): string {
  return `/api/orders/${encodeURIComponent(ordenId)}/unlock-pin`;
}

function conUsuario(ruta: string, usuarioId: string): string {
  return `${ruta}?usuario_id=${encodeURIComponent(usuarioId)}`;
}

/** Si hay PIN, quién y cuándo lo cambió, y qué puede hacer el usuario. */
export function estadoPin(ordenId: string, usuarioId: string): Promise<EstadoPin> {
  return get<EstadoPin>(conUsuario(rutaPin(ordenId), usuarioId));
}

/** «Ver»: el valor del PIN (la API responde sin caché). */
export async function valorPin(ordenId: string, usuarioId: string): Promise<string | null> {
  const respuesta = await get<{ pin: string | null }>(
    conUsuario(`${rutaPin(ordenId)}/value`, usuarioId),
  );
  return respuesta.pin;
}

/** Cargar o modificar el PIN (sin motivo). */
export function guardarPin(
  ordenId: string,
  usuarioId: string,
  pin: string,
): Promise<EstadoPin> {
  return put<EstadoPin>(rutaPin(ordenId), { usuario_id: usuarioId, pin });
}

/** Eliminar el PIN. */
export function eliminarPin(ordenId: string, usuarioId: string): Promise<EstadoPin> {
  return eliminar<EstadoPin>(conUsuario(rutaPin(ordenId), usuarioId));
}

/**
 * La «Nueva Orden» lo llama después de crear la Orden: el PIN nunca viaja
 * en el alta (un comando idempotente guarda la huella de sus datos).
 */
export function guardarPinDeLaOrden(
  ordenId: string,
  usuarioId: string,
  pin: string,
): Promise<EstadoPin> {
  return guardarPin(ordenId, usuarioId, pin);
}

// --- Repuestos fuera de la configuración (REQ006) ----------------------------

export interface RepuestoCatalogo {
  id: string;
  codigo: string;
  nombre: string;
  disponible: string;
  categoria_id: string | null;
  /** Es uno de los configurados para el Tipo del trabajo. */
  parametrizado: boolean;
  compatible_con_modelo: boolean;
}

function rutaPiezas(ordenId: string, detalleId: string): string {
  return `/api/orders/${encodeURIComponent(ordenId)}/details/${encodeURIComponent(detalleId)}/pieces`;
}

/** Repuestos del catálogo: primero los configurados, después los compatibles. */
export function buscarRepuestos(
  ordenId: string,
  detalleId: string,
  texto: string,
): Promise<RepuestoCatalogo[]> {
  return get<RepuestoCatalogo[]>(
    `${rutaPiezas(ordenId, detalleId)}/catalog?texto=${encodeURIComponent(texto)}`,
  );
}

export interface PedidoRepuestoAdicional {
  insumo_id: string;
  cantidad: string;
  motivo: string | null;
}

/** Agrega un repuesto al trabajo (con el trabajo en curso, lo reserva). */
export function agregarRepuesto(
  ordenId: string,
  detalleId: string,
  usuarioId: string,
  pedido: PedidoRepuestoAdicional,
): Promise<Orden> {
  return post<Orden>(`${rutaPiezas(ordenId, detalleId)}/additional`, {
    usuario_id: usuarioId,
    ...pedido,
  });
}

/** Quita un repuesto agregado (libera su reserva; uno consumido no). */
export function quitarRepuesto(
  ordenId: string,
  detalleId: string,
  usuarioId: string,
  adicional: string,
): Promise<Orden> {
  return post<Orden>(
    `${rutaPiezas(ordenId, detalleId)}/additional/${encodeURIComponent(adicional)}/remove`,
    { usuario_id: usuarioId },
  );
}
