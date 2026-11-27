/**
 * DEC-AJ-36: Configuración › Equivalencias de modelos (filtros, modelos
 * para aprobar y motivo obligatorio).
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  type EquivalenciaModelo,
  exigeMotivo,
  filtrarEquivalencias,
  modelosParaAprobar,
  textoModelo,
} from "../src/features/configuracion/equivalencias.ts";

function equivalencia(datos: Partial<EquivalenciaModelo>): EquivalenciaModelo {
  return {
    id: "1",
    fuente: "VENTAS_TIPO_PRODUCTO",
    clave_origen: "apple_usados_iPhone_12_Nada_128gb_black",
    denominacion_original: "iPhone 12 128gb black",
    marca_origen: "Apple",
    modelo_origen: "iPhone 12",
    variante_origen: null,
    valores_origen: {},
    modelo_equipo_id: null,
    estado: "PENDIENTE",
    metodo: "AUTOMATICO",
    motivo: null,
    candidatos: [],
    vigente: true,
    reemplaza_a: null,
    usuario_id: "ADMIN-001",
    registrada_en: "2026-11-28T12:00:00Z",
    ...datos,
  };
}

const vinculada = equivalencia({
  id: "a",
  estado: "APROBADA",
  modelo_equipo_id: "MOD-0006",
  modelo_nombre: "Apple iPhone 12",
});
const ambigua = equivalencia({
  id: "b",
  clave_origen: "apple_usados_iPhone_SE_Nada_64gb_black",
  denominacion_original: "iPhone SE 64gb black",
  estado: "AMBIGUA",
  candidatos: ["MOD-0031", "MOD-0032"],
  candidatos_nombres: { "MOD-0031": "Apple iPhone SE 2020", "MOD-0032": "Apple iPhone SE 2022" },
});

describe("Equivalencias de modelos", () => {
  test("lo ambiguo primero; filtros por estado y texto", () => {
    assert.deepEqual(
      filtrarEquivalencias([vinculada, ambigua], "", "").map((e) => e.id),
      ["b", "a"],
    );
    assert.deepEqual(filtrarEquivalencias([vinculada, ambigua], "APROBADA", "").map((e) => e.id), ["a"]);
    assert.deepEqual(filtrarEquivalencias([vinculada, ambigua], "", "mod-0006").map((e) => e.id), ["a"]);
  });

  test("para aprobar: activos de la marca, los propuestos primero", () => {
    const modelos = [
      { id: "MOD-0030", marca: "Apple", nombre: "Apple iPhone 17 Pro Max", activo: true },
      { id: "MOD-0032", marca: "Apple", nombre: "Apple iPhone SE 2022", activo: true },
      { id: "MOD-0031", marca: "Apple", nombre: "Apple iPhone SE 2020", activo: true },
      { id: "MOD-0050", marca: "Apple", nombre: "Apple iPhone 7", activo: false },
      { id: "MOD-0040", marca: "Samsung", nombre: "Samsung Galaxy A14 4G", activo: true },
    ];
    assert.deepEqual(
      modelosParaAprobar(ambigua, modelos).map((m) => m.id),
      ["MOD-0032", "MOD-0031", "MOD-0030"],
    );
  });

  test("corregir una vinculada o descartar exige motivo", () => {
    assert.ok(exigeMotivo(vinculada, "APROBAR"));
    assert.ok(!exigeMotivo(ambigua, "APROBAR"));
    assert.ok(exigeMotivo(ambigua, "DESCARTAR"));
  });

  test("texto del modelo: el vinculado, los posibles o ninguno", () => {
    assert.equal(textoModelo(vinculada), "MOD-0006 · Apple iPhone 12");
    assert.equal(
      textoModelo(ambigua),
      "Posibles: MOD-0031 · Apple iPhone SE 2020 o MOD-0032 · Apple iPhone SE 2022",
    );
    assert.equal(textoModelo(equivalencia({})), "Sin modelo técnico");
  });
});
