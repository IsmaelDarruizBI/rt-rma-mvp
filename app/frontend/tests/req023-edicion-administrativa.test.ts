/**
 * REQ023 (DEC-AJ-99): edición administrativa de una Orden entregada.
 *
 * Quién ve «Editar Orden» (permiso ORDEN_ENTREGADA_EDITAR, configurable),
 * cómo se describen las correcciones preparadas y los cambios guardados, y
 * el aviso de documentos emitidos antes de la última edición (16.10).
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  consumosDevolvibles,
  documentosDesactualizados,
  motivoDeEdicion,
  puedeEditarEntregada,
  textoCambio,
  textoConsumoDevolvible,
  textoCorreccionEjecucion,
  textoOperacion,
} from "../src/features/ordenes-reparacion/edicionAdministrativa.ts";

const ENTREGADA = {
  edicion_administrativa_disponible: true,
  version_edicion: "abc",
};

function usuario(rol: string, permisos?: string[]) {
  return {
    id: `U-${rol}`,
    nombre: rol,
    rol,
    roles: [rol],
    activo: true,
    ...(permisos ? { permisos } : {}),
  } as never;
}

describe("REQ023: quién edita una Orden entregada", () => {
  test("Administración y Recepción por defecto; Técnico no", () => {
    assert.equal(puedeEditarEntregada(ENTREGADA, usuario("ADMINISTRADOR")), true);
    assert.equal(puedeEditarEntregada(ENTREGADA, usuario("RECEPCION")), true);
    assert.equal(puedeEditarEntregada(ENTREGADA, usuario("TECNICO")), false);
  });

  test("la revocación desde Configuración manda sobre el rol", () => {
    assert.equal(
      puedeEditarEntregada(ENTREGADA, usuario("RECEPCION", ["ORDENES_CONSULTAR"])),
      false,
    );
    assert.equal(
      puedeEditarEntregada(
        ENTREGADA,
        usuario("COORDINADOR_RMA", ["ORDEN_ENTREGADA_EDITAR"]),
      ),
      true,
    );
  });

  test("sin Orden editable o sin versión no se ofrece", () => {
    const admin = usuario("ADMINISTRADOR");
    assert.equal(
      puedeEditarEntregada({ edicion_administrativa_disponible: false, version_edicion: "x" }, admin),
      false,
    );
    assert.equal(
      puedeEditarEntregada({ edicion_administrativa_disponible: true, version_edicion: null }, admin),
      false,
    );
    assert.equal(puedeEditarEntregada(ENTREGADA, null), false);
  });
});

describe("REQ023: textos de la edición", () => {
  test("una corrección preparada se describe con sus datos", () => {
    assert.equal(
      textoOperacion({ tipo: "REGISTRAR_PAGO", datos: { monto: "1000", metodo: "EFECTIVO" } }),
      "Registrar un pago: $ 1000",
    );
    assert.equal(
      textoOperacion({ tipo: "ANULAR_TRABAJO", datos: { detalle_id: "DET-002" } }),
      "Anular un trabajo: DET-002",
    );
  });

  test("un cambio guardado muestra el valor anterior y el nuevo", () => {
    assert.equal(
      textoCambio({
        operacion: "EDITAR_CLIENTE",
        entidad: "CLIENTE",
        entidad_id: "CLI-1",
        campo: "telefono",
        anterior: "341",
        nuevo: "351",
      }),
      "Cliente CLI-1 · teléfono: 341 → 351",
    );
    assert.equal(
      textoCambio({
        operacion: "REGISTRAR_PAGO",
        entidad: "PAGO",
        entidad_id: "PAG-9",
        campo: "anulado",
        anterior: null,
        nuevo: "False",
      }),
      "Pago PAG-9 · anulado: no (nuevo)",
    );
  });

  test("sin motivo se distingue de una justificación escrita", () => {
    const base = {
      id: "EDA-1",
      usuario_id: "U",
      rol: null,
      fecha: "2026-12-20T10:00:00Z",
      version_anterior: "v",
      version_nueva: null,
      cambios: [],
      referencias: [],
    };
    assert.equal(motivoDeEdicion({ ...base, motivo: null }), "Sin motivo informado");
    assert.equal(motivoDeEdicion({ ...base, motivo: "Tipeo" }), "Tipeo");
  });
});

describe("REQ023 (16.10): documentos desactualizados", () => {
  const documento = (id: string, fecha: string, vigente = true) => ({
    id,
    tipo: "COMPROBANTE_ENTREGA" as never,
    version: 1,
    fecha_emision: fecha,
    usuario_id: null,
    motivo: null,
    reemplaza_a: null,
    vigente,
  });

  test("avisa los vigentes emitidos antes de la última edición", () => {
    const orden = {
      ediciones_administrativas: [
        {
          id: "EDA-1",
          usuario_id: "U",
          rol: null,
          fecha: "2026-12-20T12:00:00+00:00",
          motivo: null,
          version_anterior: "v",
          version_nueva: null,
          cambios: [],
          referencias: [],
        },
      ],
      documentos_emitidos: [
        documento("ENT-1", "2026-12-20T09:00:00Z"),
        documento("ORD-1", "2026-12-19T09:00:00Z", false),
        documento("ENT-2", "2026-12-20T13:00:00Z"),
      ],
    };
    assert.deepEqual(
      documentosDesactualizados(orden).map((d) => d.id),
      ["ENT-1"],
    );
  });

  test("sin ediciones no avisa nada", () => {
    assert.deepEqual(
      documentosDesactualizados({
        ediciones_administrativas: [],
        documentos_emitidos: [documento("ENT-1", "2026-12-20T09:00:00Z")],
      }),
      [],
    );
  });
});

describe("T-05: dato vigente de una ejecución corregida", () => {
  test("sin correcciones no muestra nada", () => {
    assert.equal(textoCorreccionEjecucion(undefined), null);
    assert.equal(textoCorreccionEjecucion(null), null);
    assert.equal(textoCorreccionEjecucion({}), null);
  });

  test("muestra cada dato corregido con el nombre del técnico", () => {
    const texto = textoCorreccionEjecucion(
      { usuario_id: "TECH-002", observaciones: "Bateria y flex." },
      (id) => (id === "TECH-002" ? "Técnica B" : id),
    );
    assert.equal(texto, "Técnico: Técnica B · Observaciones: Bateria y flex.");
  });

  test("un dato borrado se muestra como vacío", () => {
    assert.equal(textoCorreccionEjecucion({ fin: null }), "Fin: —");
  });
});

describe("T-05 e I-03 en la lista de correcciones preparadas", () => {
  test("la corrección de una ejecución dice qué dato y qué valor", () => {
    assert.equal(
      textoOperacion({
        tipo: "CORREGIR_EJECUCION",
        datos: { ejecucion_id: "EJE-1", campo: "usuario_id", nuevo: "TECH-002" },
      }),
      "Información de una ejecución: EJE-1 · técnico: TECH-002",
    );
  });

  test("el repuesto nombra el lote elegido", () => {
    assert.equal(
      textoOperacion({
        tipo: "REGISTRAR_REPUESTO",
        datos: { detalle_id: "DET-001", insumo_id: "INS-001", cantidad: "1", lote_id: "LOT-1" },
      }),
      "Repuesto usado sin registrar: DET-001 · INS-001 · cantidad 1 · lote LOT-1",
    );
  });

  test("el cambio guardado del técnico usa su nombre de campo", () => {
    assert.equal(
      textoCambio({
        operacion: "CORREGIR_EJECUCION",
        entidad: "EJECUCION",
        entidad_id: "EJE-1",
        campo: "usuario_id",
        anterior: "TECH-001",
        nuevo: "TECH-002",
      }),
      "Ejecución EJE-1 · técnico: TECH-001 → TECH-002",
    );
  });
});

describe("I-01 y P2-47: devolver un repuesto en la edición", () => {
  const consumo = (id: string, cantidad: string, devuelto: string, tipo = "CONSUMO") => ({
    id,
    tipo,
    insumo_id: "INS-001",
    detalle_id: "DET-001",
    cantidad,
    devuelto,
    lote_id: null as string | null,
  });

  test("lista los consumos con algo por devolver, también los de una corrección", () => {
    const lista = consumosDevolvibles([
      consumo("MOV-1", "1", "1"),
      consumo("MOV-2", "2.000", "0.500"),
      consumo("MOV-3", "2", "0", "CONSUMO_POR_CORRECCION"),
    ]);
    assert.deepEqual(
      lista.map(({ consumo: c, pendiente }) => [c.id, pendiente]),
      [
        ["MOV-2", 1.5],
        ["MOV-3", 2],
      ],
    );
  });

  test("describe el consumo con su lote, su origen y lo que queda", () => {
    const corregido = { ...consumo("MOV-3", "2", "0", "CONSUMO_POR_CORRECCION"), lote_id: "L-1" };
    assert.equal(
      textoConsumoDevolvible(corregido, 2),
      "MOV-3 · INS-001 · DET-001 · lote L-1 · consumo por corrección · quedan 2",
    );
    assert.equal(textoConsumoDevolvible(consumo("MOV-1", "1", "0"), 1), "MOV-1 · INS-001 · DET-001 · quedan 1");
  });

  test("la devolución preparada se lista con el consumo y la cantidad", () => {
    assert.match(
      textoOperacion({ tipo: "DEVOLVER_REPUESTO", datos: { consumo_id: "MOV-3", cantidad: "1" } }),
      /Devolver un repuesto al stock.*MOV-3.*cantidad 1/,
    );
  });
});
