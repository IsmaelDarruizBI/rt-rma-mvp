/**
 * Configuración → Precios (DEC-AJ-58, P-37): columnas y filas de la matriz,
 * estado de cada celda, importes con las reglas de la importación,
 * ediciones y cambios, la planilla que se envía, el control optimista,
 * copiar y pegar rangos, filtros y la sección.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import type { ModeloAdmin } from "../src/api/configuracion.ts";
import { consultaImportacion } from "../src/features/configuracion/importacionPrecios.ts";
import {
  FILTROS_VACIOS,
  MENSAJE_RETIRAR,
  NOMBRE_GUARDADO,
  cambiosDeMatriz,
  celdasDeTexto,
  claveCelda,
  columnasDeMatriz,
  conflictosDeVista,
  consultaMatriz,
  estadoDeCelda,
  evaluarEdicion,
  filasDeMatriz,
  filtrarColumnas,
  filtrarFilas,
  normalizarPrecio,
  opcionesDeFiltro,
  parsearImporte,
  pegarCeldas,
  planillaDeCambios,
  resumenDeMatriz,
  textoDeRango,
  textoParaCopiar,
} from "../src/features/configuracion/matrizDePrecios.ts";
import { seccionesPermitidas } from "../src/features/configuracion/secciones.ts";
import type { TipoReparacion } from "../src/types/api.ts";

function tipo(id: string, datos: Partial<TipoReparacion> = {}): TipoReparacion {
  return {
    id,
    nombre: `Tipo ${id}`,
    precio: "0",
    puntaje: 1,
    garantia_dias: 90,
    activo: true,
    precio_por_modelo: true,
    precios_modelo: {},
    clase_id: "CR-001",
    clase_nombre: "Cambio de batería",
    variante_nombre: "Apple",
    alcance_marca: "APPLE",
    modelos_compatibles: [],
    ...datos,
  };
}

function modelo(id: string, nombre: string, datos: Partial<ModeloAdmin> = {}): ModeloAdmin {
  return {
    id,
    marca: "Apple",
    modelo: nombre.replace("Apple ", ""),
    variante: null,
    numeros_modelo: [],
    activo: true,
    nombre,
    ...datos,
  };
}

const TIPOS: TipoReparacion[] = [
  tipo("TR-010", {
    precios_modelo: { "MOD-0003": "57000.00" },
    modelos_compatibles: ["MOD-0003", "MOD-0006", "MOD-0010"],
  }),
  tipo("TR-011", {
    variante_nombre: "Apple-express",
    modelos_compatibles: ["MOD-0006"],
  }),
  tipo("TR-013", {
    clase_nombre: "Cambio de módulo",
    precios_modelo: { "MOD-0006": "108000" },
    modelos_compatibles: ["MOD-0003", "MOD-0006"],
  }),
  // No son columnas de la matriz Apple:
  tipo("TR-014", { clase_nombre: "Cambio de módulo", variante_nombre: "Multimarca", alcance_marca: "OTRAS_MARCAS" }),
  tipo("TR-020", { activo: false }),
  tipo("TR-001", { precio_por_modelo: false }),
  tipo("TR-OTROS", { clase_id: null, clase_nombre: null, variante_nombre: null }),
];

const MODELOS: ModeloAdmin[] = [
  modelo("MOD-0010", "Apple iPhone 13"),
  modelo("MOD-0003", "Apple iPhone 11"),
  modelo("MOD-0006", "Apple iPhone 12"),
  modelo("MOD-0001", "Apple iPhone 8", { activo: false }),
  modelo("MOD-0050", "Samsung Galaxy S24", { marca: "Samsung" }),
];

const columnas = columnasDeMatriz(TIPOS);
const filas = filasDeMatriz(MODELOS);

describe("Columnas y filas de la matriz", () => {
  test("columnas: Tipos con precio por modelo, vigentes, no «Otros», del alcance", () => {
    assert.deepEqual(
      columnas.map((c) => [c.id, c.nombre]),
      [
        ["TR-010", "Cambio de batería — Apple"],
        ["TR-011", "Cambio de batería — Apple-express"],
        ["TR-013", "Cambio de módulo — Apple"],
      ],
    );
    // Preparado para Multimarca: el otro alcance trae las otras columnas.
    assert.deepEqual(
      columnasDeMatriz(TIPOS, "OTRAS_MARCAS").map((c) => c.id),
      ["TR-014"],
    );
  });

  test("filas: todos los modelos de la marca, también de baja, en orden natural", () => {
    assert.deepEqual(
      filas.map((f) => f.id),
      ["MOD-0001", "MOD-0003", "MOD-0006", "MOD-0010"],
    );
    assert.deepEqual(
      filasDeMatriz(MODELOS, "OTRAS_MARCAS").map((f) => f.id),
      ["MOD-0050"],
    );
  });

  test("estado de cada celda: cargado, sin precio, no compatible, modelo de baja", () => {
    const [bateria, express] = columnas;
    const fila = (id: string) => filas.find((f) => f.id === id)!;
    assert.equal(estadoDeCelda(bateria, fila("MOD-0003")), "CARGADO");
    assert.equal(estadoDeCelda(bateria, fila("MOD-0006")), "PENDIENTE");
    assert.equal(estadoDeCelda(express, fila("MOD-0003")), "INCOMPATIBLE");
    assert.equal(estadoDeCelda(bateria, fila("MOD-0001")), "MODELO_DE_BAJA");
    // Sin clasificar: compatible con todos.
    const suelto = columnasDeMatriz([tipo("TR-099", { clase_id: null, clase_nombre: null })])[0];
    assert.equal(suelto.compatibles, null);
    assert.equal(estadoDeCelda(suelto, fila("MOD-0010")), "PENDIENTE");
  });

  test("resumen de la matriz", () => {
    assert.deepEqual(resumenDeMatriz(filas, columnas), {
      CARGADO: 2,
      PENDIENTE: 4,
      INCOMPATIBLE: 3,
      MODELO_DE_BAJA: 3,
    });
  });
});

describe("Importes con las reglas de la importación", () => {
  const validos: [string, string][] = [
    ["80000", "80000.00"],
    ["80.000", "80000.00"],
    ["80.000,50", "80000.50"],
    ["80000,5", "80000.50"],
    ["80000.50", "80000.50"],
    ["$ 80.000", "80000.00"],
    ["1.234.567", "1234567.00"],
    [" 80 000 ", "80000.00"],
    ["0", "0.00"],
  ];
  for (const [texto, esperado] of validos) {
    test(`«${texto}» -> ${esperado}`, () => assert.equal(parsearImporte(texto).importe, esperado));
  }
  const invalidos: [string, RegExp][] = [
    ["80,000", /ambiguo/],
    ["$67,800", /ambiguo/],
    ["-5", /negativo/],
    ["80.000,505", /dos decimales/],
    ["CONSULTAR", /no es un importe/],
    ["1.23.4", /no es un importe/],
    ["80.000.5", /no es un importe/],
  ];
  for (const [texto, motivo] of invalidos) {
    test(`«${texto}» se rechaza`, () => {
      const resultado = parsearImporte(texto);
      assert.equal(resultado.importe, null);
      assert.match(resultado.error ?? "", motivo);
    });
  }

  test("precios de la API y texto para copiar", () => {
    assert.equal(normalizarPrecio("57000"), "57000.00");
    assert.equal(normalizarPrecio("57000.5"), "57000.50");
    assert.equal(normalizarPrecio(null), null);
    assert.equal(textoParaCopiar("57000.00"), "57000");
    assert.equal(textoParaCopiar("57000.50"), "57000.5");
  });
});

describe("Ediciones, cambios y la planilla que se envía", () => {
  test("vaciar una celda con precio no lo retira: es un error", () => {
    assert.deepEqual(evaluarEdicion("57000.00", ""), { tipo: "ERROR", mensaje: MENSAJE_RETIRAR });
    assert.deepEqual(evaluarEdicion(undefined, " "), { tipo: "SIN_CAMBIO" });
    assert.deepEqual(evaluarEdicion("57000.00", "57.000"), { tipo: "SIN_CAMBIO" });
    assert.deepEqual(evaluarEdicion("57000.00", "60000"), { tipo: "CAMBIO", nuevo: "60000.00" });
    assert.deepEqual(evaluarEdicion(undefined, "1.500,5"), { tipo: "CAMBIO", nuevo: "1500.50" });
  });

  test("cambios y errores; las celdas no editables se ignoran", () => {
    const { cambios, errores } = cambiosDeMatriz(filas, columnas, {
      [claveCelda("TR-010", "MOD-0003")]: "60.000",
      [claveCelda("TR-010", "MOD-0006")]: "71000",
      [claveCelda("TR-013", "MOD-0006")]: "",
      [claveCelda("TR-011", "MOD-0003")]: "999", // no compatible
      [claveCelda("TR-010", "MOD-0001")]: "999", // modelo de baja
      [claveCelda("TR-011", "MOD-0006")]: "80,000",
    });
    assert.deepEqual(cambios, [
      { tipo: "TR-010", modelo: "MOD-0003", anterior: "57000.00", nuevo: "60000.00" },
      { tipo: "TR-010", modelo: "MOD-0006", anterior: null, nuevo: "71000.00" },
    ]);
    assert.deepEqual(
      errores.map((e) => claveCelda(e.tipo, e.modelo)),
      ["TR-011/MOD-0006", "TR-013/MOD-0006"],
    );
  });

  test("la planilla: «Modelo» y los TR que cambian, celdas vacías sin efecto", () => {
    const texto = planillaDeCambios([
      { tipo: "TR-013", modelo: "MOD-0006", anterior: "108000.00", nuevo: "110000.00" },
      { tipo: "TR-010", modelo: "MOD-0003", anterior: "57000.00", nuevo: "60000.00" },
    ]);
    assert.equal(texto, "Modelo\tTR-010\tTR-013\nMOD-0003\t60000.00\t\nMOD-0006\t\t110000.00\n");
  });

  test("la consulta lleva el nombre de la auditoría y, al guardar, la huella", () => {
    const previa = new URLSearchParams(consultaMatriz("USR-001"));
    assert.equal(previa.get("usuario_id"), "USR-001");
    assert.equal(previa.get("nombre"), NOMBRE_GUARDADO);
    assert.equal(previa.get("huella"), null);
    assert.equal(new URLSearchParams(consultaMatriz("USR-001", "abc")).get("huella"), "abc");
    // «Importar precios» también la envía al aplicar.
    assert.equal(new URLSearchParams(consultaImportacion("USR-001", "lista.csv", "abc")).get("huella"), "abc");
    assert.equal(new URLSearchParams(consultaImportacion("USR-001", null)).get("huella"), null);
  });

  test("conflicto: la vista previa trae otro precio anterior que el que se vio", () => {
    const cambios = [
      { tipo: "TR-010", modelo: "MOD-0003", anterior: "57000.00", nuevo: "60000.00" },
      { tipo: "TR-010", modelo: "MOD-0006", anterior: null, nuevo: "71000.00" },
    ];
    const previsto = (modeloId: string, anterior: string | null) => ({
      celda: "B2",
      modelo_equipo_id: modeloId,
      modelo: modeloId,
      tipo_reparacion_id: "TR-010",
      tipo: "Cambio",
      anterior,
      nuevo: "1",
      estado: anterior ? ("CAMBIA" as const) : ("NUEVO" as const),
    });
    assert.deepEqual(
      conflictosDeVista({ cambios: [previsto("MOD-0003", "57000"), previsto("MOD-0006", null)] }, cambios),
      [],
    );
    assert.deepEqual(
      conflictosDeVista({ cambios: [previsto("MOD-0003", "58000.00"), previsto("MOD-0006", "70000")] }, cambios),
      [
        { tipo: "TR-010", modelo: "MOD-0003", esperado: "57000.00", actual: "58000.00" },
        { tipo: "TR-010", modelo: "MOD-0006", esperado: null, actual: "70000.00" },
      ],
    );
  });
});

describe("Copiar y pegar rangos", () => {
  test("el texto de Google Sheets: tabulaciones y saltos de línea de Windows", () => {
    assert.deepEqual(celdasDeTexto("1\t2\r\n3\t4\r\n"), [["1", "2"], ["3", "4"]]);
    assert.deepEqual(celdasDeTexto("5"), [["5"]]);
  });

  test("pegar desde la celda elegida, salteando las no editables", () => {
    // Filas MOD-0001 (baja), 0003, 0006, 0010; columnas TR-010, 011, 013.
    const resultado = pegarCeldas(
      celdasDeTexto("1\t2\n3\t4\n5\t6\n7\t8\n"),
      { desde: { fila: 1, columna: 0 }, hasta: { fila: 1, columna: 0 } },
      filas,
      columnas,
    );
    assert.deepEqual(resultado.ediciones, {
      "TR-010/MOD-0003": "1",
      "TR-010/MOD-0006": "3",
      "TR-011/MOD-0006": "4",
      "TR-010/MOD-0010": "5",
    });
    // TR-011 con MOD-0003 y MOD-0010: no compatibles; la última fila, fuera.
    assert.equal(resultado.omitidas, 2);
    assert.equal(resultado.fuera, 2);
  });

  test("un solo valor sobre un rango lo llena entero", () => {
    const resultado = pegarCeldas(
      [["100"]],
      { desde: { fila: 2, columna: 0 }, hasta: { fila: 1, columna: 2 } },
      filas,
      columnas,
    );
    assert.deepEqual(resultado.ediciones, {
      "TR-010/MOD-0003": "100",
      "TR-013/MOD-0003": "100",
      "TR-010/MOD-0006": "100",
      "TR-011/MOD-0006": "100",
      "TR-013/MOD-0006": "100",
    });
    assert.equal(resultado.omitidas, 1);
  });

  test("copiar el rango como texto con tabulaciones", () => {
    const texto = textoDeRango(
      { desde: { fila: 2, columna: 2 }, hasta: { fila: 1, columna: 0 } },
      filas,
      columnas,
      (columna, fila) => columna.precios[fila.id] ?? "",
    );
    assert.equal(texto, "57000.00\t\t\n\t\t108000");
  });
});

describe("Filtros", () => {
  test("por marca, modelo (nombre o código), Tipo y Variante", () => {
    assert.deepEqual(opcionesDeFiltro(filas, columnas), {
      marcas: ["Apple"],
      variantes: ["Apple", "Apple-express"],
      tipos: ["Cambio de batería", "Cambio de módulo"],
    });
    assert.deepEqual(
      filtrarFilas(filas, { ...FILTROS_VACIOS, modelo: "iphone 1" }).map((f) => f.id),
      ["MOD-0003", "MOD-0006", "MOD-0010"],
    );
    assert.deepEqual(filtrarFilas(filas, { ...FILTROS_VACIOS, modelo: "mod-0006" }).map((f) => f.id), ["MOD-0006"]);
    assert.deepEqual(
      filtrarColumnas(columnas, { ...FILTROS_VACIOS, variante: "Apple-express" }).map((c) => c.id),
      ["TR-011"],
    );
    assert.deepEqual(
      filtrarColumnas(columnas, { ...FILTROS_VACIOS, tipo: "Cambio de batería" }).map((c) => c.id),
      ["TR-010", "TR-011"],
    );
  });
});

describe("La sección «Precios»", () => {
  const usuario = (permisos: string[]) => ({
    rol: "TECNICO" as const,
    roles: ["TECNICO" as const],
    permisos,
    activo: true,
  });
  const ve = (permisos: string[]) => seccionesPermitidas(usuario(permisos)).some((s) => s.id === "precios");

  test("se ve con consultar Tipos y, además, consultar modelos o Gestionar precios", () => {
    assert.equal(ve(["TIPO_REPARACION_CONSULTAR", "MODELO_EQUIPO_CONSULTAR"]), true);
    assert.equal(ve(["TIPO_REPARACION_CONSULTAR", "PRECIOS_GESTIONAR"]), true);
  });

  test("no se ve con un solo permiso (sus consultas fallarían)", () => {
    assert.equal(ve(["PRECIOS_GESTIONAR"]), false);
    assert.equal(ve(["TIPO_REPARACION_CONSULTAR"]), false);
    assert.equal(ve(["MODELO_EQUIPO_CONSULTAR"]), false);
  });

  test("va antes de «Importar precios», que se conserva", () => {
    const ids = seccionesPermitidas(
      usuario(["TIPO_REPARACION_CONSULTAR", "MODELO_EQUIPO_CONSULTAR", "PRECIOS_GESTIONAR"]),
    ).map((s) => s.id);
    assert.ok(ids.indexOf("precios") < ids.indexOf("importar-precios"));
  });
});
