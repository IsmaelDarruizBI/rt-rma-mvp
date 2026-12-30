/**
 * Reglas puras de presentación de las acciones de una Orden.
 *
 * Qué acciones puede ejecutar el usuario lo decide `puedeEjecutar` (la
 * misma regla de siempre); acá solo se ordena lo que ya está habilitado:
 * qué va en la barra superior, qué va al menú «Más acciones» y qué queda
 * pendiente. Ninguna regla de negocio nueva: tareas, avisos y acciones
 * los manda el backend en la Orden.
 *
 * Sin React ni DOM: se prueba con node --test.
 */

import type { Accion, Orden, Usuario } from "../../types/api";
import { puedeEjecutar } from "./permisos.ts";

/**
 * Acciones excepcionales: van al menú «Más acciones», aparte del flujo
 * normal. Si una resuelve la tarea actual (interrumpir junto a completar,
 * forzar sin stock al esperar repuestos) va con su tarea.
 */
export const CODIGOS_ESPECIALES = new Set([
  "INTERRUMPIR_EJECUCION",
  "REQUIERE_REDEFINICION",
  "OVERRIDE_RECURSOS",
  "LIBERAR_ORDEN",
  "LIBERAR_ORDEN_AJENA",
  "CANCELAR_DETALLE",
  "MODIFICAR_PRECIO",
  "CANCELAR_ORDEN",
  "DESISTIR_DETALLE",
  "DESISTIR_TODO",
  "REGISTRAR_EQUIPO_NO_RECIBIDO",
  // DC31: devolver sin reparar es la tarea de una Orden sin trabajos
  // vigentes; en cualquier otro caso, una situacion especial.
  "REGISTRAR_DEVOLUCION",
  "ANULAR_PAGO",
  "INICIAR_GARANTIA_RMA",
  "ESPERAR_RECURSOS",
]);

/**
 * UX-09: acciones de UN trabajo que se ofrecen en ese trabajo (no en «Más
 * acciones»). Mismo comando, motivo y restricciones: solo cambia el lugar.
 * «Cancelar la Orden» sigue en «Más acciones».
 */
export const CODIGOS_DEL_TRABAJO = new Set(["CANCELAR_DETALLE", "MODIFICAR_PRECIO"]);

/** Opción secundaria de una tarea (interrumpir junto a completar). */
export const CODIGOS_SECUNDARIOS = new Set(["INTERRUMPIR_EJECUCION"]);

/**
 * VAL-03/04/08 (DEC-AJ-17): «+ Trabajo». La primera de estas acciones que
 * el usuario puede ejecutar ocupa el botón; si tiene más de una (raro), las
 * otras van al menú. Cada una sigue siendo su comando de siempre.
 */
export const CODIGOS_TRABAJO = [
  "AGREGAR_DETALLE",
  "AGREGAR_TRABAJO_RECEPCION",
  "AGREGAR_DETALLE_DESDE_REVISION",
  "AGREGAR_TRABAJO_ADICIONAL",
] as const;

/**
 * VAL-17 (DEC-AJ-26): «Finalizar la definición», el botón principal de la
 * barra mientras la carga de trabajos está abierta. En el ingreso inicial
 * de Cliente Externo es generar el comprobante de ingreso (mismo efecto,
 * VAL-18).
 */
export const CODIGOS_FINALIZAR = [
  "FINALIZAR_DEFINICION",
  "GENERAR_COMPROBANTE_INGRESO",
] as const;

/** VAL-04: «+ Observación». */
export const CODIGO_OBSERVACION = "AGREGAR_OBSERVACION_RECEPCION";

/** VAL-08: la cruz de la barra (pide confirmación en su ventana). */
export const CODIGO_CANCELAR_ORDEN = "CANCELAR_ORDEN";

/**
 * VAL-05: acciones que viven en su sección, con su botón ahí, y no en la
 * barra ni en el menú. Siguen registradas: «Pendientes» las abre igual.
 */
