/**
 * Equivalencias de modelos (DEC-AJ-36), dentro de Configuración › Modelos
 * de equipo y con sus mismos permisos.
 *
 * Qué producto comercial de Ventas (tp_id) corresponde a qué modelo
 * técnico del catálogo maestro. Las automáticas salen de cada
 * sincronización (un único equivalente: vinculado; varios: ambiguo;
 * ninguno: pendiente, sin crear modelos). Con editar modelos de equipo se
 * aprueba, corrige o descarta; cada decisión es una versión nueva, con
 * historial y auditoría. Un modelo que falta se da de alta en «Modelos de
 * equipo» y después se vuelve a proponer o se asocia acá.
 */

import { useCallback, useEffect, useState } from "react";

import * as api from "../../api/configuracion";
import type { ModeloAdmin } from "../../api/configuracion";
import { FormularioModal, Mensajes, mensajeDe, useComando } from "../../components/FormularioModal";
import { Boton, Campo, colores, estiloInput } from "../../components/ui";
import type { Usuario } from "../../types/api";
import { operacionesPermitidas } from "./catalogos";
import {
  type EquivalenciaModelo,
  type EstadoEquivalencia,
  exigeMotivo,
  filtrarEquivalencias,
  type ListadoEquivalencias,
  modelosParaAprobar,
  ORDEN_ESTADOS,
  TEXTO_ESTADO,
  textoModelo,
} from "./equivalencias";

const celda = { padding: "0.25rem 0.5rem", verticalAlign: "top" as const };
const nota = { margin: "0 0 0.5rem", fontSize: "0.8rem", color: colores.suave };

type Decision = {
  equivalencia: EquivalenciaModelo;
  accion: "APROBAR" | "DESCARTAR";
  modelo: string;
  motivo: string;
};

