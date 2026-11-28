/**
 * VAL-32: la combinación Tipo + Variante + Modelo que fija el precio de un
 * trabajo, sin React.
 *
 * - En «+ Trabajo», para la opción elegida: Tipo, Variante, Modelo técnico
 *   del equipo y el precio de esa combinación o «Pendiente de definición».
 * - En el trabajo ya creado: la misma combinación, la que efectivamente se
 *   usó (el modelo de la copia del precio del trabajo); el precio ya se
 *   muestra aparte, así que no se repite.
 *
 * El modelo es el técnico (catálogo de RMA), nunca el nombre comercial de
 * un Equipo RT. Sin modelo identificado se dice expresamente. No se
 * inventa ningún precio: lo que no tiene precio queda pendiente.
 */

import { precioDelTipo, type TipoConPrecio } from "./precioModelo.ts";

export const MODELO_SIN_IDENTIFICAR = "Sin identificar";
export const PRECIO_PENDIENTE_DE_DEFINICION = "Pendiente de definición";

export interface FilaCombinacion {
  etiqueta: "Tipo" | "Variante" | "Modelo" | "Precio";
  valor: string;
}

export interface TipoDeLaCombinacion extends TipoConPrecio {
  nombre: string;
  clase_nombre?: string | null;
  variante_nombre?: string | null;
}

export interface ModeloDelEquipo {
  /** `modelo_tecnico_id` de la Orden; `null` sin identificar. */
  id: string | null | undefined;
  /** El nombre del modelo técnico que resuelve la API. */
  nombre?: string | null;
}

/** «Apple iPhone 15», el código si la API no lo resolvió, o «Sin identificar». */
export function textoModelo(id: string | null | undefined, nombre?: string | null): string {
  if (!id) return MODELO_SIN_IDENTIFICAR;
  return nombre || id;
}

/** La combinación de la opción elegida en «+ Trabajo», con su precio. */
export function combinacionDeLaOpcion(
  tipo: TipoDeLaCombinacion,
  modelo: ModeloDelEquipo,
  formato: (importe: string) => string = (x) => x,
): FilaCombinacion[] {
  const filas: FilaCombinacion[] = [{ etiqueta: "Tipo", valor: tipo.clase_nombre || tipo.nombre }];
  if (tipo.variante_nombre) filas.push({ etiqueta: "Variante", valor: tipo.variante_nombre });
  filas.push({ etiqueta: "Modelo", valor: textoModelo(modelo.id, modelo.nombre) });
  const precio = precioDelTipo(tipo, modelo.id);
  filas.push({
    etiqueta: "Precio",
    valor: precio.precio === null ? PRECIO_PENDIENTE_DE_DEFINICION : formato(precio.precio),
  });
  return filas;
}

export interface DetalleDeLaCombinacion {
  tipo_reparacion_nombre: string;
  tipo_nombre?: string | null;
  variante_nombre?: string | null;
  modelo_equipo_id?: string | null;
  modelo_equipo_nombre?: string | null;
  origen_precio?: string | null;
}

/** El nombre del trabajo: el Tipo, sin la variante (que va en su línea). */
export function tipoDelTrabajo(detalle: DetalleDeLaCombinacion): string {
  return detalle.tipo_nombre || detalle.tipo_reparacion_nombre;
}

/**
 * Variante y Modelo del trabajo ya creado (el precio se muestra aparte).
 * «Otros» no tiene combinación. Un trabajo anterior a la copia del modelo
 * no la inventa: si no guardó modelo y no tiene variante, no hay filas.
 */
export function combinacionDelTrabajo(detalle: DetalleDeLaCombinacion): FilaCombinacion[] {
  if (detalle.origen_precio === "OTROS") return [];
  const filas: FilaCombinacion[] = [];
  if (detalle.variante_nombre) filas.push({ etiqueta: "Variante", valor: detalle.variante_nombre });
  if (detalle.variante_nombre || detalle.modelo_equipo_id || detalle.origen_precio) {
    filas.push({
      etiqueta: "Modelo",
      valor: textoModelo(detalle.modelo_equipo_id, detalle.modelo_equipo_nombre),
    });
  }
  return filas;
}

/** «Variante: Apple · Modelo: Apple iPhone 15». */
export function textoCombinacion(filas: readonly FilaCombinacion[]): string {
  return filas.map((fila) => `${fila.etiqueta}: ${fila.valor}`).join(" · ");
}