export const CODIGOS_DE_SECCION = new Set([
  "REGISTRAR_PAGO", // Cobros
  "REGISTRAR_IMEI_REAL", // Cliente y equipo
  "EDITAR_DATOS_EQUIPO", // Cliente y equipo (P-41, REQ005.1)
  "CORREGIR_DATOS_INGRESO", // Cliente y equipo (REQ017, F1)
  "EMITIR_COMPROBANTE_RECEPCION", // Documentos (Comprobantes)
  // VAL-14: «+ Descuento» en Cobros (descuento o cortesía).
  "APLICAR_DESCUENTO",
  "OTORGAR_CORTESIA",
]);

/**
 * VAL-14 (DEC-AJ-25): descuento y cortesía son una sola acción en Cobros,
 * «+ Descuento», que abre el formulario unificado (cada clase con su
 * permiso). En la interfaz se llama «Descuento».
 */
export const CODIGOS_DESCUENTO = new Set(["APLICAR_DESCUENTO", "OTORGAR_CORTESIA"]);
export const NOMBRE_DESCUENTO = "Descuento";

/**
 * VAL-13 (DEC-AJ-25): el backend las publica una por trabajo, pero en el
 * menú van una sola vez: su formulario elige el trabajo.
 */
export const CODIGOS_UNA_VEZ_EN_MENU = new Set(["AJUSTAR_GARANTIA"]);

/** Los trabajos para los que la Orden ofrece esa acción, en orden. */
export function trabajosDeLaAccion(orden: Orden, codigo: string): string[] {
  return accionesDeLaOrden(orden)
    .filter((accion) => accion.codigo === codigo && accion.detalle_id)
    .map((accion) => accion.detalle_id as string);
}

/** VAL-05: siempre en «Otras acciones», aunque sea la tarea pendiente. */
export const CODIGOS_SOLO_MENU = new Set(["REGISTRAR_DEVOLUCION"]);

/**
 * Pasos recomendados que no son una tarea del backend: si el usuario puede
 * hacerlos, se muestran como un pendiente propio. Generar el comprobante de
 * autorización sigue a registrar la autorización del cliente.
 */
export const PASOS_RECOMENDADOS: Record<
  string,
  { titulo: string; motivo: string }
> = {
  EMITIR_COMPROBANTE_AUTORIZACION: {
    titulo: "Generar el comprobante de autorización",
    motivo:
      "Para enviarle al cliente los trabajos que autorizó (no es un " +
      "comprobante de pago).",
  },
};

export function claveDeAccion(accion: Accion): string {
  return [
    accion.codigo,
    accion.detalle_id ?? "",
    accion.ejecucion_id ?? "",
    accion.pago_id ?? "",
  ].join("|");
}

/**
 * Las acciones de la custodia que tienen su formulario en «Cliente y
 * equipo» (`CustodiaOrden`) o en «Documentos» (`DocumentosOrden`). Toda
 * acción que el backend publica en `acciones_custodia` tiene que estar acá
 * o ser el check-in de `checkinDeCustodia`: si no, su botón no abre nada
 * (VAL-36).
 */
export const FORMULARIOS_DE_CUSTODIA = new Set([
  "REGISTRAR_DATOS_RECEPCION",
  "CONFIRMAR_RECEPCION",
  "REGISTRAR_EQUIPO_NO_RECIBIDO",
  "REGISTRAR_IMEI_REAL",
  "EDITAR_DATOS_EQUIPO",
  "CORREGIR_DATOS_INGRESO",
  "AGREGAR_OBSERVACION_RECEPCION",
  "EMITIR_COMPROBANTE_RECEPCION",
  // REQ024 (DEC-AJ-100): en «Cliente y equipo» (IndicadorGarantia).
  "MARCAR_INDICADOR_GARANTIA",
]);

/**
 * VAL-36: el check-in que el backend publica con la custodia, desde el alta
 * hasta que la reparación está lista (VAL-30). Con la reparación lista
 * llega en las acciones del proceso y esto devuelve `null`: ahí su
 * formulario ya lo monta «AccionesOrden», como antes.
 */
export function checkinDeCustodia(
  orden: Pick<Orden, "acciones_custodia" | "acciones_disponibles">,
): Accion | null {
  if (orden.acciones_disponibles.some((a) => a.codigo === "REGISTRAR_CHECKIN")) {
    return null;
  }
  return orden.acciones_custodia.find((a) => a.codigo === "REGISTRAR_CHECKIN") ?? null;
}

