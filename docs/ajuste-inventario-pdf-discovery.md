# Conciliación de inventario con el PDF del recuento

**Qué es este documento:** la fuente de verdad técnica de «Inventario → Conciliar con recuento (PDF)». Reúne el diseño, el modelo de datos, los escenarios, el plan de implementación y el avance.

**Estado (02/12/2026):**

- **Diseño:** aprobado por el responsable de producto (DEC-AJ-67), con ABI-57 a 61 cerradas.
- **Etapas 1 (lector) y 2 (motor y vista previa):** implementadas en local, sin commit (§16).
- **Etapas 3 a 5:** sin autorizar.
- **Sin cambios externos:** la migración se aplicó solo a bases locales descartables. No se tocaron el UAT, producción ni recursos en la nube.

**Decisiones:**

- **Dónde están:** DEC-AJ-59 a 67, en `rt-rma-app`, rama local `spec/conciliacion-inventario`, sin commit. ABI-57 a 61 quedaron cerradas por DEC-AJ-67.
- **Numeración:** el responsable de producto aprobó las ocho primeras como DEC-AJ-01 a 08. Esos números ya estaban usados, así que se registraron como DEC-AJ-59 a 66, en el mismo orden (§2).

**Rama:** `feat/conciliacion-inventario`, sobre `feat/p37-matriz-precios` (`05f49f3`), sin commit (§14).

---

## 1. Resumen ejecutivo

**La conciliación es una fotografía completa del inventario, no un ajuste seleccionable:**

- se concilian todos los productos gestionados;
- un producto ausente del PDF cuenta **cero** al corte;
- se confirma una sola vez y se aplica todo o nada;
- cualquier excepción bloqueante impide aplicar.

**Qué se conserva:** el PDF original, un snapshot completo por producto e indicadores de exactitud.

**Qué se reutiliza:** el motor usa el ajuste de stock y el libro de movimientos existentes. No hay una segunda lógica de ajuste.

**Qué es nuevo:**

- un lector del PDF, separado del motor de conciliación;
- el motor, con su plan;
- cuatro tablas;
- el archivo, en el bucket privado existente;
- el permiso `INVENTARIO_CONCILIAR`;
- la pantalla.

**El lector está verificado con el PDF real, en local:**

- 313 filas, 2106 unidades y 313 SKU distintos;
- 10 de 10 páginas y la fecha de generación;
- SKU, nombres, categorías, cantidades y orden idénticos a la tabla maestra de la carga inicial (§16).

**Riesgos funcionales y operativos que quedan:**

- **Las 15 filas pendientes de la carga inicial bloquean** cualquier conciliación real con este formato: no tienen producto y no son servicios (§13, R-1).
- **No hay costos confiables:** la conciliación funciona sin valorizar (§6).

---

## 2. Decisiones funcionales

| Registrada | Aprobada como | Tema | Resumen |
|---|---|---|---|
| DEC-AJ-59 | DEC-AJ-01 | Origen del recuento | El PDF es un recuento físico cargado en el sistema anterior. La fecha del PDF es la inicial del corte y se corrige con justificación. Se respetan los movimientos posteriores. El lector va separado del motor, para que a futuro se pueda contar en RMA |
| DEC-AJ-60 | DEC-AJ-02 | Condiciones del recuento | Operación detenida. Incluye las piezas reservadas sin consumir. Se compara contra el **físico**. No toca reservas. Sin bloqueo operativo en la aplicación |
| DEC-AJ-61 | DEC-AJ-03 | Permiso | `INVENTARIO_CONCILIAR`, configurable e independiente del ajuste manual |
| DEC-AJ-62 | DEC-AJ-04 | Conciliación completa | Todo el inventario gestionado. Ausente = 0. Sin selección ni aplicación parcial. Una confirmación, todo o nada |
| DEC-AJ-63 | DEC-AJ-05 | Excepciones | Solo se excluyen los servicios, con un registro persistente y auditado. Todo lo demás bloquea. Sin altas automáticas ni vínculos por nombre |
| DEC-AJ-64 | DEC-AJ-06 | Indicadores | Exactitud con fórmula y denominador explícitos. Filtros y orden. Sin umbrales ni dashboards |
| DEC-AJ-65 | DEC-AJ-07 | Formato | Solo el PDF analizado. Sin CSV ni XLSX. Pruebas con PDF sintéticos |
| DEC-AJ-66 | DEC-AJ-08 | Archivo, snapshot y valorización | PDF en almacenamiento privado. Snapshot completo. Valorización solo con costos confiables |
| DEC-AJ-67 | Aprobación del 01/12/2026 | Cierre de ABI-57 a 61 y salvaguardas | Universo, valorización postergada, `CONC-0000`, bucket existente y roles iniciales aprobados. Confirmación de recuento completo y visibilidad de las ausencias (§4.7). Los 15 SKU pendientes bloquean una conciliación real. Solo etapas 1 y 2 autorizadas |

**Qué se cambió en `rt-rma-app`** (rama local `spec/conciliacion-inventario`, sin commit):

- **Registro de decisiones** (`business/decisions/decision-log-v1.4.yaml`):
  - DEC-AJ-59 a 67, como CONFIRMADA y NO_IMPLEMENTADO;
  - ABI-57 a 61, como CERRADO por DEC-AJ-67.
- **BR-REP-049:** un párrafo de conciliación de inventario, con las precisiones de DEC-AJ-67. Su «Fuera de alcance: inventarios físicos periódicos» queda anotado como modificado.
- **FEAT-REP-003:** su alcance incluye la conciliación.
- **Matriz de trazabilidad:** regenerada.

`npm run validate:v1.4` da verde. Lo que se propone y no se aplicó en la especificación está en §11.5.

---

## 3. Diferencias con el discovery original

| Tema | Discovery original | Consolidado |
|---|---|---|
| Alcance | Ajustes seleccionables, aplicación parcial | Conciliación completa, una confirmación, todo o nada |
| Producto ausente | `NO_INFORMADO`, sin ajuste | **Cuenta cero al corte**, respetando los movimientos posteriores |
| SKU desconocido | Vincular a mano o ignorar | **Bloquea.** Se resuelve dando de alta el producto con ese SKU en Productos, o en el registro de exclusiones si es un servicio |
| Exclusiones | Decisión por línea, recordada | Registro persistente y auditado de SKU de servicios |
| Líneas bloqueadas | Se excluían y el resto se aplicaba | Cualquier excepción bloquea toda la conciliación |
| Umbral de diferencias grandes | Propuesto | **Eliminado** (DEC-AJ-64) |
| CSV/XLSX | Sugerido como alternativa | **Fuera de alcance** (DEC-AJ-65) |
| Archivo original | No se guardaba | **Se guarda** en el bucket privado, con descarga autorizada |
| Snapshot | Solo líneas con decisión | **Todos** los productos, con jerarquía, stock y costo del momento |
| Permiso | `STOCK_GESTIONAR` | `INVENTARIO_CONCILIAR` |
| Indicadores | Conteos | Exactitud con denominador explícito y valorización opcional |
| Modelo | 2 tablas | 4 tablas (§8) |
| Producto creado después del corte | No contemplado | Stock cero al corte, con sus movimientos posteriores respetados (DEC-AJ-67) |

---

## 4. Universo, cálculo y estados

### 4.1 Universo (aprobado, DEC-AJ-67)

**Qué productos entran:** todo `rma.insumo`, de las tres Clases (Repuesto, Insumo y Herramienta), activo o inactivo.

**Qué no recorta el universo:**

- RMA no tiene ubicaciones ni depósitos;
- la categoría no limita.

| Caso | Tratamiento |
|---|---|
| Activo, presente | Se concilia contra la cantidad del PDF |
| Activo, ausente | Contado = 0 |
| Inactivo sin diferencia (D = 0) | No bloquea |
| Inactivo con diferencia (D ≠ 0), presente o ausente | **Bloquea** (`PRODUCTO_INACTIVO_CON_DIFERENCIA`) hasta regularizarlo |
| Creado después del corte | Teórico = 0 y sus movimientos posteriores se respetan. Si está ausente, sin ajuste. Si está presente, se ajusta a lo contado. Así un SKU desconocido se resuelve dando de alta el producto, **sin** registrar además un ingreso |
| Lote o serie con diferencia ≠ 0 | **Bloquea** (`REQUIERE_DETALLE_DE_LOTE`): el PDF no informa lotes |
| Lote o serie sin diferencia | No bloquea |

**Lote y serie hoy:** los 279 productos de la carga inicial quedaron SIN_LOTE.

### 4.2 Fórmulas por producto

```
C  = contada                 cantidad del PDF; 0 si está ausente
F  = físico actual           insumo.stock_fisico
R  = reservado actual        insumo.stock_reservado
M  = posteriores al corte    Σ efecto sobre el físico de los movimientos registrados
                             después del corte que no son de una conciliación aplicada
                             (creado después del corte: todos sus movimientos son
                             posteriores, así que M = F y T = 0, salvo los de una
                             conciliación previa, cuya fecha efectiva es su corte)
T  = teórico al corte        F − M
D  = diferencia              C − T
F' = físico final            F + D  (= C + M)
```

**Efecto sobre el físico** (el mismo que suma `v_conciliacion_inventario`):

| Efecto | Tipos de movimiento |
|---|---|
| Suma | INGRESO, AJUSTE_POSITIVO, DEVOLUCION |
| Resta | CONSUMO, AJUSTE_NEGATIVO, DESPERDICIO |
| No cambia | RESERVA, LIBERACION_RESERVA |

**Ejemplo:** el PDF dice 10 y al corte había 12. Después se consumieron 3, así que hoy hay 9. La diferencia es D = −2 y el físico final queda en F' = 7.

**Límite del corte:** un movimiento registrado exactamente en el instante del corte cuenta en el teórico. Solo los estrictamente posteriores van a M.

### 4.3 Fecha efectiva y carga inicial (`CONC-0000`)

**Dos fechas por movimiento:**

- **De registro:** `registrado_en`.
- **Efectiva:** para los movimientos vinculados a una conciliación en `conciliacion_inventario_movimiento` (§8), es el corte de esa conciliación.

**Regla cronológica:** una conciliación nueva exige un **corte posterior al de todas las aplicadas**. Por eso los movimientos de las conciliaciones anteriores siempre caen en el teórico, aunque se hayan registrado después del corte nuevo, y M los excluye.

**El problema de la carga inicial:**

- los INGRESO `INV-INICIAL-2026-11-30` se registraron el 01/12, después del corte del PDF (30/11 19:40:08);
- tomados como posteriores, reprocesar el PDF duplicaría el stock inicial.

**La solución** (aprobada, DEC-AJ-67): un script autorizado, en la etapa 3, registra la carga como `CONC-0000`, con fuente `CARGA_INICIAL`:

1. sube el PDF al bucket;
2. crea las líneas a partir del PDF y del estado de la carga;
3. vincula los INGRESO existentes;
4. **no modifica ni elimina ningún movimiento**.

**Mientras tanto** (etapa 2): si hay ingresos `INV-INICIAL-…` sin vincular, la vista previa bloquea con `CARGA_INICIAL_SIN_REGISTRAR`.

**Por entorno:**

- **UAT:** recuento del 30/11/2026. La fecha efectiva se verifica antes de registrarlo.
- **Producción:** fecha y cantidades del recuento físico con que empiece la operación.

**Vista previa contra reaplicación:**

| Situación | Vista previa | Aplicar (etapa 3) |
|---|---|---|
| Huella de archivo ya aplicada | Sin plan. Informa `ARCHIVO_YA_APLICADO` y enlaza la conciliación | 409 `ARCHIVO_YA_APLICADO` |
| Corte ≤ último corte aplicado | Excepción `CORTE_NO_POSTERIOR` | 409 |
| Reintento con la misma clave de idempotencia y el mismo contenido | — | 200 con la conciliación ya confirmada, sin movimientos nuevos |

### 4.4 Correspondencia entre SKU y producto

**Regla:** el SKU del PDF se compara con `insumo.codigo`, sin distinguir mayúsculas y quitando los espacios de los extremos (`clave_sku`). El SKU **es** el código desde DEC-AJ-57.

**Por qué no hay una tabla de vínculos manuales:** reintroduciría la vinculación por criterio que excluye DEC-AJ-63.

### 4.5 Estados y excepciones

**Estados finales:** una conciliación aplicada solo tiene líneas en estos estados.

| Estado | Condición | Movimiento (etapa 3) |
|---|---|---|
| `SIN_DIFERENCIA` | D = 0 | — |
| `AJUSTE_POSITIVO` | D > 0 | AJUSTE_POSITIVO por D |
| `AJUSTE_NEGATIVO` | D < 0 | AJUSTE_NEGATIVO por \|D\| |
| `EXCLUIDA` | SKU del registro de exclusiones | — |

**Excepciones bloqueantes de línea**, y cómo se resuelve cada una con las funciones existentes:

| Código | Condición | Resolución |
|---|---|---|
| `SKU_DESCONOCIDO` | Sin producto ni exclusión | Producto: alta en Configuración → Productos con ese SKU. Servicio: alta en el registro de exclusiones. Después, repetir la vista previa |
| `SKU_DUPLICADO` | SKU repetido en el PDF | Corregir el recuento en el sistema anterior y generar el PDF de nuevo |
| `SKU_AMBIGUO` | Coincide con dos productos salvo mayúsculas | Corregir el código de uno en Productos |
| `EXCLUSION_CON_PRODUCTO` | Un SKU excluido coincide con un producto | Desactivar la exclusión |
| `FISICO_FINAL_NEGATIVO` | F' < 0 | Revisar el corte o los movimientos posteriores |
| `FISICO_FINAL_BAJO_RESERVADO` | F' < R | Regularizar la reserva (sustituir la pieza o terminar el trabajo) o revisar el recuento, que según DEC-AJ-60 incluye las reservadas |
| `PRODUCTO_INACTIVO_CON_DIFERENCIA` | Inactivo con D ≠ 0 | Regularizarlo: reactivarlo en Productos o revisar el recuento |
| `REQUIERE_DETALLE_DE_LOTE` | Lote o serie con D ≠ 0 | Resolver la diferencia del producto controlado por lote o serie antes de conciliar |

**Archivo rechazado:** el PDF no se puede usar y no hay plan. La API responde 409 con este código.

| Código | Condición |
|---|---|
| `PDF_ILEGIBLE` | No empieza con `%PDF-`, está cifrado o dañado, o supera el tamaño, las páginas, el texto por página o el tiempo permitidos |
| `FORMATO_NO_RECONOCIDO` | Falta el encabezado `SKU / Nombre / Categoria / Cant` en la página 1 o el pie «Nombre del reporte: Lista de Precios» en alguna página. También: no hay filas, o las páginas dicen fechas de generación distintas |
| `PDF_INCOMPLETO` | Una página no tiene exactamente un pie «Pagina N de M», o N y M no coinciden con su posición y el total del archivo |
| `FILA_ILEGIBLE` | Un renglón de datos sin las 4 columnas, con columnas fuera de lugar, sin SKU o con una cantidad que no es un entero ≥ 0. Se informan hasta 20 juntos |
| `SIN_FECHA_DE_GENERACION` | No se lee «Generado el» y no se indicó la fecha efectiva |

**Excepciones bloqueantes del plan:** el plan se calcula y se muestra, pero no es aplicable.

| Código | Condición |
|---|---|
| `ARCHIVO_YA_APLICADO` | La huella SHA-256 ya pertenece a una conciliación. No se calculan líneas |
| `CORTE_NO_POSTERIOR` / `CORTE_FUTURO` | El corte es ≤ el último aplicado, o posterior a ahora |
| `CORTE_SIN_JUSTIFICACION` | La fecha efectiva difiere de la de generación del PDF y no hay motivo |
| `CARGA_INICIAL_SIN_REGISTRAR` | Hay ingresos `INV-INICIAL-…` sin vincular a `CONC-0000` (agregada en la etapa 2) |
| `SIN_COINCIDENCIAS` | Ninguna fila coincide con un producto |

### 4.6 Completitud: la ausencia vale cero

**Controles automáticos** (bloqueantes, §4.5):

- encabezado y nombre del reporte;
- páginas completas y en orden;
- renglones completos;
- una sola fecha de generación;
- al menos una coincidencia.

**Controles visibles, sin umbrales** (DEC-AJ-64): la vista previa muestra primero el bloque «Quedarán en cero» y la confirmación final lo repite (§4.7).

### 4.7 Salvaguardas por la ausencia que cuenta cero (DEC-AJ-67)

**Lo que la vista previa ya entrega** (etapa 2), en `ausencias`:

| Campo | Qué cuenta |
|---|---|
| `productos_ausentes` | Productos del universo que no figuran en el PDF |
| `ausentes_con_ajuste_negativo` | Ausentes que reciben un ajuste negativo por la ausencia |
| `unidades_por_ausencia` | Unidades que se restan por las ausencias |
| `ausentes_que_quedan_en_cero` | Ausentes cuyo físico final es 0, con o sin ajuste |
| `productos_que_quedan_en_cero` | Todos los que terminan en 0 con un ajuste |
| `ceros_explicitos` / `ceros_por_ausencia` | Los que figuran con 0 en el PDF / los que cuentan 0 por no figurar |

**Cada línea** dice `cero_explicito` o `cero_por_ausencia`: la pantalla (etapa 4) los diferencia visualmente.

**Confirmación de recuento completo:** la vista previa devuelve `requiere_confirmar_recuento_completo: true`. Aplicar (etapa 3) exigirá la confirmación explícita de que el PDF es el recuento completo, sin filtros ni exclusiones parciales.

**Los 15 SKU pendientes de la carga inicial:** no se excluyen solos. Mientras no se resuelvan, son `SKU_DESCONOCIDO` y bloquean cualquier conciliación real que los contenga.

---

## 5. Exclusiones

### 5.1 Qué se ignora

**Solo los SKU de servicios se ignoran automáticamente.** Un SKU desconocido o un producto pendiente de clasificar bloquea.

### 5.2 Registro persistente

**La tabla `rma.inventario_exclusion`** (§8) guarda, por cada exclusión:

- el SKU;
- el tipo: `SERVICIO`, el único en esta versión;
- el motivo;
- si está activa.

**Altas y cambios** (etapa 3):

- se hacen con `INVENTARIO_CONCILIAR`;
- se auditan en `rma.cambio_configuracion`, entidad `INVENTARIO_EXCLUSION`;
- una exclusión no se borra: se desactiva.

**Restricciones:**

- no se puede excluir el SKU de un producto;
- si un producto toma después un SKU excluido, la conciliación bloquea con `EXCLUSION_CON_PRODUCTO`.

**Carga de los 19 servicios:** desde la pantalla, o con un script que lee un archivo local. **Los SKU no se versionan.**

**En el snapshot:** cada línea `EXCLUIDA` guarda qué exclusión se aplicó.

