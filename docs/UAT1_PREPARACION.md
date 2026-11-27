# UAT 1: catálogo comercial RT → modelo técnico → reparaciones compatibles

Preparación del 28/11/2026, en la rama `feat/ajustes-funcionales-uat` de `rt-rma-mvp` (y `spec/ajustes-funcionales` de `rt-rma-app`), con commits locales.

- **No se desplegó** ni se tocaron UAT, producción ni Gestión RT.
- **No se aplicó la carga** del catálogo de reparaciones.
- **`rma_validacion` no cambió:** las vistas previas se hicieron con un backend temporal y la sincronización, en una base descartable.

**Respuesta:** **no estamos listos para desplegar UAT 1.** El código funciona en local y sus pruebas focalizadas pasan, pero faltan seis cosas (sección 10):

1. tu aprobación de dos planes;
2. aplicar y probar la carga en local;
3. una forma autorizada de cargar el catálogo en el UAT;
4. adaptar el E2E de Recepción a la intake nueva;
5. la validación manual en un navegador;
6. integrar la rama.

## 1. Entorno local

| Punto | Estado | Detalle |
|---|---|---|
| Migraciones en `rma_validacion` | LISTO | 85 de 85 tablas esperadas, incluidas `20261127000100` y `20261128000100`; sin tablas de más |
| Base seleccionada | LISTO | `rma_validacion` en `127.0.0.1:54329`: 10 Órdenes, 9 tipos anteriores, 38 modelos y 0 Tipos de nivel 1. Conteos de control iguales antes y después de cada verificación |
| Backend con el código actual | PENDIENTE | El de `127.0.0.1:8000` se inició antes de las últimas etapas y no tiene las rutas nuevas (`/api/admin/repair-catalog`, `/api/admin/model-equivalences`). Hay que reiniciarlo ([`VALIDACION_LOCAL.md`](VALIDACION_LOCAL.md), sección 2.4). Las verificaciones de este documento usaron un backend temporal en el puerto 8001, ya apagado |
| Frontend actualizado | LISTO | Vite en modo desarrollo en `5173`: sirve el código actual |
| Sincronización de Ventas y Productos RT | PENDIENTE | En local no hay origen configurado (`RMA_CATALOGO_ORIGEN` y `RMA_PRODUCTOS_RT_ORIGEN` en `ninguno`). Para probarla hay que levantar el backend con origen `archivo` (sección 5) |
| Scripts de carga | LISTO | `scripts.catalogo_reparaciones` (con `--vinculos`, sección 2) y `scripts.conciliar_modelos` corresponden al código actual |
| Datos de validación local | PENDIENTE | `supabase/scripts/validacion_local/cargar_datos_validacion.py` todavía envía `trabajo_inicial` en Cliente Externo, que se rechaza desde VAL-21. No afecta la base actual (no se recrea), pero sí una recreación futura |

## 2. Tipos de reparación anteriores

**Ajuste mínimo implementado (DEC-AJ-38, propuesta pendiente de registrar en `rt-rma-app` una vez aprobada):**

- **Por qué hacía falta:** la carga ya no obliga a crear un Tipo + Variante nuevo, lo que habría duplicado «Cambio de batería» y «Cambio de módulo».
- **Cómo funciona:** acepta una lista explícita de vínculos, propia de cada entorno (`--vinculos ARCHIVO.json`).
  - Un Tipo existente se clasifica como la combinación y conserva código, nombre, precios por modelo, puntaje, garantías, insumos, Mesas e historial.
  - Las compatibilidades de la combinación se le asignan a ese Tipo.
- **Sin el archivo,** la carga es igual que antes.
- **Validaciones:**
  - el Tipo existe;
  - no está clasificado;
  - no es «Otros»;
  - se vincula una sola vez y a una combinación del catálogo sin Tipo propio.
- **Vista previa:** lista lo que conserva cada Tipo y quién lo referencia.

El nombre no cambia a propósito: las versiones de trabajos anteriores a DEC-AJ-12 se muestran con el nombre del catálogo.

