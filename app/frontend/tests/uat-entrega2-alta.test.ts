/**
 * Entrega 2, D5 (REQ007, DEC-AJ-83): el alta en una sola pantalla.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  SENA_VACIA,
  cambiaGarantia,
  cambiaPrecio,
  cuerpoAltaCompleta,
  faltantesDelAlta,
  garantiaConfigurada,
  resumenEconomico,
  trabajoNuevo,
  type TipoDelAlta,
} from "../src/features/ordenes-reparacion/altaUnaPantalla.ts";

const BATERIA: TipoDelAlta = {
  id: "TR-001",
  nombre: "Cambio de batería",
  precio: "60000",
  garantia_dias: 60,
  garantia_con_checkin: 90,
  garantia_sin_checkin: 30,
};
const PANTALLA: TipoDelAlta = {
  id: "TR-002",
  nombre: "Cambio de pantalla",
  precio: "0",
  precio_por_modelo: true,
  precios_modelo: { "IPH-14": "150000" },
  garantia_dias: 90,
};
const TIPOS = [BATERIA, PANTALLA];

describe("precio y garantía de la configuración, editables", () => {
  test("sin editar no hay cambio ni motivo", () => {
    const t = trabajoNuevo("TR-001");
    assert.equal(cambiaPrecio(t, BATERIA, null), false);
    assert.deepEqual(faltantesDelAlta([t], TIPOS, null, "", SENA_VACIA, false), []);
    assert.deepEqual(cuerpoAltaCompleta([t], TIPOS, null, "", SENA_VACIA).trabajos, [
      { tipo_reparacion_id: "TR-001" },
    ]);
  });

  test("un precio distinto exige motivo y viaja con él", () => {
    const t = { ...trabajoNuevo("TR-001"), precio: "55000" };
    assert.equal(cambiaPrecio(t, BATERIA, null), true);
    assert.deepEqual(faltantesDelAlta([t], TIPOS, null, "", SENA_VACIA, false), [
      "el motivo del precio de la reparación 1",
    ]);
    const conMotivo = { ...t, motivoPrecio: "Promo" };
    assert.deepEqual(cuerpoAltaCompleta([conMotivo], TIPOS, null, "", SENA_VACIA).trabajos, [
      { tipo_reparacion_id: "TR-001", precio: "55000", precio_motivo: "Promo" },
    ]);
  });

  test("el mismo precio escrito no es un cambio", () => {
    const t = { ...trabajoNuevo("TR-001"), precio: "60000,00" };
    assert.equal(cambiaPrecio(t, BATERIA, null), false);
  });

  test("la garantía configurada sigue al check-in", () => {
    assert.equal(garantiaConfigurada(BATERIA, "SI"), 90);
    assert.equal(garantiaConfigurada(BATERIA, "NO"), 30);
    assert.equal(garantiaConfigurada(BATERIA, ""), 60);
    assert.equal(garantiaConfigurada(PANTALLA, "NO"), 30);
  });

  test("una garantía distinta exige motivo", () => {
    const t = { ...trabajoNuevo("TR-001"), garantia: "180" };
    assert.equal(cambiaGarantia(t, BATERIA, "SI"), true);
    assert.deepEqual(faltantesDelAlta([t], TIPOS, null, "SI", SENA_VACIA, false), [
      "el motivo de la garantía de la reparación 1",
    ]);
    const ok = { ...t, motivoGarantia: "Original" };
    assert.deepEqual(cuerpoAltaCompleta([ok], TIPOS, null, "SI", SENA_VACIA).trabajos, [
      { tipo_reparacion_id: "TR-001", garantia_dias: 180, garantia_motivo: "Original" },
    ]);
    const fuera = { ...t, garantia: "999" };
    assert.match(
      faltantesDelAlta([fuera], TIPOS, null, "SI", SENA_VACIA, false)[0],
      /garantía válida/,
    );
  });

  test("sin precio para el modelo, Recepción no puede crear la Orden con ese trabajo", () => {
    // La Orden de Recepción sale con el precio de cada reparación: el
    // backend rechaza un trabajo con el precio pendiente (revisión
    // independiente, hallazgo 1).
    for (const precio of ["100", ""]) {
      const t = { ...trabajoNuevo("TR-002"), precio };
      assert.match(
        faltantesDelAlta([t], TIPOS, "OTRO", "", SENA_VACIA, false)[0],
        /quitar la reparación 1: no tiene precio para este modelo/,
      );
    }
  });

  test("con PRECIO_MANUAL, sin precio configurado hay que cargarlo (con motivo)", () => {
    const pendiente = trabajoNuevo("TR-002");
    assert.deepEqual(faltantesDelAlta([pendiente], TIPOS, "OTRO", "", SENA_VACIA, true), [
      "el precio de la reparación 1 (no tiene precio para este modelo)",
    ]);
    const conPrecio = { ...pendiente, precio: "120000" };
    assert.deepEqual(faltantesDelAlta([conPrecio], TIPOS, "OTRO", "", SENA_VACIA, true), [
      "el motivo del precio de la reparación 1",
    ]);
  });

  test("«Otros» sugiere la garantía con que lo arma el backend", () => {
    const otros: TipoDelAlta = { id: "TR-OTROS", nombre: "Otros", precio: "0", garantia_dias: 15 };
    assert.equal(garantiaConfigurada(otros, "SI"), 90);
    assert.equal(garantiaConfigurada(otros, "NO"), 30);
    assert.equal(garantiaConfigurada(otros, ""), 30);
  });

  test("la seña no supera el total ni va sin reparaciones con precio", () => {
    const t = trabajoNuevo("TR-001");
    const sena = { ...SENA_VACIA, monto: "70000", metodo: "EFECTIVO" };
    assert.deepEqual(faltantesDelAlta([t], TIPOS, null, "", sena, false), [
      "una seña que no supere el total",
    ]);
    assert.deepEqual(faltantesDelAlta([], TIPOS, null, "", sena, false), [
      "reparaciones con precio para registrar una seña",
    ]);
    const justa = { ...sena, monto: "60000" };
    assert.deepEqual(faltantesDelAlta([t], TIPOS, null, "", justa, false), []);
  });

  test("«Otros» lleva descripción y precio", () => {
    const t = trabajoNuevo("TR-OTROS");
    assert.deepEqual(faltantesDelAlta([t], TIPOS, null, "", SENA_VACIA, false), [
      "la descripción de la reparación 1",
      "el precio de la reparación 1",
    ]);
  });
});

describe("check-in, seña y resumen", () => {
  test("resumen: total, seña y saldo", () => {
    const trabajos = [trabajoNuevo("TR-001"), trabajoNuevo("TR-002")];
    const sena = { monto: "10000", metodo: "EFECTIVO", referencia: "" };
    assert.deepEqual(resumenEconomico(trabajos, TIPOS, "IPH-14", sena), {
      total: 210000,
      sena: 10000,
      saldo: 200000,
      conPendientes: false,
    });
  });

  test("la seña necesita importe y medio", () => {
    const sena = { monto: "abc", metodo: "", referencia: "" };
    assert.deepEqual(faltantesDelAlta([], TIPOS, null, "", sena, false), [
      "un importe de seña válido",
      "el medio de pago de la seña",
    ]);
  });

  test("el cuerpo: sin reparaciones, check-in y seña; nunca el PIN", () => {
    const cuerpo = cuerpoAltaCompleta([], TIPOS, null, "NO", {
      monto: "5000",
      metodo: "EFECTIVO",
      referencia: " ",
    });
    assert.deepEqual(cuerpo, {
      ingreso_completo: true,
      trabajos: [],
      checkin: { realizado: false },
      sena: { monto: "5000", metodo: "EFECTIVO", referencia: null },
    });
    assert.equal(JSON.stringify(cuerpo).toLowerCase().includes("pin"), false);
    assert.equal(cuerpoAltaCompleta([], TIPOS, null, "", SENA_VACIA).checkin, null);
  });
});
