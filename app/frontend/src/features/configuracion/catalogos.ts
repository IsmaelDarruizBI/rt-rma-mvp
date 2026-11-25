/**
 * Catálogos administrables por operación (VAL-11, DEC-AJ-22), sin React.
 *
 * Cada catálogo (Tipos de reparación, Mesas, Insumos, Categorías, Marcas,
 * Modelos de equipo y Proveedores) tiene cinco permisos: consultar, crear,
 * editar, desactivar (o reactivar) y eliminar. Reemplazan al `*_GESTIONAR`
 * único. Editar los datos pide editar; cambiar la vigencia, desactivar;
 * las dos cosas, los dos.
 *
 * Eliminar es físico y solo sin relaciones ni historial: la pantalla
 * pregunta primero qué referencia la fila y, si hay algo, explica por qué
 * no se elimina y ofrece desactivarla. Nunca en cascada ni de a muchas.
 * La API valida todo de nuevo: esto solo decide qué ofrecer.
 */

import { puede, type ConRoles } from "../../lib/roles.ts";
import type { RolUsuario } from "../../types/api";

export type OperacionCatalogo = "CONSULTAR" | "CREAR" | "EDITAR" | "DESACTIVAR" | "ELIMINAR";

export const OPERACIONES: readonly OperacionCatalogo[] = [
  "CONSULTAR",
  "CREAR",
  "EDITAR",
  "DESACTIVAR",
  "ELIMINAR",
];

export const NOMBRE_OPERACION: Record<OperacionCatalogo, string> = {
  CONSULTAR: "Consultar",
  CREAR: "Crear",
  EDITAR: "Editar",
  DESACTIVAR: "Desactivar",
  ELIMINAR: "Eliminar",
};

export type PrefijoCatalogo =
  | "TIPO_REPARACION"
  | "MESA"
  | "INSUMO"
  | "CATEGORIA_INSUMO"
  | "MARCA"
  | "MODELO_EQUIPO"
  | "PROVEEDOR";

/** El segmento de la ruta de la API de cada catálogo. */
export type SegmentoCatalogo =
  | "repair-types"
  | "stations"
  | "supplies"
  | "supply-categories"
  | "supply-manufacturers"
  | "device-models"
  | "suppliers";

export interface CatalogoAdministrable {
  prefijo: PrefijoCatalogo;
  titulo: string;
  segmento: SegmentoCatalogo;
  /** Recepción y Coordinación RMA consultan y crean por defecto. */
  delegado: boolean;
}

export const CATALOGOS_ADMINISTRABLES: readonly CatalogoAdministrable[] = [
  { prefijo: "TIPO_REPARACION", titulo: "Tipos de reparación", segmento: "repair-types", delegado: true },
  { prefijo: "MESA", titulo: "Mesas de trabajo", segmento: "stations", delegado: true },
  { prefijo: "INSUMO", titulo: "Insumos", segmento: "supplies", delegado: true },
  {
    prefijo: "CATEGORIA_INSUMO",
    titulo: "Categorías y subcategorías",
    segmento: "supply-categories",
    delegado: false,
  },
  { prefijo: "MARCA", titulo: "Marcas", segmento: "supply-manufacturers", delegado: false },
  { prefijo: "MODELO_EQUIPO", titulo: "Modelos de equipo", segmento: "device-models", delegado: false },
  { prefijo: "PROVEEDOR", titulo: "Proveedores", segmento: "suppliers", delegado: false },
];

export function catalogoDe(prefijo: PrefijoCatalogo): CatalogoAdministrable {
  return CATALOGOS_ADMINISTRABLES.find((c) => c.prefijo === prefijo)!;
}

export function codigoPermiso(prefijo: PrefijoCatalogo, operacion: OperacionCatalogo): string {
  return `${prefijo}_${operacion}`;
}

/** Los cinco códigos del catálogo, en el orden de las operaciones. */
export function permisosDeCatalogo(prefijo: PrefijoCatalogo): string[] {
  return OPERACIONES.map((operacion) => codigoPermiso(prefijo, operacion));
}

/** ¿El código es de un catálogo? Con su catálogo y su operación. */
export function operacionDeCodigo(
  codigo: string,
): { catalogo: CatalogoAdministrable; operacion: OperacionCatalogo } | null {
  for (const catalogo of CATALOGOS_ADMINISTRABLES) {
    for (const operacion of OPERACIONES) {
      if (codigoPermiso(catalogo.prefijo, operacion) === codigo) return { catalogo, operacion };
    }
  }
  return null;
}

