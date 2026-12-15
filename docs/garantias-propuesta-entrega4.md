# Propuesta de la Entrega 4: simplificación de garantías y check-in (REQ015 y REQ007.3)

**Preparada:** 14/12/2026, para la aprobación del PO. Es una propuesta documental: no se implementa nada, no se modifican datos ni estructuras y no hay decisiones comerciales tomadas. Todo lo que es comercial está marcado **«decisión del PO»**.

**Base verificada:**
- `rt-rma-mvp` `mvp-v2` `058b67a` (con las Entregas 1 y 2 de Recepción, publicadas el 14/12);
- `business/` sincronizado con `rt-rma-app` `b5fe0f7`.

**Fuente:** el inventario completo, los datos del UAT y las 22 decisiones D-G están en [`garantias-discovery.md`](garantias-discovery.md). Este documento no los repite: los referencia como «discovery §N», los verifica contra el código y propone. Relacionados:
- [`recepcion-discovery.md`](recepcion-discovery.md), §4 (edición de Órdenes) y §6 (D-22 sobre D6);
- [`registro-maestro-requerimientos.md`](registro-maestro-requerimientos.md) (REQ015, REQ007.3, inconsistencia 4);
- [`pendientes-producto.md`](pendientes-producto.md) (P-08, P-24).

Todas las rutas son relativas a la raíz del repositorio. Clasificación: **CONSERVAR · ADAPTAR · DEPRECAR** (solo lectura de lo histórico) **· ELIMINAR · DECISIÓN DEL PO**.

---

## 0. Cambios desde el discovery (12/12, `d8d39fb`)

| Tema | Resultado de la verificación |
|---|---|
| Entregas 1 y 2 (`7a2dc24`, `cae7349`) | Tocaron `SeccionesAlta.tsx`, `altaUnaPantalla.ts` y `DocumentosOrden.tsx`, pero **no cambiaron la garantía ni el check-in**. Siguen los tres valores del alta «Realizado / No realizado / Sin registrar ahora» (`app/frontend/src/features/ordenes-reparacion/SeccionesAlta.tsx:204-235`) y el campo «Garantía (días)» por reparación (`SeccionesAlta.tsx:154-189`). Solo cambiaron los números de línea |
| Reglas de garantía en el backend | Sin cambios: `app/backend/app/domain/garantia.py`, `services/garantias.py`, `services/ordenes.py:403-661` y `services/documentos.py:193-227` coinciden con lo descripto en el discovery |
| Migraciones | Ninguna migración posterior al discovery toca la garantía ni el check-in. La última es `supabase/migrations/20261211000100_req012_orden_rt_crear.sql` |
| REQ007.3 | No se adelantó en la Entrega 1: los textos siguen sin cambios. Sigue vigente la recomendación del discovery de que salga con la Entrega 4 |
| **Hallazgo nuevo 1** | `crear_orden_garantia_rma` no controla el estado del trabajo de origen: acepta un trabajo **cancelado** (`app/backend/app/services/ordenes.py:520-526`). Además, el formulario lista todos los trabajos (`AccionesOrden.tsx:1890`), mientras que la vigencia solo se calcula para los COMPLETO (`app/backend/app/api/ordenes.py:336-360`). No figura en el discovery; ver la decisión D-G13 |
| **Hallazgo nuevo 2** | No hay límite de Órdenes de Garantía RMA por Orden de origen, ni control de una Garantía RMA sobre otra Garantía RMA ya entregada (`services/ordenes.py:501-511` solo exige que esté ENTREGADA y tenga cliente). BR-REP-019 deja fuera de alcance la «cantidad máxima de garantías». Sin impacto en esta entrega, pero conviene que el PO lo sepa (D-G13) |
| **Hallazgo nuevo 3** | Con «Sin registrar ahora», la Orden de Recepción sale con el plazo **genérico** del Tipo: 90 días en el catálogo (`application/catalogo_reparaciones.py:270`), o 30 en «Otros» (`services/reparaciones.py:282-295`). Al entregar se exige el check-in, y si resulta «No realizado» la garantía baja a 30 días. **El cliente firma un plazo al ingresar y recibe otro al retirar** (ver §7.2) |
| Operativo | La rama local `mvp-v2` de `rt-rma-mvp-conciliacion` está atrasada (`0b63047`). El worktree de esta propuesta se creó sobre `058b67a` (`origin/mvp-v2`), sin `fetch` y sin tocar esa rama |

---

## 1. El proceso actual de Garantía RMA, reutilizable

