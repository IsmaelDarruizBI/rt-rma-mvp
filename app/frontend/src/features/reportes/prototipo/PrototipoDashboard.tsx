/**
 * PROTOTIPO REQ022 (Entrega 5) — Dashboard operativo RMA con datos
 * FICTICIOS. Solo local: se abre en `prototipo-reportes.html` con
 * `npm run dev`; no forma parte del build ni de la pantalla real de
 * Reportes (`features/reportes/Reportes.tsx` no cambia).
 *
 * Tres alcances temporales, siempre rotulados:
 *   «Hoy»               flujo del día calendario de Córdoba;
 *   «Situación actual»  foto del instante (pendientes y su etapa);
 *   «Período»           flujo del rango elegido (gráfico y resumen).
 * Los filtros de origen, técnico y tipo valen para todos los bloques; el
 * período, solo para el gráfico y el resumen del período.
 */

import { useMemo, useRef, useState } from "react";

import { Layout } from "../../../components/layout";
import { AHORA_FICTICIO, TECNICOS_FICTICIOS, TIPOS_FICTICIOS, generarOrdenes } from "./fixtures";
import {
  BarrasHorizontales,
  COLOR_CERRADAS,
  COLOR_INGRESADAS,
  GraficoLineas,
  Sparkline,
} from "./graficos";
import {
  type ColumnaOrden,
  type FiltrosDimension,
  type Granularidad,
  type Profundizacion,
  SIN_FILTROS,
  aCsv,
  antiguedadDias,
  aplicarProfundizacion,
  buscarTexto,
  diaLocal,
  distribucionPorAntiguedad,
  distribucionPorEtapa,
  filtrarDimensiones,
  granularidadPara,
  kpisHoy,
  ordenarHistorico,
  resolucionDias,
  resumenPeriodo,
  serieTemporal,
  sumarDias,
} from "./metricas";
import {
  CIERRE_ETIQUETA,
  ESTADO_ETIQUETA,
  ETAPAS,
  ORIGEN_ETIQUETA,
  type OrdenReporte,
  type Origen,
  SITUACION_ETIQUETA,
} from "./modelo";

const AHORA = AHORA_FICTICIO;
const HOY = diaLocal(AHORA);
const POR_PAGINA = 12;

type Rango = "7" | "30" | "90" | "custom";

