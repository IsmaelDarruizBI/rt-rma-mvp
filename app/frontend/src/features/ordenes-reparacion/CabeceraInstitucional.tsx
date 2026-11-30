/**
 * VAL-40 (DEC-AJ-50): cabecera institucional de los documentos que se
 * imprimen desde el navegador (recepción, entrega, garantía), con el mismo
 * diseño que el PDF del servidor: logo y contacto a la izquierda; tipo de
 * comprobante, Orden, número, emisión e identificación fiscal a la derecha;
 * y el panel de Cliente (o sector solicitante) y Equipo.
 *
 * Solo para lo emitido con la plantilla institucional y para las vistas
 * previas: lo emitido antes conserva su cabecera.
 */

import type { ReactNode } from "react";

import type { ContenidoDocumento } from "../../types/api";
import { nombreEquipo } from "./catalogoEquipos";
import { identificacionDelEquipo } from "./ingresoAjustes";
import {
  FONDO_SUAVE,
  GRIS_SUAVE,
  LOGO_URL,
  NARANJA,
  NEGRO,
  contactoDeEmpresa,
  fiscalesDeEmpresa,
} from "./marca";

const COLOR_EXACTO = {
  WebkitPrintColorAdjust: "exact",
  printColorAdjust: "exact",
} as const;

export function CabeceraInstitucional({
  contenido,
  titulo,
  numero,
}: {
  contenido: ContenidoDocumento;
  titulo: string;
  /** Número, versión y emisión; `null` en una vista previa. */
  numero: { id: string; version: number; emision: string } | null;
}) {
  const { empresa } = contenido;
  const fiscales = fiscalesDeEmpresa(empresa);
  return (
    <header style={{ marginBottom: "0.7rem", ...COLOR_EXACTO }}>
      <div style={{ height: "3px", background: NARANJA, marginBottom: "0.9rem" }} />
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          gap: "1rem",
          flexWrap: "wrap",
        }}
      >
        <div style={{ flex: "1 1 240px", minWidth: 0 }}>
          {LOGO_URL ? (
            <img
              src={LOGO_URL}
              alt={empresa.nombre}
              style={{ maxHeight: "48px", maxWidth: "260px", objectFit: "contain" }}
            />
          ) : (
            <>
              <div
                style={{
                  fontSize: "18pt",
                  fontWeight: 700,
                  color: NEGRO,
                  lineHeight: 1.1,
                  textTransform: "uppercase",
                  overflowWrap: "anywhere",
                }}
              >
                {empresa.nombre}
              </div>
              <div
                style={{
                  fontSize: "7.5pt",
                  fontWeight: 700,
                  color: NARANJA,
                  letterSpacing: "0.04em",
                  marginTop: "2px",
                }}
              >
                SERVICIO TÉCNICO
              </div>
            </>
          )}
          <div style={{ marginTop: "0.45rem", fontSize: "8.5pt", color: GRIS_SUAVE }}>
            {contactoDeEmpresa(empresa).map((dato) => (
              <div key={dato} style={{ overflowWrap: "anywhere" }}>
                {dato}
              </div>
            ))}
          </div>
        </div>
        <div
          style={{
            flex: "0 1 270px",
            background: FONDO_SUAVE,
            borderLeft: `3px solid ${NARANJA}`,
            padding: "0.55rem 0.8rem",
            boxSizing: "border-box",
          }}
        >
          <div style={{ fontSize: "9pt", fontWeight: 700, color: NEGRO, textTransform: "uppercase" }}>
            {titulo}
          </div>
          <div style={{ fontSize: "15pt", fontWeight: 700, color: NEGRO, lineHeight: 1.2 }}>
            Orden {contenido.orden_id}
          </div>
          <div style={{ fontSize: "8.5pt", color: GRIS_SUAVE }}>
            {numero ? (
              <>
                <div>
                  N.º {numero.id} · versión {numero.version}
                </div>
                <div>Emisión: {numero.emision}</div>
              </>
            ) : (
              <div style={{ fontWeight: 700, color: NEGRO }}>VISTA PREVIA · NO EMITIDO</div>
            )}
            {fiscales.map((dato) => (
              <div key={dato}>{dato}</div>
            ))}
          </div>
        </div>
      </div>
      <div style={{ borderTop: "1px solid #c8c8c8", marginTop: "0.8rem" }} />
    </header>
  );
}

