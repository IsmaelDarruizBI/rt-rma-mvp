# Catálogo de productos v2 y VAL-41

Fuente de verdad técnica del catálogo de productos (Repuestos, Insumos y Herramientas), su importación y la depuración del catálogo heredado.

- **Decisiones funcionales:** DEC-AJ-51 a 56 en `business/decisions/decision-log-v1.4.yaml` (copia de `rt-rma-app`).
- **Rama:** `feat/catalogo-productos-v2`, sobre `feat/val39-val40` (`199b9ba`: VAL-38, VAL-39 con P-29 y VAL-40).
- **Estado:** en local, sin desplegar.

## 1. Estructura de datos

**Producto → Clase → Categoría.**

- **Producto:** el insumo de siempre (`rma.insumo`, código estable `INS-NNN`). Es un SKU real con su stock, lotes, costos y movimientos (DEC-AJ-14). No se creó otra tabla ni se migró historial.

Columnas nuevas en la migración `20261203000100_catalogo_productos.sql` (aditiva):

| Dónde | Qué | Regla |
|---|---|---|
| `insumo.clase` | `REPUESTO`, `INSUMO` o `HERRAMIENTA` | Obligatoria; lo existente queda `REPUESTO` |
| `categoria_insumo.clase` | La Clase de la categoría | Fija después del alta; una subcategoría tiene la de su categoría; el nombre es único dentro de la Clase |
| `insumo.categoria_id` | Categoría (o subcategoría) | De la misma Clase que el producto (lo exige la base) |
| `insumo.marca_equipo` | Marca del equipo | Solo Repuestos |
| `insumo_compatibilidad.estado` | `APROBADA` o `PENDIENTE` | Solo Repuestos (lo exige la base) |
| `insumo.heredado` | Catálogo anterior a la v2 | `true` en lo que existía al migrar; el backend no lo cambia |
| `detalle_pieza.causa` | `RECLASIFICACION` | Anulación de una pieza que dejó de ser Repuesto |

Los demás campos ya existían:

- la Marca fabricante (`fabricante_repuesto`, «Marcas»);
- las características (`insumo.variante`);
- la unidad;
- el estado activo/inactivo;
- el código del fabricante.

**Obligatoriedad:**

- La Categoría es obligatoria al dar de alta o editar desde Productos (`/api/admin/products`) y en la importación.
- La API anterior (`/api/admin/supplies`) sigue para compatibilidad. La pantalla ya no la usa para dar de alta.
- Los heredados sin categoría se marcan «Sin categoría» y se resuelven con VAL-41 o editándolos.

**Duplicados:** no se crean dos productos con la misma Clase, Categoría, Marca fabricante, nombre y características. La comparación es sin tildes, mayúsculas, signos ni espacios de más (`clave_de_producto`).

## 2. Reglas de stock

| Clase | Compras e ingresos | Reserva y descuento por Detalle | Insumos previstos / requisitos / pieza |
|---|---|---|---|
| Repuesto | Sí | Sí, con las reglas actuales del workflow (reserva al iniciar, consumo, liberación, devolución y desperdicio) | Sí |
| Insumo | Sí | No (los descuentos llegan después, en una funcionalidad propia) | No |
| Herramienta | Sí | No | No |

La base lo exige con `rma.exigir_repuesto()` en:

- compatibilidades;
- insumos previstos de un Tipo;
- requisitos por categoría;
- piezas elegidas;
- reservas.

DEVOLUCIÓN (vuelve al stock, mismo lote) y DESPERDICIO (sale del stock) siguen siendo distintos (DEC-MI-10).

Factibilidad, disponibilidad, override, sugerencias de compra y conciliación no cambian para los Repuestos.

## 3. Compatibilidades

- Solo los Repuestos tienen compatibilidad con equipos, y es distinta de la compatibilidad de un Tipo de Reparación (`compatibilidad_reparacion`, DEC-AJ-32).
- Se apoya en el único catálogo maestro `modelo_equipo`, con una relación muchos a muchos (`insumo_compatibilidad`).

