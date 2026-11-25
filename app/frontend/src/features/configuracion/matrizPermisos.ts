/**
 * Matriz de permisos por catálogo (VAL-11, DEC-AJ-22), sin React.
 *
 * En «Usuarios y roles», los permisos de cada catálogo administrable se ven
 * como una grilla compacta: filas = los cuatro roles, columnas = Consultar,
 * Crear, Editar, Desactivar y Eliminar. Los demás permisos siguen en la
 * lista agrupada de siempre.
 *
 * Marcar una celda habilita la acción para ese rol y, antes, lo que la
 * acción requiere (su Consultar y, en cadena, lo que requiera el
 * Consultar: ver el inventario para los insumos, ver Compras para los
 * proveedores). Desmarcar se impide si otra acción del mismo rol lo
 * requiere o si el permiso quedaría sin roles. La API valida igual.
 */

import { ROL } from "../ordenes-reparacion/etiquetas.ts";
import {
  CATALOGOS_ADMINISTRABLES,
  type CatalogoAdministrable,
  OPERACIONES,
  type OperacionCatalogo,
  codigoPermiso,
  operacionDeCodigo,
} from "./catalogos.ts";
import { ROLES } from "./roles.ts";
import type { RolUsuario } from "../../types/api";

/** El orden de las filas de la matriz. */
export const ROLES_MATRIZ: readonly RolUsuario[] = [
  "RECEPCION",
  "TECNICO",
  "COORDINADOR_RMA",
  "ADMINISTRADOR",
];

/** Lo mínimo de un permiso para la matriz (como lo manda la API). */
export interface PermisoDeMatriz {
  codigo: string;
  descripcion: string;
  configurable: boolean;
  vigentes: RolUsuario[];
  predeterminados?: RolUsuario[];
  requiere?: string[];
}

export interface CatalogoEnMatriz<T extends PermisoDeMatriz> {
  catalogo: CatalogoAdministrable;
  /** Los permisos que la API mandó, por operación. */
  permisos: Partial<Record<OperacionCatalogo, T>>;
}

/**
 * Separa los permisos de los catálogos (para la matriz) de los demás (la
 * lista agrupada). Un catálogo sin ningún permiso en la lista no aparece.
 */
export function separarPermisos<T extends PermisoDeMatriz>(
  todos: readonly T[],
): { catalogos: CatalogoEnMatriz<T>[]; otros: T[] } {
  const catalogos = CATALOGOS_ADMINISTRABLES.map((catalogo) => {
    const permisos: Partial<Record<OperacionCatalogo, T>> = {};
    for (const operacion of OPERACIONES) {
      const permiso = todos.find((p) => p.codigo === codigoPermiso(catalogo.prefijo, operacion));
      if (permiso) permisos[operacion] = permiso;
    }
    return { catalogo, permisos };
  }).filter((c) => Object.keys(c.permisos).length > 0);
  const otros = todos.filter((p) => operacionDeCodigo(p.codigo) === null);
  return { catalogos, otros };
}

export interface CeldaMatriz {
  /** null: la API no manda ese permiso (no se ofrece). */
  codigo: string | null;
  marcada: boolean;
  /** Fijo: no se configura. */
  fija: boolean;
}

export function celdaDe(
  todos: readonly PermisoDeMatriz[],
  catalogo: CatalogoAdministrable,
  rol: RolUsuario,
  operacion: OperacionCatalogo,
): CeldaMatriz {
  const codigo = codigoPermiso(catalogo.prefijo, operacion);
  const permiso = todos.find((p) => p.codigo === codigo);
  if (!permiso) return { codigo: null, marcada: false, fija: true };
  return { codigo, marcada: permiso.vigentes.includes(rol), fija: !permiso.configurable };
}

/** ¿Algún permiso del catálogo difiere de lo que el sistema traía? */
export function catalogoCambiado(permisos: readonly PermisoDeMatriz[]): boolean {
  return permisos.some(
    (p) =>
      p.predeterminados !== undefined &&
      (p.predeterminados.length !== p.vigentes.length ||
        !p.predeterminados.every((r) => p.vigentes.includes(r))),
  );
}

export interface GuardadoPermiso {
  codigo: string;
  descripcion: string;
  roles: RolUsuario[];
}

export type PlanPermiso =
  | { guardar: GuardadoPermiso[] }
  | { impedido: string };

/** Los roles en el orden de siempre, sin repetir. */
function ordenados(roles: Iterable<RolUsuario>): RolUsuario[] {
  const conjunto = new Set(roles);
  return ROLES.filter((r) => conjunto.has(r));
}

