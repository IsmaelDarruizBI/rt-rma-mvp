/**
 * Acciones que la Orden admite ahora.
 *
 * La lista NO se calcula acá: la manda el backend en
 * `acciones_disponibles`. El frontend solo decide cuáles mostrarle al
 * actor seleccionado y qué formulario necesita cada una.
 *
 * Ocultar un botón es comodidad, no seguridad: el backend valida el rol
 * igual (PROC-REP V1.3 define el actor de cada nodo).
 */

import { type ReactNode, useEffect, useId, useState } from "react";

import type { TipoMotivo } from "../../api/operativa";

import {
  type DatosEntrega,
  type DatosRetiro,
  type PedidoModificarPrecio,
  type PedidoPrecioManual,
  TIPO_REPARACION_OTROS,
  type TrabajoOtros,
} from "../../api/ordenes";
import {
  Boton,
  Campo,
  colores,
  estiloInput,
  importe,
} from "../../components/ui";
import type {
  Accion,
  DetalleOrigen,
  Estacion,
  ImpactoOverride,
  InsumoPrevisto,
  InsumoUtilizado,
  ExcepcionPedida,
  ResultadoEvaluacionTecnica,
  Orden,
  Prioridad,
  ResultadoCheckin,
  SolicitudDesistimiento,
  TipoReparacion,
  Usuario,
  VigenciaGarantia,
} from "../../types/api";
import { avisoRecalculo } from "./ajusteComercial";
import { nombreDeUsuario } from "./DetalleOrden";
import { checkinPendiente, faltantesDelRetiro } from "./entrega";
import {
  CAUSAS_NO_OK,
  type CausaNoOk,
  type EleccionCheckin,
  eleccionDeResultado,
  esPorOrden,
  resultadoDeEleccion,
  textoGarantia,
  textoRegistroCheckin,
} from "./garantiaOrden";
import { referenciaParaCheckin } from "./ingresoAjustes";
import {
  SOLICITANTE,
  type SolicitanteAnulacion,
  avisoCancelacionOrden,
  motivosDeBloqueo,
  trabajosACancelar,
} from "./cancelacion";
import { CampoMotivo, useMotivos } from "./CampoMotivo";
import { SelectorLote, useSaldosLotes } from "../inventario/lotes";
import {
  MOTIVO_ANULACION_PREDETERMINADO,
  type MotivoElegido,
  motivoCompleto,
  motivoPredeterminado,
  SIN_MOTIVO,
} from "./motivos";
import {
  nombreDeAccion,
  descripcionCheckin,
  nombreAccion,
  nombreTrabajo,
} from "./etiquetas";
import {
  accionPermitidaPorOrigen,
  accionesConFormularioDelFlujo,
  trabajosDeLaAccion,
} from "./acciones";
import { avisoDeCompatibilidad, nombreCompletoDeTipo, tiposParaElEquipo } from "./compatibilidad";
import { Confirmacion } from "./PagosOrden";
import {
  CamposPrecioManual,
  FormularioDefinirPrecio,
  FormularioModificarPrecio,
  opcionDeTipo,
  OpcionesTipos,
  ResumenCombinacion,
  usePrecioManual,
} from "./PrecioTrabajo";
import { PRECIO_PENDIENTE, precioDelTipo, textoPrecioDelDetalle } from "./precioModelo";
import {
  CODIGOS_SECUNDARIOS,
  TituloAccion,
  UbicacionAccion,
} from "./presentacion";
import { opcionDePrioridad, prioridadPropuesta } from "./prioridad";
import { requisitosPendientes, textoCantidad } from "./piezas";
import { explicacionTrabajoRecepcion } from "./trabajoRecepcion";

export interface EjecutorAcciones {
  /**
   * `otros`: descripción y precio de un trabajo «Otros». `manual`
   * (DEC-AJ-12): precio manual con motivo de un Tipo sin precio de
   * catálogo para el modelo (solo con PRECIO_MANUAL).
   */
  agregarDetalle: (
    tipoReparacionId: string,
    otros: TrabajoOtros | null,
    manual?: PedidoPrecioManual | null,
  ) => void;
  /** VAL-07: Recepción agrega un trabajo a la Orden ya creada. */
  agregarTrabajoRecepcion: (
    tipoReparacionId: string,
    otros: TrabajoOtros | null,
    manual?: PedidoPrecioManual | null,
  ) => void;
  /** DEC-AJ-12: «Definir precio» de un trabajo pendiente. */
  modificarPrecio: (detalleId: string, pedido: PedidoModificarPrecio) => void;
  definirPrecio: (detalleId: string, manual: PedidoPrecioManual | null) => void;
  finalizarDefinicion: () => void;
  encolar: (prioridad: number) => void;
  tomar: (estacionId: string) => void;
  iniciarDetalle: (detalleId: string) => void;
  completarEjecucion: (
    ejecucionId: string,
    insumosUtilizados: InsumoUtilizado[],
    observaciones: string,
  ) => void;
  esperarRecursos: () => void;
  revalidarRecursos: () => void;
  /** E3: impacto en el stock, para mostrarlo ANTES de confirmar. */
  consultarImpactoOverride: (detalleId: string) => Promise<ImpactoOverride>;
  /** Solo se llama con la confirmación explícita del impacto (E3). */
  overrideRecursos: (detalleId: string, motivo: string) => void;
  interrumpirEjecucion: (
    ejecucionId: string,
    insumosUtilizados: InsumoUtilizado[],
    motivo: string,
    observaciones: string,
    resultado: ResultadoDesistimiento | null,
    motivoCodigo: string | null,
  ) => void;
  requerirRedefinicion: (
    ejecucionId: string,
    insumosUtilizados: InsumoUtilizado[],
    motivo: string,
    observaciones: string,
  ) => void;
  revisarDetalle: (detalleId: string, resultado: string) => void;
  redefinirDetalle: (
    detalleId: string,
    tipoReparacionId: string,
    manual?: PedidoPrecioManual | null,
  ) => void;
  evaluarDetalle: (
    detalleId: string,
    resultado: ResultadoEvaluacionTecnica,
    observaciones: string | null,
    tipoReparacionId: string | null,
    adicionales: string[],
    manual?: PedidoPrecioManual | null,
  ) => void;
  agregarTrabajoAdicional: (
    tipoReparacionId: string,
    observaciones: string | null,
    manual?: PedidoPrecioManual | null,
  ) => void;
  aprobarControl: (detalleId: string | null, observaciones: string) => void;
  liberarOrden: () => void;
  notificar: () => void;
  /** Entrega en una sola confirmación: quién retira y el check-in que falte. */
  entregar: (retiro: DatosEntrega) => void;
  informarRt: () => void;
  devolverRt: () => void;
  iniciarGarantiaRma: (
    detalleOrigenIds: string[],
    excepciones: ExcepcionPedida[],
  ) => void;
  enviarARevision: (motivo: string) => void;
  realizarRevision: (resultado: string) => void;
  agregarDetalleDesdeRevision: (
    tipoReparacionId: string,
    detalleOrigenId: string | null,
    otros: TrabajoOtros | null,
    manual?: PedidoPrecioManual | null,
  ) => void;
  finalizarSinReparacion: (motivo: string, observaciones: string) => void;
  /** PROC-REP-235: reabre el Detalle para retrabajo. */
  rechazarControl: (detalleId: string, motivo: string) => void;
  /** PROC-REP-270 sobre una Orden CANCELADA. */
  registrarDevolucion: (retiro: DatosRetiro) => void;
  /** PROC-REP-300. */
  cancelarDetalle: (
    detalleId: string,
    motivo: string,
    motivoCodigo: string | null,
  ) => void;
  /** PROC-REP-305 / 306 (pide confirmación antes). */
  cancelarOrden: (
    motivo: string,
    motivoCodigo: string | null,
    solicitadaPor: SolicitanteAnulacion,
  ) => void;
  /** En cola o en reparación: no vuelve a encolar. */
  cambiarPrioridad: (prioridad: number, motivo: string | null) => void;
  /** La Orden de OTRO técnico: con motivo; ya confirmado en el formulario. */
  liberarOrdenAjena: (motivo: string, insumosUtilizados: InsumoUtilizado[]) => void;
  ajustarGarantia: (detalleId: string, dias: number, motivo: string) => void;
  /** D-G7 (DEC-AJ-93): la garantía de la Orden, con motivo. */
  ajustarGarantiaOrden: (dias: number, motivo: string) => void;
  /** Antes de entregar: el resultado del check-in (DEC-AJ-94). */
  /** DEC-MI-05: `motivo` al corregir un check-in ya registrado. */
  registrarCheckin: (
    resultado: ResultadoCheckin,
    motivo?: string | null,
    observaciones?: string | null,
  ) => void;
}

interface Props {
  orden: Orden;
  actor: Usuario | null;
  usuarios: Usuario[];
  tipos: TipoReparacion[];
  estaciones: Estacion[];
  prioridades: Prioridad[];
  ocupado: boolean;
  ejecutar: EjecutorAcciones;
}

/**
 * Las acciones del flujo que la Orden admite ahora (`acciones_disponibles`).
 *
 * La lista la manda el backend. Cada formulario se ubica solo: el de la
 * tarea pendiente va a «Próximo paso», el excepcional a «Otras acciones»
 * y el resto queda acá. Registrar un pago vive en «Cobros», con el saldo
 * y los medios de pago.
 */
export function AccionesOrden(props: Props) {
  // Registrar un pago vive en «Cobros»; generar el comprobante de ingreso,
  // en «Documentos» (con su visor, el PDF y WhatsApp). VAL-36: también el
  // check-in que llega con la custodia, cuyo botón está en «Cliente y
  // equipo».
  const acciones = accionesConFormularioDelFlujo(props.orden);
  return (
    <>
      {acciones.map((accion) => (
        <AccionUnica
          key={accion.codigo + (accion.detalle_id ?? "")}
          accion={accion}
          {...props}
        />
      ))}
    </>
  );
}

/**
 * Cancelaciones de la Orden (PROC-REP-300/305/306), aparte de la acción del
 * flujo: son capacidades excepcionales, posibles en casi cualquier etapa.
 * Las publica el backend en `acciones_cancelacion`; van a «Otras acciones».
 * Cancelar la Orden completa pide confirmación.
 */
export function CancelacionesOrden(props: Props) {
  return (
    <>
      {props.orden.acciones_cancelacion.map((accion) => (
        <AccionUnica
          key={accion.codigo + (accion.detalle_id ?? "")}
          accion={accion}
          {...props}
        />
      ))}
    </>
  );
}

/**
 * Capacidades que no avanzan el proceso (`acciones_complementarias`):
 * cambiar la prioridad, liberar la Orden de otro técnico y ajustar el plazo
 * de garantía de un trabajo. Van a «Otras acciones» o, la liberación, a
 * «Situaciones especiales».
 */
export function ComplementariasOrden(props: Props) {
  return (
    <>
      {props.orden.acciones_complementarias
        .filter((accion) => accionPermitidaPorOrigen(accion, props.orden))
        .map((accion) => (
          <AccionUnica
            key={accion.codigo + (accion.detalle_id ?? "")}
            accion={accion}
            {...props}
          />
        ))}
    </>
  );
}

/**
 * Una acción con su formulario. Si el usuario actual no puede ejecutarla
 * (rol o titular de la toma) no se dibuja: «Próximo paso» dice a quién le
 * toca. Ocultarla es comodidad, no seguridad: el backend valida igual.
 */
function AccionUnica({
  accion,
  orden,
  actor,
  usuarios,
  tipos,
  estaciones,
  prioridades,
  ocupado,
  ejecutar,
}: Props & { accion: Accion }) {
  const formulario = (
    <FormularioAccion
      accion={accion}
      orden={orden}
      actor={actor}
      usuarios={usuarios}
      tipos={tipos}
      estaciones={estaciones}
      prioridades={prioridades}
      deshabilitado={ocupado}
      ejecutar={ejecutar}
    />
  );
  return (
    <UbicacionAccion accion={accion}>
      <div
        style={{
          marginBottom: "0.9rem",
          paddingBottom: "0.9rem",
          borderBottom: `1px solid ${colores.borde}`,
        }}
      >
        {CODIGOS_SECUNDARIOS.has(accion.codigo) ? (
          // La tarea ya dice en qué trabajo: el botón va corto.
          <OpcionSecundaria
            titulo={nombreDeAccion(accion)}
          >
            {formulario}
          </OpcionSecundaria>
        ) : (
          <>
            <TituloAccion>{nombreAccion(orden, accion)}</TituloAccion>
            {formulario}
          </>
        )}
      </div>
    </UbicacionAccion>
  );
}

/**
 * Otra salida de la misma tarea, menos habitual (interrumpir junto a
 * completar): un botón secundario a la vista que despliega su formulario.
 */
function OpcionSecundaria({
  titulo,
  children,
}: {
  titulo: string;
  children: ReactNode;
}) {
  const [abierta, setAbierta] = useState(false);
  if (!abierta) {
    return (
      <Boton variante="secundario" onClick={() => setAbierta(true)}>
        {titulo}
      </Boton>
    );
  }
  return (
    <div
      style={{
        padding: "0.7rem 0.8rem",
        borderRadius: 6,
        border: `1px solid ${colores.alerta}`,
        background: "#fffaf0",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "baseline",
          gap: "0.5rem",
          marginBottom: "0.5rem",
        }}
      >
        <strong>{titulo}</strong>
        <button
          type="button"
          onClick={() => setAbierta(false)}
          style={{
            border: "none",
            background: "none",
            padding: 0,
            color: colores.acento,
            textDecoration: "underline",
            cursor: "pointer",
            font: "inherit",
            fontSize: "0.85rem",
          }}
        >
          Volver
        </button>
      </div>
      {children}
    </div>
  );
}

