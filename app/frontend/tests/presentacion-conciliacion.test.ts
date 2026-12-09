/** P-40: cómo se presenta una conciliación. Datos ficticios. */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import type { Indicadores, LineaConciliacion } from "../src/api/conciliaciones.ts";
import { conteosPorVista, filtrarLineas } from "../src/features/inventario/conciliacion.ts";
import {
  agruparPorMotivo,
  ajusteDe,
  consolidarLineas,
  contarPendientes,
  estadoGeneral,
  excepcionesSinLinea,
  indicadoresAnaliticos,
  mensajeDelMotivo,
  productosEnCero,
  sinDiferenciasTotales,
  stockResultante,
  textoAjuste,
  textoBotonAplicar,
  textoContado,
  textoEnCero,
  textoIdentidades,
} from "../src/features/inventario/presentacionConciliacion.ts";

function linea(datos: Partial<LineaConciliacion>): LineaConciliacion {
  return {
    numero: 1,
    estado: "SIN_DIFERENCIA",
    presente_en_archivo: true,
    fila_archivo: 1,
    sku_archivo: "SKU",
    nombre_archivo: "Nombre",
    categoria_archivo: "CAT",
    producto_id: "INS-001",
    producto_codigo: "SKU",
    producto_nombre: "Batería",
    clase: "REPUESTO",
    categoria: "Baterías",
    subcategoria: null,
    marca_fabricante: "ACME",
    activo: true,
    control: "SIN_LOTE",
    creado_despues_del_corte: false,
    contada: "5",
    teorico_al_corte: "5",
    diferencia: "0",
    diferencia_porcentual: "0",
    movimientos_posteriores: "0",
    fisico_antes: "5",
    reservado: "0",
    disponible_antes: "5",
    fisico_despues: "5",
    cero_por_ausencia: false,
    cero_explicito: false,
    exclusion_sku: null,
    exclusion_motivo: null,
    excepciones: [],
    ...datos,
  };
}

let n = 100;
const fila = (sku: string, contada: string, excepciones: string[]): LineaConciliacion =>
  linea({
    numero: n++,
    estado: "EXCEPCION",
    producto_id: null,
    producto_codigo: null,
    sku_archivo: sku,
    contada,
    excepciones,
    motivos: excepciones.map((c) => `${c} de ${sku}`),
  });
const productoExcepcion = (codigo: string, excepciones: string[], mas: Partial<LineaConciliacion> = {}) =>
  linea({
    numero: n++,
    estado: "EXCEPCION",
    producto_id: `P-${codigo}`,
    producto_codigo: codigo,
    fisico_antes: "7",
    fisico_despues: null,
    excepciones,
    motivos: excepciones.map((c) => `${c} de ${codigo}`),
    ...mas,
  });
const sinFila = { presente_en_archivo: false, contada: null } as const;

