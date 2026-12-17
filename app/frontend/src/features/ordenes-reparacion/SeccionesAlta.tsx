/**
 * REQ007 (DEC-AJ-83): las secciones que el alta en una sola pantalla suma
 * a «Nueva Orden»: reparaciones (precio de la configuración, editable con
 * motivo), check-in, la garantía de la Orden y el total estimado.
 * REQ015/REQ007.3 (DEC-AJ-93/94): check-in OK o NO OK con su causa; la
 * garantía es de la Orden (sin check-in, «a definir según check-in»). El estado vive en
 * el formulario; la lógica, en `altaUnaPantalla.ts`.
 *
 * REQ007.2: el PIN de desbloqueo (REQ002) va con los datos del equipo,
 * después del color (`PinDelAlta`). REQ007.4 (D-8): sin seña; el resumen
 * muestra solo el total estimado de las reparaciones.
 *
 * P-50 (REQ007.6): una reparación sin precio para el modelo no impide crear
 * la Orden: se ve «Precio pendiente de definición» y el total es parcial (o
 * «Pendiente de definición» si no hay ningún precio definido).
 */

import { Boton, Campo, colores, estiloInput, importe } from "../../components/ui";
import type { TipoReparacion } from "../../types/api";
import {
  GARANTIA_MAXIMA,
  type CheckinDelAlta,
  type GarantiaOrdenEnAlta,
  type ParametrosGarantiaAlta,
  type TrabajoEnAlta,
  cambiaGarantiaOrden,
  cambiaPrecio,
  esOtros,
  garantiaSugeridaDelAlta,
  precioConfigurado,
  resumenEconomico,
  trabajoNuevo,
} from "./altaUnaPantalla";
import { CAUSAS_NO_OK, GARANTIA_A_DEFINIR } from "./garantiaOrden";
import { opcionDeTipo } from "./PrecioTrabajo";
import {
  PRECIO_PENDIENTE,
  TOTAL_PENDIENTE,
  presentacionTotal,
} from "./precioModelo";
import { ATRIBUTOS_CAMPO_PIN } from "./reglasPin";

const estiloSubtitulo = {
  margin: "0.9rem 0 0.4rem",
  fontSize: "0.85rem",
  fontWeight: 600,
} as const;
const estiloAyuda = { margin: "0 0 0.5rem", fontSize: "0.78rem", color: colores.suave } as const;

/**
 * REQ002.1 (D-9) y REQ007.2: el PIN o patrón de desbloqueo en el alta, a
 * continuación del color. Campo de texto visible (no contraseña), sin
 * autocompletar; se guarda aparte, ya creada la Orden. Solo con
 * PIN_DESBLOQUEO_GESTIONAR (lo decide el formulario).
 */
export function PinDelAlta({ pin, onPin }: { pin: string; onPin: (pin: string) => void }) {
  return (
    <Campo etiqueta="PIN o patrón de desbloqueo (opcional)">
      <input
        {...ATRIBUTOS_CAMPO_PIN}
        maxLength={64}
        value={pin}
        onChange={(e) => onPin(e.target.value)}
        style={estiloInput}
      />
      <span style={{ display: "block", ...estiloAyuda, margin: "0.2rem 0 0" }}>
        Se guarda cifrado y no figura en ningún documento. Se elimina al
        entregar o devolver el equipo.
      </span>
    </Campo>
  );
}

