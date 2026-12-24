# Autenticación y autorización

Supabase Auth autentica (usuario y contraseña, sección 3); FastAPI autoriza con los roles de PostgreSQL (decisión G-5 de [`postgresql/diseno-logico.md`](postgresql/diseno-logico.md)). El frontend no accede a tablas. Estado y próximos pasos: [`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md).

## 1. Cómo funciona

- **Modos** (`RMA_AUTH_MODO`):
  - `demo`: sin login real; la API confía en el `usuario_id` que recibe. Solo desarrollo local y tests.
  - `supabase`: obligatorio en UAT. La app **no arranca** en `demo` si corre en Cloud Run (`K_SERVICE`) o con una base remota (`RMA_DB_REMOTO_HABILITADO`). Tampoco arranca en `supabase` sin URL `https` o con algoritmos no asimétricos.
- **Token:** se verifica localmente con las claves públicas del proyecto (JWKS, `/auth/v1/.well-known/jwks.json`), sin llamar a Supabase en cada pedido. Se exige:
  - firma `ES256` (la del proyecto `rt-rma-db`, verificada el 09/11/2026); `HS*` y `none` se rechazan siempre;
  - `iss` = `<proyecto>/auth/v1`, `aud` = `authenticated`, `exp`, `iat`, `sub` y `role` = `authenticated`.
- **Identidad:** `sub` del token = `rma.usuario.auth_user_id`. Rol y estado salen de PostgreSQL (`usuario_rol`), nunca del token, y se leen **en cada pedido** (sin memoria entre pedidos): desactivar a alguien o cambiarle el rol vale desde el pedido siguiente. Costo: una lectura más por pedido (en UAT, un viaje a la base, unos 0,18 s).
- **Respuestas:** 401 `NO_AUTENTICADO` (falta, inválido o vencido); 403 `USUARIO_NO_HABILITADO` (sin vínculo), `USUARIO_INACTIVO`, `IDENTIDAD_NO_COINCIDE` o `ROL_NO_AUTORIZADO`; 503 `AUTENTICACION_NO_DISPONIBLE` si no se pueden obtener las claves.
- **Transición del contrato:** los endpoints siguen recibiendo `usuario_id` (cuerpo o consulta) y los casos de uso no cambian. Con sesión, ese `usuario_id` debe ser el del token (también si se repite en la consulta). Por eso las claves de idempotencia, cuyo alcance es `(usuario_id, clave)`, quedan aisladas por identidad. Quitar `usuario_id` del contrato es un paso posterior.

## 2. Endpoints

| Grupo | Protección |
|---|---|
| `GET /health` | Público |
| `GET /api/me` | Sesión: el usuario de RMA de la sesión |
| Lecturas (`/api/orders…`, `/api/catalogs/*`, `/api/inventory`, `/api/work/*`, documentos, PDF) | Sesión |
| Comandos de la Orden (`POST/PUT /api/orders…`) | Sesión + `usuario_id` = sesión; rol, titular y estado los valida el caso de uso (409 como hasta ahora) |
| Eventos de sistema sin actor (`resources/wait`, `resources/revalidate`, `inform-rt`) | Sesión (el proceso no asigna un rol: `ACT-SYSTEM`) |
| Fotos: subir y ver (`/api/orders/{id}/photos…`) | Sesión + `ROLES_FOTOS` |
| Inventario: ingresos y ajustes | Sesión + `ROLES_GESTION_STOCK` (Administración, Coordinación) |
| Inventario: revalidar Órdenes | Sesión + `ROLES_REVALIDACION_RECURSOS` |
| Catálogo de Ventas: `POST /api/catalogs/equipment/sync` | Sesión + `ROLES_SINCRONIZACION_CATALOGO` |
| Clientes: `GET /api/clients/lookup` | Sesión + `ROLES_BUSQUEDA_CLIENTE` (Recepción, Administración) |
| Mantenimiento: `POST /api/maintenance/photos/cleanup` | Sesión + Administración |

Las rutas con rol responden 403 antes de ejecutar nada; usan las mismas constantes que ya validan los casos de uso (no hay reglas nuevas). En `demo` se comportan como antes.

## 3. Frontend

- **Usuario y contraseña, sin correo.** Supabase Auth solo verifica contraseñas de cuentas con email, así que cada empleado tiene una cuenta cuyo «email» es su **identidad interna** `<usuario>@usuarios.rma.invalid`. El dominio `.invalid` está reservado (RFC 2606/6761): no existe ni recibe correo, no es una dirección real. El frontend aplica la regla fija `app/frontend/src/auth/usuario.ts` (minúsculas, 3 a 32 caracteres `a-z 0-9 . _ -`); el script de Administración usa la misma. No hay intermediario ni directorio: nada se puede consultar ni enumerar.
- **Sin enumeración:** usuario inexistente, contraseña incorrecta, cuenta sin confirmar o bloqueada dan el mismo mensaje («Usuario o contraseña incorrectos, o la cuenta no está habilitada»). Un nombre con formato imposible no llega a Supabase. La identidad interna nunca se muestra.
- **Intentos:** el límite real es el de Supabase Auth por IP (sección 4); además, cada navegador espera 30 s después de 5 fallos seguidos (solo experiencia de uso: no es un control de seguridad).
- RMA no guarda contraseñas ni hashes: solo Supabase Auth. Rol y estado siguen en PostgreSQL; un usuario de RMA inactivo recibe 403 después de autenticarse. Desde VAL-37, Configuración → Usuarios crea cuentas y restablece contraseñas, y cada persona cambia la suya (sección 7).
- `@supabase/auth-js` 2.118.0, solo para la sesión: inicio, renovación automática del token, cierre (`scope: local`).
- Cada pedido a la API lleva `Authorization: Bearer`; las fotos se descargan con el token (ya no `<img src>` directo).
- Después del inicio, `GET /api/me` decide el usuario. Un 401 cierra la sesión y vuelve al acceso con «Tu sesión venció»; un 403 de `/api/me` muestra el motivo.
- Variables (`app/frontend/.env.example`): `VITE_AUTH_MODO`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY` (la clave **publicable**; una clave secreta o `service_role` se rechaza) y, opcional, `VITE_AUTH_DOMINIO_USUARIOS` (por defecto `usuarios.rma.invalid`; debe coincidir con `RMA_DOMINIO_USUARIOS` del script). Un build de producción sin `supabase` muestra «Configuración de acceso incompleta»: nunca el acceso de prueba.

## 4. Configuración requerida (UAT)

Nada de esto se aplicó. Cada paso remoto necesita autorización explícita.

**Supabase Auth** (proyecto `rt-rma-db`, ref `okcscsglnujnxtgobjfw`):
1. *Authentication → Sign In / Providers → Email*: habilitado (es el proveedor de contraseña). **«Allow new users to sign up»: desactivado.** Las cuentas se crean confirmadas, así que la confirmación por correo no interviene; tampoco se usa la recuperación de contraseña por correo (no hay a quién enviarlo).
   *Authentication → Rate Limits*: limitar los inicios de sesión por IP (por ejemplo 30 cada 5 minutos o menos). *Password*: largo mínimo 10.
2. *JWT Keys*: la clave actual ES256 (ya en uso). No volver a HS256: el backend lo rechaza.
3. *URL Configuration*: Site URL `https://rt-rma-uat.vercel.app`.
4. **Crear las cuentas** con [`supabase/scripts/cuentas_rma.py`](../supabase/scripts/cuentas_rma.py) (Administración, desde una máquina de confianza, con `SUPABASE_URL` y `SUPABASE_SECRET_KEY` en el entorno, nunca en el repositorio ni en el frontend): `crear --usuario <nombre> --generar`. La contraseña se pide sin eco o se genera y se muestra una sola vez para entregarla en persona. El mismo script **restablece** (`restablecer`) y **bloquea o desbloquea** (`bloquear`, `desbloquear`) cuentas. Los nombres de usuario los define negocio.
5. Vincular cada cuenta con [`supabase/scripts/vincular_usuarios_auth.sql`](../supabase/scripts/vincular_usuarios_auth.sql), por persona, con `-v codigo=<RECEP-001…> -v email=<usuario>@usuarios.rma.invalid` (la identidad interna que imprime el script). Solo completa vínculos vacíos y falla sin cambiar nada si algo no coincide (probado en local).
6. **Antes de crear las cuentas definitivas**, verificar en DEV/UAT que Supabase acepta el dominio `.invalid` (si una validación de dominio lo rechazara, usar `RMA_DOMINIO_USUARIOS`/`VITE_AUTH_DOMINIO_USUARIOS` con un subdominio propio de la empresa que no reciba correo).

**Cloud Run** (`rt-rma-uat-api`): agregar `RMA_AUTH_MODO=supabase` y `RMA_AUTH_SUPABASE_URL=https://okcscsglnujnxtgobjfw.supabase.co`. Sin secretos nuevos. La imagen instala `PyJWT[crypto]` (dependencia de `pyproject.toml`).

**Vercel** (`rt-rma-uat`, producción): `VITE_AUTH_MODO=supabase`, `VITE_SUPABASE_URL=https://okcscsglnujnxtgobjfw.supabase.co`, `VITE_SUPABASE_PUBLISHABLE_KEY=<clave publicable>`, y el `VITE_API_BASE_URL` actual. Nunca una clave secreta.

## 5. Despliegue y vuelta atrás

Comandos y revisiones actuales: [`CHECKPOINT_UAT_OPTIMIZADO.md`](CHECKPOINT_UAT_OPTIMIZADO.md), secciones 2 y 6.

1. **Supabase Auth** (pasos 1 a 5 de arriba). No afecta al UAT actual: el backend publicado ignora los tokens.
2. **Backend sin tráfico**, con las dos variables y `--tag auth`. Humo sobre la URL de la etiqueta: `/health` 200; `/api/orders` sin token 401; con el token de cada cuenta, `/api/me` devuelve su usuario; un `usuario_id` ajeno da 403.
3. **Corte coordinado** (ventana anunciada; el frontend actual no envía token, así que entre los dos pasos el UAT responde 401): `update-traffic --to-latest` del backend y, enseguida, `vercel deploy --prod` del frontend con las variables.
4. **Verificación:** iniciar sesión con las cuatro cuentas, un recorrido por rol, una foto, cierre de sesión.

**Vuelta atrás** (los dos juntos): backend `update-traffic --to-revisions <revisión anterior>=100` (hoy `rt-rma-uat-api-00017-wer`) y frontend `vercel rollback` al despliegue anterior. No hay cambios de esquema ni de datos de negocio: el vínculo `auth_user_id` puede quedar cargado. Las cuentas de Supabase Auth no afectan a la versión anterior.

## 6. Riesgos y pendientes

- Un token emitido sigue siendo válido hasta su vencimiento (1 h por defecto) aunque se cierre la sesión: es propio de la verificación local. Para cortar el acceso de inmediato, desactivar al usuario en RMA (`rma.usuario.activo = false`): vale desde el pedido siguiente.
- `usuario_id` sigue en el contrato durante la transición.
- Sin recuperación de contraseña por correo (no hay a quién enviarlo): la restablece Administración desde Configuración → Usuarios (VAL-37, sección 7). `cuentas_rma.py` queda para una emergencia sin la aplicación.
- La regla usuario → identidad es pública (está en el frontend). No revela qué cuentas existen; la protección es la contraseña y el límite de intentos de Supabase.
- La espera después de varios fallos es por navegador; el límite efectivo es el del servidor (Supabase Auth por IP).
- Los nombres de usuario los define negocio. Sin datos de clientes hasta completar el paso 4.

## 7. Usuarios y contraseñas (VAL-37, DEC-AJ-48)

**Mismo sistema de autenticación.** Supabase Auth sigue siendo el único que autentica y el único que guarda contraseñas (bcrypt, con sal). RMA no guarda contraseñas ni hashes: guarda el *estado* de la credencial en `rma.usuario` (migración `20261202000100_credenciales_usuario`) y el backend lo hace cumplir. Argon2id no aplica: el hash lo elige Supabase Auth, y cambiarlo exigiría un segundo sistema de autenticación, que se descartó.

**Cómo funciona.** El backend usa la API de administración de Supabase Auth (la misma que `cuentas_rma.py`) con la clave secreta del proyecto (`RMA_AUTH_SUPABASE_SECRET_KEY`, en Secret Manager; nunca en el repositorio, el frontend, las respuestas ni los logs):

| Acción | Quién | Qué hace |
|---|---|---|
| Alta (`POST /api/admin/users`) | Administración (`ROLES_ADMINISTRAR`) | Usuario de RMA `USR-NNN`, su rol y su cuenta confirmada `<usuario>@usuarios.rma.invalid` con una contraseña temporal; queda «Debe cambiar contraseña» |
| Datos y estado (`PUT /api/admin/users/{codigo}`) | Administración | Nombre; activar o desactivar. Nunca el propio usuario ni el último Administrador activo (las filas de los Administradores se bloquean) |
| Rol (`PUT /api/admin/users/{codigo}/roles`) | Administración | Como antes (DC27A); nunca sin un Administrador activo |
| Restablecer (`POST …/password-reset`) | Administración | Otra temporal, «Debe cambiar contraseña» y las sesiones anteriores cerradas. Nunca hace falta la anterior |
| Habilitar acceso (`POST …/access`) | Administración | La cuenta de un usuario existente que no la tiene |
| Cambiar la propia (`POST /api/me/password`) | Cada persona | Verifica la actual, exige la política, cierra las demás sesiones y quita la obligación |

- Sin el permiso, la API responde 403 antes de ejecutar nada, aunque se la llame directamente; el caso de uso lo vuelve a validar.
- **Cambio obligatorio en el backend:** con una contraseña temporal, cualquier pedido salvo `GET /api/me` y `POST /api/me/password` responde 403 `CAMBIO_CONTRASENA_REQUERIDO`. El frontend muestra solo la pantalla «Cambiá tu contraseña», pero la restricción no depende de ocultar pantallas.
- **La temporal vence** a las 72 h (`RMA_CONTRASENA_TEMPORAL_HORAS`). Después responde 403 `CONTRASENA_TEMPORAL_VENCIDA` y Administración la restablece.
- **Sesiones:**
  - el token se verifica localmente, así que cerrar las sesiones en Supabase no alcanza;
  - cada restablecimiento o cambio fija `sesiones_desde`, y un token cuyo inicio de sesión es anterior responde 401. El inicio sale del `amr` de Supabase, que se conserva al renovar; si falta, del `iat`;
  - el restablecimiento corta al segundo: se cierran las sesiones de segundos anteriores;
  - el cambio propio tolera 2 s, para que no se rechace el reingreso inmediato con la contraseña nueva. El frontend vuelve a iniciar sesión solo.
- **Intentos repetidos:** el inicio de sesión lo limita Supabase Auth por IP (sección 4). El cambio de contraseña, además, se bloquea 15 minutos después de 5 contraseñas actuales incorrectas: responde 429 `DEMASIADOS_INTENTOS` y, mientras dura, no vuelve a consultar a Supabase.
- **Auditoría** (`rma.cambio_configuracion`, entidad USUARIO): registra actor, fecha y usuario afectado en los campos `alta`, `roles`, `acceso`, `nombre`, `activo` y `contrasena`. Nunca guarda el secreto ni un hash. Los valores de `contrasena` son `TEMPORAL_FIJA_UAT`, `TEMPORAL_ALEATORIA`, `RESTABLECIDA_…` o `CAMBIADA_POR_EL_USUARIO`.
- **Orden de las operaciones:** la cuenta de Supabase se toca al final de la transacción de RMA:
  - si Supabase falla, no queda nada y responde 503 `CUENTAS_NO_DISPONIBLES`;
  - si la cuenta se creó y RMA falla después, se elimina.

**Política de la contraseña personal** (backend `app/services/contrasenas.py` y frontend `src/auth/contrasena.ts`, con la misma tabla de casos `app/backend/tests/fixtures/contrasenas_casos.json`):

- al menos 10 caracteres y como mucho 72 bytes (el límite de bcrypt);
- letras combinadas con números o símbolos;
- no es común, ni la temporal de UAT, ni un carácter repetido, ni una secuencia;
- no contiene el usuario;
- es distinta de la actual, y la confirmación coincide.

**Política de la temporal (decisión del 29/11/2026): aleatoria en todos los entornos, UAT incluido.**

- 16 caracteres aleatorios, que Administración ve una sola vez para entregarlos en persona. La respuesta va con `Cache-Control: no-store`.
- No se usa `123456` y no se cambia el mínimo de Supabase Auth (10).
- Es el comportamiento por defecto: `RMA_CONTRASENA_TEMPORAL_FIJA` queda sin definir (o `false`) en todos los entornos.
- La opción técnica de la temporal fija existe pero está deshabilitada. Si alguien la activara, la app **no arranca** salvo con `RMA_ENTORNO=uat`, y Supabase la rechazaría igual por el mínimo de 10.
- Sin la clave secreta, la app arranca igual: las funciones de cuentas responden 503 y lo demás sigue como antes.
- En `demo` (local) no hay contraseñas: el alta crea solo el usuario de RMA, y las funciones de contraseña responden 409 `SIN_AUTENTICACION_REAL`.

**Configuración que exige en UAT** (cada paso, con autorización):

1. **Secret Manager:** un secreto con la clave secreta del proyecto São Paulo, montado en Cloud Run como `RMA_AUTH_SUPABASE_SECRET_KEY`. Solo lo lee la cuenta de servicio del backend.
2. **Cloud Run:** `RMA_ENTORNO=uat`. **Sin** `RMA_CONTRASENA_TEMPORAL_FIJA` (temporal aleatoria).
3. **Supabase Auth, *Password*:** el largo mínimo sigue en 10 (P1-11), sin cambios. La temporal aleatoria (16 caracteres) y la personal (10 o más) lo cumplen.
4. ***Rate Limits*** de inicio de sesión por IP (sección 4), sin cambios.

**Transición:**

- La migración es aditiva y no toca filas.
- Los usuarios actuales (las cuatro cuentas de UAT) siguen entrando con su contraseña, sin cambio obligatorio y con sus sesiones.
- Un usuario sin cuenta aparece «Sin acceso» y se habilita desde la misma pantalla.
- Los usuarios nuevos usan códigos `USR-NNN`; los existentes conservan los suyos.

**Riesgos y límites:**

- La clave secreta de Supabase da acceso de administración a todo el proyecto (Auth y API de datos). Hoy el esquema `rma` no se expone ni tiene permisos para `service_role` (migración de acceso), pero un backend comprometido tendría esa clave. Mitigación: guardarla solo en Secret Manager, no escribirla nunca en los logs y verificar que la API de datos no exponga esquemas con datos.
- Supabase no tiene un modo «solo administración» para cambiar contraseñas: una persona autenticada puede cambiar la suya llamando a Supabase directamente, sin pasar por RMA. Lo que RMA controla sigue valiendo (`debe_cambiar_contrasena` solo se quita desde RMA), pero esa contraseña solo cumple el mínimo de Supabase.
- La verificación de la contraseña actual abre y cierra una sesión en Supabase desde el backend: cuenta para el límite por IP del servidor.
- El restablecimiento corta las sesiones al segundo: un ingreso en el mismo segundo del restablecimiento no se rechaza.

## 8. Permiso contextual de la edición de Órdenes entregadas (REQ023, DEC-AJ-99)

- **Permiso nuevo `ORDEN_ENTREGADA_EDITAR`** («Editar Órdenes entregadas (corrección administrativa integral)»), grupo «Custodia, check-in y entrega». Predeterminado: Administración y Recepción. No declara `ORDENES_CONSULTAR` como requisito del catálogo: declararlo impediría restringir la consulta sin revocar antes la edición. El comando de edición (y su vista previa) exige los dos permisos, así que quien no puede consultar la Orden tampoco la edita por una llamada directa. Lo prueba `tests/postgres/test_req023_permisos_postgres.py`, con sesión real. Es configurable desde Configuración → Permisos: revocarlo a un rol corta la edición de inmediato. No necesita migración, porque `rma.permiso` guarda solo las excepciones.
- **Opción D (16.1):** dentro de la edición de **una** Orden entregada, el permiso habilita los permisos específicos de sus correcciones aunque el usuario no los tenga: `INGRESO_CORREGIR`, `CUSTODIA`, `ENTREGA`, `CHECKIN`, `PRECIO_MODIFICAR`, `PRECIO_MANUAL`, `PAGO_REGISTRAR`, `PAGO_ANULAR`, `DEVOLUCION_DINERO`, `DESCUENTO`, `CORTESIA`, `AJUSTE_REVERTIR`, `GARANTIA_AJUSTAR`, `DEVOLUCION_STOCK` y `CANCELACION`.
- **Dónde se decide:** en un solo punto, `services/autorizacion.py` (`validar_alguno_de`), que consulta `services/edicion_administrativa.rol_por_override`. Fuera del override devuelve siempre `None`, así que nada cambia.
- **Alcance:** el override (un `ContextVar`) vale solo para la Orden editada, el usuario que guarda y la transacción del comando. Se cierra siempre al salir. Además:
  - el repositorio de la edición rechaza guardar cualquier otra Orden;
  - el catálogo de la edición rechaza los movimientos generales de stock (`STOCK_GESTIONAR` sigue con su permiso);
  - en la base, `rma.override_vigente` solo admite la lista blanca de la Orden con una edición registrada en esa transacción.
- **Sin el permiso:** la edición se rechaza antes de leer la Orden. «Editar Orden» no se muestra.
- **Pruebas:** `tests/test_req023_edicion_administrativa.py` (Recepción anula un pago solo dentro del override; fuera de él la Orden entregada sigue cerrada; Técnico rechazado) y `app/frontend/tests/req023-edicion-administrativa.test.ts` (revocación desde Configuración).
