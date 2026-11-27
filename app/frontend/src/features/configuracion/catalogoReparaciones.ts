/**
 * Configuración › Tipos de reparación (DEC-AJ-34): la tabla por Tipo de
 * nivel 1, sus filtros y los cambios de compatibilidad, sin React.
 *
 * Un Tipo (`CR-…`) tiene sus variantes, cada una una fila Tipo + Variante
 * (`TR-…`) con su precio, puntaje, garantías, insumos, Mesas y modelos
 * compatibles. El precio «configurado» se mide sobre los modelos
 * compatibles: no se inventan precios.
 */

import type {
  AlcanceMarca,
  ClaseReparacion,
  CompatibilidadReparacion,
  TipoReparacion,
  VarianteReparacion,
} from "../../types/api";

export type EstadoPrecio = "SIN_VARIANTES" | "PENDIENTE" | "PARCIAL" | "CONFIGURADO";

export interface PrecioDeVariante {
  estado: EstadoPrecio;
  conPrecio: number;
  compatibles: number;
}

/** El precio de una fila Tipo + Variante, sobre sus modelos compatibles. */
export function precioDeVariante(tipo: TipoReparacion): PrecioDeVariante {
  const compatibles = tipo.modelos_compatibles ?? [];
  if (!tipo.precio_por_modelo) {
    return { estado: "CONFIGURADO", conPrecio: compatibles.length, compatibles: compatibles.length };
  }
  const precios = tipo.precios_modelo ?? {};
  const conPrecio = compatibles.filter((modelo) => precios[modelo] !== undefined).length;
  const estado: EstadoPrecio =
    conPrecio === 0 ? "PENDIENTE" : conPrecio < compatibles.length ? "PARCIAL" : "CONFIGURADO";
  return { estado, conPrecio, compatibles: compatibles.length };
}

export interface VarianteDeFila {
  varianteId: string;
  nombre: string;
  tipoId: string;
  activo: boolean;
  compatibles: number;
  precio: PrecioDeVariante;
}

export interface FilaTipo {
  clase: ClaseReparacion;
  variantes: VarianteDeFila[];
  /** Modelos distintos compatibles con alguna variante vigente. */
  modelosCompatibles: number;
  precio: EstadoPrecio;
}

function posicion(variantes: readonly VarianteReparacion[], id: string): number {
  return variantes.find((v) => v.id === id)?.posicion ?? 99;
}

function peor(estados: EstadoPrecio[]): EstadoPrecio {
  if (estados.length === 0) return "SIN_VARIANTES";
  if (estados.every((e) => e === "CONFIGURADO")) return "CONFIGURADO";
  if (estados.every((e) => e === "PENDIENTE")) return "PENDIENTE";
  return "PARCIAL";
}

export function filasDelCatalogo(
  clases: readonly ClaseReparacion[],
  tipos: readonly TipoReparacion[],
  variantes: readonly VarianteReparacion[],
): FilaTipo[] {
  return clases.map((clase) => {
    const propias = tipos
      .filter((tipo) => tipo.clase_id === clase.id && tipo.variante_id)
      .sort(
        (a, b) => posicion(variantes, a.variante_id ?? "") - posicion(variantes, b.variante_id ?? ""),
      )
      .map<VarianteDeFila>((tipo) => ({
        varianteId: tipo.variante_id ?? "",
        nombre:
          tipo.variante_nombre ??
          variantes.find((v) => v.id === tipo.variante_id)?.nombre ??
          tipo.variante_id ??
          "",
        tipoId: tipo.id,
        activo: tipo.activo !== false,
        compatibles: (tipo.modelos_compatibles ?? []).length,
        precio: precioDeVariante(tipo),
      }));
    const vigentes = propias.filter((v) => v.activo);
    const modelos = new Set(
      tipos
        .filter((tipo) => vigentes.some((v) => v.tipoId === tipo.id))
        .flatMap((tipo) => tipo.modelos_compatibles ?? []),
    );
    return {
      clase,
      variantes: propias,
      modelosCompatibles: modelos.size,
      precio: peor(vigentes.map((v) => v.precio.estado)),
    };
  });
}