Plan para `rma_validacion` ([`vinculos/rma_validacion.json`](../app/backend/app/datos/catalogo_reparaciones/vinculos/rma_validacion.json)), **pendiente de aprobación**:

| Tipo | Propuesta | Vista previa (27/11, sin cambios en la base) | Estado |
|---|---|---|---|
| TR-003 Cambio de batería | Vincular a CR-001 · Apple | Conserva 35 precios por modelo, puntaje 10, garantías 90/30, 1 insumo previsto, 1 requisito y EST-001. Lo referencian 5 versiones de trabajos y 1 pieza elegida | PENDIENTE de aprobación |
| TR-004 Cambio de módulo | Vincular a CR-002 · Apple | 35 precios, puntaje 15, 90/30, 1 insumo, 1 requisito, EST-001; 1 versión de trabajo y 1 pieza | PENDIENTE de aprobación |
| TR-005 Cambio de flex de carga | Posible CR-008 Pin de carga · Apple | Sin uso. No se vincula hasta confirmarlo | PENDIENTE (negocio) |
| TR-006 Cambio de cámara trasera | Posible CR-004 Cámara principal · Apple | Sin uso. No se vincula | PENDIENTE (negocio) |
| TR-008 Limpieza y mantenimiento | CR-006 o CR-007 | Uno anterior para dos nuevos | PENDIENTE (negocio) |
| TR-001 Cambio bateria iPhone 14 | Mantener | Precio único y 5 Órdenes. Duplica en parte a CR-001 · Apple: desactivarlo cuando esa combinación tenga precio para el iPhone 14 | PENDIENTE (decisión) |
| TR-002 Placa iPhone 14 y TR-007 Diagnóstico | Mantener sin clasificar | — | LISTO |

Efectos de vincular TR-003 y TR-004:

- **Órdenes registradas:** no cambian; sus trabajos siguen referenciando el mismo Tipo.
- **Trabajos nuevos:** se ofrecen solo para los 27 modelos compatibles. Las 10 Órdenes de `rma_validacion` con TR-003 o TR-004 son de iPhone 12, 13, 14, 15 y 15 Pro, todos compatibles, así que ninguna queda bloqueada.
- **Precios de modelos fuera de los 27:** TR-003 y TR-004 tienen 8 (iPhone 8, 16e, 17, SE). Quedan guardados pero no se usan.

Probado en PostgreSQL (`tests/postgres/test_catalogo_reparaciones_postgres.py`):

- el Tipo reutilizado conserva nombre, precios y puntaje y no se crea otro;
- el trabajo registrado no cambia;
- repetir la carga no hace nada;
- un vínculo inválido no aplica nada.

**En el UAT los códigos y la configuración son otros:** hay que hacer su inventario (solo lectura) y preparar su archivo de vínculos antes de cargar.

## 3. Compatibilidades Apple

| | Cantidad |
|---|---|
| Originales (15 combinaciones Apple o Apple-express × 27 modelos) | 405 |
| Excepciones propuestas | 26 |
| Resultantes | **379** |

| Exclusión | Modelos | Criterio |
|---|---|---|
| CR-014 Botón home · Apple | Los 26 modelos del catálogo inicial del iPhone X en adelante (X, XR, XS, XS Max, 11 a 16 en todas sus variantes) | No tienen botón home físico: lo reemplazó Face ID. De los 27, solo el iPhone 8 Plus lo tiene y es la única compatibilidad que queda |

Las exclusiones están en `compatibilidades.csv` como `incluir=no`. `generar` las conserva y `validar` las cuenta (26 excluidas). No se borra nada: con el catálogo cargado, también se pueden reincluir desde Configuración.

Revisadas y **sin excluir**, porque el componente existe en los 27:

- tapa trasera (vidrio trasero desde el iPhone 8);
- cámaras;
- limpiezas;
- pin de carga (Lightning o USB-C);
- parlante auricular;
- vidrio de cámara;
- flex power y flex de volumen.

