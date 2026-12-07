/**
 * Lotes y series de un insumo (DEC-MI-10).
 *
 * El saldo de cada lote sale del libro; el «stock sin lote identificado» es
 * el físico menos los lotes: el stock que había antes de controlar el
 * insumo por lote, sin números inventados. La disponibilidad sigue siendo
 * una por insumo.
 */

import { useEffect, useState } from "react";

import { get } from "../../api/client";
import { Campo, colores, estiloInput } from "../../components/ui";
import { NOMBRE_CONTROL, muestraLotes, opcionesDeLote, origenDelLote } from "./saldos";
import type { LecturaSaldos, SaldosDeInsumo } from "./saldos";

export type { ControlInsumo, SaldoLote, SaldosDeInsumo } from "./saldos";
export { NOMBRE_CONTROL } from "./saldos";

export function leerSaldos(insumoId: string): Promise<SaldosDeInsumo> {
  return get<SaldosDeInsumo>(
    `/api/inventory/${encodeURIComponent(insumoId)}/lots`,
  );
}

/** Saldos de un insumo; `version` fuerza releerlos después de operar. */
export function useSaldosLotes(
  insumoId: string | null,
  version = 0,
): SaldosDeInsumo | null {
  return useLecturaSaldos(insumoId, version).saldos;
}

/** Lo mismo, distinguiendo «cargando» de «no se pudo leer», con reintento. */
export function useLecturaSaldos(
  insumoId: string | null,
  version = 0,
): LecturaSaldos & { reintentar: () => void } {
  const [lectura, setLectura] = useState<LecturaSaldos>({ saldos: null, error: false });
  const [intento, setIntento] = useState(0);
  useEffect(() => {
    if (!insumoId) return;
    let vigente = true;
    setLectura((previa) => ({ ...previa, error: false }));
    leerSaldos(insumoId)
      .then((saldos) => vigente && setLectura({ saldos, error: false }))
      .catch(() => vigente && setLectura({ saldos: null, error: true }));
    return () => {
      vigente = false;
    };
  }, [insumoId, version, intento]);
  return { ...lectura, reintentar: () => setIntento((n) => n + 1) };
}

export function LotesDelInsumo({ saldos }: { saldos: SaldosDeInsumo | null }) {
  if (!saldos) return null;
  return (
    <div style={{ margin: "0 0 0.6rem", fontSize: "0.85rem" }}>
      <p style={{ margin: "0.6rem 0 0.3rem", fontWeight: 600, fontSize: "0.9rem" }}>
        Lotes · control: {NOMBRE_CONTROL[saldos.control]}
      </p>
      {!muestraLotes(saldos) ? (
        <p style={{ margin: 0, color: colores.suave }}>
          El insumo no se controla por lote.
        </p>
      ) : (
        <ul style={{ margin: 0, paddingLeft: "1.1rem" }}>
          {saldos.lotes.map(({ lote, saldo }) => (
            <li key={lote.id}>
              {lote.serie ? "Serie" : "Lote"} {lote.numero}: {saldo}
              <span style={{ color: colores.suave }}> · {origenDelLote({ lote, saldo })}</span>
            </li>
          ))}
          <li>
            Stock sin lote identificado: {saldos.sin_lote_identificado}
          </li>
        </ul>
      )}
    </div>
  );
}

/** Elegir de dónde sale una cantidad: un lote con saldo o el stock sin
 * lote identificado (`""`). */
export function SelectorLote({
  saldos,
  valor,
  onCambio,
  etiqueta = "Lote de donde sale",
  deshabilitado = false,
}: {
  saldos: SaldosDeInsumo;
  valor: string;
  onCambio: (loteId: string) => void;
  etiqueta?: string;
  deshabilitado?: boolean;
}) {
  return (
    <Campo etiqueta={etiqueta}>
      <select
        value={valor}
        onChange={(e) => onCambio(e.target.value)}
        disabled={deshabilitado}
        style={estiloInput}
      >
        {opcionesDeLote(saldos, valor).map((opcion) => (
          <option key={opcion.valor} value={opcion.valor}>
            {opcion.texto}
          </option>
        ))}
      </select>
    </Campo>
  );
}
