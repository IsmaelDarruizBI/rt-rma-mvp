/**
 * Recepción física y custodia del equipo.
 *
 * Separa dos hechos que no se infieren uno del otro: el comprobante de
 * recepción emitido (un documento) y el equipo físicamente en el local
 * (la custodia, que Recepción confirma). Muestra los datos del ingreso,
 * sus correcciones y las observaciones complementarias. Los formularios
 * aparecen solo si el backend los ofrece en `acciones_custodia`.
 */

import { useEffect, useState } from "react";

import type { DatosEquipo } from "../../api/ordenes";
import {
  Boton,
  Campo,
  Etiqueta,
  colores,
  estiloInput,
  fechaCorta,
} from "../../components/ui";
import type {
  Accion,
  DatosRecepcion,
  EstadoCustodia,
  Orden,
  Recepcion,
  Usuario,
} from "../../types/api";
import { nombreEquipo } from "./catalogoEquipos";
import {
  type ValoresIngreso,
  avisoOrdenRecepcionDesactualizada,
  correccionUnificada,
  cuerpoCorreccion,
  lineasDeCambios,
  valoresIniciales,
} from "./correccionIngreso";
import { textoModelo } from "./combinacionTrabajo";
import { nombreDeUsuario } from "./DetalleOrden";
import { EditarCliente } from "./EditarCliente";
import { PinDesbloqueo } from "./PinDesbloqueo";
import { descripcionQuienRetira } from "./entrega";
import { CUSTODIA, descripcionCheckin, etiqueta } from "./etiquetas";
import { Confirmacion, Seccion, habilitada } from "./PagosOrden";
import { BotonDeAccion, UbicacionAccion } from "./presentacion";
import { IndicadorGarantia } from "./IndicadorGarantia";
import { cambiaElModelo, datosDelEquipo, equipoElegidoDe } from "./modelosEquipo";
import { TEXTO_RESULTADO_CHECKIN } from "./garantiaOrden";
import { SelectorEquipo, useModelosEquipo } from "./SelectorEquipo";
import {
  estadoFisicoRegistrado,
  fallaObligatoriaAlCorregir,
  observacionesParaMostrar,
  puedeGuardarIngreso,
  usaTextoUnico,
} from "./recepcionUx";
import {
  PREGUNTA_VERIFICACION,
  type RespuestaVerificacion,
  identificacionDelEquipo,
  imeiRealCompleto,
  respuestaDe,
  textoVerificacion,
  verificacionDe,
} from "./ingresoAjustes";

interface Props {
  orden: Orden;
  actor: Usuario | null;
  usuarios: Usuario[];
  ocupado: boolean;
  /** REQ005: editar los datos del cliente. */
  ejecutarComando: (comando: () => Promise<Orden>) => Promise<boolean>;
  /** DEC-MI-07: `motivo` al corregir datos ya registrados. */
  onRegistrar: (
    datos: DatosRecepcion,
    equipo: DatosEquipo | null,
    motivo?: string | null,
  ) => void;
  onConfirmar: (observaciones: string | null) => void;
  onNoRecibido: (motivo: string) => void;
  /** `interna`: solo para el personal; nunca sale en un documento. */
  onObservar: (texto: string, interna: boolean) => void;
  /**
   * DEC-AJ-06: el IMEI real de un equipo que ingresó sin él. `confirmado`:
   * registrarlo aunque coincida con otro Equipo (no se vinculan).
   */
  onRegistrarImei: (imei: string, motivo: string, confirmado: boolean) => void;
  /** P-41 (REQ005.1): editar los datos del equipo hasta la entrega. */
  onEditarEquipo: (
    equipo: DatosEquipo,
    motivo: string,
    confirmado: boolean,
  ) => void;
  /** REQ017 (F1): falla, estado físico y observaciones, hasta la entrega. */
  onCorregirIngreso: (
    datos: { falla_reportada?: string; estado_fisico?: string; observaciones?: string },
    motivo: string,
  ) => void;
}

/**
 * El check-in vigente (se registra antes de la entrega) y quién lo
 * registró; en una Orden anterior puede venir del ingreso.
 */
function textoDelCheckin(recepcion: Recepcion, usuarios: Usuario[]): string {
  const { checkin } = recepcion.datos;
  const registros = recepcion.registros_checkin ?? [];
  const ultimo = registros[registros.length - 1];
  // DEC-AJ-94 (D-G16): el resultado nuevo con su texto; un registro anterior
  // conserva su significado («Verificado» / «No verificable»).
  const texto = ultimo?.resultado
    ? TEXTO_RESULTADO_CHECKIN[ultimo.resultado]
    : descripcionCheckin(checkin);
  if (ultimo) {
    const observacion = ultimo.observaciones ? ` · «${ultimo.observaciones}»` : "";
    return `${texto} · ${nombreDeUsuario(usuarios, ultimo.usuario_id)} · ${fechaCorta(ultimo.fecha)}${observacion}`;
  }
  if (checkin !== null && checkin !== undefined) {
    return `${texto} · registrado en el ingreso`;
  }
  return texto;
}

const COLOR_CUSTODIA: Record<EstadoCustodia, string> = {
  PENDIENTE_CONFIRMACION: colores.alerta,
  SIN_REGISTRO: colores.error,
  EN_CUSTODIA: colores.ok,
  ENTREGADO: colores.texto,
  DEVUELTO: colores.texto,
  NO_RECIBIDO: colores.suave,
};

