/**
 * REQ020 (DEC-AJ-92): vista global de los movimientos de inventario y de
 * los cambios del catálogo. Sin dependencias del DOM: se prueba con
 * `npm test`. No calcula stock ni inventa valores: muestra lo registrado.
 */

import type { CambioConfiguracion } from "../../api/configuracion";
import type { MovimientoInventario, TipoMovimientoInsumo } from "../../types/api";

export const ETIQUETA_TIPO_MOVIMIENTO: Record<TipoMovimientoInsumo, string> = {
  RESERVA: "Reserva",
  CONSUMO: "Consumo",
  LIBERACION_RESERVA: "Liberación de reserva",
  DEVOLUCION: "Devolución",
  INGRESO: "Ingreso",
  AJUSTE_POSITIVO: "Ajuste +",
  AJUSTE_NEGATIVO: "Ajuste −",
  DESPERDICIO: "Desperdicio",
  CONSUMO_POR_CORRECCION: "Consumo por corrección",
};

export type PeriodoPredefinido = "7" | "30" | "90" | "personalizado";

/**
 * Zona con la que se interpretan los días de los filtros (PO, 15/12/2026),
 * cualquiera sea la del navegador. Coincide con la del backend (UTC−3).
 */
export const ZONA_FILTROS = "America/Argentina/Cordoba";

