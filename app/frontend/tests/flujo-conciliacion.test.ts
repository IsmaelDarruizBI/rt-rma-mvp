/**
 * Regresión permanente del defecto F1 de la etapa 4 (DEC-AJ-70): un fallo
 * al recalcular la vista previa ofrecía «Reintentar (no duplica)», que
 * APLICABA el plan anterior sin las confirmaciones. El flujo de la pantalla
 * vive en `flujoConciliacion.ts` y la pantalla lo usa tal cual.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { interpretarError } from "../src/features/inventario/conciliacion.ts";
import {
  type EnvioAplicar,
  type EstadoFlujo,
  type EventoFlujo,
  FLUJO_INICIAL,
  envioParaAplicar,
  puedeAplicar,
  reintentoOfrecido,
  transicion,
} from "../src/features/inventario/flujoConciliacion.ts";

const AMBAS = { recuentoCompleto: true, operacion: true };
const NINGUNA = { recuentoCompleto: false, operacion: false };

function envio(huella: string, corte: string | null = null): EnvioAplicar {
  return {
    huella,
    parametros: {
      usuarioId: "ADMIN-001",
      nombre: "recuento.pdf",
      corte,
      motivoCorte: corte ? "Fecha corregida" : null,
    },
  };
}

function correr(...eventos: EventoFlujo[]): EstadoFlujo {
  return eventos.reduce(transicion, FLUJO_INICIAL);
}

const VISTA_A: EventoFlujo = { tipo: "VISTA_LISTA", vista: envio("a".repeat(64)), aplicable: true };
const RED_VISTA: EventoFlujo = {
  tipo: "VISTA_FALLIDA",
  error: interpretarError("SIN_CONEXION", 0, "", "vista"),
};

describe("F1: un fallo de la vista previa nunca aplica", () => {
  test("fallo de red al generar la primera vista previa", () => {
    const estado = correr({ tipo: "VISTA_INICIADA" }, RED_VISTA);
    assert.equal(estado.calculando, false);
    assert.equal(estado.errorVista?.accion, "reintentar_vista");
    assert.equal(reintentoOfrecido(estado, AMBAS), "vista");
    assert.equal(envioParaAplicar(estado, AMBAS, true), null);
    assert.equal(envioParaAplicar(estado, AMBAS, false), null);
  });

  test("reintentar la vista previa no envía ninguna aplicación", () => {
    const estado = correr(VISTA_A, { tipo: "VISTA_INICIADA" }, RED_VISTA);
    // Lo que ofrece la pantalla es reintentar la VISTA PREVIA...
    assert.equal(reintentoOfrecido(estado, AMBAS), "vista");
    // ...y no hay ningún envío de aplicación posible, ni como reintento.
    assert.equal(envioParaAplicar(estado, AMBAS, true), null);
    assert.equal(envioParaAplicar(estado, NINGUNA, true), null);
  });

  test("cambiar la fecha y que falle la vista previa: nada aplicable", () => {
    const estado = correr(
      VISTA_A,
      { tipo: "DATOS_CAMBIADOS" },
      { tipo: "VISTA_INICIADA" },
      RED_VISTA,
    );
    assert.equal(estado.desactualizada, true);
    assert.equal(puedeAplicar(estado, AMBAS), false);
    assert.equal(envioParaAplicar(estado, AMBAS, false), null);
    assert.equal(envioParaAplicar(estado, AMBAS, true), null);
    assert.equal(reintentoOfrecido(estado, AMBAS), "vista");
  });

  test("una vista previa nueva invalida la anterior y lo pendiente", () => {
    const cambiada = correr(VISTA_A, { tipo: "DATOS_CAMBIADOS" });
    assert.equal(puedeAplicar(cambiada, AMBAS), false);
    const b = envio("b".repeat(64), "2026-11-30T19:30:00");
    const nueva = transicion(transicion(cambiada, { tipo: "VISTA_INICIADA" }), {
      tipo: "VISTA_LISTA",
      vista: b,
      aplicable: true,
    });
    assert.deepEqual(envioParaAplicar(nueva, AMBAS, false), b);
    // Un envío pendiente de una aplicación anterior no sobrevive a la
    // vista previa nueva.
    const conPendiente = correr(
      VISTA_A,
      { tipo: "APLICACION_INICIADA", envio: envio("a".repeat(64)) },
      { tipo: "APLICACION_FALLIDA", error: interpretarError("SIN_CONEXION", 0, "", "aplicar") },
      { tipo: "VISTA_INICIADA" },
    );
    assert.equal(conPendiente.pendiente, null);
    assert.equal(conPendiente.errorAplicar, null);
  });

  test("sin las dos confirmaciones no se aplica", () => {
    const estado = correr(VISTA_A);
    assert.equal(puedeAplicar(estado, AMBAS), true);
    for (const confirmaciones of [
      NINGUNA,
      { recuentoCompleto: true, operacion: false },
      { recuentoCompleto: false, operacion: true },
    ]) {
      assert.equal(puedeAplicar(estado, confirmaciones), false);
      assert.equal(envioParaAplicar(estado, confirmaciones, false), null);
    }
    // Con excepciones, tampoco.
    const bloqueada = correr({ ...VISTA_A, aplicable: false } as EventoFlujo);
    assert.equal(puedeAplicar(bloqueada, AMBAS), false);
  });
});

describe("reintento de la vista previa y reintento idempotente de aplicar", () => {
  const enviado = envio("a".repeat(64));

  test("sin respuesta al aplicar: se reenvía exactamente lo enviado", () => {
    const estado = correr(
      VISTA_A,
      { tipo: "APLICACION_INICIADA", envio: enviado },
      { tipo: "APLICACION_FALLIDA", error: interpretarError("SIN_CONEXION", 0, "", "aplicar") },
    );
    assert.equal(reintentoOfrecido(estado, AMBAS), "aplicacion");
    assert.equal(envioParaAplicar(estado, AMBAS, true), enviado);
    // Sin las confirmaciones, ni el reintento.
    assert.equal(reintentoOfrecido(estado, NINGUNA), null);
    assert.equal(envioParaAplicar(estado, NINGUNA, true), null);
  });

  test("PLAN_CAMBIADO no ofrece reintentar: pide recalcular", () => {
    const estado = correr(
      VISTA_A,
      { tipo: "APLICACION_INICIADA", envio: enviado },
      { tipo: "APLICACION_FALLIDA", error: interpretarError("PLAN_CAMBIADO", 409, "", "aplicar") },
    );
    assert.equal(reintentoOfrecido(estado, AMBAS), null);
    assert.equal(estado.desactualizada, true);
    assert.equal(estado.pendiente, null);
    assert.equal(envioParaAplicar(estado, AMBAS, true), null);
    assert.equal(envioParaAplicar(estado, AMBAS, false), null);
  });

  test("un rechazo definitivo descarta lo pendiente", () => {
    const estado = correr(
      VISTA_A,
      { tipo: "APLICACION_INICIADA", envio: enviado },
      {
        tipo: "APLICACION_FALLIDA",
        error: interpretarError("ARCHIVO_YA_APLICADO", 409, "ya se aplicó en CONC-0003", "aplicar"),
      },
    );
    assert.equal(estado.pendiente, null);
    assert.equal(reintentoOfrecido(estado, AMBAS), null);
  });

  test("lector ocupado en la vista previa ofrece reintentar la vista previa", () => {
    const estado = correr(
      { tipo: "VISTA_INICIADA" },
      {
        tipo: "VISTA_FALLIDA",
        error: interpretarError("LECTOR_OCUPADO", 409, "", "vista"),
      },
    );
    assert.equal(reintentoOfrecido(estado, AMBAS), "vista");
  });

  test("aplicada: el flujo vuelve al inicio", () => {
    const estado = correr(
      VISTA_A,
      { tipo: "APLICACION_INICIADA", envio: enviado },
      { tipo: "APLICACION_LISTA" },
    );
    assert.deepEqual(estado, FLUJO_INICIAL);
  });
});
