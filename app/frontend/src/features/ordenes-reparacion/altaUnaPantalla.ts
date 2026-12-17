/**
 * REQ007 (DEC-AJ-83): el alta de Recepción en una sola pantalla, sin React.
 *
 * Las reparaciones del alta con el precio de la configuración, editable
 * (un cambio exige su motivo), el check-in y el total estimado.
 *
 * REQ015 (DEC-AJ-93) y REQ007.3 (DEC-AJ-94): la garantía es de la Orden,
 * no de cada trabajo. Sale del check-in (OK o NO OK, con su causa) y de los
 * parámetros generales; sin check-in queda «a definir». Se puede cambiar
 * con motivo (lo registra la API con GARANTIA_AJUSTAR). Arma el cuerpo de `POST /api/orders` con
 * `ingreso_completo`. La API valida todo de nuevo: esto solo decide qué
 * mostrar y qué enviar.
 *
 * P-50 (REQ007.6): el precio no es condición para crear la Orden. Una
 * reparación sin precio configurado para el modelo se agrega igual y queda
 * «Precio pendiente de definición» (se define después, DEC-AJ-12); solo
 * quien tiene PRECIO_MANUAL puede cargarle un precio en el alta, con motivo.
 *
 * REQ007.4 (D-8): Nueva Orden ya no pide seña. El cuerpo no lleva `sena`
 * (la API la sigue aceptando, opcional, por compatibilidad); los pagos y
 * anticipos se registran después, en Pagos de la Orden.
 */

// El mismo código que `TIPO_REPARACION_OTROS` de la API (sin importarla:
// este módulo se prueba con node --test).
const TIPO_REPARACION_OTROS = "TR-OTROS";
import { normalizarImporte, precioDelTipo, type TipoConPrecio } from "./precioModelo.ts";

export interface TipoDelAlta extends TipoConPrecio {
  id: string;
  nombre: string;
  garantia_dias: number;
  garantia_con_checkin?: number;
  garantia_sin_checkin?: number;
}

/**
 * DEC-AJ-94: «OK»; «FALLA» o «NO_COMPROBABLE» (NO OK con su causa);
 * «NO_OK»: NO OK sin la causa elegida todavía; «»: sin registrar ahora.
 */
export type CheckinDelAlta = "" | "OK" | "NO_OK" | "FALLA" | "NO_COMPROBABLE";

/** Los parámetros generales de garantía (D-G1, D-G2). */
export interface ParametrosGarantiaAlta {
  dias_ok: number;
  dias_no_ok: number;
}

/** La garantía de la Orden escrita en el alta (vacío: la sugerida). */
export interface GarantiaOrdenEnAlta {
  dias: string;
  motivo: string;
}

export const GARANTIA_ORDEN_VACIA: GarantiaOrdenEnAlta = { dias: "", motivo: "" };

export interface TrabajoEnAlta {
  /** Clave local de la fila (no es el id del Detalle). */
  clave: number;
  tipoId: string;
  /** «Otros»: la descripción del trabajo. */
  descripcion: string;
  /** El precio que acordó el cliente (vacío: el de la configuración). */
  precio: string;
  motivoPrecio: string;
}

export const GARANTIA_MAXIMA = 730;

let siguienteClave = 1;

export function trabajoNuevo(tipoId: string): TrabajoEnAlta {
  return {
    clave: siguienteClave++,
    tipoId,
    descripcion: "",
    precio: "",
    motivoPrecio: "",
  };
}

export function esOtros(trabajo: { tipoId: string }): boolean {
  return trabajo.tipoId === TIPO_REPARACION_OTROS;
}

/** El precio de la configuración para el modelo; `null` sin precio. */
export function precioConfigurado(
  tipo: TipoDelAlta | undefined,
  modeloId: string | null | undefined,
): string | null {
  if (!tipo) return null;
  return precioDelTipo(tipo, modeloId).precio;
}

/** El resultado que envía el alta; `null` sin check-in o sin la causa. */
export function resultadoDelAlta(
  checkin: CheckinDelAlta,
): "OK" | "FALLA" | "NO_COMPROBABLE" | null {
  return checkin === "" || checkin === "NO_OK" ? null : checkin;
}

