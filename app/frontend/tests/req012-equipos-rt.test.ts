/**
 * REQ012 (DEC-AJ-87): en Equipos RT, crear una Orden exige ORDEN_RT_CREAR;
 * ORDEN_CREAR queda para los clientes externos. El Técnico ve el apartado
 * (PRODUCTOS_RT_CONSULTAR) y crea sus Órdenes. El backend vuelve a
 * verificarlo todo.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import { puede } from "../src/lib/roles.ts";
import { creaOrdenesRt } from "../src/features/reparacion-rt/filtros.ts";

const tecnico = { rol: "TECNICO", roles: ["TECNICO"] };
const recepcion = { rol: "RECEPCION", roles: ["RECEPCION"] };
const coordinacion = { rol: "COORDINADOR_RMA", roles: ["COORDINADOR_RMA"] };

test("con los permisos del backend manda ORDEN_RT_CREAR, no ORDEN_CREAR", () => {
  assert.equal(creaOrdenesRt({ ...tecnico, permisos: ["ORDEN_RT_CREAR"] }), true);
  // Crear Órdenes de clientes externos no habilita Equipos RT.
  assert.equal(creaOrdenesRt({ ...coordinacion, permisos: ["ORDEN_CREAR"] }), false);
  assert.equal(
    creaOrdenesRt({ ...coordinacion, permisos: ["ORDEN_CREAR", "ORDEN_RT_CREAR"] }),
    true,
  );
  // Y al revés: ORDEN_RT_CREAR no da el alta de clientes externos.
  assert.equal(puede({ ...tecnico, permisos: ["ORDEN_RT_CREAR"] }, "ORDEN_CREAR"), false);
});

test("sin la lista de permisos rige el predeterminado: Recepción y Técnico", () => {
  assert.equal(creaOrdenesRt(tecnico), true);
  assert.equal(creaOrdenesRt(recepcion), true);
  assert.equal(creaOrdenesRt(coordinacion), false);
  assert.equal(creaOrdenesRt(null), false);
  assert.equal(creaOrdenesRt({ ...tecnico, activo: false }), false);
});

test("un usuario con varios roles suma lo de cada uno", () => {
  assert.equal(creaOrdenesRt({ rol: "COORDINADOR_RMA", roles: ["COORDINADOR_RMA", "TECNICO"] }), true);
});
