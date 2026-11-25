/**
 * VAL-07 (DEC-AJ-19): qué explica «Agregar un trabajo» de Recepción según
 * la etapa de la Orden. Cuándo se ofrece lo decide el backend.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  definicionCerrada,
  explicacionTrabajoRecepcion,
} from "../src/features/ordenes-reparacion/trabajoRecepcion.ts";
import type { Orden } from "../src/types/api.ts";

function orden(estado: string, pasos: string[]): Orden {
  return {
    estado_workflow: estado,
    historial: pasos.map((referencia_id) => ({ referencia_id })),
  } as unknown as Orden;
}

test("en revisión con la carga abierta, el técnico revisa y cierra", () => {
  const enRevision = orden("EN_REVISION", ["PROC-REP-055", "PROC-REP-060"]);
  assert.equal(definicionCerrada(enRevision), false);
  assert.match(explicacionTrabajoRecepcion(enRevision), /revisión técnica/);
});

test("con la carga cerrada, el trabajo espera la decisión del cliente", () => {
  for (const cerrada of [
    orden("EN_REVISION", ["PROC-REP-065", "PROC-REP-129"]),
    orden("HABILITADA", ["PROC-REP-080", "PROC-REP-140"]),
  ]) {
    assert.equal(definicionCerrada(cerrada), true);
    assert.match(explicacionTrabajoRecepcion(cerrada), /decisión del cliente/);
  }
});

test("siempre aclara que agregar no reserva ni saltea la evaluación", () => {
  const texto = explicacionTrabajoRecepcion(orden("EN_COLA", ["PROC-REP-080"]));
  assert.match(texto, /evalúa antes de iniciarlo/);
  assert.match(texto, /no se reserva nada/);
});