### 5.3 Dependencia con la carga inicial

**Las 15 filas pendientes de decisión** de la carga inicial (105 unidades) no tienen producto ni son servicios:

- posibles duplicados;
- modelos fuera del maestro;
- marcas por confirmar.

**Bloquean** cualquier PDF con este formato. Hay que decidirlas antes de una conciliación real (P-30, DEC-AJ-57).

---

## 6. Costos y valorización

### 6.1 Qué hay hoy

| Fuente | Qué es | ¿Sirve? |
|---|---|---|
| `orden_compra_item.costo_unitario` (migración `20261113001000`) | Costo acordado en la orden de compra | No: el UAT se limpió a 0 compras antes de la carga |
| `recepcion_compra_linea.costo_unitario` (ídem) | **Costo real** pagado, inmutable, fechado por `recepcion_compra.registrada_en` | Es la única fuente real y **está vacía** para estos productos |
| `insumo.precio` (migración `20261113000900`) | Precio opcional que define Administración, «sin uso automático». No está definido como costo | No: no es un costo y la carga no lo completó |
| `lote_insumo`, `movimiento_inventario` | Sin columnas de valor | No |
| `tipo_reparacion.precio`, `precio_tipo_modelo`, `detalle_version.precio` | **Precios de venta** | **Prohibidos** (DEC-AJ-66) |

**Moneda:** no hay columna de moneda. La convención documental es «importes en pesos» (`diseno-fisico.md`), sin conversión.

**Criterio de valorización:**

- **Implementado:** ninguno.
- **Lo que fija DEC-MI-09:** el último costo de compra es la «referencia operativa» y cada recepción conserva su costo.
- **El método** (promedio, FIFO o lote específico) **está expresamente sin definir.**

**Carga inicial:** el CSV de compras históricas tiene precios, pero se usó «solo informativa», no está en la base y su moneda es desconocida.

**Conclusión: hoy no hay costo unitario confiable** para los 279 productos. Aprobado (DEC-AJ-67): la valorización se posterga y su ausencia no bloquea. Los indicadores devuelven `valorizacion: null`.

### 6.2 Alternativas (para cuando haya costos confiables)

| Opción | Ventaja | Limitación |
|---|---|---|
| A. Último costo de recepción anterior al corte | Ya existe (`costos_de_compra`). Histórico y fechado | Sin recepciones no hay costo. Moneda implícita (pesos) |
| B. Costo vigente con fecha y moneda, cargado por Administración | Cubre todo el catálogo | Es una funcionalidad de costeo nueva: **necesita autorización** |
| C. Importar los costos del CSV histórico | Los datos existen | Moneda desconocida, calidad sin verificar, y ya se decidió que es solo informativo |

**El modelo queda listo:** cada línea tiene columnas de costo unitario, moneda, criterio, fuente y valores (§8). Sin costo, la línea no se valoriza y el costo nunca se toma como cero.

---

## 7. Almacenamiento privado del PDF (aprobado, DEC-AJ-67; etapa 3)

### 7.1 Bucket privado existente

**Cómo se guardan hoy los archivos:**

- **Fotos y firmas:** en un **bucket privado de GCS**: `rt-rma-uat-fotos` en el UAT; `rt-rma-prod-fotos` previsto en producción, versionado.
- **Adaptador:** `AlmacenFotos` (`app/storage/fotos.py`), con variantes en directorio local y en memoria.
- **Supabase Storage:** no se usa (`RESPALDOS.md`, `MIGRACION_SUPABASE_SAO_PAULO.md`).
- **Base de datos:** guarda solo la clave del objeto. El backend sirve los bytes, sin URL firmadas.

**Propuesta aprobada: el mismo bucket y el mismo adaptador, sin crear recursos.**

| Aspecto | Diseño |
|---|---|
| Clave | `conciliaciones/<sha256>.pdf`, direccionada por contenido |
| Subida | Cuerpo crudo, como fotos y precios. `Content-Length` ≤ 5 MB antes de leer y tamaño verificado después. Cabecera `%PDF-` y SHA-256 |
| Seguridad | Bucket privado, solo la cuenta de servicio. La clave nunca llega al cliente |
| Descarga | `GET …/reconciliations/{codigo}/document`: busca la clave en la base, lee el objeto y **verifica la huella**. Si no coincide, registra un error de integridad y no entrega nada |
| Vínculo | `objeto_clave` y `archivo_sha256` van en el **mismo INSERT** de la conciliación, que es inmutable |
| Duplicados | Una huella es un objeto (por la clave) y una conciliación (índice único) |

### 7.2 Atomicidad entre el bucket y la base

Se usa el mismo orden que en fotos y firmas: **primero el archivo, después la base.**

1. **Validar el PDF** en memoria y verificar que la huella no esté aplicada.
2. **Subir el objeto sin sobrescribir** (`ifGenerationMatch=0`). Si ya existe (412), se lee y se compara la huella: si coincide, se sigue. Si la subida falla, 503 y no se aplica nada.
3. **Transacción** (§10.3), con la clave y la huella en el INSERT de la conciliación.
4. **Si la transacción falla,** el objeto queda huérfano pero controlado: un reintento reutiliza el mismo objeto, y la limpieza de huérfanos se extiende al prefijo `conciliaciones/`.

**Regla aprobada para la limpieza:** nunca borra documentos de conciliaciones aplicadas ni en proceso de aplicación. Además de la antigüedad mínima, compara contra `conciliacion_inventario.objeto_clave` leído después de listar el bucket.

**Recuperación:** el bucket no está en el `pg_dump`. Antes de guardar PDF reales en el UAT: versionado (P2-11, sigue pendiente) y registro del prefijo en [`RESPALDOS.md`](RESPALDOS.md).

---

## 8. Modelo de datos

**Migración:** `supabase/migrations/20261204000100_conciliacion_inventario.sql`, aditiva, con cuatro tablas. No agrega columnas a tablas existentes. Etapa 2: aplicada solo a bases locales descartables.

| Tabla | Qué guarda | Mutabilidad |
|---|---|---|
| `inventario_exclusion` | SKU excluidos (servicios): SKU único sin mayúsculas, tipo, motivo, activo, autor | `motivo` y `activo` se modifican (auditados en la etapa 3); no se borra |
| `conciliacion_inventario` | Una fila por conciliación aplicada: código `CONC-NNNN`, fuente (`PDF_RECUENTO` o `CARGA_INICIAL`), archivo (nombre, SHA-256 único, clave del objeto, bytes, páginas), generado, corte (único) y motivo, filas y unidades, indicadores, valorización, huella del plan, usuario, acción y fecha | Inmutable |
| `conciliacion_inventario_linea` | Snapshot de todo el universo y de las filas excluidas: presencia y fila del PDF, producto y su clasificación de ese momento, C, T, D, M, físico antes y después, reservado, disponible, estado y columnas de costo | Inmutable |
| `conciliacion_inventario_movimiento` | Movimientos que representa cada línea (sus ajustes o los ingresos de la carga inicial). Da la fecha efectiva | Inmutable |

**Restricciones principales:**

- línea con producto o con exclusión, nunca las dos;
- `presente_en_archivo` si y solo si tiene fila;
- `EXCLUIDA` si y solo si tiene exclusión;
- `fisico_despues ≥ 0`;
- un movimiento pertenece a una sola línea;
- corte justificado si difiere de la fecha de generación.

**Permisos de la base:** `rma_backend` tiene SELECT e INSERT en las cuatro tablas, y UPDATE solo de `motivo` y `activo` en `inventario_exclusion`.

**Lo que no se persiste:** las vistas previas. No tienen estado; aplicar vuelve a leer y a calcular.

**Lo que queda para la etapa 3:** el prefijo `CONC` en `rma.siguiente_codigo` (requiere redefinir la función) y los ajustes del libro, con referencia `CONC-NNNN` y motivo «Conciliación de inventario CONC-NNNN, recuento al <corte>».

---

## 9. Indicadores (DEC-AJ-64)

### 9.1 Fórmulas

**Conjuntos:**

| Conjunto | Qué contiene |
|---|---|
| **U** | Líneas con producto |
| **E** | Líneas excluidas |
| **Z** | Productos sin existencias (T = 0 y C = 0) |
| **U\*** | Productos relevantes: U sin Z |

**Indicadores** (`indicadores`, versión de fórmulas 1):

| Indicador | Fórmula | Denominador |
|---|---|---|
| `productos_conciliados` | \|U\| | — |
| `productos_sin_existencias` | \|Z\| | — (informativo) |
| `productos_relevantes` | \|U\*\| | — |
| `productos_sin_diferencias` | \|{p ∈ U\*: D = 0}\| | — |
| **`exactitud_por_producto`** | Sin diferencias / \|U\*\| × 100 | **\|U\*\|**: los ceros en RMA y en el recuento no la inflan |
| `exactitud_incluyendo_sin_existencias` | (\|U\| − con diferencias) / \|U\| × 100 | \|U\| (secundario, rotulado) |
| `productos_con_diferencias` | \|{D ≠ 0}\| | — |
| `porcentaje_con_diferencias` | Con diferencias / \|U\*\| × 100 | \|U\*\| |
| `productos_con_ajuste_positivo` / `negativo` | \|{D > 0}\| / \|{D < 0}\| | — |
| `unidades_ajuste_positivo` | U⁺ = Σ D, para D > 0 | — |
| `unidades_ajuste_negativo` | U⁻ = Σ \|D\|, para D < 0 | — |
| `diferencia_neta` | U⁺ − U⁻ | — |
| `diferencia_absoluta` | U⁺ + U⁻ | — |
| `exactitud_en_unidades` | 1 − Σ\|D\| / Σ T, × 100; solo si Σ T > 0; puede ser negativa | Σ T sobre U\* |
| `excepciones` | Cantidad por código | — |
| `filas_excluidas` / `unidades_excluidas` | \|E\| y Σ C de E | — |
| `valorizacion` | `null` hasta tener costos confiables | — |

Los porcentajes se redondean a dos decimales y viajan como texto decimal normalizado («33.33», «100»).

**Diferencia porcentual de una línea:**

| Caso | Valor |
|---|---|
| T > 0 | D / T × 100 |
| T ≤ 0 | `null`, que se muestra «— (sin stock teórico)». **No** es 100 % ni infinito |

**Orden de la columna** (pantalla, etapa 4): de mayor a menor \|%\|, las líneas sin porcentaje y con D ≠ 0 van primero, y las sin diferencia al final.

### 9.2 Tabla de detalle

**Filtros y orden:** SKU y producto; Clase, categoría, subcategoría y marca fabricante; tipo de ajuste; diferencia absoluta y porcentual; estado; presente o ausente. Todos los campos vienen en cada línea del plan.

**Umbrales de alerta:** ninguno.

---

## 10. Arquitectura técnica

### 10.1 Componentes

```
PDF ─► Lector       app/integraciones/inventario_pdf.py          (etapa 1)
         └─► RecuentoLeido  app/domain/models/recuento.py        (contrato, sin formato)
       ─► Motor      app/services/conciliacion_inventario.py      (etapa 2, puro)
       ─► Caso de uso app/application/conciliacion_inventario.py (etapa 2, solo lectura)
       ─► Lecturas   app/storage/postgres/conciliaciones.py       (etapa 2)
       ─► API        app/api/conciliacion_inventario.py           (etapa 2: vista previa)
```

Un recuento hecho en RMA, a futuro, produciría el mismo `RecuentoLeido` con otra `fuente`, y el motor no cambia (DEC-AJ-59).

**Lo que se reutiliza:**

| Necesidad | Componente existente |
|---|---|
| Registrar cada ajuste (etapa 3) | `registrar_ajuste_stock` → `_registrar_movimiento` → `registrar_movimiento_operativo`: físico ≥ 0, físico ≥ reservado (H-1), referencia única y `operacion_id` |
| Libro y saldos | `rma.movimiento_inventario` con su trigger; `v_conciliacion_inventario` |
| Lectura en un solo instante | `contexto.lectura()`: transacción breve de solo lectura en REPEATABLE READ |
| Bloqueo ordenado, transacción, huella, idempotencia, auditoría (etapa 3) | `bloquear_insumos`, `restringir_transaccion(serializable=True)`, patrón de `planificar_saldos`/DEC-AJ-58, `ClaveDep`/`con_clave`, `accion_usuario` |
| Permisos | `permisos._definir`, `exigir_rol` y `validar_alguno_de` |
| Subida cruda con límite | Patrón de `importacion_precios` |
| PDF sintéticos | `app/core/pdf.py` |

**Cambios mínimos en lo existente para la etapa 3:** `registrar_ajuste_stock` aceptará `roles=`, `AlmacenFotos` tolerará el 412 con la misma huella y la limpieza de huérfanos agregará el prefijo `conciliaciones/`.

**Modo JSON:** no se ofrece. Sin PostgreSQL, la vista previa responde `CONCILIACION_NO_DISPONIBLE`.

### 10.2 Endpoints

| Método | Ruta | Permiso | Etapa |
|---|---|---|---|
| POST | `/api/inventory/reconciliations/preview?usuario_id=&nombre=&corte=&motivo_corte=` | `INVENTARIO_CONCILIAR` | **2, implementado.** Recibe el PDF crudo. Devuelve el archivo leído, el plan, los indicadores, las ausencias, las excepciones y la huella. No escribe nada |
| POST | `/api/inventory/reconciliations?…&huella=` | Ídem, con `Idempotency-Key` | 3 |
| GET | `/api/inventory/reconciliations`, `/{codigo}`, `/{codigo}/document` | `INVENTARIO_CONCILIAR` | 3 |
| GET / POST / PUT | `/api/inventory/exclusions[/{id}]` | `INVENTARIO_CONCILIAR` | 3 |

`corte` va en ISO 8601. Sin zona, es hora del negocio (UTC−3). La ruta está en `MATRIZ` (`tests/test_matriz_permisos.py`).

### 10.3 Transacción de aplicar (etapa 3)

**Antes de la transacción:** leer el PDF, calcular su huella, comprobar `ARCHIVO_YA_APLICADO` y subir el objeto (§7.2).

**Dentro de la transacción SERIALIZABLE:**

1. **Serializar las conciliaciones:** `pg_advisory_xact_lock` con una clave fija.
2. **Releer y bloquear:** el universo completo, las exclusiones y las conciliaciones previas. Bloquear **en orden** todos los productos.
3. **Recalcular el plan** con `planificar` y comparar la huella. Si no coincide, `PLAN_CAMBIADO` y no se escribe nada.
4. **Exigir** la confirmación de recuento completo y la ausencia de excepciones.
5. **Crear** la conciliación y sus líneas.
6. **Ajustar** cada línea con D ≠ 0 con `registrar_ajuste_stock(..., confirmado=True, roles=INVENTARIO_CONCILIAR)` y vincular el movimiento.
7. **Verificar** `v_conciliacion_inventario` y `fisico_despues`.
8. **Auditar** en `accion_usuario`.

**Qué cubre la huella del plan** (implementada en la etapa 2):

- la huella del archivo, el corte y su motivo;
- por producto: `id`, `codigo`, `nombre`, `activo`, `control`, `clase`, `creado_en`, F, R, M y la jerarquía;
- las exclusiones vigentes y las conciliaciones previas;
- las líneas y las excepciones resultantes.

Si cambia cualquiera entre la vista previa y la confirmación, aplicar se rechazará.

### 10.4 Seguridad

**El PDF es un archivo no confiable:**

- ≤ 5 MB (antes de leer, por `Content-Length`, y después);
- ≤ 50 páginas, ≤ 6000 palabras y ≤ 2 MB de contenido descomprimido por página (medido antes de interpretarla, con descompresión acotada; solo FlateDecode o sin filtro);
- ≤ 30 s de lectura, controlado entre páginas;
- cabecera `%PDF-`; se rechaza si está cifrado;
- se lee en memoria, en un hilo (`run_in_threadpool`);
- `pdfminer` no ejecuta contenido activo;
- falla cerrado: un archivo que no cumple el formato se rechaza entero, también si hay filas debajo del pie o arriba del encabezado.

**Privacidad:** el PDF no se guarda en la etapa 2. Los mensajes de error citan como máximo 80 caracteres del renglón ilegible, solo a quien subió el archivo.

**Autorización:** se exige en la API (`exigir_rol`, 403 con sesión real) y se repite en el caso de uso (`validar_alguno_de`), antes de leer el archivo.

### 10.5 Permiso (DEC-AJ-61 y 67)

**Definición:** `INVENTARIO_CONCILIAR`, grupo «Inventario y catálogos», roles iniciales Administración y Coordinación RMA, `requiere=("INVENTARIO_CONSULTAR",)`.

**Migración:** no hace falta. Sin fila en `rma.permiso` rige el predeterminado, y aparece solo en Configuración → Permisos.

**Independencia del ajuste manual:** la etapa 3 pasará `roles=INVENTARIO_CONCILIAR` al ajuste. Así, conciliar no exige `STOCK_GESTIONAR`, y quien solo tiene `STOCK_GESTIONAR` no puede conciliar.

### 10.6 Frontend (etapa 4)

**Entrada:** botón «Conciliar con recuento (PDF)» en Inventario, visible con `puede(actor, "INVENTARIO_CONCILIAR", …)`.

**Pantalla en cuatro pasos:**

1. **Cargar el PDF.** Muestra nombre, páginas, filas, unidades y «Generado el». La fecha efectiva viene precargada y es editable; si se cambia, exige una justificación.
2. **Revisar.**
   - Arriba, los indicadores.
   - Bloque «Quedarán en cero», con los conteos de `ausencias`.
   - Pestañas: Excepciones (primera si hay alguna), Diferencias, Sin diferencia y Excluidas.
   - Ceros explícitos y ceros por ausencia diferenciados visualmente.
3. **Confirmar.** Habilitado solo sin excepciones. Exige marcar «El PDF es el recuento completo del inventario, sin filtros ni exclusiones parciales» y una única confirmación.
4. **Resultado.** `CONC-NNNN` y enlaces.

**Historial:** lista, detalle de solo lectura y «Descargar PDF original».

---

## 11. Escenarios e invariantes

### 11.1 Invariantes

| Id | Invariante |
|---|---|
| I-1 | Todo o nada |
| I-2 | Reservas, consumos y movimientos anteriores intactos. Solo se agregan AJUSTE_POSITIVO y AJUSTE_NEGATIVO |
| I-3 | Para todo p ∈ U: `fisico_despues = C + M ≥ R ≥ 0` |
| I-4 | `v_conciliacion_inventario` sin diferencias después de aplicar |
| I-5 | Una huella de archivo, una conciliación. Un ajuste por producto y conciliación |
| I-6 | Los cortes son estrictamente crecientes |
| I-7 | Cada conciliación aplicada tiene su objeto con la misma huella |
| I-8 | El snapshot y los indicadores no cambian si cambian el catálogo, el stock o los costos |
| I-9 | No se crean productos ni se vincula por nombre |
| I-10 | La vista previa no escribe nada |

