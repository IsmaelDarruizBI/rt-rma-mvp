/**
 * Cómo se presenta una conciliación (P-40), sin React: qué se cuenta, cómo
 * se agrupa y qué se rotula. No calcula el plan ni los indicadores: parte
 * de las líneas y los indicadores del backend, en la vista previa y en el
 * historial.
 *
 * La unidad de lo pendiente es la IDENTIDAD: un producto, o un SKU del PDF
 * sin producto. Un SKU repetido son varias líneas del plan y una sola
 * identidad; un producto con dos motivos, también. Todos los conteos
 * principales son de identidades.
 *
 * Se prueba con `npm test` (node --test).
 */

import type { ExcepcionPlan, Indicadores, LineaConciliacion } from "../../api/conciliaciones.ts";
import { cantidadTexto, diferenciaTexto, porcentajeTexto, unidadesConSigno } from "./conciliacion.ts";

// --- Una línea por identidad ---------------------------------------------------

/** Una línea de la pantalla, con las filas del PDF que no se pudieron asignar. */
export interface LineaVista extends LineaConciliacion {
  filasPdf: LineaConciliacion[];
}

/** Como compara los SKU el backend (`clave_sku`). */
export const claveSku = (sku: string | null) => (sku ?? "").trim().toLowerCase();

const esFilaPendiente = (l: LineaConciliacion) => l.estado === "EXCEPCION" && l.producto_id === null;

/**
 * Las filas pendientes del PDF se juntan con el producto en excepción que
 * nombran (SKU repetido o ambiguo) o, si no hay, en una sola línea por SKU.
 * El resto queda igual. Ningún dato se pierde: las filas van en `filasPdf`.
 */
export function consolidarLineas(lineas: readonly LineaConciliacion[]): LineaVista[] {
  const productos = new Map<string, LineaVista[]>();
  const vistas = new Map<LineaConciliacion, LineaVista>();
  for (const l of lineas) {
    if (esFilaPendiente(l)) continue;
    const vista: LineaVista = { ...l, filasPdf: [] };
    vistas.set(l, vista);
    if (l.estado === "EXCEPCION") {
      const clave = claveSku(l.producto_codigo);
      productos.set(clave, [...(productos.get(clave) ?? []), vista]);
    }
  }
  const porSku = new Map<string, LineaVista>();
  const salida: LineaVista[] = [];
  for (const l of lineas) {
    const propia = vistas.get(l);
    if (propia) {
      salida.push(propia);
      continue;
    }
    const clave = claveSku(l.sku_archivo);
    const destinos = productos.get(clave);
    const misma = porSku.get(clave);
    if (destinos) {
      for (const destino of destinos) destino.filasPdf.push(l);
    } else if (misma) {
      misma.filasPdf.push(l);
      // Dos filas: no hay una cantidad (no es la de la primera ni la suma).
      misma.contada = null;
      const codigos = [...(misma.excepciones ?? [])];
      const motivos = [...(misma.motivos ?? [])];
      (l.excepciones ?? []).forEach((codigo, i) => {
        if (codigos.includes(codigo)) return;
        codigos.push(codigo);
        motivos.push(l.motivos?.[i] ?? "");
      });
      misma.excepciones = codigos;
      misma.motivos = motivos;
    } else {
      const nueva: LineaVista = { ...l, filasPdf: [l] };
      porSku.set(clave, nueva);
      salida.push(nueva);
    }
  }
  return salida;
}

// --- Lo pendiente ----------------------------------------------------------------

export interface Pendientes {
  /** Productos y SKU únicos: el conteo principal. */
  identidades: number;
  productos: number;
  /** SKU del PDF sin producto. */
  skus: number;
  /** Líneas del plan en excepción (un SKU repetido son varias). */
  lineas: number;
  /** Motivos: uno por cada par identidad y motivo. */
  motivos: number;
}

export function contarPendientes(lineas: readonly LineaVista[]): Pendientes {
  const enExcepcion = lineas.filter((l) => l.estado === "EXCEPCION");
  const productos = enExcepcion.filter((l) => l.producto_id !== null).length;
  // Con un SKU ambiguo, la misma fila está en varios productos.
  const filas = new Set(enExcepcion.flatMap((l) => l.filasPdf.map((f) => f.numero)));
  return {
    identidades: enExcepcion.length,
    productos,
    skus: enExcepcion.length - productos,
    lineas: productos + filas.size,
    motivos: enExcepcion.reduce((n, l) => n + (l.excepciones?.length ?? 0), 0),
  };
}

export function plural(n: number, uno: string, varios: string): string {
  return `${cantidadTexto(n)} ${n === 1 ? uno : varios}`;
}

/** «8 productos y 19 SKU», o null si no hay nada pendiente. */
export function textoIdentidades(p: Pick<Pendientes, "productos" | "skus">): string | null {
  const partes = [
    p.productos ? plural(p.productos, "producto", "productos") : null,
    p.skus ? `${cantidadTexto(p.skus)} SKU` : null,
  ].filter((t): t is string => t !== null);
  return partes.length ? partes.join(" y ") : null;
}

