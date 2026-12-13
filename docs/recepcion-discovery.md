# Discovery: nuevos requerimientos de Recepción (REQ002.1, REQ007.1 a 007.4, REQ013 a REQ020)

**Preparado:** 12/12/2026. Discovery y agrupación de entregas aprobados por el PO el 12/12/2026.

**Estado al 13/12/2026:**
- **Entregas 1 y 2:** implementadas y cerradas en local, sin publicar ([`pendientes-producto.md`](pendientes-producto.md), P-45 y P-46).
- **Decisiones finales del PO (13/12/2026)** sobre lo que este documento dejó abierto:
  - botones separados «Buscar cliente o equipo» (historial interno) y «Consultar datos por DNI» (fuente externa);
  - el aviso de Orden abierta (D-2) abarca el mismo equipo por IMEI o número de serie, de cualquier cliente, sin bloquear ni exponer datos de otros clientes;
  - un equipo sin IMEI ni serie se carga sin vincular su identidad anterior;
  - D-9 incluye el formulario de carga del PIN, sin autocompletar;
  - Documentos ya no menciona la seña del alta.
  - Están en DEC-AJ-88 y 89 (`rt-rma-app` `b5fe0f7`).
- **Entrega 0** por configuración (REQ018 y REQ019) y **entregas 3 y 4** (REQ017, REQ020, REQ015 y REQ007.3): pendientes. Este documento conserva sus decisiones y las preguntas abiertas.
- **Seguimiento:** [`registro-maestro-requerimientos.md`](registro-maestro-requerimientos.md).

**Base:**
- `rt-rma-mvp` `mvp-v2` `d8d39fb`;
- `rt-rma-app` `spec/uat-req021` `a0f8d17`;
- UAT: backend `00071-wow`, 71 migraciones y 91 tablas.

**Método:**
- lectura del código y de `business/`, sin ejecutar la aplicación;
- la configuración vigente del UAT se consultó con lecturas de `rma.permiso`, sin modificar nada.

**Documentos del discovery:**
- **A.** Registro maestro de REQ001 a REQ021: [`registro-maestro-requerimientos.md`](registro-maestro-requerimientos.md).
- **B.** Matriz consolidada: sección 2.
- **C.** Discovery integral de garantías (REQ015, con REQ007.3): [`garantias-discovery.md`](garantias-discovery.md).
- **D.** Matriz de edición de Órdenes (REQ017): sección 4.
- **E.** Propuesta de entregas y decisiones del PO: secciones 5 y 6.

Rutas de código: backend relativo a `app/backend/app/`, frontend a `app/frontend/src/`.

---

## 1. Hallazgos que conviene saber primero

1. **REQ018 ya está cubierto por la configuración del UAT.** Desde el 01/12/2026, Recepción tiene en el UAT `STOCK_GESTIONAR` (ingresos y ajustes), `DEVOLUCION_STOCK` y `RECURSOS_REVALIDAR`, y no tiene `INVENTARIO_CONCILIAR`. Si Recepción informa que no puede ajustar, hay que revisar con ella el caso concreto: puede estar mirando otra pantalla, o un producto con stock reservado (no se puede bajar el físico por debajo de lo reservado).
2. **Error real en «Compartir por WhatsApp»** de la Orden de Recepción **sin reparaciones**:
   - `mensajeComprobante` (`features/ordenes-reparacion/whatsapp.ts:76-140`) supone que hay trabajos;
   - falla y muestra «No se pudo obtener el PDF»;
   - con reparaciones funciona, pero el texto sigue hablando de «comprobante de ingreso y autorización».

   Se corrige con REQ016.
3. **ABI-41: los datos del ingreso no se pueden corregir.** Desde REQ007, el alta confirma la recepción en el mismo comando. Por eso la falla declarada, el estado físico, los accesorios y las observaciones no se pueden corregir desde que se crea la Orden; solo se pueden agregar notas. Es la principal limitación para REQ017.
4. **REQ002.1 contradice DEC-AJ-85 (3)** («oculto por defecto: se muestra solo a pedido»). Hay que modificar esa decisión antes de implementar.
5. **No hay control de Orden activa por equipo en Cliente Externo:** solo existe para Producto RT. Afecta a REQ013: al elegir un equipo con una Orden abierta, hay que decidir si se avisa o se bloquea.
6. **Configuración del UAT distinta del predeterminado:**
   - `PRECIO_MANUAL` (definir un precio pendiente) ya incluye a Recepción;
   - `CLIENTE_BUSCAR`, a Administración, Coordinación y Recepción.

