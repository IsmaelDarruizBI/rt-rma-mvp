/**
 * Ajuste de inventario por cantidad contada (DEC-AJ-73): el cálculo que
 * muestra la pantalla, cuándo se puede confirmar, el cuerpo que se envía y
 * la lectura de `STOCK_CAMBIADO`. El backend calcula todo de nuevo.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  calcularAjuste,
  cuerpoAjusteConteo,
  leerContado,
  puedeConfirmar,
  textoDiferencia,
  valoresDeStockCambiado,
} from "../src/features/inventario/ajusteConteo.ts";
import { formularioDeAjuste, type SaldosDeInsumo } from "../src/features/inventario/saldos.ts";

const BASE = { stock_fisico: "15", reservado: "3", disponible: "12" };

describe("cálculo del ajuste por cantidad contada", () => {
  test("el ejemplo aprobado: 15 físico, 3 reservado, contado 12", () => {
    const c = calcularAjuste(BASE, "12");
    assert.equal(c.problema, null);
    assert.equal(c.diferencia, -3);
    assert.equal(c.fisicoResultante, 12);
    assert.equal(c.disponibleResultante, 9);
    assert.equal(textoDiferencia(c.diferencia!), "−3");
  });

  test("un conteo mayor da un ajuste positivo", () => {
    const c = calcularAjuste(BASE, "20");
    assert.equal(c.diferencia, 5);
    assert.equal(textoDiferencia(5), "+5");
    assert.equal(c.disponibleResultante, 17);
  });

  test("sin diferencia no se puede confirmar", () => {
    const c = calcularAjuste(BASE, "15");
    assert.equal(c.diferencia, 0);
    assert.match(c.problema!, /no hay diferencia/);
    assert.equal(puedeConfirmar(c, "Conteo"), false);
  });

  test("por debajo de lo reservado no se puede confirmar", () => {
    const c = calcularAjuste(BASE, "2");
    assert.match(c.problema!, /reservado/);
    assert.equal(puedeConfirmar(c, "Conteo"), false);
    // Igual a lo reservado sí: el disponible queda en cero.
    assert.equal(calcularAjuste(BASE, "3").problema, null);
  });

  test("cero contado sin reservas es válido", () => {
    const c = calcularAjuste({ stock_fisico: "4", reservado: "0", disponible: "4" }, "0");
    assert.equal(c.problema, null);
    assert.equal(c.diferencia, -4);
  });

  test("cantidades inválidas", () => {
    for (const texto of ["-1", "abc", "1e3", "1.2345", ""]) {
      assert.notEqual(calcularAjuste(BASE, texto).problema, null, texto);
    }
    assert.equal(leerContado(" 12,5 "), "12.5");
    assert.equal(leerContado("-2"), null);
  });

  test("el motivo es obligatorio", () => {
    const c = calcularAjuste(BASE, "12");
    assert.equal(puedeConfirmar(c, "  "), false);
    assert.equal(puedeConfirmar(c, "Conteo"), true);
  });

  test("decimales sin errores de redondeo", () => {
    const c = calcularAjuste({ stock_fisico: "0.3", reservado: "0", disponible: "0.3" }, "0.1");
    assert.equal(c.diferencia, -0.2);
  });
});

describe("envío", () => {
  test("el cuerpo lleva la cantidad contada, el físico visto y la confirmación", () => {
    const cuerpo = cuerpoAjusteConteo(
      "ADMIN-001",
      { stock_contado: "12", stock_fisico_esperado: "15", motivo: " Conteo ", observacion: "  " },
      "op-1",
    );
    assert.deepEqual(cuerpo, {
      usuario_id: "ADMIN-001",
      stock_contado: "12",
      stock_fisico_esperado: "15",
      motivo: "Conteo",
      observacion: null,
      confirmado: true,
      operacion_id: "op-1",
    });
    // Nunca la diferencia ni el lote: la modalidad es una sola.
    assert.equal("diferencia" in cuerpo, false);
    assert.equal("lote_id" in cuerpo, false);
  });

  test("STOCK_CAMBIADO trae los valores actuales (forma real de ApiError.datos)", () => {
    // `ApiError.datos` es el objeto `error` entero de la respuesta
    // (api/client.ts): los valores vienen en su campo `datos`.
    const error = {
      codigo: "STOCK_CAMBIADO",
      mensaje: "El stock cambió…",
      datos: { insumo_id: "INS-1", stock_fisico: "14", reservado: "3", disponible: "11" },
    };
    assert.deepEqual(valoresDeStockCambiado(error), {
      stock_fisico: "14",
      reservado: "3",
      disponible: "11",
    });
    // Sin el campo, o incompleto: null (se muestra el mensaje).
    assert.equal(valoresDeStockCambiado({ codigo: "STOCK_CAMBIADO", stock_fisico: "14" }), null);
    assert.equal(valoresDeStockCambiado({ datos: { stock_fisico: "14" } }), null);
  });
});

describe("con qué formulario se ajusta", () => {
  const saldos = (control: SaldosDeInsumo["control"], insumo_id = "INS-1"): SaldosDeInsumo => ({
    insumo_id,
    control,
    stock_fisico: "5",
    lotes: [],
    sin_lote_identificado: "5",
  });

  test("sin lote, por cantidad contada; con lote o serie, por diferencia", () => {
    assert.equal(formularioDeAjuste("INS-1", { saldos: saldos("SIN_LOTE"), error: false }), "conteo");
    assert.equal(formularioDeAjuste("INS-1", { saldos: saldos("LOTE"), error: false }), "diferencia");
    assert.equal(formularioDeAjuste("INS-1", { saldos: saldos("SERIE"), error: false }), "diferencia");
  });

  test("si no se pudieron leer los saldos: error y reintento, nunca otra modalidad", () => {
    assert.equal(formularioDeAjuste("INS-1", { saldos: null, error: true }), "error");
    assert.equal(formularioDeAjuste("INS-1", { saldos: saldos("LOTE"), error: true }), "error");
  });

  test("mientras carga, o con los saldos del producto anterior, se espera", () => {
    assert.equal(formularioDeAjuste("INS-1", { saldos: null, error: false }), "cargando");
    assert.equal(formularioDeAjuste("INS-1", { saldos: saldos("LOTE", "INS-2"), error: false }), "cargando");
  });
});
