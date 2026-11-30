/**
 * VAL-39 (DEC-AJ-49): la observación de la Orden de un Equipo RT es
 * opcional. El botón «Crear la orden» no depende de ella; lo vacío o solo
 * espacios se envía como «sin observación». Al corregir el ingreso (P-29),
 * Equipo RT también la acepta vacía; Cliente Externo y Garantía RMA no.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  observacionParaEnviar,
  puedeCrearOrdenRt,
} from "../src/features/reparacion-rt/filtros.ts";
import {
  fallaObligatoriaAlCorregir,
  puedeGuardarIngreso,
} from "../src/features/ordenes-reparacion/recepcionUx.ts";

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

// --- P-29: corregir el ingreso -------------------------------------------------

test("solo Equipo RT corrige el ingreso sin observación", () => {
  assert.equal(fallaObligatoriaAlCorregir("RT_INTERNO"), false);
  assert.equal(fallaObligatoriaAlCorregir("CLIENTE_EXTERNO"), true);
  assert.equal(fallaObligatoriaAlCorregir("RMA_GARANTIA_REPARACION"), true);
});

test("«Guardar datos del ingreso» sin observación: Equipo RT sí, los demás no", () => {
  const base = { deshabilitado: false, hayEquipo: true };
  for (const falla of ["", "   "]) {
    assert.equal(puedeGuardarIngreso({ ...base, falla, origen: "RT_INTERNO" }), true);
    assert.equal(puedeGuardarIngreso({ ...base, falla, origen: "CLIENTE_EXTERNO" }), false);
    assert.equal(
      puedeGuardarIngreso({ ...base, falla, origen: "RMA_GARANTIA_REPARACION" }),
      false,
    );
  }
  assert.equal(puedeGuardarIngreso({ ...base, falla: "No carga.", origen: "CLIENTE_EXTERNO" }), true);
});

test("sin equipo o sin permiso no se guarda, en ningún origen", () => {
  assert.equal(
    puedeGuardarIngreso({ deshabilitado: true, hayEquipo: true, falla: "x", origen: "RT_INTERNO" }),
    false,
  );
  assert.equal(
    puedeGuardarIngreso({ deshabilitado: false, hayEquipo: false, falla: "x", origen: "RT_INTERNO" }),
    false,
  );
});
