/**
 * VAL-37 (DEC-AJ-48): reglas de la pantalla Configuración → Usuarios.
 *
 * Solo para ofrecer o explicar: la API vuelve a validar todo (permiso,
 * último Administrador, usuario de acceso, contraseñas).
 */

import { normalizarUsuario } from "../../auth/usuario.ts";
import type { ContrasenaTemporal, RolUsuario, Usuario } from "../../types/api.ts";
import { administradoresActivos } from "./roles.ts";

export interface EstadoAcceso {
  texto: string;
  tono: "ok" | "aviso" | "suave";
}

/** Las etiquetas de estado de un usuario en el listado. */
export function estadoAcceso(usuario: Usuario, accesoReal: boolean): EstadoAcceso[] {
  const estados: EstadoAcceso[] = [
    usuario.activo ? { texto: "Activo", tono: "ok" } : { texto: "Inactivo", tono: "suave" },
  ];
  if (!accesoReal) return estados;
  if (!usuario.con_acceso) {
    estados.push({ texto: "Sin acceso", tono: "suave" });
  } else if (usuario.debe_cambiar_contrasena) {
    estados.push({ texto: "Debe cambiar contraseña", tono: "aviso" });
  }
  return estados;
}

/** Lo que Administración tiene que saber de la temporal recién emitida. */
export function textoTemporal(
  temporal: ContrasenaTemporal | null,
  usuarioAcceso: string | null | undefined,
): string | null {
  if (!temporal) return null;
  const quien = usuarioAcceso ? `«${usuarioAcceso}»` : "la persona";
  if (temporal.tipo === "FIJA_UAT") {
    return (
      `Contraseña temporal de UAT: 123456. Al ingresar, ${quien} tiene que ` +
      "cambiarla por una personal antes de usar el sistema."
    );
  }
  return (
    `Contraseña temporal: ${temporal.valor}. Se muestra una sola vez: ` +
    `entregala en persona. Al ingresar, ${quien} tiene que cambiarla.`
  );
}

/** Por qué no se puede confirmar el alta (o `null` si está lista). */
export function problemaDelAlta(
  nombre: string,
  usuarioAcceso: string,
  rol: RolUsuario | "",
  accesoReal: boolean,
): string | null {
  if (!nombre.trim()) return "Completá el nombre.";
  if (!rol) return "Elegí el rol.";
  if (accesoReal || usuarioAcceso.trim()) {
    if (normalizarUsuario(usuarioAcceso) === null) {
      return (
        "Usuario de acceso: 3 a 32 caracteres, minúsculas, dígitos, punto, " +
        "guion o guion bajo, empezando con letra o dígito."
      );
    }
  }
  return null;
}

/**
 * Por qué no se puede desactivar (o `null`). La API lo vuelve a validar,
 * con las filas bloqueadas.
 */
export function motivoParaNoDesactivar(
  usuarios: Usuario[],
  actorId: string,
  destino: Usuario,
): string | null {
  if (!destino.activo) return null;
  if (destino.id === actorId) return "No podés desactivar tu propio usuario.";
  if (administradoresActivos(usuarios, destino.id).length === 0) {
    return "Es el último Administrador activo.";
  }
  return null;
}

/** Con sesión real: si la persona tiene que cambiar la contraseña antes de seguir. */
export function debeCambiarContrasena(usuario: Usuario): boolean {
  return usuario.debe_cambiar_contrasena === true;
}
