# Discovery de la reunión del 22/12/2026: REQ024 a REQ027 (P-53 a P-56)

**Estado:** discovery del 28/12/2026 **resuelto por el PO el mismo día**; **cierre técnico conjunto aprobado por el PO el 29/12/2026** (decisiones D1 a D5 y C-02, sección «Cierre técnico conjunto»); **cierre funcional y técnico aprobado el 30/12/2026, con correcciones finales** (sección «Correcciones finales del cierre»). REQ024, REQ025 y REQ027 están **implementados en commits locales sin push** (`fe06e89` y `be4d58e`); REQ026 queda **postergado**. La resolución y lo implementado están en las secciones siguientes; el análisis original se conserva como antecedente (sus propuestas que el PO no tomó, como el origen `RT_GARANTIA_VENTA` o la vista interna del PIN, quedan descartadas).

**Base:** rama local `feat/pen-reunion-2212`, desde `mvp-v2` `bde134a`, que incluye P-50, DEC-AJ-98, P-51 y P2-47 (integrados, sin desplegar).

**Despliegue de P-50 y P-51:** suspendido el 26/12/2026 antes de cualquier cambio en el UAT, porque el preflight detectó actividad operativa. El PO decidió sumar estos cuatro requerimientos y hacer un despliegue conjunto, con nueva línea base, respaldo y ventana. No se reutilizan las huellas del preflight anterior.

**Fuera de esta iteración:** P-52.

## Identificadores

Se verificó la numeración en el registro maestro, en el backlog y en todas las ramas locales y remotas de `rt-rma-mvp` y `rt-rma-app`. La última de cada serie era REQ023, P-52 y DEC-AJ-99.

| Pedido | REQ | P | Decisión propuesta |
|---|---|---|---|
| PEN-01, identificador de garantía | REQ024 | P-53 | DEC-AJ-100 |
| PEN-02, reclasificación de una Orden de garantía | REQ025 | P-54 | DEC-AJ-101 |
| PEN-03, firma del comprobante de entrega | REQ026 | P-55 | DEC-AJ-102 |
| PEN-04, PIN en la Orden de Reparación impresa | REQ027 | P-56 | DEC-AJ-103 (modifica DEC-AJ-85, punto 3) |

DEC-AJ-100, DEC-AJ-101 y DEC-AJ-103 y la modificación de DEC-AJ-85 están en `rt-rma-app`, rama local `spec/reunion-2212` (worktree `rt-rma-app-pen`, desde `60d3411`), commit local `626a96a` sin publicar. DEC-AJ-102 queda reservada para REQ026, registrado como el pendiente abierto ABI-62. `business/` quedó sincronizado desde ese commit (`be4d58e`).

## Resolución del PO e implementación (28/12/2026)

| REQ | Resolución | Estado |
|---|---|---|
| REQ024 (P-53) | Solo un indicador: la casilla «Es una garantía». Sin origen nuevo, sin número ni fecha de venta, sin efecto operativo | Implementado, commit local (DEC-AJ-100) |
| REQ025 (P-54) | Reclasificación de Garantía RMA a Cliente Externo en la misma Orden, después de la revisión técnica y antes de ejecutar trabajos | Implementado, commit local (DEC-AJ-101) |
| REQ026 (P-55) | Postergado | Pendiente (ABI-62, DEC-AJ-102 reservada) |
| REQ027 (P-56) | El PIN en toda impresión del comprobante de ingreso existente, sin vista nueva | Implementado, commit local (DEC-AJ-103, modifica DEC-AJ-85) |

### REQ024: indicador «Es una garantía»

- **Dato:** `rma.orden.es_garantia` (booleano, falso por omisión; migración `20261228000100`). Sin completar datos históricos: una Orden de Garantía RMA cuenta como garantía por su origen (`indicador_garantia` se deriva). No se modificó ninguna Orden real.
- **Alta:** casilla en Nueva Orden de Cliente Externo y, desde el 29/12 (D3), en el alta de una Orden de Equipos RT desde un Producto RT (Gestión RT › Reparación RT), con el mismo efecto nulo.
- **Cambio posterior:** `PUT /api/orders/{id}/warranty-indicator`, con el permiso de corrección del ingreso (`INGRESO_CORREGIR`), y en una Orden entregada la operación `MARCAR_INDICADOR_GARANTIA` de la edición administrativa (P-51), donde alcanza `ORDEN_ENTREGADA_EDITAR` (DEC-AJ-99). El historial registra valor anterior, nuevo, usuario, fecha y motivo opcional (ACC-REP-023).
- **Consultas:** detalle, etiqueta y filtro del listado de Órdenes; filtro `garantia` en todos los endpoints de Reportes, columna en el histórico y columna «Es una garantía» al final del CSV (al final para no correr las columnas que ya usan las planillas).
- **Sin efecto operativo:** las pruebas verifican que no cambia precio, autorización, garantía ni circuito.

### REQ025: reclasificación a Cliente Externo

