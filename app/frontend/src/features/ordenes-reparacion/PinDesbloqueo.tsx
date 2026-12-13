/**
 * «PIN de desbloqueo» dentro de «Cliente y equipo» (REQ002, DEC-AJ-85).
 *
 * Muestra si hay PIN, quién y cuándo lo cambió. REQ002.1 (D-9): si hay PIN
 * y el usuario puede verlo, el valor se pide solo al mostrar la sección y
 * se ve sin «Ver»; se borra de la pantalla al cambiar de Orden o de
 * usuario y al salir. Cargar, modificar y eliminar no tocan los demás
 * datos del equipo ni piden motivo. Nunca se guarda en el navegador, la
 * URL ni los registros. La API decide los permisos y lo elimina al
 * entregar o devolver el equipo.
 */

import { useEffect, useRef, useState } from "react";

import {
  type EstadoPin,
  eliminarPin,
  estadoPin,
  guardarPin,
  valorPin,
} from "../../api/entrega2";
import { ApiError } from "../../api/client";
import { FormularioModal } from "../../components/FormularioModal";
import { Boton, Campo, colores, estiloInput, fechaCorta } from "../../components/ui";
import type { Orden, Usuario } from "../../types/api";
import { nombreDeUsuario } from "./DetalleOrden";
import {
  ATRIBUTOS_CAMPO_PIN,
  PIN_LARGO_MAXIMO,
  accionesPin,
  mensajeErrorPin,
  textoEstadoPin,
  validarPin,
} from "./reglasPin";

function mensaje(causa: unknown): string {
  if (causa instanceof ApiError) return mensajeErrorPin(causa.codigo, causa.message);
  return causa instanceof Error ? causa.message : "No se pudo completar la operación.";
}

