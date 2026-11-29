# Catálogo de reparaciones: Tipo → Variante → Modelo

Fuente de verdad del catálogo de reparaciones y de su carga inicial. Decisiones DEC-AJ-31 a 34 en `rt-rma-app`, rama `spec/ajustes-funcionales`. Rama `feat/ajustes-funcionales-uat`, con commits locales y sin push, integración ni despliegue (27/11/2026). Iteración 2 (27/11/2026): matriz aprobada completa, 405 compatibilidades Apple, herramienta lista para el listado Multimarca y plan para los tipos anteriores.

## 1. Modelo

| Nivel | Qué es | Dónde vive | Código |
|---|---|---|---|
| 1. Tipo de Reparación | Qué trabajo se hace: «Cambio de batería» | `rma.clase_reparacion` (nueva) | `CR-001` |
| 2. Variante de Reparación | Modalidad y familia de equipos: Apple, Apple-express, Multimarca | `rma.variante_reparacion` (nueva), con `alcance_marca` (`APPLE` u `OTRAS_MARCAS`) | `APPLE`, `APPLE_EXPRESS`, `MULTIMARCA` |
| Tipo + Variante | La unidad que se vende y se ejecuta: «Cambio de batería · Apple-express» | `rma.tipo_reparacion` (existente), con `clase_reparacion_id` y `variante_reparacion_id`, única por (clase, variante) | `TR-NNN` |
| 3. Modelo de Equipo | El modelo normalizado: «Apple iPhone 13» | `rma.modelo_equipo` (existente) | `MOD-NNNN` |
| Compatibilidad | Tipo + Variante + Modelo: si el trabajo se ofrece para ese modelo | `rma.compatibilidad_reparacion` (nueva), única por (Tipo + Variante, modelo), se desactiva | Clave «TR-010/MOD-0012» |

Cada combinación Tipo + Variante es una fila del Tipo de Reparación que ya existía. Así no se duplica ninguna entidad, y lo que ya colgaba del Tipo de Reparación sigue igual, ahora por variante:

| Lo existente | Relación | Cambia |
|---|---|---|
| Precio único o por modelo (`precio_tipo_modelo`, DEC-AJ-12) | Por Tipo + Variante y modelo | No. Una variante nueva nace con precio por modelo sin precios (pendiente) |
| Importación de precios (DEC-AJ-13) | Las columnas son los `TR-…` con precio por modelo | No. Las variantes nuevas aparecen como columnas. Multimarca sigue fuera de la importación (P-16) |
| Insumos necesarios y requisitos por categoría (DEC-AJ-14) | Por Tipo + Variante | No. Se editan desde el detalle del Tipo |
| Compatibilidad de insumos (`insumo_compatibilidad`) | Independiente | No. Que la pieza sirva no decide si se ofrece el trabajo, y al revés |
| Mesas (`mesa_tipo_reparacion`) | Por Tipo + Variante | No |
| Puntaje y garantías | Por Tipo + Variante | No. La variante nueva nace con puntaje 0 (sin definir) y los plazos generales 90/30 |
| Detalles, versiones y copias (`detalle_version`) | Guardan el `TR-…` y una copia del nombre, precio, puntaje y garantía | No. Lo registrado no se revisa |
| Reservas y consumo | Por insumo del Detalle | No |
| Permisos | Los de Tipos de reparación (`TIPO_REPARACION_*`); la carga, `CONFIGURACION_ADMINISTRAR` | Se agregan rutas a la matriz |
| Tipos anteriores (sin clase) | Heredados: «Pendientes de migrar» si están activos; si no tienen historial se pueden depurar (sección 14) | Se ofrecen para cualquier modelo mientras estén activos |

## 2. Reglas

- **Compatibilidad** (DEC-AJ-32). La regla está en un solo lugar: `app/services/compatibilidad.py`, que el frontend repite en `compatibilidad.ts`.
  - Tipo sin clasificar: se ofrece para cualquier equipo.
  - Tipo + Variante con modelo técnico en la Orden: solo si el modelo tiene una compatibilidad vigente.
  - Sin modelo técnico identificado: no se inventa ninguna compatibilidad. Se admite por el circuito explícito si la marca del equipo es la de la variante (Apple y Apple-express, solo Apple; Multimarca, el resto). El precio queda manual autorizado o pendiente.
  - El backend la exige al agregar o redefinir un trabajo: PROC-REP-070, 075, 127 y 128, la evaluación 183 y el trabajo que agrega Recepción. El rechazo es 409 `TRABAJO_INCOMPATIBLE`.
- **Lo registrado no cambia.** Excluir un modelo, cambiar el modelo de la Orden o desactivar un Tipo no toca los trabajos existentes; solo deja de ofrecerse para trabajos nuevos.
- **Compatibilidades Apple:** producto de cada Tipo con variante Apple o Apple-express por los 27 modelos Apple. Solo se generan donde el Tipo tiene esa variante, y quedan editables y desactivables.
- **Compatibilidades Multimarca:** salen solo de los catálogos reales de cada clase, nunca de un producto cartesiano. El listado de módulos (Samsung, Motorola, Xiaomi, LG) es solo de Cambio de módulo · Multimarca. Las descripciones originales se conservan sin cambios y separadas de los modelos normalizados. Un registro puede cubrir varios modelos, y dos repuestos del mismo modelo no se fusionan.
- **Sin valores inventados.** No se cargan precios, puntajes, garantías particulares ni insumos. Apple-express no cambia la prioridad ni la cola.
- **Tipo desactivado:** sus variantes dejan de ofrecerse, sin perder su vigencia propia.

## 3. Migración

`supabase/migrations/20261127000100_catalogo_reparaciones.sql`, aditiva e idempotente:

- crea `variante_reparacion`, `clase_reparacion` (con la secuencia `codigo_cr_seq` y el prefijo `CR` en `siguiente_codigo`), `compatibilidad_reparacion` y `carga_catalogo_reparaciones`, que es inmutable;
- agrega a `tipo_reparacion` las columnas `clase_reparacion_id` y `variante_reparacion_id`, que van juntas, con un índice único por (clase, variante); «Otros» no se clasifica;
- agrega a `cambio_configuracion` las entidades `CLASE_REPARACION`, `VARIANTE_REPARACION` y `COMPATIBILIDAD_REPARACION`.

Ningún dato existente cambia y el esquema queda en 84 tablas. No se aplicó en el UAT. En `rma_validacion` se aplicó el 27/11/2026, sin cargar el catálogo: las Órdenes y los Tipos existentes no cambiaron.

## 4. Archivos de carga

Están en `app/backend/app/datos/catalogo_reparaciones/` y se versionan con LF (la huella de la carga se calcula sobre esos bytes).