**Flex proximidad:** del iPhone X en adelante, el sensor de proximidad forma parte del conjunto frontal (Face ID). Queda incluido, pero conviene que el Taller confirme si se ofrece como trabajo aparte (PENDIENTE de negocio).

No se agregaron iPhone 8, 16e, 17 ni SE (C5).

## 4. Carga del catálogo Apple

`validar` con los vínculos: 0 errores, 0 advertencias y 5 pendientes Multimarca.

| Revisión | Resultado |
|---|---|
| Tipos | 15 |
| Combinaciones Tipo + Variante | 18: 14 Apple, 1 Apple-express (Cambio de batería) y 3 Multimarca |
| Modelos | Los 27 Apple, ya existentes en el maestro (`conciliacion_modelos.csv`: 27 REUTILIZAR) |
| Compatibilidades | 379, sin duplicados |
| Precios, puntajes, insumos | Ninguno inventado |

La combinación nueva nace con precio pendiente y puntaje 0. Los vinculados conservan lo suyo.

**Vista previa contra `rma_validacion`** (27/11/2026, con vínculos):

| Qué | Resultado |
|---|---|
| Variantes nuevas | 3 |
| Tipos nuevos | 15 |
| Tipos + Variante nuevos | 16 |
| Tipos reutilizados | 2 (TR-003 y TR-004) |
| Modelos existentes | 27 |
| Compatibilidades nuevas | 379 |
| Errores y advertencias | 0 |
| Conteos de la base | Iguales antes y después |

**No se ejecutó `cargar --aplicar`.** Queda PENDIENTE de la aprobación de la sección 2.

## 5. Equivalencias de los productos RT

En local no hay origen de sincronización configurado, y los datos reales de Ventas están en el UAT. Por eso el número real (unos 1500) **solo puede salir de la primera sincronización en el UAT**.

Procedimiento seguro usado en local:

1. una base **descartable** creada desde las migraciones (nunca `rma_validacion`);
2. la planilla de prueba de `Documentos\rt-rma-planilla-prueba` como origen `archivo`;
3. sincronización de Ventas (IPHONE USADOS y NUEVOS) y de Productos RT;
4. informe solo de cantidades y muestras, sin IMEI;
5. la base se borró al terminar.

| Concepto | Resultado |
|---|---|
| Productos procesados | 12 |
| Vinculadas automáticamente | 12 |
| Pendientes, ambiguas, descartadas | 0, 0, 0 |
| Modelos técnicos usados | 8 |
| Repetir la propuesta | 0 nuevas y 0 actualizadas (idempotente) |

Muestras por modelo:

- **MOD-0006 iPhone 12** ← «iPhone 12 128gb black» (dos productos) y «iPhone 12 64gb blue»;
- **MOD-0007 iPhone 12 Mini** ← «… 128gb black» y «… 128gb cualquier_color»;
- **MOD-0009 iPhone 12 Pro Max** ← dos productos;
- **MOD-0002** 8 Plus, **MOD-0003** 11, **MOD-0025** 16 Pro Max, **MOD-0031** SE 2020 y **MOD-0036** Xs Max, uno cada uno.

**Inconsistencia a tener en cuenta:** el SE 2020 (MOD-0031) se identifica bien, pero no está entre los 27 del catálogo: no ofrecerá reparaciones Apple. No conviene usarlo en el escenario B.

**En el UAT** (después de desplegar y con autorización), la primera sincronización del catálogo de Ventas y de Productos RT propone las equivalencias. Después:

- revisar las cantidades por estado en Configuración › Modelos de equipo;
- revisar todas las AMBIGUA y PENDIENTE;
- tomar muestras de las aprobadas por cada uno de los 27 modelos;
- en particular, revisar los productos RT que se usen en el escenario B.

## 6. Escenarios de UAT 1

Para ejecutar en el navegador después del despliegue. En local se pueden ensayar con el backend reiniciado y la carga aplicada.

