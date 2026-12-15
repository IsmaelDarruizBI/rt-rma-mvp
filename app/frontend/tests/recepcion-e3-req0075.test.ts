/**
 * Entrega 3 de Recepción, REQ007.5 (DEC-AJ-91): Nueva Orden con Cliente externo elegido.
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { origenInicialAlta } from "../src/features/ordenes-reparacion/origenAlta.ts";

test("Nueva Orden abre con Cliente externo si el usuario puede crearlas", () => {
  assert.equal(origenInicialAlta(true), "CLIENTE_EXTERNO");
  // Sin ORDEN_CREAR no hay origen preelegido (como antes).
  assert.equal(origenInicialAlta(false), "");
});
