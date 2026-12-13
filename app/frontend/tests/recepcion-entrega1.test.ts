/**
 * Recepción, entrega 1: REQ007.1 y REQ007.2 (orden de los campos de Nueva
 * Orden), REQ007.4 (sin seña), REQ002.1 (PIN visible, D-9) y REQ016
 * (WhatsApp desde la Orden de Recepción, D-10 y D-11).
 *
 * Se ejecuta con `npm test` (node --test, sin dependencias extra). Lo que
 * vive en componentes React se verifica sobre el código fuente.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";

import type {
  ContenidoAutorizacion,
  ContenidoIngreso,
  ContenidoRecepcion,
} from "../src/types/api.ts";
import {
  TELEFONO_INVALIDO_WHATSAPP,
  mensajeComprobante,
  mensajeOrdenRecepcion,
  whatsappOrdenRecepcion,
} from "../src/features/ordenes-reparacion/whatsapp.ts";
import { ATRIBUTOS_CAMPO_PIN } from "../src/features/ordenes-reparacion/reglasPin.ts";

function fuente(archivo: string): string {
  return readFileSync(
    new URL(`../src/features/ordenes-reparacion/${archivo}`, import.meta.url),
    "utf8",
  );
}

/** El tramo de `FormularioNuevaOrden` que se renderiza. */
function renderDelAlta(): string {
  const codigo = fuente("ListadoOrdenes.tsx");
  const inicio = codigo.indexOf("export function FormularioNuevaOrden(");
  assert.ok(inicio > 0);
  const render = codigo.indexOf("  return (", inicio);
  assert.ok(render > inicio);
  return codigo.slice(render);
}

/** Las posiciones de cada marca, que deben ir en ese orden. */
function enOrden(texto: string, marcas: string[]): void {
  const posiciones = marcas.map((marca) => {
    const posicion = texto.indexOf(marca);
    assert.ok(posicion >= 0, `falta ${marca}`);
    return posicion;
  });
  for (let i = 1; i < posiciones.length; i += 1) {
    assert.ok(
      posiciones[i - 1] < posiciones[i],
      `${marcas[i - 1]} debe ir antes de ${marcas[i]}`,
    );
  }
}

describe("REQ007.1 y REQ007.2: orden de los campos de Nueva Orden", () => {
  test("cliente: nombre y apellido, DNI con «Buscar datos», teléfono", () => {
    enOrden(renderDelAlta(), [
      '<Campo etiqueta="Nombre y apellido">',
      "<BusquedaPorDni",
      "<CampoDni",
      '<Campo etiqueta="Teléfono">',
    ]);
  });

  test("equipo: IMEI, marca/modelo/variante, color y PIN; después, el ingreso", () => {
    const render = renderDelAlta();
    enOrden(render, [
      '<Campo etiqueta="Teléfono">',
      "<CamposIdentificacionEquipo",
      "<SelectorEquipo",
      "despuesDelColor={puedeCargarPin ? <PinDelAlta",
      "<CamposIngreso",
      "<SeccionesAlta",
    ]);
    // El PIN sigue sujeto a PIN_DESBLOQUEO_GESTIONAR.
    assert.match(fuente("ListadoOrdenes.tsx"), /puedeCargarPin = puede\(actor, "PIN_DESBLOQUEO_GESTIONAR"/);
    // Marca, modelo y variante, y luego el color; el PIN va a continuación.
    enOrden(fuente("SelectorEquipo.tsx"), [
      '<Campo etiqueta="Marca">',
      '<Campo etiqueta="Modelo">',
      '<Campo etiqueta="Variante (si tiene)">',
      '<Campo etiqueta="Color (opcional)">',
      "{despuesDelColor}",
    ]);
  });

  test("el IMEI va con el provisional y la búsqueda del equipo; el serie sigue oculto en Cliente Externo", () => {
    const codigo = fuente("ListadoOrdenes.tsx");
    const inicio = codigo.indexOf("function CamposIdentificacionEquipo(");
    const fin = codigo.indexOf("function CamposIngreso(");
    assert.ok(inicio > 0 && fin > inicio);
    const bloque = codigo.slice(inicio, fin);
    enOrden(bloque, [
      "IMEI (obligatorio, o un identificador provisional)",
      "Generar identificador provisional",
      "{!clienteExterno && (",
      '<Campo etiqueta="N.º de serie (si tiene)">',
      "<SelectorIdentidad",
    ]);
    // Observaciones, trabajo solicitado y notas internas quedan después.
    const resto = codigo.slice(fin, codigo.indexOf("interface DatosElegidos"));
    enOrden(resto, [
      "Observaciones del equipo",
      "Trabajo solicitado por el cliente",
      "Notas internas",
    ]);
  });
});

describe("REQ007.4: Nueva Orden sin seña", () => {
  test("el formulario no tiene seña, medios de pago ni saldo", () => {
    const alta = fuente("SeccionesAlta.tsx");
    assert.doesNotMatch(alta, /Seña|SenaEnAlta|medios|Saldo/);
    assert.match(alta, /Total estimado/);
    const listado = fuente("ListadoOrdenes.tsx");
    assert.doesNotMatch(listado, /listarMediosPago|SENA_VACIA|setSena/);
  });
});

describe("REQ002.1 (D-9): PIN visible", () => {
  test("en la Orden, el valor se pide solo y no hay botón «Ver»", () => {
    const pin = fuente("PinDesbloqueo.tsx");
    assert.match(pin, /valorPin\(orden\.id, actorId\)/);
    assert.doesNotMatch(pin, />\s*Ver\s*</);
    assert.doesNotMatch(pin, /Ocultar/);
    // Se limpia al cambiar de Orden o de usuario.
    assert.match(pin, /\[orden\.id, actorId, puedeVerValor, cambioPin\]/);
  });

  test("al cargar o modificar, y en el alta, el campo es de texto visible sin autocompletar", () => {
    // Confirmado el 13/12: D-9 incluye el ingreso del PIN.
    assert.equal(ATRIBUTOS_CAMPO_PIN.type, "text");
    assert.equal(ATRIBUTOS_CAMPO_PIN.autoComplete, "off");
    assert.equal(ATRIBUTOS_CAMPO_PIN["data-lpignore"], "true");
    assert.equal(ATRIBUTOS_CAMPO_PIN["data-1p-ignore"], "true");
    // El nombre no sugiere una contraseña ni un PIN al navegador.
    assert.doesNotMatch(ATRIBUTOS_CAMPO_PIN.name, /pin|pass|contras/i);
    for (const archivo of ["PinDesbloqueo.tsx", "SeccionesAlta.tsx"]) {
      const codigo = fuente(archivo);
      assert.doesNotMatch(codigo, /"password"/, archivo);
      assert.match(codigo, /\{\.\.\.ATRIBUTOS_CAMPO_PIN\}/, archivo);
    }
    assert.doesNotMatch(fuente("PinDesbloqueo.tsx"), /Mostrar lo que escribo/);
  });

  test("al cerrar la sección o cambiar de Orden no queda el PIN anterior", () => {
    const pin = fuente("PinDesbloqueo.tsx");
    // Otra Orden: se borran el estado y el valor antes de leer la nueva.
    assert.match(pin, /setEstado\(null\);\s*setVisible\(null\);\s*\}, \[orden\.id\]\);/);
    // Sección cerrada: no se pide, y al cerrarla se borra lo mostrado.
    assert.match(pin, /accionesPin\(estado\)\.ver && seccionAbierta/);
    assert.match(pin, /closest\("details"\)\?\.open === false\) return;/);
    assert.match(pin, /vigente = false;\s*setVisible\(null\);/);
  });
});

