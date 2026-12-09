/**
 * Conciliación de inventario con el PDF del recuento: la lógica de la
 * pantalla, sin React (DEC-AJ-59 a 68; diseño en
 * docs/ajuste-inventario-pdf-discovery.md, §10.6 y §17).
 *
 * Nada de esto calcula la conciliación: diferencias, porcentajes,
 * indicadores, ausencias y excepciones vienen del backend. Acá solo se
 * filtra, se ordena, se rotula y se decide qué mostrar o pedir.
 *
 * Se prueba con `npm test` (node --test).
 */

import type {
  EstadoLinea,
  LineaConciliacion,
  ResumenConciliacion,
} from "../../api/conciliaciones.ts";

// --- Vistas rápidas, filtros y orden ----------------------------------------

export type VistaRapida =
  | "todos"
  | "diferencias"
  | "positivos"
  | "negativos"
  | "ausentes"
  | "sin_diferencia"
  | "excepciones"
  | "excluidas";

export const VISTAS_RAPIDAS: readonly [VistaRapida, string][] = [
  ["todos", "Todos"],
  ["diferencias", "Con diferencias aplicables"],
  ["positivos", "Ajustes positivos"],
  ["negativos", "Ajustes negativos"],
  ["ausentes", "Ausentes del PDF"],
  ["sin_diferencia", "Sin diferencias"],
  ["excepciones", "Excepciones"],
  ["excluidas", "Servicios excluidos"],
];

const tieneProducto = (linea: LineaConciliacion) => linea.producto_id !== null;

export function enVista(linea: LineaConciliacion, vista: VistaRapida): boolean {
  switch (vista) {
    case "todos":
      return true;
    case "diferencias":
      return (
        linea.estado === "AJUSTE_POSITIVO" || linea.estado === "AJUSTE_NEGATIVO"
      );
    case "positivos":
      return linea.estado === "AJUSTE_POSITIVO";
    case "negativos":
      return linea.estado === "AJUSTE_NEGATIVO";
    case "ausentes":
      // Un SKU repetido no tiene una fila propia, pero no está ausente.
      return tieneProducto(linea) && !linea.presente_en_archivo && linea.contada !== null;
    case "sin_diferencia":
      return linea.estado === "SIN_DIFERENCIA";
    case "excepciones":
      return linea.estado === "EXCEPCION";
    case "excluidas":
      return linea.estado === "EXCLUIDA";
  }
}

export function conteosPorVista(
  lineas: readonly LineaConciliacion[],
): Record<VistaRapida, number> {
  const conteos = Object.fromEntries(
    VISTAS_RAPIDAS.map(([vista]) => [vista, 0]),
  ) as Record<VistaRapida, number>;
  for (const linea of lineas) {
    for (const [vista] of VISTAS_RAPIDAS) {
      if (enVista(linea, vista)) conteos[vista] += 1;
    }
  }
  return conteos;
}

export interface FiltroLineas {
  texto?: string;
  clase?: string;
  categoria?: string;
  marca?: string;
}

function normalizar(texto: string): string {
  return texto
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .trim();
}

/** También busca en las filas del PDF que la pantalla juntó (P-40). */
export function filtrarLineas<L extends LineaConciliacion & { filasPdf?: LineaConciliacion[] }>(
  lineas: readonly L[],
  vista: VistaRapida,
  filtro: FiltroLineas = {},
): L[] {
  const texto = normalizar(filtro.texto ?? "");
  return lineas.filter((linea) => {
    if (!enVista(linea, vista)) return false;
    if (filtro.clase && linea.clase !== filtro.clase) return false;
    if (filtro.categoria && linea.categoria !== filtro.categoria) return false;
    if (filtro.marca && linea.marca_fabricante !== filtro.marca) return false;
    if (!texto) return true;
    return [
      linea.producto_codigo,
      linea.producto_nombre,
      linea.sku_archivo,
      linea.nombre_archivo,
      linea.exclusion_sku,
      ...(linea.filasPdf ?? []).flatMap((f) => [f.sku_archivo, f.nombre_archivo]),
    ].some((valor) => valor && normalizar(valor).includes(texto));
  });
}