| Paso | Cómo funciona hoy | Evidencia | ¿Se reutiliza? |
|---|---|---|---|
| Disparo | Desde una Orden ENTREGADA, acción «Iniciar garantía RMA» (`GARANTIA_RMA_CREAR`, Recepción) | `app/backend/app/api/ordenes.py:734-761`; `app/backend/app/application/ingreso.py:784-866`; formulario `app/frontend/src/features/ordenes-reparacion/AccionesOrden.tsx:1854-1990` | Tal cual |
| Creación | Crea **una Orden nueva** `origen=RMA_GARANTIA_REPARACION`, `NO_COBRABLE`, sin Detalles propios, con el cliente y el equipo copiados. La Orden de origen no se modifica. Queda EN_REVISION, con la revisión técnica obligatoria | `services/ordenes.py:452-475, 597-614`; `domain/politicas.py:102-111` | Tal cual |
| Vínculo Orden ↔ Orden | `orden.orden_origen_id`, con la FK compuesta `unique (id, orden_origen_id)` | `services/ordenes.py:604`; `supabase/migrations/20261102000600_m2_ordenes_reparaciones.sql:61` | Tal cual |
| Elección de los trabajos cubiertos | De 1 a N `detalles_origen_ids` marcados con casillas, sin repetidos y de la misma Orden. Persisten en `rma.orden_detalle_origen`, inmutable | `services/ordenes.py:512-526, 605`; `m2…:494-511` | Tal cual |
| Vigencia | `evaluar_vigencia_garantia` calcula, **por cada trabajo**, `fecha_de_entrega(origen)` + `detalle.garantia_dias`, con el último día inclusive (`vencimiento_garantia`). Sin entrega o con 0 días no hay vigencia | `services/ordenes.py:387-434`; `domain/garantia.py:46-60` | **Adaptar:** solo la fuente de los días |
| Desde cuándo corre | Desde la entrega (`entrega.fecha`, o el último PROC-REP-270 en las Órdenes anteriores) | `services/ordenes.py:387-400` | Tal cual |
| Vista previa de la vigencia | `OrdenOut.garantia_por_detalle` muestra la vigencia de cada trabajo COMPLETO antes de iniciar | `api/ordenes.py:272, 336-360` | Adaptar (una sola vigencia) |
| Trabajo vencido | Se rechaza **todo el pedido** (`GarantiaVencidaError`), salvo que haya una excepción con motivo por trabajo (`GARANTIA_EXCEPCION`). El rechazo queda en `rma.reclamo_garantia` | `services/ordenes.py:528-595`; `application/ingreso.py:832-846` | Tal cual; la granularidad de la excepción es D-G13 |
| Trazabilidad original ↔ reproceso | Foto de la vigencia evaluada (`vigencia_garantia_origen`), pasos PROC-REP-035, 036 y 040 en el historial y, en los Detalles nuevos, `detalle_origen_id` obligatorio cuando hay más de un origen | `services/ordenes.py:606, 616-661`; `services/reparaciones.py:846-872`; `domain/models/orden_reparacion.py:49-61` | **Tal cual.** Es lo que permite medir reincidencias por trabajo y por técnico |
| Varios trabajos bajo garantía | Sí: una sola Orden RMA con N trabajos de origen. Cada trabajo nuevo apunta a su origen | `services/ordenes.py:465-467` | Tal cual |
| Garantía de lo hecho en la RMA | Política copiada del Tipo: `NUEVO_PLAZO`, `PLAZO_RESTANTE` o `SIN_GARANTIA` (ABI-38). Se aplica al emitir el comprobante final | `services/documentos.py:193-227, 281` | DECISIÓN DEL PO (D-G14) |
| Reportes | «Reprocesos y garantías» cuenta las Órdenes RMA y las excepciones; listado de reclamos rechazados | `application/consultas_operativas.py:183-259`; `app/frontend/src/features/reportes/` | Tal cual |

**Se reutiliza tal cual:** la creación, los vínculos (`orden_origen_id`, `orden_detalle_origen`, `detalle_origen_id`), la elección de trabajos, la excepción con su auditoría, los reclamos rechazados, los permisos y los reportes. **Solo se adapta** de dónde sale `garantia_dias` en el cálculo de la vigencia (§3, punto 5).

---

## 2. ¿Existe hoy una garantía completa de la Orden?

**No.** Hay solo elementos a nivel de Orden que no forman una garantía de la Orden: **parcial**.

| Evidencia | Qué muestra |
|---|---|
| BR-REP-041 (`business/rules/business-rules-v1.4.yaml`): «La garantía se asigna a cada Detalle de reparación, no solo a la Orden» | La regla vigente es por trabajo |
| `orden` no tiene columnas de garantía; sí las tienen `detalle.garantia_dias` (NOT NULL), `garantia_dias_sugerida` y `ajuste_garantia` por trabajo | `app/backend/app/domain/models/reparacion.py:241-253`; discovery §2.1 |
| La Garantía RMA exige elegir al menos un trabajo («La garantía exige al menos un Detalle origen») y evalúa la vigencia de cada uno | `services/ordenes.py:512-515, 403-434` |
| `VigenciaGarantiaOrigen`: «la vigencia y la excepción son por Detalle» (DEC-IT1-03) | `domain/models/orden_reparacion.py:49-61` |
| BF-16 («garantía por equipo») quedó postergado | `docs/ajustes-funcionales-discovery.md:21` |
| **Parcial 1:** el check-in es un dato de la Orden (`DatosRecepcion.checkin`, `rma.checkin`), pero su efecto se reparte en cada trabajo (`reaplicar_garantia_sugerida`) | `services/reparaciones.py:469-493` |
| **Parcial 2:** `{garantia_hasta}` (WhatsApp, plantilla oculta) es el **máximo** de los vencimientos de los trabajos: un vencimiento derivado de la Orden, no guardado | `services/comunicaciones.py:77-90` |
| **Parcial 3:** `empresa.condiciones_garantia` es un texto comercial único, sin plazo | `domain/models/catalogos.py:348-364` |

---

## 3. Modelo objetivo propuesto

Parte del modelo del discovery (§3) y lo **reduce** con una idea central: **la Orden pasa a ser la única fuente del plazo**, y el plazo de cada trabajo queda como **copia derivada**. Así los lectores existentes (documentos, vigencia RMA, `{garantia_hasta}`, antecedentes, reportes) siguen funcionando sin reescribirse.

