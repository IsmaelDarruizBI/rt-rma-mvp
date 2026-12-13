/**
 * PIN de desbloqueo del equipo (REQ002, DEC-AJ-85), sin React.
 *
 * - Opcional; números y texto, hasta 64 caracteres, sin caracteres de
 *   control (las mismas reglas que la API, que valida de nuevo).
 * - REQ002.1 (D-9): quien puede verlo lo ve sin «Ver» (el valor se pide
 *   al mostrar «Cliente y equipo»); quien no, ve solo si hay PIN.
 * - Lo ven, cargan, modifican y eliminan Recepción, Técnico, Coordinación
 *   y Administración (con acceso a la Orden). La API decide con
 *   `puede_ver` y `puede_gestionar`.
 * - Se elimina al entregar o devolver el equipo, o si no se recibió.
 */

export const PIN_LARGO_MAXIMO = 64;

/** Código del 503 cuando la clave de cifrado no está configurada. */
export const CODIGO_PIN_NO_DISPONIBLE = "PIN_NO_DISPONIBLE";

export const MENSAJE_PIN_NO_DISPONIBLE =
  "El PIN no está disponible en este momento (falta configurar su cifrado en el servidor). " +
  "Avisá a Administración; el resto de la Orden funciona igual.";

/** El PIN listo para enviar, o por qué no se puede. */
export function validarPin(valor: string): { pin: string | null; error: string | null } {
  const pin = valor.trim();
  if (!pin) return { pin: null, error: "Ingresá el PIN." };
  if (pin.length > PIN_LARGO_MAXIMO) {
    return { pin: null, error: `El PIN admite hasta ${PIN_LARGO_MAXIMO} caracteres.` };
  }
  // eslint-disable-next-line no-control-regex
  if (/[\u0000-\u001f\u007f]/.test(pin)) {
    return { pin: null, error: "El PIN no admite saltos de línea ni caracteres de control." };
  }
  return { pin, error: null };
}

export interface EstadoPinVisible {
  registrado: boolean;
  puede_ver: boolean;
  puede_gestionar: boolean;
  equipo_en_servicio: boolean;
}

export interface AccionesPin {
  ver: boolean;
  cargar: boolean;
  modificar: boolean;
  eliminar: boolean;
}

/** Qué botones se ofrecen. Con el equipo ya entregado o devuelto, ninguno. */
export function accionesPin(estado: EstadoPinVisible): AccionesPin {
  const gestiona = estado.puede_gestionar && estado.equipo_en_servicio;
  return {
    ver: estado.registrado && estado.puede_ver,
    cargar: !estado.registrado && gestiona,
    modificar: estado.registrado && gestiona,
    eliminar: estado.registrado && gestiona,
  };
}

/** «Registrado», «Sin PIN» o el aviso de que el equipo ya salió. */
export function textoEstadoPin(estado: EstadoPinVisible): string {
  if (estado.registrado) return "Registrado (oculto)";
  if (!estado.equipo_en_servicio) {
    return "Sin PIN: el equipo ya no está en el servicio (se elimina al entregarlo o devolverlo).";
  }
  return "Sin PIN cargado.";
}

/** El mensaje de un error de la API del PIN. */
export function mensajeErrorPin(codigo: string | undefined, mensaje: string): string {
  return codigo === CODIGO_PIN_NO_DISPONIBLE ? MENSAJE_PIN_NO_DISPONIBLE : mensaje;
}

/**
 * REQ002.1 (D-9, confirmado el 13/12/2026): el PIN se escribe a la vista
 * (texto, no contraseña) y se pide al navegador y a los gestores de
 * contraseñas que no lo autocompleten ni lo guarden, en la medida en que
 * respetan estos atributos. Se usa en el alta y en «Modificar».
 */
export const ATRIBUTOS_CAMPO_PIN = {
  type: "text",
  name: "rt-dato-no-guardar",
  autoComplete: "off",
  autoCorrect: "off",
  autoCapitalize: "off",
  spellCheck: false,
  "data-lpignore": "true",
  "data-1p-ignore": "true",
  "data-bwignore": "true",
  "data-form-type": "other",
} as const;
