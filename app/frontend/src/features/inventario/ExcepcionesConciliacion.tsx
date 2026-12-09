/**
 * Lo que una conciliación no ajusta (P-40): un grupo desplegable por motivo
 * y una tabla compacta, con una sola entrada por producto o SKU. En el
 * historial es lo mismo, sin acciones.
 */

import { useState } from "react";

import * as api from "../../api/conciliaciones";
import type { ExcepcionPlan } from "../../api/conciliaciones";
import { ApiError } from "../../api/client";
import { obtenerInsumo } from "../../api/inventario";
import { Boton, Campo, Panel, colores, estiloInput } from "../../components/ui";
import type { ReservaVigente } from "../../types/api";
import { cantidadTexto, describirExcepcion, diferenciaTexto } from "./conciliacion";
import {
  type GrupoExcepcion,
  type LineaVista,
  agruparPorMotivo,
  claveSku,
  contarPendientes,
  excepcionesSinLinea,
  mensajeDelMotivo,
  plural,
  textoContado,
  textoIdentidades,
} from "./presentacionConciliacion";
import { BotonFecha, ID_PENDIENTES } from "./ResumenConciliacion";

const celda = { padding: "0.3rem 0.7rem 0.3rem 0", verticalAlign: "top", textAlign: "left" } as const;
const derecha = { ...celda, textAlign: "right", whiteSpace: "nowrap" } as const;
const suave = { margin: 0, fontSize: "0.8rem", color: colores.suave } as const;

export interface AccionesExcepcion {
  usuarioId: string;
  /** Se excluyó un SKU: la vista previa quedó desactualizada. */
  onExclusion: () => void;
}

export function PendientesPorMotivo({
  lineas,
  excepciones = [],
  acciones,
}: {
  lineas: readonly LineaVista[];
  /** Las del plan, por su sugerencia; el historial no las guarda. */
  excepciones?: readonly ExcepcionPlan[];
  /** Solo en la vista previa. */
  acciones?: AccionesExcepcion;
}) {
  const p = contarPendientes(lineas);
  const sueltas = excepcionesSinLinea(lineas, excepciones);
  if (p.identidades === 0 && sueltas.length === 0) return null;
  return (
    <div id={ID_PENDIENTES} tabIndex={-1} style={{ outline: "none" }}>
      <Panel titulo={p.identidades ? `Excepciones: ${textoIdentidades(p)}` : "Excepciones"}>
        <p style={{ ...suave, marginBottom: "0.6rem" }}>
          {acciones
            ? "No se ajustan ni impiden aplicar: quedan en el historial para resolverlos después. "
            : "No se ajustaron. "}
          {(p.lineas !== p.identidades || p.motivos !== p.identidades) &&
            `En total son ${plural(p.lineas, "línea", "líneas")} y ${plural(p.motivos, "motivo", "motivos")}, porque un producto o SKU puede figurar en varias filas o tener más de un motivo.`}
        </p>
        <div style={{ display: "grid", gap: "0.4rem", gridTemplateColumns: "minmax(0, 1fr)" }}>
          {agruparPorMotivo(lineas).map((g) => (
            <Grupo
              key={g.codigo}
              grupo={g}
              sugerencia={excepciones.find((e) => e.codigo === g.codigo)?.sugerencia}
              acciones={acciones}
            />
          ))}
        </div>
        {sueltas.map((e, i) => (
          <p key={i} style={{ margin: "0.4rem 0 0", fontSize: "0.85rem" }}>
            <strong>{describirExcepcion(e.codigo).titulo}:</strong> {e.mensaje} {e.sugerencia}
          </p>
        ))}
      </Panel>
    </div>
  );
}

