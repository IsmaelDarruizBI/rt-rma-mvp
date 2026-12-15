/**
 * Entrega 3 de Recepción, REQ017 (DEC-AJ-90). Sin dependencias del DOM: se
 * prueba con `npm test`. No decide reglas (las decide el backend): arma lo
 * que se muestra y lo que se envía.
 *
 * - F1: corregir la falla declarada, el estado físico y las observaciones
 *   del ingreso con la recepción confirmada, hasta la entrega.
 * - F5: aviso de Orden de Recepción desactualizada.
 * - F9: las correcciones del ingreso a la vista en «Cliente y equipo»,
 *   porque Recepción no ve el Historial (REQ003).
 */

import type { CambioDatoIngreso, Orden } from "../../types/api";
import { usaTextoUnico } from "./recepcionUx.ts";

/** Lo que el formulario muestra: un texto único o tres datos. */
export interface ValoresIngreso {
  falla: string;
  estado: string;
  observaciones: string;
}

/** DEC-UX-03: con el texto único, falla y observaciones son el mismo campo. */
export function correccionUnificada(orden: Pick<Orden, "recepcion">): boolean {
  return usaTextoUnico(orden.recepcion?.datos);
}

export function valoresIniciales(orden: Pick<Orden, "equipo" | "recepcion">): ValoresIngreso {
  const datos = orden.recepcion?.datos;
  const falla = orden.equipo.falla_reportada ?? "";
  const observaciones = datos?.observaciones ?? "";
  return {
    falla,
    estado: datos?.estado_fisico ?? "",
    // Con el texto único se corrige el texto que se ve (el de las observaciones).
    observaciones: correccionUnificada(orden) ? observaciones || falla : observaciones,
  };
}

/** El cuerpo del pedido: solo lo que cambió (`undefined`: queda como estaba). */
export function cuerpoCorreccion(
  orden: Pick<Orden, "equipo" | "recepcion">,
  valores: ValoresIngreso,
): { falla_reportada?: string; estado_fisico?: string; observaciones?: string } {
  const iniciales = valoresIniciales(orden);
  const cuerpo: { falla_reportada?: string; estado_fisico?: string; observaciones?: string } = {};
  if (correccionUnificada(orden)) {
    const texto = valores.observaciones.trim();
    if (texto !== iniciales.observaciones.trim()) {
      // Falla declarada y observación visible, como en el alta.
      cuerpo.falla_reportada = texto;
      cuerpo.observaciones = texto;
    }
    if (valores.estado.trim() !== iniciales.estado.trim()) cuerpo.estado_fisico = valores.estado.trim();
    return cuerpo;
  }
  if (valores.falla.trim() !== iniciales.falla.trim()) cuerpo.falla_reportada = valores.falla.trim();
  if (valores.estado.trim() !== iniciales.estado.trim()) cuerpo.estado_fisico = valores.estado.trim();
  if (valores.observaciones.trim() !== iniciales.observaciones.trim()) {
    cuerpo.observaciones = valores.observaciones.trim();
  }
  return cuerpo;
}

const NOMBRES_DE_CAMPO: Record<string, string> = {
  "equipo.falla_reportada": "Falla declarada",
  "equipo.marca": "Marca",
  "equipo.modelo": "Modelo",
  "equipo.variante": "Variante",
  "equipo.capacidad": "Capacidad",
  "equipo.color": "Color",
  "equipo.imei": "IMEI",
  "equipo.numero_serie": "N.º de serie",
  "equipo.tipo_producto_id": "Tipo de equipo",
  estado_fisico: "Estado físico",
  accesorios: "Accesorios",
  observaciones: "Observaciones del equipo",
  notas_internas: "Notas internas",
  trabajo_solicitado: "Trabajo solicitado",
  funcionalidades_verificadas: "Funcionalidades verificadas",
  observaciones_verificacion: "Observaciones de la verificación",
  imei_no_disponible: "IMEI no disponible",
};

export function nombreDeCampo(campo: string): string {
  return NOMBRES_DE_CAMPO[campo] ?? campo;
}

/**
 * Una línea por dato corregido. Con el texto único, la falla y las
 * observaciones son el mismo cambio (mismo valor anterior y nuevo): se
 * muestra una vez.
 */
export function lineasDeCambios(cambios: CambioDatoIngreso[] | undefined): string[] {
  const lista = cambios ?? [];
  const observaciones = lista.find((c) => c.campo === "observaciones");
  return lista
    .filter(
      (c) =>
        !(
          c.campo === "equipo.falla_reportada" &&
          observaciones &&
          observaciones.nuevo === c.nuevo &&
          observaciones.anterior === c.anterior
        ),
    )
    .map(
      (c) => `${nombreDeCampo(c.campo)}: «${c.anterior ?? "vacío"}» → «${c.nuevo ?? "vacío"}»`,
    );
}

/**
 * F5: el aviso, o `null` si la Orden de Recepción está al día. Invita a
 * emitir una versión nueva solo si la Orden la ofrece (sin trabajos
 * autorizados vigentes, por ejemplo cancelada, no se emite).
 */
export function avisoOrdenRecepcionDesactualizada(
  orden: Pick<Orden, "custodia" | "acciones_custodia">,
): string | null {
  const cambios = orden.custodia.orden_recepcion_desactualizada ?? [];
  if (cambios.length === 0) return null;
  const lista = cambios.map((cambio) => cambio.replace("fisico", "físico"));
  const reemitible = orden.acciones_custodia.some(
    (accion) => accion.codigo === "EMITIR_COMPROBANTE_RECEPCION",
  );
  return (
    `La Orden de Recepción emitida quedó desactualizada: después de emitirla cambiaron ${lista.join(", ")}. ` +
    "La emitida (y su firma) no cambia. " +
    (reemitible
      ? "Si el cliente necesita el comprobante al día, emití una versión nueva desde Documentos."
      : "La Orden no tiene trabajos autorizados vigentes: no se emite una versión nueva.")
  );
}