const DELEGADOS: readonly RolUsuario[] = ["RECEPCION", "COORDINADOR_RMA", "ADMINISTRADOR"];
const ADMINISTRACION: readonly RolUsuario[] = ["ADMINISTRADOR"];

/**
 * Los roles predeterminados (los mismos del backend). Solo deciden con una
 * API que no manda la lista de permisos del usuario.
 */
export function rolesPredeterminados(
  prefijo: PrefijoCatalogo,
  operacion: OperacionCatalogo,
): readonly RolUsuario[] {
  const delegado = catalogoDe(prefijo).delegado;
  return delegado && (operacion === "CONSULTAR" || operacion === "CREAR") ? DELEGADOS : ADMINISTRACION;
}

export interface OperacionesPermitidas {
  consultar: boolean;
  crear: boolean;
  editar: boolean;
  desactivar: boolean;
  eliminar: boolean;
}

export function operacionesPermitidas(
  usuario: ConRoles | null,
  prefijo: PrefijoCatalogo,
): OperacionesPermitidas {
  const con = (operacion: OperacionCatalogo) =>
    puede(usuario, codigoPermiso(prefijo, operacion), rolesPredeterminados(prefijo, operacion));
  return {
    consultar: con("CONSULTAR"),
    crear: con("CREAR"),
    editar: con("EDITAR"),
    desactivar: con("DESACTIVAR"),
    eliminar: con("ELIMINAR"),
  };
}

/**
 * Lo que pide guardar una edición: editar si cambian los datos, desactivar
 * si cambia la vigencia (los dos si cambian los dos).
 */
export function operacionesDeEdicion(cambio: {
  datos: boolean;
  vigencia: boolean;
}): OperacionCatalogo[] {
  return [
    ...(cambio.datos ? (["EDITAR"] as const) : []),
    ...(cambio.vigencia ? (["DESACTIVAR"] as const) : []),
  ];
}

export function puedeGuardarEdicion(
  permitidas: OperacionesPermitidas,
  cambio: { datos: boolean; vigencia: boolean },
): boolean {
  return operacionesDeEdicion(cambio).every((operacion) =>
    operacion === "EDITAR" ? permitidas.editar : permitidas.desactivar,
  );
}

// --- Eliminar ------------------------------------------------------------------

/** Lo que referencia la fila (GET …/relations): vacío, se puede eliminar. */
export interface RelacionCatalogo {
  tabla: string;
  etiqueta: string;
  cantidad: number;
}

/** El 409 de la API cuando la fila tiene relaciones o historial. */
export const ERROR_CON_RELACIONES = "CATALOGO_CON_RELACIONES";

export function esErrorConRelaciones(causa: unknown): boolean {
  return (
    typeof causa === "object" &&
    causa !== null &&
    (causa as { codigo?: unknown }).codigo === ERROR_CON_RELACIONES
  );
}

/** «3 trabajos de Órdenes». */
export function textoRelacion(relacion: RelacionCatalogo): string {
  return `${relacion.cantidad} ${relacion.etiqueta}`;
}

export type DecisionEliminar =
  | { tipo: "confirmar"; mensaje: string }
  | {
      tipo: "impedido";
      mensaje: string;
      motivos: string[];
      /** Se ofrece desactivar en lugar de eliminar. */
      ofrecerDesactivar: boolean;
    };

/**
 * Sin relaciones: se confirma y se elimina definitivamente. Con alguna: no
 * se elimina; se dice por qué y, si la fila sigue vigente y el usuario
 * puede, se ofrece desactivarla.
 */
export function decidirEliminacion(
  relaciones: readonly RelacionCatalogo[],
  fila: { nombre: string; activo: boolean; puedeDesactivar: boolean },
): DecisionEliminar {
  const conAlgo = relaciones.filter((r) => r.cantidad > 0);
  if (conAlgo.length === 0) {
    return {
      tipo: "confirmar",
      mensaje: `Se elimina definitivamente «${fila.nombre}». No se puede deshacer.`,
    };
  }
  const ofrecerDesactivar = fila.activo && fila.puedeDesactivar;
  return {
    tipo: "impedido",
    mensaje:
      `«${fila.nombre}» no se puede eliminar porque tiene relaciones o historial. ` +
      (!fila.activo
        ? "Ya está desactivado: no se ofrece y se conserva lo registrado."
        : fila.puedeDesactivar
          ? "Desactivalo: deja de ofrecerse y se conserva lo registrado."
          : "Lo puede desactivar quien tenga el permiso de desactivar: deja de ofrecerse y se conserva lo registrado."),
    motivos: conAlgo.map(textoRelacion),
    ofrecerDesactivar,
  };
}