describe("una entrada por producto o SKU", () => {
  test("el producto de un SKU repetido reúne sus filas, sin distinguir mayúsculas", () => {
    const entrada = [
      productoExcepcion("ABC", ["SKU_DUPLICADO"], sinFila),
      fila("abc", "3", ["SKU_DUPLICADO"]),
      fila("ABC ", "5", ["SKU_DUPLICADO"]),
    ];
    const copia = structuredClone(entrada);
    const salida = consolidarLineas(entrada);
    assert.equal(salida.length, 1);
    assert.deepEqual(salida[0].filasPdf.map((f) => f.contada), ["3", "5"]);
    assert.equal(textoContado(salida[0]), "3 y 5");
    salida[0].filasPdf[1] = { ...salida[0].filasPdf[1], nombre_archivo: "Pantalla azul" };
    assert.equal(filtrarLineas(salida, "todos", { texto: "azul" }).length, 1, "la búsqueda ve sus filas");
    entrada.forEach((l, i) => assert.deepEqual(l, copia[i]));
    assert.deepEqual(entrada, copia, "el plan recibido no cambia");
    const p = contarPendientes(salida);
    assert.deepEqual([p.identidades, p.productos, p.skus, p.lineas, p.motivos], [1, 1, 0, 3, 1]);
    assert.equal(conteosPorVista(salida).ausentes, 0, "repetido no es ausente");
  });

  test("un SKU sin producto repetido es una entrada con todos sus motivos y sin una cantidad", () => {
    const salida = consolidarLineas([
      fila("x", "1", ["SKU_DUPLICADO", "SKU_DESCONOCIDO"]),
      fila("X", "3", ["SKU_DUPLICADO", "SKU_DESCONOCIDO"]),
    ]);
    assert.equal(salida.length, 1);
    assert.equal(salida[0].contada, null);
    assert.equal(textoContado(salida[0]), "1 y 3");
    const p = contarPendientes(salida);
    assert.deepEqual([p.identidades, p.lineas, p.motivos], [1, 2, 2]);
  });

  test("un SKU ambiguo acompaña a cada producto y la fila se cuenta una vez", () => {
    const salida = consolidarLineas([
      productoExcepcion("Z", ["SKU_AMBIGUO"], { ...sinFila, producto_id: "P1" }),
      productoExcepcion("z", ["SKU_AMBIGUO"], { ...sinFila, producto_id: "P2" }),
      fila("z", "2", ["SKU_AMBIGUO"]),
    ]);
    const p = contarPendientes(salida);
    assert.deepEqual([p.identidades, p.productos, p.lineas], [2, 2, 3]);
  });

  test("lo que no es una excepción queda igual", () => {
    const l = linea({ estado: "AJUSTE_POSITIVO", diferencia: "2" });
    assert.deepEqual(consolidarLineas([l]), [{ ...l, filasPdf: [] }]);
  });
});

describe("grupos por motivo", () => {
  test("un producto con dos motivos está en los dos grupos y se cuenta una vez", () => {
    const lineas = consolidarLineas([
      productoExcepcion("A", ["AJUSTE_MANUAL_POSTERIOR", "AUSENTE_SIN_EVIDENCIA"]),
      productoExcepcion("B", ["AUSENTE_SIN_EVIDENCIA"]),
      fila("s", "1", ["SKU_DESCONOCIDO"]),
    ]);
    const grupos = agruparPorMotivo(lineas);
    assert.deepEqual(
      grupos.map((g) => [g.codigo, g.items.length]),
      [["AUSENTE_SIN_EVIDENCIA", 2], ["AJUSTE_MANUAL_POSTERIOR", 1], ["SKU_DESCONOCIDO", 1]],
    );
    const p = contarPendientes(lineas);
    assert.equal(textoIdentidades(p), "2 productos y 1 SKU");
    assert.equal(p.motivos, 4);
    assert.equal(conteosPorVista(lineas).excepciones, p.identidades);
    assert.equal(mensajeDelMotivo(lineas[0], "AUSENTE_SIN_EVIDENCIA"), "AUSENTE_SIN_EVIDENCIA de A");
  });

  test("sin pendientes", () => {
    assert.equal(textoIdentidades({ productos: 0, skus: 0 }), null);
    assert.equal(textoIdentidades({ productos: 1, skus: 0 }), "1 producto");
  });
});

describe("ninguna excepción del plan se pierde", () => {
  const e = { codigo: "SKU_DESCONOCIDO", mensaje: "", sugerencia: "", fila: null, producto: null, bloqueante: false };
  test("se listan aparte solo las que no muestra ninguna línea", () => {
    const lineas = consolidarLineas([fila("abc", "1", ["SKU_DESCONOCIDO"])]);
    assert.deepEqual(excepcionesSinLinea(lineas, [{ ...e, sku: "ABC" }]), []);
    assert.equal(excepcionesSinLinea(lineas, [{ ...e, sku: "otro" }]).length, 1);
    assert.deepEqual(excepcionesSinLinea(lineas, [{ ...e, sku: null, bloqueante: true }]), []);
  });
});