- **Ventana (ampliada por D1):** Orden de Garantía RMA abierta, con la revisión técnica registrada (no «sin reparación»), en revisión con la definición abierta **o con la definición cerrada** (habilitada o en cola), sin ejecuciones (tampoco interrumpidas) ni trabajos ejecutados, y una sola vez. Las reservas solo nacen al iniciar una ejecución (PROC-REP-185), así que en esta ventana no hay reservas que liberar. Se rechaza con el motivo si la Orden está tomada por un técnico (primero la libera el técnico o Coordinación) o si apareciera una reserva activa sin Ejecución.
- **Efecto, en una sola transacción:** se cancelan los trabajos de garantía pendientes con `cancelar_detalle`; el origen pasa a `CLIENTE_EXTERNO` en la misma fila; se conserva `orden_origen_id` y los Detalles de origen; la garantía de la Orden deja la referencia del vencimiento original y sigue el check-in (DEC-AJ-93); se registra la reclasificación (origen anterior y nuevo, usuario, fecha, motivo, trabajos cancelados, indicador) y la acción ACC-REP-089 (evento EV-REP-054). No se crean Órdenes, movimientos, ejecuciones ni entregas.
- **Después:** los trabajos nuevos son de Cliente Externo: cobrables, autorizados al definirse (DEC-AJ-98) y admitidos sin precio (DEC-AJ-96), con los servicios de definición, precio y reserva de siempre. Con la definición abierta, el técnico los agrega y finaliza la definición; con la definición cerrada, Recepción los agrega con «Agregar trabajo» (VAL-07), que los autoriza al definirse y los lleva a su factibilidad. La situación muestra «Requiere agregar trabajos» hasta entonces.
- **Indicador (D4):** reclasificar lo desmarca siempre; el historial conserva el origen y el valor anterior del indicador.
- **Pantalla:** «Reclasificar como cliente externo» está arriba del detalle de la Orden, para quien tiene el permiso (campo `accion_reclasificacion` de la Orden, aparte de la custodia).
- **Documentos:** los emitidos se conservan; los nuevos se emiten como Cliente Externo, sin la referencia ni la leyenda de garantía (dependen del origen vigente, no de `orden_origen_id`).
- **Permiso:** `ORDEN_RECLASIFICAR`, configurable, por omisión Recepción, Coordinación RMA y Administración.
- **Base:** tabla inmutable `rma.reclasificacion_orden` (una por Orden); el trigger `rma.orden_origen_validar` rechaza cualquier cambio de origen sin esa fila en la misma transacción, cualquier cambio de `orden_origen_id` y un alta de Cliente Externo con Orden de origen; el trigger diferido `rma.reclasificacion_orden_sin_huerfanas` rechaza, al confirmar la transacción, una fila sin el cambio de origen (migración `20261228000200`).
- **API:** `POST /api/orders/{id}/reclassification`, idempotente.
- **Contingencia:** `RMA_RECLASIFICACION=false` la apaga sin revertir migraciones (409 `RECLASIFICACION_DESACTIVADA`); lo reclasificado se sigue leyendo.

### REQ027: PIN en la impresión del comprobante de ingreso

- **Dónde:** el botón Imprimir de la **versión vigente** del comprobante de ingreso y autorización o de la Orden de Recepción (D5), también la copia del cliente. Una versión anterior se reimprime sin PIN. Se reutilizan el documento, el PDF y el circuito de impresión; no hay vista nueva.
- **Cuándo:** solo si la Orden tiene PIN y el usuario tiene `PIN_DESBLOQUEO_VER`; si no, el PDF sale como siempre, sin error. El PIN se descifra al imprimir y no se guarda en el documento emitido.
- **Dónde no:** la descarga, el adjunto y el texto de WhatsApp, los registros, la auditoría, los reportes y las exportaciones. La respuesta de la impresión lleva `Cache-Control: no-store`.
- **Eliminación:** sin cambios (entrega, devolución, equipo no recibido); una reimpresión posterior sale sin PIN e igual a la descarga.
- **Aviso:** «La copia impresa incluye el PIN de desbloqueo del equipo. Entregala solo al cliente.», sin confirmación obligatoria.
- **PIN que no se puede recuperar:** si hay un PIN vigente pero no se puede leer (sin la clave o con una clave rotada), la impresión sale sin él, la respuesta lleva `X-Aviso-Pin: ILEGIBLE` (expuesto por CORS) y la pantalla avisa: «El equipo tiene PIN, pero no se pudo recuperar para la impresión: la copia salió sin el PIN. Avisá a Administración.».

### Revisión independiente y correcciones (28-29/12/2026)

Una revisión independiente del código (sin ver estas conclusiones) y las capturas con datos sintéticos encontraron:

| Hallazgo | Gravedad | Corrección |
|---|---|---|
| Después de reclasificar, «+ Trabajo» pedía el «Trabajo original de la garantía» y el backend lo rechazaba: no se podían agregar los trabajos cobrables | Alta | `application/consultas.py` `detalles_origen_de`: sin Detalles de origen fuera de Garantía RMA (la referencia a la Orden original se conserva) |
| Con todos los trabajos cancelados, la regla DC31 dejaba la Orden «Sin trabajos vigentes» (devolver y anular) y sin la acción del técnico para agregar trabajos | Alta | `services/cancelaciones.py` `espera_trabajos_tras_reclasificar`: mientras la definición sigue abierta no está «sin trabajos»; `application/situacion.py`: «Requiere agregar trabajos» con la tarea «Agregar los trabajos cobrables». Si se finaliza sin agregar nada, rige DC31 como siempre |
| Leyendas «Garantía de la Orden X» y «garantía de X» en una Orden reclasificada | Baja | Detalle, antecedentes e identidad del equipo: solo con origen Garantía RMA |
| Imprimir fallaba si el PIN guardado no se podía leer (sin clave o clave rotada) | Baja | `pin_para_impresion` imprime sin PIN |
| P-51: preparar dos veces el indicador rompía toda la edición | Baja | El botón queda deshabilitado con un cambio preparado |
| Por SQL directo se puede insertar una reclasificación sin cambiar el origen (queda huérfana e impide reclasificar esa Orden) | Baja | Resuelto el 29/12: trigger diferido `rma.reclasificacion_orden_sin_huerfanas` (prueba en `tests/postgres/test_reunion_2212_postgres.py`) |

Las pruebas de regresión de los cuatro primeros están en `tests/test_reunion_2212.py`.

### Decisiones adicionales del PO (respondidas el 29/12/2026)

| # | Pregunta | Respuesta del PO |
|---|---|---|
| 1 | REQ025 con la definición ya cerrada | **D1:** se permite mientras no haya comenzado la ejecución de ningún trabajo |
| 2 | REQ027 en la descarga | **D2:** el PIN solo en la impresión del comprobante de ingreso existente, también la copia del cliente; nunca en la descarga, WhatsApp, documentos históricos guardados, reportes, exportaciones, registros ni auditoría |
| 3 | REQ024 en el alta RT | **D3:** la casilla también en el alta de Equipos RT, sin efecto operativo |
| 4 | REQ025, indicador después de reclasificar | **D4:** se desmarca siempre; el historial conserva el origen y el valor anterior |
| — | PIN en versiones anteriores | **D5:** el PIN vigente solo en la versión vigente; una vez eliminado, ninguna impresión lo recupera |