### Preparación (Administración)

- [ ] Carga del catálogo aplicada en el entorno, con su vista previa revisada.
- [ ] Equivalencias revisadas: sin AMBIGUA ni PENDIENTE en los productos elegidos.
- [ ] Precio para el modelo del escenario A, o un usuario con el permiso de precio manual (Coordinación o Administración).
- [ ] Mesa habilitada para la combinación elegida (en `rma_validacion`, TR-003 vinculado ya está en EST-001; una combinación nueva hay que habilitarla en Configuración › Tipos de reparación › Mesas).

### A. Cliente Externo (Recepción, después Técnico)

- [ ] Nueva orden: cliente ficticio y equipo **iPhone 15 (MOD-0018)** elegido del catálogo técnico.
- [ ] Se abre la Orden en «Requiere agregar trabajos», con el modelo técnico iPhone 15.
- [ ] «+ Trabajo» muestra solo lo compatible, agrupado por Tipo con sus variantes. Cambio de batería ofrece Apple y Apple-express; no hay variantes Multimarca.
- [ ] Elegir **Cambio de batería · Apple**. Con precio cargado, se toma el del modelo. Sin precio, se ve «Sin precio para este modelo» y un usuario con permiso define el precio manual con motivo.
- [ ] «Finalizar la definición» emite el comprobante de ingreso y deja la Orden en cola. Con el precio pendiente, debe rechazarse y avisarlo.
- [ ] Técnico: la Orden aparece en el Taller y se puede tomar.

### B. Equipo RT (Recepción)

- [ ] En Equipos RT, elegir un producto de un iPhone 12, 13, 14 o 15 cuya ficha muestre «Modelo técnico (RMA): MOD-…».
- [ ] «+ Crear Orden de Reparación»: la Orden queda con ese `MOD-…`, sin pedir el modelo.
- [ ] «+ Trabajo»: solo lo compatible; ninguna variante Multimarca.
- [ ] Agregar un trabajo y continuar (RT Interno no pide autorización del cliente).

### C. Apple-express (Recepción)

- [ ] Orden de un modelo compatible (por ejemplo, iPhone 13).
- [ ] En «+ Trabajo», Cambio de batería ofrece **Apple** y **Apple-express**.
- [ ] Agregar los dos: son dos trabajos distintos, con nombre, código y precio propios.

### D. Modelo sin equivalencia (Recepción y Administración)

- [ ] Un producto RT con equivalencia AMBIGUA o PENDIENTE (o, en Cliente Externo, un equipo cargado a mano): la ficha dice «Sin identificar» con el motivo.
- [ ] La Orden se crea con el modelo como texto, sin un `MOD-…` asignado.
- [ ] «+ Trabajo» avisa que el modelo no está identificado. Ofrece por marca y el precio queda manual o pendiente. Multimarca sigue sin ofrecerse para un iPhone.
- [ ] Administración aprueba la equivalencia: la Orden ya creada no cambia; una nueva sí toma el modelo.

### E. Integridad histórica (Administración)

- [ ] Una Orden anterior (en `rma_validacion`, por ejemplo OR-000010, en reparación, con TR-001 y TR-003) muestra los mismos Tipos, precios, versiones y estado que antes de la carga.
- [ ] Sus comprobantes y su historial no cambiaron.
- [ ] Con TR-003 vinculado, el trabajo registrado sigue con el mismo código y nombre.

## 7. Pruebas técnicas (28/11/2026)

| Pruebas | Resultado |
|---|---|
| Backend focalizado: catálogo, conciliación, equivalencias, precio por modelo, importación, modelos, permisos, consultas, transacciones, alta sin trabajos y UX de Recepción | 378 de 378 |
| PostgreSQL: catálogo (con vínculos), equivalencias, Equipos RT, Productos RT, precio por modelo, importación, esquema, Órdenes y cierre UX | 137 de 137 |
| Frontend | 373 de 373, typecheck y build correctos |
| `ruff check .` y `validate:all` | En verde |
| Sin ejecutar | E2E, QA integral y la pasada en un navegador |