/**
 * Las acciones cuyo formulario dibuja «AccionesOrden»: las del proceso
 * (salvo el pago, en «Cobros», y el comprobante de ingreso, en
 * «Documentos») y, VAL-36, el check-in de la custodia. Su botón está en
 * «Cliente y equipo» y abre esta misma ventana: sin el formulario
 * registrado, el clic no hacía nada.
 */
export function accionesConFormularioDelFlujo(
  orden: Pick<Orden, "acciones_custodia" | "acciones_disponibles">,
): Accion[] {
  const flujo = orden.acciones_disponibles.filter(
    (accion) =>
      accion.codigo !== "REGISTRAR_PAGO" &&
      accion.codigo !== "GENERAR_COMPROBANTE_INGRESO",
  );
  const checkin = checkinDeCustodia(orden);
  return checkin ? [...flujo, checkin] : flujo;
}

/**
 * Las acciones registradas que van a la barra. El check-in de la custodia
 * se abre desde «Cliente y equipo» (VAL-30) y desde «Pendientes»; no ocupa
 * un lugar en la barra antes de que la reparación esté lista.
 */
export function registradasParaLaBarra<T extends { accion: Accion }>(
  registradas: T[],
  orden: Pick<Orden, "acciones_custodia" | "acciones_disponibles">,
): T[] {
  const checkin = checkinDeCustodia(orden);
  if (!checkin) return registradas;
  const clave = claveDeAccion(checkin);
  return registradas.filter((item) => claveDeAccion(item.accion) !== clave);
}

/**
 * D-G12 (DEC-AJ-93): una Orden interna RT no tiene garantía comercial; la
 * pantalla nunca ofrece ajustarla (el backend tampoco la publica ni la
 * acepta).
 */
export function accionPermitidaPorOrigen(
  accion: Pick<Accion, "codigo">,
  orden: Pick<Orden, "origen">,
): boolean {
  return !(
    orden.origen === "RT_INTERNO" &&
    (accion.codigo === "AJUSTAR_GARANTIA_ORDEN" || accion.codigo === "AJUSTAR_GARANTIA")
  );
}

/** Todas las acciones que la Orden publica, de todos sus grupos. */
export function accionesDeLaOrden(orden: Orden): Accion[] {
  return [
    ...orden.acciones_disponibles,
    ...orden.acciones_cancelacion,
    ...orden.acciones_autorizacion,
    ...orden.acciones_financieras,
    ...orden.acciones_custodia,
    ...(orden.acciones_complementarias ?? []),
  ].filter((accion) => accionPermitidaPorOrigen(accion, orden));
}

/** Claves de las acciones que resuelven una tarea, en el orden de las tareas. */
export function clavesDeTareas(orden: Orden, actor: Usuario | null): string[] {
  const claves: string[] = [];
  if (!orden.cerrada) {
    for (const accion of accionesDeLaOrden(orden)) {
      if (accion.codigo in PASOS_RECOMENDADOS && puedeEjecutar(accion, actor)) {
        claves.push(claveDeAccion(accion));
      }
    }
  }
  for (const tarea of orden.situacion?.tareas ?? []) {
    for (const accion of tarea.acciones) {
      if (puedeEjecutar(accion, actor)) claves.push(claveDeAccion(accion));
    }
  }
  return [...new Set(claves)];
}

/** Una acción ya habilitada (su formulario existe y el usuario puede). */
export interface AccionHabilitada {
  clave: string;
  accion: Accion;
}

