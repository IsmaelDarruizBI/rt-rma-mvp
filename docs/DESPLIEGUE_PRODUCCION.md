# Despliegue inicial de producción

**Estado (29/11/2026): preparado y ensayado en local. Nada ejecutado:** no se creó ningún recurso, no se desplegó y no se tocaron el UAT ni Gestión RT.

Se ejecuta **solo después de aprobar UAT 1**, y cada paso con efecto externo necesita su autorización ([`AGENTS.md`](../AGENTS.md)). Producción arranca con una base vacía: nunca se copian datos, cuentas, secretos ni respaldos del UAT.

**Versión a publicar:** la aprobada en UAT (hoy la candidata es `uat1-rc6`). La preparación de producción no cambia `app/backend/app/` ni `app/frontend/`: agrega herramientas, una carga de referencia y este documento, así que no exige una candidata nueva.

## 1. Arquitectura propuesta

| Pieza | Producción | UAT (no se toca) |
|---|---|---|
| Proyecto GCP | **Nuevo**, `rt-rma-prod` (IAM, secretos y registros aparte) | `rosariotecno-460217` |
| Supabase | **Organización nueva** en plan Pro; proyecto en `sa-east-1`, con su PostgreSQL y su Auth | `pcdnmhzwhzymznojndrn` (Free) |
| Backend | Cloud Run `rt-rma-api`, `southamerica-east1`, máximo 1 instancia | `rt-rma-uat-api` |
| Cuenta de servicio | `rt-rma-api@rt-rma-prod.iam.gserviceaccount.com` | la del UAT |
| Secretos | `rma-database-url`, `rma-auth-secret-key`, `rma-respaldo-db-url` (versión fijada) | los del UAT |
| Fotos | `gs://rt-rma-prod-fotos`: privado, versionado, versiones no actuales borradas a los 30 días (P2-11) | `rt-rma-uat-fotos` |
| Respaldos | `gs://rt-rma-prod-respaldos`, Job `rt-rma-respaldo-db` y Scheduler propios, **par de claves `age` nuevo** | `rt-rma-uat-respaldos` |
| Frontend | Proyecto Vercel nuevo `rt-rma`, Root Directory `app/frontend`, sin conexión con Git | `rt-rma-uat` |
| Gestión RT | Solo lectura de las mismas planillas, con la cuenta de servicio de producción como **Lector** | igual |

Un segundo proyecto GCP no es obligatorio; se recomienda porque en el mismo proyecto los permisos a nivel de proyecto alcanzarían a los dos entornos.

Los documentos PDF salen de la base: no tienen almacenamiento propio.

## 2. Qué está preparado y qué falta

**Preparado:**

- las 63 migraciones se aplican desde cero (85 tablas);
- las cargas de referencia: medios de pago, empresa, Términos y Condiciones, modelos, motivos de ajuste y, desde ahora, el tipo reservado «Otros»;
- los roles, los motivos operativos, los parámetros y las plantillas, que crean las migraciones; los permisos rigen con sus valores predeterminados;
- el catálogo aprobado (17 Categorías, 3 Variantes, 22 Tipos + Variante, 433 compatibilidades), con `cargar-base`;
- el alta de usuarios desde la aplicación, con contraseña temporal aleatoria fuera de UAT;
- el backend no arranca en producción con la temporal fija de UAT ni sin autenticación real;
- el frontend se construye por entorno, sin valores del UAT en el bundle;
- la herramienta [`inicializacion_produccion.py`](../app/backend/scripts/inicializacion_produccion.py): referencia, primer Administrador y verificación;
- los scripts de credencial de base y de respaldo, que ya reciben proyecto, ref y pooler.

**Dependencias del UAT que se encontraron y se resolvieron:**

| Hallazgo | Efecto en una base nueva | Resolución |
|---|---|---|
| `TR-OTROS` solo lo creaba la carga de desarrollo | Agregar «Otros — Reparación no tipificada» respondía 500 (reproducido) | `seeds/referencia_operativa/05_tipo_otros.sql` |
| No había forma de crear el primer usuario: el alta exige un Administrador | Nadie podía entrar | `inicializacion_produccion administrador` |
| `config.toml` incluye la carga de desarrollo en los seeds | `db push --include-seed` cargaría usuarios, tipos y stock ficticios | **Nunca usar `--include-seed`**; usar `referencia` |

