# REQ023 — Edición de Órdenes entregadas con override administrativo: discovery y propuesta

**Registro provisional:** REQ023 / P-51. Numeración verificada el 20/12/2026 en todos los worktrees `rt-rma-mvp*`: el último requerimiento es REQ022 y el último pendiente es P-50.
**Estado:** discovery aprobado por el PO el 20/12/2026, **implementado en local, sin commit** (DEC-AJ-99; seguimiento en [`pendientes-producto.md`](pendientes-producto.md), P-51). Este documento conserva la propuesta tal como se presentó. Diferencias de la implementación:
- **Override en PostgreSQL:** no usa una variable de sesión, porque el registro de consultas del backend prohíbe `set_config`. Lo da la fila de `rma.edicion_administrativa` registrada en la misma transacción, identificada por su `transaccion xid8` igual a `pg_current_xact_id()` (`rma.override_vigente`).
- **T-05:** no tiene tabla propia. La corrección de la Ejecución queda en el detalle JSONB de la edición (16.12).
- **Migraciones:** tres, separadas a pedido del PO (núcleo, entrega, trabajos e inventario), en lugar de una consolidada. La #10 (permiso) no hizo falta: los roles predeterminados viven en el código.
- **Reemisión manual (16.10):** son operaciones de la misma edición: el comprobante de entrega y la Orden de Recepción.
**Base del análisis:** el código de `feat/p50-precio-pendiente` (P-50 y DEC-AJ-98 incluidos, sin commit), las migraciones de `supabase/migrations/` (75 archivos) y el frontend de `app/frontend/src/features/ordenes-reparacion/`.
**Matriz de reutilización completa (18 columnas):** [`req023-matriz-reutilizacion.csv`](req023-matriz-reutilizacion.csv).
**Prototipo visual (datos ficticios, sin integrar):** [`req023-prototipo-edicion.html`](req023-prototipo-edicion.html).

Relación con lo existente: REQ017 (DEC-AJ-90) ya es la «edición integral» **hasta la entrega**. REQ023 la extiende **después de la entrega**, con los mismos servicios.

---

## 1. Conclusión

La propuesta reutiliza casi todo lo que ya existe:

- **Un solo punto de control.** Todos los comandos que cambian una Orden pasan por [`orden_para_modificar`](../app/backend/app/application/modificacion.py) → `exigir_orden_abierta` (409 `ORDEN_CERRADA`). Son 57 módulos de aplicación. El override se habilita ahí, una sola vez.
- **Las guardas mezclan dos cosas.** Cada servicio combina una parte de estado (`not orden.esta_cerrada`, `orden.entrega is None`, estado distinto de `ENTREGADA`) con controles de integridad (saldo, vigencia, cantidades, permisos, inmutabilidad). La propuesta reemplaza **solo la parte de estado** por una función común, `admite_cambios(orden)`, que vale verdadero en una Orden abierta y en una entregada bajo override. La integridad queda igual.
- **PostgreSQL ya tiene el agrupador.** Cada comando genera una `rma.accion_usuario`, y todos sus eventos (`rma.evento_negocio.accion_id`) y movimientos la referencian. Es el registro natural del override: no hace falta un segundo sistema de auditoría.
- **El bloqueo de base es explícito.** `rma.orden_cerrada_no_cambia` impide cambiar una Orden cerrada, y `rma.exigir_orden_abierta()` impide agregarle filas (pagos, devoluciones, detalles, check-in, notas, ajustes de garantía, descuentos, fotos). La propuesta los flexibiliza con el mecanismo que la base ya usa (variable de sesión `rma.*`), y solo si existe el registro del override en la misma transacción.

**Lo nuevo que se justifica** (sección 3.1):

1. el registro y la política del override;
2. la corrección de la fecha y los datos de la entrega, porque `rma.salida` es inmutable;
3. el trabajo realizado sin registrar y la anulación de un trabajo completo cargado por error, porque hoy «lo COMPLETO no se cancela» y un consumo exige una Ejecución;
4. la corrección de la información de una Ejecución terminada, que es inmutable;
5. el guardado único con vista previa y control de versión;
6. el modo de edición del frontend.

**Reutilización estimada:** de las 43 operaciones de la matriz, 35 (81 %) se cubren con lo existente: sin cambios, por configuración, quitando solo la restricción de estado o con una adaptación menor. Las 8 restantes (19 %) son desarrollo nuevo y cada una tiene su justificación (sección 3.1). El modo de edición del frontend reutiliza los formularios existentes, pero el borrador y el resumen son nuevos.

---

## 2. Entregable 1 — Inventario de lo editable

| Área | Qué se edita en una Orden entregada | Origen funcional |
|---|---|---|
| Cliente | Datos del cliente en la Orden y en el registro | REQ005, `editar_cliente_de_orden` |
| Equipo | Marca, modelo, variante, color, IMEI, número de serie; IMEI real; vínculo con el Equipo | REQ005.1, DEC-AJ-06, DEC-MI-11 |
| Recepción | Falla declarada, estado físico, observaciones, notas, checklist | REQ017 (F1), DEC-MI-07 |
| Check-in | Resultado y observación (una versión nueva) | DEC-MI-05, DEC-AJ-94 |
| Reparaciones | Precio; trabajo realizado sin registrar; anulación de un trabajo no realizado; información de la ejecución | REQ011, D4 |
| Repuestos | Quitar uno consumido por error; agregar uno usado y no registrado; corregir la pieza | DEC-MI-10, D6 |
| Cobros | Registrar, anular y corregir pagos; devolver dinero; descuentos, cortesías y ajustes comerciales | BR-REP-017/038, REQ011, Ajuste Comercial |
| Garantía | Plazo de la Orden o del trabajo; vencimiento por la fecha de entrega corregida; Órdenes de Garantía RMA | REQ015, DEC-AJ-93, D-G7, D-G14 |
| Entrega | Fecha efectiva y datos de quién retiró | D8 |
| Documentos | Versión nueva del comprobante de entrega y garantía y de la Orden de Recepción; aviso de documento desactualizado | DEC-AJ-84, REQ017 (F5) |

**Fuera del override** (se propone no editarlo):

- **PIN de desbloqueo:** se borra al entregar (REQ002).
- **Prioridad, cola y toma:** no tienen sentido después de la entrega.
- **Comunicaciones y consentimientos:** son registros de hechos.
- **Fotos:** decisión adicional del PO, la 16.9.
- **Un trabajo nuevo a ejecutar:** sigue por Garantía RMA o por una Orden nueva (D2, sección 6.4).

---

## 3. Entregable 2 — Matriz de reutilización (resumen)

La matriz completa, con las 18 columnas pedidas, está en [`req023-matriz-reutilizacion.csv`](req023-matriz-reutilizacion.csv): 43 operaciones, con un ID por fila. Resumen por nivel:

| Nivel | Operaciones (ID de la matriz) | Cuántas |
|---|---|---|
| Reutilizable sin cambios | Trabajo nuevo por Garantía RMA o por Orden nueva (T-06); firmas (X-04); historial, versiones y movimientos como fuente de la auditoría (H-01); recálculo de total, pagado, saldo y crédito (F-01) | 4 |
| Reutilizable mediante configuración | Permiso nuevo, que aparece solo en «Roles y permisos» desde `REGISTRO` (S-01); roles de los permisos específicos (S-02) | 2 |
| Reutilizable eliminando la restricción de estado bajo override | Cliente (C-01); equipo, IMEI real y vínculo (Q-01 a Q-03); ingreso, notas y checklist (R-01 a R-03); check-in (K-01); precio (T-01); devolver un repuesto consumido (I-01); registrar, anular y corregir pagos, devolución de dinero, descuento, cortesía y ajustes (P-01 a P-07); garantía de la Orden y del trabajo, y Órdenes RMA entregadas (G-01, G-02, G-04) | 20 |
| Reutilizable mediante adaptación menor | Cambiar el tipo de un trabajo como anular y agregar (T-04); corregir la pieza como devolver y consumir (I-02); vencimiento con la fecha efectiva (G-03); avisos de RMA relacionadas (G-05); versiones nuevas de documentos de salida y de la Orden de Recepción (X-01, X-02); aviso de documento desactualizado (X-03); historial de modificaciones visible (A-02); reportes, con `cerrada_en` en JSON (Rp-01) | 9 |
| Requiere desarrollo nuevo justificado | Trabajo realizado sin registrar (T-02); anular un trabajo completo (T-03); corrección de la Ejecución (T-05); consumo sin Ejecución (I-03); fecha y datos de la entrega (D-01, D-02); registro del override (A-01); guardado único con vista previa y versión esperada (Z-01) | 8 |

