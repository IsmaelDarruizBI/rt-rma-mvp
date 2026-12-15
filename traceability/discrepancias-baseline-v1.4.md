# Discrepancias entre la baseline V1.4 y el producto

La baseline funcional vigente es PROC-REP V1.4, aprobada en DC01 y sincronizada desde `rt-rma-app` (DC02):

- Commit de origen: `e98d166f998f8900cde776a959e811b60dd875d9` (rama `spec/recepcion-e3`: DEC-AJ-90 a 92, Entrega 3 de Recepción (REQ017, REQ007.5 y REQ020, aprobadas el 14/12/2026 con precisiones del 15/12/2026), implementadas, sobre `spec/uat-recepcion-e1e2` `b5fe0f7`: DEC-AJ-88 y 89, Entregas 1 y 2 de Recepción (REQ007.1, 007.2, 007.4, 016, REQ002.1 y REQ013 con REQ014, 12 y 13/12/2026), implementadas, con DEC-AJ-85 modificada, sobre `spec/uat-req021` `a0f8d17`: DEC-RT-05 ampliada, el Técnico sincroniza los Productos RT por configuración (REQ021, 12/12/2026), sin cambios de implementación, sobre `spec/uat-req012` `44aa3ba`: DEC-AJ-87, el Técnico crea y define las Órdenes de Equipos RT con un permiso propio y la Orden entra sola a la cola al habilitarse (REQ012, ampliada el 11/12/2026), implementada, sobre `spec/uat-ajustes-e2` `7fd1580`: DEC-AJ-83 a 86, ajustes del UAT de la entrega 2, implementados, con DEC-AJ-85 modificada el 10/12/2026, sobre `spec/uat-ajustes-e1` `956a343`: DEC-AJ-80 a 82, ajustes del UAT de la entrega 1.1, y DEC-AJ-75 a 79, ajustes del UAT de la entrega 1, implementados; sobre `spec/conciliacion-inventario` `e4307da`, publicada: DEC-AJ-59 a 74, conciliación de inventario con el PDF del recuento, implementadas; sobre `spec/catalogo-productos-v2` `620176e`, publicada: DEC-AJ-58, matriz editable de precios por modelo, implementada, con D-58.8, el orden de la planilla; DEC-AJ-01 a 50, ajustes funcionales del feedback de UAT, las treinta y cuatro implementadas en las iteraciones 1, 2 y 3, en las correcciones VAL-12 a VAL-21 y en el catálogo de reparaciones, sobre `spec/configuracion-v2` `7fb75cd`, publicada, con DEC-CFG-01 a 08 y ABI-53, Configuración v2, y el estado de implementación de la etapa 1 de Reparación RT, sobre `spec/reparacion-rt` `168618a`, con DEC-RT-01 a 07 y BR-REP-050, sobre `spec/ux-recepcion` `ebd0840`, con DEC-UX-01 a 14, DEC-MI-01 a 16, DC31, DEC-IT1-01 a 05 y la etiqueta `v1.4-baseline`).
- Contenido funcional aprobado en `b6cc3a5`.
- Manifiesto de procedencia: `business/FUNCTIONAL_SOURCE.json`.

Este documento lista lo que el producto todavía no hace como dice la baseline, y lo que el producto hace sin que la baseline lo defina. **No son fallas de la sincronización documental**: la copia de `business/` es idéntica a la fuente. Son trabajo de implementación o decisiones pendientes.

DC02 no modificó servicios, dominio, endpoints ni frontend. El código evaluado es el de `mvp-v2` en `f270a84`, salvo las decisiones de la sección G, revisadas en la rama `feat/iteracion-1-alineacion-v14` (iteración 1, 11/11/2026), las de la sección H, revisadas en `feat/macro-v14` (macroiteración, 12/11/2026), las de la sección I, revisadas en `feat/macro-integral` (macroiteración integral, 13/11/2026), y DEC-UX-01 a 14, revisadas en `feat/ux-recepcion` (iteración de UX de Recepción, 16/11/2026; DEC-UX-08, 13 y 14 implementadas, con ABI-44 y ABI-45 cerrados), y DEC-AJ-01 a 09, revisadas en `feat/ajustes-funcionales-uat` (ajustes funcionales del feedback de UAT, 23/11/2026: las nueve implementadas en la iteración 1, ver la sección J), y DEC-AJ-10 a 14, revisadas en la misma rama (iteración 2, 23/11/2026: las cinco implementadas en los bloques 5 a 8, ver la sección J), y DEC-AJ-15 a 22, revisadas en la misma rama (iteración 3, 24 y 25/11/2026: las ocho implementadas, ver la sección J).

Fuente de los estados de implementación: `business/decisions/decision-log-v1.4.yaml` (`implementation`). Las rutas de evidencia son relativas a `app/backend/app`, salvo que digan otra cosa.

`npm run validate:discrepancies` falla si una decisión PARCIAL, NO_IMPLEMENTADO o CONTRARIO del registro, o una incorporación de UAT sin confirmar, no aparece en este documento. También falla si el documento no cita el commit de origen del manifiesto, de modo que cada resincronización obliga a revisarlo.

## A. Implementación contraria a la decisión (0)

Las tres que figuraban (DC06, DC07 y DC11) se alinearon en la iteración 1: ver la sección G.

## B. Decisiones no implementadas (10)