export interface BarraDeAcciones {
  /**
   * Botones de las tareas pendientes: lo que hace avanzar la Orden en el
   * camino normal (la primera es la principal).
   */
  visibles: AccionHabilitada[];
  /** VAL-17: «Finalizar la definición», primero y como botón principal. */
  finalizar: AccionHabilitada | null;
  /** VAL-03: «+ Trabajo», si el usuario puede agregar un trabajo. */
  trabajo: AccionHabilitada | null;
  /** VAL-04: «+ Observación». */
  observacion: AccionHabilitada | null;
  /** VAL-08: cancelar la Orden (icono de cruz, con confirmación). */
  cancelar: AccionHabilitada | null;
  /** El resto, en «···»: primero las comunes, después las especiales. */
  menu: AccionHabilitada[];
  /** UX-09: acciones de cada trabajo, por `detalle_id`, fuera del menú. */
  porTrabajo: Record<string, AccionHabilitada[]>;
}

/**
 * Ordena las acciones habilitadas para la barra superior (VAL-03, 04, 05
 * y 08, DEC-AJ-17): las tareas pendientes, «+ Trabajo», «+ Observación»,
 * la cruz de cancelar y el menú «···» con todo lo demás. Las acciones de
 * sección (pago, IMEI real, otra versión del comprobante) no van ni a la
 * barra ni al menú: tienen su botón en la sección. Ninguna se pierde ni se
 * repite. De las tareas se muestran hasta `maximo` botones; las demás, al
 * menú. Una excepcional ocupa un botón solo si resuelve la tarea actual.
 */
export function organizarBarra(
  habilitadas: AccionHabilitada[],
  clavesTareas: string[],
  maximo = 3,
): BarraDeAcciones {
  const codigoDe = (item: AccionHabilitada) => item.accion.codigo;
  // VAL-13: una sola entrada por código de los que eligen el trabajo.
  const vistos = new Set<string>();
  habilitadas = habilitadas.filter((item) => {
    const codigo = codigoDe(item);
    if (!CODIGOS_UNA_VEZ_EN_MENU.has(codigo)) return true;
    if (vistos.has(codigo)) return false;
    vistos.add(codigo);
    return true;
  });
  const finalizar =
    CODIGOS_FINALIZAR.map((codigo) =>
      habilitadas.find((item) => codigoDe(item) === codigo),
    ).find((item) => item !== undefined) ?? null;
  const trabajo =
    CODIGOS_TRABAJO.map((codigo) =>
      habilitadas.find((item) => codigoDe(item) === codigo),
    ).find((item) => item !== undefined) ?? null;
  const observacion =
    habilitadas.find((item) => codigoDe(item) === CODIGO_OBSERVACION) ?? null;
  const cancelar =
    habilitadas.find((item) => codigoDe(item) === CODIGO_CANCELAR_ORDEN) ??
    null;
  const fijas = new Set([finalizar, trabajo, observacion, cancelar]);
  const soloMenu = habilitadas.filter((item) =>
    CODIGOS_SOLO_MENU.has(codigoDe(item)),
  );
  const resultado = organizarResto(
    habilitadas.filter(
      (item) =>
        !fijas.has(item) &&
        !CODIGOS_DE_SECCION.has(codigoDe(item)) &&
        !CODIGOS_SOLO_MENU.has(codigoDe(item)),
    ),
    clavesTareas,
    maximo,
  );
  return {
    ...resultado,
    finalizar,
    trabajo,
    observacion,
    cancelar,
    menu: [...resultado.menu, ...soloMenu],
  };
}

function organizarResto(
  habilitadas: AccionHabilitada[],
  clavesTareas: string[],
  maximo: number,
): Pick<BarraDeAcciones, "visibles" | "menu" | "porTrabajo"> {
  const posicion = new Map(clavesTareas.map((clave, i) => [clave, i]));
  // Una opción secundaria (interrumpir) resuelve la tarea si es la única:
  // con el desistimiento pendiente no se ofrece completar (DC07).
  const hayPrincipal = habilitadas.some(
    (item) =>
      posicion.has(item.clave) && !CODIGOS_SECUNDARIOS.has(item.accion.codigo),
  );
  const deTareas = habilitadas
    .filter(
      (item) =>
        posicion.has(item.clave) &&
        (!hayPrincipal || !CODIGOS_SECUNDARIOS.has(item.accion.codigo)),
    )
    .sort((a, b) => posicion.get(a.clave)! - posicion.get(b.clave)!);
  const resto = habilitadas.filter((item) => !deTareas.includes(item));
  const comunes = resto.filter(
    (item) => !CODIGOS_ESPECIALES.has(item.accion.codigo),
  );
  const delTrabajo = (item: AccionHabilitada) =>
    CODIGOS_DEL_TRABAJO.has(item.accion.codigo) && !!item.accion.detalle_id;
  const especiales = resto.filter(
    (item) => CODIGOS_ESPECIALES.has(item.accion.codigo) && !delTrabajo(item),
  );
  const porTrabajo: Record<string, AccionHabilitada[]> = {};
  for (const item of resto.filter(delTrabajo)) {
    const detalle = item.accion.detalle_id as string;
    (porTrabajo[detalle] ??= []).push(item);
  }
  // VAL-03: la barra muestra solo lo que hace avanzar (las tareas); lo
  // demás va al menú «···».
  return {
    visibles: deTareas.slice(0, maximo),
    menu: [...deTareas.slice(maximo), ...comunes, ...especiales],
    porTrabajo,
  };
}

