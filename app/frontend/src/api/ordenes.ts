/**
 * Llamadas a la API de Ordenes y catalogos.
 *
 * Una funcion por intencion de usuario, con los mismos nombres que los
 * comandos del backend. Cada POST devuelve la Orden ya actualizada, asi
 * que la UI nunca tiene que recomponer el estado por su cuenta.
 */

import type {
  OperacionEdicion,
  ResultadoEdicion,
  CanalComunicacion,
  ClaseAjuste,
  Cliente,
  ResultadoCheckin,
  ResultadoEvaluacionTecnica,
  ExcepcionPedida,
  DatosRecepcion,
  DecisionDetalle,
  DocumentoEmitido,
  DocumentosDeOrden,
  Estacion,
  ImpactoOverride,
  InsumoUtilizado,
  MedioPago,
  OpcionesPieza,
  Prioridad,
  TipoDescuento,
  Orden,
  OrdenResumen,
  TipoDocumento,
  TipoReparacion,
  Usuario,
  VistaPreviaDocumento,
} from "../types/api";
import type { PedidoModificarPrecio } from "../features/ordenes-reparacion/precioModelo";
import { get, getArchivo, getArchivoConEncabezados, post, postArchivo, put } from "./client";

// --- Catalogos ---------------------------------------------------------

export function listarTiposReparacion(): Promise<TipoReparacion[]> {
  return get<TipoReparacion[]>("/api/catalogs/repair-types");
}

export function listarEstaciones(): Promise<Estacion[]> {
  return get<Estacion[]>("/api/catalogs/stations");
}

export function listarUsuarios(): Promise<Usuario[]> {
  return get<Usuario[]>("/api/catalogs/users");
}

export function listarMediosPago(): Promise<MedioPago[]> {
  return get<MedioPago[]>("/api/catalogs/payment-methods");
}

export function listarPrioridades(): Promise<Prioridad[]> {
  return get<Prioridad[]>("/api/catalogs/priorities");
}

// --- Lectura de Ordenes ------------------------------------------------

export function listarOrdenes(): Promise<OrdenResumen[]> {
  return get<OrdenResumen[]>("/api/orders");
}

export function obtenerOrden(ordenId: string): Promise<Orden> {
  return get<Orden>(`/api/orders/${ordenId}`);
}

// --- Comandos del Happy Path -------------------------------------------

/**
 * Equipo que se recibe. Del catálogo de Ventas: `tipo_producto_id` (marca,
 * modelo, variante, capacidad y color los completa el backend desde el
 * catálogo). A mano: `marca` y `modelo`. IMEI y número de serie son
 * opcionales.
 */
export interface DatosEquipo {
  marca?: string;
  modelo?: string;
  variante?: string | null;
  color?: string | null;
  modelo_tecnico_id?: string | null;
  tipo_producto_id?: string | null;
  falla_reportada: string;
  imei?: string | null;
  numero_serie?: string | null;
  /** DEC-MI-11: el Equipo existente elegido; sin él, identidad nueva. */
  id?: string | null;
  /** VAL-01: el generado con «Generar identificador provisional». */
  identificador_provisional?: string | null;
}

export interface DatosNuevaOrden {
  usuario_id: string;
  /**
   * `nombre_apellido`: el nombre completo tal como se carga. `dni`:
   * opcional (solo dígitos). `id`: el de un cliente que ya tiene Órdenes,
   * si Recepción eligió usar sus datos; sin `id`, un DNI que ya es de otro
   * cliente se rechaza (409 CLIENTE_EXISTENTE) para no duplicarlo.
   */
  cliente: {
    nombre_apellido: string;
    telefono: string;
    email?: string | null;
    dni?: string | null;
    id?: string;
  };
  equipo: DatosEquipo;
  /** Condiciones del ingreso; la recepción física se confirma aparte. */
  recepcion?: DatosRecepcion;
  /**
   * DEC-UX-04: Tipo del primer trabajo; se agrega en la misma operación
   * (si falla, no se crea nada).
   */
  trabajo_inicial?: string | null;
  /** DEC-AJ-12: precio manual con motivo del trabajo inicial (PRECIO_MANUAL). */
  trabajo_inicial_precio?: string | null;
  trabajo_inicial_motivo?: string | null;
  /**
   * REQ007 (DEC-AJ-83): el alta en una sola pantalla. Con
   * `ingreso_completo`, la Orden sale con sus reparaciones, el check-in, la
   * seña y la Orden de Recepción emitida. Nunca lleva el PIN.
   */
  ingreso_completo?: boolean;
  trabajos?: {
    tipo_reparacion_id: string;
    descripcion?: string;
    precio?: string;
    precio_motivo?: string;
    garantia_dias?: number;
    garantia_motivo?: string;
  }[];
  /** DEC-AJ-94: el resultado OK / NO OK con su causa. */
  checkin?: { resultado: ResultadoCheckin; observaciones?: string | null } | null;
  sena?: { monto: string; metodo: string; referencia: string | null } | null;
  /** D-G7 (DEC-AJ-93): la garantía de la Orden distinta de la sugerida. */
  garantia?: { dias: number; motivo: string } | null;
  /** REQ024 (DEC-AJ-100): «Es una garantía», solo informativo. */
  es_garantia?: boolean;
}

/** DEC-AJ-93: los días de garantía de check-in OK y NO OK vigentes. */
export function obtenerParametrosGarantia(): Promise<{ dias_ok: number; dias_no_ok: number }> {
  return get("/api/orders/warranty-parameters");
}

