/**
 * Configuración por funcionalidad (Configuración v2, CFG-05), sin React.
 *
 * Cada subsección se ve con SU permiso, no con un rol: Recepción o
 * Coordinación RMA pueden administrar insumos, motivos o tipos si
 * Administración se los delega desde Permisos (CFG-03). VAL-11: los
 * catálogos tienen un permiso por operación (consultar, crear, editar,
 * desactivar, eliminar) y su subsección se ve con cualquiera. Lo sensible
 * (usuarios, permisos, recargos, comprobantes y la auditoría completa)
 * sigue siendo de Administración. La API valida todo de nuevo: esto solo
 * decide qué ofrecer.
 */

import { puede, type ConRoles } from "../../lib/roles.ts";

export type SeccionConfiguracion =
  | "tipos-reparacion"
  | "modelos-equipo"
  | "precios"
  | "importar-precios"
  | "mesas"
  | "motivos"
  | "checklist"
  | "insumos"
  | "categorias-insumo"
  | "fabricantes-repuesto"
  | "proveedores"
  | "plantillas"
  | "empresa"
  | "terminos"
  | "garantias"
  | "usuarios"
  | "permisos"
  | "recargos"
  | "auditoria";

export interface DefinicionSeccion {
  id: SeccionConfiguracion;
  grupo: string;
  titulo: string;
  /** Alcanza con alguno. */
  permisos: readonly string[];
  /**
   * DEC-AJ-58: si está, en lugar de «alguno de `permisos`» hace falta uno
   * de CADA grupo (lo que exigen las consultas de la pantalla).
   */
  todos?: readonly (readonly string[])[];
}

/**
 * Respaldo solo para una API que no manda la lista de permisos. El backend
 * publicado antes de CFG-03 sí la manda (sin estos códigos): con él, el
 * frontend nuevo no muestra los catálogos operativos. Backend y frontend se
 * publican y se vuelven atrás juntos (DEUDA_TECNICA, P1-17).
 */
const SOLO_ADMINISTRACION = ["ADMINISTRADOR"] as const;

export const SECCIONES_CONFIGURACION: readonly DefinicionSeccion[] = [
  {
    id: "tipos-reparacion",
    grupo: "Taller",
    titulo: "Tipos de reparación",
    permisos: [
      "TIPO_REPARACION_CONSULTAR",
      "TIPO_REPARACION_CREAR",
      "TIPO_REPARACION_EDITAR",
      "TIPO_REPARACION_DESACTIVAR",
      "TIPO_REPARACION_ELIMINAR",
    ],
  },
  // DEC-AJ-12: el catálogo técnico de modelos (alta, edición y baja).
  {
    id: "modelos-equipo",
    grupo: "Taller",
    titulo: "Modelos de equipo",
    permisos: [
      "MODELO_EQUIPO_CONSULTAR",
      "MODELO_EQUIPO_CREAR",
      "MODELO_EQUIPO_EDITAR",
      "MODELO_EQUIPO_DESACTIVAR",
      "MODELO_EQUIPO_ELIMINAR",
    ],
  },
  // DEC-AJ-58: la matriz de precios por modelo. Se ve con lo que leen sus
  // consultas (Tipos: consultar; modelos: consultar o Gestionar precios);
  // se edita y se guarda solo con Gestionar precios.
  {
    id: "precios",
    grupo: "Taller",
    titulo: "Precios",
    permisos: ["TIPO_REPARACION_CONSULTAR", "MODELO_EQUIPO_CONSULTAR", "PRECIOS_GESTIONAR"],
    todos: [["TIPO_REPARACION_CONSULTAR"], ["MODELO_EQUIPO_CONSULTAR", "PRECIOS_GESTIONAR"]],
  },
  // DEC-AJ-13: importación masiva de precios por modelo.
  { id: "importar-precios", grupo: "Taller", titulo: "Importar precios", permisos: ["PRECIOS_GESTIONAR"] },
  {
    id: "mesas",
    grupo: "Taller",
    titulo: "Mesas de trabajo",
    permisos: ["MESA_CONSULTAR", "MESA_CREAR", "MESA_EDITAR", "MESA_DESACTIVAR", "MESA_ELIMINAR"],
  },
  { id: "motivos", grupo: "Taller", titulo: "Motivos", permisos: ["MOTIVO_GESTIONAR"] },
  { id: "checklist", grupo: "Taller", titulo: "Checklist", permisos: ["CHECKLIST_GESTIONAR"] },
  {
    // DEC-AJ-51: el catálogo de productos (Repuestos, Insumos y Herramientas).
    // La ruta y los permisos siguen siendo los de insumos.
    id: "insumos",
    grupo: "Inventario y compras",
    titulo: "Productos",
    permisos: ["INSUMO_CONSULTAR", "INSUMO_CREAR", "INSUMO_EDITAR", "INSUMO_DESACTIVAR", "INSUMO_ELIMINAR"],
  },
  // DEC-AJ-14: la clasificación de los insumos; VAL-11: con sus permisos.
  {
    id: "categorias-insumo",
    grupo: "Inventario y compras",
    titulo: "Categorías de productos",
    permisos: [
      "CATEGORIA_INSUMO_CONSULTAR",
      "CATEGORIA_INSUMO_CREAR",
      "CATEGORIA_INSUMO_EDITAR",
      "CATEGORIA_INSUMO_DESACTIVAR",
      "CATEGORIA_INSUMO_ELIMINAR",
    ],
  },
  // VAL-11: antes «Fabricantes de repuestos» (la ruta no cambia).
  {
    id: "fabricantes-repuesto",
    grupo: "Inventario y compras",
    titulo: "Marcas",
    permisos: ["MARCA_CONSULTAR", "MARCA_CREAR", "MARCA_EDITAR", "MARCA_DESACTIVAR", "MARCA_ELIMINAR"],
  },
  {
    id: "proveedores",
    grupo: "Inventario y compras",
    titulo: "Proveedores",
    permisos: [
      "PROVEEDOR_CONSULTAR",
      "PROVEEDOR_CREAR",
      "PROVEEDOR_EDITAR",
      "PROVEEDOR_DESACTIVAR",
      "PROVEEDOR_ELIMINAR",
    ],
  },
  { id: "plantillas", grupo: "Comunicación", titulo: "Plantillas de WhatsApp", permisos: ["PLANTILLA_GESTIONAR"] },
  // DEC-AJ-09: Administración, con el permiso no configurable del sistema.
  { id: "empresa", grupo: "Comprobantes", titulo: "Datos de la empresa", permisos: ["CONFIGURACION_ADMINISTRAR"] },
  { id: "terminos", grupo: "Comprobantes", titulo: "Términos y condiciones", permisos: ["CONFIGURACION_ADMINISTRAR"] },
  // REQ015 (DEC-AJ-93, D-G1/D-G2): los plazos generales de garantía.
  { id: "garantias", grupo: "Comprobantes", titulo: "Garantía de las Órdenes", permisos: ["CONFIGURACION_ADMINISTRAR"] },
  // VAL-11: los permisos por rol también se configuran desde «Usuarios y
  // roles» (pestaña «Permisos por rol»); esta ruta abre esa pestaña.
  { id: "usuarios", grupo: "Sistema", titulo: "Usuarios y roles", permisos: ["ROLES_ADMINISTRAR"] },
  { id: "permisos", grupo: "Sistema", titulo: "Permisos", permisos: ["ROLES_ADMINISTRAR"] },
  { id: "recargos", grupo: "Sistema", titulo: "Recargos por medio de pago", permisos: ["CONFIGURACION_ADMINISTRAR"] },
  { id: "auditoria", grupo: "Sistema", titulo: "Auditoría", permisos: ["CONFIGURACION_ADMINISTRAR"] },
];

