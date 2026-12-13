/**
 * REQ013 con REQ014 (Recepción, entrega 2): «Buscar cliente o equipo» en
 * Nueva Orden, junto a «Consultar datos por DNI» (antes «Buscar datos»; sigue igual, VAL-19).
 *
 * - D-1: se busca por DNI, nombre, apellido, nombre completo o IMEI (lo
 *   interpreta el backend). Cada resultado se carga como «solo el cliente»
 *   o «cliente y equipo». Todo queda editable. Nunca se recuperan PIN,
 *   reparaciones, precios, pagos, observaciones ni garantías: la respuesta
 *   no los trae y el mapeo copia solo los campos permitidos.
 * - D-2: «⚠ Orden abierta: OR-xxxx» e «IMEI asociado a N clientes» son
 *   avisos informativos: no bloquean ni agregan validaciones.
 *
 * Sin React ni DOM: se prueba con node --test. La ventana está en
 * `VentanaBuscadorClientes.tsx`.
 */

import type {
  BusquedaClientes,
  ClienteBuscado,
  EquipoDeCliente,
  ModeloEquipo,
} from "../../types/api";
import type { ClienteEncontrado } from "./autocompletarCliente.ts";
import { EQUIPO_VACIO, type EquipoElegido, normalizar } from "./modelosEquipo.ts";

/** Espera entre lo que se escribe y la consulta (Enter consulta ya). */
export const ESPERA_BUSQUEDA_MS = 300;

/** Ayuda bajo el campo de búsqueda: qué se puede buscar. */
export const AYUDA_BUSCADOR =
  "DNI (7 u 8 dígitos), IMEI (14 a 16 dígitos), o nombre o apellido (3 letras o más).";

/** Con texto vacío no se consulta (el backend explica los demás casos). */
export function debeConsultar(consulta: string): boolean {
  return consulta.trim() !== "";
}

// --- Cliente -----------------------------------------------------------------

/**
 * Lo que «Cargar solo el cliente» lleva al formulario. El formulario de
 * Nueva Orden no tiene email: el dato se muestra en el resultado, pero no
 * se carga.
 */
export interface ClienteParaFormulario {
  clienteId: string;
  nombreApellido: string;
  telefono: string;
  /** `null`: el cliente no tiene DNI (se conserva el que esté escrito). */
  dni: string | null;
}

export function clienteParaFormulario(cliente: ClienteBuscado): ClienteParaFormulario {
  return {
    clienteId: cliente.cliente_id,
    nombreApellido: cliente.nombre,
    telefono: cliente.telefono,
    dni: cliente.dni ?? null,
  };
}

/** Para el patrón de conflictos de VAL-19 (`autocompletar`). */
export function clienteEncontradoDe(datos: ClienteParaFormulario): ClienteEncontrado {
  return {
    nombreApellido: datos.nombreApellido,
    telefono: datos.telefono || null,
    clienteId: datos.clienteId,
  };
}

// --- Equipo ------------------------------------------------------------------

/**
 * Lo que «Cargar cliente y equipo» agrega: el Equipo ya conocido
 * (`equipoId`, como si se eligiera en «Buscar el equipo por IMEI o serie»),
 * su IMEI o su identificador provisional, y marca, modelo, variante y color.
 */
export interface EquipoParaFormulario {
  /** `null`: el Equipo no se puede vincular (ver `vinculable`). */
  equipoId: string | null;
  imei: string;
  /** Se envía aunque el campo no se muestre: vincula por número de serie. */
  numeroSerie: string;
  imeiNoDisponible: boolean;
  identificadorProvisional: string | null;
  /**
   * El backend vincula un Equipo solo si el ingreso comparte su IMEI o su
   * número de serie. Sin ninguno de los dos se cargan sus datos (marca,
   * modelo, color) sin vincular su historial.
   */
  vinculable: boolean;
  equipo: EquipoElegido;
}

/** El modelo del catálogo técnico con la misma marca, modelo y variante. */
export function modeloDelCatalogo(
  equipo: Pick<EquipoDeCliente, "marca" | "modelo" | "variante">,
  modelos: ModeloEquipo[],
): ModeloEquipo | null {
  const marca = normalizar(equipo.marca);
  const modelo = normalizar(equipo.modelo);
  const variante = normalizar(equipo.variante ?? "");
  return (
    modelos.find(
      (candidato) =>
        normalizar(candidato.marca) === marca &&
        normalizar(candidato.modelo) === modelo &&
        normalizar(candidato.variante ?? "") === variante,
    ) ?? null
  );
}

