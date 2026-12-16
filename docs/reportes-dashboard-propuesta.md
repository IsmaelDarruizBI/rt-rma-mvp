# REQ022, Dashboard operativo RMA: propuesta (Entrega 5)

**Estado: APROBADA POR EL PO EL 15/12/2026 (D-E5-01 a 15, DEC-AJ-95) E IMPLEMENTADA, COMMITEADA EN LOCAL (16/12/2026), SIN PUBLICAR NI DESPLEGAR** ([`pendientes-producto.md`](pendientes-producto.md), P-49). Este documento conserva la propuesta y su análisis; lo implementado, con sus definiciones exactas, está en [`reportes-diccionario-indicadores.md`](reportes-diccionario-indicadores.md). El prototipo con datos ficticios se retiró al implementar (sección 11); las referencias a sus archivos y pruebas quedan como registro histórico.

- Rama: `feat/reportes-e5`, creada desde `origin/mvp-v2` `058b67a`. Propuesta y prototipo commiteados en local (15/12/2026, autorizado por el PO), separados de la implementación definitiva; sin push.
- Prototipo: `app/frontend/prototipo-reportes.html` y `app/frontend/src/features/reportes/prototipo/`.
- Pruebas de las definiciones: `app/frontend/tests/reportes-prototipo.test.ts`.
- Relación con otros documentos: ABI-15 y DC29 (`business/decisions/decision-log-v1.4.yaml`), P1-3, P1-7 y P1-12 ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md)), RMA-REPORT-01 (rama `feat/reporting-google-sheets`, sin integrar). REQ022 figura en [`registro-maestro-requerimientos.md`](registro-maestro-requerimientos.md) como propuesta (se incorporó con la Entrega 3, rama `feat/recepcion-e3`).

## 1. Diagnóstico de la pestaña actual

`features/reportes/Reportes.tsx` llama a `GET /api/reports/operational` (`application/consultas_operativas.py`, `reporte_operativo`), con el permiso `REPORTES_CONSULTAR` (por defecto, todos los roles).

- **Presentación.** Muestra diez tablas una debajo de otra, sin KPIs, gráficos, filtros, períodos ni navegación al detalle. Los técnicos, estaciones e insumos aparecen por su código interno.
- **Alcance temporal.** Todo es acumulado desde el inicio, sin fechas: «Órdenes por estado» mezcla abiertas y cerradas de toda la historia. No informa ingresos ni cierres de un día ni de un período.
- **Cálculo.** Lee el agregado completo de **todas** las Órdenes y suma en Python. P1-12 midió unos 2,7 ms por Orden (821 ms con 300 Órdenes), así que el tiempo crece en forma lineal con el volumen.
- **Mezcla de dominios.** Junta lo operativo con lo financiero (cobros y saldos) y con lo técnico (estaciones, insumos, reprocesos). REQ022 pide seguimiento operativo.
- **Lo que vale conservar.** No inventa umbrales, informa días abierta y días sin movimiento, y separa las anulaciones según quién las pidió (REQ001). Esos criterios se mantienen.

## 2. Propuesta visual

