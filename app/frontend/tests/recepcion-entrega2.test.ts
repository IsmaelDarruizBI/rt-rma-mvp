/**
 * Recepción, entrega 2: REQ013 con REQ014. «Buscar cliente o equipo» en
 * Nueva Orden (D-1: cargar solo el cliente o cliente y equipo; D-2: avisos
 * informativos de Orden abierta y de IMEI en varios clientes), junto a
 * «Buscar datos», que sigue igual (VAL-19).
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra). Lo que
 * vive en componentes React se verifica sobre el código fuente.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";

import type {
  BusquedaClientes,
  ClienteBuscado,
  EquipoDeCliente,
  ModeloEquipo,
} from "../src/types/api.ts";
import {
  ESPERA_BUSQUEDA_MS,
  avisoImeiVariosClientes,
  avisoOrdenAbierta,
  avisoTruncado,
  clienteEncontradoDe,
  clienteParaFormulario,
  debeConsultar,
  equipoParaFormulario,
  etiquetaEquipo,
} from "../src/features/ordenes-reparacion/buscadorClientes.ts";
import { autocompletar } from "../src/features/ordenes-reparacion/autocompletarCliente.ts";

function fuente(archivo: string): string {
  return readFileSync(
    new URL(`../src/features/ordenes-reparacion/${archivo}`, import.meta.url),
    "utf8",
  );
}

const EQUIPO: EquipoDeCliente = {
  equipo_id: "EQ-0001",
  imei: "356789012345678",
  identificador_provisional: null,
  numero_serie: "F2LXK0001",
  marca: "Apple",
  modelo: "iPhone 15",
  variante: "Pro",
  color: "Negro",
  ultima_orden_id: "OR-0007",
  ultima_orden_en: "2026-11-02T14:00:00Z",
  orden_abierta_id: null,
  orden_abierta_otro_cliente: false,
  hay_orden_abierta: false,
};

const CLIENTE: ClienteBuscado = {
  cliente_id: "CL-0001",
  nombre: "Ana Pérez",
  dni: "30123456",
  telefono: "3415550000",
  email: "ana@example.com",
  ordenes: 2,
  ultima_orden_en: "2026-11-02T14:00:00Z",
  equipos: [EQUIPO],
};

const MODELOS: ModeloEquipo[] = [
  {
    id: "MOD-15",
    marca: "Apple",
    modelo: "iPhone 15",
    variante: null,
    numeros_modelo: [],
    nombre: "Apple iPhone 15",
  },
  {
    id: "MOD-15-PRO",
    marca: "Apple",
    modelo: "iPhone 15",
    variante: "Pro",
    numeros_modelo: ["A2848"],
    nombre: "Apple iPhone 15 Pro",
  },
];

/** Claves que nunca se recuperan de una Orden anterior (D-1). */
const PROHIBIDOS = [
  "pin",
  "observaciones",
  "trabajos",
  "precio",
  "precios",
  "pagos",
  "garantia",
  "garantias",
  "reparaciones",
  "falla_reportada",
  "notasInternas",
];

function sinProhibidos(objeto: object): void {
  const claves = JSON.stringify(objeto).toLowerCase();
  for (const prohibido of PROHIBIDOS) {
    assert.ok(!claves.includes(`"${prohibido.toLowerCase()}"`), `no debe llevar ${prohibido}`);
  }
}

describe("D-1: «Cargar solo el cliente»", () => {
  test("nombre, DNI y teléfono, y el cliente queda vinculado", () => {
    assert.deepEqual(clienteParaFormulario(CLIENTE), {
      clienteId: "CL-0001",
      nombreApellido: "Ana Pérez",
      telefono: "3415550000",
      dni: "30123456",
    });
  });

  test("sin campos prohibidos aunque la respuesta trajera de más", () => {
    const conDeMas = {
      ...CLIENTE,
      pin: "1234",
      observaciones: "pantalla rota",
      trabajos: [{ id: "T-1" }],
      pagos: [{ importe: 100 }],
      garantias: [{ id: "G-1" }],
    } as ClienteBuscado;
    const datos = clienteParaFormulario(conDeMas);
    sinProhibidos(datos);
    assert.deepEqual(Object.keys(datos).sort(), ["clienteId", "dni", "nombreApellido", "telefono"]);
  });

  test("sin DNI no inventa uno (se conserva el que esté escrito)", () => {
    assert.equal(clienteParaFormulario({ ...CLIENTE, dni: null }).dni, null);
  });

  test("reutiliza el patrón de conflictos de VAL-19 (Reemplazar o Mantener)", () => {
    const encontrado = clienteEncontradoDe(clienteParaFormulario(CLIENTE));
    assert.equal(encontrado.clienteId, "CL-0001");
    // Lo cargado a mano que difiere queda como conflicto.
    const conManual = autocompletar(
      encontrado,
      { nombreApellido: "Ana P.", telefono: "" },
      new Set(["nombreApellido"]),
    );
    assert.deepEqual(conManual.conflictos, ["nombreApellido"]);
    assert.deepEqual(conManual.aplicar, { telefono: "3415550000" });
    // Formulario vacío: se completa todo.
    const vacio = autocompletar(encontrado, { nombreApellido: "", telefono: "" }, new Set());
    assert.deepEqual(vacio, {
      aplicar: { nombreApellido: "Ana Pérez", telefono: "3415550000" },
      conflictos: [],
    });
  });
});

