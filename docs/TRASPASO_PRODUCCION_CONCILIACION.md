# Traspaso a producción: conciliación de inventario

Para quien prepara el despliegue productivo. Resume lo que la conciliación de inventario (DEC-AJ-59 a 71) agrega al despliegue y enlaza el detalle; no lo repite.

- **Código integrado:** `mvp-v2` en `505d9ea` (02/12/2026, avance rápido desde `77f01ee`). Incluye la conciliación y los 33 commits anteriores de la misma línea (P-35 a P-37, «Repuestos necesarios» por categoría, matriz de precios, importador del catálogo y saldos iniciales, herramientas de limpieza del UAT).
- **Especificación:** `rt-rma-app` `5a8fd23` (`spec/conciliacion-inventario`); `business/` es copia exacta de ese commit.
- **Diseño:** [`ajuste-inventario-pdf-discovery.md`](ajuste-inventario-pdf-discovery.md), en especial las secciones 17, 19.10 y 20.
- **Estado:** sin desplegar en producción.
  - **UAT (03/12/2026):** la migración `20261204000100` está aplicada, y la revisión `00054-xal` (`conc`, `4c4cf31`) está desplegada sin tráfico ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 24.9).
  - **Pendientes:** la validación técnica (E5-A, bloque C) y con el negocio (E5-B).

## 1. Cambios para los documentos de producción

Los documentos de producción se trabajan en otro *worktree* y no se modificaron. Hay que incorporar:

| Documento y lugar | Hoy dice | Pasa a decir |
|---|---|---|
| `DESPLIEGUE_PRODUCCION.md`: el ensayo desde cero, el `db push --dry-run` y las herramientas del respaldo | 63 migraciones, 85 tablas | **66 migraciones, 90 tablas** en `rma`; verificar con la lista de `supabase/migrations/` de `505d9ea` |
| `DESPLIEGUE_PRODUCCION.md`: la carga inicial («stock inicial como ingreso») | Stock inicial cargado como ingreso | Saldos iniciales con `registrar-saldos` y después `CONC-0000` (sección 4 de este documento) |
| Inicialización desde una base vacía | — | El orden de la sección 9 |
| Validaciones antes de operar | — | Las de la sección 9 |
| Respaldos | — | El PDF original no está en el `pg_dump` (sección 6) |

## 2. Migración y tablas

`supabase/migrations/20261204000100_conciliacion_inventario.sql`, posterior a todas las anteriores y aditiva:

- **Tablas nuevas:**
  - `conciliacion_inventario`: la cabecera, con la clave y el SHA-256 del PDF;
  - `conciliacion_inventario_linea`: el snapshot por producto;
  - `conciliacion_inventario_movimiento`: los vínculos con el libro;
  - `inventario_exclusion`: los SKU excluidos, como los servicios;
  - `conciliacion_inventario_cerrojo`: una fila única.
- **Triggers:**
  - el cerrojo sobre `insumo` y `inventario_exclusion`;
  - la inmutabilidad del historial;
  - `rma.rechazar_carga_inicial_cerrada()`, que rechaza un ingreso `INV-INICIAL-…` después de la primera conciliación.
- **Auditoría:** la entidad auditada `INVENTARIO_EXCLUSION`, en `cambio_configuracion`.
- **La fila única de `conciliacion_inventario_cerrojo`:** verificar que exista. Sin ella, ninguna conciliación se aplica (falla sin aplicar nada); se repone con el `insert … on conflict do nothing` final de la migración.

## 3. Permisos

- **`INVENTARIO_CONCILIAR`:**
  - requiere `INVENTARIO_CONSULTAR`;
  - por defecto lo tienen Administración y Coordinación, y se configura desde Configuración;
  - se exige para la vista previa, aplicar, el historial, la descarga del PDF original y las exclusiones.
- **Antes de operar:** verificarlo con cuentas reales de Supabase Auth, una por rol. Técnico y Recepción reciben 403 y no ven la entrada.

## 4. `CONC-0000` y la carga inicial

**`CONC-0000` documenta y vincula; no genera saldos.** Registra el PDF del recuento inicial como la conciliación número cero y vincula, producto por producto, los ingresos de la carga inicial **que ya existen**. No crea ni modifica movimientos de inventario. Si los saldos iniciales no se cargaron antes, o no coinciden con el PDF producto por producto, se rechaza sin registrar nada.