| Archivo | Contenido |
|---|---|
| `tipos_reparacion.json` | Variantes y Tipos `CR-001` a `CR-015`, con su denominación de origen (el texto de la matriz aprobada, sin modificar), las variantes de cada uno y de dónde salen |
| `modelos.csv` | Modelos normalizados (`marca`, `modelo`, `variante`), la denominación pedida y el grupo. Los 27 Apple llevan `APPLE_INICIAL` y ya existían en el catálogo técnico, así que no se crean |
| `equivalencias_origen.csv` | Cada denominación original del listado, sin modificar, con su Tipo, variante, marca, modelos normalizados (separados por `\|`), números de modelo del fabricante, tipo de repuesto, calidad, marco, estado, observación e `insumo_id`. Estados: `APROBADA`, `REVISAR`, `AMBIGUA` o `DESCARTADA`. Solo las aprobadas generan compatibilidades. `insumo_id` queda vacío: es el vínculo futuro con el catálogo de insumos (`INS-…`); no se crean SKU ni stock |
| `compatibilidades.csv` | Lo genera `generar`. La columna `incluir` (si/no) es editable y se conserva al regenerar |
| `pendientes_revision.csv` | Lo genera `generar`: las equivalencias para revisar (REVISAR o AMBIGUA) con su motivo y los posibles duplicados. No se edita a mano; `validar` comprueba que esté al día |
| `origen/` | Los listados tal como se reciben (TXT, CSV o XLSX) y su `LEEME.md`. Hoy, solo los cinco ejemplos de módulos Multimarca de los pedidos |

## 5. Script

`app/backend/scripts/catalogo_reparaciones.py`, desde `app/backend`:

```powershell
.venv\Scripts\python -m scripts.catalogo_reparaciones validar [--informe informe.json]
.venv\Scripts\python -m scripts.catalogo_reparaciones generar
.venv\Scripts\python -m scripts.catalogo_reparaciones proponer LISTADO.txt|.csv|.xlsx --tipo CR-002 --variante MULTIMARCA --repuesto Módulo [--columna NOMBRE] [--escribir]
.venv\Scripts\python -m scripts.catalogo_reparaciones cargar [--api http://127.0.0.1:8000] [--usuario ADMIN-001] [--aplicar] [--informe informe.json]
```

- **`validar`**, sin conexión. Revisa:
  - códigos únicos;
  - modelos, denominaciones y combinaciones sin repetir;
  - referencias;
  - registros de origen repetidos (exactos: error) o posibles duplicados (difieren en mayúsculas, espacios o barras: advertencia, no se fusionan);
  - descripciones de repuesto usadas como modelo;
  - que la marca corresponda a la variante;
  - que cada compatibilidad del listado tenga una equivalencia aprobada;
  - que `compatibilidades.csv` y `pendientes_revision.csv` coincidan con lo que generan los otros archivos.

  Informa errores, advertencias, denominaciones pendientes y cantidades (por marca, modelos propuestos y aprobados, modelos cubiertos por varios repuestos). Termina con 1 si hay errores.
- **`proponer`:** lee el listado completo tal como se recibe (TXT, CSV o XLSX, primera hoja; la columna con `--columna` o una llamada `descripcion_original`, `descripcion`, `producto` o `detalle`; si no, la primera) y propone una equivalencia por cada denominación nueva:
  - conserva la descripción exacta;
  - identifica la marca (SAM, SAMSUNG, MOTO, MOTOROLA, XIAOMI, XIA, LG);
  - separa los modelos agrupados con «/» y completa el prefijo cuando hace falta («11 4G/11S» → «Redmi Note 11 4G», «Redmi Note 11S»);
  - separa la variante del repuesto (calidad: INCELL, OLED, SVC, PREMIUM, ORI…; marco) y, en Samsung, el número de modelo (A325F);
  - cuenta los repetidos exactos (en el listado o ya cargados) y marca los posibles duplicados;
  - deja todo en `REVISAR` o `AMBIGUA` (marca desconocida, red 4G/5G sin número de modelo, sin modelo). Nunca aprueba.
- **`cargar`:**
  1. valida los archivos;
  2. pide la vista previa a `POST /api/admin/repair-catalog/load/preview`;
  3. con `--aplicar`, aplica con `POST /api/admin/repair-catalog/load`, todo o nada.

  Crea solo lo que falta y no modifica lo existente: una diferencia o una compatibilidad desactivada a mano se informa como advertencia. Si se repite la carga, no se duplica nada ni se registra otra. Rechaza cualquier backend que no sea local (127.0.0.1 o localhost).

## 6. Lo que genera la carga inicial

Matriz funcional aprobada (iteración 2, 27/11/2026):

| Tipo | Denominación de origen | Variantes |
|---|---|---|
| CR-001 Cambio de batería | CAMBIO DE BATERIA | Apple, Apple-express, Multimarca |
| CR-002 Cambio de módulo | CAMBIO DE MODULO | Apple, Multimarca |
| CR-003 Tapa trasera | TAPA TRASERA | Apple |
| CR-004 Cámara principal | CAMARA PRINCIPAL | Apple |
| CR-005 Cámara frontal | CAMARA FRONTAL | Apple |
| CR-006 Limpieza externa | LIMPIEZA EXTERNA | Apple |
| CR-007 Limpieza interna | LIMPIEZA INTERNA | Apple |
| CR-008 Pin de carga | PIN DE CARGA | Apple |
| CR-009 Parlante auricular | PARLANTE AURICULAR | Apple |
| CR-010 Vidrio de cámara | VIDRIO DE CAMARA | Apple |
| CR-011 Flex power | FLEX POWER | Apple |
| CR-012 Flex botón volumen | FLEW BOTON VOLUMEN (error tipográfico del origen; se usa el nombre canónico que ya existía) | Apple |
| CR-013 Flex proximidad | FLEX PROXIMIDAD | Apple |
| CR-014 Botón home | BOTON HOME | Apple |
| CR-015 Placa de carga | PLACA DE CARGA | Multimarca |
| CR-016 Diagnóstico (VAL-35) | DIAGNOSTICO | Apple, Multimarca |
| CR-017 Limpieza y mantenimiento (VAL-35) | LIMPIEZA Y MANTENIMIENTO | Apple, Multimarca |

| Qué | Cantidad |
|---|---|
| Variantes | 3 (Apple, Apple-express, Multimarca) |
| Tipos de Reparación | 17 (15 de la matriz y 2 de VAL-35) |
| Tipos + Variante | 22: 16 Apple, 1 Apple-express y 5 Multimarca |
| Modelos | 27 Apple, ya existentes (ninguno nuevo) |
| Compatibilidades Apple | 459 generadas (17 combinaciones Apple o Apple-express × 27 modelos); 433 incluidas: 379 de la matriz, sin cambios, y 54 de Diagnóstico y Limpieza y mantenimiento |
| Compatibilidades Multimarca | 0: falta el listado completo y ninguna equivalencia está aprobada |
| Precios, puntajes, garantías particulares, insumos | 0: quedan pendientes |

Las tres variantes Multimarca (batería, módulo y placa) quedan sin modelos hasta que se aprueben equivalencias de sus catálogos reales. El listado de módulos es solo de Cambio de módulo · Multimarca: no genera compatibilidades de batería ni de placa.