**Para qué equipos sirve un Repuesto:**

- con modelos aprobados: solo esos;
- sin modelos y con marca del equipo: todos los modelos de esa marca;
- sin ninguno de los dos: universal.

Los modelos de un repuesto con marca tienen que ser de esa marca.

**Pendientes de aprobación:**

- se conservan, pero no se ofrecen como pieza;
- se aprueban editando el producto (pasan a la lista de aprobados), con auditoría.

**Compatibilidades compartidas** (`app/backend/app/datos/catalogo_productos/compatibilidades_compartidas.json`):

| Grupo | Estado |
|---|---|
| Módulo Motorola G60/G60S/G51/G40 Fusion | PENDIENTE |
| Módulo Samsung universal A13/A23/M13/M23/M33 y variantes | PENDIENTE |
| Cámara trasera iPhone 13 Pro/13 Pro Max | PENDIENTE |
| Repuestos compartidos iPhone 12 / iPhone 12 Pro | APROBADA |

## 4. Cambio de Clase (DEC-AJ-53)

Se permite aunque el producto tenga compras, movimientos o historial.

**Siempre:**

- conserva el ID, las compras y los movimientos;
- exige una Categoría de la Clase nueva;
- rigen las reglas de la Clase nueva desde ese momento;
- se audita (`cambio_configuracion`, entidad INSUMO): actor, fecha, valor anterior y valor nuevo.

**Si deja de ser Repuesto**, en la misma transacción:

1. **Una reserva activa bloquea** (decisión del 30/11/2026). Las reservas se crean al iniciar la ejecución, así que es un trabajo en ejecución. Se sustituye la pieza o se termina el trabajo, y se vuelve a intentar.
2. **La pieza elegida en un trabajo que no empezó se anula**, o se reemplaza por la única compatible, con causa `RECLASIFICACION` (vía `conciliar`). El trabajo vuelve a pedir su pieza antes de iniciar.
3. **Se quita de los insumos previstos de los Tipos**, con auditoría.
4. **Pierde la marca del equipo y las compatibilidades**, auditadas.

## 5. Pantallas y operaciones

**Configuración → Productos** (la sección y los permisos de «Insumos»):

- tabla con búsqueda y filtros por Clase, Categoría, Marca y Modelo;
- selección de fila y «Editar producto»;
- formulario con todos los datos y el aviso del cambio de Clase.

**Permisos:**

- consultar y dar de alta: `INSUMO_CONSULTAR` e `INSUMO_CREAR` (Recepción, Coordinación y Administración);
- editar y desactivar: `INSUMO_EDITAR` e `INSUMO_DESACTIVAR` (Administración);
- el precio: `PRECIOS_GESTIONAR`.

**Configuración → Categorías de productos:** la Clase se elige al dar de alta una categoría.

**API:**

| Método | Ruta | Para qué |
|---|---|---|
| GET | `/api/admin/products?clase=&categoria=&fabricante=&marca_equipo=&modelo=&q=&activos=` | La tabla, con sus filtros |
| POST | `/api/admin/products` | Alta |
| PUT | `/api/admin/products/{clave}` | Edición y cambio de Clase. Devuelve las Órdenes revisadas y los Tipos actualizados |

## 6. Importación del catálogo normalizado (DEC-AJ-55 y 57)

### 6.1 Tabla maestra

**Formato:** `app/backend/app/datos/catalogo_productos/plantilla_normalizada.csv`. Un producto por fila:

| Columna | Qué es |
|---|---|
| `sku_original` | SKU del inventario. Es el `codigo` del producto (la clave sigue siendo `INS-NNN`) y se compara primero por él |
| `nombre_original` | Nombre tal cual figura en el inventario. Si falta `nombre`, es el nombre del producto. `descripcion_original` se acepta como alternativa (formato anterior) |
| `clase` | REPUESTO, INSUMO o HERRAMIENTA. `SERVICIO` marca un servicio de reparación: **no se importa** |
| `categoria`, `subcategoria` | Categoría RMA de esa Clase. **No es la columna «Categoria» del PDF de inventario** |
| `nombre` | Nombre normalizado (opcional) |
| `marca_fabricante` | BEEWAN, JCID, FOXCONN…, independiente de la categoría |
| `caracteristicas` | Diferencias que distinguen productos (no fusionar) |
| `unidad` | Unidad de medida |
| `marca_equipo` | Solo Repuestos |
| `modelos`, `modelos_pendientes` | Separados por `;`, códigos `MOD-…` o «Marca Modelo Variante» |
| `estado_compatibilidad`, `observacion` | Como antes |
| `cantidad_inicial`, `fecha_inventario` | Saldo declarado en el inventario y su fecha (AAAA-MM-DD o DD/MM/AAAA). Se registra aparte (6.3) |
| `estado_validacion` | `VALIDADO` se importa; cualquier otro valor queda PENDIENTE_REVISION |

**Categorías base** (`categorias_base.json`, versionado): «Batería» y «Batería autoprogramable» son **dos categorías de Repuestos distintas**. Autoprogramable no es una característica. Reglas:

- la importación las crea si faltan;
- una fila de «Batería» cuyo nombre, nombre original o características dicen «autoprogramable» se rechaza por **mala clasificación**;
- la marca del fabricante no depende de la categoría.
- **Categoría heredada «Baterías»:** se unifica con «Batería». Si «Batería» no existe, la importación renombra «Baterías» (mismo ID: productos, subcategorías y requisitos siguen igual). Si existen las dos, no toca nada y la informa para unificarla a mano. Las filas que dicen «Baterías» van a «Batería».

**Decisiones de cada fila:**

| Decisión | Cuándo | ¿Se importa? |
|---|---|---|
| NUEVO | No existe | Sí |
| YA_EXISTE | Mismo SKU y misma identidad, o misma identidad sin SKU | Sí: suma compatibilidades nuevas |
| DUPLICADO | SKU repetido en el archivo, o la misma fila escrita de otra forma | No |
| POSIBLE_DUPLICADO | Misma Clase, Categoría, marca, nombre y características que otra fila o producto, **con otro SKU** | No: se revisa |
| PENDIENTE_REVISION | `estado_validacion` distinto de VALIDADO, o el SKU ya es de un producto con otra clasificación o nombre | No: se revisa |
| EXCLUIDO_SERVICIO | Clase SERVICIO | No: no es inventario físico |
| RECHAZADO | Falta un dato, Clase o categoría inválida, mala clasificación, cantidad o fecha inválida | Bloquea la importación |

**Nada se fusiona por coincidencias parciales de nombre:** el mismo nombre en otra Clase, Categoría o marca se lista en «nombres parecidos», solo para revisar.

**Datos de compra:** las columnas de compras (cantidad, precio, costo, fecha, proveedor, pedido) se ignoran y se informan.

### 6.2 Vista previa e importación

**Comandos** (desde `app/backend`, con `RMA_CARGA_DATABASE_URL` del entorno):

```
python -m scripts.catalogo_productos vista-previa --entorno <local> --archivo tabla_maestra.csv --informe vista.json
python -m scripts.catalogo_productos importar --entorno <local> --archivo tabla_maestra.csv \
    --usuario ADMIN-… --huella <de la vista previa> --autorizacion <referencia> [--respaldo <ref>]
```

**La vista previa** (solo lectura, con huella) informa:

- la decisión de cada fila, con motivo;
- las categorías y marcas a crear (las de filas importables y las base);
- los modelos no reconocidos del catálogo maestro (no se crean modelos);
- las compatibilidades pendientes y el grupo compartido que las marcó;
- las filas para revisar y los nombres parecidos;
- los datos de compra ignorados.