**Falta antes de publicar** (ver los bloqueantes, sección 9): recursos, las dos entradas de `entornos.json`, los datos del negocio y la aprobación de UAT 1.

## 3. Ensayo desde cero (29/11/2026): 40 de 40

[`ensayar_produccion.py`](../supabase/scripts/produccion/ensayar_produccion.py), sobre una base local descartable, con el backend entrando como un rol miembro de `rma_backend`:

- 63 migraciones, cargas de referencia (con vista previa y repetidas), primer Administrador y catálogo (repetido sin cambios);
- un proceso `uvicorn` real con las variables de producción: `/health` 200, 401 sin token, sin `/docs`; no arranca con la temporal fija ni en `demo`;
- por la API: primer ingreso con cambio obligatorio, Administración crea Recepción, Coordinación y Técnico, sincronización de Ventas y Productos RT sin crear Órdenes ni cambiar los orígenes, Mesa, `OR-000001` con modelo técnico, tipos compatibles y rechazo de uno incompatible, «Otros», Check-in, precio manual, finalización, toma e integridad.

**Simulado, y por lo tanto no verificado:** Supabase Auth (el alta de cuentas de VAL-37 nunca corrió contra un Supabase real: lo valida UAT 1), las planillas reales, Cloud Run, Vercel, el bucket de fotos, el respaldo de producción y el navegador. Las migraciones se aplicaron como superusuario local, no con el rol `postgres` de Supabase. La línea de comandos de `inicializacion_produccion` se probó solo en sus rechazos; el ensayo llama a sus funciones.

Repetirlo (no necesita red): `app/backend/.venv/Scripts/python supabase/scripts/produccion/ensayar_produccion.py`.

## 4. Variables

**Cloud Run** (`env.yaml`, sin secretos):

```yaml
RMA_PERSISTENCIA: postgres
RMA_DB_REMOTO_HABILITADO: "true"
RMA_DB_POOL_MIN: "1"
RMA_DB_POOL_MAX: "4"
RMA_AUTH_MODO: supabase
RMA_AUTH_SUPABASE_URL: https://<REF>.supabase.co
RMA_ENTORNO: produccion
RMA_CORS_ALLOW_ORIGINS: '["https://<dominio del frontend>"]'
RMA_FOTOS_BUCKET: rt-rma-prod-fotos
RMA_CATALOGO_ORIGEN: google_sheets
RMA_CATALOGO_SHEETS_PLANILLA: <la del catálogo de Ventas>
RMA_PRODUCTOS_RT_ORIGEN: google_sheets
RMA_PRODUCTOS_RT_PLANILLA: <la real de Gestión RT>
RMA_PRODUCTOS_RT_GID: "0"
```

- **Secretos:** `RMA_DATABASE_URL=rma-database-url:1` y `RMA_AUTH_SUPABASE_SECRET_KEY=rma-auth-secret-key:1`.
- **No se definen:** `RMA_CONTRASENA_TEMPORAL_FIJA`, `RMA_TIPO_EQUIPO_CAMPO` (DC12 inactiva, ABI-42) ni `RMA_PRODUCTOS_RT_TIPOS_*`.
- Los valores de las planillas se leen de la revisión publicada del UAT (`gcloud run revisions describe`, solo lectura); si esa revisión define `RMA_CATALOGO_SHEETS_CUENTA` u otra `RMA_CATALOGO_*`, decidirlo antes de copiarla. No se reutiliza ninguna cuenta ni secreto del UAT.

**Vercel** (entorno Production del proyecto `rt-rma`): `VITE_AUTH_MODO=supabase`, `VITE_SUPABASE_URL=https://<REF>.supabase.co`, `VITE_SUPABASE_PUBLISHABLE_KEY=<publicable de producción>`, `VITE_API_BASE_URL=<URL de rt-rma-api>`.

## 5. Procedimiento

`<REF>` es el ref del proyecto de producción. **En cada comando, comprobar que el destino no sea `pcdnmhzwhzymznojndrn` ni `rosariotecno-460217`.** Las contraseñas, claves y cadenas de conexión se cargan solo en la sesión: nunca en archivos del repositorio ni como argumentos.

### 5.0 Puerta de entrada

1. UAT 1 aprobado y la versión etiquetada; CI en verde en ese commit.
2. Los datos del negocio de la sección 8, reunidos.
3. [Checklist de seguridad](CHECKLIST_SEGURIDAD_DESPLIEGUE.md), puntos del repositorio.