**Para revisar después de la carga:** el producto genera Botón home para los 27 modelos, aunque del iPhone X en adelante los iPhone no tienen botón home (de los 27, solo el iPhone 8 Plus lo tiene). No se excluyó nada sin aprobación: las combinaciones que no correspondan se excluyen en Configuración (o con `incluir=no`).

## 7. Registros Multimarca y pendientes de normalización

No está el listado completo de módulos Multimarca: no está en el repositorio ni entre los archivos de la sesión. Se procesaron solo los cinco ejemplos de los pedidos (`origen/ejemplos_modulos_multimarca.txt`), que no son el catálogo completo:

| Marca | Registros |
|---|---|
| Samsung | 2 |
| Motorola | 1 |
| Xiaomi | 1 |
| LG | 1 |

12 modelos únicos propuestos, 0 aprobados; 0 repetidos exactos; 0 posibles duplicados; 0 modelos cubiertos por más de un repuesto.

| Denominación original | Propuesta | Estado | Duda |
|---|---|---|---|
| `SAM A35 INCELL C/MARCO` | Samsung Galaxy A35 | REVISAR | Confirmar el nombre normalizado |
| `SAMSUNG A32 4G A325F SVC OLED c/MARCO` | Samsung Galaxy A32 4G, número de modelo A325F | REVISAR | Confirmar el nombre |
| `MOTO G04/G04S/G24/E14 PREMIUM c/MARCO` | Moto G04, G04s, G24 y E14 | REVISAR | Un registro con cuatro modelos |
| `XIAOMI REDMI NOTE 11 4G/11S SVC OLED C/MARCO` | Redmi Note 11 4G y Redmi Note 11S | AMBIGUA | «11 4G» puede ser el Redmi Note 11 global o el Redmi Note 11 4G de China |
| `LG K42/ K52/ K62/ K62 PLUS ORI` | LG K42, K52, K62 y K62 Plus | REVISAR | Un registro con cuatro modelos |

## 8. Pantallas

- **Configuración → Tipos de reparación:**
  - Tabla por Tipo: código, Tipo, variantes, modelos compatibles, precio (configurado, parcial, pendiente o sin variantes, sobre los modelos compatibles), estado y «Ver detalle».
  - Búsqueda por código o nombre, sin distinguir acentos; filtros por variante, precio y estado.
  - «Nuevo Tipo de reparación».
- **Detalle del Tipo,** en ocho secciones, cada una por variante:
  1. información general;
  2. variantes (agregar o desactivar);
  3. modelos compatibles (incluir o excluir, solo de la marca de la variante, con su origen);
  4. precios: la grilla, limitada a los modelos compatibles;
  5. insumos necesarios: el editor existente, por categoría de pieza o insumo concreto con cantidad;
  6. Mesas;
  7. puntajes;
  8. garantías.
- **Tipos heredados (VAL-35, DEC-AJ-43):** ya no hay «Tipos sin clasificar» ni alta de tipos sueltos. Los heredados activos aparecen en «Pendientes de migrar», con sus acciones, hasta que se migren, se desactiven o se depuren. Los inactivos y «Otros» (TR-OTROS), en «Consulta: tipos anteriores no vigentes y reservados». Eliminar un Tipo lo quita también de las Mesas.
- **«+ Trabajo»** y los demás selectores de trabajos (revisión, evaluación, adicional y redefinición):
  - toman el modelo del equipo de la Orden, sin volver a pedirlo;
  - muestran solo lo compatible, agrupado por Tipo con sus variantes y el precio de la combinación;
  - sin precio, siguen el circuito del precio manual autorizado;
  - avisan si el modelo no está identificado o si no hay trabajos compatibles.

Rutas nuevas: `GET /api/admin/repair-catalog`, `POST /api/admin/repair-classes`, `PUT /api/admin/repair-classes/{codigo}`, `POST /api/admin/repair-classes/{codigo}/variants`, `PUT /api/admin/repair-types/{codigo}/compatible-models` y la carga (`/api/admin/repair-catalog/load` y su `/preview`). Sus permisos están en `tests/test_matriz_permisos.py`.

## 9. Pruebas

- **Backend unitarias:** `tests/test_catalogo_reparaciones.py`, 21 pruebas: archivos versionados (15 Tipos, 18 combinaciones, 405 compatibilidades Apple), denominación de origen, unicidad, referencias, registros repetidos y posibles duplicados, respaldo de compatibilidades, generación idempotente, archivo de pendientes, lectura del listado en TXT, CSV y XLSX sin modificarlo, propuesta de normalización (números de modelo de Samsung, LG con espacios), `insumo_id`, solo backend local, la regla de compatibilidad y la importación sin variantes Multimarca.
- **PostgreSQL:** `tests/postgres/test_catalogo_reparaciones_postgres.py`, 11 pruebas:
  - migración aditiva;
  - carga en vista previa, aplicación e idempotencia;
  - la carga no sobrescribe lo configurado a mano;
  - con errores no aplica nada;
  - solo Administración aplica la carga;
  - «+ Trabajo» con modelo compatible, incompatible y sin modelo;
  - precio de la combinación;
  - integridad de lo registrado;
  - Configuración auditada y eliminación;
  - un Tipo desactivado no ofrece sus variantes;
  - una variante no lleva precio de un modelo de otra marca.
- **Frontend:** `tests/catalogo-reparaciones.test.ts`, 9 pruebas.
- **Resultados del 27/11/2026:**
  - backend completo en JSON: 2326 pasan y 29 se saltean;
  - PostgreSQL de las 19 suites afectadas: 196 de 196, y 22 de 22 al repetir catálogo, importación y precio por modelo después de la guarda de precios;
  - pruebas SQL del esquema: 3 de 3;
  - frontend: 369 de 369, typecheck limpio y compilación correcta;
  - `ruff check .`, `validate:all` y `validate:v1.4` en verde.

- **Iteración 2 (27/11/2026):**
  - unitarias del catálogo, de consultas y de la matriz de permisos: 223 de 223;
  - PostgreSQL del catálogo: 11 de 11, con los conteos nuevos;
  - frontend: 369 de 369, sin cambios de código;
  - `validar` (0 errores, 0 advertencias, 5 pendientes), `generar` (405 compatibilidades y 5 pendientes), `proponer` sobre los cinco ejemplos (2 propuestas nuevas, 3 ya estaban) y `cargar` en vista previa contra `rma_validacion` (ver la sección 10), con la base sin cambios en sus conteos antes y después;
  - `ruff check .`, `validate:all` y `validate:v1.4` en verde.

  Dos pruebas existentes se ajustaron, y las dos son inventarios: la cantidad de consultas de catálogos registradas (`test_e3_sql_y_ajustes.py`, de 22 a 25) y la lista de tablas del esquema (`supabase/tests/10_esquema.sql`, de 80 a 84). La matriz de permisos suma las rutas nuevas. No se ejecutaron `tests/postgres` completo, E2E ni la validación manual en un navegador.

## 10. Cargar y validar en local

