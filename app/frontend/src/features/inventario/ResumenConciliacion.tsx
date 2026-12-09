/**
 * El resumen de una conciliación (P-40): estado general, impedimentos,
 * cuatro tarjetas, lo pendiente, lo que queda en cero y, cerrados, los
 * indicadores analíticos. Lo usan la vista previa, el resultado y el
 * historial; los números son los del backend.
 */

import type { ReactNode } from "react";

import type { ExcepcionPlan, Indicadores, LineaConciliacion } from "../../api/conciliaciones";
import { Boton, Etiqueta, colores } from "../../components/ui";
import { describirExcepcion, unidadesConSigno } from "./conciliacion";
import {
  type EstadoGeneral,
  type Pendientes,
  type ProductosEnCero,
  TEXTO_ESTADO_GENERAL,
  indicadoresAnaliticos,
  plural,
  sinDiferenciasTotales,
  textoEnCero,
  textoIdentidades,
} from "./presentacionConciliacion";

const COLOR_ESTADO: Record<EstadoGeneral, string> = {
  aplicable: colores.ok,
  con_excepciones: colores.alerta,
  no_aplicable: colores.error,
};

export function EstadoConciliacion({ estado, impedimentos }: { estado: EstadoGeneral; impedimentos: ExcepcionPlan[] }) {
  const { titulo, detalle } = TEXTO_ESTADO_GENERAL[estado];
  return (
    <div style={{ marginBottom: "0.75rem" }}>
      <div
        role={estado === "no_aplicable" ? "alert" : "status"}
        style={{ display: "flex", gap: "0.6rem", alignItems: "center", flexWrap: "wrap", fontSize: "0.9rem" }}
      >
        <Etiqueta color={COLOR_ESTADO[estado]}>{titulo}</Etiqueta>
        <span>{detalle}</span>
      </div>
      {impedimentos.length > 0 && (
        <ul style={{ listStyle: "none", padding: 0, margin: "0.5rem 0 0", display: "grid", gap: "0.4rem" }}>
          {impedimentos.map((e, i) => {
            const descripcion = describirExcepcion(e.codigo);
            return (
              <li
                key={`${e.codigo}-${i}`}
                style={{
                  border: `1px solid ${colores.error}`,
                  borderRadius: 8,
                  padding: "0.5rem 0.7rem",
                  background: "#fff5f5",
                  fontSize: "0.85rem",
                }}
              >
                <strong style={{ color: colores.error }}>{descripcion.titulo}</strong>
                <p style={{ margin: "0.2rem 0 0" }}>{e.mensaje}</p>
                {e.sugerencia && <p style={{ margin: "0.2rem 0 0", color: colores.suave }}>{e.sugerencia}</p>}
                {(descripcion.fecha || descripcion.resolver) && (
                  <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.4rem" }}>
                    {descripcion.resolver && (
                      <a href={descripcion.resolver.hash} className="rt-btn">
                        {descripcion.resolver.texto}
                      </a>
                    )}
                    {descripcion.fecha && <BotonFecha />}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

/** Lleva al campo de la fecha efectiva del recuento. */
export function BotonFecha() {
  return (
    <Boton
      variante="secundario"
      onClick={() => {
        const campo = document.getElementById("fecha-efectiva-conciliacion");
        campo?.scrollIntoView({ block: "center" });
        campo?.focus();
      }}
    >
      Revisar la fecha del recuento
    </Boton>
  );
}

function Tarjeta({ titulo, valor, detalle, color }: { titulo: string; valor: string; detalle: string; color?: string }) {
  return (
    <div style={{ border: `1px solid ${colores.borde}`, borderRadius: 8, padding: "0.7rem 0.9rem", background: "#fff" }}>
      <div style={{ fontSize: "0.8rem", color: colores.suave }}>{titulo}</div>
      <div style={{ fontSize: "1.6rem", fontWeight: 700, color: color ?? colores.texto }}>{valor}</div>
      <div style={{ fontSize: "0.78rem", color: colores.suave }}>{detalle}</div>
    </div>
  );
}

export function TarjetasResumen({ indicadores: i, historico = false }: { indicadores: Indicadores; historico?: boolean }) {
  const enProductos = (n: number) => `En ${plural(n, "producto", "productos")}`;
  return (
    <div style={{ display: "grid", gap: "0.6rem", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))" }}>
      <Tarjeta
        titulo="Productos sin diferencias"
        valor={String(sinDiferenciasTotales(i))}
        detalle="El recuento coincide con el sistema"
      />
      <Tarjeta
        titulo={historico ? "Productos ajustados" : "Productos a ajustar"}
        valor={String(i.productos_con_diferencias)}
        detalle={
          i.productos_con_diferencias
            ? `${plural(i.productos_con_ajuste_positivo, "suma", "suman")} y ${plural(i.productos_con_ajuste_negativo, "resta", "restan")}`
            : "Sin movimientos de stock"
        }
      />
      <Tarjeta
        titulo={historico ? "Unidades incorporadas" : "Unidades a incorporar"}
        valor={unidadesConSigno(i.unidades_ajuste_positivo, "+")}
        detalle={enProductos(i.productos_con_ajuste_positivo)}
        color={i.productos_con_ajuste_positivo ? colores.ok : undefined}
      />
      <Tarjeta
        titulo={historico ? "Unidades descontadas" : "Unidades a descontar"}
        valor={unidadesConSigno(i.unidades_ajuste_negativo, "−")}
        detalle={enProductos(i.productos_con_ajuste_negativo)}
        color={i.productos_con_ajuste_negativo ? colores.error : undefined}
      />
    </div>
  );
}

function Aviso({ children }: { children: ReactNode }) {
  return (
    <div
      style={{
        marginTop: "0.6rem",
        padding: "0.5rem 0.8rem",
        borderRadius: 8,
        border: `1px solid ${colores.alerta}`,
        background: "#fff8e6",
        fontSize: "0.85rem",
      }}
    >
      {children}
    </div>
  );
}

export const ID_PENDIENTES = "pendientes-conciliacion";

export function AvisoPendientes({
  pendientes,
  texto,
  conEnlace = true,
}: {
  pendientes: Pendientes;
  /** Qué pasa con ellos: «en excepción: no se ajustan». */
  texto: string;
  conEnlace?: boolean;
}) {
  const identidades = textoIdentidades(pendientes);
  if (!identidades) return null;
  return (
    <Aviso>
      <div style={{ display: "flex", gap: "0.6rem", alignItems: "center", flexWrap: "wrap" }}>
        <span>
          <strong>{identidades}</strong> {texto}
        </span>
        {conEnlace && (
          <Boton
            variante="secundario"
            onClick={() => {
              const panel = document.getElementById(ID_PENDIENTES);
              panel?.scrollIntoView({ block: "start", behavior: "smooth" });
              panel?.focus({ preventScroll: true });
            }}
          >
            Ver los pendientes
          </Boton>
        )}
      </div>
    </Aviso>
  );
}

function ListaProductos({ titulo, lineas }: { titulo: string; lineas: readonly LineaConciliacion[] }) {
  if (lineas.length === 0) return null;
  return (
    <>
      <div style={{ marginTop: "0.3rem", color: colores.suave }}>{titulo}</div>
      <ul style={{ margin: "0.1rem 0 0", paddingLeft: "1.1rem" }}>
        {lineas.map((l) => (
          <li key={l.numero}>
            <code>{l.producto_codigo}</code> {l.producto_nombre}
          </li>
        ))}
      </ul>
    </>
  );
}

/** Solo aparece si hay algo que advertir. */
export function AvisoEnCero({ enCero, historico = false }: { enCero: ProductosEnCero; historico?: boolean }) {
  const { total, protegidos } = enCero;
  const textoProtegidos = protegidos.length
    ? `Ausentes del PDF que no ${historico ? "se llevaron" : "se llevan"} a cero: ${protegidos.length} (están entre los pendientes).`
    : null;
  if (total === 0) {
    return textoProtegidos ? (
      <p style={{ margin: "0.6rem 0 0", fontSize: "0.82rem", color: colores.suave }}>{textoProtegidos}</p>
    ) : null;
  }
  const verbo = historico ? (total === 1 ? "quedó" : "quedaron") : total === 1 ? "quedará" : "quedarán";
  return (
    <Aviso>
      <details>
        <summary style={{ cursor: "pointer" }}>
          <strong>
            {plural(total, "producto", "productos")} {verbo} en cero
          </strong>
          : {textoEnCero(enCero)}.
        </summary>
        <div style={{ maxHeight: 240, overflowY: "auto" }}>
          <ListaProductos titulo="Con 0 en el PDF" lineas={enCero.informados} />
          <ListaProductos titulo="No figuran en el PDF" lineas={enCero.ausentes} />
          <ListaProductos titulo="Contados, y consumidos después del recuento" lineas={enCero.consumidos} />
        </div>
      </details>
      {textoProtegidos && <div style={{ marginTop: "0.25rem", color: colores.suave }}>{textoProtegidos}</div>}
    </Aviso>
  );
}

export function IndicadoresAnaliticos({
  indicadores: i,
  cargaInicial = false,
}: {
  indicadores: Indicadores;
  cargaInicial?: boolean;
}) {
  return (
    <details style={{ marginTop: "0.75rem", fontSize: "0.85rem" }}>
      <summary style={{ cursor: "pointer", fontWeight: 600 }}>
        {cargaInicial ? "Más datos" : "Indicadores de exactitud y cobertura"}
      </summary>
      <p style={{ margin: "0.4rem 0", color: colores.suave }}>
        {cargaInicial
          ? "La carga inicial coincide con el recuento por construcción: no mide la exactitud."
          : `De los ${sinDiferenciasTotales(i)} productos sin diferencias, la exactitud considera ${i.productos_sin_diferencias}: los otros ${i.productos_sin_existencias} no tienen stock ni se contaron.`}
      </p>
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", fontSize: "0.82rem" }}>
          <tbody>
            {indicadoresAnaliticos(i, cargaInicial).map((f) => (
              <tr key={f.titulo} style={{ borderTop: `1px solid ${colores.borde}`, verticalAlign: "top" }}>
                <th scope="row" style={{ textAlign: "left", fontWeight: 400, padding: "0.3rem 1rem 0.3rem 0" }}>
                  {f.titulo}
                </th>
                <td style={{ textAlign: "right", fontWeight: 700, whiteSpace: "nowrap", padding: "0.3rem 1rem 0.3rem 0" }}>
                  {f.valor}
                </td>
                <td style={{ color: colores.suave, padding: "0.3rem 0" }}>{f.explicacion}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
