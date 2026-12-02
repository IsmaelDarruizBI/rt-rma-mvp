# Pestaña «Precios»: análisis funcional y técnico (P-37)

**Estado: COMPLETADO EN UAT — VALIDACIÓN FUNCIONAL APROBADA** (02/12/2026). Matriz `5a2f7f3` (sección 8), orden de la planilla `95d9b60` (sección 9) y navegación `a3ae3d7` (sección 10), publicados y validados ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), secciones 21 a 23.2). Pendientes aparte: P-38 (guardado real controlado antes de producción) y P-39 (Multimarca). Decisión DEC-AJ-58 en `rt-rma-app`. Detalle en la sección 8. Antes de implementarla se registra como decisión en `rt-rma-app` y se vuelve a generar `business/` ([`.specify/memory/constitution.md`](../.specify/memory/constitution.md)).

Origen: la carga de la matriz Apple (P-36, [`pendientes-producto.md`](pendientes-producto.md)). Hoy el negocio mantiene los precios en una hoja de Google con el mismo formato de matriz. La pestaña lleva esa forma de trabajo a la aplicación, sobre el modelo de precios que ya existe.

## 1. Objetivo

Una matriz editable de precios por modelo, dentro de Configuración:

- **filas:** los modelos;
- **columnas:** los Tipos de Reparación con su Variante;
- **celdas:** el precio vigente, editable.

Tiene que admitir copiar y pegar rangos, guardar todos los cambios juntos después de una vista previa, mostrar el historial y respetar los permisos.

## 2. Qué se reutiliza (sin cambios de modelo de datos)

| Pieza | Uso en la pestaña |
|---|---|
| `precio_tipo_modelo` (DEC-AJ-12) | Precio vigente de cada celda. Único por Tipo y modelo, sin borrado: retirar un precio lo deja inactivo |
| Importación (DEC-AJ-13): `POST /api/admin/model-prices/import/preview` e `/import` | Vista previa y guardado agrupado. Ya acepta las celdas pegadas como texto separado por tabulaciones. Valida en el servidor, aplica todo o nada, agrupa la auditoría con `importacion_id` y es idempotente |
| `GET /api/admin/model-prices/template` | Valores vigentes de la matriz, con las mismas filas y columnas que acepta el importador |
| `GET /api/admin/repair-catalog` | Compatibilidades activas: qué celdas se pueden editar |
| `cambio_configuracion` y la vista `historial_precio` (`GET /api/admin/config-changes?entidad=PRECIO_MODELO&clave=…`) | Historial de cada celda: quién, cuándo, valor anterior y nuevo, y la importación que lo cambió |
| `PRECIOS_GESTIONAR` (Administración) | Editar y guardar |
| `parsear_importe` | Formato de los importes al pegar (80.000,50 u 80000.50; «80,000» es ambiguo y se rechaza) |
| Edición por Tipo (Tipos de reparación → Precios por modelo, `PUT /repair-types/{codigo}/model-prices`) | Sigue igual. Es la forma de retirar un precio mientras la pestaña no lo haga |

## 3. Comportamiento propuesto

**Grilla:**

- Filas: los modelos Apple vigentes, por código y nombre, con filtro por texto. Columnas: los Tipos importables (Apple y Apple-express, con precio por modelo), con el nombre completo «Tipo — Variante».
- Una celda sin compatibilidad activa se ve deshabilitada, con el motivo «No compatible». Tiene que ser explícito: hoy el importador guarda un precio así y el trabajo no se ofrece en la Orden.
- Una celda sin precio dice «Sin precio», igual que el selector de trabajos de la Orden.
- Cada celda cambiada se resalta, con el valor anterior a la vista.

**Edición:**

- Edición en la celda. Pegar un rango copiado de Google Sheets o Excel desde la celda activa. Copiar un rango al portapapeles como texto separado por tabulaciones.
- Al pegar, cada valor se valida con las reglas del importador. Un texto (CONSULTAR, NO HAY, «-») no se convierte en 0: la celda queda marcada como error y no se guarda.
- Deshacer los cambios no guardados, por celda o todos.

**Guardado:**

1. «Revisar cambios» arma la matriz solo con las celdas cambiadas y llama a la vista previa del importador. Muestra los nuevos, los que cambian (anterior → nuevo), los errores con su celda y los avisos.
2. «Guardar» aplica con la misma matriz, todo o nada, con una clave de idempotencia. La auditoría queda agrupada en una sola importación.
3. Si otro usuario cambió algún precio entre la carga de la grilla y el guardado, se avisa antes de pisarlo (ver 4.2).

**Historial:** un panel lateral de la celda, con los cambios de ese Tipo y modelo, y un enlace a cada importación.