### 11.2 Happy Path y variantes

| Id | Escenario | Resultado esperado | Etapa 2 |
|---|---|---|---|
| HP-INV-01 | Recuento sin diferencias | Aplicable, 0 ajustes, exactitud 100 % | Cubierto |
| VAR-INV-01 | Ajustes positivos y negativos | Un ajuste ± por producto con D ≠ 0 | Cubierto (plan) |
| VAR-INV-02 | Ausente con stock | C = 0: ajuste negativo, en «Quedarán en cero» | Cubierto |
| VAR-INV-03 | Ausente con un ingreso posterior | T = 0, D = 0, F' = M | Cubierto |
| VAR-INV-04 | Presente con cantidad 0 | Como un ausente, con `cero_explicito` | Cubierto |
| VAR-INV-05 | Creado después del corte | T = 0. Ausente: sin ajuste. Presente: ajuste positivo por C | Cubierto |
| VAR-INV-06 | SKU de un servicio excluido | Línea `EXCLUIDA`. No bloquea | Cubierto |
| VAR-INV-07 | Movimientos posteriores | F' = C + M | Cubierto |
| VAR-INV-08 | Fecha efectiva corregida | Exige un motivo, que se guarda | Cubierto |
| VAR-INV-09 | Productos sin costo | `valorizacion: null` | Cubierto |
| VAR-INV-10 | Cambio de costos después de aplicar | El histórico no cambia | Etapa 3 |
| VAR-INV-11 | Consultar y descargar el original | Con permiso, 200 con la huella verificada | Etapa 3 |

### 11.3 Excepciones

| Id | Escenario | Resultado esperado | Etapa 2 |
|---|---|---|---|
| EXC-INV-01 | SKU desconocido | `SKU_DESCONOCIDO`, no aplicable | Cubierto |
| EXC-INV-02 | SKU duplicado | `SKU_DUPLICADO` en las dos filas | Cubierto |
| EXC-INV-03 | PDF incompleto | 409 `PDF_INCOMPLETO` | Cubierto |
| EXC-INV-04 | Formato incompatible | 409 `FORMATO_NO_RECONOCIDO` | Cubierto |
| EXC-INV-05 | La reserva impide el ajuste | `FISICO_FINAL_BAJO_RESERVADO`; las reservas no cambian | Cubierto (con una reserva real) |
| EXC-INV-06 | Físico final negativo | `FISICO_FINAL_NEGATIVO` | Cubierto (motor) |
| EXC-INV-07 | Archivo ya aplicado | `ARCHIVO_YA_APLICADO` con el enlace, sin líneas | Cubierto |
| EXC-INV-08 | PDF original de la carga inicial | Sin `CONC-0000`: `CARGA_INICIAL_SIN_REGISTRAR`. Con `CONC-0000`: `ARCHIVO_YA_APLICADO`. **No duplica** | Cubierto |
| EXC-INV-09 | Corte ≤ última conciliación | `CORTE_NO_POSTERIOR` | Cubierto |
| EXC-INV-10 | Sin `INVENTARIO_CONCILIAR` | Con sesión real, 403; sin sesión real, 409 antes de leer el archivo | Cubierto |
| EXC-INV-11 | Inactivo con diferencia | `PRODUCTO_INACTIVO_CON_DIFERENCIA` | Cubierto |
| EXC-INV-12 | Lote o serie con diferencia | `REQUIERE_DETALLE_DE_LOTE` | Cubierto |
| EXC-INV-13 | Sin coincidencias | `SIN_COINCIDENCIAS` | Cubierto (motor) |
| EXC-INV-14 | Los 15 SKU pendientes | `SKU_DESCONOCIDO`, no se excluyen solos | Cubierto (motor) |

### 11.4 Concurrencia y fallos (etapa 3)

| Id | Escenario | Resultado esperado |
|---|---|---|
| EDGE-INV-01 | Consumo entre la vista previa y la confirmación | `PLAN_CAMBIADO`, nada aplicado (la huella ya cambia: cubierto en la etapa 2) |
| EDGE-INV-02 | Alta de un producto en ese intervalo | `PLAN_CAMBIADO` (la huella ya cambia) |
| EDGE-INV-03 | Cambian las exclusiones, una clasificación o una activación | `PLAN_CAMBIADO` (la huella ya cambia) |
| EDGE-INV-04 | Dos conciliaciones a la vez | El bloqueo consultivo las ordena |
| EDGE-INV-05 | Reintento con la misma clave | La misma conciliación |
| EDGE-INV-06 | Falla un ajuste a mitad de camino | Se revierte todo |
| EDGE-INV-07 | Falla el almacenamiento del PDF | 503, nada en la base |
| EDGE-INV-08 | Falla la transacción después de guardar el PDF | Objeto huérfano controlado, reutilizable |
| EDGE-INV-09 | Objeto alterado en el bucket | La descarga lo detecta |
| EDGE-INV-10 | Movimiento de una conciliación anterior registrado después del corte nuevo | No cuenta en M (cubierto en la etapa 2) |

### 11.5 Propuesta para la especificación

Estos escenarios no van en `repair-management-scenarios-v1.4.yaml`, que valida contra los nodos de PROC-REP: la conciliación es un proceso propio, como Compras (DC24).

**Qué se propone formalizar en `rt-rma-app`:**

- las entidades `ConciliacionInventario`, `LineaConciliacion` (estados de §4.5) y `ExclusionInventario`;
- las historias de usuario: cargar el PDF y ver la conciliación completa; resolver las excepciones; confirmar una vez; consultar el historial y el original; gestionar las exclusiones;
- los escenarios de §11.

**Falta decidir el formato:** un YAML propio para procesos fuera de PROC-REP, con su validador, o un documento en `docs/`.

---

## 12. Plan de implementación por etapas

**Responsabilidades:** PO aprueba las decisiones; diseño técnico, este documento; desarrollo implementa; QA independiente verifica contra §11 sin haber escrito el código.