function Grupo({
  grupo,
  sugerencia,
  acciones,
}: {
  grupo: GrupoExcepcion;
  sugerencia?: string;
  acciones?: AccionesExcepcion;
}) {
  const d = describirExcepcion(grupo.codigo);
  return (
    <details style={{ border: `1px solid ${colores.borde}`, borderRadius: 8, padding: "0.5rem 0.8rem", fontSize: "0.85rem" }}>
      <summary style={{ cursor: "pointer" }}>
        <strong>{d.titulo}</strong> <span style={{ color: colores.alerta }}>· {textoIdentidades(grupo)}</span>
      </summary>
      {d.explicacion && <p style={{ margin: "0.4rem 0 0" }}>{d.explicacion}</p>}
      {sugerencia && (
        <p style={{ margin: "0.2rem 0 0", color: colores.suave }}>
          <strong>Qué hacer:</strong> {sugerencia}
        </p>
      )}
      {acciones && (d.resolver || d.fecha) && (
        <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.4rem", flexWrap: "wrap" }}>
          {d.resolver && (
            <a href={d.resolver.hash} className="rt-btn">
              {d.resolver.texto}
            </a>
          )}
          {d.fecha && <BotonFecha />}
        </div>
      )}
      <div style={{ overflow: "auto", maxHeight: "28rem", marginTop: "0.5rem" }}>
        <table style={{ width: "100%", minWidth: 620, borderCollapse: "collapse", fontSize: "0.82rem" }}>
          <thead>
            <tr style={{ color: colores.suave }}>
              <th style={celda}>Producto o SKU</th>
              <th style={derecha}>{acciones ? "Stock actual (no cambia)" : "Stock (no cambió)"}</th>
              <th style={derecha}>En el PDF</th>
              <th style={derecha}>Diferencia detectada</th>
              <th style={celda}>Acciones</th>
            </tr>
          </thead>
          <tbody>
            {grupo.items.map((l) => (
              <FilaExcepcion key={l.producto_id ?? claveSku(l.sku_archivo)} linea={l} codigo={grupo.codigo} acciones={acciones} />
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function FilaExcepcion({ linea, codigo, acciones }: { linea: LineaVista; codigo: string; acciones?: AccionesExcepcion }) {
  const d = describirExcepcion(codigo);
  const [abierta, setAbierta] = useState(false);
  const [excluyendo, setExcluyendo] = useState(false);
  const [motivo, setMotivo] = useState("");
  const [reservas, setReservas] = useState<ReservaVigente[] | null>(null);
  const [estado, setEstado] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const sku = linea.producto_codigo ?? linea.sku_archivo ?? "—";
  const otros = (linea.excepciones ?? []).filter((c) => c !== codigo);
  const operar = async (accion: () => Promise<void>) => {
    setOcupado(true);
    setEstado(null);
    try {
      await accion();
    } catch (fallo) {
      setEstado(fallo instanceof ApiError ? fallo.message : "Ocurrió un error inesperado.");
    } finally {
      setOcupado(false);
    }
  };
  return (
    <>
      <tr style={{ borderTop: `1px solid ${colores.borde}` }}>
        <td style={celda}>
          <div>{linea.producto_nombre ?? linea.nombre_archivo ?? "—"}</div>
          <code style={{ color: colores.suave }}>{sku}</code>
          {otros.length > 0 && (
            <div style={{ color: colores.alerta, fontSize: "0.78rem" }}>
              También: {otros.map((c) => describirExcepcion(c).titulo).join("; ")}
            </div>
          )}
        </td>
        <td style={derecha}>{linea.producto_id === null ? "Sin producto" : cantidadTexto(linea.fisico_antes)}</td>
        <td style={derecha}>{textoContado(linea)}</td>
        <td style={{ ...derecha, color: colores.suave }}>
          {linea.producto_id === null ? "—" : diferenciaTexto(linea.diferencia)}
        </td>
        <td style={{ ...derecha, whiteSpace: "normal" }}>
          <div style={{ display: "flex", gap: "0.35rem", justifyContent: "flex-end", flexWrap: "wrap" }}>
            {acciones && d.reservas && linea.producto_id && reservas === null && (
              <Boton
                variante="secundario"
                disabled={ocupado}
                onClick={() =>
                  void operar(async () => setReservas((await obtenerInsumo(linea.producto_id as string)).reservas))
                }
              >
                Ver las reservas
              </Boton>
            )}
            {acciones && d.excluible && linea.sku_archivo && !excluyendo && (
              <Boton variante="secundario" onClick={() => setExcluyendo(true)}>
                Es un servicio: excluir…
              </Boton>
            )}
            <button
              type="button"
              className="rt-btn"
              aria-expanded={abierta}
              aria-label={`Detalle de ${sku}`}
              onClick={() => setAbierta(!abierta)}
            >
              {abierta ? "Ocultar" : "Detalle"}
            </button>
          </div>
        </td>
      </tr>
      {(abierta || excluyendo || reservas !== null || estado) && (
        <tr>
          <td colSpan={5} style={{ padding: "0.3rem 0.6rem 0.6rem", background: colores.fondo }}>
            {abierta && <DetalleExcepcion linea={linea} />}
            {reservas !== null &&
              (reservas.length === 0 ? (
                <p style={suave}>No tiene reservas vigentes ahora: recalculá la vista previa.</p>
              ) : (
                <ul style={{ margin: "0.3rem 0 0", paddingLeft: "1.1rem" }}>
                  {reservas.map((r) => (
                    <li key={r.movimiento_id}>
                      <a href={`#/ordenes/${encodeURIComponent(r.orden_id)}`}>{r.orden_id}</a> · {r.detalle_id} ·{" "}
                      {cantidadTexto(r.cantidad)} reservada(s)
                    </li>
                  ))}
                </ul>
              ))}
            {acciones && excluyendo && (
              <div style={{ marginTop: "0.4rem", maxWidth: 480 }}>
                <p style={{ ...suave, marginBottom: "0.3rem" }}>
                  Solo para servicios: el SKU queda en el registro de exclusiones
                  (auditado) y no se concilia. Un producto se da de alta en Productos.
                </p>
                <Campo etiqueta={`Motivo de la exclusión de ${linea.sku_archivo}`}>
                  <input value={motivo} maxLength={500} onChange={(e) => setMotivo(e.target.value)} style={estiloInput} />
                </Campo>
                <div style={{ display: "flex", gap: "0.5rem" }}>
                  <Boton
                    disabled={ocupado || !motivo.trim()}
                    onClick={() =>
                      void operar(async () => {
                        await api.crearExclusion(acciones.usuarioId, linea.sku_archivo as string, motivo.trim());
                        setEstado(`${linea.sku_archivo} quedó excluido. Recalculá la vista previa.`);
                        setExcluyendo(false);
                        acciones.onExclusion();
                      })
                    }
                  >
                    Excluir el SKU
                  </Boton>
                  <Boton variante="secundario" onClick={() => setExcluyendo(false)}>
                    Cancelar
                  </Boton>
                </div>
              </div>
            )}
            {estado && (
              <p role="status" style={{ margin: "0.4rem 0 0" }}>
                {estado}
              </p>
            )}
          </td>
        </tr>
      )}
    </>
  );
}

/** Todos los motivos y las filas del PDF de una excepción. */
export function DetalleExcepcion({ linea }: { linea: LineaVista }) {
  const filas = linea.filasPdf.length > 0 ? linea.filasPdf : linea.presente_en_archivo ? [linea] : [];
  return (
    <ul style={{ margin: 0, paddingLeft: "1.1rem" }}>
      {(linea.excepciones ?? []).map((c) => (
        <li key={c}>
          <strong>{describirExcepcion(c).titulo}:</strong> {mensajeDelMotivo(linea, c) ?? "sin más detalle."}
        </li>
      ))}
      {filas.map((f) => (
        <li key={f.numero} style={{ color: colores.suave }}>
          Fila {f.fila_archivo} del PDF: «{f.sku_archivo}» {f.nombre_archivo ?? ""} ({f.categoria_archivo ?? "—"}),
          cantidad {cantidadTexto(f.contada)}
        </li>
      ))}
    </ul>
  );
}
