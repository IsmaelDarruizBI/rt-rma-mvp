/**
 * Listado de Órdenes (búsqueda, filtros y orden) y alta de una nueva.
 *
 * El listado trabaja sobre los resúmenes de `GET /api/orders`, que ya
 * traen la situación operativa de cada Orden calculada por el backend: no
 * pide cada Orden ni recalcula nada. Cada fila es un link a la URL de la
 * Orden, así que se puede abrir en otra pestaña o copiar.
 *
 * El alta vive en su propia pantalla (`#/ordenes/nueva`): primero se elige
 * el origen y después se muestra solo el formulario de ese origen.
 */

import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";

import {
  Boton,
  Campo,
  Etiqueta,
  Panel,
  colores,
  estiloInput,
  fechaCorta,
  importe,
} from "../../components/ui";
import type {
  BusquedaCliente,
  CanalComunicacion,
  ClienteBuscado,
  EquipoDeCliente,
  OrdenResumen,
  PersonaExterna,
  TipoReparacion,
  Usuario,
} from "../../types/api";
import {
  type DatosNuevaOrden,
  obtenerParametrosGarantia,
  TIPO_REPARACION_OTROS,
} from "../../api/ordenes";
import { PinDelAlta, SeccionesAlta } from "./SeccionesAlta";
import {
  type CheckinDelAlta,
  GARANTIA_ORDEN_VACIA,
  type GarantiaOrdenEnAlta,
  type ParametrosGarantiaAlta,
  type TrabajoEnAlta,
  cuerpoAltaCompleta,
  faltantesDelAlta,
} from "./altaUnaPantalla";
import { buscarClientePorDni } from "../../api/clientes";
import { generarIdentificadorProvisional } from "../../api/identidad";
import { ApiError } from "../../api/client";
import {
  type CampoCliente,
  type ClienteEncontrado,
  ETIQUETA_CAMPO,
  autocompletar,
  candidatoUnico,
} from "./autocompletarCliente";
import { useIntentoDeCierre } from "../../components/Modal";
import { VentanaBuscadorClientes } from "./VentanaBuscadorClientes";
import {
  clienteEncontradoDe,
  clienteParaFormulario,
  equipoParaFormulario,
} from "./buscadorClientes";
import { EQUIPO_VACIO, type EquipoElegido, datosDelEquipo } from "./modelosEquipo";
import { normalizarDni } from "./clientes";
import {
  datosObservacionesUnificadas,
  tiposParaTrabajoInicial,
} from "./recepcionUx";
import {
  CANAL_PREDETERMINADO,
  datosAgregadosDelIngreso,
  faltantesDelIngreso,
} from "./ingresoAjustes";
import { SelectorEquipo, useModelosEquipo } from "./SelectorEquipo";
import { CamposPrecioManual, opcionDeTipo, puedePrecioManual } from "./PrecioTrabajo";
import { tiposParaElEquipo } from "./compatibilidad";
import { SIN_MANUAL, pedidoPrecioManual, type EstadoPrecioManual } from "./precioModelo";
import { SelectorIdentidad } from "./IdentidadEquipo";
import {
  ESTADO_WORKFLOW,
  ORIGEN,
  ROL,
  SITUACION,
  etiqueta,
  hace,
} from "./etiquetas";
import {
  type CriterioOrden,
  FILTROS_INICIALES,
  type FiltroRapido,
  type FiltrosListado,
  aplicarListado,
  filtrosActivos,
} from "./listado";
import { hashDe } from "./rutas";
import { puede, rolesDe } from "../../lib/roles";
import { type OrigenAlta, origenInicialAlta } from "./origenAlta";

const ATAJOS: { valor: FiltroRapido; texto: string }[] = [
  { valor: "TODAS", texto: "Todas" },
  { valor: "ABIERTAS", texto: "Abiertas" },
  { valor: "MI_SECTOR", texto: "Pendientes de mi sector" },
  { valor: "CERRADAS", texto: "Cerradas" },
];

const CRITERIOS: { valor: CriterioOrden; texto: string }[] = [
  { valor: "INGRESO_RECIENTE", texto: "Ingreso: más reciente primero" },
  { valor: "INGRESO_ANTIGUO", texto: "Ingreso: más antigua primero" },
  { valor: "PRIORIDAD", texto: "Prioridad: más urgente primero" },
  { valor: "ACTIVIDAD", texto: "Última actividad" },
];

/** Color del chip de situación (el mismo criterio que la cabecera). */
export function colorDeSituacion(codigo: string | undefined): string {
  if (!codigo) return colores.suave;
  if (codigo === "CERRADA") return colores.texto;
  if (codigo.startsWith("CANCELADA")) return colores.error;
  if (codigo === "LISTA_PARA_ENTREGAR") return colores.ok;
  if (
    codigo.startsWith("ESPERANDO") ||
    codigo.startsWith("PENDIENTE") ||
    codigo === "PRECIO_PENDIENTE" ||
    codigo === "REQUIERE_REVISION_TECNICA"
  ) {
    return colores.alerta;
  }
  return colores.acento;
}

export function nombreDe(
  usuarios: Usuario[],
  usuarioId: string | null,
): string {
  if (!usuarioId) return "";
  return usuarios.find((usuario) => usuario.id === usuarioId)?.nombre ?? usuarioId;
}

/** Opciones de un filtro: solo los valores que aparecen en las Órdenes. */
function opciones(
  valores: (string | null | undefined)[],
  nombre: (valor: string) => string,
): { valor: string; texto: string }[] {
  return [...new Set(valores.filter((valor): valor is string => !!valor))]
    .map((valor) => ({ valor, texto: nombre(valor) }))
    .sort((a, b) => a.texto.localeCompare(b.texto, "es"));
}

/**
 * La pantalla «Órdenes»: buscar, filtrar, ordenar y abrir. Los filtros los
 * guarda el contenedor, así que sobreviven a abrir una Orden y volver.
 */