**Permisos:**

- Editar y guardar: `PRECIOS_GESTIONAR`.
- Ver la grilla sin editar: un permiso de lectura (decisión P1; la spec fija si es consultar `TIPOS_REPARACION` u otro nuevo de solo lectura).

## 4. Brechas frente al importador actual

### 4.1. Retirar un precio

En la importación una celda vacía no cambia nada (DEC-AJ-13). Para borrar un precio desde la grilla hay dos opciones:

- **(a) Primera etapa:** sin borrar desde la grilla. El precio se retira en la edición por Tipo, que ya existe. No hay cambios de backend.
- **(b) Después:** un guardado por lotes que también retire precios, todo o nada y con la misma auditoría agrupada. Puede ser un endpoint nuevo o una marca explícita en la importación. Amplía DEC-AJ-13 (decisión P2).

### 4.2. Cambios concurrentes

Al aplicar, la importación vuelve a validar en el servidor, pero no compara contra el valor que vio el usuario: un cambio de otra persona en el medio se pisa sin aviso.

- **Primera etapa:** antes de «Guardar», volver a pedir la vista previa y advertir si cambió el «anterior» de alguna celda.
- **Después:** enviar el precio base de cada celda y rechazar el guardado si no coincide (concurrencia optimista, cambio de backend).

### 4.3. Precio sin compatibilidad

La importación no valida la compatibilidad. La grilla no deja editar esas celdas, pero la API las seguiría aceptando. Conviene que la importación lo rechace o lo avise; esto ya figura entre los cambios que dependen de D2 a D6 en P-36.

### 4.4. Estados comerciales

CONSULTAR, NO HAY y NO TIENEN no tienen representación: la celda solo puede tener precio o estar vacía. Si el negocio decide mostrarlos (D2 y D3 de P-36), hace falta un estado en `precio_tipo_modelo` (migración), y la grilla lo editaría como un valor más de la celda.

## 5. Diseño técnico

**Frontend:** una subsección nueva «Precios» en Configuración, grupo Taller, junto a «Importar precios» (`secciones.ts`).

- **Datos:** la plantilla vigente y el catálogo de reparaciones. Son 36 modelos por 17 Tipos, unas 600 celdas: no hace falta virtualizar.
- **Estado local:** el valor vigente, el valor editado y el error de cada celda.
- **Sin dependencias nuevas:**
  - una tabla HTML con navegación por teclado;
  - los eventos `paste` y `copy` del navegador;
  - el análisis de texto pegado que ya usa «Importar precios» (`planillaPegada`);
  - la serialización de los cambios como texto separado por tabulaciones: es el mismo cuerpo que ya acepta la importación.

**Backend, primera etapa:** sin cambios. La grilla usa la plantilla, la vista previa, la importación, el catálogo y el historial existentes.

**Backend, etapas siguientes** (cada una con su decisión en `rt-rma-app`):

- retirar precios en lote (4.1);
- concurrencia optimista (4.2);
- validar la compatibilidad en la importación (4.3);
- estado comercial (4.4).

**Pruebas:**

- Unitarias de la grilla: pegar rangos, validar importes, celdas no compatibles y armar la matriz de cambios.
- Una prueba de punta a punta de editar, revisar, guardar y ver el historial.
- El backend reutilizado ya tiene sus pruebas de importación.

## 6. Etapas sugeridas

1. **Grilla con edición y guardado por la importación:**
   - ver y editar celdas, pegar y copiar rangos;
   - vista previa y guardado agrupado;
   - historial por celda;
   - celdas no compatibles deshabilitadas.

   Sin cambios de backend ni de base.
2. **Concurrencia optimista (antes de producción) y retirar precios en lote:** cambio de backend aditivo, sin migración.
3. **Estado comercial**, si D2 y D3 lo piden: migración, API y grilla.

## 7. Decisiones

**Registradas el 01/12/2026** (decisiones de diseño del negocio; se formalizan en `rt-rma-app` antes de implementar):

| N.º | Decisión |
|---|---|
| P1 | **Consulta** para los usuarios con permiso de lectura; **edición y guardado** con `PRECIOS_GESTIONAR`. Cuál es el permiso de lectura (consultar Tipos de Reparación u otro nuevo de solo lectura de precios) se fija en la spec |
| P2 | En la primera etapa, **los precios se eliminan con el editor individual** (Tipos de reparación → Precios por modelo). La grilla no retira precios |
| P3 | **Primera versión solo Apple**, con un diseño extensible a Multimarca: las columnas salen de los Tipos con precio por modelo, no de una lista fija |
| P5 | **Se conserva el importador actual** («Importar precios»): la pestaña convive con él |
| — | **Celdas incompatibles deshabilitadas:** sin compatibilidad activa, la celda no se edita |
| — | **Guardado agrupado** con la comparación anterior → nuevo de cada celda antes de confirmar, y auditoría agrupada (la de la importación) |
| — | **Edición concurrente:** queda documentado el riesgo (4.2). En la primera etapa se vuelve a pedir la vista previa antes de guardar. **Antes de producción** se propone el control optimista: enviar el precio base de cada celda y rechazar el guardado si cambió |