function FormularioAccion({
  accion,
  orden,
  actor,
  usuarios,
  tipos,
  estaciones,
  prioridades,
  deshabilitado,
  ejecutar,
}: {
  accion: Accion;
  orden: Orden;
  actor: Usuario | null;
  usuarios: Usuario[];
  tipos: TipoReparacion[];
  estaciones: Estacion[];
  prioridades: Prioridad[];
  deshabilitado: boolean;
  ejecutar: EjecutorAcciones;
}) {
  // DEC-AJ-12: los selectores muestran el precio para el modelo de la Orden.
  const modeloId = orden.equipo.modelo_tecnico_id ?? null;
  // VAL-32: el nombre del modelo técnico (no el comercial de un Equipo RT).
  const modeloNombre = orden.equipo.modelo_tecnico_nombre ?? null;
  // DEC-AJ-34: solo los trabajos compatibles con el equipo (el backend lo
  // valida igual); los nombres de lo ya cargado salen de `tipos`.
  const ofrecidos = tiposParaElEquipo(tipos, orden.equipo);
  const aviso = avisoDeCompatibilidad(orden.equipo, tipos, ofrecidos);
  switch (accion.codigo) {
    case "AGREGAR_DETALLE":
      return (
        <FormularioAgregarDetalle
          tipos={ofrecidos}
          aviso={aviso}
          modeloId={modeloId}
          modeloNombre={modeloNombre}
          actor={actor}
          cantidadDetallesActual={orden.reparaciones_detail.length}
          detallesOrigen={[]}
          deshabilitado={deshabilitado}
          onConfirmar={(tipoId, _origen, otros, manual) =>
            ejecutar.agregarDetalle(tipoId, otros, manual)
          }
        />
      );

    // VAL-07: el mismo formulario. VAL-15: en Cliente Externo el trabajo
    // queda autorizado al agregarlo (lo agrega Recepción); no se ejecuta
    // sin la evaluación técnica.
    case "AGREGAR_TRABAJO_RECEPCION":
      return (
        <>
          <p style={{ margin: "0 0 0.5rem", fontSize: "0.85rem", color: colores.suave }}>
            {explicacionTrabajoRecepcion(orden)}
          </p>
          <FormularioAgregarDetalle
            tipos={ofrecidos}
            aviso={aviso}
            modeloId={modeloId}
            modeloNombre={modeloNombre}
            actor={actor}
            cantidadDetallesActual={orden.reparaciones_detail.length}
            detallesOrigen={[]}
            deshabilitado={deshabilitado}
            onConfirmar={(tipoId, _origen, otros, manual) =>
              ejecutar.agregarTrabajoRecepcion(tipoId, otros, manual)
            }
          />
        </>
      );

    case "DEFINIR_PRECIO": {
      const detalle = orden.reparaciones_detail.find(
        (candidato) => candidato.id === accion.detalle_id,
      );
      return (
        <FormularioDefinirPrecio
          detalle={detalle}
          tipo={tipos.find((tipo) => tipo.id === detalle?.tipo_reparacion_id)}
          modeloId={modeloId}
          actor={actor}
          deshabilitado={deshabilitado || !accion.detalle_id}
          onConfirmar={(manual) =>
            accion.detalle_id && ejecutar.definirPrecio(accion.detalle_id, manual)
          }
        />
      );
    }

    case "MODIFICAR_PRECIO": {
      const detalle = orden.reparaciones_detail.find(
        (candidato) => candidato.id === accion.detalle_id,
      );
      return (
        <FormularioModificarPrecio
          orden={orden}
          detalle={detalle}
          deshabilitado={deshabilitado}
          onConfirmar={(pedido) =>
            detalle && ejecutar.modificarPrecio(detalle.id, pedido)
          }
        />
      );
    }

    case "FINALIZAR_DEFINICION":
      return (
        <FormularioFinalizarDefinicion
          orden={orden}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.finalizarDefinicion}
        />
      );

    case "ESPERAR_RECURSOS":
      return (
        <Boton disabled={deshabilitado} onClick={ejecutar.esperarRecursos}>
          Dejar esperando repuestos (sin forzar el trabajo)
        </Boton>
      );

    case "OVERRIDE_RECURSOS":
      return (
        <FormularioMotivoOverride
          deshabilitado={deshabilitado || accion.detalle_id === null}
          orden={orden}
          detalleId={accion.detalle_id}
          consultarImpacto={ejecutar.consultarImpactoOverride}
          onConfirmar={ejecutar.overrideRecursos}
        />
      );

    case "REVALIDAR_RECURSOS":
      return (
        <Boton disabled={deshabilitado} onClick={ejecutar.revalidarRecursos}>
          Revalidar la disponibilidad de repuestos
        </Boton>
      );

    case "ENVIAR_A_REVISION":
      // VAL-20 (DEC-AJ-29): «Solicitar revisión técnica», con motivo; es lo
      // único que deriva la Orden al taller para definir los trabajos.
      return (
        <FormularioSolicitarRevision
          orden={orden}
          bloqueo={accion.bloqueo}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.enviarARevision}
        />
      );

    case "REALIZAR_REVISION":
      return (
        <FormularioResultadoRevision
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.realizarRevision}
        />
      );

    case "AGREGAR_DETALLE_DESDE_REVISION":
      return (
        <FormularioAgregarDetalle
          tipos={ofrecidos}
          aviso={aviso}
          modeloId={modeloId}
          modeloNombre={modeloNombre}
          actor={actor}
          cantidadDetallesActual={orden.reparaciones_detail.length}
          detallesOrigen={orden.detalles_origen}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.agregarDetalleDesdeRevision}
        />
      );

    case "FINALIZAR_SIN_REPARACION":
      return (
        <FormularioSinReparacion
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.finalizarSinReparacion}
        />
      );

    case "ENCOLAR":
      return (
        <FormularioPrioridad
          prioridades={prioridades}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.encolar}
        />
      );

    case "TOMAR":
      return (
        <SelectorSimple
          etiqueta="Estación de trabajo"
          opciones={estaciones.map((estacion) => ({
            valor: estacion.id,
            texto: estacion.nombre,
          }))}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.tomar}
        />
      );

    case "INICIAR_DETALLE":
      return (
        <div>
          {accion.bloqueo && (
            <p
              role="status"
              style={{
                margin: "0 0 0.5rem",
                padding: "0.5rem 0.7rem",
                borderRadius: 6,
                border: `1px solid ${colores.alerta}`,
                background: "#fff8e6",
                fontSize: "0.85rem",
              }}
            >
              <strong>{accion.bloqueo}.</strong>
              {accion.bloqueo.startsWith("Debe confirmarse") && (
                <> La confirma Recepción, desde «Cliente y equipo».</>
              )}
            </p>
          )}
          <PiezasPendientes orden={orden} detalleId={accion.detalle_id} />
          <Boton
            disabled={
              deshabilitado || !accion.detalle_id || accion.bloqueo !== null
            }
            onClick={() =>
              accion.detalle_id && ejecutar.iniciarDetalle(accion.detalle_id)
            }
          >
            Iniciar y reservar insumos
          </Boton>
        </div>
      );

    case "COMPLETAR_EJECUCION":
      return (
        <FormularioEjecucion
          modo="completar"
          previstos={insumosPrevistosDe(orden, accion.ejecucion_id)}
          deshabilitado={deshabilitado || !accion.ejecucion_id}
          onConfirmar={(insumosUtilizados, observaciones) =>
            accion.ejecucion_id &&
            ejecutar.completarEjecucion(
              accion.ejecucion_id,
              insumosUtilizados,
              observaciones,
            )
          }
        />
      );

    case "INTERRUMPIR_EJECUCION":
      return (
        <FormularioEjecucion
          modo="interrumpir"
          previstos={insumosPrevistosDe(orden, accion.ejecucion_id)}
          desistimiento={solicitudDesistimientoDe(orden, accion.ejecucion_id)}
          deshabilitado={deshabilitado || !accion.ejecucion_id}
          onConfirmar={(
            insumosUtilizados,
            observaciones,
            motivo,
            resultado,
            motivoCodigo,
          ) =>
            accion.ejecucion_id &&
            ejecutar.interrumpirEjecucion(
              accion.ejecucion_id,
              insumosUtilizados,
              motivo,
              observaciones,
              resultado,
              motivoCodigo,
            )
          }
        />
      );

    case "REQUIERE_REDEFINICION":
      return (
        <FormularioEjecucion
          modo="redefinir"
          previstos={insumosPrevistosDe(orden, accion.ejecucion_id)}
          deshabilitado={deshabilitado || !accion.ejecucion_id}
          onConfirmar={(insumosUtilizados, observaciones, motivo) =>
            accion.ejecucion_id &&
            ejecutar.requerirRedefinicion(
              accion.ejecucion_id,
              insumosUtilizados,
              motivo,
              observaciones,
            )
          }
        />
      );

    case "REVISAR_DETALLE":
      return (
        <FormularioResultadoRevision
          deshabilitado={deshabilitado || !accion.detalle_id}
          textoBoton={`Registrar la revisión de ${nombreTrabajo(
            orden,
            accion.detalle_id,
          )}`}
          onConfirmar={(resultado) =>
            accion.detalle_id &&
            ejecutar.revisarDetalle(accion.detalle_id, resultado)
          }
        />
      );

    case "EVALUAR_DETALLE":
      return (
        <FormularioEvaluacionTecnica
          tipos={ofrecidos}
          modeloId={modeloId}
          actor={actor}
          detalle={orden.reparaciones_detail.find(
            (candidato) => candidato.id === accion.detalle_id,
          )}
          deshabilitado={deshabilitado || !accion.detalle_id}
          onConfirmar={(resultado, observaciones, tipoId, adicionales, manual) =>
            accion.detalle_id &&
            ejecutar.evaluarDetalle(
              accion.detalle_id,
              resultado,
              observaciones,
              tipoId,
              adicionales,
              manual,
            )
          }
        />
      );

    case "AGREGAR_TRABAJO_ADICIONAL":
      return (
        <FormularioTrabajoAdicional
          tipos={ofrecidos}
          modeloId={modeloId}
          modeloNombre={modeloNombre}
          actor={actor}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.agregarTrabajoAdicional}
        />
      );

    case "REDEFINIR_DETALLE":
      return (
        <FormularioRedefinirDetalle
          orden={orden}
          tipos={ofrecidos}
          actor={actor}
          detalle={orden.reparaciones_detail.find(
            (candidato) => candidato.id === accion.detalle_id,
          )}
          deshabilitado={deshabilitado || !accion.detalle_id}
          onConfirmar={(tipoId, manual) =>
            accion.detalle_id &&
            ejecutar.redefinirDetalle(accion.detalle_id, tipoId, manual)
          }
        />
      );

    case "APROBAR_CONTROL":
      return (
        <FormularioObservaciones
          deshabilitado={deshabilitado}
          textoBoton={
            accion.detalle_id
              ? `Aprobar ${nombreTrabajo(orden, accion.detalle_id)}`
              : "Aprobar el control"
          }
          onConfirmar={(observaciones) =>
            ejecutar.aprobarControl(accion.detalle_id, observaciones)
          }
        />
      );

    case "LIBERAR_ORDEN":
      return (
        <Boton disabled={deshabilitado} onClick={ejecutar.liberarOrden}>
          Liberar la Orden
        </Boton>
      );

    case "NOTIFICAR":
      // DEC-AJ-03: el aviso es opcional; la entrega no lo exige. Un
      // WhatsApp de «equipo listo para retirar» confirmado también cuenta.
      return (
        <div>
          <Boton disabled={deshabilitado} onClick={ejecutar.notificar}>
            Registrar que se avisó al cliente
          </Boton>
          <p style={{ margin: "0.4rem 0 0", fontSize: "0.75rem", color: colores.suave }}>
            Opcional: no hace falta para entregar el equipo.
          </p>
        </div>
      );

    case "ENTREGAR":
      return (
        <FormularioEntrega
          orden={orden}
          bloqueo={accion.bloqueo}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.entregar}
        />
      );

    case "REGISTRAR_CHECKIN":
      return (
        <FormularioCheckin
          orden={orden}
          usuarios={usuarios}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.registrarCheckin}
        />
      );

    case "INFORMAR_RT":
      return (
        <Boton disabled={deshabilitado} onClick={ejecutar.informarRt}>
          Informar resultado a Gestión RT
        </Boton>
      );

    case "INICIAR_GARANTIA_RMA":
      return (
        <FormularioGarantiaRma
          orden={orden}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.iniciarGarantiaRma}
        />
      );

    case "DEVOLVER_RT":
      return (
        <Boton disabled={deshabilitado} onClick={ejecutar.devolverRt}>
          Devolver equipo a Gestión RT
        </Boton>
      );

    case "RECHAZAR_CONTROL":
      return (
        <FormularioMotivo
          deshabilitado={deshabilitado || accion.detalle_id === null}
          etiqueta="Motivo del rechazo (obligatorio)"
          textoBoton={`Rechazar ${nombreTrabajo(orden, accion.detalle_id)}`}
          onConfirmar={(motivo) =>
            accion.detalle_id &&
            ejecutar.rechazarControl(accion.detalle_id, motivo)
          }
        />
      );

    case "REGISTRAR_DEVOLUCION":
      return (
        <FormularioDevolucion
          orden={orden}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.registrarDevolucion}
        />
      );

    case "CANCELAR_DETALLE":
      return (
        <>
          {/* DEC-AJ-10 (D-10.4): el ajuste del trabajo deja de contar y el
              de la Orden se recalcula; queda registrado. */}
          {accion.detalle_id &&
            avisoRecalculo(orden, accion.detalle_id, 0) && (
              <AvisoRecalculo
                texto={avisoRecalculo(orden, accion.detalle_id, 0) ?? ""}
              />
            )}
        <FormularioMotivo
          deshabilitado={deshabilitado || accion.detalle_id === null}
          etiqueta="Motivo de la cancelación (obligatorio)"
          catalogo="CANCELACION"
          textoBoton={`Cancelar ${nombreTrabajo(orden, accion.detalle_id)}`}
          onConfirmar={(motivo, motivoCodigo) =>
            accion.detalle_id &&
            ejecutar.cancelarDetalle(accion.detalle_id, motivo, motivoCodigo)
          }
        />
        </>
      );

    case "CANCELAR_ORDEN":
      return (
        <FormularioCancelarOrden
          orden={orden}
          bloqueo={accion.bloqueo}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.cancelarOrden}
        />
      );

    case "CAMBIAR_PRIORIDAD":
      return (
        <FormularioCambioPrioridad
          actual={orden.prioridad}
          prioridades={prioridades}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.cambiarPrioridad}
        />
      );

    case "LIBERAR_ORDEN_AJENA":
      return (
        <FormularioLiberacionAjena
          orden={orden}
          usuarios={usuarios}
          estaciones={estaciones}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.liberarOrdenAjena}
        />
      );

    case "AJUSTAR_GARANTIA_ORDEN":
      return (
        <FormularioGarantiaOrden
          orden={orden}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.ajustarGarantiaOrden}
        />
      );

    case "AJUSTAR_GARANTIA":
      // VAL-13: una sola acción en el menú; el formulario elige el trabajo.
      return (
        <FormularioGarantia
          orden={orden}
          detalleId={accion.detalle_id}
          opciones={trabajosDeLaAccion(orden, "AJUSTAR_GARANTIA")}
          deshabilitado={deshabilitado}
          onConfirmar={ejecutar.ajustarGarantia}
        />
      );

    default:
      return (
        <p style={{ margin: 0, fontSize: "0.85rem", color: colores.suave }}>
          Acción «{accion.codigo}» sin formulario en esta versión.
        </p>
      );
  }
}