export interface OpcionesFiltro {
  clases: string[];
  categorias: string[];
  marcas: string[];
}

export function opcionesDeFiltro(
  lineas: readonly LineaConciliacion[],
): OpcionesFiltro {
  const unicos = (valores: (string | null)[]) =>
    [...new Set(valores.filter((v): v is string => Boolean(v)))].sort((a, b) =>
      a.localeCompare(b, "es"),
    );
  return {
    clases: unicos(lineas.map((l) => l.clase)),
    categorias: unicos(lineas.map((l) => l.categoria)),
    marcas: unicos(lineas.map((l) => l.marca_fabricante)),
  };
}

export type ColumnaOrden =
  | "numero"
  | "sku"
  | "nombre"
  | "categoria"
  | "teorico"
  | "contada"
  | "posteriores"
  | "fisico"
  | "reservado"
  | "diferencia"
  | "diferencia_absoluta"
  | "porcentaje"
  | "ajuste"
  | "final"
  | "estado";

export interface Orden {
  columna: ColumnaOrden;
  ascendente: boolean;
}

export const ORDEN_INICIAL: Orden = { columna: "numero", ascendente: true };

function numero(valor: string | null): number | null {
  if (valor === null || valor === "") return null;
  const n = Number(valor);
  return Number.isFinite(n) ? n : null;
}

function valorDe(
  linea: LineaConciliacion,
  columna: ColumnaOrden,
): string | number | null {
  switch (columna) {
    case "numero":
      return linea.numero;
    case "sku":
      return linea.producto_codigo ?? linea.sku_archivo;
    case "nombre":
      return linea.producto_nombre ?? linea.nombre_archivo;
    case "categoria":
      return jerarquia(linea);
    case "teorico":
      return numero(linea.teorico_al_corte);
    case "contada":
      return numero(linea.contada);
    case "posteriores":
      return numero(linea.movimientos_posteriores);
    case "fisico":
      return numero(linea.fisico_antes);
    case "reservado":
      return numero(linea.reservado);
    case "diferencia":
      return numero(linea.diferencia);
    case "diferencia_absoluta": {
      const d = numero(linea.diferencia);
      return d === null ? null : Math.abs(d);
    }
    case "porcentaje": {
      // §9.1: |%| de mayor a menor; las diferencias sin porcentaje
      // (sin stock teórico) van primero entre las de mayor magnitud.
      const p = numero(linea.diferencia_porcentual);
      if (p !== null) return Math.abs(p);
      const d = numero(linea.diferencia);
      return d ? Number.POSITIVE_INFINITY : null;
    }
    case "ajuste":
      return linea.estado === "AJUSTE_POSITIVO" || linea.estado === "AJUSTE_NEGATIVO"
        ? numero(linea.diferencia)
        : null;
    case "final":
      // Lo que no se ajusta queda con su stock actual.
      return numero(linea.estado === "EXCEPCION" ? linea.fisico_antes : linea.fisico_despues);
    case "estado":
      return linea.estado;
  }
}

/** Ordena sin cambiar la lista original; los vacíos siempre al final. */
export function ordenarLineas<L extends LineaConciliacion>(
  lineas: readonly L[],
  orden: Orden,
): L[] {
  const signo = orden.ascendente ? 1 : -1;
  return [...lineas].sort((a, b) => {
    const va = valorDe(a, orden.columna);
    const vb = valorDe(b, orden.columna);
    if (va === null && vb === null) return a.numero - b.numero;
    if (va === null) return 1;
    if (vb === null) return -1;
    const comparacion =
      typeof va === "number" && typeof vb === "number"
        ? va - vb
        : String(va).localeCompare(String(vb), "es");
    return comparacion !== 0 ? signo * comparacion : a.numero - b.numero;
  });
}

