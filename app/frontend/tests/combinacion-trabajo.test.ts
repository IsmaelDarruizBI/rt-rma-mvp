/**
 * VAL-32: la combinación Tipo + Variante + Modelo que fija el precio de un
 * trabajo, en «+ Trabajo» (con el precio o «Pendiente de definición») y en
 * el trabajo ya creado (sin repetir el precio). El modelo es el técnico,
 * nunca el nombre comercial; sin identificar se dice expresamente.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  combinacionDeLaOpcion,
  combinacionDelTrabajo,
  MODELO_SIN_IDENTIFICAR,
  PRECIO_PENDIENTE_DE_DEFINICION,
  textoCombinacion,
  textoModelo,
  tipoDelTrabajo,
} from "../src/features/ordenes-reparacion/combinacionTrabajo.ts";

const pesos = (importe: string) => `$ ${Number(importe).toLocaleString("es-AR")}`;

const BATERIA_APPLE = {
  nombre: "Cambio de batería",
  clase_nombre: "Cambio de batería",
  variante_nombre: "Apple",
  precio: "1",
  precio_por_modelo: true,
  precios_modelo: { "MOD-0018": "70000" },
};
const BATERIA_EXPRESS = {
  ...BATERIA_APPLE,
  nombre: "Cambio de batería · Apple-express",
  variante_nombre: "Apple-express",
  precios_modelo: {},
};
const IPHONE_15 = { id: "MOD-0018", nombre: "Apple iPhone 15" };

describe("VAL-32: la opción elegida en «+ Trabajo»", () => {
  test("Cliente Externo con iPhone 15 y Cambio de batería · Apple: Tipo, Variante, Modelo y precio", () => {
    assert.deepEqual(combinacionDeLaOpcion(BATERIA_APPLE, IPHONE_15, pesos), [
      { etiqueta: "Tipo", valor: "Cambio de batería" },
      { etiqueta: "Variante", valor: "Apple" },
      { etiqueta: "Modelo", valor: "Apple iPhone 15" },
      { etiqueta: "Precio", valor: pesos("70000") },
    ]);
  });

  test("sin precio para la combinación: pendiente de definición, nunca un precio inventado", () => {
    const filas = combinacionDeLaOpcion(BATERIA_EXPRESS, IPHONE_15, pesos);
    assert.deepEqual(filas.slice(1), [
      { etiqueta: "Variante", valor: "Apple-express" },
      { etiqueta: "Modelo", valor: "Apple iPhone 15" },
      { etiqueta: "Precio", valor: PRECIO_PENDIENTE_DE_DEFINICION },
    ]);
  });

  test("con el modelo sin identificar se dice expresamente y el precio queda pendiente", () => {
    const filas = combinacionDeLaOpcion(BATERIA_APPLE, { id: null }, pesos);
    assert.equal(filas[2].valor, MODELO_SIN_IDENTIFICAR);
    assert.equal(filas[3].valor, PRECIO_PENDIENTE_DE_DEFINICION);
  });

  test("un Tipo sin clasificar con precio único: su nombre, sin variante, y su precio", () => {
    const filas = combinacionDeLaOpcion(
      { nombre: "Diagnóstico", precio: "15000", precio_por_modelo: false },
      IPHONE_15,
      pesos,
    );
    assert.deepEqual(
      filas.map((fila) => fila.etiqueta),
      ["Tipo", "Modelo", "Precio"],
    );
    assert.equal(filas[2].valor, pesos("15000"));
  });

  test("el modelo técnico se nombra con su nombre o, si la API no lo resolvió, con su código", () => {
    assert.equal(textoModelo("MOD-0018", "Apple iPhone 15"), "Apple iPhone 15");
    assert.equal(textoModelo("MOD-0018", null), "MOD-0018");
    assert.equal(textoModelo(null, "iPhone 15 128gb negro"), MODELO_SIN_IDENTIFICAR);
  });
});

describe("VAL-32: el trabajo ya creado", () => {
  const detalle = {
    tipo_reparacion_nombre: "Cambio de batería",
    tipo_nombre: "Cambio de batería",
    variante_nombre: "Apple",
    modelo_equipo_id: "MOD-0018",
    modelo_equipo_nombre: "Apple iPhone 15",
    origen_precio: "CATALOGO_MODELO",
  };

  test("muestra la misma combinación, sin repetir el precio", () => {
    assert.equal(tipoDelTrabajo(detalle), "Cambio de batería");
    assert.equal(
      textoCombinacion(combinacionDelTrabajo(detalle)),
      "Variante: Apple · Modelo: Apple iPhone 15",
    );
  });

  test("Apple y Apple-express se distinguen", () => {
    const express = {
      ...detalle,
      tipo_reparacion_nombre: "Cambio de batería · Apple-express",
      variante_nombre: "Apple-express",
    };
    assert.equal(tipoDelTrabajo(express), "Cambio de batería");
    assert.equal(combinacionDelTrabajo(express)[0].valor, "Apple-express");
  });

  test("sin modelo identificado al definirlo: «Sin identificar»", () => {
    const filas = combinacionDelTrabajo({
      ...detalle,
      modelo_equipo_id: null,
      modelo_equipo_nombre: null,
      origen_precio: "PENDIENTE",
    });
    assert.equal(textoCombinacion(filas), `Variante: Apple · Modelo: ${MODELO_SIN_IDENTIFICAR}`);
  });

  test("«Otros» y un trabajo anterior sin copia no muestran combinación", () => {
    assert.deepEqual(combinacionDelTrabajo({ ...detalle, origen_precio: "OTROS" }), []);
    assert.deepEqual(
      combinacionDelTrabajo({ tipo_reparacion_nombre: "Cambio bateria iPhone 14" }),
      [],
    );
    assert.equal(
      tipoDelTrabajo({ tipo_reparacion_nombre: "Cambio bateria iPhone 14" }),
      "Cambio bateria iPhone 14",
    );
  });
});
