/**
 * Correcciones prioritarias VAL-12 a VAL-16 (DEC-AJ-23 a 25), en lo que el
 * frontend decide: el cierre del modal de Nueva Orden, el menú sin la
 * garantía repetida, «+ Descuento» en Cobros y cómo se muestra una
 * autorización según quién agregó el trabajo.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { resolverCierre } from "../src/components/cierreModal.ts";
import {
  CODIGOS_DESCUENTO,
  NOMBRE_DESCUENTO,
  claveDeAccion,
  organizarBarra,
  trabajosDeLaAccion,
} from "../src/features/ordenes-reparacion/acciones.ts";
import {
  autorizacionEnComprobante,
  textoDeLaDecision,
} from "../src/features/ordenes-reparacion/trabajoRecepcion.ts";
import type { Accion, AutorizacionCliente, Orden } from "../src/types/api.ts";

function accion(codigo: string, extra: Partial<Accion> = {}): Accion {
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
    ...extra,
  } as Accion;
}

const habilitada = (item: Accion) => ({ clave: claveDeAccion(item), accion: item });

describe("VAL-12: el modal de Nueva Orden no se pierde por accidente", () => {
  const base = { cerrarConFondo: false, cambiosSinGuardar: false, confirmando: false };

  test("un clic fuera no lo cierra, con o sin datos", () => {
    assert.equal(resolverCierre({ ...base, origen: "fondo" }), "ignorar");
    assert.equal(
      resolverCierre({ ...base, origen: "fondo", cambiosSinGuardar: true }),
      "ignorar",
    );
  });

  test("sin datos cargados, la cruz y Escape cierran", () => {
    assert.equal(resolverCierre({ ...base, origen: "cruz" }), "cerrar");
    assert.equal(resolverCierre({ ...base, origen: "escape" }), "cerrar");
  });

  test("con datos sin guardar, cerrar pide confirmación", () => {
    for (const origen of ["cruz", "escape", "accion"] as const) {
      assert.equal(
        resolverCierre({ ...base, origen, cambiosSinGuardar: true }),
        "confirmar",
      );
    }
  });

  test("mientras pregunta, Escape vuelve al formulario y no cierra", () => {
    const preguntando = { ...base, cambiosSinGuardar: true, confirmando: true };
    assert.equal(resolverCierre({ ...preguntando, origen: "escape" }), "seguir");
    assert.equal(resolverCierre({ ...preguntando, origen: "cruz" }), "ignorar");
  });

  test("los demás modales siguen cerrando con el fondo", () => {
    assert.equal(
      resolverCierre({ ...base, cerrarConFondo: true, origen: "fondo" }),
      "cerrar",
    );
  });
});

describe("VAL-13: «Ajustar el plazo de garantía» una sola vez en el menú", () => {
  const garantias = ["DET-001", "DET-002", "DET-003"].map((detalle_id) =>
    accion("AJUSTAR_GARANTIA", { detalle_id }),
  );

  test("con varios trabajos aparece una vez", () => {
    const barra = organizarBarra(
      [...garantias, accion("CAMBIAR_PRIORIDAD")].map(habilitada),
      [],
    );
    const codigos = barra.menu.map((item) => item.accion.codigo);
    assert.equal(codigos.filter((c) => c === "AJUSTAR_GARANTIA").length, 1);
    assert.ok(codigos.includes("CAMBIAR_PRIORIDAD"));
  });

  test("el formulario ofrece todos los trabajos ajustables", () => {
    const orden = {
      acciones_disponibles: [],
      acciones_cancelacion: [],
      acciones_autorizacion: [],
      acciones_financieras: [],
      acciones_custodia: [],
      acciones_complementarias: garantias,
    } as unknown as Orden;
    assert.deepEqual(trabajosDeLaAccion(orden, "AJUSTAR_GARANTIA"), [
      "DET-001",
      "DET-002",
      "DET-003",
    ]);
  });
});

describe("VAL-14: descuento y cortesía viven en Cobros", () => {
  test("no van ni a la barra ni al menú «···»", () => {
    const barra = organizarBarra(
      [accion("APLICAR_DESCUENTO"), accion("OTORGAR_CORTESIA")].map(habilitada),
      [claveDeAccion(accion("APLICAR_DESCUENTO"))],
    );
    assert.deepEqual(barra.visibles, []);
    assert.deepEqual(barra.menu, []);
  });

  test("la acción unificada se llama «Descuento»", () => {
    assert.equal(NOMBRE_DESCUENTO, "Descuento");
    assert.ok(CODIGOS_DESCUENTO.has("APLICAR_DESCUENTO"));
    assert.ok(CODIGOS_DESCUENTO.has("OTORGAR_CORTESIA"));
  });
});

describe("VAL-15: la autorización según quién agregó el trabajo", () => {
  const canal = (valor: string) => (valor === "WHATSAPP" ? "WhatsApp" : valor);
  const decision = (extra: Partial<AutorizacionCliente>): AutorizacionCliente => ({
    version_definicion: 1,
    resultado: "AUTORIZADO",
    usuario_id: "RECEP-001",
    fecha: "2026-11-25T12:00:00Z",
    canal: "WHATSAPP",
    observaciones: null,
    ...extra,
  });

  test("el trabajo de Recepción figura autorizado al agregarlo, sin canal", () => {
    assert.equal(
      textoDeLaDecision(
        decision({ origen: "TRABAJO_DE_RECEPCION", canal: null }),
        canal,
      ),
      "Autorizado: lo agregó Recepción",
    );
    assert.equal(autorizacionEnComprobante(null, canal), "Agregado por Recepción");
  });

  test("el trabajo del taller lo autoriza o rechaza Recepción", () => {
    assert.equal(
      textoDeLaDecision(decision({ origen: "DECISION_REGISTRADA" }), canal),
      "Autorizado por Recepción (WhatsApp)",
    );
    assert.equal(
      textoDeLaDecision(decision({ resultado: "RECHAZADO" }), canal),
      "Rechazado por Recepción (WhatsApp)",
    );
    assert.equal(autorizacionEnComprobante("WHATSAPP", canal), "WhatsApp");
  });

  test("una autorización inicial anterior conserva su texto", () => {
    assert.equal(
      textoDeLaDecision(decision({ canal: "PRESENCIAL" }), canal, true),
      "Autorizado con el comprobante de ingreso (PRESENCIAL)",
    );
  });
});