/** PROC-REP-010 -> 030 -> 040 (Recepción). */
export function crearOrden(datos: DatosNuevaOrden): Promise<Orden> {
  return post<Orden>("/api/orders", datos);
}

export interface DatosNuevaOrdenRt {
  usuario_id: string;
  equipo: DatosEquipo;
  referencia_rt: string;
  recepcion?: DatosRecepcion;
  /** DEC-UX-04: como en `DatosNuevaOrden`. */
  trabajo_inicial?: string | null;
  trabajo_inicial_precio?: string | null;
  trabajo_inicial_motivo?: string | null;
}

/** PROC-REP-010 -> 020 -> 040 (Recepción, HP-REP-002). Sin Cliente. */
export function crearOrdenRt(datos: DatosNuevaOrdenRt): Promise<Orden> {
  return post<Orden>("/api/orders/rt-interno", datos);
}

/**
 * PROC-REP-045 -> 070 (Recepción): agrega UN Detalle. No genera el
 * comprobante, no valida factibilidad ni habilita: eso es
 * `finalizarDefinicion`.
 */
export function definirReparacion(
  ordenId: string,
  usuarioId: string,
  tipoReparacionId: string,
  otros: TrabajoOtros | null = null,
  manual: PedidoPrecioManual | null = null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/details`, {
    usuario_id: usuarioId,
    tipo_reparacion_id: tipoReparacionId,
    ...(otros ?? {}),
    ...(manual ?? {}),
  });
}

/**
 * VAL-07 (DEC-AJ-19): Recepción agrega un trabajo a una Orden ya creada:
 * en revisión técnica o, en Cliente Externo, pendiente de la decisión del
 * cliente. No autoriza, no reserva ni habilita.
 */
export function agregarTrabajoRecepcion(
  ordenId: string,
  usuarioId: string,
  tipoReparacionId: string,
  otros: TrabajoOtros | null = null,
  manual: PedidoPrecioManual | null = null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/details/reception`, {
    usuario_id: usuarioId,
    tipo_reparacion_id: tipoReparacionId,
    ...(otros ?? {}),
    ...(manual ?? {}),
  });
}

/**
 * DEC-AJ-12: precio manual con motivo de un Tipo sin precio de catálogo
 * para el modelo (solo con PRECIO_MANUAL). Sin él, el trabajo queda con el
 * precio pendiente de definir.
 */
export type { PedidoModificarPrecio };

export interface PedidoPrecioManual {
  precio: string;
  precio_motivo: string;
}

/**
 * DEC-AJ-12: «Definir precio» de un trabajo con el precio pendiente. Sin
 * `manual`, toma el precio de catálogo (tiene que existir para el modelo
 * de la Orden); con `manual`, un precio autorizado con motivo.
 */
export function definirPrecio(
  ordenId: string,
  detalleId: string,
  usuarioId: string,
  manual: PedidoPrecioManual | null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/details/${detalleId}/price`, {
    usuario_id: usuarioId,
    ...(manual ? { precio: manual.precio, motivo: manual.precio_motivo } : {}),
  });
}

/** REQ011: modificar el precio de un trabajo hasta la entrega. */
export function modificarPrecio(
  ordenId: string,
  detalleId: string,
  usuarioId: string,
  pedido: PedidoModificarPrecio,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/details/${detalleId}/price-change`, {
    usuario_id: usuarioId,
    ...pedido,
  });
}

/**
 * DEC-AJ-14: las piezas que se pueden elegir para un requisito del trabajo
 * (ya filtradas por compatibilidad en la API), con su disponible.
 */
export function opcionesDePieza(
  ordenId: string,
  detalleId: string,
  requisitoId: string,
): Promise<OpcionesPieza> {
  return get<OpcionesPieza>(
    `/api/orders/${ordenId}/details/${detalleId}/pieces/options?requisito_id=${encodeURIComponent(requisitoId)}`,
  );
}

/**
 * DEC-AJ-14: «Elegir pieza» o «Sustituir» (PIEZA_ELEGIR). Sustituir exige
 * motivo; con la pieza reservada, la API libera y reserva en una sola
 * operación (sin disponible, 409 y nada cambia).
 */
export function elegirPieza(
  ordenId: string,
  detalleId: string,
  usuarioId: string,
  requisitoId: string,
  insumoId: string,
  motivo: string | null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/details/${detalleId}/pieces`, {
    usuario_id: usuarioId,
    requisito_id: requisitoId,
    insumo_id: insumoId,
    motivo,
  });
}

/** Tipo reservado de «Otros — Reparación no tipificada». */
export const TIPO_REPARACION_OTROS = "TR-OTROS";

/** Descripción y precio manual de un trabajo «Otros». */
export interface TrabajoOtros {
  descripcion: string;
  /** P-50 (DEC-AJ-96): sin precio, queda «Precio pendiente de definición». */
  precio?: string;
}

/**
 * Ingreso inicial de Cliente Externo (Recepción), en una sola operación:
 * confirma la recepción, finaliza la definición, registra la autorización
 * de los trabajos cargados y emite el comprobante de ingreso. Un reintento
 * no duplica nada. No registra que el cliente lo recibió.
 */
export function generarComprobanteIngreso(
  ordenId: string,
  usuarioId: string,
  canal: CanalComunicacion = "PRESENCIAL",
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/documents/intake-receipt`, {
    usuario_id: usuarioId,
    canal,
  });
}

