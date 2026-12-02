/**
 * Administración de catálogos con auditoría (DC23, DC23AUD, BR-REP-040).
 * Cada catálogo con sus permisos por operación (VAL-11); las escrituras
 * exigen la base PostgreSQL.
 */

import { eliminar, get, getArchivo, post, postArchivo, put } from "./client";
import type {
  ClaseReparacion,
  CompatibilidadReparacion,
  ContenidoTextoLegal,
  EmpresaEnDocumento,
  ResultadoAcceso,
  RolUsuario,
  TextoLegal,
  TipoReparacion,
  Usuario,
  VarianteReparacion,
} from "../types/api";
import type { CategoriaInsumo } from "../features/inventario/clasificacion";
import type {
  EquivalenciaModelo,
  ListadoEquivalencias,
} from "../features/configuracion/equivalencias";
import type {
  RelacionCatalogo,
  SegmentoCatalogo,
} from "../features/configuracion/catalogos";
import type {
  InsumoParaTipo,
  PedidoInsumosNecesarios,
  PrevistoDeTipo,
  RequisitoDeTipo,
} from "../features/configuracion/insumosNecesarios";

export interface MesaConfigurable {
  id: string;
  nombre: string;
  activa: boolean;
  /** Tipos de Reparación habilitados en la Mesa. */
  tipos: string[];
}

export interface CatalogoConfigurable {
  /** false en el modo JSON: los catálogos son de solo lectura. */
  editable: boolean;
  tipos: TipoReparacion[];
  mesas: MesaConfigurable[];
}

export type EntidadConfiguracion =
  | "TIPO_REPARACION"
  | "MESA_TRABAJO"
  | "USUARIO"
  | "PERMISO"
  | "INSUMO"
  | "MOTIVO"
  | "PLANTILLA"
  | "PARAMETRO"
  | "CHECKLIST"
  | "PROVEEDOR"
  | "MEDIO_PAGO"
  | "EMPRESA"
  | "TEXTO_LEGAL"
  // DEC-AJ-12: modelos de equipo y precios por modelo («TR-001/MOD-0012»).
  | "MODELO_EQUIPO"
  | "PRECIO_MODELO"
  // DEC-AJ-14: categorías de insumos y fabricantes de repuestos (en la
  // pantalla, «Marcas» desde VAL-11).
  | "CATEGORIA_INSUMO"
  | "FABRICANTE_REPUESTO"
  // DEC-AJ-31 y 32: Tipos de nivel 1, variantes y compatibilidades.
  | "CLASE_REPARACION"
  | "VARIANTE_REPARACION"
  | "COMPATIBILIDAD_REPARACION"
  // DEC-AJ-36: equivalencias de productos de Ventas con modelos técnicos.
  | "EQUIVALENCIA_MODELO"
  // DEC-AJ-68: SKU excluidos de la conciliación de inventario (servicios).
  | "INVENTARIO_EXCLUSION";

export interface CambioConfiguracion {
  entidad: EntidadConfiguracion;
  clave: string;
  campo: string;
  valor_anterior: string | null;
  valor_nuevo: string | null;
  usuario_id: string;
  fecha: string;
  /** DEC-AJ-13: la importación masiva a la que pertenece el cambio. */
  importacion_id?: string | null;
}

/**
 * Lo que la pantalla edita de un Tipo. CFG-06 (DF-1, DF-2): solo los plazos
 * con y sin check-in; el plazo genérico y la política RMA no se envían y
 * la API los conserva (en un alta, el genérico toma el de con check-in).
 */
export interface DatosTipo {
  nombre: string;
  precio: string;
  puntaje: number;
  activo: boolean;
  garantia_con_checkin: number;
  garantia_sin_checkin: number;
  /** DEC-AJ-12: con precio por modelo, `precio` no se usa. */
  precio_por_modelo: boolean;
}

export function obtenerCatalogo(): Promise<CatalogoConfigurable> {
  return get<CatalogoConfigurable>("/api/admin/catalog");
}

// DEC-AJ-45: no hay alta de Tipos sueltos; un Tipo nace en su Categoría y
// Variante (`agregarVariante`).

