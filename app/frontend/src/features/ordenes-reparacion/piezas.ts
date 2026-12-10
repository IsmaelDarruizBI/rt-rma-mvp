/**
 * Requisitos de insumo y pieza elegida de un trabajo (DEC-AJ-14, D-14.4),
 * sin React.
 *
 * - El Tipo de reparación declara requisitos (una categoría o subcategoría
 *   y una cantidad) además de sus insumos previstos concretos. Por cada
 *   requisito, el trabajo guarda la pieza concreta (un SKU) elegida antes de
 *   reservar.
 * - La elige el sistema si hay una sola compatible; si no, quien tiene
 *   PIEZA_ELEGIR (por defecto Técnico, Coordinación RMA y Administración).
 * - Antes de reservar, «Sustituir» cambia la elección (con motivo). Con la
 *   pieza reservada (trabajo en curso), libera y reserva en una sola
 *   operación. Una pieza consumida no se sustituye.
 * - Sin modelo técnico, una pieza sin compatibilidad verificada exige motivo.
 *
 * La API valida todo de nuevo: esto solo decide qué mostrar y qué enviar.
 */

import { puede, type ConRoles } from "../../lib/roles.ts";
import type {
  EstadoDetalle,
  InsumoPrevisto,
  OpcionPieza,
  RequisitoInsumoDetalle,
} from "../../types/api";

export const PERMISO_PIEZA_ELEGIR = "PIEZA_ELEGIR";

/** Predeterminados del permiso (los mismos del backend). */
export const ELIGEN_PIEZA: readonly string[] = [
  "TECNICO",
  "COORDINADOR_RMA",
  "ADMINISTRADOR",
];

/** Largo máximo del motivo (el de la API). */
export const MOTIVO_PIEZA_MAXIMO = 500;

export function puedeElegirPieza(actor: ConRoles | null): boolean {
  return puede(actor, PERMISO_PIEZA_ELEGIR, ELIGEN_PIEZA);
}

/** Lo que el Detalle trae del Tipo (sin requisitos en un backend anterior). */
interface ConRequisitos {
  insumos_previstos: InsumoPrevisto[];
  requisitos_insumo?: RequisitoInsumoDetalle[];
}

export function requisitosDe(detalle: ConRequisitos): RequisitoInsumoDetalle[] {
  return detalle.requisitos_insumo ?? [];
}

/** Los insumos previstos concretos del Tipo (sin las piezas elegidas). */
export function previstosConcretos(detalle: ConRequisitos): InsumoPrevisto[] {
  return detalle.insumos_previstos.filter((previsto) => !previsto.pieza);
}

/** Requisitos vigentes todavía sin pieza: no se puede iniciar el trabajo. */
export function requisitosPendientes(detalle: ConRequisitos): RequisitoInsumoDetalle[] {
  return requisitosDe(detalle).filter(
    (requisito) => requisito.estado === "PENDIENTE" && requisito.requisito_vigente,
  );
}

/** «1», «0.5» (sin ceros de más); el texto tal cual si no es un número. */
export function textoCantidad(cantidad: string): string {
  const numero = Number(cantidad);
  return Number.isFinite(numero) ? String(numero) : cantidad;
}

export type TonoMarca = "alerta" | "ok" | "suave" | "acento" | "error";

export interface MarcaRequisito {
  texto: string;
  tono: TonoMarca;
}

/** Las marcas de un requisito, en el orden en que se muestran. */
export function marcasDeRequisito(requisito: RequisitoInsumoDetalle): MarcaRequisito[] {
  if (requisito.estado === "PENDIENTE") {
    return [{ texto: "Pendiente de elegir", tono: "alerta" }];
  }
  const marcas: MarcaRequisito[] = [];
  if (requisito.causa === "AUTOMATICA") {
    marcas.push({ texto: "Elegida automáticamente", tono: "suave" });
  }
  if (esAdicional(requisito)) {
    marcas.push({ texto: "Agregado fuera de la configuración", tono: "acento" });
  }
  if (requisito.fuera_de_compatibilidad) {
    marcas.push({ texto: "Incompatible con este modelo", tono: "alerta" });
  }
  if (requisito.compatibilidad_no_verificada) {
    marcas.push({ texto: "Compatibilidad no verificada", tono: "alerta" });
  }
  if (!requisito.compatible_con_modelo) {
    marcas.push({ texto: "No compatible con el modelo actual", tono: "error" });
  }
  if (requisito.reservada) marcas.push({ texto: "Reservada", tono: "acento" });
  if (requisito.consumida) marcas.push({ texto: "Consumida", tono: "ok" });
  if (!requisito.requisito_vigente && !esAdicional(requisito)) {
    marcas.push({ texto: "El tipo ya no lo pide", tono: "suave" });
  }
  return marcas;
}

