/**
 * Entrega 2 del UAT: PIN de desbloqueo (REQ002, DEC-AJ-85) y repuestos
 * fuera de la configuración (REQ006, DEC-AJ-86). Reglas de pantalla; la
 * API valida todo de nuevo.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { describe, test } from "node:test";

import { llevaClave } from "../src/api/idempotencia.ts";
import {
  accionDePieza,
  compatibilidadDeRepuesto,
  exigeMotivo,
  marcasDeRequisito,
  ordenarOpciones,
  ordenarRepuestos,
  pedidoDePieza,
  pedidoDeRepuesto,
  puedeAgregarRepuesto,
  puedeQuitarRepuesto,
} from "../src/features/ordenes-reparacion/piezas.ts";
import {
  MENSAJE_PIN_NO_DISPONIBLE,
  accionesPin,
  mensajeErrorPin,
  textoEstadoPin,
  validarPin,
} from "../src/features/ordenes-reparacion/reglasPin.ts";
import type { OpcionPieza, RequisitoInsumoDetalle } from "../src/types/api.ts";

const pendiente: RequisitoInsumoDetalle = {
  requisito_id: "REQ-1",
  categoria_id: "CAT-001",
  categoria_nombre: "Baterías",
  cantidad: "1",
  estado: "PENDIENTE",
  requisito_vigente: true,
  insumo_id: null,
  insumo_codigo: null,
  insumo_nombre: null,
  causa: null,
  compatibilidad_no_verificada: false,
  compatible_con_modelo: true,
  reservada: false,
  consumida: false,
  motivo: null,
  elegida_por: null,
  elegida_en: null,
};

const adicional: RequisitoInsumoDetalle = {
  ...pendiente,
  requisito_id: "ADICIONAL:INS-9",
  categoria_id: null,
  categoria_nombre: "Sin categoría",
  estado: "ELEGIDA",
  insumo_id: "INS-9",
  insumo_codigo: "INS-9",
  insumo_nombre: "Flex de carga",
  causa: "ADICIONAL",
  adicional: "INS-9",
};

const opcion = (id: string, cambios: Partial<OpcionPieza> = {}): OpcionPieza => ({
  id,
  codigo: id,
  nombre: `Pieza ${id}`,
  activo: true,
  disponible: "2",
  categoria_id: "CAT-001",
  fabricante_id: null,
  variante: null,
  codigo_fabricante: null,
  modelos_compatibles: ["MOD-1"],
  compatibilidad_no_verificada: false,
  elegida: false,
  ...cambios,
});

describe("PIN de desbloqueo (REQ002)", () => {
  test("acepta números y texto, recorta y limita a 64", () => {
    assert.deepEqual(validarPin("  1234 "), { pin: "1234", error: null });
    assert.equal(validarPin("patrón L").pin, "patrón L");
    assert.equal(validarPin("").pin, null);
    assert.equal(validarPin("x".repeat(65)).pin, null);
    assert.equal(validarPin("x".repeat(64)).pin, "x".repeat(64));
    assert.equal(validarPin("12\n34").pin, null);
  });

  const base = {
    registrado: true,
    puede_ver: true,
    puede_gestionar: true,
    equipo_en_servicio: true,
  };

  test("Recepción, Técnico y Coordinación gestionan; Administración solo ve", () => {
    assert.deepEqual(accionesPin(base), {
      ver: true,
      cargar: false,
      modificar: true,
      eliminar: true,
    });
    assert.deepEqual(accionesPin({ ...base, puede_gestionar: false }), {
      ver: true,
      cargar: false,
      modificar: false,
      eliminar: false,
    });
    assert.equal(accionesPin({ ...base, registrado: false }).cargar, true);
    assert.equal(accionesPin({ ...base, registrado: false }).ver, false);
  });

  test("con el equipo ya entregado o devuelto no se carga ni se cambia", () => {
    const fuera = { ...base, registrado: false, equipo_en_servicio: false };
    assert.deepEqual(accionesPin(fuera), {
      ver: false,
      cargar: false,
      modificar: false,
      eliminar: false,
    });
    assert.match(textoEstadoPin(fuera), /ya no está en el servicio/);
    assert.match(textoEstadoPin(base), /oculto/);
  });

  test("sin la clave de cifrado, un aviso claro", () => {
    assert.equal(mensajeErrorPin("PIN_NO_DISPONIBLE", "x"), MENSAJE_PIN_NO_DISPONIBLE);
    assert.equal(mensajeErrorPin("PERMISO_DENEGADO", "No."), "No.");
  });
});

describe("Repuestos fuera de la configuración (REQ006)", () => {
  test("las incompatibles van al final y exigen motivo", () => {
    const opciones = [
      opcion("B", { fuera_de_compatibilidad: true }),
      opcion("A"),
    ];
    assert.deepEqual(
      ordenarOpciones(opciones).map((o) => o.id),
      ["A", "B"],
    );
    assert.equal(exigeMotivo(pendiente, opciones[0]), true);
    assert.equal(exigeMotivo(pendiente, opciones[1]), false);
    const sinMotivo = pedidoDePieza(pendiente, opciones, "B", "");
    assert.equal(sinMotivo.pedido, null);
    assert.match(sinMotivo.error ?? "", /incompatible/);
    assert.equal(pedidoDePieza(pendiente, opciones, "B", "Única en stock").pedido?.motivo, "Única en stock");
  });

  test("un repuesto agregado no se sustituye: se quita si no se consumió", () => {
    assert.equal(accionDePieza("EN_PROGRESO", adicional, true), null);
    assert.equal(puedeQuitarRepuesto("EN_PROGRESO", adicional, true), true);
    assert.equal(puedeQuitarRepuesto("DEFINIDO", adicional, true), true);
    assert.equal(puedeQuitarRepuesto("EN_PROGRESO", { ...adicional, consumida: true }, true), false);
    assert.equal(puedeQuitarRepuesto("EN_PROGRESO", adicional, false), false);
    assert.equal(puedeQuitarRepuesto("COMPLETO", adicional, true), false);
    assert.equal(puedeQuitarRepuesto("EN_PROGRESO", pendiente, true), false);
  });

  test("marcas de un repuesto agregado e incompatible", () => {
    const textos = marcasDeRequisito({ ...adicional, fuera_de_compatibilidad: true }).map(
      (marca) => marca.texto,
    );
    assert.ok(textos.includes("Agregado fuera de la configuración"));
    assert.ok(textos.includes("Incompatible con este modelo"));
    assert.ok(!textos.includes("El tipo ya no lo pide"));
  });

  test("se agrega con el trabajo sin empezar o en curso", () => {
    assert.equal(puedeAgregarRepuesto("DEFINIDO", true), true);
    assert.equal(puedeAgregarRepuesto("EN_PROGRESO", true), true);
    assert.equal(puedeAgregarRepuesto("COMPLETO", true), false);
    assert.equal(puedeAgregarRepuesto("EN_PROGRESO", false), false);
  });

  const configurado = {
    id: "INS-1",
    disponible: "3",
    parametrizado: true,
    compatible_con_modelo: true,
  };
  const compatible = { ...configurado, id: "INS-2", parametrizado: false };
  const otro = { ...compatible, id: "INS-3", compatible_con_modelo: false };

  test("búsqueda: configurados, compatibles y el resto", () => {
    assert.deepEqual(
      ordenarRepuestos([otro, compatible, configurado]).map((r) => r.id),
      ["INS-1", "INS-2", "INS-3"],
    );
    assert.equal(compatibilidadDeRepuesto(configurado).texto, "Configurado para el trabajo");
    assert.equal(compatibilidadDeRepuesto(otro).texto, "Incompatible con este modelo");
  });

  test("configurado para el trabajo pero de otro modelo: advierte y exige motivo", () => {
    // Misma regla que el backend (revisión independiente, hallazgo 4).
    const deOtroModelo = { ...configurado, id: "INS-4", compatible_con_modelo: false };
    assert.equal(compatibilidadDeRepuesto(deOtroModelo).tono, "alerta");
    assert.match(pedidoDeRepuesto(deOtroModelo, "1", "").error ?? "", /indicá el motivo/);
    assert.equal(pedidoDeRepuesto(deOtroModelo, "1", "Urgente").pedido?.motivo, "Urgente");
  });

  test("agregar: motivo solo si es incompatible, cantidad positiva, sin repetir", () => {
    assert.deepEqual(pedidoDeRepuesto(compatible, "1", "").pedido, {
      insumo_id: "INS-2",
      cantidad: "1",
      motivo: null,
    });
    assert.equal(pedidoDeRepuesto(otro, "1", "").pedido, null);
    assert.equal(pedidoDeRepuesto(otro, "1", "Sirve igual").pedido?.motivo, "Sirve igual");
    assert.equal(pedidoDeRepuesto(compatible, "0", "").pedido, null);
    assert.equal(pedidoDeRepuesto(compatible, "1,5", "").pedido?.cantidad, "1.5");
    assert.match(pedidoDeRepuesto(compatible, "1", "", ["INS-2"]).error ?? "", /ya está/);
    assert.deepEqual(pedidoDeRepuesto(null, "1", ""), { pedido: null, error: null });
  });

  test("agregar y quitar llevan clave de idempotencia", () => {
    assert.equal(llevaClave("/api/orders/OR-1/details/DET-001/pieces/additional"), true);
    assert.equal(
      llevaClave("/api/orders/OR-1/details/DET-001/pieces/additional/INS-9/remove"),
      true,
    );
    assert.equal(llevaClave("/api/orders/OR-1/details/DET-001/pieces/catalog?texto=x"), false);
  });
});
