/**
 * Dashboard operativo RMA (REQ022, DEC-AJ-95, D-E5-01..15).
 *
 * Tres alcances temporales, siempre rotulados:
 *   «Hoy»               flujo del día calendario de Córdoba;
 *   «Situación actual»  foto del instante (pendientes y su etapa);
 *   «Período»           flujo del rango elegido (gráfico y resumen).
 * Los filtros de origen, técnico y tipo valen para todos los bloques; el
 * período, solo para el gráfico y su resumen.
 *
 * Todos los números vienen del servidor (agregados en PostgreSQL); cada
 * número y su lista en el histórico salen de la misma definición, así que
 * el total del histórico coincide con el número que se tocó.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../../../api/client";
import {
  descargarCsvDashboard,
  obtenerEtapasDashboard,
  obtenerHistoricoDashboard,
  obtenerOpcionesDashboard,
  obtenerResumenDashboard,
  obtenerSerieDashboard,
} from "../../../api/reportes";
import { puede } from "../../../lib/roles";
import type { Usuario } from "../../../types/api";
import { ESTADO_WORKFLOW, ORIGEN, SITUACION } from "../../ordenes-reparacion/etiquetas";
import { BarrasHorizontales, COLOR_CERRADAS, COLOR_INGRESADAS, GraficoLineas, Sparkline } from "./graficos";
import {
  CIERRE_ETIQUETA,
  type ColumnaOrden,
  type EtapasDashboard,
  type FiltrosDashboard,
  type HistoricoDashboard,
  NOMBRE_GRANULARIDAD,
  type OpcionesDashboard,
  type OrigenOrden,
  type Profundizacion,
  type Rango,
  type ResumenDashboard,
  SIN_FILTROS,
  type SerieDashboard,
  claveDe,
  desgloseCierres,
  diaLocal,
  etiquetaBalde,
  fechaCorta,
  fechaHora,
  fechaLarga,
  filtrosActivos,
  horaLocal,
  periodoDe,
  porcentaje,
  sumarDias,
  textoEspera,
  unDecimal,
  variacion,
} from "./modelo";
import "./dashboard.css";

const POR_PAGINA = 25;
const TODOS_LOS_ROLES = ["RECEPCION", "TECNICO", "COORDINADOR_RMA", "ADMINISTRADOR"];

class SinPermiso extends Error {}

function mensajeDe(causa: unknown): string {
  return causa instanceof Error ? causa.message : String(causa);
}

/** Pedido con estado: datos, error y si está cargando (sin parpadeo). */
function usePedido<T>(pedir: () => Promise<T>, dependencias: unknown[], onSinPermiso: () => void) {
  const [datos, setDatos] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(true);
  useEffect(() => {
    let vigente = true;
    setCargando(true);
    pedir()
      .then((d) => {
        if (!vigente) return;
        setDatos(d);
        setError(null);
      })
      .catch((causa: unknown) => {
        if (!vigente) return;
        // Sin datos viejos: con otros filtros, mostrarlos sería engañoso.
        setDatos(null);
        if (causa instanceof ApiError && causa.status === 403) onSinPermiso();
        else setError(mensajeDe(causa));
      })
      .finally(() => vigente && setCargando(false));
    return () => {
      vigente = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, dependencias);
  return { datos, error, cargando };
}

function Delta({
  actual,
  anterior,
  subirEsBueno,
  contra,
}: {
  actual: number;
  anterior: number;
  subirEsBueno: boolean | null;
  contra: string;
}) {
  const { signo, valor } = variacion(actual, anterior);
  if (signo === "igual") return <span className="rd-delta">= {contra}</span>;
  const sube = signo === "sube";
  const clase =
    subirEsBueno === null ? "rd-delta" : sube === subirEsBueno ? "rd-delta rd-delta--bien" : "rd-delta rd-delta--mal";
  return (
    <span className={clase}>
      <span aria-hidden="true">{sube ? "▲" : "▼"}</span> {sube ? "+" : "−"}
      {valor} {contra}
    </span>
  );
}

function Kpi({
  titulo,
  valor,
  pie,
  extra,
  onClick,
  activo,
}: {
  titulo: string;
  valor: number | string;
  pie?: React.ReactNode;
  extra?: React.ReactNode;
  onClick: () => void;
  activo: boolean;
}) {
  return (
    <button
      type="button"
      className={`rd-kpi${activo ? " rd-kpi--activo" : ""}`}
      onClick={onClick}
      aria-pressed={activo}
      title="Ver estas Órdenes en el histórico"
    >
      <span className="rd-kpi__titulo">{titulo}</span>
      <span className="rd-kpi__fila">
        <span className="rd-kpi__valor">{valor}</span>
        {extra}
      </span>
      {pie && <span className="rd-kpi__pie">{pie}</span>}
    </button>
  );
}

export function VistaSinPermiso() {
  return (
    <section className="rt-tarjeta rd-sin-permiso" role="alert">
      <h2>No tenés permiso para ver los reportes</h2>
      <p>
        El dashboard operativo requiere el permiso «Consultar reportes». Si lo necesitás, pedíselo a Administración.
      </p>
    </section>
  );
}

export function DashboardOperativo({ actor }: { actor?: Usuario | null }) {
  const permitido = puede(actor ?? null, "REPORTES_CONSULTAR", TODOS_LOS_ROLES);
  const verOrden = puede(actor ?? null, "ORDENES_CONSULTAR", TODOS_LOS_ROLES);
  const [sinPermiso, setSinPermiso] = useState(!permitido);
  const marcarSinPermiso = useCallback(() => setSinPermiso(true), []);

  const [filtros, setFiltros] = useState<FiltrosDashboard>(SIN_FILTROS);
  const [rango, setRango] = useState<Rango>("30");
  const hoyNavegador = diaLocal(new Date().toISOString());
  const [desdeCustom, setDesdeCustom] = useState(sumarDias(hoyNavegador, -59));
  const [hastaCustom, setHastaCustom] = useState(hoyNavegador);
  const [drill, setDrill] = useState<Profundizacion | null>(null);
  const [punto, setPunto] = useState<number | null>(null);
  const [texto, setTexto] = useState("");
  const [busqueda, setBusqueda] = useState("");
  const [orden, setOrden] = useState<{ col: ColumnaOrden; desc: boolean }>({ col: "creada_en", desc: true });
  const [pagina, setPagina] = useState(1);
  const [descargando, setDescargando] = useState(false);
  const [errorCsv, setErrorCsv] = useState<string | null>(null);
  const historicoRef = useRef<HTMLElement>(null);

  // La búsqueda pega en el servidor: se espera a que el usuario deje de tipear.
  useEffect(() => {
    const espera = window.setTimeout(() => {
      setBusqueda(texto);
      setPagina(1);
    }, 300);
    return () => window.clearTimeout(espera);
  }, [texto]);

  const opciones = usePedido<OpcionesDashboard>(
    () => (sinPermiso ? Promise.reject(new SinPermiso()) : obtenerOpcionesDashboard()),
    [sinPermiso],
    marcarSinPermiso,
  );
  const resumen = usePedido<ResumenDashboard>(
    () => (sinPermiso ? Promise.reject(new SinPermiso()) : obtenerResumenDashboard(filtros)),
    [sinPermiso, filtros],
    marcarSinPermiso,
  );
  const etapas = usePedido<EtapasDashboard>(
    () => (sinPermiso ? Promise.reject(new SinPermiso()) : obtenerEtapasDashboard(filtros)),
    [sinPermiso, filtros],
    marcarSinPermiso,
  );

  const hoy = resumen.datos?.hoy ?? hoyNavegador;
  const { desde, hasta } = rango === "custom" ? { desde: desdeCustom, hasta: hastaCustom } : periodoDe(rango, hoy);
  const serie = usePedido<SerieDashboard>(
    () => (sinPermiso ? Promise.reject(new SinPermiso()) : obtenerSerieDashboard(filtros, desde, hasta)),
    [sinPermiso, filtros, desde, hasta],
    marcarSinPermiso,
  );
  const pedidoHistorico = {
    profundizacion: drill,
    busqueda,
    orden: orden.col,
    descendente: orden.desc,
  };
  const historico = usePedido<HistoricoDashboard>(
    () =>
      sinPermiso
        ? Promise.reject(new SinPermiso())
        : obtenerHistoricoDashboard(filtros, { ...pedidoHistorico, pagina, porPagina: POR_PAGINA }),
    [sinPermiso, filtros, claveDe(drill), busqueda, orden.col, orden.desc, pagina],
    marcarSinPermiso,
  );

  if (sinPermiso) return <VistaSinPermiso />;

  const profundizar = (p: Profundizacion | null) => {
    setDrill(p);
    setPagina(1);
    // El total del histórico tiene que coincidir con el número tocado.
    if (p) {
      setTexto("");
      setBusqueda("");
    }
    if (p) historicoRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const cambiarFiltro = (parcial: Partial<FiltrosDashboard>) => {
    setFiltros((f) => ({ ...f, ...parcial }));
    setPagina(1);
    setPunto(null);
  };
  const ordenarPor = (col: ColumnaOrden) => {
    setOrden((o) => (o.col === col ? { col, desc: !o.desc } : { col, desc: true }));
    setPagina(1);
  };
  const activo = (p: Profundizacion) => claveDe(drill) === claveDe(p);

  const descargarCsv = async () => {
    setDescargando(true);
    setErrorCsv(null);
    try {
      const blob = await descargarCsvDashboard(filtros, pedidoHistorico);
      const enlace = document.createElement("a");
      enlace.href = URL.createObjectURL(blob);
      enlace.download = `ordenes-${hoy}.csv`;
      enlace.click();
      window.setTimeout(() => URL.revokeObjectURL(enlace.href), 1000);
    } catch (causa) {
      if (causa instanceof ApiError && causa.status === 403) setSinPermiso(true);
      else setErrorCsv(mensajeDe(causa));
    } finally {
      setDescargando(false);
    }
  };

  const r = resumen.datos;
  const s = serie.datos;
  const e = etapas.datos;
  const h = historico.datos;
  const granularidad = s?.granularidad ?? "dia";
  const nombreBalde = NOMBRE_GRANULARIDAD[granularidad];
  const puntoElegido = punto !== null && s ? (s.puntos[punto] ?? null) : null;
  const paginas = h ? Math.max(1, Math.ceil(h.total / POR_PAGINA)) : 1;
  const cantidadFiltros = filtrosActivos(filtros);

  const kpiHoy = (tipo: "ingresadas" | "cerradas" | "anuladas", etiqueta: string): Profundizacion => ({
    tipo,
    desde: hoy,
    hasta: hoy,
    etiqueta,
  });
  const pendientes: Profundizacion = { tipo: "pendientes", etiqueta: "Pendientes (situación actual)" };
  const listas: Profundizacion = {
    tipo: "codigos",
    situaciones: ["LISTA_PARA_ENTREGAR"],
    etiqueta: "Listas para entregar (situación actual)",
  };
  const contraAyer = r ? `vs. ayer a las ${horaLocal(r.ayer_hasta)}` : "vs. ayer";

  const encabezado = (col: ColumnaOrden, nombre: string) => (
    <th aria-sort={orden.col === col ? (orden.desc ? "descending" : "ascending") : "none"}>
      <button type="button" className="rd-orden" onClick={() => ordenarPor(col)}>
        {nombre}
        <span aria-hidden="true">{orden.col === col ? (orden.desc ? " ↓" : " ↑") : ""}</span>
      </button>
    </th>
  );

  return (
    <div className="rd-dashboard">
      {/* Filtros: una fila, arriba de todo. */}
      <section className="rd-filtros rt-tarjeta" aria-label="Filtros">
        <div className="rd-filtros__grupo">
          <span className="rd-filtros__rotulo">Período del gráfico</span>
          <div className="rd-segmentado" role="group" aria-label="Período">
            {(["7", "30", "90", "custom"] as Rango[]).map((valor) => (
              <button
                key={valor}
                type="button"
                aria-pressed={rango === valor}
                onClick={() => {
                  setRango(valor);
                  setPunto(null);
                }}
              >
                {valor === "custom" ? "Rango" : `${valor} días`}
              </button>
            ))}
          </div>
          {rango === "custom" && (
            <span className="rd-rango">
              <input
                type="date"
                value={desdeCustom}
                max={hastaCustom}
                onChange={(ev) => ev.target.value && setDesdeCustom(ev.target.value)}
                aria-label="Desde"
              />
              <span>a</span>
              <input
                type="date"
                value={hastaCustom}
                min={desdeCustom}
                max={hoy}
                onChange={(ev) => ev.target.value && setHastaCustom(ev.target.value)}
                aria-label="Hasta"
              />
            </span>
          )}
        </div>
        <label className="rd-filtros__grupo">
          <span className="rd-filtros__rotulo">Origen</span>
          <select value={filtros.origen} onChange={(ev) => cambiarFiltro({ origen: ev.target.value as OrigenOrden | "" })}>
            <option value="">Todos</option>
            {(["CLIENTE_EXTERNO", "RT_INTERNO", "RMA_GARANTIA_REPARACION"] as OrigenOrden[]).map((o) => (
              <option key={o} value={o}>
                {ORIGEN[o]}
              </option>
            ))}
          </select>
        </label>
        {/* REQ024 (DEC-AJ-100): informativo. */}
        <label className="rd-filtros__grupo">
          <span className="rd-filtros__rotulo">Es una garantía</span>
          <select
            value={filtros.garantia ?? ""}
            onChange={(ev) => cambiarFiltro({ garantia: ev.target.value as "" | "true" | "false" })}
          >
            <option value="">Todas</option>
            <option value="true">Sí</option>
            <option value="false">No</option>
          </select>
        </label>
        <label className="rd-filtros__grupo">
          <span className="rd-filtros__rotulo">Técnico</span>
          <select value={filtros.tecnico} onChange={(ev) => cambiarFiltro({ tecnico: ev.target.value })}>
            <option value="">Todos</option>
            {(opciones.datos?.tecnicos ?? []).map((t) => (
              <option key={t.valor} value={t.valor}>
                {t.nombre}
              </option>
            ))}
          </select>
        </label>
        <label className="rd-filtros__grupo">
          <span className="rd-filtros__rotulo">Tipo de reparación</span>
          <select value={filtros.tipo} onChange={(ev) => cambiarFiltro({ tipo: ev.target.value })}>
            <option value="">Todos</option>
            {(opciones.datos?.tipos ?? []).map((t) => (
              <option key={t.valor} value={t.valor}>
                {t.nombre}
              </option>
            ))}
          </select>
        </label>
        {cantidadFiltros > 0 && (
          <button type="button" className="rt-btn rt-btn--fantasma" onClick={() => cambiarFiltro(SIN_FILTROS)}>
            Limpiar filtros ({cantidadFiltros})
          </button>
        )}
        <span className="rd-filtros__nota">
          {r ? `Actualizado ${fechaHora(r.generado_en)} (hora de Córdoba)` : "Cargando…"}
        </span>
      </section>

      {/* Bloque A: KPIs, con su alcance rotulado. */}
      {resumen.error && !r ? (
        <p className="rt-tarjeta rd-estado rd-estado--error" role="alert">
          No se pudieron cargar los indicadores: {resumen.error}
        </p>
      ) : (
        <div className={`rd-kpis${resumen.cargando && r ? " rd-cargando" : ""}`}>
          <section className="rd-grupo-kpi" aria-label="Hoy">
            <h2 className="rd-grupo-kpi__titulo">Hoy · {fechaLarga(hoy)}</h2>
            <div className="rd-grupo-kpi__fila">
              <Kpi
                titulo="Ingresadas hoy"
                valor={r ? r.ingresadas_hoy : "…"}
                extra={r && <Sparkline valores={r.minigrafico.ingresadas} acento={COLOR_INGRESADAS} />}
                pie={r && <Delta actual={r.ingresadas_hoy} anterior={r.ingresadas_ayer} subirEsBueno={null} contra={contraAyer} />}
                activo={activo(kpiHoy("ingresadas", ""))}
                onClick={() => profundizar(kpiHoy("ingresadas", "Ingresadas hoy"))}
              />
              <Kpi
                titulo="Cerradas hoy"
                valor={r ? r.cierres_hoy.total : "…"}
                extra={r && <Sparkline valores={r.minigrafico.cerradas} acento={COLOR_CERRADAS} />}
                pie={
                  r && (
                    <>
                      <Delta actual={r.cierres_hoy.total} anterior={r.cierres_ayer.total} subirEsBueno={true} contra={contraAyer} />
                      <br />
                      {desgloseCierres(r.cierres_hoy)}
                    </>
                  )
                }
                activo={activo(kpiHoy("cerradas", ""))}
                onClick={() => profundizar(kpiHoy("cerradas", "Cerradas hoy"))}
              />
            </div>
            {r && r.anuladas_hoy > 0 && (
              <button
                type="button"
                className={`rd-enlace-kpi${activo(kpiHoy("anuladas", "")) ? " rd-enlace-kpi--activo" : ""}`}
                onClick={() => profundizar(kpiHoy("anuladas", "Anuladas hoy"))}
              >
                {r.anuladas_hoy} {r.anuladas_hoy === 1 ? "anulada" : "anuladas"} hoy (el equipo puede seguir en el local)
              </button>
            )}
          </section>
          <section className="rd-grupo-kpi" aria-label="Situación actual">
            <h2 className="rd-grupo-kpi__titulo">Situación actual</h2>
            <div className="rd-grupo-kpi__fila">
              <Kpi
                titulo="Pendientes"
                valor={r ? r.pendientes : "…"}
                pie={r && <Delta actual={r.pendientes} anterior={r.pendientes_ayer} subirEsBueno={false} contra={contraAyer} />}
                activo={activo(pendientes)}
                onClick={() => profundizar(pendientes)}
              />
              <Kpi
                titulo="Listas para entregar"
                valor={r ? r.listas_para_entregar.cantidad : "…"}
                pie={
                  r && (
                    <>
                      {textoEspera(r.listas_para_entregar)}
                      {r.listas_para_entregar.de_equipos_rt > 0 &&
                        ` · ${r.listas_para_entregar.de_equipos_rt} de Equipos RT, listas para devolver a Gestión RT`}
                      {r.listas_para_entregar.con_tramite_previo > 0 &&
                        ` · ${r.listas_para_entregar.con_tramite_previo} más con aviso, cobro o verificación pendiente`}
                    </>
                  )
                }
                activo={activo(listas)}
                onClick={() => profundizar(listas)}
              />
            </div>
          </section>
        </div>
      )}

      {/* Bloque B: evolución temporal del período. */}
      <div className="rd-fila rd-fila--2-1">
        <section className={`rt-tarjeta${serie.cargando && s ? " rd-cargando" : ""}`}>
          <header className="rd-tarjeta__cabecera">
            <div>
              <h3 className="rd-titulo">Órdenes ingresadas y cerradas</h3>
              <p className="rd-subtitulo">
                Período {fechaLarga(desde)} a {fechaLarga(hasta)} · por {nombreBalde}
              </p>
            </div>
            <div className="rd-leyenda" aria-label="Leyenda">
              <span>
                <i className="rd-clave-linea" style={{ background: COLOR_INGRESADAS }} /> Ingresadas
              </span>
              <span>
                <i className="rd-clave-linea" style={{ background: COLOR_CERRADAS }} /> Cerradas
              </span>
            </div>
          </header>
          {serie.error ? (
            <p className="rd-estado rd-estado--error" role="alert">
              No se pudo cargar el gráfico: {serie.error}
            </p>
          ) : !s ? (
            <p className="rd-estado">Cargando el gráfico…</p>
          ) : (
            <>
              <GraficoLineas
                descripcion="Órdenes ingresadas y cerradas en el período"
                etiquetas={s.puntos.map((p) => fechaCorta(p.desde))}
                etiquetasLargas={s.puntos.map((p) => etiquetaBalde(p, granularidad))}
                series={[
                  { nombre: "ingresadas", color: COLOR_INGRESADAS, valores: s.puntos.map((p) => p.ingresadas) },
                  { nombre: "cerradas", color: COLOR_CERRADAS, valores: s.puntos.map((p) => p.cerradas) },
                ]}
                onElegir={(i) => setPunto(i)}
              />
              {puntoElegido ? (
                <div className="rd-seleccion">
                  <span>
                    <strong>{etiquetaBalde(puntoElegido, granularidad)}</strong>: {puntoElegido.ingresadas} ingresadas ·{" "}
                    {puntoElegido.cerradas} cerradas ({desgloseCierres({ ...puntoElegido, total: puntoElegido.cerradas, exitosas: 0 })})
                  </span>
                  <span className="rd-seleccion__acciones">
                    <button
                      type="button"
                      className="rt-btn"
                      onClick={() =>
                        profundizar({
                          tipo: "ingresadas",
                          desde: puntoElegido.desde,
                          hasta: puntoElegido.hasta,
                          etiqueta: `Ingresadas · ${etiquetaBalde(puntoElegido, granularidad)}`,
                        })
                      }
                    >
                      Ver ingresadas
                    </button>
                    <button
                      type="button"
                      className="rt-btn"
                      onClick={() =>
                        profundizar({
                          tipo: "cerradas",
                          desde: puntoElegido.desde,
                          hasta: puntoElegido.hasta,
                          etiqueta: `Cerradas · ${etiquetaBalde(puntoElegido, granularidad)}`,
                        })
                      }
                    >
                      Ver cerradas
                    </button>
                  </span>
                </div>
              ) : (
                <p className="rd-ayuda">Tocá una fecha del gráfico para ver sus Órdenes.</p>
              )}
              <dl className="rd-resumen">
                <div>
                  <dt>Ingresadas</dt>
                  <dd>{s.resumen.ingresadas}</dd>
                </div>
                <div>
                  <dt>Cerradas</dt>
                  <dd>{s.resumen.cierres.total}</dd>
                  <dd className="rd-resumen__nota">
                    {s.resumen.cierres.exitosas} con éxito · {s.resumen.cierres.canceladas} canceladas
                  </dd>
                </div>
                <div>
                  <dt>Cierres por ingreso</dt>
                  <dd>
                    {s.resumen.cierres_por_ingreso === null
                      ? "—"
                      : s.resumen.cierres_por_ingreso.toLocaleString("es-AR", { maximumFractionDigits: 2 })}
                  </dd>
                  <dd className="rd-resumen__nota">más de 1: bajan los pendientes</dd>
                </div>
                <div>
                  <dt>Resolución (mediana)</dt>
                  <dd>{unDecimal(s.resumen.mediana_resolucion_dias)} días</dd>
                  <dd className="rd-resumen__nota">
                    {s.resumen.resueltas_para_mediana} cierres con éxito · hasta «lista»:{" "}
                    {unDecimal(s.resumen.mediana_hasta_lista_dias)} días
                  </dd>
                </div>
                <div>
                  <dt>Ingresadas ya cerradas</dt>
                  <dd>{porcentaje(s.resumen.proporcion_ya_cerradas)}</dd>
                  <dd className="rd-resumen__nota">
                    {s.resumen.ingresadas_ya_cerradas} de las ingresadas en el período
                  </dd>
                </div>
              </dl>
            </>
          )}
        </section>
        <section className={`rt-tarjeta${serie.cargando && s ? " rd-cargando" : ""}`}>
          <header className="rd-tarjeta__cabecera">
            <div>
              <h3 className="rd-titulo">Pendientes al cierre de cada {nombreBalde}</h3>
              <p className="rd-subtitulo">Reconstruido con las fechas de ingreso y de cierre</p>
            </div>
          </header>
          {s && !serie.error ? (
            <>
              <GraficoLineas
                descripcion="Órdenes pendientes al final de cada día, semana o mes"
                alto={200}
                area
                etiquetas={s.puntos.map((p) => fechaCorta(p.desde))}
                etiquetasLargas={s.puntos.map((p) => `Al cierre de: ${etiquetaBalde(p, granularidad)}`)}
                series={[{ nombre: "pendientes", color: COLOR_INGRESADAS, valores: s.puntos.map((p) => p.pendientes_al_final) }]}
                onElegir={(i) => {
                  const p = s.puntos[i];
                  if (p)
                    profundizar({
                      tipo: "pendientes_al",
                      instante: p.fin,
                      etiqueta: `Pendientes al cierre de: ${etiquetaBalde(p, granularidad)}`,
                    });
                }}
              />
              <p className="rd-ayuda">
                Tocá una fecha para ver qué Órdenes estaban abiertas. El total es confiable; la etapa de cada día pasado
                no se puede reconstruir.
              </p>
            </>
          ) : (
            <p className="rd-estado">{serie.error ? "Sin datos." : "Cargando…"}</p>
          )}
        </section>
      </div>

      {/* Bloques C y E: estado operativo y antigüedad (situación actual). */}
      <div className={`rd-fila rd-fila--3-2${etapas.cargando && e ? " rd-cargando" : ""}`}>
        <section className="rt-tarjeta">
          <header className="rd-tarjeta__cabecera">
            <div>
              <h3 className="rd-titulo">Pendientes por etapa</h3>
              <p className="rd-subtitulo">Situación actual · cada Orden en una sola etapa, la de su situación principal</p>
            </div>
          </header>
          {etapas.error ? (
            <p className="rd-estado rd-estado--error" role="alert">
              No se pudieron cargar las etapas: {etapas.error}
            </p>
          ) : !e ? (
            <p className="rd-estado">Cargando…</p>
          ) : e.pendientes === 0 ? (
            <p className="rd-estado">No hay Órdenes pendientes con estos filtros.</p>
          ) : (
            <BarrasHorizontales
              descripcion="Órdenes pendientes por etapa"
              barras={e.etapas.filter((b) => b.clave !== "OTRAS" || b.cantidad > 0)}
              seleccionada={drill?.tipo === "codigos" ? (drill.etapa ?? null) : null}
              onElegir={(b) => profundizar({ tipo: "codigos", etapa: b.clave, etiqueta: `Etapa: ${b.nombre}` })}
            />
          )}
        </section>
        <section className="rt-tarjeta">
          <header className="rd-tarjeta__cabecera">
            <div>
              <h3 className="rd-titulo">Pendientes por antigüedad</h3>
              <p className="rd-subtitulo">Días corridos desde el ingreso · sin umbral de demora definido</p>
            </div>
          </header>
          {e && !etapas.error && e.pendientes > 0 ? (
            <BarrasHorizontales
              descripcion="Órdenes pendientes por antigüedad"
              barras={e.antiguedad}
              color="#64748b"
              seleccionada={drill?.tipo === "tramo" ? drill.tramo : null}
              onElegir={(b) => profundizar({ tipo: "tramo", tramo: b.clave, etiqueta: `Antigüedad: ${b.nombre}` })}
            />
          ) : (
            <p className="rd-estado">{e ? "Sin pendientes." : "Cargando…"}</p>
          )}
        </section>
      </div>

      {/* Bloque D: histórico, paginado en el servidor. */}
      <section className="rt-tarjeta rd-historico" ref={historicoRef} aria-label="Histórico de Órdenes">
        <header className="rd-tarjeta__cabecera">
          <div>
            <h3 className="rd-titulo">Histórico de Órdenes</h3>
            <p className="rd-subtitulo">
              {h ? `${h.total} ${h.total === 1 ? "Orden" : "Órdenes"}` : "…"} · con los filtros de arriba
            </p>
          </div>
          <div className="rd-historico__acciones">
            <input
              type="search"
              placeholder="Buscar número o equipo"
              value={texto}
              onChange={(ev) => setTexto(ev.target.value)}
              aria-label="Buscar en el histórico"
            />
            <button type="button" className="rt-btn" onClick={descargarCsv} disabled={descargando || !h || h.total === 0}>
              {descargando ? "Preparando…" : "Descargar CSV"}
            </button>
          </div>
        </header>
        {errorCsv && (
          <p className="rd-estado rd-estado--error" role="alert">
            No se pudo descargar el CSV: {errorCsv}
          </p>
        )}
        {drill && (
          <div className="rd-chip-fila">
            <span className="rd-chip">
              {drill.etiqueta}
              <button type="button" aria-label="Quitar este filtro" onClick={() => profundizar(null)}>
                ×
              </button>
            </span>
          </div>
        )}
        {historico.error ? (
          <p className="rd-estado rd-estado--error" role="alert">
            No se pudo cargar el histórico: {historico.error}
          </p>
        ) : (
          <div className={`rd-tabla-envoltura${historico.cargando && h ? " rd-cargando" : ""}`}>
            <table className="rd-tabla">
              <thead>
                <tr>
                  {encabezado("codigo", "Orden")}
                  {encabezado("creada_en", "Ingreso")}
                  <th>Equipo</th>
                  <th>Origen</th>
                  <th>Estado</th>
                  <th>Situación operativa</th>
                  <th>Técnico de la última ejecución</th>
                  {encabezado("antiguedad", "Antigüedad")}
                  {encabezado("cerrada_en", "Cierre")}
                  {encabezado("resolucion", "Resolución")}
                </tr>
              </thead>
              <tbody>
                {(h?.filas ?? []).map((o) => (
                  <tr key={o.codigo}>
                    <td>
                      {verOrden ? (
                        <a href={`#/ordenes/${encodeURIComponent(o.codigo)}`} className="rd-enlace" title="Abrir el detalle de la Orden">
                          {o.codigo}
                        </a>
                      ) : (
                        o.codigo
                      )}
                    </td>
                    <td className="rd-num">{fechaHora(o.creada_en).slice(0, 10)}</td>
                    <td>{o.equipo || "—"}</td>
                    <td>
                      {ORIGEN[o.origen] ?? o.origen}
                      {o.indicador_garantia ? " · Garantía" : ""}
                    </td>
                    <td>{o.tipo_cierre ? CIERRE_ETIQUETA[o.tipo_cierre] : (ESTADO_WORKFLOW[o.estado_workflow] ?? o.estado_workflow)}</td>
                    <td>{o.situacion ? (SITUACION[o.situacion] ?? o.situacion) : "—"}</td>
                    <td>{o.tecnico_ultima_ejecucion ?? "—"}</td>
                    <td className="rd-num">{o.antiguedad_dias === null ? "—" : `${o.antiguedad_dias} d`}</td>
                    <td className="rd-num">{o.cerrada_en ? fechaHora(o.cerrada_en).slice(0, 10) : "—"}</td>
                    <td className="rd-num">{o.resolucion_dias === null ? "—" : `${unDecimal(o.resolucion_dias)} d`}</td>
                  </tr>
                ))}
                {h && h.filas.length === 0 && (
                  <tr>
                    <td colSpan={10} className="rd-vacio">
                      No hay Órdenes con estos filtros.
                    </td>
                  </tr>
                )}
                {!h && (
                  <tr>
                    <td colSpan={10} className="rd-vacio">
                      Cargando…
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
        <footer className="rd-paginacion">
          <span>
            Página {Math.min(pagina, paginas)} de {paginas}
          </span>
          <button type="button" className="rt-btn" disabled={pagina <= 1} onClick={() => setPagina((p) => p - 1)}>
            Anterior
          </button>
          <button type="button" className="rt-btn" disabled={pagina >= paginas} onClick={() => setPagina((p) => p + 1)}>
            Siguiente
          </button>
        </footer>
      </section>

      <p className="rd-pie">
        Días calendario de Córdoba. Las Órdenes se cuentan una sola vez, aunque tengan varios trabajos. El filtro de
        técnico considera cualquier ejecución de la Orden; el de tipo, sus trabajos no cancelados. El CSV no incluye
        datos del cliente, IMEI, PIN ni importes.
      </p>
    </div>
  );
}
