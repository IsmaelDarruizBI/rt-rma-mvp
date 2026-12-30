/**
 * REQ023 (DEC-AJ-99): edición administrativa de una Orden entregada.
 *
 * «Editar Orden» abre un modo de edición: cada sección prepara una o más
 * correcciones (cliente, ingreso, check-in, trabajos, repuestos, pagos,
 * garantía, entrega) que se acumulan en una lista. «Revisar cambios» pide la
 * vista previa al backend (cómo queda la Orden, cada cambio y los avisos) y
 * «Guardar» los aplica todos juntos, en una sola transacción, con la versión
 * que se abrió. El motivo es opcional (16.3). La Orden sigue entregada.
 *
 * También muestra el historial de modificaciones y el aviso de documentos
 * desactualizados (16.10), aunque el usuario no pueda editar.
 */

import { useEffect, useState, type ReactNode } from "react";

import { listarInventario } from "../../api/inventario";
import { guardarEdicion, vistaPreviaEdicion } from "../../api/ordenes";
import { Boton, Campo, colores, estiloInput, fechaCorta, importe } from "../../components/ui";
import type {
  MedioPago,
  OperacionEdicion,
  Orden,
  ResultadoEdicion,
  SituacionInsumo,
  TipoReparacion,
  Usuario,
} from "../../types/api";
import {
  CAMPOS_EJECUCION,
  consumosDevolvibles,
  textoConsumoDevolvible,
  type ConsumoDevolvible,
  documentosDesactualizados,
  motivoDeEdicion,
  puedeEditarEntregada,
  textoCambio,
  textoOperacion,
} from "./edicionAdministrativa";
import { SelectorLote, useSaldosLotes } from "../inventario/lotes";