export function editarTipo(
  usuarioId: string,
  codigo: string,
  datos: DatosTipo,
): Promise<TipoReparacion> {
  return put<TipoReparacion>(
    `/api/admin/repair-types/${encodeURIComponent(codigo)}`,
    { usuario_id: usuarioId, ...datos },
  );
}

// --- Catálogo de reparaciones (DEC-AJ-31 a 34) ---------------------------

/** Tipos de nivel 1, variantes y compatibilidades (también las excluidas). */
export interface CatalogoReparaciones {
  editable: boolean;
  variantes: VarianteReparacion[];
  clases: ClaseReparacion[];
  compatibilidades: CompatibilidadReparacion[];
}

export const CATALOGO_REPARACIONES_VACIO: CatalogoReparaciones = {
  editable: false,
  variantes: [],
  clases: [],
  compatibilidades: [],
};

export function obtenerCatalogoReparaciones(): Promise<CatalogoReparaciones> {
  return get<CatalogoReparaciones>("/api/admin/repair-catalog");
}

export interface DatosClase {
  nombre: string;
  descripcion: string | null;
  activo: boolean;
}

/** El código lo genera la API (CR-NNN). */
export function crearClase(usuarioId: string, datos: DatosClase): Promise<ClaseReparacion> {
  return post<ClaseReparacion>("/api/admin/repair-classes", { usuario_id: usuarioId, ...datos });
}

export function editarClase(
  usuarioId: string,
  codigo: string,
  datos: DatosClase,
): Promise<ClaseReparacion> {
  return put<ClaseReparacion>(`/api/admin/repair-classes/${encodeURIComponent(codigo)}`, {
    usuario_id: usuarioId,
    ...datos,
  });
}

/** Ofrece el Tipo en una Variante: crea el Tipo + Variante (TR-NNN). */
export function agregarVariante(
  usuarioId: string,
  clase: string,
  varianteId: string,
): Promise<TipoReparacion> {
  return post<TipoReparacion>(`/api/admin/repair-classes/${encodeURIComponent(clase)}/variants`, {
    usuario_id: usuarioId,
    variante_id: varianteId,
  });
}

/** Incluye o excluye modelos de un Tipo + Variante, todo o nada. */
export function guardarCompatibilidades(
  usuarioId: string,
  tipo: string,
  cambios: { modelo_equipo_id: string; activo: boolean }[],
): Promise<{ tipo: TipoReparacion; cambios: CambioConfiguracion[] }> {
  return put(`/api/admin/repair-types/${encodeURIComponent(tipo)}/compatible-models`, {
    usuario_id: usuarioId,
    cambios,
  });
}

// --- Equivalencias de modelos (DEC-AJ-36) ---------------------------------

export function obtenerEquivalencias(): Promise<ListadoEquivalencias> {
  return get<ListadoEquivalencias>("/api/admin/model-equivalences");
}

export function historialEquivalencia(clave: string): Promise<EquivalenciaModelo[]> {
  return get<EquivalenciaModelo[]>(
    `/api/admin/model-equivalences/${encodeURIComponent(clave)}/history`,
  );
}

/** Aprueba (o corrige) con un modelo, o descarta: una versión nueva. */
export function decidirEquivalencia(
  usuarioId: string,
  clave: string,
  decision: { accion: "APROBAR" | "DESCARTAR"; modelo_equipo_id?: string | null; motivo?: string | null },
): Promise<EquivalenciaModelo> {
  return put<EquivalenciaModelo>(`/api/admin/model-equivalences/${encodeURIComponent(clave)}`, {
    usuario_id: usuarioId,
    ...decision,
  });
}

/** Vuelve a proponer las automáticas; las manuales no cambian. */
export function proponerEquivalencias(usuarioId: string): Promise<Record<string, number>> {
  return post("/api/admin/model-equivalences/propose", { usuario_id: usuarioId });
}

// --- Precios por modelo y modelos de equipo (DEC-AJ-12) -----------------

export interface ModeloAdmin {
  id: string;
  marca: string;
  modelo: string;
  variante: string | null;
  numeros_modelo: string[];
  activo: boolean;
  nombre: string;
}

export interface ModelosAdmin {
  /** false en el modo JSON: los catálogos son de solo lectura. */
  editable: boolean;
  modelos: ModeloAdmin[];
}

