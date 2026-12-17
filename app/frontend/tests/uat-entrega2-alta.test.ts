/**
 * Entrega 2, D5 (REQ007, DEC-AJ-83): el alta en una sola pantalla.
 * REQ007.4 (D-8): sin seña; el resumen es el total estimado.
 * REQ015/REQ007.3 (DEC-AJ-93/94): la garantía es de la Orden y sale del
 * check-in OK / NO OK (con causa); ya no se edita por reparación.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  cambiaGarantiaOrden,
  cambiaPrecio,
  cuerpoAltaCompleta,
  faltantesDelAlta,
  garantiaSugeridaDelAlta,
  resultadoDelAlta,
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

const PARAMETROS = { dias_ok: 90, dias_no_ok: 30 };

describe("precio de la configuración, editable", () => {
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

  test("P-50: sin precio para el modelo, Recepción crea la Orden con el precio pendiente", () => {
    // REQ007.6: el precio no es condición del ingreso. Sin precio escrito
    // no falta nada; un precio manual sin PRECIO_MANUAL no se envía.
    const pendiente = trabajoNuevo("TR-002");
    assert.deepEqual(faltantesDelAlta([pendiente], TIPOS, "OTRO", "", false), []);
    assert.deepEqual(cuerpoAltaCompleta([pendiente], TIPOS, "OTRO", "").trabajos, [
      { tipo_reparacion_id: "TR-002" },
    ]);
    const conPrecio = { ...pendiente, precio: "100" };
    assert.match(
      faltantesDelAlta([conPrecio], TIPOS, "OTRO", "", false)[0],
      /borrar el precio de la reparación 1: sin precio para este modelo queda pendiente/,
    );
  });

  test("con PRECIO_MANUAL, sin precio configurado se puede dejar pendiente o cargarlo (con motivo)", () => {
    const pendiente = trabajoNuevo("TR-002");
    // P-50: ya no hay que cargarlo para crear la Orden.
    assert.deepEqual(faltantesDelAlta([pendiente], TIPOS, "OTRO", "", true), []);
    const conPrecio = { ...pendiente, precio: "120000" };
    assert.deepEqual(faltantesDelAlta([conPrecio], TIPOS, "OTRO", "", true), [
      "el motivo del precio de la reparación 1",
    ]);
  });

  test("«Otros» lleva descripción; el precio puede quedar pendiente (P-50)", () => {
    const t = trabajoNuevo("TR-OTROS");
    assert.deepEqual(faltantesDelAlta([t], TIPOS, null, "", false), [
      "la descripción de la reparación 1",
    ]);
  });
});

describe("REQ007.4: check-in y total estimado, sin seña", () => {
  test("resumen: solo el total estimado de las reparaciones", () => {
    const trabajos = [trabajoNuevo("TR-001"), trabajoNuevo("TR-002")];
    assert.deepEqual(resumenEconomico(trabajos, TIPOS, "IPH-14"), {
      total: 210000,
      conPendientes: false,
      definidos: 2,
      pendientes: 0,
    });
    // Sin precio para el modelo, el total no es definitivo (P-50: parcial).
    assert.deepEqual(resumenEconomico(trabajos, TIPOS, "OTRO"), {
      total: 60000,
      conPendientes: true,
      definidos: 1,
      pendientes: 1,
    });
    assert.deepEqual(resumenEconomico([], TIPOS, null), {
      total: 0,
      conPendientes: false,
      definidos: 0,
      pendientes: 0,
    });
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
    const cuerpo = cuerpoAltaCompleta([], TIPOS, null, "NO_COMPROBABLE");
    assert.deepEqual(cuerpo, {
      ingreso_completo: true,
      trabajos: [],
      checkin: { resultado: "NO_COMPROBABLE" },
    });
    assert.equal("sena" in cuerpo, false);
    assert.equal(JSON.stringify(cuerpo).toLowerCase().includes("pin"), false);
    const conTrabajo = cuerpoAltaCompleta([trabajoNuevo("TR-001")], TIPOS, null, "");
    assert.equal("sena" in conTrabajo, false);
    assert.equal(conTrabajo.checkin, null);
  });
});

describe("REQ015/REQ007.3: garantía de la Orden según el check-in", () => {
  test("OK / NO OK con causa; sin check-in, a definir", () => {
    assert.equal(garantiaSugeridaDelAlta("OK", PARAMETROS), 90);
    assert.equal(garantiaSugeridaDelAlta("FALLA", PARAMETROS), 30);
    assert.equal(garantiaSugeridaDelAlta("NO_COMPROBABLE", PARAMETROS), 30);
    assert.equal(garantiaSugeridaDelAlta("NO_OK", PARAMETROS), null);
    assert.equal(garantiaSugeridaDelAlta("", PARAMETROS), null);
    assert.equal(garantiaSugeridaDelAlta("OK", null), null);
    assert.equal(resultadoDelAlta("NO_OK"), null);
    assert.equal(resultadoDelAlta("FALLA"), "FALLA");
  });

  test("NO OK exige la causa", () => {
    assert.deepEqual(faltantesDelAlta([], TIPOS, null, "NO_OK", false), [
      "la causa del check-in NO OK",
    ]);
    assert.equal(cuerpoAltaCompleta([], TIPOS, null, "NO_OK").checkin, null);
  });

  test("las reparaciones ya no llevan garantía", () => {
    const cuerpo = cuerpoAltaCompleta([trabajoNuevo("TR-001")], TIPOS, null, "OK");
    assert.deepEqual(cuerpo.trabajos, [{ tipo_reparacion_id: "TR-001" }]);
    assert.equal("garantia" in cuerpo, false);
  });

  test("otra garantía para la Orden exige motivo y viaja con él", () => {
    const garantia = { dias: "180", motivo: "" };
    assert.equal(cambiaGarantiaOrden(garantia, "OK", PARAMETROS), true);
    assert.deepEqual(faltantesDelAlta([], TIPOS, null, "OK", false, garantia, PARAMETROS), [
      "el motivo del cambio de garantía",
    ]);
    const conMotivo = { dias: "180", motivo: "Acuerdo comercial" };
    assert.deepEqual(cuerpoAltaCompleta([], TIPOS, null, "OK", conMotivo, PARAMETROS).garantia, {
      dias: 180,
      motivo: "Acuerdo comercial",
    });
    // La misma que la sugerida no es un cambio.
    assert.equal(cambiaGarantiaOrden({ dias: "90", motivo: "" }, "OK", PARAMETROS), false);
    // Sin check-in (a definir) cualquier valor es un cambio.
    assert.equal(cambiaGarantiaOrden({ dias: "90", motivo: "" }, "", PARAMETROS), true);
    assert.match(
      faltantesDelAlta([], TIPOS, null, "OK", false, { dias: "999", motivo: "x" }, PARAMETROS)[0],
      /garantía válida/,
    );
  });
});