| Decisión | Qué dice la baseline | Situación en el producto | Pendientes |
|---|---|---|---|
| DC19 | Registrar Minorista/Mayorista sin cambios automáticos de precio | `domain/models/personas.py` (Cliente sin clasificación) | - |
| DC27C | Supabase Auth; usuarios, roles y permisos en PostgreSQL | Sin autenticación | - |
| DEC-UX-01 | Los modelos del catálogo técnico vienen de Ventas; se completan con una exportación nueva, sin inventar ni duplicar | El catálogo técnico es la copia de la exportación de Ventas del 21/10/2026 (36 modelos, sin la línea iPhone 18); desde DEC-AJ-12, Administración da de alta el modelo que falta en Configuración → Modelos de equipo (`f3a216b`, local), sin la exportación de Ventas | ABI-43 (exportación de Ventas y línea iPhone 18) |
| DEC-RT-01 | Reparación RT: leer los Productos de Gestión RT, copia de consulta y vínculos verificables con Equipos y Órdenes | Sin implementar: solo está el mecanismo común de copias del bloque C (`application/sincronizacion_origen.py`, `rma.sincronizacion_origen`), que la copia de Productos RT reutilizará | Etapa 1 de Reparación RT ([`docs/reparacion-rt-discovery.md`](../docs/reparacion-rt-discovery.md)); ABI-52 |
| DEC-RT-02 | Un Producto no admite dos Órdenes abiertas vinculadas | Sin implementar (no hay vínculo Producto-Orden) | Etapa 2 |
| DEC-RT-03 | Las coincidencias por referencia RT o IMEI son solo sugerencias; vincular exige validación explícita y registrada, exigida por el servidor | Sin implementar | Etapas 1 (sugerencias) y 2 (validación) |
| DEC-RT-05 | La copia de Productos RT se sincroniza a pedido, controlada por Administración | Sin implementar | Etapa 1 |
| DEC-RT-06 | Observaciones del equipo opcionales en RT_INTERNO | Sin implementar: la base exige `orden.falla_reportada` | Etapa 2 |
| DEC-RT-07 | Consultan Reparación RT Recepción, Coordinación RMA y Administración | Sin implementar (no hay módulo) | Etapa 1 |
| DC02 | `rt-rma-mvp/business` es una copia generada y verificada | **Implementada por esta sincronización.** El registro de `rt-rma-app` todavía dice NO_IMPLEMENTADO porque se evaluó antes; corresponde actualizarlo en la fuente | - |

## C. Decisiones implementadas en parte (4)

| Decisión | Qué dice la baseline | Qué hay en el producto | Qué falta | Pendientes |
|---|---|---|---|---|
| DC18 | Cuatro situaciones de custodia con eventos y responsables | `domain/models/enums.py:303-327`: seis valores calculados | Unificar el modelo y registrar cada evento con responsable | - |
| DC12 | Checklist configurable por tipo de equipo, opcional, con advertencia por información faltante | Preguntas configurables con vigencia y orden, auditadas; checklist opcional con copia del tipo y de las preguntas y versiones con motivo; advertencia que nunca bloquea (`c8cd64f`, `ef79e45`) | **Dependencia pendiente (ABI-42):** sin tipos de equipo (ver DEC-MI-16) el checklist no se ofrece ni se pide | - |
| DEC-MI-16 | El Tipo de Equipo viene del catálogo de Ventas de Gestión RT; RMA configura solo las preguntas; la Orden conserva el tipo elegido | Tipos copiados del catálogo de Ventas con el origen de solo lectura existente, sin alta ni edición en RMA; identificador de Ventas y descripción en la Orden; la copia no cambia si el origen falla (`ef79e45`) | **Dependencia pendiente (ABI-42):** qué dato del catálogo de Ventas es el Tipo de Equipo. La tabla que RMA lee no tiene esa entidad y ninguna columna equivale sin ambigüedad; `RMA_TIPO_EQUIPO_CAMPO` queda sin definir | - |
| GLO-01 | Estación = Mesa de trabajo, con «Mesa de trabajo» como nombre visible | Una sola entidad; la interfaz dice «Estación de trabajo» | Texto visible | - |

## D. Diferencias de recorrido entre el grafo V1.4 y lo que registra el backend

El backend no interpreta los YAML: registra en el historial los nodos que recorre como constantes (`services/workflow.py`). Diferencias conocidas con el grafo V1.4:

| Recorrido | Grafo V1.4 | Producto | Decisión |
|---|---|---|---|
| Check-in de entrega | 265 → 269 → 265 con la acción «Registrar check-in» | Dentro de la entrega, el check-in faltante registra 269 y se revalida 265 (`services/entrega.py`, DEC-AJ-04). La acción aparte «Registrar el check-in» (`registros_checkin`, temporal) sigue sin nodo 269 en el historial; sin check-in, la entrega se rechaza igual | UAT-I01, ABI-32, DEC-AJ-04 |
| Ingreso en garantía no admitido | 036 → EVT-REP-998 | El rechazo (409 `GARANTIA_VENCIDA`) no crea la Orden ni cambia la origen e informa los trabajos elegibles; no se registra el intento, porque la baseline deja pendiente qué se registra | DC15B, DEC-IT1-03 (ABI-35 abierto) |
| Desistimiento solicitado, Ejecución con desperdicio | 211 → 300 o 305 | Solo 300 (cancelar el Detalle); el 305 de cancelar trabajos pendientes no se usa desde este camino | DC07 |

## E. Lo que el producto hace sin que la baseline lo defina como regla