/** «INS-012 · Batería iPhone 14», o «—» si todavía no hay pieza. */
export function etiquetaPiezaElegida(
  requisito: RequisitoInsumoDetalle,
  nombrar?: (insumo: { id: string; codigo: string; nombre: string }) => string,
): string {
  if (!requisito.insumo_id) return "—";
  const insumo = {
    id: requisito.insumo_id,
    codigo: requisito.insumo_codigo ?? requisito.insumo_id,
    nombre: requisito.insumo_nombre ?? "",
  };
  if (nombrar) return nombrar(insumo);
  return [insumo.codigo, insumo.nombre].filter(Boolean).join(" · ");
}

export type AccionPieza = "ELEGIR" | "SUSTITUIR";

/**
 * Qué se ofrece para el requisito: «Elegir pieza» (pendiente, antes de
 * iniciar), «Sustituir» (elegida, antes de consumirla) o nada.
 *
 * - Solo con el trabajo DEFINIDO o EN_PROGRESO y con PIEZA_ELEGIR.
 * - En curso solo se sustituye: la primera elección es antes de iniciar.
 * - Una pieza consumida no se sustituye.
 * - Un requisito que el Tipo ya no pide no se elige por primera vez.
 */
export function accionDePieza(
  estadoDetalle: EstadoDetalle,
  requisito: RequisitoInsumoDetalle,
  puedeElegir: boolean,
): AccionPieza | null {
  if (!puedeElegir || requisito.consumida) return null;
  // DEC-AJ-86: un repuesto agregado no se sustituye: se quita y se agrega otro.
  if (esAdicional(requisito)) return null;
  if (estadoDetalle !== "DEFINIDO" && estadoDetalle !== "EN_PROGRESO") return null;
  if (requisito.estado === "ELEGIDA") return "SUSTITUIR";
  if (estadoDetalle === "DEFINIDO" && requisito.requisito_vigente) return "ELEGIR";
  return null;
}

/**
 * Sustituir, elegir una pieza sin compatibilidad verificada y (DEC-AJ-86)
 * una incompatible con el modelo piden motivo.
 */
export function exigeMotivo(
  requisito: Pick<RequisitoInsumoDetalle, "estado">,
  opcion?: Pick<OpcionPieza, "compatibilidad_no_verificada" | "fuera_de_compatibilidad"> | null,
): boolean {
  return (
    requisito.estado === "ELEGIDA" ||
    Boolean(opcion?.compatibilidad_no_verificada) ||
    Boolean(opcion?.fuera_de_compatibilidad)
  );
}

/** ¿El disponible alcanza para la cantidad del requisito? */
export function alcanza(opcion: Pick<OpcionPieza, "disponible">, cantidad: string): boolean {
  return Number(opcion.disponible) >= Number(cantidad);
}

/** «disponible 3», «sin disponible». */
export function textoDisponible(opcion: Pick<OpcionPieza, "disponible">): string {
  const numero = Number(opcion.disponible);
  return numero > 0 ? `disponible ${textoCantidad(opcion.disponible)}` : "sin disponible";
}

export interface PedidoPieza {
  requisito_id: string;
  insumo_id: string;
  motivo: string | null;
}

/**
 * Lo que se envía al elegir o sustituir, o por qué todavía no se puede.
 * Sin pieza elegida en el formulario: ni pedido ni error (falta elegir).
 */
export function pedidoDePieza(
  requisito: RequisitoInsumoDetalle,
  opciones: readonly OpcionPieza[],
  insumoId: string,
  motivo: string,
): { pedido: PedidoPieza | null; error: string | null } {
  if (!insumoId) return { pedido: null, error: null };
  const opcion = opciones.find((candidata) => candidata.id === insumoId);
  if (!opcion) {
    return { pedido: null, error: "Esa pieza no está entre las que se pueden elegir." };
  }
  if (requisito.estado === "ELEGIDA" && requisito.insumo_id === insumoId) {
    return { pedido: null, error: "Es la pieza elegida ahora: elegí otra para sustituirla." };
  }
  const limpio = motivo.trim();
  if (limpio.length > MOTIVO_PIEZA_MAXIMO) {
    return {
      pedido: null,
      error: `El motivo admite hasta ${MOTIVO_PIEZA_MAXIMO} caracteres.`,
    };
  }
  if (!limpio && exigeMotivo(requisito, opcion)) {
    return {
      pedido: null,
      error:
        requisito.estado === "ELEGIDA"
          ? "Sustituir la pieza exige el motivo."
          : opcion.fuera_de_compatibilidad
            ? "Esta pieza es incompatible con el modelo del equipo: indicá el motivo."
            : "La compatibilidad de esta pieza con el equipo no está verificada: indicá el motivo.",
    };
  }
  return {
    pedido: { requisito_id: requisito.requisito_id, insumo_id: insumoId, motivo: limpio || null },
    error: null,
  };
}

/** Código del 409 al iniciar un trabajo con un requisito sin pieza. */
export const CODIGO_PIEZA_SIN_ELEGIR = "PIEZA_SIN_ELEGIR";