export interface DatosModelo {
  marca: string;
  modelo: string;
  variante: string | null;
  numeros_modelo: string[];
  activo: boolean;
}

export function obtenerModelosAdmin(): Promise<ModelosAdmin> {
  return get<ModelosAdmin>("/api/admin/device-models");
}

/** El código lo genera la API (MOD-NNNN). */
export function crearModelo(usuarioId: string, datos: DatosModelo): Promise<ModeloAdmin> {
  return post<ModeloAdmin>("/api/admin/device-models", { usuario_id: usuarioId, ...datos });
}

export function editarModelo(
  usuarioId: string,
  codigo: string,
  datos: DatosModelo,
): Promise<ModeloAdmin> {
  return put<ModeloAdmin>(`/api/admin/device-models/${encodeURIComponent(codigo)}`, {
    usuario_id: usuarioId,
    ...datos,
  });
}

/** Fija o retira (`precio: null`) precios del Tipo por modelo, todo o nada. */
export function guardarPreciosModelo(
  usuarioId: string,
  tipo: string,
  precios: { modelo_equipo_id: string; precio: string | null }[],
): Promise<{ tipo: TipoReparacion; cambios: CambioConfiguracion[] }> {
  return put(`/api/admin/repair-types/${encodeURIComponent(tipo)}/model-prices`, {
    usuario_id: usuarioId,
    precios,
  });
}

// --- Insumos necesarios de los Tipos (DEC-AJ-14) ------------------------

/**
 * Lo que la API devuelve de los insumos necesarios de todos los Tipos: los
 * previstos concretos, los requisitos por categoría (activos o no) y los
 * insumos y categorías para elegirlos.
 */
export interface InsumosNecesariosAdmin {
  /** false en el modo JSON: de solo lectura. */
  editable: boolean;
  previstos: PrevistoDeTipo[];
  requisitos: RequisitoDeTipo[];
  insumos: InsumoParaTipo[];
  categorias: CategoriaInsumo[];
}

/** Guarda el conjunto completo del Tipo: lo que no se envía se quita. */
export function guardarInsumosNecesarios(
  usuarioId: string,
  tipo: string,
  pedido: PedidoInsumosNecesarios,
): Promise<{
  tipo_reparacion_id: string;
  previstos: PrevistoDeTipo[];
  requisitos: RequisitoDeTipo[];
  cambios: CambioConfiguracion[];
}> {
  return put(`/api/admin/repair-types/${encodeURIComponent(tipo)}/supplies`, {
    usuario_id: usuarioId,
    ...pedido,
  });
}

export function obtenerInsumosNecesarios(): Promise<InsumosNecesariosAdmin> {
  return get<InsumosNecesariosAdmin>("/api/admin/repair-types/supplies");
}

// --- Importación masiva de precios por modelo (DEC-AJ-13) ---------------

export type EstadoPrecioImportado = "NUEVO" | "CAMBIA";

export interface PrecioImportado {
  celda: string;
  modelo_equipo_id: string;
  modelo: string;
  tipo_reparacion_id: string;
  tipo: string;
  anterior: string | null;
  nuevo: string;
  estado: EstadoPrecioImportado;
}

export interface ObservacionImportacion {
  celda: string | null;
  mensaje: string;
}

export interface ResumenImportacion {
  modelos: number;
  tipos: number;
  nuevos: number;
  actualizados: number;
  sin_cambio: number;
  vacias: number;
  errores: number;
  avisos: number;
}

export interface VistaPreviaImportacion {
  formato: "XLSX" | "CSV" | "TEXTO";
  nombre_archivo: string | null;
  resumen: ResumenImportacion;
  /** Solo los precios nuevos y los que cambian. */
  cambios: PrecioImportado[];
  errores: ObservacionImportacion[];
  avisos: ObservacionImportacion[];
  columnas_ignoradas: { columna: string; encabezado: string }[];
  /** Sin errores y con algún cambio. */
  aplicable: boolean;
  /** false en el modo JSON: ahí no se puede aplicar. */
  editable?: boolean;
  /**
   * DEC-AJ-58: huella de los precios vigentes de las celdas de la planilla.
   * Aplicar con ella da 409 si otro usuario cambió alguno de esos precios.
   */
  huella?: string;
}