export function PantallaOrdenes({
  ordenes,
  usuarios,
  actor,
  filtros,
  onFiltros,
  cargado,
}: {
  ordenes: OrdenResumen[];
  usuarios: Usuario[];
  actor: Usuario | null;
  filtros: FiltrosListado;
  onFiltros: (filtros: FiltrosListado) => void;
  /** Lo usa la barra superior (alta de una Orden). */
  onNueva: () => void;
  cargado: boolean;
}) {
  const rol = actor ? rolesDe(actor) : null;
  const visibles = useMemo(
    () => aplicarListado(ordenes, filtros, rol),
    [ordenes, filtros, rol],
  );
  const cambiar = (cambios: Partial<FiltrosListado>) =>
    onFiltros({ ...filtros, ...cambios });
  const activos = filtrosActivos(filtros);
  const [verFiltros, setVerFiltros] = useState(activos > 0);
  const hayAlgo =
    filtros.texto.trim() !== "" ||
    activos > 0 ||
    filtros.rapido !== FILTROS_INICIALES.rapido;

  const selector = (
    titulo: string,
    valor: string,
    alCambiar: (valor: string) => void,
    lista: { valor: string; texto: string }[],
    todos: string,
  ) => (
    <Campo etiqueta={titulo}>
      <select
        value={valor}
        onChange={(evento) => alCambiar(evento.target.value)}
        style={estiloInput}
      >
        <option value="">{todos}</option>
        {lista.map((opcion) => (
          <option key={opcion.valor} value={opcion.valor}>
            {opcion.texto}
          </option>
        ))}
      </select>
    </Campo>
  );

  return (
    <Panel>
      <div style={{ display: "flex", gap: "0.4rem", marginBottom: "0.6rem" }}>
        <input
          type="search"
          aria-label="Buscar órdenes"
          value={filtros.texto}
          onChange={(evento) => cambiar({ texto: evento.target.value })}
          placeholder="Buscar OR, cliente, teléfono, equipo…"
          title="Número de OR, cliente, teléfono, marca o modelo, IMEI, número de serie o referencia RT"
          style={{ ...estiloInput, flex: 1, minWidth: 0 }}
        />
        {filtros.texto && (
          <Boton variante="secundario" onClick={() => cambiar({ texto: "" })}>
            Limpiar
          </Boton>
        )}
      </div>

      <div
        role="group"
        aria-label="Atajos"
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "0.4rem",
          marginBottom: "0.6rem",
        }}
      >
        {ATAJOS.map((atajo) => (
          <button
            key={atajo.valor}
            type="button"
            aria-pressed={filtros.rapido === atajo.valor}
            onClick={() => cambiar({ rapido: atajo.valor })}
            style={{
              padding: "0.3rem 0.7rem",
              borderRadius: 999,
              border: `1px solid ${
                filtros.rapido === atajo.valor ? colores.acento : colores.borde
              }`,
              background:
                filtros.rapido === atajo.valor ? colores.acento : "#fff",
              color: filtros.rapido === atajo.valor ? "#fff" : colores.texto,
              fontSize: "0.85rem",
              fontFamily: "inherit",
              cursor: "pointer",
            }}
          >
            {atajo.texto}
            {atajo.valor === "MI_SECTOR" && rol
              ? ` (${rol.map((r) => ROL[r]).join(" · ")})`
              : ""}
          </button>
        ))}
      </div>

      <details
        open={verFiltros}
        onToggle={(evento) => setVerFiltros(evento.currentTarget.open)}
        style={{ marginBottom: "0.6rem" }}
      >
        <summary style={{ cursor: "pointer", fontSize: "0.85rem" }}>
          Filtros y orden
          {activos > 0 ? ` (${activos} activo${activos > 1 ? "s" : ""})` : ""}
        </summary>
        <div
          style={{
            display: "grid",
            columnGap: "0.6rem",
            gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 180px), 1fr))",
            marginTop: "0.5rem",
          }}
        >
          {selector(
            "Situación",
            filtros.situacion,
            (situacion) => cambiar({ situacion }),
            opciones(
              ordenes.map((orden) => orden.situacion?.codigo),
              (codigo) => etiqueta(SITUACION, codigo),
            ),
            "Cualquiera",
          )}
          {selector(
            "Sector responsable",
            filtros.sector,
            (sector) => cambiar({ sector }),
            opciones(
              ordenes
                .filter((orden) => !orden.cerrada)
                .flatMap((orden) => orden.situacion?.roles ?? []),
              (rol) => etiqueta(ROL, rol),
            ),
            "Cualquiera",
          )}
          {selector(
            "Estado",
            filtros.estado,
            (estado) => cambiar({ estado }),
            opciones(
              ordenes.map((orden) => orden.estado_workflow),
              (estado) => etiqueta(ESTADO_WORKFLOW, estado),
            ),
            "Cualquiera",
          )}
          {selector(
            "Origen",
            filtros.origen,
            (origen) => cambiar({ origen }),
            opciones(
              ordenes.map((orden) => orden.origen),
              (origen) => etiqueta(ORIGEN, origen),
            ),
            "Cualquiera",
          )}
          {/* REQ024 (DEC-AJ-100): «Es una garantía», informativo. */}
          {selector(
            "Es una garantía",
            filtros.garantia,
            (garantia) => cambiar({ garantia }),
            [
              { valor: "SI", texto: "Sí" },
              { valor: "NO", texto: "No" },
            ],
            "Cualquiera",
          )}
          {selector(
            "Técnico titular",
            filtros.tecnico,
            (tecnico) => cambiar({ tecnico }),
            opciones(
              ordenes.map((orden) => orden.tecnico_id),
              (id) => nombreDe(usuarios, id),
            ),
            "Cualquiera",
          )}
          <Campo etiqueta="Ordenar por">
            <select
              value={filtros.orden}
              onChange={(evento) =>
                cambiar({ orden: evento.target.value as CriterioOrden })
              }
              style={estiloInput}
            >
              {CRITERIOS.map((criterio) => (
                <option key={criterio.valor} value={criterio.valor}>
                  {criterio.texto}
                </option>
              ))}
            </select>
          </Campo>
        </div>
      </details>

      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "0.5rem",
          flexWrap: "wrap",
          fontSize: "0.85rem",
          color: colores.suave,
          margin: "0.4rem 0",
        }}
      >
        <span role="status">
          {cargado
            ? `${visibles.length} de ${ordenes.length} órdenes`
            : "Cargando órdenes…"}
        </span>
        {hayAlgo && (
          <Boton
            variante="secundario"
            onClick={() => onFiltros({ ...FILTROS_INICIALES, orden: filtros.orden })}
          >
            Limpiar búsqueda y filtros
          </Boton>
        )}
      </div>

      {cargado && visibles.length === 0 && (
        <p
          style={{
            margin: "0.5rem 0 0",
            padding: "0.8rem",
            borderRadius: 6,
            background: colores.fondo,
            fontSize: "0.9rem",
          }}
        >
          {ordenes.length === 0
            ? "Todavía no hay órdenes. Creá la primera con «Nueva orden»."
            : filtros.texto.trim()
              ? `No hay órdenes que coincidan con «${filtros.texto.trim()}» y los filtros elegidos.`
              : "No hay órdenes con los filtros elegidos."}
        </p>
      )}

      <ul style={{ margin: 0, padding: 0, listStyle: "none" }}>
        {visibles.map((orden) => (
          <FilaOrden key={orden.id} orden={orden} usuarios={usuarios} />
        ))}
      </ul>
    </Panel>
  );
}