Una pantalla que se lee de arriba abajo: filtros → hoy y situación actual → evolución del período → dónde están los pendientes → lista de Órdenes. Las capturas del prototipo no se versionan (datos ficticios, imágenes): están en la computadora de desarrollo, en `C:\Users\isma_\repositorios-rt\capturas-revision-po\entrega5\` (`req022-escritorio-1440.png`, `req022-movil-390.png`, `req022-drilldown-1440.png` y `req022-tooltip-grafico.png`).

| Zona | Contenido | Alcance temporal |
|---|---|---|
| Filtros (una fila) | Período 7/30/90 días o rango; Origen; Técnico; Tipo de reparación; «Limpiar filtros»; hora de la última actualización | Origen, técnico y tipo valen para todo. El período, solo para el bloque B y su resumen |
| A. KPIs | Dos grupos rotulados: **Hoy** (Ingresadas, Cerradas con su desglose) y **Situación actual** (Pendientes, Listas para entregar) | «Hoy» = flujo del día calendario; «Situación actual» = foto del instante |
| B. Evolución | Líneas Ingresadas y Cerradas, con tooltip y selección de una fecha («Ver ingresadas» o «Ver cerradas»); resumen del período (cinco cifras); gráfico aparte con los pendientes al cierre de cada día | Período seleccionado |
| C. Estado | Barras horizontales: pendientes por etapa, en el orden del recorrido | Situación actual |
| E. Antigüedad | Barras horizontales: pendientes por tramo de días | Situación actual |
| D. Histórico | Tabla paginada con buscador, orden por columna, chip del drill-down activo, CSV y enlace al detalle de la Orden | Según el drill-down; sin drill-down, todas |

Criterios aplicados (skill de visualización):

- **Un eje por gráfico.** Los pendientes (acumulación) van en un gráfico aparte de los ingresos y cierres (flujo).
- **Color.** Azul primario de la app (`#2563eb`) para Ingresadas y naranja (`#f47230`) para Cerradas. El par se validó con el script de la skill: separación CVD ΔE 31,3 y visión normal ΔE 40. El naranja tiene contraste 2,88:1, por eso lleva leyenda y etiqueta directa al final de la línea en tinta de texto. Las barras usan un solo color: el gris pizarra distingue la antigüedad de la etapa.
- **Interacción.** Tooltip con crosshair en las líneas; cada barra y cada KPI es un botón que filtra el histórico, y un chip muestra el filtro activo y permite quitarlo.
- **Responsive.** En 390 px no hay desplazamiento horizontal de la página: los KPIs quedan de a dos y la tabla se desplaza dentro de su tarjeta.
- **Sin dependencias.** El SVG es propio. El prototipo reutiliza `Layout`, `styles.css` y los tokens `--rt-*`.

## 3. Diccionario de indicadores

**Reglas comunes a todos los indicadores:**

- **R1. Unidad.** Una Orden se cuenta una sola vez. Nunca se cuentan trabajos (`rma.detalle`), repuestos, ejecuciones ni técnicos. Los filtros por técnico o por tipo seleccionan Órdenes con `EXISTS`, nunca con un `JOIN` que multiplique filas.
- **R2. Zona horaria.** Los días se cortan en `America/Argentina/Cordoba`: `(ts AT TIME ZONE 'America/Argentina/Cordoba')::date`. Es UTC-3 fijo, igual que la `America/Argentina/Buenos_Aires` que usa `inventario/conciliacion.ts`. El servidor no asume el desfase: usa la zona.
- **R3. Cierre.** «Cerrada» significa fin del proceso: `rma.orden.cerrada_en` no nulo. La base lo garantiza con la restricción `orden_cierre_coherente` (ENTREGADA o EVT-REP-999). Una Orden anulada cuyo equipo sigue en el local **no** está cerrada: está pendiente de devolución.
- **R4. Tipo de cierre.** Se deriva de datos existentes:
  - `ENTREGADA`: `salida.tipo = 'REPARACION_TERMINADA'`, sin PROC-REP-069.
  - `ENTREGADA_SIN_REPARACION`: con PROC-REP-069.
  - `DEVUELTA_RT`: `origen = 'RT_INTERNO'` y el paso PROC-REP-270 `DEVOLVER_EQUIPO_RT`, la misma regla que `rma_reporte.v_egreso` de RMA-REPORT-01.
  - `CANCELADA`: `estado_workflow = 'CANCELADA'`, devuelta o nunca recibida.
  - **Cierre exitoso** = `ENTREGADA` + `DEVUELTA_RT` (D-E5-02).
- **R5. Reaperturas.** Una Orden cerrada no se reabre (decisión E1). Una garantía RMA es una Orden **nueva** con `orden_origen_id`: cuenta como ingreso y se puede excluir con el filtro de origen. El rechazo de un control (PROC-REP-235) reabre un trabajo, no la Orden: es un retrabajo interno y no cambia ingresos, cierres ni pendientes.
- **R6. Cancelaciones.** No se restan ni se ocultan: se informan como cierre de tipo `CANCELADA` el día en que la Orden se cierra. La anulación (PROC-REP-305/306/308, `anulacion_de`) es otro evento, con su propia fecha.