Sobre `rma_validacion`, con PostgreSQL local en `127.0.0.1:54329`. **Aplicada el 27/11/2026** con los vínculos aprobados (DEC-AJ-38), carga `8c45c023-c474-462e-9310-1c0afe3817f9`, después de un respaldo recuperable (`rma_validacion_respaldo_20261128`, copia completa con `CREATE DATABASE … TEMPLATE`). Resultado:

- 3 variantes, 15 Tipos, 16 Tipos + Variante nuevos y 2 reutilizados (TR-003 → Cambio de batería · Apple y TR-004 → Cambio de módulo · Apple), 27 modelos existentes y 379 compatibilidades; 0 errores;
- repetirla: «Sin cambios», sin registrar otra carga;
- Órdenes, trabajos y sus versiones, piezas, eventos, documentos, precios por modelo, requisitos, insumos y Mesas: huellas idénticas a las del respaldo. Los 9 tipos anteriores, iguales salvo la clasificación de TR-003 y TR-004;
- TR-003 y TR-004 conservan nombre, 35 precios, 1 requisito, 1 insumo, EST-001 y su historial, con 27 compatibilidades cada uno;
- sin duplicados; Botón home solo en el iPhone 8 Plus (MOD-0002);
- [`03_verificacion_carga.sql`](../supabase/scripts/catalogo_uat/03_verificacion_carga.sql) sobre `rma_validacion`: `correcta`.

Pasos (para repetirla en otra base local):

1. Migración: ya está aplicada (27/11/2026). Si se recrea la base con `crear_base_validacion.ps1`, se aplica sola.
2. Backend local sobre `rma_validacion` (`RMA_PERSISTENCIA=postgres`) **con el código actual**: un backend iniciado antes de esta etapa no tiene las rutas de la carga (responde 404) y hay que reiniciarlo.
3. Validar los archivos: `.venv\Scripts\python -m scripts.catalogo_reparaciones validar`. Esperado: 0 errores, 0 advertencias y 5 pendientes.
4. Vista previa: `.venv\Scripts\python -m scripts.catalogo_reparaciones cargar --vinculos app/datos/catalogo_reparaciones/vinculos/rma_validacion.json`. Sin vínculos (una base nueva): 3 variantes, 15 Tipos, 18 Tipos + Variante, 27 modelos y 379 compatibilidades, sin errores ni advertencias.
5. Aplicar, con aprobación: el mismo comando con `--aplicar`. Repetirlo debe responder «Sin cambios».
6. En la aplicación:
   - Configuración → Tipos de reparación muestra los 15 Tipos; el detalle de Cambio de batería, sus tres variantes y 27 modelos en Apple.
   - En una Orden con un iPhone 13, «+ Trabajo» ofrece las 15 combinaciones Apple, con «Sin precio para este modelo», más los tipos anteriores.
   - En una Orden con un modelo fuera de los 27 (por ejemplo, iPhone 16e o «iPhone 18 · Prueba local»), las variantes Apple no aparecen.
7. Volver atrás: la carga no se borra (las filas no se eliminan). Se desactivan los Tipos desde Configuración o se recrea `rma_validacion`.

## 11. Pendiente y riesgos

- **Falta el listado completo de módulos Multimarca** (y los catálogos Multimarca de baterías y demás piezas). Cuando llegue: copiarlo en `origen/`, correr `proponer … --escribir`, revisar y aprobar a mano en `equivalencias_origen.csv` (y agregar los modelos aprobados a `modelos.csv` con el grupo `MULTIMARCA`), correr `generar`, `validar` y `cargar`. El script no necesita cambios.
- **Valores no definidos:** precios, puntajes, garantías particulares e insumos por reparación quedan para una segunda carga. La estructura ya los admite por Tipo + Variante.
- **Tipos anteriores sin clasificar:** TR-003 y TR-004 ya están vinculados en `rma_validacion` (DEC-AJ-38). El resto se resuelve con la depuración de VAL-35 (sección 14): TR-005 y TR-006 se pueden eliminar, TR-001 queda bloqueado por su historial, TR-002 ya no existe y TR-007 y TR-008 esperan la decisión ABI-54. No hay vínculo automático, para no sobrescribir lo configurado.
- **Botón home para 27 modelos:** ver la sección 6.
- **Importación de precios Multimarca:** sigue fuera (P-16).
- **Unicidad sin distinguir mayúsculas:** la garantiza la aplicación (`casefold`). La base, con locale C, no pasa a minúsculas las letras acentuadas.

La conciliación de los modelos con el catálogo maestro (RMA, Ventas y Productos RT) está en [`catalogo-modelos-maestro.md`](catalogo-modelos-maestro.md).

## 12. Tipos de reparación anteriores en `rma_validacion`

**27/11/2026:** aprobada (DEC-AJ-38) y aplicada en `rma_validacion` (sección 10). La reutilización de TR-003 y TR-004 (opción B) está implementada como vínculos explícitos por entorno (`--vinculos`), con vista previa de los registros afectados. Las 26 compatibilidades de Botón home sin botón quedan excluidas (`incluir=no`). Detalle y estado en [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), secciones 2 y 3.

Inventario del 27/11/2026, de solo lectura. Son datos ficticios: TR-001 y TR-002 vienen de la carga de desarrollo y TR-003 a TR-008, de `cargar_datos_validacion.py`. En el UAT los tipos son otros: el inventario hay que repetirlo en cada entorno antes de cualquier transición.

| Tipo anterior | Uso | Configuración | Corresponde a | Grado |
|---|---|---|---|---|
| TR-001 Cambio bateria iPhone 14 | 6 trabajos en 5 Órdenes | Precio único 80.000, puntaje 10, 1 insumo previsto, EST-001 | CR-001 · Apple, solo iPhone 14 | Parcial: un solo modelo y precio único |
| TR-002 Cambio de placa iPhone 14 | Sin uso | Precio único 120.000, puntaje 20, EST-001 | Ninguno (Placa de carga es Multimarca y es otra pieza) | Sin equivalente |
| TR-003 Cambio de batería | 5 trabajos en 4 Órdenes | Por modelo, 35 precios, puntaje 10, 1 insumo previsto, 1 requisito, EST-001, 45 cambios auditados | CR-001 · Apple | Equivalente |
| TR-004 Cambio de módulo | 1 trabajo en 1 Orden | Por modelo, 35 precios, puntaje 15, 1 insumo previsto, 1 requisito, EST-001, 45 cambios auditados | CR-002 · Apple | Equivalente |
| TR-005 Cambio de flex de carga | Sin uso | Por modelo, 36 precios, puntaje 12, 1 requisito, EST-001 | CR-008 Pin de carga · Apple | Probable: confirmar con el negocio |
| TR-006 Cambio de cámara trasera | Sin uso | Por modelo, 19 precios, puntaje 12, 1 requisito, EST-001 | CR-004 Cámara principal · Apple | Probable: confirmar (los modelos con varias cámaras traseras) |
| TR-007 Diagnóstico | Sin uso | Precio único 15.000, puntaje 5, EST-001 | Ninguno: no es una reparación del catálogo | Sin equivalente |
| TR-008 Limpieza y mantenimiento | Sin uso | Precio único 20.000, puntaje 5, EST-001 | CR-006 Limpieza externa o CR-007 Limpieza interna · Apple | Ambiguo: uno anterior para dos nuevos |
| TR-OTROS | Sistema | — | — | No se toca |

