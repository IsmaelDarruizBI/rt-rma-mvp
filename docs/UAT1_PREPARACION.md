# UAT 1: catálogo comercial RT → modelo técnico → reparaciones compatibles

Preparación y cierre de bloqueantes del 27/11/2026, cierre técnico y correcciones VAL-30 a VAL-32 del 28/11/2026, en la rama `feat/ajustes-funcionales-uat` de `rt-rma-mvp` (y `spec/ajustes-funcionales` de `rt-rma-app`), con commits locales. Versión candidata: **`uat1-rc4`** (etiqueta local en los dos repositorios, sección 8). Las anteriores no cambian: `uat1-rc3` tiene la regresión VAL-34 (no se puede crear una Orden de Cliente Externo), `uat1-rc2` no incluye VAL-30 a VAL-32 y `uat1-rc1` tampoco la herramienta de carga ni la estrategia de recuperación.

- **No se desplegó:** sin push ni merge, y sin tocar UAT, producción ni Gestión RT.
- **La carga del catálogo se aplicó solo en `rma_validacion`,** después de un respaldo recuperable.

**Respuesta (28/11/2026):** **UAT 1 no está listo.** El código está listo para pedir la autorización de despliegue: están implementadas y probadas la herramienta de carga aislada y la estrategia de recuperación. Quedan:

- **un bloqueante:** la validación funcional en un navegador (escenarios A a E y validación manual pendiente);
- **dos pasos que necesitan autorización:** el inventario del UAT (no hubo un acceso seguro en esta sesión) y la carga del catálogo en el UAT, con sus vínculos aprobados;
- **una aceptación:** después de la pasada manual, la única vuelta atrás a `00042-suw` es restaurar el punto de recuperación, perdiendo lo posterior (sección 9).

### Preparación final (29/11/2026): candidata `uat1-rc7`, lista para la autorización final

**Decisión:** la temporal es aleatoria en todos los entornos, UAT incluido. No se usa `123456` y no se toca el mínimo de Supabase Auth. Es el comportamiento por defecto del código: no hizo falta cambiarlo. DEC-AJ-48 se actualizó (`rt-rma-app` `1d7fd3f`).

`uat1-rc7` tiene el mismo código de la aplicación que `uat1-rc6`, más:

- `inventario-uat1`, el inventario de solo lectura con los candidatos de B y D;
- `probar_uat1_inicializado.py`, el humo posterior sin códigos TR fijos;
- la clave ficticia de una prueba, que el control de secretos del CI rechazaba (el workflow `seguridad` habría fallado);
- los espacios que marcaba `git diff --check`.

**`rma_validacion`:**

- solo la migración `20261202000100`, después del respaldo verificado `rma_validacion_respaldo_val37` (85 tablas y 2209 filas idénticas);
- la migración no cambió ningún dato: las huellas de las 85 tablas son iguales;
- tu backend del 8000, con el código anterior, siguió respondiendo;
- con el código de la candidata y Supabase simulado, 19 de 19: alta de un Técnico con temporal aleatoria, cambio obligatorio (`123456` rechazada como personal), sesiones cerradas, restablecimiento y auditoría sin secretos;
- queda el usuario de prueba `USR-001` «Prueba VAL-37», **inactivo** (la base no permite borrar usuarios), con 7 filas de auditoría;
- las Órdenes (15), los Detalles (16) y los catálogos (17 / 24 / 433), sin cambios.

**Inventario del UAT: NO OBTENIDO.**

- Desde esta sesión no hay acceso seguro: la sesión de `gcloud` venció y traer la credencial de `rma_respaldo` la expondría.
- La persona responsable lo obtiene con un solo comando de solo lectura ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13.5, paso 3).
- La herramienta coincide con la vista previa real de `inicializar-uat` (prueba PostgreSQL) y corre sobre el esquema de hoy del UAT (42 migraciones; ensayado).
- Lo esperado, según el registro del 20/11/2026 y sin confirmar:
  - TR-001 a TR-003 de la carga de desarrollo, TR-004 a TR-009 «Ficticio E2E» inactivos y TR-OTROS;
  - las Órdenes de prueba `OR-000001` a `OR-000006` (al 18/11);
  - cuatro usuarios vinculados;
  - unos 1500 productos de Ventas y la copia de Productos RT.

**Pruebas (secuenciales, en un *worktree* limpio en `6fea1a4`, sin los archivos sin commitear de otra sesión):**

- backend JSON completo: 2427 pasan y 29 omitidas, sin fallas;
- `tests/postgres` completo: 710 de 710;
- frontend 419 de 419, typecheck, build, lint, `validate:all` y `validate:v1.4`;
- control de secretos y `git diff --check` contra `mvp-v2`, sin hallazgos.

**Evidencia reutilizada** (el código que prueban no cambió desde entonces):

- el ensayo del despliegue, 74 de 74;
- el recorrido en el navegador de usuarios, 25 de 25;
- el humo posterior, 13 de 13, sobre la base del ensayo inicializada.

**No verificado:** la imagen de Docker. Docker Desktop no estaba corriendo; desde `0b63047` solo se agregó `openpyxl` y el CI la construye.

**E2E con TR-001 y TR-002** (V1.4, UX e integral):

- no se adaptaron, para no ampliar el alcance: se corren antes de inicializar;
- después de inicializar los reemplaza `probar_uat1_inicializado.py`, que resuelve las combinaciones por Categoría y Variante y los modelos por nombre;
- sigue la deuda P2-25.

**Bloqueantes para habilitar UAT 1** (operativos; ninguno de código):

1. El inventario de solo lectura y la confirmación del negocio de las Órdenes descartables.
2. El secreto nuevo en Secret Manager (`RMA_AUTH_SUPABASE_SECRET_KEY`). Sin él, la aplicación funciona, pero Configuración → Usuarios no puede crear cuentas ni restablecer contraseñas (503).
3. La verificación de solo lectura de Supabase Auth y Secret Manager por el operador.
4. Las autorizaciones de cada paso de la sección 13.5.

### RC6 (29/11/2026): usuarios, roles y contraseñas (VAL-37); candidata `uat1-rc6`

Decisión DEC-AJ-48 (`rt-rma-app` `3abef0f`). Administración gestiona usuarios y contraseñas desde Configuración → Usuarios y cada persona cambia la suya. Supabase Auth sigue autenticando y guardando las contraseñas: no hay un segundo sistema ni contraseñas en RMA. Política, endpoints, sesiones, configuración y riesgos: [`autenticacion.md`](autenticacion.md), sección 7. Sin push, merge ni despliegue; nada ejecutado en el UAT; no se crearon cuentas ni se restableció ninguna contraseña.

- **Migración 21** (`20261202000100_credenciales_usuario`, aditiva, no toca filas):
  - el estado de la credencial: cambio obligatorio, vencimiento de la temporal, sesiones válidas desde e intentos fallidos;
  - los códigos `USR-NNN`.

  Los usuarios actuales siguen igual (ensayado).