/**
 * La garantía sugerida para la Orden: la de check-in OK o la de NO OK (las
 * dos causas comparten el plazo, D-G4). `null`: a definir según check-in.
 */
export function garantiaSugeridaDelAlta(
  checkin: CheckinDelAlta,
  parametros: ParametrosGarantiaAlta | null,
): number | null {
  const resultado = resultadoDelAlta(checkin);
  if (!parametros || resultado === null) return null;
  return resultado === "OK" ? parametros.dias_ok : parametros.dias_no_ok;
}

/** La garantía escrita difiere de la sugerida (exige motivo). */
export function cambiaGarantiaOrden(
  garantia: GarantiaOrdenEnAlta,
  checkin: CheckinDelAlta,
  parametros: ParametrosGarantiaAlta | null,
): boolean {
  if (garantia.dias.trim() === "") return false;
  return Number(garantia.dias) !== garantiaSugeridaDelAlta(checkin, parametros);
}

function mismoImporte(a: string, b: string | null): boolean {
  return b !== null && Number(a) === Number(b);
}

/** El precio editado difiere del configurado (exige motivo). */
export function cambiaPrecio(
  trabajo: TrabajoEnAlta,
  tipo: TipoDelAlta | undefined,
  modeloId: string | null | undefined,
): boolean {
  if (esOtros(trabajo)) return false;
  const importe = normalizarImporte(trabajo.precio);
  if (importe === null) return false;
  return !mismoImporte(importe, precioConfigurado(tipo, modeloId));
}

/** El precio con que figura el trabajo (`null`: pendiente de definir). */
export function precioDelTrabajo(
  trabajo: TrabajoEnAlta,
  tipo: TipoDelAlta | undefined,
  modeloId: string | null | undefined,
): string | null {
  const editado = normalizarImporte(trabajo.precio);
  if (editado !== null) return editado;
  return esOtros(trabajo) ? null : precioConfigurado(tipo, modeloId);
}

/** REQ007.4 (D-8): el total estimado de las reparaciones del alta. */
export interface ResumenEconomico {
  /** P-50: la suma de los precios definidos (nunca cuenta un pendiente). */
  total: number;
  /** Algún trabajo sin precio: el total no es definitivo. */
  conPendientes: boolean;
  /** P-50: reparaciones con precio y con «Precio pendiente de definición». */
  definidos: number;
  pendientes: number;
}

export function resumenEconomico(
  trabajos: readonly TrabajoEnAlta[],
  tipos: readonly TipoDelAlta[],
  modeloId: string | null | undefined,
): ResumenEconomico {
  let total = 0;
  let definidos = 0;
  let pendientes = 0;
  for (const trabajo of trabajos) {
    const precio = precioDelTrabajo(
      trabajo,
      tipos.find((t) => t.id === trabajo.tipoId),
      modeloId,
    );
    if (precio === null) pendientes += 1;
    else {
      definidos += 1;
      total += Number(precio);
    }
  }
  return { total, conPendientes: pendientes > 0, definidos, pendientes };
}

/**
 * Lo que falta o está mal para crear la Orden con el alta completa.
 * `puedePrecioManual`: sin precio configurado, solo con PRECIO_MANUAL se
 * carga uno (DEC-AJ-12). P-50 (REQ007.6): sin precio, la reparación queda
 * «Precio pendiente de definición» y no impide crear la Orden.
 */