/** Cambiar la prioridad de una Orden en cola o en reparación. */
export function cambiarPrioridad(
  ordenId: string,
  usuarioId: string,
  prioridad: number,
  motivo: string | null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/priority`, {
    usuario_id: usuarioId,
    prioridad,
    motivo,
  });
}

/**
 * Aplicar, cambiar (o quitar, con `tipo: null`) el ajuste comercial: un
 * descuento o una cortesía, de la Orden o de un trabajo (DEC-AJ-10).
 */
export function aplicarDescuento(
  ordenId: string,
  usuarioId: string,
  tipo: TipoDescuento | null,
  valor: string | null,
  motivo: string,
  clase: ClaseAjuste = "DESCUENTO",
  detalleId: string | null = null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/discount`, {
    usuario_id: usuarioId,
    tipo,
    valor,
    motivo,
    clase,
    detalle_id: detalleId,
  });
}

/**
 * DEC-AJ-10: revertir el ajuste vigente de un destino (vuelve a regir el
 * anterior). Exige el permiso de reversión y motivo.
 */
export function revertirAjuste(
  ordenId: string,
  ajusteId: string,
  usuarioId: string,
  motivo: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/adjustments/${ajusteId}/revert`, {
    usuario_id: usuarioId,
    motivo,
  });
}

/**
 * DEC-AJ-10: corregir el ajuste vigente: lo revierte y registra el correcto
 * en una sola operación, enlazados.
 */
export function corregirAjuste(
  ordenId: string,
  ajusteId: string,
  usuarioId: string,
  tipo: TipoDescuento,
  valor: string,
  clase: ClaseAjuste,
  motivo: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/adjustments/${ajusteId}/correct`, {
    usuario_id: usuarioId,
    tipo,
    valor,
    clase,
    motivo,
  });
}

/**
 * D-G7 (DEC-AJ-93): ajustar la garantía de la Orden (antes de la entrega),
 * con motivo. Se copia a sus trabajos; el check-in posterior no la pisa.
 */
export function ajustarGarantiaOrden(
  ordenId: string,
  usuarioId: string,
  dias: number,
  motivo: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/warranty`, {
    usuario_id: usuarioId,
    dias,
    motivo,
  });
}

/** Ajustar el plazo de garantía de un trabajo (antes de la entrega). */
export function ajustarGarantia(
  ordenId: string,
  detalleId: string,
  usuarioId: string,
  dias: number,
  motivo: string,
): Promise<Orden> {
  return post<Orden>(
    `/api/orders/${ordenId}/details/${detalleId}/warranty`,
    { usuario_id: usuarioId, dias, motivo },
  );
}

/**
 * Cierra la carga de Detalles (Recepción): [050 -> 060] -> 080 -> 090 ->
 * 140 | 100. Exige al menos un Detalle; en el camino de revisión no
 * regenera el comprobante.
 */
export function finalizarDefinicion(
  ordenId: string,
  usuarioId: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/definition/finalize`, {
    usuario_id: usuarioId,
  });
}

/** PROC-REP-150 -> 170 (Coordinador). */
export function encolar(
  ordenId: string,
  usuarioId: string,
  prioridad: number,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/queue`, {
    usuario_id: usuarioId,
    prioridad,
  });
}

/** PROC-REP-172 -> 180 (Técnico). */
export function tomarOrden(
  ordenId: string,
  usuarioId: string,
  estacionId: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/take`, {
    usuario_id: usuarioId,
    estacion_id: estacionId,
  });
}