export const AYUDA_PIEZA_SIN_ELEGIR =
  "Elegila con «Elegir pieza» en el trabajo (sección «Trabajos») y volvé a iniciarlo.";

/** El mensaje del error con la indicación de dónde se elige la pieza. */
export function mensajeConAyudaPieza(codigo: string, mensaje: string): string {
  return codigo === CODIGO_PIEZA_SIN_ELEGIR ? `${mensaje} ${AYUDA_PIEZA_SIN_ELEGIR}` : mensaje;
}

// --- DEC-AJ-86: repuestos fuera de la configuración --------------------------

/** Un repuesto agregado al trabajo, fuera de los requisitos del Tipo. */
export function esAdicional(requisito: Pick<RequisitoInsumoDetalle, "adicional">): boolean {
  return Boolean(requisito.adicional);
}

/** Las compatibles primero; las incompatibles con el modelo, al final. */
export function ordenarOpciones<T extends Pick<OpcionPieza, "fuera_de_compatibilidad">>(
  opciones: readonly T[],
): T[] {
  return [
    ...opciones.filter((opcion) => !opcion.fuera_de_compatibilidad),
    ...opciones.filter((opcion) => opcion.fuera_de_compatibilidad),
  ];
}

/** El sufijo de una opción: «Incompatible con este modelo». */
export const TEXTO_INCOMPATIBLE = "Incompatible con este modelo";

/**
 * Se agregan o quitan repuestos con el trabajo sin cerrar: antes de
 * iniciarlo o en curso (con PIEZA_ELEGIR).
 */
export function puedeAgregarRepuesto(estadoDetalle: EstadoDetalle, puedeElegir: boolean): boolean {
  return puedeElegir && (estadoDetalle === "DEFINIDO" || estadoDetalle === "EN_PROGRESO");
}

/** Un repuesto agregado se quita mientras no se consumió. */
export function puedeQuitarRepuesto(
  estadoDetalle: EstadoDetalle,
  requisito: Pick<RequisitoInsumoDetalle, "adicional" | "consumida">,
  puedeElegir: boolean,
): boolean {
  return (
    esAdicional(requisito) &&
    !requisito.consumida &&
    puedeAgregarRepuesto(estadoDetalle, puedeElegir)
  );
}

export interface RepuestoBuscado {
  id: string;
  disponible: string;
  parametrizado: boolean;
  compatible_con_modelo: boolean;
}

/** Cómo se presenta un repuesto del catálogo en la búsqueda. */
export function compatibilidadDeRepuesto(repuesto: RepuestoBuscado): MarcaRequisito {
  // DEC-AJ-86: la advertencia y el motivo dependen de la compatibilidad con
  // el modelo, aunque el repuesto sea de una categoría del trabajo.
  if (!repuesto.compatible_con_modelo) return { texto: TEXTO_INCOMPATIBLE, tono: "alerta" };
  if (repuesto.parametrizado) return { texto: "Configurado para el trabajo", tono: "ok" };
  return { texto: "Compatible con el modelo", tono: "suave" };
}

/** Los configurados primero, después los compatibles y al final el resto. */
export function ordenarRepuestos<T extends RepuestoBuscado>(repuestos: readonly T[]): T[] {
  const rango = (r: RepuestoBuscado) => (r.parametrizado ? 0 : r.compatible_con_modelo ? 1 : 2);
  return [...repuestos].sort((a, b) => rango(a) - rango(b));
}

export interface PedidoRepuesto {
  insumo_id: string;
  cantidad: string;
  motivo: string | null;
}

/**
 * Lo que se envía al agregar un repuesto, o por qué todavía no se puede.
 * Uno que no figura como compatible con el modelo exige el motivo.
 */
export function pedidoDeRepuesto(
  repuesto: RepuestoBuscado | null,
  cantidad: string,
  motivo: string,
  yaAgregados: readonly string[] = [],
): { pedido: PedidoRepuesto | null; error: string | null } {
  if (!repuesto) return { pedido: null, error: null };
  if (yaAgregados.includes(repuesto.id)) {
    return { pedido: null, error: "Ese repuesto ya está agregado al trabajo." };
  }
  const numero = Number(cantidad.replace(",", "."));
  if (!Number.isFinite(numero) || numero <= 0) {
    return { pedido: null, error: "La cantidad tiene que ser mayor que cero." };
  }
  const limpio = motivo.trim();
  if (limpio.length > MOTIVO_PIEZA_MAXIMO) {
    return { pedido: null, error: `El motivo admite hasta ${MOTIVO_PIEZA_MAXIMO} caracteres.` };
  }
  if (!limpio && !repuesto.compatible_con_modelo) {
    return {
      pedido: null,
      error: "Este repuesto es incompatible con el modelo del equipo: indicá el motivo.",
    };
  }
  return {
    pedido: { insumo_id: repuesto.id, cantidad: String(numero), motivo: limpio || null },
    error: null,
  };
}