## 8. Despliegue en el UAT (preparado, sin ejecutar)

**Código.** El UAT tiene `0b63047` (`mvp-v2`, 20/11/2026), ancestro de la rama.

- **`rt-rma-mvp`:** 102 commits fuera de `origin/mvp-v2`. La rama tiene 40 commits locales sin publicar en `origin/feat/ajustes-funcionales-uat`. Son los ajustes funcionales del feedback de UAT (iteraciones 1 a 3), VAL-12 a VAL-21, el catálogo de reparaciones y el catálogo maestro de modelos ([`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md), sección B).
- **`rt-rma-app`:** 7 commits locales en `spec/ajustes-funcionales`.

**Migraciones pendientes en el UAT** (16, aditivas, en este orden):

1. `20261123000100_checkin_en_entrega`
2. `20261123000200_ingreso_trabajo_verificacion_imei`
3. `20261123000300_comprobantes_empresa_terminos`
4. `20261124000100_ajuste_comercial_reversion`
5. `20261124000200_stock_minimo`
6. `20261124000300_precio_por_modelo`
7. `20261124000400_importacion_precios`
8. `20261124000500_clasificacion_insumos`
9. `20261124000600_requisitos_pieza`
10. `20261124000700_trabajo_recepcion`
11. `20261124000800_identificador_provisional`
12. `20261124000900_orden_producto_rt`
13. `20261124001000_catalogos_administrables`
14. `20261125000100_autorizacion_trabajo_recepcion`
15. `20261127000100_catalogo_reparaciones`
16. `20261128000100_equivalencia_modelo`

Antes de aplicarlas, el preflight confirma en el UAT que tiene las 42 anteriores y su conteo de tablas. No se asume que coincide con `rma_validacion`.

**Orden de ejecución.** Sigue el patrón de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 7:

1. Integración: `rt-rma-app` publicado; `feat/ajustes-funcionales-uat` integrada en `mvp-v2` con el CI en verde.
2. Ensayo local completo de las 16 migraciones sobre una restauración del respaldo del UAT, como en los ensayos anteriores.
3. Preflight de solo lectura en el UAT: migraciones, tablas, tipos de reparación, modelos y copias.
4. Respaldo: `gcloud run jobs execute rt-rma-respaldo-db … --wait`, anotando la copia `uat/<marca>` ([`RESPALDOS.md`](RESPALDOS.md)).
5. Las 16 migraciones, en orden.
6. Backend sin tráfico, frontend sin publicar y publicación coordinada.
7. Sincronizaciones de Ventas y Productos RT, que proponen las equivalencias.
8. Inventario de los tipos del UAT y archivo de vínculos del UAT.
9. Carga del catálogo: vista previa y aplicación.
10. Pruebas posteriores.

**Cargas de datos:**

- **Catálogo de reparaciones:** 15 Tipos, 18 combinaciones, 379 compatibilidades y los vínculos del UAT.
- **Equivalencias:** salen de la sincronización.
- **No se cargan** precios, puntajes ni insumos.

**Verificaciones posteriores:**

- conteos de tablas y migraciones;
- `verificar_integridad()` vacío;
- Órdenes previas intactas;
- conteo de equivalencias por estado;
- la vista previa repetida responde «Sin cambios»;
- escenarios A a E;
- las suites E2E vigentes, con limpieza selectiva;
- `verificar_escalado_uat.py`.

**Vuelta atrás:**

- Revisión anterior de Cloud Run (`00042-suw`) y del deployment de Vercel (`dpl_5deKVVEvDFx1Ez5qG819BDYYTMgK`), juntos.
- Las migraciones son aditivas y el código anterior no lee las tablas nuevas, así que se pueden dejar.
- Si se quieren quitar los datos cargados: las clases, compatibilidades y equivalencias no se borran, pero el código anterior las ignora. Una restauración completa solo hace falta si se dañan datos, y se hace desde el respaldo del paso 4.

## 9. Riesgos y bloqueantes

| Punto | Clasificación | Qué falta y acción mínima |
|---|---|---|
| Aprobar el plan de los tipos anteriores (sección 2) y la exclusión de Botón home (sección 3) | BLOQUEANTE | Tu aprobación (y la confirmación de TR-005, TR-006 y TR-008). Sin ella no se aplica la carga |
| Carga aplicada y probada en local | BLOQUEANTE | Con la aprobación: reiniciar el backend local, `cargar --vinculos … --aplicar` en `rma_validacion` y ensayar los escenarios A a E en el navegador |
| Cargar el catálogo en el UAT | BLOQUEANTE | El script se niega a todo backend que no sea local (DEC-AJ-33) y no envía la sesión que exige el UAT. Acción mínima: decidir si se autoriza un modo UAT del script (URL permitida explícita, token de una cuenta de Administración y vista previa obligatoria) o la carga desde un backend local apuntado al UAT con autorización |
| E2E de UX de Recepción (`probar_ux_recepcion.py`, 47 controles) | BLOQUEANTE | Envía `trabajo_inicial` en Cliente Externo y prueba el trabajo inicial del alta (DEC-UX-04), que DEC-AJ-30 reemplazó. Fallará en el despliegue. Acción mínima: adaptarlo al alta sin trabajos (crear, después «+ Trabajo») y correr las suites E2E contra un backend local antes de desplegar |
| Validación manual de los ajustes funcionales (bloques, iteración 3, VAL-12 a VAL-21) | PENDIENTE | Sigue sin hacerse ([`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), secciones 12 a 16). UAT 1 depende del flujo de ingreso nuevo |
| Integración y CI | PENDIENTE | Push de las dos ramas y su integración en `mvp-v2`, con el CI en verde, con tu autorización |
| Precios | PENDIENTE | Las combinaciones nuevas nacen sin precio: el escenario A necesita el precio manual autorizado o cargar el precio del modelo elegido |
| Equivalencias en el UAT | PENDIENTE | Unas 1500 por revisar después de la primera sincronización. Las ambiguas y pendientes no se resuelven solas |
| Datos reales de Productos RT en el UAT | PENDIENTE | Siguen las reglas de P1-19 (copia con IMEI, sin passcode) |
| Modelos fuera del catálogo (8, 16e, 17, SE) | PENDIENTE | Se identifican pero no ofrecen reparaciones Apple (C5). Elegir productos de otros modelos para UAT 1 |
| Flex proximidad del iPhone X en adelante | PENDIENTE (negocio) | Confirmar si se ofrece como trabajo aparte |