/** PROC-REP-181 -> 174 -> 185: reserva real (Técnico). */
export function iniciarDetalle(
  ordenId: string,
  detalleId: string,
  usuarioId: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/details/${detalleId}/start`, {
    usuario_id: usuarioId,
  });
}

/** PROC-REP-190 -> 200 -> 210 -> 211 (Técnico propietario). */
export function completarEjecucion(
  ordenId: string,
  ejecucionId: string,
  usuarioId: string,
  insumosUtilizados: InsumoUtilizado[],
  observaciones: string | null,
): Promise<Orden> {
  return post<Orden>(
    `/api/orders/${ordenId}/executions/${ejecucionId}/complete`,
    {
      usuario_id: usuarioId,
      insumos_utilizados: insumosUtilizados,
      observaciones,
    },
  );
}

/**
 * PROC-REP-190 -> 200 (Interrumpido) -> 210 -> 211 (Técnico propietario,
 * VAR-REP-003). `insumosUtilizados` es lo realmente usado hasta ahora.
 */
export function interrumpirEjecucion(
  ordenId: string,
  ejecucionId: string,
  usuarioId: string,
  insumosUtilizados: InsumoUtilizado[],
  motivo: string,
  observaciones: string | null,
  estadoTrabajo: string | null = null,
  reversible: boolean | null = null,
  motivoCodigo: string | null = null,
): Promise<Orden> {
  // DC07B: si el cliente pidió desistir, el backend exige cómo quedó el
  // trabajo y si se puede revertir.
  return post<Orden>(
    `/api/orders/${ordenId}/executions/${ejecucionId}/interrupt`,
    {
      usuario_id: usuarioId,
      insumos_utilizados: insumosUtilizados,
      motivo,
      observaciones,
      estado_trabajo: estadoTrabajo,
      reversible,
      motivo_codigo: motivoCodigo,
    },
  );
}

/**
 * PROC-REP-190 -> 200 ("Requiere redefinicion") -> 210 -> 211 [-> 125]
 * (EXC-REP-004). Técnico propietario; el motivo es obligatorio.
 */
export function requerirRedefinicion(
  ordenId: string,
  ejecucionId: string,
  usuarioId: string,
  insumosUtilizados: InsumoUtilizado[],
  motivo: string,
  observaciones: string | null,
): Promise<Orden> {
  return post<Orden>(
    `/api/orders/${ordenId}/executions/${ejecucionId}/requires-redefinition`,
    {
      usuario_id: usuarioId,
      insumos_utilizados: insumosUtilizados,
      motivo,
      observaciones,
    },
  );
}

/** PROC-REP-126: revisión técnica de UN Detalle pendiente (Técnico). */
export function revisarDetalle(
  ordenId: string,
  detalleId: string,
  usuarioId: string,
  resultado: string,
): Promise<Orden> {
  return post<Orden>(
    `/api/orders/${ordenId}/details/${detalleId}/technical-review`,
    { usuario_id: usuarioId, resultado },
  );
}

/**
 * PROC-REP-127 -> 080 -> 090 [-> 140 | -> 100]: el Técnico redefine el
 * mismo Detalle y se revalida la factibilidad.
 */
/**
 * PROC-REP-183 (BR-REP-035/036): evaluación técnica de un trabajo de
 * Recepción, por el técnico titular. `observaciones` es el motivo
 * (obligatorio salvo CONFIRMADO); `tipoReparacionId`, la nueva definición
 * (solo en REQUIERE_REDEFINICION, VAR-REP-019).
 */
export function evaluarDetalle(
  ordenId: string,
  detalleId: string,
  usuarioId: string,
  resultado: ResultadoEvaluacionTecnica,
  observaciones: string | null,
  tipoReparacionId: string | null,
  adicionales: string[] = [],
  manual: PedidoPrecioManual | null = null,
): Promise<Orden> {
  return post<Orden>(
    `/api/orders/${ordenId}/details/${detalleId}/evaluation`,
    {
      usuario_id: usuarioId,
      resultado,
      observaciones,
      tipo_reparacion_id: tipoReparacionId,
      // 184 -> 128: reparaciones adicionales detectadas en la evaluación.
      adicionales: adicionales.map((tipo) => ({ tipo_reparacion_id: tipo })),
      ...(manual ?? {}),
    },
  );
}

/** PROC-REP-128: el técnico registra una reparación adicional detectada. */
export function agregarTrabajoAdicional(
  ordenId: string,
  usuarioId: string,
  tipoReparacionId: string,
  observaciones: string | null,
  manual: PedidoPrecioManual | null = null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/details/additional`, {
    usuario_id: usuarioId,
    tipo_reparacion_id: tipoReparacionId,
    observaciones,
    ...(manual ?? {}),
  });
}

export function redefinirDetalle(
  ordenId: string,
  detalleId: string,
  usuarioId: string,
  tipoReparacionId: string,
  manual: PedidoPrecioManual | null = null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/details/${detalleId}/redefine`, {
    usuario_id: usuarioId,
    tipo_reparacion_id: tipoReparacionId,
    ...(manual ?? {}),
  });
}

/**
 * PROC-REP-220 -> 230, y 245 -> 240 recién cuando todos los Detalles
 * quedan APROBADO (Recepción). `detalleId` (Multi-Detalle) aprueba un
 * único Detalle; `null` preserva la aprobación en bloque.
 */
export function aprobarControl(
  ordenId: string,
  usuarioId: string,
  detalleId: string | null,
  observaciones: string | null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/control/approve`, {
    usuario_id: usuarioId,
    detalle_id: detalleId,
    observaciones,
  });
}

/** PROC-REP-212 ("No") -> 213: liberar la Orden sin terminarla (Técnico). */
export function liberarOrden(
  ordenId: string,
  usuarioId: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/release`, {
    usuario_id: usuarioId,
  });
}

/**
 * Liberar la Orden que tiene OTRO técnico: motivo y confirmación. Si hay
 * una reparación en curso, se interrumpe (`insumosUtilizados`: lo usado).
 */
export function liberarOrdenAjena(
  ordenId: string,
  usuarioId: string,
  motivo: string,
  insumosUtilizados: InsumoUtilizado[] = [],
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/release`, {
    usuario_id: usuarioId,
    motivo,
    confirmado: true,
    insumos_utilizados: insumosUtilizados,
  });
}

/** PROC-REP-250 -> 260 -> 265 [-> 266] (Recepción). */
export function notificar(
  ordenId: string,
  usuarioId: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/notify`, {
    usuario_id: usuarioId,
  });
}

/**
 * Registra un Pago (FEAT-REP-007 / BR-REP-017). `metodo` es un ID del
 * catálogo de medios; `operacionId` identifica el envío para que un
 * reintento no lo duplique.
 */
export function registrarPago(
  ordenId: string,
  usuarioId: string,
  monto: string,
  metodo: string,
  referencia: string | null = null,
  operacionId: string | null = null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/payments`, {
    usuario_id: usuarioId,
    monto,
    metodo,
    referencia,
    operacion_id: operacionId,
  });
}

/** Anula un Pago registrado por error (Administración, con motivo). */
export function anularPago(
  ordenId: string,
  pagoId: string,
  usuarioId: string,
  motivo: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/payments/${pagoId}/void`, {
    usuario_id: usuarioId,
    motivo,
  });
}

export interface DatosDevolucionDinero {
  pago_id: string;
  monto: string;
  medio: string;
  motivo: string;
  referencia: string | null;
  operacion_id: string | null;
}

/** Devuelve dinero al cliente desde un Pago (saldo a favor, BR-REP-038). */
export function devolverDinero(
  ordenId: string,
  usuarioId: string,
  datos: DatosDevolucionDinero,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/refunds`, {
    usuario_id: usuarioId,
    ...datos,
  });
}