## Cierre técnico conjunto (29/12/2026)

Aprobación del PO del 29/12/2026, con las decisiones de la tabla anterior, C-02 y estas correcciones. Sin commits, push, integración ni despliegue.

### Implementación de D1 a D5

- **D1:** `services/reclasificacion.py`: estados reclasificables EN_REVISION, HABILITADA y EN_COLA; rechazo con ejecución (también interrumpida), trabajo en progreso o completo, toma activa o reserva activa. Se reutilizan `cancelar_detalle` (cancelación), `agregar_trabajo_recepcion` (VAL-07, redefinición con la definición cerrada) y la autorización al definirse (DEC-AJ-98). La Orden conserva número, documentos y relaciones; todo en una transacción, sin movimientos ni operaciones de inventario.
- **D2 y D5:** `application/documentos.py` `pdf_para_imprimir`: el PIN solo si el documento es la Orden de Recepción vigente (`orden_de_recepcion_vigente`); el frontend aplica la misma regla (`reglasGarantiaPin.llevaPinAlImprimir`). Cifrado y permisos sin cambios.
- **D3:** `crear_orden_desde_producto_rt(..., es_garantia)` y la casilla en `ReparacionRt.tsx`.
- **D4:** la reclasificación guarda `es_garantia=false` y su observación del historial incluye el valor anterior del indicador. La API ignora un `es_garantia` enviado por una pantalla anterior.

### Correcciones técnicas

- **Sin reclasificaciones huérfanas:** trigger diferido en la migración `20261228000200` (no aplicada fuera de PostgreSQL local).
- **«Reclasificar» accesible:** arriba del detalle de la Orden. Se publica en el campo propio `accion_reclasificacion`, aparte de `acciones_custodia`, para respetar el control VAL-36 (toda acción de la custodia tiene su formulario en «Cliente y equipo» o «Documentos»); el indicador sí queda registrado como formulario de la custodia.
- **Aviso de PIN que no se puede recuperar** (REQ027, arriba).
- **P-51:** la operación `MARCAR_INDICADOR_GARANTIA` de la edición administrativa y sus pruebas siguen pasando; con un cambio de indicador preparado el botón queda deshabilitado.
- **Documentos históricos:** ninguna corrección modifica documentos emitidos; las pruebas lo verifican en la reclasificación, el PIN y C-02.
- **Interruptor de contingencia** `RMA_RECLASIFICACION` (DESPLIEGUE_UAT, sección 37).

### C-02: plazos de 180 y 30 días

- **Órdenes nuevas:** copian los parámetros vigentes al crearse (DEC-AJ-93). Se cambia `GARANTIA_CHECKIN_OK_DIAS` a 180 desde Configuración (mecanismo auditado de siempre); NO OK ya vale 30. **No se cambió ningún parámetro remoto.**
- **Órdenes abiertas sin garantía otorgada:** regularización única, excepción aprobada a DEC-AJ-93 (2): `services/garantia_orden.py` `plazos_actualizables` y `actualizar_plazos` (reutilizan `aplicar_checkin` y `sincronizar_copias`), `application/regularizacion_garantias.py` y `scripts/regularizar_garantias.py`.
  - Alcance: Órdenes abiertas de Cliente Externo, sin entregar, sin ajuste manual, con garantía por Orden y con otros plazos copiados.
  - Quedan como estaban: garantías entregadas, ajustes manuales, Garantías RMA (vencimiento original), Equipos RT, Órdenes con garantía por trabajo y documentos emitidos.
  - Vista previa de solo lectura por omisión (diagnóstico); `--aplicar` registra cada Orden en su transacción, con la acción ACC-REP-090 (evento EV-REP-055) y los plazos anteriores y nuevos en el historial. Idempotente.
  - **No se ejecutó sobre datos reales.** Se ejecuta solo con autorización, después del despliegue y de cambiar el parámetro (DESPLIEGUE_UAT, sección 37).
- **Riesgo residual:** una Orden abierta cuya Orden de Recepción ya se emitió conserva ese documento con el plazo anterior. Si se quiere entregar al cliente con el plazo nuevo, se emite una versión nueva con el mecanismo de siempre.

## REQ024 (PEN-01). Identificador de garantía: venta o servicio técnico

### 1. Situación actual

- **La Orden tiene tres orígenes** (`domain/models/enums.py:13-29` y el `CHECK` de `rma.orden.origen`, migración `20261102000600`, línea 22):
  - `CLIENTE_EXTERNO`;
  - `RT_INTERNO` («Equipos RT»);
  - `RMA_GARANTIA_REPARACION` («Garantía RMA»).
- **La garantía de servicio técnico ya existe:** es el origen `RMA_GARANTIA_REPARACION`.
  - Se crea desde una Orden entregada con `POST /api/orders/{id}/warranty-rma`, con el permiso `GARANTIA_RMA_CREAR` (Recepción).
  - Valida la vigencia; si está vencida y no hay excepción, registra el reclamo rechazado.
  - Copia cliente y equipo, y guarda el vínculo `orden_origen_id` y los Detalles reclamados (`rma.orden_detalle_origen`).
  - La restricción `orden_garantia_con_origen` exige ese vínculo en las Órdenes de garantía y lo prohíbe en las demás.
- **La garantía de venta no existe en el código.** El enum la excluye a propósito («`RT_GARANTIA_VENTA` queda deliberadamente afuera») y una prueba lo verifica (`tests/test_politica_origen.py:51-53`). `DEUDA_TECNICA.md` la registra como P1-5.
- **`business/` sí la define:** el origen `RT_GARANTIA_VENTA` y PROC-REP-025 (`repair-management-v1.4.yaml`, líneas 236-284). Gestión RT valida la garantía comercial y RMA recibe la solicitud con la referencia del documento de venta.
- **Los datos de la venta no se leen.** La planilla de Productos de Gestión RT tiene `producto_ov`, `producto_precio_vendido` y `producto_fecha_venta` (`integraciones/gestion_rt/contrato.py:41`). DEC-RT-01 los excluye por ser datos comerciales. RMA nunca escribe en Gestión RT.
- **Dónde se ve hoy el origen:**
  - filtro del listado (`ListadoOrdenes.tsx:316-324`);
  - línea «Garantía de la Orden X» en el listado y en el detalle;
  - código crudo en «Datos técnicos»;
  - columna y filtro de origen en el dashboard y su CSV (`api/reportes.py`, `reporting/dashboard.py:630-634`);
  - contador `garantias_rma` en el reporte operativo.
  
  No hay una insignia de origen en el encabezado de la Orden.

