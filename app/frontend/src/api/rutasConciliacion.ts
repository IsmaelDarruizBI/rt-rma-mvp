/**
 * Rutas de la conciliación de inventario, sin dependencias (se prueban con
 * node --test). Lo que define una vista previa se repite igual al aplicar:
 * con el mismo PDF y la misma ruta, un reintento lleva la misma clave de
 * idempotencia (`api/idempotencia.ts`).
 */

/** Lo que define una vista previa: se repite igual al aplicar. */
export interface ParametrosRecuento {
  usuarioId: string;
  nombre: string;
  /** Fecha efectiva elegida a mano (hora del negocio); null: la del PDF. */
  corte: string | null;
  motivoCorte: string | null;
}

export const BASE_CONCILIACIONES = "/api/inventory/reconciliations";

export function consulta(
  valores: Record<string, string | null | undefined>,
): string {
  const pares = Object.entries(valores).filter(
    (par): par is [string, string] =>
      typeof par[1] === "string" && par[1] !== "",
  );
  return pares.length ? `?${new URLSearchParams(pares)}` : "";
}

function deRecuento(parametros: ParametrosRecuento) {
  return {
    usuario_id: parametros.usuarioId,
    nombre: parametros.nombre,
    corte: parametros.corte,
    motivo_corte: parametros.motivoCorte,
  };
}

/** La ruta de la vista previa (no escribe nada). */
export function rutaVistaPrevia(parametros: ParametrosRecuento): string {
  return `${BASE_CONCILIACIONES}/preview${consulta(deRecuento(parametros))}`;
}

/** La ruta de aplicar: los parámetros de la vista previa y su huella. */
export function rutaAplicar(
  parametros: ParametrosRecuento,
  huella: string,
  recuentoCompleto: boolean,
): string {
  return `${BASE_CONCILIACIONES}${consulta({
    ...deRecuento(parametros),
    huella,
    recuento_completo: recuentoCompleto ? "true" : "false",
  })}`;
}
