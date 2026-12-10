/**
 * Entrega 2, D7 (REQ004, DEC-AJ-84): la Orden de Recepción.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  FORMATO_ORDEN_RECEPCION,
  documentosOperativos,
  esOrdenDeRecepcion,
  textoDiasGarantia,
  tienePdf,
} from "../src/features/ordenes-reparacion/ordenRecepcion.ts";

const conFormato = { formato: FORMATO_ORDEN_RECEPCION };
const anterior = { formato: null };

describe("Orden de Recepción", () => {
  test("solo lo emitido con el formato nuevo es Orden de Recepción", () => {
    assert.equal(esOrdenDeRecepcion(conFormato), true);
    assert.equal(esOrdenDeRecepcion(anterior), false);
    assert.equal(esOrdenDeRecepcion({}), false);
  });

  test("el comprobante de autorización no figura en Documentos", () => {
    const emitidos = [
      { tipo: "COMPROBANTE_INGRESO" },
      { tipo: "COMPROBANTE_AUTORIZACION" },
      { tipo: "COMPROBANTE_ENTREGA" },
    ];
    assert.deepEqual(
      documentosOperativos(emitidos).map((d) => d.tipo),
      ["COMPROBANTE_INGRESO", "COMPROBANTE_ENTREGA"],
    );
  });

  test("PDF: el ingreso siempre; la recepción solo como Orden de Recepción", () => {
    assert.equal(tienePdf({ tipo: "COMPROBANTE_INGRESO", contenido: anterior }), true);
    assert.equal(tienePdf({ tipo: "COMPROBANTE_RECEPCION", contenido: conFormato }), true);
    assert.equal(tienePdf({ tipo: "COMPROBANTE_RECEPCION", contenido: anterior }), false);
    assert.equal(tienePdf({ tipo: "COMPROBANTE_ENTREGA", contenido: anterior }), false);
  });

  test("garantía por trabajo", () => {
    assert.equal(textoDiasGarantia(90), "90 días");
    assert.equal(textoDiasGarantia(1), "1 día");
    assert.equal(textoDiasGarantia(0), "Sin garantía");
    assert.equal(textoDiasGarantia(undefined), "—");
  });
});