| Comportamiento | Situación en la baseline | Pendiente |
|---|---|---|
| UAT-I18: corrección de los datos del ingreso con versiones anteriores | Implementado sin aprobación documentada; no es regla | ABI-25 |
| UAT-I19: bandejas por rol, cola de taller, búsqueda y navegación | Presentación; no se formaliza en `business/` | - |
| Volver a registrar el check-in hasta la entrega | Comportamiento técnico sin aprobación funcional | ABI-32 |
| Exigir el check-in con al menos un trabajo realizado | Interpretación provisional de «garantía aplicable» | ABI-37 |
| Plazo del tipo de reparación hasta registrar el check-in | Dentro de las precedencias pendientes | ABI-03 |
| Estado físico obligatorio para el comprobante de ingreso | Decisión de la implementación por confirmar | ABI-19 |
| «Otros»: puntaje 0 y cualquier Mesa de trabajo | Por confirmar | ABI-20 |
| Entrada automática a la cola para CLIENTE_EXTERNO y, desde DEC-AJ-87, RT_INTERNO al habilitarse | Extensión a la garantía RMA pendiente | ABI-21 |
| Tipo de movimiento DEVOLUCION de insumos | Frente a DESPERDICIO de BR-REP-005 | ABI-22 |
| Roles predeterminados de inventario, catálogo, ajuste de garantía y fotografías | Provisionales | ABI-23 |
| Descuento por Recepción o Administración que no deja el total bajo lo cobrado (la cortesía sí puede, DC11 y DEC-IT1-02) | Permiso del DESCUENTO y su tratamiento bajo lo cobrado pendientes | ABI-09, ABI-10 |
| La idempotencia del ajuste comercial (`Idempotency-Key`) solo actúa con PostgreSQL, como la de los demás comandos (E6) | Diseño técnico vigente; con JSON no hay registro de acciones | - |
| Motivo de la interrupción en una liberación ajena («Liberada por …») | Interpretación provisional | ABI-36 |
| Mantenimiento: limpieza de fotografías huérfanas por ADMINISTRADOR (UAT-011) | Solo implementación técnica (UAT-I02) | - |
| Un Detalle registrado antes de la evaluación técnica (sin origen del diagnóstico) no la exige y no registra 182 al iniciarse | Plan de transición de la macroiteración para los datos existentes; la baseline no lo define | - |
| Reporte operativo de primera versión (estados, orígenes, técnicos, estaciones, antigüedad, reprocesos, consumo y cobros), visible para cualquier usuario autenticado | DC29 posterga el reporting; el reporte solo agrega datos registrados, sin umbrales ni indicadores nuevos | ABI-15, DC27B |
| En el modo JSON los catálogos son de solo lectura; administrarlos exige PostgreSQL | DC23 pide la administración sobre la persistencia definitiva | - |
| Trabajo con «precio pendiente de definir» (origen `PENDIENTE`, importe 0) al crearlo o redefinirlo sin precio de catálogo y sin `PRECIO_MANUAL`; bloquea el comprobante de ingreso y la autorización solo en CLIENTE_EXTERNO | DEC-AJ-12 lo prevé solo para el cambio de modelo; el resto es la resolución de la coordinación técnica ([`docs/ajustes-funcionales-discovery.md`](../docs/ajustes-funcionales-discovery.md), sección 11.1, punto 3) | Validación manual |
| Requisito sin pieza elegida: factible si alguna pieza compatible tiene disponible suficiente; equipo sin modelo técnico: piezas universales o, si no hay, cualquiera de la categoría con motivo y «compatibilidad no verificada» | Resolución de la coordinación técnica (sección 11.1, puntos 1 y 2), no es texto de DEC-AJ-14 | Validación manual |
| «Reposición solicitada» del stock mínimo: solicitudes pendientes y órdenes de compra en borrador, confirmadas o parciales | Resolución de la coordinación técnica (sección 11.1, punto 7) | - |

## F. Trazabilidad y specs

- **Grafos de `traceability/`:** citan V1.4 como fuente y sus identidades validan contra V1.4 (`npm run validate:traceability:global`). Los campos de contexto (`in_scenario`, `implemented`, `coverage` y el `status` de los ítems que no son PROC-REP) describen los slices tal como se construyeron sobre V1.3. Su revisión contra los Scenarios V1.4 queda pendiente.
- **`traceability/iteracion-1-v14.yaml`:** primer grafo construido directamente sobre Scenarios V1.4 (VAR-REP-038, 039, 041 y 042, y DC06).
- **`traceability/macro-v14.yaml`:** grafo de la macroiteración (VAR-REP-019 y VAR-REP-043, evaluación técnica, reparaciones adicionales, configuración auditada y antecedentes del equipo), con la misma convención. El reporte operativo v1 no tiene Scenario ni regla propios (DC29, ABI-15).
- **`specs/001` a `019`:** son el registro histórico de slices especificados sobre V1.3. No se reescriben.
- **System actions de los ajustes funcionales sin grafo:** el backend registra en el historial `ACC-REP-083` (definir o volver a determinar el precio de un trabajo, DEC-AJ-12; en PostgreSQL EV-REP-026) `ACC-REP-084` (elegir, sustituir o revisar la pieza de un trabajo, DEC-AJ-14; EV-REP-010 y, la sustitución de una pieza reservada, EV-REP-024) `ACC-REP-085` (Recepción agrega un trabajo a una Orden creada, DEC-AJ-19; EV-REP-010) y `ACC-REP-086` (el trabajo de Recepción queda autorizado al agregarlo, DEC-AJ-23; EV-REP-011). Constan en la evidencia del registro de origen (`eb0bfbc`) y en las equivalencias de las migraciones, pero ningún grafo de `traceability/` las define (`macro-integral.yaml` llega a `ACC-REP-082`), y `npm run validate:traceability` no lo exige ([`docs/DEUDA_TECNICA.md`](../docs/DEUDA_TECNICA.md), P2-23). DEC-AJ-10 reutiliza `ACC-REP-072`.
- **`traceability/IMPLEMENTATION.md`:** sus secciones anteriores al 24/10/2026 describen divergencias respecto de V1.3. Las que V1.4 formalizó figuran en las incorporaciones de UAT del registro (DC16).

## G. Alineadas en la iteración 1 (rama `feat/iteracion-1-alineacion-v14`)

