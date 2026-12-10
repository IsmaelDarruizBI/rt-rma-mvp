/**
 * REQ007 (DEC-AJ-83): el alta de Recepción en una sola pantalla, sin React.
 *
 * Las reparaciones del alta con el precio y la garantía de la
 * configuración, editables (un cambio exige su motivo), el check-in, la
 * seña y el resumen económico. Arma el cuerpo de `POST /api/orders` con
 * `ingreso_completo`. La API valida todo de nuevo: esto solo decide qué
 * mostrar y qué enviar.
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

/** «SI»: realizado; «NO»: no realizado; «»: sin registrar todavía. */
export type CheckinDelAlta = "" | "SI" | "NO";

export interface TrabajoEnAlta {
  /** Clave local de la fila (no es el id del Detalle). */
  clave: number;
  tipoId: string;
  /** «Otros»: la descripción del trabajo. */
  descripcion: string;
  /** El precio que acordó el cliente (vacío: el de la configuración). */
  precio: string;
  motivoPrecio: string;
  /** Días de garantía (vacío: los de la configuración). */
  garantia: string;
  motivoGarantia: string;
}

export interface SenaEnAlta {
  monto: string;
  metodo: string;
  referencia: string;
}

export const SENA_VACIA: SenaEnAlta = { monto: "", metodo: "", referencia: "" };

export const GARANTIA_MAXIMA = 730;

let siguienteClave = 1;

