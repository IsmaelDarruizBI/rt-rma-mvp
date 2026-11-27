/**
 * Configuración › Equivalencias de modelos (DEC-AJ-36), sin React.
 *
 * Cada producto comercial de Ventas (`tp_id`: modelo, capacidad y color)
 * se vincula a un modelo técnico del catálogo maestro (`MOD-…`). Las
 * automáticas las propone la sincronización; Administración aprueba,
 * corrige o descarta. Nada de esto escribe en Gestión RT.
 */

export type EstadoEquivalencia = "APROBADA" | "PENDIENTE" | "AMBIGUA" | "DESCARTADA";
export type MetodoResolucion = "AUTOMATICO" | "MANUAL";

export interface EquivalenciaModelo {
  id: string;
  fuente: string;
  clave_origen: string;
  denominacion_original: string;
  marca_origen: string | null;
  modelo_origen: string | null;
  variante_origen: string | null;
  valores_origen: Record<string, string>;
  modelo_equipo_id: string | null;
  estado: EstadoEquivalencia;
  metodo: MetodoResolucion;
  motivo: string | null;
  candidatos: string[];
  vigente: boolean;
  reemplaza_a: string | null;
  usuario_id: string;
  registrada_en: string;
  /** Solo en el listado: nombres del modelo y de los candidatos. */
  modelo_nombre?: string | null;
  candidatos_nombres?: Record<string, string>;
}

export interface ListadoEquivalencias {
  editable: boolean;
  por_estado: Record<EstadoEquivalencia, number>;
  equivalencias: EquivalenciaModelo[];
}

export const TEXTO_ESTADO: Record<EstadoEquivalencia, string> = {
  APROBADA: "Vinculado",
  PENDIENTE: "Pendiente",
  AMBIGUA: "Ambiguo",
  DESCARTADA: "Descartado",
};

export const ORDEN_ESTADOS: EstadoEquivalencia[] = ["AMBIGUA", "PENDIENTE", "APROBADA", "DESCARTADA"];

function normal(texto: string): string {
  return texto
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLocaleLowerCase("es")
    .trim();
}

/** Por estado («» = todos) y texto (producto, denominación o modelo). */
export function filtrarEquivalencias(
  equivalencias: readonly EquivalenciaModelo[],
  estado: EstadoEquivalencia | "",
  texto: string,
): EquivalenciaModelo[] {
  const buscado = normal(texto);
  return equivalencias
    .filter((e) => !estado || e.estado === estado)
    .filter(
      (e) =>
        !buscado ||
        [e.clave_origen, e.denominacion_original, e.modelo_equipo_id ?? "", e.modelo_nombre ?? ""].some(
          (campo) => normal(campo).includes(buscado),
        ),
    )
    .sort(
      (a, b) =>
        ORDEN_ESTADOS.indexOf(a.estado) - ORDEN_ESTADOS.indexOf(b.estado) ||
        a.clave_origen.localeCompare(b.clave_origen),
    );
}

export interface ModeloElegible {
  id: string;
  marca: string;
  nombre: string;
  activo: boolean;
}

/**
 * Los modelos para aprobar: activos y de la marca del origen (si se
 * conoce), con los candidatos primero.
 */
export function modelosParaAprobar(
  equivalencia: EquivalenciaModelo,
  modelos: readonly ModeloElegible[],
): ModeloElegible[] {
  const marca = normal(equivalencia.marca_origen ?? "");
  const elegibles = modelos.filter((m) => m.activo && (!marca || normal(m.marca) === marca));
  const candidatos = elegibles.filter((m) => equivalencia.candidatos.includes(m.id));
  return [...candidatos, ...elegibles.filter((m) => !equivalencia.candidatos.includes(m.id))];
}

/** Corregir una aprobada y descartar exigen motivo (como el backend). */
export function exigeMotivo(equivalencia: EquivalenciaModelo, accion: "APROBAR" | "DESCARTAR"): boolean {
  return accion === "DESCARTAR" || equivalencia.estado === "APROBADA";
}

/** Lo que se muestra del modelo: el vinculado o los candidatos. */
export function textoModelo(equivalencia: EquivalenciaModelo): string {
  if (equivalencia.modelo_equipo_id) {
    return `${equivalencia.modelo_equipo_id} · ${equivalencia.modelo_nombre ?? ""}`.trim();
  }
  if (equivalencia.candidatos.length > 0) {
    return (
      "Posibles: " +
      equivalencia.candidatos
        .map((c) => `${c} · ${equivalencia.candidatos_nombres?.[c] ?? ""}`.trim())
        .join(" o ")
    );
  }
  return "Sin modelo técnico";
}