### 5.1 Infraestructura

1. GCP: proyecto, facturación y las API `run`, `cloudbuild`, `artifactregistry`, `secretmanager`, `storage`, `sheets` y `cloudscheduler`.
2. Cuenta de servicio `rt-rma-api`, sin roles de proyecto.
3. Los dos buckets (acceso uniforme y público bloqueado). En fotos, `roles/storage.objectAdmin` solo sobre ese bucket, versionado y ciclo de vida. En respaldos, lo de [`RESPALDOS.md`](RESPALDOS.md), sección 4.
4. Los tres secretos vacíos; `secretAccessor` solo para la cuenta que lo usa.
5. Vercel: proyecto `rt-rma` (define el dominio que va a CORS y a Auth). No conectar Git.
6. Supabase: organización y proyecto en `sa-east-1`, plan Pro.

### 5.2 Supabase Auth y API

- Registro de usuarios **desactivado**; solo el proveedor email.
- Largo mínimo de contraseña **10**; límites de inicio de sesión por IP.
- Claves JWT `ES256` (comprobar `https://<REF>.supabase.co/auth/v1/.well-known/jwks.json`).
- Site URL: el dominio del frontend; sin Redirect URLs de más.
- API de datos desactivada o sin esquemas con datos (P2-27).
- Guardar la clave secreta en `rma-auth-secret-key`. Anotar la publicable.

### 5.3 Esquema

Desde una exportación limpia del commit aprobado:

```bash
npx -y supabase@3.1.0 db push --dry-run --remote=<REF>   # 63 migraciones, ninguna más
npx -y supabase@3.1.0 db push --remote=<REF>             # sin --include-seed
```

### 5.4 Credencial del backend

```bash
npx -y supabase@3.1.0 link --project-ref <REF>
node supabase/scripts/generar_credencial_rma_api.cjs crear --proyecto-gcp rt-rma-prod --secreto rma-database-url --project-ref <REF> --pooler-host <host del pooler>
node supabase/scripts/verificar_conexion_rma_api.cjs --proyecto-gcp rt-rma-prod --secreto rma-database-url --ca supabase/certs/supabase-ca.crt
```

Al terminar toda la publicación, **volver a vincular la CLI al proyecto del UAT**.

### 5.5 Entornos de las herramientas

Agregar a [`entornos.json`](../app/backend/app/datos/catalogo_reparaciones/entornos.json), en un commit aparte con su aprobación:

| Campo | `produccion` | `produccion-inicializacion` |
|---|---|---|
| `host` | pooler de `sa-east-1` | pooler de `sa-east-1` |
| `puerto` | 6543 | 5432 |
| `base` | `postgres` | `postgres` |
| `usuario_db` | `rma_api.<REF>` | `postgres.<REF>` |
| `rol_servidor` | `rma_api` | `postgres` |
| `remoto` / `exige_respaldo` / `exige_usuario_vinculado` | `true` / `true` / `true` | `true` / `true` / `true` |
| `solo_lectura` / `inicializacion` | `false` / **`false`** | `false` / **`false`** |

- **`inicializacion` tiene que ser `false`:** con `true`, `inicializar-uat` podría borrar todas las Órdenes de producción.
- `tests/test_carga_entorno.py` enumera los entornos: ese commit cambia su expectativa, con aprobación.

### 5.6 Referencia y primer Administrador

Desde `app/backend`, con `RMA_CARGA_DATABASE_URL` (rol `postgres`, puerto 5432) en la sesión:

```bash
python -m scripts.inicializacion_produccion referencia --entorno produccion-inicializacion
python -m scripts.inicializacion_produccion referencia --entorno produccion-inicializacion --aplicar --autorizacion "<referencia>"
```

Con `RMA_AUTH_SUPABASE_URL` y `RMA_AUTH_SUPABASE_SECRET_KEY` de producción, además:

```bash
python -m scripts.inicializacion_produccion administrador --entorno produccion-inicializacion --nombre "<persona>" --usuario-acceso <usuario> --aplicar --autorizacion "<referencia>"
```

La contraseña temporal se muestra **una vez** y vence a las 72 h: se entrega en persona, en una terminal sin registro. Anotar el código `USR-001`. Borrar las variables de la sesión.

### 5.7 Respaldo operativo antes de cargar