/** Texto del estado de custodia, con quién y cuándo si corresponde. */
function descripcionCustodia(orden: Orden, usuarios: Usuario[]): string {
  const { custodia } = orden;
  const salida = custodia.salida;
  const retira = salida
    ? `${descripcionQuienRetira(salida)} el ${fechaCorta(salida.fecha)}, por ${nombreDeUsuario(usuarios, salida.entregado_por)}`
    : "";
  switch (custodia.estado) {
    case "PENDIENTE_CONFIRMACION":
      return "Recepción física pendiente de confirmar. El comprobante no la prueba: confirmala cuando el equipo esté en el local.";
    case "SIN_REGISTRO":
      return "Orden anterior al registro de recepción: no hay custodia confirmada. Regularizá los datos del ingreso y la confirmación antes de entregar o devolver el equipo.";
    case "EN_CUSTODIA":
      return custodia.confirmacion_requerida
        ? `Equipo en custodia: recepción confirmada por ${nombreDeUsuario(usuarios, custodia.confirmada_por)} el ${fechaCorta(custodia.confirmada_en ?? "")}`
        : "Equipo interno recibido por el circuito de Gestión RT (sin confirmación de recepción).";
    case "ENTREGADO":
      return salida
        ? `Entregado a ${retira}.`
        : "Entregado (Orden anterior al registro de quién retira).";
    case "DEVUELTO":
      return salida
        ? `Devuelto sin reparar a ${retira}.`
        : "Devuelto a Gestión RT.";
    case "NO_RECIBIDO": {
      const decision = orden.recepcion?.no_recibido;
      return decision
        ? `Equipo no recibido: lo registró ${nombreDeUsuario(usuarios, decision.usuario_id)} el ${fechaCorta(decision.fecha)} · Motivo: ${decision.motivo}`
        : "Equipo no recibido.";
    }
  }
}

function Fila({ etiqueta, valor }: { etiqueta: string; valor: string }) {
  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "minmax(6.5rem, min(32%, 11rem)) minmax(0, 1fr)",
        gap: "0.5rem",
        padding: "0.2rem 0",
        fontSize: "0.85rem",
      }}
    >
      <span style={{ color: colores.suave }}>{etiqueta}</span>
      <span style={{ overflowWrap: "anywhere" }}>{valor}</span>
    </div>
  );
}