### 2. Funcionalidades reutilizables

- `OrigenOrden`, `politica_de` (`domain/politicas.py:91-123`) y las etiquetas de `etiquetas.ts`.
- El alta de Nueva Orden (REQ007), con el selector de origen de REQ007.5.
- Los filtros por origen del listado y del dashboard (REQ022): **los reportes no necesitan un mecanismo nuevo**, solo el valor nuevo.

### 3. Diferencias

- Falta el tipo «garantía de venta».
- Falta un rótulo claro y visible que distinga los dos tipos de garantía en el encabezado, el listado y los documentos.

### 4. Propuesta funcional

1. **«Garantía de servicio técnico»** es el nombre visible del origen actual `RMA_GARANTIA_REPARACION`. No cambian los datos ni el flujo.
2. **«Garantía de venta»** es un origen nuevo, `RT_GARANTIA_VENTA`, el que ya define `business/`.
   - **Alta:** desde Nueva Orden. Se cargan cliente y equipo como en `CLIENTE_EXTERNO`, más la **referencia de la venta**: número de comprobante u orden de venta y fecha de venta, ingresados a mano.
   - **Validación de la garantía:** RMA **no valida** si la garantía comercial corresponde; lo decide Gestión RT (PROC-REP-025).
   - **Política:** no cobrable al cliente, sin autorización del cliente. Con comprobante de recepción y entrega al cliente, como la garantía de servicio técnico.
3. **Identificador visible** en:
   - el encabezado de la Orden: insignia «Garantía de venta» o «Garantía de servicio técnico»;
   - el listado (columna y filtro);
   - la Orden de Recepción y el comprobante de entrega: una leyenda con el tipo de garantía;
   - el dashboard: filtro y columna del CSV.

### 5. Propuesta técnica

- Valor `RT_GARANTIA_VENTA` en `OrigenOrden`, en `politica_de` (`NO_COBRABLE`, sin autorización ni check-in, salvo otra decisión) y en las etiquetas.
- Columnas opcionales de la referencia de la venta en `rma.orden`, con un `CHECK` que las admita solo con ese origen. No se lee Gestión RT: se mantiene DEC-RT-01.
- El tipo de garantía se **deriva del origen**: no se guarda un segundo campo que pueda contradecirlo.
- En los documentos, un campo opcional del snapshot: los ya emitidos no cambian.

### 6. Base de datos

Una migración aditiva:
- amplía el `CHECK` de `origen`;
- agrega las columnas opcionales de la referencia de la venta con su `CHECK`.

`orden_garantia_con_origen` no cambia: la garantía de venta no tiene una Orden RMA de origen.

### 7. Permisos

Un permiso nuevo, `GARANTIA_VENTA_CREAR`, con Recepción por defecto, como `GARANTIA_RMA_CREAR`. Es configurable.

### 8. Riesgos y compatibilidad

- **El backend anterior no lee el valor nuevo** (falla de validación, como pasó con `AUTOMATICA`). La vuelta atrás sería, otra vez, a una revisión de contingencia. El alta de garantías de venta tendría su propio interruptor apagado.
- **Pruebas que cambian:** `test_politica_origen.py` deja de exigir que el valor no exista.
- **Reportes:** un valor nuevo en los filtros y en el CSV. Los históricos no cambian.

### 9. Decisiones pendientes del PO

1. Si la garantía de venta es un origen propio (recomendado, alineado con `business/`) o una marca sobre una Orden de cliente externo.
2. Qué datos de la venta se cargan y si son obligatorios: número de comprobante, fecha, vendedor.
3. Si RMA controla un plazo de garantía de venta (por ejemplo 180 días desde la venta) o solo registra la referencia. Ver la configuración C-02.
4. Si se cobra algo en algún caso (un daño no cubierto): lleva a REQ025.
5. Qué garantía tiene la reparación hecha bajo garantía de venta.
6. Los nombres visibles definitivos.

### 10. Complejidad

**Media.** Una migración, el origen, la política, el alta, los rótulos y los documentos. Pruebas en JSON, PostgreSQL y frontend.

---

## REQ025 (PEN-02). Reclasificar una Orden de garantía como Orden de cliente externo

### 1. Situación actual

- **El origen no cambia nunca:**
  - el backend rechaza cualquier cambio de `origen` o `orden_origen_id` (`storage/postgres/ordenes.py:1637-1651`);
  - REQ023 los deja fuera del override (migración `20261221000100`);
  - en la base, `orden_garantia_con_origen` ata `RMA_GARANTIA_REPARACION` con `orden_origen_id`;
  - la clave foránea de `rma.orden_detalle_origen`, cuyas filas son inmutables, apunta a `orden(id, orden_origen_id)`. **PostgreSQL no deja vaciar el vínculo de una Orden que ya tiene Detalles reclamados.**
- **Lo que cambia por origen** (`politica_de`):
  - la garantía es no cobrable y la de cliente externo, cobrable;
  - la de cliente externo pide la autorización del cliente, hoy automática por DEC-AJ-98, y el check-in antes de la entrega;
  - la base rechaza pagos fuera de `CLIENTE_EXTERNO`;
  - la vista de saldo cuenta los precios pendientes solo en cliente externo;
  - la garantía conserva el vencimiento original (D-G14, `PLAZO_RESTANTE`);
  - la ruta del proceso difiere: la garantía no pasa por PROC-REP-046, 047 ni 266.
- **Después de la revisión técnica** (PROC-REP-065 y 068) la Orden sigue a la definición de Detalles (075) y a la factibilidad (080), o termina «sin reparación» (069). **No hay nada para «la garantía no cubre».** DEC-AJ-02 dejó explícitamente el cobro de un adicional fuera de garantía como una decisión futura.
- **Precedente de «Orden nueva»:** `continuar_como_pago` de los reclamos rechazados (DEC-MI-02, `application/reclamos.py`) crea una Orden de cliente externo vinculada. Funciona solo al ingreso, con la garantía vencida, antes de que exista la Orden de garantía.
- **El inventario no depende del origen:** reservas y consumos se atan a la Orden y al Detalle.