---

## 2. Entregable B: matriz consolidada

### 2.1 Requerimientos ya resueltos (sin desarrollo)

| ID | Requerimiento | Estado actual | Reutilizable | Configuración | Permisos | Desarrollo | Decisiones | Dependencias | Complejidad |
|---|---|---|---|---|---|---|---|---|---|
| REQ018 | Ajustes de inventario por Recepción | **Resuelto en el UAT por configuración** (01/12) | Inventario → producto → «Registrar ingreso» y «Ajustar stock» (por cantidad contada o por diferencia) | Ya configurado. Para producción: los pasos de 3.6 | `STOCK_GESTIONAR`, `DEVOLUCION_STOCK`, `RECURSOS_REVALIDAR`; **sin** `INVENTARIO_CONCILIAR` | Opcional: textos fijos «requieren ADMINISTRADOR o COORDINADOR_RMA» (`Inventario.tsx:323, 780`) y el botón de revalidar atado a `STOCK_GESTIONAR` en la pantalla (`Inventario.tsx:283`) | Confirmar con Recepción qué no puede hacer hoy | REQ020 | Ninguna (opcionales: baja) |
| REQ005 | Edición de clientes | Publicado (P-41) | — | — | `INGRESO_CORREGIR` | Ninguno. Diferencias: el DNI no se edita (lo trata REQ017, F2) y no se pide motivo | — | — | — |
| REQ005.1 | Edición de equipos | Publicado (P-41) | — | — | `INGRESO_CORREGIR` | Ninguno. La falla declarada quedó afuera (ABI-41, REQ017 F1) | — | — | — |
| REQ004 | Orden de Recepción | Publicado (P-42) | — | — | `CUSTODIA` | Falta el plazo o tiempo estimado que pedía la ficha (D6, pendiente) | D6 | REQ015 | — |
| REQ006 | Repuestos no parametrizados | Publicado (P-42) | — | — | `PIEZA_ELEGIR` (Técnico, Coordinación, Administración) | Ninguno. Se implementó más que lo pedido: también con el trabajo iniciado (DEC-AJ-86) | — | — | — |
| REQ011 | Modificación de precios | Publicado (P-41) | — | — | `PRECIO_MODIFICAR`; `PRECIO_MANUAL` | Ninguno. Diferencia aprobada: con la definición cerrada, el trabajo sin empezar vuelve a pedir la aceptación del cliente, salvo que se informe el canal (DEC-AJ-78) | — | — | — |
| P-40 | Ajustes y conciliación de inventario | Publicado (09/12) | — | — | `INVENTARIO_CONCILIAR` | Ninguno. P-40 es la interfaz de la conciliación por PDF; los ajustes individuales son otra función (DEC-AJ-73), con otro permiso | — | — | — |

### 2.2 Se resuelven con configuración

| ID | Requerimiento | Estado actual | Configuración | Permisos | Desarrollo | Decisiones | Complejidad |
|---|---|---|---|---|---|---|---|
| REQ019 | Alta de categorías y de insumos o repuestos nuevos por Recepción | Recepción ya da de alta Productos (`INSUMO_CREAR`, predeterminado). Las categorías son solo de Administración | Marcar Recepción en `CATEGORIA_INSUMO_CREAR` (la consulta se habilita sola) | `INSUMO_CREAR`, `CATEGORIA_INSUMO_CREAR`; opcionales `MARCA_CREAR`, `INSUMO_EDITAR`, `PRECIOS_GESTIONAR` | Ninguno. Solo si se pide más granularidad: categorías limitadas a una Clase, o edición básica separada del cambio de Clase (media) | D-12, D-13 | Ninguna o media |
| REQ020 (parte) | Ver la auditoría del catálogo sin poder editarlo | Hoy el historial de cambios de Productos y Categorías solo lo ve quien los edita (Administración) | No hay configuración que lo resuelva sin dar permisos de edición | — | Ver 2.4 | D-14 | — |

### 2.3 Ajustes simples de interfaz y usabilidad