1. **Una garantía por Orden:** días sugeridos, días definitivos y la fuente (resultado del check-in y parámetro aplicado). Los ajustes manuales se registran con motivo, append-only.
2. **Regla:** el resultado vigente del check-in determina los días sugeridos según un parámetro: general (recomendado) o por tipo de Orden (DECISIÓN DEL PO, D-G11).
3. **Sincronización:** una sola función reemplaza a `reaplicar_garantia_sugerida` y escribe el plazo de la Orden en `detalle.garantia_dias` de cada trabajo no cancelado. El plazo deja de editarse por trabajo.
4. **Vigencia:** desde la entrega, con el último día inclusive; se reutiliza `vencimiento_garantia` sin cambios (D-G8).
5. **Garantía RMA:** no se toca el circuito. `evaluar_vigencia_garantia` toma los días de la Orden de origen cuando ésta usa el modelo por Orden. Con la copia derivada (punto 3) **no hace falta tocar ni siquiera eso**: todos los trabajos elegidos dan el mismo vencimiento. Se conservan la elección de trabajos, `orden_detalle_origen`, `detalle_origen_id` y los reclamos.
6. **Pantallas:** Nueva Orden muestra una sola garantía, sugerida por el check-in y editable con motivo (sin el campo por reparación).
7. **Documentos:** la Orden de Recepción y el comprobante de entrega muestran una sola línea «Garantía de la Orden: N días (vence dd/mm/aaaa)».
8. **Discriminador por Orden** (`modelo_garantia`: `POR_DETALLE` / `POR_ORDEN`), como propone el discovery §4. Hace falta para que los documentos y los ajustes sepan qué mostrar y no mezclen los dos modelos en una misma Orden.

**Lo que se evita:** una tabla de vigencias nueva, un segundo cálculo de vencimiento y una Garantía RMA paralela.

---

## 4. Clasificación (objetivo: menos modelo, no uno más)

| Elemento | Clasificación | Motivo |
|---|---|---|
| Garantía individual por reparación (`detalle.garantia_dias`, `garantia_dias_sugerida`) | **DEPRECAR como fuente; CONSERVAR como copia derivada** | La leen los documentos, la vigencia RMA, los antecedentes y `{garantia_hasta}`. Es NOT NULL: no se elimina |
| Copia de la política en el trabajo (`garantia_con_checkin`, `garantia_sin_checkin`) | DEPRECAR | Foto histórica; las Órdenes nuevas no la necesitan |
| Garantía por modelo | **No existe**: no aplica | `20261124000300_precio_por_modelo.sql` no tiene columnas de garantía (discovery §2.2) |
| Garantía por tipo de reparación (`tipo_reparacion.garantia_con_checkin`, `garantia_sin_checkin`) | **DECISIÓN DEL PO** (D-G11); se recomienda DEPRECAR | Recomendado: un parámetro general. Los campos se ocultan en Configuración y no se borran |
| Plazo genérico del Tipo (`tipo_reparacion.garantia_dias`, oculto desde DEC-CFG-06) | DEPRECAR | Origen de la inconsistencia «sin check-in = 90» |
| Política RMA del Tipo (`politica_garantia_rma`) | DECISIÓN DEL PO (D-G14) | Si pasa a ser una regla de la Orden RMA, se depreca en el Tipo |
| Matrices de precios | CONSERVAR, sin cambios | No tienen garantía |
| Matriz de garantías (carga inicial con 90/30 por Tipo + Variante, P-24 de «garantías particulares») | DEPRECAR la carga de garantías; P-24 se cierra para garantías si se aprueba el parámetro general | `application/catalogo_reparaciones.py:264-291` |
| Ajuste manual de duración (`GARANTIA_AJUSTAR`, `POST /details/{d}/warranty`, `rma.ajuste_garantia`) | **ADAPTAR** a un ajuste de la Orden; DEPRECAR el endpoint por trabajo | Se conservan el tope de 730, el motivo, el permiso y la auditoría append-only |
| Garantías sugeridas (`garantia_sugerida`, `reaplicar_garantia_sugerida`) | ADAPTAR | Una sugerencia por Orden |
| Validaciones por trabajo (`tiene_garantia`, `_con_trabajos_con_garantia` para exigir el check-in) | ADAPTAR | Pasan a «la Orden tiene garantía mayor a cero y algún trabajo realizado» |
| Vigencia y excepción RMA por trabajo | CONSERVAR la estructura; la vigencia sale de la Orden | La granularidad de la excepción es D-G13 |
| Orden de Recepción y comprobante de entrega | ADAPTAR el formato nuevo; CONSERVAR los emitidos | Formato versionado (§5.4) |
| Certificado GARANTIA (`ContenidoGarantia`) | DEPRECAR (ya no se emite, DEC-AJ-04) | Solo para leer los emitidos |
| Términos y Condiciones v2 | CONSERVAR (los emitidos); ADAPTAR con una v3 | Apartados 1 y 6 (§7) |
| Reportes «Reprocesos y garantías» y reclamos | CONSERVAR | No dependen del plazo por trabajo |
| Antecedentes del equipo (garantía por trabajo) | ADAPTAR la presentación | `application/consultas_operativas.py:48, 119` |
| Plantilla WhatsApp GARANTIA (`{garantia_hasta}`) | CONSERVAR oculta; se reactiva solo si D-G19 | Ya funciona con la copia derivada |
| Pregunta DEC-AJ-07 (`funcionalidades_verificadas`) | DEPRECAR (ya retirada) | No es un check-in (D-G21) |
| Constantes 90/30/730 (`domain/garantia.py:17-20`) | ADAPTAR a los valores iniciales del parámetro | — |
| ELIMINAR | **Nada** en esta entrega | Tablas, columnas y datos se conservan (FKs, triggers de inmutabilidad, documentos y reclamos). Solo se retiran rutas de código cuando vence la última garantía heredada (§8) |

---

## 5. REQ007.3: check-in OK / NO OK

### 5.1 Situaciones a distinguir

| Situación | Hoy |
|---|---|
| Funcionamiento comprobado OK | «Realizado» (`realizado=true`) |
| Falla comprobada al ingresar | **No tiene valor propio**: se registra «Realizado» con observaciones, o «No realizado» por error |
| No se pudo comprobar (apagado, bloqueado, sin batería) | «No realizado» (`realizado=false`) |
| Check-in sin registrar | «Sin registrar ahora»: no se crea el registro |

