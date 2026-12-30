/**
 * Cliente HTTP minimo contra la API del MVP.
 *
 * Su unica responsabilidad es hablar HTTP y traducir los errores de la
 * API a algo que la UI pueda mostrar. No decide nada de negocio: que
 * acciones son posibles lo dice el backend en cada respuesta.
 */

import { EVENTO_CAMBIO_REQUERIDO, EVENTO_SESION_VENCIDA } from "../auth/sesion";
import { ActividadDeRed, LecturasEnCurso } from "./actividad";
import { ClavesDeEnvio, conClave } from "./idempotencia";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

/** Error funcional devuelto por la API, con su mensaje legible. */
export class ApiError extends Error {
  readonly status: number;
  readonly codigo: string;
  /** Datos adicionales del error (por ejemplo `reclamo_id`, DEC-MI-02). */
  readonly datos: Record<string, unknown>;

  constructor(
    status: number,
    codigo: string,
    mensaje: string,
    datos: Record<string, unknown> = {},
  ) {
    super(mensaje);
    this.name = "ApiError";
    this.status = status;
    this.codigo = codigo;
    this.datos = datos;
  }
}

interface CuerpoError {
  error?: { codigo?: string; mensaje?: string; [clave: string]: unknown };
}

/** Lo que la barra de actividad del layout observa. */
export const actividad = new ActividadDeRed();
const lecturas = new LecturasEnCurso();

/**
 * Con Supabase Auth, el token de la sesión para cada pedido. Sin él (modo
 * demo) los pedidos van como siempre.
 */
let obtenerToken: (() => Promise<string | null>) | null = null;

export function usarToken(
  proveedor: (() => Promise<string | null>) | null,
): void {
  obtenerToken = proveedor;
}

async function encabezados(
  propios?: HeadersInit,
): Promise<Record<string, string>> {
  const resultado: Record<string, string> = {};
  new Headers(propios).forEach((valor, nombre) => {
    resultado[nombre] = valor;
  });
  const token = obtenerToken ? await obtenerToken() : null;
  if (token) resultado["Authorization"] = `Bearer ${token}`;
  return resultado;
}

/** 401: la sesión venció o no es válida; la app vuelve al acceso. */
function avisarSiVencio(respuesta: Response): void {
  if (respuesta.status === 401 && obtenerToken) {
    window.dispatchEvent(new Event(EVENTO_SESION_VENCIDA));
  }
}

/** VAL-37: con sesión real (Supabase Auth) hay contraseñas que administrar. */
export function hayAccesoReal(): boolean {
  return obtenerToken !== null;
}

function pedir<T>(ruta: string, init?: RequestInit): Promise<T> {
  return actividad.seguir(() => enviar<T>(ruta, init));
}

async function enviar<T>(ruta: string, init?: RequestInit): Promise<T> {
  let respuesta: Response;

  try {
    respuesta = await fetch(`${API_BASE_URL}${ruta}`, {
      ...init,
      headers: await encabezados(
        init?.headers ?? { "Content-Type": "application/json" },
      ),
    });
  } catch {
    throw new ApiError(
      0,
      "SIN_CONEXION",
      "No se pudo contactar al backend. Verificá que esté levantado.",
    );
  }

  if (!respuesta.ok) {
    avisarSiVencio(respuesta);
    let codigo = "ERROR";
    let mensaje = `La operación falló (HTTP ${respuesta.status}).`;
    let datos: Record<string, unknown> = {};
    try {
      const cuerpo: CuerpoError = await respuesta.json();
      codigo = cuerpo.error?.codigo ?? codigo;
      mensaje = cuerpo.error?.mensaje ?? mensaje;
      datos = { ...(cuerpo.error ?? {}) };
    } catch {
      // La respuesta no traía el cuerpo de error esperado.
    }
    // VAL-37: la contraseña es temporal; la app vuelve a la pantalla de
    // cambio obligatorio (la API ya cortó el pedido).
    if (respuesta.status === 403 && codigo === "CAMBIO_CONTRASENA_REQUERIDO") {
      window.dispatchEvent(new Event(EVENTO_CAMBIO_REQUERIDO));
    }
    throw new ApiError(respuesta.status, codigo, mensaje, datos);
  }

  return (await respuesta.json()) as T;
}

export function get<T>(ruta: string): Promise<T> {
  return lecturas.compartir(ruta, () => pedir<T>(ruta));
}

/** Un archivo (por ejemplo, un PDF) en vez de JSON. */
export async function getArchivo(ruta: string): Promise<Blob> {
  return (await getArchivoConEncabezados(ruta)).archivo;
}

/** Un archivo y los encabezados de la respuesta (los que CORS expone). */
export async function getArchivoConEncabezados(
  ruta: string,
): Promise<{ archivo: Blob; encabezados: Headers }> {
  let respuesta: Response;
  try {
    respuesta = await fetch(`${API_BASE_URL}${ruta}`, {
      headers: await encabezados(),
    });
  } catch {
    throw new ApiError(
      0,
      "SIN_CONEXION",
      "No se pudo contactar al backend. Verificá que esté levantado.",
    );
  }
  if (!respuesta.ok) {
    avisarSiVencio(respuesta);
    let codigo = "ERROR";
    let mensaje = `No se pudo obtener el archivo (HTTP ${respuesta.status}).`;
    try {
      const cuerpo: CuerpoError = await respuesta.json();
      codigo = cuerpo.error?.codigo ?? codigo;
      mensaje = cuerpo.error?.mensaje ?? mensaje;
    } catch {
      // La respuesta no traía el cuerpo de error esperado.
    }
    throw new ApiError(respuesta.status, codigo, mensaje);
  }
  return { archivo: await respuesta.blob(), encabezados: respuesta.headers };
}

/** E6 (B3): las claves de las operaciones que crean registros. */
const claves = new ClavesDeEnvio();
const ENCABEZADO_CLAVE = "Idempotency-Key";

export function post<T>(ruta: string, cuerpo: unknown): Promise<T> {
  const texto = JSON.stringify(cuerpo);
  return conClave(claves, ruta, texto, (clave) =>
    pedir<T>(ruta, {
      method: "POST",
      body: texto,
      headers: {
        "Content-Type": "application/json",
        ...(clave ? { [ENCABEZADO_CLAVE]: clave } : {}),
      },
    }),
  );
}

/** Un archivo como cuerpo (por ejemplo, una foto), con respuesta JSON. */
export function postArchivo<T>(ruta: string, archivo: Blob): Promise<T> {
  return conClave(claves, ruta, archivo, (clave) =>
    pedir<T>(ruta, {
      method: "POST",
      body: archivo,
      headers: {
        "Content-Type": archivo.type || "application/octet-stream",
        ...(clave ? { [ENCABEZADO_CLAVE]: clave } : {}),
      },
    }),
  );
}

export function put<T>(ruta: string, cuerpo: unknown): Promise<T> {
  return pedir<T>(ruta, {
    method: "PUT",
    body: JSON.stringify(cuerpo),
    headers: { "Content-Type": "application/json" },
  });
}

/**
 * VAL-11: DELETE (eliminar una fila de un catálogo). Los errores llegan
 * como `ApiError` con su `codigo`, igual que en los demás pedidos.
 */
export function eliminar<T>(ruta: string): Promise<T> {
  return pedir<T>(ruta, { method: "DELETE" });
}