- **Administración** (`ROLES_ADMINISTRAR`): alta con rol y usuario de acceso, nombre, activar o desactivar, rol, restablecer contraseña y habilitar acceso. Nunca se desactiva el propio usuario ni el último Administrador activo. Sin el permiso, la API responde 403 aunque se la llame directamente.
- **Contraseña temporal:** aleatoria, se muestra una vez y vence a las 72 h. La fija (`123456`) solo arrancaría con `RMA_ENTORNO=uat`, y quedó descartada el 29/11/2026: aleatoria en todos los entornos. Con ella, la API solo responde `/api/me` y el cambio (403 `CAMBIO_CONTRASENA_REQUERIDO`).
- **Cambio propio:** contraseña actual, nueva y confirmación, con la misma política en el backend y el frontend. Cierra las sesiones anteriores, también las renovadas. Después de 5 intentos fallidos se bloquea 15 minutos.
- **Auditoría** con actor, fecha, acción y usuario afectado; nunca con el secreto.

**Pruebas:**

- backend JSON: 2459 de 2460. La que falló era el control de que el frontend no compare roles: la regla del último Administrador pasó a `roles.ts`, la excepción ya aceptada para esa regla. Repetida, la matriz de permisos da 10 de 10;
- PostgreSQL completa: 708 de 709. La que falló (`test_todas_las_conexiones_volvieron_al_pool`) es de tiempos bajo carga: corría en paralelo con otras dos suites. Repetida sola, pasa 3 de 3. Dentro de esa corrida, `test_usuarios_postgres.py` da 16 de 16;
- frontend 419 de 419, typecheck y build;
- `validate:all` y `validate:v1.4`;
- ensayo del despliegue 74 de 74, con 21 migraciones.

**Navegador:** 25 de 25, con Supabase Auth simulado, el backend en el 8010 sobre una base descartable y Vite en el 5174:

- alta de Recepción con la temporal de UAT;
- primer ingreso solo al cambio obligatorio: la API corta Órdenes y navegar no sale de la pantalla;
- una contraseña débil no se puede enviar y una actual incorrecta se rechaza;
- después del cambio, Órdenes responde;
- Recepción recibe 403 en la administración, también por la API directa;
- el restablecimiento cierra la sesión anterior y la contraseña anterior deja de servir;
- el cambio desde la barra funciona;
- un usuario desactivado recibe 403, y nadie puede desactivarse a sí mismo;
- el acceso se ve bien a 390 px.

El recorrido encontró un error, ya corregido: el restablecimiento toleraba 2 s y dejaba viva una sesión iniciada justo antes. Ahora corta al segundo.

**Antes de habilitar UAT 1** ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13.4), cada paso con autorización:

- la clave secreta de Supabase en Secret Manager;
- `RMA_ENTORNO=uat` en Cloud Run, sin la temporal fija;
- el largo mínimo de Supabase Auth queda en 10 (decisión del 29/11/2026).

### RC5 (29/11/2026): inicialización limpia de UAT 1, Categoría obligatoria y Multimarca general; candidata `uat1-rc5`

Decisiones DEC-AJ-44 a 47 (`rt-rma-app`). Cierran ABI-54 (opción C), ABI-55 y ABI-56 y reemplazan, para el UAT, la reutilización de Tipos existentes de DEC-AJ-38. VAL-36 cerrado: el usuario confirmó a mano el Check-in; la corrección (`f7bf490`) está en la candidata. Sin push, merge ni despliegue; nada ejecutado en el UAT.

