/**
 * VAL-37 (DEC-AJ-48): usuarios y contraseñas.
 *
 * La política de la contraseña personal se prueba con la misma tabla de
 * casos que el backend (`app/backend/tests/fixtures/contrasenas_casos.json`).
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  CONTRASENA_TEMPORAL_UAT,
  motivosContrasenaDebil,
  problemaDelCambio,
} from "../src/auth/contrasena.ts";
import {
  debeCambiarContrasena,
  estadoAcceso,
  motivoParaNoDesactivar,
  problemaDelAlta,
  textoTemporal,
} from "../src/features/configuracion/usuarios.ts";
import type { Usuario } from "../src/types/api.ts";

interface Caso {
  contrasena: string;
  usuario: string | null;
  motivos: string[];
}

const tabla = JSON.parse(
  readFileSync(
    new URL("../../backend/tests/fixtures/contrasenas_casos.json", import.meta.url),
    "utf-8",
  ),
) as { casos: Caso[] };

test("la política es la misma que la del backend (tabla compartida)", () => {
  assert.ok(tabla.casos.length >= 15);
  for (const caso of tabla.casos) {
    assert.deepEqual(
      motivosContrasenaDebil(caso.contrasena, caso.usuario),
      caso.motivos,
      caso.contrasena,
    );
  }
});

test("la temporal de UAT nunca sirve como contraseña personal", () => {
  assert.ok(motivosContrasenaDebil(CONTRASENA_TEMPORAL_UAT).length > 0);
  assert.match(
    problemaDelCambio("123456", "123456", "123456", "jperez") ?? "",
    /al menos 10/,
  );
});

test("el formulario de cambio pide los tres campos, coincidencia y otra contraseña", () => {
  assert.equal(problemaDelCambio("", "Taller-2026", "Taller-2026"), "Completá los tres campos.");
  assert.match(problemaDelCambio("123456", "Taller-2026", "Taller-2027") ?? "", /no coinciden/);
  assert.match(problemaDelCambio("Taller-2026", "Taller-2026", "Taller-2026") ?? "", /distinta/);
  assert.match(problemaDelCambio("123456", "jperez-2026!", "jperez-2026!", "jperez") ?? "", /tu usuario/);
  assert.equal(problemaDelCambio("123456", "Taller-2026", "Taller-2026", "jperez"), null);
});

const usuario = (cambios: Partial<Usuario>): Usuario => ({
  id: "USR-001",
  nombre: "Juan Pérez",
  rol: "RECEPCION",
  roles: ["RECEPCION"],
  activo: true,
  ...cambios,
});

test("estado de acceso en el listado", () => {
  const textos = (u: Usuario, real = true) => estadoAcceso(u, real).map((e) => e.texto);
  assert.deepEqual(textos(usuario({ con_acceso: true })), ["Activo"]);
  assert.deepEqual(textos(usuario({ con_acceso: true, debe_cambiar_contrasena: true })), [
    "Activo",
    "Debe cambiar contraseña",
  ]);
  assert.deepEqual(textos(usuario({ activo: false, con_acceso: false })), ["Inactivo", "Sin acceso"]);
  // Sin sesión real (demo) no se habla de cuentas.
  assert.deepEqual(textos(usuario({ con_acceso: false }), false), ["Activo"]);
});

test("lo que ve Administración de la temporal", () => {
  assert.match(textoTemporal({ tipo: "FIJA_UAT" }, "jperez") ?? "", /UAT: 123456.*«jperez»/);
  const aleatoria = textoTemporal({ tipo: "ALEATORIA", valor: "Ab12Cd34Ef56Gh78" }, "jperez");
  assert.match(aleatoria ?? "", /Ab12Cd34Ef56Gh78.*una sola vez/);
  assert.equal(textoTemporal(null, "jperez"), null);
});

test("el alta exige nombre, rol y, con sesión real, un usuario de acceso válido", () => {
  assert.equal(problemaDelAlta("", "jperez", "RECEPCION", true), "Completá el nombre.");
  assert.equal(problemaDelAlta("Juan", "jperez", "", true), "Elegí el rol.");
  assert.match(problemaDelAlta("Juan", "", "TECNICO", true) ?? "", /Usuario de acceso/);
  assert.match(problemaDelAlta("Juan", "Juan Perez", "TECNICO", true) ?? "", /Usuario de acceso/);
  assert.equal(problemaDelAlta("Juan", "jperez", "TECNICO", true), null);
  assert.equal(problemaDelAlta("Juan", "", "TECNICO", false), null);
});

test("no se ofrece desactivarse a sí mismo ni al último Administrador", () => {
  const admin = usuario({ id: "ADMIN-001", rol: "ADMINISTRADOR", roles: ["ADMINISTRADOR"] });
  const otro = usuario({ id: "ADMIN-002", rol: "ADMINISTRADOR", roles: ["ADMINISTRADOR"] });
  const recepcion = usuario({ id: "RECEP-001" });
  assert.match(motivoParaNoDesactivar([admin, recepcion], "ADMIN-001", admin) ?? "", /propio/);
  assert.equal(motivoParaNoDesactivar([admin, recepcion], "ADMIN-001", recepcion), null);
  assert.equal(motivoParaNoDesactivar([admin, otro], "ADMIN-001", otro), null);
  assert.match(
    motivoParaNoDesactivar([admin, { ...otro, activo: false }], "RECEP-001", admin) ?? "",
    /último Administrador/,
  );
  // Activar siempre se puede.
  assert.equal(motivoParaNoDesactivar([admin], "ADMIN-001", { ...recepcion, activo: false }), null);
});

test("con contraseña temporal solo se muestra el cambio obligatorio", () => {
  assert.equal(debeCambiarContrasena(usuario({ debe_cambiar_contrasena: true })), true);
  assert.equal(debeCambiarContrasena(usuario({})), false);
});