export function cambiarOrden(actual: Orden, columna: ColumnaOrden): Orden {
  if (actual.columna === columna) {
    return { columna, ascendente: !actual.ascendente };
  }
  // Las magnitudes se miran primero de mayor a menor.
  const numericas: ColumnaOrden[] = [
    "diferencia",
    "ajuste",
    "diferencia_absoluta",
    "porcentaje",
  ];
  return { columna, ascendente: !numericas.includes(columna) };
}

// --- Rótulos de una línea --------------------------------------------------------

export function jerarquia(linea: LineaConciliacion): string | null {
  const partes = [linea.clase, linea.categoria, linea.subcategoria].filter(
    (p): p is string => Boolean(p),
  );
  return partes.length ? partes.join(" › ") : null;
}

export type Marca =
  | "CERO_INFORMADO"
  | "CERO_POR_AUSENCIA"
  | "EXCLUIDA"
  | "EXCEPCION"
  | "CREADO_DESPUES"
  | "INACTIVO"
  | "LOTE";

export const TEXTO_MARCA: Record<Marca, string> = {
  CERO_INFORMADO: "0 informado",
  CERO_POR_AUSENCIA: "0 por ausencia",
  EXCLUIDA: "SKU excluido",
  EXCEPCION: "Sin ajustar",
  CREADO_DESPUES: "Alta posterior al recuento",
  INACTIVO: "Inactivo",
  LOTE: "Por lote o serie",
};

export const AYUDA_MARCA: Record<Marca, string> = {
  CERO_INFORMADO: "El PDF dice 0 para este producto.",
  CERO_POR_AUSENCIA:
    "El producto no figura en el PDF: cuenta 0.",
  EXCLUIDA: "SKU de un servicio del registro de exclusiones: no se concilia.",
  EXCEPCION: "Tiene una excepción: no se ajusta y se resuelve después.",
  CREADO_DESPUES:
    "El producto se dio de alta después del recuento: su stock en ese momento era 0.",
  INACTIVO: "El producto está inactivo.",
  LOTE: "Producto controlado por lote o serie.",
};

export function marcasDe(linea: LineaConciliacion): Marca[] {
  const marcas: Marca[] = [];
  if (linea.estado === "EXCLUIDA") marcas.push("EXCLUIDA");
  // En excepción no se lleva a cero: la marca diría lo contrario.
  if (linea.cero_por_ausencia && linea.estado !== "EXCEPCION") marcas.push("CERO_POR_AUSENCIA");
  if (linea.cero_explicito) marcas.push("CERO_INFORMADO");
  if (linea.estado === "EXCEPCION") marcas.push("EXCEPCION");
  if (linea.creado_despues_del_corte) marcas.push("CREADO_DESPUES");
  if (linea.activo === false) marcas.push("INACTIVO");
  if (linea.control && linea.control !== "SIN_LOTE") marcas.push("LOTE");
  return marcas;
}

export const TEXTO_ESTADO: Record<EstadoLinea, string> = {
  SIN_DIFERENCIA: "Sin diferencia",
  AJUSTE_POSITIVO: "Ajuste +",
  AJUSTE_NEGATIVO: "Ajuste −",
  EXCLUIDA: "Excluida",
  EXCEPCION: "Excepción",
};

/** Productos que reciben un ajuste negativo por no figurar en el PDF. */
export function negativosPorAusencia(
  lineas: readonly LineaConciliacion[],
): LineaConciliacion[] {
  return lineas.filter(
    (l) => l.cero_por_ausencia && l.estado === "AJUSTE_NEGATIVO",
  );
}

// --- Excepciones -------------------------------------------------------------------

/** Las que impiden aplicar y las que solo dejan algo sin ajustar. */
export function separarExcepciones<T extends { bloqueante: boolean }>(
  excepciones: readonly T[],
): { bloqueantes: T[]; localizadas: T[] } {
  return {
    // Sin el dato (un backend anterior), se toma como bloqueante.
    bloqueantes: excepciones.filter((e) => e.bloqueante !== false),
    localizadas: excepciones.filter((e) => e.bloqueante === false),
  };
}

