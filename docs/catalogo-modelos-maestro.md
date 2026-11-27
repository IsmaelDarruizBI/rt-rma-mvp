# Catálogo maestro de modelos: diagnóstico e integración

Diagnóstico del 27/11/2026, en la rama `feat/ajustes-funcionales-uat`, con commits locales. No se implementaron cambios estructurales ni se ejecutaron cargas. Las bases solo se leyeron: `rma_validacion` no cambió, y no se tocaron UAT, producción ni Gestión RT. Las decisiones de la sección 7 esperan la revisión de este diagnóstico.

## 1. Cómo se relacionan hoy los modelos de RT y de RMA

| Pieza | Qué es | Identificador | Relación con el modelo técnico |
|---|---|---|---|
| `TipoProducto` de Ventas (Gestión RT) | Producto comercial: modelo + capacidad + color (`tp_modelo` «iPhone 12 Pro Max 128gb black») | `tp_id` | No hay vínculo guardado. El modelo técnico se deduce de `tp_number` («12», «Xs», «SE 2020») y `tp_promaxness` («Pro Max»; «Nada» es la estándar). Capacidad (`tp_gb`) y color (`tp_color`) no identifican el modelo |
| `rma.catalogo_producto` | Copia de solo lectura de `TipoProducto`, sincronizada (bloque C) | `tipo_producto_id` = `tp_id` | Guarda `marca`, `modelo` y `variante` deducidos, sin referencia a `modelo_equipo` |
| `rma.producto_rt` | Copia de solo lectura de los Productos de Gestión RT en reparación | `producto_id`; `tipo_producto_id` = `producto_tp` | Guarda el modelo como texto («iPhone 12 Pro Max»), sin referencia a `modelo_equipo` |
| **`rma.modelo_equipo`** (`ModeloEquipo`) | **Modelo técnico de RMA:** marca, modelo y variante, sin capacidad ni color | `MOD-NNNN`, estable, generado por la base | Es el catálogo técnico. Se generó una vez desde `TipoProducto` (`scripts/generar_modelos_equipo.py`: 36 iPhone) y desde entonces es de RMA; Administración lo edita, con auditoría |
| `rma.equipo` y la copia del equipo en `rma.orden` (`Equipo` de la Orden) | La unidad física de la Orden | `EQP-…` | `modelo_equipo_id` (`modelo_tecnico_id` en la API) → `MOD-…`, con una copia de marca, modelo y variante. Las Órdenes anteriores pueden tener solo el producto de Ventas (`orden.equipo_tipo_producto_id`) o solo texto |
| `rma.tipo_equipo` (DC12) | Tipo de equipo para el checklist (smartphone, tablet…), copia de Ventas | Código de Ventas | No es un modelo. Está inactivo por ABI-42 |
| Tipo + Variante (`tipo_reparacion`) y `compatibilidad_reparacion` | Reparaciones y su compatibilidad (DEC-AJ-31 y 32) | `TR-…` y `MOD-…` | La compatibilidad referencia `modelo_equipo`. Los archivos de carga nombran el modelo por marca, modelo y variante, y la carga lo resuelve al `MOD-…` existente |
| `insumo_compatibilidad` (DEC-AJ-14) | Modelos con los que sirve una pieza | `INS-…` y `MOD-…` | Referencia `modelo_equipo` |

Cómo llega el modelo a una Orden:

- **Cliente Externo:** se elige del catálogo técnico (`modelo_tecnico_id`) o se carga a mano (solo texto).
- **Equipos RT** (VAL-09): la Orden copia marca y modelo del Producto RT **como texto, sin `modelo_tecnico_id`**. Para la compatibilidad y el precio por modelo es un equipo «sin modelo identificado»: se ofrece por marca y el precio queda manual o pendiente.
- **Órdenes anteriores con `tipo_producto_id`:** igual, sin modelo técnico.

## 2. Catálogo maestro

**`rma.modelo_equipo` es el maestro.** Ya es el catálogo técnico propio de RMA, con IDs estables (`MOD-…`), sin capacidad ni color. Lo referencian las Órdenes, las compatibilidades de reparaciones y las de insumos. No hace falta otra entidad, y crearla sería un catálogo paralelo.

Los productos comerciales (`TipoProducto`, sus copias y los Productos RT) no son modelos. Se vinculan al maestro, no se copian a él. Por ejemplo, «iPhone 15 Pro 128 GB Black» y «iPhone 15 Pro 256 GB Blue» son dos `tp_id` con el mismo `MOD-…` (iPhone 15 Pro). Ese vínculo es lo que falta hoy (sección 7).

## 3. Conciliación de los 27 modelos Apple

Archivo: [`app/backend/app/datos/catalogo_reparaciones/conciliacion_modelos.csv`](../app/backend/app/datos/catalogo_reparaciones/conciliacion_modelos.csv). Se regenera, sin base de datos, con:

```powershell
cd app\backend
.venv\Scripts\python -m scripts.conciliar_modelos [--maestro export.json] [--tipo-producto export_tipo_producto.csv] [--salida conciliacion.csv]
```

Sin `--maestro` usa la carga inicial versionada del maestro (`app/datos/modelos_equipo.json`). Con `--maestro` acepta el estado de otro entorno, en el formato de ese archivo o en el de `GET /api/admin/device-models`. Con `--tipo-producto`, una exportación de `TipoProducto`. Columnas: fuente, identificador actual, denominación original, marca, nombre normalizado, modelo equivalente, acción (REUTILIZAR, CREAR o REVISAR) y motivo.

| Resultado | Cantidad |
|---|---|
| De los 27 Apple, ya existen | **27**: REUTILIZAR los `MOD-…` actuales |
| Faltan | **0** |
| Requieren revisión, de los 27 | **0** |
| Equivalencias no literales | 3: «iPhone XR» = MOD-0034 (Xr), «iPhone XS» = MOD-0035 (Xs) y «iPhone XS Max» = MOD-0036 (Xs Max). Las otras 24 tienen el mismo texto |
| Modelos del maestro fuera del catálogo inicial de reparaciones | **9 para revisar:** iPhone 8 (MOD-0001), 16e (MOD-0023), 17, 17e, 17 Air, 17 Pro y 17 Pro Max (MOD-0026 a 0030), SE 2020 y SE 2022 (MOD-0031 y 0032). Existen, pero no tienen compatibilidades: un equipo de esos modelos no ve las variantes Apple |
| Duplicados en el maestro | 0 |

Verificaciones del 27/11/2026, de solo lectura y con salida fuera del repositorio:

- **Maestro real de `rma_validacion`** (38 modelos): los 27 se reutilizan, sin duplicados. Quedan 11 para revisar, que son los 9 anteriores más los dos modelos ficticios de la validación.
- **Planilla de prueba de `TipoProducto`** (15 filas): los 12 iPhone comerciales se agrupan en 8 modelos técnicos, todos REUTILIZAR (por ejemplo, las dos filas de iPhone 12 Mini van a MOD-0007). El accesorio queda para revisar. Esa planilla no se versiona.

Las **405 compatibilidades Apple** se conservan con los IDs existentes. Los archivos nombran cada modelo por marca, modelo y variante, y la carga lo resuelve al `MOD-…` que ya existe. La vista previa contra `rma_validacion` dio 27 modelos existentes y 0 nuevos ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 10). No se regeneran con IDs nuevos.

## 4. Normalización y equivalencias

`scripts/conciliar_modelos.py` (`tokens_modelo`) no compara texto exacto:

- quita la marca y la serie (Apple, iPhone; Samsung, SAM, Galaxy; Motorola, Moto);
- ignora mayúsculas, acentos y la capacidad («256GB»);
- separa letras de números («15Pro» → «15 Pro») y trata «+» como «Plus» y «ProMax» como «Pro Max».

Así, `IPHONE 15 PRO`, `iPhone 15 Pro`, `Iphone 15Pro` y «iPhone 15» + «Pro» son el mismo modelo. Pero los tokens tienen que coincidir exactamente, así que distingue iPhone 15 de 15 Plus, 15 Pro de 15 Pro Max y Samsung A14 4G de A14 5G.

No fusiona solo lo dudoso, y lo marca REVISAR:

- una denominación menos específica que varios modelos («A14», cuando existen A14 4G y A14 5G);
- una con datos de más («iPhone 15 Pro Black Titanium» sugiere MOD-0020, sin asumirlo);
- dos modelos del maestro que normalizan igual.

Con otra marca nunca hay equivalencia. La denominación original y su fuente se conservan en cada fila. Las pruebas están en `tests/test_conciliar_modelos.py`.

Límite: los sinónimos que no comparten tokens («SE 2020» y «SE 2.ª generación») no se reconocen. Quedan CREAR o REVISAR para resolverlos a mano.

## 5. Carga incremental propuesta (sin ejecutar)

La carga del catálogo de reparaciones (`scripts/catalogo_reparaciones.py cargar`) ya cumple con lo pedido:

- reutiliza los modelos existentes por marca, modelo y variante;
- crea solo los que faltan;
- no modifica ni reactiva los existentes;
- es idempotente, con vista previa, todo o nada;
- informa conflictos.

Lo que le falta es **la misma clave de equivalencia de la sección 4**. Hoy compara sin mayúsculas ni espacios, pero no reconoce «iPhone 15Pro» como «iPhone 15» + «Pro». En un entorno donde alguien escribió un modelo de otra forma, crearía un duplicado. Hasta corregirlo, antes de cargar en un entorno nuevo hay que correr `conciliar_modelos --maestro <export de ese entorno>` y resolver lo que no sea REUTILIZAR.

## 6. Compatibilidades