/** Una Orden del listado: un link a su URL, con lo necesario para decidir. */
function FilaOrden({
  orden,
  usuarios,
}: {
  orden: OrdenResumen;
  usuarios: Usuario[];
}) {
  const situacion = orden.situacion;
  const leToca = situacion?.titular_id
    ? `${nombreDe(usuarios, situacion.titular_id)} (técnico titular)`
    : situacion?.responsable;
  const datos: ReactNode[] = [
    <span key="ingreso" title={fechaCorta(orden.created_at)}>
      Ingresó el {fechaCorta(orden.created_at)} ({hace(orden.created_at)})
    </span>,
  ];
  if (leToca && !orden.cerrada) {
    datos.push(
      <span key="toca">
        Le toca: <strong>{leToca}</strong>
      </span>,
    );
  }
  if (orden.tecnico_id && orden.tecnico_id !== situacion?.titular_id) {
    datos.push(
      <span key="tecnico">Técnico: {nombreDe(usuarios, orden.tecnico_id)}</span>,
    );
  }
  if (orden.prioridad_texto) {
    datos.push(<span key="prioridad">{orden.prioridad_texto}</span>);
  }
  return (
    <li style={{ borderTop: `1px solid ${colores.borde}` }}>
      <a
        href={hashDe({ pantalla: "orden", ordenId: orden.id })}
        style={{
          display: "block",
          padding: "0.65rem 0.2rem",
          color: "inherit",
          textDecoration: "none",
        }}
      >
        <span
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "baseline",
            gap: "0.5rem",
            flexWrap: "wrap",
          }}
        >
          <span
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.45rem",
              flexWrap: "wrap",
            }}
          >
            <strong style={{ color: colores.acento }}>{orden.id}</strong>
            <Etiqueta color={colorDeSituacion(situacion?.codigo)}>
              {situacion?.titulo ?? etiqueta(ESTADO_WORKFLOW, orden.estado_workflow)}
            </Etiqueta>
            {/* REQ024 (DEC-AJ-100): informativo. */}
            {orden.indicador_garantia && <Etiqueta color={colores.suave}>Garantía</Etiqueta>}
          </span>
          {orden.cobrable && (
            <span style={{ fontSize: "0.85rem" }}>
              Saldo {importe(orden.saldo)}
            </span>
          )}
        </span>
        <span style={{ display: "block", marginTop: "0.2rem" }}>
          {orden.cliente_nombre}
          {orden.cliente_telefono ? ` · ${orden.cliente_telefono}` : ""} ·{" "}
          {orden.equipo}
        </span>
        {orden.origen === "RMA_GARANTIA_REPARACION" && orden.orden_origen_id && (
          <span
            style={{ display: "block", fontSize: "0.8rem", color: colores.suave }}
          >
            Garantía de la Orden {orden.orden_origen_id}
          </span>
        )}
        {/* REQ025 (DEC-AJ-101): conserva la referencia a la Orden original. */}
        {orden.reclasificada && orden.orden_origen_id && (
          <span
            style={{ display: "block", fontSize: "0.8rem", color: colores.suave }}
          >
            Reclasificada a cliente externo · Orden original {orden.orden_origen_id}
          </span>
        )}
        <span
          style={{
            display: "flex",
            flexWrap: "wrap",
            columnGap: "0.8rem",
            rowGap: "0.1rem",
            marginTop: "0.2rem",
            fontSize: "0.8rem",
            color: colores.suave,
          }}
        >
          {datos}
        </span>
      </a>
    </li>
  );
}

/**
 * Origen elegido en el alta manual. RMA_GARANTIA_REPARACION no está:
 * no se crea desde cero, nace de una Orden entregada (HP-REP-003).
 */
// VAL-09 (DEC-AJ-20): los equipos de Rosario Tecno ya no ingresan por acá:
// se crean desde Equipos RT, vinculados a su producto. REQ007.5: abre con
// Cliente externo elegido (``origenInicialAlta``).

/**
 * Bloque "Nueva Orden": selector de origen y, debajo, solo el
 * formulario de ese origen. Cambiar el origen no envía nada al backend.
 */
export function FormularioAltaOrden({
  actor,
  ocupado,
  tipos,
  onCrearClienteExterno,
  onCancelar,
}: {
  actor: Usuario | null;
  ocupado: boolean;
  /** UX-04: Tipos de Reparación para el trabajo inicial (opcional). */
  tipos: TipoReparacion[];
  /** REQ007: crear la Orden con la Orden de Recepción (y el PIN aparte). */
  onCrearClienteExterno: (datos: DatosNuevaOrden, pin: string | null) => void;
  /** Volver al listado sin crear nada. */
  onCancelar?: () => void;
}) {
  // REQ007.5 (DEC-AJ-91): Cliente externo de entrada, si el usuario puede
  // crearlas (ORDEN_CREAR, el mismo permiso que muestra «Nueva Orden»).
  const [origen, setOrigen] = useState<OrigenAlta>(() =>
    origenInicialAlta(puede(actor, "ORDEN_CREAR", ["RECEPCION"])),
  );
  // VAL-12: dentro del modal, «Cancelar» pide confirmación como la cruz.
  const cerrarModal = useIntentoDeCierre();

  return (
    <Panel titulo="Nueva Orden">
      <Campo etiqueta="Origen del equipo">
        <select
          value={origen}
          onChange={(evento) => setOrigen(evento.target.value as OrigenAlta)}
          style={estiloInput}
        >
          <option value="">Seleccioná un origen...</option>
          <option value="CLIENTE_EXTERNO">Cliente externo</option>
        </select>
      </Campo>
      <p style={{ margin: "-0.3rem 0 0.6rem", fontSize: "0.8rem", color: colores.suave }}>
        Los equipos de Rosario Tecno ingresan desde Equipos RT, con «+ Crear
        Orden de Reparación» en cada producto.
      </p>
      {origen === "CLIENTE_EXTERNO" && (
        <FormularioNuevaOrden
          actor={actor}
          ocupado={ocupado}
          tipos={tipos}
          onCrear={onCrearClienteExterno}
        />
      )}
      {onCancelar && (
        <div
          style={{
            marginTop: "0.9rem",
            paddingTop: "0.9rem",
            borderTop: `1px solid ${colores.borde}`,
          }}
        >
          <Boton variante="secundario" onClick={cerrarModal ?? onCancelar}>
            Cancelar y volver al listado
          </Boton>
        </div>
      )}
    </Panel>
  );
}

/**
 * Datos del ingreso físico, comunes a los dos orígenes: identificadores
 * del equipo (opcionales: no todo equipo tiene IMEI) y condiciones en que
 * se recibe. La recepción física se confirma después, en la Orden. Los
 * accesorios ya no se piden al ingresar (el dato sigue existiendo en las
 * Órdenes anteriores).
 */
interface Ingreso {
  imei: string;
  numeroSerie: string;
  /** DEC-MI-11: Equipo existente elegido; `null`, «Ninguno». */
  equipoId: string | null;
  /**
   * UX-03: un solo texto visible (lo que declara el cliente, el problema,
   * el estado estético y otras observaciones). Sale en el comprobante.
   */
  observaciones: string;
  /** Solo para el personal: nunca salen en un documento. */
  notasInternas: string;
  /** UX-04: Tipo de Reparación del primer trabajo; "" sin trabajo. */
  trabajoInicial: string;
  /** DEC-AJ-05: lo que pide el cliente, en texto libre. */
  trabajoSolicitado: string;
  /** DEC-AJ-06: el IMEI queda vacío (lo marca el provisional). */
  imeiNoDisponible: boolean;
  /**
   * VAL-01 (DEC-AJ-15): el identificador provisional generado, si el equipo
   * no trae IMEI. Nunca es un IMEI; el real se registra después.
   */
  identificadorProvisional: string | null;
  /** DEC-AJ-08: canal de la autorización (presencial por defecto). */
  canal: CanalComunicacion;
  /** DEC-AJ-12: precio manual del trabajo inicial sin precio de catálogo. */
  precioManual: EstadoPrecioManual;
  /**
   * REQ013: la identificación (IMEI y serie) con que se cargó el Equipo
   * desde «Buscar cliente o equipo»; si cambia, `equipoId` vuelve a «Ninguno».
   */
  identidadDeBusqueda: { imei: string; numeroSerie: string } | null;
}

function ingresoInicial(): Ingreso {
  return {
    imei: "",
    numeroSerie: "",
    equipoId: null,
    observaciones: "",
    notasInternas: "",
    trabajoInicial: "",
    trabajoSolicitado: "",
    imeiNoDisponible: false,
    identificadorProvisional: null,
    canal: CANAL_PREDETERMINADO,
    precioManual: SIN_MANUAL,
    identidadDeBusqueda: null,
  };
}

/**
 * DEC-AJ-12: el precio manual del trabajo inicial (solo con PRECIO_MANUAL
 * y si falta el precio de catálogo para el modelo elegido en el alta).
 */
