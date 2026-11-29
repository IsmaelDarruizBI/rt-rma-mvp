/**
 * VAL-35: Tipos heredados en Configuración (sin «Tipos sin clasificar»),
 * Mesas sin Tipos eliminados y el error anterior de TR-002.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import type { TipoReparacion } from "../src/types/api.ts";
import { tiposDeMesaCon } from "../src/features/configuracion/catalogoReparaciones.ts";
import {
  TIPO_REPARACION_OTROS,
  esHeredado,
  heredadosEnConfiguracion,
  mesasSinTipo,
  motivoDeConsulta,
  tiposExistentes,
} from "../src/features/configuracion/tiposHeredados.ts";

const tipo = (id: string, extra: Partial<TipoReparacion> = {}) =>
  ({ id, nombre: id, precio: "0", puntaje: 0, activo: true, ...extra }) as TipoReparacion;

const catalogo = [
  tipo("TR-003", { clase_id: "CR-001", variante_id: "APPLE" }),
  tipo("TR-001", { activo: false }),
  tipo("TR-007"),
  tipo("TR-005"),
  tipo(TIPO_REPARACION_OTROS),
  tipo("TR-010", { clase_id: "CR-016", variante_id: "MULTIMARCA", activo: false }),
];

test("VAL-35: un heredado activo no se oculta: queda pendiente de migrar", () => {
  const { pendientes, consulta } = heredadosEnConfiguracion(catalogo);
  assert.deepEqual(
    pendientes.map((t) => t.id),
    ["TR-005", "TR-007"],
  );
  // Los inactivos y «Otros», en la consulta; los clasificados, en ninguna.
  assert.deepEqual(
    consulta.map((t) => t.id),
    ["TR-001", TIPO_REPARACION_OTROS],
  );
  assert.equal(esHeredado(catalogo[0]), false);
  assert.match(motivoDeConsulta(catalogo[1]), /No vigente/);
  assert.match(motivoDeConsulta(tipo(TIPO_REPARACION_OTROS)), /Reservado/);
});

test("VAL-35: sin heredados, no hay pendientes (todo por Tipo general y Variante)", () => {
  const { pendientes, consulta } = heredadosEnConfiguracion([catalogo[0], catalogo[5]]);
  assert.deepEqual(pendientes, []);
  assert.deepEqual(consulta, []);
});

test("VAL-35 (TR-002): eliminar un Tipo lo quita de las Mesas y no se vuelve a enviar", () => {
  const mesas = [
    { id: "EST-001", nombre: "Mesa 1", activa: true, tipos: ["TR-002", "TR-003"] },
    { id: "EST-002", nombre: "Mesa 2", activa: true, tipos: ["TR-003"] },
  ];
  const despues = mesasSinTipo(mesas, "TR-002");
  assert.deepEqual(
    despues.map((m) => m.tipos),
    [["TR-003"], ["TR-003"]],
  );
  // La Mesa que no lo tenía no cambia (misma referencia).
  assert.equal(despues[1], mesas[1]);
  // Así se reproducía el error: con la lista vieja, habilitar otro Tipo
  // enviaba TR-002, que ya no existía. Ahora la lista ya no lo tiene.
  const conViejo = tiposDeMesaCon(mesas[0].tipos, "TR-005", true);
  assert.deepEqual(conViejo, ["TR-002", "TR-003", "TR-005"]);
  assert.deepEqual(tiposDeMesaCon(despues[0].tipos, "TR-005", true), ["TR-003", "TR-005"]);
  // Y lo que se guarda desde «Mesas de trabajo» solo lleva Tipos que existen.
  assert.deepEqual(tiposExistentes(conViejo, [tipo("TR-003"), tipo("TR-005")]), [
    "TR-003",
    "TR-005",
  ]);
});

test("VAL-35: la pantalla ya no tiene «Tipos sin clasificar» ni alta de tipos sueltos", () => {
  const fuente = readFileSync(
    new URL("../src/features/configuracion/TiposReparacion.tsx", import.meta.url),
    "utf8",
  );
  assert.equal(fuente.includes('"Tipos sin clasificar"'), false);
  assert.equal(fuente.includes("Nuevo tipo"), false);
  assert.equal(fuente.includes("api.crearTipo"), false);
  assert.equal(fuente.includes('"Pendientes de migrar"'), true);
  assert.equal(fuente.includes("mesasSinTipo(actual.mesas, codigo)"), true);
  assert.equal(fuente.includes("tiposExistentes("), true);
});