export interface ImportacionPrecios {
  id: string;
  usuario_id: string;
  fecha: string;
  formato: "XLSX" | "CSV" | "TEXTO";
  nombre_archivo: string | null;
  nuevos: number;
  actualizados: number;
  sin_cambio: number;
}

export interface ResultadoImportacion {
  importacion: ImportacionPrecios;
  vista: VistaPreviaImportacion;
  cambios_registrados: number;
}

/** La plantilla con los precios vigentes (.xlsx o CSV). */
export function descargarPlantillaPrecios(formato: "xlsx" | "csv"): Promise<Blob> {
  return getArchivo(`/api/admin/model-prices/template?formato=${formato}`);
}

/** La vista previa: no escribe nada. El cuerpo es la planilla tal cual. */
export function previsualizarImportacion(
  consulta: string,
  planilla: Blob,
): Promise<VistaPreviaImportacion> {
  return postArchivo<VistaPreviaImportacion>(
    `/api/admin/model-prices/import/preview?${consulta}`,
    planilla,
  );
}

/** Aplica todo o nada; el servidor vuelve a validar la planilla. */
export function aplicarImportacion(
  consulta: string,
  planilla: Blob,
): Promise<ResultadoImportacion> {
  return postArchivo<ResultadoImportacion>(`/api/admin/model-prices/import?${consulta}`, planilla);
}

export function guardarTiposDeMesa(
  usuarioId: string,
  mesaId: string,
  tipos: string[],
): Promise<CambioConfiguracion> {
  return put<CambioConfiguracion>(
    `/api/admin/stations/${encodeURIComponent(mesaId)}/repair-types`,
    { usuario_id: usuarioId, tipos },
  );
}

// --- Mesas de trabajo y eliminación segura (VAL-11) ----------------------

/** Lo que la API devuelve de una Mesa (sin sus Tipos habilitados). */
export interface MesaGuardada {
  id: string;
  nombre: string;
  activa: boolean;
}

/** El código lo genera la API (EST-NNN). */
export function crearMesa(usuarioId: string, datos: { nombre: string }): Promise<MesaGuardada> {
  return post<MesaGuardada>("/api/admin/stations", {
    usuario_id: usuarioId,
    nombre: datos.nombre,
    activa: true,
  });
}

/** El nombre pide editar; la vigencia, desactivar. */
export function editarMesa(
  usuarioId: string,
  codigo: string,
  datos: { nombre: string; activa: boolean },
): Promise<MesaGuardada> {
  return put<MesaGuardada>(`/api/admin/stations/${encodeURIComponent(codigo)}`, {
    usuario_id: usuarioId,
    ...datos,
  });
}

/** Lo que impide eliminar la fila; vacío: se puede eliminar. */
export function relacionesDeCatalogo(
  segmento: SegmentoCatalogo,
  codigo: string,
): Promise<RelacionCatalogo[]> {
  return get<RelacionCatalogo[]>(
    `/api/admin/catalog-items/${segmento}/${encodeURIComponent(codigo)}/relations`,
  );
}

/** Eliminación física; 409 CATALOGO_CON_RELACIONES si tiene relaciones. */
export function eliminarDeCatalogo(
  usuarioId: string,
  segmento: SegmentoCatalogo,
  codigo: string,
): Promise<{ eliminado: string }> {
  return eliminar<{ eliminado: string }>(
    `/api/admin/catalog-items/${segmento}/${encodeURIComponent(codigo)}?usuario_id=${encodeURIComponent(usuarioId)}`,
  );
}

export function obtenerCambios(
  entidad?: EntidadConfiguracion,
  clave?: string,
): Promise<CambioConfiguracion[]> {
  const parametros = new URLSearchParams();
  if (entidad) parametros.set("entidad", entidad);
  if (clave) parametros.set("clave", clave);
  const consulta = parametros.toString();
  return get<CambioConfiguracion[]>(
    `/api/admin/config-changes${consulta ? `?${consulta}` : ""}`,
  );
}

// --- Usuarios, roles y permisos (DC27A, DC08) ---------------------------

export interface PermisoConfigurable {
  codigo: string;
  descripcion: string;
  grupo: string;
  consulta: boolean;
  configurable: boolean;
  predeterminados: RolUsuario[];
  vigentes: RolUsuario[];
  /** CFG-03: los permisos de consulta que esta acción necesita. */
  requiere?: string[];
}