export function SeccionesAlta({
  tipos,
  ofrecidos,
  modeloId,
  trabajos,
  checkin,
  observacionesCheckin,
  garantia,
  parametrosGarantia,
  onTrabajos,
  onCheckin,
  onObservacionesCheckin,
  onGarantia,
  puedePrecioManual = false,
}: {
  tipos: TipoReparacion[];
  /** Los Tipos compatibles con el equipo elegido (y «Otros»). */
  ofrecidos: TipoReparacion[];
  modeloId: string | null;
  trabajos: TrabajoEnAlta[];
  checkin: CheckinDelAlta;
  observacionesCheckin: string;
  onTrabajos: (trabajos: TrabajoEnAlta[]) => void;
  onCheckin: (checkin: CheckinDelAlta) => void;
  onObservacionesCheckin: (texto: string) => void;
  garantia: GarantiaOrdenEnAlta;
  /** `null`: todavía no se leyeron (la garantía se ve «a definir»). */
  parametrosGarantia: ParametrosGarantiaAlta | null;
  onGarantia: (garantia: GarantiaOrdenEnAlta) => void;
  /** PRECIO_MANUAL: sin precio configurado puede cargar uno, con motivo. */
  puedePrecioManual?: boolean;
}) {
  const cambiar = (clave: number, cambios: Partial<TrabajoEnAlta>) =>
    onTrabajos(trabajos.map((t) => (t.clave === clave ? { ...t, ...cambios } : t)));
  const resumen = resumenEconomico(trabajos, tipos, modeloId);
  const total = presentacionTotal(
    resumen.total,
    resumen.definidos,
    resumen.pendientes,
    "Total estimado",
  );
  const sugerida = garantiaSugeridaDelAlta(checkin, parametrosGarantia);

  return (
    <div>
      <h4 style={estiloSubtitulo}>Reparaciones</h4>
      <p style={estiloAyuda}>
        Opcional: sin reparaciones, la Orden queda para el diagnóstico técnico.
        El precio es el de la configuración; si se cambia, se indica el
        motivo. La garantía es de la Orden (más abajo).
      </p>
      {trabajos.map((trabajo, indice) => {
        const tipo = tipos.find((t) => t.id === trabajo.tipoId);
        const configurado = precioConfigurado(tipo, modeloId);
        // P-50: sin precio para el modelo queda pendiente; solo quien tiene
        // PRECIO_MANUAL carga uno ahora.
        const sinPrecio = !esOtros(trabajo) && configurado === null;
        return (
          <div
            key={trabajo.clave}
            data-testid="trabajo-alta"
            style={{
              border: `1px solid ${colores.borde}`,
              borderRadius: 6,
              padding: "0.6rem",
              marginBottom: "0.6rem",
            }}
          >
            <Campo etiqueta={`Reparación ${indice + 1}`}>
              <select
                value={trabajo.tipoId}
                onChange={(e) =>
                  cambiar(trabajo.clave, {
                    tipoId: e.target.value,
                    precio: "",
                    motivoPrecio: "",
                  })
                }
                style={estiloInput}
              >
                <option value="">Seleccioná una reparación...</option>
                {ofrecidos.map((t) => (
                  <option key={t.id} value={t.id}>
                    {opcionDeTipo(t, modeloId)}
                  </option>
                ))}
              </select>
            </Campo>
            {trabajo.tipoId && esOtros(trabajo) && (
              <Campo etiqueta="Descripción del trabajo">
                <input
                  value={trabajo.descripcion}
                  onChange={(e) => cambiar(trabajo.clave, { descripcion: e.target.value })}
                  style={estiloInput}
                />
              </Campo>
            )}
            {trabajo.tipoId && (
              <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
                <Campo etiqueta="Precio">
                  <input
                    inputMode="decimal"
                    value={trabajo.precio}
                    placeholder={esOtros(trabajo) ? PRECIO_PENDIENTE : (configurado ?? PRECIO_PENDIENTE)}
                    disabled={sinPrecio && !puedePrecioManual && trabajo.precio.trim() === ""}
                    onChange={(e) => cambiar(trabajo.clave, { precio: e.target.value })}
                    style={{ ...estiloInput, width: "11rem" }}
                  />
                </Campo>
              </div>
            )}
            {trabajo.tipoId && sinPrecio && trabajo.precio.trim() === "" && (
              <p data-testid="precio-pendiente-alta" style={{ ...estiloAyuda, color: colores.alerta }}>
                {PRECIO_PENDIENTE}. La Orden se crea igual; el precio se define
                después
                {puedePrecioManual
                  ? " o se puede cargar ahora un precio manual, con su motivo."
                  : " (lo carga Coordinación o Administración, o se toma de la configuración cuando exista)."}
              </p>
            )}
            {trabajo.tipoId && esOtros(trabajo) && trabajo.precio.trim() === "" && (
              <p data-testid="precio-pendiente-otros" style={{ ...estiloAyuda, color: colores.alerta }}>
                {PRECIO_PENDIENTE}. La Orden se crea igual; el precio de «Otros» se carga
                después con «Definir el precio del trabajo».
              </p>
            )}
            {(cambiaPrecio(trabajo, tipo, modeloId) ||
              (configurado === null && !esOtros(trabajo) && trabajo.precio.trim() !== "")) && (
              <Campo etiqueta="Motivo del cambio de precio">
                <input
                  value={trabajo.motivoPrecio}
                  onChange={(e) => cambiar(trabajo.clave, { motivoPrecio: e.target.value })}
                  style={estiloInput}
                />
              </Campo>
            )}
            <Boton
              variante="secundario"
              onClick={() => onTrabajos(trabajos.filter((t) => t.clave !== trabajo.clave))}
            >
              Quitar
            </Boton>
          </div>
        );
      })}
      <Boton variante="secundario" onClick={() => onTrabajos([...trabajos, trabajoNuevo("")])}>
        + Agregar reparación
      </Boton>

      <h4 style={estiloSubtitulo}>Check-in</h4>
      <p style={estiloAyuda}>
        Si el equipo funciona al recibirlo. Define la garantía de la Orden. Se
        puede registrar ahora o después, antes de entregar.
      </p>
      <div
        role="group"
        aria-label="Check-in"
        style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "0.4rem" }}
      >
        {(
          [
            ["OK", "Check-in OK"],
            ["NO_OK", "Check-in NO OK"],
            ["", "Registrar después"],
          ] as const
        ).map(([valor, texto]) => {
          const activo =
            valor === "NO_OK"
              ? checkin === "NO_OK" || checkin === "FALLA" || checkin === "NO_COMPROBABLE"
              : checkin === valor;
          return (
            <button
              key={valor}
              type="button"
              aria-pressed={activo}
              onClick={() => {
                if (valor !== "NO_OK" || !activo) onCheckin(valor);
              }}
              style={{
                padding: "0.4rem 0.8rem",
                borderRadius: 6,
                border: `1px solid ${activo ? colores.acento : colores.borde}`,
                background: activo ? colores.acento : "#fff",
                color: activo ? "#fff" : colores.texto,
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              {texto}
            </button>
          );
        })}
      </div>
      {(checkin === "NO_OK" || checkin === "FALLA" || checkin === "NO_COMPROBABLE") && (
        <div role="radiogroup" aria-label="Causa del NO OK" style={{ marginBottom: "0.4rem" }}>
          <div style={{ fontSize: "0.8rem", marginBottom: "0.2rem" }}>Causa (obligatoria):</div>
          <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
            {CAUSAS_NO_OK.map((causa) => (
              <label key={causa.valor} style={{ fontSize: "0.85rem" }}>
                <input
                  type="radio"
                  name="causa-checkin-alta"
                  checked={checkin === causa.valor}
                  onChange={() => onCheckin(causa.valor)}
                />{" "}
                {causa.texto}
              </label>
            ))}
          </div>
        </div>
      )}
      {checkin !== "" && (
        <Campo etiqueta="Observaciones del check-in (opcional)">
          <input
            value={observacionesCheckin}
            onChange={(e) => onObservacionesCheckin(e.target.value)}
            style={estiloInput}
          />
        </Campo>
      )}

      <h4 style={estiloSubtitulo}>Garantía de la Orden</h4>
      <p data-testid="garantia-alta" style={{ margin: "0 0 0.4rem", fontSize: "0.85rem" }}>
        {sugerida === null ? GARANTIA_A_DEFINIR : `${sugerida} días desde la entrega`}
        <span style={{ color: colores.suave }}>
          {" "}
          · cubre los trabajos y repuestos de la Orden
        </span>
      </p>
      <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
        <Campo etiqueta="Otra garantía (días, opcional)">
          <input
            inputMode="numeric"
            value={garantia.dias}
            placeholder={sugerida === null ? "" : String(sugerida)}
            onChange={(e) => onGarantia({ ...garantia, dias: e.target.value })}
            style={{ ...estiloInput, width: "8rem" }}
            max={GARANTIA_MAXIMA}
          />
        </Campo>
        {cambiaGarantiaOrden(garantia, checkin, parametrosGarantia) && (
          <div style={{ flex: "1 1 14rem" }}>
            <Campo etiqueta="Motivo del cambio de garantía">
              <input
                value={garantia.motivo}
                onChange={(e) => onGarantia({ ...garantia, motivo: e.target.value })}
                style={estiloInput}
              />
            </Campo>
          </div>
        )}
      </div>

      <h4 style={estiloSubtitulo}>Resumen</h4>
      <table data-testid="resumen-alta" style={{ fontSize: "0.85rem", marginBottom: "0.6rem" }}>
        <tbody>
          <tr>
            <td style={{ paddingRight: "1.5rem" }}>
              <strong>{total.etiqueta}</strong>
            </td>
            <td style={{ textAlign: "right" }}>
              <strong>{total.importe === null ? TOTAL_PENDIENTE : importe(total.importe)}</strong>
            </td>
          </tr>
        </tbody>
      </table>
      {total.aviso && (
        <p data-testid="aviso-precios-pendientes" style={{ ...estiloAyuda, color: colores.alerta }}>
          {total.aviso}
        </p>
      )}
    </div>
  );
}