### 5.2 Alternativas

| | A. Tres opciones planas | **B. Dos botones + motivo del NO OK (recomendada)** | C. Solo OK / NO OK |
|---|---|---|---|
| Pantalla | «OK», «NO OK: presenta fallas», «No se pudo comprobar» (+ «Sin registrar», si D-G3 lo permite) | «Check-in OK» / «Check-in NO OK». Con NO OK, una pregunta obligatoria: «Presenta fallas» o «No se pudo comprobar», más observación | «Check-in OK» / «Check-in NO OK»; la causa, en texto libre |
| Lo que pidió Recepción | Agrega un tercer botón | **Es literalmente lo pedido** (dos botones) | Lo pedido |
| Clics | 1 | 1 (OK) o 2 (NO OK) | 1 |
| Distinción interna | Sí | Sí | **No**: queda en texto libre, sin reportes ni reglas |
| Política de garantía | Puede diferenciar las dos negativas | Comparte la política por defecto y puede diferenciar si el PO lo pide | No puede diferenciar |
| Riesgo | Confundir «falla» con «no comprobado» en el mostrador | Bajo | Pierde un dato que los Términos tratan distinto (apartado 6 frente al apartado 9) |

**Recomendación: B.**
- Respeta el pedido de Recepción y conserva la distinción.
- Las dos situaciones negativas **comparten la política de garantía por defecto** (DECISIÓN DEL PO, D-G2 y D-G4). La distinción interna sirve para los documentos (texto distinto para el cliente), la evidencia ante reclamos y los reportes.
- Si el PO decide que una falla comprobada conserva la garantía completa sobre lo reparado (por ejemplo, porque la falla es justamente lo que se repara), B lo admite sin cambiar la pantalla.

### 5.3 Persistencia (aditiva y compatible con lo anterior)

- `rma.checkin.resultado text null check (resultado in ('OK','FALLA','NO_COMPROBABLE'))`. **Los registros anteriores quedan en `null`**: no se completan ni se reinterpretan.
- `realizado` (NOT NULL) se sigue escribiendo, derivado: `realizado = (resultado = 'OK')`. El código y los lectores actuales siguen funcionando. Las dos negativas dan hoy el plazo «sin check-in», y su comportamiento cambia solo cuando REQ015 lea `resultado`.
- `DatosRecepcion.checkin` (bool) se conserva. Se agrega `resultado_checkin` en el modelo de dominio y en `OrdenOut`.
- El comentario de `rma.checkin.realizado` (`m2…:336`) se actualiza en la migración: «derivado de `resultado` en los registros nuevos».

### 5.4 Textos: valores persistidos frente a etiquetas de presentación

| Registro o documento | Se muestra como |
|---|---|
| Registro nuevo `OK` | «Check-in OK» |
| Registro nuevo `FALLA` | «Check-in NO OK: presenta fallas ({observaciones})» |
| Registro nuevo `NO_COMPROBABLE` | «Check-in NO OK: no se pudo comprobar el funcionamiento ({observaciones})» |
| Registro anterior `realizado=true`, `resultado=null` | «Realizado (registro anterior)» |
| Registro anterior `realizado=false`, `resultado=null` | «No realizado: no se pudo comprobar (registro anterior)». **Nunca** se muestra como «NO OK por falla» |
| Documentos emitidos | Su `contenido` guarda solo el booleano. El texto lo elige el **formato** del documento: un `contenido` sin `resultado` se dibuja con los textos de siempre («Realizado / No realizado» en la Orden de Recepción, `DocumentosOrden.tsx:1395-1396, 1535-1536` y `application/documentos_pdf.py:593-598`; «Funciones básicas verificadas / No se pudieron verificar» en la entrega, `DocumentosOrden.tsx:1721-1729`). Solo un `contenido` con `resultado` usa los textos nuevos. `mismo_contenido` (`services/documentos.py:1214-1242`) no debe marcar como distinto un documento anterior |

Los textos exactos son DECISIÓN DEL PO (D-G16).

### 5.5 Impacto

| Área | Impacto |
|---|---|
| Nueva Orden | Reemplaza el grupo de tres radios (`SeccionesAlta.tsx:204-235`) por dos botones y la pregunta del NO OK. El «Sin registrar» depende de D-G3. `CheckinDelAlta` (`application/alta_recepcion.py:94, 124-133`) recibe `resultado` |
| Órdenes existentes | El modal «Registrar / Corregir Check-in» (`AccionesOrden.tsx:1359-1526`) usa las mismas opciones. Corregir un registro anterior crea un registro nuevo con `resultado`, sin tocar el anterior (DEC-MI-05). La corrección posterior es D-G5 |
| Documentos | Formato nuevo de la Orden de Recepción y del comprobante de entrega con `resultado`. Los emitidos no cambian (§5.4) |
| Garantías | Con REQ015, OK da los días de «OK» y FALLA / NO_COMPROBABLE dan los de «NO OK» (D-G1, D-G2). Sin REQ015, nada cambia (`realizado` derivado) |
| Historial | Hoy el check-in no deja paso en el historial (F7 de la Entrega 3). Se recomienda agregarlo con el resultado |
| Datos históricos | Sin migración de datos. En el UAT hay 66 registros (63 «Realizado» y 3 «No realizado», discovery §1); quedan como «registro anterior» |

---

## 6. Las 22 decisiones pendientes, por prioridad

Formato de cada ficha: **Hoy** · **Problema** · **Alternativas** · **Recomendada** · **Impacto funcional (F)** / **técnico (T)** · **Depende de**. Ninguna recomendación es una decisión: todas son DECISIÓN DEL PO.

### 6.1 Duración según el check-in