Con las decisiones DEC-IT1-01 a 05 (11/11/2026) el registro de origen ya refleja este estado: DC07B, DC11 y DC15B IMPLEMENTADO; DC06, DC07 y DC09 PARCIAL. Detalle de pruebas: `docs/ESTADO_PROYECTO.md`.

| Decisión | Qué dice la baseline | Qué hace el producto ahora | Qué sigue pendiente | Pendientes |
|---|---|---|---|---|
| DC06 | El técnico define y redefine; Recepción gestiona las autorizaciones del cliente | 075 (definir luego de la revisión y cerrar esa carga) y 127 (redefinir) exigen TECNICO; las decisiones y los desistimientos del cliente siguen en Recepción; 069 (sin reparación) sigue en Recepción | VAR-REP-019 (el técnico redefine antes de ejecutar, desde PROC-REP-183) depende de la evaluación técnica obligatoria de BR-REP-035, que el producto no tiene | - |
| DC07 | Solicitud de desistimiento y cancelación efectiva registradas por separado, con usuario y fecha | Desistir de un Detalle en ejecución registra la solicitud (046, EV-REP-046: usuario, fecha, motivo, canal) sin cancelar; el técnico solo puede interrumpir; al interrumpir se cancela (300) a nombre del técnico, con la solicitud conservada (DEC-IT1-05). Lo que no se está ejecutando se sigue cancelando en el acto. DC31 sin cambios | Desistir de todo con una Ejecución activa sigue bloqueado (DC07C, VAR-REP-043, circuito guiado) | - |
| DC07B | Interrumpir para cancelar registra estado, materiales y reversibilidad | Con desistimiento pendiente, la interrupción exige reversibilidad Sí o No y la descripción del estado del trabajo (DEC-IT1-04); los insumos ya se registraban | - | - |
| DC11 | Una cortesía con Pagos previos deja saldo a favor y exige devolución antes del cierre | Ajuste de clase CORTESIA, total o parcial (DEC-IT1-02): conserva los Pagos, deja saldo a favor y la entrega se bloquea hasta devolverlo (PROC-REP-265/267/268); sin ajustes ni devoluciones duplicados | - | - |
| DC15B | Validar la vigencia de la garantía de origen (PROC-REP-036); vencida bloquea salvo excepción autorizada | Vigencia y excepción por cada trabajo reclamado (DEC-IT1-03): un vencido sin excepción rechaza el pedido sin crear nada e informa los elegibles (VAR-REP-038); la excepción de cada vencido la autorizan Recepción, Coordinación RMA o Administración (DEC-IT1-01) y queda auditada con quién, cuándo, por qué y el vencimiento original (VAR-REP-039, EV-REP-052) | Registro del intento rechazado; reparación paga vinculada; precedencias de garantía | ABI-03, ABI-34, ABI-35 |

## H. Alineadas en la macroiteración (rama `feat/macro-v14`)

Sin decisiones nuevas (12/11/2026). El registro de origen refleja este estado: DC06, DC07 y DC07C IMPLEMENTADO; DC08, DC20, DC23 y DC23AUD PARCIAL. Lo que sigue bloqueado y por qué está en la sección I del README de consolidación de `rt-rma-app`. Detalle de pruebas: `docs/ESTADO_PROYECTO.md`.

| Decisión o regla | Qué dice la baseline | Qué hace el producto ahora | Qué sigue pendiente |
|---|---|---|---|
| BR-REP-035/036, HP-REP-001/002 | Todo Detalle diagnosticado por Recepción se evalúa (182 → 183 → 184) antes de su primera Ejecución | El técnico titular evalúa cada Detalle (CONFIRMADO, DESCARTADO o REQUIERE_REDEFINICION, con motivo salvo CONFIRMADO) sobre la definición vigente; sin evaluación no se reserva ni se inicia; la evaluación queda en `rma.evaluacion_tecnica` | - |
| DC06, VAR-REP-019 | El técnico redefine antes de ejecutar | REQUIERE_REDEFINICION registra la nueva definición (127), validada por el mismo acto; la autorización anterior deja de valer | - |
| DC08 (descarte técnico) | Tres tipos de cancelación | DESCARTADO cancela el Detalle con origen DESCARTE_TECNICO a nombre del técnico; DC31 sin cambios | Permisos configurables |
| BR-REP-037, PROC-REP-128 | El técnico registra las reparaciones adicionales que detecta, con autorización diferida | Desde la evaluación (184 → 128 → 184, antes del resolver) o durante la participación (acción complementaria): Detalle nuevo de origen REVISION_TECNICA, pendiente del cliente en CLIENTE_EXTERNO y a factibilidad en los demás orígenes; la Ejecución en curso sigue | «Otros» con precio manual sigue siendo de Recepción |
| DC07, DC07C, VAR-REP-043 | Desistimiento total con una Ejecución activa como proceso guiado | Se registra la solicitud en cada trabajo afectado; al interrumpir, el técnico los cancela juntos (211 → 305); lo COMPLETO se conserva | - |
| BR-REP-022 | Antecedentes del Equipo | Consulta por IMEI o número de serie en el detalle de la Orden | ABI-05 |
| DC23, DC23AUD | Administración de catálogos auditada | Tipos de Reparación y Mesas con auditoría e historial de precios | Ver la sección C |

## I. Alineadas en la macroiteración integral (rama `feat/macro-integral`)

Implementación de DEC-MI-01 a 15 (13/11/2026), sin decisiones nuevas. El registro de origen (`99c69e8`) refleja este estado. Detalle de pruebas: `docs/ESTADO_PROYECTO.md`.