| ID | Requerimiento | Estado actual | Reutilizable | Permisos | Desarrollo | Decisiones | Dependencias | Complejidad |
|---|---|---|---|---|---|---|---|---|
| REQ007.1 | Orden de los campos del cliente: nombre y apellido, DNI, teléfono | DNI con «Buscar datos» → nombre → teléfono (`ListadoOrdenes.tsx:1357-1405`) | Validación del DNI (7 u 8 dígitos), búsqueda previa al crear, «Cliente existente / Desvincular» | — | Solo frontend: separar el campo DNI de `BusquedaPorDni`; ajustar pruebas `uat-entrega2-alta` y `alta-sin-trabajos` | — | REQ013 | Baja |
| REQ007.2 | Orden de los campos del equipo: IMEI, marca, modelo y variante, color, PIN | Catálogo o manual (marca, modelo, variante) → color → IMEI → … → PIN al final, después del check-in | Catálogo, carga manual, identificador provisional y selector de identidad, sin cambios | `PIN_DESBLOQUEO_GESTIONAR` | Solo frontend: llevar IMEI y el selector de identidad antes del equipo, y el PIN después del color | D-6 (catálogo: buscador único o marca aparte), D-7 (número de serie en Cliente Externo) | REQ013 | Baja |
| REQ007.4 | Quitar la seña de Nueva Orden | Importe, medio y referencia; resumen Total, Seña y Saldo; la seña se registra como pago ANTICIPO | Pagos de la Orden (`PagosOrden.tsx`), que aceptan anticipos sin total | — | Frontend: quitar la sección y su validación. **El backend conserva `sena` opcional** por compatibilidad. La Orden de Recepción ya muestra «Seña» solo si hubo pago | D-8 | REQ004 | Baja |
| REQ002.1 | PIN visible sin «Ver» | Oculto; «Ver» pide `GET /unlock-pin/value` (`no-store`); se borra al salir | API, cifrado, permisos y borrados, sin cambios | `PIN_DESBLOQUEO_VER` (todos), `PIN_DESBLOQUEO_GESTIONAR` | Solo frontend: pedir el valor al abrir «Cliente y equipo» si hay PIN y permiso; campo de texto visible en el alta y en la carga; `autoComplete="off"`. El PIN sigue fuera de las respuestas generales de la Orden, de los documentos y del historial | **D-9** (modificar DEC-AJ-85 (3)) | — | Baja |
| REQ016 | WhatsApp desde el comprobante al terminar el ingreso | Al crear, se abre el visor de la Orden de Recepción con Imprimir, Descargar PDF y «Compartir por WhatsApp». Falla sin reparaciones (hallazgo 2) | `compartirPorWhatsapp` (Web Share con el PDF, o `wa.me` con el texto); `telefonoParaWhatsapp`; plantilla `INGRESO` de Comunicaciones | `COMUNICACION_ENVIAR` si se registra | Frontend: corregir y actualizar `mensajeComprobante` para `orden-recepcion-1`, con o sin trabajos; botón «Enviar WhatsApp al cliente» destacado. Opcional: registrar la comunicación como «abierta» y pedir «¿Lo enviaste?» (flujo existente de `ComunicacionesOrden`) | D-10, D-11 | REQ004, REQ005 | Baja (baja-media si se registra) |
| REQ007.3 | «Check-in OK» y «Check-in NO OK» | Tres valores (Realizado, No realizado, Sin registrar ahora) y tres familias de textos | — | `CHECKIN` | Ver el discovery de garantías: no se cambian los textos antes de decidir REQ015 | D-G1 a D-G4 | **REQ015** | Baja (textos) |

**Mensaje propuesto para REQ016**, que adapta la plantilla `INGRESO` existente:

> Hola {cliente}! Recibimos tu {equipo} en {empresa} para su reparación, con la Orden {orden}. Te enviamos la Orden de Recepción. Te avisamos por este medio cuando haya novedades.

Abrir WhatsApp con el texto completo no prueba que el mensaje se envió ni que llegó. Si se registra, queda como «abierta» hasta que Recepción confirme el envío a mano. Con `wa.me`, el PDF se adjunta a mano. Con el menú de compartir del dispositivo, el PDF va adjunto, pero no se conoce el destinatario final.

### 2.4 Nuevas funcionalidades

