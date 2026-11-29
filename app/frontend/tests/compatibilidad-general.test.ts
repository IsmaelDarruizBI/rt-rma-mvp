/**
 * DEC-AJ-47 (ABI-55): compatibilidad general Multimarca.
 *
 * La misma tabla de casos que prueba el backend
 * (`app/backend/tests/fixtures/compatibilidad_casos.json`): frontend y
 * backend aplican exactamente la misma regla.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import type { TipoReparacion } from "../src/types/api.ts";
import {
  esCompatible,
  marcaNoAppleConocida,
  tiposParaElEquipo,
} from "../src/features/ordenes-reparacion/compatibilidad.ts";

interface Caso {
  tipo: string;
  marca: string;
  modelo: string | null;
  compatible: boolean;
  motivo: string;
}

const tabla = JSON.parse(
  readFileSync(
    new URL("../../backend/tests/fixtures/compatibilidad_casos.json", import.meta.url),
    "utf8",
  ),
) as { tipos: Record<string, Partial<TipoReparacion>>; casos: Caso[] };

function tipo(clave: string): TipoReparacion {
  return {
    precio: "0",
    puntaje: 0,
    garantia_dias: 90,
    activo: true,
    ...tabla.tipos[clave],
  } as TipoReparacion;
}

for (const caso of tabla.casos) {
  test(`DEC-AJ-47: ${caso.tipo}, ${caso.motivo}`, () => {
    assert.equal(
      esCompatible(tipo(caso.tipo), { marca: caso.marca, modelo_tecnico_id: caso.modelo }),
      caso.compatible,
    );
  });
}

test("DEC-AJ-47: una marca conocida que no es Apple", () => {
  assert.equal(marcaNoAppleConocida("Samsung"), true);
  assert.equal(marcaNoAppleConocida(" apple "), false);
  assert.equal(marcaNoAppleConocida(""), false);
});

test("DEC-AJ-47: «+ Trabajo» ofrece Diagnóstico Multimarca a un Samsung con modelo y no a un iPhone", () => {
  const todos = ["DIAGNOSTICO_MULTIMARCA", "DIAGNOSTICO_APPLE", "BATERIA_MULTIMARCA"].map(tipo);
  const samsung = tiposParaElEquipo(todos, { marca: "Samsung", modelo_tecnico_id: "MOD-0900" });
  assert.deepEqual(
    samsung.map((t) => t.id),
    ["TR-950"],
  );
  const iphone = tiposParaElEquipo(todos, { marca: "Apple", modelo_tecnico_id: "MOD-0001" });
  assert.deepEqual(
    iphone.map((t) => t.id),
    ["TR-951"],
  );
});