export function CustodiaOrden(props: Props) {
  const { orden, usuarios } = props;
  const { custodia, recepcion, equipo } = orden;
  const acciones = orden.acciones_custodia;
  const buscar = (codigo: string) =>
    acciones.find((accion) => accion.codigo === codigo);
  const registrar = buscar("REGISTRAR_DATOS_RECEPCION");
  const confirmar = buscar("CONFIRMAR_RECEPCION");
  const noRecibido = buscar("REGISTRAR_EQUIPO_NO_RECIBIDO");
  const observar = buscar("AGREGAR_OBSERVACION_RECEPCION");
  const registrarImei = buscar("REGISTRAR_IMEI_REAL");
  const editarEquipo = buscar("EDITAR_DATOS_EQUIPO");
  const corregirIngreso = buscar("CORREGIR_DATOS_INGRESO");
  const marcarIndicador = buscar("MARCAR_INDICADOR_GARANTIA");
  const avisoDesactualizada = avisoOrdenRecepcionDesactualizada(orden);
  // VAL-30: «Registrar Check-in» vive junto al Equipo (la misma ventana que
  // la barra de acciones). Con la reparación lista el backend lo publica en
  // las acciones del proceso; antes, en las del equipo.
  const registrarCheckin =
    buscar("REGISTRAR_CHECKIN") ??
    orden.acciones_disponibles.find((accion) => accion.codigo === "REGISTRAR_CHECKIN");
  const registrosCheckin = recepcion?.registros_checkin ?? [];
  const identificacion = identificacionDelEquipo(
    equipo,
    recepcion?.datos.imei_no_disponible,
  );
  const verificacion = textoVerificacion(recepcion?.datos);
  // Ingreso inicial de Cliente Externo: la confirmación va dentro del
  // comprobante de ingreso y autorización o, sin trabajos, del de
  // recepción al enviar a revisión (DEC-AJ-05); no es un paso suelto.
  const confirmaConElIngreso =
    !confirmar &&
    custodia.estado === "PENDIENTE_CONFIRMACION" &&
    orden.estado_workflow === "REQUERIMIENTO";
  const conIngreso = orden.documentos_emitidos.some(
    (documento) => documento.tipo === "COMPROBANTE_INGRESO",
  );

  return (
    <div>
      {orden.cliente ? (
        <>
          <Fila etiqueta="Cliente" valor={orden.cliente.nombre_apellido} />
          {orden.cliente.dni && <Fila etiqueta="DNI" valor={orden.cliente.dni} />}
          <Fila etiqueta="Teléfono" valor={orden.cliente.telefono} />
          {orden.cliente.email && <Fila etiqueta="Email" valor={orden.cliente.email} />}
          <EditarCliente
            key={orden.id}
            orden={orden}
            actor={props.actor}
            ocupado={props.ocupado}
            ejecutarComando={props.ejecutarComando}
          />
        </>
      ) : (
        <>
          {/* VAL-09: el cliente de los equipos de Rosario Tecno. */}
          <Fila etiqueta="Cliente" valor="Equipos RT" />
          <Fila
            etiqueta={orden.producto_rt_id ? "Producto RT" : "Referencia RT"}
            valor={orden.producto_rt_id ?? orden.referencia_rt ?? "—"}
          />
        </>
      )}
      <p
        role="status"
        style={{
          margin: "0.75rem 0",
          padding: "0.6rem 0.8rem",
          borderRadius: 6,
          border: `1px solid ${COLOR_CUSTODIA[custodia.estado]}`,
          fontSize: "0.85rem",
        }}
      >
        <Etiqueta color={COLOR_CUSTODIA[custodia.estado]}>
          {etiqueta(CUSTODIA, custodia.estado)}
        </Etiqueta>{" "}
        {confirmaConElIngreso
          ? "Se confirma al generar la Orden de Recepción."
          : descripcionCustodia(orden, usuarios)}
      </p>
      <PendientesDeCierre orden={orden} />
      {/* REQ024 (DEC-AJ-100) y REQ025 (DEC-AJ-101). */}
      <IndicadorGarantia
        marcar={marcarIndicador}
        orden={orden}
        actor={props.actor}
        usuarios={usuarios}
        ocupado={props.ocupado}
        ejecutarComando={props.ejecutarComando}
      />
      {/* REQ017 (F5): la emitida no cambia; la versión nueva, a pedido. */}
      {avisoDesactualizada && (
        <p
          role="status"
          style={{
            margin: "0 0 0.75rem",
            padding: "0.6rem 0.8rem",
            borderRadius: 6,
            border: `1px solid ${colores.alerta}`,
            background: "#fff8e6",
            fontSize: "0.85rem",
          }}
        >
          {avisoDesactualizada}
        </p>
      )}
      <p style={{ margin: "0 0 0.75rem", fontSize: "0.8rem", color: colores.suave }}>
        {/* DEC-AJ-84: los dos comprobantes de ingreso son la Orden de Recepción. */}
        Orden de Recepción:{" "}
        <strong>
          {conIngreso || custodia.comprobante_recepcion_emitido
            ? "emitido"
            : "no emitido"}
        </strong>
        .
      </p>

      <Fila etiqueta="Equipo" valor={nombreEquipo(equipo)} />
      {/* VAL-32: el modelo técnico (en un Equipo RT, no el nombre comercial). */}
      <Fila
        etiqueta="Modelo técnico"
        valor={textoModelo(equipo.modelo_tecnico_id, equipo.modelo_tecnico_nombre)}
      />
      {equipo.capacidad && <Fila etiqueta="Capacidad" valor={equipo.capacidad} />}
      {equipo.color && <Fila etiqueta="Color" valor={equipo.color} />}
      {/* VAL-01 (DEC-AJ-15): el identificador principal es el IMEI real o,
          sin él, el provisional (que se aclara que no es un IMEI). El
          interno (EQP-…) no se muestra como identificador. */}
      <Fila etiqueta={identificacion.etiqueta} valor={identificacion.principal} />
      {!equipo.imei && <Fila etiqueta="IMEI" valor={identificacion.imei} />}
      {equipo.imei && equipo.identificador_provisional && (
        <Fila
          etiqueta="Identificador provisional anterior"
          valor={`${equipo.identificador_provisional} (reemplazado por el IMEI real)`}
        />
      )}
      {/* VAL-05: el IMEI real se registra (o corrige) desde Cliente y equipo. */}
      <BotonDeAccion
        accion={registrarImei}
        etiqueta={equipo.imei ? "Corregir el IMEI real" : "Registrar el IMEI real"}
      />
      <Fila etiqueta="N.º de serie" valor={equipo.numero_serie ?? "—"} />
      {/* P-41 (REQ005.1): marca, modelo, IMEI y serie, hasta la entrega. */}
      <BotonDeAccion accion={editarEquipo} etiqueta="Editar datos del equipo" />
      {/* REQ002 (DEC-AJ-85): el PIN, con su propia sub-sección (no se
          edita con los demás datos del equipo). */}
      <PinDesbloqueo orden={orden} actor={props.actor} usuarios={usuarios} />
      {/* DEC-UX-03: con el texto único se muestra una vez; en lo
          registrado antes, falla, estado físico y observaciones por separado. */}
      {observacionesParaMostrar(orden).map((dato) => (
        <Fila key={dato.etiqueta} etiqueta={dato.etiqueta} valor={dato.texto} />
      ))}
      {recepcion?.datos.trabajo_solicitado && (
        <Fila etiqueta="Trabajo solicitado" valor={recepcion.datos.trabajo_solicitado} />
      )}
      {/* VAL-30: ya no se pregunta al ingresar; lo respondido antes se
          conserva como dato del ingreso (no es el check-in). */}
      {recepcion && verificacion !== null && (
        <Fila
          etiqueta="Funcionalidades verificadas al ingresar"
          valor={`${verificacion} (dato anterior del ingreso: no es el check-in)`}
        />
      )}
      {recepcion ? (
        <>
          {!estadoFisicoRegistrado(recepcion.datos) && (
            <Fila etiqueta="Estado físico" valor="No registrado" />
          )}
          {/* Solo si se registraron: ya no se piden al ingresar. */}
          {recepcion.datos.accesorios.length > 0 && (
            <Fila
              etiqueta="Accesorios"
              valor={recepcion.datos.accesorios.join(", ")}
            />
          )}
          {recepcion.datos.notas_internas && (
            <Fila
              etiqueta="Notas internas"
              valor={`${recepcion.datos.notas_internas} (no salen en documentos)`}
            />
          )}
          {/* REQ017 (F1): con la recepción confirmada, hasta la entrega;
              el formulario se abre en la ventana de la acción (VAL-05). */}
          <BotonDeAccion
            accion={corregirIngreso}
            etiqueta="Corregir falla y observaciones del ingreso"
          />
          {orden.origen === "CLIENTE_EXTERNO" && (
            <>
              <Fila etiqueta="Check-in" valor={textoDelCheckin(recepcion, usuarios)} />
              <BotonDeAccion
                accion={registrarCheckin}
                etiqueta={
                  recepcion.datos.checkin === null || recepcion.datos.checkin === undefined
                    ? "Registrar Check-in"
                    : "Corregir Check-in"
                }
              />
              {registrosCheckin.length > 1 && (
                <details style={{ margin: "0.3rem 0", fontSize: "0.8rem" }}>
                  <summary style={{ cursor: "pointer", color: colores.suave }}>
                    Registros anteriores del check-in ({registrosCheckin.length - 1})
                  </summary>
                  <ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem" }}>
                    {registrosCheckin.slice(0, -1).map((registro) => (
                      <li key={registro.fecha}>
                        {registro.resultado
                          ? TEXTO_RESULTADO_CHECKIN[registro.resultado]
                          : descripcionCheckin(registro.realizado)}{" "}
                        ·{" "}
                        {nombreDeUsuario(usuarios, registro.usuario_id)} ·{" "}
                        {fechaCorta(registro.fecha)}
                        {registro.observaciones ? ` · «${registro.observaciones}»` : ""}
                        {registro.motivo ? ` · Motivo: ${registro.motivo}` : ""}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </>
          )}
          <Fila
            etiqueta={
              recepcion.registro === "REGULARIZACION"
                ? "Regularizado por"
                : "Registrado por"
            }
            valor={`${nombreDeUsuario(usuarios, recepcion.registrado_por)} · ${fechaCorta(recepcion.registrado_en)}`}
          />
          {recepcion.versiones_anteriores.length > 0 && (
            <details style={{ margin: "0.3rem 0", fontSize: "0.8rem" }}>
              <summary style={{ cursor: "pointer", color: colores.suave }}>
                Correcciones de los datos del ingreso (
                {recepcion.versiones_anteriores.length})
              </summary>
              <ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem" }}>
                {recepcion.versiones_anteriores.map((version) => (
                  <li key={version.reemplazado_en} style={{ marginBottom: "0.3rem" }}>
                    {nombreEquipo(version.equipo)}
                    {version.equipo.capacidad ? ` ${version.equipo.capacidad}` : ""}
                    {version.equipo.color ? ` ${version.equipo.color}` : ""}
                    {version.equipo.imei ? ` · IMEI ${version.equipo.imei}` : ""} ·{" "}
                    {version.datos.estado_fisico ?? "sin estado físico"} ·
                    accesorios:{" "}
                    {version.datos.accesorios.join(", ") || "ninguno"}
                    {version.motivo && (
                      <>
                        <br />
                        Motivo: {version.motivo}
                      </>
                    )}
                    {/* REQ017 (F9): cada dato con su valor anterior y el
                        nuevo, a la vista de Recepción (no ve el Historial). */}
                    {lineasDeCambios(version.cambios).map((linea) => (
                      <span key={linea} style={{ display: "block" }}>
                        {linea}
                      </span>
                    ))}
                    <br />
                    <span style={{ color: colores.suave }}>
                      Registrado por{" "}
                      {nombreDeUsuario(usuarios, version.registrado_por)} el{" "}
                      {fechaCorta(version.registrado_en)}; reemplazado por{" "}
                      {nombreDeUsuario(usuarios, version.reemplazado_por)} el{" "}
                      {fechaCorta(version.reemplazado_en)}
                    </span>
                  </li>
                ))}
              </ul>
            </details>
          )}
          {recepcion.notas.length > 0 && (
            <div style={{ marginTop: "0.4rem" }}>
              <p style={{ margin: "0 0 0.2rem", fontSize: "0.8rem", color: colores.suave }}>
                Observaciones complementarias
              </p>
              <ul style={{ margin: 0, paddingLeft: "1.1rem", fontSize: "0.85rem" }}>
                {recepcion.notas.map((nota) => (
                  <li key={nota.fecha + nota.texto}>
                    {nota.interna && (
                      <>
                        <Etiqueta color={colores.suave}>INTERNA</Etiqueta>{" "}
                      </>
                    )}
                    {nota.texto}{" "}
                    <span style={{ color: colores.suave }}>
                      ({nombreDeUsuario(usuarios, nota.usuario_id)},{" "}
                      {fechaCorta(nota.fecha)})
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      ) : (
        <p style={{ margin: "0.3rem 0 0", fontSize: "0.85rem", color: colores.suave }}>
          Sin datos de ingreso registrados (Orden anterior a este registro).
        </p>
      )}

      {confirmar && <FormularioConfirmacion {...props} accion={confirmar} />}
      {noRecibido && <FormularioNoRecibido {...props} accion={noRecibido} />}
      {registrar && <FormularioDatosIngreso {...props} accion={registrar} />}
      {registrarImei && (
        <FormularioImeiReal {...props} accion={registrarImei} />
      )}
      {corregirIngreso && (
        <FormularioCorregirIngreso
          key={`${orden.id}-${orden.historial.length}-ingreso`}
          {...props}
          accion={corregirIngreso}
        />
      )}
      {editarEquipo && (
        <FormularioEditarEquipo
          key={`${orden.id}-${orden.historial.length}`}
          {...props}
          accion={editarEquipo}
        />
      )}
      {observar && <FormularioNota {...props} accion={observar} />}
    </div>
  );
}

/**
 * Qué le falta a una Orden cancelada para cerrarse (lo calcula el backend):
 * definir la custodia, devolver el equipo, devolver el dinero.
 */
export function PendientesDeCierre({ orden }: { orden: Orden }) {
  if (orden.pendientes_de_cierre.length === 0) return null;
  return (
    <div
      role="status"
      style={{
        margin: "0 0 0.75rem",
        padding: "0.6rem 0.8rem",
        borderRadius: 6,
        border: `1px solid ${colores.alerta}`,
        background: "#fff8e6",
        fontSize: "0.85rem",
      }}
    >
      <strong>Orden cancelada abierta.</strong> Para cerrarla:
      <ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem" }}>
        {orden.pendientes_de_cierre.map((pendiente) => (
          <li key={pendiente}>{pendiente}</li>
        ))}
      </ul>
    </div>
  );
}

/**
 * «Equipo no recibido»: el equipo nunca ingresó. Motivo obligatorio y
 * confirmación; el backend la rechaza si algo prueba que el equipo estuvo
 * en el local.
 */
function FormularioNoRecibido({
  orden,
  actor,
  ocupado,
  onNoRecibido,
  accion,
}: Props & { accion: Accion }) {
  const [motivo, setMotivo] = useState("");
  const [confirmando, setConfirmando] = useState(false);
  const deshabilitado = !habilitada(accion, actor) || ocupado;

  useEffect(() => setConfirmando(false), [motivo]);

  return (
    <Seccion titulo="Confirmar equipo no recibido" accion={accion} actor={actor}>
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
        Solo si el equipo nunca ingresó físicamente al local. No se registra
        devolución física; la Orden cierra cuando la cuenta queda saldada.
      </p>
      <Campo etiqueta="Motivo (obligatorio)">
        <input
          value={motivo}
          disabled={deshabilitado}
          onChange={(evento) => setMotivo(evento.target.value)}
          style={estiloInput}
        />
      </Campo>
      {!confirmando ? (
        <Boton
          variante="secundario"
          disabled={deshabilitado || !motivo.trim()}
          onClick={() => setConfirmando(true)}
        >
          Confirmar equipo no recibido
        </Boton>
      ) : (
        <Confirmacion
          texto={`¿Confirmás que el equipo de ${orden.id} nunca ingresó al local? La decisión no se puede cambiar.`}
          ocupado={ocupado}
          onVolver={() => setConfirmando(false)}
          onConfirmar={() => onNoRecibido(motivo.trim())}
        />
      )}
    </Seccion>
  );
}

function FormularioConfirmacion({
  orden,
  actor,
  ocupado,
  onConfirmar,
  accion,
}: Props & { accion: Accion }) {
  const [observaciones, setObservaciones] = useState("");
  const [confirmando, setConfirmando] = useState(false);
  const regularizacion = orden.recepcion?.registro === "REGULARIZACION";
  const sinEstado = !estadoFisicoRegistrado(orden.recepcion?.datos);
  const deshabilitado = !habilitada(accion, actor) || ocupado || sinEstado;
  const faltaMotivo = regularizacion && !observaciones.trim();

  useEffect(() => setConfirmando(false), [observaciones]);

  return (
    <Seccion titulo="Confirmar la recepción física" accion={accion} actor={actor}>
      {sinEstado && (
        <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.alerta }}>
          Registrá primero el estado físico del equipo.
        </p>
      )}
      <Campo
        etiqueta={
          regularizacion
            ? "Motivo de la regularización (obligatorio)"
            : "Observaciones (opcional)"
        }
      >
        <input
          value={observaciones}
          disabled={deshabilitado}
          onChange={(evento) => setObservaciones(evento.target.value)}
          style={estiloInput}
        />
      </Campo>
      {!confirmando ? (
        <Boton
          disabled={deshabilitado || faltaMotivo}
          onClick={() => setConfirmando(true)}
        >
          Confirmar recepción física
        </Boton>
      ) : (
        <Confirmacion
          texto={`¿Confirmás que el equipo ${nombreEquipo(orden.equipo)} de ${orden.id} está físicamente en el local?`}
          ocupado={ocupado}
          onVolver={() => setConfirmando(false)}
          onConfirmar={() => onConfirmar(observaciones.trim() || null)}
        />
      )}
    </Seccion>
  );
}

function FormularioDatosIngreso({
  orden,
  actor,
  ocupado,
  onRegistrar,
  accion,
}: Props & { accion: Accion }) {
  const { equipo, recepcion } = orden;
  const [abierto, setAbierto] = useState(recepcion === null);
  // Otro modelo del catálogo, a mano, o el mismo que ya tenía.
  const catalogo = useModelosEquipo();
  const [elegido, setElegido] = useState(() => equipoElegidoDe(equipo));
  const [falla, setFalla] = useState(equipo.falla_reportada);
  const [imei, setImei] = useState(equipo.imei ?? "");
  const [serie, setSerie] = useState(equipo.numero_serie ?? "");
  const [estado, setEstado] = useState(recepcion?.datos.estado_fisico ?? "");
  const [observaciones, setObservaciones] = useState(
    recepcion?.datos.observaciones ?? "",
  );
  const [notasInternas, setNotasInternas] = useState(
    recepcion?.datos.notas_internas ?? "",
  );
  // DEC-AJ-05 y DEC-AJ-07.
  const [trabajoSolicitado, setTrabajoSolicitado] = useState(
    recepcion?.datos.trabajo_solicitado ?? "",
  );
  const [verificacion, setVerificacion] = useState<RespuestaVerificacion>(
    respuestaDe(recepcion?.datos.funcionalidades_verificadas),
  );
  const [observacionesVerificacion, setObservacionesVerificacion] = useState(
    recepcion?.datos.observaciones_verificacion ?? "",
  );
  // VAL-30: solo una Orden anterior que ya respondió la pregunta del ingreso.
  const tieneVerificacion =
    recepcion?.datos.funcionalidades_verificadas !== null &&
    recepcion?.datos.funcionalidades_verificadas !== undefined;
  const [motivo, setMotivo] = useState("");
  // DEC-UX-03: si el ingreso usa el texto único (o se regulariza uno sin
  // datos), se corrige en un solo campo; si no, cada dato por separado.
  const [unificado] = useState(
    () => recepcion === null || usaTextoUnico(recepcion.datos),
  );
  const deshabilitado = !habilitada(accion, actor) || ocupado;
  const datosEquipo = datosDelEquipo(catalogo.modelos.length > 0, elegido);
  // VAL-39 (P-29): en Equipo RT la observación es opcional también al corregir.
  const opcional = fallaObligatoriaAlCorregir(orden.origen) ? "" : " (opcional)";

  const titulo =
    recepcion === null
      ? "Regularizar: registrar los datos del ingreso"
      : "Corregir los datos del ingreso";

  if (!abierto) {
    return (
      <UbicacionAccion accion={accion}>
        <div style={{ marginTop: "0.8rem" }}>
          <Boton variante="secundario" onClick={() => setAbierto(true)}>
            {titulo}
          </Boton>
        </div>
      </UbicacionAccion>
    );
  }

  const campo = (
    etiqueta: string,
    valor: string,
    cambiar: (valor: string) => void,
  ) => (
    <Campo etiqueta={etiqueta}>
      <input
        value={valor}
        disabled={deshabilitado}
        onChange={(evento) => cambiar(evento.target.value)}
        style={estiloInput}
      />
    </Campo>
  );

  return (
    <Seccion titulo={titulo} accion={accion} actor={actor}>
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
        Solo antes de confirmar la recepción. La versión anterior queda
        registrada.
      </p>
      <SelectorEquipo
        modelos={catalogo.modelos}
        cargando={catalogo.cargando}
        error={catalogo.error}
        valor={elegido}
        onCambiar={setElegido}
        deshabilitado={deshabilitado}
      />
      <div
        style={{
          display: "grid",
          columnGap: "0.6rem",
          gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 180px), 1fr))",
        }}
      >
        {campo("IMEI (si tiene)", imei, setImei)}
        {campo("N.º de serie (si tiene)", serie, setSerie)}
      </div>
      {unificado ? (
        campo(
          `Observaciones del equipo${opcional} (salen en el comprobante)`,
          observaciones || falla,
          (valor) => {
            // Falla declarada y observación visible; sin estado aparte.
            setFalla(valor);
            setObservaciones(valor);
          },
        )
      ) : (
        <>
          {campo(`Falla declarada${opcional}`, falla, setFalla)}
          {campo("Estado físico", estado, setEstado)}
          {campo(
            "Observaciones del equipo (salen en el comprobante)",
            observaciones,
            setObservaciones,
          )}
        </>
      )}
      {campo(
        "Trabajo solicitado por el cliente (texto libre)",
        trabajoSolicitado,
        setTrabajoSolicitado,
      )}
      {/* VAL-30: ya no se pregunta al ingresar (es el check-in, desde la
          Orden). Una Orden anterior que ya la tiene la puede corregir. */}
      {tieneVerificacion && (
        <>
          <Campo etiqueta={PREGUNTA_VERIFICACION}>
            <select
              value={verificacion}
              disabled={deshabilitado}
              onChange={(evento) =>
                setVerificacion(evento.target.value as RespuestaVerificacion)
              }
              style={estiloInput}
            >
              <option value="">Sin responder</option>
              <option value="SI">Sí</option>
              <option value="NO">No</option>
            </select>
          </Campo>
          {campo(
            "Observaciones de la verificación (opcional)",
            observacionesVerificacion,
            setObservacionesVerificacion,
          )}
        </>
      )}
      {campo(
        "Notas internas (no salen en documentos)",
        notasInternas,
        setNotasInternas,
      )}
      {recepcion !== null &&
        campo(
          "Motivo de la corrección (obligatorio si cambiás un dato ya registrado)",
          motivo,
          setMotivo,
        )}
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        <Boton
          disabled={
            !puedeGuardarIngreso({
              deshabilitado,
              hayEquipo: Boolean(datosEquipo),
              falla,
              origen: orden.origen,
            })
          }
          onClick={() =>
            datosEquipo &&
            onRegistrar(
              {
                estado_fisico: unificado ? null : estado.trim() || null,
                // Ya no se editan: se conservan los registrados.
                accesorios: recepcion?.datos.accesorios ?? [],
                observaciones: observaciones.trim() || null,
                notas_internas: notasInternas.trim() || null,
                observaciones_unificadas: unificado,
                trabajo_solicitado: trabajoSolicitado.trim() || null,
                funcionalidades_verificadas: verificacionDe(verificacion),
                observaciones_verificacion:
                  observacionesVerificacion.trim() || null,
                // La marca del ingreso no se edita acá: se conserva.
                imei_no_disponible: recepcion?.datos.imei_no_disponible ?? false,
              },
              {
                ...datosEquipo,
                falla_reportada: falla.trim(),
                imei: imei.trim() || null,
                numero_serie: serie.trim() || null,
              },
              motivo.trim() || null,
            )
          }
        >
          Guardar datos del ingreso
        </Boton>
        {recepcion !== null && (
          <Boton variante="secundario" onClick={() => setAbierto(false)}>
            Cerrar
          </Boton>
        )}
      </div>
    </Seccion>
  );
}

/**
 * REQ017 (F1, DEC-AJ-90): con la recepción confirmada y hasta la entrega,
 * corrige la falla declarada, el estado físico y las observaciones del
 * ingreso. Motivo obligatorio; queda una versión con cada dato anterior y
 * el nuevo, y el paso en el historial. Los comprobantes emitidos no cambian.
 */
function FormularioCorregirIngreso({
  orden,
  actor,
  ocupado,
  onCorregirIngreso,
  accion,
}: Props & { accion: Accion }) {
  const [valores, setValores] = useState<ValoresIngreso>(() => valoresIniciales(orden));
  const [motivo, setMotivo] = useState("");
  const unificado = correccionUnificada(orden);
  const deshabilitado = !habilitada(accion, actor) || ocupado;
  const cuerpo = cuerpoCorreccion(orden, valores);
  const hayCambios = Object.keys(cuerpo).length > 0;
  const opcional = fallaObligatoriaAlCorregir(orden.origen) ? "" : " (opcional)";
  const cambiar = (campo: keyof ValoresIngreso) => (valor: string) =>
    setValores((actuales) => ({ ...actuales, [campo]: valor }));

  const area = (etiqueta: string, valor: string, onCambiar: (valor: string) => void) => (
    <Campo etiqueta={etiqueta}>
      <textarea
        value={valor}
        rows={2}
        disabled={deshabilitado}
        onChange={(evento) => onCambiar(evento.target.value)}
        style={{ ...estiloInput, resize: "vertical" }}
      />
    </Campo>
  );

  return (
    <Seccion titulo="Corregir falla y observaciones del ingreso" accion={accion} actor={actor}>
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
        Corrige lo registrado al recibir el equipo, hasta la entrega. Queda el
        valor anterior, el nuevo, quién y cuándo. La Orden de Recepción ya
        emitida no cambia.
      </p>
      {unificado ? (
        <>
          {area(
            `Observaciones del equipo${opcional} (salen en el comprobante)`,
            valores.observaciones,
            cambiar("observaciones"),
          )}
          {/* Una Orden anterior con texto único y estado físico aparte. */}
          {valoresIniciales(orden).estado !== "" &&
            area("Estado físico", valores.estado, cambiar("estado"))}
        </>
      ) : (
        <>
          {area(`Falla declarada${opcional}`, valores.falla, cambiar("falla"))}
          {area("Estado físico", valores.estado, cambiar("estado"))}
          {area(
            "Observaciones del equipo (salen en el comprobante)",
            valores.observaciones,
            cambiar("observaciones"),
          )}
        </>
      )}
      <Campo etiqueta="Motivo de la corrección (obligatorio)">
        <input
          value={motivo}
          disabled={deshabilitado}
          onChange={(evento) => setMotivo(evento.target.value)}
          style={estiloInput}
        />
      </Campo>
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        <Boton
          disabled={deshabilitado || !hayCambios || !motivo.trim()}
          onClick={() => onCorregirIngreso(cuerpo, motivo.trim())}
        >
          Guardar corrección
        </Boton>
      </div>
    </Seccion>
  );
}

/**
 * DEC-AJ-06: registrar el IMEI real de un equipo que ingresó sin él,
 * también con la recepción confirmada y hasta la entrega. Motivo
 * obligatorio; queda una versión del ingreso y el paso en el historial. Si
 * el IMEI ya es de otro Equipo, el backend lo avisa y no los vincula:
 * registrarlo igual se elige a propósito.
 */
function FormularioImeiReal({
  actor,
  ocupado,
  onRegistrarImei,
  accion,
}: Props & { accion: Accion }) {
  const [imei, setImei] = useState("");
  const [motivo, setMotivo] = useState("");
  const [aunqueCoincida, setAunqueCoincida] = useState(false);
  const deshabilitado = !habilitada(accion, actor) || ocupado;
  return (
    <Seccion titulo="Registrar el IMEI real" accion={accion} actor={actor}>
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
        El equipo ingresó sin IMEI y se identifica con su identificador
        interno, que no cambia. Se puede registrar hasta la entrega, también
        con la recepción confirmada. Los comprobantes ya emitidos no cambian.
      </p>
      <Campo etiqueta="IMEI real">
        <input
          value={imei}
          disabled={deshabilitado}
          inputMode="numeric"
          autoComplete="off"
          onChange={(evento) => setImei(evento.target.value)}
          style={estiloInput}
        />
      </Campo>
      <Campo etiqueta="Motivo (obligatorio)">
        <input
          value={motivo}
          disabled={deshabilitado}
          onChange={(evento) => setMotivo(evento.target.value)}
          style={estiloInput}
        />
      </Campo>
      <label
        style={{
          display: "flex",
          gap: "0.4rem",
          alignItems: "center",
          margin: "0 0 0.6rem",
          fontSize: "0.85rem",
        }}
      >
        <input
          type="checkbox"
          checked={aunqueCoincida}
          disabled={deshabilitado}
          onChange={(evento) => setAunqueCoincida(evento.target.checked)}
        />
        Si ese IMEI ya está en otro equipo, registrarlo igual en este (no se
        vinculan; si es el mismo equipo, corregí la vinculación)
      </label>
      <Boton
        variante="secundario"
        disabled={deshabilitado || !imeiRealCompleto(imei) || !motivo.trim()}
        onClick={() =>
          onRegistrarImei(imei.trim(), motivo.trim(), aunqueCoincida)
        }
      >
        Registrar el IMEI real
      </Boton>
    </Seccion>
  );
}

/**
 * P-41 (REQ005.1): «Editar datos del equipo» registrados al ingreso (marca,
 * modelo, variante, color, IMEI y número de serie), también con la
 * recepción confirmada y hasta la entrega. Motivo obligatorio; el historial
 * guarda cada dato con su valor anterior y el nuevo, quién y cuándo. Otro
 * modelo vuelve a calcular el precio de lo que todavía espera la
 * autorización y anula las piezas elegidas que no sirven; lo autorizado,
 * lo reservado o consumido y los comprobantes emitidos no cambian.
 */
function FormularioEditarEquipo({
  orden,
  actor,
  ocupado,
  onEditarEquipo,
  accion,
}: Props & { accion: Accion }) {
  const { equipo } = orden;
  const catalogo = useModelosEquipo();
  const [elegido, setElegido] = useState(() => equipoElegidoDe(equipo));
  const [imei, setImei] = useState(equipo.imei ?? "");
  const [serie, setSerie] = useState(equipo.numero_serie ?? "");
  const [motivo, setMotivo] = useState("");
  const [aunqueCoincida, setAunqueCoincida] = useState(false);
  const deshabilitado = !habilitada(accion, actor) || ocupado;
  const datosEquipo = datosDelEquipo(catalogo.modelos.length > 0, elegido);
  const imeiCambia = imei.trim() !== (equipo.imei ?? "");
  return (
    <Seccion titulo="Editar datos del equipo" accion={accion} actor={actor}>
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave }}>
        Corrige los datos registrados al ingreso, hasta la entrega. Los
        comprobantes ya emitidos no cambian.
      </p>
      <SelectorEquipo
        modelos={catalogo.modelos}
        cargando={catalogo.cargando}
        error={catalogo.error}
        valor={elegido}
        onCambiar={setElegido}
        deshabilitado={deshabilitado}
      />
      <div
        style={{
          display: "grid",
          columnGap: "0.6rem",
          gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 180px), 1fr))",
        }}
      >
        <Campo etiqueta="IMEI (si tiene)">
          <input
            value={imei}
            disabled={deshabilitado}
            inputMode="numeric"
            autoComplete="off"
            onChange={(evento) => setImei(evento.target.value)}
            style={estiloInput}
          />
        </Campo>
        <Campo etiqueta="N.º de serie (si tiene)">
          <input
            value={serie}
            disabled={deshabilitado}
            autoComplete="off"
            onChange={(evento) => setSerie(evento.target.value)}
            style={estiloInput}
          />
        </Campo>
      </div>
      {cambiaElModelo(equipo, datosEquipo) && (
        <div
          role="status"
          style={{
            margin: "0 0 0.6rem",
            padding: "0.5rem 0.7rem",
            borderRadius: 6,
            border: `1px solid ${colores.alerta}`,
            background: "#fff8e6",
            fontSize: "0.8rem",
          }}
        >
          <strong>Cambia el modelo.</strong> Al guardar:
          <ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem" }}>
            <li>
              Los trabajos sin precio, los que esperan autorización y los
              que se autorizaron solos con la carga abierta toman el precio
              del modelo nuevo (o quedan con el precio pendiente); con
              precio, quedan autorizados. Los demás autorizados conservan su
              precio y se marcan «Precio de otro modelo».
            </li>
            <li>
              Las piezas elegidas que no sirven para el modelo nuevo se anulan o
              se reemplazan por la única compatible. Las reservadas o consumidas
              no cambian: se marcan «No compatible con el modelo actual» y se
              sustituyen a mano.
            </li>
            <li>Cada cambio queda en el historial de la Orden.</li>
          </ul>
        </div>
      )}
      <Campo etiqueta="Motivo (obligatorio)">
        <input
          value={motivo}
          disabled={deshabilitado}
          onChange={(evento) => setMotivo(evento.target.value)}
          style={estiloInput}
        />
      </Campo>
      {imeiCambia && imei.trim() !== "" && (
        <label
          style={{
            display: "flex",
            gap: "0.4rem",
            alignItems: "center",
            margin: "0 0 0.6rem",
            fontSize: "0.85rem",
          }}
        >
          <input
            type="checkbox"
            checked={aunqueCoincida}
            disabled={deshabilitado}
            onChange={(evento) => setAunqueCoincida(evento.target.checked)}
          />
          Si ese IMEI ya está en otro equipo, registrarlo igual en este (no se
          vinculan; si es el mismo equipo, corregí la vinculación)
        </label>
      )}
      <Boton
        variante="secundario"
        disabled={deshabilitado || !datosEquipo || !motivo.trim()}
        onClick={() =>
          datosEquipo &&
          onEditarEquipo(
            {
              ...datosEquipo,
              falla_reportada: equipo.falla_reportada,
              imei: imei.trim() || null,
              numero_serie: serie.trim() || null,
            },
            motivo.trim(),
            aunqueCoincida,
          )
        }
      >
        Guardar los datos del equipo
      </Boton>
    </Seccion>
  );
}