function precioManualDelAlta(
  ingreso: Ingreso,
  tipos: TipoReparacion[],
  modeloId: string | null,
  actor: Usuario | null,
) {
  const tipo = tipos.find((t) => t.id === ingreso.trabajoInicial);
  const { pedido, error } = pedidoPrecioManual(
    tipo,
    modeloId,
    puedePrecioManual(actor),
    ingreso.precioManual,
  );
  return {
    error,
    campos: pedido
      ? { trabajo_inicial_precio: pedido.precio, trabajo_inicial_motivo: pedido.precio_motivo }
      : {},
  };
}

/** VAL-21 (DEC-AJ-30): ayuda del trabajo solicitado. */
export const AYUDA_TRABAJO_SOLICITADO =
  "Lo que pide el cliente, con sus palabras. No crea trabajos: los " +
  "trabajos estandarizados se agregan después de crear la Orden.";

function textoONulo(valor: string): string | null {
  return valor.trim() || null;
}

function datosDeIngreso(ingreso: Ingreso) {
  const { falla_reportada, recepcion } = datosObservacionesUnificadas(
    ingreso.observaciones,
    ingreso.notasInternas,
  );
  return {
    identificadores: {
      // VAL-01: sin IMEI, el provisional va en su campo; el IMEI queda vacío.
      imei: ingreso.imeiNoDisponible ? null : textoONulo(ingreso.imei),
      numero_serie: textoONulo(ingreso.numeroSerie),
      id: ingreso.equipoId,
      identificador_provisional: ingreso.imeiNoDisponible
        ? ingreso.identificadorProvisional
        : null,
    },
    falla: falla_reportada,
    recepcion: { ...recepcion, ...datosAgregadosDelIngreso(ingreso) },
    trabajoInicial: ingreso.trabajoInicial || null,
    canal: ingreso.canal,
  };
}

/**
 * REQ007.2: la identificación del equipo, primera en el bloque del equipo:
 * IMEI (o identificador provisional), N.º de serie (no en Cliente Externo,
 * UAT-011) y «Buscar el equipo por IMEI o serie» (DEC-MI-11).
 */
function CamposIdentificacionEquipo({
  ingreso,
  clienteExterno = false,
  onCambiar,
}: {
  ingreso: Ingreso;
  clienteExterno?: boolean;
  onCambiar: (ingreso: Ingreso) => void;
}) {
  const ingresoActual = useRef(ingreso);
  ingresoActual.current = ingreso;
  // VAL-01: generar el identificador provisional (lo da el backend, único).
  const [generando, setGenerando] = useState(false);
  const [errorGenerar, setErrorGenerar] = useState<string | null>(null);
  const generarProvisional = () => {
    setGenerando(true);
    setErrorGenerar(null);
    generarIdentificadorProvisional()
      .then((identificador) =>
        onCambiar({
          ...ingresoActual.current,
          imei: "",
          // Sin IMEI no hay con qué reusar una identidad elegida por IMEI
          // (DEC-MI-11): vuelve a «Ninguno».
          equipoId: null,
          imeiNoDisponible: true,
          identificadorProvisional: identificador,
        }),
      )
      .catch((fallo: unknown) =>
        setErrorGenerar(fallo instanceof Error ? fallo.message : String(fallo)),
      )
      .finally(() => setGenerando(false));
  };
  const cambiar =
    (clave: keyof Ingreso) =>
    (evento: { target: { value: string } }) =>
      onCambiar({ ...ingreso, [clave]: evento.target.value });
  return (
    <>
      <div
        style={{
          display: "grid",
          columnGap: "0.6rem",
          gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 140px), 1fr))",
        }}
      >
        <Campo
          etiqueta={
            ingreso.imeiNoDisponible
              ? "Identificador provisional (no es un IMEI)"
              : "IMEI (obligatorio, o un identificador provisional)"
          }
        >
          <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
            <input
              value={
                ingreso.imeiNoDisponible
                  ? (ingreso.identificadorProvisional ?? "")
                  : ingreso.imei
              }
              onChange={cambiar("imei")}
              readOnly={ingreso.imeiNoDisponible}
              aria-readonly={ingreso.imeiNoDisponible}
              style={{ ...estiloInput, flex: "1 1 9rem" }}
              inputMode="numeric"
            />
            {/* VAL-01: sin IMEI, un identificador provisional generado por
                el sistema (forma de IMEI, nunca un IMEI). */}
            {ingreso.imeiNoDisponible ? (
              <Boton
                variante="secundario"
                onClick={() =>
                  onCambiar({
                    ...ingreso,
                    imei: "",
                    equipoId: null,
                    imeiNoDisponible: false,
                    identificadorProvisional: null,
                  })
                }
              >
                Cargar el IMEI
              </Boton>
            ) : (
              <Boton
                variante="secundario"
                disabled={generando}
                onClick={generarProvisional}
              >
                {generando ? "Generando…" : "Generar identificador provisional"}
              </Boton>
            )}
          </div>
        </Campo>
        {/* UAT-011: el alta de Cliente Externo no pide el número de serie
            (el dato sigue existiendo y otros orígenes lo cargan). */}
        {!clienteExterno && (
          <Campo etiqueta="N.º de serie (si tiene)">
            <input
              value={ingreso.numeroSerie}
              onChange={cambiar("numeroSerie")}
              style={estiloInput}
            />
          </Campo>
        )}
      </div>
      {errorGenerar && (
        <p role="alert" style={{ margin: "-0.3rem 0 0.6rem", fontSize: "0.8rem", color: colores.error }}>
          No se pudo generar el identificador provisional: {errorGenerar}
        </p>
      )}
      {ingreso.imeiNoDisponible && (
        <p
          role="status"
          style={{ margin: "-0.3rem 0 0.6rem", fontSize: "0.8rem", color: colores.alerta }}
        >
          Identificador provisional: sirve para reconocer el equipo y sale
          en la Orden y en el comprobante como provisorio. No es un IMEI y no
          se informa como IMEI. El IMEI real se registra después desde la
          Orden («Registrar o corregir el IMEI real»), hasta la entrega.
        </p>
      )}
      <SelectorIdentidad
        imei={ingreso.imeiNoDisponible ? "" : ingreso.imei}
        numeroSerie={ingreso.numeroSerie}
        elegido={ingreso.equipoId}
        onElegir={(equipoId) =>
          onCambiar({ ...ingresoActual.current, equipoId })
        }
        vinculadoA={ingreso.identidadDeBusqueda}
      />
    </>
  );
}

/**
 * Datos del ingreso, después del bloque del equipo: observaciones, trabajo
 * solicitado, trabajo inicial (fuera de Cliente Externo) y notas internas.
 * El check-in no se pide acá: se registra antes de la entrega, con la
 * reparación lista (UAT-009).
 */