**D-G1. Duración con Check-in OK.**
- **Hoy:** 90 días por Tipo (`domain/garantia.py:35-38`); en el UAT se usan 30, 90 y 180.
- **Problema:** con una garantía por Orden hace falta un solo valor.
- **Alternativas:** 90 / otro valor / por tipo de Orden.
- **Recomendada:** un parámetro general con valor inicial 90.
- **F:** una sola cifra en el alta y en los documentos. **T:** un parámetro nuevo en Configuración (en `empresa` o en una tabla de parámetros).
- **Depende de:** D-G11.

**D-G8. Inicio y vencimiento.**
- **Hoy:** desde la entrega, con el último día inclusive (`domain/garantia.py:46-60`; `services/ordenes.py:387-400`).
- **Problema:** confirmar que se mantiene.
- **Alternativas:** desde la entrega / desde el ingreso / desde el aviso.
- **Recomendada:** desde la entrega, sin cambios.
- **F:** ninguno. **T:** ninguno; se reutiliza `vencimiento_garantia`.
- **Depende de:** —.

### 6.2 Equipos que no pudieron comprobarse

**D-G2. Duración con NO OK (incluye «no se pudo comprobar»).**
- **Hoy:** «No realizado» da 30 días (`domain/garantia.py:39-42`), pero los Términos v2, apartado 6, dicen «no cuentan con garantía» (§7).
- **Problema:** la regla y el comprobante se contradicen.
- **Alternativas:** 0 días (alinea con el apartado 6) / 30 días (se reescribe el apartado 6) / otro valor.
- **Recomendada:** que el PO elija el valor y que la regla y la v3 de los Términos salgan del **mismo** parámetro. Desde lo técnico, la opción más simple y coherente con el texto actual es 0 días para NO_COMPROBABLE.
- **F:** cambia lo que recibe el cliente sin comprobación. **T:** un parámetro; `tiene_garantia` con 0 deja de exigir el check-in para entregar.
- **Depende de:** D-G4, D-G17.

### 6.3 Falla comprobada frente a imposibilidad de comprobar

**D-G4. ¿Cuántos resultados tiene el check-in?**
- **Hoy:** un booleano; la falla no tiene valor propio.
- **Problema:** REQ007.3 pide OK / NO OK, y las dos negativas son situaciones distintas.
- **Alternativas:** A, B o C de §5.2.
- **Recomendada:** B (dos botones + motivo); las dos negativas comparten la política por defecto.
- **F:** un clic más solo en NO OK. **T:** columna `resultado`, aditiva.
- **Depende de:** D-G2, D-G16.

**D-G16. Textos de OK / NO OK y de los registros anteriores.**
- **Hoy:** cuatro vocabularios (discovery §1, punto 7).
- **Problema:** unificarlos sin alterar los documentos emitidos.
- **Alternativas:** textos de §5.4 / otros.
- **Recomendada:** los de §5.4, elegidos por el formato del documento.
- **F:** un solo vocabulario en las Órdenes nuevas. **T:** etiquetas en `etiquetas.ts`, documentos y PDF.
- **Depende de:** D-G4.

### 6.4 Check-in sin registrar

**D-G3. ¿Se puede crear la Orden sin check-in? ¿Con qué garantía?**
- **Hoy:** sí. Rige el genérico del Tipo (90, o 30 en «Otros»), y la Orden de Recepción lo imprime (hallazgo 3).
- **Problema:** el plazo firmado puede cambiar al entregar.
- **Alternativas:**
  - (a) check-in obligatorio en el alta;
  - (b) opcional, y la Orden de Recepción dice «garantía a definir según el check-in»;
  - (c) opcional, con el plazo de NO OK hasta que se registre.
- **Recomendada:** (b). Recepción no queda bloqueada con un equipo que todavía no se puede probar, y no se promete un plazo.
- **F:** alta sin bloqueo nuevo. **T:** la garantía de la Orden queda `null` hasta el check-in.
- **Depende de:** D-G18, D-G6.

**D-G5. Corrección posterior del check-in.**
- **Hoy:** se permite hasta la entrega, con motivo, y recalcula salvo que haya un ajuste manual (`services/garantias.py:129-188`).
- **Problema:** si el check-in es «de ingreso», ¿se puede cambiar después?
- **Alternativas:** se permite hasta la entrega / solo hasta el inicio de la reparación / no se permite.
- **Recomendada:** hasta la entrega, con motivo, recalculando la sugerida sin pisar un ajuste manual (como hoy). Se sugiere una versión nueva de la Orden de Recepción (F5).
- **F:** conserva la flexibilidad actual. **T:** se reutiliza `registrar_checkin_de_entrega`.
- **Depende de:** D-19 de Recepción (F5).

**D-G6. ¿Se mantiene la exigencia del check-in para entregar?**
- **Hoy:** PROC-REP-269 bloquea la entrega si algún trabajo tiene garantía (`services/garantias.py:98-126`).
- **Problema:** con (b) de D-G3, es la red que asegura que toda Orden entregada tenga su garantía definida.
- **Alternativas:** mantener / quitar.
- **Recomendada:** mantener, con el criterio «la Orden tiene garantía mayor a cero».
- **F:** sin cambios para Recepción. **T:** se adapta `_con_trabajos_con_garantia`.
- **Depende de:** D-G3.

**D-G18. ¿Qué muestra la Orden de Recepción sin check-in?**
- **Hoy:** el plazo genérico por trabajo.
- **Problema:** promete un plazo no definido.
- **Alternativas:** plazo definitivo / «a definir según el check-in» / ocultar la garantía.
- **Recomendada:** «a definir según el check-in»; con check-in, el plazo de la Orden.
- **F:** el documento no promete de más. **T:** el formato nuevo de la Orden de Recepción.
- **Depende de:** D-G3. Absorbe la parte «garantía» de D6 (**D-22** de Recepción).