function FormularioNota({
  actor,
  ocupado,
  onObservar,
  accion,
}: Props & { accion: Accion }) {
  const [texto, setTexto] = useState("");
  const [interna, setInterna] = useState(false);
  const deshabilitado = !habilitada(accion, actor) || ocupado;
  return (
    <Seccion
      titulo="Agregar una observación complementaria"
      accion={accion}
      actor={actor}
    >
      <Campo etiqueta="Observación">
        <input
          value={texto}
          disabled={deshabilitado}
          onChange={(evento) => setTexto(evento.target.value)}
          style={estiloInput}
        />
      </Campo>
      <label
        style={{
          display: "flex",
          gap: "0.4rem",
          alignItems: "center",
          margin: "0 0 0.6rem",
          fontSize: "0.85rem",
        }}
      >
        <input
          type="checkbox"
          checked={interna}
          disabled={deshabilitado}
          onChange={(evento) => setInterna(evento.target.checked)}
        />
        Nota interna (solo el personal; no sale en documentos)
      </label>
      <Boton
        variante="secundario"
        disabled={deshabilitado || !texto.trim()}
        onClick={() => {
          onObservar(texto.trim(), interna);
          setTexto("");
          setInterna(false);
        }}
      >
        {interna ? "Agregar nota interna" : "Agregar observación"}
      </Boton>
    </Seccion>
  );
}
