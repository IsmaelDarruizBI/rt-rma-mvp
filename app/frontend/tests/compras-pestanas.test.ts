/**
 * VAL-10: orden de las pestañas de Compras y la pestaña con la que abre.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  PESTANAS_COMPRAS,
  PESTANA_INICIAL_COMPRAS,
} from "../src/features/compras/pestanas.ts";

test("Compras ordena Órdenes de compra, Costos y Solicitudes", () => {
  assert.deepEqual(
    PESTANAS_COMPRAS.map(([, texto]) => texto),
    ["Órdenes de compra", "Costos", "Solicitudes"],
  );
});

test("Compras abre en Órdenes de compra", () => {
  assert.equal(PESTANA_INICIAL_COMPRAS, "ordenes");
});

test("conserva las tres pestañas, sin repetir", () => {
  const valores = PESTANAS_COMPRAS.map(([valor]) => valor);
  assert.deepEqual([...valores].sort(), ["costos", "ordenes", "solicitudes"]);
});