| ID | Requerimiento | Estado actual | Reutilizable | Permisos | Desarrollo | Decisiones | Dependencias | Complejidad |
|---|---|---|---|---|---|---|---|---|
| REQ013 (con REQ014) | Buscador de clientes y equipos desde «Buscar datos» | Solo DNI exacto (`GET /api/clients/lookup`); completa nombre y teléfono; no trae el equipo. No hay búsqueda por nombre ni parcial. El equipo no tiene `cliente_id`: la relación es por las Órdenes | `clientes_con_dni`, `listar_por_identificacion_equipo`, `candidatos()`, `autocompletar()`, deduplicación de identidad (DEC-MI-11) | `CLIENTE_BUSCAR` (en el UAT: Administración, Coordinación y Recepción). No usar `ANTECEDENTES_CONSULTAR` (todos los roles), porque devuelve datos personales | Backend: `GET /api/clients/search?q=` (DNI, nombre parcial, teléfono o IMEI), en PostgreSQL y JSON; cliente con sus datos actuales y **equipos distintos** por `equipo_id`. Frontend: ventana y autocompletado ampliado al equipo. Migración opcional de índices | D-1 a D-5 | REQ007.1, REQ007.2; futuro REQ008 | Media |
| REQ017 | Edición integral para corregir errores de carga | Gran parte existe (sección 4). Faltan F1 a F9 | Ver la sección 4 | Ver la sección 4 | F1 (falla y datos del ingreso) y F5 (aviso de documento desactualizado) son las prioritarias | D-15 a D-21 | REQ015 (garantía), REQ007.3 | Baja-media (F1, F4, F5, F7); media (F2, F6); media-alta (F3) |
| REQ020 | Trazabilidad de inventario | Los datos se registran completos (usuario, fecha y hora, producto, stock anterior y posterior, cantidad, motivo; tabla inmutable). Se ven solo por producto. No hay vista global ni filtros por usuario o fecha | `TablaMovimientos`; `listarMovimientos` (sin uso); `GET /api/inventory/movements` | `INVENTARIO_CONSULTAR` | Filtros por usuario y fechas en el endpoint y una pantalla «Movimientos de inventario» con producto, tipo, usuario y fechas (media-baja). Auditoría de Productos y Categorías con permiso de consulta (baja). Nombre del usuario en la auditoría (baja) | D-14 | REQ018 | Media-baja |

**REQ013: ventana de búsqueda propuesta**

```
┌ Buscar cliente o equipo ─────────────────────────────── [x] ┐
│ [ DNI, nombre y apellido, teléfono o IMEI ......] [Buscar]  │
│ ─────────────────────────────────────────────────────────── │
│ ● Juan Pérez · DNI 30123456 · 341-555-1234 · 3 Órdenes      │
│     ○ Samsung Galaxy A54 · negro · IMEI …4521 (OR-000120)   │
│     ○ iPhone 12 · IMEI …8890 (OR-000087)  ⚠ Orden abierta   │
│ ● María Gómez · sin DNI · 341-444-0000 · 1 Orden            │
│ ─────────────────────────────────────────────────────────── │
│ Nada se carga sin elegirlo. Todo queda editable.            │
│      [Cancelar]  [Cargar solo el cliente]  [Cargar cliente y equipo] │
└─────────────────────────────────────────────────────────────┘
```

- **«Cargar solo el cliente»:** completa nombre, DNI, teléfono y email con los datos actuales del cliente.
- **«Cargar cliente y equipo»:** además, IMEI, marca, modelo, variante y color, y vincula la identidad del equipo (`equipoId`).
- **Después:** se cierra la ventana y todo queda editable.
- **No trae:** PIN, observaciones, falla, trabajos, precios, garantías, pagos ni documentos.
- **IMEI de varios clientes:** se listan todos, el más reciente primero, con el aviso «IMEI ingresado por N clientes»; Recepción elige.
- **No crea nada:** la duplicidad por DNI y la búsqueda previa al crear siguen como hoy.

**Integración con REQ008 (Sistro), para más adelante:** `rma.cliente` no tiene origen ni código externo. Al importar habría que agregar `origen` y `codigo_externo` (migración aditiva) y mostrarlos en el buscador. La otra opción es el puerto de fuente externa de personas, que ya existe sin implementación. No se amplía en esta etapa.

---

## 3. Detalle de inventario (REQ018 a REQ020)

### 3.1 Permisos (predeterminado y UAT)

