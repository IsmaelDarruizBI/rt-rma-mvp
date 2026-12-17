/**
 * Reportes: pestañas «Operativo» (dashboard REQ022, DEC-AJ-95) y
 * «Detalle» (el reporte operativo de la macroiteración V1.4, sin cambios).
 *
 * Reporte operativo, primera versión (macroiteración V1.4, módulo K).
 *
 * Solo métricas calculables con el modelo existente: Órdenes por estado y
 * origen, trabajos por técnico, tiempos por estación, pendientes por
 * antigüedad, reprocesos y garantías, consumo de insumos y cobros. No
 * define umbrales («demorada») ni políticas: informa días abierta y días
 * sin movimiento. Solo lectura.
 */

import { useEffect, useState } from "react";

import { obtenerReporteOperativo } from "../../api/consultas";
import { type ReclamoGarantia, listarReclamos } from "../../api/reclamos";
import { puede } from "../../lib/roles";
import type { Usuario } from "../../types/api";
import type { ReporteOperativo } from "../../api/consultas";
import { colores, fechaCorta, importe } from "../../components/ui";
import { SOLICITANTE } from "../ordenes-reparacion/cancelacion";
import { ESTADO_WORKFLOW, ORIGEN } from "../ordenes-reparacion/etiquetas";
import { DashboardOperativo } from "./dashboard/DashboardOperativo";