/** Quién retira el equipo y cómo se identifica (sin firma digital). */
export interface DatosRetiro {
  recibido_por: string;
  identificacion_receptor: string | null;
  observaciones: string | null;
}

/**
 * La entrega (DEC-AJ-09, P-05): si retira otra persona; si es así, su
 * nombre, apellido y teléfono (obligatorios). Sin vínculo, DNI ni
 * autorización. Si todavía falta, el check-in va en la misma confirmación
 * (DEC-AJ-04): si se pudieron verificar las funciones básicas.
 */
export interface DatosEntrega {
  retira_otra_persona: boolean;
  retira_nombre: string | null;
  retira_apellido: string | null;
  retira_telefono: string | null;
  observaciones: string | null;
  checkin?: boolean | null;
  /** DEC-AJ-94: el resultado con su causa (con él, `checkin` se deriva). */
  checkin_resultado?: ResultadoCheckin | null;
}

/**
 * Sube UNA foto del equipo (cualquier usuario operativo). La imagen va al
 * almacenamiento privado; la Orden registra quién la subió y cuándo.
 */
export function subirFoto(
  ordenId: string,
  usuarioId: string,
  foto: Blob,
  nombre: string | null,
): Promise<Orden> {
  const consulta = new URLSearchParams({ usuario_id: usuarioId });
  if (nombre) consulta.set("nombre", nombre);
  return postArchivo<Orden>(`/api/orders/${ordenId}/photos?${consulta}`, foto);
}

/**
 * La imagen de una foto. Se descarga con la sesión (el backend la exige):
 * un `<img src>` directo no enviaría el token.
 */
export function descargarFoto(ordenId: string, fotoId: string): Promise<Blob> {
  return getArchivo(`/api/orders/${ordenId}/photos/${fotoId}`);
}

/**
 * VAL-30 (DEC-AJ-39): «Registrar Check-in» desde la Orden (Recepción o
 * Administración), después del alta y antes de la entrega: Verificado o No
 * verificable, con una observación opcional. Define la garantía de cada
 * trabajo sin pisar los plazos ajustados a mano. Corregirlo exige motivo.
 */
export function registrarCheckin(
  ordenId: string,
  usuarioId: string,
  resultado: ResultadoCheckin,
  motivo: string | null = null,
  observaciones: string | null = null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/checkin`, {
    usuario_id: usuarioId,
    resultado,
    motivo,
    observaciones,
  });
}

/**
 * [250] [269] [265] 280 -> 270 -> EVT-REP-999 (Administración o
 * Recepción), en una sola confirmación. Exige saldo 0, la custodia
 * confirmada y el check-in (Cliente Externo con trabajos realizados: si
 * falta, va en `checkin`). Si retira otra persona, su nombre, apellido y
 * teléfono; emite el Comprobante de entrega y garantía.
 */
export function entregar(
  ordenId: string,
  usuarioId: string,
  retiro: DatosEntrega,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/deliver`, {
    usuario_id: usuarioId,
    ...retiro,
  });
}

/**
 * PROC-REP-250 -> 290 (HP-REP-002, RT_INTERNO).
 *
 * PROC-REP-290 es `actor: ACT-SYSTEM`: no hay actor humano que
 * autorizar, así que este comando no envía `usuario_id`.
 */
export function informarRt(ordenId: string): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/inform-rt`, {});
}

/**
 * PROC-REP-035 -> 040 -> 045 (No) -> 055 -> 050 -> 060 (Recepción,
 * HP-REP-003). Una única garantía para 1..N Detalles de la Orden origen
 * ENTREGADA. Devuelve la NUEVA Orden, EN_REVISION y sin Detalles: la
 * revisión técnica es obligatoria. La Orden origen no se modifica.
 */
export function iniciarGarantiaRma(
  ordenOrigenId: string,
  usuarioId: string,
  detalleOrigenIds: string[],
  excepciones: ExcepcionPedida[] = [],
): Promise<Orden> {
  // PROC-REP-036 (DC15B): cada trabajo vencido solo se admite con su
  // excepción y su motivo; la autorizan Recepción, Coordinación RMA o
  // Administración (DEC-IT1-01/03). El backend lo valida.
  return post<Orden>(`/api/orders/${ordenOrigenId}/warranty-rma`, {
    usuario_id: usuarioId,
    detalle_origen_ids: detalleOrigenIds,
    excepciones,
  });
}

/**
 * PROC-REP-045 (No) -> 055 -> 050 [-> 060] (Recepción, VAR-REP-001/002).
 * DEC-AJ-05: es el ingreso sin trabajos; en Cliente Externo el comprobante
 * de recepción confirma la custodia en el mismo acto. Un reintento sobre la
 * Orden ya enviada la devuelve sin cambios.
 */
export function enviarARevision(
  ordenId: string,
  usuarioId: string,
  motivo?: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/send-to-review`, {
    usuario_id: usuarioId,
    ...(motivo ? { motivo } : {}),
  });
}

/**
 * VAL-20 (DEC-AJ-29): el alta de Cliente Externo recibe el equipo
 * (confirmación física y comprobante de recepción) sin enviarlo a revisión.
 */