**Cada etapa cierra con:** commits locales (con aprobación); `pytest`, `ruff` y `tests/postgres`, y `npm run validate:all` si toca la especificación; [`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md) actualizado; **ni push ni despliegue sin autorización.**

| Etapa | Objetivo y alcance | Estado |
|---|---|---|
| **0. Aprobación** | ABI-57 a 61 cerradas (DEC-AJ-67). Rama base confirmada | **Terminada** (01/12/2026) |
| **1. Lector** | `inventario_pdf.py`, la dependencia `pdfplumber`, PDF sintéticos y verificación con el PDF real en local | **Terminada en local** (§16) |
| **2. Motor y vista previa** | Reglas puras, caso de uso, lecturas, migración (solo bases locales), permiso y endpoint `preview` | **Terminada en local** (§16) |
| **3. Aplicación, archivo y auditoría** | `aplicar`, almacenamiento con 412 idempotente, limpieza de huérfanos, ajustes con la regla del ajuste manual, numeración `CONC-NNNN`, exclusiones, historial y descarga, scripts `vista-previa` y `registrar-carga-inicial`, confirmación de recuento completo | **Terminada en local** (§17); autorizada por DEC-AJ-68 |
| **4. Pantalla e historial** | `ConciliacionInventario.tsx`, historial, descarga y exclusiones | **Terminada en local** (§18); autorizada por DEC-AJ-69 |
| **5. UAT** | Respaldo, migración, P2-11, exclusiones de los servicios, `CONC-0000` con la fecha verificada y una conciliación de prueba | Sin autorizar; necesita además R-1 |

**Pasan a la etapa 3**, porque dependen de la escritura: el script `vista-previa`/`registrar-carga-inicial` y la validación en `rma_validacion` (aplicarle la migración modifica una base local compartida).

---

## 13. Riesgos y dependencias

| Id | Riesgo o dependencia | Mitigación |
|---|---|---|
| R-1 | Las 15 filas pendientes de la carga inicial bloquean toda conciliación real con este formato | Decidirlas antes de la etapa 5 (P-30, DEC-AJ-57): alta en Productos, o exclusión si son servicios |
| R-2 | Un PDF truncado o de otro universo pone productos en cero | Controles de §4.6, salvaguardas de §4.7 y la confirmación |
| R-3 | Cambia el formato del reporte | El lector rechaza en vez de interpretar a medias. El motor no depende del formato |
| R-4 | Movimientos cargados tarde: registrados después del corte, ocurridos antes | La operación se detiene durante el recuento (DEC-AJ-60). La fecha efectiva se puede corregir |
| R-5 | En la práctica, el recuento no incluye las piezas reservadas | `FISICO_FINAL_BAJO_RESERVADO` bloquea lo que rompe I-3 |
| R-6 | Bucket del UAT sin versionado y fuera del `pg_dump` | P2-11 antes de guardar PDF reales |
| R-7 | Sin costos confiables | La conciliación física no depende de ellos |
| R-8 | Ramas en paralelo | Rama propia desde la punta de catálogo y precios, con rebase |
| R-9 | El plan de producción prevé el stock inicial cargado a mano (P9) | Decisión aparte |
| R-10 | Rendimiento con un catálogo grande | Aceptable hasta unos 1000 productos |
| R-11 | Producto creado después del corte con un ingreso posterior de las mismas unidades contadas | La regla aprobada suma las dos (T = 0 y M = F). Procedimiento: dar de alta el producto sin registrar un ingreso por las unidades ya contadas (§4.1) |

---

## 14. Estado de los repositorios

**Al 02/12/2026:**

| Worktree | Rama | Estado |
|---|---|---|
| `rt-rma-mvp` | `feat/val39-val40` | Documentos de producción sin commit, de otro trabajo. **No se tocaron** |
| `rt-rma-mvp-catalogo` | `feat/p37-matriz-precios` (`05f49f3`) | Línea activa, P-37 completado en el UAT. **No se tocó** |
| `rt-rma-mvp-reporting` | `feat/reporting-google-sheets` | **No se tocó** |
| `rt-rma-app`, `rt-rma-app-catalogo`, `rt-rma-app-reporting` | Sus ramas | **No se tocaron** |
| **`rt-rma-mvp-conciliacion`** | **`feat/conciliacion-inventario`**, avanzada por *fast-forward* a `05f49f3` | Etapas 1 y 2 y documentación, sin commit. Entorno virtual propio en `app/backend/.venv` (ignorado por git) |
| **`rt-rma-app-conciliacion`** | **`spec/conciliacion-inventario`**, desde `spec/catalogo-productos-v2` (`620176e`) | DEC-AJ-59 a 67 y ABI-57 a 61 cerradas, sin commit |

**Línea de ramas:** `feat/val39-val40` → `feat/catalogo-productos-v2` → `feat/precios-apple-normalizacion` → `feat/p37-matriz-precios` → `feat/conciliacion-inventario`. Entre `ef02af0` y `05f49f3`, P-37 solo tocó la matriz de precios y documentación.

---

## 15. Decisiones aprobadas y pendientes operativos

**ABI-57 a 61, cerradas por DEC-AJ-67 (01/12/2026):**

| Id | Tema | Resolución |
|---|---|---|
| ABI-57 | Universo | Activos: conciliación normal. Inactivos y controlados por lote o serie: bloquean solo con diferencia. Creados después del recuento: stock cero al corte, con sus movimientos posteriores respetados |
| ABI-58 | Costos | Valorización postergada hasta tener costos confiables. No bloquea. El modelo queda preparado. Sin sistema de costeo |
| ABI-59 | `CONC-0000` | Aprobado, sin modificar movimientos. Se desarrolla el mecanismo sin ejecutarlo todavía |
| ABI-60 | Almacenamiento | Bucket privado existente, PDF y SHA-256, clave por huella. La limpieza de huérfanos nunca borra documentos de conciliaciones aplicadas o en aplicación. P2-11 sigue pendiente |
| ABI-61 | Roles iniciales | Administración y Coordinación RMA, configurable en la matriz |

**Pendientes operativos:**

| Entorno | Pendiente |
|---|---|
| UAT | Verificar la fecha efectiva del recuento del 30/11/2026 antes de registrar `CONC-0000`. Resolver los 15 SKU pendientes (o excluir los que sean servicios). Versionado del bucket (P2-11) antes de guardar PDF reales. Cargar las exclusiones de los 19 servicios |
| Producción | Usar la fecha y las cantidades del recuento físico con que empiece la operación. Si la conciliación llega antes del arranque, decidir si el stock inicial es su primera conciliación (R-9) |

**Precisiones de diseño para la revisión técnica** (no son decisiones funcionales nuevas):

- motivo del ajuste en texto libre (DI-8);
- límites del lector: 5 MB, 50 páginas, 6000 palabras por página y 30 s;
- formato de los escenarios (§11.5);
- el indicador «exactitud en unidades» (§9).

---

## 16. Implementación de las etapas 1 y 2 (02/12/2026, en local)

### 16.1 Componentes

| Archivo | Qué hace |
|---|---|
| `app/integraciones/inventario_pdf.py` | Lector posicional (`pdfplumber`): renglones por coordenada vertical, columnas por los huecos horizontales, validación de encabezado, pie, nombre del reporte, páginas y fecha; límites de tamaño, páginas, palabras, contenido descomprimido y tiempo |
| `app/domain/models/recuento.py` | Contrato `RecuentoLeido` / `FilaRecuento`, independiente del formato; `clave_sku` y la huella SHA-256 |
| `app/services/conciliacion_inventario.py` | Motor puro: fórmulas, estados, excepciones, indicadores, ausencias y huella del plan |
| `app/application/conciliacion_inventario.py` | Caso de uso de la vista previa: permiso, lectura del PDF, corte en la zona del negocio y lecturas en un solo instante de solo lectura |
| `app/repositories/conciliaciones.py`, `app/storage/postgres/conciliaciones.py` | Lecturas: universo con su jerarquía, M por producto, exclusiones, conciliaciones previas e ingresos iniciales sin vincular |
| `app/api/conciliacion_inventario.py` | `POST /api/inventory/reconciliations/preview` |
| `app/services/permisos.py` | `INVENTARIO_CONCILIAR` (Administración y Coordinación RMA, requiere la consulta de Inventario) |
| `app/application/contexto.py`, `app/main.py` | Cableado del repositorio y del router |
| `supabase/migrations/20261204000100_conciliacion_inventario.sql` | Las cuatro tablas (§8); solo bases locales descartables |
| `pyproject.toml` | Dependencia `pdfplumber>=0.11.11` |

**Pruebas nuevas:** `tests/test_inventario_pdf.py` (35), `tests/test_conciliacion_inventario.py` (38), `tests/postgres/test_conciliacion_inventario_postgres.py` (12) y el generador de PDF sintéticos `tests/fixtures/recuento_pdf.py`.

**Pruebas y registros existentes cambiados** (consecuencia de las cuatro tablas nuevas; los registros exigen clasificar toda tabla de `rma`):

- `tests/test_matriz_permisos.py`: la ruta nueva;
- `tests/postgres/test_base_local.py`: 85 → 89 tablas;
- `supabase/tests/10_esquema.sql`: las cuatro tablas en la lista esperada, 85 → 89 entidades;
- `supabase/scripts/reinicio_uat/01_reiniciar.sql` y `06_limpiar_e2e.sql`: las tres tablas de la conciliación como operativas (como el libro) e `inventario_exclusion` como maestra (configuración);
- `app/backend/scripts/inicializacion_uat.py`: las tres tablas de la conciliación en `TABLAS_DEPENDIENTES`. El cierre de claves foráneas desde `orden` las alcanza por `movimiento_inventario` y `accion_usuario`, aunque sus filas nunca son de una Orden. Si alguna quedara marcada, su trigger de inmutabilidad rechaza el borrado y no se aplica nada.

**La migración** también comenta todas las columnas, como exige `10_esquema.sql`.

### 16.2 Verificación con el PDF real (en local, sin versionar)

| Control | Resultado |
|---|---|
| Páginas | 10 de 10 |
| Filas / unidades / SKU distintos | 313 / 2106 / 313, sin duplicados |
| Fecha de generación | 30/11/2026 19:40:08 |
| Contra la tabla maestra de la carga inicial | 0 diferencias de SKU, nombre, categoría y cantidad; mismo orden |
| Contra los saldos cargados en el UAT | Los 279 productos, con su cantidad (1985 unidades). Las 34 filas restantes (121 unidades) son los 15 pendientes y los 19 servicios |
| Tiempo | ~1 s |

### 16.3 Ejemplos de cálculo

| Caso | F | M | T | C | D | F' | Resultado |
|---|---|---|---|---|---|---|---|
| Sin diferencia | 5 | 0 | 5 | 5 | 0 | 5 | `SIN_DIFERENCIA` |
| Consumo posterior | 9 | −3 | 12 | 10 | −2 | 7 | `AJUSTE_NEGATIVO` |
| Ausente con stock | 7 | 0 | 7 | 0 (ausente) | −7 | 0 | `AJUSTE_NEGATIVO`, en «Quedarán en cero» |
| Ausente con ingreso posterior | 5 | 5 | 0 | 0 (ausente) | 0 | 5 | `SIN_DIFERENCIA` |
| Creado después del corte, presente | 4 | 4 | 0 | 4 | +4 | 8 | `AJUSTE_POSITIVO` (R-11) |
| Carga inicial vinculada a `CONC-0000` | 7 | 0 | 7 | 7 | 0 | 7 | `SIN_DIFERENCIA` (no duplica) |
| Carga inicial **sin** `CONC-0000` | 7 | 7 | 0 | 7 | +7 | 14 | Bloquea: `CARGA_INICIAL_SIN_REGISTRAR` |
| Reserva | F 2, R 1 | 0 | 2 | 0 | −2 | 0 | Bloquea: `FISICO_FINAL_BAJO_RESERVADO` |

### 16.4 QA independiente y correcciones

**La revisión la hizo un agente que no escribió el código**, sobre el diseño aprobado, con PDF adversariales, el PDF real (en local) y pruebas propias. Encontró 0 bloqueantes, 2 mayores, 4 menores y 6 observaciones.

| Hallazgo | Severidad | Corrección |
|---|---|---|
| M-1. Un producto creado después del corte con un ingreso vinculado a una conciliación previa se duplicaba (el motor forzaba M = F) | Mayor | **Corregido.** T = F − M siempre, con la M de la base. Prueba unitaria y prueba de PostgreSQL de QA en verde |
| M-2. El tiempo máximo no se cumplía dentro de una página: un PDF de 31 KB con un flujo de 20 MB tardaba 125 s | Mayor | **Corregido.** Antes de interpretar cada página se mide su contenido descomprimido (≤ 2 MB, descompresión acotada; solo FlateDecode o sin filtro). El mismo archivo se rechaza en milisegundos |
| m-1. Filas debajo del pie o arriba del encabezado se ignoraban (contarían cero) | Menor | **Corregido.** `FILA_ILEGIBLE` |
| m-2. Se aceptaba «Lista de Precios Mayoristas» | Menor | **Corregido.** Nombre exacto |
| m-3. La cantidad aceptaba dígitos no ASCII | Menor | **Corregido.** `[0-9]` |
| m-4. `ausentes_que_quedan_en_cero` no contaba los que ya estaban en cero | Menor | **Corregido** según §4.7 |
| O-1. La huella cambiaba con la zona del corte | Observación | **Corregido.** Cortes en UTC dentro de la huella |
| O-2. Un corte sin fecha de generación no exige motivo | Observación | **Resuelto en la etapa 3** (DEC-AJ-68): la fecha manual exige motivo |
| O-3. `CARGA_INICIAL_SIN_REGISTRAR` no mira el corte: un saldo inicial nuevo después de `CONC-0000` bloquearía todo | Observación | **Resuelto en la etapa 3** (DEC-AJ-68): la base y `registrar_saldos` rechazan una carga inicial nueva después de `CONC-0000` (§17.6) |
| O-4. `accion_id` admitía nulo; `lower` (base) contra `casefold` (motor) | Observación | **Corregido:** `accion_id` obligatorio y `clave_sku` con `lower` |
| O-5. Sin `Content-Length`, el cuerpo se lee entero antes de medirlo | Observación | **Resuelto en la etapa 3:** se corta al pasar 5 MB mientras llega |
| O-6. Con `SKU_AMBIGUO` los productos figuran como ausentes; precisión de segundos del «Generado el»; sin prueba del cableado de producción | Observación | El plan ya queda bloqueado; se mejora en la etapa 4 (presentación). Riesgo residual registrado |

**Riesgo residual del lector:** el control del contenido cubre los flujos de la página y sus formularios. Un ataque por fuentes u otros recursos no está acotado del mismo modo. Solo suben archivos Administración y Coordinación. Si hiciera falta, se puede leer en un proceso aparte con un tiempo máximo real.

### 16.5 Pruebas

| Suite | Resultado |
|---|---|
| `ruff check .` | Sin errores |
| Pruebas nuevas (unitarias) | 73 passed (lector 35, motor 38) |
| `tests/postgres/test_conciliacion_inventario_postgres.py` | 12 passed |
| Suite unitaria completa (`--ignore=tests/postgres`) | 2564 passed, 29 skipped |
| `tests/postgres` completa, con el código final | 753 passed, 1 failed: `test_contexto_fastapi.py::test_todas_las_conexiones_volvieron_al_pool` (concurrencia con un servidor real, intermitente: pasa 8 de 8 sola y pasó en la corrida anterior; no toca la conciliación) |
| Pruebas PostgreSQL de QA (M-1 incluido) | 4 passed |
| `npm run validate:v1.4` (`rt-rma-app`) | Verde |

---

## 17. Implementación de la etapa 3 (02/12/2026, en local)

**Alcance autorizado (DEC-AJ-68):** aplicación, persistencia, almacenamiento del PDF, auditoría, historial y exclusiones en el backend, y las herramientas de `CONC-0000`. Sin pantallas (etapa 4) ni UAT (etapa 5). Todo en local, sin commit; la migración solo se aplicó a bases descartables.

### 17.1 Decisiones registradas

**DEC-AJ-68** en `rt-rma-app` (`decision-log-v1.4.yaml`, BR-REP-049 y FEAT-REP-003; `validate:v1.4` en verde):

| Tema | Regla | Cierra |
|---|---|---|
| Pruebas existentes | Se aprueban los cambios de cantidad de tablas, clasificación, scripts de reinicio y matriz de permisos | — |
| Fecha efectiva | La del PDF por defecto. Cambiarla exige motivo. **Sin fecha en el PDF: fecha manual y motivo obligatorios.** Futura o ≤ último corte: bloquea. Se conservan la original (`generado_en`), la efectiva (`corte`) y el motivo | O-2 |
| Carga inicial | Evento único. Registrada `CONC-0000`, no se admiten cargas iniciales nuevas; los ingresos posteriores se registran con su origen real; nada se vincula solo a `CONC-0000` | O-3 |
| PDF | Mantener controles; evaluar límites reales de tiempo y memoria y el riesgo de fuentes; documentar el residual antes del UAT | Riesgo del lector |

### 17.2 Componentes

| Archivo | Qué agrega |
|---|---|
| `app/application/conciliacion_inventario.py` | `preparar_recuento`, `aplicar_conciliacion`, `previsualizar_carga_inicial`, `registrar_carga_inicial`, historial, detalle, movimientos, descarga verificada y auditada, exclusiones y `limpiar_documentos_huerfanos` |
| `app/services/conciliacion_inventario.py` | Regla de la fecha manual, `IngresoInicial`, `planificar_carga_inicial` y las excepciones `SIN_CARGA_INICIAL`, `CARGA_INICIAL_NO_ES_PRIMERA`, `CARGA_INICIAL_ORIGEN_INVALIDO` y `CARGA_INICIAL_INCONSISTENTE`. Cada línea copia la exclusión aplicada (SKU y motivo) |
| `app/repositories/conciliaciones.py`, `app/storage/postgres/conciliaciones.py` | Cerrojo, bloqueo del universo, numeración, ajustes en lote con verificación DI-1, registro de la conciliación y su snapshot, verificación del libro, historial, exclusiones auditadas |
| `app/storage/documentos.py` | PDF por huella (`conciliaciones/<sha256>.pdf`) sobre `AlmacenFotos`: `asegurar` idempotente y `obtener_verificado` |
| `app/storage/fotos.py` | `AlmacenObjetoExistenteError` (412) y `AlmacenObjetoInexistenteError` (404). Las fotos no cambian |
| `app/integraciones/inventario_pdf.py` | Control de todos los flujos del documento y `leer_recuento_pdf_aislado` (§17.7) |
| `app/api/conciliacion_inventario.py` | Aplicar, historial, detalle, movimientos, descarga, limpieza y exclusiones (§10.2). El cuerpo se corta al pasar 5 MB aunque falte `Content-Length` (O-5) |
| `app/api/errores.py` | `DOCUMENTO_NO_DISPONIBLE` (503) |
| `app/application/importacion_productos.py` | `registrar_saldos` rechaza saldos iniciales nuevos después de `CONC-0000` |
| `scripts/conciliacion_inventario.py` | `vista-previa`, `carga-inicial` y `registrar-carga-inicial` (solo bases locales) |
| Migración `20261204000100` | Columnas y restricciones nuevas, el cerrojo, dos triggers, la entidad `INVENTARIO_EXCLUSION` (§17.3) |
| `supabase/scripts/reinicio_uat/01`, `02`, `06`; `10_esquema.sql`; `test_base_local.py` | El cerrojo como tabla maestra; las tres tablas de la conciliación en la restauración (sin ellas, el `TRUNCATE` de `02_restaurar.sql` falla); 90 tablas |

**Endpoints nuevos** (todos con `INVENTARIO_CONCILIAR`; en `MATRIZ`):

| Método | Ruta |
|---|---|
| POST | `/api/inventory/reconciliations?usuario_id=&huella=&recuento_completo=true[&corte=&motivo_corte=&nombre=]` (PDF crudo; `Idempotency-Key` opcional; 201) |
| GET | `/api/inventory/reconciliations`, `/{codigo}`, `/{codigo}/movements`, `/{codigo}/document` |
| POST | `/api/inventory/reconciliations/orphan-documents?usuario_id=[&aplicar=true]` |
| GET / POST / PUT | `/api/inventory/exclusions`, `/api/inventory/exclusions/{id}` |

### 17.3 Cambios respecto del diseño

| Diseño (§10.3, §8) | Implementado | Por qué |
|---|---|---|
| `pg_advisory_xact_lock` y transacción SERIALIZABLE | **Fila única `conciliacion_inventario_cerrojo`** bloqueada `FOR UPDATE` y actualizada, más todos los productos bloqueados en orden, en READ COMMITTED | Las consultas registradas prohíben los bloqueos advisory y `LOCK TABLE`. SERIALIZABLE no detecta escrituras de transacciones READ COMMITTED (las altas y movimientos de la operación); los bloqueos sí |
| — | Trigger de sentencia en `rma.insumo` (alta) y en `inventario_exclusion`: toman el cerrojo compartido | Sin él, un producto confirmado entre la lectura del universo y el `COMMIT` quedaría fuera del plan |
| `registrar_ajuste_stock(..., roles=)` por producto | **La regla de ese ajuste** (`registrar_movimiento_operativo`, con `roles=INVENTARIO_CONCILIAR`, `confirmado`) y la inserción en lote, con la verificación DI-1 de cada movimiento y el trigger del libro | Llamarla por producto son unos 8 viajes a la base: alrededor de 1,5 s por producto en el UAT, con todo el inventario bloqueado. Las validaciones son las mismas |
| `CONC` en `rma.siguiente_codigo` | `CONC-NNNN` = mayor número + 1, con el cerrojo tomado; `CONC-0000` reservado | Evita redefinir una función compartida |
| Corte justificado si difiere de la fecha del PDF | También si el PDF no tiene fecha | DEC-AJ-68 |
| Líneas de `CONC-0000` como ajustes | Líneas con D = 0 y los ingresos de la carga vinculados | La fecha efectiva de esos ingresos es el corte: el teórico los incluye y el recuento coincide |
| — | Columnas `recuento_completo_confirmado`, `exclusion_sku` y `exclusion_motivo`; restricciones `D = C − T`, `F' = C + M`, `F' ≥ R` por línea y `CONC-0000 ⇔ CARGA_INICIAL` | Auditoría y snapshot independiente del catálogo |
| Lectura en un hilo | **Proceso aparte** y control de todos los flujos (§17.7) | DEC-AJ-68, riesgo de fuentes |

### 17.4 Transacciones y concurrencia

**Antes de la transacción:** permiso (antes de leer el archivo), PDF leído y validado, fecha efectiva, original guardado (`asegurar`). Si el almacenamiento falla: 503 `DOCUMENTO_NO_DISPONIBLE` y nada en la base.

**Dentro** (la transacción de la clave de idempotencia, si la hay):

1. **Cerrojo** exclusivo y actualizado.
2. **Todos los productos** bloqueados en orden (`FOR NO KEY UPDATE`).
3. **Permiso** otra vez, con los roles y la matriz vigentes.
4. **Relectura y plan:** universo, M, exclusiones, previas y carga inicial; `ARCHIVO_YA_APLICADO`, `PLAN_CAMBIADO` (huella distinta) o `PLAN_NO_APLICABLE` (excepciones) y nada.
5. **Documento** verificado otra vez con el cerrojo; si falta, se repone; si no coincide, `DOCUMENTO_ALTERADO` y nada.
6. **Ajustes** con la regla del ajuste manual; un ajuste por producto con diferencia, referencia `CONC-NNNN`, `operacion_id` `CONC-NNNN:INS-…`, motivo «Conciliación de inventario CONC-NNNN, recuento al …».
7. **Conciliación, snapshot completo y vínculos**, con conteo verificado.
8. **Libro conciliado** (`v_conciliacion_inventario`); si no, se revierte todo.

**Escenarios:**

| Escenario | Qué lo impide |
|---|---|
| Fallo de un movimiento intermedio o posterior | Una sola transacción: rollback completo |
| Dos conciliaciones a la vez | La segunda espera el cerrojo y después ve la primera: `PLAN_CAMBIADO` o `ARCHIVO_YA_APLICADO` |
| Doble clic con la misma clave | `con_clave`: espera y devuelve la respuesta confirmada |
| Reintento con la misma clave después de confirmar | Se devuelve la respuesta guardada **antes** de leer el PDF, guardarlo o revalidar el permiso (QA F8) |
| Importación del catálogo o saldos iniciales durante una aplicación | Toman primero el cerrojo compartido, en el mismo orden que la conciliación: esperan, sin interbloqueo (QA F6) |
| Doble clic o reintento con otra clave o sin clave | `ARCHIVO_YA_APLICADO` (409), sin movimientos |
| Consumos, ingresos, reservas durante la aplicación | Esperan el bloqueo de su producto (hasta `lock_timeout`, 5 s; si no, 409 reintentable) |
| Alta de un producto durante la aplicación | El trigger la hace esperar el cerrojo |
| Alta sin confirmar cuando empieza la aplicación | La aplicación espera el cerrojo, después ve el producto: `PLAN_CAMBIADO` |
| Cambio de exclusiones | Cerrojo y huella |
| Cambio de permisos | Revalidación con los roles vigentes dentro de la transacción |
| Ingreso `INV-INICIAL` en carrera con `CONC-0000` | El trigger toma el cerrojo compartido antes; una transacción SERIALIZABLE que llegue tarde falla por serialización |

### 17.5 Almacenamiento e integridad del PDF

| Aspecto | Implementación |
|---|---|
| Lugar | El bucket privado existente (`AlmacenFotos`), prefijo `conciliaciones/`. Sin recursos nuevos ni cambios de configuración |
| Clave | `conciliaciones/<sha256>.pdf` |
| Subida | Sin pisar (`ifGenerationMatch=0`); si existe, se lee y se compara la huella. Idempotente: un reintento reutiliza el objeto |
| Vínculo | `objeto_clave` y `archivo_sha256` en el `INSERT` de la conciliación (inmutable) |
| Descarga | Permiso, clave desde la base, SHA-256 verificado. Alterado: 409 `DOCUMENTO_ALTERADO`. Faltante: 503. En los dos casos no se entrega nada, se registra un error y queda una acción `RECHAZADA` auditada. Cabeceras `attachment`, `no-store`, `nosniff`; el nombre se sanea |
| Auditoría | Acción del comando (`CONCILIAR_INVENTARIO`), descargas (`DESCARGAR_DOCUMENTO_CONCILIACION`) y limpieza (`LIMPIAR_DOCUMENTOS_CONCILIACION`) |
| Fallo después de guardar | El objeto queda huérfano y un reintento lo reutiliza |
| Limpieza de huérfanos | Lista el prefijo; descarta los de menos de 24 h; por cada candidato toma el cerrojo, vuelve a comprobar en la base y borra **con el cerrojo tomado**. La aplicación verifica (o repone) el objeto con el mismo cerrojo: no hay ventana. Sin `aplicar=true` solo informa. Con `aplicar=true` se niega si existe el respaldo del reinicio del UAT (`RESPALDO_DE_REINICIO_PRESENTE`); un objeto que ya no está cuenta como borrado; lo borrado se audita aunque la limpieza se corte |
| Reinicio del UAT | `01_reiniciar.sql` vacía conciliaciones, snapshots, vínculos y movimientos juntos. Los PDF quedan en el bucket; la limpieza se niega mientras exista el respaldo (`rma_respaldo_reinicio`). Las altas de exclusiones quedan, pero su auditoría en `cambio_configuracion` se vacía con el resto (como en los demás catálogos) |
| Requisito previo al UAT | P2-11 (versionado del bucket) y registrar el prefijo en `RESPALDOS.md` |

### 17.6 Carga inicial (`CONC-0000`)

**Qué hace `registrar_carga_inicial`:** registra la carga ya hecha como la primera conciliación, con el PDF como original. **No crea, modifica ni elimina movimientos:** vincula los `INGRESO INV-INICIAL-…` existentes a las líneas de sus productos.

**Controles (bloqueantes):**

| Control | Excepción |
|---|---|
| Fecha efectiva explícita (`--corte`) | `CORTE_REQUERIDO` |
| Hay ingresos de la carga sin vincular | `SIN_CARGA_INICIAL` |
| Es la primera conciliación | `CARGA_INICIAL_NO_ES_PRIMERA` |
| Origen: referencia `INV-INICIAL-<AAAA-MM-DD>` única y del día del corte, sin lote, uno por producto, cantidad > 0, producto del universo | `CARGA_INICIAL_ORIGEN_INVALIDO` |
| Coincidencia producto por producto: con la carga en la fecha del corte, D = 0 | `CARGA_INICIAL_INCONSISTENTE` |
| Reglas del motor (SKU desconocidos, duplicados, corte futuro o sin motivo…) | Las de §4.5 |

**Además:** huella del plan (incluye los ingresos), cerrojo, documento verificado, todos los ingresos vinculados al final, libro conciliado y la autorización auditada (`AUTORIZAR_CARGA_INICIAL_INVENTARIO`). **Idempotente:** con el mismo PDF devuelve `CONC-0000` sin cambios.

**Herramienta (solo bases locales; un entorno remoto se rechaza antes de conectarse):**

```
python -m scripts.conciliacion_inventario carga-inicial --entorno <local> --pdf <ruta> \
    --usuario ADMIN-… --corte <ISO> [--motivo M] --informe <fuera del repo>
python -m scripts.conciliacion_inventario registrar-carga-inicial --entorno <local> --pdf <ruta> \
    --usuario ADMIN-… --corte <ISO> [--motivo M] --huella H --autorizacion REF \
    --respaldo R --almacen-dir <directorio>
```

**La referencia `INV-INICIAL-…` está reservada** (sin distinguir mayúsculas; corrección de QA F1 y F2):

| Barrera | Qué rechaza |
|---|---|
| Aplicación (`registrar_ingreso_stock` / `registrar_ajuste_stock`) | Esa referencia en un ingreso o ajuste manual. Solo la usa `registrar_saldos` (`carga_inicial=True`) |
| `registrar_saldos` | Cualquier saldo inicial si ya hay **alguna** conciliación (no solo `CONC-0000`) |
| Base (trigger, antes del del libro y con el cerrojo compartido) | Un movimiento con esa referencia que no sea `INGRESO` con el formato exacto `INV-INICIAL-AAAA-MM-DD`, y cualquiera si ya hay alguna conciliación |

Así, una referencia mal escrita o una carga tardía no pueden dejar bloqueadas para siempre las conciliaciones. Un ingreso con su origen real se registra normal. **Regularización histórica excepcional:** no se implementó; si hiciera falta, se presenta el diseño para aprobación (DEC-AJ-68).

### 17.7 Seguridad del procesamiento del PDF

| Control | Antes (etapa 2) | Ahora |
|---|---|---|
| Tamaño | 5 MB por `Content-Length` | Además, se corta mientras llega aunque no se declare (O-5) |
| Contenido por página | ≤ 2 MB descomprimidos | Igual |
| **Todos los flujos** (fuentes, CMaps, formularios) | No | Antes de leer las páginas: cada flujo que no es una imagen ≤ 4 MB descomprimido, ≤ 24 MB en total, ≤ 50 000 objetos; filtro FlateDecode o ninguno. Una «bomba» en un recurso no dibujado se rechaza en milisegundos |
| **Tiempo** | Controlado entre páginas | **Proceso aparte** (`spawn`): si no responde en 30 s + 20 s de arranque, se termina. Si muere (memoria, falla), se rechaza enseguida |
| **Estructura comprimida** (`/ObjStm`, `/XRef`) | No | pdfminer las descomprime al abrir el archivo. Se buscan en los bytes crudos antes de abrirlo y se miden con descompresión acotada (≤ 4 MB cada una, ≤ 24 MB en total); sin `/Length` directo se rechaza. Un PDF válido con flujos de objetos se lee bien (QA F3 y F4) |
| **Memoria** | Sin tope | En Linux (Cloud Run), `RLIMIT_DATA` de 200 MiB (`RMA_PDF_MEMORIA_MB`) y `RLIMIT_CPU`. El servidor no comparte memoria con el lector |
| **Lectores simultáneos** | — | Uno por instancia; otro pedido espera hasta 15 s y después recibe 409 `LECTOR_OCUPADO` (QA F5) |
| Resultado | — | Solo valores simples por la tubería; se comprueba que la huella devuelta sea la del archivo |

**Verificado:** el PDF real pasa igual (10 páginas, 313 filas, 2106 unidades; ~1 s en el proceso, ~1,5 s aislado, mismo resultado).

**Riesgo residual:**

- En Windows (desarrollo) no hay tope de memoria del sistema operativo; solo el tiempo.
- El tope de memoria en Linux no se probó en local (Windows); corre en Cloud Run.
- El escaneo de la estructura busca los flujos por texto. Un archivo armado para engañarlo lo sigue acotando el proceso aparte (tiempo y, en Linux, memoria).
- Cada lectura arranca un proceso: unos 0,5 s más en local. Su memoria en Cloud Run no se midió (QA midió ~60 MB con el PDF real en Windows). Con un solo lector a la vez y el tope de 200 MiB, cabe en la instancia de 512 MiB.
- `pdfminer` no ejecuta contenido activo ni rasteriza fuentes.

### 17.8 Pruebas

Con el código final (después de las correcciones de QA), PostgreSQL local y bases descartables:

| Suite | Resultado |
|---|---|
| `ruff check .` | Sin errores |
| `tests/test_conciliacion_etapa3.py` (nuevas, unitarias) | 25 passed |
| `tests/postgres/test_conciliacion_aplicar_postgres.py` (nuevas) | 36 passed |
| `tests/postgres/test_conciliacion_inventario_postgres.py` (etapa 2, actualizadas) | 13 passed |
| Pruebas de QA (`test_qa_etapa3_*`) | PostgreSQL 9 passed; lector 3 passed |
| Suite unitaria completa (`--ignore=tests/postgres`) | **2592 passed, 29 skipped** |
| `tests/postgres` completa | **800 passed** |
| `npm run validate:v1.4` y `npm run validate` (`rt-rma-app`) | Verde |
| PDF real (local, sin versionar) | 10 páginas, 313 filas, 2106 unidades; mismo resultado en el proceso y aislado |

**Pruebas existentes cambiadas en esta etapa:** `test_base_local.py` y `10_esquema.sql` (90 tablas), los scripts de reinicio (cerrojo maestro y la restauración), la matriz de permisos (las rutas nuevas) y las pruebas propias de la etapa 2 (fecha manual con motivo; los ingresos de la carga inicial se registran por la herramienta, no por la API).

**Falla intermitente del pool** (`test_contexto_fastapi.py::test_todas_las_conexiones_volvieron_al_pool`): no apareció en esta regresión. Registrada como P2-28 en [`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), sin atribuirle causa.