**Modelo, restricciones y transición:** [`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 15.

- **Modelo:** Categoría (CR) → Variante o Tipo de Reparación (TR) → Modelo. 17 Categorías, 3 Variantes, 22 combinaciones con Categoría, 27 modelos Apple iniciales y 433 compatibilidades Apple. Diagnóstico y Limpieza y mantenimiento · Multimarca, compatibles con cualquier modelo no Apple.
- **Sin TR independientes:** se impiden en la base (migración 19, un trigger), en el backend (409 `TIPO_SIN_CATEGORIA`), en la carga y en Configuración. TR-OTROS sigue reservado, sin Categoría.
- **Transición:** los heredados con historial se conservan, como TR-001 en `rma_validacion`. Las cargas de desarrollo y las pruebas los insertan marcados como datos anteriores.

#### Inicialización limpia de UAT 1 (DEC-AJ-44)

Herramienta `inicializar-uat` ([`scripts/inicializacion_uat.py`](../app/backend/scripts/inicializacion_uat.py)). Extiende la herramienta aislada de la carga (`entornos.json`, la URL solo en `RMA_CARGA_DATABASE_URL`, servidor identificado, sin credenciales en los mensajes). En **una** transacción `SERIALIZABLE`:

1. **Datos operativos.**
   - **Órdenes:** elimina todas y lo que depende de ellas, marcado por claves foráneas hasta el punto fijo.
   - **Tablas mixtas:** en las que tienen filas ajenas a las Órdenes, solo las de las Órdenes (por ejemplo, un ingreso de stock o una acción de Configuración se conservan).
   - **Equipos:** los que solo esas Órdenes referenciaban.
   - **Borrado:** hijas antes que padres, sin cascada. Los triggers propios de cada tabla («sin borrado», inmutabilidad) se apagan solo durante su `DELETE` y dentro de la transacción; las claves foráneas siguen controlando.
   - **Stock:** vuelve al libro de los movimientos que se conservan (sin reservas ni consumos de esas Órdenes).
2. **Catálogo heredado:** depura cada Tipo sin Categoría (salvo TR-OTROS) con `rma.depurar_tipo_heredado`, configuración propia incluida. Con un historial ajeno a las Órdenes no se aplica nada.
3. **Catálogo aprobado:** la carga sin vínculos. No reutiliza Tipos ni códigos TR: la secuencia queda después del mayor código depurado.
4. **Verificación en la misma transacción,** antes de confirmar. Si algo falla, se revierte todo:
   - cero Órdenes;
   - en cada tabla tocada, exactamente las filas no marcadas;
   - cero Tipos sin Categoría;
   - `03_verificacion_carga.sql` correcta: 17, 3, 22, 433 y las 2 generales, sin filas por modelo;
   - `verificar_integridad()` vacío;
   - lo conservado igual: cada tabla que no depende de las Órdenes, con la misma cantidad de filas, y los modelos con su id y su código.

| Se eliminan | Se conservan |
|---|---|
| Órdenes y sus 36 tablas dependientes (revisadas en `TABLAS_DEPENDIENTES`; una tabla nueva detiene la herramienta): Detalles y versiones, decisiones, evaluaciones, controles, tomas, ejecuciones e insumos usados, pagos, devoluciones, descuentos, documentos y firmas, check-in, recepciones, salidas, fotos, comunicaciones, reclamos, seguimientos, checklists, y las acciones, los eventos y los movimientos de stock de las Órdenes | Usuarios, roles y permisos; Clientes con sus documentos y consentimientos (salvo los de prueba que se aprueben por código, `--clientes-de-prueba`) |
| Los Equipos de esas Órdenes | El catálogo maestro de modelos (id y código), marcas y equivalencias; las copias de Ventas y de Productos RT |
| Todos los Tipos heredados con su configuración propia (Mesas, precios por modelo, requisitos, insumos previstos) | Insumos, categorías, fabricantes, lotes, compras y los movimientos de stock que no son de las Órdenes; Mesas, medios de pago, textos legales, plantillas, motivos, parámetros |
| — | La auditoría (`cambio_configuracion`), las importaciones de precios y las cargas anteriores; las secuencias (número de Orden y códigos) no se reinician |

**Garantías:**

- **Entornos:** solo los de `"inicializacion": true` (`uat-inicializacion`, el rol `postgres` del UAT, dueño de las tablas; `ensayo-inicializacion`, una copia local). Nunca la base `rma_validacion`.
- **Vista previa exacta:** hace todo y revierte. Solo adelanta la secuencia de la auditoría (huecos sin efecto).
- **`--aplicar`** exige la huella, `--ordenes-descartables N` igual a las Órdenes del entorno, `--autorizacion` y `--respaldo`. La huella se recalcula en la transacción, antes de escribir.
- **Auditoría:** una acción `INICIALIZACION_UAT1` en `accion_usuario` (resumen, huella, autorización y respaldo), la depuración de cada Tipo y el registro de la carga, que incluye la huella de la inicialización.
- **Idempotente:** repetida, no hay nada que hacer y no escribe nada.
- **Sin endpoint HTTP.**
- **Archivos:** las fotos y los PDF del almacenamiento no se tocan. El informe lista sus claves para borrarlas aparte, por nombre.

El procedimiento en el UAT (migrar → respaldo → inicializar → desplegar → sincronizar) y la recuperación están en [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13.3.

#### Ensayo en copias descartables

- **Pruebas PostgreSQL de la herramienta** ([`test_inicializacion_uat_postgres.py`](../app/backend/tests/postgres/test_inicializacion_uat_postgres.py), 5):
  - el cierre de claves foráneas es el revisado;
  - con dos Órdenes, una reserva de stock y un heredado configurado: la vista previa no escribe; aplicada deja 0 Órdenes, 0 Equipos de esas Órdenes y 0 heredados (solo TR-OTROS), con 17, 3, 22, 433 y 2;
  - los Clientes, usuarios, insumos y modelos se conservan; el stock queda conciliado y los códigos TR depurados no se reutilizan;
  - auditada; repetida, sin cambios;
  - después, Órdenes nuevas: Batería Apple para un iPhone 13; Diagnóstico y Limpieza Multimarca para un Samsung con modelo y para un Motorola sin modelo; Diagnóstico Multimarca no para el iPhone; Batería Multimarca no para el Samsung;
  - rechazos sin escribir:
    - un entorno sin `inicializacion`;
    - `rma_validacion`;
    - un usuario sin Administración;
    - sin cantidad de Órdenes, o con otra;
    - sin respaldo;
    - una Orden nueva después de la vista previa;
    - una tabla dependiente sin revisar;
    - un heredado con historial ajeno, que bloquea todo;
  - un Cliente de prueba aprobado se elimina y los demás quedan.
- **Producto RT** ([`test_equivalencias_modelo_postgres.py`](../app/backend/tests/postgres/test_equivalencias_modelo_postgres.py)): la inicialización borra la Orden de un Producto RT y conserva la copia de Productos RT y las equivalencias. La Orden nueva identifica el iPhone 12 y ofrece Batería y Diagnóstico Apple, y no Diagnóstico Multimarca.
- **Ensayo completo del despliegue** ([`ensayar_despliegue_uat1.py`](../supabase/scripts/validacion_uat/ensayar_despliegue_uat1.py), base `rma_ensayo_inicializacion`): **73 de 73**.
  1. **Base como el UAT:** 42 migraciones, TR-001, TR-002 y Tipos «Ficticio E2E» inactivos, y una Orden previa creada con `0b63047`.
  2. **Migraciones:** las 20 nuevas, con el backend anterior en marcha (62 en total). La Orden previa no cambia.
  3. **E2E con el backend nuevo,** antes de inicializar (usan TR-001 y TR-002): UX, V1.4 e integral, cada uno con su limpieza. La vuelta atrás detecta exactamente las Órdenes que `00042-suw` no lee.
  4. **`inicializar-uat` por la CLI:**
     - la vista previa (1 Orden, 4 heredados eliminables, 17, 22, 433 y 2) no escribe;
     - sin la huella, o con otra cantidad de Órdenes, se rechaza;
     - aplicada: verificada y repetida sin cambios;
     - en la base: 0 Órdenes y solo TR-OTROS sin Categoría; sin precios, puntajes ni insumos en las combinaciones nuevas;
     - se conservan los Clientes, los usuarios y los modelos;
     - los códigos TR no se reutilizan; integridad y stock conciliado; auditada.
  5. **Vuelta atrás inmediata:** `0b63047` lista las Órdenes (ninguna) y los Tipos nuevos.
  6. **Backend nuevo después de inicializar:**
     - Órdenes de Cliente Externo para un iPhone 13, un Samsung con modelo técnico y un Motorola sin modelo, con los trabajos compatibles y los rechazos esperados;
     - el Check-in con usuario y fecha;
     - una Mesa editada con los Tipos nuevos;
     - el catálogo cargado otra vez, sin cambios.

- **Suites:**
  - backend JSON 2425 de 2426, y la que falló (la lista de entornos anterior), corregida;
  - `tests/postgres` completa: 753 de 755; las dos expectativas (el conteo de vistas y los comentarios de la vista nueva, y un Tipo de prueba de las pruebas SQL), corregidas en `baea892` y repetidas;
  - frontend 411 de 411, typecheck y build;
  - `validate:all` y `validate:v1.4`.

#### `rma_validacion` (sin reinicio de Órdenes)

Antes de nada, el respaldo `rma_validacion_respaldo_rc5`. Es una copia lógica, porque el backend en el puerto 8000 tenía una sesión abierta y `CREATE DATABASE … TEMPLATE` no se podía usar sin cortarla: 85 tablas y 2121 filas, con el conteo y el MD5 de cada tabla y las secuencias iguales al origen.

1. **Migraciones 18 a 20:** aplicadas, aditivas. Integridad vacía; 15 Órdenes y 16 versiones.
2. **`depurar-tipos` de TR-005 a TR-008:** los cuatro, ELIMINABLE (sin historial). Eliminados con 4 Mesas, 55 precios por modelo y 2 requisitos; la verificación, correcta. TR-001 queda, inactivo, con sus 6 versiones de trabajos.
3. **`cargar-base`:** 2 Categorías, 4 combinaciones (TR-025 a TR-028), 54 compatibilidades y las 2 generales; correcta y repetida sin cambios. Las 379 compatibilidades anteriores no cambian.
4. **Resultado:** 17 Categorías, 22 combinaciones, 433 compatibilidades, TR-001 y TR-OTROS sin Categoría, y las 15 Órdenes, sus 16 versiones y el check-in sin cambios.

Para probar a mano: reiniciar el backend del puerto 8000 con este código (Vite toma solo el frontend).

#### Riesgos y decisiones restantes

- **Los E2E V1.4, UX e integral usan TR-001 y TR-002:**
  - se corren antes de la inicialización (ensayado); después ya no aplican;
  - la verificación posterior es la de la herramienta y la de los escenarios del navegador;
  - adaptarlos al catálogo CR es posterior;
  - el escenario 3 de `probar_configuracion_v2.py`, que crea Tipos sueltos, ya no aplica.
- **Fotos y PDF:** quedan en el almacenamiento sin su Orden. Se borran aparte, por nombre, con autorización.
- **Sin vuelta atrás de los datos:** después de la inicialización, solo el respaldo previo a ella (con las 62 migraciones) devuelve las Órdenes eliminadas ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13.3).
- **Pendiente del negocio:** confirmar en el inventario del UAT que sus Órdenes son descartables y si hay Clientes de prueba para eliminar. Siguen pendientes los precios, puntajes, insumos y el catálogo Multimarca completo (P-23 a P-26).

### VAL-36 (29/11/2026): «Registrar Check-in» no respondía al clic

Regresión de VAL-30 encontrada en la validación manual. En una Orden de Cliente Externo sin check-in, «Cliente y equipo» mostraba «Registrar Check-in», pero el clic no abría nada.

- **Causa raíz:**
  - Antes de que la reparación esté lista, el backend publica la acción en `acciones_custodia` (VAL-30).
  - El botón de «Cliente y equipo» (`BotonDeAccion`) solo pide abrir la ventana de la acción por su clave. La ventana existe si algún componente registró el formulario.
  - Nadie lo registraba: `CustodiaOrden` monta solo los de recepción, IMEI y nota, y `AccionesOrden` recorría solo `acciones_disponibles`. El panel buscaba la clave, no la encontraba y no mostraba nada, sin ningún error.
  - Con la reparación lista la acción llega en `acciones_disponibles` y funcionaba: por eso no fallaba en la entrega.
  - Las pruebas de VAL-30 verificaron la API y la lista de acciones, no el clic en la pantalla.
- **Corrección** (`f7bf490`, solo frontend):
  - `AccionesOrden` monta también el check-in de la custodia, con el mismo formulario y la misma ventana que en la entrega, una sola vez.
  - La barra no lo suma antes de que la reparación esté lista.
  - Después de un registro nuevo, el formulario limpia la observación y el motivo: si no, la corrección repetía la observación anterior, porque el formulario queda montado entre aperturas.
- **Sin cambios:** reglas de garantía, permisos, backend, catálogo y precios.
  - Un check-in registrado antes vale para la entrega: no se pide otra vez (`test_un_checkin_registrado_antes_vale_para_la_entrega`).
- **Para que no vuelva:** una prueba de contrato lee `acciones_de_custodia` del backend y exige que cada acción tenga su formulario montado.

| Prueba | Resultado |
|---|---|
| Navegador (Chrome con Playwright, Vite local → backend local → copia descartable `rma_val36_copia`) con el código anterior | El botón se ve; el clic no abre el formulario; sin errores de JavaScript (reproducido) |
| Navegador con la corrección, como Recepción | 9 de 9. El clic abre Verificado / No verificable. Guardar actualiza «Cliente y equipo» (resultado, usuario, fecha y observación) y pasa a «Corregir Check-in». La corrección exige motivo y conserva el registro anterior en el historial. Sin errores de JavaScript |
| Navegador como Técnico | No ve el botón |
| API después de la prueba | Dos registros con usuario y fecha; la corrección, con motivo y sin la observación anterior |
| Frontend | 394 de 394 (5 nuevas), typecheck y build |
| Backend focalizado (check-in, garantías, entrega, permisos, alta) | JSON 91 de 91; PostgreSQL 8 de 8 |

La prueba de navegador es un script fuera del repositorio: no hay Playwright ni una biblioteca de DOM entre las dependencias del frontend. Agregarlos queda como propuesta.

### VAL-35 (28/11/2026): depuración y reorganización del catálogo; sin candidata nueva

Detalle en [`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 14 (DEC-AJ-42 y 43; ABI-54 a 56). **`uat1-rc4` sigue siendo la candidata:** VAL-35 deja bloqueantes funcionales abiertos y no se etiquetó una versión nueva.

- **Hecho:**
  - CR-016 Diagnóstico y CR-017 Limpieza y mantenimiento, cada uno con Apple y Multimarca;
  - 54 compatibilidades Apple nuevas (433 incluidas, las 379 anteriores iguales); Multimarca sin modelos;
  - la depuración reproducible de Tipos heredados (migración 18, `depurar-tipos`);
  - Configuración sin «Tipos sin clasificar»;
  - la corrección del error de Mesas después de eliminar un Tipo (TR-002).
- **Ensayado solo en copias descartables:** en `rma_validacion`, TR-005 y TR-006 se pueden eliminar; TR-001 está bloqueado por 6 trabajos históricos; TR-002 ya no existe.
- **Bloqueantes de esta iteración:**
  - qué hacer con TR-007 y TR-008 (ABI-54);
  - la autorización para depurar `rma_validacion` y el inventario del UAT (ABI-56).
- **Posterior:** Multimarca con un modelo técnico no Apple (ABI-55).

### VAL-34 y VAL-22 (28/11/2026), de las pruebas manuales de `uat1-rc3`

**VAL-34, regresión de VAL-30:** «Nueva Orden» ya no mostraba la pregunta de la verificación, pero «Crear la orden» quedaba deshabilitado con «Para crear la Orden falta responder si se pudieron verificar las funcionalidades».

- **Causa raíz:** el estado del formulario seguía arrancando con la verificación vacía y `faltantesDelIngreso` la seguía exigiendo. Las dos eliminaciones de `c87a0ba` se aplicaron con un script que saltea un reemplazo si el texto nuevo ya está en el archivo. Al eliminar líneas, el texto nuevo es parte del original, así que el reemplazo no se hizo. La prueba unitaria llamaba a la función sin ese campo y no lo detectó.
- **Corrección** (`39fd0ac`, solo frontend): el alta ya no lleva ni exige la verificación, y el check-in queda realmente pendiente, sin ningún valor ficticio. El backend nunca la exigió para crear la Orden; desde VAL-30 tampoco el comprobante de ingreso.
- **Sin cambios:** «Registrar Check-in», las reglas de garantía, el historial y la exigencia en la entrega.
- **Para que no vuelva:** una prueba con el estado completo del formulario, que falla con el código de `uat1-rc3`, y otra que revisa que «Nueva Orden» no tenga la pregunta. Los demás parches de estas etapas se revisaron: ninguno tenía una eliminación salteada.

**VAL-22:** en Cliente Externo, «Nueva Orden» ya no muestra el párrafo «Crea la Orden sin trabajos…», y no se reemplaza por otro texto. Es solo un texto de pantalla: no estaba en la especificación funcional.

| Prueba | Resultado |
|---|---|
| Alta de Cliente Externo sin el campo, con el check-in pendiente, recepción, «+ Trabajo» y comprobante de ingreso; check-in posterior con su garantía (backend) | Pasa |
| «Crear la orden» con el estado completo del formulario (frontend) | Pasa (fallaba con `uat1-rc3`) |
| El párrafo de VAL-22 no está | Pasa |
| Entrega: sigue exigiendo el check-in con trabajos con garantía | Pasa (`test_garantia_checkin.py`) |
| Backend focalizado (alta, ingreso, check-in, garantía, entrega, documentos) | 123 de 123 |
| PostgreSQL focalizado | 76 de 76 |
| Frontend | 385 de 385, con typecheck y build |

La pasada en el navegador sigue PENDIENTE.

### Correcciones VAL-30 a VAL-32 (28/11/2026), de la prueba manual A

| VAL | Qué | Ya existía | Qué cambió |
|---|---|---|---|
| VAL-32 | En «+ Trabajo», la opción elegida muestra Tipo, Variante, Modelo técnico y precio (o «Pendiente de definición»). El trabajo creado muestra el Tipo y, debajo, Variante y Modelo | La compatibilidad, el precio por modelo y su copia en el trabajo (`modelo_equipo_id`) | La API informa `tipo_nombre`, `variante_nombre` y `modelo_equipo_nombre` por trabajo y `modelo_tecnico_nombre` del equipo (campos de la salida, sin migración). El resumen se ve en el formulario y en el trabajo. La compatibilidad no se tocó (DEC-AJ-41) |
| VAL-31 | El precio aplicado se conserva aunque cambie el catálogo | Todo: la copia en la versión del Detalle (DEC-AJ-12), versiones inmutables, documentos con su propio contenido | Solo pruebas de regresión: el precio por modelo editado o importado no cambia el trabajo, el comprobante, el pago ni el saldo, y un trabajo nuevo toma el precio nuevo (DEC-AJ-40) |
| VAL-30 | «Registrar Check-in» junto al Equipo, desde el alta hasta la entrega: Pendiente, Verificado o No verificable, con observación. «Nueva Orden» ya no pregunta por la verificación | La acción de check-in (con la reparación lista), sus efectos sobre la garantía y la corrección con motivo y versiones (DEC-MI-01, 05, DEC-AJ-04) | Disponible desde el alta; una columna `rma.checkin.observaciones` (migración aditiva `20261129000100`, la 17 pendiente en el UAT); el comprobante ya no exige la pregunta del alta (DEC-AJ-39) |

**Reglas de garantía identificadas (sin cambios):**

- Verificado: la garantía con check-in del Tipo; No verificable: la sin check-in. Por defecto son 90 y 30 días (DEC-MI-01, DEC-CFG-06).
- Registrarlo reasigna la garantía sugerida de cada trabajo no cancelado, sin pisar un ajuste manual; los trabajos agregados después toman la del check-in vigente.
- Pendiente: rige el plazo del Tipo (ABI-39, abierto).
- La entrega lo exige en Cliente Externo con trabajos realizados con garantía mayor a cero y lo registra si falta (DEC-AJ-04). Corregirlo exige motivo y conserva las versiones (DEC-MI-05). El plazo corre desde la entrega.
- Las garantías ya registradas no cambian: la respuesta anterior del alta no se convierte en check-in.

**Pendiente de aprobación (solo esto):** si un check-in registrado antes de que la reparación esté lista debe volver a confirmarse al entregar. Hoy vale, como cualquier check-in registrado.

**Prueba A repetida por API** (no en el navegador): Cliente Externo → iPhone 15 → «+ Trabajo» → Cambio de batería · Apple. La API devuelve Tipo «Cambio de batería», Variante «Apple», Modelo «Apple iPhone 15» y el precio del modelo, copiado en el trabajo. La pasada en el navegador sigue PENDIENTE.

### Cierre técnico (28/11/2026)

| # | Punto | Estado | Resultado |
|---|---|---|---|
| 1 | Herramienta de carga | LISTO | `inventario` y `cargar-base` ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 13). Sin HTTP, entornos permitidos, identificación del destino, vista previa `READ ONLY` con huella, autorización, respaldo, `SERIALIZABLE`, idempotente, auditada y con verificación posterior. Nunca ejecutada en el UAT |
| 2 | Inventario del UAT | PENDIENTE | No se obtuvo: en esta sesión no hay un acceso seguro y autorizado, y traer la credencial la expondría. La consulta es de solo lectura (transacción `READ ONLY` y rol `rma_respaldo`, sin escritura), está restringida a `uat-lectura` y está probada con 42 y 58 migraciones. El comando para la persona responsable está en la sección 13.3 de ese documento |
| 3 | Riesgos y recuperación | LISTO | Dos incompatibilidades de `00042-suw` con VAL-15: la autorización y el comprobante emitido, inmutable. Ninguna tercera. Estrategia: corrección hacia adelante, o restauración del punto de recuperación (el respaldo posterior al despliegue, con 58 migraciones), con lo que se pierde y la verificación. Ensayo 32 de 32 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13) |
| 4 | Pruebas | LISTO | Sección 7 |
| 5 | Bloqueantes restantes | — | Sección 9 |
| 6 | Versión candidata | LISTO | `uat1-rc2` (sección 8); después, `uat1-rc3` con VAL-30 a VAL-32 |