**Importar:**

- una transacción SERIALIZABLE que recalcula la huella;
- todo o nada: con filas RECHAZADAS no aplica nada (las que se revisan no bloquean, pero no se importan);
- usa las mismas funciones y auditoría que la pantalla;
- es idempotente: una fila YA_EXISTE solo suma compatibilidades nuevas.

**Solo bases locales:** un entorno remoto (UAT) se rechaza antes de conectarse. Habilitarlo es una decisión aparte.

### 6.3 Saldos iniciales

**El saldo de referencia es la cantidad inicial del inventario, sujeta a conciliación. Las compras históricas nunca se suman al stock.**

```
python -m scripts.catalogo_productos saldos --entorno <local> --archivo tabla_maestra.csv --informe saldos.json
python -m scripts.catalogo_productos registrar-saldos --entorno <local> --archivo tabla_maestra.csv \
    --usuario ADMIN-… --huella <de saldos> --autorizacion <referencia> --respaldo <copia previa>
```

| Acción | Cuándo | Qué se hace |
|---|---|---|
| REGISTRAR | El producto está cargado, sin stock ni movimientos | Un INGRESO auditado con la referencia `INV-INICIAL-<fecha>` |
| YA_REGISTRADO | Ya tiene ese INGRESO | Nada (idempotente; la base no deja repetir la referencia) |
| CONCILIAR | Tiene stock, movimientos o control por lote o serie | Nada: se informa declarado contra actual |
| SIN_PRODUCTO | El catálogo todavía no se importó | Nada |
| CERO | Cantidad declarada cero | Nada |

`registrar-saldos` corre en una transacción SERIALIZABLE, recalcula la huella y exige autorización y respaldo.

### 6.4 Conciliación con las compras y Excel para el negocio

```
python -m scripts.catalogo_productos conciliar --entorno <local> --archivo tabla_maestra.csv \
    --compras compras.csv --excel revision.xlsx
```

**Formato de compras:** `sku`, `descripcion`, `cantidad` (obligatorias), `fecha`, `proveedor`, `pedido`. El archivo del negocio se adapta a estas columnas sin reconstruir datos.

**El Excel** (solo lectura sobre la base) tiene un resumen y una hoja por lista:

- tabla maestra, con decisión y motivo;
- en ambos (SKU exacto), solo inventario y solo compras;
- posibles duplicados y nombres parecidos;
- modelos no reconocidos y compatibilidades pendientes;
- mal clasificados, rechazados y pendientes de revisión;
- servicios excluidos y sus compras.
- registros que requieren intervención manual (rechazados, pendientes de revisión, posibles duplicados y modelos no reconocidos);
- categorías a unificar («Baterías»).

El resumen incluye las cantidades y los motivos de rechazo agrupados.

Las cantidades compradas figuran como información y no suman stock.

### 6.5 Fuentes pendientes

- «Pedidos para sistema - Hoja 1.csv» (descripciones y compras históricas) e «INVENTARIO_30_11_2026.pdf» (saldo declarado al 30/11/2026) **no se recibieron**: no se reconstruyó ni se cargó nada.
- Al recibirlos: armar la tabla maestra y el archivo de compras normalizados, generar el Excel de conciliación y revisarlo con el negocio antes de cualquier carga.

### 6.6 Ruta anterior `/api/admin/supplies`

Aplica las mismas reglas que Productos: Clase y Categoría válidas, sin duplicados. La única excepción es mantener un producto heredado que nunca tuvo categoría (VAL-41 lo resuelve). Regresión: `test_la_ruta_anterior_no_crea_productos_incompletos`.

### 6.7 Archivo definitivo de la carga inicial (01/12/2026)

**Fuentes:** «INVENTARIO_30_11_2026.pdf» (saldo de referencia) y «Pedidos para sistema - Hoja 1.csv» (compras históricas, solo informativas). Los archivos, la tabla maestra y el Excel están fuera de los repositorios (`datos-catalogo/`): son datos del negocio y el repositorio es público.