### 6.5 Parametrización general o por tipo de Orden

**D-G11. Parámetro general o por Tipo de reparación.**
- **Hoy:** 90/30 en cada Tipo + Variante; P-24 tiene pendientes las garantías particulares.
- **Problema:** con varios trabajos de distinto Tipo no hay un plazo único sin una regla extra (por ejemplo, el máximo).
- **Alternativas:** parámetro general / por Tipo con la regla del máximo / general con excepción por Tipo.
- **Recomendada:** parámetro general. Es lo que reduce complejidad; los campos del Tipo se deprecan y se ocultan.
- **F:** Configuración más simple. **T:** se ocultan campos en `TiposReparacion.tsx` y `CatalogoTiposReparacion.tsx`, sin borrar columnas.
- **Depende de:** D-G1, D-G2.

**D-G12. Órdenes internas RT.**
- **Hoy:** no exigen check-in; el plazo del Tipo queda sin uso real (`domain/politicas.py:92-101`).
- **Problema:** con un parámetro general, ¿tienen garantía?
- **Alternativas:** sin garantía (0) / la de OK.
- **Recomendada:** sin garantía de la Orden: no se entregan a un cliente.
- **F:** ninguno visible. **T:** una regla según el origen.
- **Depende de:** D-G11.

**D-G10. Trabajos adicionales, agregados después o cancelados.**
- **Hoy:** toman el plazo del check-in vigente; los cancelados quedan fuera.
- **Problema:** confirmar que no alteran la garantía de la Orden.
- **Alternativas:** heredan la garantía de la Orden / la recalculan.
- **Recomendada:** heredan la de la Orden sin cambiarla; la copia derivada se escribe al agregarlos.
- **F:** ninguno. **T:** la función de sincronización se llama al definir, redefinir o agregar.
- **Depende de:** —.

### 6.6 Excepciones comerciales

**D-G7. Ajuste manual de la garantía de la Orden.**
- **Hoy:** por trabajo, entre 0 y 730, con motivo, `GARANTIA_AJUSTAR` (Recepción y Coordinación), antes de la entrega. En el UAT hay 35 ajustes.
- **Problema:** se pasa a la Orden; ¿mismos roles y tope?
- **Alternativas:** igual que hoy, por Orden / solo Coordinación / con un tope menor.
- **Recomendada:** igual que hoy, por Orden: mismo tope, motivo, permiso y auditoría append-only. Sumar Administración según D-21 de Recepción.
- **F:** un solo ajuste en lugar de N. **T:** `rma.ajuste_garantia_orden`, con el patrón de `rma.ajuste_garantia`.
- **Depende de:** D-21 de Recepción.

### 6.7 Órdenes abiertas e históricas

**D-G15. Órdenes abiertas al momento del cambio.**
- **Hoy:** —
- **Problema:** su Orden de Recepción ya informó un plazo por trabajo.
- **Alternativas:** terminan con el modelo heredado / se convierten.
- **Recomendada:** terminan con el modelo heredado (`POR_DETALLE`). No cambia lo que se le informó al cliente.
- **F:** durante un período conviven Órdenes de los dos modelos (cada una con uno solo). **T:** discriminador `modelo_garantia`; las existentes quedan en `POR_DETALLE`.
- **Depende de:** —.

**D-G22. ¿REQ007.3 sale con REQ015 o antes?**
- **Hoy:** pendiente.
- **Problema:** salir antes con solo cambiar el texto sobre el booleano reinterpreta los datos anteriores.
- **Alternativas:**
  - (a) juntos;
  - (b) antes, con la columna `resultado` y `realizado` derivado (§5.3), sin cambiar la garantía;
  - (c) antes, solo con textos sobre el booleano (**no recomendada**).
- **Recomendada:** (b) si Recepción lo necesita ya; si no, (a). Con (b), la contradicción del §7 sigue hasta REQ015, salvo la medida provisoria de §7.3.
- **F:** el vocabulario nuevo llega antes. **T:** fase 1 independiente (§9).
- **Depende de:** D-G4, D-G16.

### 6.8 Reutilización de la Garantía RMA

**D-G13. Elegibilidad con la garantía de la Orden.**
- **Hoy:** vigencia y excepción por trabajo (DEC-IT1-03).
- **Problema:** con una garantía por Orden, todos los trabajos vencen el mismo día.
- **Alternativas:**
  - (a) se siguen eligiendo los trabajos y la excepción sigue siendo por trabajo, aunque en la práctica vencen juntos;
  - (b) excepción única por Orden.
- **Recomendada:** (a). Cero cambios de estructura, y la trazabilidad por trabajo y por técnico queda intacta.
- **F:** sin cambios para Recepción. **T:** ninguno con la copia derivada.
- **Además:** decidir si se impide reclamar un trabajo **cancelado** y si se limitan las Garantías RMA sobre la misma Orden o sobre otra Garantía RMA (hallazgos 1 y 2).
- **Depende de:** D-G15.

**D-G14. La garantía de la Orden RMA.**
- **Hoy:** política por Tipo, sin valor inicial (ABI-38); sin check-in (`requiere_checkin_en_entrega=False`).
- **Problema:** con una garantía por Orden, la política del Tipo deja de tener sentido.
- **Alternativas:** nuevo plazo / plazo restante de la Orden de origen / sin garantía. Y además: ¿con check-in?
- **Recomendada:** **plazo restante** de la Orden de origen, como regla de la Orden RMA y no del Tipo; sin check-in. Evita extender la garantía de forma indefinida con reprocesos encadenados.
- **F:** comprobante de la RMA con el vencimiento original. **T:** se adapta `aplicar_politica_garantia_rma` y se depreca `politica_garantia_rma` en el Tipo.
- **Depende de:** D-G13.

