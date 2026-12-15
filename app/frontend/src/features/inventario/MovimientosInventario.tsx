/**
 * REQ020 (DEC-AJ-92): vista global de Inventario con dos listados
 * separados, para no mezclar el stock con los datos maestros:
 *
 * - Movimientos de stock: el libro de movimientos existente (Órdenes,
 *   ingresos y ajustes), con filtros por período, producto, usuario y tipo.
 * - Cambios del catálogo: la auditoría existente de Productos, Categorías y
 *   Marcas (altas y modificaciones, campo a campo), sin poder editarlos.
 *
 * No registra nada ni recalcula: lo que no se registró se muestra como «No
 * registrado».
 */

import { useEffect, useMemo, useState } from "react";

import * as api from "../../api/inventario";
import type { CambioConfiguracion } from "../../api/configuracion";
import { Boton, Etiqueta, MensajeError, colores, estiloInput, fechaCorta } from "../../components/ui";
import type { MovimientoInventario, SituacionInsumo, TipoMovimientoInsumo, Usuario } from "../../types/api";
import { nombreDeUsuario } from "../ordenes-reparacion/DetalleOrden";
import type { ClasificacionInsumos } from "./clasificacion";
import {
  ETIQUETA_CAMPO_CATALOGO,
  ETIQUETA_ENTIDAD_CATALOGO,
  ETIQUETA_TIPO_MOVIMIENTO,
  type PeriodoPredefinido,
  agruparCambios,
  cantidadConSigno,
  filtrarCambios,
  filtrarMovimientos,
  ordenarMovimientos,
  origenDelMovimiento,
  periodoConsultado,
  textoStock,
} from "./movimientosGlobales";

type Vista = "stock" | "catalogo";

const celda = { padding: "0.4rem 0.5rem", verticalAlign: "top" as const };