### 2. Funcionalidades reutilizables

- Las políticas por origen (`politica_de`): al cambiar el origen, rigen las de cliente externo sin código nuevo en cada etapa.
- Los casos de uso de definición de Detalles, precio (incluido P-50, precio pendiente), autorización automática (DEC-AJ-98), check-in, pagos y entrega.
- La reemisión de la Orden de Recepción con versión y motivo (REQ017 y REQ023).
- El registro de acciones (`registrar_accion_funcional`, con un evento nuevo como EV-REP-053) y la vista previa de REQ023 como patrón.
- La copia del cliente y del equipo de las garantías (`ingreso.py`), para actualizar los datos si cambian.

### 3. Diferencias

- No hay una transición de origen.
- No hay un registro de la reclasificación (quién, cuándo, por qué y desde qué origen).
- Las restricciones de la base y del backend la impiden.

### 4. Propuesta funcional

Se reclasifica **la misma Orden**, sin crear otra. Así no se mueven reservas, consumos, documentos ni historial.

1. **Cuándo:**
   - después de la revisión técnica (la Orden está `EN_REVISION`, con la revisión registrada) y antes de cerrar la definición de los trabajos;
   - nunca en una Orden cerrada.
   - En la primera versión, solo si ningún trabajo empezó a ejecutarse. Así no se recalculan garantías ni consumos de una reparación hecha como garantía.
2. **Quién:** con un permiso nuevo y motivo obligatorio.
3. **Qué cambia:**
   - el origen pasa a «Cliente externo»;
   - desde ese momento rigen el cobro, la autorización automática (DEC-AJ-98), el precio pendiente (P-50), el check-in, los pagos y la garantía normal por check-in;
   - los trabajos de garantía ya definidos se anulan con el motivo de la reclasificación y se definen los trabajos cobrables;
   - las reservas y los consumos ya registrados se conservan.
4. **Qué se conserva:**
   - el vínculo con la Orden y los Detalles reclamados, como historia («Reclasificada desde la garantía de la Orden X»);
   - el cliente y el equipo, que se pueden corregir con las acciones de siempre.
5. **Documentos:**
   - se ofrece reemitir la Orden de Recepción (nueva versión con motivo), porque cambian las condiciones;
   - los documentos emitidos no se modifican.
6. **Historial:** una acción «Reclasificación de la garantía» con el origen anterior, el nuevo, el motivo y el usuario.
7. **Reportes:** la Orden cuenta como cliente externo desde la reclasificación. Una marca «reclasificada desde garantía» permite filtrarla y contarla.

### 5. Propuesta técnica

- **Caso de uso `reclasificar_garantia`:**
  - valida el estado, el permiso y que no haya ejecuciones;
  - registra la reclasificación y cambia el origen en una transacción;
  - el guardia del backend admite solo esta transición, con el registro presente;
  - todo lo demás sigue inmutable.
- **El vínculo `orden_origen_id` se conserva.** No se agrega una columna paralela.
- **El cambio de ruta del proceso:** la posición después de la revisión es común a las dos rutas, salvo 046, 047 y 266, que se recorren desde ese momento. **Se verifica en el diseño con el motor de progreso** (`application/progreso.py`).
- La garantía pasa del vencimiento original a la regla por check-in, y se limpian `garantia_vence_referencia` y la política `PLAZO_RESTANTE` de los Detalles nuevos.

### 6. Base de datos

Una migración:
- `orden_garantia_con_origen` admite `CLIENTE_EXTERNO` con `orden_origen_id` solo si existe la reclasificación;
- tabla inmutable `rma.reclasificacion_orden`: Orden, origen anterior, origen nuevo, motivo, usuario y fecha;
- evento nuevo y su equivalencia en el historial (como EV-REP-053);
- revisar los guardias que leen `orden_origen_id` (por ejemplo, `detalle.detalle_origen_id`, obligatorio solo en garantía).

### 7. Permisos

Un permiso nuevo, `GARANTIA_RECLASIFICAR`. Propuesta: Recepción y Coordinación RMA por defecto. Es configurable.

### 8. Riesgos y compatibilidad

- **Es el cambio más profundo:** toca una restricción estructural y la ruta del proceso. Necesita pruebas de toda la ruta posterior en JSON y en PostgreSQL.
- **El backend anterior** lee una Orden de cliente externo con `orden_origen_id`. Puede tratarla como garantía o fallar al validar. Se ensaya, y la vuelta atrás es a la revisión de contingencia, con el interruptor de esta función apagado.
- **Reportes:** los totales por origen cambian para las Órdenes reclasificadas. Se recomienda contarlas por su origen vigente y mostrar la marca aparte.

### 9. Decisiones pendientes del PO

1. Confirmar la reclasificación de la misma Orden en lugar de una Orden nueva vinculada (el precedente de DEC-MI-02).
2. **El momento exacto:**
   - solo después de la revisión técnica y antes de cerrar la definición;
   - o también con la definición cerrada pero sin ejecutar;
   - excluir siempre las Órdenes con ejecuciones.
3. Quién la hace y si exige la conformidad del cliente antes de seguir. Con DEC-AJ-98 la autorización es automática al definir el precio; ¿hace falta avisarle?
4. **Los trabajos de garantía ya definidos:**
   - anularlos y definir nuevos (recomendado);
   - o convertirlos en cobrables con precio.
5. **Las reservas y consumos registrados:** conservarlos (recomendado) o liberarlos.
6. La garantía posterior: la regla de cliente externo por check-in (recomendado) o el vencimiento original.
7. Si se reemite la Orden de Recepción automáticamente o se ofrece.
8. Si puede reclasificarse también una garantía de venta (REQ024).
9. Cómo se cuenta en los reportes.

### 10. Complejidad

**Alta.** Restricción, tabla, evento, transición, ruta del proceso, garantía y documentos. Necesita ensayo de compatibilidad con el backend anterior y de contingencia.