// --- Formularios --------------------------------------------------------

/**
 * Un motivo obligatorio y un botón. `confirmar` (opcional) se consulta
 * antes de enviar: si devuelve `false`, no se hace nada.
 */
function FormularioMotivo({
  deshabilitado,
  etiqueta,
  textoBoton,
  catalogo = null,
  confirmar,
  onConfirmar,
}: {
  deshabilitado: boolean;
  etiqueta: string;
  textoBoton: string;
  /** DEC-MI-15: ofrece los motivos de ese catálogo (o el texto libre). */
  catalogo?: TipoMotivo | null;
  confirmar?: () => boolean;
  onConfirmar: (motivo: string, motivoCodigo: string | null) => void;
}) {
  const [elegido, setElegido] = useState<MotivoElegido>(SIN_MOTIVO);
  const motivos = useMotivos(catalogo ?? "CANCELACION");
  const disponibles = catalogo ? motivos : [];

  return (
    <div>
      <CampoMotivo
        motivos={disponibles}
        valor={elegido}
        onCambio={setElegido}
        etiqueta={etiqueta}
        deshabilitado={deshabilitado}
      />
      <Boton
        disabled={deshabilitado || !motivoCompleto(disponibles, elegido)}
        onClick={() => {
          if (confirmar && !confirmar()) return;
          onConfirmar(elegido.texto.trim(), elegido.codigo);
        }}
      >
        {textoBoton}
      </Boton>
    </div>
  );
}

/**
 * Anular la Orden (DC31, REQ001): definitiva. Muestra qué impide anularla
 * todavía (y no deja confirmar), los trabajos que se cancelan y pide el
 * motivo. P-41 (REQ001.1): propone «El cliente» y el motivo «Cliente
 * confirma y luego cancela», con observaciones opcionales y sin casilla de
 * confirmación: abrir la ventana y apretar «Anular la Orden» alcanza.
 */
function FormularioCancelarOrden({
  orden,
  bloqueo,
  deshabilitado,
  onConfirmar,
}: {
  orden: Orden;
  bloqueo: string | null;
  deshabilitado: boolean;
  onConfirmar: (
    motivo: string,
    motivoCodigo: string | null,
    solicitadaPor: SolicitanteAnulacion,
  ) => void;
}) {
  const catalogo = useMotivos("CANCELACION");
  // Mientras no se toque, el motivo propuesto (cuando el catálogo cargue).
  const [elegidoAMano, setElegido] = useState<MotivoElegido | null>(null);
  const elegido =
    elegidoAMano ?? motivoPredeterminado(catalogo, MOTIVO_ANULACION_PREDETERMINADO);
  const motivos = motivosDeBloqueo(bloqueo);
  const trabajos = trabajosACancelar(orden);
  const bloqueada = motivos.length > 0;
  // Un Equipo RT no tiene cliente: siempre es una decisión interna.
  const [solicitante, setSolicitante] = useState<SolicitanteAnulacion>(
    orden.cliente ? "CLIENTE" : "INTERNA",
  );

  return (
    <div>
      {bloqueada && (
        <div
          role="status"
          style={{
            margin: "0 0 0.6rem",
            padding: "0.5rem 0.7rem",
            borderRadius: 6,
            border: `1px solid ${colores.alerta}`,
            background: "#fff8e6",
            fontSize: "0.85rem",
          }}
        >
          <strong>Todavía no se puede anular la Orden:</strong>
          <ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem" }}>
            {motivos.map((texto) => (
              <li key={texto}>{texto}.</li>
            ))}
          </ul>
        </div>
      )}
      {trabajos.length > 0 && (
        <div style={{ margin: "0 0 0.5rem", fontSize: "0.85rem" }}>
          Trabajos que se cancelan:
          <ul style={{ margin: "0.2rem 0 0", paddingLeft: "1.1rem" }}>
            {trabajos.map((nombre, indice) => (
              <li key={`${nombre}-${indice}`}>{nombre}</li>
            ))}
          </ul>
        </div>
      )}
      <p style={{ margin: "0 0 0.6rem", fontSize: "0.85rem" }}>
        {avisoCancelacionOrden(orden)}
      </p>
      {orden.cliente && (
        <Campo etiqueta="¿Quién pidió la anulación?">
          <select
            value={solicitante}
            onChange={(evento) =>
              setSolicitante(evento.target.value as SolicitanteAnulacion)
            }
            disabled={deshabilitado || bloqueada}
            style={estiloInput}
          >
            <option value="CLIENTE">{SOLICITANTE.CLIENTE}</option>
            <option value="INTERNA">{SOLICITANTE.INTERNA}</option>
          </select>
        </Campo>
      )}
      <CampoMotivo
        motivos={catalogo}
        valor={elegido}
        onCambio={setElegido}
        etiqueta="Motivo de la anulación (obligatorio)"
        etiquetaOpcional="Observaciones (opcional)"
        deshabilitado={deshabilitado || bloqueada}
      />
      <Boton
        disabled={
          deshabilitado || bloqueada || !motivoCompleto(catalogo, elegido)
        }
        onClick={() =>
          onConfirmar(elegido.texto.trim(), elegido.codigo, solicitante)
        }
      >
        Anular la Orden
      </Boton>
    </div>
  );
}

/**
 * Devolución física del equipo sin reparar: quién lo recibe. Se registra
 * antes de cancelar la Orden (sin trabajos pendientes) o, en una Orden
 * cancelada antes de DC31, para cerrarla. No cobra ni da garantía.
 */