export function PinDesbloqueo({
  orden,
  actor,
  usuarios,
}: {
  orden: Orden;
  actor: Usuario | null;
  usuarios: Usuario[];
}) {
  const [estado, setEstado] = useState<EstadoPin | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [visible, setVisible] = useState<string | null>(null);
  const [errorValor, setErrorValor] = useState<string | null>(null);
  const [editando, setEditando] = useState(false);
  const [eliminando, setEliminando] = useState(false);
  const actorId = actor?.id ?? null;
  // El PIN se pide solo con «Cliente y equipo» abierta: la sección plegable
  // monta su contenido aunque esté cerrada.
  const raiz = useRef<HTMLDivElement>(null);
  const [seccionAbierta, setSeccionAbierta] = useState(true);
  useEffect(() => {
    const seccion = raiz.current?.closest("details");
    if (!seccion) return;
    const actualizar = () => setSeccionAbierta(seccion.open);
    actualizar();
    seccion.addEventListener("toggle", actualizar);
    return () => seccion.removeEventListener("toggle", actualizar);
  }, [estado !== null]);

  // Otra Orden: nada de la anterior queda en pantalla mientras se lee.
  useEffect(() => {
    setEstado(null);
    setVisible(null);
  }, [orden.id]);

  // Se vuelve a leer cuando cambia la Orden (por ejemplo, al entregarla).
  useEffect(() => {
    if (!actorId) return;
    let vigente = true;
    setError(null);
    estadoPin(orden.id, actorId)
      .then((leido) => {
        if (vigente) setEstado(leido);
      })
      .catch((causa: unknown) => {
        if (vigente) setError(mensaje(causa));
      });
    return () => {
      vigente = false;
    };
  }, [orden.id, orden.updated_at, actorId]);

  // REQ002.1 (D-9): con PIN y permiso de verlo, el valor se pide solo
  // (GET /unlock-pin/value, sin caché) y se vuelve a pedir si cambia. No
  // sobrevive a otra Orden, otro usuario ni a salir de la sección.
  const puedeVerValor = estado !== null && accionesPin(estado).ver && seccionAbierta;
  const cambioPin = estado?.actualizado_en ?? null;
  useEffect(() => {
    setVisible(null);
    setErrorValor(null);
    if (!actorId || !puedeVerValor) return;
    // Con la sección recién montada cerrada, `seccionAbierta` todavía no se
    // actualizó: se consulta el DOM para no pedir el PIN.
    if (raiz.current?.closest("details")?.open === false) return;
    let vigente = true;
    valorPin(orden.id, actorId)
      .then((valor) => {
        if (vigente) setVisible(valor ?? "");
      })
      .catch((causa: unknown) => {
        if (vigente) setErrorValor(mensaje(causa));
      });
    return () => {
      vigente = false;
      setVisible(null);
    };
  }, [orden.id, actorId, puedeVerValor, cambioPin]);

  if (!actorId) return null;
  if (estado && !estado.puede_ver && !estado.puede_gestionar) return null;

  const acciones = estado ? accionesPin(estado) : null;

  return (
    <div
      ref={raiz}
      style={{
        margin: "0.5rem 0",
        padding: "0.5rem 0.7rem",
        border: "1px solid #e5e7eb",
        borderRadius: 6,
        fontSize: "0.85rem",
      }}
    >
      <strong>PIN de desbloqueo</strong>
      {!estado && !error && (
        <p role="status" style={{ margin: "0.3rem 0 0", color: colores.suave }}>
          Leyendo…
        </p>
      )}
      {estado && (
        <p style={{ margin: "0.3rem 0 0" }}>
          {visible !== null ? (
            <span
              style={{ fontFamily: "monospace", fontSize: "1rem", overflowWrap: "anywhere" }}
              aria-label="PIN de desbloqueo"
            >
              {visible || "—"}
            </span>
          ) : acciones?.ver && !errorValor && seccionAbierta ? (
            <span role="status" style={{ color: colores.suave }}>
              Leyendo el PIN…
            </span>
          ) : acciones?.ver && estado.registrado ? (
            "Registrado"
          ) : (
            textoEstadoPin(estado)
          )}
          {estado.registrado && estado.actualizado_en && (
            <span style={{ display: "block", color: colores.suave, fontSize: "0.8rem" }}>
              Último cambio: {nombreDeUsuario(usuarios, estado.actualizado_por)} el{" "}
              {fechaCorta(estado.actualizado_en)}
            </span>
          )}
        </p>
      )}
      {(error || errorValor) && (
        <p role="alert" style={{ margin: "0.3rem 0 0", color: colores.error }}>
          {error ?? errorValor}
        </p>
      )}
      {acciones && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", marginTop: "0.4rem" }}>
          {(acciones.cargar || acciones.modificar) && (
            <Boton variante="secundario" onClick={() => setEditando(true)}>
              {acciones.cargar ? "Cargar PIN" : "Modificar"}
            </Boton>
          )}
          {acciones.eliminar && (
            <Boton variante="secundario" onClick={() => setEliminando(true)}>
              Eliminar
            </Boton>
          )}
        </div>
      )}
      {editando && estado && (
        <FormularioPin
          titulo={estado.registrado ? "Modificar el PIN de desbloqueo" : "Cargar el PIN de desbloqueo"}
          onCerrar={() => setEditando(false)}
          onGuardar={async (pin) => {
            try {
              setEstado(await guardarPin(orden.id, actorId, pin));
              setVisible(null);
            } catch (causa) {
              throw new Error(mensaje(causa));
            }
          }}
        />
      )}
      {eliminando && (
        <FormularioModal
          titulo="Eliminar el PIN de desbloqueo"
          textoConfirmar="Eliminar el PIN"
          listo
          onCerrar={() => setEliminando(false)}
          onConfirmar={async () => {
            try {
              setEstado(await eliminarPin(orden.id, actorId));
              setVisible(null);
            } catch (causa) {
              throw new Error(mensaje(causa));
            }
          }}
        >
          <p style={{ margin: "0 0 0.6rem", fontSize: "0.85rem" }}>
            Se elimina el PIN del equipo. Queda registrado quién lo eliminó y cuándo, sin el
            valor.
          </p>
        </FormularioModal>
      )}
    </div>
  );
}

function FormularioPin({
  titulo,
  onCerrar,
  onGuardar,
}: {
  titulo: string;
  onCerrar: () => void;
  onGuardar: (pin: string) => Promise<void>;
}) {
  const [valor, setValor] = useState("");
  const { pin, error } = validarPin(valor);
  // Al cerrar, el valor escrito se descarta (no queda en el estado).
  useEffect(() => () => setValor(""), []);
  return (
    <FormularioModal
      titulo={titulo}
      textoConfirmar="Guardar el PIN"
      listo={pin !== null}
      onCerrar={onCerrar}
      onConfirmar={() => (pin ? onGuardar(pin) : Promise.resolve())}
    >
      <Campo etiqueta="PIN (números o texto)">
        {/* REQ002.1 (D-9): texto visible, sin autocompletar. */}
        <input
          {...ATRIBUTOS_CAMPO_PIN}
          value={valor}
          maxLength={PIN_LARGO_MAXIMO}
          onChange={(evento) => setValor(evento.target.value)}
          style={estiloInput}
        />
      </Campo>
      {valor && error && (
        <p style={{ margin: "0 0 0.6rem", color: colores.error, fontSize: "0.85rem" }}>{error}</p>
      )}
      <p style={{ margin: 0, fontSize: "0.8rem", color: colores.suave }}>
        Se guarda cifrado; no figura en documentos ni reportes. Se elimina al entregar o
        devolver el equipo.
      </p>
    </FormularioModal>
  );
}