---

## REQ026 (PEN-03). Firma del comprobante de entrega con un nombre predeterminado editable

### 1. Situación actual

- **El comprobante se imprime desde el navegador** a partir del snapshot guardado (`CuerpoEntrega`, `DocumentosOrden.tsx:1839-2032`).
- **Hay dos recuadros de firma con texto fijo,** «Entregó por la empresa» y «Recibí conforme (firma y aclaración)», sobre una línea en blanco (`Firmas`, líneas 2242-2260). **No se imprime ningún nombre bajo las firmas.**
- **Los datos de la entrega:**
  - «Entregó» es el nombre del usuario que registró la entrega (`entregado_por`, del catálogo de usuarios);
  - «Retira» es el titular o la otra persona que retira (`recibido_por`, con nombre, apellido y teléfono si es otra persona; `EntregarIn` y `armar_entrega` en `services/custodia.py:1151-1219`).
- **La segunda hoja** (Términos y condiciones) tiene «firma del cliente, aclaración, fecha», que se completan a mano.
- **Los comprobantes emitidos son inmutables** (`rma.documento_emitido`, snapshot JSONB y trigger). La corrección de la entrega (REQ023, `CORREGIR_ENTREGA`) y la reemisión (`REEMITIR_COMPROBANTE_ENTREGA`) crean versiones nuevas.
- **No existe ningún dato de firmante** en la entrega, en el snapshot ni en Configuración.

### 2. Funcionalidades reutilizables

- `DatosEmpresa` (`rma.empresa`): ya guarda textos de los comprobantes (pie, condiciones de garantía), se edita desde Configuración › Comprobantes y se copia en cada snapshot.
- `rma.parametro` y su pantalla, si el valor predeterminado fuera un parámetro.
- El formulario de entrega (`FormularioEntrega`), la corrección de la entrega y la reemisión de REQ023.
- El patrón de campo opcional en el snapshot: `None` mantiene el diseño anterior.

### 3. Diferencias

- No se imprime un nombre bajo la firma.
- No hay un valor predeterminado ni un campo editable.

### 4. Propuesta funcional

1. **Firma de la empresa:** bajo «Entregó por la empresa» se imprime la aclaración con un nombre.
   - **Origen del predeterminado (recomendado):** el nombre del usuario que registra la entrega, que ya se guarda.
   - **Alternativa configurable:** un «firmante predeterminado del comprobante de entrega» en Configuración › Comprobantes. Si está cargado, tiene prioridad. Sirve si siempre firma el responsable del local.
2. **El nombre se puede editar** en el formulario de entrega antes de confirmar.
3. **Firma del cliente:** bajo «Recibí conforme» se imprime como aclaración el nombre de quien retira, ya cargado en la entrega. Este punto se confirma con el PO.
4. **Se corrige** con la corrección de la entrega de REQ023, que reemite una versión nueva.
5. **Los comprobantes emitidos no cambian:** sin el dato nuevo, se imprimen como hasta ahora.

### 5. Propuesta técnica

- Campo opcional `firmante_empresa` en `EntregarIn`, en `rma.salida` y en `ContenidoComprobanteEntrega`. Si falta, se toma el predeterminado.
- `Firmas` recibe la aclaración opcional.
- Si se elige la alternativa configurable, un campo de `DatosEmpresa` con su validación y su pantalla.
- La corrección de la entrega incorpora el campo.

### 6. Base de datos

Una migración aditiva:
- `rma.salida.firmante_empresa`, opcional;
- si se elige la alternativa, `rma.empresa.firmante_entrega`.

Sin cambios en los documentos emitidos.

### 7. Permisos

Ninguno nuevo. Edita quien registra la entrega (permiso de entrega) y corrige quien tiene `ORDEN_ENTREGADA_EDITAR`. La configuración es de Administración (`CONFIGURACION_ADMINISTRAR`).

### 8. Riesgos y compatibilidad

- **El backend anterior** ignora la columna nueva. El campo del snapshot es opcional y el frontend anterior no lo muestra.
- Sin riesgo para los históricos.

### 9. Decisiones pendientes del PO

1. **Qué firma lleva el nombre:** la de la empresa, la del cliente o las dos.
2. **El origen del predeterminado:**
   - el usuario que entrega (recomendado);
   - un valor fijo en Configuración;
   - o el configurado si existe y, si no, el usuario.
3. Si también aplica al comprobante de la devolución sin reparar (cancelación) y al de la garantía.

### 10. Complejidad

**Baja.**

---

## REQ027 (PEN-04). PIN en la Orden de Reparación impresa de uso interno

### 1. Situación actual

- **DEC-AJ-85:**
  - el PIN es opcional, cifrado en reposo (AES-256-GCM, clave `RMA_PIN_CLAVE` fuera de la base);
  - lo ven y gestionan Recepción, Técnico, Coordinación RMA y Administración (`PIN_DESBLOQUEO_VER` y `PIN_DESBLOQUEO_GESTIONAR`, configurables);
  - se muestra dentro de la Orden sin apretar «Ver» (D-9);
  - se borra al entregar, al devolver o con «Equipo no recibido».
  - **Punto 3:** «No figura en documentos, reportes, registros del servidor, respuestas generales de las Órdenes ni en el historial de valores».
  - DEC-AJ-84: la Orden de Recepción nunca incluye el PIN.
- **Se lee solo por `GET /api/orders/{id}/unlock-pin/value`,** sin caché (`no-store`). Los cambios se auditan sin el valor. **Verlo no se audita.**
- **No existe una Orden de Reparación impresa de uso interno.** Los documentos imprimibles son los del cliente: Orden de Recepción, comprobante de ingreso, comprobante de entrega y garantía. Todos se guardan como snapshot inmutable en `rma.documento_emitido`.
- **No se encontraron fugas:**
  - los reportes y el CSV excluyen el PIN explícitamente;
  - WhatsApp no lo usa;
  - el historial no guarda el valor.

### 2. Funcionalidades reutilizables

- El PIN cifrado, su endpoint de lectura y sus permisos.
- El borrado al retirar el equipo: si la Orden ya no tiene equipo en custodia, la vista no muestra nada.
- La impresión desde el navegador (`window.print()` e `impresion.ts`).
- Los componentes de presentación de los documentos (`DocumentosOrden.tsx`).

