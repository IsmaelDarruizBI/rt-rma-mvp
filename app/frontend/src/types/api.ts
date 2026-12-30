/**
 * Tipos de la API del MVP.
 *
 * Espejan los DTOs de `app/backend/app/api/schemas.py`. Los importes y
 * cantidades viajan como string porque el backend usa Decimal: se
 * convierten a number solo para mostrarlos, nunca para operar.
 */

export type EstadoWorkflow =
  | "REQUERIMIENTO"
  | "EN_REVISION"
  | "HABILITADA"
  | "EN_COLA"
  | "EN_REPARACION"
  | "REPARACION_LISTA"
  | "ENTREGADA"
  /** Todos los Detalles cancelados, o cancelada sin Detalles. No es ENTREGADA. */
  | "CANCELADA";

export type OrigenOrden =
  | "CLIENTE_EXTERNO"
  | "RT_INTERNO"
  | "RMA_GARANTIA_REPARACION";

/** BR-REP-016: condición comercial derivada del Origen, no del Detalle. */
export type CondicionComercial =
  | "COBRABLE"
  | "NO_COBRABLE_AL_CLIENTE"
  | "NO_COBRABLE";

export type EstadoPago = "PENDIENTE" | "PARCIAL" | "PAGADO" | "SALDO_A_FAVOR";

/**
 * Momento comercial del cobro. Distinto del medio (`metodo`). `PAGO` es el
 * valor anterior a PARCIAL/FINAL: solo aparece en datos viejos.
 */
export type TipoPago = "ANTICIPO" | "PARCIAL" | "FINAL" | "PAGO";

/** Lectura de la cuenta de la Orden, derivada por el backend. */
export type SituacionFinanciera =
  | "NO_COBRABLE"
  | "SALDO_PENDIENTE"
  | "SALDO_A_FAVOR"
  | "SALDADA"
  /** P-50: lo definido está cubierto, pero faltan precios por definir. */
  | "SALDO_PARCIAL_CERO"
  | "SIN_MOVIMIENTOS";

/** Medio de pago o de devolución (catálogo configurable). */
/**
 * Prioridad de la Orden (catálogo del backend): 1 Urgente … 4 Normal.
 * Cuanto menor el número, mayor la prioridad; la convención vive en
 * `app/domain/prioridad.py`.
 */
export interface Prioridad {
  valor: number;
  nombre: string;
  /** La que propone el formulario al priorizar (4 — Normal). */
  predeterminada: boolean;
}

export interface MedioPago {
  id: string;
  nombre: string;
  activo: boolean;
  admite_devolucion: boolean;
  /** UX-08: recargo porcentual del medio ("0": sin recargo). */
  recargo_porcentaje?: string;
}

/** COMPLETO y CANCELADO son terminales. Un CANCELADO no se cobra ni se borra. */
export type EstadoDetalle = "DEFINIDO" | "EN_PROGRESO" | "COMPLETO" | "CANCELADO";

/**
 * Condición de bloqueo del Detalle, enviada por el backend. Es una
 * dimensión independiente del estado: la UI nunca la infiere del stock.
 * `REQUIERE_DEFINICION` se muestra pero su flujo no está implementado.
 */
export type CondicionDetalle =
  | "SIN_BLOQUEO"
  | "REQUIERE_DEFINICION"
  | "BLOQUEADO_POR_RECURSOS";

/** Control VIGENTE: tras un rechazo vuelve a PENDIENTE hasta el retrabajo. */
export type EstadoControl = "PENDIENTE" | "APROBADO";

/** Resultado de UN control registrado (aprobación o rechazo). */
export type ResultadoControl = "APROBADO" | "RECHAZADO";

/** Un control técnico tal como ocurrió (E14: nunca se reemplaza). */
export interface ControlTecnico {
  resultado: ResultadoControl;
  usuario_id: string;
  fecha: string;
  observaciones: string | null;
  ejecucion_id: string | null;
}

/** Quién canceló el Detalle, cuándo y por qué (PROC-REP-300/305). */
export interface Cancelacion {
  usuario_id: string;
  fecha: string;
  motivo: string;
  /**
   * INTERNA; RECHAZO_CLIENTE (rechazó la propuesta pendiente) o
   * DESISTIMIENTO_CLIENTE (la había autorizado y desistió después).
   */
  origen: OrigenCancelacion;
}

export type OrigenCancelacion =
  | "INTERNA"
  | "RECHAZO_CLIENTE"
  | "DESISTIMIENTO_CLIENTE";

/** Decisión que se REGISTRA: "sin respuesta" no es una decisión. */
export type ResultadoAutorizacion = "AUTORIZADO" | "RECHAZADO";

/** Canal provisorio del MVP (BR-REP-028 deja el canal pendiente). */
export type CanalComunicacion =
  | "PRESENCIAL"
  | "TELEFONO"
  | "WHATSAPP"
  | "EMAIL"
  | "OTRO";

/** Estado derivado por el backend para la definición vigente del Detalle. */
export type EstadoAutorizacion =
  | "NO_REQUERIDA"
  | "PENDIENTE"
  | "AUTORIZADO"
  | "RECHAZADO"
  | "SIN_DECISION";

/** Dónde está el Detalle respecto de la decisión del cliente (derivado). */
export type SituacionAutorizacion =
  | "NO_REQUERIDA"
  | "PENDIENTE_AUTORIZACION"
  | "AUTORIZADO_FACTIBLE"
  | "AUTORIZADO_SIN_STOCK"
  | "REQUIERE_REDEFINICION"
  | "EN_EJECUCION"
  | "COMPLETO"
  | "CANCELADO_POR_RECHAZO"
  | "CANCELADO_POR_DESISTIMIENTO"
  | "CANCELADO";

/** Una decisión del cliente registrada (PROC-REP-046). Nunca se reemplaza. */
/**
 * VAL-15 (DEC-AJ-23): cómo se registró una autorización. Recepción registra
 * la decisión (con canal) o el trabajo lo agregó Recepción y quedó
 * autorizado al agregarlo (sin canal).
 */
/** DEC-AJ-98: AUTOMATICA, autorizado al definirse con precio. */
export type OrigenAutorizacion =
  | "DECISION_REGISTRADA"
  | "TRABAJO_DE_RECEPCION"
  | "AUTOMATICA";

export interface AutorizacionCliente {
  version_definicion: number;
  resultado: ResultadoAutorizacion;
  usuario_id: string;
  fecha: string;
  /** Vacío en la autorización de un trabajo que agregó Recepción. */
  canal: CanalComunicacion | null;
  observaciones: string | null;
  /** Ausente en una respuesta anterior: DECISION_REGISTRADA. */
  origen?: OrigenAutorizacion;
}

/**
 * Qué haría hoy el desistimiento total del cliente (lo calcula el backend):
 * pendientes que se rechazan, autorizados que se cancelan, lo COMPLETO que
 * se conserva y lo que lo impide (con eso no se aplica nada).
 */
export interface Desistimiento {
  rechazables: string[];
  desistibles: string[];
  conservados: string[];
  bloqueantes: { detalle_id: string; motivo: string }[];
  /** DC07C: trabajos en reparación; el pedido total los espera. */
  en_ejecucion?: string[];
}

/** Lo que Recepción envía por cada Detalle con respuesta del cliente. */
export interface DecisionDetalle {
  detalle_id: string;
  version_definicion: number;
  resultado: ResultadoAutorizacion;
}

/** Qué se le entrega a quien retira (lo decide el backend). */
export type TipoEntrega = "REPARACION_TERMINADA" | "DEVOLUCION_SIN_REPARACION";

/**
 * Salida física del equipo (PROC-REP-270): la entrega de la Orden o la
 * devolución sin reparar de una Orden CANCELADA.
 */
export interface Devolucion {
  tipo: TipoEntrega;
  entregado_por: string;
  recibido_por: string;
  identificacion_receptor: string | null;
  /** DEC-AJ-09: si retiró otra persona y su teléfono (null: dato anterior). */
  retira_otra_persona?: boolean | null;
  telefono_receptor?: string | null;
  fecha: string;
  observaciones: string | null;
}

/**
 * Dónde está el equipo. Independiente del comprobante de recepción: emitir
 * un documento no prueba que el equipo esté en el local.
 */
export type EstadoCustodia =
  | "PENDIENTE_CONFIRMACION"
  | "SIN_REGISTRO"
  | "EN_CUSTODIA"
  | "ENTREGADO"
  | "DEVUELTO"
  | "NO_RECIBIDO";

export interface DatosRecepcion {
  estado_fisico: string | null;
  accesorios: string[];
  /** Observaciones visibles del equipo: salen en el comprobante. */
  observaciones: string | null;
  /**
   * DEC-UX-03: `observaciones` es el texto único «Observaciones del
   * equipo»; no se copia al estado físico. `false` en lo registrado antes.
   */
  observaciones_unificadas?: boolean;
  /** Solo para el personal: nunca salen en un documento. */
  notas_internas?: string | null;
  /**
   * DEC-AJ-05: lo que pide el cliente, en texto libre y aparte de las
   * observaciones del equipo. No crea trabajos: los define el técnico.
   */
  trabajo_solicitado?: string | null;
  /**
   * DEC-AJ-07: «¿Se pudieron verificar las funcionalidades del equipo?» al
   * ingresar (`null`: sin responder). Informativa: NO es el check-in de
   * entrega ni cambia la garantía.
   */
  funcionalidades_verificadas?: boolean | null;
  observaciones_verificacion?: string | null;
  /**
   * DEC-AJ-06: se marcó «IMEI no disponible» al ingresar. El IMEI quedó
   * vacío y el equipo se identifica con su `EQP-…` (provisorio).
   */
  imei_no_disponible?: boolean;
  /**
   * Check-in (verificación de funciones básicas): se registra antes de la
   * entrega y define la garantía sugerida (90 o 30 días). Solo lectura:
   * el ingreso no lo envía. Una Orden anterior puede tenerlo del ingreso.
   */
  checkin?: boolean | null;
}

