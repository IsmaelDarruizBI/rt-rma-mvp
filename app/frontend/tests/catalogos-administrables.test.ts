/**
 * Catálogos administrables por operación (VAL-11, DEC-AJ-22), sin React:
 *
 * - Cada catálogo con sus cinco permisos; las subsecciones se ven con
 *   alguno y ya no usan los `*_GESTIONAR` quitados.
 * - Eliminar: sin relaciones se confirma; con relaciones se explica y se
 *   ofrece desactivar.
 * - La matriz de permisos por catálogo: qué código es cada celda y que
 *   habilitar una acción habilita antes su Consultar (y lo que este
 *   requiera).
 * - El árbol de categorías y subcategorías.
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  CATALOGOS_ADMINISTRABLES,
  codigoPermiso,
  decidirEliminacion,
  esErrorConRelaciones,
  operacionDeCodigo,
  operacionesDeEdicion,
  operacionesPermitidas,
  permisosDeCatalogo,
  puedeGuardarEdicion,
  textoRelacion,
} from "../src/features/configuracion/catalogos.ts";
import {
  ROLES_MATRIZ,
  catalogoCambiado,
  celdaDe,
  planAlMarcar,
  planRestablecer,
  separarPermisos,
  textoDelPlan,
  type PermisoDeMatriz,
} from "../src/features/configuracion/matrizPermisos.ts";
import {
  SECCIONES_CONFIGURACION,
  definicionDe,
  seccionesPermitidas,
} from "../src/features/configuracion/secciones.ts";
import { alternarAbierta, arbolCategorias } from "../src/features/inventario/clasificacion.ts";
import type { RolUsuario } from "../src/types/api";

const usuario = (roles: RolUsuario[], permisos?: string[]) => ({
  rol: roles[0],
  roles,
  permisos,
  activo: true,
});

const QUITADOS = [
  "TIPO_REPARACION_GESTIONAR",
  "MESA_TIPOS_GESTIONAR",
  "INSUMO_GESTIONAR",
  "MODELO_EQUIPO_GESTIONAR",
  "PROVEEDOR_GESTIONAR",
];

describe("Permisos por operación de los catálogos", () => {
  test("cada catálogo tiene sus cinco códigos, con el segmento de su API", () => {
    assert.deepEqual(permisosDeCatalogo("MESA"), [
      "MESA_CONSULTAR",
      "MESA_CREAR",
      "MESA_EDITAR",
      "MESA_DESACTIVAR",
      "MESA_ELIMINAR",
    ]);
    assert.deepEqual(
      CATALOGOS_ADMINISTRABLES.map((c) => [c.prefijo, c.segmento]),
      [
        ["TIPO_REPARACION", "repair-types"],
        ["MESA", "stations"],
        ["INSUMO", "supplies"],
        ["CATEGORIA_INSUMO", "supply-categories"],
        ["MARCA", "supply-manufacturers"],
        ["MODELO_EQUIPO", "device-models"],
        ["PROVEEDOR", "suppliers"],
      ],
    );
    assert.deepEqual(operacionDeCodigo("MARCA_ELIMINAR")?.operacion, "ELIMINAR");
    assert.equal(operacionDeCodigo("PRECIOS_GESTIONAR"), null);
  });

  test("las operaciones permitidas salen de la lista de permisos del usuario", () => {
    const recepcion = usuario(["RECEPCION"], ["MESA_CONSULTAR", "MESA_CREAR"]);
    assert.deepEqual(operacionesPermitidas(recepcion, "MESA"), {
      consultar: true,
      crear: true,
      editar: false,
      desactivar: false,
      eliminar: false,
    });
    assert.equal(operacionesPermitidas(recepcion, "INSUMO").consultar, false);
  });

  test("con una API anterior (sin permisos) deciden los roles predeterminados", () => {
    const recepcion = usuario(["RECEPCION"]);
    assert.deepEqual(operacionesPermitidas(recepcion, "TIPO_REPARACION"), {
      consultar: true,
      crear: true,
      editar: false,
      desactivar: false,
      eliminar: false,
    });
    assert.equal(operacionesPermitidas(recepcion, "MARCA").consultar, false);
    assert.equal(operacionesPermitidas(usuario(["ADMINISTRADOR"]), "PROVEEDOR").eliminar, true);
  });

  test("editar los datos pide editar; la vigencia, desactivar; las dos, los dos", () => {
    assert.deepEqual(operacionesDeEdicion({ datos: true, vigencia: false }), ["EDITAR"]);
    assert.deepEqual(operacionesDeEdicion({ datos: false, vigencia: true }), ["DESACTIVAR"]);
    assert.deepEqual(operacionesDeEdicion({ datos: true, vigencia: true }), ["EDITAR", "DESACTIVAR"]);
    const soloDesactiva = operacionesPermitidas(usuario(["COORDINADOR_RMA"], ["MESA_DESACTIVAR"]), "MESA");
    assert.equal(puedeGuardarEdicion(soloDesactiva, { datos: false, vigencia: true }), true);
    assert.equal(puedeGuardarEdicion(soloDesactiva, { datos: true, vigencia: true }), false);
  });
});

describe("Subsecciones de Configuración (VAL-11)", () => {
  test("ninguna usa los permisos quitados", () => {
    const usados = SECCIONES_CONFIGURACION.flatMap((s) => s.permisos);
    for (const codigo of QUITADOS) assert.equal(usados.includes(codigo), false, codigo);
  });

  test("cada catálogo se ve con cualquiera de sus cinco permisos", () => {
    const secciones = {
      "tipos-reparacion": "TIPO_REPARACION",
      mesas: "MESA",
      insumos: "INSUMO",
      "categorias-insumo": "CATEGORIA_INSUMO",
      "fabricantes-repuesto": "MARCA",
      "modelos-equipo": "MODELO_EQUIPO",
      proveedores: "PROVEEDOR",
    } as const;
    for (const [seccion, prefijo] of Object.entries(secciones)) {
      assert.deepEqual(
        [...definicionDe(seccion as keyof typeof secciones).permisos],
        permisosDeCatalogo(prefijo),
        seccion,
      );
      for (const codigo of permisosDeCatalogo(prefijo)) {
        assert.deepEqual(
          seccionesPermitidas(usuario(["TECNICO"], [codigo])).map((s) => s.id),
          [seccion],
          codigo,
        );
      }
    }
  });

  test("«Fabricantes de repuestos» se llama Marcas; la ruta no cambia", () => {
    assert.equal(definicionDe("fabricantes-repuesto").titulo, "Marcas");
  });
});

describe("Eliminar sin relaciones; con relaciones, desactivar", () => {
  test("sin relaciones se confirma la eliminación definitiva", () => {
    const decision = decidirEliminacion([], { nombre: "Mesa 9", activo: true, puedeDesactivar: true });
    assert.equal(decision.tipo, "confirmar");
    assert.match(decision.mensaje, /Se elimina definitivamente «Mesa 9»/);
  });

  test("una relación en cero no impide", () => {
    const decision = decidirEliminacion([{ tabla: "toma", etiqueta: "tomas", cantidad: 0 }], {
      nombre: "Mesa 9",
      activo: true,
      puedeDesactivar: false,
    });
    assert.equal(decision.tipo, "confirmar");
  });

  test("con relaciones se dice cuáles y se ofrece desactivar si se puede", () => {
    const relaciones = [
      { tabla: "detalle", etiqueta: "trabajos de Órdenes", cantidad: 3 },
      { tabla: "insumo", etiqueta: "insumos", cantidad: 1 },
    ];
    const decision = decidirEliminacion(relaciones, {
      nombre: "Baterías",
      activo: true,
      puedeDesactivar: true,
    });
    assert.equal(decision.tipo, "impedido");
    if (decision.tipo !== "impedido") return;
    assert.deepEqual(decision.motivos, ["3 trabajos de Órdenes", "1 insumos"]);
    assert.equal(decision.ofrecerDesactivar, true);
    assert.match(decision.mensaje, /Desactivalo/);

    const sinPermiso = decidirEliminacion(relaciones, { nombre: "Baterías", activo: true, puedeDesactivar: false });
    assert.equal(sinPermiso.tipo === "impedido" && sinPermiso.ofrecerDesactivar, false);
    const yaDeBaja = decidirEliminacion(relaciones, { nombre: "Baterías", activo: false, puedeDesactivar: true });
    assert.equal(yaDeBaja.tipo === "impedido" && yaDeBaja.ofrecerDesactivar, false);
    assert.match(yaDeBaja.mensaje, /Ya está desactivado/);
  });

  test("el 409 CATALOGO_CON_RELACIONES se reconoce por su código", () => {
    assert.equal(esErrorConRelaciones({ codigo: "CATALOGO_CON_RELACIONES" }), true);
    assert.equal(esErrorConRelaciones({ codigo: "ERROR" }), false);
    assert.equal(esErrorConRelaciones(new Error("x")), false);
    assert.equal(esErrorConRelaciones(null), false);
    assert.equal(textoRelacion({ tabla: "lote", etiqueta: "lotes de stock", cantidad: 2 }), "2 lotes de stock");
  });
});

// --- Matriz de permisos ------------------------------------------------------

const permiso = (
  codigo: string,
  vigentes: RolUsuario[],
  extra: Partial<PermisoDeMatriz> = {},
): PermisoDeMatriz => ({
  codigo,
  descripcion: codigo,
  configurable: true,
  vigentes,
  predeterminados: vigentes,
  ...extra,
});

const TODOS: PermisoDeMatriz[] = [
  permiso("INVENTARIO_CONSULTAR", ["COORDINADOR_RMA", "ADMINISTRADOR"]),
  permiso("INSUMO_CONSULTAR", ["ADMINISTRADOR"], { requiere: ["INVENTARIO_CONSULTAR"] }),
  permiso("INSUMO_CREAR", ["ADMINISTRADOR"], { requiere: ["INSUMO_CONSULTAR"] }),
  permiso("INSUMO_EDITAR", ["ADMINISTRADOR"], { requiere: ["INSUMO_CONSULTAR"] }),
  permiso("INSUMO_DESACTIVAR", ["ADMINISTRADOR"], { requiere: ["INSUMO_CONSULTAR"] }),
  permiso("INSUMO_ELIMINAR", ["ADMINISTRADOR"], { requiere: ["INSUMO_CONSULTAR"] }),
  permiso("MESA_CONSULTAR", ["RECEPCION", "ADMINISTRADOR"]),
  permiso("MESA_CREAR", ["RECEPCION", "ADMINISTRADOR"], { requiere: ["MESA_CONSULTAR"] }),
  permiso("ROLES_ADMINISTRAR", ["ADMINISTRADOR"], { configurable: false }),
];

describe("Matriz de permisos por catálogo", () => {
  test("separa los catálogos (para la matriz) de los demás permisos", () => {
    const { catalogos, otros } = separarPermisos(TODOS);
    assert.deepEqual(
      catalogos.map((c) => c.catalogo.prefijo),
      ["MESA", "INSUMO"],
    );
    assert.deepEqual(Object.keys(catalogos[1].permisos), [
      "CONSULTAR",
      "CREAR",
      "EDITAR",
      "DESACTIVAR",
      "ELIMINAR",
    ]);
    assert.deepEqual(
      otros.map((p) => p.codigo),
      ["INVENTARIO_CONSULTAR", "ROLES_ADMINISTRAR"],
    );
  });

  test("cada celda (catálogo, rol, operación) es un código", () => {
    const insumos = CATALOGOS_ADMINISTRABLES.find((c) => c.prefijo === "INSUMO")!;
    assert.deepEqual(celdaDe(TODOS, insumos, "ADMINISTRADOR", "EDITAR"), {
      codigo: "INSUMO_EDITAR",
      marcada: true,
      fija: false,
    });
    assert.equal(celdaDe(TODOS, insumos, "RECEPCION", "CREAR").marcada, false);
    const marcas = CATALOGOS_ADMINISTRABLES.find((c) => c.prefijo === "MARCA")!;
    assert.equal(celdaDe(TODOS, marcas, "ADMINISTRADOR", "CREAR").codigo, null);
    assert.equal(codigoPermiso("MARCA", "CREAR"), "MARCA_CREAR");
    assert.deepEqual(ROLES_MATRIZ, ["RECEPCION", "TECNICO", "COORDINADOR_RMA", "ADMINISTRADOR"]);
  });

  test("habilitar una acción habilita antes su Consultar, y lo que este requiera", () => {
    const plan = planAlMarcar(TODOS, "INSUMO_CREAR", "RECEPCION", true);
    assert.ok("guardar" in plan);
    if (!("guardar" in plan)) return;
    assert.deepEqual(
      plan.guardar.map((p) => [p.codigo, p.roles]),
      [
        ["INVENTARIO_CONSULTAR", ["ADMINISTRADOR", "COORDINADOR_RMA", "RECEPCION"]],
        ["INSUMO_CONSULTAR", ["ADMINISTRADOR", "RECEPCION"]],
        ["INSUMO_CREAR", ["ADMINISTRADOR", "RECEPCION"]],
      ],
    );
    assert.match(textoDelPlan(plan.guardar, "RECEPCION", true), /También se habilitó/);
  });

  test("sin el Consultar se agrega; si el rol ya lo tiene, solo la acción", () => {
    const plan = planAlMarcar(TODOS, "MESA_CREAR", "TECNICO", true);
    assert.ok("guardar" in plan);
    if (!("guardar" in plan)) return;
    assert.deepEqual(
      plan.guardar.map((p) => p.codigo),
      ["MESA_CONSULTAR", "MESA_CREAR"],
    );
    const yaEsta = planAlMarcar(TODOS, "MESA_CREAR", "RECEPCION", true);
    assert.deepEqual(yaEsta, { guardar: [] });
    const coordinacion = planAlMarcar(TODOS, "INSUMO_CONSULTAR", "COORDINADOR_RMA", true);
    assert.ok("guardar" in coordinacion);
    if ("guardar" in coordinacion) assert.deepEqual(coordinacion.guardar.map((p) => p.codigo), ["INSUMO_CONSULTAR"]);
  });

  test("quitar el Consultar se impide si una acción del rol lo requiere", () => {
    const plan = planAlMarcar(TODOS, "MESA_CONSULTAR", "RECEPCION", false);
    assert.ok("impedido" in plan);
    if ("impedido" in plan) assert.match(plan.impedido, /Primero quitá Recepción de: MESA_CREAR/);
    const accion = planAlMarcar(TODOS, "MESA_CREAR", "RECEPCION", false);
    assert.deepEqual(accion, {
      guardar: [{ codigo: "MESA_CREAR", descripcion: "MESA_CREAR", roles: ["ADMINISTRADOR"] }],
    });
  });

  test("un permiso no queda sin roles y uno fijo no se configura", () => {
    assert.ok("impedido" in planAlMarcar(TODOS, "INSUMO_ELIMINAR", "ADMINISTRADOR", false));
    assert.ok("impedido" in planAlMarcar(TODOS, "ROLES_ADMINISTRAR", "RECEPCION", true));
  });

  test("restablecer agrega primero (Consultar antes) y quita después (Consultar al final)", () => {
    const cambiados: PermisoDeMatriz[] = [
      permiso("MESA_CONSULTAR", ["ADMINISTRADOR", "TECNICO"], {
        predeterminados: ["RECEPCION", "ADMINISTRADOR"],
      }),
      permiso("MESA_CREAR", ["ADMINISTRADOR", "TECNICO"], {
        predeterminados: ["RECEPCION", "ADMINISTRADOR"],
        requiere: ["MESA_CONSULTAR"],
      }),
      permiso("MESA_ELIMINAR", ["ADMINISTRADOR"], { requiere: ["MESA_CONSULTAR"] }),
    ];
    assert.equal(catalogoCambiado(cambiados), true);
    assert.equal(catalogoCambiado([cambiados[2]]), false);
    assert.deepEqual(
      planRestablecer(cambiados).map((p) => [p.codigo, p.roles]),
      [
        ["MESA_CONSULTAR", ["ADMINISTRADOR", "RECEPCION", "TECNICO"]],
        ["MESA_CREAR", ["ADMINISTRADOR", "RECEPCION", "TECNICO"]],
        ["MESA_CREAR", ["ADMINISTRADOR", "RECEPCION"]],
        ["MESA_CONSULTAR", ["ADMINISTRADOR", "RECEPCION"]],
      ],
    );
  });
});

// --- Categorías y subcategorías --------------------------------------------------

describe("Árbol de categorías", () => {
  const categorias = [
    { id: "CAT-001", nombre: "Baterías", padre_id: null, activo: true },
    { id: "CAT-002", nombre: "Módulos", padre_id: null, activo: false },
    { id: "CAT-003", nombre: "OLED", padre_id: "CAT-002", activo: true },
    { id: "CAT-004", nombre: "Incell", padre_id: "CAT-002", activo: true },
    { id: "CAT-005", nombre: "Huérfana", padre_id: "CAT-999", activo: true },
  ];

  test("cada categoría con sus subcategorías, sin cambiar códigos", () => {
    const arbol = arbolCategorias(categorias);
    assert.deepEqual(
      arbol.map((n) => [n.categoria.id, n.subcategorias.map((s) => s.id)]),
      [
        ["CAT-001", []],
        ["CAT-002", ["CAT-003", "CAT-004"]],
        // Una subcategoría sin su padre en la lista no se pierde.
        ["CAT-005", []],
      ],
    );
    assert.deepEqual(arbolCategorias([]), []);
  });

  test("abrir y cerrar una categoría", () => {
    const abiertas = alternarAbierta(new Set(), "CAT-002");
    assert.deepEqual([...abiertas], ["CAT-002"]);
    assert.deepEqual([...alternarAbierta(abiertas, "CAT-002")], []);
  });
});