### 17.9 QA independiente

**La revisión la hizo un agente que no escribió el código**, contra el diseño, con pruebas propias (`tests/postgres/test_qa_etapa3_conciliacion_postgres.py` y `tests/test_qa_etapa3_lector_pdf.py`, datos ficticios), archivos PDF adversariales y el PDF real en local (solo conteos). Encontró **0 bloqueantes, 2 mayores, 5 menores y 4 observaciones**. No encontró fallas de atomicidad, vuelta atrás, numeración ni inmutabilidad, y verificó los 16 escenarios prioritarios.

| Hallazgo | Severidad | Corrección |
|---|---|---|
| F1. Sin `CONC-0000`, después de una conciliación común se aceptaba un `INGRESO INV-INICIAL`, que bloqueaba todo para siempre | Mayor | **Corregido:** la base y `registrar_saldos` cierran la carga inicial con **cualquier** conciliación |
| F2. Una referencia `inv-inicial-…` mal escrita en un ingreso común bloqueaba `CONC-0000` y todas las conciliaciones, sin salida | Mayor | **Corregido:** la referencia queda reservada a la herramienta de saldos (aplicación) y la base exige el formato exacto y el tipo `INGRESO` |
| F3. Un PDF válido con flujos de objetos (`/ObjStm`) se rechazaba (doble descompresión) | Menor | **Corregido:** lo ya decodificado se mide sin descomprimir de nuevo |
| F4. pdfminer descomprime los flujos de objetos y de referencias al abrir, antes del control: 67 MB desde un archivo de 611 KB | Menor | **Corregido:** se miden en los bytes crudos antes de abrir |
| F5. Sin límite de lectores simultáneos en una instancia de 512 MiB | Menor | **Corregido:** uno a la vez; `LECTOR_OCUPADO` |
| F6. Una importación que modifica un producto y después da de alta otro se interbloqueaba con una aplicación (40P01) | Menor | **Corregido** en la importación del catálogo y en `registrar_saldos`: toman primero el cerrojo compartido. Una transacción SQL ajena que no siga el orden sigue pudiendo interbloquearse; PostgreSQL aborta una y nada queda inconsistente (R-15) |
| F7. La limpieza abortaba si un objeto ya no estaba y no auditaba lo borrado | Menor | **Corregido** |
| F8. Un reintento con la misma clave después de revocar el permiso recibía 409 en vez de la respuesta guardada | Observación | **Corregido:** la respuesta guardada se busca antes de preparar |
| F9. El original faltante no se auditaba | Observación | **Corregido:** error registrado y acción `RECHAZADA` |
| F10. La limpieza podía correr con el respaldo del reinicio presente | Observación | **Corregido:** se niega (`RESPALDO_DE_REINICIO_PRESENTE`) |
| F11. Los ajustes recorrían todo el libro por cada producto | Observación | **Corregido:** solo los movimientos de la conciliación |

**Pruebas de QA:** las dos de F2 y F6 se ajustaron a la conducta corregida (F2: el ingreso mal escrito se rechaza; F6: la transacción toma el cerrojo como la importación). Todas pasan.

### 17.10 Riesgos y pendientes

| Id | Riesgo o pendiente | Tratamiento |
|---|---|---|
| R-1 | Los 15 SKU pendientes bloquean una conciliación real y `CONC-0000` | Resolverlos antes de la etapa 5 (alta con su ingreso inicial, o exclusión si son servicios) |
| P2-11 | Bucket del UAT sin versionado y fuera del `pg_dump` | Requisito previo al UAT |
| R-12 | Durante una aplicación (estimada en unos 5 s en el UAT), otra operación de stock puede esperar más que `lock_timeout` (5 s) y recibir 409 reintentable | Aceptado: la operación se detiene durante el recuento (DEC-AJ-60) |
| R-13 | La restricción de entidades de `cambio_configuracion` se redefine entera (también en otras ramas) | Al integrar, revisar que la lista final tenga todas las entidades |
| R-14 | Un alta de productos espera mientras se aplica una conciliación | Aceptado; la carga del catálogo es una herramienta administrativa |
| R-15 | Una transacción que modifica un producto y después da de alta otro, sin tomar antes el cerrojo, puede interbloquearse con una aplicación; PostgreSQL aborta una y no queda nada a medias | La importación del catálogo y `registrar_saldos` toman el cerrojo primero (QA F6). Una herramienta nueva que escriba productos tiene que hacer lo mismo |
| — | Fecha efectiva del recuento del 30/11/2026 en el UAT | Verificarla antes de registrar `CONC-0000` (etapa 5) |
| — | Prefijo `conciliaciones/` en `RESPALDOS.md` | Etapa 5 |

---

## 18. Cierre de la etapa 3 e implementación de la etapa 4 (02/12/2026, en local)

**Decisión:** DEC-AJ-69 en `rt-rma-app` (cierre de la etapa 3 y alcance de la etapa 4; `validate:v1.4` y `validate` en verde).

### 18.1 Cierre de la etapa 3: ajuste individual y masivo

| Condición de la aprobación | Cómo se cumple |
|---|---|
| Mismas reglas de negocio | Los dos llaman a la misma función, `registrar_movimiento_operativo` (rol, cantidad, motivo, operación y referencia únicas, físico ≥ 0, físico ≥ reservado, confirmación). El ajuste manual con `STOCK_GESTIONAR`; la conciliación con `INVENTARIO_CONCILIAR` |
| Sin duplicar validaciones | La conciliación no reimplementa ninguna regla: solo persiste en lote lo que esa función armó |
| Restricciones, permisos, auditoría e invariantes | Mismo trigger del libro, verificación DI-1 por movimiento, acción auditada, libro conciliado al final |
| Cobertura de equivalencia | `test_el_ajuste_manual_y_el_de_la_conciliacion_son_equivalentes` (PostgreSQL): los dos caminos pasan por la misma función, con su permiso, y dejan el mismo movimiento (tipo, cantidad, físico anterior y resultante, reservado), los mismos saldos y el libro conciliado |

**P2-28** sigue en [`DEUDA_TECNICA.md`](DEUDA_TECNICA.md). **El rendimiento en el UAT** (unos 5 s estimados por aplicación, R-12) **no está medido**: se mide en la etapa 5.

### 18.2 Componentes

| Archivo | Qué hace |
|---|---|
| `app/frontend/src/features/inventario/ConciliacionInventario.tsx` | Las pantallas: nueva conciliación, vista previa, excepciones, tabla de detalle, confirmación, resultado, historial, detalle histórico y exclusiones |
| `app/frontend/src/features/inventario/conciliacion.ts` | Lógica sin React: vistas rápidas, filtros, orden, rótulos de cada línea, reglas de la fecha efectiva, interpretación de los errores. No calcula la conciliación |
| `app/frontend/src/api/conciliaciones.ts`, `rutasConciliacion.ts` | Pedidos y tipos de la API |
| `app/frontend/src/api/idempotencia.ts` | Aplicar lleva `Idempotency-Key` (la vista previa no) |
| `app/frontend/src/features/ordenes-reparacion/rutas.ts`, `PanelOrdenes.tsx`, `features/inventario/Inventario.tsx` | Rutas dentro de Inventario y los botones de entrada |
| `app/frontend/tests/conciliacion-inventario.test.ts` | 19 pruebas de la lógica, la clave de idempotencia y las rutas |
| `app/backend/app/services/conciliacion_inventario.py` | `diferencia_porcentual` y `ceros`, las funciones del plan, reutilizadas por el historial |
| `app/backend/app/application/conciliacion_inventario.py` | El detalle histórico agrega el porcentaje y los ceros derivados de los valores persistidos, con esas mismas funciones |

### 18.3 Navegación y experiencia

**Entrada:** en Inventario, «Conciliar inventario desde PDF» e «Historial de conciliaciones», solo con `INVENTARIO_CONCILIAR`. Rutas en el hash: `#/inventario/conciliaciones` (historial), `/nueva`, `/exclusiones` y `/CONC-NNNN` (detalle).

**Nueva conciliación**, en una sola página que avanza:

1. **Archivo:** al elegir el PDF se lee y se calcula la vista previa. Se muestran nombre, páginas, filas, SKU distintos, unidades y «Generado el».
2. **Fecha efectiva:** precargada con la del PDF. Si se cambia, o si el PDF no la tiene, el motivo es obligatorio y la vista previa queda desactualizada hasta recalcularla.
3. **Vista previa:** tarjetas con los indicadores del backend (conciliados, sin diferencias y con diferencias con su porcentaje, exactitud por producto y en unidades, ajustes positivos y negativos con sus unidades, diferencia neta y absoluta, excluidas, excepciones) y la nota «valorización no disponible». Debajo, el bloque «Quedarán en cero».
4. **Excepciones:** cada una con su título, el mensaje, la sugerencia y cómo se resuelve. SKU desconocido: ir a Configuración › Productos o, si es un servicio, excluirlo desde ahí (con motivo, auditado). Stock bajo lo reservado: «Ver las reservas», con enlace a cada Orden. Nunca se pueden ignorar. Resolver algo deja la vista previa desactualizada.
5. **Detalle por producto:** vistas rápidas con su cantidad (todos, con diferencias, positivos, negativos, ausentes, sin diferencias, con excepciones, excluidas), búsqueda, filtros de clase, categoría y marca, orden por cualquier columna (por diferencia porcentual, de mayor a menor magnitud) y detalle expandible por fila. Rótulos: «0 informado», «0 por ausencia», «Excluido», «Bloquea», «Alta posterior al corte». Los SKU desconocidos no tienen línea: figuran en Excepciones (la leyenda lo dice). De a 100 filas, con «Mostrar más».
6. **Confirmar y aplicar:** resumen del impacto, la lista de los productos con ajuste negativo por ausencia, dos casillas (recuento completo y confirmación de la operación) y el botón, deshabilitado con excepciones o con la vista previa desactualizada.
7. **Resultado:** código, fecha efectiva, fecha de aplicación, responsable, productos ajustados, unidades incorporadas y descontadas y los indicadores previos al ajuste (los de la respuesta, no recalculados), con enlace al detalle y los movimientos.

**Al aplicar:** el botón se deshabilita y un candado evita el segundo envío de un doble clic. La misma clave de idempotencia se conserva mientras el resultado sea incierto (red caída o 5xx). «Reintentar (no duplica)» reenvía exactamente lo mismo. `PLAN_CAMBIADO` explica que el inventario cambió y ofrece recalcular; nunca se reintenta solo. `ARCHIVO_YA_APLICADO` enlaza la conciliación existente; `LECTOR_OCUPADO` pide esperar; `DOCUMENTO_ALTERADO` avisa sin entregar nada.

**Historial:** código, fecha efectiva, aplicación, usuario, productos, con diferencias, exactitud y ajustes. `CONC-0000` lleva el rótulo «Carga inicial», sin exactitud («No aplica») y con sus ingresos vinculados. El detalle muestra los datos del recuento, los indicadores, el snapshot persistido (con la misma tabla), los movimientos y la descarga del original.

**Exclusiones:** alta (SKU y motivo), edición del motivo y desactivación o reactivación. No se borran.

**Volver después de resolver:** el PDF, la fecha y el motivo se conservan en memoria mientras dura la sesión de la pestaña. Al volver a «Conciliar inventario desde PDF», la vista previa se recalcula sola.

### 18.4 Validación en el navegador (local aislado, datos ficticios)

**Entorno:**

- base propia `rma_etapa4_conciliacion` en el PostgreSQL local, con todas las migraciones, las cargas de desarrollo, 10 productos ficticios, su carga inicial y `CONC-0000`;
- backend en el puerto 8010 (acceso de prueba, almacenamiento en un directorio local, lectura aislada del PDF);
- frontend de Vite en el 5181;
- Chrome instalado, manejado con Playwright (instalado solo en el entorno virtual del worktree, sin agregarlo a las dependencias).

**Resultado: 33 controles OK, 0 fallas.** Capturas en el directorio temporal de la sesión, fuera del repositorio.

| Escenario | Resultado |
|---|---|
| PDF válido e inválido | OK |
| PDF sin fecha (fecha y motivo obligatorios) y cambio de fecha (motivo y vista previa desactualizada) | OK |
| Vista previa sin diferencias | OK |
| Ajustes positivos y negativos, ausentes y ceros informados diferenciados | OK |
| Excepción bloqueante (SKU desconocido) y aplicación deshabilitada | OK |
| Resolverla excluyendo el servicio y recalcular | OK |
| Confirmaciones obligatorias y lista de negativos por ausencia | OK |
| `PLAN_CAMBIADO` (un ingreso real entre la vista previa y la aplicación) | OK, nada aplicado |
| Doble clic | OK, un solo envío |
| Respuesta perdida (la API la procesa y la red la corta) y reintento | OK: misma clave, el resultado, sin movimientos duplicados |
| Archivo ya aplicado | OK |
| `LECTOR_OCUPADO` | OK con una **respuesta simulada** |
| Almacenamiento no disponible al aplicar | OK con una **respuesta 503 simulada** |
| `DOCUMENTO_ALTERADO` (archivo real alterado en el almacenamiento) | OK |
| Historial, `CONC-0000` y detalle, movimientos, descarga con la misma huella | OK |
| Inmutabilidad: cambiar el nombre del producto en la base no cambia el snapshot | OK |
| Técnico: sin la entrada, sin acceso al historial; la API rechaza la descarga (409) | OK |
| Errores de JavaScript en la página | Ninguno |

### 18.5 Pruebas y build

Ver la tabla final en §18.9.

### 18.6 QA independiente

**La revisión la hizo un agente que no escribió el código**, en el navegador (Chrome con Playwright) sobre el mismo entorno aislado, con scripts propios, capturas a 1366 y 1920 píxeles y pruebas de teclado. Encontró **1 bloqueante, 2 mayores, 8 menores y 4 observaciones**. Todo lo demás pasó (§18.4).