### Cierre de bloqueantes (27/11/2026)

## 0. Entregable

| # | Punto | Estado | Resultado |
|---|---|---|---|
| 1 | Carga en `rma_validacion` | LISTO | Respaldo `rma_validacion_respaldo_20261128` verificado igual. Vista previa, aplicación (carga `8c45c023…`), repetición sin cambios y huellas de lo histórico idénticas al respaldo ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 10) |
| 2 | Reutilización de TR-003 y TR-004 | LISTO | Cambio de batería · Apple y Cambio de módulo · Apple. Conservan nombre, 35 precios, requisito, insumo, EST-001 e historial, con 27 compatibilidades cada uno. TR-001, TR-002 y TR-005 a TR-008, sin cambios |
| 3 | Compatibilidades | LISTO | **379**: 405 menos las 26 de Botón home, que queda solo para el iPhone 8 Plus. Sin duplicados. Flex proximidad se mantiene (PENDIENTE de negocio) |
| 4 | E2E | LISTO en local | UX de Recepción adaptado al alta sin trabajos, 47 de 47, con el catálogo; V1.4 60 de 60; integral 63 de 63. Cada uno con línea de base y limpieza selectiva. En el UAT, después del despliegue |
| 5 | Escenarios A a E | PENDIENTE | **No hubo navegador** en esta sesión: no hay herramienta de navegador disponible ni Playwright instalado, y no se descargó. No se declaran aprobados. Verificación **por API**, que no los reemplaza: 23 de 23 sobre una copia descartable de `rma_validacion` (sección 6) |
| 6 | Carga controlada en el UAT | LISTO (28/11) | Herramienta implementada y probada (arriba). Su ejecución en el UAT, PENDIENTE de autorización |
| 7 | Plan de despliegue | LISTO | [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13. Ensayo local de las 16 migraciones sobre las 42 del UAT, con la carga, los E2E y la vuelta atrás: 49 de 49 |
| 8 | Bloqueantes restantes | — | Sección 9 |
| 9 | Commits y documentación | LISTO | Sección 11 |

## 1. Entorno local

| Punto | Estado | Detalle |
|---|---|---|
| Migraciones en `rma_validacion` | LISTO | 85 tablas, las mismas que tendrá el UAT después de las 16 migraciones |
| Respaldo | LISTO | `rma_validacion_respaldo_20261128`: copia completa (`CREATE DATABASE … TEMPLATE`) anterior a la carga. Conteos y huellas iguales a los de la base en ese momento. El nombre lleva el 28 por error; es del 27/11/2026 |
| Backend con el código actual | LISTO | `127.0.0.1:8000` sobre `rma_validacion`, reiniciado con el código de esta etapa. Para reiniciarlo: [`VALIDACION_LOCAL.md`](VALIDACION_LOCAL.md), sección 2.4 |
| Frontend | LISTO | Vite en modo desarrollo en `5173` |
| Catálogo cargado | LISTO | 15 Tipos, 18 combinaciones y 379 compatibilidades. `rma_validacion` no cambió desde la carga (conteos y huellas iguales al terminar) |
| Sincronización de Ventas y Productos RT | PENDIENTE | En local no hay origen configurado. `rma_validacion` no tiene copias de Productos RT (por eso el escenario B no se puede ensayar ahí) |
| Datos de validación local | LISTO | `cargar_datos_validacion.py` crea las Órdenes sin `trabajo_inicial` y agrega el trabajo con «+ Trabajo» (VAL-21). Probado en una base descartable: las 4 Órdenes de ejemplo |

## 2. Tipos de reparación anteriores

DEC-AJ-38, aprobada y registrada en `rt-rma-app` (`eb0bfbc`; la fecha se corrigió en `09d59f2`):

- **Vínculos explícitos por entorno** (`--vinculos ARCHIVO.json`): un Tipo existente, sin clasificar, se clasifica como la combinación y conserva código, nombre, precios por modelo, puntaje, garantías, insumos, requisitos, Mesas e historial.
- **Validaciones:**
  - el Tipo existe;
  - no está clasificado;
  - no es «Otros»;
  - se vincula una sola vez y a una combinación sin Tipo propio.
- **Vista previa:** lista lo que conserva cada Tipo y quién lo referencia.

| Tipo en `rma_validacion` | Decisión | Estado |
|---|---|---|
| TR-003 Cambio de batería | Vinculado a CR-001 · Apple | LISTO (aplicado) |
| TR-004 Cambio de módulo | Vinculado a CR-002 · Apple | LISTO (aplicado) |
| TR-005, TR-006 y TR-008 | Posibles equivalentes ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 12). No se vinculan | PENDIENTE (negocio) |
| TR-001 | Se mantiene. Desactivarlo cuando CR-001 · Apple tenga el precio del iPhone 14 | PENDIENTE (decisión) |
| TR-002 y TR-007 | Se mantienen sin clasificar | LISTO |

