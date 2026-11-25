/**
 * VAL-09 (DEC-AJ-20): Equipos RT. El IMEI es el identificador principal
 * (nunca se inventa uno), la clasificación de la reparación se muestra tal
 * como llega y «+ Crear Orden de Reparación» se ofrece solo sin una Orden
 * activa vinculada. El backend vuelve a verificar todo.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  admiteCrearOrden,
  identificacionPrincipalRt,
  textoClasificacion,
} from "../src/features/reparacion-rt/filtros.ts";

test("el IMEI completo es el identificador principal", () => {
  const valido = identificacionPrincipalRt({
    imei: "4901 5420 3237 518",
    imei_valido: true,
    imei_repetido: false,
    imei_utilizable: "490154203237518",
  });
  assert.deepEqual(valido, { texto: "490154203237518", valido: true, aviso: null });
});

test("sin IMEI o con uno inválido se dice; nunca se inventa", () => {
  const sin = identificacionPrincipalRt({ imei: null, imei_valido: false, imei_repetido: false });
  assert.equal(sin.texto, "Sin IMEI");
  assert.equal(sin.valido, false);
  assert.match(sin.aviso ?? "", /provisional/);
  const invalido = identificacionPrincipalRt({
    imei: "123",
    imei_valido: false,
    imei_repetido: false,
    imei_utilizable: null,
  });
  assert.equal(invalido.texto, "123");
  assert.match(invalido.aviso ?? "", /no válido/);
  const repetido = identificacionPrincipalRt({
    imei: "490154203237518",
    imei_valido: true,
    imei_repetido: true,
    imei_utilizable: null,
  });
  assert.match(repetido.aviso ?? "", /repetido/);
});

test("la clasificación: Simple, Intermedia o Compleja, o el texto de Gestión RT", () => {
  assert.equal(textoClasificacion({ complejidad: "Compleja", tipo_reparacion_origen: "compleja" }), "Compleja");
  assert.equal(textoClasificacion({ complejidad: null, tipo_reparacion_origen: "Pantalla" }), "Pantalla");
  assert.equal(textoClasificacion({}), null);
});

test("crear la Orden: en reparación y sin una Orden activa vinculada", () => {
  const base = { en_reparacion: true, eliminado_en_origen: false, presente_en_origen: true };
  assert.equal(admiteCrearOrden(base), true);
  assert.equal(admiteCrearOrden({ ...base, orden_activa_id: "OR-000007" }), false);
  assert.equal(admiteCrearOrden({ ...base, en_reparacion: false }), false);
  assert.equal(admiteCrearOrden({ ...base, eliminado_en_origen: true }), false);
});