/**
 * DEC-AJ-94 (REQ007.3): el resultado del check-in. «NO OK» siempre con su
 * causa: FALLA (presenta fallas) o NO_COMPROBABLE (no se pudo comprobar).
 */
export type ResultadoCheckin = "OK" | "FALLA" | "NO_COMPROBABLE";

/** Un registro del check-in antes de la entrega: resultado, quién y cuándo. */
export interface RegistroCheckin {
  realizado: boolean;
  /** DEC-AJ-94: vacío en un registro anterior (solo `realizado`). */
  resultado?: ResultadoCheckin | null;
  usuario_id: string;
  fecha: string;
  /** DEC-MI-05: motivo de una corrección. */
  motivo?: string | null;
  /** VAL-30: observación opcional del registro. */
  observaciones?: string | null;
}

/** DEC-MI-07: un dato del ingreso que cambió, con su valor anterior y el nuevo. */
export interface CambioDatoIngreso {
  campo: string;
  anterior: string | null;
  nuevo: string | null;
}

/** Datos del ingreso reemplazados por una corrección (antes o después de confirmar, REQ017). */
export interface VersionRecepcion {
  equipo: Equipo;
  datos: DatosRecepcion;
  registrado_por: string;
  registrado_en: string;
  reemplazado_por: string;
  reemplazado_en: string;
  /**
   * DEC-MI-07: motivo de la corrección y cada dato con su valor anterior y
   * el nuevo (DEC-AJ-06: también el registro del IMEI real). Vacíos en las
   * versiones anteriores.
   */
  motivo?: string | null;
  cambios?: CambioDatoIngreso[];
}

export interface Recepcion {
  /** INGRESO al crear la Orden; REGULARIZACION en una Orden anterior. */
  registro: "INGRESO" | "REGULARIZACION";
  datos: DatosRecepcion;
  registrado_por: string;
  registrado_en: string;
  versiones_anteriores: VersionRecepcion[];
  confirmacion: {
    usuario_id: string;
    fecha: string;
    observaciones: string | null;
  } | null;
  /** Decisión explícita: el equipo nunca ingresó (nunca se deduce). */
  no_recibido: { usuario_id: string; fecha: string; motivo: string } | null;
  /** `interna`: solo para el personal; nunca sale en un documento. */
  notas: {
    usuario_id: string;
    fecha: string;
    texto: string;
    interna: boolean;
  }[];
  /** Cada registro del check-in, en orden; el vigente es `datos.checkin`. */
  registros_checkin?: RegistroCheckin[];
}

export interface Custodia {
  estado: EstadoCustodia;
  /** El Origen exige confirmar la recepción (RT_INTERNO no). */
  confirmacion_requerida: boolean;
  confirmada_por: string | null;
  confirmada_en: string | null;
  /** Otro hecho: no prueba la custodia. */
  comprobante_recepcion_emitido: boolean;
  salida: Devolucion | null;
  /**
   * REQ017 (F5): datos corregidos que la Orden de Recepción vigente todavía
   * muestra con el valor anterior. Vacío: al día. Ausente en un backend
   * anterior.
   */
  orden_recepcion_desactualizada?: string[];
}

export type TipoDocumento =
  | "COMPROBANTE_RECEPCION"
  | "COMPROBANTE_ENTREGA"
  | "GARANTIA"
  | "COMPROBANTE_AUTORIZACION"
  | "COMPROBANTE_INGRESO";

/** Un descuento comercial tal como figura en un documento. */
export interface DescuentoEnDocumento {
  /** «10 %» o «$ 5000.00»: como se expresó. */
  descripcion: string;
  motivo: string;
  /** Lo que descuenta sobre el subtotal del documento. */
  importe: string;
}

/** Documento emitido, sin contenido (listado en la Orden). */
export interface DocumentoResumen {
  id: string;
  tipo: TipoDocumento;
  version: number;
  fecha_emision: string;
  usuario_id: string | null;
  motivo: string | null;
  reemplaza_a: string | null;
  /** Es la última versión emitida de su tipo. */
  vigente: boolean;
}

export interface UsuarioEnDocumento {
  id: string;
  nombre: string;
}

export interface EmpresaEnDocumento {
  nombre: string;
  razon_social: string | null;
  cuit: string | null;
  direccion: string | null;
  telefono: string | null;
  email: string | null;
  condiciones_garantia: string | null;
  /** DEC-AJ-09 (ausentes en los documentos anteriores). */
  horario?: string | null;
  pie_comprobante?: string | null;
}

/** DEC-AJ-09: un apartado numerado de un texto legal. */
export interface ApartadoTextoLegal {
  numero: number;
  lineas: string[];
  destacado: boolean;
}

export interface ContenidoTextoLegal {
  encabezado: { marca: string; titulo: string; subtitulo: string };
  apartados: ApartadoTextoLegal[];
  /** Espacios del pie que se completan a mano (firma, aclaración, fecha). */
  pie: string[];
}

/** DEC-AJ-09: una versión publicada de los términos y condiciones. */
export interface TextoLegal {
  tipo: "TERMINOS_CONDICIONES_ENTREGA";
  version: number;
  titulo: string;
  contenido: ContenidoTextoLegal;
  vigente_desde: string;
  /** `null` en la carga inicial. */
  publicado_por: string | null;
}

/**
 * DEC-AJ-10 (D-10.5): un Ajuste Comercial en un comprobante: la clase,
 * cómo se expresó y cuánto descuenta (sin motivo, usuario ni fecha).
 */
export interface AjusteEnDocumento {
  clase: ClaseAjuste;
  descripcion: string;
  importe: string;
}

export interface TrabajoEnDocumento {
  detalle_id: string;
  tipo_reparacion_id: string;
  nombre: string;
  /** `null` si la Orden no se cobra: no se muestran cobros inexistentes. */
  precio: string | null;
  detalle_origen_id: string | null;
  /** DEC-AJ-10: el ajuste del trabajo y su precio final (ausentes antes). */
  ajuste?: AjusteEnDocumento | null;
  precio_final?: string | null;
}

/** DEC-AJ-10: el ajuste de la Orden aparte (ausente en los anteriores). */
interface ConAjustesPorTrabajo {
  ajuste_orden?: AjusteEnDocumento | null;
  ajustes_por_trabajo?: boolean;
}

/**
 * DEC-AJ-93: la garantía de la Orden en un documento. `pendiente`: a definir
 * según el check-in. Vacía en los emitidos antes y en una Orden con garantía
 * por trabajo (se presentan como siempre).
 */
export interface GarantiaOrdenEnDocumento {
  pendiente: boolean;
  dias?: number | null;
  vence?: string | null;
  vence_referencia?: string | null;
  /** Garantía RMA (sin check-in, D-G14). */
  rma?: boolean;
}

/** DEC-AJ-93 y 94: lo que agregan los documentos del modelo nuevo. */
interface ConGarantiaOrden {
  garantia_orden?: GarantiaOrdenEnDocumento | null;
  resultado_checkin?: ResultadoCheckin | null;
}

interface ContenidoBase {
  empresa: EmpresaEnDocumento;
  orden_id: string;
  origen: OrigenOrden;
  fecha_ingreso: string;
  cliente: Cliente | null;
  referencia_rt: string | null;
  equipo: Equipo;
  orden_origen_id: string | null;
  detalles_reclamados: TrabajoEnDocumento[];
  /** VAL-40: la plantilla con que se emitió (sin ella: la cabecera anterior). */
  plantilla?: string | null;
  /** DEC-AJ-84: «orden-recepcion-1» en la Orden de Recepción (recepción e
   * ingreso emitidos desde la Entrega 2); sin él, el formato anterior. */
  formato?: string | null;
}

export interface ContenidoRecepcion extends ContenidoBase, ConGarantiaOrden {
  tipo: "COMPROBANTE_RECEPCION";
  estado_fisico: string | null;
  accesorios: string[];
  observaciones: string | null;
  /** DEC-UX-03 (ausente en los documentos anteriores). */
  observaciones_unificadas?: boolean;
  notas: string[];
  /** DEC-AJ-05, 07 y 06 (ausentes en los documentos anteriores). */
  trabajo_solicitado?: string | null;
  funcionalidades_verificadas?: boolean | null;
  observaciones_verificacion?: string | null;
  imei_no_disponible?: boolean;
  registrado_por: UsuarioEnDocumento | null;
  registrado_en: string | null;
  recepcion_fisica: EstadoCustodia;
  confirmada_por: UsuarioEnDocumento | null;
  confirmada_en: string | null;
  leyenda: string;
  /** DEC-AJ-84 (ausentes en los documentos anteriores). */
  checkin?: boolean | null;
  pagado?: string | null;
  saldo?: string | null;
}