### 3. Diferencias

- Falta el documento interno.
- DEC-AJ-85 (3) prohíbe el PIN en documentos.
- La lectura del PIN no se audita.

### 4. Propuesta funcional

1. **Vista nueva «Orden de Reparación — uso interno»,** que se imprime desde la Orden. **No es un documento emitido:** no se guarda, no tiene versión, no se envía por WhatsApp y no aparece en la lista de documentos del cliente.
2. **Contenido:**
   - código de la Orden, fecha de ingreso, equipo (marca, modelo, color e IMEI), falla declarada, observaciones;
   - trabajos y repuestos, si ya están definidos;
   - **el PIN, solo si el usuario está autorizado a verlo.**
   
   Sin datos de contacto del cliente ni importes. Se confirma con el PO.
3. **Identificación:** encabezado y pie «USO INTERNO — CONFIDENCIAL. Contiene el PIN de desbloqueo del equipo. No entregar al cliente. Destruir al entregar el equipo», en todas las hojas.
4. **Disponible** mientras el equipo está en custodia. Después de la entrega o la devolución el PIN ya no existe y la vista lo informa.
5. **Auditoría:** se registra quién imprimió y cuándo, **sin el valor**.
6. **Se modifica DEC-AJ-85 (3):** «No figura en documentos [...], salvo en la Orden de Reparación interna impresa a pedido por un usuario autorizado, que no se guarda».

### 5. Propuesta técnica

- **Frontend:** una vista de impresión que arma los datos de la Orden y pide el PIN por el endpoint existente en el momento de imprimir. Lo descarta al cerrar, como hoy en «Cliente y equipo».
- **Backend:**
  - registra la impresión con una acción funcional sin el valor, por ejemplo `POST /api/orders/{id}/internal-print`, que no devuelve el PIN;
  - el PIN sigue saliendo solo del endpoint actual;
  - nada se agrega a `documento_emitido`, a los registros del servidor ni a las respuestas generales.
- **Pruebas:**
  - el PIN no aparece en ninguna respuesta salvo la de su endpoint;
  - la impresión no crea documentos;
  - el evento de auditoría no contiene el valor;
  - sin permiso, la vista sale sin PIN.

### 6. Base de datos

Solo el evento de auditoría de la impresión y su equivalencia en el historial (inserciones en los catálogos, como EV-REP-053). Sin tablas ni columnas.

### 7. Permisos

- **Opción recomendada:** reutilizar `PIN_DESBLOQUEO_VER` para el PIN y sumar `ORDEN_INTERNA_IMPRIMIR` para la vista, con Técnico, Coordinación RMA, Recepción y Administración por defecto. Así se puede quitar la impresión a un rol sin quitarle el PIN en pantalla.
- **Alternativa:** solo `PIN_DESBLOQUEO_VER`.

### 8. Riesgos y compatibilidad

- **El papel sale del control del sistema:** la copia impresa persiste fuera de la aplicación. Se mitiga con el rótulo, la consigna de destruirla al entregar y la auditoría de cada impresión.
- **La cola de impresión o un PDF guardado por el usuario** pueden retener el PIN. Se informa en la decisión y se recomienda imprimir sin «Guardar como PDF».
- **El backend anterior** no tiene la ruta de auditoría: el frontend nuevo la usa solo si el backend la informa.
- No cambia la clave ni el cifrado.

### 9. Decisiones pendientes del PO

1. Aprobar la modificación de DEC-AJ-85 (3).
2. Quién imprime (permiso nuevo o el del PIN) y los roles por defecto.
3. El contenido exacto del documento interno y si incluye datos del cliente.
4. El texto del rótulo de confidencialidad.
5. Si se audita cada impresión (recomendado) y también cada vez que se ve el PIN en pantalla, que hoy no se audita.

### 10. Complejidad

**Media.**

---

## Pendientes de configuración (sin aplicar)

| ID | Pendiente | Qué se verificó | Cómo se aplicará |
|---|---|---|---|
| C-01 | Roles de Técnico y Coordinación RMA para Brenda (confirmado por el PO el 28/12/2026) | Un usuario puede tener varios roles (`rma.usuario_rol`). Se asignan desde Configuración, `PUT /api/admin/users/{codigo}/roles`, y rigen desde el pedido siguiente (`autenticacion.md`). Los permisos efectivos son la unión de los roles. | **Solo registrado, sin aplicar.** Por Administración desde Configuración, con autorización y en la ventana del despliegue conjunto. Antes, confirmar que su cuenta existe en el UAT y anotar sus roles actuales para poder volver atrás |
| C-02 | Garantías de 180 y 30 días | Las claves de `rma.parametro` son `GARANTIA_CHECKIN_OK_DIAS` = 90 y `GARANTIA_CHECKIN_NO_OK_DIAS` = 30 (DEC-AJ-93: cada Orden nueva copia los vigentes al crearse). Los 180 días figuraban en los Términos v1 (P-04, quitado por DEC-AJ-09). En el UAT hay ajustes manuales de 180 | **Definido por el PO el 28/12/2026 y ampliado el 29/12/2026:** check-in OK 180 y NO OK 30 para las Órdenes nuevas y para las abiertas cuya garantía todavía no se otorgó (DEC-AJ-93, punto 22). Parámetro desde Configuración (`PUT /api/admin/parameters/GARANTIA_CHECKIN_OK_DIAS`); regularización de las abiertas con `scripts/regularizar_garantias.py` (sección «Cierre técnico conjunto»). **Ninguno de los dos se aplicó en un entorno remoto:** se aplican con autorización según `DESPLIEGUE_UAT.md`, secciones 37.2 (paso 7) y 37.4. Los plazos por Tipo de Reparación no intervienen en el modelo por Orden; el texto de los Términos v3 queda para revisar con el PO |

## Estrategia de pruebas y despliegue conjunto