| # | Indicador | Definición funcional y objetivo | Fórmula | Origen (entidad.columna) | Fecha o evento | Estados considerados | Granularidad y filtros | Limitaciones |
|---|---|---|---|---|---|---|---|---|
| A1 | **Ingresadas hoy** | Órdenes creadas en el día. Mide la carga que entra | `count(*) where día(creada_en) = hoy` | `orden.creada_en` | Creación (PROC-REP-040) | Todos, incluidas las anuladas después | Día; origen, técnico, tipo. Comparación con ayer (D-E5-07) y minigráfico de 7 días | Confiable. Es la fecha del alta en el sistema, no la de la recepción física (`recepcion.confirmada_en`, D-E5-05) |
| A2 | **Cerradas hoy** | Órdenes que terminaron el proceso en el día, con el desglose entregadas / sin reparación / canceladas. Mide la capacidad de salida | `count(*) where día(cerrada_en) = hoy`, agrupado por tipo de cierre (R4) | `orden.cerrada_en`, `salida.tipo`, `evento_negocio` (PROC-REP-069 y 270) | Cierre (PROC-REP-270 o EVT-REP-999) | ENTREGADA; CANCELADA cerrada; RT devuelta | Día; filtros como A1 | Confiable. En las Órdenes heredadas del MVP JSON, `cerrada_en` = `updated_at` al cerrar: puede desplazarse si la Orden se tocó después (raro, E1 lo impide) |
| A2b | **Anuladas hoy** (dato secundario de A2) | Anulaciones registradas en el día, aunque el equipo no se haya devuelto | `count(*)` de Órdenes con el paso de anulación en el día | `evento_negocio` (PROC-REP-305/306/308) | Anulación | CANCELADA | Día | Confiable. Distingue «se decidió cancelar» de «se cerró» |
| A3 | **Pendientes** (backlog) | Órdenes abiertas ahora. Mide la acumulación. Incluye las listas para entregar no retiradas y las canceladas a devolver (D-E5-03) | `count(*) where cerrada_en is null` | `orden.cerrada_en` | Instante actual | Todos los no cerrados | Instante; origen, técnico, tipo. Comparación con el cierre de ayer (B3) | Confiable |
| A4 | **Listas para entregar** | Equipos que el cliente ya puede retirar: avisado, saldado y con la verificación hecha. Al lado: cuántas esperan aviso, cobro o verificación, y cuántos días lleva la más antigua | `count(*)` de abiertas con situación `LISTA_PARA_ENTREGAR`; la espera sale del último PROC-REP-240 | Situación operativa (`application.situacion`), `evento_negocio` (PROC-REP-240) | Instante; «lista desde» = último PROC-REP-240 (como `retiro.fecha_lista_para_retirar`) | REPARACION_LISTA y sus situaciones finales | Instante | Con limitación: la situación se calcula en Python con el agregado completo (ver la sección 5). Sin comparación con ayer, porque la situación de ayer no se guarda. En RT_INTERNO significa «lista para devolver a Gestión RT» (D-E5-15) |
| B1 | **Ingresadas por período** | Serie de A1 | `count(*)` por balde de `creada_en` | `orden.creada_en` | Creación | Todos | Día si el rango es ≤ 45 días, semana (lunes) si es ≤ 180, mes por encima. 7/30/90 días o rango | Confiable |
| B2 | **Cerradas por período** | Serie de A2, con el desglose en el tooltip | `count(*)` por balde de `cerrada_en` | Como A2 | Cierre | Como A2 | Como B1 | Confiable. Las Órdenes cerradas en el período pudieron ingresar antes (es un flujo, no una cohorte) |
| B3 | **Pendientes al cierre de cada balde** | Evolución del backlog | Para el fin del balde `t`: `count(*) where creada_en <= t and (cerrada_en is null or cerrada_en > t)` | `orden.creada_en`, `orden.cerrada_en` | Reconstruido con fechas, no con el estado actual | Todos | Como B1 | **El total es confiable.** El desglose por etapa de un día pasado **no** se puede reconstruir (sección 5) |
| C1 | **Pendientes por etapa** | Dónde está trabado el trabajo | Una Orden abierta = una etapa, la de su situación principal (sección 4) | Situación operativa | Instante | Abiertas | Instante; origen, técnico, tipo | Con limitación: se calcula en Python, solo sobre las abiertas |
| D1 | **Histórico de Órdenes** | Lista navegable con número, ingreso, equipo, origen, estado (o tipo de cierre), situación, técnico, antigüedad, cierre y resolución | Fila por Orden, paginada en la base | `orden.*`, `salida`, `ejecucion` y situación (solo abiertas) | Las de cada columna | Todos | Paginado por cursor (P1-3); orden por número, ingreso, antigüedad, cierre o resolución; búsqueda por número o equipo | Confiable. El técnico mostrado es el titular de la última Ejecución (D-E5-14) |
| E1 | **Pendientes por antigüedad** | Distribución descriptiva, sin umbral | Días corridos `ahora - creada_en`, en tramos 0–2, 3–7, 8–14, 15–30 y más de 30 | `orden.creada_en` | Instante | Abiertas | Instante; filtros | Confiable. Los tramos no definen «demorada» (D-E5-08) |
| E2 | **Tiempo de resolución (mediana)** | Cuánto tarda una Orden en terminar. Se muestra la mediana (el promedio va en el tooltip) | `percentile_cont(0.5)` de `cerrada_en - creada_en`, en días, sobre los cierres **exitosos** del período | `orden.creada_en`, `orden.cerrada_en` | Cierre en el período | Cierres exitosos (excluye canceladas y sin reparación) | Período; filtros | Confiable. Incluye la espera del retiro del cliente; por eso se acompaña con E3 |
| E3 | **Tiempo hasta «reparación lista» (mediana)** | Tiempo propio del taller, sin la espera del cliente | Mediana de `último PROC-REP-240 - creada_en`, para las Órdenes que quedaron listas en el período | `evento_negocio` (PROC-REP-240) | Reparación lista | Las que llegaron a 240 | Período | Con limitación: si una Orden vuelve a quedar lista se toma el último paso. Las heredadas tienen el historial con `heredado = true` |
| E4 | **Cierres por ingreso** | Si el taller absorbe la entrada: más de 1, los pendientes bajan | `cerradas del período / ingresadas del período` | B1 y B2 | Período | Todos | Período | Confiable. **No** es la proporción resuelta de una cohorte: para eso está E5 |
| E5 | **Ingresadas ya cerradas** (cohorte) | De las que entraron en el período, qué parte ya terminó | `count(cerrada_en is not null) / count(*)` entre las creadas en el período | `orden.creada_en`, `orden.cerrada_en` | Ingreso en el período, cierre hasta ahora | Todos | Período | Confiable. En períodos recientes da bajo por construcción |