Las Órdenes registradas no cambian. Las 10 de `rma_validacion` con TR-003 o TR-004 son de modelos compatibles. TR-003 y TR-004 tienen 8 precios de modelos fuera de los 27: quedan guardados, pero no se usan.

**En el UAT los Tipos son otros** (TR-001 a TR-003 de desarrollo, TR-004 a TR-009 «Ficticio E2E» inactivos y TR-OTROS): su archivo de vínculos sale de su inventario ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 13.3).

## 3. Compatibilidades Apple

| | Cantidad |
|---|---|
| Originales (15 combinaciones Apple o Apple-express × 27 modelos) | 405 |
| Excluidas: CR-014 Botón home · Apple para los 26 modelos del iPhone X en adelante (sin botón físico) | 26 |
| **Aprobadas y cargadas** | **379** |

- **Botón home** queda solo para el iPhone 8 Plus.
- **Revisadas y sin excluir,** porque el componente existe en los 27: tapa trasera, cámaras, limpiezas, pin de carga, parlante auricular, vidrio de cámara, flex power y flex de volumen.
- **Flex proximidad** se mantiene; falta que el Taller confirme si se ofrece como trabajo aparte en los modelos con Face ID.
- **No se amplió** a los nueve modelos adicionales (iPhone 8, 16e, 17, SE y otros; C5).