| Hallazgo | Severidad | Corrección | Verificación |
|---|---|---|---|
| F1. Si al **recalcular** la vista previa fallaba la red, el panel de confirmación ofrecía «Reintentar (no duplica)», que **aplicaba** el plan anterior sin las dos confirmaciones, con la vista desactualizada y sin la fecha y el motivo nuevos. Además, aplicar siempre mandaba `recuento_completo=true` | **Bloqueante** | Errores de la vista previa y de aplicar en estados separados. Solo un error de aplicar ofrece reenviar la aplicación, y reenvía exactamente lo enviado. Aplicar y reintentar exigen las dos confirmaciones, sin excepciones y con la vista al día. La ruta lleva la confirmación real | El script de QA ya no envía ninguna aplicación: ofrece «Reintentar la vista previa». Pruebas unitarias nuevas |
| F2. Si fallaba la primera vista previa (lector ocupado, red, 5xx) no había botón para reintentar, y elegir el mismo archivo no lo volvía a leer | Mayor | «Reintentar la vista previa» en esos errores; el selector se vacía después de cada elección | Script de QA: botón presente |
| F3. Cada PDF se previsualizaba dos veces (retomar el recuento en curso volvía a correr) | Mayor | Se retoma una sola vez, al montar | Script de QA: 1 vista previa por envío |
| F4. El recuento en curso pasaba a otro usuario en la misma pestaña | Menor | El recuento en curso es del usuario que lo cargó | Script de QA: no visible para Coordinación |
| F5. Un fallo de la vista previa decía «no sabemos si se aplicó» | Menor | Mensaje propio: la vista previa no modifica nada | Script de QA |
| F6. El detalle de `CONC-0000` mostraba porcentajes («100 % de los relevantes») | Menor | Sin porcentajes y con la nota de que la carga inicial no mide exactitud | Navegador: sin «%» |
| F7. El detalle de una fila no era accesible con el teclado | Menor | Botón de despliegue con `aria-expanded` en la primera celda | Navegador: foco y Enter lo abren |
| F8. Vistas rápidas con `role="tab"` sin el patrón completo | Menor | Botones con `aria-pressed` | Navegador |
| F9. A 1366 px la tabla tenía scroll horizontal y cortaba «Estado» | Menor | Tabla más compacta | Script de QA: 1068 de 1068 px |
| F10. «Con excepciones (0)» junto a «Excepciones bloqueantes (1)» | Menor | La vista rápida se llama «Productos con excepción»; la leyenda explica que los SKU desconocidos no tienen línea | — |
| F11. La marca de «fecha» no se usaba; números como «-1.000» en los mensajes | Menor | «Revisar la fecha del recuento» lleva al campo; el backend formatea las cantidades. **No** se agregó un enlace a los movimientos de un producto: Inventario no tiene una ruta por producto | Parcial |
| F12. Redacción de los indicadores: signo menos, tiempos verbales del historial, «Productos conciliados», gramática, asterisco | Observación | Corregidas. Se mantiene que «Sin diferencias» y «Exactitud por producto» muestren el mismo porcentaje: son el mismo indicador y los dos se pidieron | — |
| F13. Movimientos con el identificador interno en vez del SKU | Observación | SKU y nombre del snapshot | — |
| F14. Editar el motivo de una exclusión cerraba la edición aunque fallara | Observación | Se cierra solo si se guardó | — |
| F15. Sin permiso, la API responde 409 y no 403 | Observación | Convención existente: 403 con sesión real (`exigir_rol`), 409 en modo de prueba desde el caso de uso. Sin cambio | — |

**Después de las correcciones:** la validación completa en el navegador volvió a dar 33 OK y 0 fallas, y los scripts de QA de F1 a F10 dan el resultado esperado.

### 18.7 Cambios respecto del diseño (§10.6)

| Diseño | Implementado | Por qué |
|---|---|---|
| Pantalla en cuatro pasos | Una página que avanza (archivo y fecha, vista previa, confirmación, resultado) | Se ve la fecha y el archivo mientras se revisa |
| Pestañas Excepciones, Diferencias, Sin diferencia y Excluidas | Panel de excepciones aparte y vistas rápidas en la tabla (8) | Las excepciones de SKU desconocido no tienen línea |
| — | El detalle histórico devuelve el porcentaje y los ceros derivados | Que la pantalla no recalcule fórmulas |
| — | Exclusiones dentro de la conciliación (`#/inventario/conciliaciones/exclusiones`) | Mismo permiso y mismo lugar de uso |

### 18.8 Preparación para el UAT (etapa 5, sin autorizar)

| Pendiente | Estado |
|---|---|
| R-1: los 15 SKU pendientes de la carga inicial | Abierto. Bloquean `CONC-0000` y cualquier conciliación real |
| P2-11: versionado del bucket | Abierto. Requisito previo |
| Fecha efectiva del recuento del 30/11/2026 | Sin verificar |
| Prefijo `conciliaciones/` en `RESPALDOS.md` | Pendiente |
| Tope de memoria del lector en Linux y Cloud Run (512 MiB) | Sin validar (solo Windows en local) |
| Rendimiento y tiempos de bloqueo al aplicar | Sin medir |
| Trazabilidad de las exclusiones en un reinicio del UAT | Revisar: las exclusiones quedan y su auditoría se vacía |
| Entidades auditadas (`cambio_configuracion`) con los desarrollos paralelos | Revisar al integrar |
| Migración `20261204000100` | Solo bases locales descartables |
| Commits, integración y despliegue | Sin autorizar |

### 18.9 Pruebas

| Suite | Resultado |
|---|---|
| Frontend `npm test` | 510 passed (23 de la conciliación) |
| `npx tsc --noEmit` | Sin errores |
| `npm run build` | Correcto. Aviso de Vite: el bundle mide 860 kB (más de 500 kB). La conciliación agrega unos 60 kB de código fuente; no se compiló la base para comparar |
| Backend `ruff check .` | Sin errores |
| Backend unitarias completas | 2592 passed, 29 skipped |
| Backend PostgreSQL de la conciliación y los permisos | 66 passed antes de corregir el formato de F11; después, las tres suites de la conciliación (incluidas las de QA): 59 passed |
| Validación en el navegador | 33 OK, 0 fallas (§18.4), después de las correcciones de QA |
| `rt-rma-app` `validate:v1.4` y `validate` | Verde |

---

## 19. E4.5: preparación e integración (02/12/2026, en local)

**Decisión:** DEC-AJ-70 en `rt-rma-app` (cierre de la etapa 4 y alcance de E4.5). **La etapa 5 no está autorizada.** Todo lo de esta sección es local: pruebas aisladas, documentación y análisis. Sin commits, sin cambios en el UAT ni en la nube.

### 19.1 Cierre de la etapa 4

**Resultados aprobados:** §18 (implementación, validación en el navegador con 33 controles OK y QA independiente con sus correcciones).

**Cambios respecto del diseño, aprobados:**

- pantalla única de carga y revisión;
- panel de excepciones aparte;
- exclusiones dentro de la conciliación;
- campos derivados en el backend (porcentaje y ceros del historial);
- borrador en memoria para el mismo usuario;
- sin enlace a los movimientos de un producto mientras Inventario no tenga una ruta por producto;
- la convención existente de respuestas de permisos (403 con sesión real en la API, 409 desde el caso de uso).

### 19.2 Regresión permanente de F1

**Qué se cambió:** el flujo de la pantalla (vista previa, invalidación, errores y reintentos) salió del componente a `app/frontend/src/features/inventario/flujoConciliacion.ts`, sin React. La pantalla lo usa tal cual (`useReducer`). Así la regla que falló en F1 queda en un módulo que se prueba con `npm test`.

**Pruebas permanentes:** `app/frontend/tests/flujo-conciliacion.test.ts`, 10 pruebas.

| Caso pedido | Prueba |
|---|---|
| Fallo de red al generar una vista previa | `fallo de red al generar la primera vista previa` |
| Reintento de vista previa sin enviar ninguna aplicación | `reintentar la vista previa no envía ninguna aplicación` |
| Cambio de fecha seguido de un fallo de vista previa | `cambiar la fecha y que falle la vista previa: nada aplicable` |
| Invalidación de una vista previa anterior | `una vista previa nueva invalida la anterior y lo pendiente` |
| Sin ambas confirmaciones no se aplica | `sin las dos confirmaciones no se aplica` |
| Reintento de vista previa contra reintento idempotente de aplicar | `sin respuesta al aplicar: se reenvía exactamente lo enviado`, `PLAN_CAMBIADO no ofrece reintentar`, `un rechazo definitivo descarta lo pendiente`, `lector ocupado en la vista previa…` |

**Prueba de que detectan el defecto:** reintroducido F1 (un reintento que reenvía la vista previa vigente), fallan 5 de las 10. Restaurado, pasan las 10.

### 19.3 El lector en Linux

**Entorno:**

- imagen del backend construida en local con su `Dockerfile` (Python 3.11.18, `pdfplumber` 0.11.11, Linux 6.18 sobre WSL2), desde una copia limpia de los archivos del repositorio, **sin datos reales**;
- contenedor con los límites de Cloud Run: 512 MiB sin swap y 1 CPU;
- sin red;
- el PDF real, montado de solo lectura al correr, nunca dentro de la imagen;
- cada caso en un proceso nuevo, midiendo el pico de memoria (RSS) del lector y del proceso padre.

| Caso | Resultado | Tiempo | RSS pico del lector | RSS del padre |
|---|---|---|---|---|
| Sintético, 313 filas (11 páginas) | Leído | 0,81 s aislado (0,41 s directo) | 79 MB | 37 MB |
| Sintético, 1000 filas (34 páginas) | Leído | 1,68 s (1,09 s) | 143 MB | 36 MB |
| Sintético, 1500 filas (50 páginas, el máximo) | Leído | 2,06 s (1,70 s) | 189 MB | 37 MB |
| **PDF real** (10 páginas, 313 filas, 2106 unidades) | Leído, igual que en Windows | 1,18 s (0,74 s) | 100 MB | 36 MB |
| Flujo de contenido de 20 MB (archivo de 30 KB) | Rechazado | 0,46 s | 57 MB | — |
| Recurso (fuente) de 30 MB | Rechazado | 0,48 s | 65 MB | — |
| Flujo de objetos de 600 MB (archivo de 598 KB) | Rechazado antes de abrir | 0,50 s (0,07 s directo) | 58 MB | — |
| Topes del proceso lector | `RLIMIT_DATA` 200 MiB y `RLIMIT_CPU` 35 s **aplicados** | — | — | — |
| El lector intenta usar 600 MB | `MemoryError` en el lector; rechazado; el padre sigue | 0,34 s | — | 35 MB |
| Lector colgado (`max_segundos` 2) | Terminado por el padre; «superó el tiempo máximo» | 7,0 s (2 s + 3 s de arranque + margen) | — | — |
| Lector muerto (`SIGKILL`) | «se interrumpió», enseguida | 0,38 s | — | — |
| CPU infinita (`RLIMIT_CPU` 6 s) | El sistema operativo lo termina; rechazado | 6,1 s | — | — |

**Conclusiones locales:**

- el proceso aparte funciona en Linux y los topes de tiempo, memoria y CPU se aplican;
- no quedan procesos vivos después de cada caso;
- el padre no supera 37 MB por la lectura.

**A validar en Cloud Run (E5-A), no se extrapola:**

- **Margen de memoria:**
  - un PDF de 50 páginas lleva al lector a 189 MB de RSS, cerca del tope de datos de 200 MiB;
  - el backend en Cloud Run ya ocupa memoria propia: el pico de la instancia (backend + lector) se mide allá;
  - si hace falta, subir `RMA_PDF_MEMORIA_MB` o la memoria de la instancia, o bajar `MAX_PAGINAS`. El PDF real tiene 10 páginas.
- **CPU:** en Cloud Run la asignación de CPU fuera de una solicitud puede diferir de este contenedor.

### 19.4 Rendimiento local de la conciliación

**Entorno:**

- PostgreSQL local con bases propias marcadas `rma_e45_*`, creadas desde una plantilla con todas las migraciones y borradas al final;
- productos y stock ficticios (stock por `INGRESO` con el trigger del libro);
- PDF sintéticos.

**Latencia local a la base ≈ 0**, así que **estos tiempos no son los del UAT** (DEC-AJ-69).

| Escenario | Páginas | Ajustes | Lectura del PDF (aislada) | Vista previa | Aplicación | Transacción | Productos bloqueados | Consultas de la aplicación | Ingreso concurrente esperó | Lectura de Inventario concurrente |
|---|---|---|---|---|---|---|---|---|---|---|
| 279 sin diferencias | 10 | 0 | 1,08 s | 1,16 s | 0,36 s | 0,36 s | 0,35 s | 26 | 0,40 s | 0,20 s, sin esperar |
| 279 con diferencias | 10 | 278 | 1,01 s | 1,14 s | 1,06 s | 1,06 s | 1,05 s | 33 | 1,10 s | 0,19 s |
| 500 con diferencias | 17 | 499 | 1,33 s | 1,98 s | 1,82 s | 1,82 s | 1,81 s | 33 | 1,88 s | 0,24 s |
| 1000 con diferencias | 34 | 999 | 1,84 s | 3,87 s | 3,32 s | 3,32 s | 3,31 s | 33 | 3,46 s | 0,35 s |

**Lectura:**

- **Consultas:** la cantidad de consultas de la aplicación no crece con los productos (26 o 33: los ajustes, las líneas y los vínculos van en lote). La vista previa usa 5.
- **Tiempo:** crece con el trabajo en Python (plan, regla por ajuste) y con el volumen de los lotes.
- **Concurrencia:** el ingreso concurrente espera a que termine la aplicación y después se registra bien. La lectura de Inventario no espera.
- **Riesgo a medir en el UAT:**
  - en el UAT cada viaje a la base cuesta unos 180 ms (medición anterior del proyecto); 33 consultas suman varios segundos más que acá;
  - con `lock_timeout` de 5 s, una operación de stock concurrente puede recibir 409 reintentable (R-12);
  - **no se extrapola: se mide en E5-A** con el protocolo de §19.10.

**Protocolo de medición en el UAT** (E5-A, con autorización):

1. **Registro de tiempos:** activar el registro de tiempos de la aplicación (log de nivel INFO ya existente: «Conciliación … aplicada»). Agregar, con autorización, una métrica de duración de la transacción y del bloqueo; hoy no existe.
2. **Conciliación sintética:** medir con 279 productos en un entorno aislado (§19.10, E5-A, opción 2): vista previa, aplicación y duración total.
3. **Operación concurrente:** durante la aplicación, un ingreso en otro producto y una lectura de Inventario; registrar las esperas y los 409.
4. **Lector en Cloud Run:** vista previa con el PDF real y con uno sintético de 50 páginas; memoria de la instancia (Cloud Monitoring), tiempo y errores.
5. **Repetición:** tres veces cada medición, informando la mediana y el máximo.

### 19.5 Tamaño del bundle

Construidos los dos con la misma versión de Vite y las mismas dependencias:

| Bundle | JS | gzip |
|---|---|---|
| Base `05f49f3` (`feat/p37-matriz-precios`) | 812,0 kB | 228,9 kB |
| Con la conciliación | 861,8 kB | 242,5 kB |
| **Diferencia** | **+49,8 kB (+6,1 %)** | **+13,6 kB (+6,0 %)** |

**Toda la diferencia es de la conciliación:** es el único cambio del frontend.

**El aviso de Vite (más de 500 kB) ya estaba en la base**, con 812 kB.

**Carga diferida:** el frontend no la usa en ninguna pantalla (no hay `React.lazy` ni `import()`). Con +6 % y sin un patrón existente, **se recomienda no introducirla ahora**. Si se decide dividir el bundle, que sea un cambio general aparte (deuda técnica).

### 19.6 Respaldos y auditoría

**[`RESPALDOS.md`](RESPALDOS.md), sección 7 (nueva):**

- qué se respalda y dónde;
- la restauración de datos y documentos;
- la verificación SHA-256 de cada PDF contra la base;
- el tratamiento de los huérfanos (no limpiar después de volver a un respaldo anterior);
- la fila del cerrojo;
- P2-11 como requisito previo.

**Verificado documentalmente:**

- los scripts de respaldo recorren `rma` sin listas fijas: las cinco tablas entran solas;
- la restauración corre con `session_replication_role = replica`, así que los triggers nuevos no interfieren y conciliaciones, snapshot, vínculos y movimientos vuelven juntos;
- los PDF no están en el `pg_dump`: dependen del versionado del bucket (P2-11).

**Exclusiones en un reinicio del UAT: inconsistencia de auditoría**

- **Hoy:** son maestras y se conservan, pero su auditoría (`cambio_configuracion`, operativa) se vacía. Queda una exclusión con su autor y su fecha de alta en la propia fila, pero sin el historial de cambios ni la traza de la autorización.
- **Contexto:** es la convención de todos los catálogos maestros, pero el PO la marcó como inconsistencia para las exclusiones.

| Opción | Qué cambia | Compatible con el reinicio |
|---|---|---|
| **A (recomendada).** Clasificar `inventario_exclusion` como operativa | Se vacía y se restaura con su auditoría y con las conciliaciones que la usan. Después de un reinicio, los 19 servicios se vuelven a cargar desde la pantalla (auditados) | Sí: es mover el nombre de una lista a otra en `01_reiniciar.sql` y `06_limpiar_e2e.sql`, y agregarla a `02_restaurar.sql` antes de las conciliaciones. La prueba de clasificación sigue igual |
| B. Conservar las exclusiones y también su auditoría | Vaciar `cambio_configuracion` salvo las filas `INVENTARIO_EXCLUSION` | Rompe el `TRUNCATE` uniforme del reinicio: hay que pasar a `DELETE` selectivo |
| C. Conservarlas y registrar un «estado inicial» auditado al reiniciar | Una fila de auditoría por exclusión | Fabrica una auditoría que no ocurrió: **no recomendada** |

**Decidida la opción A** (DEC-AJ-71), implementada y probada: §20.1.

**Hallazgo de la revisión de integración, corregido:**

- **Defecto:** `INVENTARIO_EXCLUSION` no estaba en el enum `EntidadConfiguracion`. La auditoría completa de Configuración (`GET /api/admin/config-changes`) habría respondido 500 en cuanto existiera una exclusión.
- **Corrección:**
  - el valor en el enum del backend y del frontend;
  - el permiso de su auditoría (quien concilia);
  - el comentario de la columna;
  - la prueba `test_la_auditoria_de_configuracion_incluye_las_exclusiones`.

### 19.7 Los 15 SKU pendientes

**Entregable para el PO, fuera del repositorio** (datos comerciales): `datos-catalogo/salida/conciliacion/sku_pendientes_para_decision.md`. Por cada SKU: SKU original, nombre, categoría de origen, cantidad, motivo, clasificación sugerida y opciones.

**Resumen:** 15 SKU y 105 unidades.

| Grupo | Cantidad de SKU |
|---|---|
| Modelos fuera del catálogo maestro (iPhone 7 Plus, Galaxy A11 y A26) | 8 |
| Falta la marca del fabricante | 8 |
| Posibles duplicados | 2 pares |
| Modelo sin evidencia | 1 |
| Cantidad 0 | 1 |

Los grupos se superponen. **No se clasificó nada ni se modificó el catálogo.**

### 19.8 Fecha efectiva del recuento inicial

| Fecha | Valor | Evidencia | Grado |
|---|---|---|---|
| **Generación del PDF** | 30/11/2026 19:40:08 (hora local) | Encabezado y pie del PDF («Generado el»), iguales en las 10 páginas | Firme |
| **Recuento físico** | **Sin evidencia propia** | La tabla maestra dice `fecha_inventario` = 2026-11-30, pero sale del mismo PDF: no es una evidencia independiente | **Pendiente de confirmar con el negocio** |
| **Carga de los saldos en el UAT** | 01/12/2026, alrededor de las 13:07 (hora local) | `datos-catalogo/salida/carga_uat/saldos_aplicada.json` (autorización «saldos iniciales UAT 01/12/2026», 239 INGRESO, 1985 unidades), respaldo previo `uat/20261201T160546Z` y la hora de los archivos | Firme (no se consultó el UAT) |

**No se asume que coincidan.**

