# Diccionario de indicadores del dashboard operativo (REQ022)

Fuente de verdad de **qué mide cada número del dashboard y cómo se calcula**, tal como quedó implementado en la Entrega 5. El diseño, las alternativas evaluadas y la disponibilidad de la información están en [`reportes-dashboard-propuesta.md`](reportes-dashboard-propuesta.md). La decisión funcional es DEC-AJ-95 (`rt-rma-app` `spec/reportes-e5`), con las decisiones D-E5-01 a 15 aprobadas por el PO el 15/12/2026. Estado y pendientes: [`pendientes-producto.md`](pendientes-producto.md), P-49.

| Pieza | Archivo |
|---|---|
| Catálogo de indicadores (clave, alcance, confiabilidad y drill-down) | `app/backend/app/application/reporting/definiciones.py`, `INDICADORES` |
| Etapas (D-E5-06) | `app/backend/app/application/reporting/etapas.py`, `ETAPAS` |
| Tramos de antigüedad y tipos | `app/backend/app/repositories/reportes.py` |
| Consultas de PostgreSQL | `app/backend/app/storage/postgres/reporting.py` |
| Implementación en memoria (modo JSON y oráculo de las pruebas) | `app/backend/app/application/reporting/referencia.py` |

## Reglas comunes

- **R1. Unidad.** Una Orden se cuenta una sola vez; nunca trabajos, repuestos, ejecuciones ni técnicos. Los filtros por técnico y por tipo seleccionan Órdenes con `EXISTS`.
  - **Técnico:** la Orden tiene al menos una Ejecución de ese usuario (D-E5-14). Opciones: usuarios con el rol Técnico.
  - **Tipo de reparación:** al menos un trabajo **no cancelado** de ese tipo, según la última versión de su definición.
  - **Origen:** el de la Orden.
- **R2. Zona horaria.** Días cortados en `America/Argentina/Cordoba` (`AT TIME ZONE` en SQL; `Intl` en el frontend, cualquiera sea la zona del navegador).
- **R3. Cierre.** «Cerrada» = `rma.orden.cerrada_en` no nulo. Una Orden anulada con el equipo en el local es pendiente (D-E5-01).
- **R4. Tipo de cierre**, en este orden: `CANCELADA` (estado CANCELADA); `DEVUELTA_RT` (origen Equipos RT); `ENTREGADA_SIN_REPARACION` (con PROC-REP-069); `ENTREGADA`. **Cierre exitoso** = `ENTREGADA` + `DEVUELTA_RT` (D-E5-02).
- **R5. Reaperturas.** Una Orden cerrada no se reabre; la garantía RMA es una Orden nueva y cuenta como ingreso (D-E5-09).
- **R6. Cancelaciones.** Son un cierre `CANCELADA` el día en que la Orden se cierra. La anulación tiene su propia fecha: último PROC-REP-308 o 306 (antes de REQ001, 305), solo en las CANCELADA.
- **Mismo predicado para el número y su lista:** el total del histórico coincide con el número tocado.

## Alcances temporales

| Alcance | Significado | Bloques |
|---|---|---|
| **Hoy** | Día calendario de Córdoba en curso | A1, A2, A2b |
| **Situación actual** | Foto del instante de la consulta | A3, A4, C1, E1 |
| **Período** | 7, 30 o 90 días con hoy, o un rango de hasta 731 días que no termine después de hoy | B1–B3, E2–E5 |

**Comparación del día (D-E5-07):** A1, A2 y A3 contra ayer hasta el mismo horario transcurrido, rotulado «vs. ayer a las HH:MM». A4 no se compara.

**Baldes:** día hasta 45 días; semana (lunes a domingo) hasta 180; mes por encima. Los extremos se recortan al rango.

## Indicadores