describe("D-1: «Cargar cliente y equipo»", () => {
  test("elige el Equipo conocido con su IMEI, modelo del catálogo y color", () => {
    const elegido = equipoParaFormulario(EQUIPO, MODELOS);
    assert.equal(elegido.equipoId, "EQ-0001");
    assert.equal(elegido.imei, "356789012345678");
    assert.equal(elegido.imeiNoDisponible, false);
    assert.equal(elegido.identificadorProvisional, null);
    assert.equal(elegido.equipo.modo, "catalogo");
    assert.equal(elegido.equipo.modeloId, "MOD-15-PRO");
    assert.equal(elegido.equipo.nombreModelo, "Apple iPhone 15 Pro");
    assert.equal(elegido.equipo.color, "Negro");
    sinProhibidos(elegido);
  });

  test("fuera del catálogo queda cargado a mano y editable", () => {
    const elegido = equipoParaFormulario(
      { ...EQUIPO, marca: "Nokia", modelo: "3310", variante: null, color: null },
      MODELOS,
    );
    assert.equal(elegido.equipo.modo, "manual");
    assert.equal(elegido.equipo.modeloId, null);
    assert.equal(elegido.equipo.marca, "Nokia");
    assert.equal(elegido.equipo.modelo, "3310");
    assert.equal(elegido.equipo.variante, "");
    assert.equal(elegido.equipo.color, "");
  });

  test("sin catálogo cargado, a mano", () => {
    assert.equal(equipoParaFormulario(EQUIPO, []).equipo.modo, "manual");
  });

  test("sin IMEI y con serie: vincula por la serie y conserva el provisional", () => {
    const elegido = equipoParaFormulario(
      { ...EQUIPO, imei: null, numero_serie: "SN-FICTICIO-1", identificador_provisional: "990000000000017" },
      MODELOS,
    );
    assert.equal(elegido.vinculable, true);
    assert.equal(elegido.equipoId, EQUIPO.equipo_id);
    assert.equal(elegido.imei, "");
    assert.equal(elegido.numeroSerie, "SN-FICTICIO-1");
    assert.equal(elegido.imeiNoDisponible, true);
    assert.equal(elegido.identificadorProvisional, "990000000000017");
  });

  test("sin IMEI ni serie: carga los datos sin vincular ni reusar el provisional", () => {
    const elegido = equipoParaFormulario(
      { ...EQUIPO, imei: null, numero_serie: null, identificador_provisional: "990000000000017" },
      MODELOS,
    );
    assert.equal(elegido.vinculable, false);
    assert.equal(elegido.equipoId, null);
    assert.equal(elegido.identificadorProvisional, null);
    assert.equal(elegido.imeiNoDisponible, false);
    assert.equal(elegido.equipo.marca, "Apple");
  });

  test("con IMEI vincula y lleva la serie si la tiene", () => {
    const elegido = equipoParaFormulario({ ...EQUIPO, numero_serie: "SN-2" }, MODELOS);
    assert.equal(elegido.vinculable, true);
    assert.equal(elegido.imei, EQUIPO.imei);
    assert.equal(elegido.numeroSerie, "SN-2");
  });

  test("la etiqueta del equipo", () => {
    assert.equal(etiquetaEquipo(EQUIPO), "Apple iPhone 15 Pro · Negro · IMEI 356789012345678");
    assert.equal(
      etiquetaEquipo({ ...EQUIPO, imei: null, identificador_provisional: "990000000000017", color: null }),
      "Apple iPhone 15 Pro · Provisional 990000000000017",
    );
    assert.equal(
      etiquetaEquipo({ ...EQUIPO, imei: null, variante: null }),
      "Apple iPhone 15 · Negro · Serie F2LXK0001",
    );
  });

  test("el formulario conserva la elección mientras el IMEI sea el cargado", () => {
    const listado = fuente("ListadoOrdenes.tsx");
    assert.match(listado, /vinculadoA=\{ingreso\.identidadDeBusqueda\}/);
    assert.match(listado, /equipoId: elegido\.equipoId/);
    assert.match(fuente("IdentidadEquipo.tsx"), /vinculadoA\.imei === imei/);
  });
});