export function EdicionOrdenEntregada({
  orden,
  actor,
  medios,
  tipos,
  ocupado,
  ejecutarComando,
}: {
  orden: Orden;
  actor: Usuario | null;
  medios: MedioPago[];
  tipos: TipoReparacion[];
  ocupado: boolean;
  ejecutarComando: (comando: () => Promise<Orden>) => Promise<boolean>;
}) {
  const [editando, setEditando] = useState(false);
  const [operaciones, setOperaciones] = useState<OperacionEdicion[]>([]);
  const [motivo, setMotivo] = useState("");
  const [previa, setPrevia] = useState<ResultadoEdicion | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [revisando, setRevisando] = useState(false);

  const ediciones = orden.ediciones_administrativas ?? [];
  const desactualizados = documentosDesactualizados(orden);
  const habilitado = puedeEditarEntregada(orden, actor);

  if (!habilitado && ediciones.length === 0) return null;

  const agregar = (operacion: OperacionEdicion) => {
    setOperaciones((previas) => [...previas, operacion]);
    setPrevia(null);
  };
  const quitar = (indice: number) => {
    setOperaciones((previas) => previas.filter((_, i) => i !== indice));
    setPrevia(null);
  };
  const cancelar = () => {
    setEditando(false);
    setOperaciones([]);
    setMotivo("");
    setPrevia(null);
    setError(null);
  };
  const revisar = async () => {
    setRevisando(true);
    setError(null);
    try {
      setPrevia(
        await vistaPreviaEdicion(
          orden.id,
          actor?.id ?? "",
          orden.version_edicion ?? "",
          operaciones,
          motivo.trim() || null,
        ),
      );
    } catch (fallo) {
      setError(fallo instanceof Error ? fallo.message : String(fallo));
    } finally {
      setRevisando(false);
    }
  };
  const guardar = async () => {
    const hecho = await ejecutarComando(async () => {
      const resultado = await guardarEdicion(
        orden.id,
        actor?.id ?? "",
        orden.version_edicion ?? "",
        operaciones,
        motivo.trim() || null,
      );
      return resultado.orden;
    });
    if (hecho) cancelar();
  };

  return (
    <section
      aria-label="Edición de la Orden entregada"
      style={{ marginTop: "0.8rem" }}
      data-accion="EDICION_ADMINISTRATIVA"
    >
      {desactualizados.length > 0 && (
        <p role="note" style={{ color: colores.alerta, fontSize: "0.85rem" }}>
          Documentos emitidos antes de la última edición:{" "}
          {desactualizados.map((d) => `${d.id} (v${d.version})`).join(", ")}.
          Pueden no reflejar los datos corregidos; reemitilos si corresponde.
        </p>
      )}

      {habilitado && !editando && (
        <Boton onClick={() => setEditando(true)} disabled={ocupado}>
          Editar Orden
        </Boton>
      )}

      {editando && (
        <div className="rt-edicion" style={{ display: "grid", gap: "0.8rem" }}>
          <p style={{ fontSize: "0.85rem", margin: 0 }}>
            La Orden sigue entregada. Prepará las correcciones y revisalas
            antes de guardar: se guardan todas juntas o ninguna.
          </p>
          <SeccionCliente orden={orden} onAgregar={agregar} />
          <SeccionIngreso orden={orden} onAgregar={agregar} />
          <SeccionTrabajos orden={orden} tipos={tipos} onAgregar={agregar} />
          <SeccionPagos orden={orden} medios={medios} onAgregar={agregar} />
          <SeccionGarantiaYEntrega
            orden={orden}
            onAgregar={agregar}
            indicadorPreparado={operaciones.some((o) => o.tipo === "MARCAR_INDICADOR_GARANTIA")}
          />
          <Bloque titulo="Documentos">
            <p style={{ fontSize: "0.85rem", margin: "0 0 0.4rem" }}>
              Los documentos emitidos no cambian. Si corresponde, emití una
              versión nueva con los datos corregidos.
            </p>
            <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
              <Boton
                variante="secundario"
                onClick={() => agregar({ tipo: "REEMITIR_COMPROBANTE_ENTREGA", datos: {} })}
              >
                Preparar comprobante de entrega nuevo
              </Boton>
              <Boton
                variante="secundario"
                onClick={() => agregar({ tipo: "REEMITIR_ORDEN_RECEPCION", datos: {} })}
              >
                Preparar Orden de Recepción nueva
              </Boton>
            </div>
          </Bloque>

          <div aria-label="Cambios preparados">
            <h4 style={{ margin: "0 0 0.3rem" }}>Cambios preparados</h4>
            {operaciones.length === 0 ? (
              <p style={{ fontSize: "0.85rem", color: colores.suave }}>
                Todavía no preparaste ninguna corrección.
              </p>
            ) : (
              <ol style={{ paddingLeft: "1.2rem", fontSize: "0.85rem" }}>
                {operaciones.map((operacion, indice) => (
                  <li key={`${operacion.tipo}-${indice}`}>
                    {textoOperacion(operacion)}{" "}
                    <button
                      type="button"
                      className="rt-btn"
                      onClick={() => quitar(indice)}
                      aria-label={`Quitar ${textoOperacion(operacion)}`}
                    >
                      Quitar
                    </button>
                  </li>
                ))}
              </ol>
            )}
            <Campo etiqueta="Motivo (opcional)">
              <textarea
                style={estiloInput}
                rows={2}
                value={motivo}
                onChange={(e) => setMotivo(e.target.value)}
              />
            </Campo>
          </div>

          {previa && <VistaPrevia resultado={previa} />}
          {error && (
            <p role="alert" style={{ color: colores.error }}>
              {error}
            </p>
          )}

          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
            <Boton
              variante="secundario"
              onClick={() => void revisar()}
              disabled={ocupado || revisando || operaciones.length === 0}
            >
              Revisar cambios
            </Boton>
            <Boton
              onClick={() => void guardar()}
              disabled={ocupado || previa === null}
            >
              Guardar cambios
            </Boton>
            <Boton variante="secundario" onClick={cancelar} disabled={ocupado}>
              Cancelar
            </Boton>
          </div>
        </div>
      )}

      {ediciones.length > 0 && (
        <details style={{ marginTop: "0.8rem" }}>
          <summary>Historial de modificaciones ({ediciones.length})</summary>
          <ol style={{ paddingLeft: "1.2rem", fontSize: "0.85rem" }}>
            {[...ediciones].reverse().map((edicion) => (
              <li key={edicion.id} style={{ marginBottom: "0.5rem" }}>
                <strong>{fechaCorta(edicion.fecha)}</strong> · {edicion.usuario_id}
                {edicion.rol ? ` (${edicion.rol})` : ""} ·{" "}
                <em>{motivoDeEdicion(edicion)}</em>
                <ul>
                  {edicion.cambios.map((cambio, i) => (
                    <li key={`${edicion.id}-${i}`}>{textoCambio(cambio)}</li>
                  ))}
                </ul>
              </li>
            ))}
          </ol>
        </details>
      )}
    </section>
  );
}