**Evaluados y descartados por ahora:**

- **«Demoradas».** Requiere un umbral que no está aprobado (D-E5-08). Mientras tanto se usa E1.
- **Antigüedad promedio de los pendientes.** E1 la muestra mejor, y un promedio esconde la cola larga.
- **Etapa histórica de los pendientes.** No se puede reconstruir (sección 5).
- **Indicadores por técnico.** Productividad y puntaje ya están en el reporte actual. En el dashboard el técnico es solo un filtro, para no convertirlo en una evaluación de desempeño sin decisión del PO (D-E5-12).

## 4. Regla de agregación por etapa

1. **Una Orden abierta pertenece a una sola etapa.** La etapa la decide su **situación operativa principal**, `SituacionOperativa.codigo`, que el backend ya calcula en `application/situacion.py` (`_principal`) y que el listado de Órdenes ya muestra. No se crea ningún estado nuevo, no se persiste nada y no hay otra máquina de estados.
2. **Precedencia cuando hay varios trabajos en estados distintos.** Es la de `_principal`, que ya rige en la pantalla:
   1. cerrada;
   2. cancelada;
   3. sin trabajos vigentes;
   4. cierre (aviso, cobro, verificación, lista para entregar);
   5. control técnico;
   6. en reparación;
   7. revisión técnica;
   8. tomada;
   9. repuestos;
   10. autorización;
   11. definición;
   12. prioridad;
   13. cola.

   Gana lo más avanzado o lo que está en manos del taller. Los bloqueos de los demás trabajos quedan como `avisos` y **no suman** en otra barra. Más adelante se puede mostrar un dato aparte, por ejemplo «12 Órdenes con un trabajo esperando repuestos además de su etapa».