La estructura Tipo + Variante + Modelo ya está vinculada al maestro: `compatibilidad_reparacion.modelo_equipo_id` → `modelo_equipo`. No requiere cambios. Las 405 se conservan con los `MOD-0002` a `MOD-0036` actuales. Las compatibilidades de insumos usan el mismo maestro. No se introdujeron precios, puntajes ni insumos.

## 7. Cambios necesarios (pendientes de aprobación)

| # | Cambio | Tipo | Para qué |
|---|---|---|---|
| C1 | Usar la clave de la sección 4 en la carga del catálogo, en el control de duplicados del alta y la edición de modelos (Configuración) y en la generación desde Ventas. Una equivalencia dudosa es un error de la vista previa, no un alta | Código, sin migración | Que nunca se cree un duplicado de un modelo existente |
| C2 | Tabla nueva de equivalencias de origen → maestro, aditiva: fuente (`VENTAS_TIPO_PRODUCTO`, `LISTADO_REPUESTOS`…), clave de origen (`tp_id`), denominación original, `MOD-…` o vacío, estado (PROPUESTA, APROBADA, AMBIGUA o RECHAZADA), motivo y auditoría | Migración aditiva | Vincular cada producto comercial a su modelo técnico sin copiarlo, conservando el origen |
| C3 | Proponer las equivalencias de `TipoProducto` en cada sincronización (regla `tp_number` + `tp_promaxness`, la misma que generó el maestro), aprobarlas en Administración y crear solo los modelos faltantes aprobados | Código, sin escribir en Gestión RT | Mantener el maestro al día con Ventas sin duplicar |
| C4 | Al crear una Orden desde Equipos RT (o desde un producto de Ventas), completar `modelo_tecnico_id` con la equivalencia aprobada, sin cambiar la copia de texto | Código | Que las Órdenes RT tengan compatibilidades y precio por modelo |
| C5 | Decidir si los 9 modelos fuera del catálogo inicial se agregan a las compatibilidades Apple (serían 135 más: 15 combinaciones × 9) | Decisión y datos | Que esos equipos vean las reparaciones |
| C6 | Multimarca: modelos normalizados del listado → `conciliar_modelos` → crear solo los faltantes, con el mismo mecanismo | Datos | Samsung, Motorola, Xiaomi y LG |

`generar_modelos_equipo.py` (herramienta de una vez) queda reemplazado por C3. La sincronización del catálogo de Ventas y de los Productos RT no cambia sus copias.

## 8. Plan de implementación y pruebas

1. **Hecho, sin cambios estructurales:** `conciliar_modelos` y el archivo de conciliación, con 7 pruebas unitarias.
2. **C1:**
   - unitarias de la clave en la carga y en Configuración;
   - PostgreSQL: un maestro con «iPhone 15Pro» no se duplica al cargar, y un equivalente ambiguo es un error de la vista previa sin escribir nada;
   - repetir la carga sigue sin cambios.
3. **C2 a C4:**
   - migración aditiva y su prueba de esquema;
   - PostgreSQL: dos productos de distinta capacidad y color proponen el mismo `MOD-…`; aprobar no crea duplicados; una Orden de Equipos RT con equivalencia aprobada recibe `modelo_tecnico_id`, sus trabajos compatibles y su precio;
   - las Órdenes y los Productos RT existentes no cambian;
   - permisos.
4. **C5 y C6:** datos validados con `validar`, `generar` y la vista previa, como en las iteraciones anteriores.

Ninguna etapa ejecuta E2E ni QA integral, y ninguna aplica cargas sin aprobación.

## 9. Riesgos

- **Órdenes históricas:** el Equipo guarda el `MOD-…` y una copia de marca, modelo y variante, que no se reescriben. Las anteriores con solo `tipo_producto_id` o solo texto (como las de Equipos RT) quedan «sin modelo identificado» aunque exista la equivalencia. Completarlas sería una corrección explícita por Orden, nunca automática.
- **Productos RT:** son datos reales en el UAT (P1-19). Las copias son de solo lectura y la equivalencia se guarda en RMA, sin escribir en Gestión RT. Si Ventas elimina o cambia un `tp_id`, la equivalencia conserva el histórico.
- **Compatibilidades existentes:** se resuelven por clave a los `MOD-…` actuales. El riesgo es un modelo escrito de otra forma en un entorno (C1). Un modelo inactivo se reutiliza sin reactivarlo.
- **Nueve modelos sin reparaciones** (16e, 17, SE, 8): sus equipos no ven las variantes Apple hasta decidir C5.
- **`TipoProducto` trae precios de reparación** (`tp_reparacion_pantalla`, `tp_reparacion_bateria`, `tp_reparacion_pin`, `tp_descuento_modulo`): RMA no los usa. Usarlos como precios por modelo requiere una decisión. No se toman sin aprobación.
- **Tipo de Equipo (DC12):** no es el modelo. Sigue pendiente de ABI-42, sin relación con este cambio.
