/**
 * PROTOTIPO REQ022 (Entrega 5) — datos ficticios, solo local.
 *
 * Forma de la fila que el backend expondría para el dashboard operativo
 * (una fila por Orden, nunca por trabajo, repuesto o técnico). En el
 * prototipo se generan en `fixtures.ts`; en la versión definitiva las
 * agregaciones se calculan en PostgreSQL y esta fila solo alimenta el
 * histórico paginado. Ver `docs/reportes-dashboard-propuesta.md`.
 *
 * Sin dependencias de React: se prueba con `node --test`.
 */

export type Origen = "CLIENTE_EXTERNO" | "RT_INTERNO" | "RMA_GARANTIA_REPARACION";

export type EstadoWorkflow =
  | "REQUERIMIENTO"
  | "EN_REVISION"
  | "HABILITADA"
  | "EN_COLA"
  | "EN_REPARACION"
  | "REPARACION_LISTA"
  | "ENTREGADA"
  | "CANCELADA";

/**
 * Cómo terminó el proceso (Orden cerrada). Se deriva de datos que ya
 * existen: la salida registrada (`rma.salida.tipo`), el paso
 * PROC-REP-069 (finalizada sin reparación) y, en RT_INTERNO, el paso
 * DEVOLVER_EQUIPO_RT (EVT-REP-999).
 */
export type TipoCierre =
  | "ENTREGADA" // reparación terminada y entregada
  | "ENTREGADA_SIN_REPARACION" // finalizada sin reparar y entregada
  | "DEVUELTA_RT" // volvió a Gestión RT (RT_INTERNO)
  | "CANCELADA"; // anulada y devuelta (o nunca recibida)

/** Códigos de `application.situacion.CodigoSituacion` (sin estados nuevos). */
export type CodigoSituacion =
  | "PENDIENTE_RECEPCION"
  | "PENDIENTE_DEFINICION"
  | "REQUIERE_AGREGAR_TRABAJOS"
  | "ESPERANDO_AUTORIZACION"
  | "ESPERANDO_RECURSOS"
  | "PENDIENTE_PRIORIDAD"
  | "EN_COLA"
  | "TOMADA"
  | "EN_REPARACION"
  | "REQUIERE_REVISION_TECNICA"
  | "CONTROL_TECNICO"
  | "PENDIENTE_NOTIFICACION"
  | "PENDIENTE_COBRO"
  | "PENDIENTE_CHECKIN"
  | "LISTA_PARA_ENTREGAR"
  | "SIN_TRABAJOS_VIGENTES"
  | "CANCELADA_PENDIENTE_DEVOLUCION"
  | "CERRADA"
  | "SIN_TAREAS";

export interface OrdenReporte {
  /** Número visible (`rma.orden.codigo`). */
  id: string;
  origen: Origen;
  /** `rma.orden.creada_en` (UTC, ISO). */
  creada_en: string;
  /** Marca y modelo copiados en la Orden. */
  equipo: string;
  /** Tipos de reparación de los trabajos vigentes (sin repetir). */
  tipos: string[];
  /** Técnicos con alguna Ejecución (sin repetir). */
  tecnicos: string[];
  /** Titular de la última Ejecución, para mostrar en el histórico. */
  tecnico_principal: string | null;
  estado_workflow: EstadoWorkflow;
  /** Situación operativa principal (una sola por Orden). */
  situacion: CodigoSituacion;
  /** Último paso PROC-REP-240 (reparación lista), si lo hubo. */
  lista_en: string | null;
  /** Fecha de la anulación (REQ001), aunque la Orden siga abierta. */
  anulada_en: string | null;
  /** `rma.orden.cerrada_en`: fin del proceso. */
  cerrada_en: string | null;
  tipo_cierre: TipoCierre | null;
  /** Controles técnicos rechazados (retrabajos internos). */
  retrabajos: number;
}

export const ZONA_HORARIA = "America/Argentina/Cordoba";

export const ORIGEN_ETIQUETA: Record<Origen, string> = {
  CLIENTE_EXTERNO: "Cliente externo",
  RT_INTERNO: "Equipos RT",
  RMA_GARANTIA_REPARACION: "Garantía RMA",
};