3. **Agrupación de presentación.** Cada código pertenece a una sola etapa:

| Etapa (barra) | Situaciones operativas |
|---|---|
| Ingreso y diagnóstico | PENDIENTE_RECEPCION, REQUIERE_AGREGAR_TRABAJOS, PENDIENTE_DEFINICION, REQUIERE_REVISION_TECNICA |
| Autorización del cliente | ESPERANDO_AUTORIZACION |
| Esperando repuestos | ESPERANDO_RECURSOS |
| En cola de taller | PENDIENTE_PRIORIDAD, EN_COLA |
| En reparación | TOMADA, EN_REPARACION |
| Control técnico | CONTROL_TECNICO |
| Aviso, cobro y verificación | PENDIENTE_NOTIFICACION, PENDIENTE_COBRO, PENDIENTE_CHECKIN |
| Lista para entregar | LISTA_PARA_ENTREGAR |
| Cancelada, a devolver | SIN_TRABAJOS_VIGENTES, CANCELADA_PENDIENTE_DEVOLUCION |
| Sin tareas asignadas | SIN_TAREAS (se muestra solo si hay alguna) |

La suma de las barras es igual a A3, y la prueba `reportes-prototipo.test.ts` lo verifica. La tabla vive en un solo lugar (`ETAPAS`) y se traslada tal cual al backend (D-E5-06).

## 5. Disponibilidad real de la información

**Se calcula de forma confiable hoy, con SQL sobre columnas existentes:**

- creación (`orden.creada_en`) y cierre (`orden.cerrada_en`);
- tipo de salida (`salida.tipo`, `salida.registrada_en`);
- recepción física (`recepcion.confirmada_en`, `no_recibido_en`);
- decisiones del cliente (`decision_cliente.registrada_en`, `resultado`);
- ejecuciones (`ejecucion.inicio`, `fin`, `usuario_id`, `estado`);
- controles (`control_tecnico.registrado_en`, `resultado`): los rechazados son los retrabajos;
- cancelación de trabajos (`detalle.cancelado_en`, `cancelacion_origen`);
- pasos del proceso en `evento_negocio`: `historial_referencia_id` (PROC-REP-xxx), `historial_accion` y `ocurrido_en` (lista, aviso, entrega, anulación, devolución a RT).

Con eso se cubren A1, A2, A2b, A3, B1, B2, B3, E1, E2, E4 y E5.

**Con limitación:**

- **Situación operativa (A4 y C1).** Se deriva en Python del agregado completo (acciones, custodia, autorización, resolver de PROC-REP-211, cuenta): no hay una columna. Calcularla para todas las Órdenes repetiría P1-12. Se propone calcularla **solo para las abiertas**: con la hipótesis de 300 Órdenes mensuales (P2-37), unas 70 a 300 Órdenes, del orden de 0,2 a 0,8 s según la medición de P1-12. Con un caché corto (por ejemplo 60 s) alcanza para el dashboard. Si el volumen crece, la alternativa es persistir el código de situación al guardar la Orden; eso es un cambio de escritura que necesita su propia decisión.
- **E3.** Depende del historial; las Órdenes heredadas tienen el historial marcado `heredado`.
- **`evento_negocio.estado_anterior` y `estado_nuevo` existen pero no se completan.** `ordenes.insertar_evento` no los escribe. La secuencia de estados se infiere de los PROC-REP del historial, no de esas columnas.

**No disponible:**

- **Backlog histórico por etapa o por situación.** La situación de un día pasado depende del estado completo del agregado en ese instante (autorizaciones, reservas, tomas, pagos), y no se guarda ninguna foto. Reproducirla obligaría a reconstruir el agregado evento por evento, algo que hoy no existe y que sería frágil. El total de pendientes (B3) sí se reconstruye bien porque depende solo de dos fechas inmutables.
  - **Solución propuesta, opcional (D-E5-10):** una foto diaria (`rma_reporte.foto_backlog_diaria`: día, etapa, origen, cantidad), escrita por un proceso programado. Daría historia por etapa desde su instalación, nunca hacia atrás.
