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

## 6. Importación del catálogo normalizado (DEC-AJ-55)

**Formato:** `app/backend/app/datos/catalogo_productos/plantilla_normalizada.csv`. Columnas:

- `descripcion_original`
- `clase`
- `categoria` y `subcategoria`
- `nombre`
- `marca_fabricante`
- `caracteristicas`
- `unidad`
- `marca_equipo`
- `modelos` y `modelos_pendientes` (separados por `;`, códigos `MOD-…` o «Marca Modelo Variante»)
- `estado_compatibilidad`
- `observacion`

**Fuente pendiente:**

- La fuente del negocio («Pedidos para sistema - Hoja 1.csv») **no se recibió**: no se reconstruyó ni se cargó nada.
- Su normalización a este formato se revisa con el negocio.
- La herramienta no deduce categorías, marcas ni compatibilidades.
- Las columnas de compras (cantidad, precio, costo, fecha, proveedor, pedido) se ignoran y se informan: las compras históricas quedan separadas del producto maestro.

**Comandos** (desde `app/backend`, con `RMA_CARGA_DATABASE_URL` del entorno):

```
python -m scripts.catalogo_productos vista-previa --entorno <local> --archivo normalizado.csv --informe vista.json
python -m scripts.catalogo_productos importar --entorno <local> --archivo normalizado.csv \
    --usuario ADMIN-… --huella <de la vista previa> --autorizacion <referencia> [--respaldo <ref>]
```

**La vista previa** (solo lectura, con huella) informa:

- la decisión de cada fila: NUEVO, YA_EXISTE, DUPLICADO o RECHAZADO con motivo;
- las categorías y marcas a crear (solo las que usan filas aceptadas);
- los modelos no reconocidos del catálogo maestro (no se crean modelos);
- las compatibilidades pendientes y el grupo compartido que las marcó;
- los datos de compra ignorados.

**Importar:**

- una transacción SERIALIZABLE que recalcula la huella;
- todo o nada, y con filas rechazadas no aplica nada;
- usa las mismas funciones y auditoría que la pantalla;
- es idempotente: una fila YA_EXISTE solo suma compatibilidades nuevas.

**Solo bases locales:** un entorno remoto (UAT) se rechaza antes de conectarse. Habilitarlo es una decisión aparte.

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

## 8. Impacto sobre los flujos existentes

- **Órdenes, workflow, factibilidad, reservas, consumos, devoluciones, compras y lotes:** sin cambios para los Repuestos. Las suites existentes siguen en verde.
- **Productos con equipo de otra marca:** un Repuesto con marca del equipo y sin modelos solo se ofrece para equipos de esa marca. Antes, sin modelos era universal.
- **Comprobantes (VAL-40):** no cambian.
- **Integración:** la rama se apoya en `feat/val39-val40`. Ver [`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md) para el orden de publicación.
