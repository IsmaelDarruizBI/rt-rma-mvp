/**
 * Dashboard operativo (REQ022): gráficos en SVG propio, sin librerías.
 *
 * Specs: líneas de 2 px, marcadores de 8 px con anillo del color de la
 * superficie, barras de hasta 18 px con el extremo redondeado, grilla
 * hairline sólida, texto siempre en tinta de texto (nunca del color de la
 * serie). Tooltip por crosshair en líneas y por barra en barras; cada
 * marca es también un botón para profundizar en el histórico.
 */

import { type ReactNode, useEffect, useRef, useState } from "react";

export const COLOR_INGRESADAS = "#2563eb"; // azul primario de la app
export const COLOR_CERRADAS = "#f47230"; // validado contra el azul (CVD ΔE 31)
export const COLOR_BARRA = "#2563eb";
const TINTA = "#111827";
const TINTA_SUAVE = "#6b7280";
const GRILLA = "#e5e7eb";

function useAncho<T extends HTMLElement>(): [React.RefObject<T>, number] {
  const ref = useRef<T>(null);
  const [ancho, setAncho] = useState(600);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const medir = () => setAncho(Math.max(240, el.clientWidth));
    medir();
    const observador = new ResizeObserver(medir);
    observador.observe(el);
    return () => observador.disconnect();
  }, []);
  return [ref, ancho];
}

function escalaY(maximo: number): number[] {
  if (maximo <= 0) return [0, 1];
  const paso0 = maximo / 4;
  const potencia = 10 ** Math.floor(Math.log10(paso0));
  const paso = [1, 2, 2.5, 5, 10].map((m) => m * potencia).find((p) => p >= paso0) ?? paso0;
  const ticks: number[] = [];
  for (let v = 0; v <= maximo + paso * 0.001; v += paso) ticks.push(Math.round(v * 100) / 100);
  if (ticks[ticks.length - 1] < maximo) ticks.push(ticks[ticks.length - 1] + paso);
  return ticks;
}

export interface SerieLinea {
  nombre: string;
  color: string;
  valores: number[];
}

export function GraficoLineas({
  etiquetas,
  etiquetasLargas,
  series,
  alto = 240,
  area = false,
  onElegir,
  descripcion,
  pie,
}: {
  etiquetas: string[];
  etiquetasLargas: string[];
  series: SerieLinea[];
  alto?: number;
  area?: boolean;
  /** Clic en una fecha: profundizar en esa serie y ese punto. */
  onElegir?: (indice: number, serie: number) => void;
  descripcion: string;
  pie?: ReactNode;
}) {
  const [ref, ancho] = useAncho<HTMLDivElement>();
  const [foco, setFoco] = useState<number | null>(null);
  const margen = { izq: 34, der: 44, arr: 10, aba: 26 };
  const w = ancho - margen.izq - margen.der;
  const h = alto - margen.arr - margen.aba;
  const n = etiquetas.length;
  const maximo = Math.max(1, ...series.flatMap((s) => s.valores));
  const ticks = escalaY(maximo);
  const tope = ticks[ticks.length - 1];
  const x = (i: number) => margen.izq + (n <= 1 ? w / 2 : (i * w) / (n - 1));
  const y = (v: number) => margen.arr + h - (v / tope) * h;
  const cadaCuanto = Math.max(1, Math.ceil(n / Math.max(2, Math.floor(w / 64))));

  const indiceDe = (clientX: number, svg: SVGSVGElement) => {
    const r = svg.getBoundingClientRect();
    const px = ((clientX - r.left) / r.width) * ancho;
    const i = Math.round(((px - margen.izq) / w) * (n - 1));
    return Math.min(n - 1, Math.max(0, i));
  };

  return (
    <div ref={ref} className="rd-grafico">
      <svg
        width={ancho}
        height={alto}
        viewBox={`0 0 ${ancho} ${alto}`}
        role={onElegir ? "application" : "img"}
        aria-label={`${descripcion}. Flechas para recorrer las fechas${onElegir ? "; Enter para ver sus Órdenes" : ""}.`}
        onPointerMove={(e) => setFoco(indiceDe(e.clientX, e.currentTarget))}
        onPointerLeave={() => setFoco(null)}
        onClick={(e) => onElegir?.(indiceDe(e.clientX, e.currentTarget), 0)}
        // Teclado: el gráfico es un control enfocable; las flechas recorren
        // las fechas (Inicio y Fin, los extremos) y Enter o Espacio elige.
        tabIndex={n > 0 ? 0 : -1}
        aria-roledescription="gráfico navegable"
        onFocus={() => setFoco((f) => (f === null ? n - 1 : f))}
        onBlur={() => setFoco(null)}
        onKeyDown={(e) => {
          if (n === 0) return;
          const actual = foco ?? n - 1;
          let siguiente: number | null = null;
          if (e.key === "ArrowLeft" || e.key === "ArrowDown") siguiente = Math.max(0, actual - 1);
          else if (e.key === "ArrowRight" || e.key === "ArrowUp") siguiente = Math.min(n - 1, actual + 1);
          else if (e.key === "Home") siguiente = 0;
          else if (e.key === "End") siguiente = n - 1;
          else if ((e.key === "Enter" || e.key === " ") && onElegir) {
            e.preventDefault();
            onElegir(actual, 0);
            return;
          }
          if (siguiente !== null) {
            e.preventDefault();
            setFoco(siguiente);
          }
        }}
        className="rd-grafico__svg"
        style={{ cursor: onElegir ? "pointer" : "default", touchAction: "pan-y" }}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={margen.izq} x2={margen.izq + w} y1={y(t)} y2={y(t)} stroke={GRILLA} strokeWidth={1} />
            <text x={margen.izq - 6} y={y(t)} dy="0.32em" textAnchor="end" fontSize={11} fill={TINTA_SUAVE}>
              {t}
            </text>
          </g>
        ))}
        {etiquetas.map((e, i) =>
          i % cadaCuanto === 0 || i === n - 1 ? (
            <text key={i} x={x(i)} y={alto - 8} textAnchor="middle" fontSize={11} fill={TINTA_SUAVE}>
              {e}
            </text>
          ) : null,
        )}
        {series.map((s) => {
          const d = s.valores.map((v, i) => `${i ? "L" : "M"}${x(i)},${y(v)}`).join(" ");
          return (
            <g key={s.nombre}>
              {area && (
                <path
                  d={`${d} L${x(n - 1)},${y(0)} L${x(0)},${y(0)} Z`}
                  fill={s.color}
                  opacity={0.1}
                />
              )}
              <path d={d} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
              <circle cx={x(n - 1)} cy={y(s.valores[n - 1] ?? 0)} r={4} fill={s.color} stroke="#fff" strokeWidth={2} />
            </g>
          );
        })}
        {/* Etiquetas directas al final, en tinta de texto. */}
        {(() => {
          const finales = series.map((s, k) => ({ k, yy: y(s.valores[n - 1] ?? 0), v: s.valores[n - 1] ?? 0 }));
          finales.sort((a, b) => a.yy - b.yy);
          for (let i = 1; i < finales.length; i += 1)
            if (finales[i].yy - finales[i - 1].yy < 13) finales[i].yy = finales[i - 1].yy + 13;
          return finales.map((f) => (
            <text key={f.k} x={x(n - 1) + 8} y={f.yy} dy="0.32em" fontSize={11} fontWeight={600} fill={TINTA}>
              {f.v}
            </text>
          ));
        })()}
        {foco !== null && (
          <g pointerEvents="none">
            <line x1={x(foco)} x2={x(foco)} y1={margen.arr} y2={margen.arr + h} stroke={TINTA_SUAVE} strokeWidth={1} />
            {series.map((s) => (
              <circle key={s.nombre} cx={x(foco)} cy={y(s.valores[foco])} r={4} fill={s.color} stroke="#fff" strokeWidth={2} />
            ))}
          </g>
        )}
      </svg>
      {foco !== null && (
        <div
          className="rd-tooltip"
          style={{
            left: Math.min(ancho - 170, Math.max(0, x(foco) + 12)),
            top: 8,
          }}
        >
          <div className="rd-tooltip__titulo">{etiquetasLargas[foco]}</div>
          {series.map((s) => (
            <div key={s.nombre} className="rd-tooltip__fila">
              <span className="rd-clave-linea" style={{ background: s.color }} />
              <strong>{s.valores[foco]}</strong>
              <span>{s.nombre}</span>
            </div>
          ))}
          {onElegir && <div className="rd-tooltip__pie">Clic para ver las Órdenes</div>}
        </div>
      )}
      {/* Lo que muestra el tooltip, también para lectores de pantalla. */}
      <span className="rd-solo-lector" aria-live="polite">
        {foco !== null
          ? `${etiquetasLargas[foco]}: ${series.map((s) => `${s.valores[foco]} ${s.nombre}`).join(", ")}.${
              onElegir ? " Enter para ver las Órdenes." : ""
            }`
          : ""}
      </span>
      {pie}
    </div>
  );
}

