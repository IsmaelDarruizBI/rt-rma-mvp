# Precios Apple: normalización para el importador existente

Prepara la carga de los precios de reparación por modelo Apple (DEC-AJ-12) con la importación masiva que ya existe (DEC-AJ-13, Configuración → Importar precios). No cambia backend, frontend ni base de datos. **No escribe en ninguna base ni llama a la API:** lee archivos locales y escribe archivos locales, fuera del repositorio.

El diagnóstico y las decisiones pendientes están en [`docs/pendientes-producto.md`](../../docs/pendientes-producto.md), P-36.

## Qué hace

1. **`proponer`:** lee la matriz del negocio y una instantánea del catálogo, y escribe las plantillas de correspondencias:
   - cada fila de la matriz con su código `MOD-…`;
   - cada columna con su código `TR-…`.

   Solo completa una coincidencia exacta y única, como `PROPUESTA_EXACTA`. Todo lo demás queda `PENDIENTE`: modelos agrupados, nombres distintos y columnas con varias variantes posibles (por ejemplo, Cambio de batería, que tiene Apple y Apple-express).
2. **Revisión humana:** se marca cada línea `CONFIRMADA` o `IGNORAR`. Solo se usa lo `CONFIRMADA`.
3. **`normalizar`:** arma la tabla normalizada, separa lo importable de lo que requiere una decisión y escribe la matriz en el formato del importador. Después la verifica con la misma vista previa del importador (`previsualizar`), contra la instantánea.

Usa las reglas del importador sin copiarlas: los importes con `parsear_importe`, los Tipos importables con `es_tipo_importable`, y la planilla con `escribir_csv` y `escribir_xlsx`.

## Archivos de entrada

Todos fuera del repositorio, en `C:\Users\isma_\repositorios-rt\datos-catalogo\precios_apple\entrada\`.

| Archivo | Quién lo provee | Estado |
|---|---|---|
| Matriz Apple original (`.xlsx` o `.csv`), sin editar | El negocio: pestaña «Precios APPLE» de su hoja de Google, exportada como CSV (el enlace no va en el repositorio) | `precios_apple_20261201.csv`, del 01/12/2026. Se exporta de nuevo el día de la carga |
| Forma de la matriz | Revisión de la matriz | Encabezado en la fila 2, modelos en la columna A, importes con coma de miles (`--formato-importes miles-coma`) |
| Instantánea del catálogo del UAT (`catalogo_uat_AAAAMMDD.json`, de [`catalogo_uat.sql`](catalogo_uat.sql)) | Consulta de solo lectura | Hay una del 01/12/2026. Se repite el día de la carga |
| Correspondencias revisadas (`correspondencia_modelos.csv` y `correspondencia_columnas.csv`) | `proponer` y la revisión del negocio | Confirmadas el 01/12/2026 en `correspondencias_20261201/`. Las propuestas originales están en `propuesta_original/` |

## Procedimiento

Desde la raíz de `rt-rma-mvp`, con el entorno del backend (`app/backend/.venv`). `D` es la carpeta de datos, fuera del repositorio.

```bash
D=../datos-catalogo/precios_apple
PY=app/backend/.venv/Scripts/python.exe

# 1. Instantánea del catálogo (solo lectura). Correrla desde la raíz del
#    repositorio, que ya tiene supabase/, y guardar la salida en D.
npx -y supabase@3.1.0 db query --remote=pcdnmhzwhzymznojndrn --read-only \
  --output-format json -f herramientas/precios_apple/catalogo_uat.sql \
  < /dev/null > "$D/entrada/catalogo_uat_AAAAMMDD.json"

# 2. Plantillas de correspondencias.
#    Opcional: --hoja NOMBRE, --fila-encabezado N, --filas-encabezado 2
#    y --columna-modelo A. Para la hoja del negocio: --fila-encabezado 2.
$PY herramientas/precios_apple/normalizar_precios.py proponer \
  --matriz "$D/entrada/<matriz>.xlsx" \
  --catalogo "$D/entrada/catalogo_uat_AAAAMMDD.json" \
  --salida "$D/correspondencias"

# 3. Revisión: en las dos plantillas, marcar CONFIRMADA o IGNORAR.
#    catalogo_referencia.csv lista los MOD y TR válidos.

# 4. Normalización y verificación con la vista previa del importador.
$PY herramientas/precios_apple/normalizar_precios.py normalizar \
  --matriz "$D/entrada/<matriz>.xlsx" \
  --catalogo "$D/entrada/catalogo_uat_AAAAMMDD.json" \
  --correspondencias "$D/correspondencias" \
  --salida "$D/normalizacion_AAAAMMDD" \
  --fila-encabezado 2 --formato-importes miles-coma
