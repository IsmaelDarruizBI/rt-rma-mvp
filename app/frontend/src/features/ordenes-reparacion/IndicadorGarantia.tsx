/**
 * REQ024 (P-53, DEC-AJ-100): el indicador informativo «Es una garantía».
 * REQ025 (P-54, DEC-AJ-101): la nota de la reclasificación. La acción de
 * reclasificar está en `ReclasificarOrden`, arriba del detalle.
 *
 * Los formularios aparecen solo si el backend ofrece la acción en
 * `acciones_custodia`; el servidor valida igual cada comando.
 */

import { useState } from "react";

import * as api from "../../api/ordenes";
import { Boton, Campo, colores, estiloInput, fechaCorta } from "../../components/ui";
import type { Accion, Orden, Usuario } from "../../types/api";
import { nombreDeUsuario } from "./DetalleOrden";
import { puedeEjecutar } from "./permisos";
import { textoIndicadorGarantia } from "./reglasGarantiaPin";

interface Props {
  orden: Orden;
  actor: Usuario | null;
  usuarios: Usuario[];
  ocupado: boolean;
  ejecutarComando: (comando: () => Promise<Orden>) => Promise<boolean>;
}

const caja = {
  margin: "0.5rem 0",
  padding: "0.6rem 0.8rem",
  border: `1px solid ${colores.borde}`,
  borderRadius: 6,
  maxWidth: 480,
  fontSize: "0.85rem",
} as const;

export function IndicadorGarantia({
  orden,
  actor,
  usuarios,
  ocupado,
  ejecutarComando,
  marcar,
}: Props & {
  /** MARCAR_INDICADOR_GARANTIA de `acciones_custodia`: la busca
   * «CustodiaOrden», que monta este formulario (VAL-36). */
  marcar: Accion | undefined;
}) {
  const [motivo, setMotivo] = useState("");
  const [abierto, setAbierto] = useState(false);
  const reclasificaciones = orden.reclasificaciones ?? [];
  const esGarantia = Boolean(orden.es_garantia);
  const cerrar = () => {
    setAbierto(false);
    setMotivo("");
  };

  return (
    <div style={{ margin: "0.3rem 0" }}>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(6.5rem, min(32%, 11rem)) minmax(0, 1fr)",
          gap: "0.5rem",
          padding: "0.2rem 0",
          fontSize: "0.85rem",
        }}
      >
        <span style={{ color: colores.suave }}>Es una garantía</span>
        <span>{textoIndicadorGarantia(orden)}</span>
      </div>
      {reclasificaciones.map((r) => (
        <p key={r.id} role="status" style={{ ...caja, maxWidth: "none", margin: "0.3rem 0" }}>
          Reclasificada de Garantía RMA a cliente externo el {fechaCorta(r.fecha)} por{" "}
          {nombreDeUsuario(usuarios, r.usuario_id)}
          {r.motivo ? ` · Motivo: ${r.motivo.replace(/[.\s]+$/, "")}` : ""}.{" "}
          {r.detalles_cancelados.length > 0
            ? `Trabajos de garantía cancelados: ${r.detalles_cancelados.join(", ")}.`
            : "No había trabajos de garantía pendientes."}{" "}
          Orden original: {orden.orden_origen_id ?? "—"}.
        </p>
      ))}

      {marcar && actor && puedeEjecutar(marcar, actor) && !abierto && (
        <Boton variante="secundario" disabled={ocupado} onClick={() => setAbierto(true)}>
          {esGarantia ? "Desmarcar «Es una garantía»" : "Marcar «Es una garantía»"}
        </Boton>
      )}

      {abierto && actor && (
        <div style={caja}>
          <p style={{ margin: "0 0 0.4rem" }}>
            {esGarantia
              ? "Se quita la marca «Es una garantía»."
              : "Se marca la Orden como «Es una garantía»."}{" "}
            Es solo informativo: no cambia el origen, los precios, el cobro, las autorizaciones
            ni la garantía. Queda en el historial.
          </p>
          <Campo etiqueta="Motivo (opcional)">
            <input
              value={motivo}
              maxLength={500}
              onChange={(e) => setMotivo(e.target.value)}
              style={estiloInput}
            />
          </Campo>
          <div style={{ display: "flex", gap: "0.4rem" }}>
            <Boton
              disabled={ocupado}
              onClick={() =>
                void ejecutarComando(() =>
                  api.marcarIndicadorGarantia(orden.id, actor.id, !esGarantia, motivo.trim() || null),
                ).then((ok) => ok && cerrar())
              }
            >
              Guardar
            </Boton>
            <Boton variante="secundario" disabled={ocupado} onClick={cerrar}>
              Cancelar
            </Boton>
          </div>
        </div>
      )}

    </div>
  );
}

