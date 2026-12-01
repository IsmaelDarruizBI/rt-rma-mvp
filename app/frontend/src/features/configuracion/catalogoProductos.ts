/**
 * Catálogo de productos v2 (DEC-AJ-51 a 54): Configuración → Productos.
 *
 * Lógica pura (sin DOM, se prueba con `npm test`): Clases, categorías de
 * cada Clase, filtros de la tabla, validación del formulario, cuerpo del
 * pedido y el aviso del cambio de Clase. Las reglas las vuelve a validar el
 * backend.
 */

import {
  type ClasificacionInsumos,
  type OpcionCategoria,
  categoriaRaiz,
  nombreCategoria,
  nombreFabricante,
  opcionesCategoria,
} from "../inventario/clasificacion.ts";
import type { ControlInsumo } from "../inventario/lotes";

export type ClaseProducto = "REPUESTO" | "INSUMO" | "HERRAMIENTA";

export const CLASES: readonly ClaseProducto[] = ["REPUESTO", "INSUMO", "HERRAMIENTA"];

export const NOMBRE_CLASE: Record<ClaseProducto, string> = {
  REPUESTO: "Repuesto",
  INSUMO: "Insumo",
  HERRAMIENTA: "Herramienta",
};

/** Lo que dice cada Clase sobre el stock (DEC-AJ-54). */
export const REGLA_CLASE: Record<ClaseProducto, string> = {
  REPUESTO: "Se reserva y se descuenta por cada trabajo, según su modelo compatible.",
  INSUMO: "Compras e ingresos al stock; no se descuenta automáticamente por trabajo.",
  HERRAMIENTA: "Compras e ingresos al stock; no se descuenta automáticamente por trabajo.",
};

export interface Producto {
  id: string;
  codigo: string;
  nombre: string;
  clase: ClaseProducto;
  categoria_id: string | null;
  fabricante_id: string | null;
  /** «Características» en pantalla (variante del SKU). */
  variante: string | null;
  codigo_fabricante: string | null;
  unidad: string | null;
  marca_equipo: string | null;
  modelos_compatibles: string[];
  modelos_pendientes: string[];
  activo: boolean;
  heredado: boolean;
  stock_fisico: string;
  stock_minimo?: string | null;
  control: ControlInsumo;
  precio: string | null;
}

export interface DatosProducto {
  nombre: string;
  clase: ClaseProducto;
  categoria_id: string;
  fabricante_id: string;
  caracteristicas: string;
  unidad: string;
  marca_equipo: string;
  modelos_compatibles: string[];
  modelos_pendientes: string[];
  activo: boolean;
  control: ControlInsumo;
  precio: string;
  stock_minimo: string;
}

export const PRODUCTO_NUEVO: DatosProducto = {
  nombre: "",
  clase: "REPUESTO",
  categoria_id: "",
  fabricante_id: "",
  caracteristicas: "",
  unidad: "unidad",
  marca_equipo: "",
  modelos_compatibles: [],
  modelos_pendientes: [],
  activo: true,
  control: "SIN_LOTE",
  precio: "",
  stock_minimo: "",
};

export function datosDeProducto(p: Producto): DatosProducto {
  return {
    nombre: p.nombre,
    clase: p.clase,
    categoria_id: p.categoria_id ?? "",
    fabricante_id: p.fabricante_id ?? "",
    caracteristicas: p.variante ?? "",
    unidad: p.unidad ?? "",
    marca_equipo: p.marca_equipo ?? "",
    modelos_compatibles: p.modelos_compatibles ?? [],
    modelos_pendientes: p.modelos_pendientes ?? [],
    activo: p.activo,
    control: p.control,
    precio: p.precio ?? "",
    stock_minimo: p.stock_minimo ?? "",
  };
}

/** La Clase de una categoría (las anteriores a la v2 son de Repuestos). */
export function claseDeCategoria(
  id: string | null | undefined,
  clasificacion: ClasificacionInsumos,
): ClaseProducto | null {
  if (!id) return null;
  const categoria = clasificacion.categorias.find((c) => c.id === id);
  if (!categoria) return null;
  return (categoria.clase as ClaseProducto | undefined) ?? "REPUESTO";
}

/** Las categorías que se pueden asignar a un producto de esa Clase. */
export function categoriasDeClase(
  clasificacion: ClasificacionInsumos,
  clase: ClaseProducto,
  conservar: string | null = null,
): OpcionCategoria[] {
  return opcionesCategoria(clasificacion, { soloVigentes: true, conservar }).filter(
    (o) => claseDeCategoria(o.id, clasificacion) === clase,
  );
}

/**
 * Cambiar la Clase en el formulario: la categoría solo queda si es de la
 * Clase nueva; fuera de Repuestos no hay marca del equipo ni modelos.
 */
export function conClase(
  datos: DatosProducto,
  clase: ClaseProducto,
  clasificacion: ClasificacionInsumos,
): DatosProducto {
  const categoria = claseDeCategoria(datos.categoria_id, clasificacion) === clase ? datos.categoria_id : "";
  if (clase === "REPUESTO") return { ...datos, clase, categoria_id: categoria };
  return {
    ...datos,
    clase,
    categoria_id: categoria,
    marca_equipo: "",
    modelos_compatibles: [],
    modelos_pendientes: [],
  };
}