- **Estado workflow histórico exacto por día.** Se puede aproximar con los PROC-REP (040, 055, 140, 170, 185, 240, 270, 306/308), pero no hace falta para ningún KPI propuesto.
- **SLA o demora.** No hay umbral aprobado.

**Índices.** Hoy existe `orden_estado`, parcial sobre las abiertas. Para B1, B2 y E2 hacen falta índices sobre `orden (creada_en)` y `orden (cerrada_en) where cerrada_en is not null`, en una migración de la fase 1. `evento_negocio` ya tiene `evento_tipo_fecha`, y se suma uno por `(historial_referencia_id, ocurrido_en)` si E3 lo necesita.

## 6. Arquitectura propuesta

Se apoya en FastAPI y PostgreSQL existentes, sin servicios nuevos: sin BigQuery, Datastream ni IA.

```
app/backend/app/
  application/reporting/
    definiciones.py   # catálogo de métricas: nombre, descripción, unidad, alcance
                      # (hoy / instante / período), filtros admitidos. Fuente
                      # única, reutilizable por la futura capa semántica del DW.
    etapas.py         # tabla situación → etapa (sección 4)
    dashboard.py      # casos de uso: kpis, serie, etapas, antigüedad, histórico
  storage/postgres/reporting.py
                      # consultas dedicadas consulta(..., modo=LECTURA), como E2
  api/reportes.py     # GET, con REPORTES_CONSULTAR
```

- **Endpoints (solo lectura):**
  - `GET /api/reports/dashboard/summary?origen&tecnico&tipo` devuelve A1 a A4, con las comparaciones.
  - `GET /api/reports/dashboard/series?desde&hasta&granularidad&...` devuelve B1 a B3 y el resumen del período (E2 a E5).
  - `GET /api/reports/dashboard/stages?...` devuelve C1 y E1.
  - `GET /api/reports/dashboard/orders?drill=...&cursor&orden&q` devuelve D1, paginado y con los mismos filtros que generaron cada número.
  - `GET /api/reports/dashboard/orders.csv` devuelve D1 completo, en streaming (D-E5-11).
- **Agregación en la base.** `count`, `filter (where ...)`, `percentile_cont` y `generate_series` para los baldes; los filtros por técnico y tipo van con `EXISTS` (R1). El frontend recibe números y una página de filas: nunca baja todas las Órdenes.
- **Lo único que se calcula en Python** es la situación de las Órdenes abiertas (sección 5), reutilizando `situacion_de_orden`. Necesita un método de repositorio que liste solo las abiertas (`where cerrada_en is null`).
- **Coherencia del drill-down.** Cada número y cada filtro del histórico salen de la misma definición, una sola función de predicado por métrica, para que la cantidad del KPI coincida con las filas listadas. El prototipo lo prueba (`serie y drill-down coherentes`).
- **Separación de la presentación.** Las etiquetas y colores viven en el frontend; las definiciones, en `definiciones.py`. Cuando exista el Data Warehouse, esas definiciones se trasladan a la capa semántica sin tocar la UI.
- **Permisos y datos sensibles.**
  - Se mantiene `REPORTES_CONSULTAR` (DC27B, configurable).
  - El dashboard y el CSV **no** muestran cliente, teléfono, documento, IMEI, PIN ni importes. El detalle de la Orden sigue protegido por `ORDENES_CONSULTAR`.
  - La exportación podría tener su propio permiso (D-E5-11).
  - En producción, un rol de base de solo lectura para reporting (P1-7), como `rma_reporte` en RMA-REPORT-01.
- **Esbozo SQL.** Es solo una referencia; la versión definitiva va con pruebas en `tests/postgres`:

```sql
-- KPIs de hoy (zona de Córdoba)
with z as (select (now() at time zone 'America/Argentina/Cordoba')::date as hoy)
select
  count(*) filter (where (o.creada_en at time zone 'America/Argentina/Cordoba')::date = z.hoy) as ingresadas_hoy,
  count(*) filter (where (o.cerrada_en at time zone 'America/Argentina/Cordoba')::date = z.hoy) as cerradas_hoy,
  count(*) filter (where o.cerrada_en is null) as pendientes
from rma.orden o, z
where (%(origen)s::text is null or o.origen = %(origen)s)
  and (%(tecnico)s::uuid is null or exists (
        select 1 from rma.ejecucion e where e.orden_id = o.id and e.usuario_id = %(tecnico)s));

-- Pendientes al cierre de cada día (B3)
select d::date as dia,
       count(o.id) filter (where o.creada_en <= f.fin and (o.cerrada_en is null or o.cerrada_en > f.fin)) as pendientes
from generate_series(%(desde)s::date, %(hasta)s::date, interval '1 day') d
cross join lateral (select ((d + interval '1 day') at time zone 'America/Argentina/Cordoba') as fin) f
left join rma.orden o on o.creada_en <= f.fin
group by d order by d;
```

## 7. Funcionalidades reutilizables

| Pieza existente | Uso en el dashboard |
|---|---|
| `application/situacion.py` (`situacion_de_orden`, `_principal`, `CodigoSituacion`) | Etapa de cada Orden abierta (C1, A4) y regla de precedencia |
| `features/ordenes-reparacion/etiquetas.ts` (`ESTADO_WORKFLOW`, `ORIGEN`, `SITUACION`) | Textos de estados, orígenes y situaciones (el prototipo copia sus valores en `modelo.ts` para no acoplarse; la versión final los importa) |
| `features/ordenes-reparacion/listado.ts` y `ListadoOrdenes.tsx` | Criterios de búsqueda y de orden. El histórico **no** duplica la gestión: enlaza a `#/ordenes/<número>` (`rutas.ts`) |
| `domain/retiro.py` (`fecha_lista_para_retirar`) | Desde cuándo está lista una Orden (A4) |
| `services/cancelaciones.py` (`anulacion_de`, `cancelada_por_el_cliente`) | Fecha y clasificación de la anulación (A2b) |
| `storage/postgres` (`consulta(..., modo=LECTURA)`, E2) | Patrón de las consultas dedicadas |
| `rma_reporte.v_egreso` (RMA-REPORT-01, sin integrar) | Regla del egreso de RT_INTERNO (R4). Si esa rama se integra, conviene compartir la definición |
| `components/layout.tsx`, `ui.tsx`, `styles.css` | Estructura y tokens visuales |

## 8. Reportes actuales a conservar

No se elimina nada sin aprobación (D-E5-13). Se propone que Reportes tenga dos pestañas: **Operativo** (el dashboard) y **Detalle** (las tablas actuales, sin cambios):

- trabajos por técnico;
- tiempos por estación;
- reprocesos y garantías;
- cancelaciones y Órdenes anuladas;
- consumo de insumos;
- cobros y saldos;
- reclamos rechazados.

«Órdenes por estado», «por origen» y «abiertas por antigüedad» quedan cubiertas por el dashboard, pero se mantienen en Detalle hasta que el PO decida. Aparte, `reporte_operativo` debe migrar a consultas dedicadas por P1-12, en forma independiente de REQ022.

## 9. Decisiones pendientes del PO

| ID | Decisión | Propuesta |
|---|---|---|
| D-E5-01 | Qué significa «cerrada» en los KPIs | Fin del proceso (`cerrada_en`): entrega, devolución a RT o devolución tras cancelar |
| D-E5-02 | Qué es un cierre exitoso | Entregada reparada + devuelta a Gestión RT; «entregada sin reparación» se muestra aparte |
| D-E5-03 | Si las canceladas a devolver cuentan como pendientes | Sí, en la etapa «Cancelada, a devolver» |
| D-E5-04 | Alcance de «Listas para entregar» | Solo `LISTA_PARA_ENTREGAR`; aviso, cobro y verificación como dato secundario |
| D-E5-05 | Desde cuándo se mide la resolución | Desde la creación de la Orden (alternativa: recepción confirmada); excluye canceladas |
| D-E5-06 | Agrupación de situaciones en etapas y sus nombres | La tabla de la sección 4 |
| D-E5-07 | Contra qué se comparan los KPIs del día | Contra ayer (alternativas: el mismo día de la semana anterior o el promedio de los últimos 7 días hábiles, que evitan comparar un lunes con un domingo) |
| D-E5-08 | Umbral de demora (SLA) | Sin umbral por ahora; tramos descriptivos 0–2, 3–7, 8–14, 15–30 y más de 30 días |
| D-E5-09 | Garantía RMA en los ingresos | Cuenta como ingreso nuevo y se puede filtrar por origen |
| D-E5-10 | Foto diaria para tener historia por etapa | Opcional, en la fase 4; da historia solo desde su instalación |
| D-E5-11 | Exportación CSV y su permiso | Habilitarla sin datos personales; evaluar el permiso `REPORTES_EXPORTAR` |
| D-E5-12 | Quién ve el dashboard y si el técnico ve todo | Hoy `REPORTES_CONSULTAR` lo tienen todos los roles: revisar si el Técnico ve el dashboard completo y si «cobros» sigue visible para todos |
| D-E5-13 | Ubicación en la app y destino de las tablas actuales | Pestañas Operativo (por defecto) y Detalle; no se elimina ninguna tabla |
| D-E5-14 | Qué técnico mostrar en el histórico | El titular de la última Ejecución; el filtro abarca a todos los que participaron |
| D-E5-15 | Significado de «Lista para entregar» en RT_INTERNO | Lista para devolver a Gestión RT, en la misma barra; confirmar |

