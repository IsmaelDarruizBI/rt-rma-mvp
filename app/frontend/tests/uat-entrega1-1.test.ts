/**
 * Ajustes del UAT, entrega 1.1 (P-41): REQ001.1 (anular en un paso),
 * REQ005.1 (editar los datos del equipo) y REQ010.1 («Ver solicitud»).
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { test } from "node:test";

import type { SolicitudCompra } from "../src/api/compras.ts";
import type { MotivoOperativo } from "../src/api/operativa.ts";
import type { Equipo } from "../src/types/api.ts";
import {
  alternarSolicitud,
  detalleSolicitud,
} from "../src/features/compras/solicitudes.ts";
import {
  CODIGOS_DE_SECCION,
  FORMULARIOS_DE_CUSTODIA,
} from "../src/features/ordenes-reparacion/acciones.ts";
import {
  MOTIVO_ANULACION_PREDETERMINADO,
  SIN_MOTIVO,
  etiquetaDelTexto,
  motivoCompleto,
  motivoPredeterminado,
} from "../src/features/ordenes-reparacion/motivos.ts";
import { cambiaElModelo } from "../src/features/ordenes-reparacion/modelosEquipo.ts";

const catalogo: MotivoOperativo[] = [
  {
    codigo: "CANC-CLIENTE",
    tipo: "CANCELACION",
    nombre: "Cliente confirma y luego cancela",
    activo: true,
    requiere_descripcion: false,
  },
  {
    codigo: "CANC-OTRO",
    tipo: "CANCELACION",
    nombre: "Otro",
    activo: true,
    requiere_descripcion: true,
  },
];

// --- REQ001.1 ----------------------------------------------------------------

test("REQ001.1: propone «Cliente confirma y luego cancela» y alcanza para anular", () => {
  const elegido = motivoPredeterminado(catalogo, MOTIVO_ANULACION_PREDETERMINADO);
  assert.deepEqual(elegido, { codigo: "CANC-CLIENTE", texto: "" });
  // Sin observaciones el botón queda habilitado.
  assert.equal(motivoCompleto(catalogo, elegido), true);
  assert.equal(
    etiquetaDelTexto(catalogo, elegido, "Motivo", "Observaciones (opcional)"),
    "Observaciones (opcional)",
  );
});

test("REQ001.1: los demás motivos siguen con sus reglas", () => {
  const otro = { codigo: "CANC-OTRO", texto: "" };
  assert.equal(motivoCompleto(catalogo, otro), false);
  assert.equal(
    etiquetaDelTexto(catalogo, otro, "Motivo", "Observaciones (opcional)"),
    "Descripción (obligatoria)",
  );
  // Sin la etiqueta propia, las demás pantallas siguen diciendo «Detalle».
  assert.equal(
    etiquetaDelTexto(catalogo, { codigo: "CANC-CLIENTE", texto: "" }, "Motivo"),
    "Detalle (opcional)",
  );
});

test("REQ001.1: sin el motivo vigente (o sin catálogo) no se propone ninguno", () => {
  assert.deepEqual(motivoPredeterminado([], MOTIVO_ANULACION_PREDETERMINADO), SIN_MOTIVO);
  const inactivo = catalogo.map((m) => ({ ...m, activo: false }));
  assert.deepEqual(
    motivoPredeterminado(inactivo, MOTIVO_ANULACION_PREDETERMINADO),
    SIN_MOTIVO,
  );
  // Entonces vale el texto libre obligatorio de siempre.
  assert.equal(motivoCompleto([], SIN_MOTIVO), false);
});

// --- REQ005.1 ----------------------------------------------------------------

test("REQ005.1: «Editar datos del equipo» tiene su formulario en Cliente y equipo", () => {
  assert.ok(FORMULARIOS_DE_CUSTODIA.has("EDITAR_DATOS_EQUIPO"));
  assert.ok(CODIGOS_DE_SECCION.has("EDITAR_DATOS_EQUIPO"));
});

test("REQ005.1: avisa antes de guardar solo si cambia el modelo", () => {
  const equipo: Equipo = {
    id: "EQP-1",
    marca: "Apple",
    modelo: "iPhone 14",
    variante: null,
    falla_reportada: "No carga.",
    imei: null,
    numero_serie: null,
    modelo_tecnico_id: "MOD-0014",
  };
  assert.equal(cambiaElModelo(equipo, null), false);
  assert.equal(cambiaElModelo(equipo, { modelo_tecnico_id: "MOD-0014", color: "Negro" }), false);
  assert.equal(cambiaElModelo(equipo, { modelo_tecnico_id: "MOD-0015", color: null }), true);
  // A mano, sin modelo técnico: deja el que tenía.
  assert.equal(
    cambiaElModelo(equipo, { marca: "Apple", modelo: "iPhone 14", variante: null, color: null }),
    true,
  );
  const manual: Equipo = { ...equipo, modelo_tecnico_id: null };
  assert.equal(
    cambiaElModelo(manual, { marca: " apple ", modelo: "iPhone 14", variante: null, color: "Rojo" }),
    false,
  );
  assert.equal(
    cambiaElModelo(manual, { marca: "Apple", modelo: "iPhone 14", variante: "Pro", color: null }),
    true,
  );
});

// --- REQ010.1 ----------------------------------------------------------------

const solicitud: SolicitudCompra = {
  id: "SOL-001",
  insumo_id: "INS-001",
  cantidad: "2",
  origen: "FALTANTE",
  motivo: "Faltante para ORD-0001.",
  ordenes: ["ORD-0001"],
  usuario_id: "RECEP-001",
  fecha: "2026-12-09T12:00:00Z",
  estado: "PENDIENTE",
  orden_compra_id: null,
  descartada_por: null,
  motivo_descarte: null,
};
const insumos = [
  {
    id: "INS-001",
    codigo: "BAT-IP14",
    stock_fisico: "3",
    reservado: "1",
    disponible: "2",
    en_camino: "5",
  },
];

test("REQ010.1: «Ver solicitud» muestra el detalle y el stock de hoy", () => {
  const filas = Object.fromEntries(
    detalleSolicitud(solicitud, insumos, () => "Batería iPhone 14", () => "09/12/2026").map(
      (f) => [f.etiqueta, f.valor],
    ),
  );
  assert.deepEqual(filas, {
    Producto: "Batería iPhone 14",
    SKU: "BAT-IP14",
    "Cantidad solicitada": "2",
    "Solicitada por": "RECEP-001",
    Fecha: "09/12/2026",
    Origen: "Por faltante",
    "Motivo y observaciones": "Faltante para ORD-0001.",
    Órdenes: "ORD-0001",
    "Stock físico": "3",
    Reservado: "1",
    Disponible: "2",
    "En camino": "5",
    Estado: "Pendiente",
  });
});

test("REQ010.1: sin el insumo no inventa stock", () => {
  const filas = detalleSolicitud(solicitud, [], (id) => id, (iso) => iso);
  assert.ok(filas.some((f) => f.etiqueta === "Stock" && f.valor === "sin datos"));
  assert.ok(!filas.some((f) => f.etiqueta === "Disponible"));
  assert.equal(filas.find((f) => f.etiqueta === "SKU")?.valor, "INS-001");
});

test("REQ010.1: ver la solicitud no cambia lo tildado ni las cantidades", () => {
  const estado = alternarSolicitud({ lineas: [], incluidas: [] }, solicitud, true, "100");
  const copia = structuredClone(estado);
  detalleSolicitud(solicitud, insumos, (id) => id, (iso) => iso);
  assert.deepEqual(estado, copia);
});
