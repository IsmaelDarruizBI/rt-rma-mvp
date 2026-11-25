/**
 * Barra de acciones y «Pendientes» de la Orden: solo reordenan lo que el
 * backend publica y lo que `puedeEjecutar` habilita; no agregan acciones.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import type { Accion, Orden, Usuario } from "../src/types/api.ts";
import {
  claveDeAccion,
  clavesDeTareas,
  organizarBarra,
  pendientesDe,
} from "../src/features/ordenes-reparacion/acciones.ts";

function accion(codigo: string, extra: Partial<Accion> = {}): Accion {
  return {
    codigo,
    etiqueta: codigo,
    roles: ["TECNICO"],
    detalle_id: null,
    ejecucion_id: null,
    requiere_actor: true,
    usuario_id: null,
    pago_id: null,
    bloqueo: null,
    ...extra,
  } as Accion;
}

function orden(datos: {
  disponibles?: Accion[];
  tareas?: { titulo: string; responsable: string; acciones: Accion[] }[];
  avisos?: { codigo: string; titulo: string; responsable: string | null; acciones: Accion[] }[];
  cerrada?: boolean;
}): Orden {
  return {
    cerrada: datos.cerrada ?? false,
    acciones_disponibles: datos.disponibles ?? [],
    acciones_cancelacion: [],
    acciones_autorizacion: [],
    acciones_financieras: [],
    acciones_custodia: [],
    acciones_complementarias: [],
    situacion: {
      descripcion: "",
      tareas: (datos.tareas ?? []).map((t) => ({ motivo: "", ...t })),
      avisos: datos.avisos ?? [],
    },
  } as unknown as Orden;
}

const tecnico = { id: "u1", rol: "TECNICO", activo: true } as Usuario;
const recepcion = { id: "u2", rol: "RECEPCION", activo: true } as Usuario;

const habilitada = (a: Accion) => ({ clave: claveDeAccion(a), accion: a });

describe("organizarBarra", () => {
  // VAL-03 (DEC-AJ-17): la barra muestra solo lo que hace avanzar (las
  // tareas); lo demás va al menú «···». Antes, las comunes completaban
  // los botones hasta el máximo.
  test("solo las tareas son botones; el resto va al menú", () => {
    const a = accion("A");
    const b = accion("B");
    const tarea = accion("TAREA");
    const otra = accion("OTRA_TAREA");
    const barra = organizarBarra(
      [a, b, otra, tarea].map(habilitada),
      [claveDeAccion(tarea), claveDeAccion(otra)],
      1,
    );
    assert.deepEqual(
      barra.visibles.map((x) => x.accion.codigo),
      ["TAREA"],
    );
    assert.deepEqual(
      barra.menu.map((x) => x.accion.codigo),
      ["OTRA_TAREA", "A", "B"],
    );
  });

  test("las especiales van al menú salvo que resuelvan la tarea", () => {
    const cancelar = accion("CANCELAR_ORDEN");
    const esperar = accion("ESPERAR_RECURSOS");
    const comun = accion("DIAGNOSTICAR");
    const barra = organizarBarra(
      [cancelar, comun, esperar].map(habilitada),
      [claveDeAccion(esperar)],
    );
    assert.deepEqual(
      barra.visibles.map((x) => x.accion.codigo),
      ["ESPERAR_RECURSOS"],
    );
    // VAL-08: cancelar la Orden es la cruz de la barra, no un ítem del menú.
    assert.equal(barra.cancelar?.accion.codigo, "CANCELAR_ORDEN");
    assert.deepEqual(
      barra.menu.map((x) => x.accion.codigo),
      ["DIAGNOSTICAR"],
    );
  });

  test("interrumpir nunca es el botón de la tarea", () => {
    const interrumpir = accion("INTERRUMPIR_EJECUCION");
    const completar = accion("COMPLETAR_EJECUCION");
    const barra = organizarBarra(
      [interrumpir, completar].map(habilitada),
      [claveDeAccion(completar), claveDeAccion(interrumpir)],
    );
    assert.deepEqual(
      barra.visibles.map((x) => x.accion.codigo),
      ["COMPLETAR_EJECUCION"],
    );
    assert.deepEqual(
      barra.menu.map((x) => x.accion.codigo),
      ["INTERRUMPIR_EJECUCION"],
    );
  });

  test("no inventa acciones: todo lo habilitado aparece una sola vez", () => {
    const todas = ["A", "B", "C", "D", "E", "CANCELAR_ORDEN"].map((c) =>
      habilitada(accion(c)),
    );
    const barra = organizarBarra(todas, []);
    const salida = [
      ...barra.visibles,
      ...barra.menu,
      ...[barra.trabajo, barra.observacion, barra.cancelar].filter((x) => x !== null),
    ].map((x) => x.clave);
    assert.deepEqual([...salida].sort(), todas.map((x) => x.clave).sort());
  });

  test("VAL-03/04: + Trabajo y + Observación, una sola vez", () => {
    const trabajo = accion("AGREGAR_TRABAJO_RECEPCION");
    const adicional = accion("AGREGAR_TRABAJO_ADICIONAL");
    const observacion = accion("AGREGAR_OBSERVACION_RECEPCION");
    const barra = organizarBarra(
      [adicional, observacion, trabajo].map(habilitada),
      // Aunque agregar sea la tarea, va en «+ Trabajo», no repetido.
      [claveDeAccion(trabajo)],
    );
    assert.equal(barra.trabajo?.accion.codigo, "AGREGAR_TRABAJO_RECEPCION");
    assert.equal(barra.observacion?.accion.codigo, "AGREGAR_OBSERVACION_RECEPCION");
    assert.deepEqual(barra.visibles, []);
    // La otra forma de agregar no se pierde: queda en el menú.
    assert.deepEqual(
      barra.menu.map((x) => x.accion.codigo),
      ["AGREGAR_TRABAJO_ADICIONAL"],
    );
  });

  test("VAL-05: pago, IMEI real y otra versión del comprobante van en su sección", () => {
    const seccion = ["REGISTRAR_PAGO", "REGISTRAR_IMEI_REAL", "EMITIR_COMPROBANTE_RECEPCION"].map(
      (codigo) => accion(codigo),
    );
    const barra = organizarBarra(
      seccion.map(habilitada),
      seccion.map((a) => claveDeAccion(a)),
    );
    assert.deepEqual(barra.visibles, []);
    assert.deepEqual(barra.menu, []);
  });

  test("VAL-05: la devolución del equipo va siempre a «Otras acciones»", () => {
    const devolver = accion("REGISTRAR_DEVOLUCION");
    const barra = organizarBarra([devolver].map(habilitada), [claveDeAccion(devolver)]);
    assert.deepEqual(barra.visibles, []);
    assert.deepEqual(
      barra.menu.map((x) => x.accion.codigo),
      ["REGISTRAR_DEVOLUCION"],
    );
  });

  test("UX-09: cancelar un trabajo va en ese trabajo; cancelar la Orden, al menú", () => {
    const det1 = accion("CANCELAR_DETALLE", { detalle_id: "DET-001" });
    const det2 = accion("CANCELAR_DETALLE", { detalle_id: "DET-002" });
    const orden = accion("CANCELAR_ORDEN");
    const barra = organizarBarra([det1, det2, orden].map(habilitada), []);
    assert.deepEqual(barra.visibles, []);
    // VAL-08: cancelar la Orden es la cruz de la barra.
    assert.equal(barra.cancelar?.accion.codigo, "CANCELAR_ORDEN");
    assert.deepEqual(barra.menu, []);
    assert.deepEqual(
      Object.fromEntries(
        Object.entries(barra.porTrabajo).map(([d, xs]) => [
          d,
          xs.map((x) => x.accion.codigo),
        ]),
      ),
      { "DET-001": ["CANCELAR_DETALLE"], "DET-002": ["CANCELAR_DETALLE"] },
    );
    // Ninguna se pierde ni se duplica.
    const todas = [
      ...barra.visibles,
      ...barra.menu,
      ...(barra.cancelar ? [barra.cancelar] : []),
      ...Object.values(barra.porTrabajo).flat(),
    ];
    assert.equal(todas.length, 3);
  });
});

describe("clavesDeTareas y pendientesDe", () => {
  const diagnosticar = accion("DIAGNOSTICAR", { usuario_id: "u1" });
  const ordenConTarea = orden({
    tareas: [{ titulo: "Diagnosticar", responsable: "Taller", acciones: [diagnosticar] }],
    avisos: [
      {
        codigo: "SALDO",
        titulo: "Saldo pendiente",
        responsable: "Recepción",
        acciones: [accion("REGISTRAR_PAGO", { roles: ["RECEPCION"] })],
      },
    ],
  });

  test("el titular ve la tarea como propia y con su acción", () => {
    assert.deepEqual(clavesDeTareas(ordenConTarea, tecnico), [claveDeAccion(diagnosticar)]);
    const [tarea, aviso] = pendientesDe(ordenConTarea, tecnico);
    assert.equal(tarea.titulo, "Diagnosticar");
    assert.equal(tarea.titularId, "u1");
    assert.equal(tarea.responsable, null);
    assert.deepEqual(tarea.acciones.map((a) => a.codigo), ["DIAGNOSTICAR"]);
    assert.equal(aviso.aviso, true);
    assert.deepEqual(aviso.acciones, []);
  });

  test("una tarea con varias salidas ofrece todas las que el usuario puede", () => {
    const agregar = accion("AGREGAR_DETALLE", { roles: ["RECEPCION"] });
    const generar = accion("GENERAR_COMPROBANTE_INGRESO", { roles: ["RECEPCION"] });
    const o = orden({
      tareas: [{ titulo: "Generar el comprobante", responsable: "Recepción", acciones: [agregar, generar] }],
    });
    assert.deepEqual(
      pendientesDe(o, recepcion)[0].acciones.map((a) => a.codigo),
      ["AGREGAR_DETALLE", "GENERAR_COMPROBANTE_INGRESO"],
    );
    assert.deepEqual(pendientesDe(o, tecnico)[0].acciones, []);
  });

  test("otro rol ve quién la tiene, sin acción para resolverla", () => {
    assert.deepEqual(clavesDeTareas(ordenConTarea, recepcion), []);
    const [tarea, aviso] = pendientesDe(ordenConTarea, recepcion);
    assert.deepEqual(tarea.acciones, []);
    assert.equal(tarea.titularId, "u1");
    assert.deepEqual(aviso.acciones.map((a) => a.codigo), ["REGISTRAR_PAGO"]);
  });

  test("el paso recomendado solo aparece si la Orden sigue abierta", () => {
    const emitir = accion("EMITIR_COMPROBANTE_AUTORIZACION", { roles: ["RECEPCION"] });
    const abierta = orden({ disponibles: [emitir] });
    assert.equal(pendientesDe(abierta, recepcion)[0]?.acciones[0]?.codigo, emitir.codigo);
    assert.deepEqual(clavesDeTareas(abierta, recepcion), [claveDeAccion(emitir)]);
    const cerrada = orden({ disponibles: [emitir], cerrada: true });
    assert.deepEqual(pendientesDe(cerrada, recepcion), []);
  });
});