## 10. Plan de implementación por fases

| Fase | Alcance | Complejidad |
|---|---|---|
| 0 | Aprobación de esta propuesta y de las decisiones D-E5-01 a 15. Alta de REQ022 en el registro maestro | Baja |
| 1 | Backend: `application/reporting` (definiciones y etapas), `storage/postgres/reporting.py` con consultas dedicadas, endpoints `summary`, `series`, `stages` y `orders` paginado, listado de abiertas para la situación, migración de índices (`creada_en`, `cerrada_en`). Pruebas unitarias y `tests/postgres`, que comparan con las definiciones de referencia | Media |
| 2 | Frontend: pestañas Operativo y Detalle en Reportes; componentes del prototipo pasados a datos reales, con estados de carga, error y vacío; filtros en la URL; enlace al detalle de la Orden | Media |
| 3 | CSV en el servidor (streaming), permiso de exportación si se aprueba, medición con `medir_api.py` y ajuste del caché de la situación | Baja a media |
| 4 (opcional) | Foto diaria del backlog por etapa (D-E5-10) y migración del reporte actual a consultas dedicadas (P1-12) | Media |

## 11. Prototipo: cómo verlo y por qué así

- **Cómo verlo.** `cd app/frontend && npm run dev` y abrir `http://localhost:5173/prototipo-reportes.html`.
- **Por qué una entrada Vite aparte.** `vite build` empaqueta solo `index.html`, así que el prototipo **no** entra en el build (verificado). Tampoco toca `Reportes.tsx`, `PanelOrdenes.tsx` ni las rutas, y no llama a la API ni necesita sesión.
- **Datos.** `fixtures.ts` genera unas 1.360 Órdenes ficticias en el navegador, con semilla fija, en 150 días y con el volumen de P2-37. El «ahora» está fijo en el 14/12/2026 a las 10:30 de Córdoba.
- **Cálculos.** `metricas.ts` implementa el diccionario sobre esas filas. Sirve para validar las definiciones con el PO; en la versión definitiva las fórmulas se trasladan a SQL (sección 6).
- **Al implementar.** Se borra la carpeta `prototipo/` y la entrada HTML, o se reutilizan `graficos.tsx` y la estructura del dashboard.
- **Capturas con Playwright (solo local).** Las capturas se tomaron con Playwright para Python y Chromium, instalados **fuera del repositorio**: el paquete en el entorno virtual del backend (`app/backend/.venv`, ignorado por git) y el navegador en el perfil del usuario (`%LOCALAPPDATA%\ms-playwright`). No se agregó ninguna dependencia a `pyproject.toml` ni a `package.json`, ni binarios al repositorio. Para repetirlas:

  ```
  cd app/backend
  .venv/Scripts/python -m pip install playwright
  .venv/Scripts/python -m playwright install chromium
  ```

  y un script propio fuera del repositorio que abra `http://localhost:5173/prototipo-reportes.html` y llame a `page.screenshot`. Para desinstalar: `python -m playwright uninstall --all` y `pip uninstall playwright`.
