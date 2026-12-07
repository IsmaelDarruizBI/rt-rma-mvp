/**
 * Ajuste de inventario por cantidad contada (DEC-AJ-73), sin React.
 *
 * El usuario ingresa lo que contó, no la diferencia. Acá solo se valida el
 * dato y se muestra el efecto (diferencia, físico y disponible
 * resultantes): el backend calcula todo de nuevo dentro de la transacción,
 * con el producto bloqueado, y rechaza con `STOCK_CAMBIADO` si el físico ya
 * no es el que vio el usuario. Solo productos sin lote ni serie: los
 * controlados siguen con el ajuste por diferencia y lote.
 */

/** Lo que el usuario vio al abrir el ajuste (o lo que devolvió el backend
 * con `STOCK_CAMBIADO`). */
export interface ValoresStock {
  stock_fisico: string;
  reservado: string;
  disponible: string;
}

export interface CalculoAjuste {
  /** La cantidad contada normalizada (punto decimal), o null si no es válida. */
  contado: string | null;
  /** Por qué no se puede confirmar (null si se puede). */
  problema: string | null;
  diferencia: number | null;
  fisicoResultante: number | null;
  disponibleResultante: number | null;
}

const NUMERO = /^\d{1,9}([.,]\d{1,3})?$/;

/** Redondeo a 3 decimales, como la base (numeric(12,3)). */
function r3(valor: number): number {
  return Math.round(valor * 1000) / 1000;
}

/** La cantidad contada tal como la escribió el usuario, o null. */
export function leerContado(texto: string): string | null {
  const limpio = texto.trim();
  if (!NUMERO.test(limpio)) return null;
  return limpio.replace(",", ".");
}

export function calcularAjuste(valores: ValoresStock, texto: string): CalculoAjuste {
  const vacio = { contado: null, diferencia: null, fisicoResultante: null, disponibleResultante: null };
  if (texto.trim() === "") return { ...vacio, problema: "Ingresá la cantidad física contada." };
  const contado = leerContado(texto);
  if (contado === null) {
    return { ...vacio, problema: "La cantidad contada tiene que ser un número mayor o igual a cero." };
  }
  const fisico = Number(valores.stock_fisico);
  const reservado = Number(valores.reservado);
  const nuevo = Number(contado);
  const diferencia = r3(nuevo - fisico);
  const calculo = {
    contado,
    diferencia,
    fisicoResultante: r3(nuevo),
    disponibleResultante: r3(nuevo - reservado),
  };
  if (diferencia === 0) {
    return { ...calculo, problema: "La cantidad contada es igual al stock físico: no hay diferencia que ajustar." };
  }
  if (nuevo < reservado) {
    return {
      ...calculo,
      problema: `El físico no puede quedar por debajo de lo reservado (${valores.reservado}): regularizá antes esas reservas.`,
    };
  }
  return { ...calculo, problema: null };
}

/** Se puede pasar a la confirmación: cantidad válida, con diferencia y motivo. */
export function puedeConfirmar(calculo: CalculoAjuste, motivo: string): boolean {
  return calculo.problema === null && motivo.trim() !== "";
}

/** «+3», «−3»: la diferencia con su signo. */
export function textoDiferencia(diferencia: number): string {
  return diferencia > 0 ? `+${diferencia}` : `−${Math.abs(diferencia)}`;
}

export interface DatosAjusteConteo {
  stock_contado: string;
  stock_fisico_esperado: string;
  motivo: string;
  observacion: string | null;
}

/** El cuerpo del ajuste por cantidad contada: siempre confirmado (la
 * pantalla ya mostró el efecto) y con el físico que vio el usuario. */
export function cuerpoAjusteConteo(
  usuarioId: string,
  datos: DatosAjusteConteo,
  operacionId: string,
): Record<string, unknown> {
  return {
    usuario_id: usuarioId,
    stock_contado: datos.stock_contado,
    stock_fisico_esperado: datos.stock_fisico_esperado,
    motivo: datos.motivo.trim(),
    observacion: datos.observacion?.trim() || null,
    confirmado: true,
    operacion_id: operacionId,
  };
}

/** Los valores actuales que devuelve `STOCK_CAMBIADO`, o null si no
 * vinieron completos. Recibe `ApiError.datos`, que es el objeto `error`
 * entero de la respuesta: los valores están en su campo `datos`. */
export function valoresDeStockCambiado(errorApi: Record<string, unknown>): ValoresStock | null {
  const anidados = errorApi.datos;
  if (typeof anidados !== "object" || anidados === null) return null;
  const { stock_fisico, reservado, disponible } = anidados as Record<string, unknown>;
  const texto = (v: unknown) => (typeof v === "string" || typeof v === "number" ? String(v) : null);
  const f = texto(stock_fisico);
  const r = texto(reservado);
  const d = texto(disponible);
  return f !== null && r !== null && d !== null ? { stock_fisico: f, reservado: r, disponible: d } : null;
}