```

**Formato de los importes (`--formato-importes`):**

- `importador` (por defecto): las reglas del importador. Acepta `80.000,50` y `80000.50`, y rechaza `80,000` por ambiguo.
- `miles-coma`: el formato de la hoja de Google del negocio, con coma para los miles y punto para los decimales (`$67,800` o `$38,400.00`).
  - Solo acepta ese patrón. Cualquier otro texto, como `80.000` o `1.000,50`, queda `NO_RECONOCIDO`.
  - Lee el importe visible, sin inferir decimales ocultos.
  - El valor original se conserva siempre en `valor_original`.

**Reglas de la revisión (paso 3):**

- **Modelo agrupado** (por ejemplo «iPhone 12 / 12 Pro»): una línea por cada `MOD`, con la misma `etiqueta_matriz`, y cada una `CONFIRMADA` por separado solo si el negocio confirma que el precio vale para ese modelo.
- **Columna ambigua:** batería (Apple o Apple-express), limpieza (externa, interna o «Limpieza y mantenimiento») y cámara (principal, frontal o vidrio). Queda `PENDIENTE` hasta que el negocio diga a qué `TR` corresponde. No se deduce del nombre: una propuesta exacta de limpieza también se confirma con el negocio.
- **Columnas que no son precios** (notas, totales) y **filas que no son modelos** (títulos de sección): `IGNORAR`.

## Salida (en `--salida`)

| Archivo | Contenido |
|---|---|
| `precios_normalizados.csv` | Todos los registros: una fila por celda y por modelo de su fila |
| `importables.csv` | `IMPORTABLE` (precio nuevo o que cambia) y `SIN_CAMBIO` |
| `requieren_decision.csv` | `REQUIERE_DECISION`, con su motivo |
| `celdas_ignoradas.csv` | El contenido de las filas y columnas marcadas `IGNORAR`. No se importa, pero se conserva |
| `matriz_importable.csv` y `.xlsx` | La matriz para Configuración → Importar precios: `MOD-…` en filas y `TR-…` en columnas, solo con precios importables |
| `resumen.json` | Huellas SHA-256 de la matriz, del catálogo y de las correspondencias; el formato de los importes; conteos; los importables sin compatibilidad activa (tiene que estar vacío); resultado de la vista previa local; `lista_para_vista_previa_uat` |

**Columnas de cada registro:**

- celda, fila y columna de la matriz;
- etiqueta y código `MOD` del modelo, y su nombre en el catálogo;
- encabezado de la columna, código `TR`, Tipo de Reparación y Variante;
- `valor_original` tal como está en la matriz, y `precio` (solo si es un importe);
- `estado_comercial`: `PRECIO`, `CERO`, `CONSULTAR`, `NO_HAY`, `NO_TIENEN`, `FALTA`, `VACIO` o `NO_RECONOCIDO`;
- `compatibilidad_activa` (`SI`/`NO`) y `precio_actual_uat`;
- `estado_validacion` y `motivo`.

**Estados de validación:**

| Estado | Cuándo |
|---|---|
| `IMPORTABLE` | Precio mayor que 0, fila y columna confirmadas, Tipo importable, modelo Apple vigente y compatibilidad activa |
| `SIN_CAMBIO` | Lo mismo, con el precio igual al vigente |
| `REQUIERE_DECISION` | CONSULTAR, NO HAY, falta, 0 o un texto no reconocido; correspondencia sin confirmar o ambigua; sin compatibilidad activa; celda combinada; modelo o `TR` repetidos |
| `SIN_EFECTO` | Celda vacía: el importador no la modifica y la combinación queda sin precio. También NO TIENEN en un modelo sin compatibilidad (no tiene la pieza). NO TIENEN con compatibilidad activa queda en `REQUIERE_DECISION` |

Nunca se convierte un texto (CONSULTAR, NO HAY, NO TIENEN, falta) en un precio ni se crea una compatibilidad. Un precio sin compatibilidad activa queda en `REQUIERE_DECISION`: se guardaría, pero el trabajo no se ofrece para ese modelo.

**Códigos de salida:**

- `0`: correcto, o sin precios importables;
- `1`: la vista previa local no coincide con lo esperado (errores, un conteo distinto de nuevos y actualizados, o un importable sin compatibilidad activa);
- `2`: una entrada inválida, por ejemplo un código confirmado que no existe o una salida dentro del repositorio.

## Después: carga en el UAT (con autorización explícita para cada paso)

1. Repetir la instantánea del catálogo y `normalizar` el mismo día, con `lista_para_vista_previa_uat: true`.
2. Revisar `requieren_decision.csv` con el negocio. Lo que se decida se resuelve en la matriz o en las correspondencias, y se vuelve a normalizar.
3. Con un usuario de Administración (`PRECIOS_GESTIONAR`), en Configuración → Importar precios: subir `matriz_importable.xlsx` y ver **solo la vista previa**. Tiene que tener 0 errores, y los nuevos y actualizados tienen que coincidir con `resumen.json`.
4. Respaldo del UAT, autorización y «Aplicar».
5. Verificar:
   - una fila en `importacion_precio`;
   - los cambios con su `importacion_id` en `historial_precio`;
   - `precio_tipo_modelo` igual a lo importable;
   - huellas de las Órdenes sin cambios;
   - una nueva vista previa da 0 cambios.
6. En «+ Trabajo» de una Orden de prueba: «Cambio de batería — Apple — $ …» para un modelo con precio y «Sin precio para este modelo» para uno sin precio.

## Pruebas

Con datos ficticios, desde la raíz del repositorio:

```bash
app/backend/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider herramientas/precios_apple
app/backend/.venv/Scripts/python.exe -m ruff check --config app/backend/pyproject.toml herramientas/precios_apple
```