Todos tienen garantías 90/30 y ninguno está clasificado. Lo que se perdería si se desactivaran sin más: los precios por modelo (125 en total), los insumos previstos y requisitos, los puntajes y la habilitación en EST-001, porque las variantes nuevas nacen sin nada de eso. Las Órdenes no pierden nada en ningún caso: cada trabajo guarda su Tipo y la copia de nombre, precio, puntaje y garantía.

**Plan de transición propuesto (pendiente de aprobación; nada se aplicó):**

1. Aprobar la carga y aplicarla en `rma_validacion` (sección 10).
2. Elegir, para cada tipo con equivalente (TR-003, TR-004 y, si se confirman, TR-005 y TR-006):
   - **A. Desactivar el anterior** cuando la variante nueva tenga su precio y su configuración. Simple y sin código nuevo. En `rma_validacion` alcanza, porque los precios son ficticios. Recomendado para este entorno.
   - **B. Reutilizarlo:** vincular el `TR-…` anterior a su Tipo + Variante en lugar de crear uno nuevo, y conservar precios, insumos, Mesas, puntaje y su historial. Exige una decisión nueva y una operación explícita y auditada que hoy no existe (vincular solo si la combinación no tiene ya un `TR-…`, y nunca cambiar el Tipo de los trabajos registrados). Recomendado para el UAT o producción si los tipos anteriores tienen precios o insumos reales.
3. TR-001: desactivarlo después de cargar el precio del iPhone 14 en CR-001 · Apple. No se vincula, porque es de un solo modelo y de precio único.
4. TR-002, TR-007 y TR-008: reemplazado por VAL-35 (sección 14). TR-002 ya se eliminó desde Configuración. TR-007 y TR-008 tienen ahora su Tipo general (CR-016 y CR-017) y la variante está pendiente (ABI-54).
5. Ninguna Orden histórica cambia de Tipo ni pierde información, con cualquiera de las opciones.

## 13. Carga en el UAT: herramienta aislada (implementada; nunca ejecutada en el UAT)

La herramienta está implementada y probada en local (28/11/2026). **No se ejecutó contra el UAT:** ni el inventario ni la carga. Cada ejecución en el UAT requiere una autorización explícita, que la de implementar no da. **No se asume que los Tipos del UAT coinciden con los de `rma_validacion`:** según el registro del despliegue del 20/11/2026, en el UAT TR-001 a TR-003 vienen de la carga de desarrollo, TR-004 a TR-009 son catálogos «Ficticio E2E» inactivos y existe TR-OTROS ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 12.1).

### 13.1 Por qué no alcanza `cargar`

- `cargar` solo admite un backend local (DEC-AJ-33) y no envía sesión.
- Un backend local apuntado a la base del UAT necesita autenticación `supabase` ([`autenticacion.md`](autenticacion.md)), así que `cargar` recibiría 401.
- No se agrega un importador remoto: la ruta HTTP de la carga sigue siendo solo la local.

### 13.2 La herramienta

`scripts/carga_entorno.py`, con dos subcomandos de `scripts.catalogo_reparaciones`:

```bash
# Solo lectura: los Tipos del entorno y su conciliación con el catálogo.
python -m scripts.catalogo_reparaciones inventario --entorno uat-lectura --informe inventario.json [--propuesta vinculos-propuestos.json]

# Vista previa (no escribe) y, con la autorización explícita, la carga.
python -m scripts.catalogo_reparaciones cargar-base --entorno uat --usuario <USR-…> [--vinculos vinculos/uat.json] --informe previa.json
python -m scripts.catalogo_reparaciones cargar-base --entorno uat --usuario <USR-…> [--vinculos vinculos/uat.json] --aplicar --huella <huella de la vista previa> --autorizacion "<referencia>" --respaldo uat/<marca> --informe carga.json
```

| Requisito | Cómo se cumple |
|---|---|
| Sin endpoint HTTP | Usa la aplicación (`aplicar_carga`) con una conexión directa. No agrega rutas |
| Entornos permitidos | Solo los de [`entornos.json`](../app/backend/app/datos/catalogo_reparaciones/entornos.json): `rma_validacion` (local), `uat` (carga, con `rma_api` por el pooler en modo transacción) y `uat-lectura` (solo inventario, con `rma_respaldo`, rol sin escritura). Producción no está. Cualquier otro nombre se rechaza sin conectarse |
| Identificación del destino | La URL sale **solo** de `RMA_CARGA_DATABASE_URL` (nunca de un argumento ni de un archivo). Tiene que coincidir con el entorno en host, puerto, base y usuario; el usuario del pooler lleva el ref del proyecto. Después el servidor tiene que responder con la base y el rol esperados. Remoto, solo con TLS `verify-full`. Ningún mensaje ni informe incluye la contraseña |
| Autenticación y autorización | Credencial de la base (la del entorno) más un usuario de Administración del entorno, activo, con `CONFIGURACION_ADMINISTRAR` y, en el UAT, con su cuenta vinculada |
| Vista previa obligatoria | Sin `--aplicar` solo muestra. Corre en una transacción `READ ONLY` que además se revierte: la base rechaza cualquier escritura, incluido un bloqueo de filas |
| Huella verificable | La huella de la vista previa cubre el plan (archivos y vínculos) y todo lo que la carga haría en la base. `--aplicar` exige esa huella; si la vista previa actual no coincide, no aplica. Se vuelve a comprobar dentro de la transacción, antes de escribir (`VISTA_PREVIA_DISTINTA`) |
| Referencia de autorización | `--autorizacion` es obligatoria. `--respaldo` es obligatorio donde el entorno lo exige (el UAT) |
| Transaccional | Todo en una transacción `SERIALIZABLE`: ante una falla o una escritura concurrente no queda nada. Las secuencias de códigos sí pueden avanzar (no son transaccionales): esos códigos se saltean y no se reutilizan |
| Idempotencia | Repetida, responde «Sin cambios» y no registra otra carga |
| Auditoría | `carga_catalogo_reparaciones` (inmutable) guarda la huella del plan, el usuario y un resumen con la herramienta, el entorno, el destino (sin contraseña), la autorización, el respaldo, la huella de la vista previa y el archivo de vínculos. Cada alta y cada vínculo, en `cambio_configuracion` |
| Verificación posterior | Una vista previa repetida sin cambios; conteos de control iguales a los previos (Órdenes, versiones de trabajos, precios por modelo, integridad); [`03_verificacion_carga.sql`](../supabase/scripts/catalogo_uat/03_verificacion_carga.sql) `correcta` |
| No sobrescribir lo manual | La carga solo crea lo que falta. Lo existente que difiere se advierte y no se toca: la advertencia es parte de la huella que se autoriza. Un Tipo existente solo se reutiliza desde un archivo de vínculos **aprobado** (`aprobacion.referencia`) y del **mismo entorno**. La propuesta del inventario no está aprobada, y la carga la rechaza |