/**
 * REQ025 (P-54, DEC-AJ-101; D1 del PO, 29/12/2026): reclasificar una
 * Garantía RMA como cliente externo, la misma Orden, después de la revisión
 * técnica y antes de que empiece la ejecución. Va arriba del detalle, visible
 * para quien tiene el permiso, solo cuando el backend ofrece la acción.
 */
export function ReclasificarOrden({
  orden,
  actor,
  ocupado,
  ejecutarComando,
}: Omit<Props, "usuarios">) {
  const accion = orden.accion_reclasificacion ?? null;
  const [abierto, setAbierto] = useState(false);
  const [motivo, setMotivo] = useState("");
  if (!accion || !actor || !puedeEjecutar(accion, actor)) return null;
  const cerrar = () => {
    setAbierto(false);
    setMotivo("");
  };
  if (!abierto) {
    return (
      <div
        role="note"
        style={{
          ...caja,
          maxWidth: "none",
          display: "flex",
          gap: "0.6rem",
          alignItems: "center",
          flexWrap: "wrap",
          borderColor: colores.alerta,
        }}
      >
        <span style={{ flex: "1 1 18rem" }}>
          Garantía RMA con la revisión técnica registrada. Si la garantía no cubre la falla, la
          Orden puede seguir como cliente externo.
        </span>
        <Boton variante="secundario" disabled={ocupado} onClick={() => setAbierto(true)}>
          Reclasificar como cliente externo
        </Boton>
      </div>
    );
  }
  return (
    <div style={{ ...caja, maxWidth: "none", borderColor: colores.alerta }}>
      <p style={{ margin: "0 0 0.4rem" }}>
        <strong>Reclasificar como cliente externo.</strong> La revisión técnica concluyó que el
        problema no está cubierto por la garantía. Es la misma Orden ({orden.id}) y conserva la
        referencia a la Orden original ({orden.orden_origen_id ?? "—"}).
      </p>
      <ul style={{ margin: "0 0 0.4rem", paddingLeft: "1.1rem" }}>
        <li>Se cancelan los trabajos de garantía pendientes.</li>
        <li>
          Después se agregan los trabajos cobrables, como en cualquier Orden de cliente externo
          (autorización automática; el precio puede quedar pendiente).
        </li>
        <li>«Es una garantía» queda desmarcada; el historial conserva el valor anterior.</li>
        <li>La garantía de la Orden pasa a definirse según el check-in.</li>
        <li>Los documentos emitidos no cambian; se pueden emitir versiones nuevas.</li>
      </ul>
      <Campo etiqueta="Motivo (opcional)">
        <input
          value={motivo}
          maxLength={500}
          onChange={(e) => setMotivo(e.target.value)}
          style={estiloInput}
        />
      </Campo>
      <div style={{ display: "flex", gap: "0.4rem" }}>
        <Boton
          disabled={ocupado}
          onClick={() =>
            void ejecutarComando(() =>
              api.reclasificarOrden(orden.id, actor.id, motivo.trim() || null),
            ).then((ok) => ok && cerrar())
          }
        >
          Reclasificar
        </Boton>
        <Boton variante="secundario" disabled={ocupado} onClick={cerrar}>
          Cancelar
        </Boton>
      </div>
    </div>
  );
}
