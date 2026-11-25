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
    origen: "CLIENTE_EXTERNO",
    estado_workflow: estado,
    historial: pasos.map((referencia_id) => ({ referencia_id })),
  } as unknown as Orden;
}

test("en revisión con la carga abierta, el técnico revisa y cierra", () => {
  const enRevision = orden("EN_REVISION", ["PROC-REP-055", "PROC-REP-060"]);
  assert.equal(definicionCerrada(enRevision), false);
  assert.match(explicacionTrabajoRecepcion(enRevision), /revisión técnica/);
});

test("VAL-15: con la carga cerrada, el trabajo de Recepción queda autorizado", () => {
  for (const cerrada of [
    orden("EN_REVISION", ["PROC-REP-065", "PROC-REP-129"]),
    orden("HABILITADA", ["PROC-REP-080", "PROC-REP-140"]),
  ]) {
    assert.equal(definicionCerrada(cerrada), true);
    const texto = explicacionTrabajoRecepcion(cerrada);
    assert.match(texto, /Queda autorizado al agregarlo/);
    assert.doesNotMatch(texto, /decisión del cliente/);
  }
});

test("VAL-16: en revisión la carga la cierra Recepción o el técnico", () => {
  const texto = explicacionTrabajoRecepcion(
    orden("EN_REVISION", ["PROC-REP-055"]),
  );
  assert.match(texto, /Recepción o el técnico/);
  assert.match(texto, /Finalizar la definición/);
});

test("siempre aclara que agregar no reserva ni saltea la evaluación", () => {
  const texto = explicacionTrabajoRecepcion(orden("EN_COLA", ["PROC-REP-080"]));
  assert.match(texto, /evalúa antes de iniciarlo/);
  assert.match(texto, /no se reserva nada/);
});