const fechaCorta = (dia: string) => `${dia.slice(8, 10)}/${dia.slice(5, 7)}`;
const fechaLarga = (dia: string) => `${dia.slice(8, 10)}/${dia.slice(5, 7)}/${dia.slice(0, 4)}`;
const fechaHora = (iso: string) =>
  new Date(iso).toLocaleString("es-AR", {
    timeZone: "America/Argentina/Cordoba",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
const unDecimal = (v: number | null) => (v === null ? "—" : v.toLocaleString("es-AR", { maximumFractionDigits: 1, minimumFractionDigits: 1 }));
const porcentaje = (v: number | null) => (v === null ? "—" : `${Math.round(v * 100)} %`);

function Delta({ actual, anterior, subirEsBueno, contra }: { actual: number; anterior: number; subirEsBueno: boolean | null; contra: string }) {
  const diferencia = actual - anterior;
  if (diferencia === 0) return <span className="pr-delta">= {contra}</span>;
  const sube = diferencia > 0;
  const clase =
    subirEsBueno === null ? "pr-delta" : sube === subirEsBueno ? "pr-delta pr-delta--bien" : "pr-delta pr-delta--mal";
  return (
    <span className={clase}>
      {sube ? "▲" : "▼"} {Math.abs(diferencia)} {contra}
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
  onClick?: () => void;
  activo?: boolean;
}) {
  return (
    <button type="button" className={`pr-kpi${activo ? " pr-kpi--activo" : ""}`} onClick={onClick} title="Ver estas Órdenes en el histórico">
      <span className="pr-kpi__titulo">{titulo}</span>
      <span className="pr-kpi__fila">
        <span className="pr-kpi__valor">{valor}</span>
        {extra}
      </span>
      {pie && <span className="pr-kpi__pie">{pie}</span>}
    </button>
  );
}

export function PrototipoDashboard() {
  const todas = useMemo(() => generarOrdenes(), []);
  const [filtros, setFiltros] = useState<FiltrosDimension>(SIN_FILTROS);
  const [rango, setRango] = useState<Rango>("30");
  const [desdeCustom, setDesdeCustom] = useState(sumarDias(HOY, -59));
  const [hastaCustom, setHastaCustom] = useState(HOY);
  const [drill, setDrill] = useState<Profundizacion | null>(null);
  const [punto, setPunto] = useState<number | null>(null);
  const [texto, setTexto] = useState("");
  const [orden, setOrden] = useState<{ col: ColumnaOrden; desc: boolean }>({ col: "creada_en", desc: true });
  const [pagina, setPagina] = useState(0);
  const historicoRef = useRef<HTMLElement>(null);

  const desde = rango === "custom" ? desdeCustom : sumarDias(HOY, -(Number(rango) - 1));
  const hasta = rango === "custom" ? hastaCustom : HOY;
  const granularidad: Granularidad = granularidadPara(desde, hasta);

  const filtradas = useMemo(() => filtrarDimensiones(todas, filtros), [todas, filtros]);
  const kpis = useMemo(() => kpisHoy(filtradas, AHORA), [filtradas]);
  const serie = useMemo(() => serieTemporal(filtradas, desde, hasta, granularidad), [filtradas, desde, hasta, granularidad]);
  const resumen = useMemo(() => resumenPeriodo(filtradas, desde, hasta), [filtradas, desde, hasta]);
  const etapas = useMemo(() => distribucionPorEtapa(filtradas), [filtradas]);
  const antiguedad = useMemo(() => distribucionPorAntiguedad(filtradas, AHORA), [filtradas]);

  const historico = useMemo(() => {
    const base = aplicarProfundizacion(filtradas, drill, AHORA);
    return ordenarHistorico(buscarTexto(base, texto), orden.col, orden.desc, AHORA);
  }, [filtradas, drill, texto, orden]);
  const paginas = Math.max(1, Math.ceil(historico.length / POR_PAGINA));
  const visibles = historico.slice(pagina * POR_PAGINA, (pagina + 1) * POR_PAGINA);

  const profundizar = (p: Profundizacion | null) => {
    setDrill(p);
    setPagina(0);
    if (p) historicoRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const cambiarFiltro = (parcial: Partial<FiltrosDimension>) => {
    setFiltros((f) => ({ ...f, ...parcial }));
    setPagina(0);
  };
  const ordenarPor = (col: ColumnaOrden) =>
    setOrden((o) => (o.col === col ? { col, desc: !o.desc } : { col, desc: true }));

  const etiquetaBalde = (p: { desde: string; hasta: string }) =>
    granularidad === "dia"
      ? fechaLarga(p.desde)
      : granularidad === "semana"
        ? `Semana del ${fechaCorta(p.desde)} al ${fechaCorta(p.hasta)}`
        : `Mes de ${p.desde.slice(5, 7)}/${p.desde.slice(0, 4)}`;

  const descargarCsv = () => {
    const csv = aCsv(
      ["Orden", "Ingreso", "Equipo", "Origen", "Estado", "Situación operativa", "Técnico", "Antigüedad (días)", "Cierre", "Tipo de cierre", "Resolución (días)"],
      historico.map((o) => [
        o.id,
        fechaHora(o.creada_en),
        o.equipo,
        ORIGEN_ETIQUETA[o.origen],
        ESTADO_ETIQUETA[o.estado_workflow],
        SITUACION_ETIQUETA[o.situacion],
        o.tecnico_principal,
        o.cerrada_en ? null : antiguedadDias(o, AHORA),
        o.cerrada_en ? fechaHora(o.cerrada_en) : null,
        o.tipo_cierre ? CIERRE_ETIQUETA[o.tipo_cierre] : null,
        o.cerrada_en ? unDecimal(resolucionDias(o)) : null,
      ]),
    );
    const enlace = document.createElement("a");
    enlace.href = URL.createObjectURL(new Blob(["﻿", csv], { type: "text/csv;charset=utf-8" }));
    enlace.download = `ordenes-prototipo-${HOY}.csv`;
    enlace.click();
    URL.revokeObjectURL(enlace.href);
  };

  const filtrosActivos = [filtros.origen, filtros.tecnico, filtros.tipo].filter(Boolean).length;
  const puntoElegido = punto !== null ? serie[punto] : null;

  const encabezado = (col: ColumnaOrden, nombre: string) => (
    <th aria-sort={orden.col === col ? (orden.desc ? "descending" : "ascending") : "none"}>
      <button type="button" className="pr-orden" onClick={() => ordenarPor(col)}>
        {nombre}
        <span aria-hidden="true">{orden.col === col ? (orden.desc ? " ↓" : " ↑") : ""}</span>
      </button>
    </th>
  );

  return (
    <Layout
      seccion="reportes"
      onNavegar={() => undefined}
      usuario={{ nombre: "Usuario ficticio", rol: "Coordinación RMA", puedeConsultarReportes: true, puedeConsultarInventario: true }}
      onCerrarSesion={() => undefined}
      barra={{
        titulo: "Reportes",
        subtitulo: "Seguimiento operativo de Órdenes",
        acciones: <span className="pr-sello">Prototipo · datos ficticios</span>,
      }}
    >
      <div className="pr-dashboard">
        {/* Filtros: una fila, arriba de todo. */}
        <section className="pr-filtros rt-tarjeta" aria-label="Filtros">
          <div className="pr-filtros__grupo">
            <span className="pr-filtros__rotulo">Período</span>
            <div className="pr-segmentado" role="group" aria-label="Período">
              {(["7", "30", "90", "custom"] as Rango[]).map((r) => (
                <button key={r} type="button" aria-pressed={rango === r} onClick={() => { setRango(r); setPunto(null); }}>
                  {r === "custom" ? "Rango" : `${r} días`}
                </button>
              ))}
            </div>
            {rango === "custom" && (
              <span className="pr-rango">
                <input type="date" value={desdeCustom} max={hastaCustom} onChange={(e) => e.target.value && setDesdeCustom(e.target.value)} aria-label="Desde" />
                <span>a</span>
                <input type="date" value={hastaCustom} min={desdeCustom} max={HOY} onChange={(e) => e.target.value && setHastaCustom(e.target.value)} aria-label="Hasta" />
              </span>
            )}
          </div>
          <label className="pr-filtros__grupo">
            <span className="pr-filtros__rotulo">Origen</span>
            <select value={filtros.origen} onChange={(e) => cambiarFiltro({ origen: e.target.value as Origen | "" })}>
              <option value="">Todos</option>
              {(Object.keys(ORIGEN_ETIQUETA) as Origen[]).map((o) => (
                <option key={o} value={o}>{ORIGEN_ETIQUETA[o]}</option>
              ))}
            </select>
          </label>
          <label className="pr-filtros__grupo">
            <span className="pr-filtros__rotulo">Técnico</span>
            <select value={filtros.tecnico} onChange={(e) => cambiarFiltro({ tecnico: e.target.value })}>
              <option value="">Todos</option>
              {TECNICOS_FICTICIOS.map((t) => <option key={t}>{t}</option>)}
            </select>
          </label>
          <label className="pr-filtros__grupo">
            <span className="pr-filtros__rotulo">Tipo de reparación</span>
            <select value={filtros.tipo} onChange={(e) => cambiarFiltro({ tipo: e.target.value })}>
              <option value="">Todos</option>
              {TIPOS_FICTICIOS.map((t) => <option key={t}>{t}</option>)}
            </select>
          </label>
          {filtrosActivos > 0 && (
            <button type="button" className="rt-btn rt-btn--fantasma" onClick={() => cambiarFiltro(SIN_FILTROS)}>
              Limpiar filtros ({filtrosActivos})
            </button>
          )}
          <span className="pr-filtros__nota">
            Actualizado {fechaHora(AHORA)} (hora de Córdoba)
          </span>
        </section>

        {/* Bloque A: KPIs, con su alcance rotulado. */}
        <div className="pr-kpis">
          <section className="pr-grupo-kpi" aria-label="Hoy">
            <h2 className="pr-grupo-kpi__titulo">Hoy · {fechaLarga(HOY)}</h2>
            <div className="pr-grupo-kpi__fila">
              <Kpi
                titulo="Ingresadas hoy"
                valor={kpis.ingresadasHoy}
                extra={<Sparkline valores={kpis.ingresos7} acento={COLOR_INGRESADAS} />}
                pie={<Delta actual={kpis.ingresadasHoy} anterior={kpis.ingresadasAyer} subirEsBueno={null} contra="vs. ayer" />}
                activo={drill?.tipo === "ingresadas" && drill.desde === HOY && drill.hasta === HOY}
                onClick={() => profundizar({ tipo: "ingresadas", desde: HOY, hasta: HOY, etiqueta: "Ingresadas hoy" })}
              />
              <Kpi
                titulo="Cerradas hoy"
                valor={kpis.cierresHoy.total}
                extra={<Sparkline valores={kpis.cierres7} acento={COLOR_CERRADAS} />}
                pie={
                  <>
                    {kpis.cierresHoy.exitosas} entregadas · {kpis.cierresHoy.canceladas} canceladas
                    {kpis.cierresHoy.sinReparacion ? ` · ${kpis.cierresHoy.sinReparacion} sin reparación` : ""}
                    {kpis.anuladasHoy ? ` · ${kpis.anuladasHoy} anuladas hoy, sin devolver` : ""}
                  </>
                }
                activo={drill?.tipo === "cerradas" && drill.desde === HOY && drill.hasta === HOY}
                onClick={() => profundizar({ tipo: "cerradas", desde: HOY, hasta: HOY, etiqueta: "Cerradas hoy" })}
              />
            </div>
          </section>
          <section className="pr-grupo-kpi" aria-label="Situación actual">
            <h2 className="pr-grupo-kpi__titulo">Situación actual</h2>
            <div className="pr-grupo-kpi__fila">
              <Kpi
                titulo="Pendientes"
                valor={kpis.pendientes}
                pie={<Delta actual={kpis.pendientes} anterior={kpis.pendientesAyer} subirEsBueno={false} contra="vs. cierre de ayer" />}
                activo={drill?.tipo === "pendientes"}
                onClick={() => profundizar({ tipo: "pendientes", etiqueta: "Pendientes (situación actual)" })}
              />
              <Kpi
                titulo="Listas para entregar"
                valor={kpis.listas}
                pie={
                  <>
                    {kpis.listaMasAntiguaDias !== null ? `La más antigua espera ${kpis.listaMasAntiguaDias} días` : "Ninguna esperando"}
                    {` · ${kpis.listasConTramite} más con aviso, cobro o verificación pendiente`}
                  </>
                }
                activo={drill?.tipo === "situaciones" && drill.situaciones.join() === "LISTA_PARA_ENTREGAR"}
                onClick={() => profundizar({ tipo: "situaciones", situaciones: ["LISTA_PARA_ENTREGAR"], etiqueta: "Listas para entregar" })}
              />
            </div>
          </section>
        </div>

        {/* Bloque B: evolución temporal del período. */}
        <div className="pr-fila pr-fila--2-1">
          <section className="rt-tarjeta">
            <header className="pr-tarjeta__cabecera">
              <div>
                <h3 className="pr-titulo">Órdenes ingresadas y cerradas</h3>
                <p className="pr-subtitulo">
                  Período {fechaLarga(desde)} a {fechaLarga(hasta)} · por {granularidad === "dia" ? "día" : granularidad}
                </p>
              </div>
              <div className="pr-leyenda" aria-label="Leyenda">
                <span><i className="pr-clave-linea" style={{ background: COLOR_INGRESADAS }} /> Ingresadas</span>
                <span><i className="pr-clave-linea" style={{ background: COLOR_CERRADAS }} /> Cerradas</span>
              </div>
            </header>
            <GraficoLineas
              descripcion="Órdenes ingresadas y cerradas en el período"
              etiquetas={serie.map((p) => fechaCorta(p.desde))}
              etiquetasLargas={serie.map(etiquetaBalde)}
              series={[
                { nombre: "ingresadas", color: COLOR_INGRESADAS, valores: serie.map((p) => p.ingresadas) },
                { nombre: "cerradas", color: COLOR_CERRADAS, valores: serie.map((p) => p.cerradas) },
              ]}
              onElegir={(i) => setPunto(i)}
            />
            {puntoElegido ? (
              <div className="pr-seleccion">
                <span>
                  <strong>{etiquetaBalde(puntoElegido)}</strong>: {puntoElegido.ingresadas} ingresadas · {puntoElegido.cerradas} cerradas
                  ({puntoElegido.exitosas} entregadas, {puntoElegido.canceladas} canceladas)
                </span>
                <span className="pr-seleccion__acciones">
                  <button type="button" className="rt-btn" onClick={() => profundizar({ tipo: "ingresadas", desde: puntoElegido.desde, hasta: puntoElegido.hasta, etiqueta: `Ingresadas · ${etiquetaBalde(puntoElegido)}` })}>
                    Ver ingresadas
                  </button>
                  <button type="button" className="rt-btn" onClick={() => profundizar({ tipo: "cerradas", desde: puntoElegido.desde, hasta: puntoElegido.hasta, etiqueta: `Cerradas · ${etiquetaBalde(puntoElegido)}` })}>
                    Ver cerradas
                  </button>
                </span>
              </div>
            ) : (
              <p className="pr-ayuda">Tocá una fecha del gráfico para ver sus Órdenes.</p>
            )}
            <dl className="pr-resumen">
              <div><dt>Ingresadas</dt><dd>{resumen.ingresadas}</dd></div>
              <div><dt>Cerradas</dt><dd>{resumen.cerradas}</dd><dd className="pr-resumen__nota">{resumen.exitosas} entregadas · {resumen.canceladas} canceladas</dd></div>
              <div><dt>Cierres por ingreso</dt><dd>{resumen.ratioCierreIngreso === null ? "—" : resumen.ratioCierreIngreso.toLocaleString("es-AR", { maximumFractionDigits: 2 })}</dd><dd className="pr-resumen__nota">más de 1: bajan los pendientes</dd></div>
              <div><dt>Resolución (mediana)</dt><dd>{unDecimal(resumen.medianaResolucion)} días</dd><dd className="pr-resumen__nota">hasta «lista»: {unDecimal(resumen.medianaHastaLista)} días</dd></div>
              <div><dt>Ingresadas ya cerradas</dt><dd>{porcentaje(resumen.cohorteResuelta)}</dd><dd className="pr-resumen__nota">de las ingresadas en el período</dd></div>
            </dl>
          </section>
          <section className="rt-tarjeta">
            <header className="pr-tarjeta__cabecera">
              <div>
                <h3 className="pr-titulo">Pendientes al cierre de cada {granularidad === "dia" ? "día" : granularidad}</h3>
                <p className="pr-subtitulo">Reconstruido con fechas de ingreso y cierre</p>
              </div>
            </header>
            <GraficoLineas
              descripcion="Órdenes pendientes al final de cada período"
              alto={200}
              area
              etiquetas={serie.map((p) => fechaCorta(p.desde))}
              etiquetasLargas={serie.map(etiquetaBalde)}
              series={[{ nombre: "pendientes", color: COLOR_INGRESADAS, valores: serie.map((p) => p.pendientesAlFinal) }]}
            />
            <p className="pr-ayuda">El total es confiable; la etapa de cada día pasado no se puede reconstruir (ver la propuesta).</p>
          </section>
        </div>

        {/* Bloque C y E: estado operativo y antigüedad (situación actual). */}
        <div className="pr-fila pr-fila--3-2">
          <section className="rt-tarjeta">
            <header className="pr-tarjeta__cabecera">
              <div>
                <h3 className="pr-titulo">Pendientes por etapa</h3>
                <p className="pr-subtitulo">Situación actual · cada Orden en una sola etapa, la de su situación principal</p>
              </div>
            </header>
            <BarrasHorizontales
              descripcion="Órdenes pendientes por etapa"
              barras={etapas.filter((e) => e.clave !== "OTRAS" || e.cantidad > 0)}
              seleccionada={drill?.tipo === "situaciones" ? ETAPAS.find((e) => e.situaciones.join() === drill.situaciones.join())?.clave : null}
              onElegir={(b) => {
                const etapa = ETAPAS.find((e) => e.clave === b.clave);
                if (etapa) profundizar({ tipo: "situaciones", situaciones: etapa.situaciones, etiqueta: `Etapa: ${etapa.nombre}` });
              }}
            />
          </section>
          <section className="rt-tarjeta">
            <header className="pr-tarjeta__cabecera">
              <div>
                <h3 className="pr-titulo">Pendientes por antigüedad</h3>
                <p className="pr-subtitulo">Días corridos desde el ingreso · sin umbral de demora definido</p>
              </div>
            </header>
            <BarrasHorizontales
              descripcion="Órdenes pendientes por antigüedad"
              barras={antiguedad}
              color="#64748b"
              seleccionada={drill?.tipo === "tramo" ? drill.clave : null}
              onElegir={(b) => profundizar({ tipo: "tramo", clave: b.clave, etiqueta: `Antigüedad: ${b.nombre}` })}
            />
          </section>
        </div>

        {/* Bloque D: histórico. */}
        <section className="rt-tarjeta pr-historico" ref={historicoRef}>
          <header className="pr-tarjeta__cabecera">
            <div>
              <h3 className="pr-titulo">Histórico de Órdenes</h3>
              <p className="pr-subtitulo">{historico.length} Órdenes · con los filtros de arriba</p>
            </div>
            <div className="pr-historico__acciones">
              <input type="search" placeholder="Buscar número o equipo" value={texto} onChange={(e) => { setTexto(e.target.value); setPagina(0); }} aria-label="Buscar en el histórico" />
              <button type="button" className="rt-btn" onClick={descargarCsv}>Descargar CSV</button>
            </div>
          </header>
          {drill && (
            <div className="pr-chip-fila">
              <span className="pr-chip">
                {drill.etiqueta}
                <button type="button" aria-label="Quitar este filtro" onClick={() => profundizar(null)}>×</button>
              </span>
            </div>
          )}
          <div className="pr-tabla-envoltura">
            <table className="pr-tabla">
              <thead>
                <tr>
                  {encabezado("id", "Orden")}
                  {encabezado("creada_en", "Ingreso")}
                  <th>Equipo</th>
                  <th>Origen</th>
                  <th>Estado</th>
                  <th>Situación operativa</th>
                  <th>Técnico</th>
                  {encabezado("antiguedad", "Antigüedad")}
                  {encabezado("cerrada_en", "Cierre")}
                  {encabezado("resolucion", "Resolución")}
                </tr>
              </thead>
              <tbody>
                {visibles.map((o: OrdenReporte) => (
                  <tr key={o.id}>
                    <td><a href={`./#/ordenes/${o.id}`} className="pr-enlace" title="Abrir el detalle de la Orden">{o.id}</a></td>
                    <td className="pr-num">{fechaHora(o.creada_en).slice(0, 10)}</td>
                    <td>{o.equipo}</td>
                    <td>{ORIGEN_ETIQUETA[o.origen]}</td>
                    <td>{o.tipo_cierre ? CIERRE_ETIQUETA[o.tipo_cierre] : ESTADO_ETIQUETA[o.estado_workflow]}</td>
                    <td>{o.cerrada_en ? "—" : SITUACION_ETIQUETA[o.situacion]}</td>
                    <td>{o.tecnico_principal ?? "—"}</td>
                    <td className="pr-num">{o.cerrada_en ? "—" : `${antiguedadDias(o, AHORA)} d`}</td>
                    <td className="pr-num">{o.cerrada_en ? fechaHora(o.cerrada_en).slice(0, 10) : "—"}</td>
                    <td className="pr-num">{o.cerrada_en ? `${unDecimal(resolucionDias(o))} d` : "—"}</td>
                  </tr>
                ))}
                {visibles.length === 0 && (
                  <tr><td colSpan={10} className="pr-vacio">No hay Órdenes con estos filtros.</td></tr>
                )}
              </tbody>
            </table>
          </div>
          <footer className="pr-paginacion">
            <span>Página {pagina + 1} de {paginas}</span>
            <button type="button" className="rt-btn" disabled={pagina === 0} onClick={() => setPagina((p) => p - 1)}>Anterior</button>
            <button type="button" className="rt-btn" disabled={pagina >= paginas - 1} onClick={() => setPagina((p) => p + 1)}>Siguiente</button>
          </footer>
        </section>

        <p className="pr-pie">
          Prototipo REQ022 con Órdenes ficticias generadas en el navegador. En la versión definitiva los números se
          calculan en el servidor y el histórico se pagina en la base. Los reportes actuales (cobros, insumos,
          técnicos, estaciones, reprocesos y anulaciones) se conservan en una pestaña aparte.
        </p>
      </div>
    </Layout>
  );
}
