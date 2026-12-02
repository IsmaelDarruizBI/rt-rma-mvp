/**
 * Configuración → Precios (DEC-AJ-58, P-37): la matriz editable de precios
 * por modelo. Lógica pura, sin React; la pantalla es `MatrizPrecios.tsx`.
 *
 * - Filas: los modelos del catálogo de la marca de la matriz (primera
 *   versión: Apple), vigentes o no. Columnas: los Tipos de Reparación con
 *   precio por modelo, por Tipo y Variante. El alcance (`Alcance`) deja
 *   preparada la extensión a Multimarca.
 * - Celdas: el precio vigente (`precio_tipo_modelo`). Sin compatibilidad
 *   activa o con el modelo de baja, la celda no se edita.
 * - Guardar reutiliza la importación (DEC-AJ-13): los cambios viajan como
 *   celdas pegadas (texto con tabulaciones, códigos `MOD-…` por `TR-…`), con
 *   vista previa y aplicación todo o nada, auditada con un identificador
 *   común. La aplicación lleva la huella de la vista previa: si otro usuario
 *   cambió alguno de esos precios, la API responde 409 (control optimista).
 * - Vaciar una celda no retira el precio (D-58.5): se retira con el editor
 *   individual («Precios por modelo» del Tipo).
 */

import type {
  ModeloAdmin,
  VistaPreviaImportacion,
} from "../../api/configuracion.ts";
import type { TipoReparacion } from "../../types/api.ts";

export type Alcance = "APPLE" | "OTRAS_MARCAS";

/** El nombre de la auditoría y de la importación de cada guardado. */
export const NOMBRE_GUARDADO = "Matriz de precios";
export const TIPO_OTROS = "TR-OTROS";
export const MENSAJE_RETIRAR =
  "Vaciar la celda no retira el precio: se retira desde «Precios por modelo» del Tipo.";

export interface ColumnaPrecio {
  /** Código del Tipo (`TR-…`). */
  id: string;
  /** Tipo de nivel 1 («Cambio de batería») o el nombre del Tipo. */
  tipo: string;
  /** Variante («Apple», «Apple-express»), o vacío. */
  variante: string;
  /** «Cambio de batería — Apple». */
  nombre: string;
  /** Modelos compatibles vigentes; `null`: sin clasificar (todos). */
  compatibles: ReadonlySet<string> | null;
  /** Precios vigentes por código de modelo. */
  precios: Readonly<Record<string, string>>;
}

export interface FilaPrecio {
  /** Código del modelo (`MOD-…`). */
  id: string;
  nombre: string;
  marca: string;
  activo: boolean;
}

export type EstadoCelda = "CARGADO" | "PENDIENTE" | "INCOMPATIBLE" | "MODELO_DE_BAJA";

export interface Posicion {
  fila: number;
  columna: number;
}

export interface Rango {
  desde: Posicion;
  hasta: Posicion;
}

export interface CambioCelda {
  tipo: string;
  modelo: string;
  /** Precio vigente al cargar la matriz (normalizado), o `null`. */
  anterior: string | null;
  /** Importe normalizado con dos decimales («57000.00»). */
  nuevo: string;
}

export interface ErrorCelda {
  tipo: string;
  modelo: string;
  mensaje: string;
}

export interface Filtros {
  marca: string;
  modelo: string;
  variante: string;
  tipo: string;
}

export const FILTROS_VACIOS: Filtros = { marca: "", modelo: "", variante: "", tipo: "" };

function normalizar(texto: string | null | undefined): string {
  return (texto ?? "")
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLocaleLowerCase("es")
    .split(/\s+/)
    .filter(Boolean)
    .join(" ");
}

/** La clave de la auditoría y de las ediciones: «TR-010/MOD-0003». */
export function claveCelda(tipo: string, modelo: string): string {
  return `${tipo}/${modelo}`;
}

function esApple(marca: string): boolean {
  return normalizar(marca) === "apple";
}

// --- Columnas y filas --------------------------------------------------------

