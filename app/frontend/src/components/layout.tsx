/**
 * Layout de la aplicación: sidebar con las cuatro secciones y una barra
 * superior con el título de la pantalla, sus acciones y el usuario.
 *
 * El sidebar se contrae a íconos en escritorio (la preferencia se recuerda)
 * y en el celular se abre sobre el contenido sin taparlo permanentemente.
 */

import {
  type ReactNode,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";

import { actividad } from "../api/client";

import {
  IconoContraer,
  IconoExpandir,
  IconoInicio,
  IconoInventario,
  IconoReportes,
  IconoCompras,
  IconoConfiguracion,
  IconoMas,
  IconoMenu,
  IconoOrdenes,
  IconoReparacionRt,
  IconoLlave,
  IconoSalir,
  IconoTaller,
} from "./iconos";

export type Seccion =
  | "inicio"
  | "ordenes"
  | "taller"
  | "reparacion-rt"
  | "inventario"
  | "reportes"
  | "compras"
  | "configuracion";

const SECCIONES: readonly {
  clave: Seccion;
  nombre: string;
  icono: () => ReactNode;
  /** CFG-05: con algún permiso de configuración; el backend lo valida igual. */
  soloConfiguracion?: boolean;
  /** CFG-02 (brecha 23): con el permiso de consultar el inventario. */
  soloInventario?: boolean;
  /** CFG-02 (brecha 23): con el permiso de consultar los reportes. */
  soloReportes?: boolean;
  /** DEC-MI-09: solo con el permiso de consultar compras. */
  soloCompras?: boolean;
  /** DEC-RT-07: solo con el permiso de consultar los Productos RT. */
  soloProductosRt?: boolean;
}[] = [
  { clave: "inicio", nombre: "Inicio", icono: IconoInicio },
  { clave: "ordenes", nombre: "Órdenes", icono: IconoOrdenes },
  { clave: "taller", nombre: "Taller", icono: IconoTaller },
  {
    clave: "reparacion-rt",
    nombre: "Equipos RT", // VAL-09
    icono: IconoReparacionRt,
    soloProductosRt: true,
  },
  { clave: "inventario", nombre: "Inventario", icono: IconoInventario, soloInventario: true },
  { clave: "reportes", nombre: "Reportes", icono: IconoReportes, soloReportes: true },
  { clave: "compras", nombre: "Compras", icono: IconoCompras, soloCompras: true },
  {
    clave: "configuracion",
    nombre: "Configuración",
    icono: IconoConfiguracion,
    soloConfiguracion: true,
  },
];

const CLAVE_CONTRAIDA = "rt-rma.sidebarContraida";

function leerContraida(): boolean {
  try {
    return window.localStorage.getItem(CLAVE_CONTRAIDA) === "1";
  } catch {
    return false;
  }
}

/** El contenido de la barra superior de la pantalla actual. */
export interface Barra {
  titulo: ReactNode;
  subtitulo?: ReactNode;
  acciones?: ReactNode;
}

export function Layout({
  seccion,
  onNavegar,
  usuario,
  onCerrarSesion,
  onCambiarContrasena,
  barra,
  children,
}: {
  seccion: Seccion;
  onNavegar: (seccion: Seccion) => void;
  usuario: {
    nombre: string;
    rol: string;
    puedeConfigurar?: boolean;
    puedeConsultarInventario?: boolean;
    puedeConsultarReportes?: boolean;
    puedeComprar?: boolean;
    puedeConsultarProductosRt?: boolean;
  };
  onCerrarSesion: () => void;
  /** VAL-37: con sesión real, «Cambiar contraseña». */
  onCambiarContrasena?: () => void;
  barra: Barra;
  children: ReactNode;
}) {
  const [contraida, setContraida] = useState(leerContraida);
  const [movilAbierta, setMovilAbierta] = useState(false);
  const cargando = useSyncExternalStore(actividad.suscribir, actividad.activa);

  useEffect(() => {
    try {
      window.localStorage.setItem(CLAVE_CONTRAIDA, contraida ? "1" : "0");
    } catch {
      // Sin almacenamiento: la preferencia dura la sesión.
    }
  }, [contraida]);

  const clases = [
    "rt-app",
    contraida ? "rt-app--contraida" : "",
    movilAbierta ? "rt-app--movil-abierta" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={clases}>
      {cargando && <div className="rt-actividad" aria-hidden="true" />}
      <aside className="rt-sidebar" aria-label="Navegación principal">
        <div className="rt-sidebar__marca">
          <span className="rt-sidebar__logo">RT</span>
          <span className="rt-sidebar__texto">Rosario Tecno RMA</span>
        </div>
        <nav className="rt-sidebar__nav">
          {SECCIONES.filter(
            (s) =>
              (!s.soloConfiguracion || usuario.puedeConfigurar) &&
              (!s.soloInventario || usuario.puedeConsultarInventario !== false) &&
              (!s.soloReportes || usuario.puedeConsultarReportes !== false) &&
              (!s.soloCompras || usuario.puedeComprar) &&
              (!s.soloProductosRt || usuario.puedeConsultarProductosRt),
          ).map(({ clave, nombre, icono: Icono }) => (
            <button
              key={clave}
              type="button"
              className={`rt-sidebar__item${
                seccion === clave ? " rt-sidebar__item--activo" : ""
              }`}
              aria-current={seccion === clave ? "page" : undefined}
              title={contraida ? nombre : undefined}
              onClick={() => {
                setMovilAbierta(false);
                onNavegar(clave);
              }}
            >
              <Icono />
              <span className="rt-sidebar__texto">{nombre}</span>
            </button>
          ))}
        </nav>
        <div className="rt-sidebar__pie">
          <button
            type="button"
            className="rt-sidebar__item rt-boton-contraer"
            onClick={() => setContraida((valor) => !valor)}
            aria-label={contraida ? "Expandir el menú" : "Contraer el menú"}
            title={contraida ? "Expandir el menú" : undefined}
          >
            {contraida ? <IconoExpandir /> : <IconoContraer />}
            <span className="rt-sidebar__texto">Contraer menú</span>
          </button>
        </div>
      </aside>
      <div className="rt-velo" onClick={() => setMovilAbierta(false)} />

      <div className="rt-principal">
        <header className="rt-barra">
          <button
            type="button"
            className="rt-btn rt-btn--fantasma rt-btn--icono rt-boton-menu-movil"
            aria-label="Abrir el menú"
            onClick={() => setMovilAbierta(true)}
          >
            <IconoMenu />
          </button>
          <div className="rt-barra__titulo">
            <h1>{barra.titulo}</h1>
            {barra.subtitulo && <p>{barra.subtitulo}</p>}
          </div>
          {barra.acciones && (
            <div className="rt-barra__acciones">{barra.acciones}</div>
          )}
          <div className="rt-barra__usuario">
            <div className="rt-solo-escritorio" style={{ textAlign: "right" }}>
              <div style={{ fontWeight: 600 }}>{usuario.nombre}</div>
              <div style={{ color: "var(--rt-suave)" }}>{usuario.rol}</div>
            </div>
            {onCambiarContrasena && (
              <button
                type="button"
                className="rt-btn rt-btn--fantasma rt-btn--icono"
                aria-label="Cambiar contraseña"
                title="Cambiar contraseña"
                onClick={onCambiarContrasena}
              >
                <IconoLlave />
              </button>
            )}
            <button
              type="button"
              className="rt-btn rt-btn--fantasma rt-btn--icono"
              aria-label="Cerrar sesión"
              title="Cerrar sesión"
              onClick={onCerrarSesion}
            >
              <IconoSalir />
            </button>
          </div>
        </header>
        <main className="rt-contenido">{children}</main>
      </div>
    </div>
  );
}

/** Un ítem del menú «Más acciones». */
export interface ItemMenu {
  clave: string;
  etiqueta: string;
  onElegir: () => void;
  /** Encabezado de grupo antes de este ítem. */
  grupo?: string;
}

/** Botón «Más» con un menú desplegable (teclado: Escape cierra). */
export function MenuAcciones({
  items,
  etiqueta = "Más acciones",
  soloIcono = false,
}: {
  items: ItemMenu[];
  etiqueta?: string;
  /** VAL-03: solo «···», con la etiqueta como nombre accesible. */
  soloIcono?: boolean;
}) {
  const [abierto, setAbierto] = useState(false);
  const raiz = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!abierto) return;
    const fuera = (evento: MouseEvent) => {
      if (!raiz.current?.contains(evento.target as Node)) setAbierto(false);
    };
    const tecla = (evento: KeyboardEvent) => {
      if (evento.key === "Escape") setAbierto(false);
    };
    document.addEventListener("mousedown", fuera);
    document.addEventListener("keydown", tecla);
    return () => {
      document.removeEventListener("mousedown", fuera);
      document.removeEventListener("keydown", tecla);
    };
  }, [abierto]);

  if (items.length === 0) return null;
  return (
    <div className="rt-menu" ref={raiz}>
      <button
        type="button"
        className={soloIcono ? "rt-btn rt-btn--icono" : "rt-btn"}
        aria-haspopup="menu"
        aria-expanded={abierto}
        aria-label={soloIcono ? etiqueta : undefined}
        title={soloIcono ? etiqueta : undefined}
        onClick={() => setAbierto((valor) => !valor)}
      >
        <IconoMas />
        {!soloIcono && <span>{etiqueta}</span>}
      </button>
      {abierto && (
        <div className="rt-menu__lista" role="menu">
          {items.map((item, indice) => (
            <div key={item.clave}>
              {item.grupo && (
                <>
                  {indice > 0 && <hr className="rt-menu__separador" />}
                  <div className="rt-menu__grupo">{item.grupo}</div>
                </>
              )}
              <button
                type="button"
                role="menuitem"
                className="rt-menu__item"
                onClick={() => {
                  setAbierto(false);
                  item.onElegir();
                }}
              >
                {item.etiqueta}
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