| Permiso | Qué habilita | Predeterminado | UAT (12/12) |
|---|---|---|---|
| `STOCK_GESTIONAR` | Ingreso manual y ajuste (por cantidad contada o por diferencia) | Administración, Coordinación | **Administración, Coordinación, Recepción** |
| `DEVOLUCION_STOCK` | Devolver al stock un insumo consumido | Administración, Coordinación | **+ Recepción** |
| `RECURSOS_REVALIDAR` | Revalidar las Órdenes que esperan recursos | Administración, Coordinación | **+ Recepción** |
| `INVENTARIO_CONCILIAR` | Conciliación masiva por PDF | Administración, Coordinación | Predeterminado (sin Recepción) |
| `INSUMO_CREAR` | Alta de Producto (Repuesto, Insumo o Herramienta) | Recepción, Coordinación, Administración | Predeterminado |
| `INSUMO_EDITAR` | Edición, incluido el cambio de Clase | Administración | **Administración, Coordinación** |
| `CATEGORIA_INSUMO_*` | Categorías y subcategorías de las tres Clases | Administración | Predeterminado |
| `PRECIOS_GESTIONAR` | Precios de Productos y de Tipos de reparación | Administración | Predeterminado |

### 3.2 Ajuste individual y conciliación son independientes

- Los endpoints de ingreso y ajuste exigen solo `STOCK_GESTIONAR` (`api/inventario.py:114-164`).
- La conciliación exige solo `INVENTARIO_CONCILIAR` (`api/conciliacion_inventario.py:70`), y lo establece DEC-AJ-61.
- En la pantalla, los botones de conciliación dependen solo de ese permiso.

### 3.3 Reglas que se conservan

- **Motivo obligatorio.** El movimiento guarda usuario, fecha, stock anterior y resultante, reservado y disponible.
- **Stock reservado:** no se puede bajar el físico por debajo de lo reservado ni dejarlo en negativo. Las reservas no se tocan.
- **Ajuste por cantidad contada:** si el stock cambió mientras se completaba el formulario, se rechaza (`STOCK_CAMBIADO`).
- **Ingreso urgente sin orden de compra:** se puede, con «Registrar ingreso»; no registra costo ni proveedor.
- **Relación con la conciliación:** un ajuste manual posterior al corte de un recuento deja el producto como excepción en la próxima conciliación (DEC-AJ-74 (4)). Hay que comunicárselo a Recepción.

### 3.4 Lo que cubre más de lo pedido

- **`CATEGORIA_INSUMO_CREAR`** habilita categorías de las tres Clases (Repuesto, Insumo y Herramienta).
- **`INSUMO_EDITAR`** también permite cambiar la Clase (DEC-AJ-53), las compatibilidades, el control por lote y el stock mínimo.
- **`PRECIOS_GESTIONAR`** incluye los precios de los Tipos de reparación. Sin él, el Producto se crea sin precio.

### 3.5 Trazabilidad (REQ020)

- **Movimientos:** `rma.movimiento_inventario`, inmutable, con todos los datos pedidos.
- **Productos y Categorías:** `cambio_configuracion`, campo a campo, con usuario y fecha. Se ve en el «Historial de cambios» de cada sección, solo para quien la edita, y en la Auditoría completa, solo Administración. Muestra el código del usuario, no su nombre.

### 3.6 Pasos de configuración para producción (REQ018 y REQ019)

Los hace Administración en Configuración → Usuarios y roles → Permisos:

1. Marcar Recepción en `STOCK_GESTIONAR`; opcionalmente en `DEVOLUCION_STOCK` y `RECURSOS_REVALIDAR`.
2. **No** marcar Recepción en `INVENTARIO_CONCILIAR`.
3. Confirmar que Recepción tiene `INVENTARIO_CONSULTAR` e `INSUMO_CREAR` (predeterminados).
4. Para REQ019, marcar Recepción en `CATEGORIA_INSUMO_CREAR`; opcionalmente en `MARCA_CREAR`.

Los cambios quedan auditados y rigen desde el pedido siguiente.

---

## 4. Entregable D: matriz de edición de Órdenes (REQ017)

R: Recepción · C: Coordinación RMA · A: Administración · T: Técnico. Roles **predeterminados**; en el UAT los permisos de esta tabla están en su predeterminado, salvo `PRECIO_MANUAL`, que incluye a Recepción.

### 4.1 Corrección de datos