export interface ContenidoEntrega
  extends ContenidoBase,
    ConAjustesPorTrabajo,
    ConGarantiaOrden {
  tipo: "COMPROBANTE_ENTREGA";
  estado_final: EstadoWorkflow;
  tipo_entrega: TipoEntrega;
  /**
   * DEC-AJ-04: «Comprobante de entrega y garantía», un solo documento con
   * la garantía de cada trabajo y los términos. Ausente en los anteriores.
   */
  entrega_y_garantia?: boolean;
  condiciones_garantia?: string | null;
  /**
   * DEC-AJ-09: la versión de los términos que se imprime con este
   * comprobante. Ausente o `null` en los anteriores (texto anterior).
   */
  terminos?: TextoLegal | null;
  resultado: string;
  fecha_entrega: string | null;
  entregado_por: UsuarioEnDocumento | null;
  recibido_por: string | null;
  identificacion_receptor: string | null;
  /** DEC-AJ-09: si retiró otra persona y su teléfono (null: dato anterior). */
  retira_otra_persona?: boolean | null;
  telefono_receptor?: string | null;
  observaciones_entrega: string | null;
  /** Si se pudieron verificar las funciones básicas antes de entregar. */
  checkin?: boolean | null;
  /** Con la garantía definitiva de cada trabajo (ausente en uno anterior). */
  trabajos_realizados: (TrabajoEnDocumento & {
    garantia_dias?: number | null;
    garantia_vence?: string | null;
    /** DEC-UX-13: recargo incorporado; se presenta `precio + recargo`. */
    recargo?: string;
  })[];
  trabajos_cancelados: (TrabajoEnDocumento & {
    motivo: string | null;
    origen_cancelacion: string | null;
  })[];
  cobrable: boolean;
  subtotal?: string | null;
  descuento?: DescuentoEnDocumento | null;
  total: string | null;
  pagado: string | null;
  devuelto: string | null;
  saldo: string | null;
  /**
   * DEC-UX-13/14 (ausentes en los documentos anteriores): los importes de
   * arriba no los incluyen; se presentan incorporados (total + incorporado,
   * pagado + cobrado, devuelto + devuelto). El saldo no cambia.
   */
  recargo_incorporado?: string;
  recargo_cobrado?: string;
  recargo_devuelto?: string;
  pagos: {
    id: string;
    fecha: string;
    tipo_pago: TipoPago;
    medio: string;
    monto: string;
    referencia: string | null;
    recargo?: string;
  }[];
  devoluciones_dinero: {
    id: string;
    pago_id: string;
    fecha: string;
    medio: string;
    monto: string;
    motivo: string;
    recargo?: string;
  }[];
}

export interface ContenidoGarantia extends ContenidoBase {
  tipo: "GARANTIA";
  /** Entrega efectiva; `null` en una vista previa anterior a la entrega. */
  fecha_inicio: string | null;
  coberturas: {
    detalle_id: string;
    tipo_reparacion_id: string;
    nombre: string;
    garantia_dias: number;
    /** Último día de garantía; `null` sin plazo o sin entrega todavía. */
    vence: string | null;
    detalle_origen_id: string | null;
    observaciones: string | null;
  }[];
  condiciones: string | null;
  observaciones_entrega: string | null;
}

/** Un trabajo autorizado, con la decisión vigente que lo autorizó. */
export interface TrabajoAutorizadoEnDocumento extends TrabajoEnDocumento {
  precio: string;
  version_definicion: number;
  autorizado_en: string;
  /** VAL-15: vacío si el trabajo lo agregó Recepción. */
  canal: CanalComunicacion | null;
  agregado_por_recepcion?: boolean;
  /** DEC-AJ-98: autorizado automáticamente al definirse con precio. */
  autorizacion_automatica?: boolean;
  registrado_por: UsuarioEnDocumento | null;
  /** DEC-AJ-84: la garantía del trabajo (ausente en los anteriores). */
  garantia_dias?: number | null;
}

/**
 * Comprobante de autorización: solo los trabajos autorizados (sin
 * pendientes, rechazados ni cancelados) y su total. No es un comprobante
 * de pago.
 */
export interface ContenidoAutorizacion
  extends ContenidoBase,
    ConAjustesPorTrabajo {
  tipo: "COMPROBANTE_AUTORIZACION";
  trabajos: TrabajoAutorizadoEnDocumento[];
  /** Con descuento: la suma de los precios, antes de descontar. */
  subtotal_autorizado?: string | null;
  descuento?: DescuentoEnDocumento | null;
  total_autorizado: string;
  leyenda: string;
  /** DEC-UX-03 (ausente en los documentos anteriores). */
  observaciones_unificadas?: boolean;
}

/**
 * Comprobante de ingreso y autorización (ingreso inicial de Cliente
 * Externo): la recepción del equipo y los trabajos autorizados con su
 * precio, el descuento y el total. Nunca incluye notas internas.
 */
export interface ContenidoIngreso
  extends ContenidoBase,
    ConAjustesPorTrabajo,
    ConGarantiaOrden {
  tipo: "COMPROBANTE_INGRESO";
  estado_fisico: string | null;
  accesorios: string[];
  observaciones: string | null;
  /** DEC-UX-03 (ausente en los documentos anteriores). */
  observaciones_unificadas?: boolean;
  notas: string[];
  checkin: boolean | null;
  /** DEC-AJ-05, 07 y 06 (ausentes en los documentos anteriores). */
  trabajo_solicitado?: string | null;
  funcionalidades_verificadas?: boolean | null;
  observaciones_verificacion?: string | null;
  imei_no_disponible?: boolean;
  registrado_por: UsuarioEnDocumento | null;
  recepcion_fisica: EstadoCustodia;
  confirmada_por: UsuarioEnDocumento | null;
  confirmada_en: string | null;
  trabajos: TrabajoAutorizadoEnDocumento[];
  subtotal: string;
  descuento: DescuentoEnDocumento | null;
  total: string;
  leyenda: string;
  /** DEC-AJ-84: la seña y el saldo (ausentes en los anteriores). */
  pagado?: string | null;
  saldo?: string | null;
  /**
   * P-50 (REQ007.6): las reparaciones con «Precio pendiente de definición»
   * (sin precio ni autorización). Con alguna, `subtotal`, `total` y `saldo`
   * suman solo los precios definidos. Ausente en los anteriores.
   */
  trabajos_precio_pendiente?: TrabajoPrecioPendienteEnDocumento[];
}

/** P-50: una reparación de la Orden de Recepción sin precio todavía. */
export interface TrabajoPrecioPendienteEnDocumento {
  detalle_id: string;
  tipo_reparacion_id: string;
  nombre: string;
  version_definicion: number;
  garantia_dias?: number | null;
}

export type ContenidoDocumento =
  | ContenidoRecepcion
  | ContenidoEntrega
  | ContenidoGarantia
  | ContenidoAutorizacion
  | ContenidoIngreso;

/** Documento emitido con su contenido, tal como se entregó. */
export interface DocumentoEmitido extends DocumentoResumen {
  orden_id: string;
  contenido: ContenidoDocumento;
}

/** `GET .../documents`. */
export interface DocumentosDeOrden {
  orden_id: string;
  cerrada: boolean;
  emitidos: DocumentoEmitido[];
  marcas: Documentos;
  previsualizables: TipoDocumento[];
}

/** `GET .../documents/preview/{tipo}`: NO está emitido. */
export interface VistaPreviaDocumento {
  orden_id: string;
  tipo: TipoDocumento;
  vista_previa: true;
  contenido: ContenidoDocumento;
}

/** INTERRUMPIDO y COMPLETADO son los resultados terminales de PROC-REP-200. */
export type EstadoEjecucion = "EN_PROGRESO" | "COMPLETADO" | "INTERRUMPIDO";

export type EstadoToma = "ACTIVA" | "CERRADA";

export type RolUsuario =
  | "ADMINISTRADOR"
  | "RECEPCION"
  | "COORDINADOR_RMA"
  | "TECNICO";

export interface Usuario {
  id: string;
  nombre: string;
  /** Rol principal (el primero de `roles`). */
  rol: RolUsuario;
  /** Todos sus roles (DC27A); los datos anteriores no lo traen. */
  roles?: RolUsuario[];
  activo: boolean;
  /** Códigos de permiso que hoy tiene (DC08). */
  permisos?: string[];
  /**
   * VAL-37: estado de su cuenta de acceso (sesión y Configuración →
   * Usuarios). Nunca hay contraseñas ni hashes.
   */
  usuario_acceso?: string | null;
  con_acceso?: boolean;
  debe_cambiar_contrasena?: boolean;
  contrasena_temporal_hasta?: string | null;
}

/** VAL-37: la contraseña temporal de un alta o un restablecimiento. */
export type ContrasenaTemporal =
  | { tipo: "FIJA_UAT" }
  /** Aleatoria: el valor se muestra una sola vez. */
  | { tipo: "ALEATORIA"; valor: string };

export interface ResultadoAcceso {
  usuario: Usuario;
  contrasena_temporal: ContrasenaTemporal | null;
}

export interface TipoReparacion {
  id: string;
  nombre: string;
  precio: string;
  puntaje: number;
  garantia_dias: number;
  activo: boolean;
  /** DEC-MI-01: plazos según el check-in y política RMA (ABI-38). */
  garantia_con_checkin?: number;
  garantia_sin_checkin?: number;
  politica_garantia_rma?: PoliticaGarantiaRma | null;
  /**
   * DEC-AJ-12: con precio por modelo, `precio` no se usa: rige
   * `precios_modelo` (código del modelo → precio) y sin precio para el
   * modelo de la Orden no hay precio de catálogo.
   */
  precio_por_modelo?: boolean;
  precios_modelo?: Record<string, string>;
  /**
   * DEC-AJ-31 y 32: el Tipo de nivel 1 (`CR-…`) y la Variante de la fila
   * (Tipo + Variante) y sus modelos compatibles vigentes. Sin clase: un
   * tipo sin clasificar, que se ofrece para cualquier modelo (`null`).
   */
  clase_id?: string | null;
  variante_id?: string | null;
  clase_nombre?: string | null;
  variante_nombre?: string | null;
  modelos_compatibles?: string[] | null;
  /** La marca que admite la Variante: APPLE u OTRAS_MARCAS. */
  alcance_marca?: AlcanceMarca | null;
  clase_activa?: boolean;
  /**
   * DEC-AJ-47 (ABI-55): `MARCAS_NO_APPLE` = la combinación Multimarca se
   * ofrece para cualquier equipo de marca conocida que no sea Apple, sin
   * filas por modelo (hoy, Diagnóstico y Limpieza y mantenimiento).
   */
  compatibilidad_general?: CompatibilidadGeneral | null;
}

export type CompatibilidadGeneral = "MARCAS_NO_APPLE";

export type AlcanceMarca = "APPLE" | "OTRAS_MARCAS";

/** Variante de Reparación (DEC-AJ-31). */
export interface VarianteReparacion {
  id: string;
  nombre: string;
  alcance_marca: AlcanceMarca;
  posicion: number;
  activo: boolean;
}

