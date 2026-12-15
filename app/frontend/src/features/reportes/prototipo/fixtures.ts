/**
 * PROTOTIPO REQ022 — generador de Órdenes FICTICIAS, determinista.
 *
 * Ningún dato sale de una base real: equipos, técnicos y números son
 * inventados con una semilla fija, para que las capturas se repitan. El
 * volumen sigue la hipótesis de 300 Órdenes mensuales (P2-37).
 */

import type {
  CodigoSituacion,
  EstadoWorkflow,
  OrdenReporte,
  Origen,
  TipoCierre,
} from "./modelo.ts";

/** «Ahora» fijo del prototipo: 14/12/2026 10:30 en Córdoba (UTC-3). */
export const AHORA_FICTICIO = "2026-12-14T13:30:00.000Z";

const DIA_MS = 86_400_000;

function generador(semilla: number): () => number {
  let a = semilla >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const EQUIPOS = [
  "Samsung Galaxy A54",
  "Samsung Galaxy A15",
  "Motorola Moto G84",
  "Motorola Moto E14",
  "Apple iPhone 13",
  "Apple iPhone 11",
  "Xiaomi Redmi Note 13",
  "Samsung Galaxy S23",
  "Motorola Edge 40",
  "Xiaomi Poco X6",
];
const TIPOS = [
  "Cambio de módulo",
  "Cambio de batería",
  "Pin de carga",
  "Software",
  "Cámara",
  "Otros",
];
const TECNICOS = ["Técnico 1", "Técnico 2", "Técnico 3", "Técnico 4"];

function elegir<T>(azar: () => number, valores: readonly T[], pesos?: number[]): T {
  if (!pesos) return valores[Math.floor(azar() * valores.length)];
  const total = pesos.reduce((s, p) => s + p, 0);
  let r = azar() * total;
  for (let i = 0; i < valores.length; i += 1) {
    r -= pesos[i];
    if (r <= 0) return valores[i];
  }
  return valores[valores.length - 1];
}

/** Situación de una Orden abierta según cuánto avanzó hacia «lista». */
function situacionEnCurso(avance: number, azar: () => number): CodigoSituacion {
  if (avance < 0.12) return elegir(azar, ["PENDIENTE_RECEPCION", "PENDIENTE_DEFINICION", "REQUIERE_AGREGAR_TRABAJOS"] as const, [1, 3, 1]);
  if (avance < 0.3) return elegir(azar, ["ESPERANDO_AUTORIZACION", "REQUIERE_REVISION_TECNICA"] as const, [4, 1]);
  if (avance < 0.5) return elegir(azar, ["ESPERANDO_RECURSOS", "PENDIENTE_PRIORIDAD", "EN_COLA"] as const, [3, 1, 3]);
  if (avance < 0.85) return elegir(azar, ["EN_COLA", "TOMADA", "EN_REPARACION"] as const, [1, 1, 3]);
  return "CONTROL_TECNICO";
}

function estadoDe(situacion: CodigoSituacion): EstadoWorkflow {
  switch (situacion) {
    case "PENDIENTE_RECEPCION":
    case "PENDIENTE_DEFINICION":
    case "REQUIERE_AGREGAR_TRABAJOS":
    case "ESPERANDO_AUTORIZACION":
      return "REQUERIMIENTO";
    case "REQUIERE_REVISION_TECNICA":
      return "EN_REVISION";
    case "ESPERANDO_RECURSOS":
    case "PENDIENTE_PRIORIDAD":
      return "HABILITADA";
    case "EN_COLA":
      return "EN_COLA";
    case "TOMADA":
    case "EN_REPARACION":
    case "CONTROL_TECNICO":
      return "EN_REPARACION";
    case "PENDIENTE_NOTIFICACION":
    case "PENDIENTE_COBRO":
    case "PENDIENTE_CHECKIN":
    case "LISTA_PARA_ENTREGAR":
      return "REPARACION_LISTA";
    case "SIN_TRABAJOS_VIGENTES":
      return "EN_COLA";
    case "CANCELADA_PENDIENTE_DEVOLUCION":
      return "CANCELADA";
    default:
      return "EN_COLA";
  }
}

/** Genera las Órdenes ficticias de los últimos `dias` días hasta `ahora`. */
export function generarOrdenes(
  dias = 150,
  ahoraIso = AHORA_FICTICIO,
  semilla = 2212,
): OrdenReporte[] {
  const azar = generador(semilla);
  const ahora = Date.parse(ahoraIso);
  // Medianoche de Córdoba (UTC-3) del día de hoy.
  const hoy0 = Math.floor((ahora - 3 * 3_600_000) / DIA_MS) * DIA_MS + 3 * 3_600_000;
  const ordenes: OrdenReporte[] = [];
  let numero = 4100;

  for (let d = dias; d >= 0; d -= 1) {
    const inicioDia = hoy0 - d * DIA_MS;
    const diaSemana = new Date(inicioDia - 3 * 3_600_000 + 12 * 3_600_000).getUTCDay();
    const base = diaSemana === 0 ? 0 : diaSemana === 6 ? 5 : 12;
    // Leve tendencia creciente para que el gráfico tenga algo que decir.
    const cantidad = Math.max(0, Math.round(base * (0.8 + 0.35 * ((dias - d) / dias)) + (azar() - 0.5) * 6));
    for (let i = 0; i < cantidad; i += 1) {
      const creada = inicioDia + (9 + azar() * 10) * 3_600_000;
      if (creada > ahora) continue;
      numero += 1;
      const origen: Origen = elegir(azar, ["CLIENTE_EXTERNO", "RT_INTERNO", "RMA_GARANTIA_REPARACION"] as const, [70, 20, 10]);
      const tipos = [elegir(azar, TIPOS, [30, 22, 16, 10, 8, 6])];
      if (azar() < 0.18) {
        const otro = elegir(azar, TIPOS);
        if (!tipos.includes(otro)) tipos.push(otro);
      }
      const tecnico = elegir(azar, TECNICOS, [4, 3, 3, 2]);
      const tecnicos = azar() < 0.1 ? [tecnico, elegir(azar, TECNICOS)] : [tecnico];
      const unicos = [...new Set(tecnicos)];
      const diasALista = 0.4 + Math.exp(azar() * 2.6) - 1 + (tipos.includes("Cambio de módulo") ? 2 : 0);
      const lista = creada + diasALista * DIA_MS;
      const retiro = lista + (origen === "RT_INTERNO" ? azar() * 2 : Math.exp(azar() * 2.4) - 1) * DIA_MS;
      const cancela = azar() < 0.09;
      const sinReparacion = !cancela && azar() < 0.05;
      const retrabajos = azar() < 0.07 ? 1 : 0;

      const fila: OrdenReporte = {
        id: `OR-${String(numero).padStart(6, "0")}`,
        origen,
        creada_en: new Date(creada).toISOString(),
        equipo: elegir(azar, EQUIPOS),
        tipos,
        tecnicos: unicos,
        tecnico_principal: unicos[unicos.length - 1],
        estado_workflow: "EN_COLA",
        situacion: "EN_COLA",
        lista_en: null,
        anulada_en: null,
        cerrada_en: null,
        tipo_cierre: null,
        retrabajos,
      };

      if (cancela) {
        const anulada = creada + azar() * diasALista * 0.6 * DIA_MS;
        const devuelta = anulada + azar() * 4 * DIA_MS;
        if (anulada <= ahora) {
          fila.anulada_en = new Date(anulada).toISOString();
          fila.estado_workflow = "CANCELADA";
          fila.tecnico_principal = null;
          fila.tecnicos = [];
          if (devuelta <= ahora) {
            fila.cerrada_en = new Date(devuelta).toISOString();
            fila.tipo_cierre = "CANCELADA";
            fila.situacion = "CERRADA";
          } else {
            fila.situacion = "CANCELADA_PENDIENTE_DEVOLUCION";
          }
          ordenes.push(fila);
          continue;
        }
      }

      if (lista <= ahora) {
        fila.lista_en = new Date(lista).toISOString();
        if (retiro <= ahora) {
          const cierre: TipoCierre =
            origen === "RT_INTERNO" ? "DEVUELTA_RT" : sinReparacion ? "ENTREGADA_SIN_REPARACION" : "ENTREGADA";
          fila.cerrada_en = new Date(retiro).toISOString();
          fila.tipo_cierre = cierre;
          fila.estado_workflow = cierre === "DEVUELTA_RT" ? "REPARACION_LISTA" : "ENTREGADA";
          fila.situacion = "CERRADA";
        } else {
          const espera = (ahora - lista) / DIA_MS;
          fila.situacion =
            espera < 0.3
              ? "PENDIENTE_NOTIFICACION"
              : elegir(azar, ["LISTA_PARA_ENTREGAR", "PENDIENTE_COBRO", "PENDIENTE_CHECKIN"] as const, [6, 2, 1]);
          fila.estado_workflow = "REPARACION_LISTA";
        }
      } else {
        const avance = (ahora - creada) / (lista - creada);
        fila.situacion = situacionEnCurso(avance, azar);
        fila.estado_workflow = estadoDe(fila.situacion);
        if (["PENDIENTE_RECEPCION", "PENDIENTE_DEFINICION", "REQUIERE_AGREGAR_TRABAJOS", "ESPERANDO_AUTORIZACION", "ESPERANDO_RECURSOS", "PENDIENTE_PRIORIDAD", "EN_COLA"].includes(fila.situacion)) {
          fila.tecnico_principal = null;
          fila.tecnicos = [];
        }
      }
      ordenes.push(fila);
    }
  }
  // Un par de Órdenes viejas atascadas, para que la antigüedad tenga cola.
  for (const [dias_, situacion] of [
    [41, "ESPERANDO_RECURSOS"],
    [36, "ESPERANDO_AUTORIZACION"],
    [52, "LISTA_PARA_ENTREGAR"],
  ] as const) {
    numero += 1;
    const creada = hoy0 - dias_ * DIA_MS + 11 * 3_600_000;
    ordenes.push({
      id: `OR-${String(numero - 2000).padStart(6, "0")}`,
      origen: "CLIENTE_EXTERNO",
      creada_en: new Date(creada).toISOString(),
      equipo: "Samsung Galaxy A54",
      tipos: ["Cambio de módulo"],
      tecnicos: situacion === "LISTA_PARA_ENTREGAR" ? ["Técnico 2"] : [],
      tecnico_principal: situacion === "LISTA_PARA_ENTREGAR" ? "Técnico 2" : null,
      estado_workflow: estadoDe(situacion),
      situacion,
      lista_en: situacion === "LISTA_PARA_ENTREGAR" ? new Date(creada + 6 * DIA_MS).toISOString() : null,
      anulada_en: null,
      cerrada_en: null,
      tipo_cierre: null,
      retrabajos: 0,
    });
  }
  return ordenes.sort((a, b) => a.creada_en.localeCompare(b.creada_en));
}

export const TECNICOS_FICTICIOS = TECNICOS;
export const TIPOS_FICTICIOS = TIPOS;
