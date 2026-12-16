/**
 * Dashboard operativo (REQ022, DEC-AJ-95): parámetros, días de Córdoba y
 * formato. Las definiciones de los indicadores se prueban en el backend
 * (`tests/test_reportes_dashboard.py` y `tests/postgres/...`).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  type Profundizacion,
  SIN_FILTROS,
  claveDe,
  desgloseCierres,
  diaLocal,
  etiquetaBalde,
  filtrosActivos,
  horaLocal,
  parametrosDeFiltros,
  parametrosDeHistorico,
  periodoDe,
  sumarDias,
  textoEspera,
  variacion,
} from "../src/features/reportes/dashboard/modelo.ts";

const base = { busqueda: "", orden: "creada_en" as const, descendente: true };

test("los filtros vacíos no viajan; los elegidos sí", () => {
  assert.equal(parametrosDeFiltros(SIN_FILTROS).toString(), "");
  const p = parametrosDeFiltros({ origen: "RT_INTERNO", tecnico: "USR-T1", tipo: "" });
  assert.equal(p.get("origen"), "RT_INTERNO");
  assert.equal(p.get("tecnico"), "USR-T1");
  assert.equal(p.has("tipo"), false);
  assert.equal(filtrosActivos({ origen: "RT_INTERNO", tecnico: "USR-T1", tipo: "" }), 2);
});

test("cada drill-down arma los parámetros de su definición", () => {
  const casos: [Profundizacion, Record<string, string | string[]>][] = [
    [
      { tipo: "ingresadas", desde: "2026-12-01", hasta: "2026-12-07", etiqueta: "" },
      { drill: "ingresadas", desde: "2026-12-01", hasta: "2026-12-07" },
    ],
    [
      { tipo: "cerradas", desde: "2026-12-15", hasta: "2026-12-15", cierres: ["ENTREGADA", "DEVUELTA_RT"], etiqueta: "" },
      { drill: "cerradas", desde: "2026-12-15", hasta: "2026-12-15", cierre: ["ENTREGADA", "DEVUELTA_RT"] },
    ],
    [{ tipo: "pendientes", etiqueta: "" }, { drill: "pendientes" }],
    [
      { tipo: "pendientes_al", instante: "2026-12-15T03:00:00+00:00", etiqueta: "" },
      { drill: "pendientes_al", instante: "2026-12-15T03:00:00+00:00" },
    ],
    [{ tipo: "codigos", etapa: "REPARACION", etiqueta: "" }, { drill: "codigos", etapa: "REPARACION" }],
    [
      { tipo: "codigos", situaciones: ["LISTA_PARA_ENTREGAR"], etiqueta: "" },
      { drill: "codigos", situacion: ["LISTA_PARA_ENTREGAR"] },
    ],
    [{ tipo: "tramo", tramo: "31+", etiqueta: "" }, { drill: "tramo", tramo: "31+" }],
  ];
  for (const [profundizacion, esperado] of casos) {
    const p = parametrosDeHistorico(SIN_FILTROS, { ...base, profundizacion });
    for (const [clave, valor] of Object.entries(esperado)) {
      if (Array.isArray(valor)) assert.deepEqual(p.getAll(clave), valor, clave);
      else assert.equal(p.get(clave), valor, clave);
    }
    assert.equal(p.get("orden"), "creada_en");
    assert.equal(p.get("descendente"), "true");
  }
});

test("sin drill-down: todas las Órdenes, con búsqueda recortada", () => {
  const p = parametrosDeHistorico(
    { origen: "", tecnico: "", tipo: "TR-PANTALLA" },
    { profundizacion: null, busqueda: "  moto g ", orden: "antiguedad", descendente: false },
  );
  assert.equal(p.has("drill"), false);
  assert.equal(p.get("q"), "moto g");
  assert.equal(p.get("tipo"), "TR-PANTALLA");
  assert.equal(p.get("descendente"), "false");
});

test("los días y horas se cortan en Córdoba (UTC-3)", () => {
  assert.equal(diaLocal("2026-12-15T02:59:00Z"), "2026-12-14");
  assert.equal(diaLocal("2026-12-15T03:00:00Z"), "2026-12-15");
  assert.equal(horaLocal("2026-12-15T13:05:00Z"), "10:05");
});

test("períodos predefinidos con hoy incluido y aritmética de calendario", () => {
  assert.deepEqual(periodoDe("7", "2026-12-15"), { desde: "2026-12-09", hasta: "2026-12-15" });
  assert.deepEqual(periodoDe("30", "2026-03-01"), { desde: "2026-01-31", hasta: "2026-03-01" });
  assert.equal(sumarDias("2026-12-31", 1), "2027-01-01");
});

test("la variación contra ayer a la misma hora", () => {
  assert.deepEqual(variacion(5, 3), { signo: "sube", valor: 2 });
  assert.deepEqual(variacion(1, 4), { signo: "baja", valor: 3 });
  assert.deepEqual(variacion(2, 2), { signo: "igual", valor: 0 });
});

test("la clave del drill-down distingue el KPI activo sin mirar la etiqueta", () => {
  const a: Profundizacion = { tipo: "cerradas", desde: "2026-12-15", hasta: "2026-12-15", etiqueta: "Cerradas hoy" };
  const b: Profundizacion = { tipo: "cerradas", desde: "2026-12-15", hasta: "2026-12-15", etiqueta: "" };
  const c: Profundizacion = { tipo: "ingresadas", desde: "2026-12-15", hasta: "2026-12-15", etiqueta: "" };
  assert.equal(claveDe(a), claveDe(b));
  assert.notEqual(claveDe(a), claveDe(c));
  assert.equal(claveDe(null), "");
});

test("rótulos de los baldes y desglose de cierres", () => {
  assert.equal(etiquetaBalde({ desde: "2026-12-14", hasta: "2026-12-14" }, "dia"), "14/12/2026");
  assert.equal(
    etiquetaBalde({ desde: "2026-12-07", hasta: "2026-12-13" }, "semana"),
    "Semana del 07/12 al 13/12",
  );
  assert.equal(etiquetaBalde({ desde: "2026-11-01", hasta: "2026-11-30" }, "mes"), "Mes de 11/2026");
  assert.equal(
    desgloseCierres({ total: 4, entregadas: 2, sin_reparacion: 0, devueltas_rt: 1, canceladas: 1, exitosas: 3 }),
    "2 entregadas · 1 devueltas a Gestión RT · 1 canceladas",
  );
});

test("el pie de «Listas para entregar» no dice «ninguna» si hay listas sin fecha", () => {
  const base = { cantidad: 0, de_equipos_rt: 0, con_tramite_previo: 0, mas_antigua_dias: null };
  assert.equal(textoEspera(base), "Ninguna esperando");
  assert.equal(textoEspera({ ...base, cantidad: 2, de_equipos_rt: 2 }), "Sin fecha de «lista» registrada");
  assert.equal(textoEspera({ ...base, cantidad: 1, mas_antigua_dias: 1 }), "La más antigua espera 1 día");
  assert.equal(textoEspera({ ...base, cantidad: 3, mas_antigua_dias: 5 }), "La más antigua espera 5 días");
});
