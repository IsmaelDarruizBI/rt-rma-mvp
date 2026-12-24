/**
 * P-50 (REQ007.6): el precio no es condición del ingreso.
 *
 * Una reparación sin precio configurado se agrega igual en Nueva Orden,
 * queda «Precio pendiente de definición» (nunca $0) y los totales suman
 * solo los precios definidos: completo, parcial con aviso o «Pendiente de
 * definición». Un precio definido en cero sí es $0.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";

import {
  cuerpoAltaCompleta,
  faltantesDelAlta,
  resumenEconomico,
  trabajoNuevo,
  type TipoDelAlta,
} from "../src/features/ordenes-reparacion/altaUnaPantalla.ts";
import {
  AVISO_PRECIOS_PENDIENTES,
  PRECIO_PENDIENTE,
  TOTAL_PENDIENTE,
  conteoDePrecios,
  presentacionTotal,
  textoPrecioDelDetalle,
} from "../src/features/ordenes-reparacion/precioModelo.ts";
import {
  AUTORIZA_AL_DEFINIR_EL_PRECIO,
  SITUACION,
  etiquetaAutorizacion,
} from "../src/features/ordenes-reparacion/etiquetas.ts";
import {
  autorizacionEnComprobante,
  explicacionTrabajoRecepcion,
  textoDeLaDecision,
} from "../src/features/ordenes-reparacion/trabajoRecepcion.ts";
import type { AutorizacionCliente, Orden } from "../src/types/api.ts";

const BATERIA: TipoDelAlta = {
  id: "TR-001",
  nombre: "Cambio de batería",
  precio: "60000",
  garantia_dias: 60,
};
const PANTALLA: TipoDelAlta = {
  id: "TR-002",
  nombre: "Cambio de pantalla",
  precio: "0",
  precio_por_modelo: true,
  precios_modelo: { "IPH-14": "150000" },
  garantia_dias: 90,
};
const DIAGNOSTICO: TipoDelAlta = {
  id: "TR-003",
  nombre: "Diagnóstico",
  precio: "0",
  garantia_dias: 0,
};
const TIPOS = [BATERIA, PANTALLA, DIAGNOSTICO];

function fuente(archivo: string): string {
  return readFileSync(
    new URL(`../src/features/ordenes-reparacion/${archivo}`, import.meta.url),
    "utf8",
  );
}

describe("P-50: los cuatro escenarios del total", () => {
  test("todos los precios definidos: el total habitual", () => {
    assert.deepEqual(presentacionTotal("210000", 2, 0), {
      etiqueta: "Total estimado",
      importe: "210000",
      aviso: null,
    });
    // El rótulo propio de cada pantalla se conserva.
    assert.equal(presentacionTotal("5", 1, 0, "Total").etiqueta, "Total");
  });

  test("algunos definidos: total estimado parcial con el aviso", () => {
    assert.deepEqual(presentacionTotal("60000", 1, 1), {
      etiqueta: "Total estimado parcial",
      importe: "60000",
      aviso: AVISO_PRECIOS_PENDIENTES,
    });
  });

  test("ninguno definido: «Pendiente de definición», nunca $0", () => {
    const presentado = presentacionTotal("0", 0, 2);
    assert.equal(presentado.importe, null);
    assert.equal(presentado.etiqueta, "Total estimado");
    assert.equal(TOTAL_PENDIENTE, "Pendiente de definición");
  });

  test("un precio definido en cero es $0, no pendiente", () => {
    assert.deepEqual(presentacionTotal("0", 1, 0), {
      etiqueta: "Total estimado",
      importe: "0",
      aviso: null,
    });
  });
});

describe("P-50: Nueva Orden", () => {
  test("sin precio configurado se crea la Orden sin precio manual", () => {
    const pendiente = trabajoNuevo("TR-002");
    for (const puede of [false, true]) {
      assert.deepEqual(faltantesDelAlta([pendiente], TIPOS, "OTRO", "", puede), []);
    }
    // No se envía ningún precio: la API lo deja pendiente.
    assert.deepEqual(cuerpoAltaCompleta([pendiente], TIPOS, "OTRO", "").trabajos, [
      { tipo_reparacion_id: "TR-002" },
    ]);
  });

  test("con PRECIO_MANUAL, el precio manual sigue exigiendo motivo (DEC-AJ-12)", () => {
    const conPrecio = { ...trabajoNuevo("TR-002"), precio: "120000" };
    assert.deepEqual(faltantesDelAlta([conPrecio], TIPOS, "OTRO", "", true), [
      "el motivo del precio de la reparación 1",
    ]);
    const conMotivo = { ...conPrecio, motivoPrecio: "Cotizado" };
    assert.deepEqual(faltantesDelAlta([conMotivo], TIPOS, "OTRO", "", true), []);
    assert.deepEqual(cuerpoAltaCompleta([conMotivo], TIPOS, "OTRO", "").trabajos, [
      { tipo_reparacion_id: "TR-002", precio: "120000", precio_motivo: "Cotizado" },
    ]);
  });

  test("sin PRECIO_MANUAL no se carga un precio donde no hay configurado", () => {
    const conPrecio = { ...trabajoNuevo("TR-002"), precio: "120000" };
    assert.equal(faltantesDelAlta([conPrecio], TIPOS, "OTRO", "", false).length, 1);
  });

  test("resumen con los cuatro escenarios", () => {
    const bateria = trabajoNuevo("TR-001");
    const pantalla = trabajoNuevo("TR-002");
    const diagnostico = trabajoNuevo("TR-003");
    // Todos definidos.
    assert.deepEqual(resumenEconomico([bateria, pantalla], TIPOS, "IPH-14"), {
      total: 210000,
      conPendientes: false,
      definidos: 2,
      pendientes: 0,
    });
    // Mixto: solo suma el definido.
    assert.deepEqual(resumenEconomico([bateria, pantalla], TIPOS, "OTRO"), {
      total: 60000,
      conPendientes: true,
      definidos: 1,
      pendientes: 1,
    });
    // Ninguno definido.
    const ninguno = resumenEconomico([pantalla], TIPOS, "OTRO");
    assert.deepEqual(ninguno, { total: 0, conPendientes: true, definidos: 0, pendientes: 1 });
    assert.equal(presentacionTotal(ninguno.total, ninguno.definidos, ninguno.pendientes).importe, null);
    // Cero definido: es un precio.
    const cero = resumenEconomico([diagnostico], TIPOS, null);
    assert.deepEqual(cero, { total: 0, conPendientes: false, definidos: 1, pendientes: 0 });
    assert.equal(presentacionTotal(cero.total, cero.definidos, cero.pendientes).importe, "0");
  });

  test("la pantalla dice «Precio pendiente de definición» y ya no pide quitarla", () => {
    const alta = fuente("SeccionesAlta.tsx");
    assert.match(alta, /PRECIO_PENDIENTE/);
    assert.match(alta, /La Orden se crea igual/);
    assert.doesNotMatch(alta, /Sin precio no se puede crear la Orden/);
    assert.match(alta, /presentacionTotal\(/);
    assert.equal(PRECIO_PENDIENTE, "Precio pendiente de definición");
  });
});

describe("P-50: detalle de la Orden y Orden de Recepción", () => {
  test("un trabajo pendiente nunca se muestra $0; uno en cero, sí", () => {
    assert.equal(textoPrecioDelDetalle({ precio: "0", precio_pendiente: true }), PRECIO_PENDIENTE);
    assert.equal(textoPrecioDelDetalle({ precio: "0", origen_precio: "CATALOGO" }), "0");
  });

  test("el conteo no cuenta los cancelados", () => {
    assert.deepEqual(
      conteoDePrecios([
        { precio: "100", origen_precio: "CATALOGO" },
        { precio: "0", precio_pendiente: true },
        { precio: "0", precio_pendiente: true, estado: "CANCELADO" },
        { precio: "0", origen_precio: "MANUAL" },
      ]),
      { definidos: 2, pendientes: 1 },
    );
  });

  test("la Orden de Recepción lista los pendientes y adapta el total y el saldo", () => {
    const documentos = fuente("DocumentosOrden.tsx");
    assert.match(documentos, /trabajos_precio_pendiente/);
    assert.match(documentos, /Total estimado parcial/);
    assert.match(documentos, /Saldo parcial/);
    assert.match(documentos, /TOTAL_PENDIENTE/);
    // «Finalizar la definición» usa la misma regla.
    assert.match(documentos, /<TotalConPendientes/);
  });

  test("Cobros: el saldo con precios pendientes se informa como parcial", () => {
    const pagos = fuente("PagosOrden.tsx");
    assert.match(pagos, /Saldo pendiente parcial/);
    assert.match(pagos, /parcial: hay precios pendientes de definición/);
    assert.match(pagos, /presentacionTotal\(/);
  });

  test("Cobros: saldo parcial en cero con precios pendientes no es «Cuenta saldada»", () => {
    const pagos = fuente("PagosOrden.tsx");
    assert.match(pagos, /SALDO_PARCIAL_CERO/);
    assert.match(pagos, /la cuenta no está saldada/);
  });

  test("Cobros: un saldo a favor con precios pendientes se marca provisorio", () => {
    const pagos = fuente("PagosOrden.tsx");
    assert.match(pagos, /provisorio: hay precios pendientes de definición/);
  });

  test("Definir el precio de «Otros»: solo el precio, sin motivo", () => {
    const precio = fuente("PrecioTrabajo.tsx");
    assert.match(precio, /TIPO_OTROS = "TR-OTROS"/);
    assert.match(precio, /precio_motivo: ""/);
    assert.doesNotMatch(precio, /Sin precio no\s+se genera el comprobante de ingreso/);
  });
});

describe("P-50: «Otros» sin precio en Nueva Orden", () => {
  test("se crea con la descripción y el precio pendiente; no se envía precio", () => {
    const otros = { ...trabajoNuevo("TR-OTROS"), descripcion: "Tornillos" };
    assert.deepEqual(faltantesDelAlta([otros], TIPOS, null, "", false), []);
    assert.deepEqual(resumenEconomico([otros], TIPOS, null), {
      total: 0,
      conPendientes: true,
      definidos: 0,
      pendientes: 1,
    });
  });
});

describe("P-50: «Otros» sin precio al agregar un trabajo", () => {
  test("el precio es opcional y no se envía vacío", () => {
    const acciones = fuente("AccionesOrden.tsx");
    assert.match(acciones, /Precio \(opcional\)/);
    assert.doesNotMatch(acciones, /Precio \(obligatorio\)/);
    assert.match(acciones, /sinPrecioOtros \? \{\} : \{ precio:/);
  });
});

test("DEC-AJ-98: «+ Trabajo» sin precio queda autorizado al definirse, sin el cliente", () => {
  const orden = {
    origen: "CLIENTE_EXTERNO",
    estado_workflow: "EN_COLA",
    historial: [{ referencia_id: "PROC-REP-080" }],
  } as unknown as Orden;
  const texto = explicacionTrabajoRecepcion(orden);
  assert.match(texto, /Queda autorizado al agregarlo si tiene precio/);
  assert.match(texto, /sin precio, queda pendiente de definición y, cuando se define, queda autorizado y sigue su curso/);
  assert.doesNotMatch(texto, /cliente/);
});

test("DEC-AJ-98: la autorización automática se muestra como tal", () => {
  const canal = (valor: string) => valor;
  assert.equal(autorizacionEnComprobante(null, canal, true), "Automática, con precio");
  assert.equal(autorizacionEnComprobante(null, canal), "Agregado por Recepción");
  assert.equal(autorizacionEnComprobante("WHATSAPP", canal, true), "WHATSAPP");
  const automatica = {
    origen: "AUTOMATICA",
    resultado: "AUTORIZADO",
    canal: null,
  } as unknown as AutorizacionCliente;
  assert.equal(textoDeLaDecision(automatica, canal), "Autorizado al definirse con precio");
  const anterior = {
    origen: "DECISION_REGISTRADA",
    resultado: "AUTORIZADO",
    canal: "TELEFONO",
  } as unknown as AutorizacionCliente;
  assert.equal(textoDeLaDecision(anterior, canal), "Autorizado por Recepción (TELEFONO)");
});

test("DEC-AJ-98: la situación «Precio pendiente de definición» tiene nombre", () => {
  assert.equal(SITUACION.PRECIO_PENDIENTE, "Precio pendiente de definición");
});

test("DEC-AJ-98: el trabajo sin precio no figura «Esperando al cliente»", () => {
  assert.equal(
    etiquetaAutorizacion({ estado_autorizacion: "PENDIENTE", precio_pendiente: true }),
    AUTORIZA_AL_DEFINIR_EL_PRECIO,
  );
  // Una Orden anterior con precio que espera la decisión conserva su texto.
  assert.equal(
    etiquetaAutorizacion({ estado_autorizacion: "PENDIENTE", precio_pendiente: false }),
    "Esperando al cliente",
  );
});

test("DEC-AJ-98: la autorización automática no se atribuye al cliente", () => {
  const automatica = {
    estado_autorizacion: "AUTORIZADO",
    version_definicion: 2,
    autorizaciones: [
      { version_definicion: 1, origen: "DECISION_REGISTRADA" },
      { version_definicion: 2, origen: "AUTOMATICA" },
    ],
  } as unknown as Parameters<typeof etiquetaAutorizacion>[0];
  assert.equal(etiquetaAutorizacion(automatica), "Autorizado");
  const delCliente = {
    estado_autorizacion: "AUTORIZADO",
    version_definicion: 1,
    autorizaciones: [{ version_definicion: 1, origen: "DECISION_REGISTRADA" }],
  } as unknown as Parameters<typeof etiquetaAutorizacion>[0];
  assert.equal(etiquetaAutorizacion(delCliente), "Autorizado por el cliente");
});