export function recibirEquipoEnElAlta(
  ordenId: string,
  usuarioId: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/reception/intake`, {
    usuario_id: usuarioId,
  });
}

/** PROC-REP-065 (Técnico): registra el resultado de la revisión. */
export function realizarRevision(
  ordenId: string,
  usuarioId: string,
  resultado: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/technical-review`, {
    usuario_id: usuarioId,
    resultado,
  });
}

/**
 * PROC-REP-068 (Sí) -> 075 (Recepción): agrega UN Detalle luego de la
 * revisión. En una garantía RMA, `detalleOrigenId` indica a cuál de sus
 * Detalles origen corresponde (`null` fuera de una garantía).
 */
export function definirReparacionDesdeRevision(
  ordenId: string,
  usuarioId: string,
  tipoReparacionId: string,
  detalleOrigenId: string | null,
  otros: TrabajoOtros | null = null,
  manual: PedidoPrecioManual | null = null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/review/details`, {
    usuario_id: usuarioId,
    tipo_reparacion_id: tipoReparacionId,
    detalle_origen_id: detalleOrigenId,
    ...(otros ?? {}),
    ...(manual ?? {}),
  });
}

/**
 * PROC-REP-068 (No) -> 069 (Recepción): la revisión concluye
 * SIN_REPARACION. El motivo es obligatorio. El cierre sigue según el
 * Origen (notificar o informar a Gestión RT).
 */
export function finalizarSinReparacion(
  ordenId: string,
  usuarioId: string,
  motivo: string,
  observaciones: string | null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/review/without-repair`, {
    usuario_id: usuarioId,
    motivo,
    observaciones,
  });
}

/**
 * PROC-REP-110 (No) -> 120 (EXC-REP-001). Evento de sistema: sin
 * `usuario_id`. Solo válido desde PROC-REP-100.
 */
export function esperarRecursos(ordenId: string): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/resources/wait`, {});
}

/**
 * Impacto en el stock de forzar el Detalle (E3, solo lectura): stock
 * físico, reservado por otras Órdenes y por esta, disponible, requerido y
 * disponible resultante. Es lo que se muestra antes de confirmar.
 */
export function obtenerImpactoOverride(
  ordenId: string,
  detalleId: string,
): Promise<ImpactoOverride> {
  return get<ImpactoOverride>(
    `/api/orders/${ordenId}/details/${detalleId}/resources/override-preview`,
  );
}

/**
 * Override de recursos de UN Detalle bloqueado (Coordinador RMA,
 * BR-REP-003): capacidad transversal, también con factibilidad parcial.
 * Solo con la Orden detenida en PROC-REP-100 continúa 110 (Sí) -> 130 ->
 * 140. El motivo es obligatorio. Solo registra la autorización: no
 * reserva ni descuenta stock, ni toca reservas de otras Órdenes.
 *
 * E3: `confirmado` es la confirmación explícita del impacto mostrado; sin
 * ella el backend no aplica nada (409 CONFIRMACION_REQUERIDA).
 */
export function overrideRecursos(
  ordenId: string,
  detalleId: string,
  usuarioId: string,
  motivo: string,
  confirmado: boolean,
): Promise<Orden> {
  return post<Orden>(
    `/api/orders/${ordenId}/details/${detalleId}/resources/override`,
    { usuario_id: usuarioId, motivo, confirmado },
  );
}

/**
 * PROC-REP-120 -> 080 -> 090 [-> 140] (EXC-REP-001). Evento de sistema:
 * sin `usuario_id`. Solo válido desde PROC-REP-120.
 */
export function revalidarRecursos(ordenId: string): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/resources/revalidate`, {});
}

/**
 * Rechaza el control de UN Detalle (PROC-REP-230 "No" -> 235): se reabre
 * para retrabajo y la Orden vuelve a la cola. Motivo obligatorio.
 */
export function rechazarControl(
  ordenId: string,
  usuarioId: string,
  detalleId: string,
  motivo: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/control/reject`, {
    usuario_id: usuarioId,
    detalle_id: detalleId,
    motivo,
  });
}

/** Cancela UN Detalle pendiente (PROC-REP-300). Motivo obligatorio. */
export function cancelarDetalle(
  ordenId: string,
  detalleId: string,
  usuarioId: string,
  motivo: string,
  motivoCodigo: string | null = null,
): Promise<Orden> {
  // DEC-MI-15: `motivoCodigo` del catálogo; `motivo`, su descripción.
  return post<Orden>(`/api/orders/${ordenId}/details/${detalleId}/cancel`, {
    usuario_id: usuarioId,
    motivo,
    motivo_codigo: motivoCodigo,
  });
}

/**
 * Anula la Orden (REQ001): cancela lo pendiente; se cierra en el acto o al
 * devolver el equipo y el dinero.
 */
export function cancelarOrden(
  ordenId: string,
  usuarioId: string,
  motivo: string,
  motivoCodigo: string | null,
  solicitadaPor: "CLIENTE" | "INTERNA",
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/cancel`, {
    usuario_id: usuarioId,
    motivo,
    motivo_codigo: motivoCodigo,
    solicitada_por: solicitadaPor,
  });
}

/**
 * Decisión del cliente sobre uno o varios Detalles (PROC-REP-046/047).
 * Un Detalle sin respuesta no se envía: sigue pendiente. Cada decisión
 * lleva la versión de la definición que se le presentó al cliente.
 */