| Decisión | Qué hace el producto ahora | Commit | Qué sigue pendiente |
|---|---|---|---|
| DEC-MI-12, DC27A, DC08, DC03, DP-01, DP-02, DC10, DC18B, DEC-MI-04 | Varios roles por usuario; permisos por rol configurables desde Configuración con los predeterminados de antes; el historial guarda el rol habilitante; nunca sin un Administrador | `c47903e` | DC27B (sección C) |
| DEC-MI-03, DC09 | Ajuste comercial por Orden o por Detalle, sin prorrateo; por debajo de lo cobrado deja saldo a favor y la entrega exige devolverlo | `85f42cf` | - |
| DEC-MI-01, DC15A | Plazos por Tipo con y sin check-in; política para trabajos en garantía RMA; el ajuste manual prevalece; check-in exigible solo con garantía mayor a cero | `cc46121` | ABI-38, ABI-39 |
| DEC-MI-05, DEC-MI-07 | Check-in corregido con motivo y registros anteriores conservados; corrección del ingreso con motivo y valores anteriores y nuevos, sin tocar los comprobantes emitidos | `cc46121`, `7a79d97` | ABI-41 |
| DEC-MI-02 | Reclamo de garantía rechazado como registro propio y continuación paga vinculada, sin duplicados | `75948ac` | - |
| DEC-MI-15, DEC-MI-14 | Motivos de cancelación e interrupción por catálogo («Otro» con descripción); plazo de retiro configurable, bandeja de retiro demorado y seguimientos, sin cierre automático | `ac7a56d` | ABI-29 (medios de devolución), ABI-40 |
| DEC-MI-08, DC25, DC30 | WhatsApp asistido con plantillas editables, mensaje editable, intento y confirmación manual (nunca entregado ni leído); consentimiento por finalidad y canal | `b4dd52c` | ABI-13 (etapa 2, fuera de alcance) |
| DEC-MI-06, DC26 | Firma opcional ligada al documento emitido, en pantalla o foto del papel firmado | `6a199dc` | - |
| DEC-MI-11, DC20 | Identidad del Equipo por IMEI y después serie, sin similitud; historial por identidad; corrección auditada | `c4ca1fd` | - |
| DC23AUD | Auditoría de todos los catálogos administrados | `5c0536d` y los anteriores | - |
| DEC-MI-09, DC24 | Compras como proceso propio: solicitudes manuales o sugeridas y confirmadas, órdenes de compra sin aprobación, recepciones parciales con ingreso de stock, último costo e histórico; proveedores administrados | `3434453` | - |
| DEC-MI-10, DC24LOT | Control por lote o serie; el stock existente queda como stock sin lote identificado; desperdicio y devolución; el libro valida lotes y concurrencia | `8699dbd` | - |
| DEC-MI-13, DC23 | Todos los catálogos de BR-REP-040 y DEC-MI-13 administrados con auditoría | `5c0536d`, `8699dbd`, `3434453`, `c8cd64f` | - |
| DC27B | Consultas de Órdenes, inventario, compras, reclamos, reportes y antecedentes como permisos configurables, con todos los roles como valor inicial | `c973bb0` | - |

## J. Alineadas en los ajustes funcionales del feedback de UAT (rama `feat/ajustes-funcionales-uat`)

Iteración 1 (bloques 1 a 4) e iteración 2 (bloques 5 a 8), 23/11/2026, iteración 3 (VAL-01 a VAL-11), 24 y 25/11/2026, y correcciones VAL-12 a VAL-21, 25 y 26/11/2026, y el catálogo de reparaciones, 27/11/2026, commits locales sin publicar ni desplegar. El registro de origen refleja este estado (`713a9b9` para la iteración 1, `2e93e9b` para la 2, `0a9630d` para la 3, `677a2db` para VAL-12 a 16, `403666a` para VAL-17 y 18, `0a593ea` para VAL-19 a 21 y `6e423e1` y `74af25b` para el catálogo de reparaciones y `b44488b` y `eb0bfbc` para el catálogo maestro de modelos y UAT 1). Detalle de pruebas y limitaciones: [`docs/ajustes-funcionales-discovery.md`](../docs/ajustes-funcionales-discovery.md), secciones 8, 10, 11.2 a 11.7, 13 y 14.