**Resuelta el 02/12/2026:**

| N.º | Decisión |
|---|---|
| P4 | Se muestran todos los modelos del catálogo, también los que no tienen compatibilidades, con las celdas incompatibles deshabilitadas |

## 8. Implementación de la primera versión (`5a2f7f3`, sin publicar)

Rama `feat/p37-matriz-precios`. Decisión: DEC-AJ-58 en `rt-rma-app`. Sin migraciones, sin tablas nuevas y sin cambios de datos.

**Backend (control de ediciones concurrentes, 4.2):**

- **Huella en la vista previa:** `POST /api/admin/model-prices/import/preview` devuelve `huella`. Es el SHA-256 de los precios vigentes de las celdas de la planilla con importe válido, incluidas las sin cambio y las combinaciones sin precio.
- **Huella al aplicar:** `POST /api/admin/model-prices/import` acepta `?huella=`.
  - Dentro de la transacción, primero bloquea las filas de los Tipos con precio por modelo (`SELECT … FOR UPDATE`, en orden de código, sin abrazos mortales).
  - Después relee los precios y recalcula la vista previa.
  - Si la huella no coincide, responde **409 `CONFLICTO_CONCURRENTE`** y no escribe nada.
  - Sin `huella`, la importación funciona igual que antes.
- **Edición individual:** también toma el bloqueo. Dos guardados de precios nunca se intercalan; los bloqueos advisory están prohibidos por `consultas.py`.
- **Resultado:** un cambio de otro usuario entre la vista previa y la aplicación se detecta siempre. La comparación en la pantalla (abajo) cubre lo que cambió antes de la vista previa.

**Frontend (`MatrizPrecios.tsx`, lógica pura en `matrizDePrecios.ts`):**

- **Filas y columnas:**
  - Filas: todos los modelos Apple del catálogo, también los que no tienen compatibilidades y los de baja.
  - Columnas: los Tipos con precio por modelo, vigentes, por Tipo y Variante.
  - El alcance (`APPLE` u `OTRAS_MARCAS`) está parametrizado, para extender a Multimarca.
- **Estados de las celdas:** precio cargado, sin precio, no compatible y modelo de baja (estos dos no se editan), cambiado sin guardar, y valor inválido o en conflicto.
- **Edición:** selección con el mouse y el teclado; edición en la celda. Copiar y pegar rangos de Google Sheets o Excel; un valor pegado sobre un rango lo llena entero, y las celdas no editables se saltean. Los importes siguen las mismas reglas que la importación.
- **Filtros:** por marca, modelo (nombre o código), Tipo de Reparación y Variante.
- **Guardado:**
  - «Revisar cambios» pide la vista previa con solo las celdas cambiadas. Muestra el resumen, anterior → nuevo, errores, avisos y conflictos: un precio anterior distinto del que se vio al cargar.
  - «Guardar» aplica con la huella, todo o nada. Queda auditado como una importación con el nombre «Matriz de precios» (formato `TEXTO`).
  - Si hay un 409, los cambios quedan en la matriz para recargar y revisar de nuevo.
- **Vaciar una celda con precio** es un error que explica que se retira desde el editor individual.
- **Historial:** el de la celda elegida y los últimos cambios de precios (entidad `PRECIO_MODELO`), con la importación o «edición individual».
- **Permisos:**
  - **Ver:** consultar Tipos y, además, consultar modelos o «Gestionar precios». Es lo que exigen `/api/admin/catalog` y `/api/admin/device-models`. Con un solo permiso no se ve, así que no cambia lo que hoy ve cada usuario.
  - **Editar y guardar:** «Gestionar precios», y la base PostgreSQL.
- **Importar precios** se conserva y ahora también envía la huella al aplicar.

**Decisión P4:** se muestran todos los modelos, con sus celdas deshabilitadas cuando no hay compatibilidad.

**Pruebas focalizadas:**

- Backend: 72 de 72 en `test_importacion_precios.py` (con la huella) y `test_precio_por_modelo.py`.
- PostgreSQL: 17 de 17 en los archivos de importación, precio por modelo y precio histórico, con la huella vigente, la vencida (409, nada escrito), un cambio fuera de la planilla y el bloqueo.
- `test_matriz_permisos.py`: 10 de 10. `ruff` sin observaciones.
- Frontend: 93 de 93 (`matriz-precios.test.ts` y las de secciones, importación, catálogos y precio por modelo). `tsc` y `npm run build` sin errores.
- No se probó en el navegador.