/** Tipo de Reparación de nivel 1 (DEC-AJ-31). */
export interface ClaseReparacion {
  id: string;
  nombre: string;
  descripcion: string | null;
  activo: boolean;
}

export type OrigenCompatibilidad = "GENERADA_APPLE" | "LISTADO_ORIGEN" | "MANUAL";

/** Tipo + Variante compatible con un modelo (DEC-AJ-32). */
export interface CompatibilidadReparacion {
  tipo_reparacion_id: string;
  modelo_equipo_id: string;
  activo: boolean;
  origen: OrigenCompatibilidad;
}

/** Garantía de un trabajo hecho dentro de una garantía RMA (DEC-MI-01). */
export type PoliticaGarantiaRma =
  | "NUEVO_PLAZO"
  | "PLAZO_RESTANTE"
  | "SIN_GARANTIA";

export interface Estacion {
  id: string;
  nombre: string;
  activa: boolean;
}

export interface Cliente {
  id: string;
  /** Solo dígitos; opcional (UAT-010). */
  dni?: string | null;
  /** El nombre completo tal como se cargó (no se separa). */
  nombre_apellido: string;
  telefono: string;
  email: string | null;
}

/** Una foto del equipo: sus datos; la imagen se pide aparte (UAT-010). */
export interface FotoOrden {
  id: string;
  tipo_contenido: string;
  tamano_bytes: number;
  usuario_id: string;
  fecha: string;
  nombre_original: string | null;
}

/**
 * Un cliente que ya existe con ese DNI: con Órdenes o, VAL-38, registrado
 * sin Órdenes (por ejemplo, conservado al inicializar UAT 1).
 */
export interface ClienteConocido {
  cliente_id: string;
  nombre_apellido: string;
  telefono: string;
  email: string | null;
  ultima_orden_id: string | null;
  ultima_fecha: string | null;
  ordenes: number;
}

/** Lo que devuelve una fuente externa autorizada (solo lo del formulario). */
export interface PersonaExterna {
  /** El nombre completo tal como lo da la fuente (no se separa). */
  nombre_apellido: string;
}

export type EstadoBusquedaCliente =
  | "ENCONTRADO"
  | "AMBIGUO"
  | "SIN_RESULTADOS"
  | "NO_DISPONIBLE"
  | "LIMITE"
  | "NO_HABILITADA";

/** `GET /api/clients/lookup`: para revisar; la búsqueda no guarda nada. */
export interface BusquedaCliente {
  dni: string;
  estado: EstadoBusquedaCliente;
  mensaje: string;
  origen: "BASE" | "EXTERNO" | null;
  fuente: string | null;
  conocidos: ClienteConocido[];
  externos: PersonaExterna[];
}

/**
 * REQ013 (`GET /api/clients/search`): un Equipo de un cliente encontrado,
 * con su Orden más reciente. D-2 (ampliado el 13/12/2026), solo informativo:
 * `hay_orden_abierta` si hay una Orden abierta con el mismo Equipo (ID, IMEI
 * o número de serie) de cualquier cliente; `orden_abierta_otro_cliente` si
 * es de otro cliente; `orden_abierta_id` su código (el de otro cliente solo
 * para quien puede consultar Órdenes). Sin PIN, observaciones, trabajos,
 * precios, pagos ni garantías, ni datos de otros clientes.
 */
export interface EquipoDeCliente {
  equipo_id: string;
  imei: string | null;
  identificador_provisional: string | null;
  numero_serie: string | null;
  marca: string;
  modelo: string;
  variante: string | null;
  color: string | null;
  ultima_orden_id: string;
  ultima_orden_en: string;
  orden_abierta_id: string | null;
  orden_abierta_otro_cliente: boolean;
  hay_orden_abierta: boolean;
}

/** REQ013: un cliente encontrado, con sus Equipos (sin duplicar). */
export interface ClienteBuscado {
  cliente_id: string;
  nombre: string;
  dni: string | null;
  telefono: string;
  email: string | null;
  ordenes: number;
  ultima_orden_en: string | null;
  equipos: EquipoDeCliente[];
}

/** Cómo interpretó el backend la consulta (INSUFICIENTE: no buscó). */
export type CriterioBusquedaClientes = "DNI" | "IMEI" | "NOMBRE" | "INSUFICIENTE";

/** REQ013: respuesta del buscador de clientes y equipos de Recepción. */
export interface BusquedaClientes {
  q: string;
  criterio: CriterioBusquedaClientes;
  mensaje: string;
  limite: number;
  /** Hay más de `limite` coincidencias. */
  truncado: boolean;
  /** Con criterio IMEI: cuántos clientes tienen ese IMEI. */
  clientes_con_imei: number | null;
  clientes: ClienteBuscado[];
}

/**
 * Identidad física de la unidad: `id` (de RMA), `imei`, `numero_serie`.
 * Características comerciales: marca, modelo, variante, capacidad y color.
 * `tipo_producto_id` es el `tp_id` del catálogo de Ventas si se eligió de
 * ahí (los demás datos son una copia de ese momento); `null` en carga
 * manual y en Órdenes anteriores al catálogo (sin variante, capacidad ni
 * color).
 */
export interface Equipo {
  id: string;
  marca: string;
  modelo: string;
  falla_reportada: string;
  imei: string | null;
  numero_serie: string | null;
  /** Catálogo de Ventas: solo Órdenes anteriores al catálogo técnico. */
  tipo_producto_id?: string | null;
  /** Modelo del catálogo técnico de RMA; `null` en carga manual. */
  modelo_tecnico_id?: string | null;
  /**
   * VAL-32: nombre del modelo técnico («Apple iPhone 15»), resuelto por la
   * API. En un Equipo RT, `marca`/`modelo` son el nombre comercial.
   */
  modelo_tecnico_nombre?: string | null;
  /** `null`: la versión estándar del modelo. */
  variante?: string | null;
  /** Solo Órdenes anteriores: ya no identifica el tipo de equipo. */
  capacidad?: string | null;
  /** Opcional: del equipo físico. */
  color?: string | null;
  /**
   * VAL-01 (DEC-AJ-15): generado por RMA cuando el equipo ingresa sin IMEI.
   * Tiene forma de IMEI pero nunca lo es (prefijo 00, control inválido).
   */
  identificador_provisional?: string | null;
  /** El que se muestra: el IMEI real si lo hay; si no, el provisional. */
  identificador_principal?: string | null;
  identificado_por_provisional?: boolean;
}

// --- Catálogo técnico de modelos (propio de RMA) --------------------------

/** `GET /api/catalogs/device-models`: un modelo que se puede elegir. */
export interface ModeloEquipo {
  id: string;
  marca: string;
  modelo: string;
  /** `null`: la versión estándar del modelo. */
  variante: string | null;
  /** Del fabricante («A2849»); vacío si no se conocen. */
  numeros_modelo: string[];
  /** «Apple iPhone 15 Pro Max». */
  nombre: string;
}

// --- Catálogo de equipos de Ventas (copia sincronizada) -----------------

// INTERRUMPIDA (bloque C): una reserva que vencio sin terminar (instancia
// apagada a mitad); la marca la sincronizacion siguiente.
export type ResultadoSincronizacion =
  | "EXITOSA"
  | "FALLIDA"
  | "RECHAZADA"
  | "INTERRUMPIDA";

export interface SincronizacionCatalogo {
  id: string;
  usuario_id: string;
  origen: string;
  filtro: string;
  iniciada_en: string;
  finalizada_en: string;
  resultado: ResultadoSincronizacion;
  mensaje: string | null;
  leidos: number;
  filtrados: number;
  descartados: number;
  nuevos: number;
  actualizados: number;
  sin_cambios: number;
  reactivados: number;
  dados_de_baja: number;
  vigentes: number;
  elegibles: number;
}

export interface EstadoCatalogoEquipos {
  habilitado: boolean;
  /** Hay un origen configurado: se puede sincronizar. */
  sincronizable: boolean;
  origen: string | null;
  filtro: string;
  ultima: SincronizacionCatalogo | null;
  ultima_exitosa: SincronizacionCatalogo | null;
  vigentes: number;
  elegibles: number;
}

export interface ColorCatalogo {
  /** `null` con `generico`: «Otro / sin especificar». */
  color: string | null;
  generico: boolean;
  tipo_producto_id: string;
}

export interface CapacidadCatalogo {
  capacidad: string;
  colores: ColorCatalogo[];
}

export interface VarianteCatalogo {
  /** `null`: la versión estándar. */
  variante: string | null;
  capacidades: CapacidadCatalogo[];
}

export interface ModeloCatalogo {
  marca: string;
  modelo: string;
  variantes: VarianteCatalogo[];
}

/** Solo combinaciones que existen en el catálogo (y se pueden elegir). */
export interface CatalogoEquipos {
  estado: EstadoCatalogoEquipos;
  modelos: ModeloCatalogo[];
}

/** Insumo que el Tipo de Reparación del Detalle prevé consumir. */
export interface InsumoPrevisto {
  insumo_id: string;
  codigo: string;
  nombre: string;
  cantidad_prevista: string;
  /**
   * DEC-AJ-14: la pieza elegida para un requisito del Tipo (no un insumo
   * previsto concreto). Ausente en un backend anterior.
   */
  pieza?: boolean;
}

/** DEC-AJ-14: cómo se eligió la pieza de un requisito. */
export type CausaEleccionPieza =
  | "AUTOMATICA"
  | "ELECCION"
  | "SUSTITUCION"
  | "CAMBIO_MODELO"
  | "REDEFINICION"
  // DEC-AJ-86: repuesto agregado fuera de la configuración y su retiro.
  | "ADICIONAL"
  | "QUITADA";

/**
 * DEC-AJ-14 (D-14.4): un requisito del Tipo del Detalle (una categoría o
 * subcategoría y su cantidad) con la pieza concreta elegida, o pendiente.
 */