function VistaPrevia({ resultado }: { resultado: ResultadoEdicion }) {
  return (
    <div
      aria-label="Vista previa de la edición"
      style={{ border: `1px solid ${colores.borde}`, borderRadius: 6, padding: "0.6rem" }}
    >
      <h4 style={{ margin: "0 0 0.3rem" }}>Así queda la Orden</h4>
      <ul style={{ paddingLeft: "1.2rem", fontSize: "0.85rem" }}>
        {resultado.edicion.cambios.map((cambio, i) => (
          <li key={i}>{textoCambio(cambio)}</li>
        ))}
      </ul>
      {resultado.avisos.map((aviso) => (
        <p key={aviso} role="note" style={{ color: colores.alerta, fontSize: "0.85rem" }}>
          {aviso}
        </p>
      ))}
    </div>
  );
}

function Bloque({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <fieldset style={{ border: `1px solid ${colores.borde}`, borderRadius: 6 }}>
      <legend style={{ fontWeight: 600 }}>{titulo}</legend>
      {children}
    </fieldset>
  );
}

type Agregar = (operacion: OperacionEdicion) => void;

function SeccionCliente({ orden, onAgregar }: { orden: Orden; onAgregar: Agregar }) {
  const [nombre, setNombre] = useState(orden.cliente?.nombre_apellido ?? "");
  const [telefono, setTelefono] = useState(orden.cliente?.telefono ?? "");
  const [email, setEmail] = useState(orden.cliente?.email ?? "");
  if (!orden.cliente) return null;
  return (
    <Bloque titulo="Cliente">
      <Campo etiqueta="Nombre y apellido">
        <input style={estiloInput} value={nombre} onChange={(e) => setNombre(e.target.value)} />
      </Campo>
      <Campo etiqueta="Teléfono">
        <input style={estiloInput} value={telefono} onChange={(e) => setTelefono(e.target.value)} />
      </Campo>
      <Campo etiqueta="Email">
        <input style={estiloInput} value={email} onChange={(e) => setEmail(e.target.value)} />
      </Campo>
      <Boton
        variante="secundario"
        onClick={() =>
          onAgregar({
            tipo: "EDITAR_CLIENTE",
            datos: { nombre_apellido: nombre, telefono, email: email || null },
          })
        }
      >
        Preparar datos del cliente
      </Boton>
    </Bloque>
  );
}

function SeccionIngreso({ orden, onAgregar }: { orden: Orden; onAgregar: Agregar }) {
  const [falla, setFalla] = useState(orden.equipo.falla_reportada ?? "");
  const [checkin, setCheckin] = useState("OK");
  const [observacion, setObservacion] = useState("");
  return (
    <Bloque titulo="Ingreso y check-in">
      <Campo etiqueta="Falla declarada">
        <input style={estiloInput} value={falla} onChange={(e) => setFalla(e.target.value)} />
      </Campo>
      <Boton
        variante="secundario"
        onClick={() =>
          onAgregar({ tipo: "CORREGIR_INGRESO", datos: { falla_reportada: falla } })
        }
      >
        Preparar datos del ingreso
      </Boton>
      <Campo etiqueta="Resultado del check-in">
        <select style={estiloInput} value={checkin} onChange={(e) => setCheckin(e.target.value)}>
          <option value="OK">OK</option>
          <option value="FALLA">NO OK: presenta fallas</option>
          <option value="NO_COMPROBABLE">NO OK: no se pudo comprobar</option>
        </select>
      </Campo>
      <Campo etiqueta="Observación del check-in">
        <input style={estiloInput} value={observacion} onChange={(e) => setObservacion(e.target.value)} />
      </Campo>
      <Boton
        variante="secundario"
        onClick={() =>
          onAgregar({
            tipo: "CORREGIR_CHECKIN",
            datos: { resultado: checkin, observaciones: observacion || null },
          })
        }
      >
        Preparar check-in
      </Boton>
    </Bloque>
  );
}