export function registrarDecisionCliente(
  ordenId: string,
  usuarioId: string,
  canal: CanalComunicacion,
  observaciones: string | null,
  decisiones: DecisionDetalle[],
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/authorizations`, {
    usuario_id: usuarioId,
    canal,
    observaciones,
    decisiones,
  });
}

/**
 * El cliente desiste de trabajos ya autorizados: de UN Detalle o, con
 * `detalleId` en `null`, de todos los cancelables (los pendientes se
 * rechazan). Si algo lo impide, el backend responde 409 y no cancela nada.
 */
export function desistir(
  ordenId: string,
  detalleId: string | null,
  usuarioId: string,
  canal: CanalComunicacion,
  motivo: string,
): Promise<Orden> {
  const ruta = detalleId
    ? `/api/orders/${ordenId}/details/${detalleId}/withdrawal`
    : `/api/orders/${ordenId}/withdrawal`;
  return post<Orden>(ruta, { usuario_id: usuarioId, canal, motivo });
}

/** Devolución física del equipo de una Orden CANCELADA (PROC-REP-270). */
export function registrarDevolucion(
  ordenId: string,
  usuarioId: string,
  retiro: DatosRetiro,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/return-equipment`, {
    usuario_id: usuarioId,
    ...retiro,
  });
}

// --- Recepción física y custodia ---------------------------------------

/**
 * Registra o corrige los datos del ingreso (antes de confirmar la
 * recepción). La versión anterior se conserva.
 */
export function registrarRecepcion(
  ordenId: string,
  usuarioId: string,
  datos: DatosRecepcion,
  equipo: DatosEquipo | null,
  motivo: string | null = null,
): Promise<Orden> {
  return put<Orden>(`/api/orders/${ordenId}/reception`, {
    usuario_id: usuarioId,
    ...datos,
    equipo,
    motivo,
  });
}

/**
 * DEC-AJ-06: registra el IMEI real de un equipo que ingresó sin él, también
 * con la custodia confirmada y hasta la entrega, con motivo. El IMEI va en
 * el cuerpo, nunca en la URL (P1-18). Si coincide con otro Equipo responde
 * 409 `CONFIRMACION_REQUERIDA`: con `confirmado` se registra igual, sin
 * vincularlos.
 */
export function registrarImeiReal(
  ordenId: string,
  usuarioId: string,
  imei: string,
  motivo: string,
  confirmado = false,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/real-imei`, {
    usuario_id: usuarioId,
    imei,
    motivo,
    confirmado,
  });
}

/**
 * P-41 (REQ005.1): editar marca, modelo, variante, color, IMEI y número de
 * serie del equipo, hasta la entrega, con motivo. Si el IMEI coincide con
 * otro Equipo responde 409 `CONFIRMACION_REQUERIDA`: con `confirmado` se
 * registra igual, sin vincularlos. Los comprobantes emitidos no cambian.
 */
export function editarEquipo(
  ordenId: string,
  usuarioId: string,
  equipo: DatosEquipo,
  motivo: string,
  confirmado = false,
): Promise<Orden> {
  return put<Orden>(`/api/orders/${ordenId}/equipment`, {
    usuario_id: usuarioId,
    equipo,
    motivo,
    confirmado,
  });
}

/**
 * REQ017 (F1): corregir la falla declarada, el estado físico y las
 * observaciones del ingreso con la recepción confirmada, hasta la entrega.
 * Lo que no viene queda como estaba; el motivo es obligatorio.
 */
export function corregirIngreso(
  ordenId: string,
  usuarioId: string,
  datos: { falla_reportada?: string; estado_fisico?: string; observaciones?: string },
  motivo: string,
): Promise<Orden> {
  return put<Orden>(`/api/orders/${ordenId}/reception/correction`, {
    usuario_id: usuarioId,
    ...datos,
    motivo,
  });
}

/** REQ005: el cliente de la Orden con sus datos de hoy. */
export function clienteVigente(ordenId: string): Promise<Cliente> {
  return get<Cliente>(`/api/orders/${ordenId}/client`);
}

/** REQ005: corregir los datos del cliente, con la Orden en cualquier estado. */
export function editarCliente(
  ordenId: string,
  usuarioId: string,
  datos: Pick<Cliente, "nombre_apellido" | "telefono" | "email">,
): Promise<Orden> {
  return put<Orden>(`/api/orders/${ordenId}/client`, { usuario_id: usuarioId, ...datos });
}

/** El equipo quedó físicamente en el local (custodia). */
export function confirmarRecepcion(
  ordenId: string,
  usuarioId: string,
  observaciones: string | null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/reception/confirm`, {
    usuario_id: usuarioId,
    observaciones,
  });
}

/**
 * El equipo nunca ingresó (Orden cancelada, motivo obligatorio). Sin equipo
 * que devolver, la Orden cierra o espera la devolución del saldo a favor.
 */
export function registrarEquipoNoRecibido(
  ordenId: string,
  usuarioId: string,
  motivo: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/reception/not-received`, {
    usuario_id: usuarioId,
    motivo,
  });
}

/** Observación complementaria del ingreso (no reemplaza nada). */
export function agregarObservacionRecepcion(
  ordenId: string,
  usuarioId: string,
  texto: string,
  interna = false,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/reception/notes`, {
    usuario_id: usuarioId,
    texto,
    interna,
  });
}

// --- Documentos ----------------------------------------------------------

/** Documentos emitidos (con contenido) y qué se puede previsualizar. */
export function obtenerDocumentos(ordenId: string): Promise<DocumentosDeOrden> {
  return get<DocumentosDeOrden>(`/api/orders/${ordenId}/documents`);
}