describe("D-2: avisos informativos", () => {
  test("«⚠ Orden abierta: OR-xxxx» solo si el Equipo tiene una", () => {
    const sin = { orden_abierta_id: null, orden_abierta_otro_cliente: false, hay_orden_abierta: false };
    assert.equal(
      avisoOrdenAbierta({ ...sin, orden_abierta_id: "OR-0042", hay_orden_abierta: true }),
      "⚠ Orden abierta: OR-0042",
    );
    assert.equal(avisoOrdenAbierta(sin), null);
  });

  test("D-2 ampliado: la Orden abierta de otro cliente, con o sin su código", () => {
    const otro = { orden_abierta_id: "OR-0099", orden_abierta_otro_cliente: true, hay_orden_abierta: true };
    assert.equal(avisoOrdenAbierta(otro), "⚠ Este equipo tiene una Orden abierta de otro cliente: OR-0099");
    // Sin permiso de consultar Órdenes el backend no manda el código.
    assert.equal(
      avisoOrdenAbierta({ ...otro, orden_abierta_id: null }),
      "⚠ Este equipo tiene una Orden abierta de otro cliente",
    );
  });

  test("«IMEI asociado a N clientes» con criterio IMEI y más de uno", () => {
    assert.equal(
      avisoImeiVariosClientes({ criterio: "IMEI", clientes_con_imei: 3 }),
      "IMEI asociado a 3 clientes",
    );
    assert.equal(avisoImeiVariosClientes({ criterio: "IMEI", clientes_con_imei: 1 }), null);
    assert.equal(avisoImeiVariosClientes({ criterio: "IMEI", clientes_con_imei: null }), null);
    assert.equal(avisoImeiVariosClientes({ criterio: "NOMBRE", clientes_con_imei: 3 }), null);
  });

  test("aviso de resultados truncados", () => {
    assert.match(avisoTruncado({ truncado: true, limite: 20 }) ?? "", /primeros 20/);
    assert.equal(avisoTruncado({ truncado: false, limite: 20 }), null);
  });

  test("la búsqueda no bloquea: un Equipo con Orden abierta se carga igual", () => {
    const conAbierta = { ...EQUIPO, orden_abierta_id: "OR-0042", hay_orden_abierta: true };
    const elegido = equipoParaFormulario(conAbierta, MODELOS);
    assert.equal(elegido.equipoId, "EQ-0001");
    assert.ok(!("bloqueado" in elegido));
    // El alta no condiciona «Crear Orden» a los avisos de la búsqueda.
    const listado = fuente("ListadoOrdenes.tsx");
    const completo = listado.slice(
      listado.indexOf("  const completo ="),
      listado.indexOf("  // REQ013: el mismo permiso"),
    );
    assert.ok(completo.length > 0);
    assert.doesNotMatch(completo, /orden_abierta|clientes_con_imei|avisoOrdenAbierta/);
    // La ventana muestra los avisos, sin deshabilitar «Cargar cliente y equipo».
    const ventana = fuente("VentanaBuscadorClientes.tsx");
    assert.match(ventana, /avisoOrdenAbierta\(equipo\)/);
    assert.match(ventana, /avisoImeiVariosClientes\(resultado\)/);
    assert.doesNotMatch(ventana, /disabled=\{[^}]*ordenAbierta/);
  });

  test("una consulta vacía no se envía; el resto lo interpreta el backend", () => {
    assert.equal(debeConsultar(""), false);
    assert.equal(debeConsultar("   "), false);
    assert.equal(debeConsultar("ab"), true);
    assert.equal(ESPERA_BUSQUEDA_MS, 300);
    const respuesta: BusquedaClientes = {
      q: "ab",
      criterio: "INSUFICIENTE",
      mensaje: "Escribí al menos 3 letras.",
      limite: 20,
      truncado: false,
      clientes_con_imei: null,
      clientes: [],
    };
    assert.equal(avisoImeiVariosClientes(respuesta), null);
    assert.equal(avisoTruncado(respuesta), null);
  });
});