function SeccionTrabajos({
  orden,
  tipos,
  onAgregar,
}: {
  orden: Orden;
  tipos: TipoReparacion[];
  onAgregar: Agregar;
}) {
  const [precios, setPrecios] = useState<Record<string, string>>({});
  const [tipo, setTipo] = useState("");
  const vigentes = orden.reparaciones_detail.filter((d) => d.estado !== "CANCELADO");
  return (
    <Bloque titulo="Trabajos">
      <ul style={{ paddingLeft: "1rem", fontSize: "0.85rem" }}>
        {vigentes.map((detalle) => (
          <li key={detalle.id} style={{ marginBottom: "0.4rem" }}>
            {detalle.id} · {detalle.nombre_trabajo ?? detalle.tipo_reparacion_nombre} ·{" "}
            {detalle.precio_pendiente ? "Precio pendiente de definición" : importe(detalle.precio)}
            <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
              <input
                aria-label={`Precio nuevo de ${detalle.id}`}
                style={{ ...estiloInput, width: "8rem" }}
                inputMode="decimal"
                value={precios[detalle.id] ?? ""}
                onChange={(e) => setPrecios({ ...precios, [detalle.id]: e.target.value })}
              />
              <Boton
                variante="secundario"
                disabled={!precios[detalle.id]}
                onClick={() =>
                  onAgregar({
                    tipo: "MODIFICAR_PRECIO",
                    datos: { detalle_id: detalle.id, precio: precios[detalle.id] },
                  })
                }
              >
                Preparar precio
              </Boton>
              <Boton
                variante="secundario"
                onClick={() =>
                  onAgregar({ tipo: "ANULAR_TRABAJO", datos: { detalle_id: detalle.id } })
                }
              >
                Anular (cargado por error)
              </Boton>
            </div>
          </li>
        ))}
      </ul>
      <Campo etiqueta="Trabajo realizado sin registrar">
        <select style={estiloInput} value={tipo} onChange={(e) => setTipo(e.target.value)}>
          <option value="">Elegir el tipo de reparación</option>
          {tipos
            .filter((t) => t.activo !== false)
            .map((t) => (
              <option key={t.id} value={t.id}>
                {t.nombre}
              </option>
            ))}
        </select>
      </Campo>
      <Boton
        variante="secundario"
        disabled={!tipo}
        onClick={() =>
          onAgregar({ tipo: "REGISTRAR_TRABAJO_REALIZADO", datos: { tipo_reparacion_id: tipo } })
        }
      >
        Preparar trabajo realizado
      </Boton>
      <RepuestoUsado orden={orden} onAgregar={onAgregar} />
      <DevolverRepuesto orden={orden} onAgregar={onAgregar} />
      <CorreccionEjecucion orden={orden} onAgregar={onAgregar} />
    </Bloque>
  );
}

/**
 * T-05: corrige un dato de una ejecución (técnico, fechas u observaciones).
 * La ejecución registrada no cambia ni se crea otra: el dato corregido
 * queda en la edición y se muestra como vigente.
 */