const FORMATO_DIA = new Intl.DateTimeFormat("en-CA", {
  timeZone: ZONA_FILTROS,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** Día `AAAA-MM-DD` de un instante en la zona de los filtros. */
export function diaIso(fecha: Date): string {
  const partes = Object.fromEntries(FORMATO_DIA.formatToParts(fecha).map((p) => [p.type, p.value]));
  return `${partes.year}-${partes.month}-${partes.day}`;
}

/** Un día `AAAA-MM-DD` corrido `dias` días (calendario, sin horas). */
function correrDia(dia: string, dias: number): string {
  const [anio, mes, d] = dia.split("-").map(Number);
  const fecha = new Date(Date.UTC(anio, mes - 1, d + dias));
  return fecha.toISOString().slice(0, 10);
}

/**
 * El período a consultar: los últimos N días contando hoy (el día de
 * `ahora` en la zona de los filtros), o el rango elegido. Un rango
 * invertido se ordena; un extremo vacío queda abierto.
 */
export function periodoConsultado(
  periodo: PeriodoPredefinido,
  ahora: Date,
  personalizado: { desde: string; hasta: string } = { desde: "", hasta: "" },
): { desde: string | null; hasta: string | null } {
  if (periodo !== "personalizado") {
    const hoy = diaIso(ahora);
    return { desde: correrDia(hoy, -(Number(periodo) - 1)), hasta: hoy };
  }
  const desde = personalizado.desde || null;
  const hasta = personalizado.hasta || null;
  if (desde && hasta && desde > hasta) return { desde: hasta, hasta: desde };
  return { desde, hasta };
}

/** Del más reciente al más antiguo (como se lee una auditoría) o al revés. */
export function ordenarMovimientos(
  movimientos: MovimientoInventario[],
  recientesPrimero: boolean,
): MovimientoInventario[] {
  // Por instante (no por texto): admite fechas con distinto desfase horario.
  const copia = [...movimientos].sort((a, b) => Date.parse(a.fecha) - Date.parse(b.fecha));
  return recientesPrimero ? copia.reverse() : copia;
}

/** Los filtros de la vista, también aplicados en el navegador. */
export interface FiltrosVista {
  insumoId?: string | null;
  tipo?: TipoMovimientoInsumo | null;
  usuarioId?: string | null;
  desde: string | null;
  hasta: string | null;
}

function enPeriodo(fecha: string, desde: string | null, hasta: string | null): boolean {
  const dia = diaIso(new Date(fecha));
  return (desde === null || dia >= desde) && (hasta === null || dia <= hasta);
}

/**
 * Vuelve a aplicar los filtros a lo que respondió el backend: con un
 * backend anterior a REQ020 (que ignora usuario y período) la vista no
 * muestra como filtrado lo que no lo está.
 */
export function filtrarMovimientos(
  movimientos: MovimientoInventario[],
  filtros: FiltrosVista,
): MovimientoInventario[] {
  return movimientos.filter(
    (m) =>
      (!filtros.insumoId || m.insumo_id === filtros.insumoId) &&
      (!filtros.tipo || m.tipo === filtros.tipo) &&
      (!filtros.usuarioId || m.usuario_id === filtros.usuarioId) &&
      enPeriodo(m.fecha, filtros.desde, filtros.hasta),
  );
}

export function filtrarCambios(
  cambios: CambioConfiguracion[],
  filtros: FiltrosVista,
): CambioConfiguracion[] {
  return cambios.filter(
    (c) =>
      (!filtros.usuarioId || c.usuario_id === filtros.usuarioId) &&
      enPeriodo(c.fecha, filtros.desde, filtros.hasta),
  );
}

/** Cantidad con su signo según el efecto sobre el stock físico. */
export function cantidadConSigno(movimiento: Pick<MovimientoInventario, "tipo" | "cantidad">): string {
  const salida =
    movimiento.tipo === "CONSUMO" ||
    movimiento.tipo === "CONSUMO_POR_CORRECCION" ||
    movimiento.tipo === "AJUSTE_NEGATIVO" ||
    movimiento.tipo === "DESPERDICIO";
  const entrada =
    movimiento.tipo === "INGRESO" ||
    movimiento.tipo === "AJUSTE_POSITIVO" ||
    movimiento.tipo === "DEVOLUCION";
  if (salida) return `−${movimiento.cantidad}`;
  if (entrada) return `+${movimiento.cantidad}`;
  // Reservas y liberaciones no mueven el físico.
  return movimiento.cantidad;
}

/** Stock anterior → posterior, solo si se registró (los consumos no lo guardaban). */
export function textoStock(
  movimiento: Pick<MovimientoInventario, "stock_anterior" | "stock_resultante">,
): string {
  if (movimiento.stock_anterior === null || movimiento.stock_resultante === null) {
    return "No registrado";
  }
  return `${movimiento.stock_anterior} → ${movimiento.stock_resultante}`;
}

/** La operación de origen: la Orden (con su trabajo) o el ingreso/ajuste manual. */
export function origenDelMovimiento(movimiento: MovimientoInventario): {
  texto: string;
  ordenId: string | null;
} {
  if (movimiento.orden_id) {
    const trabajo = movimiento.detalle_id ? ` · ${movimiento.detalle_id}` : "";
    return { texto: `${movimiento.orden_id}${trabajo}`, ordenId: movimiento.orden_id };
  }
  const referencia = movimiento.referencia ? ` · ref. ${movimiento.referencia}` : "";
  return { texto: `Inventario${referencia}`, ordenId: null };
}

export const ETIQUETA_ENTIDAD_CATALOGO: Record<string, string> = {
  INSUMO: "Producto",
  CATEGORIA_INSUMO: "Categoría",
  FABRICANTE_REPUESTO: "Marca",
};

/**
 * Nombre de cada campo auditado (PO, 15/12/2026: el precio es el de venta,
 * distinto de los costos de compra, que se consultan en Compras). Un campo
 * sin nombre se muestra con su código.
 */
export const ETIQUETA_CAMPO_CATALOGO: Record<string, string> = {
  codigo: "Código",
  nombre: "Nombre",
  unidad: "Unidad",
  activo: "Vigente",
  control: "Control por lote o serie",
  precio: "Precio de venta",
  stock_minimo: "Stock mínimo",
  categoria: "Categoría",
  fabricante: "Marca",
  variante: "Variante",
  codigo_fabricante: "Código del fabricante",
  compatibilidad: "Compatibilidad",
  clase: "Clase",
  marca_equipo: "Marca del equipo",
  compatibilidad_pendiente: "Compatibilidad pendiente",
};

/** Los campos que identifican el dato: sin valor anterior, es un alta. */
const CAMPOS_DE_ALTA = new Set(["codigo", "nombre"]);

/**
 * «Alta» si el campo que identifica el dato (código o nombre) no tenía
 * valor; completar un campo vacío (stock mínimo, compatibilidad…) es una
 * modificación.
 */
export function claseDeCambio(
  cambio: Pick<CambioConfiguracion, "campo" | "valor_anterior">,
): "Alta" | "Modificación" {
  return CAMPOS_DE_ALTA.has(cambio.campo) && cambio.valor_anterior === null ? "Alta" : "Modificación";
}

/**
 * Agrupa los cambios campo a campo de una misma operación (misma entidad,
 * clave, usuario y fecha): una fila por alta o modificación.
 */
export interface OperacionCatalogo {
  entidad: string;
  clave: string;
  usuarioId: string;
  fecha: string;
  clase: "Alta" | "Modificación";
  cambios: CambioConfiguracion[];
}

export function agruparCambios(cambios: CambioConfiguracion[]): OperacionCatalogo[] {
  const grupos = new Map<string, OperacionCatalogo>();
  for (const cambio of cambios) {
    const llave = `${cambio.entidad}|${cambio.clave}|${cambio.usuario_id}|${cambio.fecha}`;
    const grupo = grupos.get(llave);
    if (grupo) {
      grupo.cambios.push(cambio);
      if (claseDeCambio(cambio) === "Alta") grupo.clase = "Alta";
    } else {
      grupos.set(llave, {
        entidad: cambio.entidad,
        clave: cambio.clave,
        usuarioId: cambio.usuario_id,
        fecha: cambio.fecha,
        clase: claseDeCambio(cambio),
        cambios: [cambio],
      });
    }
  }
  return [...grupos.values()];
}