export interface Barra {
  clave: string;
  nombre: string;
  cantidad: number;
  nota?: string;
}

export function BarrasHorizontales({
  barras,
  onElegir,
  seleccionada,
  descripcion,
  color = COLOR_BARRA,
}: {
  barras: Barra[];
  onElegir?: (barra: Barra) => void;
  seleccionada?: string | null;
  descripcion: string;
  color?: string;
}) {
  const maximo = Math.max(1, ...barras.map((b) => b.cantidad));
  const total = barras.reduce((s, b) => s + b.cantidad, 0);
  return (
    <ul className="rd-barras" aria-label={descripcion}>
      {barras.map((b) => {
        const pct = (b.cantidad / maximo) * 100;
        const activa = seleccionada === b.clave;
        return (
          <li key={b.clave}>
            <button
              type="button"
              className={`rd-barra${activa ? " rd-barra--activa" : ""}`}
              onClick={() => onElegir?.(b)}
              disabled={!onElegir || b.cantidad === 0}
              title={`${b.nombre}: ${b.cantidad} Órdenes (${total ? Math.round((b.cantidad / total) * 100) : 0} %)${b.nota ? ` · ${b.nota}` : ""}`}
            >
              <span className="rd-barra__nombre">{b.nombre}</span>
              <span className="rd-barra__pista">
                <span
                  className="rd-barra__relleno"
                  style={{ width: b.cantidad ? `max(${pct}%, 4px)` : 0, background: color }}
                />
                <span className="rd-barra__valor">{b.cantidad}</span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

export function Sparkline({ valores, color = "#9ca3af", acento = COLOR_INGRESADAS }: { valores: number[]; color?: string; acento?: string }) {
  const w = 84;
  const h = 26;
  const max = Math.max(1, ...valores);
  const x = (i: number) => 2 + (i * (w - 6)) / Math.max(1, valores.length - 1);
  const y = (v: number) => h - 3 - (v / max) * (h - 6);
  const d = valores.map((v, i) => `${i ? "L" : "M"}${x(i)},${y(v)}`).join(" ");
  const ultimo = valores.length - 1;
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden="true">
      <path d={d} fill="none" stroke={color} strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={x(ultimo)} cy={y(valores[ultimo] ?? 0)} r={3} fill={acento} stroke="#fff" strokeWidth={1.5} />
    </svg>
  );
}
