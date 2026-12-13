/**
 * Entrega 2, D5 (REQ007, DEC-AJ-83): el alta en una sola pantalla.
 * REQ007.4 (D-8): sin seña; el resumen es el total estimado.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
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
    assert.deepEqual(faltantesDelAlta([t], TIPOS, null, "", false), []);
    assert.deepEqual(cuerpoAltaCompleta([t], TIPOS, null, "").trabajos, [
      { tipo_reparacion_id: "TR-001" },
    ]);
  });

  test("un precio distinto exige motivo y viaja con él", () => {
    const t = { ...trabajoNuevo("TR-001"), precio: "55000" };
    assert.equal(cambiaPrecio(t, BATERIA, null), true);
    assert.deepEqual(faltantesDelAlta([t], TIPOS, null, "", false), [
      "el motivo del precio de la reparación 1",
    ]);
    const conMotivo = { ...t, motivoPrecio: "Promo" };
    assert.deepEqual(cuerpoAltaCompleta([conMotivo], TIPOS, null, "").trabajos, [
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
    assert.deepEqual(faltantesDelAlta([t], TIPOS, null, "SI", false), [
      "el motivo de la garantía de la reparación 1",
    ]);
    const ok = { ...t, motivoGarantia: "Original" };
    assert.deepEqual(cuerpoAltaCompleta([ok], TIPOS, null, "SI").trabajos, [
      { tipo_reparacion_id: "TR-001", garantia_dias: 180, garantia_motivo: "Original" },
    ]);
    const fuera = { ...t, garantia: "999" };
    assert.match(
      faltantesDelAlta([fuera], TIPOS, null, "SI", false)[0],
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
        faltantesDelAlta([t], TIPOS, "OTRO", "", false)[0],
        /quitar la reparación 1: no tiene precio para este modelo/,
      );
    }
  });

  test("con PRECIO_MANUAL, sin precio configurado hay que cargarlo (con motivo)", () => {
    const pendiente = trabajoNuevo("TR-002");
    assert.deepEqual(faltantesDelAlta([pendiente], TIPOS, "OTRO", "", true), [
      "el precio de la reparación 1 (no tiene precio para este modelo)",
    ]);
    const conPrecio = { ...pendiente, precio: "120000" };
    assert.deepEqual(faltantesDelAlta([conPrecio], TIPOS, "OTRO", "", true), [
      "el motivo del precio de la reparación 1",
    ]);
  });

  test("«Otros» sugiere la garantía con que lo arma el backend", () => {
    const otros: TipoDelAlta = { id: "TR-OTROS", nombre: "Otros", precio: "0", garantia_dias: 15 };
    assert.equal(garantiaConfigurada(otros, "SI"), 90);
    assert.equal(garantiaConfigurada(otros, "NO"), 30);
    assert.equal(garantiaConfigurada(otros, ""), 30);
  });

  test("«Otros» lleva descripción y precio", () => {
    const t = trabajoNuevo("TR-OTROS");
    assert.deepEqual(faltantesDelAlta([t], TIPOS, null, "", false), [
      "la descripción de la reparación 1",
      "el precio de la reparación 1",
    ]);
  });
});

describe("REQ007.4: check-in y total estimado, sin seña", () => {
  test("resumen: solo el total estimado de las reparaciones", () => {
    const trabajos = [trabajoNuevo("TR-001"), trabajoNuevo("TR-002")];
    assert.deepEqual(resumenEconomico(trabajos, TIPOS, "IPH-14"), {
      total: 210000,
      conPendientes: false,
    });
    // Sin precio para el modelo, el total no es definitivo.
    assert.deepEqual(resumenEconomico(trabajos, TIPOS, "OTRO"), {
      total: 60000,
      conPendientes: true,
    });
    assert.deepEqual(resumenEconomico([], TIPOS, null), { total: 0, conPendientes: false });
  });

  test("faltantes: ninguno habla de la seña", () => {
    for (const trabajos of [[], [trabajoNuevo("TR-001")], [trabajoNuevo("TR-OTROS")]]) {
      for (const faltante of faltantesDelAlta(trabajos, TIPOS, null, "", false)) {
        assert.doesNotMatch(faltante, /seña|medio de pago/i);
      }
    }
    assert.deepEqual(faltantesDelAlta([], TIPOS, null, "", false), []);
  });

  test("el cuerpo: sin reparaciones y con check-in; nunca la seña ni el PIN", () => {
    const cuerpo = cuerpoAltaCompleta([], TIPOS, null, "NO");
    assert.deepEqual(cuerpo, {
      ingreso_completo: true,
      trabajos: [],
      checkin: { realizado: false },
    });
    assert.equal("sena" in cuerpo, false);
    assert.equal(JSON.stringify(cuerpo).toLowerCase().includes("pin"), false);
    const conTrabajo = cuerpoAltaCompleta([trabajoNuevo("TR-001")], TIPOS, null, "");
    assert.equal("sena" in conTrabajo, false);
    assert.equal(conTrabajo.checkin, null);
  });
});