export interface RequisitoInsumoDetalle {
  requisito_id: string;
  /** DEC-AJ-86: `null` en un repuesto agregado sin categoría. */
  categoria_id: string | null;
  categoria_nombre: string;
  cantidad: string;
  estado: "ELEGIDA" | "PENDIENTE";
  /** El Tipo lo sigue pidiendo (la elección de uno retirado se conserva). */
  requisito_vigente: boolean;
  insumo_id: string | null;
  insumo_codigo: string | null;
  insumo_nombre: string | null;
  causa: CausaEleccionPieza | null;
  /** Equipo sin modelo técnico: elegida con motivo, sin verificar. */
  compatibilidad_no_verificada: boolean;
  /** Falso: la pieza ya no sirve para el modelo actual del equipo. */
  compatible_con_modelo: boolean;
  reservada: boolean;
  consumida: boolean;
  motivo: string | null;
  elegida_por: string | null;
  elegida_en: string | null;
  /**
   * DEC-AJ-86: repuesto agregado fuera de la configuración del Tipo (su
   * clave, para quitarlo); `null` en un requisito del Tipo.
   */
  adicional?: string | null;
  /** DEC-AJ-86: elegida aunque no figura como compatible (con motivo). */
  fuera_de_compatibilidad?: boolean;
}

/** DEC-AJ-14: una elección del historial de piezas del Detalle (append-only). */
export interface EleccionPiezaDetalle {
  id: string;
  requisito_id: string;
  tipo_reparacion_id: string;
  categoria_id: string;
  cantidad: string;
  insumo_id: string | null;
  causa: CausaEleccionPieza;
  compatibilidad_no_verificada: boolean;
  modelo_equipo_id: string | null;
  motivo: string | null;
  usuario_id: string;
  fecha: string;
  reemplaza_a: string | null;
}

/** DEC-AJ-14: una pieza que se puede elegir para un requisito. */
export interface OpcionPieza {
  id: string;
  codigo: string;
  nombre: string;
  activo: boolean;
  /** Físico menos lo reservado por todas las Órdenes. */
  disponible: string;
  categoria_id: string | null;
  fabricante_id: string | null;
  variante: string | null;
  codigo_fabricante: string | null;
  modelos_compatibles: string[];
  compatibilidad_no_verificada: boolean;
  /** Es la pieza elegida ahora. */
  elegida: boolean;
  /**
   * DEC-AJ-86: de la categoría, pero no figura como compatible con el
   * modelo: se ofrece al final y exige motivo.
   */
  fuera_de_compatibilidad?: boolean;
}

/** DEC-AJ-14: las piezas elegibles para un requisito del trabajo. */
export interface OpcionesPieza {
  requisito_id: string;
  categoria_id: string;
  categoria_nombre: string;
  cantidad: string;
  modelo_equipo_id: string | null;
  compatibilidad_no_verificada: boolean;
  opciones: OpcionPieza[];
}

export interface Detalle {
  /** REQ023 (T-02): la edición que registró este trabajo realizado. */
  registrado_por_correccion?: string | null;
  id: string;
  tipo_reparacion_id: string;
  /** Nombre del catálogo, resuelto por la API. No se persiste. */
  tipo_reparacion_nombre: string;
  /**
   * VAL-32: la combinación que fijó el precio, resuelta por la API: Tipo y
   * Variante del Tipo de Reparación (`null` sin clasificar) y el modelo
   * técnico de la copia del precio (`null` sin modelo identificado).
   */
  tipo_nombre?: string | null;
  variante_nombre?: string | null;
  modelo_equipo_nombre?: string | null;
  precio: string;
  puntaje: number;
  garantia_dias: number;
  estado: EstadoDetalle;
  condicion: CondicionDetalle;
  control_estado: EstadoControl;
  control_usuario_id: string | null;
  control_fecha: string | null;
  control_observaciones: string | null;
  observaciones: string | null;
  /** Detalle de la Orden origen que motiva esta garantía (HP-REP-003). */
  detalle_origen_id: string | null;
  /** Definiciones reemplazadas por PROC-REP-127 (EXC-REP-004). */
  definiciones_anteriores: DefinicionAnterior[];
  /** Todos los controles registrados, del más antiguo al más reciente. */
  controles: ControlTecnico[];
  /** Reabierto por un control rechazado y todavía sin rehacer. */
  pendiente_de_retrabajo: boolean;
  /** Solo en un Detalle CANCELADO. */
  cancelacion: Cancelacion | null;
  /**
   * DC07 (VAR-REP-042): el cliente pidió desistir con el trabajo en
   * ejecución. Se conserva aunque después se cancele.
   */
  solicitud_desistimiento?: SolicitudDesistimiento | null;
  /** BR-REP-026: quién diagnosticó la definición vigente. */
  origen_diagnostico?: "RECEPCION" | "REVISION_TECNICA" | null;
  /** BR-REP-035: evaluaciones técnicas, de la más antigua a la última. */
  evaluaciones?: EvaluacionTecnica[];
  /** Falta la evaluación técnica para poder iniciarlo. */
  requiere_evaluacion?: boolean;
  /**
   * Resuelto por la API contra el catálogo; no vive en el dominio. DEC-AJ-14:
   * incluye las piezas elegidas (`pieza: true`), una línea por insumo.
   */
  insumos_previstos: InsumoPrevisto[];
  /** DEC-AJ-14: requisitos del Tipo y su pieza (vacío o ausente: sin requisitos). */
  requisitos_insumo?: RequisitoInsumoDetalle[];
  /** DEC-AJ-14: historial de elecciones de pieza (append-only). */
  piezas?: EleccionPiezaDetalle[];
  /** Definición vigente: 1 + las reemplazadas por PROC-REP-127. */
  version_definicion: number;
  /** Todas las decisiones del cliente, de cualquier versión. */
  autorizaciones: AutorizacionCliente[];
  estado_autorizacion: EstadoAutorizacion;
  situacion_autorizacion: SituacionAutorizacion;
  /** «Otros — Reparación no tipificada»: su descripción manual. */
  descripcion?: string | null;
  /** Garantía sugerida (90 con check-in, 30 sin); `garantia_dias` es la definitiva. */
  garantia_dias_sugerida?: number | null;
  ajustes_garantia?: AjusteGarantia[];
  /**
   * Presentación del ingreso inicial (derivada, no es un estado nuevo):
   * espera el comprobante de ingreso, o lo autorizó ese comprobante.
   */
  pendiente_comprobante_ingreso?: boolean;
  autorizado_en_ingreso?: boolean;
  /**
   * DEC-AJ-12: copia del trabajo (nombre del Tipo, modelo con el que se
   * tomó el precio) y origen del precio. Con `precio_pendiente` el precio
   * vale 0 y no es un precio: «Precio pendiente de definir».
   */
  nombre_trabajo?: string | null;
  modelo_equipo_id?: string | null;
  origen_precio?: OrigenPrecio | null;
  precio_motivo?: string | null;
  precio_definido_por?: string | null;
  precio_definido_en?: string | null;
  solo_precio?: boolean;
  precio_pendiente?: boolean;
  /** El precio se determinó para otro modelo del equipo y se conserva. */
  precio_de_otro_modelo?: boolean;
}

export type OrigenPrecio = "CATALOGO" | "CATALOGO_MODELO" | "MANUAL" | "OTROS" | "PENDIENTE";

/** Un cambio manual del plazo de garantía de un trabajo. */
export interface AjusteGarantia {
  dias_anteriores: number;
  dias_nuevos: number;
  motivo: string;
  usuario_id: string;
  fecha: string;
}

/** Definición de un Detalle reemplazada por PROC-REP-127 (BR-REP-015). */
export interface DefinicionAnterior {
  tipo_reparacion_id: string;
  precio: string;
  puntaje: number;
  garantia_dias: number;
  reemplazada_en: string;
  usuario_id: string;
  /** DEC-AJ-12: la copia de esa definición (vacía en las anteriores). */
  nombre_trabajo?: string | null;
  modelo_equipo_id?: string | null;
  origen_precio?: OrigenPrecio | null;
  precio_motivo?: string | null;
  precio_definido_por?: string | null;
  solo_precio?: boolean;
}

export interface Toma {
  id: string;
  usuario_id: string;
  estacion_id: string;
  estado: EstadoToma;
  inicio: string;
  fin: string | null;
  /** Liberada por otro técnico: quién y por qué. */
  liberada_por?: string | null;
  motivo_liberacion?: string | null;
}

export interface InsumoUtilizado {
  insumo_id: string;
  cantidad: string;
  /** DEC-MI-10: material inutilizado. */
  desperdicio?: string;
  /** DEC-MI-10: lote de donde sale; sin lote, stock sin lote identificado. */
  lote_id?: string | null;
}

export interface Ejecucion {
  id: string;
  reparacion_detail_id: string;
  toma_orden_id: string;
  usuario_id: string;
  estado: EstadoEjecucion;
  inicio: string;
  fin: string | null;
  insumos_utilizados: InsumoUtilizado[];
  observaciones: string | null;
  /** PROC-REP-200 "Interrumpido" (VAR-REP-003): motivo obligatorio. */
  motivo_interrupcion: string | null;
  /** PROC-REP-200 "Requiere redefinicion" (EXC-REP-004). */
  motivo_redefinicion: string | null;
  /** DC07B: interrumpida por un desistimiento, cómo quedó el trabajo. */
  estado_trabajo?: string | null;
  /** DC07B: si lo hecho puede revertirse. */
  reversible?: boolean | null;
  /**
   * REQ023 (T-05): datos corregidos por una edición administrativa, por
   * campo, con su valor vigente. Los de arriba son los registrados y no
   * cambian. Ausente en un backend anterior.
   */
  correccion_vigente?: Record<string, string | null> | null;
}

/** BR-REP-035/036: resultado de la evaluación técnica (PROC-REP-183). */
export type ResultadoEvaluacionTecnica =
  | "CONFIRMADO"
  | "DESCARTADO"
  | "REQUIERE_REDEFINICION";