export interface GrupoExcepcion {
  codigo: string;
  items: LineaVista[];
  productos: number;
  skus: number;
}

/** Un grupo por motivo; una identidad con dos motivos está en los dos. */
export function agruparPorMotivo(lineas: readonly LineaVista[]): GrupoExcepcion[] {
  const grupos = new Map<string, LineaVista[]>();
  for (const l of lineas) {
    if (l.estado !== "EXCEPCION") continue;
    for (const codigo of l.excepciones ?? []) {
      grupos.set(codigo, [...(grupos.get(codigo) ?? []), l]);
    }
  }
  return [...grupos]
    .map(([codigo, items]) => {
      const productos = items.filter((l) => l.producto_id !== null).length;
      return { codigo, items, productos, skus: items.length - productos };
    })
    .sort((a, b) => b.items.length - a.items.length || a.codigo.localeCompare(b.codigo));
}

/** Las excepciones del plan que ninguna línea muestra: hoy no hay, y no se pierden. */
export function excepcionesSinLinea(
  lineas: readonly LineaVista[],
  excepciones: readonly ExcepcionPlan[],
): ExcepcionPlan[] {
  const grupos = agruparPorMotivo(lineas);
  return excepciones.filter((e) => {
    if (e.bloqueante) return false;
    const items = grupos.find((g) => g.codigo === e.codigo)?.items ?? [];
    return !items.some((l) =>
      [l, ...l.filasPdf].some(
        (x) =>
          (e.producto !== null && (x.producto_id === e.producto || x.producto_codigo === e.producto)) ||
          (e.fila !== null && x.fila_archivo === e.fila) ||
          (e.sku !== null && [x.sku_archivo, x.producto_codigo].some((s) => s && claveSku(s) === claveSku(e.sku))),
      ),
    );
  });
}

/** El mensaje del backend para ese motivo de la línea. */
export function mensajeDelMotivo(linea: LineaConciliacion, codigo: string): string | null {
  const i = (linea.excepciones ?? []).indexOf(codigo);
  return i < 0 ? null : linea.motivos?.[i] || null;
}

// --- Estado general ----------------------------------------------------------------

export type EstadoGeneral = "aplicable" | "con_excepciones" | "no_aplicable";

export function estadoGeneral(aplicable: boolean, pendientes: number): EstadoGeneral {
  if (!aplicable) return "no_aplicable";
  return pendientes > 0 ? "con_excepciones" : "aplicable";
}

export const TEXTO_ESTADO_GENERAL: Record<EstadoGeneral, { titulo: string; detalle: string }> = {
  aplicable: { titulo: "Aplicable", detalle: "Se puede aplicar a todo el inventario." },
  con_excepciones: {
    titulo: "Aplicable con excepciones",
    detalle: "Se puede aplicar. Lo pendiente no se ajusta y se resuelve después.",
  },
  no_aplicable: {
    titulo: "No aplicable",
    detalle: "No se puede aplicar nada hasta resolver lo siguiente:",
  },
};

// --- Cantidades de una línea -----------------------------------------------------------

/** El movimiento que genera la línea; null si no genera ninguno. */
export function ajusteDe(linea: LineaConciliacion): string | null {
  return linea.estado === "AJUSTE_POSITIVO" || linea.estado === "AJUSTE_NEGATIVO" ? linea.diferencia : null;
}

/** El stock que queda: el del motor o, si no se ajusta, el actual. */
export function stockResultante(linea: LineaConciliacion): string | null {
  if (linea.producto_id === null) return null;
  return linea.estado === "EXCEPCION" ? linea.fisico_antes : linea.fisico_despues;
}

export function textoAjuste(linea: LineaConciliacion, historico = false): string {
  const ajuste = ajusteDe(linea);
  if (ajuste !== null) return diferenciaTexto(ajuste);
  if (linea.estado === "EXCEPCION") return historico ? "No se ajustó" : "No se ajusta";
  if (linea.estado === "EXCLUIDA") return "No se concilia";
  return "Sin ajuste";
}

/**
 * Lo contado. No figurar en el PDF no es lo mismo que figurar con 0, y un
 * SKU repetido no tiene una cantidad.
 */
export function textoContado(linea: LineaVista): string {
  if (linea.filasPdf.length > 0 && linea.contada === null) {
    return linea.filasPdf.map((f) => cantidadTexto(f.contada)).join(" y ");
  }
  if (linea.producto_id !== null && !linea.presente_en_archivo && linea.filasPdf.length === 0) {
    return "No figura";
  }
  return cantidadTexto(linea.contada);
}

// --- Stock que queda en cero -----------------------------------------------------------

export interface ProductosEnCero {
  /** Con 0 en el PDF. */
  informados: LineaConciliacion[];
  /** No figuran en el PDF. */
  ausentes: LineaConciliacion[];
  /** Contados con unidades que se consumieron después del recuento. */
  consumidos: LineaConciliacion[];
  total: number;
  /** No figuran, y no se llevan a cero: son excepciones. */
  protegidos: LineaConciliacion[];
}