**Hallazgo corregido al implementarla:** la vista previa de los vínculos (DEC-AJ-38) consultaba las referencias del Tipo con `SELECT … FOR UPDATE`, la consulta de la eliminación de catálogos. En una transacción de solo lectura eso falla, y en la ruta HTTP la vista previa tomaba un bloqueo innecesario. Ahora usa una consulta sin bloqueo; la eliminación sigue bloqueando.

### 13.3 Inventario (solo lectura)

[`01_inventario_tipos.sql`](../supabase/scripts/catalogo_uat/01_inventario_tipos.sql) sirve con las 42 migraciones de hoy y con las 58. Devuelve:

- cada Tipo con su uso (Órdenes y versiones), precio, precio por modelo y los modelos con precio, insumos previstos, requisitos, Mesas y clasificación (cuando existen);
- los modelos y los códigos de Administración, sin datos personales.

La herramienta lo corre en una transacción `READ ONLY` y le agrega, por Tipo, las **correspondencias posibles** (por nombre, contra los 17 Tipos del catálogo; en Diagnóstico y Limpieza y mantenimiento, sin marca en el nombre ni precios de modelos Apple, no elige variante: ABI-54) y los **conflictos de reutilización**:

- del sistema («Otros»);
- inactivo;
- catálogo de prueba del E2E;
- ya clasificado;
- la combinación ya tiene su Tipo (después de una carga);
- corresponde a varios Tipos del catálogo;
- dos Tipos para la misma combinación;
- nombra un modelo;
- precio único;
- precios de modelos fuera de los compatibles.

Estados posibles: `POSIBLE`, `REVISAR`, `NO_VINCULAR` y `SIN_CORRESPONDENCIA`. Probado sobre una base con 42 migraciones (los Tipos de desarrollo: TR-001 → CR-001/APPLE para revisar, porque nombra el iPhone 14 y tiene precio único) y sobre una con 58.

**No se obtuvo el inventario del UAT:** en esta sesión no hay un acceso seguro y autorizado. La herramienta necesita la credencial de `rma_respaldo` (o de `rma_api`) en `RMA_CARGA_DATABASE_URL`, y traerla de Secret Manager a esta sesión la expondría. Lo corre la persona responsable, con la credencial solo en su sesión:

```powershell
$env:RMA_CARGA_DATABASE_URL = (gcloud secrets versions access latest --secret <secreto de rma_respaldo> --project rosariotecno-460217)
.venv\Scripts\python -m scripts.catalogo_reparaciones inventario --entorno uat-lectura --informe inventario-uat.json --propuesta vinculos-uat-propuesta.json
Remove-Item Env:RMA_CARGA_DATABASE_URL
```

### 13.4 Procedimiento en el UAT

> **Reemplazado para UAT 1 (DEC-AJ-44, 29/11/2026):** en el UAT no se reutilizan Tipos. El catálogo se carga dentro de la inicialización limpia (`inicializar-uat`, [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «RC5»), sin vínculos. Este procedimiento queda para otro entorno con datos anteriores.

1. **Requisito:** UAT 1 desplegado, con las 60 migraciones ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13).
2. **Inventario** (sección 13.3), con autorización.
3. **Vínculos del UAT:**
   - revisar el análisis y la propuesta;
   - escribir `vinculos/uat.json` con `"entorno": "uat"` y, solo después de la aprobación del usuario, `aprobacion.referencia`;
   - no vincular Tipos inactivos ni «Ficticio E2E».
4. **Respaldo:** `gcloud run jobs execute rt-rma-respaldo-db … --wait`, anotando la copia `uat/<marca>` ([`RESPALDOS.md`](RESPALDOS.md)).
5. **Vista previa:** `cargar-base` sin `--aplicar`.
   - Revisar: 17 Tipos, 22 combinaciones (con los vínculos, menos las vinculadas, que se informan aparte), 433 compatibilidades, los vínculos con lo que conserva cada Tipo, las advertencias y 0 errores.
   - Anotar la huella.
6. **Autorización explícita** del usuario, con esa huella.
7. **Aplicar:** el mismo comando con `--aplicar --huella --autorizacion --respaldo`. Con la base o los archivos cambiados, se niega.
8. **Verificación:** la herramienta la hace sola y termina con `CORRECTA` o `CON DIFERENCIAS`. El informe queda como evidencia.
9. Entre los pasos 4 y 8: no sincronizar Ventas ni Productos RT y no correr E2E. Nunca cargar entre `05_linea_base_e2e.sql` y `06_limpiar_e2e.sql`: las tablas del catálogo son maestras y la limpieza abortaría.

### 13.5 Recuperación de la carga

- **Las filas no se borran** (triggers sin borrado). Sin Órdenes con los Tipos nuevos, la vuelta atrás lógica es desactivarlos desde Configuración, junto con sus compatibilidades.
- **Los Tipos vinculados** quedan clasificados: no hay una operación para desclasificarlos. Siguen funcionando, pero solo para sus modelos compatibles.
- **Si hace falta volver al estado anterior a la carga:** se restaura el respaldo del paso 4 con la estrategia de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13.2, que dice qué se pierde.
- **La versión anterior del código** (`0b63047`) lee y lista los Tipos clasificados (ensayado).

## 14. VAL-35: depuración y reorganización del catálogo (28/11/2026)

Decisiones DEC-AJ-42 y DEC-AJ-43; pendientes ABI-54 a ABI-56 (`rt-rma-app`). Implementado en local y ensayado solo en copias descartables. **No se aplicó en `rma_validacion` ni en el UAT.**

### 14.1 Diagnóstico y Limpieza y mantenimiento

- `tipos_reparacion.json`: CR-016 «Diagnóstico» y CR-017 «Limpieza y mantenimiento», cada uno con Apple y Multimarca. Llevan `sin_variante_por_defecto`: el inventario no elige la variante de un Tipo existente sin evidencia de marca.
- `generar`: 54 compatibilidades Apple nuevas (27 por Tipo); 433 incluidas. Las 379 anteriores no cambian: el archivo solo agrega filas al final, y en la copia ensayada las 379 son idénticas fila por fila a las de `rma_validacion`.
- Multimarca queda sin filas de compatibilidad: no se generan compatibilidades ficticias. Desde DEC-AJ-47 (ABI-55, sección 15.4), Diagnóstico y Limpieza y mantenimiento · Multimarca tienen la compatibilidad general «cualquier modelo no Apple».
- Las cuatro combinaciones nacen sin precio, puntaje, insumos ni garantías propias: el precio queda «Pendiente de definición».
- La carga sigue idempotente. En una base que ya tenía el catálogo, suma solo lo que falta: 2 Tipos, 4 combinaciones y 54 compatibilidades. Queda registrada como una carga más; repetirla no registra otra. Por eso [`03_verificacion_carga.sql`](../supabase/scripts/catalogo_uat/03_verificacion_carga.sql) ahora exige al menos una carga, no exactamente una. `modelo_equipo` no cambia.