describe("El botón y «Consultar datos por DNI»", () => {
  test("«Buscar cliente o equipo» depende de CLIENTE_BUSCAR", () => {
    const listado = fuente("ListadoOrdenes.tsx");
    assert.match(
      listado,
      /puedeBuscarClientes =\s*actor !== null && puede\(actor, "CLIENTE_BUSCAR", \["RECEPCION", "ADMINISTRADOR"\]\)/,
    );
    assert.match(
      listado,
      /puedeBuscarClientes \? \(\s*<Boton\s+variante="secundario"\s+disabled=\{buscando\}\s+onClick=\{\(\) => setBuscadorAbierto\(true\)\}\s*>\s*Buscar cliente o equipo/,
    );
    // «Buscar datos» usa el mismo permiso (y además un DNI válido).
    assert.match(listado, /puedeBuscar = puedeBuscarClientes && dniNormalizado !== null && !buscando/);
  });

  test("«Consultar datos por DNI» (antes «Buscar datos») sigue existiendo, con la búsqueda por DNI y la fuente externa", () => {
    const listado = fuente("ListadoOrdenes.tsx");
    assert.match(listado, /"Consultar datos por DNI"/);
    assert.match(listado, /buscarClientePorDni\(dniNormalizado, actor\.id, externa\)/);
    assert.match(listado, /<RevisionDeDatos/);
    // «Crear Orden» sigue buscando el DNI antes de crear.
    assert.match(listado, /const encontrado = await buscar\(false\);/);
  });

  test("la ventana reutiliza Modal, precarga el DNI y se cierra al cargar", () => {
    const listado = fuente("ListadoOrdenes.tsx");
    assert.match(listado, /consultaInicial=\{dniNormalizado \?\? ""\}/);
    assert.match(listado, /function cargarCliente\(cliente: ClienteBuscado, conservarEquipo = false\) \{\s*const datos = clienteParaFormulario\(cliente\);/);
    assert.match(listado, /setBuscadorAbierto\(false\);/);
    const ventana = fuente("VentanaBuscadorClientes.tsx");
    assert.match(ventana, /import \{ Modal \} from "..\/..\/components\/Modal"/);
    assert.match(ventana, /evento\.key === "Enter"/);
    assert.match(ventana, /ESPERA_BUSQUEDA_MS/);
    assert.match(ventana, /resultado\.mensaje/);
    assert.match(ventana, /Cargar solo el cliente/);
    assert.match(ventana, /Cargar cliente y equipo/);
  });
});

describe("Revisión independiente de la Entrega 2", () => {
  test("«Cargar solo el cliente» no deja vínculos ni datos del cliente o equipo anterior", () => {
    const listado = fuente("ListadoOrdenes.tsx");
    const cuerpo = listado.slice(
      listado.indexOf("function cargarCliente("),
      listado.indexOf("function cargarClienteYEquipo("),
    );
    assert.match(cuerpo, /setClienteId\(null\);/);
    assert.match(cuerpo, /if \(!conservarEquipo && ingreso\.identidadDeBusqueda !== null\)/);
    assert.match(cuerpo, /equipoId: null,/);
    assert.match(cuerpo, /else if \(reemplazaCargado\) \{\s*setDni\(""\);/);
    assert.match(cuerpo, /if \(reemplazaCargado && !datos\.telefono\) setTelefono\(""\);/);
  });

  test("«Cargar cliente y equipo» lleva la serie y avisa si no se puede vincular", () => {
    const listado = fuente("ListadoOrdenes.tsx");
    assert.match(listado, /cargarCliente\(cliente, true\);/);
    assert.match(listado, /numeroSerie: elegido\.numeroSerie,/);
    assert.match(listado, /if \(!elegido\.vinculable\)/);
  });

  test("Enter cancela la espera pendiente; los botones tienen nombre accesible", () => {
    const ventana = fuente("VentanaBuscadorClientes.tsx");
    assert.match(ventana, /window\.clearTimeout\(temporizador\.current\)/);
    assert.match(ventana, /etiquetaAccesible=\{`Cargar solo el cliente \$\{cliente\.nombre\}`\}/);
    assert.match(ventana, /etiquetaAccesible=\{`Cargar \$\{cliente\.nombre\} y \$\{etiquetaEquipo\(equipo\)\}`\}/);
  });
});