function CamposIngreso({
  ingreso,
  clienteExterno = false,
  tipos,
  modeloId = null,
  actor = null,
  onCambiar,
}: {
  ingreso: Ingreso;
  /** Cliente Externo: sigue con el comprobante de ingreso. */
  clienteExterno?: boolean;
  tipos: TipoReparacion[];
  /** DEC-AJ-12: el modelo elegido en el mismo alta (precio por modelo). */
  modeloId?: string | null;
  actor?: Usuario | null;
  onCambiar: (ingreso: Ingreso) => void;
}) {
  // DEC-AJ-34: con el modelo ya elegido, solo los trabajos compatibles
  // (sin modelo, todos: la marca todavía no se conoce).
  const ofrecidos = tiposParaElEquipo(tiposParaTrabajoInicial(tipos, TIPO_REPARACION_OTROS), {
    marca: "",
    modelo_tecnico_id: modeloId ?? null,
  });
  const cambiar =
    (clave: keyof Ingreso) =>
    (evento: { target: { value: string } }) =>
      onCambiar({ ...ingreso, [clave]: evento.target.value });
  return (
    <>
      <Campo etiqueta="Observaciones del equipo (salen en el comprobante)">
        <textarea
          value={ingreso.observaciones}
          onChange={cambiar("observaciones")}
          rows={3}
          placeholder="Qué declara el cliente, el problema, el estado estético (golpes, rayones) y otras observaciones."
          aria-describedby="ayuda-observaciones"
          style={{ ...estiloInput, resize: "vertical" }}
        />
      </Campo>
      {!ingreso.observaciones.trim() && (
        <p
          id="ayuda-observaciones"
          style={{ margin: "-0.3rem 0 0.6rem", fontSize: "0.75rem", color: colores.alerta }}
        >
          Falta describir el equipo: lo que declara el cliente y cómo se recibe.
        </p>
      )}
      <Campo etiqueta="Trabajo solicitado por el cliente (texto libre)">
        <textarea
          value={ingreso.trabajoSolicitado}
          onChange={cambiar("trabajoSolicitado")}
          rows={2}
          placeholder={AYUDA_TRABAJO_SOLICITADO}
          style={{ ...estiloInput, resize: "vertical" }}
        />
      </Campo>
      {/* VAL-30 (DEC-AJ-39): la verificación de funcionalidades ya no se
          pregunta acá: es el check-in, que se registra desde la Orden. */}
      {/* VAL-21 (DEC-AJ-30): en Cliente Externo los trabajos se agregan
          después de crear la Orden, desde su detalle. */}
      {!clienteExterno && (
      <>
      <Campo etiqueta="Trabajo inicial estandarizado (opcional)">
        <select
          value={ingreso.trabajoInicial}
          onChange={cambiar("trabajoInicial")}
          style={estiloInput}
        >
          <option value="">Sin trabajo: lo define el técnico</option>
          {ofrecidos.map((tipo) => (
            <option key={tipo.id} value={tipo.id}>
              {opcionDeTipo(tipo, modeloId)}
            </option>
          ))}
        </select>
      </Campo>
      <CamposPrecioManual
        tipo={ofrecidos.find((tipo) => tipo.id === ingreso.trabajoInicial)}
        modeloId={modeloId}
        actor={actor}
        estado={ingreso.precioManual}
        onCambio={(precioManual) => onCambiar({ ...ingreso, precioManual })}
        error={precioManualDelAlta(ingreso, ofrecidos, modeloId, actor).error}
        deshabilitado={false}
      />
      </>
      )}
      <Campo etiqueta="Notas internas (solo el personal; no salen en documentos)">
        <input
          value={ingreso.notasInternas}
          onChange={cambiar("notasInternas")}
          style={estiloInput}
        />
      </Campo>
      {/* VAL-22: en Cliente Externo no hay párrafo explicativo del alta. */}
      {!clienteExterno && (
        <p
          style={{
            margin: "0 0 0.6rem",
            fontSize: "0.75rem",
            color: colores.suave,
          }}
        >
          El trabajo inicial se agrega junto con la Orden. La recepción física del equipo se
          confirma después, en la Orden.
        </p>
      )}
    </>
  );
}

interface DatosElegidos {
  nombreApellido: string;
  telefono: string | null;
  clienteId: string | null;
}

/**
 * REQ007.1: el DNI como campo propio, para que «Buscar datos» (al lado)
 * pueda cambiar sin tocarlo (Entrega 2: buscador en una ventana).
 */
function CampoDni({ dni, onDni }: { dni: string; onDni: (dni: string) => void }) {
  return (
    <Campo etiqueta="DNI (opcional)">
      <input
        value={dni}
        inputMode="numeric"
        autoComplete="off"
        onChange={(evento) => onDni(evento.target.value)}
        style={estiloInput}
      />
    </Campo>
  );
}

/**
 * DNI y «Buscar datos» (UAT-010): primero nuestras Órdenes (un cliente que
 * ya vino) y, si hay una fuente externa autorizada, esa fuente. VAL-19: con
 * un único resultado se completan los campos que trae (sin pisar lo cargado
 * a mano sin confirmar); con varios, Recepción elige. La carga manual sigue
 * disponible siempre. El estado vive en el formulario:
 * «Crear Orden» también busca el DNI en nuestra base antes de crear.
 */
function BusquedaPorDni({
  campoDni,
  dniInvalido,
  puedeBuscar,
  buscando,
  resultado,
  error,
  clienteId,
  onBuscar,
  onUsar,
  onDescartar,
  onDesvincular,
  completado = null,
  pendiente = null,
  onConfirmarPendiente,
  buscadorClientes = null,
}: {
  /** REQ007.1: el campo DNI (`CampoDni`), con el botón al lado. */
  campoDni: ReactNode;
  dniInvalido: boolean;
  puedeBuscar: boolean;
  buscando: boolean;
  resultado: BusquedaCliente | null;
  error: string | null;
  clienteId: string | null;
  onBuscar: () => void;
  onUsar: (datos: DatosElegidos) => void;
  onDescartar: () => void;
  onDesvincular: () => void;
  /** VAL-19: aviso de datos completados. */
  completado?: string | null;
  /** VAL-19: datos encontrados que difieren de lo cargado a mano. */
  pendiente?: { encontrado: ClienteEncontrado; conflictos: CampoCliente[] } | null;
  onConfirmarPendiente?: (reemplazar: boolean) => void;
  /** REQ013: «Buscar cliente o equipo», al lado de «Consultar datos por DNI». */
  buscadorClientes?: ReactNode;
}) {
  return (
    <div style={{ marginBottom: "0.6rem" }}>
      <div style={{ display: "flex", gap: "0.5rem", alignItems: "flex-end", flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 10rem" }}>{campoDni}</div>
        <div style={{ marginBottom: "0.6rem" }}>
          <Boton variante="secundario" disabled={!puedeBuscar} onClick={onBuscar}>
            {buscando ? "Buscando…" : "Consultar datos por DNI"}
          </Boton>
        </div>
        {buscadorClientes && <div style={{ marginBottom: "0.6rem" }}>{buscadorClientes}</div>}
      </div>
      {dniInvalido && (
        <p role="alert" style={{ margin: "-0.3rem 0 0.5rem", fontSize: "0.8rem", color: colores.alerta }}>
          El DNI debe tener 7 u 8 dígitos (sin letras).
        </p>
      )}
      {clienteId && (
        <p style={{ margin: "-0.3rem 0 0.5rem", fontSize: "0.8rem", color: colores.ok }}>
          Cliente existente: la Orden queda vinculada a sus Órdenes anteriores.{" "}
          <button
            type="button"
            onClick={onDesvincular}
            style={{ border: 0, background: "none", padding: 0, color: colores.acento, cursor: "pointer", fontSize: "0.8rem", textDecoration: "underline" }}
          >
            Desvincular
          </button>
        </p>
      )}
      {error && (
        <p role="alert" style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.alerta }}>
          {error}
        </p>
      )}
      {completado && (
        <p role="status" style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.ok }}>
          {completado}
        </p>
      )}
      {pendiente && onConfirmarPendiente && (
        <div
          role="alertdialog"
          aria-label="Datos encontrados distintos de los cargados"
          style={{
            border: `1px solid ${colores.alerta}`,
            borderRadius: 6,
            padding: "0.5rem 0.7rem",
            margin: "0 0 0.6rem",
            fontSize: "0.85rem",
          }}
        >
          <p style={{ margin: "0 0 0.4rem" }}>
            La búsqueda encontró datos distintos de los que cargaste:
          </p>
          <ul style={{ margin: "0 0 0.5rem", paddingLeft: "1.1rem" }}>
            {pendiente.conflictos.map((campo) => (
              <li key={campo}>
                {ETIQUETA_CAMPO[campo]}: «{pendiente.encontrado[campo]}»
              </li>
            ))}
          </ul>
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
            <Boton variante="secundario" onClick={() => onConfirmarPendiente(true)}>
              Reemplazar con los encontrados
            </Boton>
            <Boton variante="secundario" onClick={() => onConfirmarPendiente(false)}>
              Mantener los que cargué
            </Boton>
          </div>
        </div>
      )}
      {resultado && (
        <RevisionDeDatos resultado={resultado} onUsar={onUsar} onDescartar={onDescartar} />
      )}
    </div>
  );
}