/**
 * VAL-20 (DEC-AJ-29): «+ Trabajo» es la acción principal cuando no hay
 * «Finalizar la definición» y las tareas visibles solo ofrecen pedir la
 * revisión técnica (Orden que requiere agregar trabajos).
 */
export function trabajoPrincipal(
  barra: Pick<BarraDeAcciones, "finalizar" | "trabajo" | "visibles">,
): boolean {
  return (
    barra.finalizar === null &&
    barra.trabajo !== null &&
    barra.visibles.every((item) => item.accion.codigo === "ENVIAR_A_REVISION")
  );
}

/** Un pendiente de la Orden, tal como lo informa el backend. */
export interface Pendiente {
  clave: string;
  titulo: string;
  /** Quién lo resuelve (sector), si no es un titular. */
  responsable: string | null;
  /** El técnico titular que debe resolverlo, si lo hay. */
  titularId: string | null;
  /** Las acciones que el usuario actual puede ejecutar para resolverlo. */
  acciones: Accion[];
  /** Un aviso secundario (no es la tarea principal). */
  aviso: boolean;
}

/**
 * Los pendientes de la Orden: el paso recomendado, las tareas y los avisos
 * de `orden.situacion`. Nada se deduce en el frontend.
 */
export function pendientesDe(orden: Orden, actor: Usuario | null): Pendiente[] {
  const pendientes: Pendiente[] = [];
  if (!orden.cerrada) {
    for (const accion of accionesDeLaOrden(orden)) {
      if (accion.codigo in PASOS_RECOMENDADOS && puedeEjecutar(accion, actor)) {
        pendientes.push({
          clave: `recomendado-${claveDeAccion(accion)}`,
          titulo: PASOS_RECOMENDADOS[accion.codigo].titulo,
          responsable: null,
          titularId: null,
          acciones: [accion],
          aviso: false,
        });
      }
    }
  }
  const situacion = orden.situacion;
  situacion?.tareas.forEach((tarea, indice) => {
    const titular = tarea.acciones.find((accion) => accion.usuario_id);
    const ejecutables = tarea.acciones.filter((accion) =>
      puedeEjecutar(accion, actor),
    );
    const principales = ejecutables.filter(
      (accion) => !CODIGOS_SECUNDARIOS.has(accion.codigo),
    );
    // Si la tarea solo tiene la opción secundaria (interrumpir por un
    // desistimiento, DC07), esa es la acción de la tarea.
    const propias = principales.length > 0 ? principales : ejecutables;
    pendientes.push({
      clave: `tarea-${indice}-${tarea.titulo}`,
      titulo: tarea.titulo,
      responsable: titular ? null : tarea.responsable,
      titularId: titular?.usuario_id ?? null,
      acciones: propias,
      aviso: false,
    });
  });
  situacion?.avisos.forEach((aviso) => {
    pendientes.push({
      clave: `aviso-${aviso.codigo}`,
      titulo: aviso.titulo,
      responsable: aviso.responsable,
      titularId: null,
      acciones: aviso.acciones.filter((accion) => puedeEjecutar(accion, actor)),
      aviso: true,
    });
  });
  return pendientes;
}