export const TEXTO_PRECIO: Record<EstadoPrecio, string> = {
  SIN_VARIANTES: "Sin variantes",
  PENDIENTE: "Pendiente",
  PARCIAL: "Parcial",
  CONFIGURADO: "Configurado",
};

export interface FiltroTipos {
  texto: string;
  variante: string;
  estado: "TODOS" | "VIGENTES" | "NO_VIGENTES";
  precio: "TODOS" | EstadoPrecio;
}

export const SIN_FILTRO: FiltroTipos = { texto: "", variante: "", estado: "TODOS", precio: "TODOS" };

function normal(texto: string): string {
  return texto
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLocaleLowerCase("es")
    .trim();
}

export function filtrarFilas(filas: readonly FilaTipo[], filtro: FiltroTipos): FilaTipo[] {
  const buscado = normal(filtro.texto);
  return filas.filter((fila) => {
    if (
      buscado &&
      !normal(fila.clase.id).includes(buscado) &&
      !normal(fila.clase.nombre).includes(buscado)
    ) {
      return false;
    }
    if (filtro.variante && !fila.variantes.some((v) => v.varianteId === filtro.variante)) {
      return false;
    }
    if (filtro.estado === "VIGENTES" && !fila.clase.activo) return false;
    if (filtro.estado === "NO_VIGENTES" && fila.clase.activo) return false;
    if (filtro.precio !== "TODOS" && fila.precio !== filtro.precio) return false;
    return true;
  });
}

/** Las variantes que el Tipo todavía no ofrece (vigentes). */
export function variantesParaAgregar(
  fila: FilaTipo,
  variantes: readonly VarianteReparacion[],
): VarianteReparacion[] {
  return variantes.filter(
    (v) => v.activo && !fila.variantes.some((propia) => propia.varianteId === v.id),
  );
}

/** Los modelos que admite una Variante por su marca. */
export function modelosDeLaVariante<M extends { marca: string }>(
  modelos: readonly M[],
  alcance: AlcanceMarca | null | undefined,
): M[] {
  if (!alcance) return [...modelos];
  return modelos.filter(
    (m) => (m.marca.trim().toLocaleLowerCase("es") === "apple") === (alcance === "APPLE"),
  );
}

/** Estado actual de cada modelo para un Tipo + Variante (activas o no). */
export function compatibilidadesDe(
  tipoId: string,
  compatibilidades: readonly CompatibilidadReparacion[],
): Record<string, CompatibilidadReparacion> {
  return Object.fromEntries(
    compatibilidades
      .filter((c) => c.tipo_reparacion_id === tipoId)
      .map((c) => [c.modelo_equipo_id, c]),
  );
}

/** Solo lo que cambia: incluir un modelo nuevo o cambiar su vigencia. */
export function cambiosDeCompatibilidad(
  actuales: Record<string, CompatibilidadReparacion>,
  marcados: Record<string, boolean>,
): { modelo_equipo_id: string; activo: boolean }[] {
  return Object.entries(marcados)
    .filter(([modelo, activo]) => {
      const actual = actuales[modelo];
      return actual ? actual.activo !== activo : activo;
    })
    .map(([modelo, activo]) => ({ modelo_equipo_id: modelo, activo }))
    .sort((a, b) => a.modelo_equipo_id.localeCompare(b.modelo_equipo_id));
}

/** Los Tipos de una Mesa con `tipoId` habilitado o no. */
export function tiposDeMesaCon(
  tiposDeLaMesa: readonly string[],
  tipoId: string,
  habilitado: boolean,
): string[] {
  const sin = tiposDeLaMesa.filter((t) => t !== tipoId);
  return habilitado ? [...sin, tipoId].sort() : sin;
}

export const TEXTO_ORIGEN: Record<CompatibilidadReparacion["origen"], string> = {
  GENERADA_APPLE: "Catálogo Apple",
  LISTADO_ORIGEN: "Listado de origen",
  MANUAL: "Configuración",
};
