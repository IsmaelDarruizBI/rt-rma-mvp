/**
 * La tabla de productos de una conciliación (P-40), en la vista previa y en
 * el historial: filtros, búsqueda y dos modalidades, simple y detallada.
 */

import { useEffect, useMemo, useState } from "react";

import { Boton, Etiqueta, colores, estiloInput } from "../../components/ui";
import {
  AYUDA_MARCA,
  type ColumnaOrden,
  type FiltroLineas,
  type Marca,
  type Orden,
  ORDEN_INICIAL,
  TEXTO_ESTADO,
  TEXTO_MARCA,
  VISTAS_RAPIDAS,
  type VistaRapida,
  cambiarOrden,
  cantidadTexto,
  conteosPorVista,
  diferenciaTexto,
  filtrarLineas,
  jerarquia,
  marcasDe,
  opcionesDeFiltro,
  ordenarLineas,
  porcentajeTexto,
} from "./conciliacion";
import { DetalleExcepcion } from "./ExcepcionesConciliacion";
import { type LineaVista, ajusteDe, stockResultante, textoAjuste, textoContado } from "./presentacionConciliacion";

const celda = { padding: "0.4rem 0.6rem 0.4rem 0", verticalAlign: "top" } as const;
const derecha = { ...celda, textAlign: "right" as const, whiteSpace: "nowrap" as const };
const suave = { margin: 0, fontSize: "0.8rem", color: colores.suave } as const;

type Modalidad = "simple" | "detallada";

interface Columna {
  id: ColumnaOrden;
  texto: string;
  derecha?: boolean;
  ayuda?: string;
}

function columnas(modalidad: Modalidad, historico: boolean): Columna[] {
  const producto: Columna = { id: "nombre", texto: "Producto y SKU" };
  const sistema: Columna = {
    id: "teorico",
    texto: "En sistema al recuento",
    derecha: true,
    ayuda: "Stock que tenía el sistema en el momento del recuento",
  };
  const contado: Columna = { id: "contada", texto: "Contado", derecha: true, ayuda: "Cantidad del PDF" };
  const diferencia: Columna = {
    id: "diferencia",
    texto: "Diferencia detectada",
    derecha: true,
    ayuda: "Contado menos sistema; en una excepción no se aplica",
  };
  const ajuste: Columna = {
    id: "ajuste",
    texto: historico ? "Ajuste aplicado" : "Ajuste a aplicar",
    derecha: true,
    ayuda: "El movimiento de stock",
  };
  const final: Columna = {
    id: "final",
    texto: "Stock resultante",
    derecha: true,
    ayuda: "Lo contado más los movimientos posteriores al recuento; si no se ajusta, el stock actual",
  };
  if (modalidad === "simple") return [producto, sistema, contado, diferencia, ajuste, final];
  return [
    producto,
    { id: "categoria", texto: "Clase › categoría" },
    sistema,
    contado,
    {
      id: "posteriores",
      texto: "Movimientos posteriores",
      derecha: true,
      ayuda: "Efecto de lo registrado después del recuento (se respeta)",
    },
    { id: "fisico", texto: historico ? "Físico antes" : "Físico actual", derecha: true },
    { id: "reservado", texto: "Reservado", derecha: true },
    diferencia,
    { id: "porcentaje", texto: "Dif. %", derecha: true, ayuda: "Diferencia sobre el stock del sistema; «—» si era 0" },
    ajuste,
    final,
    { id: "estado", texto: "Estado" },
  ];
}

const COLOR_MARCA: Record<Marca, string> = {
  CERO_INFORMADO: "#1d4ed8",
  CERO_POR_AUSENCIA: colores.alerta,
  EXCLUIDA: colores.suave,
  EXCEPCION: colores.alerta,
  CREADO_DESPUES: "#7c3aed",
  INACTIVO: colores.suave,
  LOTE: colores.suave,
};

const POR_PAGINA = 100;