### 14.2 TR-007 y TR-008 (resuelto: opción C, DEC-AJ-46)

> **Decidido el 29/11/2026:** opción C. Se usan las cuatro combinaciones de CR-016 y CR-017, sin copiar precios, puntajes ni insumos, y TR-007 y TR-008 se depuran (sección 15).

En `rma_validacion` son Tipos sin clasificar, activos, con EST-001, un precio único (15.000 y 20.000, ficticios) y ningún trabajo. No se vinculan por defecto. Alternativas:

| Opción | Qué hace | Conserva | Riesgo |
|---|---|---|---|
| A | Vincularlos a Apple (`vinculos/rma_validacion.json`, DEC-AJ-38) | Código, precio único, puntaje, garantías y Mesa | Multimarca nace vacío; el precio único no sirve en una combinación que cobra por modelo |
| B | Vincularlos a Multimarca | Lo mismo | Apple nace vacío |
| C | Usar las cuatro combinaciones nuevas y depurar TR-007 y TR-008 | Nada (no tienen historial) | Hay que cargar precio, puntaje y Mesa en las combinaciones nuevas |
| D | Copiar su configuración a las dos variantes | Todo, duplicado | Exige una regla de negocio: qué precio y qué garantía valen para cada variante |

Mientras no se decida, siguen en «Pendientes de migrar» y la carga crea las combinaciones nuevas sin precio. Sin datos reales en este entorno, C es la más simple; en el UAT, primero el inventario.

### 14.3 Depuración de Tipos heredados

Migración [`20261130000100_depuracion_tipos_heredados.sql`](../supabase/migrations/20261130000100_depuracion_tipos_heredados.sql) (aditiva; la 18 pendiente en el UAT):

- `rma.diagnosticar_tipo_heredado(codigo)`, de solo lectura, devuelve un estado:
  - `NO_EXISTE`;
  - `BLOQUEADO`: reservado (TR-OTROS), clasificado o con historial;
  - `ELIMINABLE`.

  Separa la **configuración propia** (Mesas, compatibilidades, precios por modelo, requisitos e insumos previstos) del **historial**: trabajos, piezas elegidas o cualquier otra referencia. Recorre todas las claves foráneas hacia el Tipo y hacia su configuración, también las compuestas, así que una tabla nueva que lo referencie bloquea en lugar de quedar huérfana.
- `rma.depurar_tipo_heredado(codigo, usuario, motivo)`:
  - bloquea el Tipo, lo vuelve a diagnosticar y solo si es `ELIMINABLE` borra su configuración y el Tipo;
  - verifica que lo borrado sea lo diagnosticado y lo audita (`cambio_configuracion`, entidad `TIPO_REPARACION`);
  - no hace nada si el Tipo no existe y lo rechaza si está bloqueado;
  - sin cascada: una referencia que aparezca en el medio hace fallar la transacción entera.
- Los precios por modelo y los requisitos siguen sin borrarse fuera de esa depuración, y solo se borran los del Tipo que se depura. El backend sigue sin `DELETE` sobre esas tablas.
- La auditoría y el historial de precios (una vista sobre la auditoría, con el código en texto) se conservan. Los códigos TR salen de una secuencia que no retrocede: un código eliminado no se reasigna.

Herramienta (`scripts/carga_entorno.py`, mismas garantías que `cargar-base`, sección 13.2):

```bash
# Vista previa (no escribe): estado, configuración e historial de cada Tipo, y la huella.
python -m scripts.catalogo_reparaciones depurar-tipos --entorno <entorno> --usuario <ADMIN> --tipos TR-… TR-… --informe previa.json
# Con la autorización explícita:
python -m scripts.catalogo_reparaciones depurar-tipos --entorno <entorno> --usuario <ADMIN> --tipos TR-… TR-… --aplicar --huella <huella> --autorizacion "<referencia>" [--respaldo <copia>]
```

- **Entorno y destino:** solo los de `entornos.json`, con la URL de `RMA_CARGA_DATABASE_URL`. `uat-lectura` se rechaza.
- **Usuario:** de Administración, activo y, en el UAT, con cuenta vinculada.
- **Huella:** cubre el entorno y, por Tipo, su nombre, estado, configuración e historial. Si algo cambió, no se aplica. Se vuelve a calcular dentro de la transacción `SERIALIZABLE`, antes de borrar.
- **Todo o nada:** si un Tipo pedido está `BLOQUEADO`, no se elimina ninguno. Un Tipo `NO_EXISTE` se informa y no cambia nada.
- **Verificación posterior:** Órdenes y versiones de trabajos iguales; precios por modelo reducidos exactamente en los borrados; `verificar_integridad()` vacío; los Tipos pedidos ya no existen.
- **Los códigos se verifican por nombre en la vista previa:** no se supone que un `TR-…` sea el mismo en otro entorno.

### 14.4 Inventario de `rma_validacion` y ensayo en una copia descartable

Respaldo previo: `rma_validacion_respaldo_val35`, una copia completa con `CREATE DATABASE … TEMPLATE`. Ensayo sobre `rma_val35_copia`, otra copia de `rma_validacion`, con la migración 18.

| Tipo | Estado | Qué se borraría / qué lo bloquea |
|---|---|---|
| TR-001 Cambio bateria iPhone 14 (inactivo) | **BLOQUEADO** | 6 versiones de trabajos en 5 Órdenes. Configuración: EST-001 y 1 insumo previsto. Queda en la consulta |
| TR-002 | NO_EXISTE | Ya se eliminó desde Configuración |
| TR-005 Cambio de flex de carga | ELIMINABLE | EST-001; 36 precios por modelo (MOD-0001 a MOD-0036); 1 requisito (CAT-005 × 1). Se conservan 37 registros de historial de precios y 9 de auditoría |
| TR-006 Cambio de cámara trasera | ELIMINABLE | EST-001; 19 precios por modelo (MOD-0003 a MOD-0021); 1 requisito (CAT-007 × 1). Se conservan 20 registros de historial de precios y 9 de auditoría |
| TR-007, TR-008 | ELIMINABLE (no se piden) | Solo EST-001. Decisión pendiente (ABI-54) |

Resultado en la copia:

1. **Carga:** 2 Tipos generales, 4 combinaciones (TR-025 a TR-028: Diagnóstico y Limpieza y mantenimiento, en Apple y Multimarca) y 54 compatibilidades; 0 errores. Repetida: sin cambios. Órdenes, versiones y precios iguales.
2. **Depuración con TR-001 en la lista:** rechazada entera, sin escribir nada (huella de todas las tablas igual).
3. **Depuración de TR-002, TR-005 y TR-006:**
   - se eliminaron TR-005 y TR-006 con 2 Mesas, 55 precios y 2 requisitos;
   - la verificación posterior dio correcta;
   - solo cambiaron `tipo_reparacion`, `mesa_tipo_reparacion`, `precio_tipo_modelo`, `tipo_reparacion_requisito` y `cambio_configuracion`, con su secuencia;
   - 12 Órdenes y 14 versiones, iguales; sin huérfanos; `verificar_integridad()` vacío.
