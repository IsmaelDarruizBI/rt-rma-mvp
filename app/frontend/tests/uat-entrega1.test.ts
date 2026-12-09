/**
 * Ajustes del UAT, entrega 1: REQ001 (anular), REQ003 (historial), REQ005
 * (datos del cliente), REQ010 (compras) y REQ011 (precio).
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { llevaClave } from "../src/api/idempotencia.ts";
import {
  alternarSolicitud,
  incluirSolicitud,
  quitarSolicitud,
  sinSolicitudesDe,
  textoStock,
} from "../src/features/compras/solicitudes.ts";
import { CODIGOS_DEL_TRABAJO } from "../src/features/ordenes-reparacion/acciones.ts";
import { avisoCancelacionOrden, motivosDeBloqueo } from "../src/features/ordenes-reparacion/cancelacion.ts";
import {
  difiereDeLaOrden,
  errorDeCliente,
  puedeEditarCliente,
} from "../src/features/ordenes-reparacion/datosCliente.ts";
import { veHistorialOrden } from "../src/features/ordenes-reparacion/detalleTecnico.ts";
import {
  pedidoModificarPrecio,
  preguntaAceptacion,
} from "../src/features/ordenes-reparacion/precioModelo.ts";

// --- REQ010 -----------------------------------------------------------------

test("REQ010: varias solicitudes del mismo insumo se acumulan en su línea", () => {
  let lineas = incluirSolicitud([], { insumo_id: "A", cantidad: "2" }, "10");
  lineas = incluirSolicitud(lineas, { insumo_id: "A", cantidad: "3" }, "99");
  lineas = incluirSolicitud(lineas, { insumo_id: "B", cantidad: "0.1" }, "0");
  lineas = incluirSolicitud(lineas, { insumo_id: "B", cantidad: "0.2" }, "0");
  assert.deepEqual(lineas, [
    { insumo_id: "A", cantidad: "5", costo_unitario: "10" },
    { insumo_id: "B", cantidad: "0.3", costo_unitario: "0" },
  ]);
  lineas = quitarSolicitud(lineas, { insumo_id: "A", cantidad: "2" });
  assert.equal(lineas[0].cantidad, "3");
  lineas = quitarSolicitud(lineas, { insumo_id: "A", cantidad: "3" });
  assert.deepEqual(lineas.map((l) => l.insumo_id), ["B"]);
});

test("REQ010: tildar, destildar y volver a tildar no duplica; respeta la línea manual", () => {
  const manual = { insumo_id: "A", cantidad: "4", costo_unitario: "10" };
  const s1 = { id: "S1", insumo_id: "A", cantidad: "2" };
  const s2 = { id: "S2", insumo_id: "A", cantidad: "3" };
  const inicio = { lineas: [manual], incluidas: [] as string[] };
  let estado = alternarSolicitud(inicio, s1, true, "99");
  assert.equal(estado.lineas[0].cantidad, "6");
  assert.equal(estado.lineas[0].costo_unitario, "10");
  // El mismo gesto repetido no suma otra vez.
  assert.equal(alternarSolicitud(estado, s1, true, "99"), estado);
  estado = alternarSolicitud(estado, s2, true, "99");
  assert.equal(estado.lineas[0].cantidad, "9");
  estado = alternarSolicitud(estado, s1, false, "99");
  assert.equal(estado.lineas[0].cantidad, "7");
  assert.equal(alternarSolicitud(estado, s1, false, "99"), estado);
  estado = alternarSolicitud(estado, s1, true, "99");
  assert.equal(estado.lineas[0].cantidad, "9");
  estado = alternarSolicitud(alternarSolicitud(estado, s1, false, "0"), s2, false, "0");
  // Vuelve a la línea cargada a mano, sin solicitudes.
  assert.deepEqual(estado, { lineas: [manual], incluidas: [] });
  assert.equal(estado.lineas.length, 1);
});

test("REQ010: quitar una línea deja fuera sus solicitudes", () => {
  const solicitudes = [
    { id: "S1", insumo_id: "A" },
    { id: "S2", insumo_id: "B" },
  ];
  assert.deepEqual(sinSolicitudesDe(["S1", "S2"], "A", solicitudes), ["S2"]);
});

test("REQ010: el stock actual; sin el dato no se muestra un cero", () => {
  const insumo = { id: "A", stock_fisico: "5", reservado: "2", disponible: "3", en_camino: "1" };
  assert.equal(
    textoStock("A", [insumo]),
    "stock actual: físico 5 · reservado 2 · disponible 3 · en camino 1",
  );
  assert.equal(textoStock("Z", [insumo]), "stock actual: sin datos");
});

// --- REQ003 -----------------------------------------------------------------

test("REQ003: Recepción no ve el Historial; los demás sí", () => {
  assert.equal(veHistorialOrden({ rol: "RECEPCION" }), false);
  for (const rol of ["TECNICO", "COORDINADOR_RMA", "ADMINISTRADOR"] as const) {
    assert.equal(veHistorialOrden({ rol }), true);
  }
  assert.equal(veHistorialOrden({ rol: "RECEPCION", permisos: ["HISTORIAL_ORDEN_CONSULTAR"] }), true);
});

// --- REQ005 -----------------------------------------------------------------

test("REQ005: quién edita el cliente y qué se valida", () => {
  assert.equal(puedeEditarCliente({ rol: "RECEPCION" }), true);
  assert.equal(puedeEditarCliente({ rol: "TECNICO" }), false);
  const bien = { nombre_apellido: "Ana", telefono: "1", email: null };
  assert.equal(errorDeCliente(bien), null);
  assert.match(errorDeCliente({ ...bien, nombre_apellido: " " }) ?? "", /nombre/);
  assert.match(errorDeCliente({ ...bien, telefono: "" }) ?? "", /teléfono/);
  assert.match(errorDeCliente({ ...bien, email: "a@b" }) ?? "", /email/);
  assert.equal(difiereDeLaOrden(bien, { ...bien }), false);
  assert.equal(difiereDeLaOrden(bien, { ...bien, telefono: "2" }), true);
});

// --- REQ011 -----------------------------------------------------------------

test("REQ011: precio, motivo y, si corresponde, la aceptación del cliente", () => {
  assert.equal(pedidoModificarPrecio("100", "100", "x", false, ""), null);
  assert.equal(pedidoModificarPrecio("100", "120", " ", false, ""), null);
  assert.equal(pedidoModificarPrecio("100", "120", "x", true, ""), null);
  assert.deepEqual(pedidoModificarPrecio("100", "120,50", " x ", false, ""), {
    precio: "120.50",
    motivo: "x",
    canal_aceptacion: null,
  });
  assert.equal(pedidoModificarPrecio("100", "120", "x", true, "NO")?.canal_aceptacion, null);
  assert.equal(
    pedidoModificarPrecio("100", "120", "x", true, "WHATSAPP")?.canal_aceptacion,
    "WHATSAPP",
  );
  assert.equal(pedidoModificarPrecio("100", "", "x", true, "NO", true), null);
  assert.equal(pedidoModificarPrecio("100", "", "x", true, "WHATSAPP", true)?.precio, "100");
  assert.equal(preguntaAceptacion("AUTORIZADO", false), true);
  assert.equal(preguntaAceptacion("AUTORIZADO", true), false);
  assert.equal(preguntaAceptacion("PENDIENTE", false), false);
});

test("REQ011: se ofrece en el trabajo y el envío lleva clave", () => {
  assert.ok(CODIGOS_DEL_TRABAJO.has("MODIFICAR_PRECIO"));
  assert.ok(llevaClave("/api/orders/OR-1/details/DET-1/price-change"));
});

// --- REQ001 -----------------------------------------------------------------

test("REQ001: el aviso dice qué queda pendiente al anular", () => {
  const orden = {
    reparaciones_detail: [],
    custodia: { estado: "EN_CUSTODIA" },
    resumen: { pagado: "100", devuelto: "0" },
  };
  assert.match(
    avisoCancelacionOrden(orden),
    /sale del taller\. Se cierra sola al devolver el equipo y devolver el dinero pagado\./,
  );
  assert.match(
    avisoCancelacionOrden({ ...orden, custodia: { estado: "NO_RECIBIDO" }, resumen: { pagado: "0" } }),
    /CANCELADA y cerrada/,
  );
  assert.deepEqual(motivosDeBloqueo("No se puede anular todavia: hay trabajos COMPLETOS."), [
    "Hay trabajos COMPLETOS",
  ]);
});