| Campo | ¿Hoy? | Pantalla / endpoint | Permiso | Estados | Motivo | Anterior → nuevo | Impactos | Falta |
|---|---|---|---|---|---|---|---|---|
| Cliente: nombre, teléfono, email | Sí | Cliente y equipo → Editar · `PUT /orders/{id}/client` | `INGRESO_CORREGIR` (R, C, A) | Cualquiera (cerrada: solo el registro del cliente) | No | Sí (ACC-REP-087) | WhatsApp usa el teléfono vigente; los documentos emitidos no cambian | F7: motivo opcional |
| DNI | **No** | — | — | — | — | — | Unicidad del DNI; la base ya admite reemplazar el documento (`documento_cliente.reemplazado_por_id`) sin uso | **F2** |
| Cambio del cliente de la Orden | **No** | — | — | — | — | — | Pagos, documentos, comunicaciones, consentimientos, Garantía RMA de origen | **F3** |
| Equipo: marca, modelo, variante, color | Sí | «Editar datos del equipo» · `PUT /orders/{id}/equipment` | `INGRESO_CORREGIR` | Hasta la entrega | Sí | Sí (versión de recepción) | Cambio de modelo: precio de lo no autorizado y piezas no consumidas | — |
| IMEI y número de serie | Sí | El mismo formulario · `POST /real-imei` | `INGRESO_CORREGIR` | Hasta la entrega | Sí | Sí (en la versión; el historial dice «IMEI corregido», P1-18) | IMEI de otro Equipo: confirmación (DEC-MI-11) | — |
| PIN | Sí | `PUT` y `DELETE /unlock-pin` | `PIN_DESBLOQUEO_GESTIONAR` (R, T, C, A) | Con el equipo en el servicio | No (por diseño) | Quién y cuándo, sin el valor | Cifrado; fuera de documentos | — |
| Falla declarada | **Parcial** | `PUT /reception` | `INGRESO_CORREGIR` | **Solo antes de confirmar la recepción, que REQ007 confirma al crear** | Sí | Sí | La Orden de Recepción emitida la muestra | **F1** (ABI-41) |
| Estado físico, accesorios, observaciones | **Parcial** | Ídem; después solo `POST /reception/notes` (agrega) | Ídem | Ídem | Sí | Sí | Son la prueba ante un reclamo: conservar el valor original | **F1** |
| Resultado del check-in | Sí | `POST /orders/{id}/checkin` | `CHECKIN` (A, R) | Cliente Externo, antes de entregar | Sí, al corregir | Registros acumulados; **sin paso en el historial** | Vuelve a asignar la garantía sugerida sin pisar los ajustes manuales | F7; **REQ015** |
| Checklist de recepción | Sí | `POST /orders/{id}/checklist` | `CHECKLIST_REGISTRAR` (R, C, A) | Abierta | Sí, al corregir | Se conservan los anteriores | — | — |
| Garantía (por trabajo) | Sí | `POST /details/{d}/warranty` | `GARANTIA_AJUSTAR` (R, C) | Antes de la entrega | Sí | Ajuste con días anteriores y nuevos; **sin paso en el historial** | Corre desde la entrega | **REQ015** |
| Precio de un trabajo | Sí | «Modificar precio» · `POST /details/{d}/price-change` | `PRECIO_MODIFICAR` (R, C, A); precio pendiente: `PRECIO_MANUAL` (C, A; **en el UAT también R**) | Abierta, sin entrega, trabajo no cancelado | Sí | Sí | Saldo, tope de descuentos; la aceptación anterior deja de valer (DEC-AJ-78) | — |

### 4.2 Proceso operativo (no son correcciones)