describe("Documentos: descripción sin la seña del alta", () => {
  test("la Orden de Recepción ya no se describe con «seña y saldo»", () => {
    const documentos = fuente("DocumentosOrden.tsx");
    assert.doesNotMatch(documentos, /garantía,\s*seña y saldo/);
    assert.match(documentos, /y lo pagado y el saldo, si hay pagos/);
  });
});

const EMPRESA = {
  nombre: "Rosario Tecno",
  razon_social: null,
  cuit: null,
  direccion: null,
  telefono: null,
  email: null,
  condiciones_garantia: null,
};

const RECEPCION: ContenidoRecepcion = {
  tipo: "COMPROBANTE_RECEPCION",
  formato: "orden-recepcion-1",
  empresa: EMPRESA,
  orden_id: "OR-000123",
  origen: "CLIENTE_EXTERNO",
  fecha_ingreso: "2026-12-10T12:00:00Z",
  cliente: { id: "CLI-1", nombre_apellido: "Ana Pérez", telefono: "0341 15 555-1234", email: null },
  referencia_rt: null,
  equipo: {
    id: "EQ-1",
    marca: "Samsung",
    modelo: "Galaxy S23",
    variante: "Ultra",
    falla_reportada: "No enciende.",
    imei: null,
    numero_serie: null,
  },
  orden_origen_id: null,
  detalles_reclamados: [],
  estado_fisico: null,
  accesorios: [],
  observaciones: "No enciende.",
  notas: [],
  registrado_por: null,
  registrado_en: null,
  recepcion_fisica: "EN_CUSTODIA",
  confirmada_por: null,
  confirmada_en: null,
  leyenda: "No es un comprobante de pago.",
};

const MENSAJE_APROBADO =
  "¡Hola, Ana Pérez! Te confirmamos que recibimos tu Samsung Galaxy S23 Ultra para reparación.\n" +
  "Tu número de orden es OR-000123.\n" +
  "Te estaremos informando sobre el avance de tu reparación.\n" +
  "¡Gracias por confiar en Rosario Tecno!";

