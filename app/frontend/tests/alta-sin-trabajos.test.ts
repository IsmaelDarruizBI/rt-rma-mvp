/**
 * VAL-19, VAL-20 y VAL-21 (DEC-AJ-28 a 30): «Buscar datos» completa el
 * formulario sin pisar lo cargado; la Orden de Cliente Externo se crea sin
 * trabajos y su acción principal es «+ Trabajo»; pedir la revisión técnica
 * es explícito.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { llevaClave } from "../src/api/idempotencia.ts";
import {
  autocompletar,
  candidatoUnico,
} from "../src/features/ordenes-reparacion/autocompletarCliente.ts";
import {
  claveDeAccion,
  organizarBarra,
  trabajoPrincipal,
} from "../src/features/ordenes-reparacion/acciones.ts";
import {
  NOMBRE_ACCION,
  SITUACION,
} from "../src/features/ordenes-reparacion/etiquetas.ts";
import type { Accion, BusquedaCliente } from "../src/types/api.ts";

function busqueda(datos: Partial<BusquedaCliente>): BusquedaCliente {
  return {
    dni: "30111222",
    estado: "ENCONTRADO",
    mensaje: "",
    origen: "BASE",
    fuente: null,
    conocidos: [],
    externos: [],
    ...datos,
  };
}

const conocido = {
  cliente_id: "CLI-1",
  nombre_apellido: "Ana Gómez",
  telefono: "341-555",
  email: null,
  ultima_orden_id: "OR-000001",
  ultima_fecha: "2026-11-20T12:00:00Z",
  ordenes: 1,
};

const vacios = { nombreApellido: "", telefono: "" };

describe("VAL-19: «Buscar datos» completa el formulario", () => {
  test("un cliente conocido completa nombre y teléfono y se vincula", () => {
    const unico = candidatoUnico(busqueda({ conocidos: [conocido] }));
    assert.deepEqual(unico, {
      nombreApellido: "Ana Gómez",
      telefono: "341-555",
      clienteId: "CLI-1",
    });
    const { aplicar, conflictos } = autocompletar(unico!, vacios, new Set());
    assert.deepEqual(aplicar, { nombreApellido: "Ana Gómez", telefono: "341-555" });
    assert.deepEqual(conflictos, []);
  });

  test("datos parciales: solo completa lo que trae la fuente", () => {
    const unico = candidatoUnico(
      busqueda({ origen: "EXTERNO", externos: [{ nombre_apellido: "GOMEZ ANA" }] }),
    );
    const { aplicar } = autocompletar(
      unico!,
      { nombreApellido: "", telefono: "341-0000000" },
      new Set(),
    );
    assert.deepEqual(aplicar, { nombreApellido: "GOMEZ ANA" });
  });

  test("lo cargado a mano no se pisa sin confirmar", () => {
    const unico = candidatoUnico(busqueda({ conocidos: [conocido] }))!;
    const { aplicar, conflictos } = autocompletar(
      unico,
      { nombreApellido: "Ana G.", telefono: "" },
      new Set(["nombreApellido"]),
    );
    assert.deepEqual(conflictos, ["nombreApellido"]);
    assert.deepEqual(aplicar, { telefono: "341-555" });
    // Los valores iniciales del formulario (no editados) sí se completan.
    assert.deepEqual(
      autocompletar(unico, { nombreApellido: "Cliente de Prueba", telefono: "" }, new Set())
        .conflictos,
      [],
    );
  });

  test("sin resultados, varios o un aviso: no completa nada", () => {
    assert.equal(candidatoUnico(busqueda({ estado: "SIN_RESULTADOS" })), null);
    assert.equal(candidatoUnico(busqueda({ estado: "NO_DISPONIBLE" })), null);
    assert.equal(
      candidatoUnico(busqueda({ estado: "AMBIGUO", conocidos: [conocido, conocido] })),
      null,
    );
  });
});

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

const habilitada = (item: Accion) => ({ clave: claveDeAccion(item), accion: item });

describe("VAL-20 y VAL-21: «Requiere agregar trabajos»", () => {
  test("«+ Trabajo» es la acción principal; la revisión técnica, aparte", () => {
    const revision = accion("ENVIAR_A_REVISION");
    const barra = organizarBarra(
      [accion("AGREGAR_DETALLE"), revision, accion("AGREGAR_OBSERVACION_RECEPCION")].map(
        habilitada,
      ),
      [claveDeAccion(accion("AGREGAR_DETALLE")), claveDeAccion(revision)],
    );
    assert.equal(barra.trabajo?.accion.codigo, "AGREGAR_DETALLE");
    assert.equal(barra.finalizar, null);
    assert.ok(trabajoPrincipal(barra));
  });

  test("con trabajos cargados, la principal vuelve a ser «Finalizar»", () => {
    const barra = organizarBarra(
      [accion("GENERAR_COMPROBANTE_INGRESO"), accion("AGREGAR_DETALLE")].map(habilitada),
      [],
    );
    assert.ok(!trabajoPrincipal(barra));
  });

  test("nombres visibles y la recepción del alta con clave", () => {
    assert.equal(SITUACION.REQUIERE_AGREGAR_TRABAJOS, "Requiere agregar trabajos");
    assert.equal(NOMBRE_ACCION.ENVIAR_A_REVISION, "Solicitar revisión técnica");
    assert.ok(llevaClave("/api/orders/OR-000009/reception/intake"));
  });
});