function CorreccionEjecucion({ orden, onAgregar }: { orden: Orden; onAgregar: Agregar }) {
  const [ejecucionId, setEjecucionId] = useState(orden.ejecuciones[0]?.id ?? "");
  const [campo, setCampo] = useState("usuario_id");
  const [nuevo, setNuevo] = useState("");
  if (orden.ejecuciones.length === 0) return null;
  return (
    <div style={{ marginTop: "0.6rem" }}>
      <p style={{ margin: "0 0 0.3rem", fontWeight: 600, fontSize: "0.85rem" }}>
        Información de una ejecución
      </p>
      <Campo etiqueta="Ejecución">
        <select
          aria-label="Ejecución a corregir"
          style={estiloInput}
          value={ejecucionId}
          onChange={(e) => setEjecucionId(e.target.value)}
        >
          {orden.ejecuciones.map((ejecucion) => (
            <option key={ejecucion.id} value={ejecucion.id}>
              {ejecucion.id} · {ejecucion.usuario_id} · {fechaCorta(ejecucion.inicio)}
            </option>
          ))}
        </select>
      </Campo>
      <Campo etiqueta="Dato">
        <select
          aria-label="Dato de la ejecución"
          style={estiloInput}
          value={campo}
          onChange={(e) => setCampo(e.target.value)}
        >
          {Object.entries(CAMPOS_EJECUCION).map(([valor, texto]) => (
            <option key={valor} value={valor}>
              {texto}
            </option>
          ))}
        </select>
      </Campo>
      <Campo etiqueta="Valor correcto">
        <input
          aria-label="Valor correcto de la ejecución"
          style={estiloInput}
          value={nuevo}
          placeholder={campo === "usuario_id" ? "Código del técnico" : ""}
          onChange={(e) => setNuevo(e.target.value)}
        />
      </Campo>
      <Boton
        variante="secundario"
        disabled={!ejecucionId || !nuevo.trim()}
        onClick={() =>
          onAgregar({
            tipo: "CORREGIR_EJECUCION",
            datos: { ejecucion_id: ejecucionId, campo, nuevo: nuevo.trim() },
          })
        }
      >
        Preparar corrección
      </Boton>
    </div>
  );
}

/**
 * I-03: repuesto usado y no registrado. El lote se elige con el mismo
 * selector que el cierre de una ejecución (DEC-MI-10): de un lote con saldo
 * o del stock sin lote identificado. El backend valida el stock disponible
 * y el saldo del lote (16.8: nunca negativo).
 */
function RepuestoUsado({ orden, onAgregar }: { orden: Orden; onAgregar: Agregar }) {
  const vigentes = orden.reparaciones_detail.filter((d) => d.estado !== "CANCELADO");
  const [insumos, setInsumos] = useState<SituacionInsumo[] | null>(null);
  const [errorInsumos, setErrorInsumos] = useState(false);
  const [insumoId, setInsumoId] = useState("");
  const [detalleId, setDetalleId] = useState(vigentes[0]?.id ?? "");
  const [cantidad, setCantidad] = useState("1");
  const [lote, setLote] = useState("");
  const saldos = useSaldosLotes(insumoId || null);
  useEffect(() => {
    let vigente = true;
    listarInventario(null, false)
      .then((lista) => vigente && setInsumos(lista.filter((i) => i.activo)))
      .catch(() => vigente && setErrorInsumos(true));
    return () => {
      vigente = false;
    };
  }, []);
  useEffect(() => setLote(""), [insumoId]);
  const elegido = insumos?.find((i) => i.id === insumoId);
  return (
    <div style={{ marginTop: "0.6rem" }}>
      <p style={{ margin: "0 0 0.3rem", fontWeight: 600, fontSize: "0.85rem" }}>
        Repuesto usado sin registrar
      </p>
      {errorInsumos && (
        <p style={{ fontSize: "0.8rem", color: colores.alerta }}>
          No se pudo leer el inventario.
        </p>
      )}
      <Campo etiqueta="Repuesto">
        <select
          aria-label="Repuesto usado"
          style={estiloInput}
          value={insumoId}
          onChange={(e) => setInsumoId(e.target.value)}
        >
          <option value="">Elegir el repuesto</option>
          {(insumos ?? []).map((insumo) => (
            <option key={insumo.id} value={insumo.id}>
              {insumo.codigo} · {insumo.nombre} (disponible {insumo.disponible})
            </option>
          ))}
        </select>
      </Campo>
      <Campo etiqueta="Trabajo">
        <select
          aria-label="Trabajo del repuesto"
          style={estiloInput}
          value={detalleId}
          onChange={(e) => setDetalleId(e.target.value)}
        >
          {vigentes.map((detalle) => (
            <option key={detalle.id} value={detalle.id}>
              {detalle.id} · {detalle.nombre_trabajo ?? detalle.tipo_reparacion_nombre}
            </option>
          ))}
        </select>
      </Campo>
      <Campo etiqueta="Cantidad">
        <input
          aria-label="Cantidad del repuesto"
          style={{ ...estiloInput, width: "6rem" }}
          inputMode="decimal"
          value={cantidad}
          onChange={(e) => setCantidad(e.target.value)}
        />
      </Campo>
      {saldos && saldos.control !== "SIN_LOTE" && (
        <SelectorLote saldos={saldos} valor={lote} onCambio={setLote} />
      )}
      <Boton
        variante="secundario"
        disabled={!insumoId || !detalleId || !cantidad}
        onClick={() =>
          onAgregar({
            tipo: "REGISTRAR_REPUESTO",
            datos: {
              detalle_id: detalleId,
              insumo_id: insumoId,
              cantidad,
              ...(lote ? { lote_id: lote } : {}),
            },
          })
        }
      >
        Preparar repuesto{elegido ? ` (${elegido.codigo})` : ""}
      </Boton>
    </div>
  );
}

