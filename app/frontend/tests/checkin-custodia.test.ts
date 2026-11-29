/**
 * VAL-36: «Registrar Check-in» en «Cliente y equipo» no abría nada.
 *
 * El botón (`BotonDeAccion`) solo pide abrir la ventana de la acción por su
 * clave (`irAAccion`); la ventana existe si algún componente registró el
 * formulario (`UbicacionAccion`). Antes de que la reparación esté lista el
 * backend publica el check-in en `acciones_custodia` (VAL-30), y ni
 * «Cliente y equipo» ni «AccionesOrden» (solo `acciones_disponibles`)
 * montaban su formulario: el clic abría una clave sin ventana.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import type { Accion, Orden } from "../src/types/api.ts";
import {
  FORMULARIOS_DE_CUSTODIA,
  accionesConFormularioDelFlujo,
  checkinDeCustodia,
  claveDeAccion,
  organizarBarra,
  registradasParaLaBarra,
} from "../src/features/ordenes-reparacion/acciones.ts";

function accion(codigo: string): Accion {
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
  } as Accion;
}

function orden(datos: { disponibles?: string[]; custodia?: string[] }): Orden {
  return {
    cerrada: false,
    acciones_disponibles: (datos.disponibles ?? []).map(accion),
    acciones_cancelacion: [],
    acciones_autorizacion: [],
    acciones_financieras: [],
    acciones_custodia: (datos.custodia ?? []).map(accion),
    acciones_complementarias: [],
    situacion: { descripcion: "", tareas: [], avisos: [] },
  } as unknown as Orden;
}

/** La acción que busca el botón de «Cliente y equipo» (CustodiaOrden). */
function accionDelBoton(o: Orden): Accion | undefined {
  return (
    o.acciones_custodia.find((a) => a.codigo === "REGISTRAR_CHECKIN") ??
    o.acciones_disponibles.find((a) => a.codigo === "REGISTRAR_CHECKIN")
  );
}

/** Las claves con formulario registrado (las ventanas que se pueden abrir). */
function ventanas(o: Orden): Set<string> {
  const custodia = o.acciones_custodia.filter((a) => FORMULARIOS_DE_CUSTODIA.has(a.codigo));
  return new Set([...accionesConFormularioDelFlujo(o), ...custodia].map(claveDeAccion));
}

// Recién creada, sin check-in: así llega la Orden de Cliente Externo.
const recienCreada = orden({
  disponibles: ["AGREGAR_TRABAJO_RECEPCION", "REGISTRAR_PAGO"],
  custodia: ["REGISTRAR_IMEI_REAL", "AGREGAR_OBSERVACION_RECEPCION", "REGISTRAR_CHECKIN"],
});
// Con la reparación lista el check-in llega con las acciones del proceso.
const lista = orden({
  disponibles: ["REGISTRAR_CHECKIN", "ENTREGAR"],
  custodia: ["AGREGAR_OBSERVACION_RECEPCION"],
});

test("VAL-36: el clic en «Registrar Check-in» abre una ventana registrada, desde el alta", () => {
  const boton = accionDelBoton(recienCreada);
  assert.ok(boton, "el botón se muestra");
  // El error: la clave del botón no tenía formulario registrado.
  assert.ok(ventanas(recienCreada).has(claveDeAccion(boton)));
});

test("VAL-36: con la reparación lista sigue igual (una sola ventana)", () => {
  const boton = accionDelBoton(lista);
  assert.ok(boton);
  assert.ok(ventanas(lista).has(claveDeAccion(boton)));
  assert.equal(checkinDeCustodia(lista), null);
  const conCheckin = accionesConFormularioDelFlujo(lista).filter(
    (a) => a.codigo === "REGISTRAR_CHECKIN",
  );
  assert.equal(conCheckin.length, 1);
});

test("VAL-36: el formulario del flujo no duplica ni suma el pago y el comprobante de ingreso", () => {
  const codigos = accionesConFormularioDelFlujo(recienCreada).map((a) => a.codigo);
  assert.deepEqual(codigos, ["AGREGAR_TRABAJO_RECEPCION", "REGISTRAR_CHECKIN"]);
  // Con el check-in en los dos grupos, uno solo.
  const ambos = orden({ disponibles: ["REGISTRAR_CHECKIN"], custodia: ["REGISTRAR_CHECKIN"] });
  assert.equal(accionesConFormularioDelFlujo(ambos).length, 1);
  assert.equal(accionesConFormularioDelFlujo(orden({})).length, 0);
});

test("VAL-36: el check-in temprano no ocupa la barra; en la entrega, como antes", () => {
  const habilitadas = (o: Orden) =>
    [...accionesConFormularioDelFlujo(o)].map((a) => ({ clave: claveDeAccion(a), accion: a }));
  const temprano = organizarBarra(registradasParaLaBarra(habilitadas(recienCreada), recienCreada), []);
  const enBarra = [...temprano.visibles, ...temprano.menu].map((i) => i.accion.codigo);
  assert.equal(enBarra.includes("REGISTRAR_CHECKIN"), false);
  const entrega = organizarBarra(registradasParaLaBarra(habilitadas(lista), lista), []);
  assert.ok(
    [...entrega.visibles, ...entrega.menu].some((i) => i.accion.codigo === "REGISTRAR_CHECKIN"),
  );
});

test("VAL-36: toda acción de la custodia del backend tiene su formulario", () => {
  // Las publica `acciones_de_custodia` (backend): si una nueva no tiene
  // formulario, su botón no abriría nada, como el check-in.
  const fuente = readFileSync(
    new URL("../../backend/app/application/acciones.py", import.meta.url),
    "utf8",
  );
  const constantes = new Map(
    [...fuente.matchAll(/^(ACCION_[A-Z_]+) = "([A-Z_]+)"/gm)].map((m) => [m[1], m[2]]),
  );
  const inicio = fuente.indexOf("def acciones_de_custodia(");
  const siguiente = fuente.indexOf("\ndef ", inicio + 1);
  const fin = siguiente > 0 ? siguiente : fuente.length;
  assert.ok(inicio > 0);
  const codigos = [...fuente.slice(inicio, fin).matchAll(/codigo=(ACCION_[A-Z_]+)/g)].map(
    (m) => constantes.get(m[1]),
  );
  assert.ok(codigos.includes("REGISTRAR_CHECKIN"));
  for (const codigo of codigos) {
    assert.ok(codigo, "constante conocida");
    assert.ok(
      FORMULARIOS_DE_CUSTODIA.has(codigo) || codigo === "REGISTRAR_CHECKIN",
      `${codigo} sin formulario`,
    );
  }
  // Y cada uno lo monta su pantalla.
  const custodia = readFileSync(
    new URL("../src/features/ordenes-reparacion/CustodiaOrden.tsx", import.meta.url),
    "utf8",
  );
  const documentos = readFileSync(
    new URL("../src/features/ordenes-reparacion/DocumentosOrden.tsx", import.meta.url),
    "utf8",
  );
  for (const codigo of FORMULARIOS_DE_CUSTODIA) {
    assert.ok(
      custodia.includes(`buscar("${codigo}")`) || documentos.includes(`"${codigo}"`),
      `${codigo} no se monta`,
    );
  }
  const acciones = readFileSync(
    new URL("../src/features/ordenes-reparacion/AccionesOrden.tsx", import.meta.url),
    "utf8",
  );
  assert.ok(acciones.includes("accionesConFormularioDelFlujo(props.orden)"));
});