export function faltantesDelAlta(
  trabajos: readonly TrabajoEnAlta[],
  tipos: readonly TipoDelAlta[],
  modeloId: string | null | undefined,
  checkin: CheckinDelAlta,
  puedePrecioManual: boolean,
  garantia: GarantiaOrdenEnAlta = GARANTIA_ORDEN_VACIA,
  parametros: ParametrosGarantiaAlta | null = null,
): string[] {
  const faltan: string[] = [];
  trabajos.forEach((trabajo, indice) => {
    const nombre = `la reparación ${indice + 1}`;
    const tipo = tipos.find((t) => t.id === trabajo.tipoId);
    if (!trabajo.tipoId) {
      faltan.push(`elegir ${nombre}`);
      return;
    }
    if (trabajo.precio.trim() && normalizarImporte(trabajo.precio) === null) {
      faltan.push(`un precio válido en ${nombre}`);
    }
    if (esOtros(trabajo)) {
      // P-50 (DEC-AJ-96): «Otros» también puede quedar sin precio.
      if (!trabajo.descripcion.trim()) faltan.push(`la descripción de ${nombre}`);
    } else if (
      precioConfigurado(tipo, modeloId) === null &&
      trabajo.precio.trim() &&
      !puedePrecioManual
    ) {
      // P-50: sin precio configurado se crea igual (pendiente); un precio
      // manual solo lo carga quien tiene PRECIO_MANUAL (DEC-AJ-12).
      faltan.push(
        `borrar el precio de ${nombre}: sin precio para este modelo queda pendiente de definición y lo define Coordinación o Administración`,
      );
    } else if (
      (cambiaPrecio(trabajo, tipo, modeloId) ||
        (precioConfigurado(tipo, modeloId) === null && trabajo.precio.trim())) &&
      !trabajo.motivoPrecio.trim()
    ) {
      faltan.push(`el motivo del precio de ${nombre}`);
    }
  });
  if (checkin === "NO_OK") faltan.push("la causa del check-in NO OK");
  const dias = garantia.dias.trim();
  if (dias && (!/^\d+$/.test(dias) || Number(dias) > GARANTIA_MAXIMA)) {
    faltan.push(`una garantía válida (0 a ${GARANTIA_MAXIMA} días)`);
  } else if (cambiaGarantiaOrden(garantia, checkin, parametros) && !garantia.motivo.trim()) {
    faltan.push("el motivo del cambio de garantía");
  }
  return faltan;
}

export interface TrabajoParaEnviar {
  tipo_reparacion_id: string;
  descripcion?: string;
  precio?: string;
  precio_motivo?: string;
}

export interface AltaCompleta {
  ingreso_completo: true;
  trabajos: TrabajoParaEnviar[];
  checkin: { resultado: "OK" | "FALLA" | "NO_COMPROBABLE" } | null;
  /** D-G7: solo si cambia la sugerida (con motivo). */
  garantia?: { dias: number; motivo: string };
}

/** La parte de `POST /api/orders` del alta completa (sin el PIN: se guarda
 * aparte, después de crear la Orden; sin seña: REQ007.4). */
export function cuerpoAltaCompleta(
  trabajos: readonly TrabajoEnAlta[],
  tipos: readonly TipoDelAlta[],
  modeloId: string | null | undefined,
  checkin: CheckinDelAlta,
  garantia: GarantiaOrdenEnAlta = GARANTIA_ORDEN_VACIA,
  parametros: ParametrosGarantiaAlta | null = null,
): AltaCompleta {
  const resultado = resultadoDelAlta(checkin);
  const alta: AltaCompleta = {
    ingreso_completo: true,
    trabajos: trabajos.map((trabajo) => {
      const tipo = tipos.find((t) => t.id === trabajo.tipoId);
      const salida: TrabajoParaEnviar = { tipo_reparacion_id: trabajo.tipoId };
      const precio = normalizarImporte(trabajo.precio);
      if (esOtros(trabajo)) {
        salida.descripcion = trabajo.descripcion.trim();
        if (precio !== null) salida.precio = precio;
      } else if (
        precio !== null &&
        (cambiaPrecio(trabajo, tipo, modeloId) || precioConfigurado(tipo, modeloId) === null)
      ) {
        salida.precio = precio;
        salida.precio_motivo = trabajo.motivoPrecio.trim();
      }
      return salida;
    }),
    checkin: resultado === null ? null : { resultado },
  };
  if (cambiaGarantiaOrden(garantia, checkin, parametros)) {
    alta.garantia = { dias: Number(garantia.dias), motivo: garantia.motivo.trim() };
  }
  return alta;
}
