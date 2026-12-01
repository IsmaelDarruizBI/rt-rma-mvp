/**
 * DEC-AJ-31 a 34: «+ Trabajo» ofrece solo los trabajos compatibles con el
 * equipo, agrupados por Tipo con sus variantes, y Configuración › Tipos de
 * reparación muestra cada Tipo con sus variantes, modelos y precio.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  avisoDeCompatibilidad,
  esCompatible,
  gruposDeTipos,
  nombreCompletoDeTipo,
  SIN_CLASIFICAR,
  textoOpcionDeTipo,
  tiposParaElEquipo,
} from "../src/features/ordenes-reparacion/compatibilidad.ts";
import {
  cambiosDeCompatibilidad,
  compatibilidadesDe,
  filasDelCatalogo,
  filtrarFilas,
  modelosDeLaVariante,
  precioDeVariante,
  SIN_FILTRO,
  tiposDeMesaCon,
  variantesParaAgregar,
} from "../src/features/configuracion/catalogoReparaciones.ts";
import type {
  ClaseReparacion,
  CompatibilidadReparacion,
  TipoReparacion,
  VarianteReparacion,
} from "../src/types/api.ts";

const IPHONE_13 = "MOD-0010";
const IPHONE_16E = "MOD-0023";

function tipo(datos: Partial<TipoReparacion>): TipoReparacion {
  return {
    id: "TR-001",
    nombre: "Cambio de batería",
    precio: "0",
    puntaje: 0,
    garantia_dias: 90,
    activo: true,
    precio_por_modelo: true,
    precios_modelo: {},
    ...datos,
  };
}

const bateriaApple = tipo({
  id: "TR-010",
  nombre: "Cambio de batería · Apple",
  clase_id: "CR-001",
  clase_nombre: "Cambio de batería",
  variante_id: "APPLE",
  variante_nombre: "Apple",
  alcance_marca: "APPLE",
  modelos_compatibles: [IPHONE_13],
  precios_modelo: { [IPHONE_13]: "45000" },
});
const bateriaExpress = tipo({
  ...bateriaApple,
  id: "TR-011",
  nombre: "Cambio de batería · Apple-express",
  variante_id: "APPLE_EXPRESS",
  variante_nombre: "Apple-express",
  modelos_compatibles: [IPHONE_13, IPHONE_16E],
  precios_modelo: {},
});
const bateriaMultimarca = tipo({
  ...bateriaApple,
  id: "TR-012",
  nombre: "Cambio de batería · Multimarca",
  variante_id: "MULTIMARCA",
  variante_nombre: "Multimarca",
  alcance_marca: "OTRAS_MARCAS",
  modelos_compatibles: [],
  precios_modelo: {},
});
const moduloApple = tipo({
  ...bateriaApple,
  id: "TR-013",
  nombre: "Cambio de módulo · Apple",
  clase_id: "CR-002",
  clase_nombre: "Cambio de módulo",
});
const anterior = tipo({ id: "TR-001", nombre: "Diagnóstico", precio_por_modelo: false });
const todos = [moduloApple, bateriaApple, bateriaExpress, bateriaMultimarca, anterior];

describe("«+ Trabajo»: solo los compatibles con el equipo", () => {
  test("con modelo identificado, solo sus compatibilidades", () => {
    const iphone13 = { marca: "Apple", modelo_tecnico_id: IPHONE_13 };
    assert.deepEqual(
      tiposParaElEquipo(todos, iphone13).map((t) => t.id),
      ["TR-013", "TR-010", "TR-011", "TR-001"],
    );
    const iphone16e = { marca: "Apple", modelo_tecnico_id: IPHONE_16E };
    assert.deepEqual(
      tiposParaElEquipo(todos, iphone16e).map((t) => t.id),
      ["TR-011", "TR-001"],
    );
  });

  test("sin modelo identificado: según la marca de la variante", () => {
    const samsung = { marca: "Samsung", modelo_tecnico_id: null };
    assert.ok(esCompatible(bateriaMultimarca, samsung));
    assert.ok(!esCompatible(bateriaApple, samsung));
    assert.match(avisoDeCompatibilidad(samsung, todos, []) ?? "", /sin verificar la compatibilidad/);
  });

  test("un tipo sin clasificar, inactivo o de un Tipo desactivado", () => {
    const equipo = { marca: "Apple", modelo_tecnico_id: "MOD-9999" };
    assert.ok(esCompatible(anterior, equipo));
    assert.deepEqual(
      tiposParaElEquipo(
        [tipo({ ...bateriaApple, activo: false }), tipo({ ...bateriaApple, clase_activa: false })],
        { marca: "Apple", modelo_tecnico_id: IPHONE_13 },
      ),
      [],
    );
    assert.match(
      avisoDeCompatibilidad(equipo, todos, [anterior]) ?? "",
      /No hay trabajos del catálogo compatibles/,
    );
    // Sin Tipos clasificados no hay aviso (como antes).
    assert.equal(avisoDeCompatibilidad(equipo, [anterior], [anterior]), null);
  });

  test("agrupa por Tipo con sus variantes; los anteriores al final", () => {
    const grupos = gruposDeTipos([anterior, moduloApple, bateriaApple, bateriaExpress]);
    assert.deepEqual(
      grupos.map((g) => [g.etiqueta, g.tipos.map((t) => t.id)]),
      [
        ["Cambio de batería", ["TR-010", "TR-011"]],
        ["Cambio de módulo", ["TR-013"]],
        [SIN_CLASIFICAR, ["TR-001"]],
      ],
    );
  });
});

describe("P-35: cada opción dice el Tipo completo", () => {
  test("Tipo y Variante del catálogo; sin clasificar, su nombre", () => {
    assert.equal(nombreCompletoDeTipo(bateriaApple), "Cambio de batería — Apple");
    assert.equal(nombreCompletoDeTipo(bateriaExpress), "Cambio de batería — Apple-express");
    assert.equal(nombreCompletoDeTipo(moduloApple), "Cambio de módulo — Apple");
    assert.equal(nombreCompletoDeTipo(anterior), "Diagnóstico");
    // Sin texto fijo: un cambio de nombre en el catálogo se ve igual.
    assert.equal(
      nombreCompletoDeTipo(tipo({ ...bateriaApple, clase_nombre: "Reemplazo de batería" })),
      "Reemplazo de batería — Apple",
    );
    // Sin los nombres del catálogo, el nombre del Tipo (no queda vacío).
    assert.equal(
      nombreCompletoDeTipo(tipo({ ...bateriaApple, clase_nombre: null })),
      "Cambio de batería · Apple",
    );
  });

  test("Tipo — Variante — precio o su estado", () => {
    const pesos = (x: string) => `$ ${x}`;
    assert.equal(
      textoOpcionDeTipo(bateriaApple, IPHONE_13, pesos),
      "Cambio de batería — Apple — $ 45000",
    );
    assert.equal(
      textoOpcionDeTipo(bateriaApple, IPHONE_16E, pesos),
      "Cambio de batería — Apple — Sin precio para este modelo",
    );
    assert.equal(
      textoOpcionDeTipo(bateriaExpress, IPHONE_13),
      "Cambio de batería — Apple-express — Sin precio para este modelo",
    );
  });

  test("en un grupo, las variantes de Tipos distintos se distinguen", () => {
    const textos = gruposDeTipos([bateriaApple, moduloApple]).flatMap((g) =>
      g.tipos.map((t) => textoOpcionDeTipo(t, IPHONE_16E)),
    );
    assert.equal(new Set(textos).size, 2);
    assert.ok(textos.every((t) => !t.startsWith("Apple")));
  });
});

const variantes: VarianteReparacion[] = [
  { id: "APPLE", nombre: "Apple", alcance_marca: "APPLE", posicion: 1, activo: true },
  { id: "APPLE_EXPRESS", nombre: "Apple-express", alcance_marca: "APPLE", posicion: 2, activo: true },
  { id: "MULTIMARCA", nombre: "Multimarca", alcance_marca: "OTRAS_MARCAS", posicion: 3, activo: true },
];
const clases: ClaseReparacion[] = [
  { id: "CR-001", nombre: "Cambio de batería", descripcion: null, activo: true },
  { id: "CR-002", nombre: "Cambio de módulo", descripcion: null, activo: true },
  { id: "CR-004", nombre: "Cámara principal", descripcion: null, activo: false },
];

describe("Configuración › Tipos de reparación", () => {
  const filas = filasDelCatalogo(clases, todos, variantes);

  test("una fila por Tipo con sus variantes, modelos y precio", () => {
    const [bateria, modulo, camara] = filas;
    assert.deepEqual(
      bateria.variantes.map((v) => v.nombre),
      ["Apple", "Apple-express", "Multimarca"],
    );
    assert.equal(bateria.modelosCompatibles, 2);
    assert.equal(bateria.precio, "PARCIAL");
    assert.equal(modulo.precio, "CONFIGURADO");
    assert.equal(camara.precio, "SIN_VARIANTES");
    assert.deepEqual(precioDeVariante(bateriaExpress), {
      estado: "PENDIENTE",
      conPrecio: 0,
      compatibles: 2,
    });
  });

  test("búsqueda sin acentos y filtros", () => {
    const nombres = (f: typeof filas) => f.map((x) => x.clase.id);
    assert.deepEqual(nombres(filtrarFilas(filas, { ...SIN_FILTRO, texto: "camara" })), ["CR-004"]);
    assert.deepEqual(nombres(filtrarFilas(filas, { ...SIN_FILTRO, texto: "cr-002" })), ["CR-002"]);
    assert.deepEqual(
      nombres(filtrarFilas(filas, { ...SIN_FILTRO, variante: "APPLE_EXPRESS" })),
      ["CR-001"],
    );
    assert.deepEqual(nombres(filtrarFilas(filas, { ...SIN_FILTRO, estado: "NO_VIGENTES" })), ["CR-004"]);
    assert.deepEqual(nombres(filtrarFilas(filas, { ...SIN_FILTRO, precio: "CONFIGURADO" })), ["CR-002"]);
  });

  test("variantes para agregar y modelos según la marca", () => {
    assert.deepEqual(
      variantesParaAgregar(filas[1], variantes).map((v) => v.id),
      ["APPLE_EXPRESS", "MULTIMARCA"],
    );
    const modelos = [
      { id: IPHONE_13, marca: "Apple" },
      { id: "MOD-0040", marca: "Samsung" },
    ];
    assert.deepEqual(modelosDeLaVariante(modelos, "APPLE").map((m) => m.id), [IPHONE_13]);
    assert.deepEqual(modelosDeLaVariante(modelos, "OTRAS_MARCAS").map((m) => m.id), ["MOD-0040"]);
  });

  test("solo se envían los cambios de compatibilidad", () => {
    const compat: CompatibilidadReparacion[] = [
      { tipo_reparacion_id: "TR-010", modelo_equipo_id: IPHONE_13, activo: true, origen: "GENERADA_APPLE" },
      { tipo_reparacion_id: "TR-010", modelo_equipo_id: "MOD-0001", activo: false, origen: "GENERADA_APPLE" },
      { tipo_reparacion_id: "TR-011", modelo_equipo_id: IPHONE_13, activo: true, origen: "MANUAL" },
    ];
    const actuales = compatibilidadesDe("TR-010", compat);
    assert.deepEqual(Object.keys(actuales).sort(), ["MOD-0001", IPHONE_13]);
    assert.deepEqual(
      cambiosDeCompatibilidad(actuales, {
        [IPHONE_13]: true, // sin cambio
        "MOD-0001": true, // se vuelve a incluir
        "MOD-0002": true, // nuevo
        "MOD-0003": false, // nunca estuvo: nada
      }),
      [
        { modelo_equipo_id: "MOD-0001", activo: true },
        { modelo_equipo_id: "MOD-0002", activo: true },
      ],
    );
    assert.deepEqual(cambiosDeCompatibilidad(actuales, { [IPHONE_13]: false }), [
      { modelo_equipo_id: IPHONE_13, activo: false },
    ]);
  });

  test("habilitar o quitar un Tipo + Variante de una Mesa", () => {
    assert.deepEqual(tiposDeMesaCon(["TR-001"], "TR-010", true), ["TR-001", "TR-010"]);
    assert.deepEqual(tiposDeMesaCon(["TR-001", "TR-010"], "TR-010", false), ["TR-001"]);
  });
});