export function trabajoNuevo(tipoId: string): TrabajoEnAlta {
  return {
    clave: siguienteClave++,
    tipoId,
    descripcion: "",
    precio: "",
    motivoPrecio: "",
    garantia: "",
    motivoGarantia: "",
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

/** La garantía de la configuración según el check-in, como el backend
 * (`reaplicar_garantia_sugerida`): la del Tipo para ese caso, o 90 y 30
 * días si el Tipo no la define. */
export function garantiaConfigurada(
  tipo: TipoDelAlta | undefined,
  checkin: CheckinDelAlta,
): number | null {
  if (!tipo) return null;
  // «Otros» no es una fila del catálogo: el backend lo arma con los valores
  // por defecto (90 con check-in, 30 sin él o sin registrar).
  if (tipo.id === TIPO_REPARACION_OTROS) return checkin === "SI" ? 90 : 30;
  if (checkin === "SI") return tipo.garantia_con_checkin ?? 90;
  if (checkin === "NO") return tipo.garantia_sin_checkin ?? 30;
  return tipo.garantia_dias;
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

/** La garantía editada difiere de la configurada (exige motivo). */
export function cambiaGarantia(
  trabajo: TrabajoEnAlta,
  tipo: TipoDelAlta | undefined,
  checkin: CheckinDelAlta,
): boolean {
  if (trabajo.garantia.trim() === "") return false;
  return Number(trabajo.garantia) !== garantiaConfigurada(tipo, checkin);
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

export interface ResumenEconomico {
  total: number;
  sena: number;
  saldo: number;
  /** Algún trabajo sin precio: el total no es definitivo. */
  conPendientes: boolean;
}

export function resumenEconomico(
  trabajos: readonly TrabajoEnAlta[],
  tipos: readonly TipoDelAlta[],
  modeloId: string | null | undefined,
  sena: SenaEnAlta,
): ResumenEconomico {
  let total = 0;
  let conPendientes = false;
  for (const trabajo of trabajos) {
    const precio = precioDelTrabajo(
      trabajo,
      tipos.find((t) => t.id === trabajo.tipoId),
      modeloId,
    );
    if (precio === null) conPendientes = true;
    else total += Number(precio);
  }
  const monto = normalizarImporte(sena.monto);
  const senaImporte = monto === null ? 0 : Number(monto);
  return { total, sena: senaImporte, saldo: total - senaImporte, conPendientes };
}

/**
 * Lo que falta o está mal para crear la Orden con el alta completa.
 * `puedePrecioManual`: sin precio configurado, solo con PRECIO_MANUAL se
 * carga uno (DEC-AJ-12); si no, el trabajo queda con el precio pendiente.
 */
export function faltantesDelAlta(
  trabajos: readonly TrabajoEnAlta[],
  tipos: readonly TipoDelAlta[],
  modeloId: string | null | undefined,
  checkin: CheckinDelAlta,
  sena: SenaEnAlta,
  puedePrecioManual: boolean,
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
      if (!trabajo.descripcion.trim()) faltan.push(`la descripción de ${nombre}`);
      if (!trabajo.precio.trim()) faltan.push(`el precio de ${nombre}`);
    } else if (precioConfigurado(tipo, modeloId) === null && !puedePrecioManual) {
      // La Orden de Recepción sale con el precio de cada reparación: sin
      // precio configurado para el modelo, solo Coordinación o
      // Administración lo cargan (PRECIO_MANUAL, DEC-AJ-12).
      faltan.push(
        `quitar ${nombre}: no tiene precio para este modelo y lo carga Coordinación o Administración`,
      );
    } else if (precioConfigurado(tipo, modeloId) === null && !trabajo.precio.trim()) {
      faltan.push(`el precio de ${nombre} (no tiene precio para este modelo)`);
    } else if (
      (cambiaPrecio(trabajo, tipo, modeloId) ||
        (precioConfigurado(tipo, modeloId) === null && trabajo.precio.trim())) &&
      !trabajo.motivoPrecio.trim()
    ) {
      faltan.push(`el motivo del precio de ${nombre}`);
    }
    const garantia = trabajo.garantia.trim();
    if (
      garantia &&
      (!/^\d+$/.test(garantia) || Number(garantia) > GARANTIA_MAXIMA)
    ) {
      faltan.push(`una garantía válida en ${nombre} (0 a ${GARANTIA_MAXIMA} días)`);
    } else if (cambiaGarantia(trabajo, tipo, checkin) && !trabajo.motivoGarantia.trim()) {
      faltan.push(`el motivo de la garantía de ${nombre}`);
    }
  });
  if (sena.monto.trim()) {
    const monto = normalizarImporte(sena.monto);
    if (monto === null || Number(monto) <= 0) faltan.push("un importe de seña válido");
    if (!sena.metodo) faltan.push("el medio de pago de la seña");
    if (monto !== null && Number(monto) > 0) {
      const resumen = resumenEconomico(trabajos, tipos, modeloId, sena);
      if (resumen.total <= 0) {
        faltan.push("reparaciones con precio para registrar una seña");
      } else if (resumen.saldo < 0) {
        faltan.push("una seña que no supere el total");
      }
    }
  }
  return faltan;
}

export interface TrabajoParaEnviar {
  tipo_reparacion_id: string;
  descripcion?: string;
  precio?: string;
  precio_motivo?: string;
  garantia_dias?: number;
  garantia_motivo?: string;
}

export interface AltaCompleta {
  ingreso_completo: true;
  trabajos: TrabajoParaEnviar[];
  checkin: { realizado: boolean } | null;
  sena: { monto: string; metodo: string; referencia: string | null } | null;
}

/** La parte de `POST /api/orders` del alta completa (sin el PIN: se guarda
 * aparte, después de crear la Orden). */
export function cuerpoAltaCompleta(
  trabajos: readonly TrabajoEnAlta[],
  tipos: readonly TipoDelAlta[],
  modeloId: string | null | undefined,
  checkin: CheckinDelAlta,
  sena: SenaEnAlta,
): AltaCompleta {
  return {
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
      if (cambiaGarantia(trabajo, tipo, checkin)) {
        salida.garantia_dias = Number(trabajo.garantia);
        salida.garantia_motivo = trabajo.motivoGarantia.trim();
      }
      return salida;
    }),
    checkin: checkin === "" ? null : { realizado: checkin === "SI" },
    sena:
      normalizarImporte(sena.monto) !== null && sena.metodo
        ? {
            monto: normalizarImporte(sena.monto) as string,
            metodo: sena.metodo,
            referencia: sena.referencia.trim() || null,
          }
        : null,
  };
}
