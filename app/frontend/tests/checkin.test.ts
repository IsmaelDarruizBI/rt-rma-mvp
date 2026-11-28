/**
 * Check-in (VAL-30, DEC-AJ-39): se registra desde la Orden después del alta
 * y antes de entregar (Pendiente, Verificado o No verificable) y define la
 * garantía de cada trabajo (la «con» o «sin» check-in de su Tipo).
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  ESTADO_CHECKIN,
  NOMBRE_ACCION,
  SITUACION,
  descripcionCheckin,
  estadoCheckin,
} from "../src/features/ordenes-reparacion/etiquetas.ts";

test("VAL-30: tres estados, Pendiente, Verificado y No verificable", () => {
  assert.equal(ESTADO_CHECKIN[estadoCheckin(true)], "Verificado");
  assert.equal(ESTADO_CHECKIN[estadoCheckin(false)], "No verificable");
  assert.equal(ESTADO_CHECKIN[estadoCheckin(null)], "Pendiente");
  assert.equal(ESTADO_CHECKIN[estadoCheckin(undefined)], "Pendiente");
});

test("verificado: la garantía con check-in de cada trabajo", () => {
  assert.equal(
    descripcionCheckin(true),
    "Verificado: se pudieron comprobar las funcionalidades (garantía con check-in de cada trabajo)",
  );
});

test("no verificable: la garantía sin check-in de cada trabajo", () => {
  assert.equal(
    descripcionCheckin(false),
    "No verificable: no fue posible comprobar las funcionalidades (garantía sin check-in de cada trabajo)",
  );
});

test("sin registrar: pendiente, se registra desde la Orden antes de entregar", () => {
  for (const valor of [null, undefined]) {
    assert.equal(
      descripcionCheckin(valor),
      "Pendiente: se registra desde la Orden, antes de entregar el equipo",
    );
  }
});

test("la acción tiene nombre legible", () => {
  assert.equal(NOMBRE_ACCION.REGISTRAR_CHECKIN, "Registrar Check-in");
});

test("avisada y saldada sin check-in: advertencia, no «lista para entregar»", () => {
  assert.equal(
    SITUACION.PENDIENTE_CHECKIN,
    "Pendiente de verificación de funciones básicas",
  );
});