4. **Repetida:** sin cambios.

**Resuelto (ABI-56, DEC-AJ-44):** en el UAT, la inicialización elimina todos los heredados. En `rma_validacion` se depuran TR-005 a TR-008 y TR-001 queda ([`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «RC5»).

## 15. Estructura obligatoria CR → TR → Modelo y compatibilidad general (29/11/2026)

Decisiones DEC-AJ-44 a 47 (`rt-rma-app`); cierran ABI-54 a ABI-56. Reemplazan solo lo que contradicen de las secciones 13 y 14: en el UAT no se reutilizan Tipos (13.4, vínculos) y TR-007 y TR-008 se resuelven con la opción C (14.2).

### 15.1 Modelo final

**Categoría de Reparación (CR) → Variante o Tipo de Reparación (TR) → Modelo compatible.** Cada TR es la combinación de una Categoría y una Variante (Apple, Apple-express o Multimarca).

| Elemento | Catálogo aprobado de UAT 1 |
|---|---|
| Categorías (CR) | 17 (CR-001 a CR-017, con CR-016 Diagnóstico y CR-017 Limpieza y mantenimiento) |
| Variantes | 3 |
| Combinaciones (TR) | 22, todas con Categoría |
| Modelos Apple iniciales | 27 |
| Compatibilidades Apple por modelo | 433 (Botón home solo con el iPhone 8 Plus; ninguna para los nueve modelos Apple pendientes de revisión) |
| Compatibilidad general | 2: Diagnóstico · Multimarca y Limpieza y mantenimiento · Multimarca |
| Precios, puntajes e insumos | Ninguno: pendientes de definición |

`TR-OTROS`, el trabajo «Otros», es un Tipo reservado del sistema y no pertenece al catálogo. Sigue sin Categoría, como exige el CHECK `tipo_reparacion_otros_sin_clase`.

### 15.2 Restricciones contra los TR independientes (DEC-AJ-45)

| Capa | Qué impide |
|---|---|
| Base: migración [`20261201000100_tipo_reparacion_con_categoria.sql`](../supabase/migrations/20261201000100_tipo_reparacion_con_categoria.sql), trigger `tipo_reparacion_exige_categoria` | Insertar un Tipo sin Categoría (salvo TR-OTROS) y quitarle la Categoría a uno que la tiene |
| Base: claves foráneas sin cascada y triggers `*_sin_borrado` de Categoría y Variante | Borrar una Categoría o una Variante con Tipos: no quedan huérfanos. Desactivar una Categoría deja de ofrecer sus Tipos |
| Backend: `configuracion.guardar_tipo_reparacion` | El alta suelta (`POST /api/admin/repair-types`) responde 409 `TIPO_SIN_CATEGORIA`, sin reservar código. La ruta queda solo para responder ese rechazo a clientes anteriores. Un Tipo nace con `POST /api/admin/repair-classes/{CR}/variants` o con la carga |
| Carga del catálogo | Solo crea combinaciones de una Categoría y una Variante del archivo validado. La importación de precios no crea Tipos |
| Configuración | Sin alta de tipos sueltos ni «Tipos sin clasificar» (DEC-AJ-43); el frontend ya no tiene la llamada |
| Verificación | La vista `rma.v_tipo_reparacion_sin_categoria` lista los heredados (salvo TR-OTROS). [`03_verificacion_carga.sql`](../supabase/scripts/catalogo_uat/03_verificacion_carga.sql) los informa en `tipos_sin_categoria` |

### 15.3 Transición de los datos existentes

- **Sin NOT NULL ni CHECK validado,** a propósito:
  - TR-OTROS no tiene Categoría por diseño;
  - en `rma_validacion`, TR-001 conserva 6 versiones de trabajos;
  - un CHECK `NOT VALID` también rechazaría cualquier UPDATE de esas filas, por ejemplo desactivarlas.
- **Un heredado que ya existe** se sigue editando y desactivando hasta que se depure (sección 14.3) o se vincule (DEC-AJ-38). Nunca se crea uno nuevo.
- **Las cargas de desarrollo y las pruebas** que reproducen una base anterior insertan heredados dentro de una transacción marcada con `set_config('rma.tipo_sin_categoria', 'datos_anteriores', …)`: [`01_catalogos_demo.sql`](../supabase/seeds/desarrollo/01_catalogos_demo.sql) y `tests/postgres/datos_anteriores.py`. La aplicación nunca la marca.
- **[`cargar_datos_validacion.py`](../supabase/scripts/validacion_local/cargar_datos_validacion.py)** crea por la API los Tipos anteriores de `rma_validacion`, así que ya no puede volver a armar esa base desde cero. No hace falta: `rma_validacion` no se reconstruye.
- **El cierre de la transición** es posterior, con su propia migración: un CHECK validado (`codigo = 'TR-OTROS' or clase_reparacion_id is not null`), cuando ningún entorno tenga heredados.
- **En el UAT** no quedan heredados después de la inicialización: todos se eliminan con sus Órdenes ([`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «RC5»).

### 15.4 Compatibilidad general Multimarca (DEC-AJ-47, ABI-55)

- **Representación:** la columna `tipo_reparacion.compatibilidad_general`, en la combinación TR, no en la Variante ni en filas por modelo. Migración [`20261201000200_compatibilidad_general_multimarca.sql`](../supabase/migrations/20261201000200_compatibilidad_general_multimarca.sql). El único valor es `MARCAS_NO_APPLE`, y el trigger `tipo_reparacion_compatibilidad_general` lo admite solo en una Variante Multimarca.
- **La fija la carga** desde `tipos_reparacion.json` (`"compatibilidad_general": {"MULTIMARCA": "MARCAS_NO_APPLE"}` en CR-016 y CR-017). Si una combinación existente no la tiene, la completa y lo audita; repetida, no cambia nada. La edición del Tipo la conserva. El validador la rechaza fuera de Multimarca o con otro valor.
- **La regla**, igual en `services/compatibilidad.py` y en `ordenes-reparacion/compatibilidad.ts`, probada con la misma tabla de casos ([`compatibilidad_casos.json`](../app/backend/tests/fixtures/compatibilidad_casos.json)):
  - se ofrece para un equipo de marca conocida que no sea Apple, con modelo técnico o sin él;
  - sin modelo técnico, el precio sigue el circuito del modelo sin identificar;
  - nunca para Apple ni para un equipo sin marca (marca vacía o en blanco);
  - las demás combinaciones Multimarca (batería, módulo, placa de carga…) siguen con compatibilidades por modelo.
- **Sin filas por modelo:** ni una fila de `compatibilidad_reparacion` para estas dos combinaciones.
- **Configuración** muestra «Todos los modelos no Apple».
- **Restricciones específicas futuras:** excluir un modelo cabe como una compatibilidad desactivada de la combinación, sin migrar datos. Hoy no hay ninguna y la regla no la lee.
