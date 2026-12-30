/**
 * REQ023 (DEC-AJ-99): edición administrativa de una Orden entregada.
 *
 * Reglas de presentación, sin React: quién ve «Editar Orden», cómo se
 * describe cada corrección preparada y cada cambio guardado, y cuándo un
 * documento emitido quedó desactualizado (16.10). La edición la valida el
 * backend: acá solo se arma la lista de operaciones y se muestra.
 */

import { puede } from "../../lib/roles.ts";
import type {
  CambioEdicion,
  DocumentoResumen,
  EdicionAdministrativa,
  OperacionEdicion,
  Orden,
  Usuario,
} from "../../types/api.ts";

/** Roles predeterminados del permiso (configurable desde Configuración). */
export const ROLES_EDICION = ["ADMINISTRADOR", "RECEPCION"] as const;

export function puedeEditarEntregada(
  orden: Pick<Orden, "edicion_administrativa_disponible" | "version_edicion">,
  actor: Usuario | null,
): boolean {
  return (
    orden.edicion_administrativa_disponible === true &&
    Boolean(orden.version_edicion) &&
    puede(actor, "ORDEN_ENTREGADA_EDITAR", ROLES_EDICION)
  );
}

export const NOMBRES_OPERACION: Record<string, string> = {
  EDITAR_CLIENTE: "Datos del cliente",
  EDITAR_EQUIPO: "Datos del equipo",
  REGISTRAR_IMEI: "IMEI",
  CORREGIR_INGRESO: "Datos del ingreso",
  AGREGAR_NOTA_RECEPCION: "Nota de recepción",
  CORREGIR_CHECKIN: "Check-in",
  MODIFICAR_PRECIO: "Precio de un trabajo",
  REGISTRAR_TRABAJO_REALIZADO: "Trabajo realizado sin registrar",
  ANULAR_TRABAJO: "Anular un trabajo",
  CORREGIR_EJECUCION: "Información de una ejecución",
  DEVOLVER_REPUESTO: "Devolver un repuesto al stock",
  REGISTRAR_REPUESTO: "Repuesto usado sin registrar",
  REGISTRAR_PAGO: "Registrar un pago",
  ANULAR_PAGO: "Anular un pago",
  DEVOLVER_DINERO: "Devolver dinero",
  APLICAR_AJUSTE: "Descuento o cortesía",
  REVERTIR_AJUSTE: "Revertir un ajuste comercial",
  CORREGIR_AJUSTE: "Corregir un ajuste comercial",
  AJUSTAR_GARANTIA_ORDEN: "Garantía de la Orden",
  AJUSTAR_GARANTIA_TRABAJO: "Garantía de un trabajo",
  MARCAR_INDICADOR_GARANTIA: "Indicador «Es una garantía»",
  CORREGIR_ENTREGA: "Datos de la entrega",
  REEMITIR_COMPROBANTE_ENTREGA: "Nueva versión del comprobante de entrega",
  REEMITIR_ORDEN_RECEPCION: "Nueva versión de la Orden de Recepción",
  RESUMEN: "Resumen",
};

const NOMBRES_ENTIDAD: Record<string, string> = {
  CLIENTE: "Cliente",
  EQUIPO: "Equipo",
  RECEPCION: "Ingreso",
  TRABAJO: "Trabajo",
  PAGO: "Pago",
  DEVOLUCION_DINERO: "Devolución de dinero",
  AJUSTE: "Ajuste comercial",
  MOVIMIENTO_INSUMO: "Repuesto",
  GARANTIA: "Garantía",
  ENTREGA: "Entrega",
  EJECUCION: "Ejecución",
  DOCUMENTO: "Documento",
  ORDEN: "Orden",
  INDICADOR_GARANTIA: "Indicador",
};

const NOMBRES_CAMPO: Record<string, string> = {
  nombre_apellido: "nombre y apellido",
  telefono: "teléfono",
  email: "email",
  dni: "documento",
  falla_reportada: "falla declarada",
  estado_fisico: "estado físico",
  observaciones: "observaciones",
  checkin: "check-in",
  resultado_checkin: "resultado del check-in",
  notas: "notas",
  estado: "estado",
  precio: "precio",
  garantia_dias: "garantía (días)",
  descripcion: "descripción",
  monto: "importe",
  metodo: "medio",
  anulado: "anulado",
  importe: "importe",
  revertido: "revertido",
  dias: "días",
  fecha_efectiva: "fecha efectiva",
  recibido_por: "retiró",
  telefono_receptor: "teléfono de quien retiró",
  total: "total",
  saldo: "saldo",
  credito_a_favor: "crédito a favor",
  es_garantia: "es una garantía",
  CONSUMO_POR_CORRECCION: "consumo por corrección",
  version: "versión",
  DEVOLUCION: "devolución al stock",
  // T-05: datos de una ejecución.
  usuario_id: "técnico",
  inicio: "inicio",
  fin: "fin",
};

function valor(texto: string | null): string {
  if (texto === null || texto === "") return "(vacío)";
  if (texto === "True") return "sí";
  if (texto === "False") return "no";
  return texto;
}