/** Los productos que un ajuste de esta conciliación deja en cero. */
export function productosEnCero(lineas: readonly LineaConciliacion[]): ProductosEnCero {
  const enCero = lineas.filter(
    (l) => ajusteDe(l) !== null && l.fisico_despues !== null && Number(l.fisico_despues) === 0,
  );
  const informados = enCero.filter((l) => l.cero_explicito);
  const ausentes = enCero.filter((l) => l.cero_por_ausencia);
  return {
    informados,
    ausentes,
    consumidos: enCero.filter((l) => !l.cero_explicito && !l.cero_por_ausencia),
    total: enCero.length,
    protegidos: lineas.filter((l) => l.estado === "EXCEPCION" && l.producto_id !== null && l.cero_por_ausencia),
  };
}

/** «3 con 0 en el PDF y 4 que no figuran». */
export function textoEnCero(c: ProductosEnCero): string {
  const partes = [
    c.informados.length ? `${c.informados.length} con 0 en el PDF` : null,
    c.ausentes.length ? plural(c.ausentes.length, "que no figura en el PDF", "que no figuran en el PDF") : null,
    c.consumidos.length ? `${c.consumidos.length} por consumos posteriores al recuento` : null,
  ].filter((t): t is string => t !== null);
  return partes.length > 1 ? `${partes.slice(0, -1).join(", ")} y ${partes[partes.length - 1]}` : (partes[0] ?? "");
}

// --- Resumen y confirmación --------------------------------------------------------------

/**
 * Todos los productos conciliados sin diferencia: los que cuentan para la
 * exactitud y los que no tienen stock ni recuento.
 */
export function sinDiferenciasTotales(i: Indicadores): number {
  return i.productos_conciliados - i.productos_con_diferencias;
}

export function textoBotonAplicar(ajustes: number): string {
  if (ajustes === 0) return "Registrar la conciliación sin ajustes";
  return `Aplicar ${plural(ajustes, "ajuste", "ajustes")}`;
}

export interface FilaAnalitica {
  titulo: string;
  valor: string;
  explicacion: string;
}

/** Los indicadores del backend con su denominador en palabras. */
export function indicadoresAnaliticos(i: Indicadores, cargaInicial = false): FilaAnalitica[] {
  const u = (valor: string | null | undefined) => cantidadTexto(valor ?? "0");
  const filas: FilaAnalitica[] = [
    {
      titulo: "Exactitud por producto",
      valor: porcentajeTexto(i.exactitud_por_producto),
      explicacion: `${i.productos_sin_diferencias} de ${plural(i.productos_relevantes, "producto", "productos")} conciliados con stock o contados coincidieron con el sistema.`,
    },
    {
      titulo: "Exactitud en unidades",
      valor: porcentajeTexto(i.exactitud_en_unidades),
      explicacion: `${u(i.diferencia_absoluta)} unidades de diferencia sobre ${u(i.unidades_teoricas)} que esperaba el sistema.`,
    },
    {
      titulo: "Cobertura por producto",
      valor: porcentajeTexto(i.cobertura_por_producto),
      explicacion: `${plural(i.productos_relevantes, "producto conciliado", "productos conciliados")} con stock o contados, sobre esos más los pendientes con stock o contados y los SKU sin producto.`,
    },
    {
      titulo: "Cobertura en unidades",
      valor: porcentajeTexto(i.cobertura_en_unidades),
      explicacion: `Unidades conciliadas, sobre esas más ${u(i.unidades_pendientes)} en filas pendientes del PDF y ${u(i.unidades_en_excepcion)} en productos pendientes.`,
    },
    {
      titulo: "Exactitud considerando excepciones",
      valor: porcentajeTexto(i.exactitud_minima),
      explicacion: `Los mismos ${i.productos_sin_diferencias} que coincidieron, contando todo lo pendiente como incorrecto.`,
    },
    {
      titulo: "Diferencia neta",
      valor: diferenciaTexto(i.diferencia_neta),
      explicacion: "Unidades incorporadas menos descontadas.",
    },
    {
      titulo: "Diferencia absoluta",
      valor: u(i.diferencia_absoluta),
      explicacion: `Unidades incorporadas más descontadas (${unidadesConSigno(i.unidades_ajuste_positivo, "+")} y ${unidadesConSigno(i.unidades_ajuste_negativo, "−")}).`,
    },
    {
      titulo: "Servicios excluidos",
      valor: String(i.filas_excluidas),
      explicacion: `Filas del PDF que no son inventario (${u(i.unidades_excluidas)} unidades): no se concilian.`,
    },
  ];
  // CONC-0000: la coincidencia es por construcción, no mide nada.
  if (cargaInicial) {
    return [
      {
        titulo: "Unidades no incorporadas",
        valor: u(i.unidades_pendientes),
        explicacion: "De los SKU del PDF que no tenían un producto.",
      },
      ...filas.filter((f) => f.titulo === "Servicios excluidos"),
    ];
  }
  // Las conciliaciones anteriores a las excepciones no tienen estos datos.
  const sinCobertura = ["Cobertura por producto", "Cobertura en unidades", "Exactitud considerando excepciones"];
  return i.cobertura_por_producto === undefined ? filas.filter((f) => !sinCobertura.includes(f.titulo)) : filas;
}