/** Tipo con precio por modelo, vigente, que no es «Otros», del alcance. */
export function esColumnaDeMatriz(tipo: TipoReparacion, alcance: Alcance = "APPLE"): boolean {
  if (!tipo.precio_por_modelo || !tipo.activo) return false;
  if (tipo.id.toUpperCase() === TIPO_OTROS) return false;
  const otras = tipo.alcance_marca === "OTRAS_MARCAS";
  return alcance === "APPLE" ? !otras : otras;
}

export function columnasDeMatriz(
  tipos: readonly TipoReparacion[],
  alcance: Alcance = "APPLE",
): ColumnaPrecio[] {
  return tipos
    .filter((t) => esColumnaDeMatriz(t, alcance))
    .map((t) => {
      const clase = t.clase_nombre?.trim();
      const variante = t.variante_nombre?.trim() ?? "";
      const tipo = t.clase_id && clase ? clase : t.nombre;
      return {
        id: t.id,
        tipo,
        variante: t.clase_id && clase ? variante : "",
        nombre: t.clase_id && clase && variante ? `${clase} — ${variante}` : t.nombre,
        compatibles: t.clase_id ? new Set(t.modelos_compatibles ?? []) : null,
        precios: t.precios_modelo ?? {},
      };
    })
    .sort(
      (a, b) =>
        a.tipo.localeCompare(b.tipo, "es") ||
        a.variante.localeCompare(b.variante, "es") ||
        a.id.localeCompare(b.id),
    );
}

export function filasDeMatriz(
  modelos: readonly ModeloAdmin[],
  alcance: Alcance = "APPLE",
): FilaPrecio[] {
  return modelos
    .filter((m) => (alcance === "APPLE" ? esApple(m.marca) : !esApple(m.marca)))
    .map((m) => ({ id: m.id, nombre: m.nombre, marca: m.marca, activo: m.activo }))
    .sort(
      (a, b) =>
        a.marca.localeCompare(b.marca, "es") ||
        a.nombre.localeCompare(b.nombre, "es", { numeric: true }) ||
        a.id.localeCompare(b.id),
    );
}

export function estadoDeCelda(columna: ColumnaPrecio, fila: FilaPrecio): EstadoCelda {
  if (!fila.activo) return "MODELO_DE_BAJA";
  if (columna.compatibles !== null && !columna.compatibles.has(fila.id)) return "INCOMPATIBLE";
  return columna.precios[fila.id] !== undefined ? "CARGADO" : "PENDIENTE";
}

export function esEditable(estado: EstadoCelda): boolean {
  return estado === "CARGADO" || estado === "PENDIENTE";
}

// --- Filtros -----------------------------------------------------------------