function Tabla({
  titulo,
  columnas,
  filas,
}: {
  titulo: string;
  columnas: string[];
  filas: (string | number)[][];
}) {
  return (
    <section style={{ marginBottom: "1.2rem" }}>
      <h3 style={{ margin: "0 0 0.4rem", fontSize: "0.95rem" }}>{titulo}</h3>
      {filas.length === 0 ? (
        <p style={{ margin: 0, fontSize: "0.85rem", color: colores.suave }}>
          Sin datos.
        </p>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table style={{ borderCollapse: "collapse", fontSize: "0.85rem" }}>
            <thead>
              <tr>
                {columnas.map((columna) => (
                  <th
                    key={columna}
                    style={{
                      textAlign: "left",
                      padding: "0.25rem 0.6rem",
                      borderBottom: `1px solid ${colores.borde}`,
                    }}
                  >
                    {columna}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filas.map((fila, i) => (
                <tr key={i}>
                  {fila.map((celda, j) => (
                    <td key={j} style={{ padding: "0.25rem 0.6rem" }}>
                      {celda}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

type PestanaReportes = "operativo" | "detalle";

const PESTANAS_REPORTES: [PestanaReportes, string][] = [
  ["operativo", "Operativo"],
  ["detalle", "Detalle"],
];

export function ReportesPanel({ actor }: { actor?: Usuario | null }) {
  const [pestana, setPestana] = useState<PestanaReportes>("operativo");
  return (
    <div>
      <nav className="rd-pestanas" role="tablist" aria-label="Reportes">
        {PESTANAS_REPORTES.map(([valor, texto]) => (
          <button
            key={valor}
            type="button"
            role="tab"
            id={`reportes-pestana-${valor}`}
            aria-selected={pestana === valor}
            aria-controls={`reportes-panel-${valor}`}
            onClick={() => setPestana(valor)}
          >
            {texto}
          </button>
        ))}
      </nav>
      <div role="tabpanel" id={`reportes-panel-${pestana}`} aria-labelledby={`reportes-pestana-${pestana}`}>
        {pestana === "operativo" ? <DashboardOperativo actor={actor} /> : <ReportesDetalle actor={actor} />}
      </div>
    </div>
  );
}

/** Pestaña «Detalle»: los reportes que ya existían (cobros, insumos, técnicos…). */
function ReportesDetalle({ actor }: { actor?: Usuario | null }) {
  const [reporte, setReporte] = useState<ReporteOperativo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reclamos, setReclamos] = useState<ReclamoGarantia[] | null>(null);
  const verReclamos = puede(actor ?? null, "RECLAMOS_CONSULTAR", [
    "RECEPCION",
    "COORDINADOR_RMA",
    "ADMINISTRADOR",
  ]);

  useEffect(() => {
    if (!verReclamos) return;
    listarReclamos()
      .then(setReclamos)
      .catch(() => setReclamos([]));
  }, [verReclamos]);

  useEffect(() => {
    obtenerReporteOperativo()
      .then(setReporte)
      .catch((causa: unknown) =>
        setError(causa instanceof Error ? causa.message : String(causa)),
      );
  }, []);

  if (error) return <p role="alert">{error}</p>;
  if (!reporte) return <p>Cargando el reporte…</p>;

  const pares = (
    registro: Record<string, number | string>,
    nombres: Record<string, string> = {},
  ) =>
    Object.entries(registro).map(([clave, valor]) => [
      nombres[clave] ?? clave,
      valor,
    ]);

  return (
    <div>
      <p style={{ margin: "0 0 1rem", fontSize: "0.8rem", color: colores.suave }}>
        Calculado con los datos registrados. Primera versión: sin umbrales de
        demora ni proyecciones.
      </p>
      <Tabla
        titulo="Órdenes por estado"
        columnas={["Estado", "Órdenes"]}
        filas={pares(reporte.ordenes_por_estado, ESTADO_WORKFLOW)}
      />
      <Tabla
        titulo="Órdenes por origen"
        columnas={["Origen", "Órdenes"]}
        filas={pares(reporte.ordenes_por_origen, ORIGEN)}
      />
      <Tabla
        titulo="Trabajos por técnico"
        columnas={["Técnico", "Completadas", "Interrumpidas", "Puntaje"]}
        filas={reporte.trabajos_por_tecnico.map((t) => [
          t.usuario_id,
          t.completadas,
          t.interrumpidas,
          t.puntaje,
        ])}
      />
      <Tabla
        titulo="Tiempos de ejecución por estación"
        columnas={["Estación", "Ejecuciones", "Horas totales", "Horas promedio"]}
        filas={reporte.tiempos_por_estacion.map((e) => [
          e.estacion_id,
          e.ejecuciones,
          e.horas_totales,
          e.horas_promedio,
        ])}
      />
      <Tabla
        titulo="Órdenes abiertas, de la más antigua a la más nueva"
        columnas={["Orden", "Estado", "Origen", "Días abierta", "Días sin movimiento"]}
        filas={reporte.pendientes.map((p) => [
          p.orden_id,
          ESTADO_WORKFLOW[p.estado_workflow] ?? p.estado_workflow,
          ORIGEN[p.origen] ?? p.origen,
          p.dias_abierta,
          p.dias_sin_movimiento,
        ])}
      />
      <Tabla
        titulo="Reprocesos y garantías"
        columnas={["Indicador", "Cantidad"]}
        filas={pares(reporte.reprocesos, {
          controles_rechazados: "Controles rechazados",
          redefiniciones: "Redefiniciones",
          descartes_tecnicos: "Descartes técnicos",
          garantias_rma: "Órdenes de garantía RMA",
          excepciones_de_garantia: "Excepciones de garantía vencida",
        })}
      />
      <Tabla
        titulo="Cancelaciones"
        columnas={["Indicador", "Cantidad"]}
        filas={pares(reporte.cancelaciones ?? {}, {
          ordenes_pedidas_por_el_cliente: "Órdenes anuladas a pedido del cliente",
          ordenes_internas: "Órdenes anuladas internamente",
          ordenes_sin_clasificar: "Órdenes anuladas sin clasificar (no se informó quién la pidió)",
          trabajos_cancelados_por_el_cliente: "Trabajos rechazados o desistidos por el cliente",
        })}
      />
      <Tabla
        titulo="Órdenes anuladas, de la más nueva a la más antigua"
        columnas={["Orden", "Fecha", "Pedida por", "Motivo", "Registró", "Situación"]}
        filas={(reporte.ordenes_anuladas ?? []).map((a) => [
          a.orden_id,
          fechaCorta(a.fecha),
          a.solicitada_por ? SOLICITANTE[a.solicitada_por] : "Sin clasificar",
          a.motivo,
          a.usuario_id ?? "—",
          a.cerrada ? "Cerrada" : "Falta devolver",
        ])}
      />
      <Tabla
        titulo="Consumo de insumos"
        columnas={["Insumo", "Cantidad consumida"]}
        filas={reporte.consumo_insumos.map((c) => [c.insumo_id, c.cantidad])}
      />
      <Tabla
        titulo="Cobros y saldos"
        columnas={["Concepto", "Importe"]}
        filas={[
          ["Cobrado", importe(reporte.cobros.cobrado)],
          ["Devuelto", importe(reporte.cobros.devuelto)],
          [
            Number(reporte.cobros.ordenes_abiertas_con_precios_pendientes ?? "0") > 0
              ? `Saldo pendiente parcial (Órdenes abiertas; ${reporte.cobros.ordenes_abiertas_con_precios_pendientes} con precios pendientes de definición)`
              : "Saldo pendiente (Órdenes abiertas)",
            importe(reporte.cobros.saldo_pendiente_ordenes_abiertas),
          ],
          [
            "Crédito a favor por devolver",
            importe(reporte.cobros.credito_a_favor_pendiente),
          ],
        ]}
      />
      {reclamos && (
        <section style={{ marginTop: "1.2rem" }}>
          <h3 style={{ margin: "0 0 0.4rem" }}>
            Reclamos de garantía rechazados
          </h3>
          {reclamos.length === 0 ? (
            <p style={{ margin: 0, fontSize: "0.85rem", color: colores.suave }}>
              No hay reclamos rechazados.
            </p>
          ) : (
            <ul style={{ margin: 0, paddingLeft: "1.1rem", fontSize: "0.85rem" }}>
              {reclamos.map((r) => (
                <li key={r.id}>
                  {r.id} · {new Date(r.fecha).toLocaleString("es-AR")} · Orden{" "}
                  {r.orden_origen_id} ({r.detalles_reclamados.join(", ")}) ·{" "}
                  {r.equipo.marca} {r.equipo.modelo} · {r.usuario_id}
                  {r.orden_continuacion_id
                    ? ` · continuado en ${r.orden_continuacion_id}`
                    : " · sin continuar"}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