export function obtenerDocumento(
  ordenId: string,
  documentoId: string,
): Promise<DocumentoEmitido> {
  return get<DocumentoEmitido>(
    `/api/orders/${ordenId}/documents/${documentoId}`,
  );
}

/** Contenido con los datos vigentes. No emite ni guarda nada. */
export function vistaPreviaDocumento(
  ordenId: string,
  tipo: TipoDocumento,
): Promise<VistaPreviaDocumento> {
  return get<VistaPreviaDocumento>(
    `/api/orders/${ordenId}/documents/preview/${tipo}`,
  );
}

/**
 * Comprobante de los trabajos autorizados (Recepción). Solo a pedido: si
 * lo autorizado no cambió, el backend devuelve la versión vigente sin
 * duplicarla.
 */
export function emitirComprobanteAutorizacion(
  ordenId: string,
  usuarioId: string,
): Promise<Orden> {
  return post<Orden>(
    `/api/orders/${ordenId}/documents/authorization-receipt`,
    { usuario_id: usuarioId },
  );
}

/** El PDF de un documento emitido (hoy, el comprobante de autorización). */
export function obtenerPdfDocumento(
  ordenId: string,
  documentoId: string,
  /** REQ027 (DEC-AJ-103): solo la impresión del comprobante de ingreso pide
   * el PIN vigente (si existe y el usuario puede verlo). Nunca la descarga
   * ni WhatsApp. */
  impresionConPin: { usuarioId: string } | null = null,
): Promise<Blob> {
  const ruta = `/api/orders/${ordenId}/documents/${documentoId}/pdf`;
  if (impresionConPin === null) return getArchivo(ruta);
  return obtenerPdfParaImprimir(ordenId, documentoId, impresionConPin.usuarioId).then(
    (impresion) => impresion.pdf,
  );
}

/** REQ027 (DEC-AJ-103): el PDF para imprimir con el PIN vigente. `pinIlegible`:
 * el equipo tiene PIN pero no se pudo leer, y el PDF salió sin él. */
export async function obtenerPdfParaImprimir(
  ordenId: string,
  documentoId: string,
  usuarioId: string,
): Promise<{ pdf: Blob; pinIlegible: boolean }> {
  const consulta = new URLSearchParams({ usuario_id: usuarioId, con_pin: "true" });
  const { archivo, encabezados } = await getArchivoConEncabezados(
    `/api/orders/${ordenId}/documents/${documentoId}/pdf?${consulta.toString()}`,
  );
  return { pdf: archivo, pinIlegible: encabezados.get("X-Aviso-Pin") === "ILEGIBLE" };
}

/** REQ024 (DEC-AJ-100): marca o desmarca «Es una garantía» (informativo). */
export function marcarIndicadorGarantia(
  ordenId: string,
  usuarioId: string,
  esGarantia: boolean,
  motivo: string | null = null,
): Promise<Orden> {
  return put<Orden>(`/api/orders/${ordenId}/warranty-indicator`, {
    usuario_id: usuarioId,
    es_garantia: esGarantia,
    motivo,
  });
}

/** REQ025 (DEC-AJ-101): Garantía RMA -> cliente externo, la misma Orden. */
export function reclasificarOrden(
  ordenId: string,
  usuarioId: string,
  motivo: string | null,
): Promise<Orden> {
  // D4 (PO, 29/12/2026): «Es una garantía» se desmarca siempre.
  return post<Orden>(`/api/orders/${ordenId}/reclassification`, {
    usuario_id: usuarioId,
    motivo,
  });
}

/** Versión nueva del comprobante de recepción (con motivo si ya hay una). */
export function emitirComprobanteRecepcion(
  ordenId: string,
  usuarioId: string,
  motivo: string | null,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/documents/reception-receipt`, {
    usuario_id: usuarioId,
    motivo,
  });
}

/** PROC-REP-270 reutilizado (HP-REP-002, RT_INTERNO -> EVT-REP-999). */
export function devolverRt(
  ordenId: string,
  usuarioId: string,
): Promise<Orden> {
  return post<Orden>(`/api/orders/${ordenId}/return-rt`, {
    usuario_id: usuarioId,
  });
}

/**
 * REQ023 (DEC-AJ-99): edición administrativa de una Orden entregada. Todas
 * las operaciones se guardan juntas o ninguna; `versionEsperada` es la
 * `version_edicion` de la Orden que se editó (409 ORDEN_MODIFICADA si
 * cambió). `vistaPreviaEdicion` aplica todo en memoria y no guarda.
 */
export function vistaPreviaEdicion(
  ordenId: string,
  usuarioId: string,
  versionEsperada: string,
  operaciones: OperacionEdicion[],
  motivo: string | null,
): Promise<ResultadoEdicion> {
  return post<ResultadoEdicion>(
    `/api/orders/${ordenId}/administrative-edit/preview`,
    {
      usuario_id: usuarioId,
      version_esperada: versionEsperada,
      operaciones,
      motivo,
    },
  );
}

export function guardarEdicion(
  ordenId: string,
  usuarioId: string,
  versionEsperada: string,
  operaciones: OperacionEdicion[],
  motivo: string | null,
): Promise<ResultadoEdicion> {
  return post<ResultadoEdicion>(`/api/orders/${ordenId}/administrative-edit`, {
    usuario_id: usuarioId,
    version_esperada: versionEsperada,
    operaciones,
    motivo,
  });
}