## 10. Habilitación

- [x] Esquema local completo, con las migraciones aplicadas.
- [x] Catálogo validado: 15 Tipos, 18 combinaciones y 379 compatibilidades, sin duplicados ni valores inventados.
- [x] Reutilización de TR-003 y TR-004 implementada y probada, en vista previa.
- [x] Equivalencias automáticas probadas (12 de 12 con la planilla de prueba, idempotentes).
- [x] Pruebas focalizadas, typecheck, build, lint y `validate:all` en verde.
- [ ] Planes de las secciones 2 y 3 aprobados. **BLOQUEANTE**
- [ ] Carga aplicada en `rma_validacion` y escenarios A a E ensayados en el navegador. **BLOQUEANTE**
- [ ] Modo autorizado de carga en el UAT, con autenticación. **BLOQUEANTE**
- [ ] E2E de UX adaptado y suites E2E en verde contra el código nuevo. **BLOQUEANTE**
- [ ] Validación manual pendiente de las iteraciones anteriores. PENDIENTE
- [ ] Ramas publicadas e integradas, con el CI en verde. PENDIENTE (autorización)
- [ ] Ensayo del despliegue (16 migraciones) sobre una restauración del UAT. PENDIENTE
- [ ] Inventario de tipos y archivo de vínculos del UAT. PENDIENTE
