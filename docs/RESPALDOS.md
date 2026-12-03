# Respaldos y recuperación del UAT

Respaldo mínimo, cifrado y restaurable de la base del UAT (Supabase PostgreSQL), con su procedimiento de recuperación.

**Estado (11/11/2026): operativo.**

- Respaldo diario de São Paulo (`pcdnmhzwhzymznojndrn`) a las 03:00 de Argentina, con un rol de solo lectura.
- La primera copia se generó y verificó, y la restauración completa se ensayó en la nube (sección 3).
- **Descifrado con la clave real: OK.** La persona responsable descifró en su máquina, con su clave privada, `rma.dump.age` y `auth.dump.age` de la copia `uat/20261111T193144Z`: los dos dan `PGDMP`. Borró los descifrados; la clave no se compartió.
- La primera ejecución programada es el 12/11/2026 a las 06:00 UTC. Hasta entonces, el Scheduler se probó disparado a mano.

## 1. Opciones evaluadas

| Opción | Disponible | Decisión |
|---|---|---|
| Copias administradas de Supabase (diarias y PITR) | No en plan Free: «We automatically back up all Pro, Team, and Enterprise Plan projects» ([backups](https://supabase.com/docs/guides/platform/backups)) | Descartada mientras el UAT siga en Free. Pasar a Pro las incluye, con costo |
| JSON de tablas (`reinicio_uat/00_exportar.sql`) | Sí | Útil para auditar, **no es un respaldo restaurable** por sí solo: no lleva secuencias ni Auth y no tiene restauración automatizada |
| `pg_dump` lógico, cifrado, en un Cloud Run Job programado | Sí, con la infraestructura actual (Cloud Run, Secret Manager, GCS) | **Elegida y activa:** menor complejidad y costo |

## 2. Qué se respalda

[`supabase/scripts/respaldo/respaldar.sh`](../supabase/scripts/respaldo/respaldar.sh), en `postgres:17-alpine`. Cada ejecución deja `uat/<marca UTC>/`:

| Archivo | Contenido | Protección |
|---|---|---|
| `rma.dump.age` | Datos de todo el esquema `rma`, con los valores de las secuencias (`pg_dump` custom, `--data-only`). El esquema no va: sale de las migraciones del repositorio | Cifrado con `age` |
| `auth.dump.age` | `auth.users` y `auth.identities`, con esquema y datos. Contiene los hashes de las contraseñas | Cifrado con `age` |
| `manifiesto.json` | Versión de `pg_dump`, migraciones aplicadas, conteos por tabla, secuencias, cantidad de cuentas | Sin datos de negocio ni personales |
| `SHA256SUMS` | Sumas de los tres archivos | — |

**Conexión, sin credencial de administración:**

El Job usa el rol `rma_respaldo`, creado con [`crear_secreto_respaldo.py`](../supabase/scripts/respaldo/crear_secreto_respaldo.py):

- **Permisos:** `LOGIN` y `BYPASSRLS`, miembro de `pg_read_all_data` con `INHERIT TRUE, SET FALSE`.
  - `pg_read_all_data` da lectura de tablas y secuencias y `USAGE` sobre los esquemas, incluido `auth`. No da escritura ni DDL.
  - `BYPASSRLS` hace falta porque `auth.users` y `auth.identities` tienen RLS y `pg_dump` no respalda tablas filtradas.
- **Límites:** `default_transaction_read_only = on`, 2 conexiones y `statement_timeout` de 5 minutos.
- **Verificado en una transacción revertida:** lee `rma`, `auth` y las migraciones, y la escritura es rechazada.
- **Credencial:** la contraseña se genera al azar y va directo a Secret Manager. Nadie la ve, y la base recibe solo el verificador SCRAM.
- **Conexión:** pooler en modo sesión, `aws-0-sa-east-1.pooler.supabase.com:5432` (el que admite `pg_dump`), con `sslmode=verify-full` y la CA `supabase-ca.crt` montada en el Job.

**Cifrado:**

- Con la clave **pública** de `age` (`age1zen3sqv9…yazx5`), la única que tiene el Job.
- La clave **privada** no está en GCP ni en el repositorio: la guarda la persona responsable, en su gestor de contraseñas y con una copia fuera de línea. Sin ella el respaldo no se puede leer.
- Los volcados sin cifrar solo existen en un temporal del contenedor, con `umask 077`, y se borran al terminar.

**Escritura en el bucket:**

- Los cuatro archivos se arman completos en el temporal y se copian de a uno.
- El Job relee el destino y falla si `SHA256SUMS` está vacío o no coincide.
- **Motivo:** la cuenta del Job solo crea objetos. Con streaming writes, gcsfuse puede crear un objeto vacío al abrir el archivo y después necesitar sobrescribirlo, y el error de cierre no siempre llega al shell. La primera ejecución quedó así: `SHA256SUMS` en 0 bytes y el Job con éxito igual. Se borró y se corrigió el script.

**Fuera de la base:**

- **Fotos:** `gs://rt-rma-uat-fotos`, en GCS, no en Supabase.
  - Borrado suave de 7 días. **Versionado activo desde el 03/12/2026** (P2-11), con una regla de ciclo de vida que borra solo las versiones no vigentes (`isLive: false`) a los 30 días de dejar de serlo. Las vigentes nunca se borran por antigüedad.
  - Un objeto borrado o reemplazado se recupera de su versión no vigente (30 días) o del borrado suave (7 días): `gcloud storage ls --all-versions` y `gcloud storage cp gs://…#<generación> …`.
- **PDF originales de las conciliaciones de inventario** (cuando se publique la funcionalidad; sección 7): mismo bucket, prefijo `conciliaciones/<sha256>.pdf`. **El versionado (P2-11) es requisito previo** a guardar el primer PDF real.
- **Documentos emitidos:** se generan desde la base; no hay archivos que respaldar (`archivo_clave` vacío).
- **Configuración de Auth y claves del proyecto:** no están en la base. Se documentan en [`MIGRACION_SUPABASE_SAO_PAULO.md`](MIGRACION_SUPABASE_SAO_PAULO.md), sección 4, y se repiten a mano.

## 3. Restauración

[`supabase/scripts/respaldo/restaurar.sh`](../supabase/scripts/respaldo/restaurar.sh). El modo `ensayo` es el valor por defecto. Antes de descifrar verifica `SHA256SUMS`.

**Datos (`RMA_RESTAURAR_PARTE=rma`), sobre una base con las mismas migraciones** (las que lista el manifiesto). Si no coinciden, aborta. En una sola transacción:

1. `session_replication_role = replica`, para que los triggers de inmutabilidad, saldos y secuencia de eventos no se disparen y las filas vuelvan tal cual;
2. vacía todas las tablas de `rma` y carga datos y secuencias;
3. vuelve a `origin` y verifica los conteos de cada tabla contra el manifiesto y `verificar_integridad()`;
4. en `ensayo` revierte todo («ENSAYO OK»); en `aplicar` confirma.

**Cuentas (`RMA_RESTAURAR_PARTE=auth`):**

- Se cargan en una **base de trabajo**, nunca sobre el esquema `auth` de un proyecto (el script lo rechaza).
- Las cuentas del proyecto se recrean desde esa base con el método ya probado en la migración, que conserva id y contraseña:

  ```bash
  python supabase/scripts/migracion_sp/migrar_uat.py cuentas --origen <url de la base de trabajo> --destino <ref> --auth-url https://<ref>.supabase.co --aplicar
  ```

**Escenarios:**

| Caso | Pasos |
|---|---|
| Error de datos en el mismo proyecto | `restaurar.sh` `rma` sobre el proyecto (ensayo y después aplicar), con una conexión de administración. Las cuentas no se tocan |
| Proyecto perdido | Proyecto nuevo y configuración de Auth (sección 4 de la migración) → `supabase db push` → `restaurar.sh` `rma` → base de trabajo con `restaurar.sh` `auth` → `migrar_uat.py cuentas` → `rma_api`, `rma_respaldo` y sus secretos → nueva revisión de Cloud Run. Es el mismo recorrido ya ejecutado en la migración a São Paulo |
| Foto borrada | Dentro de los 7 días: `gcloud storage restore`. Con versionado: la versión anterior |
| PDF de una conciliación borrado o alterado | Igual que una foto (sección 7). La descarga lo detecta: verifica el SHA-256 registrado en la base |

**Ensayo en la nube** ([`ensayar_restauracion.sh`](../supabase/scripts/respaldo/ensayar_restauracion.sh)): la cadena completa con datos reales y sin la clave privada.

- **Comando:**

  ```bash
  gcloud run jobs execute rt-rma-respaldo-db --region southamerica-east1 --project rosariotecno-460217 \
    --args /respaldos/_herramientas/ensayar_restauracion.sh --wait
  ```

  En Git Bash, usar PowerShell: Git Bash convierte `/respaldos/...` en una ruta de Windows.
- **Recorrido:**
  1. Respalda São Paulo con la misma conexión de solo lectura, cifrado con una clave `age` que se genera y se borra dentro del contenedor. No escribe en el bucket.
  2. Levanta un PostgreSQL temporal con las migraciones de `_herramientas/migraciones`.
  3. Restaura `rma` en ensayo y en aplicar; compara secuencias y restaura Auth en una base de trabajo.
- **Resultado del 11/11/2026, ejecución `rt-rma-respaldo-db-tjjmb`: OK.**
  - 20 migraciones aplicadas.
  - `rma`: ensayo revertido y aplicación con las 45 tablas, sus conteos e integridad sin problemas.
  - Secuencias iguales al manifiesto.
  - Auth: 4 cuentas.
- **Resultado del 12/11/2026, después de aplicar la migración 21, ejecución `rt-rma-respaldo-db-kk6k6`: OK.** 21 migraciones aplicadas; 45 tablas con sus conteos e integridad sin problemas; secuencias iguales al manifiesto; 4 cuentas. Antes de migrar se tomó la copia `uat/20261112T031447Z` (ejecución `rt-rma-respaldo-db-jsk68`).
- **Resultado del 12/11/2026, después de aplicar las migraciones 22 y 23 (macroiteración), ejecución `rt-rma-respaldo-db-8k7zh`: OK.** 23 migraciones aplicadas; 47 tablas con sus conteos e integridad sin problemas; secuencias iguales al manifiesto; 4 cuentas. Antes de migrar se tomó la copia `uat/20261112T145502Z` (`rt-rma-respaldo-db-5ncpg`) y después `uat/20261112T151635Z` (`rt-rma-respaldo-db-t2lzw`), con 23 migraciones.
- **Resultado del 12/11/2026, después de limpiar los datos de la validación E2E, ejecución `rt-rma-respaldo-db-r92bz`: OK.** 23 migraciones; 47 tablas con sus conteos e integridad sin problemas; secuencias iguales; 4 cuentas. Copias: `uat/20261112T170628Z` (`gxrv5`, antes de limpiar, con las 7 Órdenes ficticias) y `uat/20261112T170800Z` (`x8qt8`, ya limpio). Se conservan todas las copias.
- **Cada migración nueva** se agrega a `_herramientas/migraciones/` al aplicarla (un archivo nuevo no choca con la retención). Las copias anteriores se restauran con las migraciones que lista su manifiesto, que están en el historial de Git.

**Descifrado con la clave real:** lo hace solo la persona responsable, en su máquina; la clave privada no se comparte. **Resultado del 11/11/2026: OK**, los dos archivos de `uat/20261111T193144Z` dan `PGDMP`. En PowerShell, sobre una copia descargada:

```powershell
$d = "$env:USERPROFILE\respaldos-rma\nube-uat-20261111T193144Z"
age -d -i <ruta a rma-respaldo.key> -o "$env:TEMP\rma.dump" "$d\rma.dump.age"
age -d -i <ruta a rma-respaldo.key> -o "$env:TEMP\auth.dump" "$d\auth.dump.age"
[Text.Encoding]::ASCII.GetString((Get-Content "$env:TEMP\rma.dump" -Encoding Byte -TotalCount 5))   # PGDMP
[Text.Encoding]::ASCII.GetString((Get-Content "$env:TEMP\auth.dump" -Encoding Byte -TotalCount 5))  # PGDMP
Remove-Item "$env:TEMP\rma.dump", "$env:TEMP\auth.dump"
```

Las dos líneas tienen que mostrar `PGDMP`. Los descifrados contienen los hashes de las contraseñas: se borran enseguida.

**Prueba local** ([`probar_respaldo_local.sh`](../supabase/scripts/respaldo/probar_respaldo_local.sh), con Docker y la pila local de Supabase, 11/11/2026): **OK**. Los mismos controles con datos ficticios, y además el contenido de las 45 tablas idéntico al origen.

**Ensayo periódico:** una vez por mes, el ensayo en la nube. Además, cada tanto, el descifrado de la última copia con la clave real.

## 4. Recursos activos (11/11/2026)

Proyecto `rosariotecno-460217`, región `southamerica-east1`.

| Recurso | Configuración |
|---|---|
| Bucket `gs://rt-rma-uat-respaldos` | Standard, acceso uniforme, acceso público bloqueado (un pedido anónimo recibe 403). **Retención de 30 días** en todo el bucket: ningún objeto se borra ni se sobrescribe antes. Ciclo de vida: borra `uat/` a los 35 días. `_herramientas/` queda excluida: si se borrara, el Job dejaría de funcionar. Borrado suave de 7 días |
| `_herramientas/` | `respaldar.sh`, `restaurar.sh`, `ensayar_restauracion.sh`, `supabase-ca.crt` y `migraciones/` (las 39 del repositorio; la 21 a la 23 se agregaron el 12/11/2026, la 24 a la 35 el 16/11/2026, la 36 y la 37 ese mismo día y la 38 y la 39 el 18/11/2026, al aplicarlas en São Paulo) |
| Cuenta de servicio `rt-rma-respaldo` | Sin roles en el proyecto. `storage.objectCreator` y `storage.objectViewer` solo en ese bucket: crea y lee, no borra ni sobrescribe. `secretAccessor` solo en su secreto. `run.invoker` solo en su Job |
| Secreto `rma-uat-respaldo-db-url` | Versión 1. Solo la lee `rt-rma-respaldo`. Conexión de `rma_respaldo` (sección 2) |
| Rol `rma_respaldo` en São Paulo | Sección 2 |
| Cloud Run Job `rt-rma-respaldo-db` | Imagen `postgres@sha256:e5d2edd2…4700d0` (`17-alpine`, fijada por digest), 1 vCPU, 512 MiB, gen2. Bucket montado en `/respaldos`. `RMA_RESPALDO_DB_URL` desde el secreto `:1`, `RMA_RESPALDO_DESTINATARIO` con la clave pública. 600 s, 1 reintento |
| Cloud Scheduler `rt-rma-respaldo-diario` | `0 3 * * *`, `America/Argentina/Buenos_Aires`. POST a `…/jobs/rt-rma-respaldo-db:run` con OAuth de `rt-rma-respaldo`. Probado a mano: ejecución `rt-rma-respaldo-db-lm5gf`, OK |

**Primera copia:** `uat/20261111T193144Z/`.

- `SHA256SUMS` coincide, verificado en el Job y de nuevo en local.
- Los volcados están cifrados para un solo destinatario y sin cabecera `PGDMP` legible.
- El manifiesto informa `pg_dump` 17.11, 20 migraciones, 45 tablas con los conteos de São Paulo, 4 cuentas y 4 identidades.
- Además quedaron `193846Z`, `193925Z`, la primera con la retención activa, y `194141Z`, la del Scheduler.

**Costo:** cada copia pesa unos 45 KB y el Job tarda unos 12 s. Menos de US$ 0,15 por mes:

| Recurso | Costo |
|---|---|
| GCS: 35 copias, menos de 2 MB | Menos de US$ 0,01 por mes |
| Cloud Run Job | Dentro del uso gratuito |
| Secret Manager: 3 versiones activas de 6 gratuitas | US$ 0 |
| Cloud Scheduler: 3 trabajos gratis por cuenta de facturación | US$ 0, o US$ 0,10 por mes si la cuenta ya usa los 3 |

Revisar el costo al cargar datos reales.

**Cambiar las herramientas:** por la retención, un archivo de `_herramientas/` no se puede reemplazar durante 30 días desde que se subió.

1. Subir la versión nueva con otro nombre o en otra carpeta (por ejemplo `_herramientas/v2/`).
2. Actualizar el Job:
   - `--args`;
   - si cambian las migraciones, `ensayar_restauracion.sh` busca la carpeta `migraciones` **junto a sí mismo**: subirlas a la carpeta nueva.
3. Correr el ensayo en la nube.

**Rotar la credencial:** `crear_secreto_respaldo.py rotar …`. Después:

1. Actualizar el Job al secreto `:2`.
2. Correr el ensayo.
3. Deshabilitar la versión 1.

**Recrear desde cero:** los comandos están en el historial de Git de este archivo (`f304b5b`). Diferencias con lo que se ejecutó:
- desde Git Bash, el Job se crea con PowerShell (las rutas `/respaldos/...`);
- la retención se aplica después del primer respaldo válido;
- el ciclo de vida se limita a `uat/`.

## 5. Retención

| Qué | Cuánto |
|---|---|
| Respaldos diarios | 30 días, inmutables por la política del bucket; se borran a los 35 |
| Fotos borradas | 7 días de borrado suave (hoy); con versionado, 30 días |
| Copia descargada `%USERPROFILE%\respaldos-rma\nube-uat-20261111T193144Z\` | Cifrada. Ya sirvió para el descifrado con la clave real; se borra junto con los respaldos manuales previos (25/11/2026) |
| Respaldos manuales previos (`%USERPROFILE%\respaldos-rma\`) | Hasta el 25/11/2026, cuando cierra el período de vuelta atrás de la migración. Tienen datos personales `uat-reinicio-20261110` y `sp-or000001-20261111`. Esta última está en la computadora actual, con acceso solo para la cuenta de Windows de quien opera. `uat-reinicio-20261110` y `sp-pruebas-20261111` quedaron en la computadora anterior: confirmar dónde están y borrarlas en la misma fecha |

Cuando el UAT pase a datos reales, revisar la retención y considerar el plan Pro (copias físicas y PITR).

## 6. Macroiteración integral (preparada el 15/11/2026, aplicada el 16/11/2026)

**Scripts sin cambios.** `respaldar.sh`, `restaurar.sh` y `ensayar_restauracion.sh` recorren las tablas y secuencias de `rma` sin listas fijas: las 22 tablas nuevas entran solas en el volcado, el manifiesto, el vaciado y la verificación de conteos. `rma_respaldo` las lee por `pg_read_all_data`. No hace falta subir herramientas nuevas ni tocar el Job, el bucket, el Scheduler ni los secretos.

**Único cambio, al aplicar las migraciones en São Paulo** (con autorización): subir las 12 nuevas a `_herramientas/migraciones/`. Son archivos nuevos, no chocan con la retención:

```powershell
gcloud storage cp supabase/migrations/20261113*.sql supabase/migrations/20261115*.sql gs://rt-rma-uat-respaldos/_herramientas/migraciones/   # 11 + 1 archivos
```

Hasta ese momento no se suben: el ensayo en la nube aplica todo lo que hay en esa carpeta y el manifiesto de São Paulo seguiría listando 23, así que la restauración abortaría por migraciones distintas (es lo correcto).

**Ensayado en local** (`ensayar_migracion_integral.py`, fase 7, 15/11/2026): el mismo `ensayar_restauracion.sh` en `postgres:17-alpine`, con las 35 migraciones y leyendo con un rol como `rma_respaldo` (`LOGIN BYPASSRLS`, `pg_read_all_data`, solo lectura) una base con datos de las dos versiones: respaldo, restauración en ensayo y en aplicar con los conteos de las 69 tablas e integridad sin problemas, secuencias iguales al manifiesto y Auth en una base de trabajo. **ENSAYO_RESTAURACION_OK.**

**Copias anteriores:** las de 23 migraciones (hasta la última antes de migrar) se restauran sobre una base con esas 23, que están en el historial de Git; no sobre una con 35. La retención no cambia (30 días inmutables, borrado a los 35).

**Después de migrar:** respaldo y ensayo en la nube (`--args /respaldos/_herramientas/ensayar_restauracion.sh`), que tienen que informar 35 migraciones y 69 tablas.

**Resultado del 16/11/2026:**

| Momento | Ejecución | Resultado |
|---|---|---|
| Respaldo previo | `rt-rma-respaldo-db-5xtvh` | `uat/20261116T003920Z`: 23 migraciones, 47 tablas, `OR-000001` con su documento y 5 fotos, 4 cuentas; `SHA256SUMS` correcto |
| Fotos de `OR-000001` | — | `gs://rt-rma-uat-respaldos/resguardo/OR-000001/20261116T004025Z/`: las 5, con el mismo tamaño, MD5 y CRC32C que los originales (sin cambios). Quedan fuera del ciclo de vida de `uat/`: se borran a mano, después de los 30 días de retención, cuando ya no hagan falta |
| Herramientas | — | Las 12 migraciones nuevas en `_herramientas/migraciones/` (35, MD5 iguales al repositorio) |
| Ensayo después de migrar | `rt-rma-respaldo-db-6k89g` | ENSAYO_RESTAURACION_OK: 35 migraciones, 69 tablas, secuencias y 4 cuentas |
| Respaldo posterior | `rt-rma-respaldo-db-5p29r` | `uat/20261116T014847Z`: 35 migraciones, 69 tablas, `OR-000001` completa |
| Ensayo final | `rt-rma-respaldo-db-bdgd5` | ENSAYO_RESTAURACION_OK |

**Iteración de UX de Recepción (16/11/2026), dos migraciones aditivas; scripts sin cambios:**

| Momento | Ejecución | Resultado |
|---|---|---|
| Respaldo previo | `rt-rma-respaldo-db-bkgjw` | `uat/20261116T184846Z`: 35 migraciones, `OR-000001` con su documento y 5 fotos (en el bucket), 4 cuentas; `SHA256SUMS` correcto |
| Herramientas | — | `20261116000100` y `20261116000200` en `_herramientas/migraciones/` (37, MD5 iguales al repositorio) |
| Respaldo posterior | `rt-rma-respaldo-db-9rrlp` | `uat/20261116T220226Z`: 37 migraciones, 69 tablas, `OR-000001` (cancelada) con 2 documentos y 5 fotos; `SHA256SUMS` correcto |
| Ensayo en la nube | `rt-rma-respaldo-db-lwn9t` | ENSAYO_RESTAURACION_OK: 37 migraciones, 69 tablas con sus conteos, integridad, secuencias y 4 cuentas |

**Bloque C, C8 (18/11/2026), dos migraciones aditivas; scripts sin cambios** (las tablas `catalogo_producto` y `sincronizacion_origen` entran solas en el volcado y la verificación):

| Momento | Ejecución | Resultado |
|---|---|---|
| Respaldo previo | `rt-rma-respaldo-db-zs5r5` | `uat/20261118T034246Z`: 37 migraciones, 69 tablas, 3 Órdenes, 4 cuentas; `SHA256SUMS` correcto |
| Herramientas | — | `20261117000100` y `20261117000200` en `_herramientas/migraciones/` (39, MD5 iguales al repositorio) |
| Respaldo posterior | `rt-rma-respaldo-db-zd25s` | `uat/20261118T221558Z`: 39 migraciones, 71 tablas, 6 Órdenes, 1489 productos en la copia del catálogo, 4 cuentas; `SHA256SUMS` correcto en el Job y en local |
| Ensayo en la nube | `rt-rma-respaldo-db-8c7hq` | ENSAYO_RESTAURACION_OK: 39 migraciones, 71 tablas con sus conteos, integridad, secuencias y 4 cuentas |

El respaldo diario sigue sin cambios de configuración.

**Publicación conjunta de Reparación RT etapa 1 y Configuración v2 (20/11/2026), tres migraciones aditivas; scripts sin cambios** (`producto_rt` entra sola en el volcado y la verificación; [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 12.1):

| Momento | Ejecución | Resultado |
|---|---|---|
| Respaldo previo | `rt-rma-respaldo-db-rh7t4` | `uat/20261120T032422Z`: 39 migraciones, 71 tablas, 6 Órdenes; `SHA256SUMS` correcto en local |
| Herramientas | — | `20261119000100`, `20261120000100` y `20261120000200` en `_herramientas/migraciones/` (42, MD5 iguales al repositorio) |
| Respaldo posterior | `rt-rma-respaldo-db-58bxb` | `uat/20261120T124216Z`: 42 migraciones, 72 tablas, 6 Órdenes, 104 productos RT, 4 cuentas; `SHA256SUMS` correcto en local |
| Ensayo en la nube | `rt-rma-respaldo-db-dr8ln` | ENSAYO_RESTAURACION_OK: 42 migraciones, 72 tablas con sus conteos, integridad, secuencias y 4 cuentas |

**Datos reales en los respaldos desde el 20/11/2026.** `rma.producto_rt` es una copia de los Productos de Gestión RT en reparación (13 columnas, con IMEI; nunca `producto_passcode` ni precios), autorizada por el usuario. Los respaldos desde `uat/20261120T124216Z` (y los diarios siguientes) contienen esos datos: se tratan como datos operativos reales. Ya estaban cifrados con `age` y la retención no cambia (30 días inmutables, borrado a los 35). El ensayo en la nube los descifra solo dentro del contenedor, con una clave descartable. Las copias descifradas a mano con la clave real se borran enseguida, como las de Auth.

## 7. Conciliación de inventario (preparado el 02/12/2026, sin publicar)

Diseño: [`ajuste-inventario-pdf-discovery.md`](ajuste-inventario-pdf-discovery.md), secciones 7, 17 y 19.

**Qué hay que respaldar y dónde está:**

| Dato | Dónde | Cubierto por |
|---|---|---|
| Conciliaciones, snapshot por producto, vínculos con los movimientos, exclusiones y la fila del cerrojo (cinco tablas de `rma`) | Base | El `pg_dump` diario: los scripts recorren `rma` sin listas fijas. No hace falta cambiarlos |
| Ajustes de la conciliación | `rma.movimiento_inventario` | Ídem |
| Auditoría (acciones y cambios de exclusiones) | `rma.accion_usuario`, `rma.cambio_configuracion` | Ídem |
| **PDF originales** | Bucket privado de fotos, prefijo `conciliaciones/<sha256>.pdf` | **No están en el `pg_dump`.** Los protege el versionado del bucket (P2-11, pendiente) más el borrado suave |

**La base guarda la clave y la huella de cada PDF** (`conciliacion_inventario.objeto_clave` y `archivo_sha256`). Así cada restauración se puede verificar contra el bucket.

**Restauración:**

1. **Datos:** `restaurar.sh` como siempre. Corre con `session_replication_role = replica`: los triggers de inmutabilidad, del libro, del cerrojo y de la carga inicial no se disparan, y conciliaciones, snapshot, vínculos y movimientos vuelven juntos, en la misma transacción. Después, `verificar_integridad()` y `v_conciliacion_inventario` (el libro concilia con los saldos).
2. **Fila del cerrojo:** es un dato de `rma` y vuelve con el volcado. Si faltara, la aplicación de una conciliación falla («Falta la fila de conciliacion_inventario_cerrojo») y no aplica nada. Se repone con la última parte de la migración `20261204000100` (`insert … on conflict do nothing`).
3. **Documentos:** el bucket no se restaura con la base. Para cada conciliación restaurada, el objeto `objeto_clave` tiene que existir con el `archivo_sha256` registrado. La API lo verifica al descargar.
   - Verificación completa: listar `codigo, objeto_clave, archivo_sha256`, copiar cada objeto a un temporal y comparar `sha256sum`. GCS informa MD5 y CRC32C, no SHA-256.
   - Si falta un objeto, se recupera del borrado suave o del versionado.
4. **Volver a un respaldo anterior** deja en el bucket PDF de conciliaciones posteriores, sin fila: quedan huérfanos.
   - **No ejecutar la limpieza de huérfanos** hasta decidir si esas conciliaciones se vuelven a aplicar.
   - La limpieza solo informa salvo `aplicar=true`, nunca borra los de menos de 24 h, y se niega mientras exista el respaldo del reinicio del UAT (`rma_respaldo_reinicio`).

**Reinicios del UAT** (`supabase/scripts/reinicio_uat/`):

- `01_reiniciar.sql` vacía conciliaciones, snapshot, vínculos y movimientos juntos, y `02_restaurar.sql` los repone juntos.
- **Exclusiones (DEC-AJ-71, opción A):** son operativas.
  - El reinicio las respalda y las vacía junto con su auditoría (`cambio_configuracion`), y `02_restaurar.sql` las devuelve juntas, antes del snapshot que las referencia.
  - Nunca queda una exclusión sin la traza de su autorización, ni se fabrica una auditoría.
  - Después de un reinicio, los servicios se vuelven a excluir desde la pantalla, auditados.
  - La limpieza del E2E borra las exclusiones que creó el E2E con su auditoría. Si el E2E cambió una exclusión previa, aborta sin borrar nada, como con cualquier fila operativa previa.
- **`02_restaurar.sql` corregido** (02/12/2026): le faltaban `descuento_recalculo`, `detalle_pieza` e `importacion_precio`, operativas desde el 24/11. Sin ellas, la vuelta atrás de cualquier reinicio fallaba entera, sin cambiar nada. Una prueba exige ahora que restaure exactamente las operativas del reinicio (sección 20.1 del diseño).

**Antes del primer PDF real en el UAT:**

- ~~P2-11 (versionado y regla de 30 días para las versiones no actuales)~~ aplicado el 03/12/2026;
- un respaldo y un ensayo de restauración con al menos una conciliación de prueba;
- la verificación de documentos del punto 3.