Procedimiento:

1. **Saldos iniciales:** `python -m scripts.catalogo_productos registrar-saldos`, con la fecha efectiva del recuento. Crea los ingresos con la referencia reservada `INV-INICIAL-AAAA-MM-DD`; la base exige ese formato. Esto es lo que genera el stock.
2. **`CONC-0000`:** `python -m scripts.conciliacion_inventario` con el PDF del mismo recuento:
   - vista previa y su huella;
   - autorización y respaldo;
   - la coincidencia con los ingresos `INV-INICIAL`;
   - idempotente y todo o nada.
3. **Verificación:** no quedan ingresos `INV-INICIAL` sin vincular.
4. **Cierre de la carga inicial:** después de `CONC-0000` (o de cualquier conciliación), la base rechaza ingresos `INV-INICIAL` nuevos.

**Habilitación remota (E5-B.1, integrada el 03/12/2026):** la herramienta acepta solo los entornos marcados con `conciliacion_remota` en `entornos.json`: hoy, únicamente el UAT. Guarda el PDF en el bucket privado y verifica el respaldo previo ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), 25.1). **Producción no está habilitada.** Para habilitarla hace falta:

- la identificación inequívoca del proyecto y el entorno desde la base (**P2-35, requisito previo**);
- sus buckets, con P2-11 resuelto en producción;
- la recuperación de un respaldo real con la clave bajo custodia;
- la decisión sobre la huella de contenido en el manifiesto (P2-36). Mientras tanto, se aplica el procedimiento de huellas antes y después del respaldo.

**Requisitos de negocio:** los 15 SKU del PDF sin producto en el catálogo, resueltos; la fecha efectiva del recuento, confirmada; la vista previa, sin excepciones.

## 5. Almacenamiento privado de los PDF

- **Dónde:** en el bucket privado de fotos, con la clave `conciliaciones/<sha256>.pdf`, sin acceso público.
- **La cuenta de servicio del backend:** necesita crear y leer objetos en ese prefijo, como con las fotos.
- **La descarga:** pasa por la API, con `INVENTARIO_CONCILIAR`. Verifica el SHA-256 registrado y queda auditada.

## 6. Versionado del bucket, respaldos y restauración