describe("REQ016: WhatsApp desde la Orden de Recepción", () => {
  test("sin reparaciones: el mensaje aprobado y no falla", () => {
    // Antes `contenido.trabajos` era undefined y compartir fallaba.
    assert.equal(mensajeOrdenRecepcion(RECEPCION), MENSAJE_APROBADO);
    assert.equal(mensajeComprobante(RECEPCION), MENSAJE_APROBADO);
  });

  test("con reparaciones (formato de la Orden de Recepción): el mismo mensaje, sin «ingreso y autorización»", () => {
    const ingreso: ContenidoIngreso = {
      ...RECEPCION,
      tipo: "COMPROBANTE_INGRESO",
      checkin: null,
      trabajos: [
        {
          detalle_id: "DET-001",
          tipo_reparacion_id: "TR-001",
          nombre: "Cambio de batería",
          precio: "85000",
          detalle_origen_id: null,
          version_definicion: 1,
          autorizado_en: "2026-12-10T12:30:00Z",
          canal: "PRESENCIAL",
          registrado_por: null,
        },
      ],
      subtotal: "85000",
      descuento: null,
      total: "85000",
    } as ContenidoIngreso;
    const mensaje = mensajeComprobante(ingreso);
    assert.equal(mensaje, MENSAJE_APROBADO);
    assert.doesNotMatch(mensaje, /ingreso y autorización|enviado|pago/);
  });

  test("sin equipo identificable dice «equipo»; la empresa es siempre el literal aprobado", () => {
    const sinEquipo = {
      ...RECEPCION,
      equipo: { ...RECEPCION.equipo, marca: "", modelo: "", variante: null },
      empresa: { ...EMPRESA, nombre: "Otra Empresa S.R.L." },
    };
    const mensaje = mensajeOrdenRecepcion(sinEquipo);
    assert.match(mensaje, /recibimos tu equipo para reparación\./);
    // D-10: el texto aprobado dice «Rosario Tecno», con cualquier configuración.
    assert.match(mensaje, /¡Gracias por confiar en Rosario Tecno!$/);
    // REQ005: el nombre vigente del cliente reemplaza al del documento.
    assert.match(mensajeOrdenRecepcion(RECEPCION, "Nombre Corregido"), /^¡Hola, Nombre Corregido!/);
    // La marca no se repite si el modelo ya la trae.
    const conMarca = {
      ...RECEPCION,
      equipo: { ...RECEPCION.equipo, marca: "Apple", modelo: "Apple iPhone 14", variante: null },
    };
    assert.match(mensajeOrdenRecepcion(conMarca), /recibimos tu Apple iPhone 14 para/);
  });

  test("el enlace va al teléfono normalizado del cliente con el mensaje", () => {
    const { enlace, error } = whatsappOrdenRecepcion(RECEPCION, undefined);
    assert.equal(error, null);
    assert.equal(
      enlace,
      `https://wa.me/5493415551234?text=${encodeURIComponent(MENSAJE_APROBADO)}`,
    );
    // El teléfono vigente del cliente (REQ005) tiene prioridad.
    assert.match(whatsappOrdenRecepcion(RECEPCION, "+54 9 11 1234-5678").enlace ?? "", /^https:\/\/wa\.me\/5491112345678\?/);
  });

  test("teléfono inválido: no se abre WhatsApp sin destinatario", () => {
    for (const telefono of ["341-1", "000 000 0000", ""]) {
      assert.deepEqual(whatsappOrdenRecepcion(RECEPCION, telefono), {
        enlace: null,
        error: TELEFONO_INVALIDO_WHATSAPP,
      });
    }
    const sinCliente = { ...RECEPCION, cliente: null };
    assert.equal(whatsappOrdenRecepcion(sinCliente, undefined).enlace, null);
    assert.match(mensajeOrdenRecepcion(sinCliente), /^¡Hola! Te confirmamos/);
  });

  test("el comprobante de autorización conserva su mensaje", () => {
    const autorizacion = {
      ...RECEPCION,
      tipo: "COMPROBANTE_AUTORIZACION",
      formato: null,
      trabajos: [],
      total_autorizado: "0",
    } as unknown as ContenidoAutorizacion;
    assert.match(mensajeComprobante(autorizacion), /comprobante de autorización de la orden OR-000123/);
  });

  test("el visor ofrece «Enviar WhatsApp» en la Orden de Recepción y abre wa.me", () => {
    const documentos = fuente("DocumentosOrden.tsx");
    assert.match(documentos, /ordenDeRecepcion \? \(/);
    assert.match(documentos, /Enviar WhatsApp/);
    assert.match(documentos, /whatsappOrdenRecepcion\(/);
    assert.match(documentos, /window\.open\(enlace, "_blank", "noopener"\)/);
    // Con "noopener" no se sabe si se abrió: aviso neutro con enlace de respaldo.
    assert.match(documentos, /Si WhatsApp no se abrió, usá este enlace/);
    assert.doesNotMatch(documentos, /Se abrió WhatsApp con el mensaje/);
    // Abrir WhatsApp no confirma el envío.
    assert.doesNotMatch(documentos, /[«"]Enviado|se envió el mensaje/i);
  });
});