export interface DescripcionExcepcion {
  titulo: string;
  /** Qué significa, una vez para todos los casos del mismo motivo. */
  explicacion?: string;
  /** Dónde se resuelve, si es en otra pantalla. */
  resolver?: { texto: string; hash: string };
  /** Se puede excluir el SKU como servicio (desde esta pantalla). */
  excluible?: boolean;
  /** Hay reservas que mostrar (Órdenes relacionadas). */
  reservas?: boolean;
  /** Se resuelve corrigiendo la fecha del recuento. */
  fecha?: boolean;
}

const PRODUCTOS = { texto: "Ir a Configuración › Productos", hash: "#/configuracion/insumos" };

export function describirExcepcion(codigo: string): DescripcionExcepcion {
  switch (codigo) {
    case "SKU_DESCONOCIDO":
      return {
        titulo: "SKU sin producto en RMA",
        explicacion:
          "Figuran en el PDF, pero no son un producto ni un servicio excluido. No generan movimientos.",
        resolver: PRODUCTOS,
        excluible: true,
      };
    case "SKU_DUPLICADO":
      return {
        titulo: "SKU repetido en el PDF",
        explicacion:
          "Aparecen en más de una fila del PDF: no se sabe qué cantidad les corresponde.",
      };
    case "SKU_AMBIGUO":
      return {
        titulo: "SKU de más de un producto",
        explicacion:
          "El SKU del PDF coincide con más de un producto de RMA: no se sabe a cuál corresponde.",
        resolver: PRODUCTOS,
      };
    case "EXCLUSION_CON_PRODUCTO":
      return {
        titulo: "Excluido como servicio, pero es un producto",
        explicacion:
          "El SKU está en la lista de servicios excluidos y también es un producto de RMA.",
      };
    case "FISICO_FINAL_NEGATIVO":
      return {
        titulo: "Stock final negativo",
        explicacion:
          "Lo contado, con los movimientos posteriores al recuento, daría un stock menor que cero.",
        fecha: true,
      };
    case "FISICO_FINAL_BAJO_RESERVADO":
      return {
        titulo: "Stock final por debajo de lo reservado",
        explicacion:
          "Quedaría menos stock que el reservado para las Órdenes.",
        reservas: true,
      };
    case "PRODUCTO_INACTIVO_CON_DIFERENCIA":
      return {
        titulo: "Producto inactivo con diferencia",
        explicacion:
          "El producto está inactivo y el recuento cambiaría su stock.",
        resolver: PRODUCTOS,
      };
    case "REQUIERE_DETALLE_DE_LOTE":
      return {
        titulo: "Producto por lote o serie con diferencia",
        explicacion:
          "El PDF no informa lotes ni series: no se sabe cuáles ajustar.",
        resolver: { texto: "Ir a Inventario", hash: "#/inventario" },
      };
    case "AUSENTE_SIN_EVIDENCIA":
      return {
        titulo: "Ausente que podría ser otro SKU del PDF",
        explicacion:
          "No figuran en el PDF, pero podrían ser uno de sus SKU sin producto o repetidos. No se llevan a cero.",
        resolver: { texto: "Ir a Inventario", hash: "#/inventario" },
      };
    case "AJUSTE_MANUAL_POSTERIOR":
      return {
        titulo: "Ajustado a mano después del recuento",
        explicacion:
          "Ya se ajustaron a mano después del recuento: aplicar la diferencia podría corregirla dos veces.",
        resolver: { texto: "Ir a Inventario", hash: "#/inventario" },
      };
    case "ALTA_POSTERIOR_CON_STOCK":
      return {
        titulo: "Dado de alta y con stock después del recuento",
        explicacion:
          "Se contaron antes de existir en RMA y después recibieron stock: aplicarlo podría duplicarlo.",
        resolver: { texto: "Ir a Inventario", hash: "#/inventario" },
      };
    case "ARCHIVO_YA_APLICADO":
      return { titulo: "Archivo ya aplicado" };
    case "CORTE_NO_POSTERIOR":
      return { titulo: "Fecha anterior a la última conciliación", fecha: true };
    case "CORTE_FUTURO":
      return { titulo: "Fecha futura", fecha: true };
    case "CORTE_SIN_JUSTIFICACION":
      return { titulo: "Falta el motivo de la fecha", fecha: true };
    case "CARGA_INICIAL_SIN_REGISTRAR":
      return { titulo: "Carga inicial sin registrar" };
    case "SIN_COINCIDENCIAS":
      return { titulo: "Ningún SKU coincide con el inventario" };
    default:
      return { titulo: codigo };
  }
}

