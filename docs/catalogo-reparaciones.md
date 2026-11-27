# Catálogo de reparaciones: Tipo → Variante → Modelo

Fuente de verdad del catálogo de reparaciones y de su carga inicial. Decisiones DEC-AJ-31 a 34 en `rt-rma-app`, rama `spec/ajustes-funcionales`. Rama `feat/ajustes-funcionales-uat`, con commits locales y sin push, integración ni despliegue (27/11/2026).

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
| Tipos anteriores (sin clase) | Quedan sin clasificar | Se ofrecen para cualquier modelo, como antes |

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

Están en `app/backend/app/datos/catalogo_reparaciones/` y se versionan.

| Archivo | Contenido |
|---|---|
| `tipos_reparacion.json` | Variantes y Tipos `CR-001` a `CR-015` con las variantes de cada uno, y si están confirmadas y de dónde salen |
| `modelos.csv` | Modelos normalizados (`marca`, `modelo`, `variante`), la denominación pedida y el grupo. Los 27 Apple llevan `APPLE_INICIAL` y ya existían en el catálogo técnico, así que no se crean |
| `equivalencias_origen.csv` | Cada denominación original del listado, sin modificar, con su Tipo, variante, marca, modelos normalizados (separados por `\|`), tipo de repuesto, calidad, marco, estado y observación. Estados: `APROBADA`, `REVISAR`, `AMBIGUA` o `DESCARTADA`. Solo las aprobadas generan compatibilidades |
| `compatibilidades.csv` | Lo genera `generar`. La columna `incluir` (si/no) es editable y se conserva al regenerar |

## 5. Script

`app/backend/scripts/catalogo_reparaciones.py`, desde `app/backend`:

```powershell
.venv\Scripts\python -m scripts.catalogo_reparaciones validar [--informe informe.json]
.venv\Scripts\python -m scripts.catalogo_reparaciones generar
.venv\Scripts\python -m scripts.catalogo_reparaciones proponer listado.txt --tipo CR-002 --variante MULTIMARCA --repuesto Módulo [--escribir]
.venv\Scripts\python -m scripts.catalogo_reparaciones cargar [--api http://127.0.0.1:8000] [--usuario ADMIN-001] [--aplicar] [--informe informe.json]
```

- **`validar`**, sin conexión. Revisa:
  - códigos únicos;
  - modelos, denominaciones y combinaciones sin repetir;
  - referencias;
  - registros de origen repetidos o casi repetidos;
  - descripciones de repuesto usadas como modelo;
  - que la marca corresponda a la variante;
  - que cada compatibilidad del listado tenga una equivalencia aprobada;
  - que `compatibilidades.csv` coincida con lo que generan los otros archivos.

  Informa errores, advertencias y denominaciones pendientes. Termina con 1 si hay errores.
- **`proponer`:** normaliza un listado de origen (una denominación por línea) en equivalencias `REVISAR` o `AMBIGUA` y nunca aprueba. Marca como ambiguo lo que tiene marca desconocida, red (4G/5G) o falta de modelo.
- **`cargar`:**
  1. valida los archivos;
  2. pide la vista previa a `POST /api/admin/repair-catalog/load/preview`;
  3. con `--aplicar`, aplica con `POST /api/admin/repair-catalog/load`, todo o nada.

  Crea solo lo que falta y no modifica lo existente: una diferencia o una compatibilidad desactivada a mano se informa como advertencia. Si se repite la carga, no se duplica nada ni se registra otra. Rechaza cualquier backend que no sea local (127.0.0.1 o localhost).

## 6. Lo que genera la carga inicial

| Qué | Cantidad |
|---|---|
| Variantes | 3 (Apple, Apple-express, Multimarca) |
| Tipos de Reparación | 15 (`CR-001` a `CR-015`) |
| Tipos + Variante | 7: Cambio de batería (Apple, Apple-express, Multimarca), Cambio de módulo (Apple, Multimarca), Tapa trasera (Apple) y Placa de carga (Multimarca) |
| Modelos | 27 Apple, ya existentes (ninguno nuevo) |
| Compatibilidades | 108 Apple (4 combinaciones Apple o Apple-express × 27 modelos), 0 Multimarca |
| Precios, puntajes, insumos | 0: quedan pendientes |

Los otros 11 Tipos quedan cargados sin variantes: Cámara principal, Cámara frontal, Limpieza externa e interna, Pin de carga, Parlante auricular, Vidrio de cámara, los tres Flex y Botón home. No se ofrecen en las Órdenes hasta que el listado de origen diga sus variantes. Las tres variantes Multimarca (batería, módulo y placa) quedan sin modelos hasta que se carguen sus catálogos reales.

## 7. Registros pendientes de normalización

Son los tres ejemplos del pedido; falta el listado completo:

| Denominación original | Propuesta | Estado | Duda |
|---|---|---|---|
| `SAM A35 INCELL C/MARCO` | Samsung Galaxy A35 | REVISAR | Confirmar el nombre normalizado |
| `MOTO G04/G04S/G24/E14 PREMIUM c/MARCO` | Moto G04, G04s, G24 y E14 | REVISAR | Un registro con cuatro modelos |
| `XIAOMI REDMI NOTE 11 4G/11S SVC OLED C/MARCO` | Redmi Note 11 4G y Redmi Note 11S | AMBIGUA | «11 4G» puede ser el Redmi Note 11 global o el Redmi Note 11 4G de China |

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
- **Tipos sin clasificar:** los anteriores siguen debajo, en su tabla de siempre.
- **«+ Trabajo»** y los demás selectores de trabajos (revisión, evaluación, adicional y redefinición):
  - toman el modelo del equipo de la Orden, sin volver a pedirlo;
  - muestran solo lo compatible, agrupado por Tipo con sus variantes y el precio de la combinación;
  - sin precio, siguen el circuito del precio manual autorizado;
  - avisan si el modelo no está identificado o si no hay trabajos compatibles.

Rutas nuevas: `GET /api/admin/repair-catalog`, `POST /api/admin/repair-classes`, `PUT /api/admin/repair-classes/{codigo}`, `POST /api/admin/repair-classes/{codigo}/variants`, `PUT /api/admin/repair-types/{codigo}/compatible-models` y la carga (`/api/admin/repair-catalog/load` y su `/preview`). Sus permisos están en `tests/test_matriz_permisos.py`.

## 9. Pruebas

- **Backend unitarias:** `tests/test_catalogo_reparaciones.py`, 15 pruebas: archivos versionados, unicidad, referencias, registros repetidos, respaldo de compatibilidades, generación idempotente, propuesta de normalización, solo backend local, la regla de compatibilidad y la importación sin variantes Multimarca.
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

  Dos pruebas existentes se ajustaron, y las dos son inventarios: la cantidad de consultas de catálogos registradas (`test_e3_sql_y_ajustes.py`, de 22 a 25) y la lista de tablas del esquema (`supabase/tests/10_esquema.sql`, de 80 a 84). La matriz de permisos suma las rutas nuevas. No se ejecutaron `tests/postgres` completo, E2E ni la validación manual en un navegador.

## 10. Cargar y validar en local

Sobre `rma_validacion`, con PostgreSQL local en `127.0.0.1:54329`:

1. Migración: ya está aplicada. Si se recrea la base con `crear_base_validacion.ps1`, se aplica sola.
2. Backend local sobre `rma_validacion` (`RMA_PERSISTENCIA=postgres`), en `http://127.0.0.1:8000`.
3. Validar los archivos: `.venv\Scripts\python -m scripts.catalogo_reparaciones validar`. Esperado: 0 errores, 11 advertencias (los Tipos sin variantes) y 3 pendientes.
4. Vista previa: `.venv\Scripts\python -m scripts.catalogo_reparaciones cargar`. Esperado:
   - 3 variantes, 15 Tipos y 7 Tipos + Variante nuevos;
   - 27 modelos existentes;
   - 108 compatibilidades nuevas;
   - sin errores ni cambios en la base.
5. Aplicar: el mismo comando con `--aplicar`. Repetirlo debe responder «Sin cambios».
6. En la aplicación:
   - Configuración → Tipos de reparación muestra los 15 Tipos; el detalle de Cambio de batería, sus tres variantes y 27 modelos en Apple.
   - En una Orden con un iPhone 13, «+ Trabajo» ofrece Cambio de batería (Apple y Apple-express), Cambio de módulo (Apple) y Tapa trasera, con «Sin precio para este modelo», más los tipos anteriores.
   - En una Orden con un modelo fuera de los 27 (por ejemplo, iPhone 16e o «iPhone 18 · Prueba local»), las variantes Apple no aparecen.
7. Volver atrás: la carga no se borra (las filas no se eliminan). Se desactivan los Tipos desde Configuración o se recrea `rma_validacion`.

## 11. Pendiente y riesgos

- **Faltan los listados de origen:**
  - el listado aprobado de variantes de cada Tipo: hay 11 sin variantes y los 4 cargados salen de los ejemplos del pedido;
  - el listado completo de módulos Multimarca;
  - los catálogos Multimarca de baterías y demás piezas.

  Cuando lleguen, se agregan a los archivos, se corre `proponer`, se revisa, se aprueba, se corre `generar` y luego `cargar`.
- **Valores no definidos:** precios, puntajes, garantías particulares e insumos por reparación quedan para una segunda carga. La estructura ya los admite por Tipo + Variante.
- **Tipos anteriores sin clasificar:** en un entorno con tipos previos, «Cambio de batería» (anterior) y «Cambio de batería · Apple» conviven. Falta decidir si se desactivan los anteriores o se vinculan a un Tipo + Variante; hoy no hay vínculo automático, para no sobrescribir lo configurado.
- **Importación de precios Multimarca:** sigue fuera (P-16).
- **Unicidad sin distinguir mayúsculas:** la garantiza la aplicación (`casefold`). La base, con locale C, no pasa a minúsculas las letras acentuadas.