/** Una evaluación técnica de un trabajo diagnosticado por Recepción. */
export interface EvaluacionTecnica {
  version_definicion: number;
  resultado: ResultadoEvaluacionTecnica;
  usuario_id: string;
  fecha: string;
  observaciones: string | null;
}

/** DC07: pedido de desistimiento sobre un trabajo en ejecución. */
export interface SolicitudDesistimiento {
  usuario_id: string;
  fecha: string;
  motivo: string;
  canal: CanalComunicacion;
}

/** VAR-REP-039: un trabajo vencido admitido como excepción. */
export interface ExcepcionGarantia {
  usuario_id: string;
  fecha: string;
  motivo: string;
}

/**
 * DC15B: vigencia de la garantía de un trabajo de la Orden origen, con su
 * excepción si estaba vencido y se admitió (DEC-IT1-03: por trabajo).
 */
export interface VigenciaGarantia {
  detalle_id: string;
  garantia_dias: number;
  /** Último día cubierto (AAAA-MM-DD); `null` sin fecha de entrega. */
  vence: string | null;
  vigente: boolean;
  excepcion?: ExcepcionGarantia | null;
}

/** La excepción que se pide para un trabajo vencido al iniciar la garantía. */
export interface ExcepcionPedida {
  detalle_id: string;
  motivo: string;
}

/**
 * Pago registrado. `monto` es siempre el original: uno anulado trae
 * `anulacion` y deja de contar como pagado. `devolvible` es lo que todavía
 * puede devolverse desde este Pago.
 */
export interface Pago {
  id: string;
  monto: string;
  tipo_pago: TipoPago;
  metodo: string;
  usuario_id: string;
  fecha: string;
  referencia: string | null;
  vigente: boolean;
  anulacion: { usuario_id: string; fecha: string; motivo: string } | null;
  devuelto: string;
  devolvible: string;
  /**
   * UX-08: copia del recargo del medio al cobrar. `monto` es lo imputado al
   * saldo; el recargo se cobra aparte. `total_cobrado` = monto + recargo.
   */
  recargo_porcentaje?: string;
  recargo_importe?: string;
  total_cobrado?: string;
  /** DEC-UX-13: reparto del recargo entre los trabajos al cobrar. */
  recargo_distribucion?: { detalle_id: string; importe: string }[];
  /** DEC-UX-14: recargo ya devuelto desde este pago. */
  recargo_devuelto?: string;
}

/** Dinero devuelto al cliente desde un Pago (no es un pago negativo). */
export interface DevolucionDinero {
  id: string;
  pago_id: string;
  monto: string;
  medio: string;
  usuario_id: string;
  fecha: string;
  motivo: string;
  referencia: string | null;
  /** DEC-UX-14: recargo reintegrado y lo que recibió el cliente. */
  recargo_importe?: string;
  total_reintegrado?: string;
}

export interface Documento {
  generado: boolean;
  fecha_generacion: string | null;
}

export interface Documentos {
  comprobante_recepcion: Documento;
  comprobante_final: Documento;
  garantia_reparacion: Documento;
}

export interface ResumenComercial {
  total: string;
  pagado: string;
  saldo: string;
  estado_pago: EstadoPago;
  puntaje_total: number;
  /** COBRABLE (cliente) / NO_COBRABLE_AL_CLIENTE (RT) / NO_COBRABLE. */
  condicion_comercial: CondicionComercial;
  /** Saldo = Total - Pagado (válido) + Devuelto. */
  devuelto: string;
  credito_a_favor: string;
  situacion_financiera: SituacionFinanciera;
  /** Total = Subtotal − descuento. El precio de cada trabajo no cambia. */
  subtotal: string;
  descuento_aplicado: string;
  descuento: DescuentoVigente | null;
  /** DC09, DEC-MI-03: los ajustes vigentes de cada trabajo. */
  ajustes_detalle?: DescuentoVigente[];
  /** DEC-UX-13/14: recargos (internos; el saldo no los incluye). */
  recargo_cobrado?: string;
  recargo_devuelto?: string;
  recargo_por_detalle?: Record<string, string>;
}

export type TipoDescuento = "PORCENTAJE" | "IMPORTE";

/** DC11: un descuento o una cortesía total (la Orden no se cobra). */
export type ClaseAjuste = "DESCUENTO" | "CORTESIA";

/** El descuento comercial que rige hoy. */
export interface DescuentoVigente {
  tipo: TipoDescuento;
  valor: string;
  descripcion: string;
  importe: string;
  motivo: string;
  usuario_id: string;
  fecha: string;
  clase?: ClaseAjuste;
  /** Vacío: de la Orden; con valor, de ese trabajo. */
  detalle_id?: string | null;
}

/** DEC-AJ-10: quién revirtió un ajuste, cuándo y por qué. */
export interface ReversionAjuste {
  usuario_id: string;
  fecha: string;
  motivo: string;
}

/** Cada aplicación, cambio o retiro (sin `tipo`) de un ajuste comercial. */
export interface RegistroDescuento {
  /** DEC-AJ-10: identificador estable del registro. */
  id?: string | null;
  tipo: TipoDescuento | null;
  valor: string | null;
  motivo: string;
  usuario_id: string;
  fecha: string;
  clase?: ClaseAjuste;
  /** Vacío: de la Orden; con valor, de ese trabajo (DEC-MI-03). */
  detalle_id?: string | null;
  /** DEC-AJ-10: evidencia al registrarlo (vacía en los anteriores). */
  precio_original?: string | null;
  importe_aplicado?: string | null;
  precio_final?: string | null;
  /** DEC-AJ-10: el registro revertido que este corrige. */
  corrige_a?: string | null;
  reversion?: ReversionAjuste | null;
}

/** DEC-AJ-10 (D-10.4): un ajuste vigente recalculado por otra causa. */
export interface RecalculoAjuste {
  ajuste_id: string;
  causa: "REDEFINICION" | "CANCELACION";
  detalle_id: string | null;
  precio_anterior: string;
  precio_nuevo: string;
  importe_anterior: string;
  importe_nuevo: string;
  usuario_id: string;
  fecha: string;
}

/**
 * Qué clase de referencia guarda una entrada del historial.
 *
 * PROCESS_NODE      → paso del recorrido del Business Process.
 * FUNCTIONAL_ACTION → capacidad transversal (ACC-REP-*), que no mueve
 *                     `current_process`.
 */
export type TipoReferencia = "PROCESS_NODE" | "FUNCTIONAL_ACTION";

export interface PasoHistorial {
  tipo_referencia: TipoReferencia;
  referencia_id: string;
  accion: string;
  fecha: string;
  usuario_id: string | null;
  reparacion_detail_id: string | null;
  ejecucion_id: string | null;
  pago_id: string | null;
  observacion: string | null;
  /** Compatibilidad: `null` cuando la entrada es transversal. */
  process_id: string | null;
}

export interface PasoProgreso {
  process_id: string;
  etiqueta: string;
  alcanzado: boolean;
  /** DEC-AJ-03: un paso que se puede saltear (avisar al cliente). */
  opcional?: boolean;
  /** Opcional y salteado: la Orden siguió sin él (no está pendiente). */
  omitido?: boolean;
}

/** Accion humana que la Orden admite ahora, segun el backend. */
export interface Accion {
  codigo: string;
  etiqueta: string;
  /** Todos los actores autorizados. Vacío = el negocio no definió rol. */
  roles: RolUsuario[];
  detalle_id: string | null;
  ejecucion_id: string | null;
  /**
   * `false` marca un nodo `actor: ACT-SYSTEM` (p. ej. Informar a Gestión
   * RT): no hay actor humano que autorizar y el comando no recibe
   * `usuario_id`. `true` (default) es el caso humano normal.
   */
  requiere_actor: boolean;
  /**
   * E2: si viene, es la ÚNICA persona que puede ejecutarla (el titular de
   * la toma activa en las acciones técnicas). `null` = cualquiera con el rol.
   */
  usuario_id: string | null;
  /** Movimientos financieros: el Pago sobre el que actúa (anularlo). */
  pago_id: string | null;
  /** La acción corresponde pero hoy no puede ejecutarse (y por qué). */
  bloqueo: string | null;
  /** Cualquiera con el rol SALVO esta persona (liberar la Orden de otro). */
  usuario_excluido_id?: string | null;
}

/** Un insumo previsto ante el override (E3): lo que se confirma. */
export interface ImpactoStockInsumo {
  insumo_id: string;
  codigo: string;
  nombre: string;
  stock_fisico: string;
  reservado_otras_ordenes: string;
  reservado_esta_orden: string;
  disponible: string;
  requerido: string;
  /** Lo que se reserva: nunca más que el disponible. */
  a_reservar: string;
  /** Requerido sin stock: no se reserva ni se descuenta nunca. */
  faltante: string;
}

/** `GET .../resources/override-preview`: impacto de forzar un Detalle. */
export interface ImpactoOverride {
  orden_id: string;
  detalle_id: string;
  insumos: ImpactoStockInsumo[];
  hay_faltante: boolean;
  hay_reservas_de_otras_ordenes: boolean;
  advertencia: string;
}

/**
 * Detalle de la Orden origen de una garantía RMA (HP-REP-003). El nombre
 * del Tipo lo resuelve la API leyendo la Orden origen; no se persiste.
 */
export interface DetalleOrigen {
  id: string;
  tipo_reparacion_nombre: string;
}

