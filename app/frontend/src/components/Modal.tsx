/**
 * Ventana superpuesta para las operaciones de la aplicación.
 *
 * La pantalla principal queda visible detrás. Cierra con Escape, con la X
 * o tocando el fondo; el foco entra al primer campo y vuelve al botón que
 * la abrió. El contenido decide sus botones de confirmar (los formularios
 * de siempre); el modal solo los presenta.
 *
 * VAL-12 (DEC-AJ-25): con `cerrarConFondo` en `false` un clic en el fondo
 * no lo cierra; con `cambiosSinGuardar`, cerrar (cruz, Escape o una acción
 * del contenido con `useIntentoDeCierre`) pregunta antes de descartar.
 */

import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { createPortal } from "react-dom";

import { type OrigenCierre, resolverCierre, TEXTO_DESCARTAR } from "./cierreModal";
import { IconoCerrar } from "./iconos";

/** Pide cerrar el modal que contiene al componente (con su confirmación). */
const IntentoDeCierre = createContext<(() => void) | null>(null);

/**
 * El cierre del modal que contiene al componente, o `null` fuera de un
 * modal: una acción «Cancelar» del contenido pasa por la misma confirmación
 * que la cruz.
 */
export function useIntentoDeCierre(): (() => void) | null {
  return useContext(IntentoDeCierre);
}

export function Modal({
  titulo,
  onCerrar,
  amplio = false,
  cerrarConFondo = true,
  cambiosSinGuardar = false,
  sobreModal = false,
  children,
}: {
  titulo: string;
  onCerrar: () => void;
  amplio?: boolean;
  /** VAL-12: `false` para que un clic fuera del modal no lo cierre. */
  cerrarConFondo?: boolean;
  /** VAL-12: hay datos cargados; cerrar pide confirmación. */
  cambiosSinGuardar?: boolean;
  /**
   * REQ013: se abre encima de otro modal (p. ej. «Buscar cliente o equipo»
   * dentro de Nueva Orden). Escape cierra solo este; el de abajo sigue.
   */
  sobreModal?: boolean;
  children: ReactNode;
}) {
  const id = useId();
  const idConfirmacion = useId();
  const ventana = useRef<HTMLDivElement>(null);
  const [confirmando, setConfirmando] = useState(false);
  const intentar = (origen: OrigenCierre) => {
    const resultado = resolverCierre({
      origen,
      cerrarConFondo,
      cambiosSinGuardar,
      confirmando,
    });
    if (resultado === "cerrar") onCerrar();
    else if (resultado === "confirmar") setConfirmando(true);
    else if (resultado === "seguir") setConfirmando(false);
  };
  const cerrar = useRef(intentar);
  cerrar.current = intentar;
  const seguirEditando = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (confirmando) seguirEditando.current?.focus();
  }, [confirmando]);

  useEffect(() => {
    const previo = document.activeElement as HTMLElement | null;
    const enfocar = window.setTimeout(() => {
      const campo = ventana.current?.querySelector<HTMLElement>(
        ".rt-modal__cuerpo input:not([type=hidden]):not([disabled]), " +
          ".rt-modal__cuerpo select:not([disabled]), " +
          ".rt-modal__cuerpo textarea:not([disabled]), " +
          ".rt-modal__cuerpo button:not([disabled])",
      );
      (campo ?? ventana.current)?.focus();
    }, 0);
    const alTeclear = (evento: KeyboardEvent) => {
      if (evento.key === "Escape") {
        // Una capa por encima (p. ej. una foto ampliada) cierra primero.
        const encima = document.querySelector("[data-sobre-modal]");
        if (encima && !encima.contains(ventana.current)) return;
        evento.stopPropagation();
        cerrar.current("escape");
        return;
      }
      if (evento.key !== "Tab" || !ventana.current) return;
      // El foco no se escapa del modal con Tab.
      const enfocables = Array.from(
        ventana.current.querySelectorAll<HTMLElement>(
          "a[href], button:not([disabled]), input:not([disabled]), " +
            "select:not([disabled]), textarea:not([disabled]), " +
            "[tabindex]:not([tabindex='-1'])",
        ),
      ).filter((elemento) => elemento.offsetParent !== null);
      if (enfocables.length === 0) return;
      const primero = enfocables[0];
      const ultimo = enfocables[enfocables.length - 1];
      if (evento.shiftKey && document.activeElement === primero) {
        evento.preventDefault();
        ultimo.focus();
      } else if (!evento.shiftKey && document.activeElement === ultimo) {
        evento.preventDefault();
        primero.focus();
      }
    };
    document.addEventListener("keydown", alTeclear);
    const desplazamiento = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.clearTimeout(enfocar);
      document.removeEventListener("keydown", alTeclear);
      document.body.style.overflow = desplazamiento;
      previo?.focus?.();
    };
  }, []);

  return createPortal(
    <div
      className="rt-modal-fondo"
      data-sobre-modal={sobreModal ? "" : undefined}
      onMouseDown={(evento) => {
        if (evento.target === evento.currentTarget) intentar("fondo");
      }}
    >
      <div
        ref={ventana}
        role="dialog"
        aria-modal="true"
        aria-labelledby={id}
        tabIndex={-1}
        className={`rt-modal${amplio ? " rt-modal--amplio" : ""}`}
      >
        <div className="rt-modal__cabecera">
          <h2 id={id}>{titulo}</h2>
          <button
            type="button"
            className="rt-btn rt-btn--fantasma rt-btn--icono"
            aria-label="Cerrar"
            onClick={() => intentar("cruz")}
          >
            <IconoCerrar />
          </button>
        </div>
        {confirmando && (
          <div
            role="alertdialog"
            aria-modal="true"
            aria-labelledby={idConfirmacion}
            className="rt-modal__confirmacion"
          >
            <p id={idConfirmacion} style={{ margin: 0, fontWeight: 600 }}>
              {TEXTO_DESCARTAR}
            </p>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
              <button
                ref={seguirEditando}
                type="button"
                className="rt-btn"
                onClick={() => setConfirmando(false)}
              >
                Seguir editando
              </button>
              <button
                type="button"
                className="rt-btn rt-btn--peligro"
                onClick={onCerrar}
              >
                Descartar y cerrar
              </button>
            </div>
          </div>
        )}
        <div className="rt-modal__cuerpo">
          <IntentoDeCierre.Provider value={() => intentar("accion")}>
            {children}
          </IntentoDeCierre.Provider>
        </div>
      </div>
    </div>,
    document.body,
  );
}

/** Trae a la ventana un contenedor ya montado y lo devuelve al cerrarse. */
export function Alojar({ contenedor }: { contenedor: HTMLElement }) {
  const lugar = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const destino = lugar.current;
    if (!destino) return;
    destino.appendChild(contenedor);
    return () => {
      if (contenedor.parentElement === destino) destino.removeChild(contenedor);
    };
  }, [contenedor]);
  return <div ref={lugar} />;
}

/**
 * Una ventana cuyo contenido queda montado aunque se cierre: un formulario
 * a medio completar no se pierde si se cierra por accidente.
 */
export function VentanaConservada({
  abierta,
  titulo,
  onCerrar,
  amplio = false,
  children,
}: {
  abierta: boolean;
  titulo: string;
  onCerrar: () => void;
  amplio?: boolean;
  children: ReactNode;
}) {
  const [contenedor] = useState(() => document.createElement("div"));
  return (
    <>
      {createPortal(children, contenedor)}
      {abierta && (
        <Modal titulo={titulo} onCerrar={onCerrar} amplio={amplio}>
          <Alojar contenedor={contenedor} />
        </Modal>
      )}
    </>
  );
}
