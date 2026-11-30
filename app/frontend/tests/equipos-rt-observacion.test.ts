/**
 * VAL-39 (DEC-AJ-49): la observación de la Orden de un Equipo RT es
 * opcional. El botón «Crear la orden» no depende de ella; lo vacío o solo
 * espacios se envía como «sin observación».
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  observacionParaEnviar,
  puedeCrearOrdenRt,
} from "../src/features/reparacion-rt/filtros.ts";

test("se puede crear la Orden sin observación", () => {
  assert.equal(puedeCrearOrdenRt({ ocupado: false, pideConfirmar: false, confirmado: false }), true);
});

test("mientras envía, o sin confirmar las coincidencias, no", () => {
  assert.equal(puedeCrearOrdenRt({ ocupado: true, pideConfirmar: false, confirmado: false }), false);
  assert.equal(puedeCrearOrdenRt({ ocupado: false, pideConfirmar: true, confirmado: false }), false);
  assert.equal(puedeCrearOrdenRt({ ocupado: false, pideConfirmar: true, confirmado: true }), true);
});

test("vacía o solo espacios se envía como sin observación; con texto, sin espacios sobrantes", () => {
  assert.equal(observacionParaEnviar(""), null);
  assert.equal(observacionParaEnviar("   \n  "), null);
  assert.equal(observacionParaEnviar("  No carga.  "), "No carga.");
});
