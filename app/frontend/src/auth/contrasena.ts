/**
 * VAL-37 (DEC-AJ-48): política de la contraseña personal.
 *
 * Es la misma regla que aplica el backend (`app/services/contrasenas.py`),
 * probada con la misma tabla de casos
 * (`app/backend/tests/fixtures/contrasenas_casos.json`). Acá solo sirve
 * para avisar antes de enviar: quien decide es la API.
 */

export const LARGO_MINIMO = 10;
const LARGO_MAXIMO_BYTES = 72;
/** La temporal de UAT: nunca sirve como contraseña personal. */
export const CONTRASENA_TEMPORAL_UAT = "123456";

const COMUNES = new Set([
  "1234567890",
  "0123456789",
  "12345678910",
  "123456789a",
  "a123456789",
  "1q2w3e4r5t",
  "qwertyuiop",
  "qwerty1234",
  "qwerty12345",
  "asdfghjkl1",
  "password1",
  "password12",
  "password123",
  "contrasena",
  "contrasena1",
  "contrasena12",
  "contrasena123",
  "rosariotecno",
  "rosariotecno1",
  "rosariotecno123",
  "administrador",
  "administrador1",
  "bienvenido1",
  "bienvenido123",
  "iloveyou12",
  "abc1234567",
  "abcd123456",
  "abcdef1234",
]);

const SECUENCIAS = [
  "0123456789",
  "abcdefghijklmnopqrstuvwxyz",
  "qwertyuiopasdfghjklzxcvbnm",
];

export type MotivoContrasena =
  | "CORTA"
  | "LARGA"
  | "SIN_COMBINACION"
  | "COMUN"
  | "CONTIENE_USUARIO";

export const MENSAJES: Record<MotivoContrasena, string> = {
  CORTA: `Tiene que tener al menos ${LARGO_MINIMO} caracteres.`,
  LARGA: "Es demasiado larga (hasta 72 caracteres).",
  SIN_COMBINACION: "Tiene que combinar letras con números o símbolos.",
  COMUN: "Es demasiado común o fácil de adivinar.",
  CONTIENE_USUARIO: "No puede contener tu usuario.",
};

const LETRA = /\p{L}/u;

/** Minúsculas y sin acentos, para comparar. */
function simple(texto: string): string {
  return texto.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
}

function esSecuencia(texto: string): boolean {
  if (new Set(texto).size <= 1) return true;
  return SECUENCIAS.some((serie) => {
    const inversa = [...serie].reverse().join("");
    return serie.includes(texto) || inversa.includes(texto);
  });
}

/** Los motivos por los que no sirve como personal (vacío: sirve). */
export function motivosContrasenaDebil(
  contrasena: string,
  usuarioAcceso?: string | null,
): MotivoContrasena[] {
  const motivos: MotivoContrasena[] = [];
  const caracteres = [...contrasena];
  if (caracteres.length < LARGO_MINIMO) motivos.push("CORTA");
  if (new TextEncoder().encode(contrasena).length > LARGO_MAXIMO_BYTES) {
    motivos.push("LARGA");
  }
  const letras = caracteres.some((c) => LETRA.test(c));
  const otros = caracteres.some((c) => !LETRA.test(c));
  if (!(letras && otros)) motivos.push("SIN_COMBINACION");
  const normal = simple(contrasena);
  if (COMUNES.has(normal) || normal === CONTRASENA_TEMPORAL_UAT || esSecuencia(normal)) {
    motivos.push("COMUN");
  }
  const usuario = simple(usuarioAcceso ?? "");
  if (usuario.length >= 3 && normal.includes(usuario)) motivos.push("CONTIENE_USUARIO");
  return motivos;
}

/** Lo que falta para poder enviar el formulario, o `null` si está listo. */
export function problemaDelCambio(
  actual: string,
  nueva: string,
  confirmacion: string,
  usuarioAcceso?: string | null,
): string | null {
  if (!actual || !nueva || !confirmacion) return "Completá los tres campos.";
  const motivos = motivosContrasenaDebil(nueva, usuarioAcceso);
  if (motivos.length) return motivos.map((m) => MENSAJES[m]).join(" ");
  if (nueva !== confirmacion) return "La contraseña nueva y su confirmación no coinciden.";
  if (nueva === actual) return "La contraseña nueva tiene que ser distinta de la actual.";
  return null;
}