| # | Indicador | Definición | Cálculo | Drill-down (`drill=`) | Confiabilidad |
|---|---|---|---|---|---|
| A1 | Ingresadas hoy | Órdenes creadas hoy | `creada_en` en el día; minigráfico de 7 días | `ingresadas`, desde = hasta = hoy | Confiable (alta en el sistema, no recepción física) |
| A2 | Cerradas hoy | Terminadas hoy, con el desglose de R4 | `cerrada_en` en el día | `cerradas`, desde = hasta = hoy (opcional `cierre=`) | Confiable; en las heredadas, `cerrada_en` = `updated_at` del cierre |
| A2b | Anuladas hoy | Anulaciones registradas hoy | Fecha de anulación (R6) en el día | `anuladas` | Confiable; enlace bajo los KPIs, solo si hay |
| A3 | Pendientes | Abiertas ahora, con listas y canceladas a devolver (D-E5-03) | `cerrada_en` nulo | `pendientes` | Confiable |
| A4 | Listas para entregar | Situación `LISTA_PARA_ENTREGAR` (D-E5-04); en Equipos RT, listas para devolver a Gestión RT (D-E5-15) | Situación calculada; al pie: espera de la más antigua (desde el último PROC-REP-240), cuántas de Equipos RT y cuántas esperan aviso, cobro o verificación | `codigos`, `situacion=LISTA_PARA_ENTREGAR` | Con limitación (situación en Python) |
| B1 | Ingresadas por período | Serie de A1 | `creada_en` por balde | `ingresadas` con el balde | Confiable |
| B2 | Cerradas por período | Serie de A2 | `cerrada_en` por balde | `cerradas` con el balde | Confiable (flujo, no cohorte) |
| B3 | Pendientes al cierre de cada balde | Evolución del backlog | Fin `t` del balde (o ahora en el de hoy): `creada_en < t` y (`cerrada_en` nulo o `>= t`) | `pendientes_al`, `instante = t` | Total confiable; sin etapa histórica (D-E5-10) |
| C1 | Pendientes por etapa | Una etapa por Orden abierta (D-E5-06) | Tabla de etapas; suma = A3 | `codigos`, `etapa=` | Con limitación (situación en Python) |
| D1 | Histórico | Una fila por Orden, paginada en la base | Ver «Histórico y CSV» | — | Confiable |
| E1 | Pendientes por antigüedad | Sin umbral (D-E5-08) | Días completos desde `creada_en`, tramos 0–2, 3–7, 8–14, 15–30, más de 30 | `tramo`: `0-2`, `3-7`, `8-14`, `15-30`, `31+` | Confiable |
| E2 | Resolución (mediana) | Cierres exitosos del período (D-E5-05) | `percentile_cont(0.5)` de `cerrada_en − creada_en` en días; promedio en la API | — | Confiable (incluye la espera del retiro) |
| E3 | Hasta «reparación lista» (mediana) | Tiempo del taller | Mediana de último PROC-REP-240 − `creada_en`, si ese paso cae en el período | — | Con limitación (último paso) |
| E4 | Cierres por ingreso | Más de 1: bajan los pendientes | Cerradas ÷ ingresadas del período | — | Confiable |
| E5 | Ingresadas ya cerradas | Cohorte del período | Cerradas hasta ahora ÷ ingresadas en el período | — | Confiable (bajo en períodos recientes) |

No se incluyen «demoradas», indicadores por técnico ni historia por etapa.

## Situación operativa y etapas

La situación es la principal de `application/situacion.py`, calculada solo para las abiertas. Se guarda en memoria del proceso hasta 60 s; los pedidos simultáneos esperan un solo cálculo. En cada pedido se valida con una huella (código y versión de cada abierta), así que solo un cambio que no cambie la versión de la Orden (por ejemplo, la configuración) puede tardar hasta 60 s en verse. El modo JSON no guarda memoria.