**Pendiente antes de publicar:**

- Revisión visual en el UAT.
- La publicación del backend y del frontend juntos ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 21).

## 9. Ajuste: orden de la planilla (`95d9b60`, publicado el 02/12/2026 UTC)

Decisión D-58.8, en DEC-AJ-58 (`rt-rma-app` `620176e`). La matriz replica el orden de filas y columnas de la pestaña «Precios APPLE», con las correspondencias confirmadas en P-36.

- **Definición:** el orden es explícito, por código del catálogo (`ORDEN_COLUMNAS_APPLE` y `ORDEN_FILAS_APPLE` en `matrizDePrecios.ts`). No depende de los nombres, del orden de la API ni de las posiciones de un CSV. Si la planilla cambia, se actualizan esas listas.
- **Columnas (B a P):**
  1. TR-013 Cambio de módulo;
  2. TR-010 Cambio de batería · Apple;
  3. TR-011 Cambio de batería · Apple-express;
  4. TR-015 Tapa trasera;
  5. TR-016 Cámara principal;
  6. TR-017 Cámara frontal;
  7. TR-018 Limpieza externa;
  8. TR-019 Limpieza interna;
  9. TR-020 Pin de carga;
  10. TR-021 Parlante auricular;
  11. TR-022 Vidrio de cámara;
  12. TR-023 Flex power;
  13. TR-024 Flex botón volumen;
  14. TR-025 Flex proximidad;
  15. TR-026 Botón home.

  Al final, sin columna en la planilla: TR-028 Diagnóstico y TR-030 Limpieza y mantenimiento. Q y R no son Tipos.
- **Filas (3 a 28):** 8 Plus, X, Xr, Xs, Xs Max, 11, 11 Pro, 11 Pro Max, 12, 12 Pro, 12 Pro Max, 13, 13 Pro, 13 Pro Max, 14, 14 Pro, 14 Pro Max, 15, 15 Pro, 15 Pro Max, 16, 16 Pro, 16 Pro Max, 14 Plus y 15 Plus.
  - La fila agrupada «12 - 13 MINI» son dos filas independientes y contiguas: 12 Mini y 13 Mini. Es solo orden visual: sus precios siguen pendientes de decisión.
  - Al final, en orden natural estable: iPhone 8, 16e, 17, 17 Air, 17 Pro, 17 Pro Max, 17e, SE 2020 y SE 2022.
- **Validación:**
  - Con la instantánea de solo lectura del UAT y el CSV original, las 15 columnas y las 27 filas quedan en la misma posición. Las celdas no cambian: 292 cargadas, 141 sin precio y 179 no compatibles.
  - `matriz-precios` 38 de 38 (4 pruebas nuevas del orden); las relacionadas, 67 de 67; `npm run build` sin errores.
  - Sin cambios de precios, compatibilidades, edición, pegado ni guardado.

## 10. Corrección: la celda activa queda a la vista (`a3ae3d7`, publicada el 02/12/2026 UTC, `dpl_CgUypXbSPuMCpZtMGeZVGGwvWwJU`; validación aprobada)

Problema detectado en el UAT: al navegar con las flechas, la selección avanzaba, pero la matriz no se desplazaba más allá del área visible.

**Corrección:** como en una planilla, la matriz se desplaza sola cada vez que cambia la celda activa, sea con las flechas, Tab, Enter o el mouse.

- Se mueve solo el contenedor de la matriz, nunca la página.
- Se mueve lo justo y en el eje que hace falta: → y ← en horizontal, ↑ y ↓ en vertical. Si la celda ya se ve, no se mueve nada.
- Se descuentan el encabezado y la primera columna fijos, para que la celda no quede tapada.
- Con otros filtros, la selección vuelve a la primera celda y la matriz al principio.
- No cambian el foco, la selección, la edición, copiar y pegar ni el guardado.

**Implementación:** el cálculo es lógica pura en `desplazamientoParaVer` (`matrizDePrecios.ts`). `MatrizPrecios.tsx` lo aplica con `scrollTo` sobre el contenedor, a partir de la celda activa, que se ubica por su atributo `data-celda`.

**Pruebas:**

- `matriz-precios` 43 de 43, con 5 nuevas: sin movimiento si ya se ve, →, ←, ↑ y ↓ con los elementos fijos, y nunca negativo.
- Las relacionadas, 72 de 72. `npm run build` sin errores.
- No se probó en el navegador: queda para la validación visual en el UAT ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 23.1).