### 3.1 Por qué cada desarrollo nuevo es necesario

| ID | Por qué no alcanza lo existente |
|---|---|
| T-02 | No hay forma de registrar un trabajo realizado sin una Ejecución, y simular una Ejecución falsearía las métricas del Taller (D4, D11) |
| T-03 | «Lo COMPLETO no se cancela» es integridad del circuito operativo y se conserva. Hace falta otra operación, explícita y auditada, con su propio origen |
| T-05 | La Ejecución terminada es inmutable en la base (`ejecucion_terminada_no_cambia`) |
| I-03 | El CHECK `movimiento_vinculos_por_tipo` exige Ejecución y reserva para un CONSUMO. Relajarlo sin un tipo propio confundiría los consumos reales con las correcciones |
| D-01, D-02 | `rma.salida` es inmutable, y D8 pide distinguir la fecha efectiva del momento de la corrección |
| A-01 | D3 pide agrupar los cambios bajo un único registro. `accion_usuario` agrupa los eventos, pero no guarda el motivo, las versiones ni los cambios campo por campo |
| Z-01 | D12 pide un guardado único sin actualizaciones perdidas. La API no expone la versión, y hoy cada formulario guarda por separado |

Por área: Cliente, Equipo, Recepción y Check-in se reutilizan por completo. Cobros y Garantía también, salvo los avisos de RMA. Documentos y Reportes necesitan adaptaciones menores. Reparaciones, Repuestos, Entrega y Auditoría concentran el desarrollo nuevo.

---

## 4. Entregable 3 — Dónde se bloquean hoy las Órdenes entregadas

### 4.1 Punto común