1. Rol de solo lectura: `crear_secreto_respaldo.py crear --proyecto-gcp rt-rma-prod --secreto rma-respaldo-db-url --project-ref <REF> --pooler-host <host>`.
2. Job y Scheduler como en [`RESPALDOS.md`](RESPALDOS.md), con la clave pública nueva y `RMA_RESPALDO_ETIQUETA=prod`; subir `_herramientas/` con las 63 migraciones.
3. Ejecutar el Job, correr el ensayo de restauración en la nube y **descifrar una copia con la clave privada nueva**.

### 5.8 Catálogo

Con `RMA_CARGA_DATABASE_URL` de `rma_api` (puerto 6543):

```bash
python -m scripts.catalogo_reparaciones cargar-base --entorno produccion --usuario USR-001
python -m scripts.catalogo_reparaciones cargar-base --entorno produccion --usuario USR-001 --aplicar --huella <H> --autorizacion "<referencia>" --respaldo prod/<marca>
```

**Sin `--vinculos`.** Tiene que terminar con «Verificación posterior: CORRECTA». Después:

```bash
python -m scripts.inicializacion_produccion verificar --entorno produccion-inicializacion --con-catalogo
```

### 5.9 Backend

El servicio no existe todavía, así que el primer despliegue no admite `--no-traffic`. Hasta publicar el frontend nadie usa la aplicación.

```bash
git archive <sha> app/backend | tar -x -C <carpeta temporal>
gcloud run deploy rt-rma-api --project rt-rma-prod --region southamerica-east1 \
  --source <carpeta temporal>/app/backend \
  --service-account rt-rma-api@rt-rma-prod.iam.gserviceaccount.com \
  --allow-unauthenticated --max-instances 1 --min-instances 0 --cpu 1 --memory 512Mi \
  --env-vars-file env.yaml \
  --set-secrets RMA_DATABASE_URL=rma-database-url:1,RMA_AUTH_SUPABASE_SECRET_KEY=rma-auth-secret-key:1 \
  --update-labels commit=<sha>
```

- `--allow-unauthenticated` es como en el UAT: la autenticación la exige la aplicación.
- Compartir las planillas de Gestión RT como **Lector** con la cuenta de servicio. Es el único cambio sobre Gestión RT y lo autoriza su responsable.
- Comprobar: `/health` 200; `/api/orders` 401 sin token y con token inválido; `/docs`, `/redoc` y `/openapi.json` 404; CORS solo del frontend; registros sin errores ni credenciales.

### 5.10 Frontend

```bash
git archive <sha> | tar -x -C <carpeta temporal>
cd <carpeta temporal>
vercel link --yes --project rt-rma --scope <equipo>      # obligatorio: sin esto podría publicar en el UAT
vercel deploy --prod --yes --scope <equipo>
```

El bundle tiene que contener `<REF>` y la URL de `rt-rma-api`, solo `sb_publishable_`, y ningún ref ni URL del UAT. Borrar cualquier `.env.local` que cree `vercel link`.

### 5.11 Puesta en marcha (en la aplicación)

1. El Administrador entra y cambia su contraseña.
2. Crear **un segundo Administrador** y los usuarios reales con sus roles.
3. Empresa, Mesas con sus Tipos, precios (importación), insumos y stock inicial como ingreso, proveedores, y revisar motivos, plantillas, parámetros, permisos y recargos.
4. Sincronizar Ventas y Productos RT.
5. Aprobar las equivalencias de modelos que se propongan (se aprueban de nuevo: no se copian del UAT).

### 5.12 Validación posterior

- Los puntos de Backend, Base de datos, Auth y Frontend del [checklist](CHECKLIST_SEGURIDAD_DESPLIEGUE.md), con una cuenta de cada rol.
- Recorrido con la **primera Orden real** (no se crean Órdenes de prueba: no se borran): modelo técnico, tipos compatibles, precio, comprobante, foto, Check-in y toma. Verificar que la foto quede en `rt-rma-prod-fotos`.
- `verificar_escalado_uat.py --servicio rt-rma-api --proyecto rt-rma-prod --esperada <revisión>`.
- El UAT sigue igual: misma revisión con el 100 % y `/health` 200.
- Respaldo posterior y ensayo de restauración. Revisar el respaldo programado del día siguiente.

## 6. Recuperación

