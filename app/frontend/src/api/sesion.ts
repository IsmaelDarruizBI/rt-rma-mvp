/** El usuario de RMA de la sesión actual (Supabase Auth). */

import type { Usuario } from "../types/api";
import { get, post } from "./client";

export function obtenerUsuarioActual(): Promise<Usuario> {
  return get<Usuario>("/api/me");
}

/**
 * VAL-37: la persona cambia su contraseña. La API cierra todas sus sesiones
 * (también esta): después hay que volver a iniciar sesión con la nueva.
 */
export function cambiarContrasena(
  actual: string,
  nueva: string,
  confirmacion: string,
): Promise<Usuario> {
  return post<Usuario>("/api/me/password", { actual, nueva, confirmacion });
}