- [`application/modificacion.py`](../app/backend/app/application/modificacion.py): `orden_para_modificar` abre la transacción, obtiene la Orden con bloqueo (`obtener_para_modificar`) y llama a `exigir_orden_abierta` **antes de cualquier otra validación**.
- [`services/ordenes.py:101`](../app/backend/app/services/ordenes.py#L101): `exigir_orden_abierta` lanza `OrdenCerradaError` (409 `ORDEN_CERRADA`).
- [`domain/models/orden_reparacion.py:241`](../app/backend/app/domain/models/orden_reparacion.py#L241): `esta_cerrada` se deriva (ENTREGADA, o RT devuelta en EVT-REP-999). No es un campo guardado.
- Escrituras que no pasan por ese punto:
  - `alta_recepcion` (alta);
  - `reclamos` (crea otra Orden);
  - las altas de ingreso e inventario;
  - `clientes.editar_cliente_de_orden`, que es el único precedente de edición sobre una Orden cerrada. Actualiza el registro del Cliente y anota un paso en el historial, sin guardar la Orden (`contexto.ordenes.actualizar_cliente(..., paso=...)`).

### 4.2 Guardas por servicio (parte de estado y parte de integridad)

| Servicio | Guarda | Parte de estado (el override la flexibiliza) | Parte de integridad (se conserva) |
|---|---|---|---|
| `services/pagos.py` | `admite_pago`, `_exigir_abierta`, `anulable`, `registrar_devolucion_dinero` | `not esta_cerrada` | cobrable; no CANCELADA; saldo > 0; importe positivo; medio válido; operación no duplicada; un pago con devolución no se anula; la devolución no supera el crédito ni lo devolvible del pago |
| `services/precio_trabajo.py:476` | `precio_modificable` | `not esta_cerrada`, `entrega is None` | cobrable; no cancelada; `_por_que_no_modificable` por trabajo; motivo |
| `services/descuentos.py` | `descuento_editable` | `not esta_cerrada`, `entrega is None` | cobrable; subtotal > 0; tope; motivo |
| `services/garantias.py`, `garantia_orden.py` | `garantia_ajustable`, check-in | `not esta_cerrada`, `entrega is None` | origen ajustable (D-G7, D-G12); motivo; días válidos |
| `services/custodia.py` | `imei_real_registrable`, `datos_ingreso_corregibles`, `_exigir_recepcion_modificable` | ENTREGADA, `entrega is None`, `not esta_cerrada` | recepción registrada y confirmada; IMEI coherente; aviso de IMEI repetido; motivo; versión con valores anteriores |
| `services/piezas.py:447` | `_exigir_detalle_abierto` | `esta_cerrada` | no CANCELADA; pieza compatible; reservas y consumos |
| `services/reparaciones.py:761` | agregar Detalle | cerrada, CANCELADA o ENTREGADA | política del origen (Garantía RMA solo en revisión) |
| `services/cancelaciones.py:211` | `validar_cancelacion_detalle` | — | **«Lo COMPLETO no se cancela»**: es integridad y se conserva (la anulación por corrección es otra operación, 6.4) |
| `services/documentos.py` | `comprobante_autorizacion_emitible` (1102), `orden_de_recepcion_reemitible` (1352), `cambios_sin_reflejar_en_orden_de_recepcion` (1399), `garantia_en_orden_de_recepcion_desactualizada` (1533) | `esta_cerrada`; la reemisión se detiene en la entrega (D-G5) | una versión nueva exige motivo y nunca modifica ni borra la anterior |
| `application/acciones.py:360` | `acciones_disponibles` | una ENTREGADA solo publica `INICIAR_GARANTIA_RMA` | cada acción con su permiso |
| `application/acciones.py` 864, 979, 1054, 1098, 1191; `custodia.py` 91, 98, 308, 611, 956; `cancelaciones.py` 373, 694; `operativa.py:198`; `autorizacion_cliente.py` 139, 160; `bandejas.py` | otras guardas | `esta_cerrada` | según el caso (no se tocan las que no corresponden a operaciones del override) |

### 4.3 Frontend

- `DetalleOrden.tsx:108` y `:266` ocultan responsable y próximo paso con `orden.cerrada`.
- Las acciones salen de `orden.acciones` (las publica el backend) y `puedeEjecutar` (`permisos.ts`). Con la Orden entregada no se publica ninguna salvo `INICIAR_GARANTIA_RMA`.

---

## 5. Entregable 4 — Restricciones de PostgreSQL

| Objeto | Qué impide | Efecto sobre REQ023 | Propuesta |
|---|---|---|---|
| `rma.orden_cerrada_no_cambia` (trigger de `rma.orden`) | Con `cerrada_en`, cualquier cambio salvo `ultima_secuencia_evento` y `modificado_en` | Bloquea `version`, la copia del cliente y del equipo, la falla, `garantia_generada_en`, etc. | Con el override vigente en la transacción, admitir cambios **salvo** en `codigo`, `origen`, `estado_workflow`, `posicion_proceso`, `cerrada_en`, `creada_en` y `orden_origen_id`. Es la base de D2: la Orden nunca deja de estar entregada |
| `rma.exigir_orden_abierta()` (triggers de inserción en ajuste_garantia, ajuste_garantia_orden, checkin, descuento, descuento_recalculo, detalle, devolucion_dinero, ejecucion, foto, override_recursos, pago, recepcion_nota, toma) | Agregar filas a una Orden cerrada | Bloquea pagos, devoluciones, check-in, notas, ajustes, descuentos y trabajos | Con el override vigente, admitir **solo** las tablas de la lista blanca (pago, devolucion_dinero, descuento, descuento_recalculo, ajuste_garantia, ajuste_garantia_orden, checkin, recepcion_nota, detalle). **Se mantienen bloqueadas** `ejecucion`, `toma`, `override_recursos` y `foto` |
| `orden_cierre_coherente`, `orden_cerrada_con_fecha` (CHECK) | Una Orden cerrada sin fecha o en otro estado | Ninguno: el override no toca el estado | Sin cambios |
| `rma.salida` + `salida_inmutable` | Cambiar la entrega registrada | La fecha y los datos de quién retiró no se corrigen en el lugar | Tabla nueva de correcciones (5.1). El original queda intacto |
| `ejecucion_terminada_no_cambia`, `ejecucion_insumo_inmutable` | Cambiar una Ejecución terminada | La información de la ejecución no se corrige en el lugar | Corrección como registro aparte (6.4.4) |
| `movimiento_vinculos_por_tipo` (CHECK de `rma.movimiento_inventario`) | CONSUMO sin `ejecucion_id` ni reserva de origen | Un repuesto usado y no registrado no se puede consumir | Tipo nuevo `CONSUMO_POR_CORRECCION` o ampliar la condición (6.5) |
| `movimiento_inmutable`, `checkin_inmutable`, `recepcion_version_inmutable`, `recepcion_nota_inmutable`, `devolucion_dinero_inmutable`, `documento_emitido_inmutable`, `firma_documento_inmutable`, `ajuste_garantia(_orden)_inmutable`, `detalle_version_inmutable`, `detalle_pieza_inmutable` | Modificar o borrar historia | Ninguno. Es exactamente lo que se quiere conservar | Sin cambios: todo se corrige agregando |
| `pago_validar` | Borrar un pago; cambiarlo salvo completar la anulación una vez; cobrar una Orden no cobrable | Ninguno: corregir un pago es anularlo y registrar otro | Sin cambios |
| `detalle_cancelacion_completa` y CHECK de `cancelacion_origen` (`INTERNA`, `RECHAZO_CLIENTE`, `DESISTIMIENTO_CLIENTE`) | Otro origen de cancelación | La anulación por corrección necesita su propio origen | Ampliar el CHECK con `CORRECCION_ADMINISTRATIVA` (6.4.3) |
| `rma.detalle` UPDATE | Solo `marcar_modificacion`. No lo bloquea la Orden cerrada | El precio y el estado de un detalle se pueden actualizar en la base aunque la Orden esté cerrada: hoy lo impide solo la aplicación | Agregar al override la misma condición, para que no haya un camino sin registro |

**Precedentes de la variable de sesión:** `rma.migracion_e3`, `rma.borrado_catalogo`, `rma.depuracion_tipo` y `rma.tipo_sin_categoria`, todas con `current_setting('rma.xxx', true)`. La propuesta usa `set local rma.edicion_administrativa = '<id>'` y además exige que exista la fila del override con ese id y la misma Orden. Así, la variable sola no alcanza para saltear el bloqueo.

---

## 6. Entregable 5 — Propuesta funcional consolidada

### 6.1 Reglas generales

1. **Estado (D2).** La Orden sigue ENTREGADA durante y después de la edición: no se mueve `estado_workflow`, `current_process` ni `cerrada_en`. No se publica ninguna acción del circuito operativo (cola, toma, ejecución, control, entrega).
2. **Integridad.** Cada operación usa el servicio existente con todas sus validaciones de integridad. Solo cambia la pregunta «¿está abierta?» por «¿admite cambios?».
3. **Motivo (D3).** Opcional para el override. Los servicios que hoy exigen motivo (editar equipo, corregir ingreso, precio, anular pago, devolución, ajustes, garantía, versiones de documentos) reciben el motivo del override o, sin motivo, el texto fijo «Edición administrativa de la Orden entregada». La exigencia de motivo de esos servicios no se debilita fuera del override.
4. **Autorización del cliente (D10).** No se piden autorizaciones nuevas: un trabajo con precio queda autorizado con DEC-AJ-98 (`AUTOMATICA`); los trabajos de Recepción quedan con `TRABAJO_DE_RECEPCION`.
5. **Un solo guardado (D12).** Todo lo que el usuario cambió se guarda junto o no se guarda nada.

### 6.2 Cliente, Equipo, Recepción y Check-in

- **Cliente.**
  - Hoy: `editar_cliente_de_orden` actualiza el registro y, con la Orden cerrada, no cambia la copia de la Orden («ella y sus documentos no cambian», `EditarCliente.tsx:4`).
  - Con override: también se actualiza la copia de la Orden.
  - El documento ya emitido no cambia: se avisa que está desactualizado (6.7).
- **Equipo.**
  - Se reutilizan `editar_equipo` y `editar_datos_equipo`, con la versión `VersionRecepcion` y los cambios campo por campo.
  - Con la Orden entregada **no se redeterminan precios ni se concilian piezas**: lo cobrado y lo consumido son hechos. Si cambia el modelo, se muestra el aviso «los precios y repuestos registrados no se recalculan».
- **IMEI real y vínculo con el Equipo.** Se reutilizan `registrar_imei_real` y la corrección de vínculo (`rma.correccion_vinculo_equipo`).
- **Ingreso.** Se reutiliza `corregir_ingreso` (REQ017 F1): falla, estado físico y observaciones. También las notas y el checklist.
- **Check-in.**
  - Se reutiliza el registro de una versión nueva (`RegistroCheckin` con motivo, DEC-MI-05).
  - `aplicar_checkin` recalcula la garantía **sugerida**.
  - Decisión 16.4: si, después de la entrega, la garantía definitiva debe seguir al check-in corregido o mantenerse.

### 6.3 Cobros (D5)

- **Registrar un pago.** Se reutiliza `registrar_pago` con todas sus reglas.
  - El tipo de pago lo asigna el sistema (ANTICIPO, PARCIAL o FINAL). Después de la entrega se propone FINAL (decisión 16.5).
- **Anular un pago.** Se reutiliza `anular_pago`. Se conserva el control de integridad: un pago con devoluciones no se anula.
- **Corregir un pago** (importe o medio): anular y registrar otro, como dice la base («una corrección administrativa es su anulación»). No hay pago negativo ni edición del importe.
- **Devolver dinero.** Se reutiliza `registrar_devolucion_dinero`: solo con crédito a favor y sin superarlo.
- **Descuentos, cortesías y Ajuste Comercial.** Se reutilizan `descuento_editable`, el recálculo y `AJUSTE_REVERTIR`.
- **Efecto.** `total`, `pagado`, `saldo` y `credito_a_favor` se recalculan solos, porque se derivan del agregado.
  - La entrega exigía saldo exactamente 0 (DEC-AJ-04). Después de editar, la Orden entregada puede quedar **con saldo pendiente** o **con crédito a devolver**.
  - Se propone mostrarlo como situación financiera de la Orden entregada («Entregada con saldo pendiente» o «Entregada con crédito a devolver») y advertirlo en el resumen antes de guardar.
  - Decisión 16.6: si se permite guardar en ese estado o se exige regularizar el saldo en la misma edición.
- **Reportes y conciliaciones.**
  - Los pagos y devoluciones nuevos cuentan con **su fecha real de registro**, como cualquier movimiento de caja.
  - Los anulados quedan anulados, con su fecha.
  - No se reescribe la caja de días anteriores.

### 6.4 Reparaciones (D4)

1. **Corregir el precio de un trabajo.**
   - Se reutiliza REQ011 (`PRECIO_MODIFICAR`, con motivo).
   - Quedan sin cambios el control `_por_que_no_modificable` y la autorización con DEC-AJ-98.
2. **Trabajo realizado y no registrado** («se hizo, pero no se cargó»). Desarrollo nuevo.
   - Se agrega un Detalle con la definición de siempre: tipo, variante, precio de la matriz o manual (`PRECIO_MANUAL`).
   - Queda COMPLETO y con control APROBADO **por corrección administrativa**: sin Ejecución, sin toma, sin cola y sin técnico simulado.
   - Lleva la marca «Registrado por corrección» con usuario, fecha y motivo.
   - No cuenta como ejecución ni en las métricas de técnicos (D11).
   - Tiene garantía como cualquier trabajo realizado (`trabajo_con_garantia_elegible` lo admite) desde la fecha efectiva de entrega.
3. **Anular un trabajo cargado por error** (figura como hecho, pero no se hizo).
   - Hoy «lo COMPLETO no se cancela» (`cancelaciones.py:211`), y esa regla se conserva para el circuito operativo.
   - Se propone otra operación: cancelación con origen `CORRECCION_ADMINISTRATIVA`, motivo y usuario.
   - El trabajo sale del total, pierde la garantía y conserva toda su historia: definición, ejecución si la hubo y consumos.
   - Los repuestos consumidos no vuelven solos: se ofrece «Devolver al stock» (6.5).
   - Si una Garantía RMA reclama ese trabajo, se **advierte** y no se borra la referencia (6.8).
4. **Corregir la información de la ejecución** (técnico, fechas, observaciones).
   - La Ejecución terminada es inmutable en la base.
   - Se registra una corrección aparte, con valor anterior y nuevo (estructura `CambioDatoIngreso`).
   - Se muestra junto a la Ejecución. Los reportes de tiempos de resolución siguen usando lo registrado (decisión 16.7).
5. **Cambiar el tipo de un trabajo realizado** = anular el registrado (3) y agregar el correcto (2). No se reescribe una definición completa; así queda la traza.
6. **Trabajo nuevo todavía por ejecutar:** **no entra en el override**. Es trabajo técnico real. Sigue por «Iniciar garantía RMA» (`crear_garantia_rma`) o por una Orden nueva. El modo de edición lo indica con un enlace.

### 6.5 Repuestos e inventario (D6)

- **Principio.** Todo con movimientos compensatorios nuevos, sin modificar ni borrar movimientos (`MovimientoInsumo` es `frozen` y `movimiento_inmutable`).
- **Quitar un repuesto consumido por error.**
  - Se reutiliza la DEVOLUCION (DEC-MI-10, `registrar_devolucion_insumo`). Referencia el CONSUMO, no supera lo consumido y vuelve al lote de origen.
  - Se quita solo la restricción de estado.
- **Agregar un repuesto usado y no registrado.** Desarrollo nuevo.
  - Hoy un CONSUMO exige Ejecución y reserva de origen.
  - Se propone `CONSUMO_POR_CORRECCION`: Orden, Detalle, usuario y motivo obligatorios, sin Ejecución ni reserva.
  - Baja el físico del insumo con el mismo cálculo de lotes (`_lote_del_movimiento`).
- **Sin stock disponible** (decisión 16.8). Hoy un consumo con override de recursos puede dejar el físico negativo y lo anota como «Faltante físico» (`evidencias_de_faltante`); un ajuste manual no puede dejarlo negativo (`registrar_movimiento_operativo`).
  - Se recomienda **rechazar** el consumo sin físico y sugerir antes un ingreso o ajuste de stock (`STOCK_GESTIONAR`), que deja su propia traza.
  - La alternativa es admitirlo con el aviso de faltante físico, como P-06.
- **Corregir la pieza.** Devolver la registrada y consumir la correcta: dos movimientos.
- **Costos y valorización.** El costo del consumo nuevo es el del lote al momento de la corrección. Decisión 16.8: si debe tomarse el de la fecha efectiva.

### 6.6 Entrega (D8)

- **Dos fechas distintas:**
  - **fecha efectiva de la entrega:** cuándo se entregó realmente el equipo;
  - **momento de la corrección:** cuándo se registró la corrección.
- **Modelo.** `rma.salida.registrada_en` y `EntregaEquipo.fecha` se conservan como el registro original. La corrección se guarda en un registro nuevo, `CorreccionEntrega`, con:
  - la fecha efectiva corregida;
  - los datos de quién retiró, opcional;
  - usuario, fecha de la corrección, motivo y referencia al override.
- **Qué usa cada fecha.**
  - La garantía (`garantia_orden._fecha_de_entrega`, `vencimiento`, `evaluar_vigencia_garantia`) y los documentos nuevos usan la **fecha efectiva vigente**: la última corrección o, si no hay, la original.
  - `cerrada_en` **no cambia**: es el cierre del sistema y lo protege el trigger.
- **Reportes** (decisión 16.7).
  - Por defecto se recomienda que los indicadores operativos del período (entregas del día, tiempos de resolución) sigan con lo registrado (`cerrada_en`), para no reescribir períodos cerrados.
  - Se agrega la fecha efectiva como dato del histórico y del CSV.
- **Órdenes RMA relacionadas.** `vence_referencia` de una Orden RMA ya creada es una copia (D-G14) y no se recalcula. Si cambia el vencimiento de la Orden origen, se advierte en las dos Órdenes (6.8).

### 6.7 Documentos (D7)

- **Qué no cambia.** Ningún documento emitido ni firma cambia. Los protegen `documento_emitido_inmutable` y `firma_documento_inmutable`.
- **Versiones nuevas.** Se reutiliza `registrar_documento`: con contenido distinto exige motivo, crea la versión siguiente y apunta a la que reemplaza. El motivo es el del override o el texto fijo.
- **Aviso «Documento desactualizado».** Se muestra cuando el contenido que se generaría hoy (`contenido_de` o `contenido_comprobante_entrega`) difiere del último emitido según `mismo_contenido`. Se generaliza `cambios_sin_reflejar_en_orden_de_recepcion`, que hoy se detiene en la entrega. Casos:
  - Comprobante de entrega y garantía: trabajos, precios, pagos, saldo, garantía, vencimiento, fecha efectiva o quién retiró.
  - Orden de Recepción: cliente, equipo, falla, estado físico, observaciones, check-in.
- **Emisión.** La versión nueva se emite a pedido, desde el resumen o desde Documentos. Decisión 16.10: si se emite automáticamente al guardar.
- **Firmas.** Una versión nueva no hereda la firma de la anterior; si se requiere firma, se registra de nuevo.

### 6.8 Garantía y Garantía RMA (D9)

- **Ajustes.** Se reutilizan el ajuste de la garantía de la Orden (`garantia_orden.ajustar`, D-G7) y el del trabajo (`ajustar_garantia`, POR_DETALLE), con su motivo y su registro inmutable.
- **Vencimiento.** Se recalcula solo, con la fecha efectiva (6.6).
- **Orden de Garantía RMA entregada.** Se edita con las mismas operaciones. Se conserva `orden_origen_id`, `detalles_origen_ids` y la política del origen (sin cobro).
- **Coherencia con las Órdenes relacionadas.**
  - **Anular un trabajo** de una Orden origen que una Garantía RMA reclamó (`detalle_origen_id`): se advierte «la Garantía OR-xxx reclama este trabajo». La referencia no se borra y la Orden RMA no cambia. Decisión 16.11: si además se bloquea.
  - **Ejemplo pedido** (reparación original anulada que luego tuvo un retrabajo en garantía): la Orden RMA conserva su referencia histórica. La original muestra el trabajo «Anulado por corrección» y el enlace a la RMA.
  - **Cambiar la fecha efectiva o el plazo** de la Orden origen: la RMA conserva su `vence_referencia` (copia) y se advierte la diferencia.

### 6.9 Reportes (D11)

- **Qué no genera una edición:** una Orden nueva (no hay alta), una entrega (no hay PROC-REP-270 ni cambia `cerrada_en`) ni una ejecución (no se crea `rma.ejecucion`).
- **Cómo se identifican las correcciones.** Los eventos llevan la acción del override (`accion_usuario.operacion = 'EDICION_ADMINISTRATIVA'`) y el ACC nuevo. Así los reportes que cuentan eventos pueden excluirlos o mostrarlos aparte.
- **Lo que cambia por la edición:**
  - los montos (total, pagado, saldo);
  - los trabajos realizados y por tipo;
  - los consumos.

  Cambian como hechos corregidos: los pagos con su fecha real y la Orden con su estado vigente.
- **Riesgo encontrado, modo JSON.** [`reporting/definiciones.py:279`](../app/backend/app/application/reporting/definiciones.py#L279) calcula `cerrada_en = orden.updated_at` si la Orden está cerrada. Una edición movería la fecha de cierre en los reportes JSON. Hay que tomarla de la entrega (o del PROC-REP-270), como PostgreSQL. Es una adaptación menor.

---

## 7. Entregable 6 — Arquitectura técnica

### 7.1 Componentes

```
API  POST /orders/{id}/administrative-edit           (guardar)
     POST /orders/{id}/administrative-edit/preview   (vista previa, no guarda)
     body: { version_esperada, motivo?, operaciones: [ {tipo, ...parámetros del endpoint existente} ] }
        │
Aplicación  edicion_administrativa.editar_orden_entregada(contexto, orden_id, usuario, version_esperada, motivo, operaciones, simular)
        │   1. with contexto.transaccion():                    (una sola transacción)
        │   2.   exigir permiso ORDEN_ENTREGADA_EDITAR y Orden entregada
        │   3.   abrir EdicionAdministrativa (registro + variable de sesión en PG)
        │   4.   orden = obtener_para_modificar(orden_id)       (FOR NO KEY UPDATE)
        │   5.   comparar version_esperada con la versión leída → 409 ORDEN_MODIFICADA
        │   6.   con override_vigente(edicion):                 (contextvar)
        │          por cada operación, en un orden fijo:
        │            orden = <servicio existente>(orden, ...)   (pura sobre el agregado)
        │            efectos fuera del agregado (stock del insumo, registro del cliente)
        │   7.   documentos: calcular avisos de desactualizado (no emite salvo pedido)
        │   8.   resumen de cambios (diff anterior/nuevo por entidad y campo)
        │   9.   simular → revertir la transacción y devolver el resumen
        │        guardar → contexto.ordenes.guardar(orden) una vez; cerrar el registro del override
        │
Servicios   admite_cambios(orden) = not orden.esta_cerrada or override_vigente_para(orden)
            (reemplaza solo la parte de estado de las guardas de 4.2)
        │
PostgreSQL  rma.edicion_administrativa (registro) + set local rma.edicion_administrativa
            orden_cerrada_no_cambia y exigir_orden_abierta() admiten con override vigente (lista blanca)
```

### 7.2 Composición en una transacción

- **Por qué no se encadenan los casos de uso existentes.** Cada uno abre `orden_para_modificar`, valida y guarda. En PostgreSQL se unirían a la transacción exterior (`transaccion()` es reentrante). En JSON, en cambio, cada `guardar` queda escrito y no hay vuelta atrás entre archivos (lo dice `lotes.py`: «JSON no tiene transacciones entre archivos (E4): se compensa»).
- **Propuesta: componer los servicios de dominio.** Son funciones puras sobre el agregado: reciben la Orden y devuelven una copia nueva. Se aplican en memoria y se guarda **una vez**. Es atómico en los dos modos.
- **Efectos fuera del agregado.** Los casos de uso que tocan otra cosa son pocos:
  - el stock del insumo (`actualizar_stock_insumo`) en la devolución y en el consumo por corrección;
  - el registro del Cliente.

  Esos efectos se extraen a funciones reutilizables, que comparten el caso de uso actual y el comando compuesto: es una adaptación menor. En JSON se compensan como hoy.
- **Orden fijo de aplicación** (el resultado no depende del orden en que el usuario tocó los campos):
  1. Cliente.
  2. Equipo.
  3. Recepción y check-in.
  4. Entrega: fecha efectiva.
  5. Trabajos: anular, agregar históricos y precio.
  6. Repuestos.
  7. Garantía.
  8. Ajustes y descuentos.
  9. Pagos: anular y registrar.
  10. Devoluciones de dinero.
  11. Avisos de documentos.

  Así, cada servicio valida contra el estado resultante de los anteriores: por ejemplo, la devolución de dinero ve el crédito que generó la anulación de un trabajo.
- **Idempotencia.** Se reutiliza `Idempotency-Key` (`api/idempotencia.py`). La huella incluye todas las operaciones y la versión esperada.

### 7.3 Contexto del override

- **Qué es.** Un `ContextVar` con la `EdicionAdministrativa` vigente: id, Orden, usuario, roles y motivo. Sigue el patrón de `_POLITICA` en `services/permisos.py`.
- **`admite_cambios(orden)`.** Vale verdadero solo si el override es de **esa** Orden. Fuera del comando compuesto, el contextvar está vacío y todo sigue como hoy.
- **Ventaja.** No cambian las firmas de los 57 casos de uso ni las de los servicios. Solo las guardas de estado de 4.2 pasan a llamar a `admite_cambios`.
- **Por qué no un parámetro en `orden_para_modificar`.** Se descarta como mecanismo principal: habría que pasarlo por cada servicio. Se usa solo en el comando compuesto.

### 7.4 Persistencia

- **PostgreSQL.**
  - El repositorio guarda por diferencias del agregado: inserta lo nuevo y actualiza lo mutable. No cambia.
  - Los triggers admiten la escritura con la variable de sesión y la fila del override (sección 12).
  - Los eventos (`rma.evento_negocio`) referencian la `accion_usuario` del comando, que es una sola por transacción.
- **JSON.** Un solo `guardar`, dentro de la sección crítica (`UNIDAD_DE_TRABAJO_JSON`). El registro del override se guarda dentro de la Orden (lista `ediciones_administrativas` del agregado), como las versiones de recepción.

### 7.5 Concurrencia (D12)

- **Lo que ya existe.**
  - En el servidor, `obtener_para_modificar` bloquea la fila (FOR NO KEY UPDATE).
  - `rma.orden.version` exige la versión leída al guardar (`ConflictoDeEscrituraError`).
  - En JSON, la sección crítica serializa.
  - Esto evita que dos guardados se mezclen.
- **Lo que falta: la actualización perdida en la interfaz.** El usuario A abre la edición, el usuario B guarda, y A guarda encima de lo que vio antes.
  - Hoy la versión **no** se expone en la API ni en el dominio.
  - Se propone exponerla como `version` en `OrdenOut` (en JSON, un contador en el agregado) y exigir `version_esperada` en la vista previa y en el guardado.
  - Si no coincide: 409 `ORDEN_MODIFICADA`, con el mensaje «Otro usuario modificó la Orden mientras la editabas: revisá los cambios y volvé a intentar».
  - Las operaciones del borrador se conservan para reintentar.
- **Edición simultánea.** No se propone un bloqueo pesimista de la edición (un candado mientras alguien edita): agrega estados colgados. Como mejora opcional, avisar «X está editando esta Orden» desde la vista previa.

### 7.6 Eventos, auditoría y versionado

Ver la sección 9. Se reutiliza el historial de la Orden (`HistorialWorkflow` con `FUNCTIONAL_ACTION`), la `accion_usuario` como agrupador, las versiones con valor anterior y nuevo (`VersionRecepcion`, `CambioDatoIngreso`) y las versiones de documentos.

---

## 8. Entregable 7 — Permisos y política de override (D1)

### 8.1 Permiso nuevo

- **`ORDEN_ENTREGADA_EDITAR`:** «Editar Órdenes entregadas (override administrativo)».
- Configurable, en el grupo «Custodia, check-in y entrega» (`SALIDA`). Predeterminado para **Administración y Recepción**.
- Aparece solo en «Configuración → Roles y permisos», porque la pantalla lista `REGISTRO` (`services/permisos.py`, `features/configuracion/Permisos.tsx`). La propuesta decía que requiere `ORDENES_CONSULTAR`; **en la implementación no lo declara en el catálogo**, porque impediría restringir la consulta sin revocarlo antes (DC27B). El comando de edición exige los dos permisos.

### 8.2 Cómo se combina con los permisos específicos

**Recomendado: los dos permisos (Y lógico).**

- `ORDEN_ENTREGADA_EDITAR` habilita el **modo** de edición.
- Cada operación sigue exigiendo **su** permiso: `PRECIO_MODIFICAR`, `PAGO_REGISTRAR`, `PAGO_ANULAR`, `DEVOLUCION_DINERO`, `DESCUENTO`, `CORTESIA`, `AJUSTE_REVERTIR`, `GARANTIA_AJUSTAR`, `INGRESO_CORREGIR`, `EQUIPO_VINCULO_CORREGIR`, `DEVOLUCION_STOCK`, `STOCK_GESTIONAR`, `PRECIO_MANUAL`, `ENTREGA`.
- No se crea un permiso global que saltee a los demás.

**Incompatibilidades con los predeterminados de hoy** (verificadas en `services/permisos.py`):

| Operación | Permiso | Roles predeterminados hoy | Consecuencia |
|---|---|---|---|
| Anular un pago / corregir un pago | `PAGO_ANULAR` | Administración | Recepción no puede corregir pagos en la edición |
| Revertir o corregir un ajuste comercial | `AJUSTE_REVERTIR` | Administración | Recepción no puede |
| Ajustar la garantía | `GARANTIA_AJUSTAR` | Recepción, Coordinación | **Administración no puede** |
| Anular un trabajo (si se apoya en `CANCELACION`) | `CANCELACION` | Recepción, Coordinación | **Administración no puede** |
| Devolver un repuesto al stock | `DEVOLUCION_STOCK` | Administración, Coordinación | Recepción no puede |
| Consumo por corrección / ajuste de stock | `STOCK_GESTIONAR` | Administración, Coordinación | Recepción no puede |
| Precio manual | `PRECIO_MANUAL` | Coordinación, Administración | Recepción no puede |
| Ver el historial dentro de la Orden | `HISTORIAL_ORDEN_CONSULTAR` | todos menos Recepción | Recepción no vería el «Historial de modificaciones» si se mostrara ahí (8.4) |

**Opciones para el PO** (decisión 16.1):

- **(A) Recomendada.** Mantener la combinación de los dos permisos y ajustar por configuración los roles de los permisos específicos que se quieran habilitar. No requiere código.
- **(B)** Permisos de override por operación: `ORDEN_ENTREGADA_PAGOS`, `ORDEN_ENTREGADA_INVENTARIO`, etc. Son más finos, pero agregan permisos paralelos.
- **(C)** El override implica una lista cerrada de permisos específicos. Se desaconseja: es un permiso global encubierto.

### 8.3 Operaciones que no se habilitan aunque se tenga el permiso

- Ejecutar, tomar, poner en cola, controlar o entregar.
- Cancelar la Orden.
- Crear una Orden.
- Modificar o borrar historia.
- Editar el PIN.

### 8.4 Visibilidad

- **Botón «Editar Orden».** Visible solo con la Orden entregada (ENTREGADA o, si el PO lo decide, RT devuelta: 16.2) y el permiso.
- **«Historial de modificaciones».** Sección propia de la Orden, visible con `ORDEN_ENTREGADA_EDITAR` o con `HISTORIAL_ORDEN_CONSULTAR`.

---

## 9. Entregable 8 — Diseño de la auditoría (D3)

### 9.1 Registro del override (agrupador)

`EdicionAdministrativa`, una por guardado, guarda:

| Campo | Contenido |
|---|---|
| `id` | Identificador (`ED-<orden>-NN`) |
| `orden_id` | La Orden |
| `usuario_id`, `rol` | Quién y con qué rol (`rol_habilitante`) |
| `fecha` | Fecha y hora del guardado |
| `motivo` | Opcional |
| `version_anterior`, `version_nueva` | Versión de la Orden antes y después |
| `cambios` | Lista de `{entidad, entidad_id, campo, anterior, nuevo, operacion}`, con la misma forma que `CambioDatoIngreso` más la entidad y la operación |
| `movimientos` | Referencias a lo que generó: pagos, anulaciones, devoluciones de dinero, movimientos de inventario, ajustes, versiones de documentos y la corrección de la entrega |

- **En PostgreSQL:** tabla `rma.edicion_administrativa`, inmutable, con `accion_id` → `rma.accion_usuario` (`operacion = 'EDICION_ADMINISTRATIVA'`).
  - El detalle de los cambios va en `cambios jsonb`.
  - Se propone una tabla hija `rma.edicion_administrativa_cambio` si el PO quiere filtrar por campo en los reportes (decisión 16.12).
- **En JSON:** lista dentro de la Orden.

### 9.2 Historial (reutilizado)

- **Un paso por guardado.** `registrar_accion_funcional` con un ACC nuevo, a asignar en `rt-rma-app` (no se inventa el número): «Edición administrativa de la Orden entregada», con la observación resumida y el id del override.
- **Los pasos de cada servicio se conservan.** Por ejemplo, `ACC-REP-020` del pago, el de la anulación o «Datos del equipo editados». Llevan el mismo `accion_id` en PostgreSQL. Así el historial muestra el grupo y su detalle sin un segundo sistema.
- **El IMEI no va en el historial** (P1-18): sus valores quedan en la versión, como hoy.

### 9.3 Qué no se usa

- `rma.auditoria_tecnica` es para hechos técnicos que «nunca se muestran en la Orden». La edición es un hecho de negocio y va al historial.
- Un rechazo funcional (por ejemplo, la versión desactualizada) queda como `accion_usuario` RECHAZADA con `Idempotency-Key`, como hoy (DE6-6).

---

## 10. Entregable 9 — Propuesta visual

Prototipo navegable con datos ficticios locales: [`req023-prototipo-edicion.html`](req023-prototipo-edicion.html). Se abre en el navegador sin servidor. Muestra:

1. **La Orden entregada, como hoy**, con el botón **«Editar Orden»** en la barra (solo con el permiso).
2. **El modo de edición:**
   - franja de color fija «Editando una Orden entregada. La Orden sigue entregada; los cambios se guardan juntos»;
   - los paneles existentes (Cliente y equipo, Trabajos, Repuestos, Cobros y movimientos, Garantía, Entrega, Documentos) con sus campos editables y un «Modificado» en lo tocado;
   - un contador de cambios.
3. **Advertencias en contexto**, solo cuando la consecuencia importa:
   - saldo distinto de cero;
   - crédito a devolver;
   - documento desactualizado;
   - Garantía RMA relacionada;
   - repuesto sin stock;
   - cambio de modelo sin recálculo de precios.
4. **El resumen antes de guardar**, que sale de la vista previa: tabla entidad, campo, antes y después; movimientos que se van a generar; efecto en el saldo; documentos desactualizados; motivo opcional; botones **«Guardar modificaciones»** y **«Volver a editar»**.
5. **«Cancelar»:** descarta el borrador sin guardar nada, con confirmación si hay cambios.
6. **El «Historial de modificaciones»:** cada guardado con usuario, rol, fecha, motivo y sus cambios desplegables.

Para implementarlo se reutilizan los formularios existentes:

- `PagosOrden.tsx`: `FormularioCobro`, `FormularioAnulacion`, `FormularioDevolucionDinero`, `FormularioAjusteComercial`, `FormularioReversion`;
- `CustodiaOrden.tsx`: `FormularioEditarEquipo`, `FormularioCorregirIngreso`, `FormularioImeiReal`, `FormularioNota`;
- `EditarCliente.tsx`, `PrecioTrabajo.tsx`, `PiezasTrabajo.tsx`, `DevolucionesInsumo.tsx`, `DocumentosOrden.tsx`.

Hoy reciben callbacks (`onPagar`, `onAnular`…). En el modo edición, esos callbacks **agregan la operación al borrador** en vez de llamar a la API: es una adaptación menor, no un formulario nuevo. El borrador se muestra sobre la Orden de la vista previa.

---

## 11. Entregable 10 — Impacto por área

| Área | Impacto |
|---|---|
| Inventario | Solo movimientos nuevos (DEVOLUCION, `CONSUMO_POR_CORRECCION`) con la fecha real de la corrección. El stock físico cambia en ese momento; los períodos anteriores no se reescriben. Las conciliaciones (`conciliacion_inventario`) ven los movimientos nuevos como cualquier otro. Riesgo: un recuento ya conciliado del período puede no coincidir; se mitiga con la marca del override en el movimiento |
| Pagos | Pagos, anulaciones y devoluciones nuevos con su fecha real. El saldo y el crédito se recalculan. La Orden entregada puede quedar con saldo distinto de cero (decisión 16.6). La caja de días cerrados no cambia |
| Garantías | El vencimiento sigue a la fecha efectiva. Un trabajo agregado tiene garantía; uno anulado la pierde. Las Órdenes RMA conservan su referencia y su `vence_referencia`; se advierte |
| Documentos | Nada emitido cambia. Se avisa lo desactualizado y la versión nueva lleva motivo. Las firmas no se heredan |
| Reportes | No suman Órdenes, entregas ni ejecuciones. Montos y trabajos reflejan lo corregido. Los períodos operativos siguen con `cerrada_en`. Hay que corregir la fecha de cierre en el modo JSON (6.9) |
| Comunicaciones | Ninguno: no se envían mensajes automáticos. Si cambia el vencimiento, Recepción puede preparar un WhatsApp con la plantilla existente (opcional) |
| Seguridad | Un permiso nuevo, configurable; registro inmutable; la variable de sesión sola no abre la base |

---

## 12. Entregable 11 — Escenarios excepcionales y riesgos

| # | Escenario | Tratamiento propuesto |
|---|---|---|
| X1 | Dos usuarios editan la misma Orden | Versión esperada → 409 `ORDEN_MODIFICADA`; el borrador se conserva |
| X2 | Se anula un trabajo pagado | Crédito a favor → advertencia; en la misma edición se puede registrar la devolución de dinero |
| X3 | Se anula un pago que ya tuvo devolución | Rechazado por integridad (`anulable`) |
| X4 | Un trabajo agregado deja saldo pendiente | Advertencia; decisión 16.6 |
| X5 | Repuesto agregado sin stock físico | Rechazado (recomendado) o faltante físico con aviso (16.8) |
| X6 | Devolver más de lo consumido | Rechazado (DEC-MI-10) |
| X7 | Anular un trabajo reclamado por una Garantía RMA | Advertencia con enlace; la referencia se conserva (16.11) |
| X8 | Fecha efectiva posterior a la de registro, futura o anterior al ingreso | Rechazada: debe ser anterior o igual al momento de la corrección y posterior a la recepción |
| X9 | Cambiar el modelo del equipo con trabajos cobrados | Precios y repuestos no se recalculan; aviso |
| X10 | Orden de Equipo RT devuelta (EVT-REP-999) | Fuera de alcance salvo decisión 16.2 |
| X11 | Orden CANCELADA y devuelta | Fuera de alcance: no está entregada |
| X12 | Un error en la operación 7 de 9 | No se guarda nada (transacción única); el resumen indica qué operación falló |
| X13 | Reintento por corte de red | `Idempotency-Key`: devuelve el resultado confirmado, sin duplicar |
| X14 | El override queda «abierto» | No existe ese estado: el override vive dentro de una transacción |
| X15 | Edición de una Orden ya editada | Otro registro de override; el historial muestra los dos |
| X16 | Vuelta atrás del backend con Órdenes editadas | Ver la sección 14 |

Riesgos:

- **R1. Ampliar el alcance de los triggers de cierre.** Mitigación: una lista blanca de tablas y columnas, la fila del override obligatoria y pruebas en `tests/postgres` de cada tabla bloqueada y admitida.
- **R2. Guardas de estado olvidadas.** Mitigación: un test que recorra las operaciones del override sobre una Orden entregada; las guardas no incluidas siguen rechazando.
- **R3. Reportes con fecha de cierre en JSON** (6.9).
- **R4. Permisos que Recepción no tiene** (8.2).
- **R5. Expectativas de tests existentes.** Algunos tests verifican que una Orden entregada rechaza operaciones (409). Siguen valiendo **sin override**; no se cambian.

---

## 13. Entregable 12 — Migraciones potenciales (no se crean ni se aplican)

Todas aditivas, idempotentes y con vuelta atrás. Se crearían al implementar, con un número posterior a `20261220000100`.

1. **`rma.edicion_administrativa`** (más `rma.edicion_administrativa_cambio`, opcional).
   - Columnas: `id`, `orden_id`, `accion_id`, `usuario_id`, `rol_codigo`, `motivo`, `version_anterior`, `version_nueva`, `cambios jsonb`, `registrada_en`.
   - Inmutable (`impedir_modificacion`).
2. **Función `rma.override_vigente(orden_id)`.** Lee `current_setting('rma.edicion_administrativa', true)` y verifica que exista la fila para esa Orden.
3. **`rma.orden_cerrada_no_cambia`.** Con override vigente admite cambios, salvo `codigo`, `origen`, `estado_workflow`, `posicion_proceso`, `cerrada_en`, `creada_en` y `orden_origen_id`.
4. **`rma.exigir_orden_abierta()`.** Con override vigente admite solo la lista blanca de tablas (sección 5).
5. **`rma.correccion_entrega`.**
   - Columnas: `id`, `orden_id`, `edicion_id`, `fecha_efectiva`, los datos de quién retiró (todos opcionales), `motivo`, `usuario_id` y `registrada_en`.
   - Inmutable. La vigente es la última.
6. **`rma.detalle.cancelacion_origen`:** se suma `CORRECCION_ADMINISTRATIVA` al CHECK.
7. **`rma.detalle`:** marca del trabajo registrado por corrección, por ejemplo `registrado_por_correccion uuid references rma.edicion_administrativa`.
8. **`rma.movimiento_inventario`:** tipo `CONSUMO_POR_CORRECCION` en el CHECK de tipo y en `movimiento_vinculos_por_tipo` (Orden y Detalle, usuario y motivo, sin Ejecución ni reserva). Se ajustan las vistas de consumo (`v_ejecucion_insumo_consumo` y las de reservas y lotes) para que lo incluyan donde corresponda.
9. **`rma.correccion_ejecucion`:** la corrección de la información de una Ejecución, inmutable.
10. **`rma.permiso` / política:** alta del permiso `ORDEN_ENTREGADA_EDITAR` con sus roles predeterminados, si la política vive en la base (a verificar al implementar).
11. **`rma.accion_usuario`:** sin cambios de esquema (la `operacion` es texto libre).

---

## 14. Entregable 13 — Compatibilidad y vuelta atrás

- **Datos.** Todo es aditivo: ningún registro existente cambia de forma ni de significado. Las Órdenes no editadas quedan exactamente igual.
- **Backend anterior sobre una base migrada.**
  - Ignora las tablas nuevas.
  - **No conoce** `CORRECCION_ADMINISTRATIVA` ni `CONSUMO_POR_CORRECCION`: al leer una Orden editada fallaría la validación del enum. Es el mismo caso que `AUTOMATICA` en P-50.
  - Mitigación (decisión 16.13): mientras no haya Órdenes editadas, la vuelta atrás es directa. Con Órdenes editadas, la vuelta atrás es **funcional**: se desactiva el permiso y el backend nuevo queda.
  - Alternativa, más costosa: que el backend anterior tolere valores desconocidos.
- **Vuelta atrás de la funcionalidad.** Se quita el permiso a todos los roles desde Configuración: el botón desaparece y la API rechaza el comando. Lo ya guardado queda como historia.
- **Migraciones.** Cada una con su `down` documentado. Las funciones de los triggers se restituyen a la versión anterior (sin override).
- **JSON.** La lista `ediciones_administrativas` y los campos nuevos son opcionales. Una Orden anterior se carga sin migración.

---

## 15. Entregables 14 y 15 — Plan por etapas y plan de pruebas

### 15.1 Etapas propuestas (cada una con su aprobación)

| Etapa | Contenido | Dependencias |
|---|---|---|
| E0 | Decisiones del PO (sección 16); DEC-AJ nuevo en `rt-rma-app` (provisoriamente DEC-AJ-99, a verificar) y el ACC nuevo | — |
| E1 | Núcleo: permiso, `EdicionAdministrativa`, `admite_cambios`, comando compuesto con vista previa, versión esperada, historial; migraciones 1 a 4 | E0 |
| E2 | Operaciones reutilizables sin desarrollo nuevo: cliente, equipo, IMEI, ingreso, notas, check-in, precio, pagos, devoluciones de dinero, descuentos, ajustes, garantía, devolver repuesto | E1 |
| E3 | Entrega: fecha efectiva y quién retiró; vencimiento; documentos desactualizados y versiones nuevas; reportes JSON; migración 5 | E1 |
| E4 | Trabajos: realizado sin registrar, anulación por corrección, consumo por corrección, corrección de la Ejecución; Garantía RMA relacionada; migraciones 6 a 9 | E2 |
| E5 | Frontend: modo edición, borrador, resumen, historial de modificaciones | E2 a E4 (se puede adelantar con E2) |
| E6 | Cierre conjunto con P-50 y DEC-AJ-98 (sección 17): pruebas completas, PostgreSQL, revisión visual y despliegue con autorización | todas |

### 15.2 Plan de pruebas para el cierre conjunto

- **Unidad (backend).**
  - `admite_cambios` con y sin override, y con un override de otra Orden.
  - Cada guarda de 4.2 rechaza sin override y admite con override.
  - Las validaciones de integridad siguen rechazando con override: saldo, anulable, devolvible, lo COMPLETO no se cancela en el circuito normal, DEVOLUCION ≤ consumo.
- **Comando compuesto.**
  - El orden fijo.
  - Atomicidad: una operación que falla no guarda nada, en JSON y en PostgreSQL.
  - La vista previa no persiste.
  - Versión esperada: 409.
  - Idempotencia.
  - Estado ENTREGADA invariante y `cerrada_en` invariante.
- **Auditoría.**
  - Un override por guardado con todos los cambios y movimientos.
  - Un paso de historial.
  - Pasos de los servicios con la misma `accion_id`.
  - Motivo opcional.
- **Escenarios** X1 a X15 de la sección 12.
- **PostgreSQL (`tests/postgres`).**
  - Los triggers con y sin override: la variable sin fila no alcanza; las tablas fuera de la lista siguen bloqueadas; las columnas protegidas no cambian.
  - Inmutabilidad intacta.
  - Las migraciones idempotentes con su vuelta atrás.
- **Reportes.** Una Orden editada no suma entregas, Órdenes ni ejecuciones. Los montos son los corregidos. `cerrada_en` en JSON es el de la entrega.
- **Frontend (node --test y typecheck).**
  - El botón aparece solo con la Orden entregada y el permiso.
  - El borrador y su resumen.
  - Cancelar descarta.
  - Las advertencias aparecen solo en sus casos.
- **Regresión de P-50 y DEC-AJ-98:** las pruebas de la sección 17.
- **Revisión visual local** con datos ficticios (servidores de prueba en puertos propios) y capturas.

---

## 16. Entregable 16 — Decisiones adicionales del PO

| # | Decisión | Recomendación |
|---|---|---|
| 16.1 | Combinación de permisos (8.2): A, B o C, y qué permisos específicos se suman a Recepción o Administración | A, ajustando por configuración `GARANTIA_AJUSTAR` para Administración; el resto, según la operación de Recepción |
| 16.2 | ¿Incluir las Órdenes de Equipos RT devueltas (EVT-REP-999)? | No en la primera etapa |
| 16.3 | Texto fijo del motivo cuando no se informa | «Edición administrativa de la Orden entregada» |
| 16.4 | ¿La garantía definitiva sigue al check-in corregido después de la entrega? | No: se muestra la sugerida y se ajusta a mano si corresponde |
| 16.5 | Tipo de un pago registrado después de la entrega | FINAL |
| 16.6 | ¿Se puede guardar con saldo pendiente o crédito sin devolver? | Sí, con advertencia y la situación financiera visible |
| 16.7 | Reportes: ¿fecha registrada o efectiva para los indicadores del período? ¿Se usan las correcciones de la Ejecución en los tiempos de resolución? | Registrada para los indicadores; efectiva como dato del histórico; tiempos con lo registrado |
| 16.8 | Repuesto agregado sin stock físico; costo del consumo por corrección | Rechazar y sugerir el ingreso o ajuste; costo del lote al momento de la corrección |
| 16.9 | ¿Se pueden agregar fotos a una Orden entregada? | No en la primera etapa |
| 16.10 | ¿La versión nueva de los documentos se emite sola al guardar? | No: aviso y emisión a pedido |
| 16.11 | ¿Anular un trabajo reclamado por una Garantía RMA se bloquea o se advierte? | Advertir |
| 16.12 | ¿Tabla hija de cambios para filtrar por campo? | No en la primera etapa (jsonb) |
| 16.13 | Vuelta atrás con Órdenes ya editadas | Funcional (desactivar el permiso) |
| 16.14 | ¿Se permite editar una Orden entregada hace más de N días? | Sin límite, con el permiso |
| 16.15 | ¿Se avisa al cliente por WhatsApp un cambio de vencimiento? | No automático |

---

## 17. Cierre conjunto con P-50 y DEC-AJ-98: decisiones del PO ya aprobadas (20/12/2026)

Se registran aquí y en [`pendientes-producto.md`](pendientes-producto.md) (P-50) para ejecutarlas en el cierre conjunto. **No se ejecutó la regularización ni se modificó ningún dato.**

1. **Regularización de las Órdenes abiertas que esperan la autorización:** se autorizan automáticamente (origen `AUTOMATICA`) los trabajos con precio definido. Es la opción B de P-50. Se ejecuta solo con autorización, después de un respaldo y con un conteo previo de solo lectura.
2. Los trabajos sin precio de esas Órdenes quedan **pendientes de definición** y se autorizan al definirse el precio.
3. La **cancelación** y el **desistimiento** siguen como operaciones independientes del circuito de autorización anterior.
4. Se **actualiza la leyenda** de la Orden de Recepción.
5. Se **retira la bandeja de autorización** cuando no queden Órdenes pendientes.
6. En el tablero, la etapa de autorización se **reemplaza** por «Precio pendiente de definición».
7. Se **verifica visualmente** la apertura automática del comprobante y el acceso a WhatsApp.
8. Se **analiza y ensaya una vuelta atrás segura** del origen `AUTOMATICA`. Hoy la vuelta atrás es funcional (`DESPLIEGUE_UAT.md` §35.3): el backend anterior no lee `AUTOMATICA`.