describe("cantidades de una línea", () => {
  test("una excepción no se ajusta y conserva su stock, aunque tenga diferencia", () => {
    const l = productoExcepcion("A", ["FISICO_FINAL_NEGATIVO"], { diferencia: "-3" });
    assert.equal(ajusteDe(l), null);
    assert.equal(textoAjuste(l), "No se ajusta");
    assert.equal(textoAjuste(l, true), "No se ajustó");
    assert.equal(stockResultante(l), "7");
  });

  test("el resultante de un ajuste es el del motor; sin producto no hay", () => {
    assert.equal(stockResultante(linea({ estado: "AJUSTE_NEGATIVO", fisico_antes: "9", fisico_despues: "4" })), "4");
    assert.equal(stockResultante(fila("x", "1", ["SKU_DESCONOCIDO"])), null);
  });

  test("no figurar en el PDF no es contar 0", () => {
    const [ausente, cero] = consolidarLineas([
      linea({ presente_en_archivo: false, contada: "0", cero_por_ausencia: true }),
      linea({ contada: "0", cero_explicito: true }),
    ]);
    assert.equal(textoContado(ausente), "No figura");
    assert.equal(textoContado(cero), "0");
  });
});

describe("productos que quedan en cero", () => {
  test("distingue el 0 informado, la ausencia y el consumo posterior; los protegidos, aparte", () => {
    const ajuste = { estado: "AJUSTE_NEGATIVO", diferencia: "-2", fisico_despues: "0", cero_explicito: false, cero_por_ausencia: false } as const;
    const c = productosEnCero([
      linea({ ...ajuste, cero_explicito: true }),
      linea({ ...ajuste, cero_por_ausencia: true, presente_en_archivo: false }),
      linea({ ...ajuste }),
      linea({ estado: "SIN_DIFERENCIA", fisico_despues: "0", cero_explicito: true }),
      linea({ ...ajuste, fisico_despues: "1", cero_por_ausencia: true }),
      productoExcepcion("P", ["AUSENTE_SIN_EVIDENCIA"], { cero_por_ausencia: true, fisico_despues: "0" }),
    ]);
    assert.deepEqual(
      [c.informados.length, c.ausentes.length, c.consumidos.length, c.total, c.protegidos.length],
      [1, 1, 1, 3, 1],
    );
    assert.equal(
      textoEnCero(c),
      "1 con 0 en el PDF, 1 que no figura en el PDF y 1 por consumos posteriores al recuento",
    );
  });
});

describe("resumen y confirmación", () => {
  const i = {
    productos_conciliados: 281,
    productos_con_diferencias: 21,
    productos_sin_diferencias: 218,
    productos_sin_existencias: 42,
    productos_relevantes: 239,
    unidades_ajuste_positivo: "38",
    unidades_ajuste_negativo: "35",
    diferencia_neta: "3",
    diferencia_absoluta: "73",
    cobertura_por_producto: "94.09",
    filas_excluidas: 19,
  } as unknown as Indicadores;

  test("sin diferencias totales: los de la exactitud más los que no tienen existencias", () => {
    assert.equal(sinDiferenciasTotales(i), 260);
    assert.equal(sinDiferenciasTotales(i), i.productos_sin_diferencias + i.productos_sin_existencias);
  });

  test("estado general", () => {
    assert.equal(estadoGeneral(true, 0), "aplicable");
    assert.equal(estadoGeneral(true, 3), "con_excepciones");
    assert.equal(estadoGeneral(false, 0), "no_aplicable");
    assert.equal(estadoGeneral(false, 3), "no_aplicable");
  });

  test("el botón dice cuántos ajustes se aplican", () => {
    assert.equal(textoBotonAplicar(0), "Registrar la conciliación sin ajustes");
    assert.equal(textoBotonAplicar(1), "Aplicar 1 ajuste");
    assert.equal(textoBotonAplicar(21), "Aplicar 21 ajustes");
  });

  test("los ocho indicadores analíticos, sin referencias internas; en la carga inicial, sin exactitud", () => {
    const filas = indicadoresAnaliticos(i);
    assert.equal(filas.length, 8);
    assert.equal(indicadoresAnaliticos({ ...i, cobertura_por_producto: undefined } as unknown as Indicadores).length, 5);
    assert.doesNotMatch(JSON.stringify(filas), /ABI-|DEC-/);
    assert.ok(!indicadoresAnaliticos(i, true).some((f) => /xactitud|obertura/.test(f.titulo)));
  });
});