| Acción | ¿Hoy? | Endpoint | Permiso | Estados | Falta |
|---|---|---|---|---|---|
| Descripción y observaciones de un trabajo | **No** | — | — | — | **F4** (corrección de texto con motivo) |
| Agregar un trabajo | Sí | `POST /details` y `/details/reception` | `DETALLE_DEFINIR_RECEPCION` | Del ingreso a EN_REPARACION (Cliente Externo) | — |
| Eliminar un trabajo | Parcial: se cancela | `POST /details/{d}/cancel` | `CANCELACION` (R, C) | Sin ejecución activa ni reservas activas | **F6** (quitar uno cargado por error mientras la definición está abierta) |
| Reemplazar un trabajo | No como acción propia | Cancelar y agregar | R | Ídem | **F6** (opcional, atómico) |
| Redefinición, revisión técnica, adicionales | Sí, Taller | `/redefine`, `/technical-review`, `/details/additional` | T | Ciclo vigente | No corresponde a Recepción |
| Repuestos: elegir, sustituir, agregar fuera de la configuración, quitar | Sí, no Recepción | `/pieces`, `/pieces/additional`, `.../remove` | `PIEZA_ELEGIR` (T, C, A) | Antes de consumir | — |
| Consumos | Devolución | `POST /consumptions/{c}/return` | `DEVOLUCION_STOCK` (en el UAT incluye R) | Abierta | — |

### 4.3 Documentos

| Documento | ¿Hoy? | Permiso | Falta |
|---|---|---|---|
| Orden de Recepción | Versión nueva manual, con motivo desde la segunda; las anteriores se conservan; la nueva sale sin firma | `CUSTODIA` (R, A; **C no**) | **F5**: aviso «la Orden de Recepción quedó desactualizada» al corregir datos que el documento muestra, con acceso directo a la versión nueva. **No reemitir solo:** la versión firmada es la prueba de lo que aceptó el cliente |
| Comprobante de autorización | No se emite (DEC-AJ-84); los emitidos se conservan | — | — |
| Comprobante de entrega y garantía | Se emite al entregar; solo reimpresión | — | Depende de REQ015 |

### 4.4 Funcionalidades faltantes

| # | Funcionalidad | Complejidad | Decisión |
|---|---|---|---|
| F1 | Corregir la falla declarada, el estado físico, los accesorios y las observaciones después de confirmar la recepción, hasta un hito; conserva el original en la versión (cierra ABI-41) | Baja-media | D-15 |
| F2 | Corregir el DNI con motivo, control de unicidad y versionado del documento del cliente | Media | D-16 |
| F3 | Cambiar el cliente asociado a la Orden | Media-alta | D-17 |
| F4 | Corregir la descripción y las observaciones de un trabajo | Baja | D-18 |
| F5 | Aviso de documento desactualizado después de una corrección | Baja-media | D-19 |
| F6 | Quitar un trabajo cargado por error mientras la definición está abierta, o «Reemplazar» atómico | Media | D-20 |
| F7 | Pasos de historial para el check-in y el ajuste de garantía; motivo opcional al editar el cliente | Baja | — (menor) |
| F8 | Roles configurables: `GARANTIA_AJUSTAR` para Administración, `CUSTODIA` para Coordinación | Configuración | D-21 |
| F9 | Mostrar «Corregido por X el …» en cada bloque, porque Recepción no ve el Historial (REQ003) | Baja | D-21 |

**Corrección de datos frente a proceso:**
- Las correcciones (F1, F2, F4) siguen un solo patrón: motivo, valor anterior y nuevo, y los documentos emitidos no se tocan.
- Las modificaciones del proceso (trabajos, precios, repuestos, consumos) ya tienen reglas y roles. No se proponen nuevas aperturas, salvo F6 acotada a la definición abierta.

---

## 5. Entregable E: propuesta de entregas

Las entregas 1 a 3 no dependen de REQ015 y pueden avanzar mientras se decide el modelo de garantías.

| Entrega | Contenido | Tipo | Depende de |
|---|---|---|---|
| **0. Inmediata, sin desarrollo** | REQ018 (ya configurado en el UAT: confirmar con Recepción). REQ019: marcar Recepción en `CATEGORIA_INSUMO_CREAR` si el PO lo aprueba. Configurar `GARANTIA_AJUSTAR` y `CUSTODIA` si se aprueba F8 | Configuración | D-12, D-21 |
| **1. Nueva Orden más simple** | REQ007.1, REQ007.2, REQ007.4, REQ002.1, REQ016 (con la corrección del error de WhatsApp) | Frontend; sin migración | D-6 a D-11 |
| **2. Buscador** | REQ013 (con REQ014) | Backend, frontend; migración opcional de índices | D-1 a D-5; conviene hacerlo junto con REQ007.1 o inmediatamente después |
| **3. Correcciones y trazabilidad** | REQ017: F1, F4, F5, F7, F9 (y F2, F6 si se aprueban); REQ020: vista global de movimientos y auditoría del catálogo con permiso de consulta | Backend, frontend; sin migración de estructura salvo F2 | D-14 a D-21 |
| **4. Garantías** | REQ015 y REQ007.3, según [`garantias-discovery.md`](garantias-discovery.md) | Rediseño funcional con migración y deprecación | Decisiones D-G del discovery de garantías |
| Después | F3 (cambio de cliente) si se aprueba; REQ008 y REQ009 cuando haya información | — | — |