| Decisión | Qué hace el producto ahora | Commit | Qué sigue pendiente |
|---|---|---|---|
| DEC-AJ-01 | Permiso de presentación `DETALLE_TECNICO_CONSULTAR` para la información técnica del detalle de la Orden; la API no cambia | `8980e52` | - |
| DEC-AJ-02 | El adicional espera la autorización solo en CLIENTE_EXTERNO y aparece en «Pendientes de mi sector» de Recepción | `3788aa0` | - |
| DEC-AJ-03 | La entrega no exige el aviso (250 y 265 antes de 280); el envío confirmado de `LISTO_PARA_RETIRAR` registra 260; el retiro demorado corre desde que la Orden está lista; el progreso muestra 260 opcional y salteado | `5cf99f9`, `1a14ea5` | - |
| DEC-AJ-04 | Check-in faltante y entrega en una confirmación (269 y 265), con saldo exactamente 0 y custodia; un solo «Comprobante de entrega y garantía» con los términos | `7be27fe`, `1a3b55f`, `f51ce94` | - |
| DEC-AJ-05 | «Trabajo solicitado» en la recepción; enviar a revisión confirma la custodia con el comprobante de recepción | `0376f34`, `462ff87`, `e1ffcd0` | El ingreso de la garantía RMA sigue confirmando la custodia aparte |
| DEC-AJ-06 | «IMEI no disponible» con el `EQP-…`; «Registrar el IMEI real» hasta la entrega, con motivo, versión de la recepción y auditoría | `0376f34`, `869a003`, `e1ffcd0`, `a55b1b8` | ABI-41 para los demás datos del ingreso |
| DEC-AJ-07 | Verificación del ingreso obligatoria e informativa, en los comprobantes y como referencia del check-in de entrega; la garantía no cambia | `0376f34`, `462ff87`, `e1ffcd0` | - |
| DEC-AJ-08 | «Crear y generar el comprobante» con el canal presencial preseleccionado; visor con «Imprimir» como acción principal | `462ff87`, `e1ffcd0` | - |
| DEC-AJ-09 | Datos de la empresa y términos versionados (`rma.texto_legal`, versión 2 con P-04) administrados por Administración; cada comprobante conserva su versión; «¿Retira otra persona?» sin vínculo ni DNI | `b23732f`, `f51ce94`, `d657ca5`, `0552bbd`, `89a3e6a` | Revisión de los apartados 6 y 18 de los términos ([`docs/pendientes-producto.md`](../docs/pendientes-producto.md)) |
| DEC-AJ-10 | Formulario único de ajuste comercial con permisos por clase (cambiar o quitar exige los dos); «Revertir» y «Corregir» con `AJUSTE_REVERTIR`, solo de Administración, sin borrar registros y nunca después de la entrega; evidencia de precio original, importe y final, y recálculos por redefinición o cancelación; historial `ACC-REP-072` → EV-REP-041, ahora visible; comprobantes con el ajuste por trabajo y el de la Orden aparte, sin el motivo | `a2a896c`, `6aba17c`, `a76da9a`, `f9cf53e` | Un retiro no se revierte y el tope del importe fijo solo se controla al revertir o corregir ([`docs/pendientes-producto.md`](../docs/pendientes-producto.md), P-10 y P-11) |
| DEC-AJ-11 | `insumo.stock_minimo` opcional, editable con `INSUMO_GESTIONAR` y auditado; estado de reposición contra el disponible y lo en camino; filtro «Bajo mínimo» en Inventario, bandeja «Insumos a reponer» en Inicio y sugerencias de Compras hasta el mínimo, sin compras automáticas | `4c523c4`, `ffec63b`, `00ab211` | Mínimo por categoría y modelo (P-15) |
| DEC-AJ-12 | Precio único o por modelo (`precio_tipo_modelo`), sin respaldo genérico; precio manual con `PRECIO_MANUAL` y motivo, o pendiente; «Definir precio»; el Detalle copia nombre, modelo y origen del precio; cambio de modelo antes y después de autorizar; alta de modelos con `MODELO_EQUIPO_GESTIONAR`; historial `ACC-REP-083` → EV-REP-026 | `f3a216b`, `4b21e7c` | ABI-43 (línea iPhone 18, P-03); reportes por origen del precio (P-14) |
| DEC-AJ-13 | Importación de precios por modelo desde `.xlsx`, CSV o celdas pegadas (dependencia `openpyxl`), con plantilla, vista previa con los errores por celda y aplicación todo o nada, auditada por importación (`importacion_precio`) | `1e8a642`, `0ff410b` | Precios multimarca, fuera por D-13.2 (P-16) |
| DEC-AJ-14 | Categorías de dos niveles, fabricantes, variante y modelos compatibles del insumo (sin modelos, universal); «Insumos necesarios» del tipo; pieza elegida antes de reservar (automática si hay una sola compatible; `PIEZA_ELEGIR`), inicio rechazado sin pieza, sustitución con liberación y reserva nueva en una transacción y Compras con la pieza elegida; historial `ACC-REP-084` → EV-REP-010 y EV-REP-024 | `108840e`, `1bfe356`, `508cbaa`, `7fc4114` | Pieza preferida, importación de la clasificación y consumo por categoría (P-12 a P-14) |
| DEC-AJ-15 | Identificador provisional generado (00 + 13 dígitos, Luhn inválido), único y separado del IMEI real; IMEI obligatorio en el alta de la pantalla; «Registrar o corregir el IMEI real»; el `EQP-…` ya no se muestra como identificador | `72c6150` | La continuación de un reclamo de garantía y «Ninguno» en la vinculación no heredan el provisional |
| DEC-AJ-16 | Crear la Orden abre su detalle; el comprobante no se abre solo | `ffff22c` | - |
| DEC-AJ-17 | Barra con las tareas, «+ Trabajo», «+ Observación», WhatsApp, cancelar y «···»; pago, IMEI real y otra versión del comprobante en su sección | `ffff22c` | - |
| DEC-AJ-18 | Sin el formulario de consentimiento en la Orden; reglas y registros sin cambios | `be2cc63` | - |
| DEC-AJ-19 | Recepción agrega trabajos en revisión técnica o, en Cliente Externo, con la definición cerrada; origen RECEPCIÓN; ACC-REP-085. Desde DEC-AJ-23 ya no quedan pendientes del cliente | `d9c90bf` | ACC-REP-085 sin grafo (P2-23) |
| DEC-AJ-20 | Equipos RT con IMEI, modelo y clasificación; «+ Crear Orden de Reparación» vinculada al producto (`orden.producto_rt_id`), una activa por producto; sin «Equipo RT interno» en Nueva orden | `7adf266` | Confirmar con el negocio que Gestión RT informa Simple, Intermedia o Compleja; el resto de la etapa 2 de Reparación RT |
| DEC-AJ-21 | Compras abre en Órdenes de compra (Órdenes de compra, Costos, Solicitudes) | `d8ed9d8` | - |
| DEC-AJ-22 | Permisos por catálogo y operación, Mesas administrables, eliminación solo sin relaciones, categorías jerárquicas y Marcas | `fbaee4c`, `aed15c5` | Precios, motivos, plantillas y checklist siguen con un permiso de gestión único |
| DEC-AJ-23 | En Cliente Externo el trabajo de Recepción queda autorizado al agregarlo (`decision_cliente.origen` TRABAJO_DE_RECEPCION, sin canal, ACC-REP-086); el del Taller espera a Recepción. Diverge de HP-REP-001 de la baseline (`070 → 046 → 047`): para esos trabajos el comprobante de ingreso ya no registra 046/047 | `3e373bd`, `b541a9f` | ACC-REP-086 sin grafo (P2-23); el grafo de la baseline no tiene una arista 070 → 050 sin la decisión del cliente |
| DEC-AJ-24 | En Cliente Externo Recepción finaliza la definición en revisión técnica, también sin la revisión del técnico (065) | `3e373bd`, `b541a9f` | El grafo de la baseline no tiene un camino 055 → 080 sin 065 |
| DEC-AJ-25 | Nueva Orden no se cierra por accidente, la garantía una vez en el menú y «+ Descuento» en Cobros | `245f342` | - |
| DEC-AJ-26 | «Finalizar la definición» es el botón principal de la Orden mientras la carga está abierta | `cf58540`, `a6cd847` | - |
| DEC-AJ-27 | En Cliente Externo, finalizar emite una versión nueva del comprobante de ingreso y deja la Orden en la cola (150 → 170, prioridad 4) en una operación, también en el camino de revisión. Diverge de VAR-REP-001 de la baseline, donde la priorización (150) es manual | `a6cd847`, `cf58540` | El comprobante de autorización sigue existiendo para cambios posteriores a la finalización (P-21) |
| DEC-AJ-28 | «Buscar datos» completa el formulario con un único resultado, sin pisar lo cargado a mano | `eaec9aa` | - |
| DEC-AJ-29 | La Orden nueva de Cliente Externo queda en REQUERIMIENTO sin 045 ni 055 («Requiere agregar trabajos»); el alta registra la recepción y el comprobante de recepción (050/060) antes de 045. Diverge de HP-REP-001 de la baseline (045 → 070 → 050) y del inicio de VAR-REP-001 (el alta sin trabajos ya no va a 055) | `66e209d`, `eaec9aa` | El grafo de la baseline no tiene 040 → 050 sin decidir 045 |
| DEC-AJ-30 | El alta de Cliente Externo no acepta trabajo inicial; RT Interno y Equipos RT sí | `66e209d`, `eaec9aa` | - |
| DEC-AJ-31 | Tipo de Reparación (CR) → Variante → Modelo; cada Tipo + Variante es un Tipo de Reparación existente (TR), con su precio, puntaje, garantías, insumos y Mesas. La baseline no tiene variantes ni un nivel sobre el Tipo de Reparación | `51dfea8`, `f1d71d0`, `0c7c2c8` | - (matriz aprobada completa) |
| DEC-AJ-32 | El backend exige la compatibilidad del Tipo + Variante con el modelo al agregar o redefinir un trabajo (070, 075, 127, 128, 183); sin modelo identificado, por la marca de la variante. La baseline ofrece cualquier Tipo para cualquier equipo | `51dfea8`, `f1d71d0` | Catálogos Multimarca (P-23) |
| DEC-AJ-33 | Carga inicial reproducible del catálogo (archivos versionados, validación, vista previa, todo o nada, idempotente, solo local) | `51dfea8`, `60fac6e`, `0c7c2c8` | Segunda carga de precios, puntajes e insumos (P-24) |
| DEC-AJ-34 | Configuración por Tipo con detalle en ocho secciones; «+ Trabajo» solo con lo compatible, agrupado por Tipo con sus variantes | `f1d71d0` | Tipos anteriores sin clasificar (P-25) |
| DEC-AJ-35 | Una sola regla de equivalencia de modelos (conciliación, Configuración, carga del catálogo y Ventas); un equivalente no se crea ni se fusiona | `41fa2e1` | - |
| DEC-AJ-36 | Equivalencias versionadas tp_id → modelo técnico, propuestas por cada sincronización y administradas. La baseline no vincula los productos de Ventas con un catálogo técnico | `34fdcaa`, `1f798d4` | Revisar las ambiguas y pendientes al sincronizar en cada entorno |
| DEC-AJ-37 | La Orden de Equipos RT toma el modelo técnico de la equivalencia aprobada | `34fdcaa`, `1f798d4` | - |
| DEC-AJ-38 | La carga reutiliza Tipos existentes con vínculos explícitos por entorno (TR-003 y TR-004 en `rma_validacion`); Botón home solo para el iPhone 8 Plus (379 compatibilidades) | `230bcb7`, `1766ceb` | Vínculos del UAT, según su inventario |
| DEC-AJ-39 | VAL-30: «Registrar Check-in» junto al Equipo después del alta y antes de la entrega (Pendiente, Verificado, No verificable, con observación); el alta ya no pregunta por la verificación | `c87a0ba` | Si un check-in temprano debe reconfirmarse al entregar (hoy vale) |
| DEC-AJ-40 | VAL-31: el precio de cada trabajo es una copia histórica; un cambio del catálogo no recalcula trabajos, comprobantes ni cobros | `059eeef` (regresión, sin código) | — |
| DEC-AJ-41 | VAL-32: «+ Trabajo» y cada Detalle muestran Tipo, Variante y Modelo técnico con el precio de la combinación o pendiente | `fd67e40` | — |
| DEC-AJ-42 | VAL-35: Diagnóstico (CR-016) y Limpieza y mantenimiento (CR-017) con Apple y Multimarca (433 compatibilidades); los Tipos heredados sin historial se eliminan físicamente con su configuración propia, todo o nada. La baseline no elimina Tipos de Reparación: los desactiva | `e1e3bae`, `0c73d3e` | — (ABI-54 a 56 cerrados por DEC-AJ-44, 46 y 47) |
| DEC-AJ-43 | VAL-35: Configuración sin «Tipos sin clasificar» ni alta de tipos sueltos; heredados activos «Pendientes de migrar» | `1cff651` | — |
| DEC-AJ-44 | UAT 1 se inicializa sin Órdenes anteriores ni Tipos heredados y con el catálogo aprobado (operación administrativa `inicializar-uat`, una transacción verificada). La baseline no prevé eliminar Órdenes ni Tipos con historial | `9a9405a`, `537d4ed` | Ejecución en el UAT, con autorización posterior |
| DEC-AJ-45 | Todo Tipo de Reparación pertenece a una Categoría (CR → Variante → Modelo); sin Tipos sueltos; heredados con historial solo como transición. La baseline tiene Tipos de Reparación de un nivel | `d00fb75` | Cierre de la transición (restricción validada) cuando ningún entorno tenga heredados |
| DEC-AJ-46 | Diagnóstico y Limpieza y mantenimiento solo como CR-016 y CR-017; los heredados independientes se eliminan (ABI-54, opción C) | `e1e3bae`, `0c73d3e`, `9a9405a` | — |
| DEC-AJ-47 | Diagnóstico y Limpieza y mantenimiento · Multimarca, compatibles con cualquier modelo no Apple por una regla general de la combinación (ABI-55) | `dfc3279` | — |
| DEC-AJ-48 | VAL-37: Administración crea usuarios con rol y acceso, los edita, activa o desactiva y restablece su contraseña; cada usuario cambia la suya; una temporal aleatoria (en todos los entornos, UAT incluido) obliga a cambiarla antes de operar. La baseline no especifica la gestión de cuentas ni de contraseñas (DC27C: Supabase Auth) | `9affa65`, `c92b26b` | Configuración de UAT con autorización: la clave secreta de Supabase en Secret Manager |
| DEC-AJ-49 | VAL-39: la observación de la Orden de un Equipo RT es opcional al crearla y al corregir los datos del ingreso (P-29); sin ella la falla queda vacía, sin inventar un texto. Precisa DEC-AJ-20 | `0e93219`, `f9bfcc6` | Despliegue en UAT con autorización (sin migración) |
| DEC-AJ-51 | Producto → Clase (Repuesto, Insumo, Herramienta) → Categoría de esa Clase; Configuración → Productos con edición completa. La baseline habla de insumos sin Clase | `2ba84f9`, `8d79a81` | Revisión funcional; carga del catálogo normalizado |
| DEC-AJ-52 | Compatibilidad de Repuestos: marca del equipo y modelos del catálogo maestro, aprobadas y pendientes | `2ba84f9`, `139b93c` | Aprobar las compatibilidades compartidas pendientes |
| DEC-AJ-53 | Cambio de Clase con historial, auditado; la reserva activa bloquea y la pieza sin empezar se anula (RECLASIFICACION) | `2ba84f9` | — |
| DEC-AJ-54 | Solo los Repuestos se reservan y descuentan por Detalle; Insumos y Herramientas sin descuentos automáticos | `2ba84f9` | Descuentos de Insumos y Herramientas (funcionalidad futura) |
| DEC-AJ-55 | Importación del catálogo normalizado con vista previa, sin inventar datos | `139b93c` | Recibir y normalizar «Pedidos para sistema»; autorización para cargar fuera de local |
| DEC-AJ-56 | VAL-41: depuración controlada del catálogo heredado | `ed48f21` | Respaldo, inventario y autorización para ejecutarla en un entorno real |
| DEC-AJ-57 | Cierre del catálogo: Batería y Batería autoprogramable, tabla maestra con SKU, saldos iniciales y conciliación con las compras | `ecdd55d`, `c5b1245`, `4ed4046` | Recibir el CSV y el PDF del negocio y revisar la conciliación |
| DEC-AJ-58 | Configuración → Precios: matriz editable de precios por modelo (Apple), guardado agrupado por la importación y control optimista de ediciones concurrentes (huella y 409). La baseline no prevé una matriz editable de precios | `5a2f7f3` (publicado en el UAT), `95d9b60` (D-58.8, orden de la planilla) | Publicar `95d9b60` y la validación visual con Administración; Multimarca y retirar precios desde la matriz, en etapas siguientes |
| DEC-AJ-59 a 71 | Conciliación del stock físico de todo el inventario con el PDF de un recuento: vista previa, excepciones bloqueantes, una sola confirmación todo o nada con ajustes trazados, PDF original y snapshot por producto, historial, exclusiones auditadas (operativas en el reinicio del UAT, DEC-AJ-71) y `CONC-0000` como carga inicial única. La baseline solo preveía inventarios físicos periódicos sin este detalle | `1c50651`, `4ebc9b8`, `898f492`, `0e64d35` | Operación en el UAT (etapa 5, E5-A y E5-B, sin autorizar): los 15 SKU pendientes, la fecha efectiva del recuento y `CONC-0000`; habilitar la herramienta de `CONC-0000` en el UAT (propuesta en `docs/ajuste-inventario-pdf-discovery.md`, §20.4) |
| DEC-AJ-72 a 74 | Conciliación parcial automática: las excepciones de un producto o de una fila quedan en el historial, sin movimientos, y el resto se ajusta todo o nada; `CONC-0000` sin incorporar los SKU pendientes; y el ajuste individual por cantidad contada | Rama `feat/conciliacion-inventario`, migración `20261207000100` | Migración y despliegue en el UAT, sin autorizar (`docs/DESPLIEGUE_UAT.md`, §25) |
| DEC-AJ-50 | VAL-40: cabecera institucional única de los comprobantes nuevos (PDF y vista imprimible), con solo los datos de la empresa cargados; los emitidos antes se ven igual. La baseline no especifica el diseño de los documentos | `5b06c3f`, `1702171` | Revisión visual del negocio; logo oficial, valor oficial del violeta, comparación con el remito de referencia y datos de la empresa (P-27 y P-28); despliegue con autorización (sin migración) |