- **Etapa de implementación (28/12/2026):** pruebas focalizadas, revisión independiente y capturas locales.
- **Cierre técnico (29 y 30/12/2026):** suites completas de backend (JSON), PostgreSQL y frontend, tipos, compilación, ruff, validaciones de la especificación, una segunda revisión independiente, capturas con datos ficticios y el ensayo conjunto de contingencia. Resultados en el informe del cierre y en `DESPLIEGUE_UAT.md`, sección 37.5.
- **Segunda revisión independiente (30/12/2026):**

  | Hallazgo | Gravedad | Resolución |
  |---|---|---|
  | El comentario de la migración `20261228000200` decía que el backend anterior rechazaría guardar una Orden reclasificada; en realidad la guarda y tomaría la Orden de origen como señal de garantía | Media | Comentario corregido; con cualquier reclasificación, la vuelta atrás es la revisión de contingencia (`DESPLIEGUE_UAT.md`, 37.1 y 37.3) |
  | Con la definición cerrada, la Orden reclasificada sigue HABILITADA o en cola sin trabajos vigentes | Baja | **Corregido el 30/12** (sección «Correcciones finales del cierre»). La revisión decía que se podía tomar; la toma ya se rechazaba (PROC-REP-172), pero la API dejaba priorizarla y ponerla en cola sin trabajos |
  | El indicador en la edición de una Orden entregada exige también `INGRESO_CORREGIR` | Baja | **Hallazgo incorrecto, verificado el 30/12:** dentro de la edición, `INGRESO_CORREGIR` está en `PERMISOS_DEL_OVERRIDE` y `ORDEN_ENTREGADA_EDITAR` alcanza. Una prueba nueva lo fija (sección «Correcciones finales del cierre») |
  | La regularización de C-02 solo exigía un usuario activo | Baja | Exige `CONFIGURACION_ADMINISTRAR` (prueba en `tests/test_c02_regularizacion_garantias.py`) |
  | Dos pruebas de la base aceptaban cualquier error | Baja | Ahora verifican el motivo del rechazo |
  | Una Orden de Recepción vigente sin PDF (comprobante de recepción anterior) se imprime con el navegador, sin PIN | Baja | Se mantiene (el backend solo agrega el PIN al PDF), y desde el 30/12 la pantalla lo avisa |
  | Las funciones de trigger nuevas no revocan `execute` a `public` | Baja | **Corregido el 30/12:** la migración revoca la ejecución a PUBLIC y a los roles de la API, como las demás funciones trigger de `rma` |

- **Suite completa de PostgreSQL (30/12/2026):** detectó que `rma.reclasificacion_orden` no estaba en las listas revisadas de `scripts/inicializacion_uat.py` ni de los scripts de reinicio del UAT. Ahora es operativa en los cinco: se vacía, se respalda y se restaura con su Orden. Dos pruebas nuevas en `tests/postgres/test_reunion_2212_postgres.py` cubren el reinicio, la restauración (vuelve la Orden de Cliente Externo con su Orden de origen) y la limpieza del E2E con una Orden reclasificada.

- **Despliegue:** `DESPLIEGUE_UAT.md`, sección 37.

## Correcciones finales del cierre (30/12/2026)

El PO aprobó el cierre funcional y técnico conjunto, sujeto a estas correcciones:

1. **Reclasificación con la definición cerrada.** La Orden queda pendiente de los trabajos cobrables («Requiere agregar trabajos») y no está disponible para ejecutar:
   - PROC-REP-170 (`services/ordenes.py` `ingresar_a_cola`) rechaza una Orden sin trabajos vigentes, con el mismo criterio con el que las acciones ya no ofrecían priorizarla. Antes la API la dejaba priorizar y entrar a la cola sin trabajos.
   - La toma ya la rechazaba PROC-REP-172 (ningún Detalle trabajable).
   - Si estaba en cola, conserva el hito y su prioridad, como en la espera de recursos y en DC31, pero no aparece en la cola del taller ni se puede tomar.
   - Cuando Recepción agrega el trabajo cobrable (VAL-07), pasa por la factibilidad, la habilitación y la cola de siempre. Volver el hito a HABILITADA no sirve: la prioridad no se repite (`fue_priorizada`) y la Orden quedaría trabada.
   - Prueba de regresión: `test_req025_d1_cerrada_no_queda_disponible_para_ejecutar`, parametrizada con la Orden habilitada y en cola.
2. **Indicador en P-51.** Dentro de la edición administrativa ya alcanzaba `ORDEN_ENTREGADA_EDITAR`: `INGRESO_CORREGIR` está en `PERMISOS_DEL_OVERRIDE` (DEC-AJ-99), y la pantalla solo pide poder editar la Orden entregada. Prueba nueva, `test_req024_p51_basta_el_permiso_de_editar_la_orden_entregada`: Recepción sin `INGRESO_CORREGIR` marca el indicador en la edición y no puede hacerlo fuera de ella.
3. **Controles técnicos:**
   - **Privilegios:** las tres funciones trigger de la migración 80 no se ejecutan desde PUBLIC, `anon`, `authenticated` ni `service_role`. Prueba: `test_req025_funciones_trigger_sin_ejecucion_publica`.
   - **Inicialización y reinicio del UAT:** las ocho pruebas que fallaron pasan, y hay dos pruebas nuevas de reinicio, restauración y limpieza con una reclasificación.
   - **Avisos de la impresión del PIN** (`reglasGarantiaPin.ts` `avisoPinAlImprimir`):
     - la impresión vigente lo incluye; la descarga y WhatsApp, no;
     - una versión anterior se imprime sin el PIN;
     - una Orden de Recepción sin PDF se imprime desde el navegador sin el PIN;
     - si no se pudo leer, se avisa como antes.
     - Quien no puede ver el PIN no recibe ningún aviso, porque revelaría que existe.
   - **Vuelta atrás:** la revisión de contingencia con los tres interruptores apagados es la estrategia normal. Volver a `00077-tuz` exige los siete controles en 0: las cuatro consultas de 36.3 y tres de REQ025 (`supabase/scripts/validacion_uat/control_vuelta_atras_00077.sql`, probado). `DESPLIEGUE_UAT.md`, 37.3.

## Orden sugerido

Cumplido: REQ024, REQ025 y REQ027 se implementaron juntos. REQ026 queda para una iteración posterior.