export function esSeccionConfiguracion(valor: string): valor is SeccionConfiguracion {
  return SECCIONES_CONFIGURACION.some((s) => s.id === valor);
}

export function definicionDe(seccion: SeccionConfiguracion): DefinicionSeccion {
  return SECCIONES_CONFIGURACION.find((s) => s.id === seccion)!;
}

/** ¿El usuario tiene alguno de estos permisos? */
export function puedeAlguno(usuario: ConRoles | null, permisos: readonly string[]): boolean {
  return permisos.some((permiso) => puede(usuario, permiso, SOLO_ADMINISTRACION));
}

/** Alguno de `permisos` o, con `todos`, uno de cada grupo. */
function puedeVerDefinicion(usuario: ConRoles | null, definicion: DefinicionSeccion): boolean {
  if (definicion.todos) return definicion.todos.every((grupo) => puedeAlguno(usuario, grupo));
  return puedeAlguno(usuario, definicion.permisos);
}

export function puedeVerSeccion(usuario: ConRoles | null, seccion: SeccionConfiguracion): boolean {
  return puedeVerDefinicion(usuario, definicionDe(seccion));
}

/** Las subsecciones que el usuario ve, en el orden del índice. */
export function seccionesPermitidas(usuario: ConRoles | null): DefinicionSeccion[] {
  return SECCIONES_CONFIGURACION.filter((s) => puedeVerDefinicion(usuario, s));
}

/** Configuración aparece en el menú si el usuario ve alguna subsección. */
export function puedeConfigurar(usuario: ConRoles | null): boolean {
  return seccionesPermitidas(usuario).length > 0;
}

/** Los grupos del índice, cada uno con sus subsecciones permitidas. */
export function gruposDe(
  secciones: readonly DefinicionSeccion[],
): { grupo: string; secciones: DefinicionSeccion[] }[] {
  const grupos: { grupo: string; secciones: DefinicionSeccion[] }[] = [];
  for (const seccion of secciones) {
    const existente = grupos.find((g) => g.grupo === seccion.grupo);
    if (existente) existente.secciones.push(seccion);
    else grupos.push({ grupo: seccion.grupo, secciones: [seccion] });
  }
  return grupos;
}

/**
 * La subsección a mostrar: la pedida si el usuario la ve; si no pidió
 * ninguna, la primera que ve. `null` si no ve ninguna. Una pedida sin
 * permiso se devuelve igual: la pantalla explica por qué no la muestra.
 */
export function seccionAMostrar(
  usuario: ConRoles | null,
  pedida: SeccionConfiguracion | undefined,
): SeccionConfiguracion | null {
  if (pedida) return pedida;
  return seccionesPermitidas(usuario)[0]?.id ?? null;
}

/** Entidad de la auditoría de cada subsección (su propio historial). */
export const ENTIDAD_DE_SECCION: Partial<Record<SeccionConfiguracion, string>> = {
  "tipos-reparacion": "TIPO_REPARACION",
  "modelos-equipo": "MODELO_EQUIPO",
  "importar-precios": "PRECIO_MODELO",
  mesas: "MESA_TRABAJO",
  motivos: "MOTIVO",
  checklist: "CHECKLIST",
  insumos: "INSUMO",
  "categorias-insumo": "CATEGORIA_INSUMO",
  "fabricantes-repuesto": "FABRICANTE_REPUESTO",
  proveedores: "PROVEEDOR",
  plantillas: "PLANTILLA",
  empresa: "EMPRESA",
  terminos: "TEXTO_LEGAL",
};