function Etiqueta({ children }: { children: ReactNode }) {
  return (
    <div style={{ fontSize: "7pt", fontWeight: 700, color: NARANJA, letterSpacing: "0.03em" }}>
      {children}
    </div>
  );
}

function Destacado({ children }: { children: ReactNode }) {
  return (
    <div style={{ fontSize: "10.5pt", fontWeight: 700, color: NEGRO, overflowWrap: "anywhere" }}>
      {children}
    </div>
  );
}

function Linea({ children }: { children: ReactNode }) {
  return (
    <div style={{ fontSize: "9pt", color: GRIS_SUAVE, overflowWrap: "anywhere" }}>{children}</div>
  );
}

/** Un dato: el rótulo (gris, chico) y el valor (negro), como en el PDF. */
function LineaDato({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <div style={{ fontSize: "9pt", color: NEGRO, overflowWrap: "anywhere" }}>
      <span style={{ fontSize: "7.5pt", fontWeight: 700, color: GRIS_SUAVE, marginRight: "0.35em" }}>
        {rotulo}
      </span>
      {children}
    </div>
  );
}

/** Cliente (o «Equipos RT») y Equipo, en el panel bajo la cabecera. */
export function PanelPartes({
  contenido,
  fechaIngreso,
}: {
  contenido: ContenidoDocumento;
  fechaIngreso: string;
}) {
  const { cliente, equipo } = contenido;
  const imeiNoDisponible =
    "imei_no_disponible" in contenido ? Boolean(contenido.imei_no_disponible) : false;
  const identificacion = identificacionDelEquipo(equipo, imeiNoDisponible);
  return (
    <section
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
        gap: "0.4rem 1.2rem",
        background: FONDO_SUAVE,
        padding: "0.6rem 0.8rem",
        marginBottom: "0.6rem",
        ...COLOR_EXACTO,
      }}
    >
      <div style={{ minWidth: 0 }}>
        {cliente ? (
          <>
            <Etiqueta>CLIENTE</Etiqueta>
            <Destacado>{cliente.nombre_apellido}</Destacado>
            {/* UX-06: si no se cargó el DNI, se dice; no se inventa. */}
            {cliente.dni ? <LineaDato rotulo="DNI">{cliente.dni}</LineaDato> : <Linea>sin DNI</Linea>}
            {cliente.telefono && <LineaDato rotulo="Tel.">{cliente.telefono}</LineaDato>}
            {cliente.email && <LineaDato rotulo="Email">{cliente.email}</LineaDato>}
          </>
        ) : (
          <>
            <Etiqueta>SECTOR SOLICITANTE</Etiqueta>
            <Destacado>Equipos RT</Destacado>
            {contenido.referencia_rt && (
              <LineaDato rotulo="Gestión RT">{contenido.referencia_rt}</LineaDato>
            )}
          </>
        )}
      </div>
      <div style={{ minWidth: 0 }}>
        <Etiqueta>EQUIPO</Etiqueta>
        <Destacado>{nombreEquipo(equipo)}</Destacado>
        <LineaDato rotulo={identificacion.etiqueta}>{identificacion.principal}</LineaDato>
        {/* Los mismos textos que el PDF (VAL-01, DEC-AJ-06). */}
        {!equipo.imei && equipo.identificador_provisional && (
          <LineaDato rotulo="IMEI">no disponible (el provisorio no es un IMEI)</LineaDato>
        )}
        {!equipo.imei && !equipo.identificador_provisional && imeiNoDisponible && (
          <LineaDato rotulo="IMEI">no disponible (identificador provisorio)</LineaDato>
        )}
        {equipo.capacidad && <LineaDato rotulo="Capacidad">{equipo.capacidad}</LineaDato>}
        {equipo.color && <LineaDato rotulo="Color">{equipo.color}</LineaDato>}
        {equipo.numero_serie && <LineaDato rotulo="N.º de serie">{equipo.numero_serie}</LineaDato>}
        <LineaDato rotulo="Ingreso">{fechaIngreso}</LineaDato>
      </div>
    </section>
  );
}