export interface OrdenResumen {
  id: string;
  origen: OrigenOrden;
  /** Orden ENTREGADA de la que nace una garantía RMA; `null` si no aplica. */
  orden_origen_id: string | null;
  estado_workflow: EstadoWorkflow;
  current_process: string;
  prioridad: number;
  /** «Prioridad 1 · Urgente»; `null` sin prioridad vigente. */
  prioridad_texto: string | null;
  /** Lugar de la Orden al ordenar por prioridad (0 = la primera). */
  posicion_por_prioridad: number;
  /** Nombre del Cliente, o identificación RT cuando no hay Cliente. */
  cliente_nombre: string;
  /** `null` cuando no hay Cliente (equipo RT interno). */
  cliente_telefono: string | null;
  equipo: string;
  equipo_marca: string;
  equipo_modelo: string;
  imei: string | null;
  /** VAL-01: para buscar el equipo por su identificador provisional. */
  identificador_provisional?: string | null;
  numero_serie: string | null;
  referencia_rt: string | null;
  total: string;
  saldo: string;
  estado_pago: EstadoPago;
  /** El Origen se cobra al cliente: solo entonces importa el saldo. */
  cobrable: boolean;
  /** Entregada o devuelta: solo consulta. */
  cerrada: boolean;
  /** REQ024 (DEC-AJ-100): marcada «Es una garantía» o Garantía RMA. */
  es_garantia?: boolean;
  indicador_garantia?: boolean;
  /** REQ025 (DEC-AJ-101): Garantía RMA reclasificada como cliente externo. */
  reclasificada?: boolean;
  /** Titular de la toma activa, si la hay. */
  tecnico_id: string | null;
  /** Situación operativa resumida (la calcula el backend). */
  situacion: SituacionResumen | null;
  created_at: string;
  /** Cambia con cada modificación registrada: la última actividad. */
  updated_at: string;
}

/** La situación operativa de una fila del listado. */
export interface SituacionResumen {
  codigo: string;
  titulo: string;
  responsable: string | null;
  /** Roles del sector que debe actuar (filtro «pendientes de mi sector»). */
  roles: RolUsuario[];
  titular_id: string | null;
  desde: string | null;
}

/** Un intento de envío asistido por WhatsApp (DEC-MI-08). */
export interface ComunicacionCliente {
  id: string;
  plantilla_codigo: string | null;
  finalidad: "OPERATIVA" | "COMERCIAL";
  canal: "WHATSAPP";
  destinatario: string | null;
  mensaje: string;
  usuario_id: string;
  fecha: string;
  confirmacion: {
    enviado: boolean;
    usuario_id: string;
    fecha: string;
    nota: string | null;
  } | null;
}

/** Un seguimiento de un retiro demorado (DEC-MI-14). */
export interface SeguimientoRetiro {
  usuario_id: string;
  fecha: string;
  nota: string;
  canal: string | null;
}

/** DEC-AJ-93: ajuste manual de la garantía de la Orden (append-only). */
export interface AjusteGarantiaOrden {
  /** `null`: la garantía estaba a definir según el check-in. */
  dias_anteriores: number | null;
  dias_nuevos: number;
  motivo: string;
  usuario_id: string;
  fecha: string;
}

/**
 * DEC-AJ-93 (REQ015): la garantía única de la Orden. `pendiente`: a definir
 * según el check-in. `vence`: con la Orden entregada. `vence_referencia`:
 * en una Garantía RMA, el vencimiento de la garantía original.
 */
export interface GarantiaOrden {
  dias_ok: number;
  dias_no_ok: number;
  dias_sugeridos: number | null;
  dias: number | null;
  pendiente: boolean;
  vence?: string | null;
  vence_referencia?: string | null;
  /** Garantía RMA (sin check-in, D-G14). */
  rma?: boolean;
  ajustes: AjusteGarantiaOrden[];
  /** D-G5: la Orden de Recepción emitida muestra otra garantía o check-in. */
  documento_desactualizado: boolean;
}

export type ModeloGarantia = "POR_DETALLE" | "POR_ORDEN";

export interface Orden {
  id: string;
  origen: OrigenOrden;
  estado_workflow: EstadoWorkflow;
  current_process: string;
  prioridad: number;
  /** «Prioridad 1 · Urgente»; `null` sin prioridad vigente. */
  prioridad_texto: string | null;
  /** `null` en RT_INTERNO: el equipo es de Rosario Tecno, no hay Cliente. */
  cliente: Cliente | null;
  equipo: Equipo;
  /** Contexto de Gestion RT (PROC-REP-020). `null` salvo en RT_INTERNO. */
  referencia_rt: string | null;
  /** VAL-09: el Producto de Gestión RT desde el que se creó (Equipos RT). */
  producto_rt_id?: string | null;
  /** Orden origen de una garantía RMA (HP-REP-003). `null` en los demás Origenes. */
  orden_origen_id: string | null;
  /** Detalles de la Orden origen identificados en PROC-REP-035 (garantía RMA). */
  detalles_origen_ids: string[];
  /** Los mismos Detalles origen, con el nombre de su Tipo (presentación). */
  detalles_origen: DetalleOrigen[];
  /**
   * PROC-REP-036: la vigencia evaluada al iniciar la garantía RMA, con la
   * excepción de cada trabajo vencido admitido.
   */
  vigencia_garantia_origen?: VigenciaGarantia[];
  /** Orden ENTREGADA: vigencia HOY de la garantía de cada trabajo. */
  garantia_por_detalle?: VigenciaGarantia[];
  /**
   * PROC-REP-069: la revisión concluyó SIN_REPARACION. Lo deriva el backend
   * del historial; no es un estado de workflow.
   */
  finalizada_sin_reparacion: boolean;
  /**
   * E1: la Orden terminó su proceso (entregada o devuelta a Gestión RT) y
   * solo puede consultarse. Lo deriva el backend.
   */
  cerrada: boolean;
  /**
   * DEC-AJ-93: POR_DETALLE (garantía por trabajo, Órdenes anteriores) o
   * POR_ORDEN (una garantía de la Orden, en `garantia`).
   */
  modelo_garantia?: ModeloGarantia;
  garantia?: GarantiaOrden | null;
  reparaciones_detail: Detalle[];
  tomas: Toma[];
  /** E2: toma vigente (técnico, estación, inicio), o `null`. */
  toma_activa: Toma | null;
  ejecuciones: Ejecucion[];
  pagos: Pago[];
  /** Devoluciones de dinero al cliente (BR-REP-038). */
  devoluciones_dinero: DevolucionDinero[];
  documentos: Documentos;
  resumen: ResumenComercial;
  historial: PasoHistorial[];
  progreso: PasoProgreso[];
  acciones_disponibles: Accion[];
  /** Cancelaciones posibles ahora (Detalle u Orden), aparte del flujo. */
  acciones_cancelacion: Accion[];
  /** El Origen exige la decisión del cliente por Detalle (BR-REP-028). */
  autorizacion_requerida: boolean;
  /** Decisiones comerciales del cliente posibles ahora (decidir, desistir). */
  acciones_autorizacion: Accion[];
  /** Vista previa del desistimiento total (Cliente Externo con Detalles). */
  desistimiento: Desistimiento | null;
  /** Cobrar, anular un Pago o devolver dinero, si corresponde ahora. */
  acciones_financieras: Accion[];
  /** Orden CANCELADA: devolución física registrada, o `null`. */
  devolucion: Devolucion | null;
  /** Orden CANCELADA con el equipo todavía en custodia. */
  devolucion_pendiente: boolean;
  /** Datos del ingreso físico; `null` en una Orden anterior a este registro. */
  recepcion: Recepcion | null;
  custodia: Custodia;
  /** Orden ENTREGADA: quién retiró el equipo. */
  entrega: Devolucion | null;
  documentos_emitidos: DocumentoResumen[];
  /** Registrar/corregir el ingreso, confirmar (o "no recibido"), observar, re-emitir. */
  acciones_custodia: Accion[];
  /** REQ025 (DEC-AJ-101): «Reclasificar como cliente externo», si
   * corresponde ahora. Solo en el detalle; un backend anterior no lo envía. */
  accion_reclasificacion?: Accion | null;
  /** Cambiar la prioridad, liberar la Orden de otro técnico, ajustar garantía. */
  acciones_complementarias: Accion[];
  /**
   * Historia de los ajustes comerciales: por destino rige el último no
   * revertido (sin tipo: quitado). DEC-AJ-10: y sus recálculos.
   */
  descuentos: RegistroDescuento[];
  recalculos_ajuste?: RecalculoAjuste[];
  /** Orden CANCELADA abierta: qué falta para cerrarla. */
  pendientes_de_cierre: string[];
  /** Situación operativa para la pantalla (solo lectura). */
  situacion: Situacion | null;
  /** Ingreso inicial de Cliente Externo: falta el comprobante de ingreso. */
  ingreso_inicial?: boolean;
  /** Fotos del equipo y si el entorno tiene dónde guardarlas (UAT-010). */
  fotos?: FotoOrden[];
  fotos_habilitadas?: boolean;
  /** DEC-MI-14: seguimientos del retiro y días de demora (si lo está). */
  seguimientos_retiro?: SeguimientoRetiro[];
  retiro_demorado_dias?: number | null;
  /**
   * DEC-AJ-03: desde cuándo la Orden está lista para retirar (de ahí corre
   * el retiro demorado) y la fecha del aviso al cliente, que es opcional.
   */
  lista_para_retirar_desde?: string | null;
  fecha_aviso?: string | null;
  /** DEC-MI-08: intentos de WhatsApp y su confirmación manual. */
  comunicaciones?: ComunicacionCliente[];
  /** DEC-MI-11: correcciones de la vinculación con el Equipo. */
  correcciones_equipo?: {
    equipo_anterior_id: string;
    equipo_nuevo_id: string;
    motivo: string;
    usuario_id: string;
    fecha: string;
  }[];
  /** REQ023 (DEC-AJ-99): edición administrativa de la Orden entregada. */
  edicion_administrativa_disponible?: boolean;
  /** Huella que la edición envía como versión esperada (409 si cambió). */
  version_edicion?: string | null;
  ediciones_administrativas?: EdicionAdministrativa[];
  correcciones_entrega?: CorreccionEntrega[];
  /** La entrega registrada al entregar, solo si se corrigió (16.7). */
  entrega_registrada?: Devolucion | null;
  fecha_entrega_efectiva?: string | null;
  /** REQ024 (DEC-AJ-100): «Es una garantía». `indicador_garantia` también
   * es verdadero en una Garantía RMA (por su origen). Informativo. */
  es_garantia?: boolean;
  indicador_garantia?: boolean;
  /** REQ025 (DEC-AJ-101): reclasificaciones de Garantía RMA a cliente externo. */
  reclasificaciones?: ReclasificacionOrden[];
  created_at: string;
  updated_at: string;
  /** Solo lo devuelven notificar y registrar pago (PROC-REP-265). */
  puede_entregar?: boolean;
}