/** El resultado para revisar: nada se usa sin que Recepción lo elija. */
function RevisionDeDatos({
  resultado,
  onUsar,
  onDescartar,
}: {
  resultado: BusquedaCliente;
  onUsar: (datos: DatosElegidos) => void;
  onDescartar: () => void;
}) {
  return (
    <div
      role="region"
      aria-label="Datos encontrados"
      style={{
        border: `1px solid ${colores.borde}`,
        borderRadius: 6,
        padding: "0.5rem 0.7rem",
        margin: "0 0 0.6rem",
        background: colores.fondo,
        fontSize: "0.85rem",
      }}
    >
      <p style={{ margin: "0 0 0.4rem" }}>{resultado.mensaje}</p>
      {resultado.conocidos.map((conocido) => (
        <div key={conocido.cliente_id} style={{ margin: "0 0 0.5rem" }}>
          <strong>{conocido.nombre_apellido}</strong> · {conocido.telefono}
          {conocido.email ? ` · ${conocido.email}` : ""}
          <span style={{ color: colores.suave }}>
            {" "}
            ·{" "}
            {conocido.ordenes === 0 || !conocido.ultima_orden_id || !conocido.ultima_fecha
              ? "Cliente registrado, sin Órdenes"
              : `${conocido.ordenes === 1 ? "1 Orden" : `${conocido.ordenes} Órdenes`}, la última ${conocido.ultima_orden_id} (${fechaCorta(conocido.ultima_fecha)})`}
          </span>
          <div style={{ marginTop: "0.3rem" }}>
            <Boton
              variante="secundario"
              onClick={() =>
                onUsar({
                  nombreApellido: conocido.nombre_apellido,
                  telefono: conocido.telefono,
                  clienteId: conocido.cliente_id,
                })
              }
            >
              Usar estos datos
            </Boton>
          </div>
        </div>
      ))}
      {resultado.externos.map((persona, indice) => (
        <PersonaParaRevisar
          key={`${persona.nombre_apellido}-${indice}`}
          persona={persona}
          onUsar={onUsar}
        />
      ))}
      <Boton variante="secundario" onClick={onDescartar}>
        {resultado.conocidos.length || resultado.externos.length ? "Descartar" : "Cerrar"}
      </Boton>
    </div>
  );
}

/**
 * El nombre completo que devuelve una fuente externa, tal cual (no se
 * separa), editable antes de confirmarlo.
 */
function PersonaParaRevisar({
  persona,
  onUsar,
}: {
  persona: PersonaExterna;
  onUsar: (datos: DatosElegidos) => void;
}) {
  const [nombreApellido, setNombreApellido] = useState(persona.nombre_apellido);
  return (
    <div style={{ margin: "0 0 0.5rem" }}>
      <Campo etiqueta="Nombre y apellido según la fuente (revisalo)">
        <input
          value={nombreApellido}
          onChange={(evento) => setNombreApellido(evento.target.value)}
          style={estiloInput}
        />
      </Campo>
      <Boton
        variante="secundario"
        disabled={nombreApellido.trim() === ""}
        onClick={() =>
          onUsar({
            nombreApellido: nombreApellido.trim(),
            telefono: null,
            clienteId: null,
          })
        }
      >
        Usar estos datos
      </Boton>
    </div>
  );
}

