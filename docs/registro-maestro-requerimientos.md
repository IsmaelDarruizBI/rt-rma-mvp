# Registro maestro de requerimientos del UAT (REQ001 a REQ021)

**Preparado:** 12/12/2026, como Entregable A del discovery de Recepción ([`recepcion-discovery.md`](recepcion-discovery.md)). Aprobado por el PO el 12/12/2026 como fuente central de seguimiento; se mantiene actualizado. Última actualización: 14/12/2026 (Entregas 1 y 2 publicadas en el UAT).

**Base:**
- `rt-rma-mvp` `mvp-v2` `d0073d0`;
- `rt-rma-app` `spec/uat-req021` `a0f8d17` y `spec/uat-recepcion-e1e2` `b5fe0f7`;
- UAT: backend `rt-rma-uat-api-00074-pol`, frontend `dpl_4nfuUWXTbimkouKaiocmrwwkju9C`, 71 migraciones y 91 tablas.

**Fuentes:**
- fichas REQ001 a REQ011 y REQ021 (`datos-catalogo/discovery_uat/REQ001-REQ011_fichas.md`, fuera del repositorio);
- [`pendientes-producto.md`](pendientes-producto.md), P-41 a P-44;
- [`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md);
- [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 26 a 29;
- `business/decisions/decision-log-v1.4.yaml`.

Este registro consolida y enlaza: el detalle de cada requerimiento sigue en su fuente.

## Cómo leer los estados

En las fuentes, «aprobado por el PO» se usa para **la definición o la implementación**, no para la validación en el UAT. Por eso hay dos columnas separadas:

| Columna | Qué significa |
|---|---|
| **Definición** | Aprobado (decisión del PO registrada) · En discovery · Pendiente de definición · Absorbido |
| **Implementación** | Implementado · Parcial · No implementado · No requiere desarrollo |
| **UAT** | Publicado (fecha y revisión) · Configurado · No publicado |
| **Validación PO** | **Aprobada** solo si una fuente dice que el PO validó en el UAT · Pendiente · No aplica |

**Al 14/12/2026 ningún requerimiento tiene la validación funcional del PO aprobada.** Todos los publicados o configurados están pendientes de esa validación.

## Resumen

| Grupo | Requerimientos |
|---|---|
| Publicados en el UAT, pendientes de validación del PO | REQ001, 001.1, 002, 002.1, 003, 004, 005, 005.1, 006 (sin D6), 007, 007.1, 007.2, 007.4, 010, 010.1, 011, 012, 013 (con REQ014), 016 |
| Configurado en el UAT, pendiente de validación del PO | REQ021 |
| De ellos, Entregas 1 y 2 de Recepción, publicadas el 14/12 | REQ002.1, 007.1, 007.2, 007.4, 016 (P-45; DEC-AJ-88 y DEC-AJ-85 modificada); REQ013 con REQ014 (P-46; DEC-AJ-89) |
| Entrega 0, por configuración | REQ018 (resuelto; falta confirmar con Recepción la operación que falla), REQ019 (`CATEGORIA_INSUMO_CREAR`; el PO lo cambia desde la aplicación) |
| En discovery, entregas 3 y 4 pendientes | REQ017, REQ020 (Entrega 3); REQ015, REQ007.3 (Entrega 4, garantías: [`garantias-discovery.md`](garantias-discovery.md)) |
| Pendientes, sin ampliar el discovery en esta etapa | REQ008 (espera el archivo de Sistro), REQ009 (espera definición) |
| Absorbido | REQ014, en REQ013 |
| Pendiente de definición dentro de un requerimiento publicado | D6 (garantía y tiempo estimado en el alta); ver inconsistencia 4 |

## Registro

| ID | Descripción | Origen | Decisiones | Dependencias | Definición | Implementación | UAT | Validación PO | Pendientes | Referencias |
|---|---|---|---|---|---|---|---|---|---|---|
| REQ001 | Anular la Orden en una acción, con motivo y quién la pidió; lo que falta devolver no impide anular; las anulaciones salen en el reporte | Feedback de Recepción en el UAT | DEC-AJ-75 (modifica DC31); D1 | — | Aprobado (09/12) | Implementado | Publicado 09/12, `00060-naw` | Pendiente | Validación; casos residuales B2 y B4 de P-41 | P-41; §26 |
| REQ001.1 | Anular en un paso: «El cliente» y `CANC-CLIENTE` preseleccionados, sin casilla de confirmación | Validación del PO en el UAT (09/12, entrega 1.1) | DEC-AJ-80 | REQ001 | Aprobado (09/12) | Implementado | Publicado 09/12, `00063-luk` | Pendiente | Validación (§27.3) | P-41; §27 |
| REQ002 | PIN de desbloqueo opcional, cifrado, oculto con «Ver»; se borra al entregar, devolver o con «Equipo no recibido» | Feedback de Recepción | DEC-AJ-85 (modificada el 10/12); D8 | REQ007; secreto `RMA_PIN_CLAVE` | Aprobado (10/12) | Implementado | Publicado 10/12, `00067-keg` | Pendiente | Recorrido §28.8, pasos 3 y 5 | P-42; §28 |
| REQ002.1 | PIN visible sin apretar «Ver» | Recepción (12/12) | DEC-AJ-85 modificada (3) el 12/12; D-9 | REQ002 | Aprobado (12/12) | Implementado (Entrega 1, commit `7a2dc24`), en `mvp-v2` `d0073d0` | Publicado (14/12/2026, `rt-rma-uat-api-00074-pol`) | Pendiente | Validación del PO ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), §30.7) | [`recepcion-discovery.md`](recepcion-discovery.md) |
| REQ003 | Recepción no ve el Historial de la Orden | Feedback de Recepción | DEC-AJ-76; D3 | — | Aprobado (09/12) | Implementado | Publicado 09/12, `00060-naw` | Pendiente | Validación | P-41; §26 |
| REQ004 | La Orden de Recepción es el documento principal (firmas, sin PIN ni tiempo estimado); el comprobante de autorización ya no se emite | Feedback de Recepción | DEC-AJ-84; D7 | REQ007; D6 | Aprobado (10/12) | Implementado | Publicado 10/12, `00067-keg` | Pendiente | Recorrido §28.8, paso 2; logo y datos de la empresa | P-42; §28 |
| REQ005 | Editar nombre, teléfono y email del cliente desde la Orden, en cualquier estado (el DNI no); correcciones del alta | Feedback de Recepción | DEC-AJ-77; D10 | — | Aprobado (09/12) | Implementado | Publicado 09/12, `00060-naw` | Pendiente | Validación; B4 (modo JSON) | P-41; §26 |
| REQ005.1 | Editar los datos del equipo (marca, modelo, variante, color, IMEI, serie) hasta la entrega, con motivo y auditoría | Validación del PO (09/12, entrega 1.1) | DEC-AJ-81 | REQ005; DEC-AJ-12 y 14 | Aprobado (09/12) | Implementado | Publicado 09/12, `00063-luk` | Pendiente | ABI-41 sigue abierto para la falla y los demás datos de recepción | P-41; §27 |
| REQ006 | Repuestos fuera de la parametrización: buscador del catálogo, aviso y motivo si son incompatibles, también con el trabajo iniciado | Feedback de Recepción | DEC-AJ-86; D9 | Reservas y consumos | Aprobado (10/12) | Implementado | Publicado 10/12, `00067-keg` | Pendiente | Recorrido §28.8, paso 4 | P-42; §28 |
| REQ007 | Nueva Orden en una pantalla y una transacción: cliente, equipo, PIN, reparaciones, check-in, seña y resumen | Feedback de Recepción | DEC-AJ-83; D5; D6 sin aprobar | REQ002, REQ004; `PRECIO_MANUAL` | Aprobado (10/12) | Implementado, sin D6 | Publicado 10/12, `00067-keg` | Pendiente | Recorrido §28.8, paso 1; D6 | P-42; §28 |
| REQ007.1 | Orden de los campos del cliente: nombre y apellido, DNI, teléfono | Recepción (12/12) | DEC-AJ-88; ajusta DEC-AJ-83 | REQ007, REQ013 | Aprobado (12/12) | Implementado (Entrega 1, commit `7a2dc24`), en `mvp-v2` `d0073d0` | Publicado (14/12/2026, `rt-rma-uat-api-00074-pol`) | Pendiente | Validación del PO ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), §30.7) | [`recepcion-discovery.md`](recepcion-discovery.md) |
| REQ007.2 | Orden de los campos del equipo: IMEI, marca, modelo y variante, color, PIN | Recepción (12/12) | DEC-AJ-88; ajusta DEC-AJ-83 | REQ007, REQ005.1 | Aprobado (12/12) | Implementado (Entrega 1, commit `7a2dc24`), en `mvp-v2` `d0073d0` | Publicado (14/12/2026, `rt-rma-uat-api-00074-pol`) | Pendiente | Validación del PO ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), §30.7) | ídem |
| REQ007.3 | Resultado del check-in: «Check-in OK» y «Check-in NO OK» en lugar de «Realizado» y «No realizado» | Recepción (12/12) | Modifica DEC-AJ-83 (1); relacionado con DEC-MI-01 | REQ007, REQ004, **REQ015** | En discovery (Entrega 4, pendiente) | No implementado | No publicado | No aplica | Decisiones del PO, coordinadas con REQ015 | [`garantias-discovery.md`](garantias-discovery.md) |
| REQ007.4 | Quitar la seña de Nueva Orden | Recepción (12/12) | DEC-AJ-88; D-8; modifica DEC-AJ-83 (1) y (4) y DEC-AJ-84 (1) | REQ007, REQ004 | Aprobado (12/12) | Implementado (Entrega 1, commit `7a2dc24`), en `mvp-v2` `d0073d0` | Publicado (14/12/2026, `rt-rma-uat-api-00074-pol`) | Pendiente | Validación del PO ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), §30.7); el circuito de pagos posterior no cambia | [`recepcion-discovery.md`](recepcion-discovery.md) |
| REQ008 | Carga de clientes de Sistro | Feedback de Recepción | Abiertas en la ficha; DEC-MI-08, BR-REP-020 | Archivo de Sistro; REQ009 | Pendiente (espera el archivo) | No implementado | No publicado | No aplica | Archivo de muestra anonimizado. Sin ampliar en esta etapa | Ficha REQ008 |
| REQ009 | Precios mayoristas (alternativas A, B y C) | Feedback de Recepción | Abierta; reemplazaría DC19 y BR-REP-020 | REQ008 | Pendiente (espera definición) | No implementado | No publicado | No aplica | Elegir la alternativa. Sin ampliar en esta etapa | Ficha REQ009 |
| REQ010 | Compras muestra stock físico, reservado, disponible y en camino, y suma solicitudes | Feedback de Recepción | DEC-AJ-79 | Inventario | Aprobado (09/12) | Implementado | Publicado 09/12, `00060-naw` | Pendiente | Validación | P-41; §26 |
| REQ010.1 | «Ver solicitud» al armar la orden de compra | Validación del PO (09/12, entrega 1.1) | DEC-AJ-82 | REQ010 | Aprobado (09/12) | Implementado (muestra el código del usuario) | Publicado 09/12, `00063-luk` | Pendiente | Mejora: mostrar el nombre | P-41; §27 |
| REQ011 | Modificar el precio de un trabajo hasta la entrega, con motivo; la aceptación del cliente aparte | Feedback de Recepción | DEC-AJ-78; D4 | Descuentos, pagos | Aprobado (09/12) | Implementado | Publicado 09/12, `00060-naw` | Pendiente | Validación | P-41; §26 |
| REQ012 | El Técnico crea las Órdenes de Equipos RT, define sus trabajos y la Orden entra sola a la cola con prioridad 4 | PO (10/12) | DEC-AJ-87 | Migración `20261211000100` | Aprobado (10/12 y 11/12) | Implementado | Publicado 12/12, `00071-wow` | Pendiente | Recorrido §29.7 | P-43; §29 |
| REQ013 | Buscador de clientes y equipos («Buscar cliente o equipo», separado de «Consultar datos por DNI», antes «Buscar datos»; absorbe REQ014) | Recepción (12/12) | DEC-AJ-89; D-1 y D-2; amplía DEC-AJ-28 | REQ007.1; futuro REQ008 | Aprobado (12/12) | Implementado (Entrega 2, commit `cae7349`), en `mvp-v2` `d0073d0` | Publicado (14/12/2026, `rt-rma-uat-api-00074-pol`) | Pendiente | Validación del PO ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), §30.7) | [`recepcion-discovery.md`](recepcion-discovery.md) |
| REQ014 | Absorbido por REQ013; no se cuenta como desarrollo independiente | Recepción | — | REQ013 | Absorbido | — | — | — | — | — |
| REQ015 | Rediseño de garantías: una garantía por Orden según el check-in | Recepción (12/12) | DEC-MI-01, DEC-AJ-83 (2), DEC-AJ-09, D6 y otras | REQ007.3, REQ004 | En discovery (Entrega 4, bloque de garantías, pendiente) | No implementado | No publicado | No aplica | Decisiones del PO | [`garantias-discovery.md`](garantias-discovery.md) |
| REQ016 | WhatsApp al cliente desde el comprobante al terminar el ingreso | Recepción (12/12) | DEC-AJ-88; D-10 y D-11; amplía DEC-AJ-84 (2) | REQ007, REQ004 | Aprobado (12/12) | Implementado (Entrega 1, commit `7a2dc24`), en `mvp-v2` `d0073d0` | Publicado (14/12/2026, `rt-rma-uat-api-00074-pol`) | Pendiente | Validación del PO ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), §30.7) | [`recepcion-discovery.md`](recepcion-discovery.md) |
| REQ017 | Edición integral de Órdenes para corregir errores de carga | Recepción (12/12) | Extiende DEC-AJ-77, 78 y 81; ABI-41 | REQ005, 005.1, 011, REQ015 | En discovery (Entrega 3, pendiente) | Parcial (existen ediciones) | — | No aplica | Decisiones del PO | ídem, Entregable D |
| REQ018 | Ajustes de inventario por Recepción | Recepción (12/12) | DEC-MI-*, DEC-AJ-61 y 67 | REQ020 | Resuelto mediante configuración (12/12, Entrega 0) | No requiere desarrollo | Configuración vigente; sin cambios remotos | Pendiente | Confirmar con Recepción qué operación concreta le falla | ídem |
| REQ019 | Alta de categorías de insumos y de insumos nuevos por Recepción | Recepción (12/12) | DEC-AJ-14, 51 a 57; CFG-03; `CATEGORIA_INSUMO_CREAR` | — | Aprobado (12/12, Entrega 0): `CATEGORIA_INSUMO_CREAR` para Recepción | No requiere desarrollo | Pendiente: el PO hace el cambio desde la aplicación | Pendiente | Cambio de permiso por el PO; luego validación | ídem |
| REQ020 | Trazabilidad de los ajustes y cambios de inventario | Recepción (12/12) | — | REQ018 | En discovery (Entrega 3, pendiente) | Ver discovery | — | No aplica | Ver discovery | ídem |
| REQ021 | El Técnico sincroniza Equipos RT desde Gestión RT | Recepción (12/12) | DEC-RT-05 ampliada | REQ012 | Aprobado (12/12) | No requiere desarrollo | Configurado 12/12 por el operador | Pendiente | Validación del PO | P-44 |

## Inconsistencias y vacíos entre fuentes

1. **REQ021:** la ficha y el `evidence` de DEC-RT-05 todavía dicen «pendiente de configuración». La copia local de P-44 y `ESTADO_PROYECTO.md` ya dicen «configurado en UAT» (sin commit). Se corrige en la próxima actualización documental; DEC-RT-05 solo si se decide actualizar su evidencia.
2. **Quién sincroniza Equipos RT:** DEC-AJ-87 (2) y P-43 dicen «la sincronización sigue siendo de Administración». En el UAT sincronizan, desde el 01/12, Administración, Coordinación RMA y Recepción, y desde el 12/12 también el Técnico. La configuración del UAT ya difería del predeterminado; DEC-RT-05 ampliada lo aclara.
3. **Campos `gap` desactualizados:** DEC-AJ-75 a 87 siguen con «falta la integración y el despliegue», aunque están integradas y publicadas. Se corrige en `rt-rma-app` con una actualización de estado.
4. **A qué requerimiento pertenece D6** (garantía y tiempo estimado en el alta): la ficha lo pone en REQ007, `DESPLIEGUE_UAT.md` §28 en REQ006 y P-42 como punto aparte. **Propuesta:** absorberlo en REQ015 (la garantía) y en REQ004 o REQ007 (el tiempo estimado). Requiere decisión del PO (ver [`recepcion-discovery.md`](recepcion-discovery.md), decisiones).
5. **D1 a D10 no están escritas en el repositorio:** la ficha dice que están «en el mensaje que acompaña al archivo». Su efecto quedó en DEC-AJ-75 a 86.
6. **Fecha de la decisión de la entrega 1:** P-41 dice 08/12/2026 y DEC-AJ-75 a 79 dicen 09/12/2026.
7. **Sin fecha del feedback:** ninguna fuente registra cuándo informó Recepción cada requerimiento; solo las fechas de decisión.
8. **Recorridos de validación:** las entregas 1 y 1.1 (§26 y §27) no tienen un recorrido para el PO como §28.8 o §29.7.
9. **REQ002.1, REQ007.1 a 007.4 y REQ013 a 020** no estaban en ningún documento del repositorio hasta este discovery. Las entregas 1 y 2 se aprobaron el 12/12 y se cerraron el 13/12: P-45 y P-46 en `pendientes-producto.md`.
