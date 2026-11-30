/**
 * Catálogo de productos v2 (DEC-AJ-51 a 54): la tabla de Productos y su
 * formulario. Se ejecuta con `npm test` (node --test, sin dependencias).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import type { ClasificacionInsumos } from "../src/features/inventario/clasificacion.ts";
import {
  PRODUCTO_NUEVO,
  type Producto,
  avisoCambioDeClase,
  categoriasDeClase,
  conClase,
  cuerpoProducto,
  datosDeProducto,
  filtrarProductos,
  problemaDelProducto,
} from "../src/features/configuracion/catalogoProductos.ts";

const CLASIFICACION: ClasificacionInsumos = {
  categorias: [
    { id: "CAT-001", nombre: "Baterías", padre_id: null, activo: true },
    { id: "CAT-002", nombre: "Adhesivos", padre_id: null, activo: true, clase: "INSUMO" },
    { id: "CAT-003", nombre: "Soldadura", padre_id: null, activo: true, clase: "HERRAMIENTA" },
    { id: "CAT-004", nombre: "Flux", padre_id: "CAT-002", activo: true, clase: "INSUMO" },
  ],
  fabricantes: [{ id: "FAB-001", nombre: "Ampsentrix", activo: true }],
  modelos: [{ id: "MOD-0001", marca: "Apple", nombre: "iPhone 12", activo: true }],
};

function producto(datos: Partial<Producto>): Producto {
  return {
    id: "INS-001",
    codigo: "INS-001",
    nombre: "Batería iPhone 12",
    clase: "REPUESTO",
    categoria_id: "CAT-001",
    fabricante_id: null,
    variante: null,
    codigo_fabricante: null,
    unidad: "unidad",
    marca_equipo: "Apple",
    modelos_compatibles: ["MOD-0001"],
    modelos_pendientes: [],
    activo: true,
    heredado: false,
    stock_fisico: "2",
    stock_minimo: null,
    control: "SIN_LOTE",
    precio: "1000",
    ...datos,
  };
}

test("cada Clase ofrece solo sus categorías (y subcategorías)", () => {
  assert.deepEqual(
    categoriasDeClase(CLASIFICACION, "INSUMO").map((o) => o.id),
    ["CAT-002", "CAT-004"],
  );
  // Las categorías anteriores (sin clase) son de Repuestos.
  assert.deepEqual(
    categoriasDeClase(CLASIFICACION, "REPUESTO").map((o) => o.id),
    ["CAT-001"],
  );
});

test("cambiar la Clase en el formulario limpia lo que no corresponde", () => {
  const repuesto = datosDeProducto(producto({}));
  const insumo = conClase(repuesto, "INSUMO", CLASIFICACION);
  assert.equal(insumo.categoria_id, "");
  assert.equal(insumo.marca_equipo, "");
  assert.deepEqual(insumo.modelos_compatibles, []);
  assert.equal(conClase(repuesto, "REPUESTO", CLASIFICACION).categoria_id, "CAT-001");
});

test("el formulario exige nombre y una categoría de su Clase", () => {
  assert.match(problemaDelProducto(PRODUCTO_NUEVO, CLASIFICACION) ?? "", /nombre/);
  const sinCategoria = { ...PRODUCTO_NUEVO, nombre: "Adhesivo", clase: "INSUMO" as const };
  assert.match(problemaDelProducto(sinCategoria, CLASIFICACION) ?? "", /categoría de Insumo/);
  assert.match(
    problemaDelProducto({ ...sinCategoria, categoria_id: "CAT-001" }, CLASIFICACION) ?? "",
    /no es de Insumo/,
  );
  assert.equal(problemaDelProducto({ ...sinCategoria, categoria_id: "CAT-004" }, CLASIFICACION), null);
  assert.match(
    problemaDelProducto(
      { ...datosDeProducto(producto({})), modelos_pendientes: ["MOD-0001"] },
      CLASIFICACION,
    ) ?? "",
    /aprobado o pendiente/,
  );
});

test("el cuerpo manda la Clase y conserva precio y mínimo si no cambian", () => {
  const anterior = producto({});
  const datos = datosDeProducto(anterior);
  const cuerpo = cuerpoProducto(datos, "ADMIN-001", anterior, true);
  assert.equal(cuerpo.clase, "REPUESTO");
  assert.equal(cuerpo.caracteristicas, null);
  assert.ok(!("precio" in cuerpo));
  assert.ok(!("stock_minimo" in cuerpo));
  const otroPrecio = cuerpoProducto({ ...datos, precio: "1200" }, "ADMIN-001", anterior, true);
  assert.equal(otroPrecio.precio, "1200");
  // Sin permiso de precios, el precio no viaja.
  assert.ok(!("precio" in cuerpoProducto({ ...datos, precio: "1200" }, "RECEP-001", anterior, false)));
  // Un Insumo no manda marca del equipo ni modelos.
  const insumo = cuerpoProducto(conClase(datos, "INSUMO", CLASIFICACION), "ADMIN-001", anterior, true);
  assert.equal(insumo.marca_equipo, null);
  assert.deepEqual(insumo.modelos_compatibles, []);
});

test("el aviso del cambio de Clase dice qué pasa con las piezas", () => {
  const anterior = producto({});
  assert.equal(avisoCambioDeClase(anterior, datosDeProducto(anterior)), null);
  const aviso = avisoCambioDeClase(anterior, conClase(datosDeProducto(anterior), "INSUMO", CLASIFICACION));
  assert.match(aviso ?? "", /conserva su código/);
  assert.match(aviso ?? "", /trabajo en ejecución/);
  const deInsumo = producto({ clase: "INSUMO", categoria_id: "CAT-002", marca_equipo: null, modelos_compatibles: [] });
  assert.doesNotMatch(
    avisoCambioDeClase(deInsumo, conClase(datosDeProducto(deInsumo), "HERRAMIENTA", CLASIFICACION)) ?? "",
    /ejecución/,
  );
});

test("la tabla filtra por Clase, Categoría, Marca, Modelo y texto", () => {
  const productos = [
    producto({}),
    producto({
      id: "INS-002",
      codigo: "INS-002",
      nombre: "Adhesivo B-7000",
      clase: "INSUMO",
      categoria_id: "CAT-004",
      marca_equipo: null,
      modelos_compatibles: [],
      fabricante_id: "FAB-001",
    }),
  ];
  const ids = (filtro: Parameters<typeof filtrarProductos>[1]) =>
    filtrarProductos(productos, filtro, CLASIFICACION).map((p) => p.id);
  assert.deepEqual(ids({ clase: "INSUMO" }), ["INS-002"]);
  assert.deepEqual(ids({ categoria: "CAT-002" }), ["INS-002"]); // incluye su subcategoría
  assert.deepEqual(ids({ fabricante: "FAB-001" }), ["INS-002"]);
  assert.deepEqual(ids({ modelo: "MOD-0001" }), ["INS-001"]);
  assert.deepEqual(ids({ marcaEquipo: "apple" }), ["INS-001"]);
  assert.deepEqual(ids({ texto: "b 7000" }), []);
  assert.deepEqual(ids({ texto: "b-7000" }), ["INS-002"]);
  assert.deepEqual(ids({ texto: "bateria" }), ["INS-001"]);
});
