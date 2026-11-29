/**
 * VAL-37 (DEC-AJ-48): cambio de la propia contraseña.
 *
 * Un mismo formulario (actual, nueva y confirmación) para la pantalla de
 * cambio obligatorio (contraseña temporal) y para «Cambiar contraseña»
 * desde la barra. Avisa antes de enviar con la misma política que la API;
 * quien decide es la API.
 */

import { type FormEvent, useState } from "react";

import { Modal } from "../components/Modal";
import { Boton, Campo, colores, estiloInput } from "../components/ui";
import { LARGO_MINIMO, problemaDelCambio } from "./contrasena";

export type CambiarContrasena = (
  actual: string,
  nueva: string,
  confirmacion: string,
) => Promise<void>;

export function FormularioCambioContrasena({
  usuarioAcceso,
  etiquetaActual = "Contraseña actual",
  onCambiar,
  onCancelar,
  textoCancelar = "Cancelar",
}: {
  usuarioAcceso?: string | null;
  etiquetaActual?: string;
  onCambiar: CambiarContrasena;
  onCancelar?: () => void;
  textoCancelar?: string;
}) {
  const [actual, setActual] = useState("");
  const [nueva, setNueva] = useState("");
  const [confirmacion, setConfirmacion] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);

  const problema = problemaDelCambio(actual, nueva, confirmacion, usuarioAcceso);
  // El aviso aparece cuando ya escribió algo de la nueva.
  const aviso = nueva || confirmacion ? problema : null;

  const enviar = async (evento: FormEvent) => {
    evento.preventDefault();
    if (problema || ocupado) return;
    setOcupado(true);
    setError(null);
    try {
      await onCambiar(actual, nueva, confirmacion);
    } catch (causa) {
      setError(causa instanceof Error ? causa.message : String(causa));
      setOcupado(false);
    }
  };

  return (
    <form onSubmit={(evento) => void enviar(evento)}>
      <fieldset disabled={ocupado} style={{ border: 0, margin: 0, padding: 0, minWidth: 0 }}>
        <Campo etiqueta={etiquetaActual}>
          <input
            type="password"
            autoComplete="current-password"
            value={actual}
            onChange={(e) => setActual(e.target.value)}
            style={estiloInput}
          />
        </Campo>
        <Campo etiqueta="Contraseña nueva">
          <input
            type="password"
            autoComplete="new-password"
            value={nueva}
            onChange={(e) => setNueva(e.target.value)}
            style={estiloInput}
          />
        </Campo>
        <Campo etiqueta="Repetí la contraseña nueva">
          <input
            type="password"
            autoComplete="new-password"
            value={confirmacion}
            onChange={(e) => setConfirmacion(e.target.value)}
            style={estiloInput}
          />
        </Campo>
      </fieldset>
      <p style={{ fontSize: "0.75rem", color: colores.suave, margin: "0 0 0.6rem" }}>
        Al menos {LARGO_MINIMO} caracteres, con letras y números o símbolos. No puede ser
        una contraseña común, la temporal ni contener tu usuario.
      </p>
      {aviso && (
        <p role="note" style={{ color: colores.suave, fontSize: "0.8rem", margin: "0 0 0.6rem" }}>
          {aviso}
        </p>
      )}
      {error && (
        <p role="alert" style={{ color: colores.error, fontSize: "0.85rem", margin: "0 0 0.6rem" }}>
          {error}
        </p>
      )}
      <div style={{ display: "flex", gap: "0.5rem", justifyContent: "flex-end", flexWrap: "wrap" }}>
        {onCancelar && (
          <Boton variante="secundario" disabled={ocupado} onClick={onCancelar}>
            {textoCancelar}
          </Boton>
        )}
        <Boton type="submit" disabled={problema !== null || ocupado}>
          {ocupado ? "Guardando…" : "Cambiar contraseña"}
        </Boton>
      </div>
    </form>
  );
}

/** «Cambiar contraseña» desde la barra (sesión real). */
export function VentanaCambioContrasena({
  usuarioAcceso,
  onCambiar,
  onCerrar,
}: {
  usuarioAcceso?: string | null;
  onCambiar: CambiarContrasena;
  onCerrar: () => void;
}) {
  return (
    <Modal titulo="Cambiar contraseña" onCerrar={onCerrar}>
      <p style={{ fontSize: "0.85rem", margin: "0 0 0.8rem" }}>
        Se cierran tus otras sesiones abiertas; en esta volvés a entrar con la nueva.
      </p>
      <FormularioCambioContrasena
        usuarioAcceso={usuarioAcceso}
        onCambiar={onCambiar}
        onCancelar={onCerrar}
      />
    </Modal>
  );
}

/** La pantalla de cambio obligatorio: contraseña temporal. */
export function PantallaCambioObligatorio({
  nombre,
  usuarioAcceso,
  onCambiar,
  onCerrarSesion,
}: {
  nombre: string;
  usuarioAcceso?: string | null;
  onCambiar: CambiarContrasena;
  onCerrarSesion: () => void;
}) {
  return (
    <main
      style={{
        fontFamily: "system-ui, sans-serif",
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "1rem",
        boxSizing: "border-box",
      }}
    >
      <section style={{ width: "100%", maxWidth: 420 }}>
        <h1 style={{ margin: "0 0 0.3rem", fontSize: "1.4rem" }}>Cambiá tu contraseña</h1>
        <p style={{ margin: "0 0 1rem", fontSize: "0.9rem", color: colores.suave }}>
          {nombre}, ingresaste con una contraseña temporal. Para usar el sistema tenés que
          elegir una contraseña personal.
        </p>
        <FormularioCambioContrasena
          usuarioAcceso={usuarioAcceso}
          etiquetaActual="Contraseña temporal"
          onCambiar={onCambiar}
          onCancelar={onCerrarSesion}
          textoCancelar="Cerrar sesión"
        />
      </section>
    </main>
  );
}