- **Qué falta confirmar:** la fecha y hora en que se contó físicamente, si la operación estuvo detenida, y si hubo movimientos en el sistema anterior entre el conteo y la generación del PDF.
- **Por qué importa:**
  - si el conteo fue antes de las 19:40 del 30/11 y hubo movimientos en el medio, la fecha efectiva de `CONC-0000` es la del conteo, con su motivo (DEC-AJ-68);
  - las Órdenes que el UAT tiene desde entonces (OR-000007 a OR-000019, según `ESTADO_PROYECTO.md`) son posteriores a cualquiera de las dos fechas y cuentan como movimientos posteriores.

**`CONC-0000` no se registró.**

### 19.9 Integración

**Rama base:**

- `feat/p37-matriz-precios` = `05f49f3` = la base de `feat/conciliacion-inventario`.
- No hay commits posteriores en ninguna rama local.
- Es lo publicado en el UAT. `mvp-v2` (rama estable) avanza por *fast-forward* hasta ahí.
- Sin `git fetch` (sin red): el estado del remoto es el último conocido.

| Tema | Resultado |
|---|---|
| Migraciones | `20261204000100` es la única posterior a la base. Ninguna otra rama tiene una igual o posterior. Cualquier migración nueva de trabajo en paralelo tiene que ordenarse después. 66 migraciones y 90 tablas |
| Permisos | Solo cambia `INVENTARIO_CONCILIAR`; ninguna otra rama tocó `permisos.py` ni la matriz después de la base |
| Entidades auditadas | La lista de la migración (21 + `INVENTARIO_EXCLUSION`) es la final; ninguna otra rama redefine la restricción. Corregido el enum (§19.6) |
| Scripts de inicialización, restauración y reinicio | Sin cambios en otras ramas. Los de respaldo no tienen listas fijas. `reinicializacion_inventario.py` se niega si una conciliación usa un movimiento marcado: primero reinicializar, después conciliar |
| Inventario y productos | Ninguna otra rama los tocó después de la base. Cambios de comportamiento de esta funcionalidad (no son conflictos): la referencia `INV-INICIAL-…` queda reservada, y la importación del catálogo y `registrar_saldos` toman el cerrojo |
| Reporting (`feat/reporting-google-sheets`) | Divergió antes de la base. Solo agrega archivos; tendrá un conflicto trivial en `ESTADO_PROYECTO.md` |
| Preparación para producción (documentos sin commit en `rt-rma-mvp`, de otro trabajo) | **Desactualizados respecto de esta funcionalidad** (no se modificaron): dicen 63/65 migraciones y 85 tablas, cargan el stock inicial a mano (sin `INV-INICIAL` ni `CONC-0000`, R-9), y no mencionan el prefijo `conciliaciones/`, P2-11, `pdfplumber` ni las variables `RMA_PDF_*`. Hay que actualizarlos antes de producción |
| Repositorio de especificaciones | DEC-AJ-59 a 70 sin colisiones (el máximo en otras ramas es DEC-AJ-58). `business/` del backend corresponde a `620176e`: **hay que volver a sincronizarlo** después de commitear la especificación |

**Plan de commits** (sin ejecutar; cada commit deja un estado que compila y pasa sus pruebas):

*`rt-rma-app`, rama `spec/conciliacion-inventario` (sobre `620176e`):*

| # | Commit | Contenido |
|---|---|---|
| S1 | `spec: conciliación de inventario con el recuento físico (DEC-AJ-59 a 70, ABI-57 a 61)` | `decision-log-v1.4.yaml`, BR-REP-049, FEAT-REP-003 y la matriz regenerada. **Uno solo:** separar por decisión dejaría matrices intermedias que no existieron |

*`rt-rma-mvp`, rama `feat/conciliacion-inventario` (sobre `05f49f3`):*

| # | Commit | Contenido | Por qué así |
|---|---|---|---|
| B1 | `docs: diseño de la conciliación de inventario (discovery, decisiones y plan)` | `docs/ajuste-inventario-pdf-discovery.md`, fila de `AGENTS.md` | Especificación y decisiones primero |
| B2 | `feat(conciliacion): lector del PDF del recuento y motor de la conciliación` | `domain/models/recuento.py`, `integraciones/inventario_pdf.py`, `services/conciliacion_inventario.py`, `pyproject.toml` (`pdfplumber`), `tests/fixtures/recuento_pdf.py`, `tests/test_inventario_pdf.py`, `tests/test_conciliacion_inventario.py` | Sin base de datos: se prueba solo |
| B3 | `feat(conciliacion): persistencia, aplicación atómica, documento original, historial y exclusiones` | La migración, repositorio y almacenamiento, `storage/documentos.py` y `fotos.py`, caso de uso, API, `errores.py`, `main.py`, `contexto.py`, `permisos.py`, el enum de configuración, `inventario.py` e `importacion_productos.py` (referencia reservada y cerrojo), `scripts/conciliacion_inventario.py`, los registros de tablas (`10_esquema.sql`, `test_base_local.py`, scripts de reinicio, `inicializacion_uat.py`), la matriz de permisos y sus pruebas (`test_conciliacion_etapa3.py`, `tests/postgres/test_conciliacion_*`), el README del backend | La migración, los conteos de tablas y las pruebas tienen que ir juntos: separados, la suite falla |
| B4 | `feat(conciliacion): pantalla, historial y exclusiones en Inventario` | Los archivos del frontend y sus dos archivos de prueba | Depende de la API de B3 |
| B5 | `test(conciliacion): pruebas del QA independiente` | `tests/test_qa_etapa3_lector_pdf.py`, `tests/postgres/test_qa_etapa3_conciliacion_postgres.py` | Las correcciones ya están en B2 a B4; acá queda la evidencia del QA |
| B6 | `docs: estado, respaldos, deuda técnica y copia funcional sincronizada` | `ESTADO_PROYECTO.md`, `RESPALDOS.md`, `DEUDA_TECNICA.md`, `business/` exportado desde S1 (`npm run export:functional-copy -- --commit <S1>`), commit esperado y `sincronizacion-funcional.md`, y `traceability/discrepancias-baseline-v1.4.md` (DEC-AJ-59 a 70) | `validate:all` en verde solo con la copia sincronizada |

**Variante con menos commits:** B2+B3 en uno, y B5 dentro de B3, si se prefiere no separar el backend.

**Orden de integración** (cada paso con su autorización):

1. S1 y su push.
2. B1 a B6, con la regresión completa (`pytest`, `ruff`, `tests/postgres`, `npm test`, `npm run build` y `validate:all`).
3. Push de la rama y PR a `mvp-v2`, que avanza por *fast-forward*.
4. Después, reporting (conflicto trivial en `ESTADO_PROYECTO.md`).
5. Los documentos de producción, actualizados, en una rama desde la nueva punta.

**Nada de esto se ejecutó.**

### 19.10 Plan de UAT, en dos subetapas

**E5-A. Validación técnica controlada** (con autorización para cada paso con efecto externo):

| # | Paso | Cómo, sin tocar el inventario operativo |
|---|---|---|
| 1 | Respaldo previo y manifiesto | Job de respaldo como siempre |
| 2 | Versionado del bucket (P2-11) y regla de 30 días | Cambio de configuración del bucket: **recurso cloud, con autorización** |
| 3 | Integrar y publicar | PR a `mvp-v2`; revisión de Cloud Run **etiquetada y sin tráfico** primero; después el tráfico |
| 4 | Migración | `supabase db push` de `20261204000100` (aditiva). Verificar: 66 migraciones, 90 tablas, triggers y permisos de `rma_backend`, la fila del cerrojo, `verificar_integridad()` y `v_conciliacion_inventario` sin diferencias |
| 5 | Permisos con Supabase Auth real | Con cada rol: Administración y Coordinación ven y usan; Técnico y Recepción reciben 403 en la API y no ven la entrada; descarga e historial igual; la auditoría de Configuración con `INVENTARIO_EXCLUSION` |
| 6 | Almacenamiento privado | Aplicar sin la confirmación de recuento completo (`recuento_completo=false`). El backend guarda el PDF y rechaza con `CONFIRMACION_REQUERIDA`: valida la escritura en el bucket **sin aplicar nada**. Después, la limpieza en modo informe lo lista como huérfano |
| 7 | Lector en Cloud Run | Vista previa (no escribe) con el PDF real y con uno sintético de 50 páginas: tiempo, memoria de la instancia y errores |
| 8 | Latencia, bloqueos y concurrencia de **aplicar** | Opción 1 (recomendada): un **entorno aislado** con un proyecto Supabase descartable y una revisión de Cloud Run apuntada a él, con datos sintéticos (crea recursos: **con autorización**). Opción 2: medir solo la aplicación real de E5-B (una sola vez, sin concurrencia provocada) |
| 9 | Integridad | Descarga con huella verificada; verificación SHA-256 de `RESPALDOS.md` §7 |
| 10 | Vuelta atrás | Tráfico a la revisión anterior. La migración es aditiva y no estorba al código anterior (las tablas quedan sin uso). Sin conciliaciones aplicadas, no hay datos que revertir |

**Criterios de aceptación de E5-A:**

- migración y permisos verificados;
- el PDF guardado y verificado en un bucket versionado;
- el lector en Cloud Run dentro de su memoria, con margen documentado;
- tiempos de aplicación y de bloqueo medidos (opción 1) o aceptados para medir en E5-B (opción 2).

**E5-B. Validación funcional con el negocio:**

| # | Paso | Notas |
|---|---|---|
| 1 | Resolver los 15 SKU | Decisión del PO sobre el listado (§19.7). Altas en Productos y saldo inicial de los nuevos **antes** de `CONC-0000` |
| 2 | Confirmar la fecha efectiva del recuento | §19.8 |
| 3 | Cargar las exclusiones de los 19 servicios | Desde la pantalla, auditadas |
| 4 | Registrar `CONC-0000` | **Bloqueante técnico:** la herramienta rechaza los entornos remotos. Habilitarla para el UAT (con respaldo y usuario vinculado obligatorios, como la carga del catálogo) es un cambio de código que hay que autorizar. Vista previa, huella, autorización y respaldo; después, verificar que no quedan ingresos `INV-INICIAL` sin vincular |
| 5 | Vista previa de una conciliación real | Con un **PDF nuevo** del sistema anterior: el de la carga ya está aplicado (`ARCHIVO_YA_APLICADO`) |
| 6 | Revisar las diferencias con el responsable de inventario | Ausentes, ceros, excepciones e indicadores |
| 7 | Aplicar | **Solo con autorización explícita**, con un respaldo inmediatamente anterior |
| 8 | Verificar | Movimientos (uno por producto con diferencia), saldos, `v_conciliacion_inventario`, snapshot, indicadores y descarga del original |

**Criterios de aceptación de E5-B:**

- `CONC-0000` registrada sin crear movimientos y con todos los ingresos vinculados;
- la conciliación real aplicada con el libro conciliado;
- las diferencias reconocidas por el negocio;
- el historial inmutable.

**Recuperación ante incidentes:**

- **Una conciliación aplicada por error:** no se borra (es inmutable). Se corrige con otra conciliación con el recuento correcto (corte posterior) o con ajustes manuales auditados. Restaurar el respaldo es el último recurso: revierte todo lo operado después en el UAT.
- **Falla durante la aplicación:** nada queda aplicado (todo o nada). Reintentar con la misma clave.
- **Documento alterado o faltante:** recuperar la versión del bucket (P2-11).
- **El lector agota la memoria de la instancia:** volver a la revisión anterior y ajustar `RMA_PDF_MEMORIA_MB` o la memoria de Cloud Run.

### 19.11 Pendientes

**Bloquean la integración** (commits, push y merge):

| Pendiente | Estado |
|---|---|
| Autorización de commits, push y merge | Pendiente |
| Commitear la especificación (S1) y sincronizar `business/` (B6) | Plan listo (§19.9) |
| Regresión completa en verde con el código final | §19.12 |

**Bloquean el UAT** (E5-A o E5-B):

| Pendiente | Etapa |
|---|---|
| P2-11: versionado del bucket | E5-A |
| Memoria del lector en Cloud Run (margen con 50 páginas) | E5-A |
| Rendimiento y bloqueos medidos en la nube | E5-A (u opción 2 en E5-B) |
| R-1: los 15 SKU | E5-B |
| Fecha efectiva del recuento inicial | E5-B |
| Herramienta de `CONC-0000` habilitada para el UAT (cambio de código autorizado) | E5-B |
| ~~Decisión sobre las exclusiones en el reinicio~~ | Resuelta: opción A (DEC-AJ-71, §20.1) |

**Bloquean producción, no el UAT:**

- documentos de preparación para producción desactualizados (66 migraciones y 90 tablas, carga inicial con `CONC-0000` en vez de ingresos a mano, R-9, bucket, P2-11, `pdfplumber` y variables `RMA_PDF_*`).

**Deuda técnica** (no bloquea):

| Pendiente | Nota |
|---|---|
| P2-28 | Falla intermitente del pool; no volvió a aparecer |
| Bundle de más de 500 kB | Ya en la base; carga diferida como mejora general |
| Sin `.dockerignore` en el backend | La imagen local se construyó desde una copia limpia. En Cloud Build, conviene excluir `.venv`, cachés y datos locales |
| Enlace a los movimientos de un producto | Cuando Inventario tenga una ruta por producto |
| Métrica de duración de la transacción y del bloqueo | Para el protocolo de §19.4 |

### 19.12 Pruebas de E4.5

| Suite | Resultado |
|---|---|
| Frontend `npm test` | 520 passed (10 de la regresión de F1) |
| `npx tsc --noEmit` y `npm run build` | Sin errores; build correcto (aviso de tamaño ya presente en la base) |
| Backend `ruff check .` | Sin errores |
| Backend unitarias completas | 2592 passed, 29 skipped |
| `tests/postgres` completa | 801 passed, **1 failed**: `test_contexto_fastapi.py::test_todas_las_conexiones_volvieron_al_pool` (P2-28, ver abajo) |
| `rt-rma-app` `validate:v1.4` y `validate` | Verde |
| Lector en Linux (contenedor) y rendimiento local | §19.3 y §19.4 |

**P2-28, con evidencia** (lo pedía DEC-AJ-69):

- **La falla:** la aserción que falla es `pool_available == pool_size`: 6 de 7, 7 de 8 o 5 de 6. Todas las solicitudes ya terminaron su transacción (`simultaneas["ahora"] == 0` pasa): una conexión todavía no volvió al pool cuando se leen las estadísticas.
- **Con la conciliación:** falló sola en 2 de 5 corridas.
- **Con el código base `05f49f3`** (extraído aparte, sin la conciliación): falló en 3 de 5.
- **La conciliación no modifica** `transaccion.py` ni esa prueba.
- **Conclusión:** **es preexistente y ajena a la conciliación**. La causa probable, sin verificar, es que el pool devuelve las conexiones en segundo plano. Sigue como deuda técnica, con la evidencia en `DEUDA_TECNICA.md`.

## 20. Cierre de E4.5 e integración (DEC-AJ-71, 02/12/2026)

Aprobados los resultados de E4.5. Autorizados los commits, la publicación de las ramas y la integración en `mvp-v2`; **no** el despliegue en UAT ni en producción. Decisiones: DEC-AJ-71 (`rt-rma-app` `5a8fd23`).

### 20.1 Exclusiones en el reinicio del UAT: opción A

**Qué cambia** (`supabase/scripts/reinicio_uat/`, scripts que no se ejecutan en el UAT sin autorización):

- `01_reiniciar.sql` y `06_limpiar_e2e.sql`: `inventario_exclusion` pasa de maestra a operativa. El reinicio la respalda y la vacía junto con su auditoría (`cambio_configuracion`), y la limpieza del E2E borra las exclusiones que creó el E2E junto con su auditoría. La fila del cerrojo sigue siendo maestra.
- `02_restaurar.sql`: restaura `inventario_exclusion` antes del snapshot, que la referencia, y junto con su auditoría.
- `03_verificar.sql`: informa las cinco tablas de la conciliación.
- No se conserva una exclusión sin la evidencia de su autorización ni se fabrica una auditoría. Después de un reinicio, los servicios se vuelven a excluir desde la pantalla, auditados.

**Defecto preexistente encontrado y corregido:**

- **El defecto:** `02_restaurar.sql` no incluía `descuento_recalculo`, `detalle_pieza` ni `importacion_precio`, que `01_reiniciar.sql` vacía desde los ajustes funcionales del 24/11/2026.
- **El efecto:** el `TRUNCATE` de `orden` y `detalle` fallaba por sus claves foráneas, así que la vuelta atrás de **cualquier** reinicio fallaba entera, sin cambiar nada.
- **Dónde estaba:** en `05f49f3` y en `origin/mvp-v2`.
- **La corrección:** las tres tablas en la lista, después de las que referencian, y una prueba que exige que `02_restaurar.sql` restaure exactamente las operativas de `01_reiniciar.sql`.

**Pruebas** (sobre bases descartables, con los scripts reales en modo `aplicar`):

| Prueba | Qué verifica |
|---|---|
| `tests/postgres/test_reinicio_exclusiones_postgres.py` (3) | Una exclusión auditada que usa `CONC-0001`: el reinicio la vacía con su auditoría y la guarda en el respaldo; la fila del cerrojo queda; la restauración devuelve exclusión, auditoría, snapshot y Orden idénticos, con la integridad y el libro conciliados. La limpieza del E2E borra la exclusión nueva y su auditoría. Si el E2E cambió una exclusión previa, la limpieza aborta sin borrar nada, como con cualquier fila operativa previa |
| `tests/test_scripts_reinicio_uat.py` (+2) | La restauración cubre todas las operativas; las exclusiones son operativas y se restauran antes del snapshot |
| Mutación | Con la clasificación anterior, fallan 3 de las 4 pruebas nuevas; con la nueva, pasan |

**Adaptaciones de la prueba, no del script:**

- la base local no tiene Supabase: se simulan el registro de migraciones y las cuentas de Auth, como en `ensayar_migracion_integral.py`;
- la prueba usa la cantidad de usuarios de la base (el script exige los 4 del UAT);
- sin el insumo de demostración `INS-001`, el saldo inicial queda vacío;
- una Orden ficticia (ver la observación de abajo).

**Observaciones preexistentes, sin cambiar** (en `DEUDA_TECNICA.md`, P2-29 y P2-30):

- `01_reiniciar.sql` no se puede ejecutar sobre una base **sin Órdenes**: la guarda compara `array_agg` de cero filas (NULL) con la lista revisada.
- `00_exportar.sql` (la copia externa antes del reinicio) no lista las tablas operativas nuevas desde la macroiteración integral, entre ellas las de la conciliación.

### 20.2 Alcance de la integración en `mvp-v2` (verificado con `git fetch`)

