/**
 * Ingreso (ajustes funcionales, bloque 3): trabajo solicitado, verificación
 * de funcionalidades, «Crear y generar el comprobante» e IMEI no disponible.
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra).
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import type { DocumentoEmitido } from "../src/types/api.ts";
import {
  CANAL_PREDETERMINADO,
  comprobanteGenerado,
  datosAgregadosDelIngreso,
  esCoincidenciaDeImei,
  esIdentificadorProvisional,
  faltantesDelIngreso,
  identificacionDelEquipo,
  imeiRealCompleto,
  referenciaParaCheckin,
  respuestaDe,
  textoVerificacion,
  verificacionDe,
} from "../src/features/ordenes-reparacion/ingresoAjustes.ts";

test("DEC-AJ-05 y VAL-30: lo que el alta agrega a la recepción, sin la verificación", () => {
  assert.deepEqual(
    datosAgregadosDelIngreso({
      trabajoSolicitado: "  Cambiar la batería ",
      imeiNoDisponible: true,
    }),
    { trabajo_solicitado: "Cambiar la batería", imei_no_disponible: true },
  );
  assert.deepEqual(
    datosAgregadosDelIngreso({ trabajoSolicitado: "  ", imeiNoDisponible: false }),
    { trabajo_solicitado: null, imei_no_disponible: false },
  );
});

test("VAL-30: crear la Orden ya no pide la verificación (es el check-in)", () => {
  assert.deepEqual(faltantesDelIngreso({ observaciones: "No carga" }), []);
  assert.equal(faltantesDelIngreso({ observaciones: " " }).length, 1);
});

test("VAL-34: con el estado completo del formulario, aunque traiga la verificación vacía, nada la exige", () => {
  // Así llegaba desde «Nueva Orden» en uat1-rc3: el campo seguía en el
  // estado del formulario, vacío, y bloqueaba «Crear la orden».
  const formulario = {
    observaciones: "No carga. Rayón en la tapa.",
    verificacion: "",
    observacionesVerificacion: "",
    imei: "",
    identificadorProvisional: "PROV-0001",
  };
  assert.deepEqual(faltantesDelIngreso(formulario), []);
});

test("VAL-34 y VAL-22: «Nueva Orden» no pide la verificación ni muestra el párrafo del alta", () => {
  const fuente = readFileSync(
    new URL("../src/features/ordenes-reparacion/ListadoOrdenes.tsx", import.meta.url),
    "utf8",
  );
  assert.equal(fuente.includes("PreguntaVerificacion"), false);
  assert.equal(/\bverificacion\s*:/.test(fuente), false);
  assert.equal(fuente.includes("Crea la Orden sin trabajos"), false);
  assert.equal(fuente.includes("EXPLICACION_ALTA"), false);
});

test("DEC-AJ-07: Sí o No, y sin responder", () => {
  assert.equal(verificacionDe("SI"), true);
  assert.equal(verificacionDe("NO"), false);
  assert.equal(verificacionDe(""), null);
  assert.equal(respuestaDe(true), "SI");
  assert.equal(respuestaDe(false), "NO");
  assert.equal(respuestaDe(null), "");
  assert.equal(textoVerificacion(null), null);
  assert.equal(
    textoVerificacion({ funcionalidades_verificadas: null }),
    null,
  );
  assert.equal(
    textoVerificacion({
      funcionalidades_verificadas: false,
      observaciones_verificacion: "La pantalla no responde",
    }),
    "No. La pantalla no responde",
  );
  assert.equal(textoVerificacion({ funcionalidades_verificadas: true }), "Sí");
});

test("DEC-AJ-07: en el check-in de entrega es solo una referencia", () => {
  const texto = referenciaParaCheckin({ funcionalidades_verificadas: false });
  assert.match(texto, /Al ingresar/);
  assert.match(texto, /No/);
  assert.match(texto, /no reemplaza este check-in/);
  assert.match(referenciaParaCheckin(undefined), /no se registró/);
});

test("DEC-AJ-08: el canal predeterminado sigue siendo presencial", () => {
  // VAL-21 (DEC-AJ-30): el alta ya no elige comprobante por el trabajo
  // inicial; siempre recibe el equipo con el comprobante de recepción.
  assert.equal(CANAL_PREDETERMINADO, "PRESENCIAL");
});

test("DEC-AJ-08: el visor abre el comprobante recién generado", () => {
  const documento = (id: string, tipo: string) =>
    ({ id, tipo }) as unknown as DocumentoEmitido;
  const emitidos = [
    documento("OR-1-REC-01", "COMPROBANTE_RECEPCION"),
    documento("OR-1-ING-01", "COMPROBANTE_INGRESO"),
  ];
  assert.equal(
    comprobanteGenerado(emitidos, "COMPROBANTE_INGRESO")?.id,
    "OR-1-ING-01",
  );
  assert.equal(
    comprobanteGenerado(emitidos, "COMPROBANTE_RECEPCION")?.id,
    "OR-1-REC-01",
  );
  // El que ya estaba no se vuelve a abrir.
  assert.equal(
    comprobanteGenerado(emitidos, "COMPROBANTE_INGRESO", "OR-1-ING-01"),
    null,
  );
  assert.equal(comprobanteGenerado([], "COMPROBANTE_INGRESO"), null);
});

test("DEC-AJ-06: sin IMEI se identifica con el EQP, que no es un IMEI", () => {
  const sinImei = { id: "EQP-0123456789ab", imei: null };
  const provisorio = identificacionDelEquipo(sinImei, true);
  assert.equal(provisorio.provisorio, true);
  assert.match(provisorio.imei, /No disponible/);
  assert.match(provisorio.imei, /EQP-0123456789ab/);
  assert.match(provisorio.imei, /no es un IMEI/);
  assert.equal(identificacionDelEquipo(sinImei, false).provisorio, false);
  // VAL-01: con IMEI, el principal es el IMEI (antes devolvía solo imei y
  // provisorio).
  assert.deepEqual(
    identificacionDelEquipo({ id: "EQP-1", imei: "356789012345678" }, true),
    {
      imei: "356789012345678",
      provisorio: false,
      principal: "356789012345678",
      etiqueta: "IMEI",
    },
  );
});

test("VAL-01: el provisional es el identificador principal sin IMEI", () => {
  const equipo = {
    id: "EQP-1",
    imei: null,
    identificador_provisional: "006835608110859",
  };
  const identificacion = identificacionDelEquipo(equipo, true);
  assert.equal(identificacion.principal, "006835608110859");
  assert.equal(identificacion.etiqueta, "Identificador provisional");
  assert.equal(identificacion.provisorio, true);
  assert.match(identificacion.imei, /no es un IMEI/);
  // Con el IMEI real, manda el IMEI.
  assert.equal(
    identificacionDelEquipo({ ...equipo, imei: "490154203237518" }, true).principal,
    "490154203237518",
  );
});

test("VAL-01: un provisional nunca pasa por IMEI real", () => {
  assert.equal(esIdentificadorProvisional("006835608110859"), true);
  // Un IMEI válido (cumple Luhn) no es provisional, aunque empiece con 00.
  assert.equal(esIdentificadorProvisional("490154203237518"), false);
  assert.equal(esIdentificadorProvisional("001234567890123"), luhnInvalido("001234567890123"));
  assert.equal(imeiRealCompleto("006835608110859"), false);
});

test("VAL-01: el alta exige el IMEI o el identificador provisional", () => {
  const base = { observaciones: "No carga", verificacion: "SI" as const };
  assert.deepEqual(faltantesDelIngreso({ ...base, imei: "", identificadorProvisional: null }), [
    "cargar el IMEI o generar un identificador provisional",
  ]);
  assert.deepEqual(faltantesDelIngreso({ ...base, imei: "490154203237518" }), []);
  assert.deepEqual(
    faltantesDelIngreso({ ...base, imei: "", identificadorProvisional: "006835608110859" }),
    [],
  );
});

function luhnInvalido(numero: string): boolean {
  let suma = 0;
  [...numero].reverse().forEach((c, i) => {
    let d = Number(c);
    if (i % 2 === 1) {
      d *= 2;
      if (d > 9) d -= 9;
    }
    suma += d;
  });
  return suma % 10 !== 0;
}

test("DEC-AJ-06: el IMEI real y el aviso de otro equipo", () => {
  assert.equal(imeiRealCompleto(" "), false);
  assert.equal(imeiRealCompleto("356789012345678"), true);
  assert.equal(esCoincidenciaDeImei("CONFIRMACION_REQUERIDA"), true);
  assert.equal(esCoincidenciaDeImei("PRECONDICION_INVALIDA"), false);
});