**Decisiones del negocio aplicadas (01/12/2026):**

- dos categorías de Repuestos nuevas: «Flex de Power y Volumen» y «Flex de Parlante y Sensor»;
- «RMA 2025» es una referencia de origen, no el fabricante (como «INGRESO CHINA»): sin marca del fabricante; la referencia queda en el nombre original y en la observación;
- los productos con stock cero entran al catálogo, sin movimiento de saldo;
- las compatibilidades múltiples no aprobadas se cargan PENDIENTES; iPhone 12 / 12 Pro sigue aprobada;
- todo producto se edita después desde Configuración → Productos, con el mismo SKU, ID, stock e historial (ensayado: sección 14 de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md)).

**Resultado:** 313 filas del inventario: **279 productos listos** (272 Repuestos y 7 Insumos; 1985 unidades, 40 de ellos con stock cero), **15 pendientes de decisión** (105 unidades) y **19 servicios excluidos** (16 unidades). Totales verificados contra el PDF (313 filas, 2106 unidades) y el CSV (1025 filas, 467 compras, 3941 unidades, solo informativas). Ensayada en una base descartable como el UAT: importación, saldos y edición (sección 14 de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md)).

**Siguen sin decidir (no se importan; quedan PENDIENTE_REVISION):**

| Filas | Qué falta decidir |
|---|---|
| 2 pares | Posibles duplicados: dos «Camara Principal Iphone XR RMA 2025» (el SKU de uno sugiere iPhone X) y dos «Tornillos Inferiores iPhone-13» |
| 8 | Modelos fuera del catálogo maestro: iPhone 7 Plus (6), Galaxy A11 y Galaxy A26 (además, «MULTIMARCA» no es un fabricante) |
| 1 | «Flex de Power» sin modelo en el nombre (el SKU sugiere iPhone 11; no se deduce del SKU) |
| 2 | Marca a confirmar: «GOLD EDITION - MAXIMUS» y «INCELL» (es una tecnología) |

**Identificados para una carga posterior, sin pérdida de información:** las 15 filas (15 SKU distintos, 105 unidades) están completas en la tabla maestra (`REQUIERE_DECISION`: el importador las deja pendientes, nunca las descarta) y además en `pendientes_carga_posterior.csv`, junto al archivo definitivo. Decididas, se cambia su estado a `VALIDADO` y se vuelve a importar el mismo archivo: lo ya cargado queda igual (idempotente).

Un producto con modelos fuera del maestro no se importa: sin el modelo, la marca del equipo sola lo haría compatible con todos los equipos de esa marca.

## 7. VAL-41: depuración del catálogo heredado (DEC-AJ-56)

**No borra tablas ni el módulo de inventario, y nunca usa cascada.** Migración `20261203000200_val41_depuracion_productos.sql`; lógica en `app/backend/app/application/depuracion_productos.py`.

### 7.1 Primera etapa: inventario y plan (solo lectura)

```
python -m scripts.catalogo_productos inventario-heredado --entorno <local> --informe inventario.json
```

**Informa:**

- productos por Clase y origen;
- categorías actuales, con productos y requisitos;
- stock heredado;
- movimientos por tipo;
- compras y lotes;
- reservas activas;
- consumos por Detalle;
- insumos previstos en Tipos;
- piezas elegidas;
- conteos de control;
- integridad.

Incluye el diagnóstico de cada producto heredado (`rma.diagnosticar_producto_heredado`, que recorre todas las claves foráneas hacia el producto) y la huella.

