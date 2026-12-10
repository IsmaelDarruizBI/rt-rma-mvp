/**
 * REQ007 (DEC-AJ-83): las secciones que el alta en una sola pantalla suma
 * a «Nueva Orden»: reparaciones (precio y garantía de la configuración,
 * editables con motivo), check-in, PIN de desbloqueo (REQ002), seña y
 * resumen económico. El estado vive en el formulario; la lógica, en
 * `altaUnaPantalla.ts`.
 */

import { useState } from "react";

import { Boton, Campo, colores, estiloInput, importe } from "../../components/ui";
import type { MedioPago, TipoReparacion } from "../../types/api";
import {
  GARANTIA_MAXIMA,
  type CheckinDelAlta,
  type SenaEnAlta,
  type TrabajoEnAlta,
  cambiaGarantia,
  cambiaPrecio,
  esOtros,
  garantiaConfigurada,
  precioConfigurado,
  resumenEconomico,
  trabajoNuevo,
} from "./altaUnaPantalla";
import { opcionDeTipo } from "./PrecioTrabajo";
import { SIN_PRECIO_PARA_EL_MODELO } from "./precioModelo";

const estiloSubtitulo = {
  margin: "0.9rem 0 0.4rem",
  fontSize: "0.85rem",
  fontWeight: 600,
} as const;
const estiloAyuda = { margin: "0 0 0.5rem", fontSize: "0.78rem", color: colores.suave } as const;