/**
 * El equipo para el formulario. Si el modelo está en el catálogo técnico se
 * elige de ahí; si no, queda cargado a mano (marca, modelo y variante).
 */
export function equipoParaFormulario(
  equipo: EquipoDeCliente,
  modelos: ModeloEquipo[],
): EquipoParaFormulario {
  const color = equipo.color ?? "";
  const delCatalogo = modeloDelCatalogo(equipo, modelos);
  const elegido: EquipoElegido = delCatalogo
    ? {
        ...EQUIPO_VACIO,
        modo: "catalogo",
        modeloId: delCatalogo.id,
        nombreModelo: delCatalogo.nombre,
        marca: equipo.marca,
        modelo: equipo.modelo,
        variante: equipo.variante ?? "",
        color,
      }
    : {
        ...EQUIPO_VACIO,
        modo: "manual",
        marca: equipo.marca,
        modelo: equipo.modelo,
        variante: equipo.variante ?? "",
        color,
      };
  const imei = equipo.imei ?? "";
  const numeroSerie = equipo.numero_serie ?? "";
  const vinculable = Boolean(imei || numeroSerie);
  // VAL-01: sin IMEI, el identificador provisional del Equipo (es el suyo y
  // el backend lo conserva al reusar la identidad). Si el Equipo no se puede
  // vincular, no se carga: otro Equipo no puede tener el mismo provisional.
  const provisional =
    !imei && vinculable ? (equipo.identificador_provisional ?? null) : null;
  return {
    equipoId: vinculable ? equipo.equipo_id : null,
    imei,
    numeroSerie: vinculable ? numeroSerie : "",
    imeiNoDisponible: provisional !== null,
    identificadorProvisional: provisional,
    vinculable,
    equipo: elegido,
  };
}

/** «Apple iPhone 15 Pro · Negro · IMEI 3567…» para elegir el equipo. */
export function etiquetaEquipo(equipo: EquipoDeCliente): string {
  const modelo = [equipo.marca, equipo.modelo, equipo.variante].filter(Boolean).join(" ");
  const identificacion = equipo.imei
    ? `IMEI ${equipo.imei}`
    : equipo.identificador_provisional
      ? `Provisional ${equipo.identificador_provisional}`
      : equipo.numero_serie
        ? `Serie ${equipo.numero_serie}`
        : "Sin IMEI";
  return [modelo, equipo.color, identificacion].filter(Boolean).join(" · ");
}

// --- Avisos (D-2: informativos, no bloquean) ---------------------------------

/**
 * «⚠ Orden abierta: OR-xxxx», o `null` si no hay una con el mismo Equipo.
 * Si es de otro cliente se dice así, sin datos de ese cliente; sin permiso
 * de consultar Órdenes, sin el código.
 */
export function avisoOrdenAbierta(
  equipo: Pick<EquipoDeCliente, "orden_abierta_id" | "orden_abierta_otro_cliente" | "hay_orden_abierta">,
): string | null {
  if (!equipo.hay_orden_abierta && !equipo.orden_abierta_id) return null;
  const codigo = equipo.orden_abierta_id ? `: ${equipo.orden_abierta_id}` : "";
  return equipo.orden_abierta_otro_cliente
    ? `⚠ Este equipo tiene una Orden abierta de otro cliente${codigo}`
    : `⚠ Orden abierta${codigo}`;
}

/** Con criterio IMEI y más de un cliente: «IMEI asociado a N clientes». */
export function avisoImeiVariosClientes(
  resultado: Pick<BusquedaClientes, "criterio" | "clientes_con_imei">,
): string | null {
  const cantidad = resultado.clientes_con_imei ?? 0;
  return resultado.criterio === "IMEI" && cantidad > 1
    ? `IMEI asociado a ${cantidad} clientes`
    : null;
}

/** Hay más coincidencias que las mostradas. */
export function avisoTruncado(
  resultado: Pick<BusquedaClientes, "truncado" | "limite">,
): string | null {
  return resultado.truncado
    ? `Se muestran los primeros ${resultado.limite} resultados: precisá la búsqueda para ver otros.`
    : null;
}

/** «3 Órdenes» o «Sin Órdenes», para el resumen del cliente. */
export function textoOrdenes(ordenes: number): string {
  if (ordenes === 0) return "Sin Órdenes";
  return ordenes === 1 ? "1 Orden" : `${ordenes} Órdenes`;
}