| Clasificación | Qué es | Qué se hace |
|---|---|---|
| ELIMINABLE | Dato maestro sin historial | Se borra con su configuración propia (compatibilidades, insumos previstos) |
| CONSERVAR_INACTIVO | Tiene historial (movimientos, lotes, compras, consumos, piezas u otras referencias) | Queda inactivo y fuera de los insumos previstos; el historial se conserva |
| REQUIERE_TRATAMIENTO | Stock, reservas, pieza elegida sin consumir en una Orden abierta o compra pendiente | No se toca: se ajusta el stock, se sustituye la pieza, se recibe o cancela la compra |
| SIN_CAMBIOS / NO_HEREDADO / NO_EXISTE | Ya depurado, no heredado o inexistente | Nada |

**Qué no depura:**

- Categorías, marcas, modelos y Tipos. Las categorías heredadas pueden tener requisitos de Tipos: se desactivan a mano cuando el catálogo nuevo las reemplace.
- No se asume que las Órdenes del UAT (de prueba o no) se pueden eliminar. VAL-41 no las toca.

### 7.2 Segunda etapa: ensayo y ejecución controlada

```
python -m scripts.catalogo_productos depurar-heredado --entorno <local> --usuario ADMIN-… \
    --huella <del inventario> --autorizacion <referencia> --respaldo <copia previa>
```

**Exige:**

- **Respaldo previo:** la referencia, obligatoria.
- **Vista previa:** la huella del inventario.
- **Autorización explícita.**
- **Transacción:** una SERIALIZABLE que recalcula la huella.
- **Auditoría:** `cambio_configuracion` con la autorización y el respaldo.
- **Verificación:** `verificar_integridad()` vacía y conteos de control de las Órdenes iguales. Si no se cumplen, no queda nada.
- **Idempotencia:** repetida, no cambia nada.

**Ensayado** en una base descartable: `tests/postgres/test_val41_depuracion_postgres.py`. **No se ejecutó** en UAT, producción ni `rma_validacion`, y la herramienta rechaza los entornos remotos.

**Recuperación:**

- **Eliminados:** no tenían historial. Se recrean desde el respaldo previo o volviendo a importar el catálogo.
- **Conservados inactivos:** se reactivan desde Productos. Los insumos previstos quitados figuran en la auditoría (`previsto_en_tipos`).
- **Sin ejecutar:** nada se pierde. Antes de ejecutarlo en un entorno real hace falta un respaldo verificado de esa base.

## 8. Orden seguro de la carga inicial

Cada paso se autoriza por separado, en el entorno que corresponda. Hasta ahora solo se ensayó en bases locales y descartables.

1. **Inventario del catálogo heredado** (`inventario-heredado`, solo lectura). Revisar:
   - los productos con historial;
   - los productos con reservas;
   - las piezas elegidas en Órdenes activas.

   **No se modifican ni eliminan Órdenes para forzar la depuración:** lo que requiere tratamiento se resuelve con el flujo normal (ajuste de stock, sustitución de la pieza).
2. **Respaldo verificado** de la base ([`RESPALDOS.md`](RESPALDOS.md)).
3. **Depuración VAL-41** (`depurar-heredado`) con la huella del inventario, la autorización y el respaldo.
4. **Carga del catálogo normalizado** (`vista-previa` → revisión → `importar`), con la tabla maestra aprobada por el negocio.
5. **Saldos iniciales** (`saldos` → revisión → `registrar-saldos`): INGRESO auditados por producto.
6. **Conciliación final** (`conciliar` y `saldos`): sin filas REGISTRAR pendientes y las diferencias CONCILIAR explicadas.

## 9. Impacto sobre los flujos existentes

- **Órdenes, workflow, factibilidad, reservas, consumos, devoluciones, compras y lotes:** sin cambios para los Repuestos. Las suites existentes siguen en verde.
- **Productos con equipo de otra marca:** un Repuesto con marca del equipo y sin modelos solo se ofrece para equipos de esa marca. Antes, sin modelos era universal.
- **Comprobantes (VAL-40):** no cambian.
- **Integración:** la rama se apoya en `feat/val39-val40`. Ver [`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md) para el orden de publicación.