## 4. Carga del catálogo

| Revisión | Resultado |
|---|---|
| `validar --vinculos` | 0 errores, 0 advertencias y 5 pendientes Multimarca |
| Vista previa contra `rma_validacion` | 3 variantes, 15 Tipos, 16 Tipos + Variante nuevos y 2 reutilizados, 27 modelos existentes, 379 compatibilidades |
| Aplicación | Carga `8c45c023-c474-462e-9310-1c0afe3817f9`, en una transacción |
| Repetición | «Sin cambios», sin otra carga |
| Conteos | `cambio_configuracion` 348 → 885; carga 0 → 1; Tipos de nivel 1 0 → 15; compatibilidades 0 → 379; `tipo_reparacion` 9 → 25; variantes 0 → 3 |
| Histórico | Huellas idénticas al respaldo: Órdenes, trabajos, versiones, piezas, eventos, documentos, precios por modelo, requisitos, insumos y Mesas |
| Precios, puntajes, insumos | Ninguno nuevo: las 16 combinaciones nuevas nacen con precio pendiente y puntaje 0 |
| Verificación posterior | [`03_verificacion_carga.sql`](../supabase/scripts/catalogo_uat/03_verificacion_carga.sql): `correcta` |

## 5. Equivalencias de los productos RT

Sin cambios respecto de la preparación. En una base descartable, con la planilla de prueba como origen: 12 de 12 vinculadas automáticamente, 8 modelos técnicos, idempotente. El número real (unos 1500) solo puede salir de la primera sincronización en el UAT. Después hay que revisar todas las AMBIGUA y PENDIENTE y tomar muestras de las aprobadas.

El SE 2020 (MOD-0031) se identifica, pero no está entre los 27: no ofrecerá reparaciones Apple. No conviene usarlo en el escenario B.

## 6. Escenarios de UAT 1

**Pasada en el navegador: PENDIENTE.** En esta sesión no hubo herramienta de navegador ni Playwright instalado, y no se descargó software para conseguirlo. Ningún escenario se declara aprobado.

**Verificación por API** ([`verificar_escenarios_uat1.py`](../supabase/scripts/validacion_local/verificar_escenarios_uat1.py)): **23 de 23**. Corrió sobre una copia descartable de `rma_validacion` con la carga aplicada, con un backend temporal, y la copia se borró después, así que `rma_validacion` queda limpia para la pasada manual. Comprueba las reglas que usa la pantalla, no la pantalla:

| Escenario | Por API | Qué falta en el navegador |
|---|---|---|
| A. Cliente Externo | iPhone 15 (MOD-0018) con su modelo técnico y «Requiere agregar trabajos». El filtro ofrece Cambio de batería Apple y Apple-express, sin Multimarca, y el backend rechaza Multimarca (`TRABAJO_INCOMPATIBLE`). TR-003 toma el precio del modelo. «Finalizar la definición» emite el comprobante de ingreso. Con un precio pendiente, se rechaza; Recepción no puede definir un precio manual y Coordinación sí, con motivo; después se finaliza y queda en cola. El Técnico la toma en EST-001 | La pantalla completa, con los avisos y la agrupación por Tipo |
| B. Equipo RT | No se cubre: `rma_validacion` no tiene copias de Productos RT. Lo cubren las pruebas de PostgreSQL de C1 a C4 | Todo |
| C. Apple-express | Apple y Apple-express en la misma Orden son dos trabajos con código y nombre propios. Apple-express nace sin precio | La pantalla |
| D. Modelo sin identificar | Sin `MOD-…`, se admite la variante Apple por marca, con el precio pendiente, y Multimarca sigue rechazada | El aviso de modelo no identificado y la aprobación de una equivalencia |
| E. Integridad histórica | OR-000010 se lee en reparación, con TR-001 y TR-003. El trabajo de TR-003 conserva su nombre y sus finanzas se leen | Comprobantes e historial en pantalla |

**Precondición nueva del escenario A:** en `rma_validacion` no hay batería compatible con el iPhone 15. Con TR-003 la Orden queda «Esperando repuestos» (correcto) y no llega a la cola. Para ver la toma del Técnico, usar un iPhone 14 (MOD-0014, con stock) o cargar antes una batería del iPhone 15.

Lista para el navegador:

### Preparación (Administración)

- [x] Carga del catálogo aplicada en el entorno, con su vista previa revisada (`rma_validacion`).
- [ ] Equivalencias revisadas: sin AMBIGUA ni PENDIENTE en los productos elegidos (en el UAT).
- [ ] Precio para el modelo del escenario A, o un usuario con permiso de precio manual (Coordinación o Administración).
- [ ] Mesa habilitada para la combinación elegida. TR-003 ya está en EST-001; una combinación nueva se habilita en Configuración › Tipos de reparación › Mesas.

### A. Cliente Externo (Recepción, después Técnico)

- [ ] Nueva orden: cliente ficticio y equipo **iPhone 15 (MOD-0018)** elegido del catálogo técnico. El formulario ya **no** pregunta si se pudieron verificar las funcionalidades (VAL-30).
- [ ] Se abre la Orden en «Requiere agregar trabajos», con el modelo técnico iPhone 15. En «Cliente y equipo»: «Modelo técnico: Apple iPhone 15» y «Check-in: Pendiente», con el botón «Registrar Check-in».
- [ ] «Registrar Check-in» (VAL-30): elegir Verificado o No verificable, con una observación opcional. Queda con quién y cuándo. Corregirlo pide motivo y conserva el registro anterior.
- [ ] «+ Trabajo» muestra solo lo compatible, agrupado por Tipo con sus variantes. Cambio de batería ofrece Apple y Apple-express; no hay variantes Multimarca.
- [ ] Elegir **Cambio de batería · Apple** (VAL-32): debajo del selector se ven **Tipo** Cambio de batería, **Variante** Apple, **Modelo** Apple iPhone 15 y **Precio** de esa combinación, o «Pendiente de definición». Con precio, toma el del modelo; sin precio, un usuario con permiso define el precio manual con motivo.
- [ ] El trabajo creado muestra «Cambio de batería» y, debajo, «Variante: Apple · Modelo: Apple iPhone 15», con el mismo precio. Cambiar después el precio del catálogo no lo modifica (VAL-31).
- [ ] «Finalizar la definición» emite el comprobante de ingreso y deja la Orden en cola, o en «Esperando repuestos» si no hay la pieza. Con el precio pendiente, se rechaza y lo avisa.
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

- [ ] OR-000010 (en reparación, con TR-001 y TR-003) muestra los mismos Tipos, precios, versiones y estado que antes de la carga.
- [ ] Sus comprobantes y su historial no cambiaron.
- [ ] Con TR-003 vinculado, el trabajo registrado sigue con el mismo código y nombre.

## 7. Pruebas técnicas (27/11/2026)

| Pruebas | Resultado |
|---|---|
| Backend completo en JSON | 2351 pasan y 29 se saltean, 0 fallas |
| `tests/postgres` completo | 652 pasan y 1 falla: el inventario de tablas de `test_base_local.py` esperaba 80 y el esquema tiene 85 (las 5 del catálogo y las equivalencias). Se actualizó el inventario y el archivo pasa 18 de 18 |
| Frontend | 373 de 373; typecheck y build correctos |
| `ruff check . ../../supabase/scripts` (como el CI), `validate:all` y `validate:v1.4` | En verde |
| Ensayo del despliegue ([`ensayar_despliegue_uat1.py`](../supabase/scripts/validacion_uat/ensayar_despliegue_uat1.py)) | 49 de 49 ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13) |
| E2E en el ensayo | UX 47 de 47, V1.4 60 de 60 e integral 63 de 63 |
| SQL de la carga en el UAT | Inventario con 42 y 58 migraciones, `listo` en una base sin carga, `correcta` en `rma_validacion` |
| Verificación por API de los escenarios | 23 de 23 |

**Cierre técnico (28/11/2026):**

| Pruebas | Resultado |
|---|---|
| Herramienta, sin base (entornos, URL, análisis del inventario) | 17 de 17 |
| Herramienta sobre PostgreSQL: destino incorrecto, servidor, solo lectura (vista previa, transacción, conexión e inventario), huella, autorización y respaldo, huella vencida (antes y dentro de la transacción), auditoría y verificación, idempotencia, atomicidad, vínculos aprobados, configuración existente y usuario | 15 de 15 |
| Catálogo, catálogos administrables y clasificación del reinicio, sobre PostgreSQL | 35 de 35 (con la herramienta) |
| Catálogo, conciliación, equivalencias, consultas registradas y matriz de permisos | 257 de 257 |
| CLI contra `rma_validacion` | Inventario y vista previa («Sin cambios», con huella): conteos y huellas de la base iguales antes y después |
| Inventario sobre una base con 42 migraciones | Correcto (los Tipos de desarrollo, con su análisis) |
| Ensayo de recuperación ([`ensayar_recuperacion_uat1.py`](../supabase/scripts/validacion_uat/ensayar_recuperacion_uat1.py)) | 32 de 32 |
| Ensayo del despliegue, repetido con el código de `uat1-rc2` | 49 de 49 (UX 47, V1.4 60 e integral 63) |
| `ruff check . ../../supabase/scripts` (como el CI) | En verde |

**Hallazgo corregido:** la vista previa de los vínculos bloqueaba la fila del Tipo (`FOR UPDATE`). Ahora lee sin bloquear ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 13.2).

**Regresiones reales encontradas y corregidas el 27/11** (solo herramientas, sin cambios en la aplicación):

- **`01_reiniciar.sql` y `06_limpiar_e2e.sql` no clasificaban las 13 tablas** de las 16 migraciones nuevas. En el UAT habrían abortado con «Tablas de rma sin clasificar» y la limpieza del E2E no habría funcionado. La prueba `tests/postgres/test_reinicio_clasificacion.py` lo detectaba, pero no se había corrido completa. Ahora:
  - operativas: `detalle_pieza`, `descuento_recalculo` e `importacion_precio`;
  - maestras: las del catálogo, `equivalencia_modelo` y `carga_catalogo_reparaciones`.