**Entrega 1:** si REQ007.3 tiene que salir antes que REQ015, se cambian solo los **textos** sin tocar los datos ni la garantía (ver [`garantias-discovery.md`](garantias-discovery.md), sección «REQ007.3»). Si no, REQ007.3 va con la entrega 4.

---

## 6. Decisiones del PO

Las del modelo de garantías (D-G*) están numeradas en [`garantias-discovery.md`](garantias-discovery.md).

**Buscador (REQ013)**
1. **D-1.** Criterios de búsqueda: ¿DNI, nombre y apellido parcial, teléfono e IMEI en un solo campo? ¿También el número de serie?
2. **D-2.** Si el equipo elegido tiene una Orden abierta: ¿solo avisar o bloquear el alta? (Hoy no hay control en Cliente Externo.)
3. **D-3.** ¿Se muestra el email del cliente en los resultados?
4. **D-4.** Tope de resultados (propuesta: 20) y orden (el más reciente primero).
5. **D-5.** ¿«Buscar datos» por DNI desaparece y queda solo la ventana, o convive?

**Nueva Orden (REQ007.x, REQ002.1, REQ016)**
6. **D-6.** En el modo catálogo, ¿marca y modelo siguen en un buscador único, o se separa la marca?
7. **D-7.** ¿El número de serie vuelve a mostrarse en Cliente Externo? Hoy está oculto (UAT-011).
8. **D-8.** Sin la seña: ¿se mantiene el resumen con el total? ¿La Orden de Recepción muestra «Pagado» si después se registró un pago?
9. **D-9.** Modificar DEC-AJ-85 (3): el PIN se muestra sin «Ver» a los usuarios autorizados, en el contexto de la Orden. ¿Sin auditoría de lecturas, como hoy?
10. **D-10.** Texto del mensaje de WhatsApp (propuesta en 2.3).
11. **D-11.** ¿El WhatsApp del ingreso se registra como comunicación, con confirmación manual del envío, o solo se abre la conversación?

**Inventario (REQ018 a REQ020)**
12. **D-12.** REQ019: ¿Recepción crea categorías (de las tres Clases)? ¿Marcas? ¿Edita Productos después del alta (`INSUMO_EDITAR`, que incluye el cambio de Clase)? ¿Carga precios (`PRECIOS_GESTIONAR`, que incluye los de reparación)?
13. **D-13.** ¿Hace falta limitar las categorías a una Clase o separar la edición básica del cambio de Clase? (Requiere desarrollo.)
14. **D-14.** REQ020: ¿vista global de movimientos con filtros? ¿Coordinación ve la auditoría del catálogo sin poder editarlo?

**Edición (REQ017)**
15. **D-15.** F1: ¿hasta cuándo se corrigen la falla y los datos del ingreso (propuesta: hasta el inicio de la reparación) y quién?
16. **D-16.** F2: si el DNI corregido ya pertenece a otro cliente, ¿se rechaza, se cambia el cliente de la Orden o se fusionan?
17. **D-17.** F3: ¿se permite cambiar el cliente de la Orden? ¿En qué estados (propuesta: antes de cualquier pago o documento firmado) y con qué rol?
18. **D-18.** F4: ¿se corrigen la descripción y las observaciones de un trabajo? ¿Hasta cuándo?
19. **D-19.** F5: ¿sugerir o exigir una nueva versión de la Orden de Recepción tras una corrección? ¿Qué campos la disparan?
20. **D-20.** F6: ¿quitar sin dejar CANCELADO un trabajo cargado por error mientras la definición está abierta?
21. **D-21.** F8 y F9: ¿`GARANTIA_AJUSTAR` para Administración y `CUSTODIA` para Coordinación? ¿Mostrar «Corregido por» en cada bloque?

**Registro**
22. **D-22.** D6 (garantía y tiempo estimado en el alta): ¿se absorbe en REQ015 (la garantía) y en REQ004 (el plazo estimado)?