| Situación | Qué hacer |
|---|---|
| Falla una migración o una carga antes de abrir | No se publicó nada y no hay datos reales: corregir y repetir; en el peor caso, borrar el proyecto de producción y empezar de nuevo |
| `administrador` falla | La base queda sin usuarios y la cuenta recién creada se elimina. Si informa que ya existe la cuenta de acceso, borrarla en el panel de Auth y repetir |
| Se perdió la contraseña temporal del primer Administrador o venció | No hay otra cuenta que la restablezca. Con la base todavía sin datos reales, recrear el proyecto y repetir desde 5.2. Por eso se entra apenas se publica el frontend y se crea el segundo Administrador |
| Un error de la versión publicada | Corrección hacia adelante: revisión nueva sin tráfico, probada por su etiqueta |
| Volver a una revisión anterior (desde la segunda publicación) | `update-traffic --to-revisions <anterior>=100` y `vercel promote <despliegue anterior>`, juntos. Las migraciones son aditivas, pero cada publicación ensaya su vuelta atrás |
| Datos dañados | Restaurar desde el respaldo diario ([`RESPALDOS.md`](RESPALDOS.md), sección 3) o las copias de Supabase Pro; se pierde lo posterior a la copia |
| Problema grave el primer día | Quitar el acceso público (`gcloud run services remove-iam-policy-binding … --member allUsers`) y operar como antes hasta corregir |

## 7. Costos mensuales estimados

Precios de lista consultados el 29/11/2026; confirmarlos al contratar.

| Recurso | USD por mes |
|---|---|
| Supabase Pro, organización nueva con un proyecto Micro (el plan incluye USD 10 de cómputo) | 25 |
| Vercel Pro: el plan Hobby es solo para uso no comercial | 20 por persona con acceso de despliegue |
| Cloud Run con mínimo 0 | Probablemente dentro del uso gratuito con este volumen (no verificado para São Paulo) |
| Opcional: mínimo 1 instancia, para evitar el arranque en frío (unos 7 s en el UAT) | 9 a 14 (estimación de [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md), sección 9) |
| Buckets, Secret Manager, Scheduler y Artifact Registry | Menos de 2 |
| **Total** | **unos 45 a 65**, más el dominio propio si se quiere uno |

Si producción fuera en la misma organización de Supabase que el UAT, el UAT pasaría a pagar su cómputo (unos USD 35 en total).

Fuentes: [Supabase](https://supabase.com/pricing), [cómputo de Supabase](https://supabase.com/docs/guides/platform/manage-your-usage/compute), [Vercel Hobby](https://vercel.com/docs/plans/hobby), [Vercel Pro](https://vercel.com/docs/plans/pro-plan), [Cloud Run](https://cloud.google.com/run/pricing).

## 8. Datos que tiene que definir el negocio

- Usuarios reales, roles y quiénes son los dos Administradores.
- **Precios por Tipo y modelo.** El catálogo no trae precios: sin ellos cada trabajo queda «Pendiente de definición» y la definición no se puede finalizar sin un precio manual (P-24).
- Puntajes, garantías particulares e insumos (P-24); stock inicial; proveedores.
- Mesas y sus Tipos.
- Datos de la empresa y revisión de los Términos y Condiciones (P-08).
- Módulos y piezas Multimarca (P-23). No impide publicar: esos trabajos no se ofrecen hasta cargarlos.
- Dominio del frontend.

## 9. Bloqueantes

1. **UAT 1 no está aprobado.** En particular, usuarios y contraseñas contra Supabase Auth real.
2. **No existen los recursos** y hay que autorizar su costo (Supabase Pro y Vercel Pro).
3. **Las dos entradas de `entornos.json`**, que necesitan el ref real (5.5).
4. **Precios y usuarios reales** (sección 8).
5. **Autorización para compartir las planillas de Gestión RT** con la cuenta de producción.
6. **Datos reales:** decidir antes de abrir sobre los IMEI en los registros de solicitudes (P1-18) y los privilegios heredados de `PUBLIC` (P1-8) ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md)).
7. **Integración:** la rama con la versión aprobada y estas herramientas, publicada e integrada, con el CI en verde. `main` sigue atrás (P0-2).

**¿Listo para publicar apenas se apruebe UAT 1?** Todavía no. La inicialización desde cero está resuelta y ensayada; faltan los puntos 2 a 7, que no dependen de código salvo el commit de `entornos.json`.