/**
 * I-01 y P2-47: devuelve al stock un repuesto consumido, con la devolución de
 * siempre (DEC-MI-10): referencia el consumo, vuelve a su lote y no supera lo
 * consumido menos lo ya devuelto. También corrige un repuesto registrado en
 * una edición anterior (consumo por corrección).
 */
function DevolverRepuesto({ orden, onAgregar }: { orden: Orden; onAgregar: Agregar }) {
  const consumos =
    (orden as Orden & { consumos_insumo?: ConsumoDevolvible[] }).consumos_insumo ?? [];
  const devolvibles = consumosDevolvibles(consumos);
  const [consumoId, setConsumoId] = useState(devolvibles[0]?.consumo.id ?? "");
  const [cantidad, setCantidad] = useState("1");
  if (devolvibles.length === 0) return null;
  return (
    <div style={{ marginTop: "0.6rem" }}>
      <p style={{ margin: "0 0 0.3rem", fontWeight: 600, fontSize: "0.85rem" }}>
        Devolver un repuesto al stock
      </p>
      <Campo etiqueta="Consumo">
        <select
          aria-label="Consumo a devolver"
          style={estiloInput}
          value={consumoId}
          onChange={(e) => setConsumoId(e.target.value)}
        >
          {devolvibles.map(({ consumo, pendiente }) => (
            <option key={consumo.id} value={consumo.id}>
              {textoConsumoDevolvible(consumo, pendiente)}
            </option>
          ))}
        </select>
      </Campo>
      <Campo etiqueta="Cantidad">
        <input
          aria-label="Cantidad a devolver"
          style={{ ...estiloInput, width: "6rem" }}
          inputMode="decimal"
          value={cantidad}
          onChange={(e) => setCantidad(e.target.value)}
        />
      </Campo>
      <Boton
        variante="secundario"
        disabled={!consumoId || !cantidad}
        onClick={() =>
          onAgregar({ tipo: "DEVOLVER_REPUESTO", datos: { consumo_id: consumoId, cantidad } })
        }
      >
        Preparar devolución
      </Boton>
    </div>
  );
}

