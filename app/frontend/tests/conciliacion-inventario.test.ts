/**
 * Conciliación de inventario (DEC-AJ-59 a 68, etapa 4): vistas rápidas,
 * filtros, orden, rótulos de cero, fecha efectiva, errores y la clave de
 * idempotencia de aplicar. El backend calcula todo; acá se prueba lo que
 * decide la pantalla.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import type {
  LineaConciliacion,
  ResumenConciliacion,
} from "../src/api/conciliaciones.ts";
import { rutaAplicar, rutaVistaPrevia } from "../src/api/rutasConciliacion.ts";
import { ClavesDeEnvio, conClave, llevaClave } from "../src/api/idempotencia.ts";
import {
  cambiarOrden,
  conteosPorVista,
  corteElegido,
  describirExcepcion,
  diferenciaTexto,
  esCargaInicial,
  exactitudMostrable,
  fechaDelPdf,
  filtrarLineas,
  interpretarError,
  jerarquia,
  marcasDe,
  negativosPorAusencia,
  opcionesDeFiltro,
  ordenarLineas,
  porcentajeTexto,
  requiereMotivo,
  separarExcepciones,
  textoSinAjustar,
} from "../src/features/inventario/conciliacion.ts";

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

const LINEAS: LineaConciliacion[] = [
  linea({ numero: 1 }),
  linea({
    numero: 2,
    estado: "AJUSTE_POSITIVO",
    producto_codigo: "PAN-1",
    producto_nombre: "Pantalla",
    categoria: "Pantallas",
    diferencia: "3",
    diferencia_porcentual: "60",
  }),
  linea({
    numero: 3,
    estado: "AJUSTE_NEGATIVO",
    presente_en_archivo: false,
    fila_archivo: null,
    cero_por_ausencia: true,
    contada: "0",
    diferencia: "-7",
    diferencia_porcentual: "-100",
    fisico_despues: "0",
  }),
  linea({
    numero: 4,
    estado: "EXCEPCION",
    fisico_despues: null,
    motivos: ["INS-001 quedaría con físico 0, por debajo de lo reservado (1)."],
    cero_explicito: true,
    contada: "0",
    diferencia: "-2",
    diferencia_porcentual: null,
    teorico_al_corte: "0",
    excepciones: ["FISICO_FINAL_BAJO_RESERVADO"],
  }),
  linea({
    numero: 5,
    estado: "EXCLUIDA",
    producto_id: null,
    producto_codigo: null,
    producto_nombre: null,
    clase: null,
    categoria: null,
    marca_fabricante: null,
    sku_archivo: "SRV-1",
    exclusion_sku: "SRV-1",
    exclusion_motivo: "Servicio",
    contada: "1",
  }),
];

describe("vistas rápidas y filtros", () => {
  test("cuentan cada vista sin recalcular nada", () => {
    const c = conteosPorVista(LINEAS);
    assert.equal(c.todos, 5);
    // DEC-AJ-74: la línea en excepción no se ajusta.
    assert.equal(c.diferencias, 2);
    assert.equal(c.positivos, 1);
    assert.equal(c.negativos, 1);
    assert.equal(c.ausentes, 1);
    assert.equal(c.sin_diferencia, 1);
    assert.equal(c.excepciones, 1);
    assert.equal(c.excluidas, 1);
  });

  test("filtran por texto sin acentos, clase, categoría y marca", () => {
    assert.deepEqual(
      filtrarLineas(LINEAS, "todos", { texto: "bateria" }).map((l) => l.numero),
      [1, 3, 4],
    );
    assert.deepEqual(
      filtrarLineas(LINEAS, "todos", { texto: "srv" }).map((l) => l.numero),
      [5],
    );
    assert.deepEqual(
      filtrarLineas(LINEAS, "diferencias", { categoria: "Pantallas" }).map(
        (l) => l.numero,
      ),
      [2],
    );
    assert.deepEqual(opcionesDeFiltro(LINEAS).categorias, ["Baterías", "Pantallas"]);
  });
});

describe("orden", () => {
  test("por porcentaje: las diferencias sin porcentaje primero, vacíos al final", () => {
    const orden = cambiarOrden({ columna: "numero", ascendente: true }, "porcentaje");
    assert.equal(orden.ascendente, false);
    assert.deepEqual(
      ordenarLineas(LINEAS, orden).map((l) => l.numero),
      [4, 3, 2, 1, 5],
    );
  });

  test("no modifica la lista original y alterna el sentido", () => {
    const copia = [...LINEAS];
    ordenarLineas(LINEAS, { columna: "sku", ascendente: true });
    assert.deepEqual(LINEAS, copia);
    assert.deepEqual(cambiarOrden({ columna: "sku", ascendente: true }, "sku"), {
      columna: "sku",
      ascendente: false,
    });
  });
});

describe("rótulos de cada línea", () => {
  test("distinguen cero informado, cero por ausencia, excluido y excepción", () => {
    assert.deepEqual(marcasDe(LINEAS[2]), ["CERO_POR_AUSENCIA"]);
    assert.deepEqual(marcasDe(LINEAS[3]), ["CERO_INFORMADO", "EXCEPCION"]);
    assert.deepEqual(marcasDe(LINEAS[4]), ["EXCLUIDA"]);
    assert.deepEqual(marcasDe(LINEAS[0]), []);
  });

  test("los ajustes negativos por ausencia se listan para confirmar", () => {
    assert.deepEqual(negativosPorAusencia(LINEAS).map((l) => l.numero), [3]);
  });

  test("jerarquía y formato", () => {
    assert.equal(jerarquia(LINEAS[0]), "REPUESTO › Baterías");
    assert.equal(diferenciaTexto("3"), "+3");
    assert.equal(diferenciaTexto("-7"), "−7");
    assert.equal(diferenciaTexto(null), "—");
    assert.equal(porcentajeTexto("33.33"), "33,33 %");
    assert.equal(porcentajeTexto(null), "—");
  });
});

describe("excepciones", () => {
  test("cada código dice cómo se resuelve, sin ignorarlo", () => {
    assert.equal(describirExcepcion("SKU_DESCONOCIDO").excluible, true);
    assert.equal(
      describirExcepcion("SKU_DESCONOCIDO").resolver?.hash,
      "#/configuracion/insumos",
    );
    assert.equal(describirExcepcion("FISICO_FINAL_BAJO_RESERVADO").reservas, true);
    assert.equal(describirExcepcion("CORTE_SIN_JUSTIFICACION").fecha, true);
    assert.equal(describirExcepcion("OTRO").titulo, "OTRO");
    for (const codigo of ["AUSENTE_SIN_EVIDENCIA", "AJUSTE_MANUAL_POSTERIOR", "ALTA_POSTERIOR_CON_STOCK"]) {
      assert.notEqual(describirExcepcion(codigo).titulo, codigo);
      assert.equal(describirExcepcion(codigo).resolver?.hash, "#/inventario");
    }
  });

  test("DEC-AJ-74: las que impiden aplicar van aparte de las que dejan algo sin ajustar", () => {
    const general = { codigo: "CORTE_FUTURO", bloqueante: true };
    const fila = { codigo: "SKU_DESCONOCIDO", bloqueante: false };
    assert.deepEqual(separarExcepciones([fila, general]), {
      bloqueantes: [general],
      localizadas: [fila],
    });
    // Un backend anterior no manda el dato: todas bloquean.
    const anterior = { codigo: "X" } as unknown as { bloqueante: boolean };
    assert.deepEqual(separarExcepciones([anterior]).localizadas, []);
  });

  test("DEC-AJ-74: una excepción no se lista entre los ajustes por ausencia", () => {
    const ausente = linea({ numero: 9, estado: "EXCEPCION", cero_por_ausencia: true, presente_en_archivo: false });
    assert.deepEqual(negativosPorAusencia([ausente]), []);
    assert.deepEqual(marcasDe(ausente), ["EXCEPCION"]);
    assert.deepEqual(filtrarLineas([ausente], "excepciones").length, 1);
    assert.deepEqual(filtrarLineas([ausente], "negativos").length, 0);
  });

  test("DEC-AJ-74: qué quedó sin ajustar", () => {
    assert.equal(textoSinAjustar({ productos_en_excepcion: 0, filas_pendientes: 0 }), null);
    assert.equal(textoSinAjustar({}), null);
    assert.equal(textoSinAjustar({ productos_en_excepcion: 0, filas_pendientes: 15 }), "15 fila(s) del PDF");
    assert.equal(
      textoSinAjustar({ productos_en_excepcion: 2, filas_pendientes: 15 }),
      "2 producto(s) y 15 fila(s) del PDF",
    );
  });
});

describe("fecha efectiva (DEC-AJ-68)", () => {
  test("la fecha del PDF no pide motivo; cambiarla sí", () => {
    const generado = "2026-11-30T19:40:08";
    assert.equal(corteElegido(generado, "2026-11-30T19:40:08"), null);
    assert.equal(requiereMotivo(generado, "2026-11-30T19:40:08"), false);
    assert.equal(corteElegido(generado, "2026-11-30T19:30:00"), "2026-11-30T19:30:00");
    assert.equal(requiereMotivo(generado, "2026-11-30T19:30"), true);
  });

  test("sin fecha en el PDF, la manual siempre pide motivo", () => {
    assert.equal(requiereMotivo(null, "2026-11-30T19:30:00"), true);
    assert.equal(requiereMotivo(null, ""), true);
    assert.equal(corteElegido(null, "2026-11-30T19:30"), "2026-11-30T19:30:00");
  });

  test("la fecha del PDF se muestra tal cual, sin convertir zonas", () => {
    assert.equal(fechaDelPdf("2026-11-30T19:40:08"), "30/11/2026 19:40:08");
    assert.equal(fechaDelPdf(null), "—");
  });
});

describe("errores de aplicar", () => {
  test("PLAN_CAMBIADO pide recalcular, nunca reintentar", () => {
    const e = interpretarError("PLAN_CAMBIADO", 409);
    assert.equal(e.accion, "recalcular");
    assert.match(e.titulo, /cambió desde la vista previa/);
  });

  test("sin respuesta: el reenvío es seguro (misma clave)", () => {
    assert.equal(interpretarError("SIN_CONEXION", 0).accion, "reintentar_mismo_envio");
    assert.equal(
      interpretarError("DOCUMENTO_NO_DISPONIBLE", 503).accion,
      "reintentar_mismo_envio",
    );
  });

  test("lector ocupado, documento alterado y archivo ya aplicado", () => {
    assert.equal(interpretarError("LECTOR_OCUPADO", 409).accion, "reintentar_luego");
    assert.equal(interpretarError("DOCUMENTO_ALTERADO", 409).accion, "ninguna");
    const ya = interpretarError(
      "ARCHIVO_YA_APLICADO",
      409,
      "Este archivo ya se aplicó en CONC-0003: no se aplicó nada.",
    );
    assert.deepEqual([ya.accion, ya.conciliacion], ["ver_conciliacion", "CONC-0003"]);
  });
});

describe("errores de la vista previa (QA etapa 4, F1, F2, F5)", () => {
  test("sin respuesta, la vista previa se reintenta y no habla de aplicar", () => {
    const e = interpretarError("SIN_CONEXION", 0, "", "vista");
    assert.equal(e.accion, "reintentar_vista");
    assert.doesNotMatch(e.titulo, /se aplicó/);
  });

  test("lector ocupado en la vista previa ofrece reintentarla", () => {
    assert.equal(
      interpretarError("LECTOR_OCUPADO", 409, "", "vista").accion,
      "reintentar_vista",
    );
  });

  test("solo un error de aplicar ofrece reenviar la aplicación", () => {
    assert.notEqual(
      interpretarError("ERROR", 503, "", "vista").accion,
      "reintentar_mismo_envio",
    );
    assert.equal(
      interpretarError("ERROR", 503, "", "aplicar").accion,
      "reintentar_mismo_envio",
    );
  });

  test("la ruta de aplicar lleva la confirmación real", () => {
    const parametros = { usuarioId: "A", nombre: "r.pdf", corte: null, motivoCorte: null };
    assert.match(rutaAplicar(parametros, "c".repeat(64), false), /recuento_completo=false/);
  });
});

describe("aplicar con clave de idempotencia", () => {
  const parametros = {
    usuarioId: "ADMIN-001",
    nombre: "recuento.pdf",
    corte: null,
    motivoCorte: null,
  };

  test("solo aplicar lleva clave; la vista previa no", () => {
    assert.equal(llevaClave(rutaAplicar(parametros, "a".repeat(64), true)), true);
    assert.equal(llevaClave(rutaVistaPrevia(parametros)), false);
    assert.match(rutaAplicar(parametros, "a".repeat(64), true), /recuento_completo=true/);
  });

  test("sin respuesta conserva la clave; un rechazo la descarta", async () => {
    let n = 0;
    const claves = new ClavesDeEnvio(() => `clave-${++n}`);
    const ruta = rutaAplicar(parametros, "b".repeat(64), true);
    const archivo = new Blob(["%PDF-1.4"]);
    const usadas: (string | undefined)[] = [];
    const caida = async (clave: string | undefined) => {
      usadas.push(clave);
      throw Object.assign(new Error("sin red"), { status: 0 });
    };
    await assert.rejects(conClave(claves, ruta, archivo, caida));
    await assert.rejects(conClave(claves, ruta, archivo, caida));
    assert.deepEqual(usadas, ["clave-1", "clave-1"]);
    const plan = async (clave: string | undefined) => {
      usadas.push(clave);
      throw Object.assign(new Error("PLAN_CAMBIADO"), { status: 409 });
    };
    await assert.rejects(conClave(claves, ruta, archivo, plan));
    await conClave(claves, ruta, archivo, async (clave) => usadas.push(clave));
    assert.deepEqual(usadas, ["clave-1", "clave-1", "clave-1", "clave-2"]);
  });
});

describe("historial", () => {
  const base = {
    codigo: "CONC-0001",
    fuente: "PDF_RECUENTO",
    indicadores: { exactitud_por_producto: "97.5" },
  } as unknown as ResumenConciliacion;

  test("CONC-0000 es la carga inicial y no muestra exactitud", () => {
    const inicial = { ...base, codigo: "CONC-0000", fuente: "CARGA_INICIAL" };
    assert.equal(esCargaInicial(inicial), true);
    assert.equal(exactitudMostrable(inicial), null);
    assert.equal(esCargaInicial(base), false);
    assert.equal(exactitudMostrable(base), "97.5");
  });
});

describe("rutas de la conciliación", async () => {
  const { esCanonico, hashDe, parsearRuta } = await import(
    "../src/features/ordenes-reparacion/rutas.ts"
  );

  test("historial, nueva, exclusiones y detalle viven en Inventario", () => {
    for (const [hash, vista] of [
      ["#/inventario/conciliaciones", { vista: "historial" }],
      ["#/inventario/conciliaciones/nueva", { vista: "nueva" }],
      ["#/inventario/conciliaciones/exclusiones", { vista: "exclusiones" }],
      ["#/inventario/conciliaciones/CONC-0003", { vista: "detalle", codigo: "CONC-0003" }],
    ] as const) {
      const ruta = parsearRuta(hash);
      assert.deepEqual(ruta, { pantalla: "inventario", conciliacion: vista });
      assert.equal(hashDe(ruta), hash);
      assert.equal(esCanonico(hash), true);
    }
    assert.deepEqual(parsearRuta("#/inventario"), { pantalla: "inventario" });
  });

  test("un código inválido no abre un detalle", () => {
    assert.deepEqual(parsearRuta("#/inventario/conciliaciones/x'or1"), {
      pantalla: "inicio",
    });
  });
});