export function MovimientosInventario({
  usuarios,
  insumos,
  clasificacion,
  verCatalogo,
  onVerProducto,
}: {
  usuarios: Usuario[];
  insumos: SituacionInsumo[] | null;
  clasificacion: ClasificacionInsumos;
  /** Quien consulta Productos o Categorías ve su auditoría (sin editar). */
  verCatalogo: boolean;
  onVerProducto: (insumoId: string) => void;
}) {
  const [vista, setVista] = useState<Vista>("stock");
  const [periodo, setPeriodo] = useState<PeriodoPredefinido>("30");
  const [rango, setRango] = useState({ desde: "", hasta: "" });
  const [insumoId, setInsumoId] = useState("");
  const [usuarioId, setUsuarioId] = useState("");
  const [tipo, setTipo] = useState<TipoMovimientoInsumo | "">("");
  const [recientesPrimero, setRecientesPrimero] = useState(true);
  const [movimientos, setMovimientos] = useState<MovimientoInventario[] | null>(null);
  const [cambios, setCambios] = useState<CambioConfiguracion[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Sin memo: el «hoy» se recalcula en cada render (la vista puede quedar
  // abierta de un día para otro). El efecto depende de los días, no del
  // objeto.
  const consultado = periodoConsultado(periodo, new Date(), rango);
  const { desde: consultadoDesde, hasta: consultadoHasta } = consultado;

  useEffect(() => {
    let vigente = true;
    setError(null);
    if (vista === "stock") {
      setMovimientos(null);
      api
        .consultarMovimientos({
          insumoId: insumoId || null,
          tipo: tipo || null,
          usuarioId: usuarioId || null,
          ...consultado,
        })
        .then(
          (leidos) =>
            vigente &&
            setMovimientos(
              filtrarMovimientos(leidos, {
                insumoId: insumoId || null,
                tipo: tipo || null,
                usuarioId: usuarioId || null,
                ...consultado,
              }),
            ),
        )
        .catch(() => vigente && setError("No se pudieron leer los movimientos."));
    } else {
      setCambios(null);
      api
        .listarCambiosCatalogo({ usuarioId: usuarioId || null, ...consultado })
        .then(
          (leidos) =>
            vigente && setCambios(filtrarCambios(leidos, { usuarioId: usuarioId || null, ...consultado })),
        )
        .catch(() => vigente && setError("No se pudieron leer los cambios del catálogo."));
    }
    return () => {
      vigente = false;
    };
  }, [vista, insumoId, tipo, usuarioId, consultadoDesde, consultadoHasta]);

  // La lista de Existencias puede venir filtrada (búsqueda, faltantes):
  // para el selector y los nombres se lee la lista completa.
  const [todos, setTodos] = useState<SituacionInsumo[] | null>(null);
  useEffect(() => {
    let vigente = true;
    api
      .listarInventario(null, false)
      .then((lista) => vigente && setTodos(lista))
      .catch(() => undefined);
    return () => {
      vigente = false;
    };
  }, []);
  const productos = todos ?? insumos;
  const porId = useMemo(
    () => new Map((productos ?? []).map((insumo) => [insumo.id, insumo])),
    [productos],
  );
  const nombreDeClave = (entidad: string, clave: string): string => {
    if (entidad === "INSUMO") return porId.get(clave)?.nombre ?? "";
    if (entidad === "CATEGORIA_INSUMO") {
      return clasificacion.categorias.find((categoria) => categoria.id === clave)?.nombre ?? "";
    }
    return clasificacion.fabricantes.find((fabricante) => fabricante.id === clave)?.nombre ?? "";
  };

  const filaFiltro = { display: "flex", gap: "0.6rem", flexWrap: "wrap" as const, alignItems: "flex-end" };
  const etiquetaFiltro = { display: "block", fontSize: "0.75rem", color: colores.suave };

  return (
    <div>
      <div role="tablist" style={{ display: "flex", gap: "0.4rem", marginBottom: "0.75rem" }}>
        <Boton variante={vista === "stock" ? "primario" : "secundario"} onClick={() => setVista("stock")}>
          Movimientos de stock
        </Boton>
        {verCatalogo && (
          <Boton
            variante={vista === "catalogo" ? "primario" : "secundario"}
            onClick={() => setVista("catalogo")}
          >
            Cambios del catálogo
          </Boton>
        )}
      </div>

      <div style={{ ...filaFiltro, marginBottom: "0.75rem" }}>
        <label>
          <span style={etiquetaFiltro}>Período</span>
          <select
            value={periodo}
            onChange={(evento) => setPeriodo(evento.target.value as PeriodoPredefinido)}
            style={estiloInput}
          >
            <option value="7">Últimos 7 días</option>
            <option value="30">Últimos 30 días</option>
            <option value="90">Últimos 90 días</option>
            <option value="personalizado">Rango personalizado</option>
          </select>
        </label>
        {periodo === "personalizado" && (
          <>
            <label>
              <span style={etiquetaFiltro}>Desde</span>
              <input
                type="date"
                value={rango.desde}
                onChange={(evento) => setRango({ ...rango, desde: evento.target.value })}
                style={estiloInput}
              />
            </label>
            <label>
              <span style={etiquetaFiltro}>Hasta</span>
              <input
                type="date"
                value={rango.hasta}
                onChange={(evento) => setRango({ ...rango, hasta: evento.target.value })}
                style={estiloInput}
              />
            </label>
          </>
        )}
        {vista === "stock" && (
          <label style={{ flex: "1 1 200px" }}>
            <span style={etiquetaFiltro}>Producto</span>
            <select value={insumoId} onChange={(evento) => setInsumoId(evento.target.value)} style={estiloInput}>
              <option value="">Todos</option>
              {(productos ?? []).map((insumo) => (
                <option key={insumo.id} value={insumo.id}>
                  {insumo.codigo} · {insumo.nombre}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          <span style={etiquetaFiltro}>Usuario</span>
          <select value={usuarioId} onChange={(evento) => setUsuarioId(evento.target.value)} style={estiloInput}>
            <option value="">Todos</option>
            {usuarios.map((usuario) => (
              <option key={usuario.id} value={usuario.id}>
                {usuario.nombre}
              </option>
            ))}
          </select>
        </label>
        {vista === "stock" && (
          <>
            <label>
              <span style={etiquetaFiltro}>Tipo de movimiento</span>
              <select
                value={tipo}
                onChange={(evento) => setTipo(evento.target.value as TipoMovimientoInsumo | "")}
                style={estiloInput}
              >
                <option value="">Todos</option>
                {Object.entries(ETIQUETA_TIPO_MOVIMIENTO).map(([codigo, texto]) => (
                  <option key={codigo} value={codigo}>
                    {texto}
                  </option>
                ))}
              </select>
            </label>
            <Boton variante="secundario" onClick={() => setRecientesPrimero(!recientesPrimero)}>
              {recientesPrimero ? "Más recientes primero" : "Más antiguos primero"}
            </Boton>
          </>
        )}
      </div>

      {error && <MensajeError mensaje={error} />}

      {vista === "stock" ? (
        movimientos === null ? (
          !error && <p style={{ fontSize: "0.85rem", color: colores.suave }}>Cargando movimientos…</p>
        ) : movimientos.length === 0 ? (
          <p style={{ fontSize: "0.85rem", color: colores.suave }}>No hay movimientos con estos filtros.</p>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <p style={{ margin: "0 0 0.4rem", fontSize: "0.8rem", color: colores.suave }}>
              {movimientos.length} movimiento(s).
            </p>
            <table style={{ width: "100%", minWidth: 1050, borderCollapse: "collapse", fontSize: "0.82rem" }}>
              <thead>
                <tr style={{ textAlign: "left", color: colores.suave }}>
                  <th style={celda}>Fecha y hora</th>
                  <th style={celda}>Usuario</th>
                  <th style={celda}>Producto</th>
                  <th style={celda}>Tipo</th>
                  <th style={{ ...celda, textAlign: "right" }}>Cantidad</th>
                  <th style={celda}>Stock anterior → posterior</th>
                  <th style={celda}>Motivo</th>
                  <th style={celda}>Origen</th>
                </tr>
              </thead>
              <tbody>
                {ordenarMovimientos(movimientos, recientesPrimero).map((movimiento) => {
                  const insumo = porId.get(movimiento.insumo_id);
                  const origen = origenDelMovimiento(movimiento);
                  return (
                    <tr key={movimiento.id} style={{ borderTop: `1px solid ${colores.borde}` }}>
                      <td style={{ ...celda, whiteSpace: "nowrap" }}>{fechaCorta(movimiento.fecha)}</td>
                      <td style={{ ...celda, whiteSpace: "nowrap" }}>
                        {movimiento.usuario_id
                          ? nombreDeUsuario(usuarios, movimiento.usuario_id)
                          : "Sistema (proceso)"}
                      </td>
                      <td style={celda}>
                        <button
                          type="button"
                          onClick={() => onVerProducto(movimiento.insumo_id)}
                          style={{ background: "none", border: 0, padding: 0, color: colores.acento, cursor: "pointer", textAlign: "left" }}
                        >
                          {insumo ? `${insumo.codigo} · ${insumo.nombre}` : movimiento.insumo_id}
                        </button>
                      </td>
                      <td style={{ ...celda, whiteSpace: "nowrap" }}>
                        <Etiqueta color={movimiento.origen === "INVENTARIO" ? colores.acento : colores.suave}>
                          {ETIQUETA_TIPO_MOVIMIENTO[movimiento.tipo] ?? movimiento.tipo}
                        </Etiqueta>
                      </td>
                      <td style={{ ...celda, textAlign: "right", fontWeight: 600 }}>
                        {cantidadConSigno(movimiento)}
                      </td>
                      <td style={{ ...celda, whiteSpace: "nowrap" }}>{textoStock(movimiento)}</td>
                      <td style={{ ...celda, color: colores.suave }}>
                        {movimiento.observacion ?? ""}
                        {movimiento.observaciones ? (
                          <div style={{ fontSize: "0.78rem" }}>Obs.: {movimiento.observaciones}</div>
                        ) : null}
                      </td>
                      <td style={{ ...celda, whiteSpace: "nowrap" }}>
                        {origen.ordenId ? (
                          <a href={`#/ordenes/${encodeURIComponent(origen.ordenId)}`}>{origen.texto}</a>
                        ) : (
                          origen.texto
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )
      ) : cambios === null ? (
        !error && <p style={{ fontSize: "0.85rem", color: colores.suave }}>Cargando cambios…</p>
      ) : cambios.length === 0 ? (
        <p style={{ fontSize: "0.85rem", color: colores.suave }}>
          No hay altas ni modificaciones de Productos, Categorías o Marcas con estos filtros.
        </p>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", minWidth: 900, borderCollapse: "collapse", fontSize: "0.82rem" }}>
            <thead>
              <tr style={{ textAlign: "left", color: colores.suave }}>
                <th style={celda}>Fecha y hora</th>
                <th style={celda}>Usuario</th>
                <th style={celda}>Qué</th>
                <th style={celda}>Operación</th>
                <th style={celda}>Datos (anterior → nuevo)</th>
              </tr>
            </thead>
            <tbody>
              {agruparCambios(cambios).map((operacion) => {
                const nombre = nombreDeClave(operacion.entidad, operacion.clave);
                return (
                  <tr
                    key={`${operacion.entidad}-${operacion.clave}-${operacion.fecha}-${operacion.usuarioId}`}
                    style={{ borderTop: `1px solid ${colores.borde}` }}
                  >
                    <td style={{ ...celda, whiteSpace: "nowrap" }}>{fechaCorta(operacion.fecha)}</td>
                    <td style={{ ...celda, whiteSpace: "nowrap" }}>
                      {nombreDeUsuario(usuarios, operacion.usuarioId)}
                    </td>
                    <td style={celda}>
                      {ETIQUETA_ENTIDAD_CATALOGO[operacion.entidad] ?? operacion.entidad}{" "}
                      <strong>{operacion.clave}</strong>
                      {nombre ? ` · ${nombre}` : ""}
                    </td>
                    <td style={celda}>
                      <Etiqueta color={operacion.clase === "Alta" ? colores.ok : colores.acento}>
                        {operacion.clase}
                      </Etiqueta>
                    </td>
                    <td style={{ ...celda, color: colores.suave }}>
                      {operacion.cambios.map((cambio) => (
                        <div key={cambio.campo}>
                          {ETIQUETA_CAMPO_CATALOGO[cambio.campo] ?? cambio.campo}: {cambio.valor_anterior ?? "—"} → {cambio.valor_nuevo ?? "—"}
                        </div>
                      ))}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