// --- Situación operativa (solo lectura) --------------------------------------

/** Algo que hay que hacer ahora; sus acciones son las que la Orden publica. */
export interface TareaSituacion {
  titulo: string;
  motivo: string;
  responsable: string;
  acciones: Accion[];
}

/** Un bloqueo secundario que la situación principal no oculta. */
export interface AvisoSituacion {
  codigo: string;
  titulo: string;
  responsable: string | null;
  acciones: Accion[];
}

export type EstadoEtapa = "COMPLETA" | "EN_CURSO" | "PENDIENTE" | "NO_APLICA";

/** Una de las seis etapas del negocio (no es un paso lineal). */
export interface EtapaSituacion {
  codigo: string;
  titulo: string;
  estado: EstadoEtapa;
  detalle: string | null;
}

/** Qué pasa con la Orden, a quién le toca y qué sigue. */
export interface Situacion {
  codigo: string;
  titulo: string;
  descripcion: string;
  responsable: string | null;
  /** Desde cuándo, solo si el historial lo registra. */
  desde: string | null;
  tareas: TareaSituacion[];
  avisos: AvisoSituacion[];
  etapas: EtapaSituacion[];
  /** Roles del sector que debe actuar. */
  roles: RolUsuario[];
  /** Técnico titular, si la tarea es de él. */
  titular_id: string | null;
}

export interface Catalogos {
  tipos: TipoReparacion[];
  estaciones: Estacion[];
  usuarios: Usuario[];
}

// --- Inventario operativo ---------------------------------------------------

export type TipoMovimientoInsumo =
  | "RESERVA"
  | "CONSUMO"
  | "LIBERACION_RESERVA"
  | "DEVOLUCION"
  | "DESPERDICIO"
  | "INGRESO"
  | "AJUSTE_POSITIVO"
  | "AJUSTE_NEGATIVO"
  // REQ023 (I-03): repuesto registrado en la edición de una Orden entregada.
  | "CONSUMO_POR_CORRECCION";

/** Un insumo con sus tres cantidades: disponible = físico − reservado. */
export interface SituacionInsumo {
  id: string;
  codigo: string;
  nombre: string;
  unidad: string | null;
  activo: boolean;
  stock_fisico: string;
  reservado: string;
  disponible: string;
  /** Disponible o físico negativos. */
  faltante: boolean;
  disponible_negativo: boolean;
  fisico_negativo: boolean;
  ordenes_con_reserva: number;
  detalles_con_reserva: number;
  /** DEC-AJ-11: mínimo opcional (null: sin mínimo). */
  stock_minimo?: string | null;
  /** Lo pedido y no recibido (Compras); "0" sin Compras. */
  en_camino?: string;
  /** Contra el disponible; no es un faltante. */
  estado_reposicion?:
    | "SIN_MINIMO"
    | "SUFICIENTE"
    | "BAJO_MINIMO"
    | "BAJO_MINIMO_REPOSICION_SOLICITADA";
  /** Vigente y por debajo del mínimo (con o sin reposición solicitada). */
  bajo_minimo?: boolean;
  /** DEC-AJ-14: clasificación (códigos CAT y FAB); null: sin clasificar. */
  categoria_id?: string | null;
  fabricante_id?: string | null;
  variante?: string | null;
  codigo_fabricante?: string | null;
  /** Modelos compatibles (MOD); vacío: universal. */
  modelos_compatibles?: string[];
}

export interface ReservaVigente {
  orden_id: string;
  detalle_id: string;
  movimiento_id: string;
  ejecucion_id: string | null;
  cantidad: string;
  fecha: string;
}

/**
 * Un movimiento tal como se registró. ORDEN: trazado a un Detalle;
 * INVENTARIO: ingreso o ajuste manual (con stock antes y después).
 */
export interface MovimientoInventario {
  id: string;
  origen: "ORDEN" | "INVENTARIO";
  tipo: TipoMovimientoInsumo;
  insumo_id: string;
  cantidad: string;
  fecha: string;
  usuario_id: string | null;
  orden_id: string | null;
  detalle_id: string | null;
  ejecucion_id: string | null;
  movimiento_origen_id: string | null;
  observacion: string | null;
  referencia: string | null;
  stock_anterior: string | null;
  stock_resultante: string | null;
  disponible_resultante: string | null;
  /** DEC-AJ-73: observaciones del usuario en un ingreso o ajuste manual
   * (en esos, `observacion` es el motivo). */
  observaciones?: string | null;
}

export interface EvidenciaFaltante {
  fecha: string;
  origen: string;
  descripcion: string;
  orden_id: string | null;
  movimiento_id: string | null;
}

export interface DetalleInsumo {
  insumo: SituacionInsumo;
  reservas: ReservaVigente[];
  movimientos: MovimientoInventario[];
  faltantes: EvidenciaFaltante[];
}

export interface ResultadoMovimientoStock {
  movimiento: MovimientoInventario;
  insumo: SituacionInsumo;
}

export interface RevalidacionOrden {
  orden_id: string;
  resultado:
    | "TRABAJABLE"
    | "SIGUE_ESPERANDO"
    | "OTRA_INTERVENCION"
    | "SIN_CAMBIOS"
    | "ERROR";
  detalle: string;
  current_process: string | null;
  estado_workflow: string | null;
  detalles_revalidados: string[];
}

export interface ResultadoRevalidacion {
  usuario_id: string;
  fecha: string;
  evaluadas: number;
  trabajables: number;
  siguen_esperando: number;
  otra_intervencion: number;
  sin_cambios: number;
  errores: number;
  ordenes: RevalidacionOrden[];
}

// --- Bandejas de trabajo (GET /api/work/inbox | workshop) -------------------

/** TAREAS: lo que el usuario resuelve; SEGUIMIENTO: para tener a la vista. */
export type TipoBandeja = "TAREAS" | "SEGUIMIENTO";

/** Un trabajo vigente de la Orden en una bandeja (los cancelados no vienen). */
export interface TrabajoBandeja {
  detalle_id: string;
  nombre: string;
  estado: string;
  trabajable: boolean;
  pendiente_autorizacion: boolean;
  /** Ingreso inicial: se autoriza con el comprobante de ingreso. */
  pendiente_comprobante_ingreso?: boolean;
  condicion: string;
  en_curso: boolean;
  /** Insumos que hoy no alcanzan, si está bloqueado por recursos. */
  faltantes: string[];
}

/** Una Orden en una bandeja y por qué está ahí (lo calcula el backend). */
export interface ItemBandeja {
  orden: OrdenResumen;
  falla: string;
  /** Lo que hay que hacer en esta bandeja. */
  tarea: string | null;
  responsable: string | null;
  /** El usuario elegido puede ejecutar la acción que la resuelve. */
  puede_resolver: boolean;
  /** Desde cuándo está en esta situación (o tomada), si se conoce. */
  desde: string | null;
  /** Los demás pendientes de la Orden (estados mixtos). */
  condiciones: string[];
  trabajos: TrabajoBandeja[];
  estacion_id: string | null;
  tomada_desde: string | null;
  trabajo_en_curso: string | null;
  en_curso_desde: string | null;
  credito: string;
  /** Solo en la cola: estaciones que pueden tomarla. */
  estaciones: { id: string; nombre: string }[];
  puede_tomar: boolean;
}

export interface Bandeja {
  codigo: string;
  titulo: string;
  descripcion: string;
  tipo: TipoBandeja;
  /** Exactamente lo que lista: órdenes o insumos. */
  cantidad: number;
  /** Pantalla donde también se resuelve. */
  destino: "INVENTARIO" | null;
  ordenes: ItemBandeja[];
  insumos: SituacionInsumo[];
}

export interface Bandejas {
  usuario_id: string;
  rol: RolUsuario;
  roles?: RolUsuario[];
  bandejas: Bandeja[];
}

/** REQ023 (DEC-AJ-99): un cambio de una edición administrativa (16.12). */
export interface CambioEdicion {
  operacion: string;
  entidad: string;
  entidad_id: string | null;
  campo: string;
  anterior: string | null;
  nuevo: string | null;
}

export interface EdicionAdministrativa {
  id: string;
  usuario_id: string;
  rol: string | null;
  fecha: string;
  /** Vacío: el usuario no escribió un motivo (16.3). */
  motivo: string | null;
  version_anterior: string;
  version_nueva: string | null;
  cambios: CambioEdicion[];
  referencias: string[];
}

/** REQ025 (DEC-AJ-101): la misma Orden pasó de Garantía RMA a cliente externo. */
export interface ReclasificacionOrden {
  id: string;
  origen_anterior: string;
  origen_nuevo: string;
  usuario_id: string;
  fecha: string;
  motivo: string | null;
  detalles_cancelados: string[];
  es_garantia: boolean;
}

export interface CorreccionEntrega {
  id: string;
  edicion_id: string;
  fecha_efectiva: string | null;
  recibido_por: string | null;
  identificacion_receptor: string | null;
  telefono_receptor: string | null;
  retira_otra_persona: boolean | null;
  observaciones: string | null;
  usuario_id: string;
  fecha: string;
  motivo: string | null;
}

export interface OperacionEdicion {
  tipo: string;
  datos: Record<string, unknown>;
}

export interface ResultadoEdicion {
  orden: Orden;
  edicion: EdicionAdministrativa;
  avisos: string[];
  aplicada: boolean;
}