// --- Fecha efectiva (DEC-AJ-68) -------------------------------------------------

/** «2026-11-30T19:40:08» (hora del negocio) sin segundos de más. */
export function aCampoFecha(valor: string | null): string {
  if (!valor) return "";
  const coincide = valor.match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})(:\d{2})?/);
  if (!coincide) return "";
  return `${coincide[1]}T${coincide[2]}${coincide[3] ?? ":00"}`;
}

/**
 * La fecha a enviar: `null` si es la del PDF (el backend la toma de ahí).
 * Lo que valida es el backend; esto evita pedir un motivo de más.
 */
export function corteElegido(
  generadoEn: string | null,
  campo: string,
): string | null {
  const valor = aCampoFecha(campo);
  if (!valor) return null;
  return generadoEn && valor === aCampoFecha(generadoEn) ? null : valor;
}

/** Hace falta motivo: la fecha no es la del PDF, o el PDF no la tiene. */
export function requiereMotivo(generadoEn: string | null, campo: string): boolean {
  return !generadoEn || corteElegido(generadoEn, campo) !== null;
}

/** dd/mm/aaaa hh:mm:ss de una fecha del PDF, sin convertir zonas. */
export function fechaDelPdf(valor: string | null): string {
  const campo = aCampoFecha(valor);
  if (!campo) return "—";
  const [dia, hora] = campo.split("T");
  const [a, m, d] = dia.split("-");
  return `${d}/${m}/${a} ${hora}`;
}

const ZONA_NEGOCIO = "America/Argentina/Buenos_Aires";

/** Una fecha con zona (ISO) en la hora del negocio. */
export function fechaNegocio(iso: string | null): string {
  if (!iso) return "—";
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return iso;
  return fecha.toLocaleString("es-AR", {
    timeZone: ZONA_NEGOCIO,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  });
}

// --- Errores de la API ---------------------------------------------------------

export type AccionError =
  | "recalcular"
  | "reintentar_mismo_envio"
  | "reintentar_vista"
  | "reintentar_luego"
  | "indicar_fecha"
  | "ver_conciliacion"
  | "ninguna";

export interface ErrorInterpretado {
  titulo: string;
  accion: AccionError;
  /** El código de la conciliación existente, si el error la nombra. */
  conciliacion?: string;
}

/**
 * Qué decirle a la persona y qué ofrecerle según el código que devuelve el
 * backend. Nunca reintenta solo: `reintentar_mismo_envio` es un botón que
 * reenvía exactamente lo mismo (misma clave de idempotencia).
 */