**D-G20. Reporte de reincidencias por técnico y por trabajo.**
- **Hoy:** no existe; los datos sí (`detalle_origen_id`).
- **Problema:** es un valor que se pierde si no se usa la trazabilidad.
- **Alternativas:** se agrega ahora / después.
- **Recomendada:** después de la Entrega 4: no bloquea.
- **F:** calidad y desempeño. **T:** solo una consulta.
- **Depende de:** —.

### 6.9 Deprecación de configuraciones

**D-G19. Plantilla de WhatsApp GARANTIA.**
- **Hoy:** oculta (DEC-CFG-08); `{garantia_hasta}` = máximo entre los trabajos.
- **Problema:** con una garantía por Orden el dato es directo.
- **Alternativas:** reactivar / mantener oculta.
- **Recomendada:** mantener oculta. Funciona sin cambios con la copia derivada si se decide reactivarla.
- **F:** ninguno. **T:** ninguno.
- **Depende de:** —.

**D-G21. Pregunta histórica DEC-AJ-07 (`funcionalidades_verificadas`).**
- **Hoy:** retirada; se lee en las Órdenes anteriores.
- **Problema:** confirmar que no se usa como check-in.
- **Alternativas:** no se usa / se usa.
- **Recomendada:** no se usa; queda solo como lectura.
- **F:** ninguno. **T:** ninguno.
- **Depende de:** —.

### 6.10 Consistencia entre documentos y reglas

**D-G17. Términos y Condiciones v3.**
- **Hoy:** el apartado 1 dice «garantía indicada para cada trabajo» y el apartado 6, «sin garantía» para los equipos sin pruebas (P-08).
- **Problema:** las dos frases contradicen el modelo objetivo o la regla vigente (§7).
- **Alternativas:** v3 con los números del parámetro / v3 que remite a «la garantía indicada en este comprobante».
- **Recomendada:** v3 sin números fijos: el apartado 1 dice «la garantía de la Orden indicada en este comprobante» y el apartado 6 remite al resultado del check-in. Se publica desde Configuración junto con la fase 2.
- **F:** coherencia legal. **T:** solo datos (`texto_legal` versionado); los emitidos conservan v1 o v2.
- **Depende de:** D-G2.

**D-G9. Alcance de la cobertura.**
- **Hoy:** los Términos v2 dicen que cubre «el trabajo realizado y/o el repuesto colocado».
- **Problema:** «garantía de la Orden» puede leerse como garantía del equipo completo.
- **Alternativas:** lo realizado y lo colocado en la Orden / el equipo completo.
- **Recomendada:** lo realizado y lo colocado en la Orden. Una Orden sin reparación no tiene garantía, como hoy (`services/documentos.py:241-243`).
- **F:** evita reclamos ajenos a lo reparado. **T:** solo el texto.
- **Depende de:** D-G17.

---

## 7. Contradicción entre el comprobante y la garantía otorgada

### 7.1 Equipos que no se pudieron comprobar

| Fuente | Qué dice |
|---|---|
| Términos y Condiciones v2, apartado 6 (`app/backend/app/datos/terminos_condiciones_v2.json`) | «Los equipos que ingresen apagados, bloqueados, sin clave, sin acceso al sistema operativo o sin posibilidad de realizar pruebas funcionales completas, **no cuentan con garantía**, dado que resulta imposible verificar su correcto funcionamiento al momento del ingreso.» |
| Dónde se imprime | En el comprobante de entrega y garantía de toda Orden reparada (`app/backend/app/services/documentos.py:620-630`) |
| Regla de código | `garantia_sugerida(checkin=False)` devuelve `garantia_sin_checkin`, que vale 30 por defecto (`app/backend/app/domain/garantia.py:39-42`). El comentario de la base lo confirma: «falso si no (30 días)» (`supabase/migrations/20261102000600_m2_ordenes_reparaciones.sql:336`) |
| El mismo comprobante | Muestra «No se pudieron verificar las funciones básicas» (`DocumentosOrden.tsx:1721-1729`) y, **en la misma hoja**, «30 días, vence dd/mm/aaaa» por trabajo (`services/documentos.py:644-660`), junto al apartado 6 que dice que no hay garantía |
| Estado | Registrado como P-08 el 23/11/2026, sin decidir ([`pendientes-producto.md`](pendientes-producto.md)) |

### 7.2 Plazo firmado al ingresar frente al plazo entregado

Con «Sin registrar ahora», la Orden de Recepción que firma el cliente muestra el plazo genérico (90 días en un Tipo del catálogo). Al entregar se exige el check-in. Si resulta «No realizado», el comprobante de entrega dice 30 días, aunque nadie ajustó nada a mano. Evidencia:
- `altaUnaPantalla.ts:77-88` (sin check-in, `tipo.garantia_dias`);
- `application/catalogo_reparaciones.py:270`;
- `services/reparaciones.py:469-493`.

### 7.3 Cómo resolverlo

1. **Regla y texto desde la misma fuente:** el plazo de NO OK es un parámetro (D-G2) y la v3 de los Términos no escribe números, remite al plazo del comprobante (D-G17). Así no se pueden volver a separar.
2. **Si el PO elige 0 días para NO_COMPROBABLE**, el apartado 6 actual queda correcto y la v3 solo ajusta el apartado 1. **Si elige mantener los 30 días**, la v3 reescribe el apartado 6 («garantía reducida indicada en este comprobante»).
3. **Plazo firmado al ingresar:** con D-G3 (b) y D-G18, la Orden de Recepción no promete un plazo sin check-in.
4. **Medida provisoria, sin código, hasta la Entrega 4** (DECISIÓN DEL PO):
   - publicar desde Configuración una versión de los Términos con el apartado 6 alineado a la regla vigente; **o**
   - poner `garantia_sin_checkin = 0` en los Tipos desde Configuración.

   La segunda opción no alcanza a «Otros», que tiene 30 fijos en el código (`services/reparaciones.py:282-295`), ni a los trabajos ya definidos, que copiaron su política. Por eso se recomienda la primera.
