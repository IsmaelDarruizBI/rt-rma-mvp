/**
 * REQ010: revisar solicitudes de compra.
 *
 * - El stock ACTUAL (físico, reservado, disponible y en camino) junto a cada
 *   solicitud. Sin el dato no se muestra un cero: se dice que no está.
 * - Al armar la orden de compra, varias solicitudes del mismo insumo se
 *   acumulan en su única línea; al destildar una, se descuenta.
 */

import type { ItemOrdenCompra, SolicitudCompra } from "../../api/compras";
import type { SituacionInsumo } from "../../types/api";

type Lineas = ItemOrdenCompra[];

/** El stock de hoy de un insumo, para decidir una solicitud. */
export function textoStock(
  insumoId: string,
  insumos: Pick<
    SituacionInsumo,
    "id" | "stock_fisico" | "reservado" | "disponible" | "en_camino"
  >[],
): string {
  const insumo = insumos.find((i) => i.id === insumoId);
  if (!insumo) return "stock actual: sin datos";
  const enCamino =
    insumo.en_camino == null ? "" : ` · en camino ${insumo.en_camino}`;
  return (
    `stock actual: físico ${insumo.stock_fisico} · reservado ` +
    `${insumo.reservado} · disponible ${insumo.disponible}${enCamino}`
  );
}

const numero = (valor: string | number): number => {
  const n = Number(valor);
  return Number.isFinite(n) ? n : 0;
};

// Las cantidades admiten decimales: sin arrastre binario (0.1 + 0.2).
const texto = (n: number): string => String(Math.round(n * 1000) / 1000);

/** Incluye una solicitud: suma su cantidad a la línea del insumo. */
export function incluirSolicitud(
  lineas: Lineas,
  solicitud: Pick<SolicitudCompra, "insumo_id" | "cantidad">,
  costo: string,
): Lineas {
  if (!lineas.some((l) => l.insumo_id === solicitud.insumo_id)) {
    return [
      ...lineas,
      {
        insumo_id: solicitud.insumo_id,
        cantidad: String(solicitud.cantidad),
        costo_unitario: costo,
      },
    ];
  }
  return lineas.map((l) =>
    l.insumo_id === solicitud.insumo_id
      ? { ...l, cantidad: texto(numero(l.cantidad) + numero(solicitud.cantidad)) }
      : l,
  );
}

/** Destilda una solicitud: descuenta su cantidad; la línea sin nada sale. */
export function quitarSolicitud(
  lineas: Lineas,
  solicitud: Pick<SolicitudCompra, "insumo_id" | "cantidad">,
): Lineas {
  return lineas.flatMap((l) => {
    if (l.insumo_id !== solicitud.insumo_id) return [l];
    const resto = numero(l.cantidad) - numero(solicitud.cantidad);
    return resto > 0.0005 ? [{ ...l, cantidad: texto(resto) }] : [];
  });
}

/**
 * Tildar o destildar una solicitud. Repetir el mismo gesto no cambia nada:
 * una solicitud ya incluida no se vuelve a sumar ni una excluida se descuenta.
 * Si el insumo ya tenía una línea cargada a mano, la cantidad se suma a ella.
 */
export function alternarSolicitud(
  estado: { lineas: Lineas; incluidas: string[] },
  solicitud: Pick<SolicitudCompra, "id" | "insumo_id" | "cantidad">,
  marcar: boolean,
  costo: string,
): { lineas: Lineas; incluidas: string[] } {
  const yaIncluida = estado.incluidas.includes(solicitud.id);
  if (marcar === yaIncluida) return estado;
  return marcar
    ? {
        lineas: incluirSolicitud(estado.lineas, solicitud, costo),
        incluidas: [...estado.incluidas, solicitud.id],
      }
    : {
        lineas: quitarSolicitud(estado.lineas, solicitud),
        incluidas: estado.incluidas.filter((id) => id !== solicitud.id),
      };
}

/**
 * Quitar la línea entera deja fuera de la orden a las solicitudes de ese
 * insumo: no pueden quedar atendidas por una compra que no las incluye.
 */
export function sinSolicitudesDe(
  incluidas: string[],
  insumoId: string,
  solicitudes: Pick<SolicitudCompra, "id" | "insumo_id">[],
): string[] {
  return incluidas.filter(
    (id) => solicitudes.find((s) => s.id === id)?.insumo_id !== insumoId,
  );
}

const ESTADO_SOLICITUD: Record<SolicitudCompra["estado"], string> = {
  PENDIENTE: "Pendiente",
  EN_ORDEN: "En orden de compra",
  DESCARTADA: "Descartada",
};

const ORIGEN_SOLICITUD: Record<SolicitudCompra["origen"], string> = {
  MANUAL: "Manual",
  FALTANTE: "Por faltante",
  STOCK_MINIMO: "Por stock mínimo",
};

/**
 * P-41 (REQ010.1): lo que muestra «Ver solicitud» al armar la orden de
 * compra. Solo lee: abrirlo o cerrarlo no cambia lo tildado ni las
 * cantidades. Sin el insumo en la lista, el stock dice que no hay datos.
 */
export function detalleSolicitud(
  solicitud: SolicitudCompra,
  insumos: Pick<
    SituacionInsumo,
    "id" | "codigo" | "stock_fisico" | "reservado" | "disponible" | "en_camino"
  >[],
  nombreInsumo: (id: string) => string,
  fecha: (iso: string) => string,
): { etiqueta: string; valor: string }[] {
  const insumo = insumos.find((i) => i.id === solicitud.insumo_id);
  const filas = [
    { etiqueta: "Producto", valor: nombreInsumo(solicitud.insumo_id) },
    { etiqueta: "SKU", valor: insumo?.codigo || solicitud.insumo_id },
    { etiqueta: "Cantidad solicitada", valor: String(solicitud.cantidad) },
    { etiqueta: "Solicitada por", valor: solicitud.usuario_id },
    { etiqueta: "Fecha", valor: fecha(solicitud.fecha) },
    { etiqueta: "Origen", valor: ORIGEN_SOLICITUD[solicitud.origen] ?? solicitud.origen },
    { etiqueta: "Motivo y observaciones", valor: solicitud.motivo || "—" },
  ];
  if (solicitud.ordenes.length > 0) {
    filas.push({ etiqueta: "Órdenes", valor: solicitud.ordenes.join(", ") });
  }
  filas.push(
    insumo
      ? { etiqueta: "Stock físico", valor: insumo.stock_fisico }
      : { etiqueta: "Stock", valor: "sin datos" },
  );
  if (insumo) {
    filas.push(
      { etiqueta: "Reservado", valor: insumo.reservado },
      { etiqueta: "Disponible", valor: insumo.disponible },
      { etiqueta: "En camino", valor: insumo.en_camino ?? "sin datos" },
    );
  }
  filas.push({
    etiqueta: "Estado",
    valor:
      (ESTADO_SOLICITUD[solicitud.estado] ?? solicitud.estado) +
      (solicitud.orden_compra_id ? ` (${solicitud.orden_compra_id})` : ""),
  });
  return filas;
}
