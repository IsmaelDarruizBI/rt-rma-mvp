/**
 * VAL-40 (DEC-AJ-50): cabecera institucional de los documentos impresos
 * desde el navegador. Lo emitido antes (sin plantilla) conserva su cabecera;
 * los datos de la empresa se muestran solo si existen (no se inventan).
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  PLANTILLA_INSTITUCIONAL,
  contactoDeEmpresa,
  fiscalesDeEmpresa,
  usaPlantillaInstitucional,
} from "../src/features/ordenes-reparacion/marca.ts";

const SOLO_NOMBRE = { nombre: "Rosario Tecno" } as Parameters<typeof contactoDeEmpresa>[0];

test("la vista previa usa la cabecera institucional", () => {
  assert.equal(usaPlantillaInstitucional(null), true);
});

test("lo emitido con la plantilla institucional la usa", () => {
  assert.equal(
    usaPlantillaInstitucional({ contenido: { plantilla: PLANTILLA_INSTITUCIONAL } }),
    true,
  );
});

test("lo emitido antes conserva la cabecera anterior", () => {
  assert.equal(usaPlantillaInstitucional({ contenido: { plantilla: null } }), false);
  assert.equal(usaPlantillaInstitucional({ contenido: {} }), false);
  assert.equal(usaPlantillaInstitucional({ contenido: { plantilla: "otra" } }), false);
});

test("sin datos de contacto ni fiscales no se muestra nada inventado", () => {
  assert.deepEqual(contactoDeEmpresa(SOLO_NOMBRE), []);
  assert.deepEqual(fiscalesDeEmpresa(SOLO_NOMBRE), []);
});

test("los datos cargados se muestran en su lugar", () => {
  const empresa = {
    ...SOLO_NOMBRE,
    razon_social: "Razón social",
    cuit: "00-00000000-0",
    direccion: "Domicilio",
    telefono: "0000",
    email: "a@b.invalid",
    horario: "9 a 18",
  };
  assert.deepEqual(contactoDeEmpresa(empresa), [
    "Domicilio",
    "Tel. 0000 · a@b.invalid",
    "Horario: 9 a 18",
  ]);
  assert.deepEqual(fiscalesDeEmpresa(empresa), ["Razón social", "CUIT 00-00000000-0"]);
});

test("solo el email, sin teléfono", () => {
  assert.deepEqual(contactoDeEmpresa({ ...SOLO_NOMBRE, email: "a@b.invalid" }), ["a@b.invalid"]);
});