function Opcion({ activa, onClick, children }: { activa: boolean; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      aria-pressed={activa}
      onClick={onClick}
      style={{
        padding: "0.3rem 0.65rem",
        borderRadius: 999,
        border: `1px solid ${colores.borde}`,
        background: activa ? colores.acento : "transparent",
        color: activa ? "#fff" : colores.texto,
        cursor: "pointer",
        fontSize: "0.8rem",
      }}
    >
      {children}
    </button>
  );
}

export function TablaLineas({
  lineas,
  historico = false,
  vistaInicial = "diferencias",
}: {
  lineas: LineaVista[];
  historico?: boolean;
  vistaInicial?: VistaRapida;
}) {
  const [vistaRapida, setVistaRapida] = useState<VistaRapida>(vistaInicial);
  const [modalidad, setModalidad] = useState<Modalidad>("simple");
  const [filtro, setFiltro] = useState<FiltroLineas>({});
  const [orden, setOrden] = useState<Orden>(ORDEN_INICIAL);
  const [abierta, setAbierta] = useState<number | null>(null);
  const [limite, setLimite] = useState(POR_PAGINA);
  const conteos = useMemo(() => conteosPorVista(lineas), [lineas]);
  const opciones = useMemo(() => opcionesDeFiltro(lineas), [lineas]);
  const visibles = useMemo(
    () => ordenarLineas(filtrarLineas(lineas, vistaRapida, filtro), orden),
    [lineas, vistaRapida, filtro, orden],
  );
  useEffect(() => setLimite(POR_PAGINA), [vistaRapida, filtro, orden]);
  const cols = columnas(modalidad, historico);
  const cambiarModalidad = (nueva: Modalidad) => {
    setModalidad(nueva);
    // No dejar ordenado por una columna que ya no se ve.
    if (!columnas(nueva, historico).some((c) => c.id === orden.columna)) setOrden(ORDEN_INICIAL);
  };
  const selector = (clave: keyof FiltroLineas, etiqueta: string, valores: string[]) => (
    <label style={{ fontSize: "0.75rem", color: colores.suave }}>
      {etiqueta}
      <select
        value={filtro[clave] ?? ""}
        onChange={(e) => setFiltro({ ...filtro, [clave]: e.target.value || undefined })}
        style={{ ...estiloInput, width: "auto", display: "block" }}
      >
        <option value="">Todas</option>
        {valores.map((v) => (
          <option key={v} value={v}>
            {v}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <div>
      <div
        role="group"
        aria-label="Filtros rápidos"
        style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap", marginBottom: "0.6rem" }}
      >
        {VISTAS_RAPIDAS.map(([valor, texto]) => (
          <Opcion key={valor} activa={vistaRapida === valor} onClick={() => setVistaRapida(valor)}>
            {`${texto} (${conteos[valor]})`}
          </Opcion>
        ))}
      </div>
      <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap", alignItems: "flex-end", marginBottom: "0.6rem" }}>
        <label style={{ flex: "1 1 220px", fontSize: "0.75rem", color: colores.suave }}>
          Buscar SKU o nombre
          <input
            value={filtro.texto ?? ""}
            onChange={(e) => setFiltro({ ...filtro, texto: e.target.value })}
            placeholder="Ej.: BAT, pantalla"
            style={estiloInput}
          />
        </label>
        {selector("clase", "Clase", opciones.clases)}
        {selector("categoria", "Categoría", opciones.categorias)}
        {selector("marca", "Marca", opciones.marcas)}
        <div
          role="group"
          aria-label="Modalidad de la tabla"
          style={{ display: "flex", gap: "0.35rem", paddingBottom: "0.2rem" }}
        >
          <Opcion activa={modalidad === "simple"} onClick={() => cambiarModalidad("simple")}>
            Simple
          </Opcion>
          <Opcion activa={modalidad === "detallada"} onClick={() => cambiarModalidad("detallada")}>
            Detallada
          </Opcion>
        </div>
      </div>
      {modalidad === "detallada" && <Leyenda />}
      {visibles.length === 0 ? (
        <SinResultados
          sinAjustes={vistaRapida === "diferencias" && conteos.diferencias === 0}
          historico={historico}
          excepciones={conteos.excepciones}
          total={conteos.todos}
          onVer={(vista) => {
            setFiltro({});
            setVistaRapida(vista);
          }}
        />
      ) : (
        <>
          <p style={{ ...suave, margin: "0.4rem 0" }}>
            {visibles.length} de {lineas.length}. Tocá una fila para ver el detalle.
          </p>
          <div style={{ overflowX: "auto" }}>
            <table
              style={{
                width: "100%",
                minWidth: modalidad === "simple" ? 640 : 1100,
                borderCollapse: "collapse",
                fontSize: "0.82rem",
              }}
            >
              <thead>
                <tr style={{ textAlign: "left", color: colores.suave }}>
                  {cols.map((c) => (
                    <th
                      key={c.id}
                      style={c.derecha ? { ...derecha, whiteSpace: "normal" } : celda}
                      title={c.ayuda}
                      aria-sort={orden.columna === c.id ? (orden.ascendente ? "ascending" : "descending") : undefined}
                    >
                      <button
                        type="button"
                        onClick={() => setOrden(cambiarOrden(orden, c.id))}
                        style={{
                          border: 0,
                          background: "transparent",
                          padding: 0,
                          color: "inherit",
                          font: "inherit",
                          textAlign: "inherit",
                          cursor: "pointer",
                          fontWeight: 600,
                        }}
                      >
                        {c.texto}
                        {orden.columna === c.id ? (orden.ascendente ? " ▲" : " ▼") : ""}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {visibles.slice(0, limite).map((linea) => (
                  <FilaLinea
                    key={linea.numero}
                    linea={linea}
                    columnas={cols}
                    detallada={modalidad === "detallada"}
                    historico={historico}
                    abierta={abierta === linea.numero}
                    onAbrir={() => setAbierta(abierta === linea.numero ? null : linea.numero)}
                  />
                ))}
              </tbody>
            </table>
          </div>
          {visibles.length > limite && (
            <div style={{ marginTop: "0.5rem" }}>
              <Boton variante="secundario" onClick={() => setLimite(limite + POR_PAGINA)}>
                {`Mostrar ${Math.min(POR_PAGINA, visibles.length - limite)} más`}
              </Boton>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function SinResultados({
  sinAjustes,
  historico,
  excepciones,
  total,
  onVer,
}: {
  sinAjustes: boolean;
  historico: boolean;
  excepciones: number;
  total: number;
  onVer: (vista: VistaRapida) => void;
}) {
  return (
    <div
      style={{
        padding: "1.2rem",
        textAlign: "center",
        border: `1px dashed ${colores.borde}`,
        borderRadius: 8,
        fontSize: "0.88rem",
      }}
    >
      <p style={{ margin: "0 0 0.6rem" }}>
        {sinAjustes
          ? historico
            ? "La conciliación no ajustó ningún producto."
            : "Ningún producto recibe un ajuste de stock."
          : "Nada coincide con los filtros elegidos."}
      </p>
      <div style={{ display: "flex", gap: "0.5rem", justifyContent: "center", flexWrap: "wrap" }}>
        {sinAjustes && excepciones > 0 && (
          <Boton variante="secundario" onClick={() => onVer("excepciones")}>
            {`Ver las excepciones (${excepciones})`}
          </Boton>
        )}
        <Boton variante="secundario" onClick={() => onVer("todos")}>
          {`Ver todo (${total})`}
        </Boton>
      </div>
    </div>
  );
}

function Leyenda() {
  const marcas: Marca[] = ["CERO_INFORMADO", "CERO_POR_AUSENCIA", "EXCLUIDA", "EXCEPCION", "CREADO_DESPUES"];
  return (
    <div
      style={{
        display: "flex",
        gap: "0.4rem",
        flexWrap: "wrap",
        fontSize: "0.75rem",
        color: colores.suave,
        alignItems: "center",
      }}
    >
      Referencias:
      {marcas.map((m) => (
        <span key={m} title={AYUDA_MARCA[m]}>
          <Etiqueta color={COLOR_MARCA[m]}>{TEXTO_MARCA[m]}</Etiqueta>
        </span>
      ))}
    </div>
  );
}

function FilaLinea({
  linea,
  columnas: cols,
  detallada,
  historico,
  abierta,
  onAbrir,
}: {
  linea: LineaVista;
  columnas: Columna[];
  detallada: boolean;
  historico: boolean;
  abierta: boolean;
  onAbrir: () => void;
}) {
  const excepcion = linea.estado === "EXCEPCION";
  const excluida = linea.estado === "EXCLUIDA";
  const marcas = detallada ? marcasDe(linea) : [];
  const sku = linea.producto_codigo ?? linea.sku_archivo ?? "—";
  const contenido = (id: ColumnaOrden) => {
    switch (id) {
      case "nombre":
        return (
          <td key={id} style={celda}>
            <div style={{ display: "flex", gap: "0.4rem" }}>
              <button
                type="button"
                aria-expanded={abierta}
                aria-label={`Detalle de ${sku}`}
                onClick={(evento) => {
                  evento.stopPropagation();
                  onAbrir();
                }}
                style={{
                  border: 0,
                  background: "transparent",
                  padding: 0,
                  font: "inherit",
                  color: "inherit",
                  cursor: "pointer",
                  alignSelf: "flex-start",
                }}
              >
                {abierta ? "▾" : "▸"}
              </button>
              <div>
                <div>{linea.producto_nombre ?? linea.nombre_archivo ?? "—"}</div>
                <code style={{ color: colores.suave, fontSize: "0.78rem" }}>{sku}</code>
                {marcas.length > 0 && (
                  <div style={{ display: "flex", gap: "0.25rem", flexWrap: "wrap", marginTop: "0.15rem" }}>
                    {marcas.map((m) => (
                      <span key={m} title={AYUDA_MARCA[m]}>
                        <Etiqueta color={COLOR_MARCA[m]}>{TEXTO_MARCA[m]}</Etiqueta>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </td>
        );
      case "categoria":
        return (
          <td key={id} style={{ ...celda, fontSize: "0.78rem" }}>
            {linea.producto_id === null ? "—" : (jerarquia(linea) ?? "Sin clasificar")}
          </td>
        );
      case "teorico":
        return (
          <td key={id} style={derecha}>
            {cantidadTexto(linea.teorico_al_corte)}
          </td>
        );
      case "contada":
        return (
          <td key={id} style={{ ...derecha, fontWeight: 600 }}>
            {textoContado(linea)}
          </td>
        );
      case "posteriores":
        return (
          <td key={id} style={derecha}>
            {linea.movimientos_posteriores === null ? "—" : diferenciaTexto(linea.movimientos_posteriores)}
          </td>
        );
      case "fisico":
        return (
          <td key={id} style={derecha}>
            {cantidadTexto(linea.fisico_antes)}
          </td>
        );
      case "reservado":
        return (
          <td key={id} style={derecha}>
            {cantidadTexto(linea.reservado)}
          </td>
        );
      case "diferencia":
        return (
          <td
            key={id}
            style={{ ...derecha, color: excepcion ? colores.suave : undefined }}
            title={excepcion ? "Informativa: no se aplica" : undefined}
          >
            {excluida ? "—" : diferenciaTexto(linea.diferencia)}
          </td>
        );
      case "porcentaje":
        return (
          <td key={id} style={derecha}>
            {excluida ? "—" : porcentajeTexto(linea.diferencia_porcentual)}
          </td>
        );
      case "ajuste": {
        const n = Number(ajusteDe(linea) ?? 0);
        const color = n > 0 ? colores.ok : n < 0 ? colores.error : excepcion ? colores.alerta : colores.suave;
        return (
          <td key={id} style={{ ...derecha, fontWeight: n ? 700 : 400, color }}>
            {textoAjuste(linea, historico)}
          </td>
        );
      }
      case "final":
        return (
          <td key={id} style={{ ...derecha, fontWeight: 600 }}>
            {cantidadTexto(stockResultante(linea))}
            {excepcion && linea.producto_id !== null && (
              <div style={{ ...suave, fontWeight: 400, fontSize: "0.75rem" }}>sin cambios</div>
            )}
          </td>
        );
      case "estado":
        return (
          <td key={id} style={{ ...celda, whiteSpace: "nowrap" }}>
            {TEXTO_ESTADO[linea.estado]}
          </td>
        );
      default:
        return <td key={id} style={celda} />;
    }
  };
  return (
    <>
      <tr
        onClick={onAbrir}
        style={{
          borderTop: `1px solid ${colores.borde}`,
          cursor: "pointer",
          background: excepcion ? "#fff8e6" : excluida ? colores.fondo : undefined,
          color: excluida ? colores.suave : undefined,
        }}
      >
        {cols.map((c) => contenido(c.id))}
      </tr>
      {abierta && (
        <tr>
          <td
            colSpan={cols.length}
            style={{ padding: "0.4rem 0.6rem 0.7rem", background: colores.fondo, fontSize: "0.8rem" }}
          >
            <DetalleLinea linea={linea} historico={historico} />
          </td>
        </tr>
      )}
    </>
  );
}

function enElPdf(linea: LineaVista): string {
  if (linea.estado === "EXCEPCION" && (linea.filasPdf.length > 0 || linea.presente_en_archivo)) {
    return linea.filasPdf.length <= 1 ? "1 fila, detallada abajo" : `${linea.filasPdf.length} filas, detalladas abajo`;
  }
  if (linea.presente_en_archivo) {
    return `fila ${linea.fila_archivo}: «${linea.sku_archivo}» ${linea.nombre_archivo ?? ""} (${linea.categoria_archivo ?? "—"})`;
  }
  return linea.estado === "EXCEPCION" ? "No figura; no se lleva a cero" : "No figura: cuenta 0";
}

function DetalleLinea({ linea, historico }: { linea: LineaVista; historico: boolean }) {
  const conProducto = linea.producto_id !== null;
  const filas: [string, string | null][] = [
    ["Producto", conProducto ? `${linea.producto_id} · ${linea.producto_codigo ?? ""}` : null],
    ["Clasificación", jerarquia(linea)],
    ["Marca fabricante", linea.marca_fabricante],
    ["En el PDF", enElPdf(linea)],
    [
      "Movimientos posteriores",
      conProducto && linea.movimientos_posteriores !== null ? diferenciaTexto(linea.movimientos_posteriores) : null,
    ],
    [historico ? "Físico antes" : "Físico actual", conProducto ? cantidadTexto(linea.fisico_antes) : null],
    ["Reservado", conProducto ? cantidadTexto(linea.reservado) : null],
    [historico ? "Disponible antes" : "Disponible actual", conProducto ? cantidadTexto(linea.disponible_antes) : null],
    [
      "Referencias",
      marcasDe(linea)
        .map((m) => AYUDA_MARCA[m])
        .join(" ") || null,
    ],
    ["Control", linea.control === "SIN_LOTE" || !linea.control ? null : linea.control],
    ["Activo", linea.activo === null ? null : linea.activo ? "Sí" : "No"],
    ["Exclusión", linea.exclusion_sku ? `${linea.exclusion_sku}: ${linea.exclusion_motivo ?? ""}` : null],
    ["Movimientos", (linea.movimientos ?? linea.movimientos_vinculados ?? []).join(", ") || null],
  ];
  return (
    <>
      <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "auto 1fr", gap: "0.15rem 0.8rem" }}>
        {filas
          .filter((f): f is [string, string] => f[1] !== null && f[1] !== "")
          .map(([t, v]) => (
            <div key={t} style={{ display: "contents" }}>
              <dt style={{ color: colores.suave }}>{t}</dt>
              <dd style={{ margin: 0 }}>{v}</dd>
            </div>
          ))}
      </dl>
      {linea.estado === "EXCEPCION" && (
        <div style={{ marginTop: "0.4rem" }}>
          <div style={{ color: colores.alerta, fontWeight: 600 }}>
            {historico ? "No se ajustó:" : "No se realizará ningún ajuste:"}
          </div>
          <DetalleExcepcion linea={linea} />
        </div>
      )}
    </>
  );
}