- `origin/mvp-v2` está en `77f01ee` (01/12/2026), sin cambios incompatibles: es ancestro de la rama, así que la integración es un avance rápido.
- **La base de la conciliación, `05f49f3` (`feat/p37-matriz-precios`), tiene 33 commits que `mvp-v2` no tiene:**
  - P-35, nombre completo del Tipo en los selectores;
  - «Repuestos necesarios» solo por categoría (DEC-AJ-14 actualizada);
  - P-36, matriz Apple normalizada y la carga de 292 precios;
  - P-37, la matriz editable de precios (DEC-AJ-58), con su orden y su navegación;
  - el importador del catálogo y los saldos iniciales habilitados para el UAT;
  - las herramientas de la limpieza integral del UAT (`inicializar-uat`, `reiniciar-inventario-heredado`, `habilitar_tipos_mesa.py`);
  - su documentación.
- Están publicados en el UAT y en `origin`, pero **sin merge a `mvp-v2`** (lo dice su documentación).
- La conciliación depende de ellos: modifica cinco archivos que esos commits crearon o cambiaron (`importacion_productos.py`, `inicializacion_uat.py`, `configuracion.ts`, `PanelOrdenes.tsx` y `ESTADO_PROYECTO.md`), y usa el catálogo de productos y los saldos iniciales. No se puede integrar sin ellos.
- **Integrar la conciliación en `mvp-v2` incorpora esos 33 commits.** Por la condición de la autorización («si la integración implica incorporar funcionalidades adicionales no autorizadas, detenerse»), la integración en `mvp-v2` queda detenida hasta que se autorice ese alcance.
- La sección 19.9 decía que `mvp-v2` avanzaba «hasta la base» sin haberlo verificado contra el remoto: no hubo `fetch`.

**Sin despliegue automático:**

- los cinco workflows (`seguridad`, `backend`, `postgres`, `frontend`, `funcional`) solo ejecutan pruebas;
- Vercel está desconectado del repositorio;
- [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md): «Ningún push despliega».

### 20.3 Cambios para los documentos de despliegue productivo

Los documentos de preparación de producción se trabajan en otro *worktree* (`rt-rma-mvp`, sin commit) y **no se modificaron**. Lo que su responsable tiene que incorporar:

| Tema | Cambio |
|---|---|
| Migraciones | `20261204000100_conciliacion_inventario.sql`, posterior a todas las de la base: 66 migraciones y 90 tablas en `rma` (no 63/65 y 85). Crea las cinco tablas, los triggers del cerrojo (`insumo` y `inventario_exclusion`), `rma.rechazar_carga_inicial_cerrada()`, la entidad auditada `INVENTARIO_EXCLUSION` y la fila única de `conciliacion_inventario_cerrojo`. Verificar que exista esa fila: sin ella, ninguna conciliación se aplica |
| Permisos iniciales | `INVENTARIO_CONCILIAR` (requiere `INVENTARIO_CONSULTAR`): por defecto Administración y Coordinación, configurable. Se exige también para la descarga del PDF original y para las exclusiones |
| Carga inicial y `CONC-0000` | **Reemplaza la carga manual del stock inicial (R-9).** Los saldos iniciales se registran con `scripts.catalogo_productos registrar-saldos`, que usa la referencia reservada `INV-INICIAL-AAAA-MM-DD` (la base la exige así y la rechaza después de la primera conciliación). Después se registra `CONC-0000` con el PDF del mismo recuento (§20.4). Registrada, no se admiten cargas iniciales nuevas |
| Almacenamiento privado | Los PDF originales van al bucket privado de fotos, prefijo `conciliaciones/<sha256>.pdf`, sin acceso público. La cuenta de servicio del backend necesita crear y leer objetos en ese prefijo (como las fotos) |
| Respaldos | **P2-11 (versionado del bucket y regla de 30 días para las versiones no actuales) antes del primer PDF real.** El `pg_dump` cubre las tablas; el bucket no. Restauración y verificación por SHA-256: [`RESPALDOS.md`](RESPALDOS.md), sección 7 |
| Lector del PDF | Dependencia `pdfplumber` en la imagen. Variables `RMA_PDF_LECTURA_AISLADA=1` (proceso aparte) y `RMA_PDF_MEMORIA_MB=200` ([`app/backend/README.md`](../app/backend/README.md)). Un lector por instancia (`LECTOR_OCUPADO`). Con 512 MiB por instancia, medir la memoria conjunta del backend y del lector con un PDF de 50 páginas antes de habilitar la operación, sin aumentar límites sin decisión (DEC-AJ-71) |
| Inicialización desde una base vacía | 1. migraciones; 2. `inicializacion_produccion referencia` y `administrador`; 3. catálogo de reparaciones; 4. catálogo de productos (`importar`); 5. saldos iniciales (`registrar-saldos`, con la fecha efectiva del recuento); 6. `CONC-0000` con el PDF de ese recuento; 7. verificaciones |
| Validaciones antes de operar | `verificar_integridad()` sin problemas; `v_conciliacion_inventario` concilia; la fila del cerrojo existe; `CONC-0000` registrado con su PDF descargable (verifica el SHA-256); el informe de huérfanos vacío; el lector probado en Cloud Run con un PDF sintético; los permisos con Supabase Auth real; la latencia y la duración del bloqueo medidas con el protocolo de §19.4 |

### 20.4 Propuesta: `CONC-0000` en el UAT y después en producción

**Hoy:** `scripts.conciliacion_inventario` rechaza cualquier entorno remoto antes de conectarse, y guarda el PDF en un directorio local (`--almacen-dir`). **El bloqueo se mantiene** hasta una autorización específica.

**Propuesta** (cambio de código a autorizar, con el patrón ya usado por `scripts.catalogo_productos` en `4df2830`):

1. **Entorno:**
   - admitir un entorno remoto solo si no es de solo lectura y exige respaldo y usuario vinculado (hoy, el UAT);
   - antes de escribir, verificar la URL exacta y la identidad del servidor con una conexión de solo lectura;
   - para producción, además, la entrada de `entornos.json` que hoy no existe.
2. **Operador:** un Administrador activo y vinculado, con `INVENTARIO_CONCILIAR`.
3. **Documento:**
   - en remoto, el PDF se guarda en el almacenamiento configurado del entorno (bucket privado, prefijo `conciliaciones/`), no en un directorio local;
   - se exige P2-11 activo, verificado antes de escribir (versionado del bucket).
4. **Controles que ya tiene:**
   - la huella de la vista previa;
   - la autorización y el respaldo;
   - la coincidencia producto por producto con los ingresos `INV-INICIAL`;
   - la idempotencia;
   - todo o nada.
   - Se agrega una acción de auditoría con la autorización, el respaldo, la huella y el SHA-256 del PDF, en la misma transacción.
5. **Requisitos previos de negocio** (E5-B):
   - los 15 SKU resueltos;
   - la fecha efectiva del recuento confirmada;
   - la vista previa sin excepciones.
6. **Ensayo:**
   - local, con una copia del estado del UAT, antes de la ejecución real;
   - las pruebas de los controles de entorno, sin conectarse.

**Implementada (E5-B.1), aprobada por el PO e integrada en `mvp-v2` el 03/12/2026, sin ejecutar en remoto.** Los controles, las pruebas y la revisión independiente están en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 25.1. Agregados a la propuesta:
- la verificación del respaldo en su bucket (integridad, antigüedad y conteos, repetidos dentro de la transacción);
- el `--sha256` del PDF;
- la fecha con zona;
- el plan validado antes de subir;
- la reconstrucción al corte en el informe.

### 20.5 Pendientes para UAT y producción

| Pendiente | Etapa | Responsable |
|---|---|---|
| Clasificación de los 15 SKU (listado fuera del repositorio, §19.7) | E5-B | Negocio |
| Fecha efectiva del recuento inicial (§19.8) | E5-B | Negocio |
| Registro de `CONC-0000` (requiere §20.4 autorizado) | E5-B | Autorización específica |
| P2-11: versionado del bucket | E5-A | Autorización de recursos |
| Memoria conjunta del backend y del lector en Cloud Run | E5-A | — |
| Permisos con Supabase Auth real | E5-A | — |
| Latencia en Supabase y duración de los bloqueos en la nube; concurrencia real | E5-A | — |
| Documentos de despliegue productivo (§20.3) | Antes de producción | Responsable del despliegue productivo |
| Alcance de `mvp-v2` con los 33 commits de la base (§20.2) | Antes de integrar | PO |

### 20.6 Commits y pruebas del cierre

**Commits** (`feat/conciliacion-inventario`, sobre `05f49f3`):

| Commit | Contenido |
|---|---|
| `f566265` | Este diseño y su fila en `AGENTS.md` |
| `1c50651` | Lector del PDF y motor de la conciliación |
| `4ebc9b8` | Persistencia, aplicación atómica, PDF original, historial, exclusiones, API, migración, scripts del reinicio (opción A y el arreglo de `02_restaurar.sql`) y pruebas |
| `898f492` | Pantalla, historial y exclusiones en Inventario |
| `0e64d35` | Pruebas del QA independiente |
| el siguiente | Estado, respaldos, deuda técnica y `business/` sincronizado con `rt-rma-app` `5a8fd23` |

**Pruebas finales** (02/12/2026, sobre el código de esos commits):

| Prueba | Resultado |
|---|---|
| Frontend (`npm test`) | 520 passed |
| TypeScript y build | Correctos; bundle de 861,80 kB (P2-31) |
| `ruff check .` | Sin errores |
| Backend, unitarias | 2594 passed, 29 skipped |
| `tests/postgres` | 804 passed, 1 failed: `test_todas_las_conexiones_volvieron_al_pool` (P2-28, preexistente; pasa 8 de 8 sola) |
| Reinicio y exclusiones (incluidas arriba) | 9 passed |
| `npm run validate:all` | En verde |

## 21. Perfil de uso (aclaración del PO, 02/12/2026)

**Frecuencia prevista:**

- **Estabilización:** aproximadamente un PDF de recuento por día.
- **Operación normal:** aproximadamente uno por semana.
- **Universo actual:** unos 279 productos.

**Consecuencias para el diseño técnico:**

- **No es una restricción funcional:** no se limita la cantidad de conciliaciones.
- **Prima la simplicidad de la infraestructura.** No se dimensionan pruebas de carga más allá de la operación real. Las pruebas locales de rendimiento y concurrencia (§19.3 y §19.4) se consideran suficientes, complementadas en la nube con:
  - la memoria del backend y del lector en Cloud Run;
  - el tiempo de la vista previa;
  - Supabase Auth;
  - la integridad del almacenamiento;
  - la medición de la aplicación y del bloqueo en una primera conciliación controlada de E5-B.
- **No se crea** un proyecto de Supabase ni un servicio de Cloud Run solo para medir rendimiento, salvo una justificación técnica concreta aprobada por el PO. Análisis y criterios: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 24.6.5.
- **Los controles no se relajan:** atomicidad, cerrojo, concurrencia, idempotencia, seguridad e integridad del inventario siguen iguales. La baja frecuencia no justifica debilitarlos.

## 22. DEC-AJ-72 a 74: conciliación parcial automática y ajuste por cantidad contada (04 al 07/12/2026)

**Decisiones del PO** (registro funcional en `rt-rma-app`; despliegue en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 25):

- **DEC-AJ-74:** una excepción de un producto o de una fila no impide ajustar el resto. Reemplaza el bloqueo total de DEC-AJ-63 **en todo este documento**: donde las secciones anteriores dicen que una de esas excepciones bloquea, rige esta.
- **DEC-AJ-72:** los 15 SKU del recuento inicial sin producto no se incorporan. La declaración manual que preveía se retiró antes de publicarse.
- **DEC-AJ-73:** el ajuste manual de un producto sin lote ni serie se expresa como la cantidad contada.

### 22.1 Conciliación parcial automática

**Bloquean todo** (`BLOQUEANTES` en el motor): `ARCHIVO_YA_APLICADO`, `CORTE_*`, `CARGA_INICIAL_*`, `SIN_CARGA_INICIAL` y `SIN_COINCIDENCIAS` (ninguna fila identifica bien a un producto); además, como hasta ahora, el PDF inválido, los permisos, la confirmación, `PLAN_CAMBIADO` y la persistencia.

**Dejan sin ajustar solo lo que nombran** (línea `EXCEPCION`, con su motivo):

| Excepción | Qué queda sin ajustar |
|---|---|
| `SKU_DESCONOCIDO` | La fila: no tiene producto |
| `SKU_DUPLICADO`, `SKU_AMBIGUO` | Cada fila y **todos** los productos a los que podría corresponder, sin cantidad. No cuentan como ausentes |
| `EXCLUSION_CON_PRODUCTO`, `PRODUCTO_INACTIVO_CON_DIFERENCIA`, `REQUIERE_DETALLE_DE_LOTE`, `FISICO_FINAL_NEGATIVO`, `FISICO_FINAL_BAJO_RESERVADO` | El producto |
| `AUSENTE_SIN_EVIDENCIA` (nueva) | Un producto ausente con stock, si un SKU desconocido o repetido del PDF podría ser él |
| `AJUSTE_MANUAL_POSTERIOR` (nueva) | Un producto con diferencia y un ajuste manual posterior al corte |
| `ALTA_POSTERIOR_CON_STOCK` (nueva) | Un producto contado en el PDF que se dio de alta y movió stock después del corte: pueden ser las mismas unidades, aunque ya se hayan consumido (cuenta que haya movimientos del físico, no su neto; corregido el 08/12/2026) |

- **Ausentes.** La evidencia de que un SKU desconocido **no** es un producto: los dos figuraron, como filas distintas, en el PDF de una conciliación aplicada, y el producto conserva el código con que figuró. Hace falta para **todos** los desconocidos del PDF. Sin nombres parecidos ni entidades nuevas. Los 15 SKU figuran en el PDF del 30/11 junto a los 279 productos: `CONC-0000` da esa evidencia. **Límite:** si el negocio decide que uno de esos SKU **era** un producto existente y unifica los dos bajo el SKU pendiente, el producto figuraría ausente e iría a cero. Primero hay que cambiar el código del producto o corregirlo en el sistema anterior.
- **Ajustes manuales.** El sistema decía 10, se contaron 7 y alguien lo ajustó a 7 antes de aplicar el PDF: el motor tomaba ese ajuste como un movimiento más y dejaba 4. Los ingresos, consumos y reservas posteriores se siguen respetando; los ajustes de otra conciliación no son manuales. **Límite:** un **ingreso** usado para corregir el stock de un producto existente es indistinguible de una recepción, así que se suma. Para corregir se usa el ajuste.
- **Cortes siguientes.** Una excepción no altera las conciliaciones posteriores: el teórico sale del stock y los movimientos de ese momento, no de la conciliación anterior. El mismo PDF no se vuelve a aplicar.
- **`CONC-0000`.** Solo un `SKU_DESCONOCIDO` queda pendiente. Cualquier duda sobre un producto bloquea: después la carga inicial se cierra y su ingreso ya no se podría vincular.
- **Indicadores** (versión 2 de las fórmulas). Los de antes son de lo conciliado. Se agregan la **cobertura** (lo relevante que se concilió, contando como no conciliados los productos en excepción y los SKU sin producto; también en unidades) y la **exactitud mínima** (si todo lo que quedó afuera estuviera mal).

**Migración `20261207000100_conciliacion_excepciones.sql`**, aditiva: el estado `EXCEPCION`, la columna `excepciones` (lista de `{codigo, motivo}`) y las restricciones relajadas solo para ese estado. La base exige el motivo, que no haya físico final (no se ajusta) y que una fila pendiente conserve su SKU y su cantidad. El historial sigue inmutable.

### 22.2 Ajuste por cantidad contada

| Pieza | Qué hace |
|---|---|
| API | El mismo `POST /api/inventory/{id}/adjustments`. Modalidades excluyentes: `diferencia` (como siempre) o `stock_contado` con `stock_fisico_esperado`. Las dos a la vez, ninguna, el esperado sin el contado o el contado con `lote_id` dan 422. Nuevo `observacion`, opcional (hasta 1000 caracteres) |
| Caso de uso | Con el producto bloqueado: el permiso de ingresos y ajustes; un reintento con el mismo `operacion_id` se informa como ya registrado; solo productos sin lote ni serie. Si el físico no es el esperado, `STOCK_CAMBIADO` (409) con el físico, el reservado y el disponible actuales en `error.datos`, sin ajustar. Sin diferencia, se rechaza. Sin `confirmado`, `CONFIRMACION_REQUERIDA` con el efecto, también en los positivos. Después, las reglas de siempre del movimiento operativo (no negativo, no por debajo de lo reservado, reservas intactas, duplicados) |
| Movimiento | El mismo `AJUSTE_POSITIVO` o `AJUSTE_NEGATIVO`, con el stock anterior y el resultante. Las observaciones van a la columna existente `movimiento_inventario.observacion`; el historial las devuelve como `observaciones` |
| Pantalla | Para productos sin lote ni serie, «Ajustar stock» abre «Ajustar inventario»: el físico, el reservado y el disponible que se vieron al abrir; la cantidad contada; la diferencia y el físico y disponible resultantes; el motivo; las observaciones; «Revisar y confirmar», deshabilitado sin diferencia o por debajo de lo reservado; confirmación siempre. Con `STOCK_CAMBIADO`, muestra los valores nuevos y pide confirmar de nuevo (otra operación, otra clave). Los productos con lote o serie siguen con el formulario por diferencia, sin cambios. Si no se pueden leer los saldos, muestra el error con «Reintentar» y no cambia de modalidad |

**Concurrencia:**

- Un ajuste entre la vista previa y la aplicación de una conciliación cambia el plan (`PLAN_CAMBIADO`).
- Durante la aplicación, el ajuste espera el bloqueo del producto y, como el físico cambió, responde `STOCK_CAMBIADO`.
- Antes de `CONC-0000`, un ajuste es un movimiento posterior al corte y el motor lo descuenta.
- Después del corte de un recuento común y antes de aplicarlo, deja al producto en excepción si tiene diferencia (22.1).

### 22.3 Otras correcciones

- **Registro de mediciones** (`app/core/medicion.py`): guardaba la salida estándar del primer uso. Si se cerraba, `logging` imprimía el traceback con el detalle del error en curso. Aparecía como una falla por orden en las suites de PostgreSQL. Ahora usa la salida vigente y, si no puede escribir, no muestra nada.
- **Herramienta de `CONC-0000`:** cierra sus conexiones a la base, también si algo falla.

### 22.4 Pruebas

`tests/test_conciliacion_parcial.py`, `tests/postgres/test_conciliacion_parcial_postgres.py`, `tests/test_ajuste_por_conteo.py`, `tests/postgres/test_ajuste_conteo_conc0000_postgres.py`, `tests/test_medicion_salida.py`, `app/frontend/tests/conciliacion-inventario.test.ts` y `app/frontend/tests/ajuste-conteo.test.ts`.