5. Los comprobantes ya emitidos conservan su versión de los Términos (DEC-AJ-09): no se corrigen hacia atrás.

---

## 8. Compatibilidad histórica

| Principio | Cómo se cumple |
|---|---|
| Garantías otorgadas | Las Órdenes entregadas quedan en `POR_DETALLE`: su vigencia RMA se sigue calculando por trabajo con su `garantia_dias`. Nada se recalcula |
| Sin cambios comerciales retroactivos | Los parámetros nuevos rigen solo para las Órdenes `POR_ORDEN`, creadas desde el corte |
| Documentos históricos | `documento_emitido.contenido` es inmutable. El texto depende del formato y de que exista `resultado` (§5.4). Los Términos emitidos conservan v1 o v2 |
| Órdenes existentes funcionando | Mientras haya Órdenes `POR_DETALLE`, se conservan sus rutas de ajuste por trabajo y de cálculo |
| Órdenes abiertas al corte | Terminan con el modelo heredado (D-G15, recomendado). Si el PO prefiere convertirlas, solo se convierten las que no tienen Orden de Recepción firmada ni ajustes manuales, y con una versión nueva de la Orden de Recepción |
| Trazabilidad | `orden_detalle_origen`, `detalle_origen_id`, `ajuste_garantia`, `checkin` y `reclamo_garantia` no cambian: siguen siendo append-only, con sus triggers de inmutabilidad |
| Migración | **Aditiva y compatible con la versión anterior:** `orden.modelo_garantia` (default `POR_DETALLE`), columnas de garantía en `orden` (nullable), `rma.ajuste_garantia_orden` (append-only, con trigger, grants y evento) y `rma.checkin.resultado` (nullable). El backend anterior ignora las columnas nuevas y el nuevo lee las anteriores. Sin backfill de datos |
| Deprecación progresiva | (1) se ocultan los campos de garantía del Tipo y el campo por reparación; (2) se dejan de escribir en las Órdenes nuevas, salvo la copia derivada; (3) se retiran las rutas heredadas cuando vence la última garantía `POR_DETALLE` (entrega + hasta 730 días) |
| Eliminación | **No se elimina ninguna tabla, columna ni dato** sin una aprobación aparte. Las referencian FKs, la vista `v_detalle_version_vigente`, documentos y reclamos (discovery §4) |
| Scripts del UAT | Reinicio, inicialización y migración a São Paulo: sumar las columnas y la tabla nuevas |

---

## 9. Esbozo de implementación (sin implementar)

Antes de la fase 1: reemplazar las reglas en `rt-rma-app` (BR-REP-041, DEC-MI-01, DEC-AJ-39, DEC-AJ-83 (2) y las demás de discovery §2.9) y sincronizar `business/`.

| Fase | Contenido | Migración | Complejidad |
|---|---|---|---|
| **0. Decisiones y textos** | Decisiones del §6 en `rt-rma-app`; borrador de los Términos v3; opcional, la medida provisoria del §7.3 | No | Baja (sin código) |
| **1. REQ007.3** | `rma.checkin.resultado`; `realizado` derivado; dos botones y la pregunta del NO OK en el alta y en el modal; formato nuevo de los documentos con `resultado`; textos de los registros anteriores; paso de historial del check-in (F7). **La garantía no cambia** | Sí, aditiva (1 columna) | Baja-media |
| **2. Garantía de la Orden** | `orden.modelo_garantia` y columnas de garantía; parámetro general (D-G1, D-G2); función de sincronización que reemplaza a `reaplicar_garantia_sugerida` y escribe la copia derivada; ajuste por Orden (`GARANTIA_AJUSTAR`); alta con una sola garantía; Orden de Recepción y comprobante de entrega con una línea; criterio de exigencia del check-in por Orden; Términos v3 | Sí, aditiva (columnas en `orden` y una tabla append-only) | **Alta**: dominio, persistencia JSON y PostgreSQL, documentos, alta y pruebas |
| **3. Garantía RMA** | Política de la Orden RMA (D-G14); controles opcionales de los hallazgos 1 y 2 (D-G13); vista previa de la vigencia con una sola fecha | No (si se usa la copia derivada) | Media |
| **4. Configuración** | Ocultar los plazos del Tipo y la política RMA; cerrar P-24 para garantías; antecedentes con la garantía de la Orden | No | Baja |
| **5. Retiro del modelo heredado** | Cuando vence la última garantía `POR_DETALLE`: retirar del código las rutas de escritura por trabajo, conservando la lectura | No (las columnas quedan) | Baja-media, en ≥ 24 meses |

**Pruebas:** las expectativas de unos 75 archivos que mencionan la garantía o el check-in (discovery §2.9) cambian con la fase 2 y **requieren aprobación** (AGENTS.md). Los corpus de datos anteriores se conservan como prueba de compatibilidad. En cada fase corren `pytest`, `ruff check .`, `tests/postgres` y `npm run validate:all`.

**Orden sugerido:** 0 → 1 (puede salir sola si D-G22 = b) → 2 → 3 → 4, y la 5 en el futuro.

## 10. No verificado

- Si RMA-REPORT-01 (ramas locales sin integrar) lee `detalle.garantia_dias`. Con la copia derivada no debería verse afectado.
- No se ejecutaron pruebas ni se consultaron bases. Los datos del UAT son los del discovery (12/12).
- El efecto de un trabajo cancelado reclamado en una Garantía RMA (hallazgo 1) se dedujo de la lectura del código, no se probó.