/** Campos del alta de cliente externo (dentro de "Nueva Orden"). */
export function FormularioNuevaOrden({
  actor,
  ocupado,
  tipos,
  onCrear,
}: {
  actor: Usuario | null;
  ocupado: boolean;
  tipos: TipoReparacion[];
  /**
   * REQ007 (DEC-AJ-83): crea la Orden con sus reparaciones y check-in, y
   * emite la Orden de Recepción (sin reparaciones, queda para el
   * diagnóstico). Sin seña (REQ007.4). `pin`: el PIN de desbloqueo, que se
   * guarda aparte.
   */
  onCrear: (datos: DatosNuevaOrden, pin: string | null) => void;
}) {
  const [nombreApellido, setNombreApellido] = useState("");
  const [telefono, setTelefono] = useState("");
  const [dni, setDni] = useState("");
  // Cliente que ya tiene Órdenes y cuyos datos eligió usar Recepción.
  const [clienteId, setClienteId] = useState<string | null>(null);
  const [buscando, setBuscando] = useState(false);
  const [resultado, setResultado] = useState<BusquedaCliente | null>(null);
  const [errorBusqueda, setErrorBusqueda] = useState<string | null>(null);
  // Para qué DNI ya se buscó (crear con un DNI nuevo lo busca antes).
  const [buscadoPara, setBuscadoPara] = useState<string | null>(null);
  // VAL-19: campos que el usuario cambió a mano (no se pisan sin confirmar)
  // y lo encontrado que difiere de ellos.
  const [editados, setEditados] = useState<Set<CampoCliente>>(new Set());
  const [pendiente, setPendiente] = useState<{
    encontrado: ClienteEncontrado;
    conflictos: CampoCliente[];
  } | null>(null);
  const [completado, setCompletado] = useState<string | null>(null);
  // REQ013: la ventana «Buscar cliente o equipo».
  const [buscadorAbierto, setBuscadorAbierto] = useState(false);
  // Del catálogo técnico de modelos (búsqueda) o a mano si no está.
  const catalogo = useModelosEquipo();
  const [equipo, setEquipo] = useState<EquipoElegido>(EQUIPO_VACIO);
  const [ingreso, setIngreso] = useState<Ingreso>(ingresoInicial);
  // REQ007: reparaciones, check-in y PIN en la misma pantalla (REQ007.4:
  // sin seña; los pagos se registran después, en Pagos de la Orden).
  const [trabajos, setTrabajos] = useState<TrabajoEnAlta[]>([]);
  const [checkin, setCheckin] = useState<CheckinDelAlta>("");
  const [observacionesCheckin, setObservacionesCheckin] = useState("");
  // REQ015 (DEC-AJ-93): la garantía de la Orden y los parámetros generales.
  const [garantiaOrden, setGarantiaOrden] = useState<GarantiaOrdenEnAlta>(GARANTIA_ORDEN_VACIA);
  const [parametrosGarantia, setParametrosGarantia] = useState<ParametrosGarantiaAlta | null>(
    null,
  );
  useEffect(() => {
    let vigente = true;
    obtenerParametrosGarantia()
      .then((leidos) => vigente && setParametrosGarantia(leidos))
      .catch(() => undefined);
    return () => {
      vigente = false;
    };
  }, []);
  const [pin, setPin] = useState("");
  // REQ024 (DEC-AJ-100): indicador informativo, sin efecto operativo.
  const [esGarantia, setEsGarantia] = useState(false);

  // CFG-02 (brecha 18): el permiso configurable ORDEN_CREAR, no el rol.
  const esRecepcion = puede(actor, "ORDEN_CREAR", ["RECEPCION"]);
  const dniNormalizado = normalizarDni(dni);
  const dniInvalido = dni.trim() !== "" && dniNormalizado === null;
  const datosEquipo = datosDelEquipo(catalogo.modelos.length > 0, equipo);
  const modeloId =
    datosEquipo && "modelo_tecnico_id" in datosEquipo ? datosEquipo.modelo_tecnico_id : null;
  const faltanDelIngreso = faltantesDelIngreso(ingreso);
  const faltanDelAlta = faltantesDelAlta(
    trabajos,
    tipos,
    modeloId,
    checkin,
    puedePrecioManual(actor),
    garantiaOrden,
    parametrosGarantia,
  );
  const puedeCargarPin = puede(actor, "PIN_DESBLOQUEO_GESTIONAR", [
    "RECEPCION",
    "TECNICO",
    "COORDINADOR_RMA",
    "ADMINISTRADOR",
  ]);
  const ofrecidos = tiposParaElEquipo(tiposParaTrabajoInicial(tipos, TIPO_REPARACION_OTROS), {
    marca: "",
    modelo_tecnico_id: modeloId ?? null,
  });
  const otros = tipos.find((tipo) => tipo.id === TIPO_REPARACION_OTROS);
  const completo =
    nombreApellido.trim() &&
    telefono.trim() &&
    datosEquipo &&
    faltanDelIngreso.length === 0 &&
    faltanDelAlta.length === 0 &&
    !dniInvalido;
  // REQ013: el mismo permiso que «Consultar datos por DNI» (sin exigir un DNI).
  const puedeBuscarClientes =
    actor !== null && puede(actor, "CLIENTE_BUSCAR", ["RECEPCION", "ADMINISTRADOR"]);
  const puedeBuscar = puedeBuscarClientes && dniNormalizado !== null && !buscando;

  /** VAL-19: completa lo que trae la búsqueda sin pisar lo cargado. */
  function completarCon(encontrado: ClienteEncontrado, fuente: string | null) {
    const { aplicar, conflictos } = autocompletar(
      encontrado,
      { nombreApellido, telefono },
      editados,
    );
    if (aplicar.nombreApellido) setNombreApellido(aplicar.nombreApellido);
    if (aplicar.telefono) setTelefono(aplicar.telefono);
    if (conflictos.length > 0) {
      setPendiente({ encontrado, conflictos });
      return;
    }
    setClienteId(encontrado.clienteId);
    setCompletado(
      `Datos completados${fuente ? ` desde ${fuente}` : ""}: revisalos, se pueden editar.`,
    );
  }

  function confirmarPendiente(reemplazar: boolean) {
    if (!pendiente) return;
    if (reemplazar) {
      for (const campo of pendiente.conflictos) {
        const valor = pendiente.encontrado[campo];
        if (!valor) continue;
        if (campo === "nombreApellido") setNombreApellido(valor);
        else setTelefono(valor);
      }
    }
    // Un cliente de nuestra base queda vinculado igual (es su DNI).
    setClienteId(pendiente.encontrado.clienteId);
    setPendiente(null);
  }

  /**
   * REQ013 (D-1): «Cargar solo el cliente». Nombre, DNI y teléfono (el
   * formulario no tiene email) y el cliente queda vinculado; lo cargado a
   * mano que difiere pide confirmación (VAL-19). Todo queda editable.
   */
  function cargarCliente(cliente: ClienteBuscado, conservarEquipo = false) {
    const datos = clienteParaFormulario(cliente);
    // Revisión E2: si ya había un cliente cargado, lo que el nuevo no trae
    // no puede quedar del anterior (DNI o teléfono de otra persona).
    const reemplazaCargado = clienteId !== null;
    setBuscadorAbierto(false);
    setResultado(null);
    setErrorBusqueda(null);
    setPendiente(null);
    setCompletado(null);
    // El vínculo anterior nunca sobrevive: lo fija `completarCon` o la
    // confirmación de VAL-19.
    setClienteId(null);
    // «Solo el cliente»: el Equipo que cargó una búsqueda anterior (de otro
    // cliente) se quita; lo escrito a mano se conserva.
    if (!conservarEquipo && ingreso.identidadDeBusqueda !== null) {
      setEquipo(EQUIPO_VACIO);
      setIngreso((previo) => ({
        ...previo,
        imei: "",
        numeroSerie: "",
        equipoId: null,
        imeiNoDisponible: false,
        identificadorProvisional: null,
        identidadDeBusqueda: null,
      }));
    }
    if (datos.dni) {
      setDni(datos.dni);
      // Ya es el DNI de ese cliente: «Crear Orden» no lo vuelve a buscar.
      setBuscadoPara(normalizarDni(datos.dni));
    } else if (reemplazaCargado) {
      setDni("");
      setBuscadoPara(null);
    }
    if (reemplazaCargado && !datos.telefono) setTelefono("");
    completarCon(clienteEncontradoDe(datos), null);
  }

  /**
   * REQ013 (D-1): «Cargar cliente y equipo». Además del cliente, el Equipo
   * ya conocido (como si se eligiera en «Buscar el equipo por IMEI o
   * serie»), con su IMEI, número de serie o identificador provisional,
   * modelo y color. Sin PIN, observaciones ni trabajos: el ingreso de hoy se
   * carga a mano. Un Equipo sin IMEI ni serie no se puede vincular: se
   * cargan sus datos y se avisa.
   */
  function cargarClienteYEquipo(cliente: ClienteBuscado, equipoDelCliente: EquipoDeCliente) {
    cargarCliente(cliente, true);
    const elegido = equipoParaFormulario(equipoDelCliente, catalogo.modelos);
    setEquipo(elegido.equipo);
    setIngreso((previo) => ({
      ...previo,
      imei: elegido.imei,
      numeroSerie: elegido.numeroSerie,
      imeiNoDisponible: elegido.imeiNoDisponible,
      identificadorProvisional: elegido.identificadorProvisional,
      equipoId: elegido.equipoId,
      identidadDeBusqueda: elegido.vinculable
        ? { imei: elegido.imei, numeroSerie: elegido.numeroSerie }
        : null,
    }));
    if (!elegido.vinculable) {
      setCompletado(
        "Ese equipo no tiene IMEI ni número de serie: se cargaron su marca, modelo y color, sin vincular sus Órdenes anteriores.",
      );
    }
  }

  async function buscar(externa: boolean): Promise<BusquedaCliente | null> {
    if (!actor || !dniNormalizado) return null;
    setBuscando(true);
    setErrorBusqueda(null);
    setResultado(null);
    setPendiente(null);
    setCompletado(null);
    try {
      const encontrado = await buscarClientePorDni(dniNormalizado, actor.id, externa);
      setBuscadoPara(dniNormalizado);
      // VAL-19: un único resultado confiable completa el formulario.
      const unico = candidatoUnico(encontrado);
      if (unico) completarCon(unico, encontrado.fuente);
      // Varios, ninguno o un aviso: se muestran para elegir o seguir a mano.
      else if (externa || encontrado.origen === "BASE") setResultado(encontrado);
      return encontrado;
    } catch (fallo) {
      // Una búsqueda fallida nunca impide crear la Orden.
      if (externa) {
        setErrorBusqueda(
          fallo instanceof ApiError
            ? fallo.message
            : "No se pudo buscar. Cargá los datos a mano.",
        );
      }
      return null;
    } finally {
      setBuscando(false);
    }
  }

  async function crear() {
    if (!actor) return;
    // Un DNI que ya es de un cliente se reutiliza: antes de crear se busca
    // en nuestra base (si no se buscó) y, si ya existe, se muestra para
    // elegirlo. Si la búsqueda falla, se crea igual (el backend tampoco
    // deja duplicar).
    if (dniNormalizado && !clienteId && buscadoPara !== dniNormalizado) {
      const encontrado = await buscar(false);
      if (encontrado?.origen === "BASE") return;
    }
    const { identificadores, falla, recepcion } = datosDeIngreso(ingreso);
    if (!datosEquipo) return;
    // REQ007 (DEC-AJ-83): con sus reparaciones y check-in (sin seña,
    // REQ007.4); el PIN se guarda aparte, ya creada la Orden.
    const alta = cuerpoAltaCompleta(
      trabajos,
      tipos,
      modeloId,
      checkin,
      garantiaOrden,
      parametrosGarantia,
    );
    onCrear(
      {
        ...alta,
        checkin: alta.checkin && {
          ...alta.checkin,
          observaciones: observacionesCheckin.trim() || null,
        },
        usuario_id: actor.id,
        cliente: {
          nombre_apellido: nombreApellido.trim(),
          telefono: telefono.trim(),
          dni: dniNormalizado,
          ...(clienteId ? { id: clienteId } : {}),
        },
        equipo: {
          ...datosEquipo,
          falla_reportada: falla,
          ...identificadores,
        },
        recepcion,
        es_garantia: esGarantia,
      },
      puedeCargarPin ? pin.trim() || null : null,
    );
  }

  return (
    <div>
      {!esRecepcion && (
        <p
          style={{
            margin: "0 0 0.6rem",
            fontSize: "0.8rem",
            color: colores.alerta,
          }}
        >
          Tu usuario no tiene el permiso para crear Órdenes.
        </p>
      )}
      {/* REQ007.1: nombre y apellido, DNI (con «Consultar datos por DNI») y teléfono. */}
      <Campo etiqueta="Nombre y apellido">
        <input
          value={nombreApellido}
          autoComplete="off"
          onChange={(evento) => {
            setNombreApellido(evento.target.value);
            setEditados((previos) => new Set(previos).add("nombreApellido"));
          }}
          style={estiloInput}
        />
      </Campo>
      <BusquedaPorDni
        campoDni={
          <CampoDni
            dni={dni}
            onDni={(valor) => {
              setDni(valor);
              // Otro DNI ya no es el cliente elegido.
              setClienteId(null);
              setResultado(null);
              setErrorBusqueda(null);
            }}
          />
        }
        dniInvalido={dniInvalido}
        puedeBuscar={puedeBuscar}
        buscando={buscando}
        resultado={resultado}
        error={errorBusqueda}
        clienteId={clienteId}
        onBuscar={() => void buscar(true)}
        onUsar={(datos) => {
          setNombreApellido(datos.nombreApellido);
          if (datos.telefono) setTelefono(datos.telefono);
          setClienteId(datos.clienteId);
          setResultado(null);
        }}
        completado={completado}
        pendiente={pendiente}
        onConfirmarPendiente={confirmarPendiente}
        onDescartar={() => setResultado(null)}
        onDesvincular={() => setClienteId(null)}
        buscadorClientes={
          puedeBuscarClientes ? (
            <Boton
              variante="secundario"
              disabled={buscando}
              onClick={() => setBuscadorAbierto(true)}
            >
              Buscar cliente o equipo
            </Boton>
          ) : null
        }
      />
      {buscadorAbierto && actor && (
        <VentanaBuscadorClientes
          usuarioId={actor.id}
          consultaInicial={dniNormalizado ?? ""}
          onCerrar={() => setBuscadorAbierto(false)}
          onCargarCliente={cargarCliente}
          onCargarClienteYEquipo={cargarClienteYEquipo}
        />
      )}
      <Campo etiqueta="Teléfono">
        <input
          value={telefono}
          onChange={(evento) => {
            setTelefono(evento.target.value);
            setEditados((previos) => new Set(previos).add("telefono"));
          }}
          style={estiloInput}
        />
      </Campo>
      {/* REQ007.2: IMEI (con el identificador provisional y la búsqueda
          del equipo), marca, modelo y variante, color y PIN. */}
      <CamposIdentificacionEquipo
        ingreso={ingreso}
        clienteExterno
        onCambiar={setIngreso}
      />
      <SelectorEquipo
        modelos={catalogo.modelos}
        cargando={catalogo.cargando}
        error={catalogo.error}
        valor={equipo}
        onCambiar={setEquipo}
        despuesDelColor={puedeCargarPin ? <PinDelAlta pin={pin} onPin={setPin} /> : null}
      />
      <CamposIngreso
        ingreso={ingreso}
        clienteExterno
        tipos={tipos}
        modeloId={modeloId}
        actor={actor}
        onCambiar={setIngreso}
      />
      <SeccionesAlta
        tipos={tipos}
        ofrecidos={otros && !ofrecidos.includes(otros) ? [...ofrecidos, otros] : ofrecidos}
        modeloId={modeloId}
        trabajos={trabajos}
        checkin={checkin}
        observacionesCheckin={observacionesCheckin}
        garantia={garantiaOrden}
        parametrosGarantia={parametrosGarantia}
        onGarantia={setGarantiaOrden}
        onTrabajos={setTrabajos}
        onCheckin={setCheckin}
        onObservacionesCheckin={setObservacionesCheckin}
        puedePrecioManual={puedePrecioManual(actor)}
      />
      {/* REQ024 (DEC-AJ-100): solo informativo; no cambia el origen, los
          precios, las autorizaciones ni la garantía. */}
      <label
        style={{ display: "flex", gap: "0.4rem", alignItems: "center", margin: "0 0 0.75rem" }}
      >
        <input
          type="checkbox"
          checked={esGarantia}
          onChange={(evento) => setEsGarantia(evento.target.checked)}
          disabled={!esRecepcion || ocupado}
        />
        <span>
          Es una garantía{" "}
          <span style={{ fontSize: "0.8rem", color: colores.suave }}>
            (informativo: no cambia precios, cobro ni autorizaciones)
          </span>
        </span>
      </label>
      {faltanDelAlta.length > 0 && (
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.alerta }}>
          Para crear la Orden falta {faltanDelAlta.join(", ")}.
        </p>
      )}
      {!dni.trim() && (
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
          Sin DNI: se puede crear igual; el comprobante dirá «sin DNI».
        </p>
      )}
      {!nombreApellido.trim() && (
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.alerta }}>
          Falta el nombre y apellido del cliente.
        </p>
      )}
      {!telefono.trim() && (
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.alerta }}>
          Falta el teléfono del cliente.
        </p>
      )}
      {faltanDelIngreso.length > 0 && (
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.alerta }}>
          Para crear la Orden falta {faltanDelIngreso.join(" y ")}.
        </p>
      )}
      {/* DEC-AJ-08: una sola acción. VAL-02: abre el detalle de la Orden;
          el comprobante queda en «Documentos» para verlo e imprimirlo. */}
      <Boton
        disabled={!esRecepcion || ocupado || buscando || !completo || !actor}
        onClick={() => void crear()}
      >
        Crear la orden e imprimir la Orden de Recepción
      </Boton>
    </div>
  );
}