export function interpretarError(
  codigo: string,
  status: number,
  mensaje = "",
  contexto: "vista" | "aplicar" | "consulta" = "aplicar",
): ErrorInterpretado {
  const conciliacion = mensaje.match(/CONC-\d{4,}/)?.[0];
  switch (codigo) {
    case "PLAN_CAMBIADO":
      return {
        titulo:
          "El inventario cambió desde la vista previa. No se aplicó nada: hay que recalcular la conciliación.",
        accion: "recalcular",
      };
    case "PLAN_NO_APLICABLE":
      return {
        titulo: "Hay algo que impide aplicar la conciliación. No se aplicó nada.",
        accion: "recalcular",
      };
    case "ARCHIVO_YA_APLICADO":
      return {
        titulo: "Este PDF ya se aplicó. No se aplicó nada de nuevo.",
        accion: conciliacion ? "ver_conciliacion" : "ninguna",
        conciliacion,
      };
    case "LECTOR_OCUPADO":
      return {
        titulo: "Hay otro PDF de recuento leyéndose. Probá de nuevo en unos segundos.",
        accion: contexto === "vista" ? "reintentar_vista" : "reintentar_luego",
      };
    case "DOCUMENTO_ALTERADO":
      return {
        titulo:
          "El PDF guardado no coincide con su huella. No se aplicó ni se entregó nada: avisá a Administración.",
        accion: "ninguna",
      };
    case "SIN_FECHA_DE_GENERACION":
      return {
        titulo: "El PDF no dice cuándo se generó: indicá la fecha efectiva del recuento y su motivo.",
        accion: "indicar_fecha",
      };
    case "CONFIRMACION_REQUERIDA":
      return {
        titulo: "Falta confirmar que el PDF es el recuento completo.",
        accion: "ninguna",
      };
    default:
      break;
  }
  if ((status === 0 || status >= 500) && contexto === "vista") {
    // La vista previa no modifica nada: no hay nada «incierto».
    return {
      titulo:
        "No se pudo calcular la vista previa (sin conexión o error del servidor). Reintentá: la vista previa no modifica nada.",
      accion: "reintentar_vista",
    };
  }
  if ((status === 0 || status >= 500) && contexto === "consulta") {
    return {
      titulo: mensaje || "No se pudo completar la consulta. Probá de nuevo.",
      accion: "ninguna",
    };
  }
  if (status === 0 || status >= 500) {
    // Resultado incierto: el reenvío lleva la misma clave y el backend
    // devuelve lo confirmado o lo ejecuta una sola vez.
    return {
      titulo:
        status === 0
          ? "Se perdió la conexión: no sabemos si se aplicó. Reintentá: el reintento no duplica nada."
          : "El servidor no pudo completar la operación. Reintentá: el reintento no duplica nada.",
      accion: "reintentar_mismo_envio",
    };
  }
  return { titulo: mensaje || "La operación no se pudo completar.", accion: "ninguna" };
}

// --- Historial ----------------------------------------------------------------------

export function esCargaInicial(r: Pick<ResumenConciliacion, "fuente" | "codigo">): boolean {
  return r.fuente === "CARGA_INICIAL" || r.codigo === "CONC-0000";
}

/**
 * La exactitud que se muestra en el historial. CONC-0000 registra la carga
 * inicial: su coincidencia es por construcción y no mide la exactitud de la
 * operación, así que no se muestra como tal.
 */
export function exactitudMostrable(r: ResumenConciliacion): string | null {
  if (esCargaInicial(r)) return null;
  return r.indicadores?.exactitud_por_producto ?? null;
}

// --- Formato ----------------------------------------------------------------------------

/** Un decimal del backend ("12", "-3.5") en es-AR, sin redondear. */
export function cantidadTexto(valor: string | number | null | undefined): string {
  if (valor === null || valor === undefined || valor === "") return "—";
  const n = Number(valor);
  if (!Number.isFinite(n)) return String(valor);
  return n.toLocaleString("es-AR", { maximumFractionDigits: 3 });
}

/** Una diferencia con signo explícito. */
export function diferenciaTexto(valor: string | null): string {
  const n = numero(valor);
  if (n === null) return "—";
  if (n > 0) return `+${cantidadTexto(n)}`;
  return n < 0 ? `−${cantidadTexto(-n)}` : cantidadTexto(n);
}

/** Unidades con signo para los totales: «+3», «−9», «0» (sin «−0»). */
export function unidadesConSigno(valor: string | null, signo: "+" | "−"): string {
  const n = Number(valor ?? 0);
  if (!Number.isFinite(n) || n === 0) return "0";
  return `${signo}${cantidadTexto(Math.abs(n))}`;
}

/** Un porcentaje del backend ("33.33") como «33,33 %». */
export function porcentajeTexto(valor: string | null | undefined): string {
  if (valor === null || valor === undefined) return "—";
  const n = Number(valor);
  if (!Number.isFinite(n)) return "—";
  return `${n.toLocaleString("es-AR", { maximumFractionDigits: 2 })} %`;
}