export function listarUsuarios(): Promise<Usuario[]> {
  return get<Usuario[]>("/api/admin/users");
}

/** VAL-37: alta de un usuario con su rol y su acceso. */
export function crearUsuario(
  usuarioId: string,
  datos: { nombre: string; usuario_acceso: string | null; roles: RolUsuario[] },
): Promise<ResultadoAcceso> {
  return post<ResultadoAcceso>("/api/admin/users", { usuario_id: usuarioId, ...datos });
}

/** VAL-37: nombre, activar o desactivar. */
export function editarUsuario(
  usuarioId: string,
  destinoId: string,
  datos: { nombre?: string; activo?: boolean },
): Promise<Usuario> {
  return put<Usuario>(`/api/admin/users/${encodeURIComponent(destinoId)}`, {
    usuario_id: usuarioId,
    ...datos,
  });
}

/** VAL-37: otra contraseña temporal; la anterior no hace falta. */
export function restablecerContrasena(
  usuarioId: string,
  destinoId: string,
): Promise<ResultadoAcceso> {
  return post<ResultadoAcceso>(
    `/api/admin/users/${encodeURIComponent(destinoId)}/password-reset`,
    { usuario_id: usuarioId },
  );
}

/** VAL-37: la cuenta de acceso de un usuario que no la tiene. */
export function habilitarAcceso(
  usuarioId: string,
  destinoId: string,
  usuarioAcceso: string,
): Promise<ResultadoAcceso> {
  return post<ResultadoAcceso>(
    `/api/admin/users/${encodeURIComponent(destinoId)}/access`,
    { usuario_id: usuarioId, usuario_acceso: usuarioAcceso },
  );
}

export function guardarRoles(
  usuarioId: string,
  destinoId: string,
  roles: RolUsuario[],
): Promise<Usuario> {
  return put<Usuario>(`/api/admin/users/${encodeURIComponent(destinoId)}/roles`, {
    usuario_id: usuarioId,
    roles,
  });
}

export function listarPermisos(): Promise<PermisoConfigurable[]> {
  return get<PermisoConfigurable[]>("/api/admin/permissions");
}

export function guardarPermiso(
  usuarioId: string,
  codigo: string,
  roles: RolUsuario[],
): Promise<PermisoConfigurable> {
  return put<PermisoConfigurable>(
    `/api/admin/permissions/${encodeURIComponent(codigo)}`,
    { usuario_id: usuarioId, roles },
  );
}

// --- Comprobantes (DEC-AJ-09) ----------------------------------------------

/** Lo que edita «Datos de la empresa» (vacío: sin informar). */
export interface DatosEmpresaEditables {
  nombre: string;
  razon_social: string | null;
  cuit: string | null;
  direccion: string | null;
  telefono: string | null;
  email: string | null;
  horario: string | null;
  pie_comprobante: string | null;
}

export interface EmpresaAdmin {
  /** false en el modo JSON: la configuración es de solo lectura. */
  editable: boolean;
  empresa: EmpresaEnDocumento;
}

export function leerEmpresa(): Promise<EmpresaAdmin> {
  return get<EmpresaAdmin>("/api/admin/company");
}

export function guardarEmpresa(
  usuarioId: string,
  datos: DatosEmpresaEditables,
): Promise<EmpresaEnDocumento> {
  return put<EmpresaEnDocumento>("/api/admin/company", {
    usuario_id: usuarioId,
    ...datos,
  });
}

export interface TerminosAdmin {
  editable: boolean;
  tipo: string;
  vigente: TextoLegal | null;
  /** De la primera a la última; ninguna se modifica. */
  versiones: TextoLegal[];
}

export function leerTerminos(): Promise<TerminosAdmin> {
  return get<TerminosAdmin>("/api/admin/terms");
}

/** Publica una versión nueva y completa, vigente desde ahora. */
export function publicarTerminos(
  usuarioId: string,
  titulo: string,
  contenido: ContenidoTextoLegal,
): Promise<TextoLegal> {
  return post<TextoLegal>("/api/admin/terms", {
    usuario_id: usuarioId,
    titulo,
    contenido,
  });
}