/** «Cliente · teléfono: 341… → 351…». */
export function textoCambio(cambio: CambioEdicion): string {
  const entidad = NOMBRES_ENTIDAD[cambio.entidad] ?? cambio.entidad;
  const sujeto = cambio.entidad_id ? `${entidad} ${cambio.entidad_id}` : entidad;
  const campo = NOMBRES_CAMPO[cambio.campo] ?? cambio.campo;
  if (cambio.anterior === null) {
    return `${sujeto} · ${campo}: ${valor(cambio.nuevo)} (nuevo)`;
  }
  return `${sujeto} · ${campo}: ${valor(cambio.anterior)} → ${valor(cambio.nuevo)}`;
}

/** Cómo se lista una corrección preparada, antes de guardarla. */
export function textoOperacion(operacion: OperacionEdicion): string {
  const nombre = NOMBRES_OPERACION[operacion.tipo] ?? operacion.tipo;
  const d = operacion.datos;
  const detalle = [
    d.detalle_id,
    d.pago_id,
    d.consumo_id,
    d.tipo_reparacion_id,
    d.insumo_id,
    d.monto !== undefined ? `$ ${String(d.monto)}` : undefined,
    d.precio !== undefined ? `$ ${String(d.precio)}` : undefined,
    d.cantidad !== undefined ? `cantidad ${String(d.cantidad)}` : undefined,
    d.dias !== undefined ? `${String(d.dias)} días` : undefined,
    d.es_garantia !== undefined ? (d.es_garantia ? "marcar" : "desmarcar") : undefined,
    d.resultado,
    d.fecha_efectiva,
    d.ejecucion_id,
    d.campo !== undefined
      ? `${NOMBRES_CAMPO[String(d.campo)] ?? String(d.campo)}: ${String(d.nuevo ?? "")}`
      : undefined,
    d.lote_id !== undefined ? `lote ${String(d.lote_id)}` : undefined,
  ]
    .filter((parte) => parte !== undefined && parte !== null && parte !== "")
    .map(String);
  return detalle.length > 0 ? `${nombre}: ${detalle.join(" · ")}` : nombre;
}

/**
 * 16.10: un documento emitido antes de la última edición puede no reflejar
 * los datos corregidos. Se avisa; la reemisión es manual.
 */
export function documentosDesactualizados(
  orden: Pick<Orden, "ediciones_administrativas" | "documentos_emitidos">,
): DocumentoResumen[] {
  const ediciones = orden.ediciones_administrativas ?? [];
  if (ediciones.length === 0) return [];
  const ultima = Date.parse(ediciones[ediciones.length - 1].fecha);
  return orden.documentos_emitidos.filter(
    (documento) =>
      documento.vigente && Date.parse(documento.fecha_emision) < ultima,
  );
}

/** El motivo para mostrar: el escrito o la marca de que no se informó. */
/** T-05: los campos corregibles de una ejecución, con su nombre. */
export const CAMPOS_EJECUCION: Record<string, string> = {
  usuario_id: "Técnico",
  inicio: "Inicio",
  fin: "Fin",
  observaciones: "Observaciones",
};

/**
 * T-05: el texto del dato vigente de una ejecución corregida, o `null` si
 * no tiene correcciones. `nombre` traduce el código de un usuario.
 */
export function textoCorreccionEjecucion(
  correccion: Record<string, string | null> | null | undefined,
  nombre: (usuarioId: string) => string = (id) => id,
): string | null {
  if (!correccion) return null;
  const partes = Object.entries(CAMPOS_EJECUCION)
    .filter(([campo]) => campo in correccion)
    .map(([campo, etiqueta]) => {
      const valor = correccion[campo];
      if (valor === null || valor === undefined || valor === "") return `${etiqueta}: —`;
      return `${etiqueta}: ${campo === "usuario_id" ? nombre(valor) : valor}`;
    });
  return partes.length ? partes.join(" · ") : null;
}

export function motivoDeEdicion(edicion: EdicionAdministrativa): string {
  return edicion.motivo ?? "Sin motivo informado";
}

/** Un consumo de la Orden tal como lo lista la API (`consumos_insumo`). */
export interface ConsumoDevolvible {
  id: string;
  tipo?: string;
  insumo_id: string;
  detalle_id: string;
  cantidad: string;
  devuelto: string;
  lote_id: string | null;
}

/**
 * I-01 y P2-47: los consumos que todavía tienen algo para devolver al stock,
 * del cierre de una ejecución (CONSUMO) o de una edición anterior
 * (CONSUMO_POR_CORRECCION), con lo que queda por devolver.
 */
export function consumosDevolvibles(
  consumos: readonly ConsumoDevolvible[],
): { consumo: ConsumoDevolvible; pendiente: number }[] {
  return consumos
    .map((consumo) => ({
      consumo,
      pendiente: Number(consumo.cantidad) - Number(consumo.devuelto),
    }))
    .filter(({ pendiente }) => pendiente > 0);
}

/** «MOV-1 · INS-001 · DET-001 · lote L-1 · consumo por corrección · quedan 2». */
export function textoConsumoDevolvible(consumo: ConsumoDevolvible, pendiente: number): string {
  return [
    consumo.id,
    consumo.insumo_id,
    consumo.detalle_id,
    consumo.lote_id ? `lote ${consumo.lote_id}` : null,
    consumo.tipo === "CONSUMO_POR_CORRECCION" ? "consumo por corrección" : null,
    `quedan ${pendiente}`,
  ]
    .filter(Boolean)
    .join(" · ");
}