function FormularioDevolucion({
  orden,
  deshabilitado,
  onConfirmar,
}: {
  orden: Orden;
  deshabilitado: boolean;
  onConfirmar: (retiro: DatosRetiro) => void;
}) {
  const [recibidoPor, setRecibidoPor] = useState(
    orden.cliente?.nombre_apellido ?? "Gestión RT",
  );
  const [identificacion, setIdentificacion] = useState("");
  const [observaciones, setObservaciones] = useState("");

  return (
    <div>
      <Campo etiqueta="Recibe el equipo (obligatorio)">
        <input
          value={recibidoPor}
          onChange={(evento) => setRecibidoPor(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      <Campo etiqueta="DNI u otra identificación (si corresponde)">
        <input
          value={identificacion}
          onChange={(evento) => setIdentificacion(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      <Campo etiqueta="Observaciones">
        <input
          value={observaciones}
          onChange={(evento) => setObservaciones(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      <Boton
        disabled={deshabilitado || recibidoPor.trim() === ""}
        onClick={() =>
          onConfirmar({
            recibido_por: recibidoPor.trim(),
            identificacion_receptor: identificacion.trim() || null,
            observaciones: observaciones.trim() || null,
          })
        }
      >
        Registrar la devolución (sin cobro)
      </Boton>
      <p style={{ margin: "0.4rem 0 0", fontSize: "0.75rem", color: colores.suave }}>
        Se emite el comprobante de devolución sin reparación. Una Orden anulada
        se cierra sola si no queda dinero por devolver.
      </p>
    </div>
  );
}

/**
 * Entrega del equipo, en una sola confirmación (DEC-AJ-04): quién retira,
 * observaciones y, si todavía falta, el check-in (la misma pregunta que
 * «Registrar el check-in»). DEC-AJ-09 (P-05): «¿Retira otra persona?»; si
 * es así, nombre, apellido y teléfono obligatorios, sin vínculo, DNI ni
 * autorización, y la garantía no cambia. El backend controla la cuenta
 * saldada, la custodia y el check-in, y avisa en `bloqueo` lo que impide
 * entregar: acá no se deduce. Al confirmar se emite el Comprobante de
 * entrega y garantía.
 */
function FormularioEntrega({
  orden,
  bloqueo,
  deshabilitado,
  onConfirmar,
}: {
  orden: Orden;
  /** Lo que impide entregar, según el backend (por ejemplo, la custodia). */
  bloqueo: string | null;
  deshabilitado: boolean;
  onConfirmar: (retiro: DatosEntrega) => void;
}) {
  const [otraPersona, setOtraPersona] = useState(false);
  const [nombre, setNombre] = useState("");
  const [apellido, setApellido] = useState("");
  const [telefono, setTelefono] = useState("");
  const [observaciones, setObservaciones] = useState("");
  const [eleccion, setEleccion] = useState<EleccionCheckin>("");
  const [causa, setCausa] = useState<CausaNoOk>("");
  const checkin = resultadoDeEleccion(eleccion, causa);
  const [confirmando, setConfirmando] = useState(false);
  const grupo = useId();
  const bloqueado = deshabilitado || bloqueo !== null;
  const titular = orden.cliente?.nombre_apellido ?? null;
  const devolucion = orden.finalizada_sin_reparacion;
  const pideCheckin = checkinPendiente(orden);
  const faltantes = faltantesDelRetiro({ otraPersona, nombre, apellido, telefono });

  useEffect(
    () => setConfirmando(false),
    [otraPersona, nombre, apellido, telefono, observaciones, checkin],
  );

  const retira = otraPersona
    ? `${nombre.trim()} ${apellido.trim()} (otra persona)`
    : `el titular${titular ? ` (${titular})` : ""}`;

  return (
    <div>
      {bloqueo && (
        <p
          role="status"
          style={{
            margin: "0 0 0.6rem",
            padding: "0.5rem 0.7rem",
            borderRadius: 6,
            border: `1px solid ${colores.alerta}`,
            background: "#fff8e6",
            fontSize: "0.85rem",
          }}
        >
          <strong>{bloqueo}.</strong>{" "}
          {bloqueo.includes("recepción") &&
            "Resolvelo en «Recepción y custodia» antes de entregar."}
        </p>
      )}
      <fieldset
        style={{
          border: `1px solid ${colores.borde}`,
          borderRadius: 6,
          margin: "0 0 0.6rem",
          padding: "0.4rem 0.7rem 0.5rem",
        }}
      >
        <legend style={{ fontSize: "0.85rem", padding: "0 0.3rem" }}>
          ¿Retira otra persona?
        </legend>
        <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
          {(
            [
              [false, `No, retira el titular${titular ? ` (${titular})` : ""}`],
              [true, "Sí"],
            ] as const
          ).map(([opcion, texto]) => (
            <label
              key={String(opcion)}
              style={{ display: "flex", gap: "0.35rem", alignItems: "center" }}
            >
              <input
                type="radio"
                name={`retira-${grupo}`}
                checked={otraPersona === opcion}
                disabled={bloqueado}
                onChange={() => setOtraPersona(opcion)}
              />
              {texto}
            </label>
          ))}
        </div>
      </fieldset>
      {otraPersona && (
        <>
          <Campo etiqueta="Nombre (obligatorio)">
            <input
              value={nombre}
              onChange={(evento) => setNombre(evento.target.value)}
              disabled={bloqueado}
              style={estiloInput}
            />
          </Campo>
          <Campo etiqueta="Apellido (obligatorio)">
            <input
              value={apellido}
              onChange={(evento) => setApellido(evento.target.value)}
              disabled={bloqueado}
              style={estiloInput}
            />
          </Campo>
          <Campo etiqueta="Teléfono (obligatorio)">
            <input
              type="tel"
              value={telefono}
              onChange={(evento) => setTelefono(evento.target.value)}
              disabled={bloqueado}
              style={estiloInput}
            />
          </Campo>
          <p style={{ margin: "-0.2rem 0 0.6rem", fontSize: "0.75rem", color: colores.suave }}>
            No se pide DNI ni autorización. Que retire otra persona no cambia la
            garantía.
          </p>
        </>
      )}
      {pideCheckin && (
        <CampoCheckin
          eleccion={eleccion}
          causa={causa}
          deshabilitado={bloqueado}
          onEleccion={setEleccion}
          onCausa={setCausa}
          referencia={referenciaParaCheckin(orden.recepcion?.datos)}
        />
      )}
      <Campo etiqueta="Observaciones de la entrega">
        <input
          value={observaciones}
          onChange={(evento) => setObservaciones(evento.target.value)}
          disabled={bloqueado}
          style={estiloInput}
        />
      </Campo>
      {!confirmando ? (
        <Boton
          disabled={
            bloqueado || faltantes.length > 0 || (pideCheckin && checkin === null)
          }
          onClick={() => setConfirmando(true)}
        >
          {devolucion ? "Devolver el equipo (sin reparación)" : "Entregar equipo"}
        </Boton>
      ) : (
        <Confirmacion
          texto={`¿Confirmás la ${
            devolucion ? "devolución" : "entrega"
          } del equipo a ${retira}?${
            pideCheckin ? " Se registra también el check-in." : ""
          } Se emite el comprobante de ${
            devolucion ? "devolución" : "entrega y garantía"
          }, y la Orden queda cerrada.`}
          ocupado={deshabilitado}
          onVolver={() => setConfirmando(false)}
          onConfirmar={() =>
            onConfirmar({
              retira_otra_persona: otraPersona,
              retira_nombre: otraPersona ? nombre.trim() : null,
              retira_apellido: otraPersona ? apellido.trim() : null,
              retira_telefono: otraPersona ? telefono.trim() : null,
              observaciones: observaciones.trim() || null,
              checkin_resultado: pideCheckin ? checkin : null,
            })
          }
        />
      )}
    </div>
  );
}

/**
 * REQ007.3 (DEC-AJ-94): «Check-in OK» o «Check-in NO OK»; con NO OK, la
 * causa es obligatoria (presenta fallas o no se pudo comprobar). Las dos
 * causas comparten la garantía de NO OK.
 */
function CampoCheckin({
  eleccion,
  causa,
  deshabilitado = false,
  onEleccion,
  onCausa,
  referencia = null,
}: {
  eleccion: EleccionCheckin;
  causa: CausaNoOk;
  deshabilitado?: boolean;
  onEleccion: (valor: EleccionCheckin) => void;
  onCausa: (valor: CausaNoOk) => void;
  /**
   * DEC-AJ-07: la respuesta del ingreso sobre las funcionalidades, como
   * referencia. Es informativa: no reemplaza ni cambia este check-in.
   */
  referencia?: string | null;
}) {
  // Un grupo de radios por formulario: puede haber dos en la misma pantalla.
  const grupo = useId();
  const estiloOpcion = (activa: boolean) => ({
    padding: "0.45rem 0.9rem",
    borderRadius: 6,
    border: `1px solid ${activa ? colores.acento : colores.borde}`,
    background: activa ? colores.acento : "#fff",
    color: activa ? "#fff" : colores.texto,
    fontWeight: 600,
    cursor: deshabilitado ? "default" : "pointer",
  });
  return (
    <fieldset
      style={{
        border: `1px solid ${colores.borde}`,
        borderRadius: 6,
        margin: "0 0 0.6rem",
        padding: "0.4rem 0.7rem 0.5rem",
      }}
    >
      <legend style={{ fontSize: "0.85rem", padding: "0 0.3rem" }}>Check-in</legend>
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        {(
          [
            ["OK", "Check-in OK"],
            ["NO_OK", "Check-in NO OK"],
          ] as const
        ).map(([opcion, texto]) => (
          <button
            key={opcion}
            type="button"
            aria-pressed={eleccion === opcion}
            disabled={deshabilitado}
            onClick={() => {
              onEleccion(opcion);
              if (opcion === "OK") onCausa("");
            }}
            style={estiloOpcion(eleccion === opcion)}
          >
            {texto}
          </button>
        ))}
      </div>
      {eleccion === "NO_OK" && (
        <div role="radiogroup" aria-label="Causa del NO OK" style={{ marginTop: "0.5rem" }}>
          <div style={{ fontSize: "0.8rem", marginBottom: "0.2rem" }}>Causa (obligatoria):</div>
          <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
            {CAUSAS_NO_OK.map((opcion) => (
              <label
                key={opcion.valor}
                style={{ display: "flex", gap: "0.35rem", alignItems: "center" }}
              >
                <input
                  type="radio"
                  name={`causa-${grupo}`}
                  checked={causa === opcion.valor}
                  disabled={deshabilitado}
                  onChange={() => onCausa(opcion.valor)}
                />
                {opcion.texto}
              </label>
            ))}
          </div>
        </div>
      )}
      <p style={{ margin: "0.4rem 0 0", fontSize: "0.8rem", color: colores.suave }}>
        Define la garantía: la de check-in OK o la de NO OK (las dos causas comparten
        el plazo).
      </p>
      {referencia && (
        <p style={{ margin: "0.4rem 0 0", fontSize: "0.8rem", color: colores.suave }}>
          {referencia}
        </p>
      )}
    </fieldset>
  );
}

/**
 * VAL-30 (DEC-AJ-39): «Registrar Check-in» desde la Orden, después del alta
 * y antes de la entrega, con observación opcional. DEC-AJ-94: OK / NO OK con
 * su causa. Define la garantía (de la Orden o, en una Orden anterior, de
 * cada trabajo) sin pisar los ajustes manuales. Corregirlo (también cambiar
 * la causa) exige motivo y conserva el registro anterior; en Cliente Externo
 * la entrega lo exige (D-G5, D-G6).
 */
function FormularioCheckin({
  orden,
  usuarios,
  deshabilitado,
  onConfirmar,
}: {
  orden: Orden;
  usuarios: Usuario[];
  deshabilitado: boolean;
  onConfirmar: (
    resultado: ResultadoCheckin,
    motivo?: string | null,
    observaciones?: string | null,
  ) => void;
}) {
  const actual = orden.recepcion?.datos.checkin ?? null;
  const registros = orden.recepcion?.registros_checkin ?? [];
  const ultimo = registros.length ? registros[registros.length - 1] : null;
  const vigente = ultimo?.resultado ?? null;
  const [motivo, setMotivo] = useState("");
  const [observaciones, setObservaciones] = useState("");
  const [eleccion, setEleccion] = useState<EleccionCheckin>(
    eleccionDeResultado(vigente).eleccion,
  );
  const [causa, setCausa] = useState<CausaNoOk>(eleccionDeResultado(vigente).causa);
  // VAL-36: el formulario queda montado entre aperturas; con un registro
  // nuevo (guardado) se limpian la observación y el motivo, para que la
  // próxima corrección no repita los del anterior. Si el envío falla, lo
  // escrito se conserva.
  useEffect(() => {
    setObservaciones("");
    setMotivo("");
    setEleccion(eleccionDeResultado(vigente).eleccion);
    setCausa(eleccionDeResultado(vigente).causa);
  }, [registros.length]);
  const resultado = resultadoDeEleccion(eleccion, causa);
  const porOrden = esPorOrden(orden);
  const ajustados = porOrden
    ? []
    : orden.reparaciones_detail.filter(
        (detalle) =>
          detalle.estado !== "CANCELADO" && (detalle.ajustes_garantia ?? []).length > 0,
      );
  const ajusteOrden = porOrden && (orden.garantia?.ajustes ?? []).length > 0;
  // Repetir el mismo resultado sin observación nueva no registra nada.
  const sinCambios =
    resultado === null || (resultado === vigente && observaciones.trim() === "");
  const corrige =
    actual !== null &&
    resultado !== null &&
    ((resultado === "OK") !== actual || (vigente !== null && resultado !== vigente));
  return (
    <div>
      {actual !== null && (
        <p style={{ margin: "0 0 0.4rem", fontSize: "0.8rem", color: colores.suave }}>
          Registrado:{" "}
          {ultimo ? textoRegistroCheckin(ultimo) : descripcionCheckin(actual)}
          {ultimo
            ? ` · ${nombreDeUsuario(usuarios, ultimo.usuario_id)}`
            : " · en el ingreso"}
          {ultimo?.observaciones ? ` · «${ultimo.observaciones}»` : ""}. Se puede corregir
          hasta entregar, con motivo.
        </p>
      )}
      <CampoCheckin
        eleccion={eleccion}
        causa={causa}
        deshabilitado={deshabilitado}
        onEleccion={setEleccion}
        onCausa={setCausa}
        referencia={referenciaParaCheckin(orden.recepcion?.datos)}
      />
      {ajustados.length > 0 && (
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
          Conservan su plazo ajustado a mano:{" "}
          {ajustados
            .map((detalle) => `${detalle.tipo_reparacion_nombre} (${detalle.garantia_dias} días)`)
            .join(", ")}
          .
        </p>
      )}
      {ajusteOrden && (
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
          La garantía de la Orden se ajustó a mano ({orden.garantia?.dias} días): el
          check-in no la cambia.
        </p>
      )}
      <Campo etiqueta="Observación (opcional)">
        <input
          value={observaciones}
          onChange={(e) => setObservaciones(e.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      {corrige && (
        <Campo etiqueta="Motivo de la corrección">
          <input
            value={motivo}
            onChange={(e) => setMotivo(e.target.value)}
            style={estiloInput}
          />
        </Campo>
      )}
      <Boton
        disabled={deshabilitado || sinCambios || (corrige && motivo.trim() === "")}
        onClick={() =>
          resultado !== null &&
          onConfirmar(
            resultado,
            corrige ? motivo.trim() : null,
            observaciones.trim() || null,
          )
        }
      >
        Registrar Check-in
      </Boton>
    </div>
  );
}

/**
 * D-G7 (DEC-AJ-93): ajustar la garantía de la Orden, con motivo. Se copia a
 * todos sus trabajos; el check-in posterior no la pisa. De 0 a 730 días.
 */
function FormularioGarantiaOrden({
  orden,
  deshabilitado,
  onConfirmar,
}: {
  orden: Orden;
  deshabilitado: boolean;
  onConfirmar: (dias: number, motivo: string) => void;
}) {
  const garantia = orden.garantia;
  const [dias, setDias] = useState(
    garantia?.dias === null || garantia?.dias === undefined ? "" : String(garantia.dias),
  );
  const [motivo, setMotivo] = useState("");
  if (!garantia) return null;
  const valor = Number(dias);
  const valido = /^\d+$/.test(dias.trim()) && valor <= 730 && valor !== garantia.dias;
  return (
    <div>
      <p style={{ margin: "0 0 0.4rem", fontSize: "0.8rem", color: colores.suave }}>
        Hoy: {textoGarantia(garantia)}
        {garantia.dias_sugeridos !== null && garantia.dias_sugeridos !== garantia.dias
          ? ` (sugerida por el check-in: ${garantia.dias_sugeridos} días)`
          : ""}
        . Vale para todos los trabajos de la Orden y corre desde la entrega.
      </p>
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        <div style={{ width: 140 }}>
          <Campo etiqueta="Días de garantía">
            <input
              value={dias}
              onChange={(evento) => setDias(evento.target.value)}
              disabled={deshabilitado}
              inputMode="numeric"
              style={estiloInput}
            />
          </Campo>
        </div>
        <div style={{ flex: "1 1 12rem" }}>
          <Campo etiqueta="Motivo (obligatorio)">
            <input
              value={motivo}
              onChange={(evento) => setMotivo(evento.target.value)}
              disabled={deshabilitado}
              style={estiloInput}
            />
          </Campo>
        </div>
      </div>
      <Boton
        disabled={deshabilitado || !valido || motivo.trim() === ""}
        onClick={() => onConfirmar(valor, motivo.trim())}
      >
        Ajustar la garantía de la Orden
      </Boton>
    </div>
  );
}

/**
 * Agregar UN Detalle de la reparación (Multi-Detalle).
 *
 * Solo agrega: finalizar la definición es otra acción (otro botón), que
 * el backend publica recién cuando hay al menos un Detalle. En una
 * garantía RMA, luego de la revisión, se elige a cuál de los Detalles
 * origen corresponde el nuevo (sin relación 1:1).
 */
function FormularioAgregarDetalle({
  tipos,
  aviso = null,
  modeloId,
  modeloNombre = null,
  actor,
  cantidadDetallesActual,
  detallesOrigen,
  deshabilitado,
  onConfirmar,
}: {
  tipos: TipoReparacion[];
  /** DEC-AJ-34: modelo sin identificar o sin trabajos compatibles. */
  aviso?: string | null;
  modeloId: string | null;
  /** VAL-32: el nombre del modelo técnico del equipo. */
  modeloNombre?: string | null;
  actor: Usuario | null;
  cantidadDetallesActual: number;
  detallesOrigen: DetalleOrigen[];
  deshabilitado: boolean;
  onConfirmar: (
    tipoReparacionId: string,
    detalleOrigenId: string | null,
    otros: TrabajoOtros | null,
    manual: PedidoPrecioManual | null,
  ) => void;
}) {
  const [tipoId, setTipoId] = useState(tipos[0]?.id ?? "");
  const manual = usePrecioManual(
    tipos.find((tipo) => tipo.id === tipoId),
    modeloId,
    actor,
  );
  const [origenId, setOrigenId] = useState(detallesOrigen[0]?.id ?? "");
  const [descripcion, setDescripcion] = useState("");
  const [precio, setPrecio] = useState("");
  const pideOrigen = detallesOrigen.length > 0;
  // «Otros»: una reparación no tipificada, con descripción y su precio.
  // P-50 (DEC-AJ-96): el precio puede quedar pendiente de definición.
  const esOtros = tipoId === TIPO_REPARACION_OTROS;
  const sinPrecioOtros = precio.trim() === "";
  const precioValido = sinPrecioOtros || /^\d+(?:[.,]\d{1,2})?$/.test(precio.trim());
  const otrosCompleto = !esOtros || (descripcion.trim() !== "" && precioValido);

  return (
    <div>
      {aviso && (
        <p role="note" style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
          {aviso}
        </p>
      )}
      {pideOrigen && (
        <Campo etiqueta="Trabajo original de la garantía">
          <select
            value={origenId}
            onChange={(evento) => setOrigenId(evento.target.value)}
            disabled={deshabilitado}
            style={estiloInput}
          >
            {detallesOrigen.map((origen) => (
              <option key={origen.id} value={origen.id}>
                {origen.id} · {origen.tipo_reparacion_nombre}
              </option>
            ))}
          </select>
        </Campo>
      )}
      <div style={{ display: "flex", gap: "0.5rem", alignItems: "flex-end" }}>
        <div style={{ flex: 1 }}>
          <Campo
            etiqueta={
              cantidadDetallesActual > 0
                ? `Tipo de reparación (trabajo ${cantidadDetallesActual + 1})`
                : "Tipo de reparación"
            }
          >
            <select
              value={tipoId}
              onChange={(evento) => setTipoId(evento.target.value)}
              disabled={deshabilitado}
              style={estiloInput}
            >
              <OpcionesTipos tipos={tipos} modeloId={modeloId} />
              <option value={TIPO_REPARACION_OTROS}>
                Otros — Reparación no tipificada (precio propio, opcional)
              </option>
            </select>
          </Campo>
        </div>
        {!esOtros && (
          <div style={{ marginBottom: "0.6rem" }}>
            <Boton
              disabled={
                deshabilitado || !tipoId || (pideOrigen && !origenId) || manual.error !== null
              }
              onClick={() => {
                onConfirmar(tipoId, pideOrigen ? origenId : null, null, manual.pedido);
                manual.reiniciar();
              }}
            >
              Agregar trabajo
            </Boton>
          </div>
        )}
      </div>
      {!esOtros && (
        <ResumenCombinacion
          tipo={tipos.find((tipo) => tipo.id === tipoId)}
          modeloId={modeloId}
          modeloNombre={modeloNombre}
        />
      )}
      {!esOtros && (
        <CamposPrecioManual
          tipo={tipos.find((tipo) => tipo.id === tipoId)}
          modeloId={modeloId}
          actor={actor}
          estado={manual.estado}
          onCambio={manual.setEstado}
          error={manual.error}
          deshabilitado={deshabilitado}
        />
      )}
      {esOtros && (
        <>
          <Campo etiqueta="Descripción del trabajo (obligatoria)">
            <input
              value={descripcion}
              onChange={(evento) => setDescripcion(evento.target.value)}
              disabled={deshabilitado}
              style={estiloInput}
            />
          </Campo>
          <Campo etiqueta="Precio (opcional)">
            <input
              value={precio}
              onChange={(evento) => setPrecio(evento.target.value)}
              disabled={deshabilitado}
              inputMode="decimal"
              placeholder={PRECIO_PENDIENTE}
              style={estiloInput}
            />
          </Campo>
          {sinPrecioOtros && (
            <p style={{ margin: "0 0 0.4rem", fontSize: "0.85rem", color: colores.alerta }}>
              {PRECIO_PENDIENTE}: el trabajo se agrega igual y el precio se carga después con
              «Definir el precio del trabajo».
            </p>
          )}
          <Boton
            disabled={deshabilitado || !otrosCompleto || (pideOrigen && !origenId)}
            onClick={() => {
              onConfirmar(
                tipoId,
                pideOrigen ? origenId : null,
                {
                  descripcion: descripcion.trim(),
                  ...(sinPrecioOtros ? {} : { precio: precio.trim().replace(",", ".") }),
                },
                null,
              );
              setDescripcion("");
              setPrecio("");
              setTipoId(tipos[0]?.id ?? "");
            }}
          >
            Agregar trabajo «Otros»
          </Boton>
        </>
      )}
    </div>
  );
}

/**
 * Cierra la carga de Detalles. Muestra lo ya cargado para que Recepción
 * confirme; comprobante, factibilidad y habilitación los resuelve el
 * backend al finalizar.
 */
function FormularioFinalizarDefinicion({
  orden,
  deshabilitado,
  onConfirmar,
}: {
  orden: Orden;
  deshabilitado: boolean;
  onConfirmar: () => void;
}) {
  return (
    <div>
      <p style={{ margin: "0 0 0.3rem", fontSize: "0.85rem" }}>
        Detalles cargados ({orden.reparaciones_detail.length}):
      </p>
      <ul
        style={{
          margin: "0 0 0.6rem",
          paddingLeft: "1.1rem",
          fontSize: "0.85rem",
          color: colores.suave,
        }}
      >
        {orden.reparaciones_detail.map((detalle) => (
          <li key={detalle.id}>
            {detalle.id} · {detalle.tipo_reparacion_nombre} ·{" "}
            {textoPrecioDelDetalle(detalle, importe)}
          </li>
        ))}
      </ul>
      {orden.origen === "CLIENTE_EXTERNO" && (
        <p style={{ margin: "0 0 0.6rem", fontSize: "0.85rem", color: colores.suave }}>
          {/* VAL-18 (DEC-AJ-27): una sola operación. */}
          Genera el comprobante de ingreso con estos trabajos y deja la Orden
          en la cola del taller. Los trabajos agregados por el taller siguen
          esperando la autorización de Recepción; el técnico evalúa los de
          Recepción antes de iniciarlos.
        </p>
      )}
      <Boton disabled={deshabilitado} onClick={onConfirmar}>
        Finalizar la definición
      </Boton>
    </div>
  );
}

/** VAL-20: motivo obligatorio; el taller revisa y define los trabajos. */
function FormularioSolicitarRevision({
  orden,
  bloqueo,
  deshabilitado,
  onConfirmar,
}: {
  orden: Orden;
  bloqueo: string | null;
  deshabilitado: boolean;
  onConfirmar: (motivo: string) => void;
}) {
  const [motivo, setMotivo] = useState("");
  return (
    <div>
      <p style={{ margin: "0 0 0.4rem", fontSize: "0.8rem", color: colores.suave }}>
        Solo si no se sabe qué trabajo corresponde: la Orden pasa al taller,
        que revisa el equipo y define los trabajos; Recepción los autoriza.
        {orden.origen === "CLIENTE_EXTERNO" &&
          !orden.recepcion?.confirmacion &&
          " Genera además el comprobante de recepción y confirma que el equipo quedó en el local."}
      </p>
      <Campo etiqueta="Motivo (obligatorio)">
        <textarea
          value={motivo}
          onChange={(evento) => setMotivo(evento.target.value)}
          rows={2}
          disabled={deshabilitado}
          style={{ ...estiloInput, resize: "vertical" }}
        />
      </Campo>
      {bloqueo && (
        <p role="alert" style={{ margin: "0 0 0.4rem", fontSize: "0.85rem", color: colores.alerta }}>
          {bloqueo}. Completalo en «Corregir los datos del ingreso».
        </p>
      )}
      <Boton
        disabled={deshabilitado || bloqueo !== null || motivo.trim() === ""}
        onClick={() => onConfirmar(motivo.trim())}
      >
        Solicitar revisión técnica
      </Boton>
    </div>
  );
}

/** PROC-REP-068 (No) -> 069: motivo obligatorio, observaciones opcionales. */
function FormularioSinReparacion({
  deshabilitado,
  onConfirmar,
}: {
  deshabilitado: boolean;
  onConfirmar: (motivo: string, observaciones: string) => void;
}) {
  const [motivo, setMotivo] = useState("");
  const [observaciones, setObservaciones] = useState("");

  return (
    <div>
      <Campo etiqueta="Motivo (obligatorio)">
        <input
          value={motivo}
          onChange={(evento) => setMotivo(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      <Campo etiqueta="Observaciones">
        <input
          value={observaciones}
          onChange={(evento) => setObservaciones(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      <Boton
        disabled={deshabilitado || motivo.trim() === ""}
        onClick={() => onConfirmar(motivo.trim(), observaciones.trim())}
      >
        Finalizar sin reparación
      </Boton>
    </div>
  );
}

/**
 * HP-REP-003: una única garantía RMA para 1..N Detalles de la Orden
 * entregada. La revisión técnica es obligatoria: la Orden nueva nace en
 * revisión y sus Detalles se definen después.
 */
/**
 * HP-REP-003 / DC15B: elegir los trabajos reclamados viendo si su garantía
 * sigue vigente. Cada trabajo vencido solo se admite con su propia
 * excepción y motivo (DEC-IT1-03); la autorizan Recepción, Coordinación
 * RMA o Administración (DEC-IT1-01). Si no se autoriza, se lo desmarca: los
 * vigentes siguen cubiertos. El backend valida el permiso y la vigencia.
 */
function FormularioGarantiaRma({
  orden,
  deshabilitado,
  onConfirmar,
}: {
  orden: Orden;
  deshabilitado: boolean;
  onConfirmar: (
    detalleOrigenIds: string[],
    excepciones: ExcepcionPedida[],
  ) => void;
}) {
  const [elegidos, setElegidos] = useState<string[]>([]);
  const [motivos, setMotivos] = useState<Record<string, string>>({});
  const vigencias = orden.garantia_por_detalle ?? [];
  const vigenciaDe = (detalleId: string) =>
    vigencias.find((vigencia) => vigencia.detalle_id === detalleId);
  const vencidos = elegidos.filter((id) => vigenciaDe(id)?.vigente === false);
  const conExcepcion = vencidos.length > 0;
  const faltaMotivo = vencidos.some((id) => !(motivos[id] ?? "").trim());
  const nombreDe = (detalleId: string) =>
    orden.reparaciones_detail.find((d) => d.id === detalleId)
      ?.tipo_reparacion_nombre ?? "";

  const alternar = (detalleId: string, marcado: boolean) =>
    setElegidos((actuales) =>
      marcado
        ? [...actuales, detalleId]
        : actuales.filter((id) => id !== detalleId),
    );

  return (
    <div>
      <p style={{ margin: "0 0 0.3rem", fontSize: "0.85rem" }}>
        Detalles cubiertos por la garantía (al menos uno):
      </p>
      {/* D-G13 (DEC-AJ-93): un trabajo cancelado o no realizado no tiene
          garantía; el backend solo publica la vigencia de los elegibles. */}
      {orden.reparaciones_detail
        .filter((detalle) => !orden.garantia_por_detalle || vigenciaDe(detalle.id))
        .map((detalle) => (
        <label
          key={detalle.id}
          style={{
            display: "flex",
            alignItems: "center",
            gap: "0.4rem",
            fontSize: "0.85rem",
            marginBottom: "0.3rem",
          }}
        >
          <input
            type="checkbox"
            checked={elegidos.includes(detalle.id)}
            onChange={(evento) => alternar(detalle.id, evento.target.checked)}
            disabled={deshabilitado}
          />
          {detalle.id} · {detalle.tipo_reparacion_nombre}
          <TextoVigencia vigencia={vigenciaDe(detalle.id)} />
        </label>
      ))}
      {conExcepcion && (
        <div
          role="status"
          style={{
            margin: "0.4rem 0",
            padding: "0.5rem 0.7rem",
            borderRadius: 6,
            border: `1px solid ${colores.alerta}`,
            fontSize: "0.85rem",
          }}
        >
          <p style={{ margin: "0 0 0.4rem" }}>
            Un trabajo con la garantía vencida solo se admite como excepción,
            con su motivo; queda registrado quién la autorizó y cuándo. Si no
            corresponde, desmarcalo: los trabajos vigentes siguen cubiertos.
          </p>
          {vencidos.map((detalleId) => (
            <Campo
              key={detalleId}
              etiqueta={`Motivo de la excepción para ${detalleId} · ${nombreDe(detalleId)} (obligatorio)`}
            >
              <input
                value={motivos[detalleId] ?? ""}
                onChange={(evento) =>
                  setMotivos((actuales) => ({
                    ...actuales,
                    [detalleId]: evento.target.value,
                  }))
                }
                disabled={deshabilitado}
                style={estiloInput}
              />
            </Campo>
          ))}
          <Boton
            variante="secundario"
            disabled={deshabilitado}
            onClick={() =>
              setElegidos((actuales) =>
                actuales.filter((id) => !vencidos.includes(id)),
              )
            }
          >
            Desmarcar los vencidos
          </Boton>
        </div>
      )}
      <div style={{ marginTop: "0.4rem" }}>
        <Boton
          disabled={deshabilitado || elegidos.length === 0 || faltaMotivo}
          onClick={() =>
            onConfirmar(
              orden.reparaciones_detail
                .map((detalle) => detalle.id)
                .filter((id) => elegidos.includes(id)),
              vencidos.map((detalleId) => ({
                detalle_id: detalleId,
                motivo: (motivos[detalleId] ?? "").trim(),
              })),
            )
          }
        >
          {conExcepcion
            ? vencidos.length === 1
              ? "Autorizar la excepción e iniciar la garantía"
              : `Autorizar ${vencidos.length} excepciones e iniciar la garantía`
            : "Iniciar garantía RMA"}
        </Boton>
      </div>
    </div>
  );
}

function SelectorSimple({
  etiqueta,
  opciones,
  deshabilitado,
  onConfirmar,
}: {
  etiqueta: string;
  opciones: { valor: string; texto: string }[];
  deshabilitado: boolean;
  onConfirmar: (valor: string) => void;
}) {
  const [valor, setValor] = useState(opciones[0]?.valor ?? "");

  return (
    <div style={{ display: "flex", gap: "0.5rem", alignItems: "flex-end" }}>
      <div style={{ flex: 1 }}>
        <Campo etiqueta={etiqueta}>
          <select
            value={valor}
            onChange={(evento) => setValor(evento.target.value)}
            disabled={deshabilitado}
            style={estiloInput}
          >
            {opciones.map((opcion) => (
              <option key={opcion.valor} value={opcion.valor}>
                {opcion.texto}
              </option>
            ))}
          </select>
        </Campo>
      </div>
      <div style={{ marginBottom: "0.6rem" }}>
        <Boton
          disabled={deshabilitado || !valor}
          onClick={() => onConfirmar(valor)}
        >
          Confirmar
        </Boton>
      </div>
    </div>
  );
}

/**
 * PROC-REP-150: propone la prioridad predeterminada del catálogo
 * (4 — Normal) y la registra recién al confirmar; se puede elegir 1, 2 o 3.
 */
function FormularioPrioridad({
  prioridades,
  deshabilitado,
  onConfirmar,
}: {
  prioridades: Prioridad[];
  deshabilitado: boolean;
  onConfirmar: (prioridad: number) => void;
}) {
  const [elegida, setElegida] = useState<number | null>(null);
  const prioridad = elegida ?? prioridadPropuesta(prioridades);

  return (
    <div
      style={{
        display: "flex",
        gap: "0.5rem",
        alignItems: "flex-end",
        flexWrap: "wrap",
      }}
    >
      <div style={{ width: 180, maxWidth: "100%" }}>
        <Campo etiqueta="Prioridad">
          <select
            value={prioridad ?? ""}
            onChange={(evento) => setElegida(Number(evento.target.value))}
            disabled={deshabilitado || prioridad === null}
            style={estiloInput}
          >
            {prioridades.map((opcion) => (
              <option key={opcion.valor} value={opcion.valor}>
                {opcionDePrioridad(opcion)}
              </option>
            ))}
          </select>
        </Campo>
      </div>
      <div style={{ marginBottom: "0.6rem" }}>
        <Boton
          disabled={deshabilitado || prioridad === null}
          onClick={() => prioridad !== null && onConfirmar(prioridad)}
        >
          Ingresar a la cola
        </Boton>
      </div>
    </div>
  );
}

/**
 * Cambiar la prioridad de una Orden que ya está en el taller. No es
 * ingresarla a la cola (eso ya pasó): la cola se reordena sola.
 */
function FormularioCambioPrioridad({
  actual,
  prioridades,
  deshabilitado,
  onConfirmar,
}: {
  actual: number;
  prioridades: Prioridad[];
  deshabilitado: boolean;
  onConfirmar: (prioridad: number, motivo: string | null) => void;
}) {
  const opciones = prioridades.filter((opcion) => opcion.valor !== actual);
  const [elegida, setElegida] = useState<number | null>(null);
  const [motivo, setMotivo] = useState("");
  const prioridad = elegida ?? opciones[0]?.valor ?? null;
  return (
    <div>
      <p style={{ margin: "0 0 0.4rem", fontSize: "0.8rem", color: colores.suave }}>
        Hoy: prioridad {actual}. Queda registrado quién la cambió y cuándo.
      </p>
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        <div style={{ width: 200, maxWidth: "100%" }}>
          <Campo etiqueta="Nueva prioridad">
            <select
              value={prioridad ?? ""}
              onChange={(evento) => setElegida(Number(evento.target.value))}
              disabled={deshabilitado || prioridad === null}
              style={estiloInput}
            >
              {opciones.map((opcion) => (
                <option key={opcion.valor} value={opcion.valor}>
                  {opcionDePrioridad(opcion)}
                </option>
              ))}
            </select>
          </Campo>
        </div>
        <div style={{ flex: "1 1 12rem" }}>
          <Campo etiqueta="Motivo (opcional)">
            <input
              value={motivo}
              onChange={(evento) => setMotivo(evento.target.value)}
              disabled={deshabilitado}
              style={estiloInput}
            />
          </Campo>
        </div>
      </div>
      <Boton
        disabled={deshabilitado || prioridad === null}
        onClick={() =>
          prioridad !== null && onConfirmar(prioridad, motivo.trim() || null)
        }
      >
        Cambiar la prioridad
      </Boton>
    </div>
  );
}

/**
 * Liberar la Orden que tiene OTRO técnico. Avisa quién la tiene, pide el
 * motivo y una confirmación explícita. Si hay una reparación en curso, se
 * interrumpe: se registra lo usado hasta ahí (se consume) y lo reservado
 * vuelve al stock. La Orden vuelve a la cola.
 */
function FormularioLiberacionAjena({
  orden,
  usuarios,
  estaciones,
  deshabilitado,
  onConfirmar,
}: {
  orden: Orden;
  usuarios: Usuario[];
  estaciones: Estacion[];
  deshabilitado: boolean;
  onConfirmar: (motivo: string, insumosUtilizados: InsumoUtilizado[]) => void;
}) {
  const toma = orden.toma_activa;
  const enCurso = orden.ejecuciones.find(
    (ejecucion) => ejecucion.estado === "EN_PROGRESO",
  );
  const previstos = insumosPrevistosDe(orden, enCurso?.id ?? null);
  const [motivo, setMotivo] = useState("");
  const [confirmado, setConfirmado] = useState(false);
  const [cantidades, setCantidades] = useState<Record<string, string>>({});
  if (!toma) return null;
  const titular = nombreDeUsuario(usuarios, toma.usuario_id);
  const estacion =
    estaciones.find((candidata) => candidata.id === toma.estacion_id)?.nombre ??
    toma.estacion_id;
  const utilizados = previstos
    .map((previsto) => ({
      insumo_id: previsto.insumo_id,
      cantidad: cantidades[previsto.insumo_id] ?? "0",
    }))
    .filter((insumo) => Number(insumo.cantidad) > 0);
  return (
    <div>
      <p
        role="alert"
        style={{
          margin: "0 0 0.6rem",
          padding: "0.5rem 0.7rem",
          borderRadius: 6,
          border: `1px solid ${colores.alerta}`,
          background: "#fffaf0",
          fontSize: "0.85rem",
        }}
      >
        La Orden la tiene <strong>{titular}</strong> ({estacion}).
        Liberarla la devuelve a la cola
        {enCurso ? " e interrumpe la reparación en curso" : ""}. Queda
        registrado quién la liberó y por qué.
        {enCurso && (
          <span style={{ display: "block", marginTop: "0.3rem" }}>
            Los insumos que indiques como ya usados se consumen; los
            reservados que no se usaron se liberan y vuelven al stock.
          </span>
        )}
      </p>
      {enCurso &&
        previstos.map((previsto) => (
          <Campo
            key={previsto.insumo_id}
            etiqueta={`${previsto.nombre} ya usado (previsto: ${previsto.cantidad_prevista})`}
          >
            <input
              value={cantidades[previsto.insumo_id] ?? "0"}
              onChange={(evento) =>
                setCantidades((actual) => ({
                  ...actual,
                  [previsto.insumo_id]: evento.target.value,
                }))
              }
              disabled={deshabilitado}
              inputMode="decimal"
              style={estiloInput}
            />
          </Campo>
        ))}
      <Campo etiqueta="Motivo (obligatorio)">
        <input
          value={motivo}
          onChange={(evento) => setMotivo(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      <label
        style={{
          display: "flex",
          gap: "0.4rem",
          alignItems: "flex-start",
          margin: "0 0 0.6rem",
          fontSize: "0.85rem",
        }}
      >
        <input
          type="checkbox"
          checked={confirmado}
          onChange={(evento) => setConfirmado(evento.target.checked)}
          disabled={deshabilitado}
        />
        Confirmo que libero la Orden que tiene {titular}.
      </label>
      <Boton
        disabled={deshabilitado || !confirmado || motivo.trim() === ""}
        onClick={() => onConfirmar(motivo.trim(), utilizados)}
      >
        Liberar la Orden de {titular}
      </Boton>
    </div>
  );
}

/**
 * Plazo definitivo de garantía de un trabajo (antes de la entrega). La
 * sugerida (90 días con check-in, 30 sin; el del catálogo hasta
 * registrarlo) se conserva y el check-in no pisa el ajuste; el plazo corre
 * desde la entrega.
 */
function FormularioGarantia({
  orden,
  detalleId,
  opciones,
  deshabilitado,
  onConfirmar,
}: {
  orden: Orden;
  detalleId: string | null;
  /** VAL-13: los trabajos cuyo plazo se puede ajustar. */
  opciones: string[];
  deshabilitado: boolean;
  onConfirmar: (detalleId: string, dias: number, motivo: string) => void;
}) {
  const [elegido, setElegido] = useState(detalleId ?? opciones[0] ?? null);
  const detalle = orden.reparaciones_detail.find((d) => d.id === elegido);
  const [dias, setDias] = useState(String(detalle?.garantia_dias ?? ""));
  const [motivo, setMotivo] = useState("");
  if (!detalle) return null;
  const valor = Number(dias);
  const valido =
    /^\d+$/.test(dias.trim()) && valor <= 730 && valor !== detalle.garantia_dias;
  return (
    <div>
      {opciones.length > 1 && (
        <Campo etiqueta="Trabajo">
          <select
            value={detalle.id}
            disabled={deshabilitado}
            onChange={(evento) => {
              const otro = orden.reparaciones_detail.find(
                (d) => d.id === evento.target.value,
              );
              setElegido(evento.target.value);
              setDias(String(otro?.garantia_dias ?? ""));
            }}
            style={estiloInput}
          >
            {opciones.map((id) => (
              <option key={id} value={id}>
                {nombreTrabajo(orden, id)}
              </option>
            ))}
          </select>
        </Campo>
      )}
      <p style={{ margin: "0 0 0.4rem", fontSize: "0.8rem", color: colores.suave }}>
        Hoy: {detalle.garantia_dias} días
        {detalle.garantia_dias_sugerida !== null &&
        detalle.garantia_dias_sugerida !== undefined &&
        detalle.garantia_dias_sugerida !== detalle.garantia_dias
          ? ` (sugerida: ${detalle.garantia_dias_sugerida})`
          : ""}
        . Corre desde la entrega del equipo.
      </p>
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        <div style={{ width: 140 }}>
          <Campo etiqueta="Días de garantía">
            <input
              value={dias}
              onChange={(evento) => setDias(evento.target.value)}
              disabled={deshabilitado}
              inputMode="numeric"
              style={estiloInput}
            />
          </Campo>
        </div>
        <div style={{ flex: "1 1 12rem" }}>
          <Campo etiqueta="Motivo (obligatorio)">
            <input
              value={motivo}
              onChange={(evento) => setMotivo(evento.target.value)}
              disabled={deshabilitado}
              style={estiloInput}
            />
          </Campo>
        </div>
      </div>
      <Boton
        disabled={deshabilitado || !valido || motivo.trim() === ""}
        onClick={() => onConfirmar(detalle.id, valor, motivo.trim())}
      >
        Ajustar la garantía
      </Boton>
    </div>
  );
}

/**
 * Salida de PROC-REP-200 que registra el formulario. Cada modo fija su
 * propuesta inicial de cantidades:
 *
 * - completar:   lo previsto (el caso habitual es usar todo);
 * - interrumpir: 0 (se registra solo lo realmente usado hasta ahora), y
 *                pide el motivo de la interrupción;
 * - redefinir:   lo previsto, y exige un motivo (EXC-REP-004).
 */
type ModoEjecucion = "completar" | "interrumpir" | "redefinir";

const MODOS_EJECUCION: Record<
  ModoEjecucion,
  {
    textoBoton: string;
    cantidadInicial: (previsto: InsumoPrevisto) => string;
    /** Etiqueta del motivo obligatorio, si el modo lo pide. */
    motivo: string | null;
  }
> = {
  completar: {
    textoBoton: "Registrar la reparación",
    cantidadInicial: (previsto) => previsto.cantidad_prevista,
    motivo: null,
  },
  interrumpir: {
    textoBoton: "Interrumpir la reparación",
    cantidadInicial: () => "0",
    motivo: "Motivo de la interrupción (obligatorio)",
  },
  redefinir: {
    textoBoton: "Pedir la redefinición del trabajo",
    cantidadInicial: (previsto) => previsto.cantidad_prevista,
    motivo: "Motivo de la redefinición (obligatorio)",
  },
};

/**
 * PROC-REP-200: el técnico confirma o modifica lo realmente utilizado.
 *
 * Los insumos vienen de la API (`insumos_previstos` del Detalle). La UI
 * propone una cantidad según el modo y deja corregirla; si el Detalle no
 * prevé ninguno, se envía una lista vacía. Nunca inventa un insumo ni
 * conoce ningún ID de catálogo.
 */
function FormularioEjecucion({
  modo,
  previstos,
  desistimiento = null,
  deshabilitado,
  onConfirmar,
}: {
  modo: ModoEjecucion;
  previstos: InsumoPrevisto[];
  /** DC07: el cliente pidió desistir de este trabajo (solo al interrumpir). */
  desistimiento?: SolicitudDesistimiento | null;
  deshabilitado: boolean;
  onConfirmar: (
    insumosUtilizados: InsumoUtilizado[],
    observaciones: string,
    motivo: string,
    resultado: ResultadoDesistimiento | null,
    motivoCodigo: string | null,
  ) => void;
}) {
  const [estadoTrabajo, setEstadoTrabajo] = useState("");
  const [reversible, setReversible] = useState<"" | "SI" | "NO">("");
  const faltaResultado =
    desistimiento !== null &&
    (estadoTrabajo.trim() === "" || reversible === "");
  const {
    textoBoton,
    cantidadInicial,
    motivo: etiquetaMotivo,
  } = MODOS_EJECUCION[modo];
  const pideMotivo = etiquetaMotivo !== null;
  const [elegido, setElegido] = useState<MotivoElegido>({
    codigo: null,
    texto: desistimiento
      ? `El cliente desistió: ${desistimiento.motivo}`
      : "",
  });
  // DEC-MI-15: solo la interrupción tiene catálogo de motivos.
  const motivosInterrupcion = useMotivos("INTERRUPCION");
  const catalogo = modo === "interrumpir" ? motivosInterrupcion : [];
  const motivo = elegido.texto;
  const [cantidades, setCantidades] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      previstos.map((previsto) => [
        previsto.insumo_id,
        cantidadInicial(previsto),
      ]),
    ),
  );
  const [observaciones, setObservaciones] = useState("");

  // DEC-MI-10: desperdicio y lote por insumo.
  const [desperdicios, setDesperdicios] = useState<Record<string, string>>({});
  const [lotes, setLotes] = useState<Record<string, string>>({});
  const utilizados = (): InsumoUtilizado[] =>
    previstos
      .map((previsto) => ({
        insumo_id: previsto.insumo_id,
        cantidad: cantidades[previsto.insumo_id] ?? "0",
        desperdicio: desperdicios[previsto.insumo_id] || "0",
        lote_id: lotes[previsto.insumo_id] || null,
      }))
      .filter(
        (insumo) => Number(insumo.cantidad) + Number(insumo.desperdicio) > 0,
      );

  return (
    <div>
      {previstos.length === 0 ? (
        <p
          style={{
            margin: "0 0 0.6rem",
            fontSize: "0.8rem",
            color: colores.suave,
          }}
        >
          Este Detalle no prevé insumos: se registrará sin consumo.
        </p>
      ) : (
        previstos.map((previsto) => (
          <FilaInsumoUtilizado
            key={previsto.insumo_id}
            previsto={previsto}
            cantidad={cantidades[previsto.insumo_id] ?? ""}
            desperdicio={desperdicios[previsto.insumo_id] ?? ""}
            lote={lotes[previsto.insumo_id] ?? ""}
            conDesperdicio
            deshabilitado={deshabilitado}
            onCantidad={(valor) =>
              setCantidades((actual) => ({
                ...actual,
                [previsto.insumo_id]: valor,
              }))
            }
            onDesperdicio={(valor) =>
              setDesperdicios((actual) => ({
                ...actual,
                [previsto.insumo_id]: valor,
              }))
            }
            onLote={(valor) =>
              setLotes((actual) => ({ ...actual, [previsto.insumo_id]: valor }))
            }
          />
        ))
      )}
      {etiquetaMotivo && (
        <CampoMotivo
          motivos={catalogo}
          valor={elegido}
          onCambio={setElegido}
          etiqueta={etiquetaMotivo}
          deshabilitado={deshabilitado}
        />
      )}
      {desistimiento && (
        <div
          role="status"
          style={{
            margin: "0 0 0.6rem",
            padding: "0.5rem 0.7rem",
            borderRadius: 6,
            border: `1px solid ${colores.alerta}`,
            fontSize: "0.85rem",
          }}
        >
          <p style={{ margin: "0 0 0.4rem" }}>
            El cliente pidió desistir de este trabajo ({desistimiento.motivo}).
            Al interrumpir, el trabajo se cancela y no se cobra.
          </p>
          <Campo etiqueta="Cómo queda el trabajo (obligatorio)">
            <input
              value={estadoTrabajo}
              onChange={(evento) => setEstadoTrabajo(evento.target.value)}
              disabled={deshabilitado}
              style={estiloInput}
            />
          </Campo>
          <Campo etiqueta="¿Lo hecho se puede revertir? (obligatorio)">
            <select
              value={reversible}
              onChange={(evento) =>
                setReversible(evento.target.value as "" | "SI" | "NO")
              }
              disabled={deshabilitado}
              style={estiloInput}
            >
              <option value="">Elegir…</option>
              <option value="SI">Sí, se puede revertir</option>
              <option value="NO">No se puede revertir</option>
            </select>
          </Campo>
        </div>
      )}
      <Campo etiqueta="Observaciones">
        <input
          value={observaciones}
          onChange={(evento) => setObservaciones(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      <Boton
        disabled={
          deshabilitado ||
          (pideMotivo && !motivoCompleto(catalogo, elegido)) ||
          faltaResultado
        }
        onClick={() =>
          onConfirmar(
            utilizados(),
            observaciones,
            motivo.trim(),
            desistimiento
              ? {
                  estadoTrabajo: estadoTrabajo.trim(),
                  reversible: reversible === "SI",
                }
              : null,
            elegido.codigo,
          )
        }
      >
        {textoBoton}
      </Boton>
    </div>
  );
}

/**
 * Un insumo previsto al cerrar la Ejecución: lo utilizado, lo desperdiciado
 * (material inutilizado, DEC-MI-10) y, si el insumo se controla por lote o
 * serie, de dónde sale.
 */
function FilaInsumoUtilizado({
  previsto,
  cantidad,
  desperdicio,
  lote,
  conDesperdicio,
  deshabilitado,
  onCantidad,
  onDesperdicio,
  onLote,
}: {
  previsto: InsumoPrevisto;
  cantidad: string;
  desperdicio: string;
  lote: string;
  conDesperdicio: boolean;
  deshabilitado: boolean;
  onCantidad: (valor: string) => void;
  onDesperdicio: (valor: string) => void;
  onLote: (valor: string) => void;
}) {
  const saldos = useSaldosLotes(previsto.insumo_id);
  return (
    <div style={{ margin: "0 0 0.4rem" }}>
      <Campo
        etiqueta={
          previsto.nombre +
          " (" +
          previsto.codigo +
          ") — previsto: " +
          previsto.cantidad_prevista +
          // DEC-AJ-14: la pieza elegida para un requisito del Tipo.
          (previsto.pieza ? " · pieza elegida" : "")
        }
      >
        <input
          value={cantidad}
          onChange={(evento) => onCantidad(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      {conDesperdicio && (
        <Campo etiqueta={`Desperdicio de ${previsto.codigo} (material inutilizado)`}>
          <input
            value={desperdicio}
            onChange={(evento) => onDesperdicio(evento.target.value)}
            disabled={deshabilitado}
            style={estiloInput}
            placeholder="0"
          />
        </Campo>
      )}
      {saldos && saldos.control !== "SIN_LOTE" && (
        <SelectorLote
          saldos={saldos}
          valor={lote}
          onCambio={onLote}
          etiqueta={`Lote o serie de ${previsto.codigo}`}
          deshabilitado={deshabilitado}
        />
      )}
    </div>
  );
}

/**
 * DEC-AJ-14: el trabajo no se inicia con un requisito sin pieza elegida
 * (la API lo rechaza con PIEZA_SIN_ELEGIR): se avisa antes y se dice dónde
 * se elige.
 */
function PiezasPendientes({
  orden,
  detalleId,
}: {
  orden: Orden;
  detalleId: string | null;
}) {
  const detalle = orden.reparaciones_detail.find(
    (candidato) => candidato.id === detalleId,
  );
  const pendientes = detalle ? requisitosPendientes(detalle) : [];
  if (pendientes.length === 0) return null;
  return (
    <p
      role="status"
      style={{
        margin: "0 0 0.5rem",
        padding: "0.5rem 0.7rem",
        borderRadius: 6,
        border: `1px solid ${colores.alerta}`,
        background: "#fff8e6",
        fontSize: "0.85rem",
      }}
    >
      <strong>
        Falta elegir la pieza de{" "}
        {pendientes
          .map(
            (requisito) =>
              `${requisito.categoria_nombre} × ${textoCantidad(requisito.cantidad)}`,
          )
          .join(", ")}
        .
      </strong>{" "}
      Se elige con «Elegir pieza» en el trabajo (sección «Trabajos») antes de
      iniciar: hasta entonces no se reserva nada.
    </p>
  );
}

/** DC07B: lo que el técnico informa al interrumpir por un desistimiento. */
export interface ResultadoDesistimiento {
  estadoTrabajo: string;
  reversible: boolean;
}

/** El pedido de desistimiento del Detalle de esa Ejecución, si lo hay. */
function solicitudDesistimientoDe(
  orden: Orden,
  ejecucionId: string | null,
): SolicitudDesistimiento | null {
  const ejecucion = orden.ejecuciones.find(
    (candidata) => candidata.id === ejecucionId,
  );
  const detalle = orden.reparaciones_detail.find(
    (candidato) => candidato.id === ejecucion?.reparacion_detail_id,
  );
  return detalle?.solicitud_desistimiento ?? null;
}

/** «vigente hasta el 26/11/2026» o «vencida el ...» (DC15B). */
function TextoVigencia({ vigencia }: { vigencia?: VigenciaGarantia }) {
  if (!vigencia) return null;
  const hasta = vigencia.vence
    ? vigencia.vence.split("-").reverse().join("/")
    : "sin fecha";
  return (
    <span
      style={{
        color: vigencia.vigente ? colores.ok : colores.error,
        fontSize: "0.8rem",
      }}
    >
      {vigencia.vigente
        ? `· garantía vigente hasta el ${hasta}`
        : `· garantía vencida (venció el ${hasta})`}
    </span>
  );
}

/** Insumos previstos del Detalle al que pertenece esa Ejecución. */
function insumosPrevistosDe(
  orden: Orden,
  ejecucionId: string | null,
): InsumoPrevisto[] {
  const ejecucion = orden.ejecuciones.find(
    (candidata) => candidata.id === ejecucionId,
  );
  if (!ejecucion) return [];

  const detalle = orden.reparaciones_detail.find(
    (candidato) => candidato.id === ejecucion.reparacion_detail_id,
  );
  return detalle?.insumos_previstos ?? [];
}

/**
 * E3: antes de forzar el Detalle se muestra el impacto en el stock -físico,
 * reservado, disponible, requerido, lo que se reserva y el faltante (P-06:
 * el faltante no se reserva ni se descuenta)- y se exige confirmarlo
 * explícitamente. El backend también exige la confirmación: esto no es la
 * única protección, y las reservas de otras Órdenes nunca se tocan.
 */
function FormularioMotivoOverride({
  deshabilitado,
  orden,
  detalleId,
  consultarImpacto,
  onConfirmar,
}: {
  deshabilitado: boolean;
  orden: Orden;
  detalleId: string | null;
  consultarImpacto: (detalleId: string) => Promise<ImpactoOverride>;
  onConfirmar: (detalleId: string, motivo: string) => void;
}) {
  const [motivo, setMotivo] = useState("");
  const [confirmado, setConfirmado] = useState(false);
  const [impacto, setImpacto] = useState<ImpactoOverride | null>(null);
  const [errorImpacto, setErrorImpacto] = useState<string | null>(null);

  // Se recalcula cada vez que la Orden cambia: el stock y las reservas
  // pudieron moverse, y una confirmación vieja ya no vale.
  useEffect(() => {
    if (detalleId === null) return;
    let vigente = true;
    setImpacto(null);
    setConfirmado(false);
    setErrorImpacto(null);
    consultarImpacto(detalleId)
      .then((resultado) => vigente && setImpacto(resultado))
      .catch(
        (fallo: unknown) =>
          vigente &&
          setErrorImpacto(
            fallo instanceof Error
              ? fallo.message
              : "No se pudo calcular el impacto en el stock.",
          ),
      );
    return () => {
      vigente = false;
    };
    // consultarImpacto se recrea en cada render del panel: lo que importa
    // es la Orden (id y version) y el Detalle.
  }, [orden.id, orden.updated_at, detalleId]);

  const listo =
    !deshabilitado &&
    detalleId !== null &&
    impacto !== null &&
    confirmado &&
    motivo.trim() !== "";

  return (
    <div>
      <ImpactoEnStock impacto={impacto} error={errorImpacto} />
      <Campo
        etiqueta="Motivo para forzar el trabajo sin stock (obligatorio)"
      >
        <input
          value={motivo}
          onChange={(evento) => setMotivo(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      <label
        style={{
          display: "flex",
          gap: "0.5rem",
          alignItems: "flex-start",
          margin: "0 0 0.6rem",
          fontSize: "0.85rem",
        }}
      >
        <input
          type="checkbox"
          checked={confirmado}
          onChange={(evento) => setConfirmado(evento.target.checked)}
          disabled={deshabilitado || impacto === null}
        />
        <span>
          Confirmo el override con este impacto en el stock
          {impacto?.hay_faltante
            ? ": el faltante no se reserva ni se descuenta."
            : "."}
        </span>
      </label>
      <Boton
        disabled={!listo}
        onClick={() =>
          detalleId !== null && listo && onConfirmar(detalleId, motivo.trim())
        }
      >
        Forzar el trabajo sin stock
      </Boton>
    </div>
  );
}

function ImpactoEnStock({
  impacto,
  error,
}: {
  impacto: ImpactoOverride | null;
  error: string | null;
}) {
  if (error) {
    return (
      <p style={{ margin: "0 0 0.6rem", color: colores.error }}>{error}</p>
    );
  }
  if (impacto === null) {
    return (
      <p style={{ margin: "0 0 0.6rem", color: colores.suave }}>
        Calculando el impacto en el stock…
      </p>
    );
  }

  const celda = { padding: "0.25rem 0.5rem", textAlign: "right" as const };
  return (
    <div style={{ margin: "0 0 0.75rem" }}>
      {impacto.insumos.length === 0 ? (
        <p style={{ margin: "0 0 0.4rem", color: colores.suave }}>
          El Detalle no prevé insumos.
        </p>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table
            style={{
              borderCollapse: "collapse",
              fontSize: "0.8rem",
              width: "100%",
            }}
          >
            <thead>
              <tr style={{ color: colores.suave }}>
                <th style={{ ...celda, textAlign: "left" }}>Repuesto</th>
                <th style={celda}>Físico</th>
                <th style={celda}>Reservado otras OR</th>
                <th style={celda}>Reservado esta OR</th>
                <th style={celda}>Disponible</th>
                <th style={celda}>Requerido</th>
                <th style={celda}>Se reserva</th>
                <th style={celda}>Faltante</th>
              </tr>
            </thead>
            <tbody>
              {impacto.insumos.map((insumo) => (
                <tr
                  key={insumo.insumo_id}
                  style={{ borderTop: `1px solid ${colores.borde}` }}
                >
                  <td style={{ ...celda, textAlign: "left" }}>
                    {insumo.nombre} ({insumo.codigo})
                  </td>
                  <td style={celda}>{insumo.stock_fisico}</td>
                  <td style={celda}>{insumo.reservado_otras_ordenes}</td>
                  <td style={celda}>{insumo.reservado_esta_orden}</td>
                  <td style={celda}>{insumo.disponible}</td>
                  <td style={celda}>{insumo.requerido}</td>
                  <td style={celda}>{insumo.a_reservar}</td>
                  <td
                    style={{
                      ...celda,
                      fontWeight: 600,
                      color:
                        Number(insumo.faltante) > 0
                          ? colores.error
                          : colores.ok,
                    }}
                  >
                    {insumo.faltante}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p
        style={{
          margin: "0.4rem 0 0",
          fontSize: "0.8rem",
          color: impacto.hay_faltante ? colores.error : colores.suave,
        }}
      >
        {impacto.advertencia}
      </p>
    </div>
  );
}

function FormularioResultadoRevision({
  deshabilitado,
  textoBoton = "Registrar la revisión",
  onConfirmar,
}: {
  deshabilitado: boolean;
  textoBoton?: string;
  onConfirmar: (resultado: string) => void;
}) {
  const [resultado, setResultado] = useState("");

  return (
    <div>
      <Campo etiqueta="Resultado de la revisión (obligatorio)">
        <input
          value={resultado}
          onChange={(evento) => setResultado(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      <Boton
        disabled={deshabilitado || resultado.trim() === ""}
        onClick={() => onConfirmar(resultado.trim())}
      >
        {textoBoton}
      </Boton>
    </div>
  );
}

/**
 * PROC-REP-127 (EXC-REP-004): Recepción elige la nueva definición del
 * MISMO Detalle. Muestra el Tipo vigente; confirmar el mismo Tipo también
 * es una redefinición (nuevo snapshot, override previo invalidado).
 */
/**
 * BR-REP-035/036 (PROC-REP-183): el técnico evalúa un trabajo que
 * diagnosticó Recepción antes de iniciarlo. CONFIRMADO lo deja listo;
 * DESCARTADO lo cancela (motivo obligatorio); REQUIERE_REDEFINICION
 * registra en el mismo acto la nueva definición (motivo obligatorio) y,
 * si el cliente autoriza, Recepción le consulta otra vez.
 */
function FormularioEvaluacionTecnica({
  tipos,
  modeloId,
  actor,
  detalle,
  deshabilitado,
  onConfirmar,
}: {
  tipos: TipoReparacion[];
  modeloId: string | null;
  actor: Usuario | null;
  detalle: Orden["reparaciones_detail"][number] | undefined;
  deshabilitado: boolean;
  onConfirmar: (
    resultado: ResultadoEvaluacionTecnica,
    observaciones: string | null,
    tipoReparacionId: string | null,
    adicionales: string[],
    manual: PedidoPrecioManual | null,
  ) => void;
}) {
  const [resultado, setResultado] =
    useState<ResultadoEvaluacionTecnica>("CONFIRMADO");
  const [adicionales, setAdicionales] = useState<string[]>([]);
  const [adicional, setAdicional] = useState(tipos[0]?.id ?? "");
  const nombreTipo = (id: string) => {
    const tipo = tipos.find((t) => t.id === id);
    return tipo ? nombreCompletoDeTipo(tipo) : id;
  };
  const [observaciones, setObservaciones] = useState("");
  const [tipoId, setTipoId] = useState(
    detalle?.tipo_reparacion_id ?? tipos[0]?.id ?? "",
  );
  const pideMotivo = resultado !== "CONFIRMADO";
  const redefine = resultado === "REQUIERE_REDEFINICION";
  const manual = usePrecioManual(
    redefine ? tipos.find((tipo) => tipo.id === tipoId) : undefined,
    modeloId,
    actor,
  );
  const listo =
    (!pideMotivo || observaciones.trim() !== "") &&
    (!redefine || !!tipoId) &&
    manual.error === null;

  return (
    <div>
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.85rem" }}>
        {detalle?.id ?? "—"} · <strong>{detalle?.tipo_reparacion_nombre ?? "—"}</strong>{" "}
        · lo diagnosticó Recepción: hay que evaluarlo antes de iniciarlo.
      </p>
      <Campo etiqueta="Resultado de la evaluación">
        <select
          value={resultado}
          onChange={(evento) =>
            setResultado(evento.target.value as ResultadoEvaluacionTecnica)
          }
          disabled={deshabilitado}
          style={estiloInput}
        >
          <option value="CONFIRMADO">Confirmado: el trabajo es el correcto</option>
          <option value="REQUIERE_REDEFINICION">
            Requiere otra definición
          </option>
          <option value="DESCARTADO">Descartado: no corresponde hacerlo</option>
        </select>
      </Campo>
      {redefine && (
        <Campo etiqueta="Nueva definición">
          <select
            value={tipoId}
            onChange={(evento) => setTipoId(evento.target.value)}
            disabled={deshabilitado}
            style={estiloInput}
          >
            <OpcionesTipos tipos={tipos} modeloId={modeloId} />
          </select>
        </Campo>
      )}
      {redefine && (
        <CamposPrecioManual
          tipo={tipos.find((tipo) => tipo.id === tipoId)}
          modeloId={modeloId}
          actor={actor}
          estado={manual.estado}
          onCambio={manual.setEstado}
          error={manual.error}
          deshabilitado={deshabilitado}
        />
      )}
      <Campo
        etiqueta={
          pideMotivo ? "Motivo (obligatorio)" : "Observaciones (opcional)"
        }
      >
        <input
          value={observaciones}
          onChange={(evento) => setObservaciones(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      {redefine && (
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
          La definición anterior queda en el historial y no se ejecuta. Si el
          cliente autoriza los trabajos, Recepción le consulta la nueva.
        </p>
      )}
      {resultado === "DESCARTADO" && (
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
          El trabajo se cancela (descarte técnico) y no se cobra.
        </p>
      )}
      <Campo etiqueta="Reparaciones adicionales detectadas (opcional)">
        <div style={{ display: "flex", gap: "0.4rem" }}>
          <select
            value={adicional}
            onChange={(evento) => setAdicional(evento.target.value)}
            disabled={deshabilitado}
            style={{ ...estiloInput, flex: 1, minWidth: 0 }}
          >
            <OpcionesTipos tipos={tipos} modeloId={modeloId} />
          </select>
          <Boton
            disabled={deshabilitado || !adicional}
            onClick={() => setAdicionales([...adicionales, adicional])}
          >
            Sumar
          </Boton>
        </div>
      </Campo>
      {adicionales.length > 0 && (
        <ul style={{ margin: "0 0 0.5rem", paddingLeft: "1.1rem", fontSize: "0.85rem" }}>
          {adicionales.map((id, indice) => (
            <li key={`${id}-${indice}`}>
              {nombreTipo(id)}{" "}
              <button
                type="button"
                disabled={deshabilitado}
                onClick={() =>
                  setAdicionales(adicionales.filter((_, i) => i !== indice))
                }
              >
                Quitar
              </button>
            </li>
          ))}
        </ul>
      )}
      {adicionales.length > 0 && (
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
          Cada una queda como un trabajo nuevo. Si el cliente autoriza los
          trabajos, Recepción le consulta; no hace falta esperar su respuesta.
          Las que no tienen precio para este modelo quedan con el precio
          pendiente de definir.
        </p>
      )}
      <Boton
        disabled={deshabilitado || !listo}
        onClick={() =>
          onConfirmar(
            resultado,
            observaciones.trim() || null,
            redefine ? tipoId : null,
            adicionales,
            redefine ? manual.pedido : null,
          )
        }
      >
        Registrar la evaluación
      </Boton>
    </div>
  );
}

function FormularioTrabajoAdicional({
  tipos,
  modeloId,
  modeloNombre = null,
  actor,
  deshabilitado,
  onConfirmar,
}: {
  tipos: TipoReparacion[];
  modeloId: string | null;
  modeloNombre?: string | null;
  actor: Usuario | null;
  deshabilitado: boolean;
  onConfirmar: (
    tipoReparacionId: string,
    observaciones: string | null,
    manual: PedidoPrecioManual | null,
  ) => void;
}) {
  const [tipoId, setTipoId] = useState(tipos[0]?.id ?? "");
  const [observaciones, setObservaciones] = useState("");
  const elegido = tipos.find((tipo) => tipo.id === tipoId);
  const manual = usePrecioManual(elegido, modeloId, actor);
  return (
    <div>
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.85rem" }}>
        Un trabajo nuevo que descubriste en el equipo. El que estás haciendo
        sigue igual; si el cliente autoriza los trabajos, Recepción le
        consulta el nuevo.
      </p>
      <Campo etiqueta="Tipo de reparación">
        <select
          value={tipoId}
          onChange={(evento) => setTipoId(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        >
          <OpcionesTipos tipos={tipos} modeloId={modeloId} />
        </select>
      </Campo>
      <ResumenCombinacion tipo={elegido} modeloId={modeloId} modeloNombre={modeloNombre} />
      <CamposPrecioManual
        tipo={elegido}
        modeloId={modeloId}
        actor={actor}
        estado={manual.estado}
        onCambio={manual.setEstado}
        error={manual.error}
        deshabilitado={deshabilitado}
      />
      <Campo etiqueta="Observaciones (opcional)">
        <input
          value={observaciones}
          onChange={(evento) => setObservaciones(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      <Boton
        disabled={deshabilitado || !tipoId || manual.error !== null}
        onClick={() => {
          onConfirmar(tipoId, observaciones.trim() || null, manual.pedido);
          manual.reiniciar();
        }}
      >
        Registrar la reparación adicional
      </Boton>
    </div>
  );
}

/** DEC-AJ-10 (D-10.4): aviso de que un ajuste vigente se va a recalcular. */
function AvisoRecalculo({ texto }: { texto: string }) {
  return (
    <p
      role="note"
      style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.alerta }}
    >
      {texto}
    </p>
  );
}

function FormularioRedefinirDetalle({
  orden,
  tipos,
  actor,
  detalle,
  deshabilitado,
  onConfirmar,
}: {
  orden: Orden;
  tipos: TipoReparacion[];
  actor: Usuario | null;
  detalle: Orden["reparaciones_detail"][number] | undefined;
  deshabilitado: boolean;
  onConfirmar: (tipoReparacionId: string, manual: PedidoPrecioManual | null) => void;
}) {
  const [tipoId, setTipoId] = useState(
    detalle?.tipo_reparacion_id ?? tipos[0]?.id ?? "",
  );
  const elegido = tipos.find((tipo) => tipo.id === tipoId);
  const modeloId = orden.equipo.modelo_tecnico_id ?? null;
  const manual = usePrecioManual(elegido, modeloId, actor);
  // DEC-AJ-12: el precio nuevo es el del modelo (o el manual, o pendiente).
  const precioNuevo = elegido ? precioDelTipo(elegido, modeloId).precio : null;

  return (
    <div>
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.85rem" }}>
        Detalle {detalle?.id ?? "—"} · Tipo actual:{" "}
        <strong>{detalle?.tipo_reparacion_nombre ?? "—"}</strong> (
        {detalle ? textoPrecioDelDetalle(detalle) : "—"})
      </p>
      <Campo etiqueta="Nuevo tipo de reparación">
        <select
          value={tipoId}
          onChange={(evento) => setTipoId(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        >
          <OpcionesTipos tipos={tipos} modeloId={modeloId} />
        </select>
      </Campo>
      {elegido && (
        <p
          style={{
            margin: "0 0 0.5rem",
            fontSize: "0.8rem",
            color: colores.suave,
          }}
        >
          Nueva definición: {opcionDeTipo(elegido, modeloId)}
        </p>
      )}
      <CamposPrecioManual
        tipo={elegido}
        modeloId={modeloId}
        actor={actor}
        estado={manual.estado}
        onCambio={manual.setEstado}
        error={manual.error}
        deshabilitado={deshabilitado}
      />
      {elegido && detalle && precioNuevo !== null &&
        avisoRecalculo(orden, detalle.id, Number(precioNuevo)) && (
        <AvisoRecalculo
          texto={avisoRecalculo(orden, detalle.id, Number(precioNuevo)) ?? ""}
        />
      )}
      <Boton
        disabled={deshabilitado || !tipoId || manual.error !== null}
        onClick={() => onConfirmar(tipoId, manual.pedido)}
      >
        Redefinir reparación
      </Boton>
    </div>
  );
}

function FormularioObservaciones({
  deshabilitado,
  textoBoton,
  onConfirmar,
}: {
  deshabilitado: boolean;
  textoBoton: string;
  onConfirmar: (observaciones: string) => void;
}) {
  const [observaciones, setObservaciones] = useState("");

  return (
    <div>
      <Campo etiqueta="Observaciones">
        <input
          value={observaciones}
          onChange={(evento) => setObservaciones(evento.target.value)}
          disabled={deshabilitado}
          style={estiloInput}
        />
      </Campo>
      <Boton
        disabled={deshabilitado}
        onClick={() => onConfirmar(observaciones)}
      >
        {textoBoton}
      </Boton>
    </div>
  );
}