export const ESTADO_ETIQUETA: Record<EstadoWorkflow, string> = {
  REQUERIMIENTO: "Ingresada",
  EN_REVISION: "En revisión técnica",
  HABILITADA: "Habilitada",
  EN_COLA: "En cola",
  EN_REPARACION: "En reparación",
  REPARACION_LISTA: "Reparación lista",
  ENTREGADA: "Entregada",
  CANCELADA: "Cancelada",
};

export const CIERRE_ETIQUETA: Record<TipoCierre, string> = {
  ENTREGADA: "Entregada",
  ENTREGADA_SIN_REPARACION: "Entregada sin reparación",
  DEVUELTA_RT: "Devuelta a Gestión RT",
  CANCELADA: "Cancelada",
};

export const SITUACION_ETIQUETA: Record<CodigoSituacion, string> = {
  PENDIENTE_RECEPCION: "Pendiente de recepción",
  PENDIENTE_DEFINICION: "Pendiente de definición",
  REQUIERE_AGREGAR_TRABAJOS: "Requiere agregar trabajos",
  ESPERANDO_AUTORIZACION: "Esperando autorización",
  ESPERANDO_RECURSOS: "Esperando repuestos",
  PENDIENTE_PRIORIDAD: "Pendiente de prioridad",
  EN_COLA: "En cola",
  TOMADA: "Tomada por el técnico",
  EN_REPARACION: "En reparación",
  REQUIERE_REVISION_TECNICA: "Requiere revisión técnica",
  CONTROL_TECNICO: "Control de la reparación",
  PENDIENTE_NOTIFICACION: "Pendiente de aviso",
  PENDIENTE_COBRO: "Pendiente de cobro",
  PENDIENTE_CHECKIN: "Pendiente de verificación de funciones básicas",
  LISTA_PARA_ENTREGAR: "Lista para entregar",
  SIN_TRABAJOS_VIGENTES: "Sin trabajos vigentes",
  CANCELADA_PENDIENTE_DEVOLUCION: "Cancelada, pendiente de devolución",
  CERRADA: "Cerrada",
  SIN_TAREAS: "Sin tareas pendientes",
};

/**
 * Etapas del dashboard: AGRUPAN situaciones operativas existentes para
 * presentarlas; no son estados de negocio ni se persisten. El orden es el
 * del recorrido de la Orden. Cada situación pertenece a una sola etapa,
 * así que cada Orden abierta cae en exactamente una barra.
 */
export interface Etapa {
  clave: string;
  nombre: string;
  situaciones: CodigoSituacion[];
}

export const ETAPAS: Etapa[] = [
  {
    clave: "DIAGNOSTICO",
    nombre: "Ingreso y diagnóstico",
    situaciones: [
      "PENDIENTE_RECEPCION",
      "REQUIERE_AGREGAR_TRABAJOS",
      "PENDIENTE_DEFINICION",
      "REQUIERE_REVISION_TECNICA",
    ],
  },
  { clave: "AUTORIZACION", nombre: "Autorización del cliente", situaciones: ["ESPERANDO_AUTORIZACION"] },
  { clave: "REPUESTOS", nombre: "Esperando repuestos", situaciones: ["ESPERANDO_RECURSOS"] },
  { clave: "COLA", nombre: "En cola de taller", situaciones: ["PENDIENTE_PRIORIDAD", "EN_COLA"] },
  { clave: "REPARACION", nombre: "En reparación", situaciones: ["TOMADA", "EN_REPARACION"] },
  { clave: "CONTROL", nombre: "Control técnico", situaciones: ["CONTROL_TECNICO"] },
  {
    clave: "AVISO_COBRO",
    nombre: "Aviso, cobro y verificación",
    situaciones: ["PENDIENTE_NOTIFICACION", "PENDIENTE_COBRO", "PENDIENTE_CHECKIN"],
  },
  { clave: "ENTREGA", nombre: "Lista para entregar", situaciones: ["LISTA_PARA_ENTREGAR"] },
  {
    clave: "DEVOLUCION",
    nombre: "Cancelada, a devolver",
    situaciones: ["SIN_TRABAJOS_VIGENTES", "CANCELADA_PENDIENTE_DEVOLUCION"],
  },
  { clave: "OTRAS", nombre: "Sin tareas asignadas", situaciones: ["SIN_TAREAS"] },
];

export function etapaDe(situacion: CodigoSituacion): Etapa | undefined {
  return ETAPAS.find((e) => e.situaciones.includes(situacion));
}