**P2-11 es obligatorio antes del primer PDF real:** versionado del bucket y una regla que borre las versiones no actuales a los 30 días. En el UAT quedó aplicado y validado el 03/12/2026 (`--versioning` y `{"rule":[{"action":{"type":"Delete"},"condition":{"isLive":false,"daysSinceNoncurrentTime":30}}]}`; [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 24.8): repetir lo mismo en el bucket de producción. El `pg_dump` cubre las cinco tablas, los ajustes y la auditoría; **el PDF no está en el volcado**.

Restauración ([`RESPALDOS.md`](RESPALDOS.md), sección 7):

1. **Datos:** `restaurar.sh` como siempre.
2. **Verificación de la base:** `verificar_integridad()` sin problemas y `v_conciliacion_inventario` conciliada.
3. **Verificación de los documentos:** por cada conciliación, `objeto_clave` existe en el bucket con el `archivo_sha256` registrado. GCS no informa SHA-256: hay que copiar cada objeto y calcularlo.
4. **Huérfanos:** volver a un respaldo anterior deja en el bucket PDF sin fila. No ejecutar la limpieza de huérfanos hasta decidir qué hacer con ellos. La limpieza solo informa, salvo `aplicar=true`.

## 7. Lector del PDF: configuración y límites

**Configuración:**

| Elemento | Valor |
|---|---|
| Dependencia en la imagen | `pdfplumber` (ya en `app/backend/pyproject.toml`) |
| `RMA_PDF_LECTURA_AISLADA` | `1`: el PDF se lee en un proceso aparte, con tiempo máximo y tope de memoria. `0` solo en pruebas |
| `RMA_PDF_MEMORIA_MB` | `200`: tope de memoria de datos del proceso lector |

**Límites del archivo** (`app/backend/app/integraciones/inventario_pdf.py`), que no se configuran:
- 5 MB;
- 50 páginas;
- 6000 palabras por página;
- 30 s de lectura;
- un tope de la estructura comprimida, verificado antes de abrir el archivo.

**Un lector a la vez por instancia:** el segundo pedido recibe `LECTOR_OCUPADO`.

**Medido** en Linux, en un contenedor de 512 MiB con 1 CPU: el PDF real del recuento llevó al lector a 100 MB, y uno sintético de 50 páginas a 189 MB. **Medido en Cloud Run** (UAT, E5-A bloque C; [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 24.10):

- pico del backend, 142 MiB;
- pico del lector: 142 MiB con el PDF real y 205 MiB con el de 50 páginas;
- peor caso simultáneo, unos 348 de 512 MiB (margen de unos 165 MiB);
- sin OOM.

No aumentar límites sin decisión (DEC-AJ-71).

**Lecciones del bloque B en el UAT, para producción:**

- **Restauración con la clave real:** descifrar y restaurar una copia real con la clave privada bajo custodia es **requisito previo** al despliegue productivo (`RESPALDOS.md`, sección 3).
- **Migración y backend se despliegan juntos:** la herramienta de reinicio de las versiones anteriores a la conciliación (`scripts/inicializacion_uat.py` de `5a2f7f3`) se niega a operar con las tablas nuevas. No afecta a la API.
- **Supabase CLI:** `db push` sin terminal interactiva exige `--yes`.
- **Fin de línea:** `git archive` en Windows con `core.autocrlf=true` sube el código con CRLF. Es inocuo, pero si se quiere el mismo contenido que el repositorio, usar `git -c core.autocrlf=false archive`.

## 8. Validación en la nube (E5-A): cerrada en el UAT

Resultados en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 24.8 a 24.10:

- permisos reales por rol;
- almacenamiento privado con el SHA-256 verificado;
- memoria y tiempos en Cloud Run;
- concurrencia (el lector se serializa sin errores).

En producción se repiten con B1, después de agregar el destino de producción por decisión aparte. Pendiente para E5-B: la latencia y la duración de los bloqueos al aplicar (B7, sección 24.7.4).

## 9. Inicialización desde una base vacía y validaciones antes de operar

**Orden:**

1. Migraciones: las 66.
2. `inicializacion_produccion referencia` y `administrador`.
3. Catálogo de reparaciones.
4. Catálogo de productos (`scripts.catalogo_productos importar`).
5. Saldos iniciales (`registrar-saldos`), con la fecha efectiva del recuento.
6. `CONC-0000` con el PDF de ese recuento. Requiere habilitar la herramienta en remoto, que está sin autorizar.
7. Exclusiones de los servicios, desde la pantalla, auditadas.
8. Validaciones.

**Validaciones antes de operar:**

- `verificar_integridad()` sin problemas;
- `v_conciliacion_inventario` conciliada;
- existe la fila del cerrojo;
- `CONC-0000` registrada, con todos los ingresos `INV-INICIAL` vinculados y su PDF descargable con el SHA-256 verificado;
- el informe de huérfanos vacío;
- el lector probado en Cloud Run con un PDF sintético;
- los permisos probados con Supabase Auth real;
- la latencia y la duración del bloqueo medidas;
- P2-11 activo.

## 10. Deuda técnica que afecta procedimientos operativos

Detalle en [`DEUDA_TECNICA.md`](DEUDA_TECNICA.md).

| Id | Qué | Afecta |
|---|---|---|
| P2-11 | El bucket sin versionado | La protección del PDF original. **Bloqueante antes del primer PDF real** |
| P2-29 | `01_reiniciar.sql` aborta sobre una base sin Órdenes | Los reinicios del UAT. Resolver antes de depender de ese procedimiento en un entorno compartido |
| P2-30 | `00_exportar.sql` no lista las tablas operativas nuevas, entre ellas las de la conciliación | La copia externa antes de un reinicio. Resolver antes de depender de ella |
| P2-28 | Falla intermitente de una prueba del pool de conexiones | Solo el CI y las pruebas locales; no es un procedimiento operativo |
| P2-31 | Bundle del frontend de 862 kB | El tiempo de la primera carga; no es un procedimiento operativo |
| P2-35 | El servidor no confirma el proyecto ni el entorno a la herramienta de `CONC-0000` | **Requisito previo** a habilitarla en producción |
| P2-36 | El manifiesto del respaldo guarda conteos, no una huella del contenido | La verificación del respaldo de `CONC-0000`; mitigada con huellas antes y después del respaldo |
