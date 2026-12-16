/**
 * REQ015 y REQ007.3 (DEC-AJ-93 y 94): garantía única por Orden y check-in
 * OK / NO OK con su causa.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  GARANTIA_A_DEFINIR,
  TEXTO_RESULTADO_CHECKIN,
  eleccionDeResultado,
  esPorOrden,
  garantiaSugerida,
  resultadoDeEleccion,
  textoGarantia,
  textoRegistroCheckin,
  textoVencimientoOriginal,
} from "../src/features/ordenes-reparacion/garantiaOrden.ts";
import { accionPermitidaPorOrigen } from "../src/features/ordenes-reparacion/acciones.ts";

describe("check-in OK / NO OK con causa (DEC-AJ-94)", () => {
  test("NO OK sin causa no es un resultado", () => {
    assert.equal(resultadoDeEleccion("OK", ""), "OK");
    assert.equal(resultadoDeEleccion("NO_OK", ""), null);
    assert.equal(resultadoDeEleccion("NO_OK", "FALLA"), "FALLA");
    assert.equal(resultadoDeEleccion("NO_OK", "NO_COMPROBABLE"), "NO_COMPROBABLE");
    assert.equal(resultadoDeEleccion("", "FALLA"), null);
  });

  test("ida y vuelta desde un resultado registrado", () => {
    for (const resultado of ["OK", "FALLA", "NO_COMPROBABLE"] as const) {
      const { eleccion, causa } = eleccionDeResultado(resultado);
      assert.equal(resultadoDeEleccion(eleccion, causa), resultado);
    }
    assert.deepEqual(eleccionDeResultado(null), { eleccion: "", causa: "" });
  });

  test("D-G16: textos nuevos; un registro anterior conserva su significado", () => {
    assert.equal(TEXTO_RESULTADO_CHECKIN.OK, "Check-in OK");
    assert.equal(TEXTO_RESULTADO_CHECKIN.FALLA, "Check-in NO OK: presenta fallas");
    assert.equal(TEXTO_RESULTADO_CHECKIN.NO_COMPROBABLE, "Check-in NO OK: no se pudo comprobar");
    assert.equal(textoRegistroCheckin({ realizado: false, resultado: "FALLA" }), TEXTO_RESULTADO_CHECKIN.FALLA);
    // Uno anterior sin resultado nunca se lee como «presenta fallas».
    const anterior = textoRegistroCheckin({ realizado: false, resultado: null });
    assert.doesNotMatch(anterior, /fallas/);
    assert.match(anterior, /registro anterior/);
  });
});

describe("garantía de la Orden (DEC-AJ-93)", () => {
  test("D-G18: pendiente, sin garantía, días y vencimiento", () => {
    assert.equal(textoGarantia({ pendiente: true, dias: null }), GARANTIA_A_DEFINIR);
    assert.equal(GARANTIA_A_DEFINIR, "Garantía a definir según check-in");
    assert.equal(textoGarantia({ pendiente: false, dias: 0 }), "Sin garantía");
    assert.equal(textoGarantia({ pendiente: false, dias: 90 }), "90 días desde la entrega");
    assert.equal(
      textoGarantia({ pendiente: false, dias: 30, vence: "2027-01-15" }),
      "30 días (vence 15/01/2027)",
    );
  });

  test("B1: una Garantía RMA sin referencia no se define por check-in", () => {
    assert.equal(
      textoGarantia({ pendiente: true, dias: null, rma: true }),
      "Sin garantía de referencia",
    );
    assert.equal(
      textoGarantia({ pendiente: true, dias: null, rma: true, vence_referencia: "2027-03-01" }),
      "Hasta el vencimiento de la garantía original (01/03/2027)",
    );
  });

  test("B2: la RMA entregada el último día vence con la original", () => {
    assert.equal(
      textoGarantia({ pendiente: false, dias: 0, vence: "2027-03-01", rma: true }),
      "Hasta el 01/03/2027 (vencimiento de la garantía original)",
    );
  });

  test("D-G12: una Orden interna RT nunca ofrece ajustar la garantía", () => {
    for (const codigo of ["AJUSTAR_GARANTIA_ORDEN", "AJUSTAR_GARANTIA"]) {
      assert.equal(accionPermitidaPorOrigen({ codigo }, { origen: "RT_INTERNO" }), false);
      assert.equal(accionPermitidaPorOrigen({ codigo }, { origen: "CLIENTE_EXTERNO" }), true);
      assert.equal(
        accionPermitidaPorOrigen({ codigo }, { origen: "RMA_GARANTIA_REPARACION" }),
        true,
      );
    }
    assert.equal(accionPermitidaPorOrigen({ codigo: "ENCOLAR" }, { origen: "RT_INTERNO" }), true);
  });

  test("la sugerida sigue al check-in con los parámetros", () => {
    const parametros = { dias_ok: 120, dias_no_ok: 45 };
    assert.equal(garantiaSugerida("OK", parametros), 120);
    assert.equal(garantiaSugerida("FALLA", parametros), 45);
    assert.equal(garantiaSugerida("NO_COMPROBABLE", parametros), 45);
    assert.equal(garantiaSugerida(null, parametros), null);
  });

  test("D-G14 y D-G15: vencimiento original de RMA; Órdenes anteriores", () => {
    assert.equal(
      textoVencimientoOriginal("2027-03-01"),
      "Vencimiento de la garantía original: 01/03/2027",
    );
    assert.equal(textoVencimientoOriginal(null), null);
    assert.equal(
      textoGarantia({ pendiente: true, dias: null, vence_referencia: "2027-03-01" }),
      "Hasta el vencimiento de la garantía original (01/03/2027)",
    );
    assert.equal(esPorOrden({ modelo_garantia: "POR_DETALLE", garantia: null }), false);
    assert.equal(esPorOrden({ modelo_garantia: undefined, garantia: undefined }), false);
  });
});