/** El primer problema del formulario, o `null` si se puede guardar. */
export function problemaDelProducto(datos: DatosProducto, clasificacion: ClasificacionInsumos): string | null {
  if (!datos.nombre.trim()) return "Falta el nombre.";
  if (!datos.categoria_id) return `Elegí una categoría de ${NOMBRE_CLASE[datos.clase]}.`;
  if (claseDeCategoria(datos.categoria_id, clasificacion) !== datos.clase) {
    return `La categoría no es de ${NOMBRE_CLASE[datos.clase]}.`;
  }
  if (
    datos.clase !== "REPUESTO" &&
    (datos.marca_equipo.trim() || datos.modelos_compatibles.length || datos.modelos_pendientes.length)
  ) {
    return "Solo los Repuestos tienen marca del equipo y modelos compatibles.";
  }
  const repetidos = datos.modelos_compatibles.filter((m) => datos.modelos_pendientes.includes(m));
  if (repetidos.length) return `Un modelo es aprobado o pendiente, no las dos cosas: ${repetidos.join(", ")}.`;
  return null;
}

/**
 * El cuerpo de POST/PUT /api/admin/products. El precio va solo si quien
 * edita gestiona precios y cambió; el stock mínimo, solo si cambió.
 */
export function cuerpoProducto(
  datos: DatosProducto,
  usuarioId: string,
  anterior: Producto | null,
  editaPrecio: boolean,
): Record<string, unknown> {
  const texto = (valor: string) => valor.trim() || null;
  const cuerpo: Record<string, unknown> = {
    usuario_id: usuarioId,
    nombre: datos.nombre.trim(),
    clase: datos.clase,
    categoria_id: datos.categoria_id,
    fabricante_id: datos.fabricante_id || null,
    caracteristicas: texto(datos.caracteristicas),
    unidad: texto(datos.unidad),
    marca_equipo: datos.clase === "REPUESTO" ? texto(datos.marca_equipo) : null,
    modelos_compatibles: datos.clase === "REPUESTO" ? datos.modelos_compatibles : [],
    modelos_pendientes: datos.clase === "REPUESTO" ? datos.modelos_pendientes : [],
    activo: datos.activo,
    control: datos.control,
  };
  const precio = texto(datos.precio);
  if (editaPrecio && precio !== (anterior?.precio ?? null)) cuerpo.precio = precio;
  const minimo = texto(datos.stock_minimo);
  if (minimo !== (anterior?.stock_minimo ?? null)) cuerpo.stock_minimo = minimo;
  return cuerpo;
}

/** Qué pasa al guardar un cambio de Clase (DEC-AJ-53), para avisarlo antes. */
export function avisoCambioDeClase(anterior: Producto | null, datos: DatosProducto): string | null {
  if (!anterior || anterior.clase === datos.clase) return null;
  const base =
    `Pasa de ${NOMBRE_CLASE[anterior.clase]} a ${NOMBRE_CLASE[datos.clase]}: conserva su código, ` +
    "su stock, sus compras y sus movimientos; las reglas nuevas rigen desde ahora.";
  if (anterior.clase !== "REPUESTO" || datos.clase === "REPUESTO") return base;
  return (
    `${base} Deja de usarse como pieza: si está reservado en un trabajo en ejecución no se puede ` +
    "cambiar todavía; en los trabajos que no empezaron se anula su elección (vuelven a pedir la " +
    "pieza); se quita de los repuestos previstos de los Tipos y pierde sus modelos compatibles."
  );
}

export interface FiltroProductos {
  texto?: string;
  clase?: ClaseProducto | "";
  /** Una categoría (incluye sus subcategorías) o subcategoría. */
  categoria?: string;
  /** Marca fabricante (FAB-…). */
  fabricante?: string;
  /** Repuestos con ese modelo (aprobado o pendiente). */
  modelo?: string;
  /** Marca del equipo. */
  marcaEquipo?: string;
  soloVigentes?: boolean;
}

function normalizar(texto: string | null | undefined): string {
  return (texto ?? "")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

export function filtrarProductos(
  productos: readonly Producto[],
  filtro: FiltroProductos,
  clasificacion: ClasificacionInsumos,
): Producto[] {
  const texto = normalizar(filtro.texto);
  const marca = normalizar(filtro.marcaEquipo);
  return productos.filter((p) => {
    if (filtro.soloVigentes && !p.activo) return false;
    if (filtro.clase && p.clase !== filtro.clase) return false;
    if (
      filtro.categoria &&
      p.categoria_id !== filtro.categoria &&
      categoriaRaiz(p.categoria_id, clasificacion) !== filtro.categoria
    ) {
      return false;
    }
    if (filtro.fabricante && p.fabricante_id !== filtro.fabricante) return false;
    if (filtro.modelo && ![...p.modelos_compatibles, ...p.modelos_pendientes].includes(filtro.modelo)) {
      return false;
    }
    if (marca && normalizar(p.marca_equipo) !== marca) return false;
    if (!texto) return true;
    return [
      p.id,
      p.codigo,
      p.nombre,
      p.variante,
      p.codigo_fabricante,
      nombreFabricante(p.fabricante_id, clasificacion),
      nombreCategoria(p.categoria_id, clasificacion),
    ].some((campo) => normalizar(campo).includes(texto));
  });
}
