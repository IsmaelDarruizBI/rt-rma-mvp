/**
 * REQ022 (Entrega 5), prototipo del dashboard: definiciones de los
 * indicadores sobre filas ficticias (funciones puras, sin React).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { AHORA_FICTICIO, generarOrdenes } from "../src/features/reportes/prototipo/fixtures.ts";
import {
  aCsv,
  aplicarProfundizacion,
  backlogAl,
  baldeDe,
  diaLocal,
  distribucionPorAntiguedad,
  distribucionPorEtapa,
  finDelDia,
  filtrarDimensiones,
  granularidadPara,
  kpisHoy,
  mediana,
  serieTemporal,
} from "../src/features/reportes/prototipo/metricas.ts";
import type { OrdenReporte } from "../src/features/reportes/prototipo/modelo.ts";

function orden(parcial: Partial<OrdenReporte>): OrdenReporte {
  return {
    id: "OR-000001",
    origen: "CLIENTE_EXTERNO",
    creada_en: "2026-12-10T15:00:00.000Z",
    equipo: "Equipo ficticio",
    tipos: ["Cambio de batería"],
    tecnicos: [],
    tecnico_principal: null,
    estado_workflow: "EN_COLA",
    situacion: "EN_COLA",
    lista_en: null,
    anulada_en: null,
    cerrada_en: null,
    tipo_cierre: null,
    retrabajos: 0,
    ...parcial,
  };
}

describe("REQ022 prototipo: días en la zona de Córdoba", () => {
  test("las 23:30 de Córdoba siguen siendo el mismo día aunque en UTC ya sea el siguiente", () => {
    assert.equal(diaLocal("2026-12-14T02:30:00.000Z"), "2026-12-13");
    assert.equal(diaLocal("2026-12-14T03:00:00.000Z"), "2026-12-14");
  });

  test("granularidad y baldes: día, semana que empieza el lunes, mes", () => {
    assert.equal(granularidadPara("2026-12-01", "2026-12-14"), "dia");
    assert.equal(granularidadPara("2026-09-15", "2026-12-14"), "semana");
    assert.equal(granularidadPara("2026-01-01", "2026-12-14"), "mes");
    assert.equal(baldeDe("2026-12-13", "semana"), "2026-12-07");
    assert.equal(baldeDe("2026-12-13", "mes"), "2026-12-01");
  });
});

describe("REQ022 prototipo: KPIs", () => {
  const ahora = "2026-12-14T13:30:00.000Z";
  const filas = [
    orden({ id: "A", creada_en: "2026-12-14T12:00:00.000Z" }),
    orden({ id: "B", creada_en: "2026-12-13T12:00:00.000Z", cerrada_en: "2026-12-14T12:30:00.000Z", tipo_cierre: "ENTREGADA", situacion: "CERRADA" }),
    orden({ id: "C", creada_en: "2026-12-12T12:00:00.000Z", cerrada_en: "2026-12-14T13:00:00.000Z", tipo_cierre: "CANCELADA", situacion: "CERRADA" }),
    orden({ id: "D", creada_en: "2026-12-01T12:00:00.000Z", anulada_en: "2026-12-14T11:00:00.000Z", situacion: "CANCELADA_PENDIENTE_DEVOLUCION" }),
    orden({ id: "E", creada_en: "2026-12-05T12:00:00.000Z", situacion: "LISTA_PARA_ENTREGAR", lista_en: "2026-12-09T12:00:00.000Z" }),
    orden({ id: "F", creada_en: "2026-12-06T12:00:00.000Z", situacion: "PENDIENTE_COBRO", lista_en: "2026-12-13T12:00:00.000Z" }),
  ];
  const k = kpisHoy(filas, ahora);

  test("cerradas hoy separa los cierres exitosos de las cancelaciones", () => {
    assert.deepEqual(k.cierresHoy, { total: 2, exitosas: 1, sinReparacion: 0, canceladas: 1 });
  });

  test("una anulación sin devolución cuenta como anulada hoy pero sigue pendiente", () => {
    assert.equal(k.anuladasHoy, 1);
    assert.equal(k.pendientes, 4); // A, D, E, F
  });

  test("pendientes de ayer se reconstruyen con fechas: lo cerrado hoy estaba pendiente", () => {
    assert.equal(k.pendientesAyer, 5); // B, C, D, E, F
    assert.equal(backlogAl(filas, finDelDia("2026-12-11")), 3); // D, E, F
  });

  test("listas para entregar: solo la situación final; avisos y cobros aparte", () => {
    assert.equal(k.listas, 1);
    assert.equal(k.listasConTramite, 1);
    assert.equal(k.listaMasAntiguaDias, 5);
  });
});

describe("REQ022 prototipo: una Orden, una etapa", () => {
  test("cada Orden abierta suma en una sola barra y las cerradas no suman", () => {
    const filas = generarOrdenes();
    const total = distribucionPorEtapa(filas).reduce((s, b) => s + b.cantidad, 0);
    assert.equal(total, filas.filter((o) => o.cerrada_en === null).length);
    const tramos = distribucionPorAntiguedad(filas, AHORA_FICTICIO).reduce((s, b) => s + b.cantidad, 0);
    assert.equal(tramos, total);
  });

  test("filtrar por técnico cuenta la Orden una vez aunque haya varios", () => {
    const filas = [orden({ id: "X", tecnicos: ["Técnico 1", "Técnico 2"] })];
    assert.equal(filtrarDimensiones(filas, { origen: "", tecnico: "Técnico 2", tipo: "" }).length, 1);
  });
});

describe("REQ022 prototipo: serie y drill-down coherentes", () => {
  const filas = generarOrdenes();
  const serie = serieTemporal(filas, "2026-11-15", "2026-12-14");

  test("lo que suma la serie es lo que muestra el histórico al profundizar", () => {
    const ingresadas = serie.reduce((s, p) => s + p.ingresadas, 0);
    const lista = aplicarProfundizacion(filas, { tipo: "ingresadas", desde: "2026-11-15", hasta: "2026-12-14", etiqueta: "" }, AHORA_FICTICIO);
    assert.equal(lista.length, ingresadas);
    const cerradas = serie.reduce((s, p) => s + p.cerradas, 0);
    const listaCerradas = aplicarProfundizacion(filas, { tipo: "cerradas", desde: "2026-11-15", hasta: "2026-12-14", etiqueta: "" }, AHORA_FICTICIO);
    assert.equal(listaCerradas.length, cerradas);
  });

  test("el último punto de pendientes coincide con la situación actual", () => {
    assert.equal(serie[serie.length - 1].pendientesAlFinal, filas.filter((o) => o.cerrada_en === null).length);
  });
});

describe("REQ022 prototipo: auxiliares", () => {
  test("mediana", () => {
    assert.equal(mediana([]), null);
    assert.equal(mediana([3, 1, 2]), 2);
    assert.equal(mediana([4, 1, 2, 3]), 2.5);
  });

  test("CSV con punto y coma y comillas", () => {
    assert.equal(aCsv(["a", "b"], [["x;y", 1]]), 'a;b\r\n"x;y";1');
  });
});
