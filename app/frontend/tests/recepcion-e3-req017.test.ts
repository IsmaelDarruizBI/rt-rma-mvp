/**
 * Entrega 3 de Recepción, REQ017 (DEC-AJ-90): corregir la falla, el estado
 * físico y las observaciones del ingreso (F1), el aviso de Orden de
 * Recepción desactualizada (F5) y las correcciones a la vista (F9).
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import type { Orden } from "../src/types/api.ts";
import {
  CODIGOS_DE_SECCION,
  FORMULARIOS_DE_CUSTODIA,
} from "../src/features/ordenes-reparacion/acciones.ts";
import {
  avisoOrdenRecepcionDesactualizada,
  cuerpoCorreccion,
  lineasDeCambios,
  valoresIniciales,
} from "../src/features/ordenes-reparacion/correccionIngreso.ts";

function orden(unificado: boolean, cambios: string[] = [], acciones: string[] = []): Orden {
  return {
    equipo: { falla_reportada: "No carga" },
    recepcion: {
      datos: {
        estado_fisico: unificado ? null : "Rayado",
        observaciones: unificado ? "No carga" : "Sin chip",
        observaciones_unificadas: unificado,
        accesorios: [],
      },
    },
    custodia: { orden_recepcion_desactualizada: cambios },
    acciones_custodia: acciones.map((codigo) => ({ codigo })),
  } as unknown as Orden;
}

test("la acción tiene su formulario en Cliente y equipo", () => {
  assert.ok(FORMULARIOS_DE_CUSTODIA.has("CORREGIR_DATOS_INGRESO"));
  assert.ok(CODIGOS_DE_SECCION.has("CORREGIR_DATOS_INGRESO"));
});

test("con el texto único corrige falla y observaciones juntas", () => {
  const o = orden(true);
  const valores = valoresIniciales(o);
  assert.equal(valores.observaciones, "No carga");
  assert.deepEqual(cuerpoCorreccion(o, valores), {});
  assert.deepEqual(cuerpoCorreccion(o, { ...valores, observaciones: " No enciende " }), {
    falla_reportada: "No enciende",
    observaciones: "No enciende",
  });
});

test("en el formato anterior envía solo lo que cambió", () => {
  const o = orden(false);
  const valores = valoresIniciales(o);
  assert.deepEqual(cuerpoCorreccion(o, { ...valores, estado: "Golpe" }), {
    estado_fisico: "Golpe",
  });
  assert.deepEqual(cuerpoCorreccion(o, { ...valores, falla: "Otra", observaciones: "" }), {
    falla_reportada: "Otra",
    observaciones: "",
  });
});

test("cada corrección muestra el valor anterior y el nuevo, una vez", () => {
  assert.deepEqual(
    lineasDeCambios([
      { campo: "equipo.falla_reportada", anterior: "No carga", nuevo: "No enciende" },
      { campo: "observaciones", anterior: "No carga", nuevo: "No enciende" },
    ]),
    ["Observaciones del equipo: «No carga» → «No enciende»"],
  );
  assert.deepEqual(lineasDeCambios([{ campo: "estado_fisico", anterior: null, nuevo: "Rayado" }]), [
    "Estado físico: «vacío» → «Rayado»",
  ]);
  assert.deepEqual(lineasDeCambios(undefined), []);
  // Tres datos: la falla corregida se ve aunque termine igual que las observaciones.
  assert.equal(
    lineasDeCambios([
      { campo: "equipo.falla_reportada", anterior: "No carga", nuevo: "Se mojó" },
      { campo: "observaciones", anterior: null, nuevo: "Se mojó" },
    ]).length,
    2,
  );
});

test("el aviso de Orden de Recepción desactualizada", () => {
  assert.equal(avisoOrdenRecepcionDesactualizada(orden(true)), null);
  const aviso = avisoOrdenRecepcionDesactualizada(
    orden(true, ["datos del cliente", "estado fisico"], ["EMITIR_COMPROBANTE_RECEPCION"]),
  );
  assert.ok(aviso?.includes("datos del cliente, estado físico"));
  assert.ok(aviso?.includes("no cambia"));
  assert.ok(aviso?.includes("emití una versión nueva"));
  // Revisión E3, hallazgo 1: sin la acción (Orden cancelada) no invita a emitir.
  const sinAccion = avisoOrdenRecepcionDesactualizada(orden(true, ["falla declarada"]));
  assert.ok(sinAccion?.includes("no se emite una versión nueva"));
  assert.ok(!sinAccion?.includes("emití"));
  // Un backend anterior no manda el dato: sin aviso.
  assert.equal(
    avisoOrdenRecepcionDesactualizada({ custodia: {}, acciones_custodia: [] } as unknown as Orden),
    null,
  );
});
