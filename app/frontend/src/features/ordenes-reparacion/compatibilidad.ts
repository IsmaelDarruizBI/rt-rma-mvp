/**
 * Qué trabajos se ofrecen para el equipo de la Orden (DEC-AJ-32, DEC-AJ-34).
 *
 * La misma regla que el backend (que igual la valida al agregar):
 * - un tipo sin clasificar (sin Tipo de nivel 1) se ofrece para cualquier
 *   equipo, como antes;
 * - un Tipo + Variante, solo para sus modelos compatibles vigentes;
 * - sin modelo técnico identificado no hay compatibilidad que verificar:
 *   se ofrece según la marca de la Variante (Apple y Apple-express, solo
 *   Apple; Multimarca, el resto) y el precio queda manual o pendiente;
 * - DEC-AJ-47 (ABI-55): con compatibilidad general `MARCAS_NO_APPLE` (hoy
 *   Diagnóstico y Limpieza y mantenimiento · Multimarca), para cualquier
 *   equipo de marca conocida que no sea Apple, con modelo técnico o sin él;
 *   nunca para Apple ni para un equipo sin marca.
 *
 * Módulo puro (sin React): se prueba con `node --test`.
 */

import type { TipoReparacion } from "../../types/api";

export interface EquipoDeLaOrden {
  marca: string;
  modelo_tecnico_id?: string | null;
}

function esApple(marca: string): boolean {
  return marca.trim().toLocaleLowerCase("es") === "apple";
}

export function clasificado(tipo: TipoReparacion): boolean {
  return Boolean(tipo.clase_id) && Array.isArray(tipo.modelos_compatibles);
}

/** DEC-AJ-47: una marca informada que no es Apple. */
export function marcaNoAppleConocida(marca: string): boolean {
  const limpia = marca.trim();
  return limpia !== "" && !esApple(limpia);
}

export function esCompatible(tipo: TipoReparacion, equipo: EquipoDeLaOrden): boolean {
  if (tipo.compatibilidad_general === "MARCAS_NO_APPLE") return marcaNoAppleConocida(equipo.marca);
  if (!clasificado(tipo)) return true;
  const modelo = equipo.modelo_tecnico_id ?? null;
  if (modelo === null) {
    if (!tipo.alcance_marca || equipo.marca.trim() === "") return true;
    return esApple(equipo.marca) === (tipo.alcance_marca === "APPLE");
  }
  return (tipo.modelos_compatibles ?? []).includes(modelo);
}

/** Los tipos vigentes que se ofrecen para el equipo, en el orden recibido. */
export function tiposParaElEquipo(
  tipos: readonly TipoReparacion[],
  equipo: EquipoDeLaOrden,
): TipoReparacion[] {
  return tipos.filter(
    (tipo) => tipo.activo !== false && tipo.clase_activa !== false && esCompatible(tipo, equipo),
  );
}

export interface GrupoDeTipos {
  /** «Cambio de batería» o «Otros tipos» (sin clasificar). */
  etiqueta: string;
  tipos: TipoReparacion[];
}

export const SIN_CLASIFICAR = "Otros tipos";

/**
 * Agrupa por Tipo de nivel 1 (sus variantes juntas), en el orden del
 * código; los tipos sin clasificar van al final, como estaban.
 */
export function gruposDeTipos(tipos: readonly TipoReparacion[]): GrupoDeTipos[] {
  const grupos = new Map<string, GrupoDeTipos>();
  const sueltos: TipoReparacion[] = [];
  for (const tipo of tipos) {
    if (!tipo.clase_id) {
      sueltos.push(tipo);
      continue;
    }
    const grupo = grupos.get(tipo.clase_id) ?? {
      etiqueta: tipo.clase_nombre ?? tipo.clase_id,
      tipos: [],
    };
    grupo.tipos.push(tipo);
    grupos.set(tipo.clase_id, grupo);
  }
  const ordenados = [...grupos.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([, grupo]) => grupo);
  return sueltos.length > 0 ? [...ordenados, { etiqueta: SIN_CLASIFICAR, tipos: sueltos }] : ordenados;
}

/** En un grupo, la opción dice solo la variante («Apple-express»). */
export function nombreEnGrupo(tipo: TipoReparacion): string {
  return tipo.clase_id && tipo.variante_nombre ? tipo.variante_nombre : tipo.nombre;
}

/** Aviso del selector, o `null` si no hace falta. */
export function avisoDeCompatibilidad(
  equipo: EquipoDeLaOrden,
  todos: readonly TipoReparacion[],
  ofrecidos: readonly TipoReparacion[],
): string | null {
  const hayClasificados = todos.some(clasificado);
  if (!hayClasificados) return null;
  if (!equipo.modelo_tecnico_id) {
    return (
      "El equipo no tiene un modelo identificado: se muestran los trabajos de su marca sin " +
      "verificar la compatibilidad, y el precio queda manual o pendiente."
    );
  }
  if (!ofrecidos.some(clasificado)) {
    return (
      "No hay trabajos del catálogo compatibles con este modelo. Usá «Otros» o pedí a " +
      "Administración que agregue el modelo a las compatibilidades."
    );
  }
  return null;
}