export function opcionesDeFiltro(filas: readonly FilaPrecio[], columnas: readonly ColumnaPrecio[]) {
  const unicos = (valores: string[]) =>
    [...new Set(valores.filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"));
  return {
    marcas: unicos(filas.map((f) => f.marca)),
    variantes: unicos(columnas.map((c) => c.variante)),
    tipos: unicos(columnas.map((c) => c.tipo)),
  };
}

export function filtrarFilas(filas: readonly FilaPrecio[], filtros: Filtros): FilaPrecio[] {
  const texto = normalizar(filtros.modelo);
  return filas.filter(
    (f) =>
      (!filtros.marca || f.marca === filtros.marca) &&
      (!texto || normalizar(`${f.nombre} ${f.id}`).includes(texto)),
  );
}

export function filtrarColumnas(columnas: readonly ColumnaPrecio[], filtros: Filtros): ColumnaPrecio[] {
  return columnas.filter(
    (c) => (!filtros.variante || c.variante === filtros.variante) && (!filtros.tipo || c.tipo === filtros.tipo),
  );
}

// --- Importes ----------------------------------------------------------------

/**
 * El importe de una celda, con las mismas reglas que la importación
 * (DEC-AJ-13): «80000», «80000.50», «80000,50», «80.000», «80.000,50» o
 * «$ 80.000». «80,000» es ambiguo y se rechaza. Hasta dos decimales y nunca
 * negativo. Devuelve el importe con dos decimales («80000.00»).
 */
export function parsearImporte(original: string): { importe: string | null; error: string | null } {
  const error = (mensaje: string) => ({ importe: null, error: mensaje });
  let texto = original.replace(/[\s  ]+/g, "");
  if (texto.startsWith("-") || texto.startsWith("−") || texto.endsWith("-")) {
    return error("El precio no puede ser negativo.");
  }
  if (texto.startsWith("$")) texto = texto.slice(1);
  if (texto.startsWith("-") || texto.startsWith("−")) return error("El precio no puede ser negativo.");
  if (!texto || !/^[\d.,]+$/.test(texto)) return error(`«${original.trim()}» no es un importe.`);
  const miles = /^[1-9]\d{0,2}(\.\d{3})+$/;
  const entero = (parte: string): string | null => {
    if (!parte.includes(".")) return parte;
    return miles.test(parte) ? parte.replace(/\./g, "") : null;
  };
  let parteEntera: string | null;
  let decimales = "";
  if (texto.includes(",")) {
    const partes = texto.split(",");
    if (partes.length > 2 || partes[1].includes(".")) {
      return error(`«${original.trim()}» no es un importe: usá 80.000,50 o 80000.50.`);
    }
    const [izquierda, derecha] = partes;
    if (derecha.length === 3 && !izquierda.includes(".")) {
      return error(`«${original.trim()}» es ambiguo: escribí 80000 o 80.000 para los miles.`);
    }
    if (!izquierda || !derecha) return error(`«${original.trim()}» no es un importe.`);
    if (derecha.length > 2) return error("Admite hasta dos decimales.");
    parteEntera = entero(izquierda);
    decimales = derecha;
  } else if ((texto.match(/\./g) ?? []).length === 1) {
    const [izquierda, derecha] = texto.split(".");
    if (!izquierda || !derecha) return error(`«${original.trim()}» no es un importe.`);
    if (derecha.length === 3 && miles.test(texto)) {
      parteEntera = izquierda + derecha;
    } else {
      if (derecha.length > 2) return error("Admite hasta dos decimales.");
      parteEntera = izquierda;
      decimales = derecha;
    }
  } else {
    parteEntera = entero(texto);
  }
  if (parteEntera === null || !/^\d+$/.test(parteEntera)) {
    return error(`«${original.trim()}» no es un importe: los miles van de a tres dígitos (1.234.567).`);
  }
  const sinCeros = parteEntera.replace(/^0+(?=\d)/, "");
  return { importe: `${sinCeros}.${decimales.padEnd(2, "0")}`, error: null };
}

/** Un precio de la API («57000», «57000.5» o «57000.00») con dos decimales. */
export function normalizarPrecio(valor: string | number | null | undefined): string | null {
  if (valor === null || valor === undefined || valor === "") return null;
  const [entero, decimales = ""] = String(valor).split(".");
  return `${entero.replace(/^0+(?=\d)/, "")}.${decimales.padEnd(2, "0").slice(0, 2)}`;
}

/** «57000.00» -> «57000» y «57000.50» -> «57000.5»: para copiar a una planilla. */
export function textoParaCopiar(importe: string): string {
  return importe.replace(/\.?0+$/, "").replace(/\.$/, "") || "0";
}

// --- Ediciones y cambios -----------------------------------------------------

export type Evaluacion =
  | { tipo: "SIN_CAMBIO" }
  | { tipo: "CAMBIO"; nuevo: string }
  | { tipo: "ERROR"; mensaje: string };

/** Qué significa el texto de una celda respecto del precio vigente. */
export function evaluarEdicion(vigente: string | undefined, texto: string): Evaluacion {
  const anterior = normalizarPrecio(vigente);
  if (texto.trim() === "") {
    return anterior === null ? { tipo: "SIN_CAMBIO" } : { tipo: "ERROR", mensaje: MENSAJE_RETIRAR };
  }
  const { importe, error } = parsearImporte(texto);
  if (importe === null) return { tipo: "ERROR", mensaje: error ?? "Importe inválido." };
  return importe === anterior ? { tipo: "SIN_CAMBIO" } : { tipo: "CAMBIO", nuevo: importe };
}

/** Los cambios y los errores de las ediciones (solo celdas editables). */
export function cambiosDeMatriz(
  filas: readonly FilaPrecio[],
  columnas: readonly ColumnaPrecio[],
  ediciones: Readonly<Record<string, string>>,
): { cambios: CambioCelda[]; errores: ErrorCelda[] } {
  const cambios: CambioCelda[] = [];
  const errores: ErrorCelda[] = [];
  for (const fila of filas) {
    for (const columna of columnas) {
      const texto = ediciones[claveCelda(columna.id, fila.id)];
      if (texto === undefined || !esEditable(estadoDeCelda(columna, fila))) continue;
      const vigente = columna.precios[fila.id];
      const evaluacion = evaluarEdicion(vigente, texto);
      if (evaluacion.tipo === "CAMBIO") {
        cambios.push({
          tipo: columna.id,
          modelo: fila.id,
          anterior: normalizarPrecio(vigente),
          nuevo: evaluacion.nuevo,
        });
      } else if (evaluacion.tipo === "ERROR") {
        errores.push({ tipo: columna.id, modelo: fila.id, mensaje: evaluacion.mensaje });
      }
    }
  }
  return { cambios, errores };
}

/**
 * Los cambios como celdas pegadas para la importación: encabezado «Modelo» y
 * los `TR-…` que cambian; una fila por modelo con cambios; el resto vacío
 * (una celda vacía no cambia nada).
 */
export function planillaDeCambios(cambios: readonly CambioCelda[]): string {
  const tipos = [...new Set(cambios.map((c) => c.tipo))].sort();
  const modelos = [...new Set(cambios.map((c) => c.modelo))].sort();
  const valor = new Map(cambios.map((c) => [claveCelda(c.tipo, c.modelo), c.nuevo]));
  const lineas = [["Modelo", ...tipos].join("\t")];
  for (const modelo of modelos) {
    lineas.push([modelo, ...tipos.map((t) => valor.get(claveCelda(t, modelo)) ?? "")].join("\t"));
  }
  return `${lineas.join("\n")}\n`;
}

/** La consulta de la vista previa y del guardado; este último con la huella. */
export function consultaMatriz(usuarioId: string, huella?: string): string {
  const parametros = new URLSearchParams({ usuario_id: usuarioId, nombre: NOMBRE_GUARDADO });
  if (huella) parametros.set("huella", huella);
  return parametros.toString();
}

export interface Conflicto {
  tipo: string;
  modelo: string;
  /** El precio que se vio al cargar la matriz. */
  esperado: string | null;
  /** El precio vigente según la vista previa. */
  actual: string | null;
}

/**
 * Celdas que otro usuario cambió desde que se cargó la matriz: la vista
 * previa informa un precio anterior distinto del que se vio. Se ven solo las
 * celdas que la vista previa trae como cambio.
 */
export function conflictosDeVista(
  vista: Pick<VistaPreviaImportacion, "cambios">,
  cambios: readonly CambioCelda[],
): Conflicto[] {
  const propios = new Map(cambios.map((c) => [claveCelda(c.tipo, c.modelo), c]));
  const conflictos: Conflicto[] = [];
  for (const previsto of vista.cambios) {
    const propio = propios.get(claveCelda(previsto.tipo_reparacion_id, previsto.modelo_equipo_id));
    if (!propio) continue;
    const actual = normalizarPrecio(previsto.anterior);
    if (actual !== propio.anterior) {
      conflictos.push({ tipo: propio.tipo, modelo: propio.modelo, esperado: propio.anterior, actual });
    }
  }
  return conflictos;
}

// --- Selección, copiar y pegar -----------------------------------------------

export function rangoNormalizado(rango: Rango): Rango {
  return {
    desde: {
      fila: Math.min(rango.desde.fila, rango.hasta.fila),
      columna: Math.min(rango.desde.columna, rango.hasta.columna),
    },
    hasta: {
      fila: Math.max(rango.desde.fila, rango.hasta.fila),
      columna: Math.max(rango.desde.columna, rango.hasta.columna),
    },
  };
}

export function dentroDelRango(rango: Rango, posicion: Posicion): boolean {
  const { desde, hasta } = rangoNormalizado(rango);
  return (
    posicion.fila >= desde.fila &&
    posicion.fila <= hasta.fila &&
    posicion.columna >= desde.columna &&
    posicion.columna <= hasta.columna
  );
}

/** El texto copiado de una planilla (tabulaciones y saltos de línea). */
export function celdasDeTexto(texto: string): string[][] {
  const lineas = texto.replace(/\r\n?/g, "\n").split("\n");
  if (lineas.length > 1 && lineas[lineas.length - 1] === "") lineas.pop();
  return lineas.map((linea) => linea.split("\t"));
}

/** El rango como texto con tabulaciones, para pegarlo en una planilla. */
export function textoDeRango(
  rango: Rango,
  filas: readonly FilaPrecio[],
  columnas: readonly ColumnaPrecio[],
  valorDe: (columna: ColumnaPrecio, fila: FilaPrecio) => string,
): string {
  const { desde, hasta } = rangoNormalizado(rango);
  const lineas: string[] = [];
  for (let f = desde.fila; f <= hasta.fila && f < filas.length; f++) {
    const celdas: string[] = [];
    for (let c = desde.columna; c <= hasta.columna && c < columnas.length; c++) {
      celdas.push(valorDe(columnas[c], filas[f]));
    }
    lineas.push(celdas.join("\t"));
  }
  return lineas.join("\n");
}

export interface ResultadoPegado {
  ediciones: Record<string, string>;
  /** Celdas no editables (incompatibles o de modelos de baja). */
  omitidas: number;
  /** Valores que caían fuera de la matriz visible. */
  fuera: number;
}

/**
 * Pega las celdas desde la esquina superior izquierda del rango elegido,
 * sobre las filas y columnas visibles. Un solo valor con un rango de varias
 * celdas llena todo el rango (como en una planilla). Las celdas no
 * editables se saltean.
 */
export function pegarCeldas(
  valores: readonly (readonly string[])[],
  rango: Rango,
  filas: readonly FilaPrecio[],
  columnas: readonly ColumnaPrecio[],
): ResultadoPegado {
  const { desde, hasta } = rangoNormalizado(rango);
  const resultado: ResultadoPegado = { ediciones: {}, omitidas: 0, fuera: 0 };
  const poner = (f: number, c: number, texto: string) => {
    if (f >= filas.length || c >= columnas.length) {
      resultado.fuera += 1;
      return;
    }
    const fila = filas[f];
    const columna = columnas[c];
    if (!esEditable(estadoDeCelda(columna, fila))) {
      resultado.omitidas += 1;
      return;
    }
    resultado.ediciones[claveCelda(columna.id, fila.id)] = texto.trim();
  };
  const unico = valores.length === 1 && valores[0].length === 1;
  if (unico && (hasta.fila > desde.fila || hasta.columna > desde.columna)) {
    for (let f = desde.fila; f <= hasta.fila; f++) {
      for (let c = desde.columna; c <= hasta.columna; c++) poner(f, c, valores[0][0]);
    }
    return resultado;
  }
  valores.forEach((linea, df) => linea.forEach((texto, dc) => poner(desde.fila + df, desde.columna + dc, texto)));
  return resultado;
}

/** Resumen de la matriz: precios cargados, sin precio y no editables. */
export function resumenDeMatriz(filas: readonly FilaPrecio[], columnas: readonly ColumnaPrecio[]) {
  const cuenta: Record<EstadoCelda, number> = {
    CARGADO: 0,
    PENDIENTE: 0,
    INCOMPATIBLE: 0,
    MODELO_DE_BAJA: 0,
  };
  for (const fila of filas) for (const columna of columnas) cuenta[estadoDeCelda(columna, fila)] += 1;
  return cuenta;
}