- **`probar_ux_recepcion.py`** enviaba `trabajo_inicial` en Cliente Externo. Ahora:
  - crea la Orden sin trabajos, recibe el equipo y agrega el trabajo con «+ Trabajo»;
  - comprueba el rechazo de `trabajo_inicial` y la situación «Requiere agregar trabajos»;
  - suma el escenario 1b, de compatibilidad con el catálogo;
  - el escenario 6 crea su Orden sin recepción física, porque prueba un equipo que nunca ingresó.
- **`cargar_datos_validacion.py`** tenía el mismo problema que `probar_ux_recepcion.py` y quedó igual de adaptado.
- **Inventario de tablas** de `tests/postgres/test_base_local.py`: esperaba 80 y el esquema tiene 85. Se actualizó, igual que se hizo antes con `supabase/tests/10_esquema.sql`. Con 80, la suite `postgres` del CI habría fallado.

## 8. Versión candidata e integración

| | `rt-rma-mvp` | `rt-rma-app` |
|---|---|---|
| Rama | `feat/ajustes-funcionales-uat` | `spec/ajustes-funcionales` |
| Etiqueta local | `uat1-rc4` (las anteriores, `uat1-rc3`, `uat1-rc2` y `uat1-rc1`, sin cambios) | `uat1-rc4` = `uat1-rc3` (`dc3ff68`, DEC-AJ-39 a 41; VAL-34 y VAL-22 no cambian la especificación); `uat1-rc2` = `uat1-rc1` (`09d59f2`) |
| Relación con lo publicado | `origin/mvp-v2` (`0b63047`, en el UAT) es ancestro: integración por avance rápido, `merge-tree` sin conflictos | `origin/spec/ajustes-funcionales` es ancestro: publicación por avance rápido |
| Copia funcional | `business/` = `rt-rma-app` `dc3ff68`, verificada por `validate:all` | — |
| Migraciones | 17 aditivas pendientes en el UAT con `uat1-rc4`, ensayadas en orden sobre las 42 (49 de 49). VAL-35 agrega la 18 (`20261130000100`), aplicada en las pruebas sobre bases nuevas y en una copia de `rma_validacion`; el ensayo completo del despliegue no se repitió | — |

- **Fetch:** el último es del 24/11/2026. Antes de integrar hay que repetir `git fetch` y esta revisión.
- **`main` de `rt-rma-app` diverge (PENDIENTE, anterior a esta etapa):**
  - tiene `c79fea1` (26/10/2026), que saca el estado de implementación del registro de decisiones a `traceability/estado-implementacion-v1.4.yaml`;
  - ninguna rama `spec/…` posterior se integró en `main`, y el `merge-tree` da conflictos en el registro de decisiones, el README de consolidación y la matriz;
  - no bloquea UAT 1, porque la práctica vigente es publicar la rama `spec/…` y dejar `main` sin cambios. Sí hay que resolverlo antes de consolidar en `main` (P0-2).

Despliegue, orden de ejecución, verificaciones y vuelta atrás: [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13.

## 9. Riesgos y bloqueantes

| Punto | Clasificación | Qué falta y acción mínima |
|---|---|---|
| Pasada en el navegador | BLOQUEANTE | Escenarios A a E (sección 6) y validación manual pendiente de los ajustes funcionales ([`ajustes-funcionales-discovery.md`](ajustes-funcionales-discovery.md), secciones 12 a 16). En local, sobre `rma_validacion`, ya está todo listo |
| Inventario del UAT y vínculos aprobados | PENDIENTE (autorización) | La persona responsable corre `inventario --entorno uat-lectura` ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 13.3); después se revisa la propuesta y se aprueba `vinculos/uat.json` |
| Carga del catálogo en el UAT | PENDIENTE (autorización) | Herramienta lista. Con autorización: `cargar-base` (vista previa, huella, autorización, respaldo y verificación) |
| Vuelta atrás después de la pasada manual | PENDIENTE (aceptación) | Estrategia lista y ensayada ([`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13.2). Con Órdenes de Recepción, la vuelta atrás exige restaurar el punto de recuperación y perder lo posterior; si no, se corrige hacia adelante. Aceptarlo antes de la pasada manual |
| Push, integración, CI y despliegue | PENDIENTE (autorización) | Sección 8 y [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 13 |
| Precios | PENDIENTE | Las 16 combinaciones nuevas nacen sin precio: el escenario A usa TR-003 (con precio) o un precio manual autorizado |
| Stock para el escenario A | PENDIENTE | Sin batería del iPhone 15, la Orden espera repuestos (sección 6) |
| Equivalencias en el UAT | PENDIENTE | Unas 1500 por revisar después de la primera sincronización |
| Datos reales de Productos RT en el UAT | PENDIENTE | Siguen las reglas de P1-19 |
| TR-007 y TR-008 frente a CR-016 y CR-017 (ABI-54) | BLOQUEANTE (negocio) | Elegir A, B, C o D ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 14.2). Mientras tanto quedan en «Pendientes de migrar» |
| Depuración de Tipos heredados (ABI-56) | PENDIENTE (autorización) | `rma_validacion`: autorizar TR-005 y TR-006 (sección 14.4); TR-001 queda bloqueado y en la consulta. UAT: inventario de solo lectura y lista aprobada por nombre |
| Multimarca con modelo técnico no Apple (ABI-55) | PENDIENTE (posterior) | Propuesta: un indicador por variante, sin filas por modelo |
| Flex proximidad del iPhone X en adelante | PENDIENTE (negocio) | Confirmar con el Taller |
| Modelos fuera del catálogo (C5) | PENDIENTE | Elegir productos de los 27 para UAT 1 |
| `main` de `rt-rma-app` | PENDIENTE (anterior) | Sección 8 |

## 10. Habilitación

- [x] Esquema local completo, con las migraciones aplicadas.
- [x] Planes de tipos anteriores y de Botón home aprobados (DEC-AJ-38).
- [x] Carga aplicada y verificada en `rma_validacion`, con respaldo.
- [x] E2E de UX adaptado; E2E de UX, V1.4 e integral en verde contra el código nuevo, con limpieza selectiva.
- [x] Ensayo del despliegue de las 16 migraciones sobre las 42, con carga y vuelta atrás.
- [x] Suites completas, typecheck, build, lint y `validate:all` en verde.
- [x] Procedimiento de carga en el UAT diseñado, con sus SQL probados.
- [x] Ejecución aislada de la carga en el UAT, implementada y probada (28/11).
- [x] Estrategia de recuperación ensayada, con la consulta de lo que se perdería (28/11).
- [ ] Escenarios A a E y validación manual en un navegador. **BLOQUEANTE**
- [ ] Aceptación de la vuelta atrás después de la pasada manual (restaurar el punto de recuperación). PENDIENTE
- [ ] Ramas publicadas e integradas, con el CI en verde. PENDIENTE (autorización)
- [ ] Inventario de tipos y archivo de vínculos del UAT. PENDIENTE (autorización)
- [ ] Carga del catálogo en el UAT. PENDIENTE (autorización)

## 11. Commits

Ver la sección «Cierre de bloqueantes de UAT 1» de [`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md).