| Etapa (`etapa=`) | Nombre | Situaciones |
|---|---|---|
| `DIAGNOSTICO` | Ingreso y diagnóstico | PENDIENTE_RECEPCION, REQUIERE_AGREGAR_TRABAJOS, PENDIENTE_DEFINICION, REQUIERE_REVISION_TECNICA |
| `AUTORIZACION` | Autorización del cliente | ESPERANDO_AUTORIZACION |
| `REPUESTOS` | Esperando repuestos | ESPERANDO_RECURSOS |
| `COLA` | En cola de taller | PENDIENTE_PRIORIDAD, EN_COLA |
| `REPARACION` | En reparación | TOMADA, EN_REPARACION |
| `CONTROL` | Control técnico | CONTROL_TECNICO |
| `AVISO_COBRO` | Aviso, cobro y verificación | PENDIENTE_NOTIFICACION, PENDIENTE_COBRO, PENDIENTE_CHECKIN |
| `ENTREGA` | Lista para entregar | LISTA_PARA_ENTREGAR |
| `DEVOLUCION` | Cancelada, a devolver | SIN_TRABAJOS_VIGENTES, CANCELADA_PENDIENTE_DEVOLUCION |
| `OTRAS` | Sin tareas asignadas | SIN_TAREAS y códigos desconocidos (solo si hay) |

## Histórico y CSV

- **Orden:** número, ingreso, cierre, antigüedad (abiertas) o resolución (cerradas), en ambos sentidos; vacíos al final; empate por número.
- **Búsqueda:** número de Orden o equipo, sin distinguir mayúsculas.
- **Página:** de 1 a 100 filas (la interfaz pide 25).
- **Columnas:** Orden, Ingreso, Equipo, Origen, Estado (o tipo de cierre), Situación operativa (abiertas), **Técnico de la última ejecución**, Antigüedad (días), Cierre, Tipo de cierre (solo CSV) y Resolución (días).
- **CSV (D-E5-11):** el histórico completo del drill-down, hasta **10.000 Órdenes** (unos 3 años a 300 por mes); con más, 422 para acotarlo con filtros o el drill-down. `;`, UTF-8 con BOM, decimales con coma, hora de Córdoba. Sin datos del cliente, IMEI, número de serie, PIN, observaciones ni importes. Incluye el nombre del técnico. Las celdas de texto que empiezan con `=`, `+`, `-`, `@`, tabulación o retorno llevan un apóstrofo delante, para que la planilla no las ejecute como fórmula.
- **Enlace a la Orden:** solo con `ORDENES_CONSULTAR`.
- **Drill-down:** al tocar un número se limpia la búsqueda, para que el total coincida.

## API

`GET` de solo lectura con `REPORTES_CONSULTAR`. Filtros `origen`, `tecnico` y `tipo`; parámetro inválido: 422 `CONSULTA_INVALIDA`. Las fechas van de 2000-01-01 a 2100-12-31; `instante` tiene que indicar la zona horaria (sin zona: 422, en los dos modos); `pagina` de 1 a 10.000.

| Ruta | Devuelve |
|---|---|
| `/api/reports/dashboard/options` | Técnicos y tipos |
| `/api/reports/dashboard/summary` | A1, A2, A2b, A3, con sus valores de ayer a la misma hora; minigráfico; A4; `hoy` y `ayer_hasta` |
| `/api/reports/dashboard/series?desde&hasta` | Granularidad, baldes (B1, B2, B3, `fin`) y E2–E5 |
| `/api/reports/dashboard/stages` | A3, C1, E1 |
| `/api/reports/dashboard/orders` | D1 con `drill`, `desde`, `hasta`, `instante`, `cierre[]`, `situacion[]`, `etapa`, `tramo`, `q`, `orden`, `descendente`, `pagina`, `por_pagina` |
| `/api/reports/dashboard/orders.csv` | CSV de D1, sin paginar |

## Limitaciones conocidas

- `cerrada_en` de las Órdenes heredadas = `updated_at` del cierre.
- A4 y C1: situación en Python, con el atraso de hasta 60 s descripto arriba (P2-46).
- El filtro por tipo mira la última versión de cada trabajo, sin los cancelados.
- Rendimiento: [`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-45.
