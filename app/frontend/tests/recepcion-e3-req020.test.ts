/**
 * Entrega 3 de Recepción, REQ020 (DEC-AJ-92): vista global de movimientos y cambios del catálogo.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import type { CambioConfiguracion } from "../src/api/configuracion.ts";
import type { MovimientoInventario } from "../src/types/api.ts";
import {
  agruparCambios,
  cantidadConSigno,
  diaIso,
  ETIQUETA_CAMPO_CATALOGO,
  filtrarCambios,
  filtrarMovimientos,
  ordenarMovimientos,
  origenDelMovimiento,
  periodoConsultado,
  textoStock,
} from "../src/features/inventario/movimientosGlobales.ts";

function movimiento(datos: Partial<MovimientoInventario>): MovimientoInventario {
  return {
    id: "M-1",
    origen: "INVENTARIO",
    tipo: "INGRESO",
    insumo_id: "INS-001",
    cantidad: "2",
    fecha: "2026-12-10T12:00:00Z",
    usuario_id: "USR-REC",
    orden_id: null,
    detalle_id: null,
    ejecucion_id: null,
    movimiento_origen_id: null,
    observacion: "Compra",
    referencia: null,
    stock_anterior: "3",
    stock_resultante: "5",
    disponible_resultante: "5",
    ...datos,
  };
}

test("el período: últimos N días contando hoy, o el rango elegido", () => {
  const hoy = new Date("2026-12-15T15:00:00Z"); // 12:00 en Córdoba
  assert.deepEqual(periodoConsultado("7", hoy), { desde: "2026-12-09", hasta: "2026-12-15" });
  assert.deepEqual(periodoConsultado("30", hoy), { desde: "2026-11-16", hasta: "2026-12-15" });
  assert.deepEqual(
    periodoConsultado("personalizado", hoy, { desde: "2026-12-20", hasta: "2026-12-01" }),
    { desde: "2026-12-01", hasta: "2026-12-20" },
  );
  assert.deepEqual(periodoConsultado("personalizado", hoy, { desde: "", hasta: "" }), {
    desde: null,
    hasta: null,
  });
});

test("los movimientos se ordenan por fecha y no se inventa el stock", () => {
  const viejo = movimiento({ id: "A", fecha: "2026-12-01T10:00:00Z" });
  const nuevo = movimiento({ id: "B", fecha: "2026-12-02T10:00:00Z" });
  assert.deepEqual(ordenarMovimientos([viejo, nuevo], true).map((m) => m.id), ["B", "A"]);
  assert.deepEqual(ordenarMovimientos([nuevo, viejo], false).map((m) => m.id), ["A", "B"]);
  assert.equal(textoStock(viejo), "3 → 5");
  assert.equal(textoStock(movimiento({ stock_anterior: null, stock_resultante: null })), "No registrado");
  assert.equal(cantidadConSigno(movimiento({ tipo: "CONSUMO" })), "−2");
  assert.equal(cantidadConSigno(movimiento({ tipo: "CONSUMO_POR_CORRECCION" })), "−2");
  assert.equal(cantidadConSigno(movimiento({ tipo: "AJUSTE_POSITIVO" })), "+2");
  assert.equal(cantidadConSigno(movimiento({ tipo: "RESERVA" })), "2");
});

test("el origen lleva a la Orden cuando el movimiento es de una Orden", () => {
  assert.deepEqual(
    origenDelMovimiento(movimiento({ origen: "ORDEN", orden_id: "OR-000012", detalle_id: "DET-001" })),
    { texto: "OR-000012 · DET-001", ordenId: "OR-000012" },
  );
  assert.deepEqual(origenDelMovimiento(movimiento({ referencia: "REM-9" })), {
    texto: "Inventario · ref. REM-9",
    ordenId: null,
  });
});

test("los cambios campo a campo de una operación se agrupan en una fila", () => {
  const base = { entidad: "INSUMO", clave: "INS-010", usuario_id: "USR-REC", fecha: "2026-12-10T12:00:00Z" };
  const operaciones = agruparCambios([
    { ...base, campo: "nombre", valor_anterior: null, valor_nuevo: "Pantalla" },
    { ...base, campo: "unidad", valor_anterior: null, valor_nuevo: "u" },
    { ...base, fecha: "2026-12-11T12:00:00Z", campo: "nombre", valor_anterior: "Pantalla", valor_nuevo: "Pantalla A10" },
  ] as CambioConfiguracion[]);
  assert.equal(operaciones.length, 2);
  assert.equal(operaciones[0].clase, "Alta");
  assert.equal(operaciones[0].cambios.length, 2);
  assert.equal(operaciones[1].clase, "Modificación");
  // Revisión E3, hallazgo 7: completar campos vacíos no es un alta.
  const completar = agruparCambios([
    { ...base, campo: "stock_minimo", valor_anterior: null, valor_nuevo: "2" },
    { ...base, campo: "compatibilidad", valor_anterior: null, valor_nuevo: "MOD-1" },
  ] as CambioConfiguracion[]);
  assert.equal(completar[0].clase, "Modificación");
});

test("los días de los filtros son los de Córdoba, no los del navegador", () => {
  // 01:30 UTC del 16/12 es todavía el 15/12 en Córdoba (UTC−3).
  assert.equal(diaIso(new Date("2026-12-16T01:30:00Z")), "2026-12-15");
  assert.equal(diaIso(new Date("2026-12-16T03:00:00Z")), "2026-12-16");
  assert.deepEqual(periodoConsultado("7", new Date("2026-12-16T01:30:00Z")), {
    desde: "2026-12-09",
    hasta: "2026-12-15",
  });
  // Un cambio de mes y de año, en días de calendario.
  assert.deepEqual(periodoConsultado("7", new Date("2027-01-03T12:00:00Z")), {
    desde: "2026-12-28",
    hasta: "2027-01-03",
  });
  const tarde = [movimiento({ id: "T", fecha: "2026-12-16T01:30:00Z" })];
  assert.deepEqual(filtrarMovimientos(tarde, { desde: "2026-12-15", hasta: "2026-12-15" }).map((m) => m.id), ["T"]);
  assert.deepEqual(filtrarMovimientos(tarde, { desde: "2026-12-16", hasta: null }), []);
});

test("el precio de la auditoría es el de venta, no un costo", () => {
  assert.equal(ETIQUETA_CAMPO_CATALOGO.precio, "Precio de venta");
  assert.ok(!Object.keys(ETIQUETA_CAMPO_CATALOGO).some((campo) => campo.includes("costo")));
});

test("los movimientos se ordenan por instante aunque cambie el desfase", () => {
  const a = movimiento({ id: "A", fecha: "2026-12-01T10:00:00-03:00" }); // 13:00 UTC
  const b = movimiento({ id: "B", fecha: "2026-12-01T12:00:00Z" });
  assert.deepEqual(ordenarMovimientos([a, b], false).map((m) => m.id), ["B", "A"]);
});

test("los filtros se vuelven a aplicar en el navegador (backend anterior)", () => {
  const lista = [
    movimiento({ id: "A", usuario_id: "U1", fecha: "2026-12-01T15:00:00Z" }),
    movimiento({ id: "B", usuario_id: "U2", fecha: "2026-12-10T15:00:00Z" }),
  ];
  assert.deepEqual(
    filtrarMovimientos(lista, { usuarioId: "U2", desde: null, hasta: null }).map((m) => m.id),
    ["B"],
  );
  assert.deepEqual(
    filtrarMovimientos(lista, { desde: "2026-12-05", hasta: "2026-12-15" }).map((m) => m.id),
    ["B"],
  );
  const cambios = [
    { entidad: "INSUMO", clave: "I", campo: "nombre", usuario_id: "U1", fecha: "2026-12-01T15:00:00Z" },
  ] as CambioConfiguracion[];
  assert.equal(filtrarCambios(cambios, { usuarioId: "U2", desde: null, hasta: null }).length, 0);
  assert.equal(filtrarCambios(cambios, { desde: null, hasta: null }).length, 1);
});
