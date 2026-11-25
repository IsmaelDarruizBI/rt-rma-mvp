/**
 * VAL-17 y VAL-18 (DEC-AJ-26 y 27): «Finalizar la definición» es el botón
 * principal de la barra mientras la carga está abierta, y su envío lleva
 * clave de idempotencia (emite el comprobante y encola).
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { llevaClave } from "../src/api/idempotencia.ts";
import {
  claveDeAccion,
  organizarBarra,
} from "../src/features/ordenes-reparacion/acciones.ts";
import { NOMBRE_ACCION } from "../src/features/ordenes-reparacion/etiquetas.ts";
import type { Accion } from "../src/types/api.ts";

function accion(codigo: string): Accion {
  return {
    codigo,
    etiqueta: codigo,
    roles: ["RECEPCION"],
    detalle_id: null,
    ejecucion_id: null,
    requiere_actor: true,
    usuario_id: null,
    pago_id: null,
    bloqueo: null,
  } as Accion;
}

const habilitada = (item: Accion) => ({ clave: claveDeAccion(item), accion: item });

describe("VAL-17: «Finalizar la definición» como acción principal", () => {
  test("ocupa su propio botón, fuera de las tareas y del menú", () => {
    const finalizar = accion("FINALIZAR_DEFINICION");
    const barra = organizarBarra(
      [
        finalizar,
        accion("AGREGAR_TRABAJO_RECEPCION"),
        accion("AGREGAR_OBSERVACION_RECEPCION"),
        accion("CAMBIAR_PRIORIDAD"),
      ].map(habilitada),
      [],
    );
    assert.equal(barra.finalizar?.accion.codigo, "FINALIZAR_DEFINICION");
    assert.equal(barra.trabajo?.accion.codigo, "AGREGAR_TRABAJO_RECEPCION");
    assert.equal(barra.observacion?.accion.codigo, "AGREGAR_OBSERVACION_RECEPCION");
    const resto = [...barra.visibles, ...barra.menu].map((i) => i.accion.codigo);
    assert.ok(!resto.includes("FINALIZAR_DEFINICION"));
    assert.deepEqual(resto, ["CAMBIAR_PRIORIDAD"]);
  });

  test("aunque sea la tarea pendiente, no se repite entre las tareas", () => {
    const finalizar = accion("FINALIZAR_DEFINICION");
    const barra = organizarBarra([habilitada(finalizar)], [claveDeAccion(finalizar)]);
    assert.equal(barra.finalizar?.clave, claveDeAccion(finalizar));
    assert.deepEqual(barra.visibles, []);
  });

  test("en el ingreso inicial es generar el comprobante de ingreso", () => {
    const barra = organizarBarra([habilitada(accion("GENERAR_COMPROBANTE_INGRESO"))], []);
    assert.equal(barra.finalizar?.accion.codigo, "GENERAR_COMPROBANTE_INGRESO");
    assert.equal(NOMBRE_ACCION.GENERAR_COMPROBANTE_INGRESO, "Finalizar la definición");
  });

  test("con la definición cerrada (sin la acción) no hay botón", () => {
    const barra = organizarBarra([habilitada(accion("CAMBIAR_PRIORIDAD"))], []);
    assert.equal(barra.finalizar, null);
  });
});

describe("VAL-18: la finalización no se duplica", () => {
  test("su envío lleva clave de idempotencia", () => {
    assert.ok(llevaClave("/api/orders/OR-000001/definition/finalize"));
  });
});