function SeccionPagos({
  orden,
  medios,
  onAgregar,
}: {
  orden: Orden;
  medios: MedioPago[];
  onAgregar: Agregar;
}) {
  const activos = medios.filter((m) => m.activo);
  const [monto, setMonto] = useState("");
  const [medio, setMedio] = useState(activos[0]?.id ?? "");
  const vigentes = orden.pagos.filter((p) => p.vigente);
  return (
    <Bloque titulo="Pagos y devoluciones">
      <p style={{ fontSize: "0.85rem", margin: "0 0 0.4rem" }}>
        Saldo actual: {importe(orden.resumen.saldo)}
      </p>
      <ul style={{ paddingLeft: "1rem", fontSize: "0.85rem" }}>
        {vigentes.map((pago) => (
          <li key={pago.id}>
            {pago.id} · {importe(pago.monto)} · {pago.metodo}{" "}
            <Boton
              variante="secundario"
              onClick={() => onAgregar({ tipo: "ANULAR_PAGO", datos: { pago_id: pago.id } })}
            >
              Anular
            </Boton>{" "}
            {Number(pago.devolvible) > 0 && (
              <Boton
                variante="secundario"
                onClick={() =>
                  onAgregar({
                    tipo: "DEVOLVER_DINERO",
                    datos: { pago_id: pago.id, monto: pago.devolvible, medio: pago.metodo },
                  })
                }
              >
                Devolver {importe(pago.devolvible)}
              </Boton>
            )}
          </li>
        ))}
      </ul>
      <div style={{ display: "flex", gap: "0.4rem", alignItems: "end" }}>
        <Campo etiqueta="Importe">
          <input style={estiloInput} inputMode="decimal" value={monto} onChange={(e) => setMonto(e.target.value)} />
        </Campo>
        <Campo etiqueta="Medio">
          <select style={estiloInput} value={medio} onChange={(e) => setMedio(e.target.value)}>
            {activos.map((m) => (
              <option key={m.id} value={m.id}>
                {m.nombre}
              </option>
            ))}
          </select>
        </Campo>
        <Boton
          variante="secundario"
          disabled={!monto || !medio}
          onClick={() => onAgregar({ tipo: "REGISTRAR_PAGO", datos: { monto, metodo: medio } })}
        >
          Preparar pago
        </Boton>
      </div>
    </Bloque>
  );
}

function SeccionGarantiaYEntrega({
  orden,
  onAgregar,
  indicadorPreparado,
}: {
  orden: Orden;
  onAgregar: Agregar;
  /** Ya hay un cambio del indicador en la edición: uno solo por edición. */
  indicadorPreparado: boolean;
}) {
  const [dias, setDias] = useState("");
  const [fecha, setFecha] = useState("");
  const [recibido, setRecibido] = useState("");
  const porOrden = orden.modelo_garantia === "POR_ORDEN";
  return (
    <Bloque titulo="Garantía y entrega">
      {porOrden && (
        <div style={{ display: "flex", gap: "0.4rem", alignItems: "end" }}>
          <Campo etiqueta="Garantía de la Orden (días)">
            <input style={estiloInput} inputMode="numeric" value={dias} onChange={(e) => setDias(e.target.value)} />
          </Campo>
          <Boton
            variante="secundario"
            disabled={!dias}
            onClick={() => onAgregar({ tipo: "AJUSTAR_GARANTIA_ORDEN", datos: { dias: Number(dias) } })}
          >
            Preparar garantía
          </Boton>
        </div>
      )}
      {/* REQ024 (DEC-AJ-100): informativo; una Garantía RMA lo es por su origen. */}
      {orden.origen !== "RMA_GARANTIA_REPARACION" && (
        <div style={{ margin: "0 0 0.5rem" }}>
          <Boton
            variante="secundario"
            disabled={indicadorPreparado}
            onClick={() =>
              onAgregar({
                tipo: "MARCAR_INDICADOR_GARANTIA",
                datos: { es_garantia: !orden.es_garantia },
              })
            }
          >
            {orden.es_garantia
              ? "Preparar: desmarcar «Es una garantía»"
              : "Preparar: marcar «Es una garantía»"}
          </Boton>
        </div>
      )}
      <Campo etiqueta="Fecha efectiva de la entrega">
        <input
          type="datetime-local"
          style={estiloInput}
          value={fecha}
          onChange={(e) => setFecha(e.target.value)}
        />
      </Campo>
      <Campo etiqueta="Quién retiró (si se corrige)">
        <input style={estiloInput} value={recibido} onChange={(e) => setRecibido(e.target.value)} />
      </Campo>
      <Boton
        variante="secundario"
        disabled={!fecha && !recibido}
        onClick={() =>
          onAgregar({
            tipo: "CORREGIR_ENTREGA",
            datos: {
              fecha_efectiva: fecha || null,
              recibido_por: recibido || null,
            },
          })
        }
      >
        Preparar corrección de la entrega
      </Boton>
    </Bloque>
  );
}