export function SeccionesAlta({
  tipos,
  ofrecidos,
  modeloId,
  medios,
  trabajos,
  checkin,
  observacionesCheckin,
  sena,
  pin,
  puedeCargarPin,
  onTrabajos,
  onCheckin,
  onObservacionesCheckin,
  onSena,
  onPin,
}: {
  tipos: TipoReparacion[];
  /** Los Tipos compatibles con el equipo elegido (y «Otros»). */
  ofrecidos: TipoReparacion[];
  modeloId: string | null;
  medios: MedioPago[];
  trabajos: TrabajoEnAlta[];
  checkin: CheckinDelAlta;
  observacionesCheckin: string;
  sena: SenaEnAlta;
  pin: string;
  puedeCargarPin: boolean;
  onTrabajos: (trabajos: TrabajoEnAlta[]) => void;
  onCheckin: (checkin: CheckinDelAlta) => void;
  onObservacionesCheckin: (texto: string) => void;
  onSena: (sena: SenaEnAlta) => void;
  onPin: (pin: string) => void;
}) {
  const [verPin, setVerPin] = useState(false);
  const cambiar = (clave: number, cambios: Partial<TrabajoEnAlta>) =>
    onTrabajos(trabajos.map((t) => (t.clave === clave ? { ...t, ...cambios } : t)));
  const resumen = resumenEconomico(trabajos, tipos, modeloId, sena);

  return (
    <div>
      <h4 style={estiloSubtitulo}>Reparaciones</h4>
      <p style={estiloAyuda}>
        Opcional: sin reparaciones, la Orden queda para el diagnóstico técnico.
        El precio y la garantía son los de la configuración; si se cambian,
        se indica el motivo.
      </p>
      {trabajos.map((trabajo, indice) => {
        const tipo = tipos.find((t) => t.id === trabajo.tipoId);
        const configurado = precioConfigurado(tipo, modeloId);
        const garantia = garantiaConfigurada(tipo, checkin);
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
                    garantia: "",
                    motivoGarantia: "",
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
                    placeholder={
                      esOtros(trabajo) ? "" : (configurado ?? SIN_PRECIO_PARA_EL_MODELO)
                    }
                    onChange={(e) => cambiar(trabajo.clave, { precio: e.target.value })}
                    style={{ ...estiloInput, width: "11rem" }}
                  />
                </Campo>
                <Campo etiqueta="Garantía (días)">
                  <input
                    inputMode="numeric"
                    value={trabajo.garantia}
                    placeholder={garantia === null ? "" : String(garantia)}
                    onChange={(e) => cambiar(trabajo.clave, { garantia: e.target.value })}
                    style={{ ...estiloInput, width: "8rem" }}
                    max={GARANTIA_MAXIMA}
                  />
                </Campo>
              </div>
            )}
            {trabajo.tipoId && !esOtros(trabajo) && configurado === null && (
              <p style={{ ...estiloAyuda, color: colores.alerta }}>
                {SIN_PRECIO_PARA_EL_MODELO}: lo carga Coordinación o Administración.
                Sin precio no se puede crear la Orden con esta reparación.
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
            {cambiaGarantia(trabajo, tipo, checkin) && (
              <Campo etiqueta="Motivo del cambio de garantía">
                <input
                  value={trabajo.motivoGarantia}
                  onChange={(e) => cambiar(trabajo.clave, { motivoGarantia: e.target.value })}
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
        Si se pudieron verificar las funciones del equipo. Define la garantía
        sugerida (con check-in o sin él).
      </p>
      <div style={{ display: "flex", gap: "1rem", marginBottom: "0.4rem" }}>
        {(
          [
            ["SI", "Realizado"],
            ["NO", "No realizado"],
            ["", "Sin registrar ahora"],
          ] as const
        ).map(([valor, texto]) => (
          <label key={valor} style={{ fontSize: "0.85rem" }}>
            <input
              type="radio"
              name="checkin-alta"
              checked={checkin === valor}
              onChange={() => onCheckin(valor)}
            />{" "}
            {texto}
          </label>
        ))}
      </div>
      {checkin !== "" && (
        <Campo etiqueta="Observaciones del check-in (opcional)">
          <input
            value={observacionesCheckin}
            onChange={(e) => onObservacionesCheckin(e.target.value)}
            style={estiloInput}
          />
        </Campo>
      )}

      {puedeCargarPin && (
        <>
          <h4 style={estiloSubtitulo}>PIN de desbloqueo (opcional)</h4>
          <p style={estiloAyuda}>
            Se guarda cifrado y no figura en ningún documento. Se elimina al
            entregar o devolver el equipo.
          </p>
          <div style={{ display: "flex", gap: "0.5rem", alignItems: "flex-end" }}>
            <Campo etiqueta="PIN o patrón">
              <input
                type={verPin ? "text" : "password"}
                autoComplete="off"
                maxLength={64}
                value={pin}
                onChange={(e) => onPin(e.target.value)}
                style={{ ...estiloInput, width: "14rem" }}
              />
            </Campo>
            <Boton variante="secundario" onClick={() => setVerPin(!verPin)}>
              {verPin ? "Ocultar" : "Ver"}
            </Boton>
          </div>
        </>
      )}

      <h4 style={estiloSubtitulo}>Seña (opcional)</h4>
      <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
        <Campo etiqueta="Importe">
          <input
            inputMode="decimal"
            value={sena.monto}
            onChange={(e) => onSena({ ...sena, monto: e.target.value })}
            style={{ ...estiloInput, width: "10rem" }}
          />
        </Campo>
        <Campo etiqueta="Medio de pago">
          <select
            value={sena.metodo}
            onChange={(e) => onSena({ ...sena, metodo: e.target.value })}
            style={{ ...estiloInput, width: "12rem" }}
          >
            <option value="">Seleccioná...</option>
            {medios
              .filter((m) => m.activo !== false)
              .map((m) => (
                <option key={m.id} value={m.id}>
                  {m.nombre}
                </option>
              ))}
          </select>
        </Campo>
        <Campo etiqueta="Referencia (opcional)">
          <input
            value={sena.referencia}
            onChange={(e) => onSena({ ...sena, referencia: e.target.value })}
            style={{ ...estiloInput, width: "12rem" }}
          />
        </Campo>
      </div>

      <h4 style={estiloSubtitulo}>Resumen</h4>
      <table data-testid="resumen-alta" style={{ fontSize: "0.85rem", marginBottom: "0.6rem" }}>
        <tbody>
          <tr>
            <td style={{ paddingRight: "1.5rem" }}>Total</td>
            <td style={{ textAlign: "right" }}>
              {importe(String(resumen.total))}
              {resumen.conPendientes ? " + pendientes" : ""}
            </td>
          </tr>
          <tr>
            <td>Seña</td>
            <td style={{ textAlign: "right" }}>{importe(String(resumen.sena))}</td>
          </tr>
          <tr>
            <td>
              <strong>Saldo</strong>
            </td>
            <td style={{ textAlign: "right" }}>
              <strong>{importe(String(resumen.saldo))}</strong>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}
