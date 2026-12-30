/**
 * Reunión del 22/12/2026 (funciones puras):
 * - REQ024 (DEC-AJ-100): «Es una garantía» en el detalle, el listado, los
 *   reportes y la edición administrativa.
 * - REQ027 (DEC-AJ-103): solo la impresión del comprobante de ingreso
 *   pide el PIN.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import type { OrdenResumen } from "../src/types/api.ts";
import {
  FILTROS_INICIALES,
  filtrarOrdenes,
  filtrosActivos,
  filtrosValidos,
} from "../src/features/ordenes-reparacion/listado.ts";
import {
  AVISO_PIN_EN_IMPRESION,
  AVISO_PIN_ILEGIBLE,
  AVISO_PIN_SIN_PDF,
  AVISO_PIN_VERSION_ANTERIOR,
  avisoPinAlImprimir,
  llevaPinAlImprimir,
  ordenDeRecepcionVigente,
  textoIndicadorGarantia,
} from "../src/features/ordenes-reparacion/reglasGarantiaPin.ts";
import {
  NOMBRES_OPERACION,
  textoCambio,
  textoOperacion,
} from "../src/features/ordenes-reparacion/edicionAdministrativa.ts";
import {
  SIN_FILTROS,
  filtrosActivos as filtrosActivosDashboard,
  parametrosDeFiltros,
} from "../src/features/reportes/dashboard/modelo.ts";

function resumen(datos: Partial<OrdenResumen> & { id: string }): OrdenResumen {
  return {
    origen: "CLIENTE_EXTERNO",
    orden_origen_id: null,
    estado_workflow: "REQUERIMIENTO",
    current_process: "PROC-REP-110",
    prioridad: 0,
    prioridad_texto: null,
    posicion_por_prioridad: 0,
    cliente_nombre: "Ana Pérez",
    cliente_telefono: "341-555 0101",
    equipo: "Samsung Galaxy A54",
    equipo_marca: "Samsung",
    equipo_modelo: "Galaxy A54",
    imei: null,
    numero_serie: null,
    referencia_rt: null,
    total: "0.00",
    saldo: "0.00",
    estado_pago: "PENDIENTE",
    cobrable: true,
    cerrada: false,
    tecnico_id: null,
    situacion: null,
    created_at: "2026-10-01T10:00:00Z",
    updated_at: "2026-10-01T10:00:00Z",
    ...datos,
  };
}

describe("REQ024: indicador «Es una garantía»", () => {
  test("texto del detalle", () => {
    assert.equal(
      textoIndicadorGarantia({ origen: "CLIENTE_EXTERNO", es_garantia: true, indicador_garantia: true }),
      "Sí",
    );
    assert.equal(
      textoIndicadorGarantia({ origen: "CLIENTE_EXTERNO", es_garantia: false, indicador_garantia: false }),
      "No",
    );
    assert.match(
      textoIndicadorGarantia({
        origen: "RMA_GARANTIA_REPARACION",
        es_garantia: false,
        indicador_garantia: true,
      }),
      /por su origen/,
    );
  });

  test("filtro del listado", () => {
    const marcada = resumen({ id: "OR-1", indicador_garantia: true, es_garantia: true });
    const rma = resumen({ id: "OR-2", origen: "RMA_GARANTIA_REPARACION", indicador_garantia: true });
    const comun = resumen({ id: "OR-3", indicador_garantia: false });
    const sin = resumen({ id: "OR-4" }); // backend anterior: sin el campo
    const todas = [marcada, rma, comun, sin];
    const ids = (garantia: string) =>
      filtrarOrdenes(todas, { ...FILTROS_INICIALES, garantia }, null).map((o) => o.id);

    assert.deepEqual(ids("SI"), ["OR-1", "OR-2"]);
    assert.deepEqual(ids("NO"), ["OR-3", "OR-4"]);
    assert.deepEqual(ids(""), ["OR-1", "OR-2", "OR-3", "OR-4"]);
    assert.equal(filtrosActivos({ ...FILTROS_INICIALES, garantia: "SI" }), 1);
    assert.equal(filtrosValidos({ garantia: "otra" }).garantia, "");
    assert.equal(filtrosValidos({ garantia: "NO" }).garantia, "NO");
  });

  test("filtro de reportes", () => {
    assert.equal(parametrosDeFiltros(SIN_FILTROS).toString(), "");
    assert.equal(parametrosDeFiltros({ ...SIN_FILTROS, garantia: "true" }).toString(), "garantia=true");
    assert.equal(filtrosActivosDashboard({ ...SIN_FILTROS, garantia: "false" }), 1);
  });

  test("edición administrativa (P-51)", () => {
    assert.ok(NOMBRES_OPERACION.MARCAR_INDICADOR_GARANTIA);
    assert.match(
      textoOperacion({ tipo: "MARCAR_INDICADOR_GARANTIA", datos: { es_garantia: true } }),
      /Es una garantía.*marcar/,
    );
    assert.equal(
      textoCambio({
        operacion: "MARCAR_INDICADOR_GARANTIA",
        entidad: "INDICADOR_GARANTIA",
        entidad_id: null,
        campo: "es_garantia",
        anterior: "False",
        nuevo: "True",
      }),
      "Indicador · es una garantía: no → sí",
    );
  });
});

describe("REQ027: PIN en la impresión del comprobante de ingreso", () => {
  test("solo el comprobante de ingreso o la Orden de Recepción", () => {
    const ingreso = { id: "ING-01", tipo: "COMPROBANTE_INGRESO" } as const;
    const recepcion = { id: "REC-01", tipo: "COMPROBANTE_RECEPCION" } as const;
    const autorizacion = { id: "AUT-01", tipo: "COMPROBANTE_AUTORIZACION" } as const;
    const entrega = { id: "ENT-01", tipo: "COMPROBANTE_ENTREGA" } as const;
    assert.ok(llevaPinAlImprimir(ingreso, [ingreso]));
    assert.ok(llevaPinAlImprimir(recepcion, [recepcion]));
    assert.ok(!llevaPinAlImprimir(autorizacion, [recepcion, autorizacion]));
    assert.ok(!llevaPinAlImprimir(entrega, [ingreso, entrega]));
  });

  test("D5: solo la versión vigente de la Orden de Recepción", () => {
    const recepcion = { id: "REC-01", tipo: "COMPROBANTE_RECEPCION" } as const;
    const v1 = { id: "ING-01", tipo: "COMPROBANTE_INGRESO" } as const;
    const v2 = { id: "ING-02", tipo: "COMPROBANTE_INGRESO" } as const;
    const todos = [recepcion, v1, v2];
    assert.equal(ordenDeRecepcionVigente(todos)?.id, "ING-02");
    assert.ok(llevaPinAlImprimir(v2, todos));
    assert.ok(!llevaPinAlImprimir(v1, todos));
    // Con comprobante de ingreso, el de recepción ya no es la vigente.
    assert.ok(!llevaPinAlImprimir(recepcion, todos));
    assert.equal(ordenDeRecepcionVigente([]), null);
  });

  test("el aviso de PIN ilegible es claro", () => {
    assert.match(AVISO_PIN_ILEGIBLE, /no se pudo recuperar/);
    assert.match(AVISO_PIN_ILEGIBLE, /sin el PIN/);
  });

  test("la advertencia menciona el PIN", () => {
    assert.match(AVISO_PIN_EN_IMPRESION, /PIN de desbloqueo/);
  });

  test("cierre del 30/12: cada limitación de la impresión se informa", () => {
    const ingreso = { tipo: "COMPROBANTE_INGRESO" } as const;
    const recepcion = { tipo: "COMPROBANTE_RECEPCION" } as const;
    const conPin = { registrado: true, puede_ver: true, equipo_en_servicio: true };
    const aviso = (
      documento: typeof ingreso | typeof recepcion | { tipo: "COMPROBANTE_ENTREGA" },
      vigente: boolean,
      conPdf: boolean,
      estado: typeof conPin | null = conPin,
    ) => avisoPinAlImprimir({ documento, vigente, conPdf, estado });

    // Vigente con PDF: lleva el PIN; la descarga y WhatsApp, no.
    assert.equal(aviso(ingreso, true, true), AVISO_PIN_EN_IMPRESION);
    assert.match(AVISO_PIN_EN_IMPRESION, /descarga y el envío por WhatsApp no lo incluyen/);
    // D5: una versión anterior, nunca.
    assert.equal(aviso(ingreso, false, true), AVISO_PIN_VERSION_ANTERIOR);
    assert.equal(aviso(recepcion, false, false), AVISO_PIN_VERSION_ANTERIOR);
    // La Orden de Recepción vigente sin PDF se imprime sin el PIN.
    assert.equal(aviso(recepcion, true, false), AVISO_PIN_SIN_PDF);
    assert.match(AVISO_PIN_SIN_PDF, /sin el PIN/);
    // Sin PIN, con el equipo fuera del local u otro documento: nada.
    assert.equal(aviso(ingreso, true, true, { ...conPin, registrado: false }), null);
    assert.equal(aviso(ingreso, true, true, { ...conPin, equipo_en_servicio: false }), null);
    assert.equal(aviso({ tipo: "COMPROBANTE_ENTREGA" }, true, true), null);
    // Quien no puede ver el PIN no se entera de que existe.
    assert.equal(aviso(ingreso, true, true, null), null);
    assert.equal(aviso(ingreso, true, true, { ...conPin, puede_ver: false }), null);
  });
});
