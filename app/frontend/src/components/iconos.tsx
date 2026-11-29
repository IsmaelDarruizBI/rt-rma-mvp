/** Íconos de línea (SVG en línea, sin dependencias). */

import type { ReactNode } from "react";

function Icono({ children }: { children: ReactNode }) {
  return (
    <svg
      className="rt-sidebar__icono"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      width={20}
      height={20}
    >
      {children}
    </svg>
  );
}

export const IconoInicio = () => (
  <Icono>
    <path d="M3 10.5 12 3l9 7.5" />
    <path d="M5 9.5V21h14V9.5" />
    <path d="M10 21v-6h4v6" />
  </Icono>
);

export const IconoOrdenes = () => (
  <Icono>
    <rect x="5" y="3" width="14" height="18" rx="2" />
    <path d="M9 7h6M9 11h6M9 15h4" />
  </Icono>
);

/** Reparación RT: un celular con una llave (productos de Gestión RT). */
export const IconoReparacionRt = () => (
  <Icono>
    <rect x="5" y="2.5" width="10" height="19" rx="2" />
    <path d="M9 18.5h2" />
    <path d="M19.5 9.5a2.5 2.5 0 0 1-3.3 2.4l-2.7 2.7-1.1-1.1 2.7-2.7a2.5 2.5 0 0 1 3.1-3.2l-1.4 1.4.9.9 1.4-1.4c.3.3.4.6.4 1z" />
  </Icono>
);

export const IconoTaller = () => (
  <Icono>
    <path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z" />
  </Icono>
);

export const IconoInventario = () => (
  <Icono>
    <path d="m21 8-9-5-9 5 9 5 9-5z" />
    <path d="M3 8v8l9 5 9-5V8" />
    <path d="M12 13v8" />
  </Icono>
);

export const IconoConfiguracion = () => (
  <Icono>
    <circle cx="12" cy="12" r="3" />
    <path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1" />
  </Icono>
);

export const IconoReportes = () => (
  <Icono>
    <path d="M4 20V10" />
    <path d="M10 20V4" />
    <path d="M16 20v-7" />
    <path d="M22 20H2" />
  </Icono>
);

export const IconoContraer = () => (
  <Icono>
    <path d="m15 6-6 6 6 6" />
  </Icono>
);

export const IconoExpandir = () => (
  <Icono>
    <path d="m9 6 6 6-6 6" />
  </Icono>
);

export const IconoMenu = () => (
  <Icono>
    <path d="M4 6h16M4 12h16M4 18h16" />
  </Icono>
);

export const IconoCerrar = () => (
  <Icono>
    <path d="M6 6l12 12M18 6 6 18" />
  </Icono>
);

export const IconoMas = () => (
  <Icono>
    <circle cx="5" cy="12" r="1.2" />
    <circle cx="12" cy="12" r="1.2" />
    <circle cx="19" cy="12" r="1.2" />
  </Icono>
);

/**
 * VAL-03: WhatsApp, reconocible y verde (globo con el auricular). Relleno,
 * no de línea: el color lo da `--rt-whatsapp`.
 */
export const IconoWhatsapp = () => (
  <svg
    viewBox="0 0 24 24"
    width={20}
    height={20}
    aria-hidden="true"
    fill="currentColor"
  >
    <path d="M12 2.2a9.7 9.7 0 0 0-8.3 14.8L2.4 21.6l4.7-1.2A9.7 9.7 0 1 0 12 2.2Zm0 17.7a8 8 0 0 1-4.1-1.1l-.3-.2-2.8.7.8-2.7-.2-.3A8 8 0 1 1 12 19.9Z" />
    <path d="M16.4 13.9c-.2-.1-1.4-.7-1.6-.8-.2-.1-.4-.1-.5.1l-.7.9c-.1.2-.3.2-.5.1a6.6 6.6 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.3.1-.2 0-.3 0-.4l-.7-1.7c-.2-.4-.4-.4-.5-.4h-.5a.9.9 0 0 0-.7.3 2.8 2.8 0 0 0-.9 2.1 4.9 4.9 0 0 0 1 2.6 11.2 11.2 0 0 0 4.3 3.8c1.6.7 2.2.7 3 .6a2.6 2.6 0 0 0 1.7-1.2 2.1 2.1 0 0 0 .2-1.2c-.1-.2-.2-.2-.5-.3Z" />
  </svg>
);

/** VAL-08: cancelar la Orden (cruz en un círculo). */
export const IconoCancelar = () => (
  <Icono>
    <circle cx="12" cy="12" r="9" />
    <path d="M9 9l6 6M15 9l-6 6" />
  </Icono>
);

/** VAL-37: «Cambiar contraseña». */
export const IconoLlave = () => (
  <Icono>
    <circle cx="8" cy="15" r="4" />
    <path d="m10.8 12.2 8.7-8.7" />
    <path d="m17 6 2.5 2.5" />
    <path d="m14.5 8.5 2 2" />
  </Icono>
);

export const IconoSalir = () => (
  <Icono>
    <path d="M15 4h4v16h-4" />
    <path d="M10 16l4-4-4-4M14 12H4" />
  </Icono>
);

export const IconoCompras = () => (
  <Icono>
    <path d="M3 4h2l2.4 11h11.2L21 7H6.2" />
    <circle cx="9" cy="19" r="1.5" />
    <circle cx="17" cy="19" r="1.5" />
  </Icono>
);