/**
 * Los guardados para marcar (o desmarcar) un rol en un permiso, en el orden
 * en que hay que enviarlos: primero lo requerido (de lo más profundo a lo
 * más cercano), al final el permiso. Sin nada que cambiar: `guardar` vacío.
 */
export function planAlMarcar(
  todos: readonly PermisoDeMatriz[],
  codigo: string,
  rol: RolUsuario,
  marcado: boolean,
): PlanPermiso {
  const permiso = todos.find((p) => p.codigo === codigo);
  if (!permiso) return { impedido: `No existe el permiso ${codigo}.` };
  if (!permiso.configurable) return { impedido: `«${permiso.descripcion}» no se configura.` };

  if (!marcado) {
    if (!permiso.vigentes.includes(rol)) return { guardar: [] };
    const quedan = permiso.vigentes.filter((r) => r !== rol);
    if (quedan.length === 0) {
      return { impedido: `«${permiso.descripcion}» tiene que quedar habilitado para algún rol.` };
    }
    const dependientes = todos.filter(
      (p) => (p.requiere ?? []).includes(codigo) && p.vigentes.includes(rol),
    );
    if (dependientes.length > 0) {
      return {
        impedido: `Primero quitá ${ROL[rol]} de: ${dependientes.map((p) => p.descripcion).join(", ")}.`,
      };
    }
    return { guardar: [{ codigo, descripcion: permiso.descripcion, roles: ordenados(quedan) }] };
  }

  if (permiso.vigentes.includes(rol)) return { guardar: [] };
  const guardar: GuardadoPermiso[] = [];
  const visitados = new Set<string>([codigo]);
  let impedido: string | null = null;
  const requeridos = (actual: PermisoDeMatriz) => {
    for (const requerido of actual.requiere ?? []) {
      if (visitados.has(requerido)) continue;
      visitados.add(requerido);
      const consulta = todos.find((p) => p.codigo === requerido);
      if (!consulta || consulta.vigentes.includes(rol)) continue;
      requeridos(consulta);
      if (!consulta.configurable) {
        impedido ??= `«${permiso.descripcion}» requiere «${consulta.descripcion}», que no se configura.`;
        continue;
      }
      guardar.push({
        codigo: consulta.codigo,
        descripcion: consulta.descripcion,
        roles: ordenados([...consulta.vigentes, rol]),
      });
    }
  };
  requeridos(permiso);
  if (impedido) return { impedido };
  guardar.push({ codigo, descripcion: permiso.descripcion, roles: ordenados([...permiso.vigentes, rol]) });
  return { guardar };
}

/** «Se habilitó … para Recepción. También: «…», que lo requiere.» */
export function textoDelPlan(plan: GuardadoPermiso[], rol: RolUsuario, marcado: boolean): string {
  const principal = plan[plan.length - 1];
  if (!principal) return "Sin cambios.";
  const base = `Se ${marcado ? "habilitó" : "quitó"} «${principal.descripcion}» ${
    marcado ? "para" : "a"
  } ${ROL[rol]}.`;
  const previos = plan.slice(0, -1);
  return previos.length
    ? `${base} También se habilitó «${previos.map((p) => p.descripcion).join("», «")}», que lo requiere.`
    : base;
}

/**
 * Restablecer los permisos de un catálogo a los predeterminados, sin dejar
 * una acción sin su consulta en el medio: primero se agregan los roles que
 * faltan (de Consultar a Eliminar) y después se quitan los que sobran (de
 * Eliminar a Consultar). Los que ya están como venían no se envían.
 */
export function planRestablecer(permisos: readonly PermisoDeMatriz[]): GuardadoPermiso[] {
  const porOperacion = OPERACIONES.map((operacion) =>
    permisos.find((p) => operacionDeCodigo(p.codigo)?.operacion === operacion),
  ).filter((p): p is PermisoDeMatriz => p !== undefined && p.configurable && p.predeterminados !== undefined);
  const iguales = (a: readonly RolUsuario[], b: readonly RolUsuario[]) =>
    a.length === b.length && a.every((r) => b.includes(r));
  const plan: GuardadoPermiso[] = [];
  const intermedios = new Map<string, RolUsuario[]>();
  for (const permiso of porOperacion) {
    const union = ordenados([...permiso.vigentes, ...permiso.predeterminados!]);
    intermedios.set(permiso.codigo, union);
    if (!iguales(union, permiso.vigentes)) {
      plan.push({ codigo: permiso.codigo, descripcion: permiso.descripcion, roles: union });
    }
  }
  for (const permiso of [...porOperacion].reverse()) {
    const finales = ordenados(permiso.predeterminados!);
    if (!iguales(finales, intermedios.get(permiso.codigo)!)) {
      plan.push({ codigo: permiso.codigo, descripcion: permiso.descripcion, roles: finales });
    }
  }
  return plan;
}
