/**
 * VAL-19 (DEC-AJ-28): «Buscar datos» completa el formulario de Nueva Orden
 * con lo que devuelve la búsqueda de clientes existente (nuestra base o la
 * fuente externa autorizada).
 *
 * - Con un único resultado confiable completa los campos que trae (nombre y
 *   apellido y, si viene, el teléfono); nunca inventa los que no trae.
 * - Un campo que el usuario ya cargó a mano y que difiere no se pisa: queda
 *   como conflicto, para confirmar.
 * - Varios resultados, ninguno o un error: no completa nada (se elige o se
 *   carga a mano). Todo queda editable.
 *
 * Sin React ni DOM: se prueba con node --test.
 */

import type { BusquedaCliente } from "../../types/api";

export type CampoCliente = "nombreApellido" | "telefono";

export interface DatosDelCliente {
  nombreApellido: string;
  telefono: string;
}

/** Lo que encontró la búsqueda para un único cliente. */
export interface ClienteEncontrado {
  nombreApellido: string;
  telefono: string | null;
  /** El cliente de nuestra base (se vincula); `null` si es externo. */
  clienteId: string | null;
}

export const ETIQUETA_CAMPO: Record<CampoCliente, string> = {
  nombreApellido: "Nombre y apellido",
  telefono: "Teléfono",
};

/** El único resultado confiable de la búsqueda, o `null`. */
export function candidatoUnico(
  resultado: BusquedaCliente,
): ClienteEncontrado | null {
  if (resultado.estado !== "ENCONTRADO") return null;
  const { conocidos, externos } = resultado;
  if (conocidos.length === 1 && externos.length === 0) {
    const [conocido] = conocidos;
    return {
      nombreApellido: conocido.nombre_apellido,
      telefono: conocido.telefono || null,
      clienteId: conocido.cliente_id,
    };
  }
  if (conocidos.length === 0 && externos.length === 1) {
    return {
      nombreApellido: externos[0].nombre_apellido,
      telefono: null,
      clienteId: null,
    };
  }
  return null;
}

/**
 * Qué campos completar y cuáles piden confirmación. `editados`: los que el
 * usuario cambió a mano (los valores iniciales del formulario no cuentan).
 */
export function autocompletar(
  encontrado: ClienteEncontrado,
  actuales: DatosDelCliente,
  editados: ReadonlySet<CampoCliente>,
): { aplicar: Partial<DatosDelCliente>; conflictos: CampoCliente[] } {
  const aplicar: Partial<DatosDelCliente> = {};
  const conflictos: CampoCliente[] = [];
  for (const campo of ["nombreApellido", "telefono"] as const) {
    const valor = (encontrado[campo] ?? "").trim();
    if (!valor) continue; // la búsqueda no lo trajo: no se inventa
    const actual = actuales[campo].trim();
    if (actual === valor) continue;
    if (editados.has(campo) && actual !== "") conflictos.push(campo);
    else aplicar[campo] = valor;
  }
  return { aplicar, conflictos };
}