export function EquivalenciasModelos({ actor }: { actor: Usuario }) {
  const [datos, setDatos] = useState<ListadoEquivalencias | null>(null);
  const [modelos, setModelos] = useState<ModeloAdmin[]>([]);
  const [estado, setEstado] = useState<EstadoEquivalencia | "">("");
  const [texto, setTexto] = useState("");
  const [decision, setDecision] = useState<Decision | null>(null);
  const [historial, setHistorial] = useState<{ clave: string; versiones: EquivalenciaModelo[] } | null>(
    null,
  );
  const { error, setError, aviso, setAviso, ocupado, ejecutar } = useComando();
  const edita = operacionesPermitidas(actor, "MODELO_EQUIPO").editar;

  const cargar = useCallback(() => {
    api.obtenerEquivalencias().then(setDatos).catch((causa: unknown) => setError(mensajeDe(causa)));
    api
      .obtenerModelosAdmin()
      .then((r) => setModelos(r.modelos))
      .catch(() => setModelos([]));
  }, [setError]);
  useEffect(cargar, [cargar]);

  if (!datos) return <Mensajes error={error} aviso={aviso} />;
  const visibles = filtrarEquivalencias(datos.equivalencias, estado, texto);

  return (
    <section>
      <div style={{ display: "flex", justifyContent: "space-between", gap: "0.5rem", flexWrap: "wrap" }}>
        <h3 style={{ margin: 0 }}>Equivalencias de modelos</h3>
        {edita && (
          <Boton
            variante="secundario"
            disabled={ocupado}
            onClick={() =>
              void ejecutar(async () => {
                const r = await api.proponerEquivalencias(actor.id);
                cargar();
                return r;
              }, (r) => `Propuestas revisadas: ${r.nuevas ?? 0} nuevas y ${r.actualizadas ?? 0} actualizadas.`)
            }
          >
            Volver a proponer
          </Boton>
        )}
      </div>
      <p style={nota}>
        Cada producto comercial de Ventas (modelo, capacidad y color) apunta a un modelo técnico del
        catálogo; varios productos pueden ir al mismo. Se proponen solos al sincronizar; lo ambiguo y lo
        que no existe quedan para revisar y nunca se crea un modelo sin pedirlo. Las Órdenes de Equipos RT
        toman el modelo de la equivalencia vinculada. Gestión RT no se modifica.
      </p>
      <Mensajes error={error} aviso={aviso} />
      <p style={{ margin: "0 0 0.5rem", fontSize: "0.85rem" }}>
        {ORDEN_ESTADOS.map((e) => `${TEXTO_ESTADO[e]}: ${datos.por_estado[e] ?? 0}`).join(" · ")}
      </p>
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "flex-end" }}>
        <Campo etiqueta="Estado">
          <select
            value={estado}
            onChange={(e) => setEstado(e.target.value as EstadoEquivalencia | "")}
            style={estiloInput}
          >
            <option value="">Todos</option>
            {ORDEN_ESTADOS.map((e) => (
              <option key={e} value={e}>
                {TEXTO_ESTADO[e]}
              </option>
            ))}
          </select>
        </Campo>
        <Campo etiqueta="Buscar">
          <input
            value={texto}
            placeholder="Producto, denominación o modelo"
            onChange={(e) => setTexto(e.target.value)}
            style={estiloInput}
          />
        </Campo>
      </div>
      {datos.equivalencias.length === 0 ? (
        <p style={nota}>
          Todavía no hay equivalencias: se proponen al sincronizar el catálogo de Ventas o los Productos RT.
        </p>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table style={{ borderCollapse: "collapse", fontSize: "0.85rem", minWidth: 720 }}>
            <thead>
              <tr>
                {["Producto (Ventas)", "Denominación original", "Estado", "Modelo técnico", "Motivo", ""].map((t) => (
                  <th key={t} style={{ textAlign: "left", padding: "0.25rem 0.5rem" }}>
                    {t}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visibles.map((e) => (
                <tr key={e.id}>
                  <td style={{ ...celda, color: colores.suave }}>{e.clave_origen}</td>
                  <td style={celda}>
                    {e.denominacion_original}
                    <div style={{ fontSize: "0.75rem", color: colores.suave }}>
                      {[e.marca_origen, e.modelo_origen, e.variante_origen].filter(Boolean).join(" · ")}
                    </div>
                  </td>
                  <td style={celda}>
                    {TEXTO_ESTADO[e.estado]}
                    <div style={{ fontSize: "0.75rem", color: colores.suave }}>
                      {e.metodo === "MANUAL" ? "Manual" : "Automática"}
                    </div>
                  </td>
                  <td style={celda}>{textoModelo(e)}</td>
                  <td style={{ ...celda, maxWidth: 260 }}>{e.motivo}</td>
                  <td style={{ ...celda, whiteSpace: "nowrap" }}>
                    {edita && (
                      <>
                        <Boton
                          variante="secundario"
                          disabled={ocupado}
                          onClick={() =>
                            setDecision({
                              equivalencia: e,
                              accion: "APROBAR",
                              modelo: e.modelo_equipo_id ?? e.candidatos[0] ?? "",
                              motivo: "",
                            })
                          }
                        >
                          {e.estado === "APROBADA" ? "Corregir" : "Aprobar"}
                        </Boton>{" "}
                        {e.estado !== "DESCARTADA" && (
                          <Boton
                            variante="secundario"
                            disabled={ocupado}
                            onClick={() => setDecision({ equivalencia: e, accion: "DESCARTAR", modelo: "", motivo: "" })}
                          >
                            Descartar
                          </Boton>
                        )}{" "}
                      </>
                    )}
                    <Boton
                      variante="secundario"
                      disabled={ocupado}
                      onClick={() =>
                        void api
                          .historialEquivalencia(e.clave_origen)
                          .then((versiones) => setHistorial({ clave: e.clave_origen, versiones }))
                          .catch((causa: unknown) => setError(mensajeDe(causa)))
                      }
                    >
                      Historial
                    </Boton>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {visibles.length === 0 && <p style={nota}>Ninguna equivalencia coincide con los filtros.</p>}
        </div>
      )}
      {decision && (
        <FormularioModal
          titulo={`${decision.accion === "APROBAR" ? "Asociar" : "Descartar"} ${decision.equivalencia.clave_origen}`}
          textoConfirmar={decision.accion === "APROBAR" ? "Guardar" : "Descartar"}
          listo={
            (decision.accion === "DESCARTAR" || decision.modelo !== "") &&
            (!exigeMotivo(decision.equivalencia, decision.accion) || decision.motivo.trim() !== "")
          }
          onCerrar={() => setDecision(null)}
          onConfirmar={async () => {
            const guardada = await api.decidirEquivalencia(actor.id, decision.equivalencia.clave_origen, {
              accion: decision.accion,
              modelo_equipo_id: decision.accion === "APROBAR" ? decision.modelo : null,
              motivo: decision.motivo.trim() || null,
            });
            setDecision(null);
            setAviso(
              guardada.estado === "APROBADA"
                ? `${guardada.clave_origen} quedó vinculado a ${guardada.modelo_equipo_id}.`
                : `${guardada.clave_origen} quedó descartado.`,
            );
            cargar();
          }}
        >
          <p style={nota}>{decision.equivalencia.denominacion_original}</p>
          {decision.accion === "APROBAR" && (
            <Campo etiqueta="Modelo técnico">
              <select
                value={decision.modelo}
                onChange={(e) => setDecision({ ...decision, modelo: e.target.value })}
                style={estiloInput}
              >
                <option value="">Elegir…</option>
                {modelosParaAprobar(decision.equivalencia, modelos).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.id} · {m.nombre}
                    {decision.equivalencia.candidatos.includes(m.id) ? " (propuesto)" : ""}
                  </option>
                ))}
              </select>
            </Campo>
          )}
          <Campo
            etiqueta={
              exigeMotivo(decision.equivalencia, decision.accion) ? "Motivo (obligatorio)" : "Motivo (opcional)"
            }
          >
            <input
              value={decision.motivo}
              onChange={(e) => setDecision({ ...decision, motivo: e.target.value })}
              style={estiloInput}
            />
          </Campo>
          <p style={nota}>
            Si el modelo no existe, darlo de alta en «Modelos de equipo» y volver a proponer. Las Órdenes ya
            creadas no cambian.
          </p>
        </FormularioModal>
      )}
      {historial && (
        <FormularioModal
          titulo={`Historial de ${historial.clave}`}
          textoConfirmar="Cerrar"
          listo
          onCerrar={() => setHistorial(null)}
          onConfirmar={async () => setHistorial(null)}
        >
          <ol style={{ margin: 0, paddingLeft: "1.1rem", fontSize: "0.85rem" }}>
            {historial.versiones.map((v) => (
              <li key={v.id} style={{ marginBottom: "0.3rem" }}>
                {new Date(v.registrada_en).toLocaleString("es-AR")} · {TEXTO_ESTADO[v.estado]} ·{" "}
                {v.modelo_equipo_id ?? "sin modelo"} · {v.metodo === "MANUAL" ? "manual" : "automática"} (
                {v.usuario_id}){v.vigente ? " · vigente" : ""}
                {v.motivo && <div style={{ color: colores.suave }}>{v.motivo}</div>}
              </li>
            ))}
          </ol>
        </FormularioModal>
      )}
    </section>
  );
}
