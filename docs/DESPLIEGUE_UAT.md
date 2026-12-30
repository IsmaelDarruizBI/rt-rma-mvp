# Despliegue y vuelta atrás del UAT

Procedimiento para publicar una versión nueva del backend y del frontend del UAT, y para volver a la anterior.

- **Integrar no es publicar.** El código se integra por Git y CI: push a la rama, workflows en verde (sección 5) y avance rápido de `mvp-v2`. Ningún push despliega.
- **Publicar en el UAT es una operación aparte y explícita,** por CLI y con autorización ([`AGENTS.md`](../AGENTS.md)): el backend con `gcloud run deploy` (sección 3) y el frontend con `vercel deploy --prod` (sección 4).
- **No hay despliegues automáticos (desde el 11/11/2026).** El proyecto Vercel `rt-rma-uat` está desconectado del repositorio (`vercel git disconnect`): ningún push crea despliegues, ni de producción ni vistas previas. Ningún otro proyecto del equipo está conectado a `rt-rma-mvp` y el repositorio no tiene webhooks. Para verificarlo: `vercel api "/v9/projects/rt-rma-uat?teamId=team_G7XTlKAQ4rGyOrfcvOqgZm24"` tiene que devolver `link` vacío. Reconectarlo (`vercel git connect`) vuelve a desplegar en cada push y necesita autorización.
  - `gitProviderOptions.createDeployments: disabled` **no alcanza**: solo deja de crear los *GitHub Deployments*, y Vercel igual despliega. Se probó el 11/11: el push de `4ad6bff` creó la vista previa `dpl_2gEp3LnWNbYshjpRmjZALbXvHjks`. Se dejó en su valor original (`enabled`).
- **Backend y frontend se publican coordinados** cuando el cambio toca a los dos: el contrato de la API, la autenticación o el proyecto de Supabase. Primero el backend sin tráfico, después la prueba del frontend contra su etiqueta y, recién entonces, el tráfico del backend y `vercel deploy --prod` del mismo commit. Un cambio que toca una sola pieza se publica solo.
- **Corte a São Paulo:** el procedimiento propio está en [`MIGRACION_SUPABASE_SAO_PAULO.md`](MIGRACION_SUPABASE_SAO_PAULO.md), sección 16.

## 1. Piezas

| Pieza | Dónde | Identificación |
|---|---|---|
| Backend | Cloud Run `rt-rma-uat-api`, proyecto `rosariotecno-460217`, región `southamerica-east1` | Revisión con etiqueta `commit=<sha>` |
| Imagen | Artifact Registry `cloud-run-source-deploy/rt-rma-uat-api` | Digest `sha256:…` |
| Base y Auth | Supabase. La revisión toma la base del secreto `RMA_DATABASE_URL`, con la versión fijada, y Auth de `RMA_AUTH_SUPABASE_URL` | Ref del proyecto |
| Frontend | Vercel `rt-rma-uat` (equipo `ismaeldarruizbis-projects`, Root Directory `app/frontend`) | Despliegue `rt-rma-<id>…`; las variables `VITE_*` se fijan al construir |

**Regla:** backend y frontend apuntan al **mismo** proyecto de Supabase, porque los tokens son de cada proyecto.

## 2. Antes de desplegar

1. **CI en verde** en la rama: `seguridad` siempre; `backend`, `frontend`, `postgres` y `funcional` según lo que cambió (sección 5).
2. **Migraciones nuevas:** se aplican antes, con autorización y `supabase db push --dry-run` primero. Deben ser aditivas, para que la revisión anterior siga funcionando durante la vuelta atrás.
3. **Revisión del [checklist de seguridad](CHECKLIST_SEGURIDAD_DESPLIEGUE.md).**

## 3. Backend

Desde una exportación limpia del commit (sin archivos locales):

```bash
git archive <sha> app/backend | tar -x -C <carpeta temporal>
gcloud run deploy rt-rma-uat-api --project rosariotecno-460217 --region southamerica-east1 \
  --source <carpeta temporal>/app/backend --no-traffic --tag <etiqueta temporal> \
  --update-labels commit=<sha>
```

1. **La revisión hereda las variables de la plantilla**, que es la de la última revisión creada, y también su escalado: mínimo 0 desde el 16/11/2026 (sección 9). Verificar `RMA_AUTH_SUPABASE_URL`, `RMA_DATABASE_URL` (secreto y versión fijada) y `RMA_CORS_ALLOW_ORIGINS` con `gcloud run revisions describe`. No pasar `--min-instances` mayor que 0.
2. **Comprobar contra la URL de la etiqueta:**
   - `/health` 200;
   - 401 sin token y con token inválido;
   - `/docs` 404 en UAT;
   - lecturas autenticadas (`supabase/scripts/migracion_sp/medir_api.py --backend <url de la etiqueta>`).
3. **Pasar el tráfico:** `gcloud run services update-traffic rt-rma-uat-api --region southamerica-east1 --project rosariotecno-460217 --to-revisions <revisión nueva>=100`.
4. **Quitar la etiqueta temporal** al terminar las pruebas posteriores: `gcloud run services update-traffic rt-rma-uat-api --region southamerica-east1 --project rosariotecno-460217 --remove-tags <etiqueta temporal>`. No crea revisión. Las revisiones anteriores quedan para la vuelta atrás por su nombre, sin etiqueta.
5. **Control de escalado:** [`verificar_escalado_uat.py`](../supabase/scripts/validacion_uat/verificar_escalado_uat.py) `--esperada <revisión nueva>` tiene que dar `RESULTADO: OK` (sección 9).

## 4. Frontend

Desde una exportación limpia del repositorio completo, porque el Root Directory es `app/frontend`. Borrar cualquier `.env.local` que cree `vercel link`.

```bash
git archive <sha> | tar -x -C <carpeta temporal>
cd <carpeta temporal> && vercel deploy --prod --yes --scope ismaeldarruizbis-projects
```

**Para probar antes,** usar `vercel deploy` sin `--prod`, con `--build-env` apuntando a la URL de la etiqueta del backend. Ese origen tiene que estar en `RMA_CORS_ALLOW_ORIGINS` de esa revisión, y solo de esa.

**Después de publicar,** el bundle tiene que contener:

- el ref de Supabase esperado y la URL pública del backend;
- solo claves `sb_publishable_`, nunca `sb_secret_` con valor.

## 5. Integración continua (`.github/workflows/`)

| Workflow | Cuándo | Qué |
|---|---|---|
| `seguridad` | Todo push y PR | `scripts/ci/buscar_secretos.sh`; `git diff --check` en PR |
| `backend` | Cambios en `app/backend/` o en los scripts Python de `supabase/` | `ruff check`, `pytest` (2106 pruebas en modo JSON), construcción de la imagen sin publicarla |
| `postgres` | Cambios en migraciones, seeds o persistencia | Las migraciones desde cero en PostgreSQL 17 y `tests/postgres` (384 pruebas) |
| `frontend` | Cambios en `app/frontend/` | `typecheck`, pruebas y construcción |
| `funcional` | Cambios en `business/`, `specs/`, `traceability/` o sus scripts | `npm run validate:all` |

Ninguno despliega ni usa secretos. Se activan al publicar la rama en GitHub. Como Vercel tampoco despliega desde Git, el push que integra en `mvp-v2` solo dispara estos workflows.

## 6. Vuelta atrás

| Pieza | Comando | Condición |
|---|---|---|
| Backend | `gcloud run services update-traffic … --to-revisions <revisión anterior>=100` | La anterior usa el mismo proyecto de Supabase y es compatible con el esquema (migraciones aditivas) |
| Frontend | `vercel promote <despliegue anterior> --scope ismaeldarruizbis-projects` | Construido contra el mismo proyecto de Supabase que el backend al que se vuelve |

**Pares vigentes (16/11/2026, 22:54 UTC).** Desde esa hora ninguna revisión tiene etiqueta: se vuelve por el nombre de la revisión (sección 9).

| Uso | Backend | Frontend | Supabase |
|---|---|---|---|
| Público (iteración de UX de Recepción) | `rt-rma-uat-api-00036-jis` (código `677dbb1`; la misma imagen que `00033-fah`, con mínimo 0) | `dpl_Agpv37uP5wG8uXM3rsUaHQLLbpxB` | São Paulo `pcdnmhzwhzymznojndrn` (37 migraciones) |
| Vuelta atrás del escalado a cero (misma versión, mínimo 1) | `rt-rma-uat-api-00033-fah` (código `677dbb1`) | el mismo | el mismo |
| Vuelta atrás de la iteración de UX (sección 8) | `rt-rma-uat-api-00031-ror` (código `9176921`) | `rt-rma-bwwdm7cvz…` (`dpl_7Zo4UDKAcsUBnHfPf63L2QtU3d3e`) | São Paulo `pcdnmhzwhzymznojndrn` (con las 37 migraciones, compatible: ensayado) |
| Vuelta atrás de la macroiteración integral (con los controles de P1-15, sección 7.8) | `rt-rma-uat-api-00029-kay` (código `5c6137e`) | `rt-rma-62sdml5sb…` (`dpl_CRXZubTCVE1ALhZmLe2wHhoZhbWR`) | São Paulo `pcdnmhzwhzymznojndrn` (con las 35 migraciones, compatible: ensayado; sobre las 37 no se probó) |
| Vuelta atrás de la macroiteración V1.4 (no probada sobre las 35 migraciones) | `rt-rma-uat-api-00027-sas` (código `14108ef`) | `rt-rma-j00dbv3fc…` (`dpl_CdRi5ttvBwRnxfADjtM4yRVjUkS2`) | São Paulo `pcdnmhzwhzymznojndrn` (con las migraciones 22 y 23, compatible) |
| Vuelta atrás de la iteración 1 | `rt-rma-uat-api-00024-top` (código `d226fd2`) | `rt-rma-pktu8ktbq…` (`dpl_6vsLwpAzxE2yS5K7RLHBMNVvETN8`) | São Paulo `pcdnmhzwhzymznojndrn` (con la migración 21, compatible; sobre la 22 y la 23 no se probó) |
| Vuelta atrás de la migración, hasta el 25/11/2026 | `rt-rma-uat-api-00020-tux` (código `61e2a14`) | `rt-rma-n49rz9qgv…` (`dpl_F1M6Msv1FUHo3ghNYPVviYQtmztb`) | Oregón `okcscsglnujnxtgobjfw` |

Hasta el 16/11/2026 esas revisiones tenían las etiquetas `ux-677dbb1`, `mi-9176921`, `v14-5c6137e`, `it1-14108ef`, `sp-d226fd2` y `auth`; los registros anteriores las nombran así.

**Vuelta atrás vigente** (iteración de UX → macroiteración integral, `00031-ror` + `dpl_7Zo4…`): sección 8.

**Histórico, vuelta atrás de la macroiteración V1.4 a la iteración 1** (coordinada, sin tocar la base: las migraciones 22 y 23 son aditivas y las pruebas `tests/postgres` de `14108ef` pasan sobre ellas, salvo las 2 que cuentan las tablas del esquema):

```bash
gcloud run services update-traffic rt-rma-uat-api --region southamerica-east1 --project rosariotecno-460217 --to-revisions rt-rma-uat-api-00027-sas=100
vercel promote dpl_CdRi5ttvBwRnxfADjtM4yRVjUkS2 --scope ismaeldarruizbis-projects
```

No se revierten columnas ni se borran tablas o datos. Lo que la macroiteración haya escrito queda en la base y la versión anterior lo ignora, con dos efectos que hay que conocer antes de volver:

- un Detalle cancelado por descarte técnico conserva `DESCARTE_TECNICO`, valor que el enum `OrigenCancelacion` de `14108ef` no tiene: con la versión anterior esa Orden no se puede leer. Antes de volver, buscar `select count(*) from rma.detalle where cancelacion_origen = 'DESCARTE_TECNICO'`; si hay filas, la vuelta atrás deja esas Órdenes inaccesibles hasta volver a la macroiteración;
- un Detalle que esperaba la evaluación técnica puede ejecutarse sin ella con la versión anterior.

Con 0 Órdenes en UAT (12/11/2026, 15:16 UTC), hoy ninguno de los dos aplica.

**Vuelta atrás de la iteración 1** (`00024-top` y `dpl_6vsL…`): mismos comandos con esos identificadores.

**Despliegue de producción sin dominio:** `vercel deploy --prod --skip-domain` construye el despliegue de producción sin publicarlo; `vercel promote <id>` lo publica. Así el corte con el backend dura segundos (12/11/2026: 12 s).

Los comandos de la vuelta atrás coordinada están en [`MIGRACION_SUPABASE_SAO_PAULO.md`](MIGRACION_SUPABASE_SAO_PAULO.md), sección 16.

**Nunca como vuelta atrás:** `00017-wer`, `00012-d4z` y anteriores, porque no tienen autenticación; ni `00010-pgz` y anteriores, que trabajan en JSON.

**Conservar mientras dure el período de vuelta atrás** (14 días después del corte):

- `00020-tux` (sin etiqueta desde el 16/11/2026: se vuelve por su nombre);
- el secreto `rma-uat-database-url`;
- el despliegue `rt-rma-n49rz9qgv…`;
- el proyecto de Oregón.

## 7. Macroiteración integral: procedimiento (preparado el 15/11/2026, ejecutado el 16/11/2026)

**Resultado del 16/11/2026: publicado y validado.** Backend `00031-ror` (`9176921`), frontend `dpl_7Zo4UDKAcsUBnHfPf63L2QtU3d3e`, São Paulo con 35 migraciones. Respaldos: antes `uat/20261116T003920Z`, después `uat/20261116T014847Z`; fotos de `OR-000001` en `resguardo/OR-000001/20261116T004025Z/`. E2E V1.4 67 de 67 e integral 68 de 68, cada uno con su limpieza selectiva; `OR-000001` intacta. Detalle en [`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md), sección B. Lo que sigue vale como procedimiento para el próximo despliegue con migraciones.

Publica `mvp-v2` con la macroiteración integral sobre el par vigente (`00029-kay` y `dpl_CRXZ…`). **Cada paso con efecto externo necesita autorización explícita.** Ensayado completo en PostgreSQL local con [`ensayar_migracion_integral.py`](../supabase/scripts/validacion_uat/ensayar_migracion_integral.py): 56 de 56 ([`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md), sección B).

**DC12 queda inactiva** (ABI-42). `RMA_TIPO_EQUIPO_CAMPO` **no se configura**: sin ella no hay Tipos de Equipo, el checklist no se ofrece ni se pide y la actualización desde Ventas responde 409 sin escribir. No impide publicar lo demás. Activarla después es configurar la variable y actualizar los tipos desde Configuración, sin rehacer el módulo.

**Configuración:** ninguna variable nueva obligatoria. La plantilla de `00029-kay` (14 variables) sirve tal cual; `RMA_CATALOGO_*` sigue como está. Frontend: las mismas 5 `VITE_*`.

### 7.1 Preflight (solo lectura)

1. `mvp-v2` en el commit a publicar, con los cinco workflows en verde y `business/` verificado (`npm run verify:functional-copy:source`).
2. Tráfico 100 % en `00029-kay`; Vercel en `dpl_CRXZ…` y desconectado (`link` vacío). En São Paulo, con [`reinicio_uat/03_verificar.sql`](../supabase/scripts/reinicio_uat/03_verificar.sql), solo lectura:
   - 23 migraciones; antes de migrar, las tablas nuevas salen como `ausente`;
   - las Órdenes existentes **identificadas**: desde el 13/11/2026 está `OR-000001` (5 fotos), que se conserva;
   - BAT-IP14 10/0 conciliado.
3. `probar_entornos.py --sin-oregon --ordenes-previas OR-000001` (sesiones de las cuatro cuentas).
4. [Checklist de seguridad](CHECKLIST_SEGURIDAD_DESPLIEGUE.md).

### 7.2 Respaldo previo

`gcloud run jobs execute rt-rma-respaldo-db … --wait` (desde PowerShell) y anotar la copia `uat/<marca>`, con 23 migraciones en su manifiesto.

### 7.3 Migraciones (12, en orden)

```bash
npx -y supabase@3.1.0 db push --dry-run --remote=pcdnmhzwhzymznojndrn   # tiene que listar SOLO 20261113000100 … 20261115000100
npx -y supabase@3.1.0 db push --remote=pcdnmhzwhzymznojndrn             # la CLI pide la contraseña sin eco
```

| # | Migración | Qué hace | Depende de |
|---|---|---|---|
| 1 | `20261113000100_roles_permisos` | `permiso`; amplía el CHECK de entidades auditadas | — |
| 2 | `20261113000200_ajuste_por_detalle` | `descuento.detalle_id`; `v_orden_saldo` con ajustes por Detalle (mismas columnas) | — |
| 3 | `20261113000300_politica_garantia` | Plazos y política por Tipo y Detalle; `checkin.motivo` | — |
| 4 | `20261113000400_reclamos_garantia` | `reclamo_garantia`; equivalencias | — |
| 5 | `20261113000500_motivos_parametros_retiro` | Motivos, `PLAZO_RETIRO_DIAS = 30`, seguimientos del retiro | — |
| 6 | `20261113000600_comunicaciones` | Plantillas, intentos, confirmaciones y consentimientos | — |
| 7 | `20261113000700_firmas_documentos` | `firma_documento` | — |
| 8 | `20261113000800_identidad_equipo` | Correcciones de la vinculación del Equipo | — |
| 9 | `20261113000900_lotes_inventario` | `insumo.control` (SIN_LOTE para todos) y `precio`; `lote_insumo`; `lote_id` en el libro; DESPERDICIO y DEVOLUCION; trigger del libro con lotes; `verificar_integridad()` | — |
| 10 | `20261113001000_compras` | Proveedores, solicitudes, órdenes de compra y recepciones | 9 (ingresos con lote) |
| 11 | `20261113001100_checklist_recepcion` | Tipos de Equipo, preguntas, checklists y confirmaciones de faltantes | 1 (entidad CHECKLIST) |
| 12 | `20261115000100_tipo_equipo_catalogo_ventas` | `tipo_equipo` como copia del catálogo de Ventas | 11 |

Todas aditivas: tablas nuevas, columnas que admiten vacío o tienen valor por defecto, restricciones ampliadas, vistas y funciones con las mismas columnas. No mueven datos: el stock existente queda **sin lote identificado**, las reservas abiertas siguen abiertas y el libro no cambia. `rma_backend` recibe permisos solo sobre lo nuevo (sin DELETE ni TRUNCATE); `anon`, `authenticated` y `service_role` siguen sin acceso; no cambian roles.

**Después (solo lectura):** 35 migraciones, 69 tablas y 8 vistas; `verificar_integridad()` vacío (con la sesión administrativa); BAT-IP14 10/0 SIN_LOTE; 0 lotes y 0 Tipos de Equipo. Ensayo de restauración en la nube con las 12 migraciones subidas a `_herramientas/migraciones/` ([`RESPALDOS.md`](RESPALDOS.md), sección 6).

### 7.4 Backend sin tráfico

```bash
git archive <sha> app/backend | tar -x -C <carpeta temporal>
gcloud run deploy rt-rma-uat-api --project rosariotecno-460217 --region southamerica-east1 \
  --source <carpeta temporal>/app/backend --no-traffic --tag mi-<sha corto> \
  --update-labels commit=<sha>
```

Por la URL de la etiqueta: la plantilla heredada sin `RMA_TIPO_EQUIPO_CAMPO`; `/health` 200; 401 sin token y con token inválido (también en `/api/purchases/*`, `/api/admin/*` y `/api/inventory/*/lots`); `/docs` 404; `probar_entornos.py` y `medir_api.py --backend <etiqueta>` (con sesión, solo lectura); registros sin 5xx ni credenciales.

### 7.5 Frontend sin publicar

```bash
git archive <sha> | tar -x -C <carpeta temporal>
cd <carpeta temporal> && vercel deploy --prod --skip-domain --yes --scope ismaeldarruizbis-projects
```

El bundle: ref de São Paulo, URL pública de la API, solo `sb_publishable_`. Para probarlo antes contra la etiqueta: una vista previa con `--build-env VITE_API_BASE_URL=<etiqueta>`, con ese origen en el CORS de esa revisión.

### 7.6 Publicación coordinada

```bash
gcloud run services update-traffic rt-rma-uat-api --region southamerica-east1 --project rosariotecno-460217 --to-revisions <revisión nueva>=100
vercel promote <despliegue nuevo> --scope ismaeldarruizbis-projects
```

Uno detrás del otro: el frontend nuevo necesita el backend nuevo, y el anterior funciona con los dos (ninguna ruta ni campo de la API anterior desaparece: 89 rutas → 146).

### 7.7 Pruebas posteriores

| Prueba | Sesión | Escribe |
|---|---|---|
| `probar_entornos.py --sin-oregon --ordenes-previas <previas>` | Sí (contraseñas sin eco) | No |
| `medir_api.py` | Sí | No |
| `/health`, 401 sin token, `/docs` 404, bundle | No | No |
| `probar_macro_v14.py --escribir --ordenes-previas <previas>` (regresión) | Sí, las cuatro cuentas | Sí, datos ficticios |
| `probar_macro_integral.py --escribir --ordenes-previas <previas>` | Sí, las cuatro cuentas | Sí, datos ficticios y el proveedor ficticio, que queda inactivo |
| Pasada manual en un navegador real (P2-17): Compras, Inventario por lote, Configuración (Checklist con el aviso de ABI-42, Usuarios y roles, Permisos, Proveedores) | Sí | Opcional |

**Cada E2E se limpia por separado, sin tocar lo previo.**

- **Datos previos:** `OR-000001`, sus fotos y documentos, y cualquier Orden existente. `--ordenes-previas` tiene que listarlas exactamente; si no, el E2E no escribe nada.
- **Por cada script, en orden:**
  1. [`05_linea_base_e2e.sql`](../supabase/scripts/reinicio_uat/05_linea_base_e2e.sql): copia privada del estado de `rma`.
  2. El E2E.
  3. [`06_limpiar_e2e.sql`](../supabase/scripts/reinicio_uat/06_limpiar_e2e.sql) en `ensayo`: no deja ningún efecto.
  4. `06_limpiar_e2e.sql` en `aplicar`, sobre una copia con `v_modo` cambiado.
  5. `03_verificar.sql`.

  Primero `probar_macro_v14.py` y después `probar_macro_integral.py`, cada uno con su línea de base.
- **Qué borra la limpieza:** solo las filas que no estaban en la línea de base. Aborta sin cambios si:
  - una Orden o un cliente nuevo no es del E2E («Cliente Ficticio E2E»);
  - cambió o falta una fila previa;
  - cambió un catálogo, salvo el stock y el «Proveedor Ficticio E2E», que queda inactivo.
- **Qué queda igual:** todas las tablas, verificado contra la línea de base. Al aplicar, las secuencias vuelven a su valor (la numeración sigue en `OR-000002`) y la línea de base se elimina.
- **Fotos del bucket:** la limpieza no las toca. Su resumen lista las claves de las fotos nuevas, para borrarlas por nombre; el E2E no sube ninguna. Nunca se borra por prefijo.
- **Ensayado en local** con [`ensayar_limpieza_e2e.py`](../supabase/scripts/validacion_uat/ensayar_limpieza_e2e.py): 38 de 38. Cubre los dos E2E con una Orden previa y su foto, y las guardas.
- `01_reiniciar.sql` **ya no se usa después del E2E**, porque vacía todas las Órdenes; queda solo para un reinicio total autorizado.

Al final, respaldo y ensayo de restauración en la nube.

### 7.8 Vuelta atrás

```bash
gcloud run services update-traffic rt-rma-uat-api --region southamerica-east1 --project rosariotecno-460217 --to-revisions rt-rma-uat-api-00029-kay=100
vercel promote dpl_CRXZubTCVE1ALhZmLe2wHhoZhbWR --scope ismaeldarruizbis-projects
```

Sin tocar el esquema: `00029-kay` funciona sobre las 35 migraciones (ensayado: lee y escribe). **Pero no tolera tres datos que solo crea la versión nueva.** Antes de volver, con la sesión administrativa:

```sql
select (select count(*) from rma.movimiento_inventario where tipo = 'DESPERDICIO') as desperdicios,
       (select count(*) from (select usuario_id from rma.usuario_rol group by usuario_id having count(*) > 1) x) as usuarios_con_varios_roles,
       (select count(*) from rma.insumo where control <> 'SIN_LOTE') as insumos_por_lote;
```

| Dato | Efecto en `00029-kay` | Antes de volver |
|---|---|---|
| Un movimiento DESPERDICIO | No lista Órdenes ni inventario ni da altas (500): no conoce el tipo | En el UAT: la limpieza del E2E (`06_limpiar_e2e.sql`) borra los que creó la prueba. Uno creado fuera del E2E bloquea la vuelta atrás hasta corregirlo (P1-15) |
| Un usuario con varios roles | No emite documentos ni lista usuarios (500: «el MVP admite exactamente uno») | Dejarle un solo rol desde Usuarios y roles (con la versión nueva) |
| Un insumo por lote o serie | Sus ingresos fallan (500: la base exige el lote) | Volverlo a SIN_LOTE (exige sus lotes en cero) o no ingresarlo |

Todo lo demás (compras, lotes de otros insumos, devoluciones, descuentos por Detalle, comunicaciones, firmas, reclamos, identidad, permisos configurados) queda en la base y la versión anterior lo ignora. Sin datos reales, la vuelta atrás del UAT es: la limpieza de cada E2E (que conserva `OR-000001`), la consulta de arriba en cero, un rol por usuario y los dos comandos. Se ensayó así (fase 5c: lee, escribe e integridad sin problemas).

**Pares de vuelta atrás desde el 16/11/2026:** `00029-kay` + `dpl_CRXZ…` (macroiteración V1.4), ensayado sobre las 35 migraciones. Al cierre del despliegue los tres controles de la consulta de arriba daban 0. `00027-sas` y anteriores no se probaron sobre las 35 migraciones.

## 8. Iteración de UX de Recepción: procedimiento (16/11/2026)

**Resultado del 16/11/2026: publicado y validado.** Backend `00033-fah` (`677dbb1`), frontend `dpl_Agpv37uP5wG8uXM3rsUaHQLLbpxB`, São Paulo con 37 migraciones, desde las 18:54 UTC. Respaldos: antes `uat/20261116T184846Z`, después `uat/20261116T220226Z` con ensayo en la nube correcto. E2E UX 47 de 47, V1.4 67 de 67 e integral 68 de 68, cada uno con su limpieza selectiva. Detalle en [`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md), sección B. Desde las 22:54 UTC el tráfico está en `00036-jis`: la misma imagen y configuración, con mínimo 0 (sección 9).

**Lección:** la limpieza selectiva borra toda fila nueva desde su línea de base y solo aborta si aparece una Orden o un cliente que no son del E2E, o si cambia una fila previa; una acción manual sobre una Orden conservada que solo agrega filas (por ejemplo, un intento de WhatsApp) se borra con el E2E. Mientras corren los E2E no se opera en la pantalla del UAT.

Publica `mvp-v2` con la iteración de UX de Recepción (DEC-UX-01 a 14) sobre el par vigente `00031-ror` + `dpl_7Zo4…`. Igual que la sección 7, con estas diferencias:

- **Migraciones (2, en orden):** `20261116000100_recargos_medio_pago` (recargo por medio de pago, Transferencia 2 %, copia en el pago, entidad de auditoría `MEDIO_PAGO`) y `20261116000200_recargo_detalles_devoluciones` (reparto del recargo en el pago, recargo devuelto con su tope, marca de observaciones unificadas en la recepción). Aditivas: columnas con valor por defecto, sin tablas nuevas (69 tablas y 8 vistas). El `db push --dry-run` tiene que listar **solo esas dos**; después, 37.
- **Configuración:** ninguna variable nueva. La plantilla de `00031-ror` sirve tal cual; DC12 sigue inactiva (sin `RMA_TIPO_EQUIPO_CAMPO`).
- **E2E posteriores, cada uno con su línea de base y su limpieza (7.7):** [`probar_ux_recepcion.py`](../supabase/scripts/validacion_uat/probar_ux_recepcion.py), `probar_macro_v14.py` y `probar_macro_integral.py`. El primero cambia el recargo de Transferencia a 3 % durante la prueba y lo vuelve a 2 % al terminar, también si falla; si no quedara en 2 %, la limpieza aborta porque `medio_pago` es maestra.
- **Ensayo local:** [`ensayar_despliegue_ux.py`](../supabase/scripts/validacion_uat/ensayar_despliegue_ux.py), 48 de 48: base con las 35 migraciones y una Orden previa con foto; el backend anterior (`9176921`) sigue funcionando con las 37 (E2E V1.4 con su limpieza); el backend nuevo pasa los tres E2E con su limpieza; y el anterior lee las Órdenes que crea la versión nueva.

**Vuelta atrás:** `00031-ror` + `dpl_7Zo4UDKAcsUBnHfPf63L2QtU3d3e`, sin tocar el esquema (ensayado sobre las 37 migraciones). La versión anterior ignora los recargos, su reparto y el recargo devuelto: sus pantallas muestran los importes base. Con una Orden ingresada con el texto único (sin estado físico aparte), la versión anterior pide registrar el estado físico antes de generar el comprobante o confirmar la recepción: se completa desde la corrección del ingreso. Sin datos reales, la limpieza de cada E2E deja la base como antes.


## 9. Escalado y costo del backend del UAT (desde el 16/11/2026)

**Regla: el UAT escala a cero.** Ninguna instancia queda encendida sin uso; la primera solicitud después de un rato sin uso paga un arranque en frío: el 16/11/2026, `/health` respondió en 6,8 s con la instancia apagada y en 0,12 s después.

### 9.1 Cómo se cobra y por qué se cambió

- **Facturación por solicitud** (CPU solo durante las solicitudes). Una instancia mínima se cobra todo el día a la tarifa de inactividad, aunque no reciba solicitudes.
- **Mínimo de servicio y mínimo de revisión no son lo mismo:**
  - el **de servicio** (`gcloud run services update --min`) no crea revisión y se reparte entre las revisiones que reciben tráfico;
  - el **de revisión** (`--min-instances`, anotación `autoscaling.knative.dev/minScale`) es inmutable: cambiarlo crea una revisión nueva. Lo hereda cada revisión nueva desde la plantilla.
- **Una etiqueta mantiene el mínimo de su revisión aunque no reciba tráfico.** Hasta el 16/11/2026 todas las revisiones tenían mínimo 1 y quedaban seis referenciadas (la pública y cinco etiquetas): seis instancias inactivas todo el día, hasta 144 instancia-hora diarias; se midieron entre 96 y 104 en los días de los despliegues, porque las etiquetas se fueron sumando. La auditoría de costos de ese día lo identificó como el gasto principal del UAT.

### 9.2 Cambio aplicado el 16/11/2026

| Hora (UTC) | Acción | Revisión nueva |
|---|---|---|
| 22:44 | `update-traffic --remove-tags auth,sp-d226fd2,it1-14108ef,v14-5c6137e,mi-9176921,ux-677dbb1` | No |
| 22:45 | `services update --min=0` (mínimo de servicio) | No |
| 22:52 | Medición: las cinco revisiones viejas en 0 instancias; `00033-fah` seguía con 1 por su mínimo de revisión | — |
| 22:53 | `services update --min-instances=0 --no-traffic --tag min0-677dbb1` → `00036-jis`, 0 % | Sí, indispensable |
| 22:54 | `update-traffic --to-revisions rt-rma-uat-api-00036-jis=100` y `--remove-tags min0-677dbb1` | No |

**Por qué la revisión nueva no puso en riesgo la versión publicada:**

- la plantilla apuntaba a la imagen por digest (`sha256:dcc2f58d…`) y al secreto con la versión fijada;
- el tráfico estaba fijado a `00033-fah` por nombre, y la revisión se creó con `--no-traffic`;
- comparada con `00033-fah`: la misma imagen, las mismas 14 variables, recursos, cuenta de servicio, concurrencia y etiqueta `commit=677dbb1`. Solo cambia el mínimo;
- por su etiqueta respondió igual que la URL pública antes de recibir tráfico: `/health` 200; 401 sin token y con token inválido; `/docs`, `/redoc` y `/openapi.json` 404; CORS solo del frontend.

**Configuración efectiva después:**

- servicio sin mínimo (0) y máximo 20;
- plantilla y `00036-jis` sin mínimo (0) y máximo 1;
- tráfico 100 % en `00036-jis`, sin etiquetas;
- 22 revisiones: no se borró ninguna revisión ni imagen.

Las demás revisiones conservan su mínimo 1 (inmutable), pero sin tráfico ni etiqueta no levantan instancias.

**Medido (Cloud Monitoring, `instance_count` por revisión):**

- las cinco revisiones que tenían etiqueta quedaron en 0 desde las 22:46;
- `00033-fah` quedó en 0 desde las 22:56, al perder el tráfico;
- `00036-jis` apagó su última instancia a las 23:11, unos 15 minutos después de la última solicitud.

Después el servicio quedó sin instancias hasta la solicitud siguiente. `verificar_escalado_uat.py --esperada rt-rma-uat-api-00036-jis`: OK.

**Ahorro estimado** (precios de lista sin verificar, una instancia inactiva de 1 vCPU y 512 MiB a unos USD 0,30 a 0,45 por día; no es un dato de facturación, porque no hay exportación de facturación):

- frente a las seis instancias inactivas: unos USD 1,8 a 2,7 por día (USD 54 a 81 por mes);
- frente a una sola revisión con mínimo 1: unos USD 0,30 a 0,45 por día (USD 9 a 14 por mes).

El costo real se ve en la consola de Facturación.

**Vuelta atrás del cambio:** `update-traffic --to-revisions rt-rma-uat-api-00033-fah=100`. Vuelve a dejar una instancia inactiva.

### 9.3 En cada publicación

1. **Mínimo 0.** La revisión nueva hereda mínimo 0 de la plantilla; no pasar `--min-instances` mayor que 0 ni `--min` al servicio.
2. **Etiqueta solo temporal:** se crea con `--no-traffic --tag <etiqueta temporal>` para probar la revisión y se quita con `--remove-tags` al terminar las pruebas posteriores (sección 3, paso 4).
3. **Vuelta atrás por nombre:** las revisiones anteriores quedan sin etiqueta y sin instancias.
   - Volver a una de mínimo 1 (`00033-fah` y anteriores) vuelve a dejar una instancia inactiva mientras tenga el tráfico.
   - Si la vuelta atrás va a durar, conviene una copia con mínimo 0: `services update --min-instances=0 --no-traffic --tag <etiqueta temporal> --image <digest de esa revisión>`. Ojo: la copia toma las variables de la plantilla, que son las de la última revisión; antes de pasarle el tráfico, compararla con la revisión original (`gcloud run revisions describe`), igual que en la sección 9.2, y ajustar con `--update-env-vars` o `--update-secrets` si difieren.
4. **Control automático, al final de cada publicación:**
   - correr `python supabase/scripts/validacion_uat/verificar_escalado_uat.py --esperada <revisión publicada>` (solo lectura);
   - falla si hay mínimo de servicio o de plantilla, si el tráfico no está 100 % en la revisión esperada, si queda alguna etiqueta (salvo `--permitir-etiquetas` durante las pruebas) o si una revisión referenciada tiene mínimo;
   - el resultado se anota en el registro del despliegue.
5. **Comprobación con métricas** (opcional, tarda): en Cloud Monitoring, `run.googleapis.com/container/instance_count` por `revision_name`. Unos 15 minutos después de la última solicitud tiene que quedar en 0.

## 10. Bloque C: copias de orígenes externos en PostgreSQL (preparado el 17/11/2026, ejecutado el 18/11/2026)

**`/sync` sin clave de idempotencia.** La sincronización ya no usa `Idempotency-Key`: con clave correría en una sola transacción. Repetirla es inocuo y la reserva impide dos a la vez.

**Qué se publica.** El catálogo de Ventas pasa del JSON efímero del contenedor a la base, con la reserva de sincronización entre instancias y el propietario de cada sincronización ([`persistencia-catalogos.md`](persistencia-catalogos.md)). Tiene dos migraciones aditivas, `20261117000100_copias_origen_externo` y `20261117000200_propietario_sincronizacion`, y ninguna variable nueva obligatoria: `RMA_SINCRONIZACION_RESERVA_S` vale 600 por defecto. No cambian la API ni el frontend publicado.

**Requisitos (con autorización):**

- `feat/persistencia-catalogos` integrada en `mvp-v2` con el CI en verde;
- sesiones de `gcloud` y de Supabase;
- la contraseña de Administración, que ingresa el usuario.

**Procedimiento:**

1. **Preflight, de solo lectura:**
   - `verificar_escalado_uat.py --esperada rt-rma-uat-api-00036-jis` OK;
   - São Paulo con 37 migraciones;
   - `npx -y supabase@3.1.0 db push --remote=pcdnmhzwhzymznojndrn --dry-run` lista **solo** las dos migraciones nuevas.
2. **Respaldo previo:** `gcloud run jobs execute rt-rma-respaldo-db --region southamerica-east1 --project rosariotecno-460217 --wait` (desde PowerShell) y verificación de la copia ([`RESPALDOS.md`](RESPALDOS.md)).
3. **Migraciones:** `db push --remote=… --yes`. Después tiene que haber:
   - 39 migraciones y 71 tablas;
   - `rma.catalogo_producto` vacía;
   - `rma_backend` sin `DELETE` en las dos tablas nuevas;
   - `select * from rma.verificar_integridad()` vacío.

   - **Subir las dos migraciones a la carpeta del ensayo de restauración en la nube** ([`RESPALDOS.md`](RESPALDOS.md)): `gcloud storage cp supabase/migrations/20261117000100_copias_origen_externo.sql supabase/migrations/20261117000200_propietario_sincronizacion.sql gs://rt-rma-uat-respaldos/_herramientas/migraciones/`. Después la carpeta tiene 39 archivos; comparar sus MD5 con los del repositorio. Sin esto, el ensayo del paso 8 aborta («Las migraciones del destino no son las del respaldo»).

   **La revisión publicada sigue funcionando sobre las 39:** no usa las tablas nuevas, y está ensayado con `ensayar_persistencia_catalogo.py`, paso 5.
4. **Backend sin tráfico:**
   - exportación limpia del commit integrado;
   - `gcloud run deploy … --no-traffic --tag c-<sha corto>`, que hereda mínimo 0 (sección 9);
   - por la etiqueta: `/health` 200, 401 sin token, `/docs` 404 y CORS solo del frontend.
5. **Tráfico:** `update-traffic --to-revisions <nueva>=100`, `--remove-tags c-<sha corto>` y `verificar_escalado_uat.py --esperada <nueva>` OK.
6. **Primera sincronización y prueba de escalado a cero:**
   1. `probar_persistencia_catalogo.py --fase sincronizar --estado $env:TEMP\catalogo-c8.json`. Pide la contraseña de Administración. Tiene que dar EXITOSA, con las cantidades del catálogo `IPHONE USADOS`.
   2. Esperar a que `run.googleapis.com/container/instance_count` de la revisión nueva llegue a 0, unos 15 minutos sin solicitudes (sección 9).
   3. `probar_persistencia_catalogo.py --fase comprobar --estado $env:TEMP\catalogo-c8.json`. El pedido provoca el arranque en frío y tiene que dar **RESULTADO: OK**: la misma última exitosa y las mismas cantidades.
7. **E2E de la iteración vigente,** cada uno con su línea de base y su limpieza (sección 8). **No sincronizar el catálogo mientras corren:** `catalogo_producto` y `sincronizacion_origen` son maestras, y una sincronización entre la línea de base y la limpieza hace abortar `06_limpiar_e2e.sql`, sin cambiar nada.
8. **Respaldo posterior,** con el ensayo de restauración en la nube. Tiene que informar 39 migraciones y 71 tablas. `restaurar.sh` carga las tablas nuevas en modo `replica`.

**Vuelta atrás:** `update-traffic --to-revisions rt-rma-uat-api-00036-jis=100`.

- Las migraciones quedan: son aditivas y la revisión anterior las ignora.
- La revisión anterior vuelve a su copia JSON efímera.
- La copia en la base queda guardada para cuando se vuelva a publicar.
- No se borra ninguna tabla.

### 10.1 Resultado de C8 (18/11/2026): aprobado

Commit desplegado `fd434ef` (`mvp-v2`, CI en verde: `seguridad`, `frontend`, `funcional`, `backend` y `postgres`). Vercel sin cambios: no hubo despliegue de frontend.

| Paso | Resultado |
|---|---|
| 1. Preflight | `00036-jis` con el 100 % y mínimo 0, `verificar_escalado_uat.py` OK; 37 migraciones y 69 tablas; el `--dry-run` listó solo `20261117000100` y `20261117000200`; el diff de la aplicación contra lo publicado son solo los 18 archivos del bloque C |
| 2. Respaldo previo | `rt-rma-respaldo-db-zs5r5`, `uat/20261118T034246Z`: 37 migraciones, 69 tablas, 4 cuentas; `SHA256SUMS` correcto |
| 3. Migraciones | 39 migraciones y 71 tablas; `verificar_integridad()` vacío; `catalogo_producto` vacía; `rma_backend` sin `DELETE` ni cambio de `finalizada_en`; `anon` y `authenticated` sin uso del esquema. Las dos migraciones subidas a `_herramientas/migraciones/` (39, MD5 iguales al repositorio). `00036-jis` siguió sana sobre las 39 |
| 4. Backend sin tráfico | Revisión `rt-rma-uat-api-00039-sen`, etiqueta `c-fd434ef`: la misma configuración que `00036-jis` salvo la imagen. `/health` 200; 401 sin token y con un token inválido; `/docs`, `/openapi.json` y `/redoc` 404; CORS solo del frontend |
| 5. Tráfico | 100 % en `00039-sen` a las 03:52:59 UTC; etiqueta quitada; `verificar_escalado_uat.py` OK (23 revisiones, mínimo 0) |
| 6. Persistencia | Sincronización `SINC-b535ab2598aa` EXITOSA a las 13:38:33 UTC, desde el catálogo de Ventas vigente (DEC-MI-16): 3814 filas leídas, 1489 productos `IPHONE USADOS` vigentes, 1487 elegibles; sin secreto guardado. Revisión en 0 instancias desde las 13:55 UTC (Cloud Monitoring); `comprobar` después del arranque en frío: **RESULTADO: OK** (la misma última exitosa y las mismas cantidades). La sincronización fallida quedó cubierta por los tests automatizados y el ensayo local 26 de 26 (decisión del usuario) |
| 7. E2E | UX 47 de 47, V1.4 67 de 67 e integral 68 de 68, cada uno con su línea de base y limpieza selectiva (ensayo y aplicación); sin sincronizar durante los E2E. Después de cada limpieza: las 6 Órdenes previas (`OR-000001` a `OR-000006`), BAT-IP14 en 9/0, copia de 1489 productos con 1 intento e integridad sin problemas |
| 8. Respaldo posterior y ensayo | `rt-rma-respaldo-db-zd25s`, `uat/20261118T221558Z`: 39 migraciones, 71 tablas, 6 Órdenes, 1489 productos, 4 cuentas; `SHA256SUMS` correcto en el Job y en local. Ensayo en la nube `rt-rma-respaldo-db-8c7hq`: ENSAYO_RESTAURACION_OK (71 tablas con sus conteos, integridad, secuencias y 4 cuentas) |

**Incidente en el E2E integral (resuelto).** La primera corrida dio 60 de 65: ese día se había configurado a mano, desde la interfaz del UAT, el insumo `INS-001` (BAT-IP14) con control por lote, y el escenario 4 (recepción de compras sin lote) y la comprobación del escenario 5 fallaron por esa precondición. Se limpió la corrida con `06_limpiar_e2e.sql` (ensayo y aplicación), se volvió BAT-IP14 a `SIN_LOTE` (sin lotes ni movimientos con lote; con su registro en `cambio_configuracion`, de `LOTE` a `SIN_LOTE`, a nombre de `ADMIN-001`, la cuenta del cambio original), se tomó una línea de base nueva y la repetición dio 68 de 68. **Antes de un E2E integral, BAT-IP14 tiene que estar `SIN_LOTE`:** el script lo comprueba recién en el escenario 5.

## 11. Reparación RT, etapa 1 (preparado el 19/11/2026, sin ejecutar)

Publica la pantalla Reparación RT con la copia de los Productos de Gestión RT en reparación ([`reparacion-rt-discovery.md`](reparacion-rt-discovery.md), sección 10) sobre el par vigente `00039-sen` (`fd434ef`) + `dpl_Agpv37uP5wG8uXM3rsUaHQLLbpxB`. Es como la sección 10, con frontend (secciones 7.5 y 7.6) y estas diferencias.

**Requisitos (con autorización):**

- `feat/reparacion-rt-etapa1` integrada en `mvp-v2` con el CI en verde;
- **B3, la planilla de prueba** (la crea el usuario): una planilla nueva con **dos hojas**, `Producto` (importar `producto.csv`) y `TipoProducto` (importar `tipo_producto.csv`), los dos de [`generar_productos_rt_ficticios.py`](../supabase/scripts/validacion_uat/generar_productos_rt_ficticios.py), compartida como **Lector** con `rt-rma-uat-api@rosariotecno-460217.iam.gserviceaccount.com`. Se necesitan su ID y el GID de la hoja `Producto`. Los tipos se leen de su hoja ficticia (`RMA_PRODUCTOS_RT_TIPOS_*`), no del catálogo real: los productos de prueba no se mezclan con el catálogo de Ventas. **Nunca la planilla real** (`1uzGqHgmtynZW8RakCJEB_DuGNy2QQMl8ByNkIpxzPE0`): el UAT es solo de datos ficticios;
- sesiones de `gcloud`, Supabase y Vercel, y la contraseña de Administración, que ingresa el usuario.

**Procedimiento:**

1. **Preflight, de solo lectura:** `verificar_escalado_uat.py --esperada rt-rma-uat-api-00039-sen` OK; São Paulo con 39 migraciones y 71 tablas; `db push --dry-run` lista **solo** `20261119000100_productos_rt`.
2. **Respaldo previo** y verificación de la copia ([`RESPALDOS.md`](RESPALDOS.md)).
3. **Migración:** `db push --yes`. Después: 40 migraciones y 72 tablas; `rma.producto_rt` vacía; `rma_backend` sin `DELETE` sobre ella; `verificar_integridad()` vacío; la restricción `sincronizacion_origen_copia` admite `PRODUCTOS_RT`. Subir la migración a `_herramientas/migraciones/` (40 archivos, MD5 iguales al repositorio). `00039-sen` sigue funcionando sobre las 40 (ensayado con [`ensayar_reparacion_rt.py`](../supabase/scripts/validacion_uat/ensayar_reparacion_rt.py)).
4. **Backend sin tráfico,** desde una exportación limpia del commit integrado, con las variables nuevas, sin secretos:
   - `RMA_PRODUCTOS_RT_ORIGEN=google_sheets`;
   - `RMA_PRODUCTOS_RT_PLANILLA=<ID de la planilla de prueba>` y `RMA_PRODUCTOS_RT_GID=<GID de la hoja Producto>`;
   - `RMA_PRODUCTOS_RT_TIPOS_PLANILLA=<el mismo ID>` y `RMA_PRODUCTOS_RT_TIPOS_HOJA=TipoProducto`. **Antes de seguir, comparar el ID con el de la planilla real: tienen que ser distintos.**

   Por la etiqueta: `/health` 200; 401 en `/api/rt-products` sin token; `/docs` 404; CORS solo del frontend.
5. **Frontend sin publicar** (7.5): el bundle con la sección Reparación RT.
6. **Publicación coordinada** (7.6): tráfico a la revisión nueva y `vercel promote`; quitar la etiqueta y `verificar_escalado_uat.py --esperada <nueva>` OK.
7. **E2E de Reparación RT** contra la planilla de prueba: [`probar_reparacion_rt.py`](../supabase/scripts/validacion_uat/probar_reparacion_rt.py) `--fase sincronizar` (23 comprobaciones; si los contadores no coinciden, el origen no es la planilla de prueba y se detiene); esperar 0 instancias; `--fase comprobar`.
8. **E2E de la iteración vigente** (UX, V1.4 e integral), cada uno con su línea de base y su limpieza, **sin sincronizar** mientras corren: `producto_rt` es maestra. Antes del integral, BAT-IP14 en `SIN_LOTE` (sección 10.1).
9. **Pasada en el navegador** con las cuentas de Recepción, Coordinación, Técnico (sin la sección) y Administración, también a 390 px.
10. **Respaldo posterior** y ensayo de restauración en la nube: 40 migraciones y 72 tablas.

**Vuelta atrás:** `update-traffic --to-revisions rt-rma-uat-api-00039-sen=100` y `vercel promote dpl_Agpv37uP5wG8uXM3rsUaHQLLbpxB`. La migración queda: es aditiva y el backend anterior no usa `producto_rt` (ensayado). La copia queda guardada para la próxima publicación; no se borra ninguna tabla.

## 12. Publicación conjunta: Reparación RT etapa 1 + Configuración v2 (preparado el 19/11/2026, ejecutado el 20/11/2026)

Publica en un solo paso la sección 11 (Reparación RT) y Configuración v2 ([`configuracion-discovery.md`](configuracion-discovery.md), sección 12) sobre el par vigente `00039-sen` (`fd434ef`) + `dpl_Agpv37uP5wG8uXM3rsUaHQLLbpxB`. Es la sección 11 con estas diferencias.

**Requisitos (con autorización):**

- `feat/configuracion-v2` (que contiene `feat/reparacion-rt-etapa1`) integrada en `mvp-v2` con el CI en verde;
- los de la sección 11 (B3, planilla de prueba, y las sesiones que ingresa el usuario).

**Procedimiento (cambios respecto de la sección 11):**

1. **Preflight, de solo lectura:** como en 11.1, pero `db push --dry-run` lista **tres** migraciones: `20261119000100_productos_rt`, `20261120000100_codigos_automaticos` y `20261120000200_permisos_operativos`. Además, correr [`precheck_configuracion_v2.sql`](../supabase/scripts/validacion_uat/precheck_configuracion_v2.sql) (solo lectura) y revisar:
   - bloque 1 vacío: si hay códigos que solo difieren en mayúsculas, **detenerse** (la migración también se detendría) y decidir con el usuario qué código queda;
   - bloque 2: tipos con plazo genérico distinto del plazo con check-in o con política RMA; se conservan tal cual (DF-1, DF-2);
   - bloques 3 y 4: si `COMPRAS_GESTIONAR` tiene fila, sus roles se copian a los cinco permisos nuevos (DF-4); si un rol queda con acciones de Compras y sin la consulta, se corrige desde Permisos después.
2. **Respaldo previo** (igual).
3. **Migraciones:** `db push --yes` aplica las tres. **Desde aquí hasta el paso 6, no cambiar nada en Configuración > Permisos:** la copia de `COMPRAS_GESTIONAR` ya se hizo y un cambio con la versión anterior no llegaría a los permisos nuevos. Después: 42 migraciones y 72 tablas (Configuración v2 no agrega tablas); `rma.siguiente_codigo` ejecutable solo por `rma_backend`; nueve secuencias `rma.codigo_*_seq`; triggers `*_codigo_fijo`; `verificar_integridad()` vacío. Subir las tres a `_herramientas/migraciones/` (42 archivos, MD5 iguales al repositorio). `00039-sen` sigue funcionando sobre las 42 (ensayado: [`ensayar_reparacion_rt.py`](../supabase/scripts/validacion_uat/ensayar_reparacion_rt.py) y [`ensayar_configuracion_v2.py`](../supabase/scripts/validacion_uat/ensayar_configuracion_v2.py), 24/24).
4. **Backend sin tráfico:** igual que 11.4 (sin variables nuevas para Configuración v2). Por la etiqueta, además: `GET /api/admin/permissions` sin token 401.
5. a 7. Como en la sección 11.
8. **E2E de la iteración vigente** (UX, V1.4 e integral) con su línea de base y su limpieza: corren sin cambios (aceptan códigos informados; `probar_macro_integral.py` ya acepta el catálogo de permisos nuevo). Las secuencias nuevas entran en la línea de base y la limpieza las restaura.
9. **Pasada en el navegador:** además de la sección 11, Configuración por subsección con Administración; delegar `INSUMO_GESTIONAR` a Recepción y comprobar que ve solo Insumos y da altas sin código ni precio; volver a dejarlo como estaba; plantillas: solo dos; tipos: solo plazos con y sin check-in; a 390 px.
10. **Respaldo posterior** y ensayo de restauración: 42 migraciones y 72 tablas.

**Vuelta atrás:** la de la sección 11 (backend `00039-sen` y frontend `dpl_Agpv37…`). Las tres migraciones quedan: son aditivas y el backend anterior funciona sobre ellas (ensayado, incluso con altas de las dos versiones intercaladas). Matices:

- lo que se cambie en Compras con los permisos nuevos **no** se refleja en la fila de `COMPRAS_GESTIONAR`: al volver atrás rige esa fila (o su predeterminado). Revisar Permisos después de volver;
- los permisos de catálogos delegados con la versión nueva no existen en la anterior: vuelven a ser solo de Administración;
- los códigos generados mientras tanto quedan; la versión anterior los lista y sigue dando altas con su `max()+1`, y la nueva saltea lo que la anterior creó.

### 12.1 Resultado (20/11/2026): aprobado

Commit desplegado `0b63047` (`mvp-v2` por avance rápido desde `fd434ef`, CI en verde: `seguridad`, `backend`, `postgres`, `frontend` y `funcional`). Funcional de `rt-rma-app` `7fb75cd` (DEC-CFG-01 a 08).

**Cambio de origen de Reparación RT (autorizado por el usuario el 20/11/2026).** En lugar de la planilla de prueba de la sección 11 (B3), el origen es una **copia de la tabla Producto real** (Spreadsheet `1p_oX…`, GID 0, armada con IMPORTRANGE; el ID completo está solo en `RMA_PRODUCTOS_RT_PLANILLA` de la revisión), autorizada solo para la consulta de Reparación RT. Consecuencias:

- la revisión lleva solo `RMA_PRODUCTOS_RT_ORIGEN=google_sheets`, `RMA_PRODUCTOS_RT_PLANILLA` y `RMA_PRODUCTOS_RT_GID=0`; **sin** `RMA_PRODUCTOS_RT_TIPOS_*`: los TipoProducto salen del catálogo real (`RMA_CATALOGO_SHEETS_PLANILLA`, `raw_TipoProducto`), que es el que corresponde a productos reales;
- se siguen leyendo **solo las 13 columnas permitidas** (un rango por columna; `producto_passcode`, precios, personas y texto libre nunca salen de Google);
- `rma.producto_rt`, los respaldos, la línea de base del E2E (`rma_linea_base_e2e`, sin permisos para los roles de la API y eliminada al limpiar) y los registros que la contengan son **datos operativos reales**;
- `producto_rt` es maestra en `01_reiniciar.sql` y `06_limpiar_e2e.sql`: nunca se borra, y si cambia entre la línea de base y la limpieza, la limpieza aborta sin cambios. No sincronizar durante los E2E;
- el E2E de Reparación RT corre con `probar_reparacion_rt.py --datos reales`: coherencia sin resultados fijos, sin IMEI completos en la salida ni en el estado guardado; la búsqueda por IMEI usa los últimos 4 dígitos;
- la planilla de prueba ficticia (`generar_productos_rt_ficticios.py`) queda para local y CI.

| Paso | Resultado |
|---|---|
| 1. Preflight | `00039-sen` con el 100 % y mínimo 0; 39 migraciones y 71 tablas; `precheck_configuracion_v2.sql` sin códigos en conflicto ni filas en `rma.permiso`; el `--dry-run` listó solo las tres migraciones |
| 2. Respaldo previo | `rt-rma-respaldo-db-rh7t4`, `uat/20261120T032422Z`: 39 migraciones, 71 tablas, 6 Órdenes; `SHA256SUMS` correcto en local |
| 3. Migraciones | `db push --yes`, enseguida del respaldo previo (03:24 UTC): 42 migraciones y 72 tablas; `verificar_integridad()` vacío; nueve `codigo_*_seq` (`tr` 3, `ins` 10, `prv` 1, el resto sin usar); seis triggers `*_codigo_fijo`; `rma.siguiente_codigo` solo para `rma_backend` (y `rma_api`, miembro); `rma.permiso` vacía (rigen los predeterminados); códigos históricos sin cambios (`TR-001` a `TR-003`, `TR-OTROS`, `BAT-IP14`, `FAC-010`, `CANC-OTRO`, `INT-OTRO`, `PRV-0001`). Las tres en `_herramientas/migraciones/` (42, MD5 iguales al repositorio) |
| 4. Backend sin tráfico | Revisión `rt-rma-uat-api-00042-suw`, etiqueta `candidata`, etiqueta de commit `0b6304786fe6…`: `/health` 200; `/api/me` y `/api/rt-products` 401 sin token; `/docs` y `/openapi.json` 404; CORS solo para `rt-rma-uat.vercel.app` |
| 5. Frontend sin publicar | `dpl_5deKVVEvDFx1Ez5qG819BDYYTMgK` (`--prod --skip-domain`): São Paulo, URL pública de la API, solo `sb_publishable_` (`sb_secret_` y `service_role` aparecen solo en la guarda que las rechaza) |
| 6. Publicación coordinada | 100 % en `00042-suw` a las 03:37:47 UTC y `vercel promote` a las 03:37:55 UTC (corte de 8 s); etiqueta quitada; `verificar_escalado_uat.py --esperada rt-rma-uat-api-00042-suw` OK (24 revisiones, mínimo 0) |
| 7. Reparación RT | Sincronización `SINC-bc9607e430df` EXITOSA (11:29 UTC): 11285 filas leídas, **104 en Reparacion** (RMA 94, Fisherton 6, Centro 4), 0 descartadas, 0 duplicadas, 0 IMEI repetidos; avisos: 3 `IMEI_INVALIDO` y 2 `TIPO_ELIMINADO`. E2E `--datos reales` 26 de 26; después del escalado a cero (0 instancias por Cloud Monitoring a las 11:48 UTC), `comprobar` 1 de 1 |
| 8. E2E con línea de base | Configuración v2 128 de 128, UX 47 de 47, V1.4 67 de 67 e integral 68 de 68, cada uno con `05` → E2E → `06` en ensayo y aplicado → `03`. Después de cada limpieza: las 6 Órdenes previas, ningún esquema auxiliar y los mismos conteos (salvo los catálogos «Ficticio E2E» inactivos que conserva el E2E de Configuración v2). Sin sincronizar durante los E2E |
| 9. Estado final | `verificar_integridad()` vacío; 42 migraciones, 72 tablas; `OR-000001` a `OR-000006`; inventario conciliado; 4 usuarios vinculados; `producto_rt` con los mismos 104 productos (misma huella de IDs que después de la sincronización, sin cambios desde las 11:29 UTC) y un solo intento de sincronización |
| 10. Respaldo posterior y ensayo | `rt-rma-respaldo-db-58bxb`, `uat/20261120T124216Z`: 42 migraciones, 72 tablas, 6 Órdenes, 104 productos RT, 4 cuentas; `SHA256SUMS` correcto en local. Ensayo en la nube `rt-rma-respaldo-db-dr8ln`: ENSAYO_RESTAURACION_OK (72 tablas con sus conteos e integridad, secuencias iguales al manifiesto, 4 cuentas) |

**Incidente en el E2E de Configuración v2 (resuelto, solo del script).** La primera corrida dio 120 de 124: `GET /api/work/inbox` respondió 422 con las cuatro cuentas porque el E2E no enviaba `usuario_id`, parámetro obligatorio desde la creación de la ruta (`3e718ff`) y que el frontend siempre envía (`api/trabajo.ts`). El ensayo local no lo detectó porque sin sesión se saltea la matriz. Corrección en `6bd3cc8` (también agrega `/api/work/workshop`, con el mismo contrato y permiso que exige `test_matriz_permisos.py`); comprobada en local (422 sin el parámetro, 200 con él, con las cuatro cuentas). La corrida se limpió con `06` (ensayo: solo 37 filas de `cambio_configuracion`; aplicada sin errores) y la repetición dio 128 de 128. Sin cambios en el backend, el frontend ni la base.

**Catálogos «Ficticio E2E» que quedan, todos inactivos** (los catálogos no admiten borrado y los códigos no se reutilizan): tres corridas de Configuración v2 (`5F5920`, `340DEC` y `B60BE7`) dejaron `TR-004` a `TR-009`, `TR-E2E-*`, `CANC-001` a `CANC-003`, `INS-011` a `INS-013` y `PRV-0002` a `PRV-0004`. La de `340DEC` fue un primer lanzamiento del recorrido que se interrumpió después de su limpieza: sin Órdenes, acciones ni auditoría restantes.

**Vuelta atrás:** backend `update-traffic --to-revisions rt-rma-uat-api-00039-sen=100` y frontend `vercel promote dpl_Agpv37uP5wG8uXM3rsUaHQLLbpxB`, juntos (P1-17). Las tres migraciones quedan (aditivas); la copia de `producto_rt` queda guardada y la versión anterior no la usa.

## 13. UAT 1: ajustes funcionales, catálogo de reparaciones y catálogo maestro de modelos (preparado el 27 y 28/11/2026, sin ejecutar)

> **RC5 (29/11/2026): reemplaza la carga y la depuración por la inicialización limpia (sección 13.3).** UAT 1 empieza con cero Órdenes, cero Tipos sin Categoría y el catálogo aprobado (DEC-AJ-44 a 47, [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «RC5»).
>
> - Son 20 las migraciones pendientes (62 en total): las 17 de abajo, `20261130000100_depuracion_tipos_heredados`, `20261201000100_tipo_reparacion_con_categoria` y `20261201000200_compatibilidad_general_multimarca`.
> - Las tres últimas son aditivas y no agregan tablas (85): funciones, triggers, una vista y una columna.
> - El paso 8 es `inicializar-uat` en lugar de `cargar-base` y `depurar-tipos`.
> - Los E2E de la iteración se corren antes de inicializar.
>
> **Procedimiento final ordenado: sección 13.5.**
>
> **RC6 (29/11/2026): usuarios y contraseñas (VAL-37, sección 13.4).** Una migración más: son **21** pendientes (63 en total). `20261202000100_credenciales_usuario` es aditiva y no agrega tablas (85). Candidata `uat1-rc6`.

Publica sobre el par vigente `00042-suw` (`0b63047`) + `dpl_5deKVVEvDFx1Ez5qG819BDYYTMgK` la versión candidata `uat1-rc5`: etiqueta local de `rt-rma-mvp` (`feat/ajustes-funcionales-uat`) y de `rt-rma-app` (`spec/ajustes-funcionales`).

Las anteriores quedan como estaban:

- `uat1-rc4`: sin VAL-35, VAL-36 ni la inicialización;
- `uat1-rc3`: con la regresión VAL-34 (no se crea una Orden de Cliente Externo);
- `uat1-rc2`: sin VAL-30 a VAL-32;
- `uat1-rc1`: además, sin la herramienta de carga ni la estrategia de recuperación.

Contenido y estado: [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md). Es la sección 12 con estas diferencias.

**Requisitos (con autorización para cada uno):**

1. `git fetch` en los dos repositorios y repetir la revisión de integración. El último fetch es del 24/11/2026.
   - `rt-rma-mvp`: `origin/mvp-v2` es ancestro de la rama (0 commits detrás, `merge-tree` sin conflictos), así que la integración es un avance rápido.
   - `rt-rma-app`: la rama está 0 commits detrás de su `origin`.
2. Publicar `spec/ajustes-funcionales` de `rt-rma-app`, publicar `feat/ajustes-funcionales-uat` e integrarla en `mvp-v2` por avance rápido, con los cinco workflows en verde.
3. Para cargar el catálogo en el UAT: la ejecución administrativa aislada, ya implementada ([`catalogo-reparaciones.md`](catalogo-reparaciones.md), sección 13). Cada ejecución en el UAT (inventario y carga) se autoriza aparte. Sin la carga se despliega igual: las pantallas funcionan con los tipos actuales.

**Procedimiento (cambios respecto de la sección 12):**

1. **Preflight, de solo lectura:** 42 migraciones y 72 tablas. `db push --dry-run` lista **17**, en este orden:
   1. `20261123000100_checkin_en_entrega`
   2. `20261123000200_ingreso_trabajo_verificacion_imei`
   3. `20261123000300_comprobantes_empresa_terminos`
   4. `20261124000100_ajuste_comercial_reversion`
   5. `20261124000200_stock_minimo`
   6. `20261124000300_precio_por_modelo`
   7. `20261124000400_importacion_precios`
   8. `20261124000500_clasificacion_insumos`
   9. `20261124000600_requisitos_pieza`
   10. `20261124000700_trabajo_recepcion`
   11. `20261124000800_identificador_provisional`
   12. `20261124000900_orden_producto_rt`
   13. `20261124001000_catalogos_administrables`
   14. `20261125000100_autorizacion_trabajo_recepcion`
   15. `20261127000100_catalogo_reparaciones`
   16. `20261128000100_equivalencia_modelo`
   17. `20261129000100_checkin_observaciones` (VAL-30: la observación opcional del check-in)

   Además, el inventario [`01_inventario_tipos.sql`](../supabase/scripts/catalogo_uat/01_inventario_tipos.sql), que sirve con 42 migraciones.
2. **Respaldo previo** (igual).
3. **Migraciones:** `db push --yes` aplica las 17.
   - **Resultado esperado:** 59 migraciones y 85 tablas (13 nuevas; la 17 solo agrega una columna), con `verificar_integridad()` vacío.
   - `00042-suw` sigue leyendo y listando sobre las 59 (ensayado).
   - Subir las 17 a `_herramientas/migraciones/` (59 archivos, MD5 iguales al repositorio).
4. **Backend sin tráfico:** igual. Además, sin token: `GET /api/admin/repair-catalog` y `GET /api/admin/model-equivalences` responden 401.
5. a 7. Como en la sección 12. La primera sincronización de Ventas y de Productos RT, con autorización, propone las equivalencias de modelos. No sincronizar durante los E2E.
8. **RC5: inicialización limpia (sección 13.3)** en lugar de la carga del catálogo. Elimina las Órdenes y los Tipos heredados y carga el catálogo aprobado sin vínculos. Nunca entre la línea de base y la limpieza de un E2E.
9. **E2E de la iteración vigente** con su línea de base y su limpieza: Configuración v2, UX de Recepción (adaptado al alta sin trabajos), V1.4, integral y Reparación RT `--datos reales`.
   - **RC5:** usan TR-001 y TR-002, que la inicialización elimina. Se corren **antes** del paso 8 (ensayado).
   - El escenario 3 de Configuración v2 crea Tipos sueltos y ya no aplica (DEC-AJ-45).
   - Después de inicializar, la verificación es la de la herramienta y los escenarios del navegador.
   - `01_reiniciar.sql` y `06_limpiar_e2e.sql` ya clasifican las 13 tablas nuevas. La versión anterior de los scripts abortaría con «Tablas de rma sin clasificar».
   - Con el catálogo cargado, el escenario 1b de UX prueba la compatibilidad; sin catálogo, lo informa y no falla.
10. **Punto de recuperación** (antes de la pasada en el navegador), sección 13.2:
    - respaldo posterior y ensayo de restauración: 59 migraciones y 85 tablas;
    - la consulta de bloqueo en cero;
    - anotar la copia `uat/<marca>`.
11. **Pasada en el navegador:** los escenarios A a E de [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), sección 6, y la validación manual pendiente de los ajustes funcionales. Desde la primera Orden con un trabajo de Recepción, volver a `00042-suw` exige restaurar el punto de recuperación (sección 13.2).

**Ensayo local del 27/11/2026:** [`ensayar_despliegue_uat1.py`](../supabase/scripts/validacion_uat/ensayar_despliegue_uat1.py), **49 de 49**, sobre una base descartable con las 42 migraciones, las cargas y una Orden previa creada con `0b63047`:

- las 17 migraciones (16 en el ensayo del 27/11; repetido el 28/11 con las 17) se aplicaron, en orden, con el backend anterior en marcha. La Orden previa no cambió y el backend anterior siguió listándola y leyéndola;
- carga del catálogo: vista previa (15, 18 y 379, sin errores y sin escribir), aplicación y repetición sin cambios, sin precios ni puntajes nuevos;
- E2E con línea de base, limpieza en ensayo y aplicada, y comparación: UX 47 de 47, V1.4 60 de 60 e integral 63 de 63. Cada tabla y secuencia quedó como antes, con la Orden previa y el inventario conciliado;
- vuelta atrás: ver abajo.

### 13.1 Incompatibilidad de `00042-suw` con los trabajos de Recepción (VAL-15)

**Qué pasa.** Un trabajo agregado por Recepción en Cliente Externo queda autorizado al definirse, sin canal (`origen = 'TRABAJO_DE_RECEPCION'`, VAL-15, DEC-AJ-23, migración `20261125000100`). Toda Orden de Cliente Externo con un trabajo agregado en el ingreso queda así. `0b63047` exige un canal en dos lugares:

| Dónde | Efecto en `00042-suw` | ¿Se puede corregir el dato? |
|---|---|---|
| La autorización (`rma.decision_cliente.canal` vacío) | No lee la Orden y, con una sola, **no lista ninguna** (500: el enum `CanalComunicacion` no admite el vacío) | No: cambiaría quién autorizó y cómo, y la base lo impide (`decision_cliente_canal_segun_origen`) |
| El comprobante de ingreso emitido (`rma.documento_emitido.contenido`, trabajos con canal vacío) | No lee la Orden ni sus finanzas (500 en `DocumentoEmitido`) | No: el documento emitido es inmutable |

**Diagnóstico ensayado** ([`ensayar_recuperacion_uat1.py`](../supabase/scripts/validacion_uat/ensayar_recuperacion_uat1.py), paso 4, en copias descartables):

- con el canal de las autorizaciones completado, `00042-suw` sigue sin leer exactamente las Órdenes cuyo comprobante guarda un trabajo sin canal;
- con las dos cosas completadas, lee todo: no hay una tercera incompatibilidad.

Completar esos datos solo sirvió para el diagnóstico. **No es una vía de recuperación:** altera autorizaciones y documentos emitidos.

**La consulta de bloqueo** (de solo lectura; también en [`04_posteriores_al_respaldo.sql`](../supabase/scripts/catalogo_uat/04_posteriores_al_respaldo.sql)) detecta exactamente las Órdenes que `00042-suw` no lee. En los ensayos dio 5 de 7 después del E2E de UX y 0 después de su limpieza:

```sql
select distinct o.codigo
  from rma.decision_cliente dc
  join rma.detalle_version dv on dv.id = dc.detalle_version_id
  join rma.detalle d on d.id = dv.detalle_id
  join rma.orden o on o.id = d.orden_id
 where dc.origen = 'TRABAJO_DE_RECEPCION';
```

**Nunca** se vuelve a `00042-suw` con esa consulta distinta de cero: dejaría Órdenes inaccesibles.

### 13.2 Estrategia de recuperación

**Por qué el respaldo previo al despliegue no sirve:** `restaurar.sh` solo restaura sobre una base con las mismas migraciones del manifiesto ([`RESPALDOS.md`](RESPALDOS.md), sección 3). El respaldo previo tiene 42 y el UAT desplegado, 59, y no hay migraciones hacia atrás. Restaurarlo exigiría un proyecto nuevo con 42 migraciones: es el caso «proyecto perdido», y queda como último recurso.

**Punto de recuperación:** el respaldo posterior al despliegue (paso 10 del procedimiento). Tiene 59 migraciones, el catálogo cargado y ninguna Orden de Recepción (después de la limpieza de los E2E). Se toma **antes** de la pasada en el navegador, con su ensayo de restauración en la nube.

| Situación | Recuperación |
|---|---|
| Solo Órdenes de los E2E (consulta de bloqueo en 0 después de `06_limpiar_e2e.sql`) | Vuelta atrás directa: `update-traffic --to-revisions rt-rma-uat-api-00042-suw=100` y `vercel promote dpl_5deKVVEvDFx1Ez5qG819BDYYTMgK`, juntos (P1-17). Las 17 migraciones quedan: son aditivas y `00042-suw` lee y lista con ellas, con el catálogo cargado (ensayado) |
| Un error de la versión nueva, con los datos sanos (cualquier momento) | **Corrección hacia adelante:** se corrige y se publica una revisión nueva. Es lo preferido: no se pierde nada. La versión nueva lee todas las Órdenes, incluidas las de Recepción (ensayado) |
| Datos dañados, o hay que volver a `00042-suw` con la consulta distinta de 0 | **Restauración completa del punto de recuperación** en el mismo proyecto, y después la vuelta atrás. Los pasos están abajo |
| Proyecto perdido | El recorrido de [`RESPALDOS.md`](RESPALDOS.md), sección 3 |

**Restauración del punto de recuperación** (cada paso con autorización):

1. **Antes de nada, lo que se perdería:** [`04_posteriores_al_respaldo.sql`](../supabase/scripts/catalogo_uat/04_posteriores_al_respaldo.sql), con el corte igual a la hora del manifiesto del punto de recuperación. Devuelve:
   - por tabla, las filas nuevas y las modificadas después del corte;
   - las tablas sin columna de tiempo, para comparar su total con el manifiesto;
   - las Órdenes, las fotos (sus claves) y los usuarios posteriores;
   - las Órdenes que bloquean la vuelta atrás.

   Guardar además una exportación JSON de esas Órdenes (`reinicio_uat/00_exportar.sql`) como registro.
2. **Respaldo del estado actual** (el Job), para no perder la evidencia aunque se restaure.
3. **Backend sin tráfico** durante la restauración, para que nadie escriba.
4. **`restaurar.sh` `rma`** con la copia del punto de recuperación: primero `ensayo` («ENSAYO OK») y después `aplicar`. Verifica los conteos de cada tabla contra el manifiesto y `verificar_integridad()`.
5. **Verificación posterior:**
   - la consulta de bloqueo en 0;
   - `verificar_integridad()` vacío;
   - 59 migraciones;
   - las Órdenes del punto de recuperación;
   - `02_preflight_carga.sql` con los conteos del manifiesto;
   - las secuencias de `rma` adelantadas, como mínimo, a los valores del respaldo del paso 2 (`setval`, con autorización), para no reutilizar códigos ya entregados.
6. **Vuelta atrás** (los dos comandos de arriba). Después, `00042-suw` lista y lee cada Orden y sus finanzas. Si se decide seguir con la versión nueva, esta también lee todo (ensayado).
7. **Fotos:** las claves posteriores del paso 1 quedan en el bucket sin Orden. Se borran por nombre, nunca por prefijo.

**Qué se pierde al restaurar** (todo lo posterior al punto de recuperación):

- Órdenes, clientes y equipos, con sus trabajos, versiones, autorizaciones, pagos, devoluciones, descuentos, documentos, firmas, comunicaciones, eventos, acciones y movimientos de inventario;
- cambios de configuración y del catálogo (precios, compatibilidades, Tipos), con su auditoría;
- equivalencias aprobadas o descartadas;
- sincronizaciones de Ventas y de Productos RT (se recuperan sincronizando otra vez);
- usuarios y roles creados después. Las cuentas de Auth no se tocan: una cuenta nueva queda sin su usuario RMA y hay que volver a crearlo;
- **los códigos:** `restaurar.sh` repone las secuencias del respaldo, así que un código entregado después del corte (una Orden, un comprobante) se volvería a asignar. Por eso el paso 5 adelanta las secuencias y el paso 1 guarda la exportación.

**Ensayo local de la estrategia** ([`ensayar_recuperacion_uat1.py`](../supabase/scripts/validacion_uat/ensayar_recuperacion_uat1.py)). Sobre bases descartables, con una copia completa como punto de recuperación; el respaldo y `restaurar.sh` reales ya están ensayados aparte:

1. despliegue y E2E con limpieza: consulta en 0;
2. punto de recuperación con 59 migraciones y solo la Orden previa;
3. uso posterior: la versión nueva lee todo y `00042-suw` no lista ninguna;
4. diagnóstico (13.1);
5. `04` informa cada tabla que cambió y las Órdenes posteriores y bloqueantes;
6. la restauración deja la base idéntica al punto de recuperación, con la consulta en 0 e integridad vacía, y las dos versiones leen todo.

Los controles de la sección 7.8 siguen valiendo.

### 13.3 Inicialización limpia de UAT 1 (DEC-AJ-44, RC5)

**Orden** (cada paso con su autorización; nunca datos de producción):

1. **Migrar el esquema:** pasos 1 a 3 del procedimiento, con las 20 migraciones (62). `00042-suw` sigue leyendo y listando (ensayado).
2. **Inventario de solo lectura** del UAT, con el informe para el negocio:
   - [`01_inventario_tipos.sql`](../supabase/scripts/catalogo_uat/01_inventario_tipos.sql);
   - la vista previa de `inicializar-uat`, que no escribe: las Órdenes por código, las filas a eliminar por tabla, los Tipos heredados con su diagnóstico, el stock que vuelve al libro, la carga del catálogo y las claves de fotos y PDF que quedarían sin Orden.
3. **Confirmación del negocio:** que esas Órdenes son descartables (la cantidad) y, si los hay, qué Clientes de prueba se eliminan por código. Por defecto, ninguno.
4. **Respaldo completo recuperable, después de migrar:**
   - `gcloud run jobs execute rt-rma-respaldo-db … --wait` y su ensayo de restauración en la nube ([`RESPALDOS.md`](RESPALDOS.md));
   - anotar la copia `uat/<marca>`;
   - con 62 migraciones, `restaurar.sh` lo restaura sobre el mismo esquema. Es el punto que devuelve las Órdenes eliminadas.
5. **Backend sin tráfico.** La operación toma bloqueos de tabla mientras dura la transacción.
6. **Vista previa otra vez**, con el backend detenido. Se anota la huella:

   ```bash
   # app/backend, con RMA_CARGA_DATABASE_URL (rol postgres del UAT, solo en la sesión; nunca en un archivo ni en un argumento)
   python -m scripts.catalogo_reparaciones inicializar-uat --entorno uat-inicializacion --usuario <ADMIN> [--clientes-de-prueba CLI-…] --informe previa.json
   ```
7. **Aplicar,** con la autorización explícita de esa huella:

   ```bash
   python -m scripts.catalogo_reparaciones inicializar-uat --entorno uat-inicializacion --usuario <ADMIN> --ordenes-descartables <N> --aplicar --huella <H> --autorizacion "<referencia>" --respaldo uat/<marca> --informe aplicada.json
   ```

   Termina con «Verificación: CORRECTA» y «Repetida: sin cambios». Si la base cambió, o algo de la verificación falla, no aplica nada.
8. **Verificación de solo lectura,** como evidencia:
   - [`03_verificacion_carga.sql`](../supabase/scripts/catalogo_uat/03_verificacion_carga.sql) con `correcta` y `tipos_sin_categoria = 0`;
   - [`reinicio_uat/03_verificar.sql`](../supabase/scripts/reinicio_uat/03_verificar.sql);
   - `select count(*) from rma.orden` en 0.
9. **Fotos y PDF:** borrar del bucket, por nombre y con autorización, las claves que lista el informe. Nunca por prefijo.
10. **Desplegar** el backend y el frontend de la candidata (pasos 4 a 7 de la sección 12).
11. **Sincronizar RT:** Ventas y Productos RT, con autorización. Las equivalencias se conservaron; las nuevas se proponen.
12. **Punto de recuperación posterior** (paso 10 del procedimiento): respaldo con 62 migraciones, 0 Órdenes y el catálogo cargado, antes de la pasada en el navegador.

**`01_reiniciar.sql` no se usa para UAT 1:** vacía también los Clientes, la auditoría y las compras, y no depura los Tipos.

**Recuperación:**

| Situación | Qué hacer | Qué se pierde |
|---|---|---|
| La herramienta rechaza o falla | Nada: no escribió | — |
| Después de aplicar, un error del código nuevo | Corrección hacia adelante | Nada |
| Volver a `00042-suw` justo después | Vuelta atrás directa: lista las Órdenes (ninguna) y los Tipos nuevos (ensayado) | Nada de los datos; el código anterior no conoce las Categorías y ofrece los 22 Tipos sin filtrar por modelo |
| Hace falta recuperar las Órdenes eliminadas | Restaurar el respaldo del paso 4 (sección 13.2: corte, respaldo del estado actual, `restaurar.sh` en ensayo y después aplicado, secuencias adelantadas) | Todo lo posterior al paso 4: el catálogo cargado y las Órdenes nuevas. Después, repetir la inicialización si corresponde |

**Nunca** se vuelve directamente a `00042-suw` con Órdenes de Recepción creadas después: la consulta de bloqueo de la sección 13.1 sigue valiendo.

**Ensayo local del 29/11/2026:** [`ensayar_despliegue_uat1.py`](../supabase/scripts/validacion_uat/ensayar_despliegue_uat1.py), **73 de 73**; con la migración de usuarios (RC6), **74 de 74**: 21 migraciones y los usuarios existentes sin cambio obligatorio ni sesiones cerradas. Base como el UAT, 20 migraciones con el backend anterior en marcha, E2E con limpieza, inicialización por la CLI (vista previa, rechazos, aplicación, verificación y repetición), vuelta atrás inmediata y Órdenes nuevas con el catálogo: [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), «RC5».

### 13.4 Usuarios y contraseñas en UAT 1 (DEC-AJ-48, RC6)

Política y detalle: [`autenticacion.md`](autenticacion.md), sección 7. **No crear cuentas ni restablecer contraseñas en el UAT** hasta autorizarlo.

1. **Migración de usuarios:** viene con las demás (paso 3; 21 pendientes, 63 en total). Después, de solo lectura:
   - `select count(*) from rma.usuario where debe_cambiar_contrasena or sesiones_desde is not null`: tiene que dar 0;
   - las cuatro cuentas siguen entrando como antes.
2. **Verificar los Administradores existentes** (solo lectura): al menos uno activo, con cuenta vinculada, y su persona responsable con la contraseña.

   ```sql
   select u.codigo, u.activo, u.auth_user_id is not null as con_acceso
     from rma.usuario u join rma.usuario_rol ur on ur.usuario_id = u.id
     join rma.rol r on r.id = ur.rol_id where r.codigo = 'ADMINISTRADOR';
   ```
3. **Configuración** (con autorización; sin tocar la revisión publicada):
   - **Secret Manager:** un secreto con la clave secreta del proyecto São Paulo, con acceso solo para la cuenta de servicio de `rt-rma-uat-api`, montado como `RMA_AUTH_SUPABASE_SECRET_KEY` y con la versión fijada;
   - **Cloud Run:** `RMA_ENTORNO=uat`. **No** definir `RMA_CONTRASENA_TEMPORAL_FIJA`: la temporal es aleatoria (decisión del 29/11/2026);
   - **Supabase Auth, *Password*:** sin cambios (mínimo 10);
   - verificar que la API de datos de Supabase no exponga esquemas con datos.
4. **Backend sin tráfico,** con la etiqueta. Humo:
   - `POST /api/admin/users` sin token responde 401;
   - con el token de una cuenta que no es de Administración responde 403;
   - `POST /api/me/password` sin token responde 401;
   - los registros no muestran la clave.
5. **Cuentas de prueba** (con autorización y nombres definidos por negocio): Configuración → Usuarios → «+ Nuevo usuario», con nombre, usuario de acceso y rol. La pantalla muestra **una sola vez** la temporal aleatoria: se entrega en persona y no se copia a ningún registro. Nunca con `cuentas_rma.py` ni por SQL.
6. **Primer ingreso:** con una cuenta nueva y su temporal, la pantalla «Cambiá tu contraseña» es lo único accesible. Probar:
   - que `#/ordenes` no sale de esa pantalla;
   - que una contraseña débil no se acepta;
   - que con una personal válida entra a su rol.
7. **Restablecimiento:**
   - Administración → «Restablecer contraseña» de esa cuenta;
   - en el navegador de la persona, la sesión se cierra en el pedido siguiente;
   - la contraseña anterior ya no entra y la nueva temporal lleva al cambio obligatorio;
   - en la auditoría aparece `RESTABLECIDA_TEMPORAL_ALEATORIA` con el actor.
8. **Permisos por rol:** con una cuenta de cada rol (Recepción, Técnico, Coordinación), Configuración → Usuarios no aparece y `GET /api/admin/users` responde 403. Con Administración, sí. Los recorridos de Recepción y Taller siguen igual.

**Vuelta atrás:** la migración es aditiva y `00042-suw` la ignora. Volver a una revisión anterior deja las cuentas creadas, que siguen entrando. Las que todavía tienen la temporal quedan sin cambio obligatorio: hay que restablecerlas con `cuentas_rma.py` o volver a la candidata.

### 13.5 Procedimiento final de UAT 1 (29/11/2026, preparación final)

Reúne en orden las secciones 13, 13.3 y 13.4 con lo decidido el 29/11/2026: **temporal aleatoria en todos los entornos**, sin `123456` ni cambios en el mínimo de Supabase Auth. Cada paso remoto necesita su autorización. Nada de esto se ejecutó.

**Versión:**

- `rt-rma-mvp` `feat/ajustes-funcionales-uat`, etiqueta local `uat1-rc7`. Tiene el mismo código de la aplicación que `uat1-rc6`, más:
  - el inventario de solo lectura y el humo posterior;
  - la corrección del control de secretos del CI (una clave ficticia de una prueba);
  - los espacios que marcaba `git diff --check`.
- `rt-rma-app` `spec/ajustes-funcionales` `1d7fd3f`.
- El `fetch` del 29/11/2026 no mostró cambios remotos inesperados. `rt-rma-mvp` está 0 commits detrás de `origin/feat/ajustes-funcionales-uat` y de `origin/mvp-v2`: la integración es un avance rápido. `rt-rma-app` está 0 detrás de su `origin`.

**Las 21 migraciones pendientes** (`db push --dry-run` tiene que listar exactamente estas, en este orden):

1. a 17. Las de la sección 13 (`20261123000100_checkin_en_entrega` … `20261129000100_checkin_observaciones`);
18. `20261130000100_depuracion_tipos_heredados`;
19. `20261201000100_tipo_reparacion_con_categoria`;
20. `20261201000200_compatibilidad_general_multimarca`;
21. `20261202000100_credenciales_usuario`.

Después: 63 migraciones y 85 tablas, con `verificar_integridad()` vacío. `00042-suw` sigue leyendo y listando (ensayado: 74 de 74).

**Orden:**

1. **Sesiones del operador:**
   - `gcloud auth login` (la sesión de esta máquina venció);
   - Supabase CLI y Vercel con su cuenta;
   - las credenciales, solo en su sesión: nunca en un archivo, un argumento ni esta documentación.
2. **Publicar:**
   - push de `spec/ajustes-funcionales` (`rt-rma-app`) y de `feat/ajustes-funcionales-uat` (`rt-rma-mvp`);
   - PR a `mvp-v2` por avance rápido, con los cinco workflows en verde.
3. **Inventario de solo lectura** (antes de migrar), con la URL de `rma_respaldo` solo en `RMA_CARGA_DATABASE_URL`:

   ```powershell
   cd app/backend
   .venv\Scripts\python -m scripts.catalogo_reparaciones inventario-uat1 --entorno uat-lectura --informe inventario-uat1.json
   ```

   Corre en una transacción READ ONLY y REPEATABLE READ, sin datos personales. Informa:
   - las Órdenes y, por tabla, qué se eliminaría y qué queda, con la misma marca de `inicializar-uat` (probado contra su vista previa);
   - los Tipos con su destino (`SE_ELIMINA`, `SE_CONSERVA` o `BLOQUEA` si tienen historial fuera de las Órdenes), su configuración y su historial;
   - usuarios y roles, Clientes, modelos, insumos y stock;
   - las copias de Ventas y de Productos RT, las equivalencias, la cantidad de archivos y la integridad;
   - los bloqueos.

   Ensayado sobre una base con las 42 migraciones del UAT. **Negocio confirma** la cantidad de Órdenes descartables y, si los hay, los Clientes de prueba. Un bloqueo detiene el procedimiento.
4. **Respaldo previo** (el Job). Es evidencia: tiene 42 migraciones y no restaura sobre el esquema nuevo (sección 13.2).
5. **Migraciones:**
   - `db push --dry-run` lista las 21 de arriba; `db push` las aplica;
   - verificación: 63 migraciones, 85 tablas e integridad vacía;
   - los usuarios: la consulta de la sección 13.4, paso 1, da 0;
   - subir las 21 a `_herramientas/migraciones/` (63 archivos, MD5 iguales al repositorio). Sin eso, el ensayo de restauración no reconstruye el esquema.
6. **Punto de recuperación de los datos anteriores:** el Job y el ensayo de restauración en la nube (`--args /respaldos/_herramientas/ensayar_restauracion.sh`). Tiene que dar `ENSAYO_RESTAURACION_OK` con 63 migraciones y 85 tablas, y hay que anotar la copia `uat/<marca>`. Es **el único** respaldo que devuelve las Órdenes que se eliminan en el paso 8.
7. **E2E de la iteración anterior,** opcionales, **antes** de inicializar (sección 13, paso 9): usan TR-001 y TR-002.
8. **Inicialización** (sección 13.3, pasos 5 a 9):
   - backend sin tráfico;
   - vista previa y su huella;
   - aplicación con la huella autorizada y `--ordenes-descartables N`;
   - verificación;
   - borrado por nombre de las fotos y los PDF que lista el informe.
9. **Backend nuevo sin tráfico** (sección 12, paso 4) con la imagen de la candidata:
   - el secreto nuevo en Secret Manager, con la clave secreta de São Paulo, montado como `RMA_AUTH_SUPABASE_SECRET_KEY`, versión fijada y acceso solo para la cuenta de servicio del backend;
   - `RMA_ENTORNO=uat`; **sin** `RMA_CONTRASENA_TEMPORAL_FIJA`;
   - el resto de la plantilla, igual (`RMA_AUTH_MODO=supabase`, `RMA_AUTH_SUPABASE_URL`, `RMA_DATABASE_URL`, CORS).

   **Humo por la etiqueta:**
   - `/health` 200;
   - sin token, 401 en `/api/orders`, `/api/admin/users`, `/api/me/password` y `/api/admin/repair-catalog`;
   - con el token de Recepción, `/api/admin/users` da 403;
   - `/docs` da 404;
   - los registros no tienen errores, la clave ni credenciales.
10. **Corte coordinado:** `update-traffic --to-latest` del backend y `vercel deploy --prod` del frontend (sección 12, pasos 5 a 7).
11. **Humo posterior** contra la API pública ([`probar_uat1_inicializado.py`](../supabase/scripts/validacion_uat/probar_uat1_inicializado.py), sin códigos TR fijos; ensayado localmente, 13 de 13). Pide las contraseñas sin eco.
    - **Sin `--escribir` (solo lectura):**
      - sesión de las cuatro cuentas, sin cambio obligatorio;
      - 17 Categorías, 22 combinaciones, 433 compatibilidades y las 2 generales;
      - ningún Tipo sin Categoría salvo TR-OTROS;
      - cero Órdenes;
      - Configuración → Usuarios: 200 para Administración y 403 para los demás roles;
      - alta sin token: 401.
    - **Con `--escribir`** (autorización aparte):
      - una Orden de iPhone 13: Batería · Apple sí y Diagnóstico · Multimarca no;
      - Check-in registrado;
      - una Orden de Motorola sin modelo: Diagnóstico · Multimarca sí y Diagnóstico · Apple no.

      Quedan dos Órdenes ficticias («Cliente Ficticio Humo UAT1»).
12. **Sincronizar** Ventas y Productos RT, con autorización. Después, revisar las equivalencias AMBIGUA y PENDIENTE.
13. **Candidatos de B y D:** `inventario-uat1` otra vez, de solo lectura. Lista hasta 10 Productos RT en reparación de cada grupo, solo con código, modelo y equivalencia:
    - **B:** con equivalencia APROBADA y un modelo con compatibilidades;
    - **D:** sin equivalencia aprobada.
14. **Usuarios** (sección 13.4, pasos 5 a 8): cuentas de prueba, primer ingreso, restablecimiento y permisos por rol.
15. **Punto de recuperación posterior** (sección 13.3, paso 12) y la **pasada en el navegador**: los escenarios A a E de [`UAT1_PREPARACION.md`](UAT1_PREPARACION.md), sección 6. B y D se hacen con los productos del paso 13.

**Recuperación:**

- **Un rollback de código no restaura datos ni migraciones.** Las migraciones son aditivas y `00042-suw` las ignora, pero no lee una Orden con un trabajo de Recepción (sección 13.1).
- **Antes del paso 8:** vuelta atrás de código sin pérdida.
- **Después del paso 8:**
  - un error de código se corrige hacia adelante;
  - volver a `00042-suw` justo después de inicializar no pierde nada (ensayado);
  - recuperar las Órdenes eliminadas exige restaurar el punto del paso 6 (sección 13.2), y se pierde todo lo posterior a ese respaldo: Órdenes, usuarios nuevos, equivalencias decididas y la carga del catálogo. Antes de restaurar, `04_posteriores_al_respaldo.sql` dice qué se perdería.
- **Archivos:** las fotos y los PDF borrados del bucket no vuelven con la base. Por eso se borran después de la verificación, por nombre y con autorización.

**Pendientes de verificar por el operador (solo lectura):**

- **Supabase Auth (São Paulo):**
  - registro público deshabilitado;
  - solo el proveedor email;
  - largo mínimo 10;
  - *Rate Limits* de inicio de sesión;
  - JWT ES256;
  - Site URL del frontend.
- **Secret Manager:** que exista el secreto de la base del backend con la versión fijada en la plantilla, y que la cuenta de servicio pueda leer el secreto nuevo.
- **API de datos de Supabase:** que no exponga el esquema `rma`.

Desde esta sesión no se pudieron verificar: `gcloud` pide un nuevo inicio de sesión y no hay un token de administración de Supabase. No se trajo ninguna credencial a la sesión.

### 13.6 VAL-39 y VAL-40 (30/11/2026): preparado, sin ejecutar

**Condición previa:** el negocio aprueba las muestras de los comprobantes. Cada paso remoto necesita su autorización.

**Versión:**

- `rt-rma-mvp` `feat/val39-val40`: `0e93219` (VAL-39), `5b06c3f` y `1702171` (VAL-40 y su acento violeta), `f9bfcc6` (P-29) y la documentación, sobre `3e598b0` (VAL-38).
- `rt-rma-app` `spec/ajustes-funcionales` `8dc367e`.

**Sin migraciones:**

- la plantilla va dentro del contenido de cada documento nuevo (`contenido.plantilla`);
- `falla_reportada` admite texto vacío;
- los datos no cambian: los documentos ya emitidos quedan como están.

**Orden:**

1. Push de las dos ramas e integración en `mvp-v2`, con los workflows en verde.
2. Backend nuevo sin tráfico con la imagen de ese commit y la misma plantilla de variables (sección 12, paso 4).
3. Humo por la etiqueta:
   - `/health` 200;
   - sin token, 401 en `/api/orders`;
   - registros sin errores ni credenciales.
4. Corte coordinado: backend (`update-traffic --to-latest`) y frontend (`vercel deploy --prod`) juntos (sección 12, pasos 5 a 7). El frontend nuevo necesita el backend nuevo para «sin observación».
5. Verificación (con escritura, autorizada aparte):
   - una Orden desde un Equipo RT sin observación, y la corrección de sus datos del ingreso sin observación;
   - su comprobante de recepción con la cabecera institucional;
   - un comprobante emitido antes, abierto otra vez, con su cabecera anterior.

**Logo y datos de la empresa:**

- **Los datos de la empresa** los carga Administración desde Configuración, sin desplegar.
- **El logo** viaja con el código: dejar el archivo en `app/backend/app/datos/marca/` (y en `app/frontend/public/marca/` con `LOGO_URL`) y desplegar.

**Vuelta atrás:**

- Se vuelve a las revisiones de VAL-38, backend y frontend juntos.
- El código anterior:
  - ignora `contenido.plantilla` (los modelos ignoran campos desconocidos): los comprobantes nuevos se verían con la cabecera anterior, con los mismos datos;
  - lee sin problemas una Orden con la falla vacía.
- No hay datos que restaurar.

> **Absorbida por la sección 14 (01/12/2026):** VAL-39 y VAL-40 se publican junto con el catálogo de productos, sobre `00047-hey` (VAL-38), que es lo que el UAT tiene desde el 30/11/2026 (sección 14.0).

## 14. Publicación de `uat2-rc1`: VAL-39, VAL-40 y Catálogo de productos v2, sin inicialización (preparado y ejecutado el 01/12/2026)

### 14.0 Estado real del UAT (verificado el 01/12/2026, solo lectura)

La documentación anterior decía que el UAT seguía en `00042-suw` con 42 migraciones. **No es así:** UAT 1 y VAL-38 se publicaron el 30/11/2026 sin quedar registrados en este repositorio. Lo verificado (`gcloud run … describe`, `supabase db query --read-only`, el bundle público):

| Pieza | Estado |
|---|---|
| Backend | `rt-rma-uat-api-00047-hey`, commit `3e598b0` (VAL-38), 100 % del tráfico desde el 30/11/2026 03:20 UTC, etiqueta `val38-3e598b0`. Anterior: `00045-vax` (`eb7be2d`, UAT 1), etiqueta `uat1-eb7be2d`, sin tráfico |
| Plantilla | `RMA_ENTORNO=uat`, `RMA_AUTH_MODO=supabase`, `RMA_AUTH_SUPABASE_SECRET_KEY` desde `rma-uat-sp-auth-secret-key` versión 1, `RMA_DATABASE_URL` desde `rma-uat-sp-database-url` versión 1, sin `RMA_CONTRASENA_TEMPORAL_FIJA`; máximo 1 instancia. Los dos secretos: una versión habilitada y acceso solo para `rt-rma-uat-api@…` |
| Frontend | `rt-rma-uat.vercel.app` con el bundle de UAT 1 (cambio de contraseña, «Requiere agregar trabajos»), sin el catálogo de productos; ref de São Paulo y sin claves `sb_secret_`. El ID del despliegue no se pudo leer: la sesión de Vercel de esta máquina venció |
| Base | São Paulo: **63 migraciones** (las 21 de UAT 1 incluidas), 85 tablas. Inicialización de UAT 1 aplicada el 30/11/2026 01:57 UTC (17 Categorías de reparación) |
| Datos | **8 Órdenes** (`OR-000007` a `OR-000019`), una con un trabajo de Recepción; 6 usuarios activos (1 con temporal pendiente); 5 insumos (2 activos, 1 con stock de 30, sin reservas ni piezas elegidas); 0 categorías de productos; 121 Productos RT; actividad hasta el 01/12/2026 02:47 UTC |
| Respaldos | El Job diario termina bien (último: `rt-rma-respaldo-db-vsdff`, 01/12/2026 06:00 UTC) |
| Mesas | 1 Mesa activa y 23 Tipos activos, **sin ningún Tipo habilitado** (faltan 22 combinaciones; TR-OTROS no lo necesita). Con eso ningún técnico puede tomar una Orden en esa Mesa (BR-REP-011) |

**Decisión del 01/12/2026: se preservan todos los datos del UAT.** Sin inicialización ni eliminación de Órdenes.

### 14.1 Versión y alcance

| Repositorio | Rama | Contiene |
|---|---|---|
| `rt-rma-mvp` | `feat/catalogo-productos-v2`, etiqueta local `uat2-rc1` (publicada en GitHub para el CI; sin integrar) | `3e598b0` (lo publicado) → VAL-39, VAL-40, P-29 (`feat/val39-val40`) → catálogo de productos v2, VAL-41 y cierre del catálogo |
| `rt-rma-app` | `spec/catalogo-productos-v2` `adf6fe0` | DEC-AJ-49 a 57 sobre `origin/spec/ajustes-funcionales` |

**Migraciones pendientes: 2** (65 en total, 85 tablas). `db push --dry-run` tiene que listar exactamente:

1. `20261203000100_catalogo_productos`: Clase, marca del equipo y `heredado` en `insumo`; Clase en `categoria_insumo`; estado de la compatibilidad; triggers que limitan compatibilidades, previstos, requisitos, piezas y reservas a los Repuestos; `RECLASIFICACION`. Lo existente queda Repuesto y heredado;
2. `20261203000200_val41_depuracion_productos`: dos funciones; no se ejecutan al migrar.

**Ensayos:**

- [`ensayar_despliegue_uat2.py`](../supabase/scripts/validacion_uat/ensayar_despliegue_uat2.py), **27 de 27**, sobre el estado real: base con las 63 migraciones; con `3e598b0` en marcha, una Orden con trabajo de Recepción y un insumo por la ruta anterior; las 2 migraciones sin cambiar ninguna Orden. `3e598b0` sigue listando y leyendo Órdenes, finanzas e insumos y dando de alta insumos. El backend nuevo lee todo y lista Productos. La vuelta atrás a `3e598b0` lee también las Órdenes de la versión nueva. VAL-41 de solo lectura: nada con stock, reservas o historial queda eliminable.
- [`ensayar_despliegue_uat1.py`](../supabase/scripts/validacion_uat/ensayar_despliegue_uat1.py) `--tabla-maestra`, **91 de 91**: además, la carga del archivo definitivo (279 productos), los saldos (1985 unidades, nunca las compras) y la edición desde Productos que conserva SKU, ID, stock e historial.
- **CI:** un ciclo de los cinco workflows sobre `7c24963`, todos en verde (01/12/2026).

**Matiz de la convivencia:** un insumo dado de alta con `3e598b0` mientras convive con las migraciones nuevas queda Repuesto, no heredado y sin categoría. Se clasifica después desde Productos.

### 14.2 Procedimiento (sin inicialización)

Cada paso remoto, con su autorización. Las credenciales, solo en la sesión del operador.

0. **Sesiones:** `gcloud auth login` (vigente al 01/12), `vercel login` (vencida en esta máquina) y la Supabase CLI (vigente).
1. **Anotar la vuelta atrás del frontend** (solo lectura): `vercel ls rt-rma-uat --prod --scope ismaeldarruizbis-projects` y `vercel inspect rt-rma-uat.vercel.app --scope ismaeldarruizbis-projects`. El despliegue que hoy sirve `rt-rma-uat.vercel.app` es el par de `00047-hey`.
2. **Integrar** (avance rápido; si se rechaza, detenerse):

   ```bash
   git -C ../rt-rma-app push origin spec/catalogo-productos-v2
   git -C ../rt-rma-app push origin spec/catalogo-productos-v2:spec/ajustes-funcionales
   git push origin feat/catalogo-productos-v2:mvp-v2
   ```
3. **Preflight de solo lectura** (con `--read-only`):

   ```bash
   npx -y supabase@3.1.0 db query --remote=pcdnmhzwhzymznojndrn --read-only -f <consulta de 14.0>   # 63 migraciones, Órdenes, insumos
   ```

   Si aparecen migraciones o Órdenes inesperadas respecto de 14.0, anotarlas antes de seguir.
4. **Respaldo previo** (PowerShell) y **su ensayo de restauración en la nube**:

   ```powershell
   gcloud run jobs execute rt-rma-respaldo-db --region southamerica-east1 --project rosariotecno-460217 --wait
   gcloud run jobs execute rt-rma-respaldo-db --region southamerica-east1 --project rosariotecno-460217 --args /respaldos/_herramientas/ensayar_restauracion.sh --wait
   ```

   El ensayo tiene que dar `ENSAYO_RESTAURACION_OK` con 63 migraciones y 85 tablas. Anotar la copia `uat/<marca>`: es el punto de recuperación con todos los datos actuales (`restaurar.sh` restaura sobre el mismo esquema; con 65 migraciones, en un proyecto nuevo, sección 13.2).
5. **Migraciones:**

   ```bash
   npx -y supabase@3.1.0 db push --dry-run --remote=pcdnmhzwhzymznojndrn   # SOLO 20261203000100 y 20261203000200
   npx -y supabase@3.1.0 db push --remote=pcdnmhzwhzymznojndrn
   gcloud storage cp supabase/migrations/20261203000100_catalogo_productos.sql supabase/migrations/20261203000200_val41_depuracion_productos.sql gs://rt-rma-uat-respaldos/_herramientas/migraciones/
   ```

   Verificación (solo lectura): 65 migraciones; 85 tablas; las mismas 8 Órdenes; `select count(*) from rma.insumo where not heredado or clase <> 'REPUESTO'` en 0; `verificar_integridad()` vacío con la sesión administrativa. `00047-hey` sigue atendiendo (ensayado).
6. **Backend nuevo sin tráfico** (hereda la plantilla de `00047-hey`, ya verificada en 14.0):

   ```bash
   rm -rf /tmp/rma-uat2 && mkdir -p /tmp/rma-uat2
   git archive uat2-rc1 app/backend | tar -x -C /tmp/rma-uat2
   gcloud run deploy rt-rma-uat-api --project rosariotecno-460217 --region southamerica-east1 \
     --source /tmp/rma-uat2/app/backend --no-traffic --tag uat2 --update-labels commit=$(git rev-parse --short uat2-rc1)
   ```

   Humo por la URL de la etiqueta: `/health` 200; sin token, 401 en `/api/orders`, `/api/admin/products`, `/api/admin/users` y `/api/me/password`; `/docs` 404; con Administración, `GET /api/admin/products` 200 con los 5 insumos heredados; registros sin errores ni credenciales.
7. **Frontend sin publicar:**

   ```bash
   rm -rf /tmp/rma-uat2-front && mkdir -p /tmp/rma-uat2-front
   git archive uat2-rc1 | tar -x -C /tmp/rma-uat2-front
   cd /tmp/rma-uat2-front && vercel deploy --prod --skip-domain --yes --scope ismaeldarruizbis-projects
   ```

   El bundle: ref de São Paulo, URL pública de la API, solo `sb_publishable_`, y «Categorías de productos».
8. **Corte coordinado** (el frontend nuevo necesita el backend nuevo):

   ```bash
   gcloud run services update-traffic rt-rma-uat-api --region southamerica-east1 --project rosariotecno-460217 --to-revisions <revisión nueva>=100
   vercel promote <despliegue nuevo> --scope ismaeldarruizbis-projects
   gcloud run services update-traffic rt-rma-uat-api --region southamerica-east1 --project rosariotecno-460217 --remove-tags uat2
   python supabase/scripts/validacion_uat/verificar_escalado_uat.py --esperada <revisión nueva>
   ```
9. **Pruebas posteriores**, sin tocar las Órdenes existentes:
   - solo lectura: las cuatro cuentas entran; las 8 Órdenes se listan y se abren con sus finanzas;
   - con autorización, con datos ficticios: VAL-39 (Orden desde un Equipo RT sin observación y su corrección), VAL-40 (comprobante nuevo con la cabecera institucional y uno anterior con la suya), Configuración → Productos (tabla, filtros, «Editar producto» de un heredado).
10. **Punto de recuperación posterior** (65 migraciones): el Job y su ensayo, como en el paso 4.

### 14.3 Vuelta atrás

| Momento | Qué hacer | Qué se pierde |
|---|---|---|
| Después del paso 5, sin corte | Nada: las 2 migraciones son aditivas y `00047-hey` funciona sobre ellas (ensayado) | Nada |
| Después del corte, error de código | Corrección hacia adelante (preferida) | Nada |
| Volver al par publicado | `gcloud run services update-traffic rt-rma-uat-api --region southamerica-east1 --project rosariotecno-460217 --to-revisions rt-rma-uat-api-00047-hey=100` y `vercel promote <despliegue anotado en el paso 1> --scope ismaeldarruizbis-projects`, juntos. `00047-hey` lee las Órdenes de las dos versiones, incluidas las de Recepción (ensayado) | Nada de los datos; el código anterior ignora las Clases, las categorías de productos y la cabecera nueva |
| Datos dañados | Restaurar el respaldo del paso 4 en un proyecto nuevo, o el del paso 10 en el mismo (sección 13.2: corte, respaldo del estado actual, `restaurar.sh` en ensayo y después aplicado, secuencias adelantadas) | Lo posterior a ese respaldo |

**Nunca** volver a `00042-suw` ni antes: no lee Órdenes con trabajos de Recepción (sección 13.1) y hoy hay una.

### 14.5 Resultado (01/12/2026): publicado

| Paso | Resultado |
|---|---|
| Integración | `rt-rma-app` `spec/ajustes-funcionales` → `adf6fe0`; `rt-rma-mvp` `mvp-v2` → `77f01ee`, por avance rápido |
| Preflight | 63 migraciones, 8 Órdenes (`OR-000007` … `OR-000019`) con su huella |
| Respaldo previo | `rt-rma-respaldo-db-m4mw4`, copia `uat/20261201T121346Z`: 63 migraciones, 85 tablas, 8 Órdenes |
| Ensayo de restauración | `rt-rma-respaldo-db-xft6f`: `ENSAYO_RESTAURACION_OK` (85 tablas con sus conteos, integridad, secuencias, 9 cuentas) |
| `_herramientas/migraciones/` | 63 archivos con el contenido del repositorio (dos subidos el 30/11 con fin de línea CRLF: el mismo contenido; el ensayo dio bien) |
| Migraciones | `--dry-run`: solo `20261203000100` y `20261203000200`; aplicadas a las 12:15 UTC. 65 migraciones, 85 tablas, las 8 Órdenes con la misma huella; los 5 insumos, Repuestos heredados; VAL-41 sin ejecutar. Subidas al bucket (65, MD5 iguales) |
| Backend sin tráfico | `rt-rma-uat-api-00049-dux` (`7c24963`, etiqueta `uat2`), la plantilla de `00047-hey` (secretos con versión fijada, `RMA_ENTORNO=uat`). `/health` 200; 401 sin token y con token inválido; `/docs` y `/openapi.json` 404; CORS ajeno rechazado; con la sesión de Administración (`medir_api.py`), lecturas en 200 sin errores |
| Frontend sin publicar | `dpl_fLq2gSM4q2majN3oise13GMsnWSM` (`--prod --skip-domain`, `vercel link --project rt-rma-uat` explícito, sin `.env.local`; CLI 48.12.1 porque la 39 ya no despliega): construcción limpia, las mismas 5 `VITE_*` |
| Corte | 13:01:40 UTC backend al 100 % en `00049-dux`; 13:01:46 UTC `vercel promote`. Etiqueta `uat2` quitada |
| Humo posterior | Bundle público con «Categorías de productos», ref de São Paulo, la misma URL de la API y solo `sb_publishable_`; API `/health` 200, 401 sin token, `/docs` 404, CORS del frontend. 0 errores ni 5xx desde el corte |
| Estado final | 65 migraciones, 85 tablas, 8 Órdenes (ninguna eliminada ni creada) |

**Uso real durante la convivencia (12:21 a 12:38 UTC):** tres usuarios trabajaron `OR-000017` a `OR-000019` con `00047-hey` sobre el esquema nuevo, sin errores (984 respuestas 200). Por eso la huella de esas tres Órdenes cambió después del preflight; no fue el despliegue.

**Observaciones:**

- **Mesas:** siete intentos de tomar Órdenes (`/take`) dieron 409 antes del corte: la Mesa activa no tiene Tipos habilitados (sección 14.0). Es el paso siguiente (14.4, punto 1).
- **`verificar_escalado_uat.py`:** falla solo por dos etiquetas que dejó la publicación del 30/11 (`uat1-eb7be2d` en `00045-vax` y `val38-3e598b0` en `00047-hey`), las dos con mínimo 0, sin costo. No se tocaron; quitarlas es un `--remove-tags` aparte.

**Vuelta atrás vigente:** `gcloud run services update-traffic rt-rma-uat-api --region southamerica-east1 --project rosariotecno-460217 --to-revisions rt-rma-uat-api-00047-hey=100` y `vercel promote dpl_9GRWCCRVu76NJgrV7Nz2rB8jbRtr --scope ismaeldarruizbis-projects`, juntos (ensayado: `00047-hey` lee las Órdenes de las dos versiones).

**Pendiente:** el punto de recuperación posterior (el Job y su ensayo, con 65 migraciones) y las pruebas con escritura de VAL-39, VAL-40 y Productos (con autorización y datos ficticios).

### 14.4 Fuera de esta publicación (cada paso con su autorización)

1. **Mesas (pendiente, sin código):** habilitar los 22 Tipos activos en la Mesa activa desde Configuración → Mesas de trabajo (o `PUT /api/admin/stations/<mesa>/repair-types`), con auditoría. No hay una regla que habilite automáticamente los Tipos nuevos en todas las Mesas: si se quiere, es un cambio de código y de especificación.
2. **Catálogo de productos:** inventario de VAL-41 → respaldo → depuración VAL-41 → carga → saldos → conciliación ([`catalogo-productos.md`](catalogo-productos.md), sección 8). En el UAT, VAL-41 diagnosticaría hoy el insumo con stock como «requiere tratamiento». **Bloqueo:** `scripts.catalogo_productos` solo acepta bases locales; para el UAT hay que habilitar un entorno remoto con respaldo y usuario vinculado obligatorios, con su prueba, CI y autorización.
3. **Carga posterior:** los 15 productos retenidos (105 unidades) esperan decisiones ([`catalogo-productos.md`](catalogo-productos.md), sección 6.7).

## 15. Limpieza integral de datos heredados del UAT (preparado el 01/12/2026, sin ejecutar)

**Decisión del negocio (01/12/2026):** eliminar todos los datos operativos de prueba y los productos heredados, para cargar después el catálogo y el stock reales. Se conservan usuarios y roles, configuración institucional, Mesas, Tipos y Categorías de reparación, modelos, compatibilidades y catálogos de referencia.

### 15.1 Inventario previo (solo lectura, 01/12/2026 13:10 UTC)

**Órdenes y lo que depende de ellas** (las 8, `OR-000007` … `OR-000019`; 6 canceladas, 1 entregada y 1 en cola): `detalle` 6, `detalle_version` 6, `decision_cliente` 2, `documento_emitido` 10, `recepcion` 8, `salida` 5, `checkin` 2, `toma` 1, `ejecucion` 1, `control_tecnico` 1, `comunicacion_cliente` 1, `informacion_faltante_confirmacion` 3, `equipo` 8 (solo de esas Órdenes), y las filas de `accion_usuario` (50) y `evento_negocio` (115) que las referencian. **Sin** pagos, reservas, consumos, piezas elegidas, fotos ni firmas.

**Clientes:** 9. Con Órdenes: `CLI-582f8d8d9fa4` (2), `CLI-14bec03bede1`, `CLI-da8281c8e366`, `CLI-cfc1dc72e702`, `CLI-a89dbb43b38e` (1 cada uno). Sin Órdenes: `CLI-5c2a558b7dcb`, `CLI-e2356a20279c`, `CLI-1bffa7af2a51`, `CLI-bbf1d8f123a7`. 7 documentos de cliente (`documento_cliente`). 2 Órdenes no tienen Cliente (Equipos RT).

**Productos heredados (5) y su historial** (referencias por clave foránea, las 11 tablas que apuntan a `insumo`):

| Producto | Estado | Historial | Diagnóstico VAL-41 |
|---|---|---|---|
| `INS-010` `FAC-010` «Face-ID» | activo, stock 0 | ninguno | ELIMINABLE |
| `INS-011`, `INS-012`, `INS-013` «Ficticio E2E Insumo …» | inactivos, stock 0 | ninguno | ELIMINABLE |
| `INS-001` `BAT-IP14` «Bateria iPhone 14» | activo, **stock 30** | 3 INGRESO de 10 (inicial del 12/11 y dos recepciones de compra), `orden_compra_item` 2, `recepcion_compra_linea` 2, `solicitud_compra` 1 | REQUIERE_TRATAMIENTO; con el stock en 0, CONSERVAR_INACTIVO (nunca eliminable) |

**Compras de prueba:** `SC-000001` (DESCARTADA), `OC-000001` y `OC-000002` (proveedor «Proveedor Ficticio E2E», 10 de `INS-001` cada una, recibidas: `REC-01`). Todas sus líneas son de `INS-001`; nada las comparte con otro producto. Las Órdenes no tienen movimientos de stock: limpiarlas no cambia ningún saldo.

**Almacenamiento:** el bucket `rt-rma-uat-fotos` está vacío y ninguna fila apunta a archivos (`foto`, `firma_documento` y `documento_emitido.archivo_clave` en 0).

**Se conservan (no se tocan):** usuarios 9 y roles, permisos 30, empresa, textos legales, plantillas, medios de pago, motivos, parámetros, Mesas, 23 Tipos, 17 Categorías, 3 Variantes, 433 compatibilidades, 36 modelos, equivalencias, copias de Ventas (1489) y de Productos RT (121), proveedores (4, ficticios: catálogo de referencia), la auditoría de configuración (`cambio_configuracion`) y las secuencias (la próxima Orden sigue en `OR-000020`).

### 15.2 Respaldo y recuperación

- **Punto de recuperación:** `uat/20261201T131245Z` (`rt-rma-respaldo-db-sfkdm`): 65 migraciones, 85 tablas, 8 Órdenes, 5 insumos, 3 movimientos, 9 Clientes, 9 cuentas. Ensayo en la nube `rt-rma-respaldo-db-lr74h`: `ENSAYO_RESTAURACION_OK` (85 tablas con sus conteos, integridad y secuencias).
- **Justo antes de limpiar** se repite el respaldo con su ensayo si hubo actividad después de esa copia.
- **Vuelta atrás de datos:** con el mismo esquema (65 migraciones), `restaurar.sh` restaura esa copia en el mismo proyecto. Pasos de la sección 13.2: corte con `04_posteriores_al_respaldo.sql`, respaldo del estado actual, backend sin tráfico, `restaurar.sh` en ensayo y después aplicado, verificación y secuencias adelantadas.

### 15.3 Plan

1. **Mesas** ([`habilitar_tipos_mesa.py`](../supabase/scripts/validacion_uat/habilitar_tipos_mesa.py), con la sesión de Administración, auditado): los 22 Tipos activos en la Mesa activa, guardando el estado inicial. Ensayado en local.
2. **Ventana:** el UAT está en uso; avisar a los usuarios. Las dos operaciones son SERIALIZABLE con huella: un cambio concurrente las hace fallar sin escribir.
3. **Órdenes y Clientes** (`inicializar-uat`, herramienta de DEC-AJ-44, ya aplicada el 30/11): vista previa con huella → aplicación con `--ordenes-descartables 8` y los Clientes aprobados por código. Elimina las Órdenes y todo lo que depende de ellas por el cierre de claves foráneas (sin cascada; los triggers de inmutabilidad se desactivan solo durante cada DELETE, dentro de la transacción), los Equipos que solo ellas usaban y los Clientes aprobados con sus documentos. Verifica en la misma transacción e idempotente.
4. **Productos heredados:** ver 15.4.
5. **Verificación de solo lectura** y **punto de recuperación posterior** (respaldo y ensayo).

### 15.4 Productos heredados: lo que VAL-41 permite y lo que no

- **VAL-41 elimina** `INS-010` a `INS-013` (sin historial).
- **VAL-41 no elimina `INS-001`**, por diseño: tiene historial (compras y movimientos). Con su stock ajustado a 0 quedaría inactivo con su historial.

**Opción A (sin eludir protecciones):** `INS-010` a `INS-013` eliminados; `INS-001` con un ajuste negativo auditado de 30 y desactivado por VAL-41. Resultado: 0 stock, **1 producto heredado inactivo** con su historial de prueba.

**Opción B (reinicialización específica, requiere autorización):** una operación nueva, `reiniciar-inventario-heredado`, con las mismas garantías que `inicializar-uat`:

- **Alcance cerrado:** las semillas son los productos heredados; se eliminan sus movimientos y las compras cuyas líneas son **todas** de productos heredados (`SC-000001`, `OC-000001`, `OC-000002`, sus 2 ítems, 2 recepciones y 2 líneas). Si una compra mezcla productos nuevos y heredados, se rechaza sin escribir.
- **Después, VAL-41** (`rma.depurar_producto_heredado`) elimina cada producto, ya sin historial, con su propia auditoría.
- **Mecanismo:** una transacción SERIALIZABLE; triggers de inmutabilidad desactivados solo durante cada DELETE; claves foráneas activas; sin cascada; vista previa exacta con huella; aplicación con la huella, la autorización y el respaldo; verificación en la misma transacción (0 productos heredados, 0 movimientos y 0 compras de prueba, integridad, lo demás igual); idempotente.
- **Antes de usarla:** implementación, prueba focalizada en PostgreSQL y ensayo sobre una copia como el UAT. Además, `scripts.catalogo_productos` hoy solo acepta bases locales: se habilita el entorno `uat-inicializacion` (respaldo y usuario vinculado obligatorios) solo para esta operación y para VAL-41.

Resultado de B: **0 productos heredados, 0 stock**, las compras y movimientos de prueba eliminados (queda su rastro en la auditoría de configuración).

### 15.5 Verificación final (solo lectura)

0 Órdenes, 0 Detalles y 0 filas en cada tabla dependiente; 0 Clientes aprobados; 0 productos heredados y 0 stock (B); 0 compras y movimientos de prueba (B); `verificar_integridad()` vacío (dentro de cada operación); 22 Tipos habilitados en la Mesa activa, sin duplicados; 65 migraciones; lo conservado de 15.1 con los mismos conteos; backend y frontend respondiendo.

### 15.6 Opción B preparada y ensayada (01/12/2026), sin ejecutar

**Mesas (hecho, 13:18 UTC):** `EST-001` con los 22 Tipos activos, sin duplicados ni otros cambios, una fila de auditoría (`habilitar_tipos_mesa.py`, `RESULTADO: CORRECTO`; verificado de solo lectura). Desde las 13:20 UTC un técnico pudo tomar `OR-000018`.

**Herramienta nueva:** `scripts.catalogo_productos reiniciar-inventario-heredado` ([`reinicializacion_inventario.py`](../app/backend/scripts/reinicializacion_inventario.py)), solo para entornos con `"inicializacion": true` (`uat-inicializacion`, `ensayo-inicializacion`); nunca `rma_validacion`. Es el único comando de `scripts.catalogo_productos` que admite un entorno remoto.

**Ensayo** ([`ensayar_limpieza_integral_uat.py`](../supabase/scripts/validacion_uat/ensayar_limpieza_integral_uat.py)), **27 de 27**, sobre una base local como el UAT (65 migraciones, UAT 1 inicializado, la Mesa con sus 22 Tipos), con datos por la API: un ingreso directo, una solicitud descartada, dos compras recibidas del producto con stock, tres Órdenes (con DNI y trabajo de Recepción) y tres Clientes, y dos heredados sin historial (uno inactivo):

- `inicializar-uat`: vista previa exacta, rechazos (sin huella y con otra cantidad de Órdenes), aplicación verificada y repetición sin cambios; 0 Órdenes, Detalles, Equipos, Clientes y documentos; el stock y las compras sin cambios;
- `reiniciar-inventario-heredado`: vista previa con el alcance exacto y sin escribir, rechazos (sin huella y con otra huella), una **compra mixta rechazada sin escribir**, aplicación verificada, VAL-41 eliminó cada producto, repetición sin cambios; 0 productos heredados, stock, movimientos, compras, recepciones, solicitudes y lotes; auditada (una acción y la eliminación de cada producto);
- conservado: usuarios, roles, permisos, empresa, textos, plantillas, medios de pago, motivos, parámetros, Mesas y sus 22 Tipos, Tipos, Categorías, Variantes, compatibilidades, modelos y proveedores con los mismos conteos; 65 migraciones; integridad sin problemas; el backend lista 0 Órdenes y 0 productos, da de alta un producto nuevo y crea una Orden.

**Actividad reciente:** la última acción en el UAT es de las 13:20 UTC (`OR-000018` tomada).

**Punto de recuperación para la limpieza:** `uat/20261201T132821Z` (`rt-rma-respaldo-db-7wxk9`): 65 migraciones, 85 tablas, 8 Órdenes, 9 Clientes, 8 Equipos, 5 productos, 3 movimientos, 2 compras, la Mesa con 22 Tipos, 9 cuentas. Ensayo `rt-rma-respaldo-db-z9dww`: `ENSAYO_RESTAURACION_OK`.

**Conteos esperados:**

| Tabla | Antes | Después |
|---|---|---|
| `orden` / `detalle` / `detalle_version` | 8 / 6 / 6 | 0 / 0 / 0 |
| `decision_cliente` / `documento_emitido` / `recepcion` / `salida` | 2 / 10 / 8 / 5 | 0 |
| `checkin` / `toma` / `ejecucion` / `control_tecnico` / `informacion_faltante_confirmacion` / `comunicacion_cliente` | 2 / 2 / 1 / 1 / 3 / 1 | 0 |
| `evento_negocio` | 117 (todas de las Órdenes) | 0 |
| `accion_usuario` | 51 (47 de las Órdenes) | 4 + 2 de auditoría de la limpieza = 6 |
| `equipo` / `cliente` / `documento_cliente` | 8 / 9 / 7 | 0 |
| `insumo` (heredados) / stock | 5 / 30 | 0 / 0 |
| `movimiento_inventario` / `orden_compra` / `orden_compra_item` / `recepcion_compra` / `recepcion_compra_linea` / `solicitud_compra` | 3 / 2 / 2 / 2 / 2 / 1 | 0 |
| `cambio_configuracion` | 3496 | + 5 (VAL-41, un registro por producto) |
| `mesa_tipo_reparacion` | 22 | 22 |
| Usuarios, roles, permisos, configuración, Tipos, Categorías, compatibilidades, modelos, proveedores, copias de Ventas y Productos RT | — | sin cambios |
| Migraciones | 65 | 65 |

Las vistas previas dan los conteos exactos del momento; si alguno difiere, se revisa antes de aplicar.

**Ejecución** (cada `--aplicar`, con su autorización; desde `rt-rma-mvp-catalogo\app\backend`, con la URL del rol `postgres` del UAT solo en `RMA_CARGA_DATABASE_URL` de la sesión; `<USR>` es un Administrador vinculado):

```powershell
$py = "C:\Users\isma_\repositorios-rt\rt-rma-mvp\app\backend\.venv\Scripts\python.exe"
$clientes = "CLI-5c2a558b7dcb","CLI-582f8d8d9fa4","CLI-e2356a20279c","CLI-1bffa7af2a51","CLI-bbf1d8f123a7","CLI-14bec03bede1","CLI-da8281c8e366","CLI-cfc1dc72e702","CLI-a89dbb43b38e"
# 1. Órdenes, Equipos y Clientes: vista previa, después aplicar con su huella
& $py -m scripts.catalogo_reparaciones inicializar-uat --entorno uat-inicializacion --usuario <USR> --clientes-de-prueba @clientes --informe limpieza_1_previa.json
& $py -m scripts.catalogo_reparaciones inicializar-uat --entorno uat-inicializacion --usuario <USR> --clientes-de-prueba @clientes --ordenes-descartables 8 --aplicar --huella <H1> --autorizacion "<referencia>" --respaldo uat/20261201T132821Z --informe limpieza_1_aplicada.json
# 2. Productos heredados y su historial de prueba: vista previa, después aplicar con su huella
& $py -m scripts.catalogo_productos reiniciar-inventario-heredado --entorno uat-inicializacion --usuario <USR> --informe limpieza_2_previa.json
& $py -m scripts.catalogo_productos reiniciar-inventario-heredado --entorno uat-inicializacion --usuario <USR> --aplicar --huella <H2> --autorizacion "<referencia>" --respaldo uat/20261201T132821Z --informe limpieza_2_aplicada.json
```

Cada aplicación termina con «Verificación: CORRECTA» y «Repetida: sin cambios». Después: verificación de solo lectura (15.5) y punto de recuperación posterior.

### 15.7 Controles previos a la ejecución (01/12/2026 13:45 UTC)

**Decisión del negocio:** eliminar las 8 Órdenes (`OR-000007`, `OR-000008`, `OR-000014` … `OR-000019`), sus dependencias, los 9 Clientes de prueba con sus documentos y sus 8 Equipos, y los 5 productos heredados con su historial (opción B). **`OR-000020` (creada a las 13:34 UTC) se conserva** con su Cliente `CLI-77bed04757b5`, su Equipo, su recepción, su comprobante, sus 6 eventos y sus 2 acciones: `inicializar-uat --conservar-ordenes` (`bdddbd3`).

| Control | Resultado |
|---|---|
| Triggers desactivados | Solo los triggers de usuario (`DISABLE TRIGGER USER`) de cada tabla, solo durante su DELETE y dentro de la transacción. En las 48 tablas hay 78, todos `BEFORE` y activos: guardas de inmutabilidad, de no borrado y de transiciones (`impedir_modificacion`, `impedir_borrado`, `orden_cerrada_no_cambia`, `movimiento_inmutable`, `orden_compra_transicion`…) y validaciones o valores por defecto de INSERT y UPDATE. Ninguno audita ni mueve stock en un DELETE. Las claves foráneas (triggers internos) siguen activas. Un `ALTER TABLE` dentro de la transacción toma un bloqueo exclusivo de esa tabla: ninguna otra sesión ve los triggers desactivados, y si algo falla, se revierte también eso. Los productos los elimina VAL-41 por su camino autorizado, sin desactivar los triggers de `insumo`. No se tocan RLS, roles, permisos ni la auditoría |
| CI focalizado | `bdddbd3` (y antes `ba89b75`): `backend` y `seguridad` en verde; los demás no aplican |
| Entorno | `uat-inicializacion`: `postgres.pcdnmhzwhzymznojndrn` en el pooler de São Paulo, el proyecto `db-rt-rma` (UAT). El otro proyecto de la cuenta es Oregón, inactivo; producción no existe todavía. Las herramientas verifican la URL exacta y el servidor (`current_database`, rol) antes de escribir |
| Clientes | Los 9 solo tienen Órdenes de las 8 a eliminar (o ninguna) y documentos; ni consentimientos ni eventos propios. 5 tienen nombres con marcas de prueba; los otros 4 los confirmó el negocio. El 10.º (`CLI-77bed04757b5`) es el de `OR-000020` y se conserva |
| Ensayo | 30 de 30, conservando una Orden; `test_inicializacion_uat_postgres.py` 7 de 7 |
| Actividad | La última escritura fue a las 13:34:12 UTC (`OR-000020`); después, solo lecturas (13:35 y 13:40 UTC). Avisar a los usuarios antes de aplicar |
| Respaldo | `uat/20261201T134243Z` (`rt-rma-respaldo-db-22rxz`): 65 migraciones, 85 tablas, 9 Órdenes, 10 Clientes, 9 Equipos, 5 productos, 22 relaciones de Mesa. Ensayo `rt-rma-respaldo-db-tdlfb`: `ENSAYO_RESTAURACION_OK` |

**Vistas previas esperadas:**

- **Paso 1 (`inicializar-uat`):**
  - Órdenes: las 8, con `OR-000020` en `ordenes_conservadas`;
  - `eliminadas`: `orden` 8, `detalle` 6, `detalle_version` 6, `decision_cliente` 2, `documento_emitido` 10, `recepcion` 8, `salida` 5, `checkin` 2, `toma` 2, `ejecucion` 1, `control_tecnico` 1, `informacion_faltante_confirmacion` 3, `comunicacion_cliente` 1, `evento_negocio` 117, `accion_usuario` 47, `equipo` 8, `cliente` 9, `documento_cliente` 7;
  - sin cambios de stock, Tipos ni catálogo.
- **Paso 2 (`reiniciar-inventario-heredado`):**
  - heredados: `INS-001`, `INS-010`, `INS-011`, `INS-012` e `INS-013`;
  - marcadas: `movimiento_inventario` 3, `orden_compra` 2, `orden_compra_item` 2, `recepcion_compra` 2, `recepcion_compra_linea` 2 y `solicitud_compra` 1 (`OC-000001`, `OC-000002`, `SC-000001`);
  - verificación correcta.

**Comandos** (PowerShell, desde `C:\Users\isma_\repositorios-rt\rt-rma-mvp-catalogo\app\backend`; la URL se escribe sin eco y solo vive en la sesión; los informes, fuera de los repositorios):

```powershell
$py = "C:\Users\isma_\repositorios-rt\rt-rma-mvp\app\backend\.venv\Scripts\python.exe"
$sal = "C:\Users\isma_\repositorios-rt\datos-catalogo\salida\limpieza"; New-Item -ItemType Directory -Force $sal | Out-Null
$s = Read-Host "URL del rol postgres del UAT (pooler de São Paulo, puerto 5432)" -AsSecureString
$env:RMA_CARGA_DATABASE_URL = [System.Net.NetworkCredential]::new("", $s).Password; Remove-Variable s

# Paso 1, vista previa (no escribe)
& $py -m scripts.catalogo_reparaciones inicializar-uat --entorno uat-inicializacion --usuario <CODIGO_ADMIN> --conservar-ordenes OR-000020 --clientes-de-prueba CLI-5c2a558b7dcb CLI-582f8d8d9fa4 CLI-e2356a20279c CLI-1bffa7af2a51 CLI-bbf1d8f123a7 CLI-14bec03bede1 CLI-da8281c8e366 CLI-cfc1dc72e702 CLI-a89dbb43b38e --informe "$sal\1_previa.json"
# Paso 2, vista previa (no escribe; con las Órdenes todavía presentes da el mismo alcance)
& $py -m scripts.catalogo_productos reiniciar-inventario-heredado --entorno uat-inicializacion --usuario <CODIGO_ADMIN> --informe "$sal\2_previa.json"

# --- Solo después de revisar las dos huellas y autorizar ---
& $py -m scripts.catalogo_reparaciones inicializar-uat --entorno uat-inicializacion --usuario <CODIGO_ADMIN> --conservar-ordenes OR-000020 --clientes-de-prueba CLI-5c2a558b7dcb CLI-582f8d8d9fa4 CLI-e2356a20279c CLI-1bffa7af2a51 CLI-bbf1d8f123a7 CLI-14bec03bede1 CLI-da8281c8e366 CLI-cfc1dc72e702 CLI-a89dbb43b38e --ordenes-descartables 8 --aplicar --huella <H1> --autorizacion "<referencia>" --respaldo uat/20261201T134243Z --informe "$sal\1_aplicada.json"
& $py -m scripts.catalogo_productos reiniciar-inventario-heredado --entorno uat-inicializacion --usuario <CODIGO_ADMIN> --aplicar --huella <H2> --autorizacion "<referencia>" --respaldo uat/20261201T134243Z --informe "$sal\2_aplicada.json"

Remove-Item Env:RMA_CARGA_DATABASE_URL
```

`<CODIGO_ADMIN>` es el código RMA de un Administrador con cuenta vinculada: el que mostró `habilitar_tipos_mesa.py` en «Sesión: …».

### 15.8 Lista cerrada de Órdenes a eliminar (01/12/2026 14:05 UTC); reemplaza el paso 1 de 15.7

**Regla del negocio:** eliminar **solo** las 8 Órdenes del inventario original (`OR-000007`, `OR-000008`, `OR-000014`, `OR-000015`, `OR-000016`, `OR-000017`, `OR-000018`, `OR-000019`). Se conservan `OR-000020`, `OR-000021` y cualquier Orden que se cree antes de la ejecución, con sus Clientes y Equipos.

**`inicializar-uat --ordenes-a-eliminar`** (`2323844`; reemplaza a `--conservar-ordenes`):

- **Alcance:** las semillas son solo las Órdenes de la lista; nunca se eligen por fecha, estado ni numeración. Se elimina lo que depende de ellas por clave foránea.
- **Equipos:** se elimina un Equipo solo si ninguna Orden fuera de la lista lo usa.
- **Clientes:** un Cliente de prueba con alguna Orden fuera de la lista se conserva y la vista previa lo informa (`clientes_conservados`).
- **Rechazo sin escribir:** si las dependencias alcanzaran una Orden fuera de la lista, o si al aplicar falta alguna Orden de la lista.
- **Huella:** protege el alcance (las Órdenes de la lista, el contenido de cada fila a eliminar, Clientes y Equipos, y el catálogo). Una Orden nueva fuera de la lista no la cambia. Un cambio en una Orden de la lista o en algo que se elimina, sí: hay que repetir la vista previa.
- **Concurrencia:** la aplicación corre en una transacción SERIALIZABLE y bloquea cada tabla mientras borra. Una escritura concurrente sobre lo afectado la hace fallar sin escribir (se repite la vista previa).
- **Verificación:** quedan exactamente las Órdenes que no estaban en la lista; cada tabla dependiente queda con sus filas no marcadas; lo conservado no cambia; integridad sin problemas.
- **Vista previa:** muestra `ordenes` (a eliminar), `ordenes_conservadas`, `ordenes_ya_eliminadas` y `clientes_conservados`.
- **Sin la opción,** el comportamiento es el de siempre (todas las Órdenes).

**Ensayo** ([`ensayar_limpieza_integral_uat.py`](../supabase/scripts/validacion_uat/ensayar_limpieza_integral_uat.py)), **31 de 31**, más `test_inicializacion_uat_postgres.py` **7 de 7**:

- **Datos:** una lista de 3 Órdenes y 2 fuera de ella, una con un Cliente de prueba compartido y otra con un Equipo compartido.
- **Vista previa:** muestra las eliminadas y las conservadas, e informa el Cliente compartido.
- **Rechazos:** sin huella, con otra cantidad y con un cambio en una Orden de la lista después de la vista previa (la huella anterior deja de valer).
- **Orden nueva:** creada después de la vista previa, no la bloquea.
- **Aplicación:** verificada y repetida sin cambios.
- **Resultado:** se eliminaron solo las 3; las 3 conservadas quedaron intactas (misma huella por Orden); el Cliente y el Equipo compartidos se conservaron; los exclusivos se eliminaron.
- **Productos:** sigue el paso 2 de 15.7.
- **Lo conservado:** con los mismos conteos y la Mesa con sus 22 Tipos; el backend lista y abre las Órdenes conservadas con sus finanzas.

**Estado del UAT (14:00 UTC):**

- **Órdenes:** 10. Fuera de la lista: `OR-000020` (13:34) y `OR-000021` (13:44, con un trabajo y un mensaje de WhatsApp a las 13:49).
- **Clientes:** los 9 Clientes de prueba siguen siendo exclusivos de las 8 Órdenes de la lista (o no tienen Órdenes). Ninguno quedó vinculado a `OR-000020` ni a `OR-000021`, cuyos Clientes son `CLI-77bed04757b5` y `CLI-cef45584d707`.
- **Respaldo:** `uat/20261201T140143Z` (`rt-rma-respaldo-db-lbszr`): 10 Órdenes, 11 Clientes, 10 Equipos, 22 relaciones de Mesa y 65 migraciones. Ensayo `rt-rma-respaldo-db-fvh5h`: `ENSAYO_RESTAURACION_OK`.

**Vista previa esperada del paso 1:**

- `ordenes.codigos`: las 8;
- `ordenes_conservadas`: `OR-000020`, `OR-000021` (y las que se hayan creado);
- `clientes_conservados`: vacío;
- `eliminadas`: `orden` 8, `cliente` 9, `documento_cliente` 7, `equipo` 8, `detalle` 6, y el resto como en 15.7;
- sin cambios de stock, Tipos ni catálogo.

**Comandos** (PowerShell, desde `C:\Users\isma_\repositorios-rt\rt-rma-mvp-catalogo\app\backend`):

```powershell
$py = "C:\Users\isma_\repositorios-rt\rt-rma-mvp\app\backend\.venv\Scripts\python.exe"
$sal = "C:\Users\isma_\repositorios-rt\datos-catalogo\salida\limpieza"; New-Item -ItemType Directory -Force $sal | Out-Null
$s = Read-Host "URL del rol postgres del UAT (pooler de São Paulo, puerto 5432)" -AsSecureString
$env:RMA_CARGA_DATABASE_URL = [System.Net.NetworkCredential]::new("", $s).Password; Remove-Variable s
$ordenes = "OR-000007","OR-000008","OR-000014","OR-000015","OR-000016","OR-000017","OR-000018","OR-000019"
$clientes = "CLI-5c2a558b7dcb","CLI-582f8d8d9fa4","CLI-e2356a20279c","CLI-1bffa7af2a51","CLI-bbf1d8f123a7","CLI-14bec03bede1","CLI-da8281c8e366","CLI-cfc1dc72e702","CLI-a89dbb43b38e"

# Paso 1, vista previa (no escribe)
& $py -m scripts.catalogo_reparaciones inicializar-uat --entorno uat-inicializacion --usuario <CODIGO_ADMIN> --ordenes-a-eliminar $ordenes --clientes-de-prueba $clientes --informe "$sal\1_previa.json"
# Paso 2, vista previa (no escribe)
& $py -m scripts.catalogo_productos reiniciar-inventario-heredado --entorno uat-inicializacion --usuario <CODIGO_ADMIN> --informe "$sal\2_previa.json"

# --- Solo después de revisar las huellas y autorizar ---
& $py -m scripts.catalogo_reparaciones inicializar-uat --entorno uat-inicializacion --usuario <CODIGO_ADMIN> --ordenes-a-eliminar $ordenes --clientes-de-prueba $clientes --ordenes-descartables 8 --aplicar --huella <H1> --autorizacion "<referencia>" --respaldo uat/20261201T140143Z --informe "$sal\1_aplicada.json"
& $py -m scripts.catalogo_productos reiniciar-inventario-heredado --entorno uat-inicializacion --usuario <CODIGO_ADMIN> --aplicar --huella <H2> --autorizacion "<referencia>" --respaldo uat/20261201T140143Z --informe "$sal\2_aplicada.json"

Remove-Item Env:RMA_CARGA_DATABASE_URL
```

PowerShell pasa cada elemento de `$ordenes` y `$clientes` como un argumento separado a un programa externo. Si después de la vista previa se crea otra Orden, la huella sigue valiendo. Si cambia una de las 8, la aplicación se rechaza y hay que repetir la vista previa.

### 15.9 Resultado de la limpieza (01/12/2026): aplicada

| Paso | Resultado |
|---|---|
| Respaldo previo | `uat/20261201T142311Z` (`rt-rma-respaldo-db-qzw9d`; ensayo `rt-rma-respaldo-db-kb8w9`: `ENSAYO_RESTAURACION_OK`) |
| Órdenes (14:25:46 UTC, `ADMIN-001`) | Huella `6a487716…f93c`; verificación CORRECTA; repetida sin cambios. Eliminadas: 8 Órdenes, 6 Detalles, 6 versiones, 2 decisiones, 10 comprobantes, 8 recepciones, 5 salidas, 2 check-ins, 2 tomas, 1 ejecución, 1 control técnico, 3 confirmaciones de información faltante, 1 comunicación, 117 eventos, 47 acciones, 8 Equipos, 9 Clientes y 7 documentos. Conservadas `OR-000020` y `OR-000021`; ningún Cliente de prueba conservado |
| Inventario heredado (14:27:09 UTC, `ADMIN-001`) | Huella `17d7b43e…d86d`; verificación CORRECTA; repetida sin cambios. Eliminados 3 movimientos, `OC-000001`, `OC-000002` (2 ítems, 2 recepciones, 2 líneas) y `SC-000001`; VAL-41 eliminó `INS-001`, `INS-010`, `INS-011`, `INS-012` e `INS-013` |
| Verificación de solo lectura | 65 migraciones; Órdenes `OR-000020` (misma huella que antes de la limpieza) y `OR-000021` (cambió por uso posterior: pago y entrega a las 14:29 UTC); 0 Órdenes sin Cliente o sin Equipo; 0 productos, 0 stock, 0 movimientos, 0 compras; Mesa con 22 relaciones distintas; los 144 triggers de `rma` activos; auditoría: las dos operaciones y 5 registros de VAL-41; backend y frontend en 200 |
| Respaldo posterior | `uat/20261201T143007Z` (`rt-rma-respaldo-db-mds2q`): 2 Órdenes, 2 Clientes, 0 productos, 22 relaciones de Mesa, 65 migraciones, 9 cuentas. Ensayo `rt-rma-respaldo-db-4gmzw`: `ENSAYO_RESTAURACION_OK` |

## 16. Carga del catálogo de productos y saldos iniciales en el UAT (preparado el 01/12/2026, sin ejecutar)

**Qué se carga:** el archivo definitivo `datos-catalogo/salida/carga_definitiva/tabla_maestra_carga.csv` (fuera de los repositorios). Son 279 productos (272 Repuestos y 7 Insumos) y 1985 unidades en 239 saldos (40 productos con stock cero). Quedan fuera 15 filas pendientes de decisión y 19 servicios ([`catalogo-productos.md`](catalogo-productos.md), 6.7).

**Herramienta habilitada para el UAT** (`4df2830`, local):

- **Entorno `uat`:** rol `rma_api`, el mismo del backend, con los permisos mínimos. Un entorno remoto se admite solo si no es de solo lectura y exige respaldo y usuario vinculado.
- **Antes de escribir:** URL exacta (sin conectarse), identidad del servidor (de solo lectura) y operador Administrador activo con cuenta vinculada.
- **`importar` y `registrar-saldos`:**
  - exigen la huella de su vista previa, la autorización y el respaldo;
  - corren en una transacción SERIALIZABLE, todo o nada;
  - dejan una acción de Administración (`IMPORTACION_CATALOGO_PRODUCTOS`, `SALDOS_INICIALES_CATALOGO`) con la autorización, el respaldo, la huella y el SHA-256 del archivo;
  - cada alta queda auditada en `cambio_configuracion`, y cada saldo es un INGRESO con su usuario y la referencia `INV-INICIAL-2026-11-30`.
- **Idempotentes:** repetidas, no crean productos ni duplican saldos.

**Pruebas:**

- **Focalizadas:** 18 de 18. Incluyen los controles de entorno sin conectarse: sin URL, URL de otro destino, entorno de solo lectura, remoto sin respaldo ni usuario vinculado.
- **Ensayo** [`ensayar_carga_catalogo_uat.py`](../supabase/scripts/validacion_uat/ensayar_carga_catalogo_uat.py), **17 de 17**, sobre una base como el UAT después de la limpieza:
  - el catálogo: vista previa con 279 nuevos y 0 rechazados; rechazos sin autorización y con otra huella; 279 importados y auditados; repetida sin nuevos;
  - las 4 categorías nuevas sin duplicar;
  - los saldos: 239 a registrar y 40 en cero; registrados y auditados; stock 1985; repetidos sin duplicar;
  - lo conservado: las Órdenes intactas, la Mesa, usuarios y configuración; integridad y stock conciliado; el backend lista los 279 con su SKU.

**Procedimiento** (PowerShell, desde `C:\Users\isma_\repositorios-rt\rt-rma-mvp-catalogo\app\backend`; la URL del rol `rma_api` del UAT se escribe sin eco: pooler de São Paulo, puerto 5432, usuario `rma_api.pcdnmhzwhzymznojndrn`, base `postgres`):

1. Actividad: sin escrituras sobre productos e inventario durante la carga. Respaldo previo y ensayo de restauración.
2. Preparar la sesión:

   ```powershell
   $py = "C:\Users\isma_\repositorios-rt\rt-rma-mvp\app\backend\.venv\Scripts\python.exe"
   $archivo = "C:\Users\isma_\repositorios-rt\datos-catalogo\salida\carga_definitiva\tabla_maestra_carga.csv"
   $sal = "C:\Users\isma_\repositorios-rt\datos-catalogo\salida\carga_uat"; New-Item -ItemType Directory -Force $sal | Out-Null
   $s = Read-Host "URL del rol rma_api del UAT (pooler de São Paulo, puerto 5432)" -AsSecureString
   $env:RMA_CARGA_DATABASE_URL = [System.Net.NetworkCredential]::new("", $s).Password; Remove-Variable s
   ```
3. **Vista previa del catálogo** (no escribe):

   ```powershell
   & $py -m scripts.catalogo_productos vista-previa --entorno uat --archivo $archivo --informe "$sal\catalogo_previa.json"
   ```

   Esperado: 313 filas, **279 nuevos**, 0 ya existentes, 0 rechazados, 2 posibles duplicados, 13 pendientes de revisión y 19 servicios excluidos. Categorías a crear: 21, entre ellas «Batería», «Batería autoprogramable», «Flex de Power y Volumen» y «Flex de Parlante y Sensor». Marcas a crear: 12 (Ampsentrix Plus, BEEWAN, Cell Rescue Center, EVOPHONE, FOXCONN, Gold Edition, JCID, JK, MECHANIC, REPART, VEZR y WUZIP). Compatibilidades pendientes: 2.
4. **Importar** (con autorización):

   ```powershell
   & $py -m scripts.catalogo_productos importar --entorno uat --archivo $archivo --usuario <CODIGO_ADMIN> --huella <HC> --autorizacion "<referencia>" --respaldo uat/<marca> --informe "$sal\catalogo_aplicada.json"
   ```

   Termina con la repetición en 0 nuevos.
5. **Vista previa de los saldos** (después de importar; antes, todos dan SIN_PRODUCTO):

   ```powershell
   & $py -m scripts.catalogo_productos saldos --entorno uat --archivo $archivo --informe "$sal\saldos_previa.json"
   ```

   Esperado: `REGISTRAR` 239, `CERO` 40.
6. **Registrar los saldos** (con autorización):

   ```powershell
   & $py -m scripts.catalogo_productos registrar-saldos --entorno uat --archivo $archivo --usuario <CODIGO_ADMIN> --huella <HS> --autorizacion "<referencia>" --respaldo uat/<marca> --informe "$sal\saldos_aplicada.json"
   Remove-Item Env:RMA_CARGA_DATABASE_URL
   ```

   Termina con la repetición sin registros: stock total 1985.
7. Verificación de solo lectura y punto de recuperación posterior.

**Vuelta atrás:** el respaldo del paso 1 con `restaurar.sh` en el mismo proyecto (sección 13.2). Antes de usar el UAT con el catálogo nuevo no hay nada más que revertir.

## 17. Ajuste rápido: «Repuestos necesarios» del Tipo de Reparación (publicado el 01/12/2026)

Solo frontend, commit `4573d0a` (rama `fix/uat-repuestos-necesarios`). Sin backend, migraciones, catálogo, stock ni Órdenes. El backend sigue en `rt-rma-uat-api-00049-dux`.

**Qué cambia:** la ventana de los materiales previstos de un Tipo de Reparación se llama «Repuestos necesarios» y su selector ofrece solo productos y categorías de Clase REPUESTO. Antes ofrecía también Insumos y Herramientas, que el backend y el trigger `exigir_repuesto` ya rechazaban (DEC-AJ-54). Los textos «Editar repuestos», «Sin repuestos necesarios», «Repuestos previstos» y la nota «Una categoría de repuesto o un repuesto específico…» reemplazan a los de «insumos» donde el término es la pieza que consume una reparación. La Clase INSUMO y los textos de Inventario y Reportes no cambian.

**Validación previa:** pruebas focalizadas `requisitos-pieza` y `catalogo-productos` (43/43), `tsc --noEmit` y `npm run build`. Con los 279 productos reales en la base local descartable: 19 categorías de Repuestos ofrecidas, las 2 de Insumos excluidas, ningún producto ofrecido que no sea Repuesto, y rechazo de un Insumo y de una categoría de Insumos.

**Procedimiento** (exportación limpia, `vercel link --project rt-rma-uat` explícito, sin `.env.local`, CLI 48.12.1):

```bash
git archive 4573d0a | tar -x -C /tmp/rma-uat-repuestos
cd /tmp/rma-uat-repuestos && vercel deploy --prod --skip-domain --yes --scope ismaeldarruizbis-projects
vercel promote dpl_DLHogieLw2bmTrTtxGwQSLaqBCo4 --scope ismaeldarruizbis-projects
```

`vercel curl` desde Git Bash necesita `MSYS_NO_PATHCONV=1`; si no, la ruta `/` se convierte en una ruta de Windows y la URL queda mal formada.

| Paso | Resultado |
|---|---|
| Anterior (vuelta atrás) | `dpl_fLq2gSM4q2majN3oise13GMsnWSM` (`uat2-rc1`) |
| Variables | Las mismas 5 `VITE_*` de Production, sin cambios desde hace 20 días |
| Despliegue sin dominio | `dpl_DLHogieLw2bmTrTtxGwQSLaqBCo4` (`rt-rma-1ng85zalu-…`), Ready, bundle `index-BowjJ3kG.js` |
| Bundle | Supabase `pcdnmhzwhzymznojndrn` (São Paulo); API `rt-rma-uat-api-…southamerica-east1.run.app`; solo `sb_publishable_` (`sb_secret_` y `service_role` aparecen solo en el control que los rechaza); «Repuestos necesarios», «Editar repuestos», «Ver repuestos», «Sin repuestos necesarios», «Una categoría de repuesto o un repuesto específico», «Repuestos previstos» y «Ejecuciones y repuestos» presentes; «Insumos necesarios», «Editar insumos» y «Sin insumos necesarios» ausentes |
| Promoción | 16:38:22 UTC; `rt-rma-uat.vercel.app` sirve `dpl_DLHogieLw2bmTrTtxGwQSLaqBCo4` y `index-BowjJ3kG.js` (200); `/health` del backend 200 |
| Datos del UAT (solo lectura) | Productos activos: 272 REPUESTO y 7 INSUMO; categorías activas: 19 REPUESTO y 2 INSUMO; ninguna HERRAMIENTA; 0 productos con Clase distinta de su categoría; 0 previstos o requisitos que no sean Repuestos; 279 productos y stock 1985 sin cambios |

**Limitación conocida:** ningún Repuesto del UAT es universal (sin marca ni compatibilidades), pero el selector de repuestos específicos ofrece los dos Face ID (INS-120 e INS-130), que tienen marca Apple y compatibilidades solo PENDIENTE. Si se eligen, el backend los rechaza con «solo sirve para algunos modelos: agregalo como requisito por categoría». Se corrige en otra iteración ([`pendientes-producto.md`](pendientes-producto.md), P-34).

**Vuelta atrás:** `vercel promote dpl_fLq2gSM4q2majN3oise13GMsnWSM --scope ismaeldarruizbis-projects`. No hay datos que revertir.

## 18. Ajuste: «Repuestos necesarios» solo por categoría (publicado el 01/12/2026)

Solo frontend, commit `d087f2c` (rama `fix/uat-repuestos-necesarios`, sobre la sección 17). Sin backend, migraciones, catálogo, stock, compras, movimientos ni Órdenes. El backend sigue en `rt-rma-uat-api-00049-dux`.

**Decisión del negocio (01/12/2026, DEC-AJ-14 actualizada en `rt-rma-app` `594b81a`, `business/` sincronizado):** los requisitos de un Tipo de Reparación son solo una categoría de Repuestos y una cantidad (por ejemplo, Cambio de batería — Apple → Batería × 1). No se fija un SKU por Tipo. El repuesto concreto se elige al planificar o ejecutar el trabajo, con la compatibilidad, la disponibilidad y las reglas de reserva y consumo vigentes.

**Qué cambia:**

- La ventana «Repuestos necesarios» ya no tiene «Repuestos específicos» ni su selector. Queda solo «Requisitos por categoría de Repuestos», con textos que lo explican.
- La validación del frontend rechaza un repuesto específico nuevo, aunque sea un Repuesto universal.
- Los repuestos específicos que un Tipo ya tenía se muestran de solo lectura y se envían sin cambios al guardar: no se borran ni se modifican solos.
- Cierra P-34: la configuración ya no ofrece INS-120 ni INS-130.

**Datos del UAT antes del cambio (solo lectura):** 0 repuestos específicos (`tipo_reparacion_insumo`) y 3 requisitos por categoría activos, en 3 Tipos. No hay nada que migrar ni tratar.

**Backend:** sin cambios. Ya valida lo necesario: solo Repuestos (trigger `exigir_repuesto`), categorías vigentes de Repuestos y, al elegir la pieza del trabajo, la compatibilidad (con motivo si no está verificada), el stock y la reserva. La API sigue aceptando un repuesto específico universal si se la llama directamente con TIPO_REPARACION_EDITAR. Prohibirlo también en la API es un cambio aparte, que necesita backend y publicación.

**Validación:**

- Frontend: `requisitos-pieza`, `catalogo-productos` y `clasificacion-insumos`, 53/53; `tsc --noEmit` y `npm run build` sin errores. En el bundle no está «Agregar un repuesto específico» y sí «Requisitos por categoría de Repuestos».
- Backend, elección, reserva y consumo de la pieza de un requisito: `test_requisitos_pieza.py`, `test_pieza_automatica_reserva.py` y `test_override_reservas_ajenas.py`, 56/56.
- PostgreSQL local: `tests/postgres/test_requisitos_pieza_postgres.py`, 7/7.

**Publicación** (autorizada el 01/12/2026; mismo procedimiento que la sección 17):

```bash
git archive d087f2c | tar -x -C /tmp/rma-uat-repuestos-cat
cd /tmp/rma-uat-repuestos-cat && vercel link --yes --project rt-rma-uat --scope ismaeldarruizbis-projects && rm -f .env.local
vercel deploy --prod --skip-domain --yes --scope ismaeldarruizbis-projects
# bundle: Supabase y API del UAT, sin claves secretas, sin «Agregar un repuesto específico»
vercel promote <despliegue nuevo> --scope ismaeldarruizbis-projects
```

| Paso | Resultado |
|---|---|
| Anterior (vuelta atrás) | `dpl_DLHogieLw2bmTrTtxGwQSLaqBCo4` (sección 17) |
| Código | `app/` de `d3b13e2` idéntico al de `d087f2c` (después solo hubo documentación y `business/`) |
| Variables | Las mismas 5 `VITE_*` de Production, sin cambios |
| Despliegue sin dominio | `dpl_B2SJhwBPXWk4vemgpHqYzbcHxbvK` (`rt-rma-l271vero6-…`), Ready, bundle `index-DrKw6YvF.js` |
| Bundle | Supabase `pcdnmhzwhzymznojndrn`; API `rt-rma-uat-api-…southamerica-east1.run.app`; una sola clave `sb_publishable_`, ninguna `sb_secret_` ni JWT; «Requisitos por categoría de Repuestos», el ejemplo «Batería × 1», el rechazo de un SKU fijo, el aviso de los específicos anteriores y la nota de la sección 5 presentes; «Agregar un repuesto específico», «solo vigentes y universales», «Elegir el repuesto…» e «Insumos necesarios» ausentes |
| Promoción | 17:20:26 UTC; `rt-rma-uat.vercel.app` sirve `dpl_B2SJhwBPXWk4vemgpHqYzbcHxbvK` y `index-DrKw6YvF.js` (200) |
| Después (focalizada) | Backend `/health` 200 y `GET /api/admin/repair-types/supplies` sin token 401. UAT de solo lectura: 0 repuestos específicos, 3 requisitos por categoría activos en 3 Tipos, 279 productos, stock 1985, categorías activas 19 REPUESTO y 2 INSUMO, 0 incoherencias de Clase: sin cambios |

**Vuelta atrás:** `vercel promote dpl_DLHogieLw2bmTrTtxGwQSLaqBCo4 --scope ismaeldarruizbis-projects` (la sección 17). No hay datos que revertir.

## 19. P-35: nombre completo del Tipo de Reparación en los selectores (publicado el 01/12/2026)

Solo frontend, commit `536ff4e` (rama `fix/uat-repuestos-necesarios`, sobre la sección 18). Sin backend, migraciones, IDs, precios, compatibilidades, workflow, productos, stock, Órdenes ni movimientos. El backend sigue en `rt-rma-uat-api-00049-dux`.

**Problema:** en «Agregar una reparación adicional» y en los demás selectores de trabajos, las opciones agrupadas por Tipo mostraban solo la Variante («Apple — Sin precio para este modelo»). El Tipo estaba solo en el título del grupo, que la lista cerrada y muchos celulares no muestran.

**Cambio:**

- Cada opción dice «Tipo — Variante — precio o su estado», por ejemplo «Cambio de batería — Apple — Sin precio para este modelo».
- Los nombres salen del catálogo (`clase_nombre` y `variante_nombre`, que la API ya envía), sin textos fijos. Un tipo sin clasificar usa su nombre.
- **Selectores alcanzados:** «+ Trabajo», «Nueva definición», reparaciones adicionales, el trabajo de la redefinición y el trabajo inicial del ingreso, más la lista de adicionales elegidas.
- **Textos largos:** el `title` de cada opción repite el texto entero, y el selector de adicionales se achica en su fila sin desbordar.
- **Sin cambios:** el selector «Variante» de Configuración, que está dentro de un Tipo ya elegido; las casillas de las Mesas, que ya muestran el nombre completo; y «Tipo de equipo» del checklist, que no es un Tipo de Reparación.

**Validación:** `catalogo-reparaciones`, `precio-modelo` y `combinacion-trabajo` 27/27 (3 pruebas nuevas de P-35); `requisitos-pieza` sigue en verde; `tsc --noEmit` y `npm run build` sin errores. No se probó en el navegador.

**Publicación** (autorizada el 01/12/2026; mismo procedimiento que las secciones 17 y 18):

```bash
git archive 536ff4e | tar -x -C /tmp/rma-uat-p35
cd /tmp/rma-uat-p35 && vercel link --yes --project rt-rma-uat --scope ismaeldarruizbis-projects && rm -f .env.local
vercel deploy --prod --skip-domain --yes --scope ismaeldarruizbis-projects
# bundle: Supabase y API del UAT, sin claves secretas; «Requisitos por categoría de Repuestos» sigue (incluye la sección 18)
vercel promote <despliegue nuevo> --scope ismaeldarruizbis-projects
```

| Paso | Resultado |
|---|---|
| Anterior (vuelta atrás) | `dpl_B2SJhwBPXWk4vemgpHqYzbcHxbvK` (sección 18) |
| Ramas | `536ff4e` y `d9fba8a` en `origin/fix/uat-repuestos-necesarios`, sin merge a `mvp-v2`. `rt-rma-app` `594b81a` (DEC-AJ-14) en `origin/spec/catalogo-productos-v2` |
| Código | Desde lo publicado en la sección 18 (`d087f2c`, ancestro de `536ff4e`) solo cambian los 4 archivos de P-35; `app/` de `d9fba8a` idéntico al de `536ff4e` |
| Variables | Las mismas 5 `VITE_*` de Production, sin cambios; `.env.local` de `vercel link` borrado antes de construir |
| Despliegue sin dominio | `dpl_BaDrGEkcQgA5CmYpjh44MQqV4yzk` (`rt-rma-igc99fopt-…`), Ready, bundle `index-pWHRkNQS.js` |
| Bundle | Supabase `pcdnmhzwhzymznojndrn`; API `rt-rma-uat-api-…southamerica-east1.run.app`; una sola clave `sb_publishable_`, ninguna `sb_secret_` con valor ni JWT («sb_secret_» y «service_role» solo en el control que los rechaza); el nombre «Tipo — Variante» y el texto de la opción con el precio, con `title`, presentes; de la sección 18 siguen «Requisitos por categoría de Repuestos» y «Batería × 1», y siguen ausentes «Agregar un repuesto específico» e «Insumos necesarios» |
| Promoción | 19:24:45 UTC; `rt-rma-uat.vercel.app` sirve `index-pWHRkNQS.js` (200) |
| Después (focalizada) | Backend `/health` 200 y `GET /api/admin/repair-types/supplies` sin token 401. UAT de solo lectura: 23 Tipos de Reparación, 0 repuestos específicos, 3 requisitos por categoría, 279 productos, stock 1985, 239 movimientos, 4 Órdenes (la última modificación, 19:01:45 UTC, es anterior a la publicación) y 65 migraciones: sin cambios de datos |

No se probó en el navegador: la revisión visual de los selectores queda para el UAT.

**Vuelta atrás:** `vercel promote dpl_B2SJhwBPXWk4vemgpHqYzbcHxbvK --scope ismaeldarruizbis-projects` (la sección 18). No hay datos que revertir.

## 20. P-36: carga inicial de 292 precios Apple (aplicada el 02/12/2026 UTC)

Carga de los precios de reparación por modelo Apple con el importador existente (DEC-AJ-13, Configuración → Importar precios). Sin backend, frontend, migraciones, modelos, compatibilidades ni Tipos. La preparación no escribió nada. La carga se aplicó después, con autorización explícita (resultado al final de la sección). Diagnóstico y decisiones: [`pendientes-producto.md`](pendientes-producto.md), P-36. Herramienta: [`herramientas/precios_apple`](../herramientas/precios_apple/README.md).

Los archivos con datos del negocio están en `datos-catalogo/precios_apple/`, fuera del repositorio. Las horas son UTC del 02/12/2026, que en Argentina sigue siendo el 01/12.

**Preparación:**

| Paso | Resultado |
|---|---|
| Matriz actualizada | Pestaña «Precios APPLE» exportada de nuevo como CSV (`entrada/precios_apple_20261201b.csv`). Idéntica byte a byte a la anterior: SHA-256 `798f6d78…acc6c0`, sin diferencias |
| Catálogo del UAT | Instantánea de solo lectura (`entrada/catalogo_uat_20261202.json`, 00:04:09): 65 migraciones, 36 modelos, 23 Tipos, 0 precios y 433 compatibilidades activas. Igual a la del 01/12 |
| `normalizar` | Con `--formato-importes miles-coma` y las correspondencias confirmadas (`normalizacion_20261202/`). Resultado: 292 `IMPORTABLE`, 38 `REQUIERE_DECISION` y 60 `SIN_EFECTO`. Los archivos importables, pendientes y la matriz son idénticos a los de la corrida anterior |
| Matriz a subir | `matriz_importable.xlsx`, SHA-256 `058bed91…d6ca` (también `.csv`, `b6fa0cbc…5bfb`): 25 modelos por 15 Tipos |
| Vista previa local | La función del importador (`previsualizar`) contra la instantánea: 292 nuevos, 0 actualizados, 0 sin cambio, 0 errores y 0 avisos |
| Verificación contra el UAT | Consulta de solo lectura (`verificar_292.sql`, 00:04:50) de los 292 pares sobre la base viva. Todos los modelos son Apple y vigentes; todos los Tipos son importables; ningún par queda sin compatibilidad activa. Daría 292 nuevos, 0 actualizados y 0 sin cambio, con importes entre $ 13.750 y $ 370.000 |
| Vista previa en el UAT | La hizo el usuario con su sesión de Administración, antes de aplicar. La vista previa no escribe nada (`previsualizar_importacion` no abre transacción) |
| Respaldo | `uat/20261202T000627Z` (`rt-rma-respaldo-db-dssbm`), tomado después de volver a iniciar sesión en `gcloud`. `SHA256SUMS` correcto en local. Manifiesto: 65 migraciones, 85 tablas, 11 Órdenes, 13 versiones de detalle, 0 `precio_tipo_modelo`, 0 `importacion_precio`, 5762 cambios de configuración y 9 cuentas: igual a la línea base. Ensayo en la nube `rt-rma-respaldo-db-d2zhh`: `ENSAYO_RESTAURACION_OK` (85 tablas con sus conteos e integridad, secuencias iguales al manifiesto, 9 cuentas) |
| Línea base de las Órdenes | Solo lectura (`linea_base_uat.sql`, 00:03:36): 11 Órdenes, 13 detalles y 13 versiones (11 MANUAL, 1 OTROS y 1 PENDIENTE). Huellas MD5: `orden` `eb26b44d…`, `detalle` `c749d814…` y `detalle_version` `543655bf…`. 0 precios por modelo, 0 importaciones, 0 cambios PRECIO_MODELO y 5762 cambios de configuración |

**Lo que no se importa:** los 38 registros que requieren decisión. Son 19 NO HAY, 6 falta, 2 CONSULTAR, 2 ceros y 9 precios de la fila «12 - 13 MINI». Tampoco el contenido de las columnas Q y R.

**Órdenes:** la importación escribe solo en `precio_tipo_modelo`, `importacion_precio` y `cambio_configuracion`.

- Sus triggers solo protegen esas tablas: modificación, sin borrado e inmutabilidad.
- Cada versión del trabajo guarda su propio precio y origen (DEC-AJ-12).
- Las 13 versiones actuales no cambian, incluida la que tiene «Precio pendiente»: una Orden toma el precio del catálogo solo cuando se define un trabajo nuevo.
- Se comprueba después con las mismas huellas.

**Aplicación** (cada paso con autorización explícita):

1. **Respaldo:** `uat/20261202T000627Z` ya está tomado y ensayado. Si el UAT cambió antes de aplicar (Órdenes nuevas), se repite: `gcloud run jobs execute rt-rma-respaldo-db --region southamerica-east1 --project rosariotecno-460217 --wait`, `SHA256SUMS` y manifiesto, y el ensayo en la nube (`--args /respaldos/_herramientas/ensayar_restauracion.sh`, desde PowerShell), que tiene que dar `ENSAYO_RESTAURACION_OK`.
2. Repetir la instantánea del catálogo y `normalizar` el mismo día. Tiene que dar 292 importables y `lista_para_vista_previa_uat: true`. Si la matriz o el catálogo cambiaron, se vuelve a revisar.
3. Con un usuario de Administración, en Configuración → Importar precios:
   - subir `matriz_importable.xlsx` y pedir **solo la vista previa**;
   - tiene que dar 292 nuevos, 0 actualizados, 0 sin cambio y 0 errores.
4. «Aplicar».
5. **Verificación:**
   - `verificar_292.sql` tiene que dar 292 sin cambio y 0 nuevos;
   - una fila en `importacion_precio`, con 292 nuevos;
   - 292 cambios PRECIO_MODELO con su `importacion_id`;
   - `linea_base_uat.sql` con las mismas huellas de `orden`, `detalle` y `detalle_version`;
   - una nueva vista previa da 0 cambios.
6. En «+ Trabajo» de una Orden de prueba, comprobar:
   - un modelo con precio, por ejemplo «Cambio de batería — Apple — $ …»;
   - un modelo sin precio, «Sin precio para este modelo».

**Vuelta atrás:**

- **A. Retirar los 292 precios (preferida).** Queda auditada y no toca nada más.
  - Se hace con el editor individual (Tipos de reparación → Precios por modelo) o con `PUT /api/admin/repair-types/{TR}/model-prices`.
  - Los 15 cuerpos están listos en `reversion_20261202/retirar_TR-xxx.json`, con `precio: null`; falta completar `usuario_id`.
  - Resultado: los precios quedan inactivos, porque `precio_tipo_modelo` no admite borrado. Funcionalmente equivale a «sin precio».
  - La fila de la importación y los cambios de auditoría se conservan, porque son inmutables.
  - Las Órdenes definidas mientras los precios estuvieron vigentes conservan el precio que copiaron.
- **B. Restauración completa** con `restaurar.sh` `rma` desde el respaldo previo (`uat/20261202T000627Z` o uno posterior) ([`RESPALDOS.md`](RESPALDOS.md), sección 3). Solo para un daño mayor: pierde todo lo hecho en el UAT después del respaldo.

**Aplicación (02/12/2026, 00:52:08 UTC): GO.**

- Autorizada por el usuario. La vista previa y «Aplicar» los hizo el usuario en Configuración → Importar precios, con `matriz_importable.xlsx`.
- El push de `8f1165f` a `origin/feat/precios-apple-normalizacion` también está autorizado. No hubo merge ni despliegues.
- Antes de aplicar se repitieron, de solo lectura, la línea base y la verificación de los 292 pares (00:14 UTC), sin diferencias en las Órdenes ni en los precios.
- Entre el respaldo y la carga hubo 6 cambios de configuración ajenos a los precios: las Mesas EST-002 y EST-003, de 00:08 a 00:09 UTC. Esos cambios no están en `uat/20261202T000627Z`.

**Verificación posterior, de solo lectura (00:54 UTC):** consultas `verificar_post_importacion.sql`, `verificar_importacion.sql` y `linea_base_uat.sql`, en `normalizacion_20261202/`.

| Control | Resultado |
|---|---|
| Importación | Una sola: `7318108c-0019-46dd-a8b0-5e88305b96a9`, XLSX, `matriz_importable.xlsx`, `USR-001`. 292 nuevos, 0 actualizados y 0 sin cambio |
| Precios | 292 activos y 0 inactivos en `precio_tipo_modelo`. Son exactamente los 292 pares del archivo: ninguno falta y ninguno sobra. Ningún importe es distinto. Una sola fila por par. Suma $ 22.991.228, igual a la verificación previa |
| Validez | Ninguno es de un modelo que no sea Apple o esté de baja. Ningún Tipo es no importable. Ninguno queda sin compatibilidad activa |
| Pendientes | Ninguno de los 48 pares de los 38 registros con decisión pendiente tiene precio. Incluye la fila «12 - 13 MINI» para MOD-0007 y MOD-0011 |
| Auditoría | 292 cambios `PRECIO_MODELO`, campo `precio`, los 292 con la misma `importacion_id`. 292 altas y 0 modificaciones, un usuario, todos a las 00:52:08 UTC. Cada par tiene su cambio (`TR-…/MOD-…`) con el mismo importe |
| Órdenes | Huellas de `orden`, `detalle` y `detalle_version` iguales a la línea base: 11 Órdenes y 13 trabajos. Los precios de los trabajos siguen igual: 11 MANUAL ($ 795.962), 1 OTROS y 1 PENDIENTE |
| Resto del UAT | 36 modelos, 23 Tipos, 433 compatibilidades activas, 279 productos, 245 movimientos y 65 migraciones: sin cambios. Las Mesas EST-002 y EST-003 siguen activas. Los cambios de configuración pasaron de 5762 a 6060: 292 de precios y 6 de las Mesas |
| Idempotencia | Nueva instantánea del catálogo, con 292 precios. La vista previa del importador sobre el mismo `matriz_importable.xlsx` da 0 nuevos, 0 actualizados, 292 sin cambio, 0 errores y 0 avisos, y «Aplicar» no queda habilitado. `normalizar` da 292 `SIN_CAMBIO`. No se volvió a aplicar |
| Funcional | Pruebas locales, sin API ni escrituras: `resolver_precio` del backend sobre la instantánea y `textoOpcionDeTipo` del frontend (ver debajo) |

**Detalle de la prueba funcional:**

- `resolver_precio` del backend sobre la instantánea: los 292 pares dan `CATALOGO_MODELO` con su importe. Los 48 pendientes dan «Precio pendiente» ($ 0).
- `textoOpcionDeTipo` del frontend (texto de P-35) da, por ejemplo:
  - «Cambio de batería — Apple — $ 57.000,00» para el iPhone 11;
  - «Cambio de batería — Apple-express — $ 76.000,00» para el iPhone 12;
  - «Cambio de módulo — Apple — $ 370.000,00» para el iPhone 16 Pro;
  - «Botón home — Apple — $ 36.000,00» para el iPhone 8 Plus;
  - «Sin precio para este modelo» para la cámara frontal del 13 Pro Max (falta) y la batería del 12 Mini (pendiente).

  Los importes coinciden con la matriz.

**Queda por revisar en el navegador:** «+ Trabajo» en una Orden de prueba.

**Recuperación:** se conserva `uat/20261202T000627Z`. Si hay un problema, se informa antes de revertir. La vuelta atrás preferida es retirar los precios (A) y no hay restauración automática.

## 21. P-37: matriz editable de precios (publicada el 02/12/2026 UTC)

Backend y frontend del commit `5a2f7f3` (rama `feat/p37-matriz-precios`, sobre la sección 20). Sin migraciones, sin datos y sin cambios en precios, compatibilidades ni Órdenes. Detalle: [`analisis-pestana-precios.md`](analisis-pestana-precios.md), sección 8.

**Qué se publica:**

- **Backend** (hoy `rt-rma-uat-api-00049-dux`, de `7c24963`):
  - la huella en la vista previa de la importación;
  - `?huella=` y el 409 al aplicar;
  - el bloqueo de las escrituras de precios.

  Desde `7c24963` también cambia `application/importacion_productos.py` (`4df2830`), con la auditoría opcional del script de carga del catálogo. La API no la usa: es inerte para el servicio.
- **Frontend** (hoy `dpl_BaDrGEkcQgA5CmYpjh44MQqV4yzk`, de `536ff4e`):
  - Configuración → Precios;
  - «Importar precios» envía la huella.

**Orden: primero el backend, después el frontend.** Los dos órdenes son seguros, pero este evita un período sin guardar:

- **Frontend nuevo con el backend actual:** la vista previa no trae `huella`, así que la matriz no habilita «Guardar».
- **Backend nuevo con el frontend actual:** funciona igual que hoy, porque la huella es opcional.

**Procedimiento** (cada paso con autorización explícita):

1. **Respaldo del UAT:** respaldo con el Job y ensayo de restauración en la nube ([`RESPALDOS.md`](RESPALDOS.md)).
2. **Backend:**
   - imagen desde `5a2f7f3`;
   - nueva revisión de Cloud Run sin tráfico, con la etiqueta `p37`, la misma plantilla y los mismos secretos que `00049-dux`;
   - comprobaciones:
     - `/health` 200;
     - 401 sin token;
     - `/docs` 404;
     - con la sesión de Administración, la vista previa con `huella` y aplicar con una huella vencida da 409, sobre un Tipo de prueba o sin aplicar cambios reales;
   - después, el tráfico al 100 %.
3. **Frontend:**
   - `git archive 5a2f7f3` y despliegue a Vercel sin dominio (procedimiento de las secciones 17 a 19);
   - control del bundle: las variables del UAT, ninguna clave secreta, y «Precios» y «Matriz de precios» presentes;
   - después, `vercel promote`.
4. **Comprobación funcional con Administración:**
   - Configuración → Precios muestra 36 modelos, 17 Tipos y 292 precios cargados;
   - copiar y pegar un rango y revisar sin guardar;
   - un cambio real solo con autorización;
   - las huellas de las Órdenes de la sección 20 sin cambios.

**Vuelta atrás:**

- Frontend: `vercel promote dpl_BaDrGEkcQgA5CmYpjh44MQqV4yzk`.
- Backend: tráfico al 100 % en `rt-rma-uat-api-00049-dux`.
- No hay datos que revertir. Un guardado hecho desde la matriz se revierte como cualquier importación: retirando esos precios con el editor individual.

### 21.1 Resultado (02/12/2026 UTC, 01/12 en Argentina): publicado

Autorizado por el usuario en dos pasos: el despliegue sin tráfico y, después de la lectura autenticada, el corte. No hubo migraciones, cambios de datos, producción ni Gestión RT.

| Paso | Resultado |
|---|---|
| `business/` | Sincronizado con `rt-rma-app` `678451d` (DEC-AJ-58), commit `d227bc2`. La fuente solo agrega DEC-AJ-58 (44 líneas); además cambia el manifiesto. La verificación contra la fuente y `validate:all` dieron correctas, con las discrepancias al día |
| Contenido | **Frontend:** desde `536ff4e` solo cambian los 7 archivos de P-37. **Backend:** desde `7c24963` cambian P-37, la auditoría opcional de `importacion_productos.py` (`4df2830`, solo la usan los scripts) y scripts administrativos (`ba89b75`, `bdddbd3`, `2323844`); la API no importa ninguno de los dos últimos. **Migraciones y `pyproject.toml`:** sin cambios |
| Ramas | `origin/feat/p37-matriz-precios` en `d227bc2` (incluye `9b99b83`, P-36) y `rt-rma-app` `origin/spec/catalogo-productos-v2` en `678451d`. Sin merge a `mvp-v2` |
| Respaldo previo | `uat/20261202T012933Z` (`rt-rma-respaldo-db-6lkcs`), `SHA256SUMS` correcto. Manifiesto: 65 migraciones, 85 tablas, 11 Órdenes, 13 versiones de detalle, 292 precios, 1 importación, 279 productos, 245 movimientos y 9 cuentas. Ensayo `rt-rma-respaldo-db-vwk5g`: `ENSAYO_RESTAURACION_OK` |
| Backend sin tráfico | `rt-rma-uat-api-00052-gev` (`5a2f7f3`, etiqueta `p37`), compilación `0cdec464`. La plantilla es igual a la de `00049-dux` salvo la imagen: 19 variables (2 de secretos), recursos, cuenta de servicio, concurrencia y escala |
| Dependencias | Iguales a la compilación de `00049-dux` (`0980ff9b`) salvo `cryptography`, de 50.0.2 a 51.0.0 (los requisitos son mínimos, no fijos). `test_autenticacion.py`, con ES256 y JWKS, dio 39 de 39 con 51.0.0 |
| Humo por la etiqueta | `/health` 200. Sin token o con uno inválido, 401, también en la vista previa y la aplicación de precios. `/docs` y `/openapi.json` 404. CORS solo del frontend del UAT. Arranque sin errores |
| Lectura autenticada | El usuario corrió `medir_api.py` con Administración contra la etiqueta: los 9 endpoints dieron 200 en 2 repeticiones, más la descartada, con medianas de 0,184 a 0,333 s |
| Corte del backend | 01:44:06 UTC, `00052-gev` al 100 %. Por la URL del servicio y por la regional que usa el frontend: `/health` 200, 401 sin token, `/docs` 404 y CORS correcto. Ningún error ni 5xx desde el corte |
| Frontend sin dominio | `dpl_PYzX4EAq8JHSvFLedReRQMSaYbfm` (`rt-rma-hplsltfyb-…`), Ready. `git archive 5a2f7f3`, `vercel link --project rt-rma-uat` y `.env.local` borrado. Las mismas 5 `VITE_*` de Production, sin cambios recientes |
| Bundle `index-nduW7zps.js` | Supabase `pcdnmhzwhzymznojndrn` y la API `rt-rma-uat-api-20178227259.southamerica-east1.run.app`. Una sola clave `sb_publishable_`; ninguna `sb_secret_` con valor ni JWT; «service_role» solo en el control que lo rechaza. Están la sección «Precios» con su regla de permisos, «Matriz de precios», «Resumen de cambios», «Historial de la celda», la huella y `CONFLICTO_CONCURRENTE`. Siguen «Importar precios», «Requisitos por categoría de Repuestos» y «Sin precio para este modelo» |
| Promoción | 01:46:21 UTC. `rt-rma-uat.vercel.app` sirve `index-nduW7zps.js` (200) |
| Datos, de solo lectura después | Siguen 292 precios activos, que son exactamente los aprobados (suma $ 22.991.228). Una sola importación, `7318108c…`, con 292 altas en la auditoría. Ningún precio pendiente cargado ni ninguno sin compatibilidad. Las huellas de `orden`, `detalle` y `detalle_version` son iguales: 11 Órdenes y 13 trabajos. Siguen 279 productos, 245 movimientos, 433 compatibilidades, 36 modelos, 23 Tipos y 65 migraciones; las Mesas EST-002 y EST-003, activas |
| Matriz con los datos reales | Calculada con `matrizDePrecios.ts` sobre una instantánea de solo lectura: 36 modelos por 17 Tipos. 292 celdas cargadas, 141 compatibles sin precio y 179 no compatibles (deshabilitadas); 292 + 141 = 433 compatibilidades |
| Permisos en el UAT | **Editar y guardar:** `PRECIOS_GESTIONAR`, predeterminado de Administración. **Ver de solo lectura:** Coordinación RMA y Recepción (`TIPO_REPARACION_CONSULTAR` predeterminado, más `MODELO_EQUIPO_CONSULTAR` configurado con Administración, Coordinación RMA y Recepción). **Técnico:** no la ve. **Historial:** Administración |

**Pendiente:** la validación visual con una sesión de Administración:

- consultar la matriz;
- editar una celda sin guardar;
- copiar y pegar un rango;
- revisar los cambios;
- descartarlos, sin guardar precios reales.

**Vuelta atrás, juntos o por separado (son compatibles entre sí):**

```bash
gcloud run services update-traffic rt-rma-uat-api --region southamerica-east1 --project rosariotecno-460217 --to-revisions rt-rma-uat-api-00049-dux=100
vercel promote dpl_BaDrGEkcQgA5CmYpjh44MQqV4yzk --scope ismaeldarruizbis-projects
```

No hay datos que revertir. La etiqueta `p37` queda en `00052-gev`.

## 22. P-37, ajuste: orden de la planilla (publicado el 02/12/2026 UTC)

**Solo frontend**, commit `95d9b60` (rama `feat/p37-matriz-precios`, sobre la sección 21). Solo cambia `matrizDePrecios.ts`: el orden de filas y columnas de la matriz. El backend `rt-rma-uat-api-00052-gev` no cambia. No hay migraciones ni datos. Detalle: [`analisis-pestana-precios.md`](analisis-pestana-precios.md), sección 9.

**Procedimiento** (con autorización): el de la sección 21, paso 3.

1. `git archive 95d9b60`, `vercel link --project rt-rma-uat` y borrar `.env.local`.
2. `vercel deploy --prod --skip-domain`.
3. Control del bundle:
   - las mismas variables del UAT;
   - ninguna clave secreta;
   - `ORDEN` visible por los códigos `TR-013` y `MOD-0002` al principio de las listas.
4. `vercel promote`.
5. Comprobación de solo lectura: los 292 precios y las huellas de las Órdenes de la sección 21.1.
6. Validación visual con Administración: el orden de filas y columnas igual a la planilla, más las pruebas de la sección 21.1, sin guardar.

**Vuelta atrás:** `vercel promote dpl_PYzX4EAq8JHSvFLedReRQMSaYbfm --scope ismaeldarruizbis-projects` (la sección 21). No hay datos que revertir.

### 22.1 Resultado (02/12/2026 UTC): publicado

Autorizado por el usuario. Solo frontend; el backend sigue en `rt-rma-uat-api-00052-gev` al 100 %. No hubo migraciones, datos, producción ni Gestión RT.

| Paso | Resultado |
|---|---|
| Ramas | `origin/feat/p37-matriz-precios` en `b9470a0` (`95d9b60` y su documentación). `rt-rma-app` `origin/spec/catalogo-productos-v2` en `620176e` (D-58.8). Sin merge a las ramas principales |
| `business/` | Copia intacta de `620176e` (16 archivos), verificada contra la fuente y con el manifiesto |
| Contenido | Desde lo publicado (`5a2f7f3`) solo cambia `app/frontend/src/features/configuracion/matrizDePrecios.ts` |
| Frontend sin dominio | `dpl_F6UjDmKfcwUHCwTkQZk9V7kW1Ltf` (`rt-rma-kqz7ycp2j-…`), Ready. `git archive 95d9b60` y `.env.local` borrado. Las mismas 5 `VITE_*` de Production, sin cambios |
| Bundle `index-DhquYwgw.js` | Supabase `pcdnmhzwhzymznojndrn` y la API `rt-rma-uat-api-20178227259.southamerica-east1.run.app`. Una sola `sb_publishable_`; ninguna `sb_secret_` con valor ni JWT. Las listas del orden compiladas, iguales a la planilla: columnas `TR-013` … `TR-026` (15) y filas `MOD-0002` … `MOD-0011` (27). Siguen «Matriz de precios», «Resumen de cambios», «Importar precios» y `CONFLICTO_CONCURRENTE` |
| Promoción | 02:32:37 UTC. `rt-rma-uat.vercel.app` sirve `index-DhquYwgw.js` (200) |
| Orden con los datos reales | Calculado con el código publicado sobre una instantánea de solo lectura. Las 15 columnas, en el orden de la planilla; TR-028 y TR-030 al final. Las 27 filas, en el orden de la planilla, con iPhone 12 Mini y 13 Mini separados y consecutivos (posiciones 26 y 27). Al final: iPhone 8, 16e, 17, 17 Air, 17 Pro, 17 Pro Max, 17e, SE 2020 y SE 2022 |
| Filtros | Conservan el orden. Por ejemplo, «pro» devuelve 11 Pro, 11 Pro Max, 12 Pro… en el orden de la planilla, y «Cambio de batería» deja Apple y Apple-express separadas |
| Datos, de solo lectura | 292 precios activos, que son exactamente los aprobados (suma $ 22.991.228). Una sola importación. Ninguno sin compatibilidad ni pendiente cargado. Las celdas no cambian: 292 cargadas, 141 sin precio y 179 no compatibles. Las huellas de `orden`, `detalle` y `detalle_version` son iguales: 11 Órdenes y 13 trabajos. Siguen 279 productos, 245 movimientos, 433 compatibilidades, 36 modelos y 23 Tipos |

Ninguna anomalía.

**Pendiente:** la validación visual final con Administración:

- el orden de filas y columnas igual a la planilla;
- consultar la matriz;
- editar una celda sin guardar;
- copiar y pegar un rango;
- revisar los cambios;
- descartarlos, sin guardar precios reales.

**Vuelta atrás:** `vercel promote dpl_PYzX4EAq8JHSvFLedReRQMSaYbfm --scope ismaeldarruizbis-projects`. Es la sección 21: la misma matriz sin el orden de la planilla. No hay datos que revertir.

## 23. P-37, corrección: la celda activa queda a la vista (publicada el 02/12/2026 UTC; validación aprobada)

**Solo frontend**, commit `a3ae3d7` (rama `feat/p37-matriz-precios`, sobre la sección 22). Cambian `MatrizPrecios.tsx` y `matrizDePrecios.ts`: el desplazamiento de la matriz al navegar. El backend `rt-rma-uat-api-00052-gev` no cambia. No hay migraciones ni datos. Detalle: [`analisis-pestana-precios.md`](analisis-pestana-precios.md), sección 10.

**Procedimiento** (con autorización): el de la sección 22, con `git archive a3ae3d7`.

1. Desplegar sin dominio.
2. Control del bundle:
   - las mismas variables del UAT;
   - ninguna clave secreta;
   - `data-celda` y las listas del orden presentes.
3. `vercel promote`.
4. Comprobación de solo lectura: los 292 precios y las huellas de las Órdenes.
5. Validación visual con Administración:
   - navegar con las flechas más allá de los bordes, en las cuatro direcciones, también con filtros;
   - la celda activa a la vista, sin desplazar la página;
   - editar, pegar y revisar sin guardar.

**Vuelta atrás:** `vercel promote dpl_F6UjDmKfcwUHCwTkQZk9V7kW1Ltf --scope ismaeldarruizbis-projects` (la sección 22). No hay datos que revertir.

### 23.1 Resultado (02/12/2026 UTC): publicado

Autorizado por el usuario. Solo frontend; el backend sigue en `rt-rma-uat-api-00052-gev` al 100 %. No hubo migraciones, datos, producción ni Gestión RT.

| Paso | Resultado |
|---|---|
| Rama | `origin/feat/p37-matriz-precios` en `f9d5b14` (`ef02af0`, `a3ae3d7` y `f9d5b14`). Sin merge a `mvp-v2` |
| `business/` | Sigue siendo la copia intacta de `rt-rma-app` `620176e`, verificada contra la fuente |
| Contenido | Desde lo publicado (`95d9b60`) solo cambian `MatrizPrecios.tsx` y `matrizDePrecios.ts` |
| Frontend sin dominio | `dpl_CgUypXbSPuMCpZtMGeZVGGwvWwJU` (`rt-rma-63te3p5qg-…`), Ready. `git archive a3ae3d7` y `.env.local` borrado. Las mismas 5 `VITE_*` de Production, sin cambios |
| Bundle `index-yRD9UWR7.js` | Supabase `pcdnmhzwhzymznojndrn` y la API `rt-rma-uat-api-20178227259.southamerica-east1.run.app`. Una sola `sb_publishable_`; ninguna `sb_secret_` con valor ni JWT. Incluye el desplazamiento: el atributo `data-celda`, su selector, `scrollTo` sobre el contenedor y el descuento de la primera columna fija (`tbody th`). Las listas del orden son idénticas a las de la sección 22. Siguen «Matriz de precios», «Resumen de cambios», «Importar precios» y `CONFLICTO_CONCURRENTE` |
| Promoción | 02:49:59 UTC. `rt-rma-uat.vercel.app` sirve `index-yRD9UWR7.js` (200) |
| Datos, de solo lectura | 292 precios activos, que son exactamente los aprobados (suma $ 22.991.228). Una sola importación. Ninguno sin compatibilidad ni pendiente cargado. Siguen 279 productos, 245 movimientos, 433 compatibilidades, 36 modelos, 23 Tipos y 65 migraciones. Las huellas de `detalle` y `detalle_version` son iguales: los precios de los trabajos no cambiaron |
| Orden de la matriz | Con el código publicado sobre una instantánea de solo lectura: las 15 columnas y las 27 filas, en el orden de la planilla; TR-028 y TR-030 al final; 12 Mini y 13 Mini en las posiciones 26 y 27. Celdas: 292 cargadas, 141 sin precio y 179 no compatibles |

**Observación (uso del UAT, ajeno al despliegue):** cambió la huella de la tabla `orden`. La causa:

- A las 02:36:28 UTC, antes de esta promoción y después del control de la sección 22.1, un usuario de Coordinación RMA ejecutó en la aplicación PROC-REP-212 sobre **OR-000026**.
- La Orden quedó `EN_COLA`, versión 27, con los eventos EV-REP-018, EV-REP-027 y EV-SIS-001 y la acción `CONFIRMADA`.
- Los trabajos y sus precios no cambiaron.
- Un despliegue de frontend no escribe datos.
- Huella nueva de `orden` para los controles siguientes: `a5a6083f2c91526b3f47eb401f237637` (11 Órdenes).

**Pendiente:** la validación visual con Administración:

- navegar con las flechas más allá de los bordes, en las cuatro direcciones, también con filtros;
- la celda activa a la vista, sin desplazar la página;
- editar, pegar y revisar sin guardar.

**Vuelta atrás:** `vercel promote dpl_F6UjDmKfcwUHCwTkQZk9V7kW1Ltf --scope ismaeldarruizbis-projects`. No hay datos que revertir.

### 23.2 Validación visual (02/12/2026): aprobada

Un usuario de Administración hizo la validación en `rt-rma-uat.vercel.app`, con el frontend `dpl_CgUypXbSPuMCpZtMGeZVGGwvWwJU` y el backend `rt-rma-uat-api-00052-gev`. Las seis comprobaciones dieron bien:

1. Las flechas desplazan la matriz en horizontal y en vertical cuando corresponde.
2. La celda activa queda siempre a la vista.
3. El encabezado y la primera columna fijos no tapan la selección.
4. La navegación funciona con filtros.
5. La edición, el pegado y la revisión de los cambios siguen funcionando.
6. Se descartaron todos los cambios: no se guardó ningún precio.

**P-37: completado en UAT, validación funcional aprobada.** Incluye la matriz (sección 21), el orden de la planilla (sección 22) y la navegación (sección 23).

**Pendientes independientes** ([`pendientes-producto.md`](pendientes-producto.md)):

- la prueba controlada de guardado real desde la matriz, antes de producción (P-38);
- los 38 registros de precios Apple con decisión comercial pendiente (P-36);
- la extensión a Multimarca (P-39).

## 24. E5-A de la conciliación de inventario: runbook de validación técnica (preparado el 02/12/2026, sin ejecutar)

**Qué valida:** la conciliación (DEC-AJ-59 a 71, `mvp-v2` `d92dd86`) en la infraestructura del UAT, **sin modificar el inventario existente**, salvo la medición de aplicar, que va a un entorno aislado.

**Base:** diseño aprobado ([`ajuste-inventario-pdf-discovery.md`](ajuste-inventario-pdf-discovery.md), §19.4 y §19.10) y traspaso ([`TRASPASO_PRODUCCION_CONCILIACION.md`](TRASPASO_PRODUCCION_CONCILIACION.md)).

**Reglas:**

- **Autorización:** cada paso con efecto externo, con su autorización explícita. Las credenciales, solo en la sesión del operador.
- **Inventario:** ninguna conciliación ni `CONC-0000` en el UAT. Ningún PDF real guardado. Ninguna exclusión creada (no se pueden borrar).
- **Rendimiento:** no se mide con una conciliación real.
- **Constantes:** proyecto `rosariotecno-460217`, región `southamerica-east1`, servicio `rt-rma-uat-api`, Supabase `pcdnmhzwhzymznojndrn`, bucket de documentos `gs://rt-rma-uat-fotos` (`RMA_FOTOS_BUCKET`), respaldos `gs://rt-rma-uat-respaldos`.

### 24.1 Clasificación

| Paso | Dónde | Modifica |
|---|---|---|
| 1. Estado actual | UAT, lectura | Nada |
| 2. Migración | UAT, base | Esquema (aditivo): 5 tablas, triggers, permisos de `rma_backend` y la fila del cerrojo. Ningún dato operativo |
| 3. Versionado del bucket | UAT, recurso GCS | Configuración del bucket |
| 4. Revisión etiquetada | UAT, Cloud Run | Una revisión nueva **sin tráfico** |
| 5. Permisos | UAT, por la etiqueta | Nada (lecturas y rechazos) |
| 6. Almacenamiento privado | UAT, por la etiqueta | **Un objeto sintético** en `conciliaciones/`. Nada en la base |
| 7. Memoria del lector | UAT, por la etiqueta | Nada (vista previa, solo lectura) |
| 8. Rendimiento, bloqueos y concurrencia | **Entorno aislado** | Solo el entorno aislado |
| 9. Integridad del libro | UAT, lectura | Nada |
| 10. Limpieza | UAT bucket y entorno aislado | Borra lo sintético de los pasos 6 y 8 |

### 24.2 Bloqueantes previos

Estado actualizado en 24.6.6.

| # | Bloqueante | Para qué paso | Qué hace falta |
|---|---|---|---|
| B1 | No hay herramienta para los pasos 5 a 7: `medir_api.py` solo hace GET y no sube PDF | 5, 6 y 7 | Un script nuevo de validación (`supabase/scripts/validacion_uat/`), con sesión por rol, contraseña sin eco y PDF sintéticos. Debe negarse a aplicar con `recuento_completo=true` y a crear exclusiones. **Código a autorizar**, con pruebas locales |
| B2 | El lector no informa su pico de memoria | 7 | La métrica de Cloud Monitoring es por minuto y no ve un pico de 1 a 2 s. **Recomendado:** registrar en el log el `ru_maxrss` del proceso lector (cambio de código chico, a autorizar). Sin él, el paso 7 prueba que no hay OOM ni rechazo por memoria, no el margen |
| B3 | No existe el entorno aislado | 8 | Un proyecto Supabase descartable en São Paulo y un **servicio** Cloud Run aparte, no una revisión del UAT. Son recursos nuevos con costo: **autorización de recursos**. También un script de carga sintética y medición (código a autorizar) |
| B4 | P2-11 sin aplicar | 6 | Es el paso 3; el 6 no corre sin él |
| B5 | Sesiones del operador | Todos | `gcloud auth login`, la Supabase CLI y, si hay fase de frontend (24.5), `vercel login` |
| B6 | Las cuatro contraseñas de prueba | 5 | Las tiene el usuario; el script las pide sin eco |

**P2-29 y P2-30 no afectan E5-A:**

- E5-A no usa `00_exportar.sql`, `01_reiniciar.sql` ni `02_restaurar.sql`.
- El respaldo y la recuperación son el Job (`pg_dump` de todo `rma`, sin listas fijas) y `restaurar.sh`.
- La limpieza (paso 10) no toca la base.
- Pasan a ser requisito previo solo si se decide un reinicio del UAT. Antes de E5-B no se prevé ninguno.

### 24.3 Pasos

**Paso 1. Estado actual del UAT respecto de `mvp-v2`** (solo lectura)

| | |
|---|---|
| Recurso | Cloud Run, Vercel y la base, en lectura |
| Procedimiento | `gcloud run services describe rt-rma-uat-api …`: revisión con tráfico (se espera `00052-gev`, de `5a2f7f3`). `vercel inspect rt-rma-uat.vercel.app`: se espera `dpl_CgUypXbSPuMCpZtMGeZVGGwvWwJU` (`a3ae3d7`). `npx -y supabase@3.1.0 db query --remote=pcdnmhzwhzymznojndrn --read-only`: 65 migraciones, 85 tablas, ausencia del esquema `rma_respaldo_reinicio`, y los conteos y huellas de línea base (productos, stock total, movimientos, ingresos `INV-INICIAL`, Órdenes, `cambio_configuracion`) |
| Impacto y datos | Ninguno |
| Respaldo | No requiere |
| Validación | Anotar la línea base; la usan los pasos 2, 9 y 10 |
| Recuperación | No aplica |
| GO / NO GO | GO si la revisión, el despliegue y las 65 migraciones son los esperados. NO GO si hay migraciones o revisiones inesperadas: detenerse e informar |

Diferencia esperada con `d92dd86`:

- **Backend:** la conciliación (API, motor, lector, almacenamiento de documentos), la regla común del ajuste manual (`application/inventario.py`) y `pdfplumber`.
- **Frontend:** la pantalla de Inventario.
- **Migraciones:** solo `20261204000100`.

**Paso 2. Migración `20261204000100`**

| | |
|---|---|
| Recurso | La base del UAT; `gs://rt-rma-uat-respaldos/_herramientas/migraciones/` |
| Procedimiento | **Respaldo con el Job y su ensayo** (sección 14.2, paso 4: `ENSAYO_RESTAURACION_OK`, 65 migraciones, 85 tablas). Después, `db push --dry-run` (**solo** `20261204000100`) y `db push`. Por último, `gcloud storage cp supabase/migrations/20261204000100_conciliacion_inventario.sql gs://rt-rma-uat-respaldos/_herramientas/migraciones/` |
| Impacto | Aditivo. `00052-gev` sigue atendiendo: no usa las tablas nuevas. Los triggers nuevos no cambian su comportamiento: el de `insumo` toma el cerrojo compartido; el de `INV-INICIAL` solo actúa después de una conciliación, y no hay ninguna |
| Datos | Ninguno operativo. Solo la fila única del cerrojo |
| Respaldo | El del Job con su ensayo, inmediatamente antes |
| Validación | 66 migraciones y 90 tablas; la fila del cerrojo existe; los permisos de `rma_backend`; `verificar_integridad()` vacío; `v_conciliacion_inventario` conciliada; los conteos de la línea base iguales; `00052-gev` responde |
| Recuperación | No hace falta revertirla (aditiva y sin uso). Si hubiera daño: restaurar el respaldo (sección 13.2) |
| GO / NO GO | GO si el dry-run muestra solo esa migración y el ensayo dio OK. NO GO ante cualquier otra migración pendiente o una falla del ensayo |

**Paso 3. Versionado del bucket (P2-11)**

| | |
|---|---|
| Recurso | `gs://rt-rma-uat-fotos` (configuración) |
| Procedimiento | Leer el estado: `gcloud storage buckets describe gs://rt-rma-uat-fotos --format="yaml(versioning,lifecycle,soft_delete_policy)"`. Aplicar: `gcloud storage buckets update gs://rt-rma-uat-fotos --versioning` y `--lifecycle-file` con `{"rule":[{"action":{"type":"Delete"},"condition":{"isLive":false,"daysSinceNoncurrentTime":30}}]}`. Verificar que la cuenta de servicio del backend puede crear, leer, listar y borrar objetos (`get-iam-policy`, solo lectura) |
| Impacto | Las fotos y los documentos borrados o reemplazados se conservan 30 días como versiones no actuales (costo de almacenamiento marginal) |
| Datos | Ninguno. La regla de ciclo de vida no toca las versiones vigentes |
| Respaldo | Anotar la configuración previa (el `describe`) |
| Validación | `describe` muestra `versioning.enabled: true` y la regla |
| Recuperación | `gcloud storage buckets update gs://rt-rma-uat-fotos --no-versioning` y quitar la regla (`--clear-lifecycle`) |
| GO / NO GO | GO si la configuración previa coincide con la documentada y si hay autorización de recursos. NO GO si el bucket tiene otra política de retención o reglas que no se conocen |

**Paso 4. Revisión etiquetada sin tráfico**

| | |
|---|---|
| Recurso | Cloud Run `rt-rma-uat-api` |
| Procedimiento | `git archive d92dd86 app/backend` a un temporal. Después, `gcloud run deploy rt-rma-uat-api --source … --no-traffic --tag conc --update-labels commit=d92dd86 --update-env-vars RMA_PDF_LECTURA_AISLADA=1,RMA_PDF_MEMORIA_MB=200`, que hereda la plantilla de `00052-gev`: secretos con versión fijada, `RMA_ENTORNO=uat`, 512 MiB y la cuenta de servicio |
| Humo | Por la URL de la etiqueta: `/health` 200; 401 sin token, también en `/api/inventory/reconciliations/preview`; `/docs` y `/openapi.json` 404; CORS ajeno rechazado. Arranque sin errores, con `pdfplumber` importable. Después, `verificar_escalado_uat.py --esperada rt-rma-uat-api-00052-gev` |
| Impacto | Ninguno para los usuarios: el 100 % del tráfico sigue en `00052-gev` |
| Datos | Ninguno |
| Respaldo | El del paso 2 |
| Validación | La plantilla igual a la de `00052-gev` salvo la imagen y las dos variables; las dependencias iguales salvo `pdfplumber` y `pdfminer.six` |
| Recuperación | `gcloud run services update-traffic rt-rma-uat-api … --remove-tags conc`. La revisión queda sin tráfico ni etiqueta |
| GO / NO GO | GO si el humo da bien. NO GO ante un error de arranque, una variable distinta o un 5xx |

**Paso 5. Permisos con Supabase Auth real** (por la etiqueta; requiere B1 y B6)

| | |
|---|---|
| Recurso | La revisión `conc`, con las cuatro cuentas reales |
| Procedimiento | Con cada rol, `/api/me` informa `INVENTARIO_CONCILIAR` solo a Administración y Coordinación RMA. Administración y Coordinación reciben 200 y Técnico y Recepción 403 en estos endpoints: `GET /api/inventory/reconciliations`, `GET /api/inventory/exclusions`, la vista previa con un PDF sintético, `POST /api/inventory/reconciliations/orphan-documents` **sin** `aplicar` y `GET …/CONC-9999/document` (404 en lugar de 200). Además, la auditoría de Configuración filtrada por `INVENTARIO_EXCLUSION` responde sin 500 |
| Impacto y datos | Ninguno: lecturas, vista previa (no escribe) y rechazos. No se crean exclusiones |
| Respaldo | No requiere |
| Validación | La matriz de 4 roles por 6 operaciones, con el resultado esperado; ninguna escritura en la base (los conteos del paso 1 iguales) |
| Recuperación | No aplica. Si un permiso da distinto: NO GO y analizar (la configuración de permisos del UAT puede tener cambios) |
| GO / NO GO | GO con la matriz completa como se esperaba |

**Paso 6. Almacenamiento privado** (requiere el paso 3 y B1)

| | |
|---|---|
| Recurso | `gs://rt-rma-uat-fotos/conciliaciones/` |
| Procedimiento | Con Administración, por la etiqueta, `POST /api/inventory/reconciliations` con un **PDF sintético**, `recuento_completo=false` y cualquier huella válida, sin clave de idempotencia. El backend guarda el original y rechaza con `CONFIRMACION_REQUERIDA` **sin abrir la transacción** (verificado en el código: `preparar_recuento` guarda antes, y `aplicar_conciliacion` rechaza antes de la transacción). Después, `orphan-documents` sin `aplicar`: el objeto figura en `recientes_conservados` |
| Impacto | Un objeto sintético en el bucket |
| Datos | Ninguno en la base |
| Respaldo | No requiere (no hay datos) |
| Validación | `gcloud storage objects describe gs://rt-rma-uat-fotos/conciliaciones/<sha256>.pdf`: existe, sin acceso público, y `sha256sum` de la copia descargada igual al nombre. Los conteos del paso 1 iguales (ninguna conciliación ni acción) |
| Recuperación | El paso 10 |
| GO / NO GO | GO si el objeto existe con su SHA-256 y la base no cambió. NO GO si el backend no puede escribir (503 `ALMACENAMIENTO…`): revisar los permisos de la cuenta de servicio, sin cambiarlos sin autorización |

**Paso 7. Memoria del backend y del lector en Cloud Run** (requiere B1; B2 recomendado)

| | |
|---|---|
| Recurso | La revisión `conc` |
| Procedimiento | Vista previa, tres veces cada una, con el **PDF real del recuento** (no se guarda) y con uno **sintético de 50 páginas**, de a un pedido por vez. Después, dos vistas previas simultáneas: una tiene que dar `LECTOR_OCUPADO` o esperar, no fallar por memoria |
| Medición | Tiempo de cada vista previa (mediana y máximo). Cloud Monitoring: `run.googleapis.com/container/memory/utilizations` de la revisión `conc`. Registros: ningún «Memory limit exceeded», ningún reinicio de instancia, ningún 5xx. Con B2, el pico del lector en el log |
| Impacto y datos | Ninguno: la vista previa no escribe. El PDF real pasa por la memoria del backend y no se guarda |
| Respaldo | No requiere |
| Validación | Sin OOM ni 5xx. El margen documentado: 512 MiB menos (el backend en reposo más el pico del lector) |
| Recuperación | Si una instancia se cae, el tráfico general no se afecta (la revisión no lo tiene). Ajustar `RMA_PDF_MEMORIA_MB` o la memoria de Cloud Run **solo con decisión** (DEC-AJ-71) |
| GO / NO GO | GO con margen positivo y sin OOM. NO GO si hubo OOM o si el margen no se puede medir y no se acepta medirlo en E5-B |

**Paso 8. Rendimiento, bloqueos y concurrencia** (entorno aislado; requiere B3). **Reemplazado** el 02/12/2026: pasa a la primera conciliación controlada de E5-B, sin entorno aislado (24.6.5)

| | |
|---|---|
| Recurso | El proyecto Supabase descartable y el servicio Cloud Run aislado, en la misma región que el UAT |
| Procedimiento | Las 66 migraciones; una inicialización mínima; 279 productos y su stock sintéticos (como en §19.4); PDF sintéticos. Protocolo de §19.4, tres repeticiones con mediana y máximo: vista previa, aplicación con y sin diferencias, la duración total, y durante la aplicación un ingreso en otro producto y una lectura de Inventario (esperas y 409) |
| Impacto | Solo el entorno aislado. El UAT no se toca |
| Datos | Sintéticos, en el entorno aislado |
| Respaldo | No requiere (descartable) |
| Validación | Los tiempos frente al `lock_timeout` de 5 s; ningún 5xx; el libro conciliado después de cada aplicación |
| Recuperación | Borrar el entorno (paso 10) |
| GO / NO GO | GO si la aplicación de 279 productos con diferencias termina dentro del margen del `lock_timeout` y las operaciones concurrentes esperan o reciben 409 reintentable, sin errores. NO GO si los bloqueos superan el `lock_timeout` en forma sistemática: se rediseña antes de E5-B |

**Paso 9. Integridad del libro de movimientos** (solo lectura, después de los pasos 5 a 7)

| | |
|---|---|
| Recurso | La base del UAT, en lectura |
| Procedimiento | `verificar_integridad()`, `v_conciliacion_inventario` (concilia en todos los productos), conteos y huellas de `movimiento_inventario`, stock total, ingresos `INV-INICIAL` sin vincular, `conciliacion_inventario` (0 filas), `inventario_exclusion` (0 filas) y `accion_usuario` de la conciliación (0) |
| Datos | Ninguno |
| Validación | Iguales a la línea base del paso 1, salvo el uso normal del UAT entre medio (se identifica por fecha y usuario, como en la sección 23.1) |
| Recuperación | Una diferencia atribuible a E5-A: NO GO, detenerse y analizar antes de seguir |
| GO / NO GO | GO si no hay diferencias atribuibles a E5-A |

**Paso 10. Limpieza de lo sintético**

| | |
|---|---|
| Recurso | El objeto del paso 6 y el entorno del paso 8 |
| Procedimiento | **Objeto:** pasadas 24 h, `orphan-documents?aplicar=true` con Administración (lo borra con el cerrojo y queda auditado; se niega si existe `rma_respaldo_reinicio`). Alternativa sin esperar: `gcloud storage rm` del objeto exacto, sin auditoría en la aplicación. **Entorno aislado:** borrar el servicio Cloud Run, su imagen y el proyecto Supabase |
| Impacto | Con el versionado activo, el objeto borrado queda como versión no actual hasta 30 días (y el borrado suave, 7). Es sintético |
| Datos | La limpieza con `aplicar=true` registra una acción de auditoría (no se borra) |
| Validación | `orphan-documents` sin `aplicar` vacío; los recursos aislados ya no existen (`gcloud run services list`, el panel de Supabase) |
| Recuperación | No aplica |
| GO / NO GO | Cierre de E5-A: los criterios de aceptación de §19.10 cumplidos |

### 24.4 Recursos y datos afectados

| Recurso | Cambio | Reversible |
|---|---|---|
| Base del UAT | Migración aditiva (paso 2) | Sí, por restauración; no hace falta |
| Bucket `rt-rma-uat-fotos` | Versionado y regla de 30 días (paso 3); un objeto sintético (pasos 6 y 10) | Sí |
| Bucket `rt-rma-uat-respaldos` | Un respaldo nuevo y la migración en `_herramientas/` (paso 2) | Sí; se conservan |
| Cloud Run `rt-rma-uat-api` | Una revisión sin tráfico con la etiqueta `conc` (paso 4) | Sí |
| Entorno aislado (nuevo) | Proyecto Supabase y servicio Cloud Run (paso 8) | Sí; se borran en el paso 10 |
| Inventario, Órdenes, catálogo y precios del UAT | **Ninguno** | — |
| Vercel | **Ninguno** en E5-A | — |

### 24.5 Fuera de E5-A, cada uno con su autorización

- **Corte del tráfico** a la revisión `conc` y frontend de `d92dd86` (la pantalla de Inventario):
  - la validación de la pantalla con usuarios reales requiere el frontend publicado, porque el CORS del backend solo admite el dominio del UAT;
  - se propone como paso aparte, después de E5-A, con la vuelta atrás de la sección 21 (`00052-gev` y `dpl_CgUypXbSPuMCpZtMGeZVGGwvWwJU`);
  - el backend nuevo es compatible con el frontend actual.
- **E5-B:** los 15 SKU, la fecha efectiva, las exclusiones reales, la habilitación remota de `CONC-0000` (§20.4) y su registro.
- **P2-29 y P2-30**, si se decide un reinicio del UAT.

### 24.6 Actualización del 02/12/2026: B1, B2, paso 1 y B3 (sin ejecutar nada remoto con escritura)

Autorizado: resolver B1 y B2 (sin commit hasta su revisión), el paso 1 solo en lectura y el análisis de B3. **Reemplaza** lo que contradiga de las secciones 24.1 a 24.5.

**Perfil de uso** (aclaración del PO, en el diseño: [`ajuste-inventario-pdf-discovery.md`](ajuste-inventario-pdf-discovery.md), §21):

- un PDF por día durante la estabilización y uno por semana en operación normal;
- unos 279 productos.

Prima la simplicidad. Los controles de atomicidad, concurrencia, idempotencia, seguridad e integridad no se relajan.

#### 24.6.1 Paso 1: diagnóstico de solo lectura

**Base del UAT** (Supabase CLI con `--read-only`, 02/12/2026 ~22:30 UTC):

| Dato | Valor |
|---|---|
| Proyecto | `db-rt-rma` (`pcdnmhzwhzymznojndrn`), `sa-east-1`, `ACTIVE_HEALTHY`, PostgreSQL 17.11 |
| Migraciones aplicadas | 65, la última `20261203000200`. Coinciden con las 65 primeras del repositorio |
| **Migraciones pendientes respecto de `mvp-v2`** | **Solo `20261204000100_conciliacion_inventario.sql`** |
| Tablas en `rma` | 85; ninguna de la conciliación |
| Esquema `rma_respaldo_reinicio` | No existe: la limpieza de huérfanos con `aplicar` no se bloquea |
| Productos | 279; stock físico 1977, reservado 0 |
| Libro de movimientos | 255 movimientos (el último, 02/12 19:55 UTC); `v_conciliacion_inventario`: **0 productos sin conciliar** |
| Carga inicial | 239 ingresos `INV-INICIAL-2026-11-30` (239 productos, 1985 unidades, cargados el 01/12 16:11-16:12 UTC) y 16 movimientos posteriores |
| Órdenes / cuentas / cambios de configuración | 13 / 9 usuarios de RMA / 6062 |
| `verificar_integridad()` | **No ejecutada:** el rol de la CLI no tiene permiso («permission denied»). Se ejecuta con la sesión administrativa, como en las publicaciones anteriores |
| Otro proyecto de la organización | `rt-rma-db` (Oregón, `us-west-2`), `INACTIVE` (pausado) |

**Cloud Run, buckets y Vercel: no verificados.**

- `gcloud` pide reautenticación (`Reauthentication failed. cannot prompt during non-interactive execution`). No se intentó recuperar credenciales.
- La CLI de Vercel no está instalada en esta sesión.

**Procedimiento para completarlo** (el operador, en una terminal interactiva):

1. `gcloud auth login`.
2. Solo lectura:

   ```bash
   P="--project rosariotecno-460217 --region southamerica-east1"
   gcloud run services describe rt-rma-uat-api $P --format="yaml(status.traffic,status.latestReadyRevisionName)"
   gcloud run revisions describe <revisión con tráfico> $P --format="yaml(metadata.labels,metadata.annotations,spec.containerConcurrency,spec.timeoutSeconds,spec.containers[0].resources,spec.containers[0].image)"
   gcloud storage buckets describe gs://rt-rma-uat-fotos --format="yaml(versioning,lifecycle,soft_delete_policy,iam_configuration)"
   gcloud storage buckets get-iam-policy gs://rt-rma-uat-fotos
   gcloud storage ls --recursive gs://rt-rma-uat-fotos/conciliaciones/ 2>/dev/null | head   # se espera vacío
   npx vercel inspect rt-rma-uat.vercel.app --scope ismaeldarruizbis-projects
   ```

Qué se espera:

| Elemento | Esperado |
|---|---|
| Revisión con tráfico | `00052-gev` (`5a2f7f3`) al 100 % |
| Recursos | 512 MiB, 1 CPU, la concurrencia y la escala documentadas (sección 9) |
| Entorno de ejecución | La anotación `run.googleapis.com/execution-environment`. En primera generación (gVisor) puede no haber cgroup: lo dice el registro de B2 (24.6.3) |
| `rt-rma-uat-fotos` | Sin versionado y con borrado suave de 7 días (P2-11 pendiente) |
| Frontend | `dpl_CgUypXbSPuMCpZtMGeZVGGwvWwJU` (`a3ae3d7`) |

**Diferencia con `mvp-v2` (`8a9d33e`):**

- **Backend:** la conciliación, la regla común del ajuste manual y `pdfplumber`. Con B1 y B2 integrados, también la medición del lector.
- **Frontend:** la pantalla de Inventario.
- **Migraciones:** la de la conciliación.

#### 24.6.2 B1: herramienta de validación (resuelto, sin commit)

[`supabase/scripts/validacion_uat/validar_conciliacion.py`](../supabase/scripts/validacion_uat/validar_conciliacion.py) con [`destinos_validacion.json`](../supabase/scripts/validacion_uat/destinos_validacion.json). Las garantías están en el encabezado del script.

**Destino y credenciales:**

- **Destino:** solo los del registro (hoy, `uat`; producción no está). El backend tiene que ser HTTPS, sin usuario, puerto, ruta ni consulta, y su host exactamente el del UAT o una etiqueta suya (`conc---…`). Se rechaza antes de conectarse.
- **Credenciales:** las contraseñas se piden sin eco, una por cuenta. Los tokens quedan solo en memoria. Se rechaza `sb_secret_`. Nada de eso llega a la consola ni a los resultados (probado).
- **Redirecciones:** no se siguen, para que el token no viaje a otro host.

**Operaciones:**

- **Lectura, por defecto:**
  - salud, rechazo sin sesión y documentación oculta;
  - `/api/me` por cuenta;
  - la matriz de permisos: historial, exclusiones, auditoría de `INVENTARIO_EXCLUSION`, informe de huérfanos, descarga inexistente y vista previa. Lo esperado sale de los permisos que informa `/api/me`, y además se compara con la política predeterminada;
  - los tiempos de la vista previa (mediana y máximo).
- **Escrituras, una por una:** `--escritura almacenamiento` y `--escritura limpieza`. Cada una exige `--confirmar uat/<escritura>` y que el destino la permita. En un destino de producción, además, `--autorizacion-produccion` igual a `RMA_VALIDACION_AUTORIZACION`.
- **Nunca:** aplicar (`recuento_completo` siempre en falso), registrar `CONC-0000` ni crear exclusiones.

**Resultados:**

- un JSON por corrida, **fuera del repositorio** (se rechaza adentro);
- cada operación con su tipo (lectura, escritura o comprobación), la cuenta, lo esperado, lo obtenido, el código de error, el tiempo y la correlación (`X-Request-ID` `val-<corrida>-<n>`);
- sin cuerpos de respuesta: la vista previa y los rechazos pueden citar SKU, nombres o cantidades, así que solo quedan conteos y códigos;
- los recursos sintéticos, con su clave, su SHA-256, la corrida y la hora.

**Pruebas:**

| Archivo | Qué cubre | Resultado |
|---|---|---|
| `tests/test_validar_conciliacion.py` | Destino, URL, salida, confirmaciones, producción, credenciales, lectura por defecto, limpieza | 28 |
| `tests/postgres/test_validar_conciliacion_postgres.py` | De punta a punta con la aplicación real, PostgreSQL, tokens firmados y las cuatro cuentas vinculadas | 3 |

La prueba de punta a punta encontró un error de la propia herramienta (los nombres de los roles en la comparación con la política predeterminada), que se corrigió.

#### 24.6.3 B2: medición del lector (resuelto, sin commit)

**Qué cambia:**

- **El proceso lector:** informa su propio pico de memoria (`ru_maxrss`) al terminar, y el padre registra su código de salida. Los límites (`RLIMIT_DATA`, `RLIMIT_CPU`, tiempo, tamaño, páginas, un lector por instancia) y el resultado no cambian. La respuesta anterior, sin medición, se sigue aceptando.
- **El registro:** una línea JSON por lectura en la salida estandar (`jsonPayload.evento="lectura_pdf_recuento"`), con:
  - `correlacion`: el `X-Request-ID` válido del cliente, la traza de Cloud Run o uno al azar;
  - `resultado` y `codigo` del rechazo;
  - `duracion_ms`, `bytes` y `paginas`;
  - `lector_pico_kb`, `lector_salida` y `lector_limite_kb`;
  - `backend_rss_kb` y `backend_pico_kb`;
  - `contenedor_actual_kb`, `contenedor_pico_kb` y `contenedor_limite_kb`, del cgroup.

  **Nunca** el contenido, las filas, el mensaje del rechazo ni sus detalles (probado con un SKU y un nombre marcados).
- **Por qué un registro propio:** **los `logger.info` de la aplicación no llegan a Cloud Run**, porque el backend no configura `logging` y la raíz queda en WARNING (P2-33). Entre ellos, el «Conciliación … aplicada» que §19.4 daba por existente. La medición usa un registro propio (`rma.medicion`), que no cambia esa configuración.

**Linux, en un contenedor como Cloud Run** (imagen del backend desde una copia limpia, 512 MiB sin swap, 1 CPU, sin red, PDF sintéticos, tres repeticiones):

| Caso | Tiempo | Pico del lector | Backend | Contenedor (pico de cgroup) |
|---|---|---|---|---|
| 313 filas, 11 páginas | 0,88 a 1,09 s | 92 MB | 50 MB | 117 MB |
| 1000 filas, 34 páginas | 1,61 a 1,69 s | 157 MB | 51 MB | 182 MB |
| 1500 filas, 50 páginas (máximo) | 2,21 a 2,50 s | 204 MB | 51 MB | 231 MB |
| Fila ilegible / otro formato (rechazo) | 0,47 a 0,66 s | 61 MB | 51 MB | — |
| Dos lecturas de 50 páginas a la vez | 2,29 s y 4,47 s (la segunda espera) | 204 MB cada una, **nunca juntas** | 53 MB | 233 MB |

**Margen local en el peor caso:** 512 − 233 ≈ 279 MiB.

**Límites de la medición:**

- El «backend» local es un proceso Python sin uvicorn ni conexiones. En Cloud Run el backend real pesa más: **el margen se mide allí** con `backend_rss_kb` y `contenedor_*`.
- El pico del lector incluye bibliotecas compartidas: por eso supera los 200 MiB de `RLIMIT_DATA`, que limita solo los datos.
- En Cloud Run de primera generación (gVisor), `contenedor_*` puede venir vacío. Entonces la memoria total sale de Cloud Monitoring (`run.googleapis.com/container/memory/utilizations`, por minuto) y del registro: ausencia de «Memory limit exceeded» y de reinicios.

**Pruebas:**

| Pruebas | Windows | Linux, en el contenedor |
|---|---|---|
| `tests/test_medicion_lector.py` | 20 | Incluidas en las 83 |
| Pruebas del lector (`test_conciliacion_etapa3`, `test_inventario_pdf`, `test_qa_etapa3_lector_pdf`) | En verde | Incluidas en las 83 |

#### 24.6.4 Prueba de almacenamiento (paso 6), confirmada en local

`test_almacenamiento_guarda_el_pdf_sin_tocar_la_base`, con la aplicación real, la API y PostgreSQL, comprueba:

- el PDF sintético se guarda en `conciliaciones/<sha256>.pdf`;
- la operación se rechaza con `409 CONFIRMACION_REQUERIDA`;
- no hay conciliaciones, líneas, vínculos, movimientos ni acciones nuevos, ni cambios en exclusiones, auditoría o saldos (nueve conteos iguales);
- la clave del objeto es la huella del PDF sintético, cuyos SKU llevan la corrida: se identifica sin ambigüedad.

**Limpieza sin tocar documentos ajenos:**

- La limpieza de la API borra **todos** los huérfanos de más de 24 h. La herramienta solo la aplica si los borrables son **exactamente** los suyos. Si hay uno ajeno, se niega (probado) y el sintético se borra por su clave exacta: `gcloud storage rm gs://rt-rma-uat-fotos/conciliaciones/<sha256>.pdf`.
- La verificación es `--verificar-limpieza <resultado>`: los sintéticos ya no aparecen en el informe.
- Con el versionado activo, el objeto borrado queda como versión no actual hasta 30 días, más 7 de borrado suave. Es sintético; para quitarlo del todo: `gcloud storage rm --all-versions` de esa clave exacta.

**P2-11:** sigue como requisito previo para **documentos reales** (E5-B). En E5-A va antes del paso 6, para validar el almacenamiento con la configuración final.

#### 24.6.5 B3: el entorno aislado

| | A. Local, Docker y PostgreSQL | B. Local con latencia simulada | C. Entorno temporal en GCP y Supabase | D. Recursos aislados existentes |
|---|---|---|---|---|
| **Valida** | Atomicidad, cerrojo, concurrencia, idempotencia, consultas por operación (26 a 33), tiempos de CPU; el lector en Linux con 512 MiB (hecho: §19.3, §19.4 y 24.6.3) | Lo de A, con un viaje a la base simulado (por ejemplo, 5, 20 y 50 ms por consulta con un proxy de latencia) | Tiempos y bloqueos con la red, el pooler y la CPU reales de Cloud Run | — |
| **No valida** | La red y el pooler de Supabase, la CPU y la memoria de Cloud Run | El comportamiento real del pooler y de Cloud Run | Los datos reales del UAT | — |
| **Representatividad** | Baja para tiempos y alta para la lógica | Media: acota el peor caso | Alta | — |
| **Recursos** | Ninguno nuevo | Ninguno nuevo (un contenedor de proxy local) | Un proyecto Supabase, un servicio Cloud Run, secretos, un bucket o prefijo y una imagen | Oregón (`rt-rma-db`, pausado): otra región (no representativa) y datos viejos del UAT, posiblemente personales. **No apto** |
| **Costo** | 0 | 0 | Bajo, pero no nulo: el cómputo de Supabase por hora si el plan no admite otro proyecto gratuito, más Cloud Run y Cloud Build por uso; del orden de pocos dólares por un día, **a confirmar con el plan vigente** | — |
| **Complejidad** | Baja (ya armado) | Baja | Alta: migraciones, Auth, cuentas, secretos y limpieza | — |
| **Riesgo sobre los entornos** | Nulo | Nulo | Bajo, con riesgo de mezclar secretos o dejar recursos | Alto: datos personales |
| **Limpieza** | Borrar las bases `rma_e45_*` | Ídem | Borrar el servicio, la imagen, los secretos y el proyecto | — |

**Recomendación (con el perfil del PO): no crear infraestructura.**

- **Rendimiento:** alcanza lo local (A), más una corrida con latencia simulada (B) si se quiere acotar el peor caso. Con unos 279 productos y como máximo un PDF por día, la aplicación local tardó 1,06 s con 278 ajustes y 33 consultas. Con 20 ms por viaje sumaría unos 0,7 s: queda lejos del `lock_timeout` de 5 s.
- **Paso 8: pasa a E5-B.** Se mide en la **primera conciliación controlada**, con los criterios de abajo. E5-A conserva lo que solo el UAT puede validar sin modificar el inventario: la memoria y la vista previa en Cloud Run, Supabase Auth y el almacenamiento.
- **C** solo se justifica si E5-B muestra tiempos cerca del `lock_timeout`. Sería con una decisión del PO.

**Criterios para medir en la primera conciliación controlada de E5-B:**

| | |
|---|---|
| Antes | Respaldo con el Job y su ensayo, inmediatamente antes. Vista previa sin excepciones y huella revisada. Una ventana de baja actividad avisada a los usuarios (no hace falta detener el uso) |
| Qué se mide | La duración total vista por el cliente; con **B7**, la duración de la transacción y del bloqueo en el servidor; las operaciones de stock concurrentes (esperas y 409) en el registro; y el libro después |
| Aceptación | Aplicada sin 5xx. Transacción **≤ 3 s** con unos 279 productos (margen ante el `lock_timeout` de 5 s). Libro conciliado. Snapshot completo. Historial inmutable. Ninguna operación de stock perdida (a lo sumo 409 reintentables) |
| Si tarda más pero se aplica | Se acepta como observación: con un PDF por día, las operaciones concurrentes reciben 409 reintentable. Se documenta, y se evalúa B o C antes de la operación normal |
| Si falla | Todo o nada: no queda nada aplicado. Se reintenta con la misma clave |
| Si se aplica con datos equivocados | No se borra (es inmutable). Se corrige con otra conciliación o con ajustes manuales auditados. Restaurar es el último recurso |

**B7 (nuevo, recomendado, código a autorizar):** el registro estructurado de la aplicación, como el de B2. Lleva la duración de la transacción, la espera y la tenencia del cerrojo, los productos, los ajustes y la correlación. Sin él, la medición del servidor en E5-B no es posible: el «Conciliación … aplicada» no llega a Cloud Run (P2-33).

#### 24.6.6 Bloqueantes actualizados y GO / NO GO

| # | Estado |
|---|---|
| B1 | **Resuelto**, sin commit: falta la revisión |
| B2 | **Resuelto**, sin commit: falta la revisión |
| B3 | **Reemplazado**: sin entorno aislado; el paso 8 pasa a E5-B (24.6.5) |
| B4 (P2-11) | Pendiente: es el paso 3, con autorización de recursos |
| B5 | `gcloud auth login` pendiente; la CLI de Vercel no está instalada en esta sesión (solo si hay fase de frontend) |
| B6 | Las cuatro contraseñas, al ejecutar |
| B7 | Nuevo, solo para medir en E5-B |
| P2-29 / P2-30 | No afectan E5-A (sección 24.2) |

**Pasos restantes de E5-A:**

| Paso | Recomendación |
|---|---|
| 1 | **GO** para completarlo (Cloud Run, buckets, Vercel), en lectura, en cuanto el operador inicie sesión |
| 2 a 7, 9 y 10 | **GO condicionado** a tres cosas: aprobar e integrar B1 y B2 (que la revisión etiquetada los incluya); completar el paso 1; y autorizar el paso 3 (recursos) y el resto por pasos |
| 8 | **No va en E5-A:** pasa a E5-B |

**Uso de la herramienta en los pasos 5 a 7 y 10:**

```bash
SUPABASE_PUBLISHABLE_KEY=<publicable> app/backend/.venv/Scripts/python supabase/scripts/validacion_uat/validar_conciliacion.py \
  --destino uat --backend https://conc---rt-rma-uat-api-20178227259.southamerica-east1.run.app --salida <fuera del repo>/e5a-lectura.json \
  --pdf-vista-previa <PDF real, solo lectura> --pdf-vista-previa <sintético de 50 páginas> --repeticiones 3   # pasos 5 y 7
... --cuentas administracion --escritura almacenamiento --confirmar uat/almacenamiento --salida <…>/e5a-almacenamiento.json   # paso 6
... --cuentas administracion --escritura limpieza --confirmar uat/limpieza --recursos <…>/e5a-almacenamiento.json           # paso 10, pasadas 24 h
... --cuentas administracion --verificar-limpieza <…>/e5a-almacenamiento.json
```

En Cloud Logging: `jsonPayload.evento="lectura_pdf_recuento"` y `jsonPayload.correlacion` con la corrida.

### 24.7 Actualización del 03/12/2026: B7, diagnóstico completo y orden definitivo

**Aprobado por el PO:**

- B1 y B2;
- B3 sin infraestructura adicional;
- el paso 8 pasa a la primera conciliación controlada de E5-B;
- la memoria y la CPU del UAT siguen como están hasta tener mediciones reales;
- P2-33 sigue como deuda general;
- B7 autorizado.

Perfil de uso: el de 24.6. **Reemplaza** lo que contradiga de 24.1 a 24.6.

#### 24.7.1 B7: medición de la aplicación (implementado)

[`app/application/medicion_conciliacion.py`](../app/backend/app/application/medicion_conciliacion.py): un registro estructurado por aplicación y por `CONC-0000`, **siempre activo**, no solo en el UAT. Reutiliza el registro de mediciones y la correlación de B2.

**Evento:** `jsonPayload.evento="aplicacion_conciliacion"`, con estos campos:

| Campo | Qué mide |
|---|---|
| `correlacion`, `operacion`, `conciliacion` | Identificación: la correlación del pedido, la operación y el código, si llegó a tenerlo |
| `resultado` | `aplicada`, `ya_registrada`, `repetida` (la clave de idempotencia devolvió la respuesta guardada), `rechazada` o `error` |
| `codigo` | Solo el código del rechazo o la clase del error; **nunca el mensaje**, que puede citar SKU |
| `etapa`, `confirmada` | Dónde terminó y si se confirmó la transacción |
| `total_ms` | De punta a punta |
| `lectura_pdf_ms`, `almacenamiento_ms` | Antes de la transacción |
| `espera_cerrojo_ms`, `espera_productos_ms`, `espera_bloqueos_ms` | **Espera** para obtener el cerrojo y los bloqueos de fila de todos los productos |
| `bloqueo_cerrojo_ms`, `bloqueo_productos_ms` | **Retención:** desde que se obtienen hasta la confirmación o la reversión. Incluye la transacción de la clave de idempotencia: la API cierra la medición después de ella |
| `lectura_estado_ms`, `plan_ms`, `documento_ms`, `escritura_ms` | Los tramos dentro de la transacción |
| `transaccion_ms` | El bloque transaccional completo, hasta la confirmación o la reversión |
| `productos`, `movimientos` | Productos conciliados y movimientos generados (0 en `CONC-0000`) |

**Sin cambios de comportamiento:**

- Las reglas, la transacción, el orden de las consultas, el cerrojo, los bloqueos y la idempotencia son los mismos. La medición solo marca tiempos.
- Si la medición falla, se ignora.
- Sin contenido del PDF, SKU, nombres, cantidades, autorizaciones ni credenciales (probado).
- El script de `CONC-0000` emite la suya, con su propia correlación.

**Pruebas:**

| Archivo | Qué cubre | Resultado |
|---|---|---|
| `tests/test_medicion_conciliacion.py` | Con reloj simulado: espera frente a retención, rechazo con solo el código, error, repetida, ya registrada, una medición que falla | 6 |
| `tests/postgres/test_medicion_conciliacion_postgres.py` | Con la API real: aplicada con y sin clave, `repetida` al reintentar; `CONFIRMACION_REQUERIDA` antes de la transacción; `PLAN_CAMBIADO` revertido; **otra sesión retiene el cerrojo 1,5 s**, y la medición separa esa espera (1 s o más) de la retención propia (menor); `CONC-0000` y `ya_registrada` | 6 |

#### 24.7.2 Paso 1 completo (solo lectura, 03/12/2026)

Base: la de 24.6.1. Además:

**Cloud Run** (`rt-rma-uat-api`, `southamerica-east1`):

| Dato | Valor |
|---|---|
| Revisión con tráfico | **`rt-rma-uat-api-00052-gev` al 100 %**, etiqueta `p37`, `commit=5a2f7f3`, imagen `…@sha256:7fa96b4b…` |
| Recursos | 512 MiB, 1 CPU, concurrencia 40, timeout 60 s, **máximo 1 instancia**, sin mínimo, *startup CPU boost*, entorno de ejecución **predeterminado** (sin anotación) |
| Cuenta de servicio | `rt-rma-uat-api@…` |
| Variables | 19: dos secretos con versión fija (la URL de la base y la clave de Auth), `RMA_FOTOS_BUCKET=rt-rma-uat-fotos`, `RMA_AUTH_MODO=supabase`, `RMA_ENTORNO=uat`. **No hay** `RMA_PDF_*`: los valores por defecto son 1 y 200, y el paso 4 los fija explícitos |
| Otras etiquetas vivas | `uat1-eb7be2d` (`00045-vax`) y `val38-3e598b0` (`00047-hey`): revisiones viejas sin tráfico, alcanzables por su URL. La migración es aditiva, así que no las afecta. Retirarlas es parte de P2-10 |

**Buckets:**

| Bucket | Configuración |
|---|---|
| `rt-rma-uat-fotos` | `southamerica-east1`. **Sin versionado y sin ciclo de vida** (P2-11 pendiente). Borrado suave de 7 días. Acceso público bloqueado. Acceso uniforme. 1 objeto; **`conciliaciones/` vacío**. IAM: la cuenta del backend tiene `roles/storage.objectUser` (crea, lee, lista y borra objetos), que alcanza para los documentos y la limpieza **sin cambiar IAM** |
| `rt-rma-uat-respaldos` | Retención de 30 días. Ciclo de vida: borra `uat/` a los 35 días. Borrado suave de 7 días. La cuenta del respaldo puede crear y ver objetos. `_herramientas/migraciones/` tiene 65 migraciones |

**Respaldo:**

- Job `rt-rma-respaldo-db`: las últimas cuatro ejecuciones, correctas. La última copia es `uat/20261202T060019Z`.
- Scheduler `rt-rma-respaldo-diario` (`0 3 * * *`): habilitado.

**Diferencia con `mvp-v2`:**

| | Diferencia |
|---|---|
| Backend | `5a2f7f3` → el código integrado: la conciliación, la regla común del ajuste manual, `pdfplumber`, B2 y B7 |
| Migraciones | 65 → 66 (`20261204000100`) |
| Frontend | No verificado (Vercel no es bloqueante para E5-A); según lo documentado, `dpl_CgUypXbSPuMCpZtMGeZVGGwvWwJU` (`a3ae3d7`) |

**Memoria en Cloud Run: lo que cambia con estos datos.**

- Con **una sola instancia y concurrencia 40**, el lector comparte 512 MiB con todo el tráfico del UAT.
- La revisión etiquetada del paso 4 tiene su propia instancia, sin el tráfico general. La medición del paso 7 da la memoria del backend en reposo más el lector.
- **El margen con tráfico** se observa en la operación: B2 registra el backend y el contenedor en cada lectura.
- Con el entorno predeterminado, `contenedor_*` puede venir vacío. En ese caso valen Cloud Monitoring y la ausencia de «Memory limit exceeded».

**`verificar_integridad()`: cómo ejecutarla sin ampliar permisos.**

- Solo `rma_backend` tiene `EXECUTE`. Por eso falló con el rol de solo lectura de la CLI.
- **No se cambia ningún permiso.** Se ejecuta con la sesión administrativa de la CLI, la misma con la que se aplican las migraciones y que las publicaciones anteriores ya usaron para esto. Va en una transacción de solo lectura y revertida:

  ```sql
  begin transaction read only;
  select * from rma.verificar_integridad();
  rollback;
  ```

  ```bash
  npx -y supabase@3.1.0 db query --remote=pcdnmhzwhzymznojndrn -f <ese archivo>
  ```

  Es decir, **sin** `--read-only`: ese modo usa el rol que no tiene el permiso, y la transacción de solo lectura impide cualquier escritura.
- Alternativa de mínimo privilegio, que no se recomienda: la credencial del backend (`rma_api`, entorno `uat` de `entornos.json`). Obliga a sacar el secreto de Secret Manager.
- **Se ejecuta en el paso 1 del día de E5-A, con autorización.** No se ejecutó ahora.

#### 24.7.3 Orden definitivo de E5-A

Primero, todos los controles y los respaldos. Después, los cambios de menor a mayor alcance, uno por uno.

**Versionado antes que la migración:**

- Son independientes: uno es el bucket y la otra, la base.
- El versionado se revierte al instante y no toca datos. La migración es aditiva, pero solo se deshace restaurando.
- Primero el cambio más reversible. Además, el versionado tiene que estar activo antes de que se escriba cualquier PDF.

| # | Operación | Escribe | GO si |
|---|---|---|---|
| 0 | B1, B2 y B7 integrados en `mvp-v2`, con CI en verde | Repositorio | Hecho |
| 1 | Paso 1 el mismo día (24.6.1 y 24.7.2), con `verificar_integridad()` y la línea base | Nada | Sin diferencias inesperadas y la integridad vacía |
| 2 | Respaldo con el Job y **ensayo de restauración en la nube** | Una copia nueva | `ENSAYO_RESTAURACION_OK` (65 y 85) |
| 3 | Versionado de `rt-rma-uat-fotos` y regla de 30 días (P2-11) | Configuración del bucket | `describe` lo muestra |
| 4 | Migración `20261204000100` (`--dry-run` y después `db push`) y su copia en `_herramientas/` | Esquema aditivo | 66 migraciones, 90 tablas, la fila del cerrojo, integridad vacía, conteos iguales |
| 5 | Respaldo posterior y su ensayo | Una copia nueva | OK con 66 y 90 |
| 6 | Revisión etiquetada `conc`, sin tráfico, con las variables `RMA_PDF_*` explícitas | Una revisión nueva | Humo correcto |
| 7 | B1, solo lectura: permisos (paso 5 original) y vista previa con el PDF real y con uno sintético de 50 páginas (paso 7) | Nada | Matriz correcta, sin OOM y con margen positivo |
| 8 | B1 `--escritura almacenamiento` (paso 6 original) | Un objeto sintético | Guardado, rechazado y la base sin cambios |
| 9 | Integridad (paso 9 original) | Nada | Igual a la línea base |
| 10 | Pasadas 24 h: B1 `--escritura limpieza` y `--verificar-limpieza` | Borra el sintético | Sin sintéticos |
| 11 | Quitar la etiqueta `conc` (opcional) o dejarla para E5-B | — | — |

**Lo que no hace E5-A:**

- No mueve tráfico, no publica el frontend y no aplica conciliaciones.
- El paso 8 original (rendimiento) **no existe** en E5-A.

#### 24.7.4 Primera conciliación controlada (E5-B): medición y criterios

**Qué es «la primera conciliación controlada».** Hay dos operaciones, cada una con su autorización:

1. **`CONC-0000`:**
   - toma el cerrojo y los bloqueos y escribe las líneas y los vínculos, sin ajustes;
   - requiere habilitar la herramienta en remoto (§20.4), **sin autorizar**;
   - B7 la mide igual.
2. **La primera conciliación con un PDF nuevo**, aplicada desde la pantalla. Es la que genera ajustes.

**Antes:**

- un respaldo con su ensayo, inmediatamente antes;
- la vista previa sin excepciones y la huella revisada;
- una ventana de baja actividad avisada, sin detener el uso;
- la línea base del libro.

**Durante y después**, en Cloud Logging:

```bash
gcloud logging read 'resource.type="cloud_run_revision" AND resource.labels.service_name="rt-rma-uat-api" AND (jsonPayload.evento="aplicacion_conciliacion" OR jsonPayload.evento="lectura_pdf_recuento")' --project rosariotecno-460217 --freshness=1d --format=json
```

**Además:**

- los 409, los 5xx y los *timeouts* de otras operaciones de stock en la misma ventana (`httpRequest.status`);
- después, `verificar_integridad()` y `v_conciliacion_inventario`.

**Criterios:**

| Indicador | Orientativo | Cómo se evalúa |
|---|---|---|
| `transaccion_ms` con unos 279 productos | **≤ 3 s, no bloqueante por sí solo** | Junto con lo que sigue |
| `bloqueo_productos_ms` | Menor que el `lock_timeout` de 5 s, con margen | Cuánto quedaron bloqueadas las operaciones de stock |
| `espera_bloqueos_ms` | Cerca de 0 en una ventana tranquila | Si es alto, había operaciones en curso |
| Operaciones concurrentes | A lo sumo 409 reintentables; ningún 5xx ni *timeout* | El impacto sobre el uso normal |
| Integridad | `aplicada` y `confirmada`; el libro conciliado; el snapshot completo; `movimientos` igual a los ajustes del plan | **Bloqueante** |
| Lectura del PDF | Sin OOM; el margen de memoria registrado por B2 | Con el tráfico real |

**Decisión:**

- **Integridad mal:** detenerse e investigar. Se corrige con otra conciliación o con ajustes auditados; restaurar es el último recurso.
- **Integridad bien, pero tiempos altos o 409:** se acepta como observación con un PDF por día. Se documenta, y se evalúa la optimización o B3 (opción C) con el PO antes de la operación normal.
- **Ninguna conciliación adicional solo para medir**, sin autorización.

#### 24.7.5 Bloqueantes restantes

| # | Bloqueante | Para |
|---|---|---|
| — | Integrar B1, B2 y B7 en `mvp-v2`, con CI en verde | E5-A, operación 0 |
| B4 | P2-11 (versionado), con autorización de recursos | E5-A, operación 3 |
| — | Autorizaciones de E5-A por operación (respaldo, migración, revisión etiquetada, almacenamiento, limpieza) | E5-A |
| B6 | Las cuatro contraseñas, al ejecutar B1 | E5-A, operación 7 |
| §20.4 | Habilitar `CONC-0000` en remoto (código, sin autorizar) | E5-B |
| — | Los 15 SKU y la fecha efectiva del recuento | E5-B |
| P2-29 / P2-30 | No afectan E5-A; antes de cualquier reinicio del UAT | — |

### 24.8 E5-A, bloque A: protección del entorno (ejecutado el 03/12/2026 UTC)

**Qué se autorizó y qué no:**

- **Autorizado:** solo el bloque A. Los bloques B (migración y revisión etiquetada) y C (validación técnica) siguen pendientes de autorización.
- **Ensayo de restauración:** el del runbook, en el Job existente, autorizado expresamente por el usuario. Usa un PostgreSQL temporal dentro del contenedor, solo con socket local y borrado al terminar. No se restauró sobre el UAT ni se creó infraestructura.
- **No se usaron** los scripts de reinicio afectados por P2-29 y P2-30.

| Paso | Resultado |
|---|---|
| Diagnóstico (03:35 UTC, lectura) | Proyecto `rosariotecno-460217`. `00052-gev` (`5a2f7f3`) al 100 %, 512 MiB y 1 CPU. 65 migraciones (pendiente solo `20261204000100`), 85 tablas. Sin esquema de reinicio ni ejecuciones del Job en curso. **Igual al diagnóstico anterior** (24.7.2) |
| Línea base del inventario | 279 productos; stock físico 1977, reservado 0; 255 movimientos (el último, 02/12 19:55:26 UTC); el libro concilia (0 productos sin conciliar); 13 Órdenes; 6062 cambios de configuración. Huella de saldos `6b96d09c…`; huella del libro `276ef53f…` |
| `verificar_integridad()` | **0 problemas.** Sesión administrativa de la CLI, en `begin transaction read only … rollback`, con `--yes` para esa sola sentencia. Sin cambiar permisos |
| Respaldo | **`uat/20261203T033549Z`**, ejecución `rt-rma-respaldo-db-hn79m` (03:35:54 UTC, 8,5 s). `SHA256SUMS` verificado en local para los tres archivos (las copias locales se borraron enseguida). Manifiesto: PostgreSQL 17.11, 65 migraciones, 85 tablas, 279 insumos, 255 movimientos, 13 Órdenes, 9 usuarios y 9 cuentas de Auth: **igual a la línea base** |
| Ensayo de restauración | **`ENSAYO_RESTAURACION_OK`**, ejecución `rt-rma-respaldo-db-t4s9x` (03:43:29 UTC). Respaldo con una clave descartable, sin escribir en el bucket; 65 migraciones en el PostgreSQL temporal; `rma` restaurada con las 85 tablas, sus conteos e integridad sin problemas (revertido); secuencias iguales al manifiesto; Auth con 9 cuentas en una base de trabajo |
| P2-11, antes | `rt-rma-uat-fotos`: sin versionado ni ciclo de vida, borrado suave de 7 días, acceso público bloqueado, acceso uniforme, 5 vínculos IAM, metageneración 3, **0 objetos** (el «1» del diagnóstico anterior era el encabezado del listado) |
| P2-11, cambio (03:45:37 UTC) | `gcloud storage buckets update gs://rt-rma-uat-fotos --versioning --lifecycle-file` con `{"rule":[{"action":{"type":"Delete"},"condition":{"isLive":false,"daysSinceNoncurrentTime":30}}]}` |
| P2-11, después | Solo cambiaron `versioning_enabled: true`, la regla (`isLive: false`, 30 días: **nunca borra un objeto vigente**), la metageneración (4) y la hora. **IAM idéntico**, acceso público bloqueado, objetos sin cambios. `rt-rma-uat-respaldos` sin cambios (última modificación, 11/11) |
| Datos después | Los mismos conteos y **las mismas huellas** de saldos y del libro: ningún dato operativo cambió |

**P2-11: resuelto en el UAT.** Producción sigue pendiente (traspaso, sección 6).

**Operaciones remotas realizadas** (todas autorizadas):

- lecturas;
- `verificar_integridad()` en una transacción de solo lectura;
- una ejecución del Job de respaldo;
- una ejecución del Job con el ensayo;
- la actualización de la configuración de `rt-rma-uat-fotos`.

**Hallazgos:**

- En Git Bash, `MSYS_NO_PATHCONV=1` rompe el lanzador de `gcloud`. El ensayo se lanza desde PowerShell, como dice la sección 14.2, y los filtros de `gcloud logging read` se pasan desde Git Bash, porque PowerShell 5.1 les quita las comillas.
- La CLI de Supabase exige `--yes` para cualquier sentencia que no use `--read-only`.
- El ensayo prueba la cadena completa con una clave descartable. Que **esta** copia se descifra con la clave real se prueba aparte, en la máquina de quien la guarda (`RESPALDOS.md`, sección 3). Se recomienda hacerlo antes del bloque B.

**Siguiente:** el bloque B (24.7.3, operaciones 4 a 6: migración, respaldo posterior y revisión etiquetada), con su autorización.

### 24.9 E5-A, bloque B: migración, respaldo posterior y revisión etiquetada (ejecutado el 03/12/2026 UTC)

**Qué se autorizó y qué no:**

- **Autorizado:**
  - la migración `20261204000100`;
  - el respaldo posterior y su ensayo en el Job existente;
  - la revisión `conc` sin tráfico.
- **Requisito para producción:** el descifrado y la restauración de una copia real con la clave privada bajo custodia (`RESPALDOS.md`, sección 3).
- **No se hizo:** el bloque C, cambios de tráfico, Vercel, conciliaciones, `CONC-0000`, exclusiones, cambios de datos o de IAM, ni infraestructura adicional.

**Verificaciones previas (12:41 a 13:00 UTC):**

| Control | Resultado |
|---|---|
| CI | `4c4cf31`: `seguridad` OK. Solo documentación respecto de `84ed778`, con `backend`, `postgres` y `seguridad` OK |
| Entorno | `rosariotecno-460217`, base `pcdnmhzwhzymznojndrn`. `00052-gev` (`5a2f7f3`) al 100 %. Las etiquetas `p37`, `uat1-eb7be2d` y `val38-3e598b0`, sin cambios |
| Código a desplegar | `app/backend` de `origin/mvp-v2` = `4c4cf31` |
| Respaldo previo | `uat/20261203T033549Z` (bloque A, verificado y ensayado), disponible; los datos no cambiaron desde entonces. También está la copia diaria `uat/20261203T060022Z` |
| P2-11 | Sigue aplicado (metageneración 4); el bucket, vacío |
| Línea base | **Idéntica al bloque A.** También se tomó una huella fila por fila de cada una de las 85 tablas de `rma` (12 246 filas) |
| `verificar_integridad()` | 0 problemas (método de 24.7.2) |
| Pendientes | `db push --dry-run`: solo `20261204000100` |
| Compatibilidad de `00052-gev` | Ver «Compatibilidad de la revisión anterior», más abajo |

**Compatibilidad de la revisión anterior:**

- **Prueba local:** el código de `5a2f7f3` corrió contra PostgreSQL local con las 66 migraciones. Se usaron 17 archivos de `tests/postgres` (movimientos, insumos, reservas, compras, lotes, stock mínimo, Órdenes, importación y catálogo de productos, configuración, roles y permisos, permisos de `rma_backend`, cargas iniciales, arranque, VAL-41 e inicialización del UAT).
- **Resultado:** 156 aprobadas y 7 fallidas.
- **Las 7 fallidas** son de `test_inicializacion_uat_postgres.py`, por la salvaguarda de la herramienta de reinicio de `5a2f7f3`. Su lista revisada de tablas dependientes no incluye las tres nuevas, así que se niega sin borrar nada.
- **La API no importa ese script.** `mvp-v2` ya lo actualizó en `4ebc9b8`.
- **Conclusión:** la revisión activa es compatible. Su herramienta de reinicio queda desactualizada, falla de manera segura y no se usa (P2-29 y P2-30).

**Migración (13:01:54 a 13:02:00 UTC):**

- `db push --remote=pcdnmhzwhzymznojndrn --yes`. El primer intento sin `--yes` no aplicó nada: la CLI exige la confirmación en modo agente.
- La migración se copió a `_herramientas/migraciones/`: 66 archivos, con MD5 igual al del repositorio.

**Después de la migración:**

| Control | Resultado |
|---|---|
| Migraciones y tablas | **66** (la última, `20261204000100`) y **90** |
| Tablas nuevas | Las cinco existen. Vacías, salvo la fila `id = 1` del cerrojo. Restricciones, índices y triggers iguales a los de una base local con las 66 migraciones |
| Triggers en tablas existentes | `insumo_cerrojo_conciliacion` (`rma.insumo`) y `movimiento_antes_carga_inicial_cerrada` (`rma.movimiento_inventario`). Sus funciones, `SECURITY DEFINER`. `cambio_configuracion_entidad_check` admite `INVENTARIO_EXCLUSION` |
| Permisos de `rma_backend` | `SELECT` e `INSERT` en las cuatro tablas de datos. En `inventario_exclusion`, `UPDATE` solo de `motivo` y `activo`. En el cerrojo, `SELECT` y `UPDATE (actualizado_en)`. Ningún `DELETE`, ni `UPDATE` en las tres inmutables. `anon` y `authenticated` sin acceso. RLS como el resto del esquema (0 de 90; `rma` no se expone) |
| `INVENTARIO_CONCILIAR` | Sin fila en `rma.permiso`: rige el predeterminado del código (Administración y Coordinación RMA) |
| Datos | **Ninguna de las 85 tablas existentes cambió**, comparando la huella fila por fila. Saldos `6b96d09c…`, libro `276ef53f…`, 255 movimientos y 0 productos sin conciliar. 0 conciliaciones, 0 exclusiones y ningún `CONC-0000` |
| `verificar_integridad()` | 0 problemas |
| `00052-gev` | `/health` 200; 401 sin token; `/docs` 404. Sin errores ni 5xx en los registros |

**Límite:** `/health` no consulta la base, y no hubo pedidos autenticados (requieren B6). La compatibilidad con la base se apoya en la prueba local y en la ausencia de errores en vivo.

**Respaldo posterior:**

- **Copia:** `uat/20261203T130359Z`, ejecución `rt-rma-respaldo-db-r5fkn` (13:04:04 UTC).
- **`SHA256SUMS`:** verificado para los tres archivos. Las copias locales se borraron.
- **Manifiesto:** PostgreSQL 17.11, 66 migraciones y 90 tablas con los mismos conteos que la base; 18 secuencias; 9 cuentas y 9 identidades de Auth.

**Ensayo de restauración:** **`ENSAYO_RESTAURACION_OK`**, ejecución `rt-rma-respaldo-db-q8jj8` (13:05:12 UTC).

- 66 migraciones aplicadas en el PostgreSQL temporal.
- `rma` restaurada con 90 tablas, sus conteos e integridad sin problemas (revertido).
- Secuencias iguales al manifiesto.
- Auth: 9 cuentas.

**Revisión etiquetada:**

| Dato | Valor |
|---|---|
| Revisión | **`rt-rma-uat-api-00054-xal`**, etiqueta `conc`, `commit=4c4cf31` |
| URL | `https://conc---rt-rma-uat-api-nszqooxxla-rj.a.run.app` |
| Imagen | `…/cloud-run-source-deploy/rt-rma-uat-api@sha256:4db073d87074497afd6c922c1c2387911cc3aa27b7c59c1781e55409c336ae0f`, construcción `92cc11aa` |
| Código fuente | El que subió la construcción coincide con `4c4cf31:app/backend`: 561 archivos, sin diferencias salvo el fin de línea (CRLF por `core.autocrlf=true` en Windows, inocuo) |
| Plantilla | Igual a `00052-gev` salvo la imagen, la etiqueta `commit` y `RMA_PDF_LECTURA_AISLADA=1` y `RMA_PDF_MEMORIA_MB=200`. Iguales: 512 MiB, 1 CPU, concurrencia 40, máximo 1 instancia, `startup-cpu-boost`, timeout 60 s, la cuenta de servicio y las 19 variables, con los secretos en la versión 1 |
| Arranque | Sonda TCP correcta al primer intento; sin errores. El backend no termina de arrancar sin conectarse a PostgreSQL; la base muestra una conexión nueva de `rma_api` a las 13:10:26 |
| Humo | `/health` 200. 401 sin token en los endpoints de la conciliación (`GET` del historial, las exclusiones y el documento; `POST` de la vista previa, la aplicación, `orphan-documents` y las exclusiones), en `/api/orders`, `/api/admin/products`, `/api/me` e `/api/inventory`. Una ruta inexistente da 404, así que las rutas de la conciliación existen. `/docs`, `/redoc` y `/openapi.json`, 404. CORS: un origen ajeno da 400 y el del UAT, 200. Ninguna escritura |
| B2 y B7 | Los módulos `core/medicion.py`, `core/correlacion.py`, `integraciones/memoria.py` y `application/medicion_conciliacion.py`, en la imagen. Sus eventos se verán en el bloque C |

**Tráfico efectivo:** `00052-gev` al **100 %** (`p37`). Sin tráfico: `00054-xal` (`conc`), `00045-vax` (`uat1-eb7be2d`) y `00047-hey` (`val38-3e598b0`).

**Datos al final (13:13 UTC):** las 90 tablas, iguales a las de inmediatamente después de la migración.

**Operaciones remotas** (todas autorizadas):

- lecturas;
- `verificar_integridad()` dos veces, en solo lectura;
- `db push`;
- la copia de la migración a `_herramientas/`;
- dos ejecuciones del Job (respaldo y ensayo);
- la construcción y la revisión `conc`.

**Recuperación disponible:**

- **La revisión:** `--remove-tags conc` la deja sin etiqueta ni tráfico.
- **La migración:** es aditiva y no tiene uso; si hiciera falta, restaurar `uat/20261203T033549Z` (sección 13.2).

**Siguiente:** el bloque C (24.7.3, operaciones 7 a 10, con B1 y las cuatro contraseñas, B6), con su autorización.

### 24.10 E5-A, bloque C: validación técnica (ejecutado el 03/12/2026 UTC)

**Qué se autorizó y qué no:**

- **Autorizado:**
  - B1 con las cuatro cuentas reales;
  - la única escritura `almacenamiento` (PDF sintético, `recuento_completo=false`);
  - las vistas previas, con el PDF original solo por vista previa;
  - la concurrencia representativa;
  - la limpieza del sintético.
- **No se hizo:** conciliaciones, `CONC-0000`, exclusiones, cambios de datos, permisos, IAM, tráfico o Cloud Run, Vercel, ni infraestructura adicional.

**Cómo se ejecutó:**

- El operador corrió en su terminal un script de una sola sesión, fuera del repositorio. Pide sin eco la clave publicable y las cuatro contraseñas, y las mantiene solo en memoria.
- El script ejecuta B1 (`validar_conciliacion.py`) contra `conc`. Con las mismas sesiones hace también:
  - el detalle del PDF original;
  - la concurrencia;
  - las lecturas autenticadas en la revisión anterior;
  - el acceso directo a la API de datos de Supabase.
- Los resultados son JSON sin cuerpos de respuesta ni credenciales. Corrida B1 `20261203190041b74c85`, de 19:00:41 a 19:01:51 UTC.

**Verificaciones iniciales (14:22 UTC):**

- 66 migraciones y 90 tablas; integridad con 0 problemas.
- `uat/20261203T130359Z` disponible; P2-11 activo, con el bucket vacío.
- `00052-gev` al 100 %; `00054-xal` (`conc`, `4c4cf31`, imagen `4db073d8…`) sin tráfico.
- CI de `06b2a29` (`seguridad`) en verde.
- Nueva línea base: el UAT estaba en uso; ver «Datos», más abajo.

**Autenticación y permisos (B1, 55 de 55 como se esperaba):**

| Cuenta | `/api/me` | Conciliaciones |
|---|---|---|
| `administracion` (`ADMIN-001`, los cuatro roles) | 200, `INVENTARIO_CONCILIAR` | 200 en el historial, las exclusiones, la auditoría de exclusiones, el informe de huérfanos y la vista previa; 404 `NO_ENCONTRADO` en la descarga inexistente |
| `coordinacion` (`COORD-001`) | 200, `INVENTARIO_CONCILIAR` | Igual que Administración |
| `recepcion` (`RECEP-001`) | 200, sin el permiso | 403 `ROL_NO_AUTORIZADO` en las seis operaciones |
| `tecnico` (`TECH-001`) | 200, sin el permiso | 403 `ROL_NO_AUTORIZADO` en las seis operaciones |

- **Sin sesión:** 401 `NO_AUTENTICADO`; `/docs`, 404.
- **Permisos:** las cuatro cuentas coinciden con la política predeterminada.
- **Acceso directo por la API de datos de Supabase** (clave publicable, con y sin token de Administración o Técnico): rechazado en los 10 intentos.
  - `rma` no está expuesto (406 `PGRST106`).
  - En `public` no existen las tablas (404 `PGRST205`).
- **Revisión anterior (`p37` = `00052-gev`), con las cuatro cuentas:** `/api/me`, `/api/orders`, `/api/inventory` e `/api/inventory/movements` dieron 200 en las 16 lecturas.
  - Esa versión no informa `INVENTARIO_CONCILIAR`, como se espera.
  - Además, entre las 13:24 y las 18:36 UTC el uso real del UAT corrió sobre `00052-gev`, con el esquema nuevo y sin errores: Órdenes, pagos, reservas, consumos y el alta de un producto, que pasa por el trigger del cerrojo.

**Desviación operativa autorizada por el PO:**

- **Qué pasó:** la contraseña de `RECEP-001` la restableció `USR-001` a las 18:58:37 UTC y la cambió el propio usuario a las 18:59:30, auditado en `cambio_configuracion` (`USUARIO`, `contrasena`).
- **Por qué:** fue para recuperar el acceso a la cuenta existente, no para superar una prueba.
- **Roles y permisos intactos:** `rol` (4), `usuario_rol` (15) y `permiso` (30) tienen la misma huella fila por fila que en la línea base, y `/api/me` siguió informando solo `RECEPCION`.

**Almacenamiento privado:**

- **Objeto:** `conciliaciones/7ad5c7f8494395adca136818bb9d497decbe83a4d0f6bbfd6ca45d6b0a8e6b27.pdf`, generación `1796324511713071`, 2120 bytes, creado a las 19:01:51.
- **SHA-256:** el de la copia descargada es igual a su nombre y al registrado por B1.
- **Privacidad:** la política del bucket no tiene `allUsers` ni `allAuthenticatedUsers`, y el acceso público da 403.
- **Rechazo:** la aplicación respondió 409 `CONFIRMACION_REQUERIDA`.
  - El evento B7 dice `rechazada`, etapa `confirmacion`, sin transacción: lectura 659 ms, almacenamiento 294 ms, total 969 ms.
  - Sin conciliaciones (0 antes y 0 después), sin movimientos ni acciones en la ventana de la prueba.
  - El cerrojo conserva la hora de la migración: nunca se tomó en forma exclusiva.

**Vistas previas** (todas 200 y `aplicable: false`; 280 líneas, que son los productos del UAT en ese momento):

| PDF | Páginas | Vista previa (mediana / máximo) | Lectura (B2) | Excepciones |
|---|---|---|---|---|
| Sintético de B1 (3 filas) | 1 | 1,1 / 1,3 s | 0,6 a 0,8 s | `CARGA_INICIAL_SIN_REGISTRAR` y los SKU ficticios |
| Sintético de 313 filas | 11 | 2,1 / 2,5 s | 1,5 s | Ídem (313) |
| Sintético de 1000 filas | 34 | 4,2 / 5,0 s | 3,5 s | Ídem (1000) |
| Sintético de 50 páginas (1500 filas) | 50 | 5,6 / 5,7 s | 4,8 a 5,0 s | Ídem (1500) |
| **Original** del recuento del 30/11 | **10** | 3,3 / 3,4 s | 2,4 a 2,7 s | **35:** `CARGA_INICIAL_SIN_REGISTRAR` (1) y `SKU_DESCONOCIDO` (34: los 15 pendientes y los 19 servicios). **Esperadas**; no se resolvieron |

El original, en la API: 10 páginas, 313 filas, 2106 unidades, 313 SKU distintos, formato `LISTA_DE_PRECIOS` y fuente `PDF_RECUENTO`. Es lo mismo que en local (sección 16.2 del diseño). La vista previa no lo guarda: el bucket solo tuvo el sintético.

**Memoria en Cloud Run** (B2, en `lectura_pdf_recuento`; 24 eventos con la correlación de cada pedido; MiB):

| Medida | Tipo | Valor |
|---|---|---|
| Backend en reposo, al arrancar | RSS instantánea | 130 |
| Pico del backend en toda la corrida | Pico medido (`ru_maxrss`) | 142,2 |
| Pico del lector, PDF original | Pico medido del proceso hijo | 142,2 |
| Pico del lector, 1000 filas | Pico medido | 158,9 |
| Pico del lector, 50 páginas (el máximo que admite) | Pico medido | **205,3** |
| Contenedor | Instantáneo después de cada lectura (`memory.current`) | 143 a 239 |
| Pico del contenedor | `memory.peak` | No disponible (entorno de ejecución predeterminado, como se preveía en 24.7.2) |
| Cloud Monitoring (`container/memory/utilizations`, p99 por minuto) | Muestreo | Máximo 31 % (~159 MiB). El muestreo no ve los picos de 2 a 5 s del lector |
| **Peor caso estimado** (pico del backend + pico del lector de 50 páginas, simultáneos) | Estimación | **347,5 de 512 → margen de unos 165 MiB (32 %)** |

- **Lector:** el proceso hijo arranca con `spawn`, así que no comparte páginas con el backend y los picos se suman. Todas las lecturas terminaron con salida 0 y en modo aislado.
- **El límite de 200 MiB** es `RLIMIT_DATA` (segmento de datos), no la RSS. Por eso la RSS de 205 MiB del de 50 páginas no lo superó.
- **Sin OOM ni reinicios:** ningún «Memory limit exceeded», reinicio, error ni 5xx en `conc` desde el despliegue. Una sola instancia arrancó a las 19:00:42, porque la revisión había escalado a cero; eso explica los 8,2 s del primer `/health`.

**Concurrencia** (perfil esperado: un PDF por día):

| Prueba | Resultado |
|---|---|
| Dos vistas previas del original a la vez (Administración y Coordinación) | Las dos 200. El semáforo serializó las lecturas: 3,5 s y 6,0 s. La segunda esperó unos 2,5 s; nunca llegó a los 15 s de `LECTOR_OCUPADO` |
| Vista previa de 50 páginas, en paralelo con `GET /api/inventory` y el historial | 200 en 5,8 s; las lecturas, 200 en 0,6 y 0,2 s, sin esperar al lector |
| Vista previa del original inmediatamente después | 200 en 3,1 s |

**Limpieza:**

- `gcloud storage rm` del objeto exacto **con su generación** (19:09:37), el procedimiento alternativo del paso 10. El informe de huérfanos de la aplicación no borra antes de 24 h.
- Después: 0 objetos, vigentes o no vigentes. Al borrar por generación no queda una versión no vigente, así que la regla de 30 días no interviene.
- Queda **solo en el borrado suave** del bucket (7 días, hasta alrededor del 10/12/2026 19:09 UTC) y después se purga sin intervención.
- Sin auditoría en la aplicación, por ser el borrado directo.

**Datos:**

- **El UAT estuvo en uso durante el día.** Entre la línea base (14:23) y el final cambiaron Órdenes (16 a 20), movimientos (259 a 261), stock (1975 a 1974), un producto nuevo (`INS-290`, `USR-002`, 14:52), sus cambios de configuración y las dos contraseñas. Todos están identificados por usuario y hora, y todos son anteriores a la corrida (el último, a las 18:59:30).
- **En la ventana de E5-A** (18:59:45 a 19:05): 0 acciones, 0 movimientos, 0 cambios de configuración.
- **De la limpieza al final:** ninguna de las 90 tablas cambió.
- **Al final:** 0 conciliaciones, líneas, vínculos y exclusiones; ningún `CONC-0000`; el libro concilia; `verificar_integridad()` con 0 problemas.

**Tráfico al final:** `00052-gev` al **100 %** (`p37`). Sin tráfico: `00054-xal` (`conc`), `00045-vax` y `00047-hey`. La configuración de `conc` no cambió.

**Operaciones remotas:**

- lecturas, incluido Cloud Monitoring;
- `verificar_integridad()` en solo lectura;
- la corrida del operador (lecturas, vistas previas y una escritura sintética);
- el borrado del sintético por generación.

**Hallazgos y riesgos residuales:**

- **Margen de memoria:** suficiente para un lector por vez, con el tráfico del UAT. El de 50 páginas lleva al lector a 205 MiB de RSS, el máximo observado. No se cambia nada (DEC-AJ-71). En E5-B, B2 registra el margen con el tráfico real.
- **Picos del contenedor:** `memory.peak` no está disponible y Cloud Monitoring no ve picos cortos. El margen sale de los picos de B2 sumados.
- **Arranque en frío:** de unos 8 s cuando la revisión escaló a cero. No afecta la vista previa de un PDF por día.
- **B1:** no cubre la concurrencia, la revisión anterior ni el acceso directo. Esta vez se cubrieron con un script de una sesión fuera del repositorio. Conviene incorporarlos a B1 antes de usarlo en producción.
- **Revisiones viejas con etiqueta:** `00045-vax` y `00047-hey` (P2-10).

**Checklist de preparación para E5-B** (cada punto, con su autorización):

| # | Punto | Estado |
|---|---|---|
| 1 | Habilitar la herramienta de `CONC-0000` en remoto (§20.4 del diseño): cambio de código, revisión y CI | Pendiente, sin autorizar |
| 2 | Registrar las exclusiones de los 19 servicios desde la pantalla, auditadas. Los 15 SKU pendientes los registra `CONC-0000` (DEC-AJ-74), sin incorporarlos | Pendiente (aprobación de la lista) |
| 3 | Confirmar la fecha efectiva del recuento del 30/11/2026 para `CONC-0000` | Pendiente |
| 4 | Publicar el frontend con la pantalla de Inventario y pasar el tráfico al backend nuevo: corte coordinado, como en 14.2 pasos 7 y 8 | Pendiente, sin autorizar |
| 5 | Respaldo con su ensayo inmediatamente antes de `CONC-0000` y de la primera conciliación | Procedimiento probado (24.8 y 24.9) |
| 6 | Ventana de baja actividad avisada: el UAT tiene uso real diario | Coordinar |
| 7 | Medición B7 y criterios de 24.7.4 (transacción, retención de bloqueos, 409 y 5xx concurrentes, integridad) | Lista: B7 activo en `conc` |
| 8 | Verificación del objeto real: versionado (P2-11) activo; descarga y SHA-256 (`RESPALDOS.md`) | Lista |
| 9 | Descifrado y restauración de una copia real con la clave bajo custodia | Requisito de producción; recomendado antes de E5-B |
| 10 | Revisiones viejas con etiqueta (P2-10) y reinicios del UAT (P2-29 y P2-30) | No bloquean E5-B; antes de cualquier reinicio |

**E5-A cerrada.** Siguiente: E5-B, con su autorización.

**Decisiones del PO al cierre** (03/12/2026):

- **Cloud Run:** se mantiene como está (512 MiB, 1 CPU, la concurrencia y el escalado actuales).
- **Tiempos:** se aceptan los de las vistas previas.
- **Infraestructura:** no se crea ninguna adicional.
- **Seguimiento:** la memoria y el rendimiento se siguen en la operación real (B2 y B7).
- **P2-10:** se resuelve antes de la publicación definitiva.
- **B1:** su ampliación es un pendiente previo a producción (P2-34).
- **Respaldo real:** sigue como requisito la recuperación de un respaldo real con la clave privada bajo custodia.

## 25. E5-B: CONC-0000 (registrada el 08/12/2026) y primera conciliación (pendiente)

**Qué está autorizado:** E5-B.1 (desarrollo y pruebas locales), aprobada por el PO e integrada en `mvp-v2` el 03/12/2026, y este runbook. **Lo ejecutado en el UAT está en 25.8.** Cada paso remoto necesita su autorización.

**Decisiones del PO al cerrar E5-B.1** (03/12/2026):

- **Orden:** el corte coordinado del backend y el frontend va **antes** de registrar las exclusiones, que se registran con las funciones existentes de la aplicación, sin otros mecanismos. Las conciliaciones ordinarias siguen bloqueadas hasta `CONC-0000`.
- **Identificación del entorno:** se acepta el riesgo residual en el UAT (25.6). Antes de habilitar la herramienta en producción, la base tiene que identificar el proyecto y el entorno sin ambigüedad (P2-35). La habilitación de producción no se implementa todavía.
- **Respaldo:** el Job general no cambia en esta iteración; la huella de contenido en el manifiesto queda como deuda (P2-36). Para `CONC-0000` se mantiene la verificación actual, más el procedimiento de 25.3, paso 6: ventana controlada, huellas antes y después del respaldo, la huella del plan revalidada dentro de la transacción, y detenerse ante cualquier diferencia no explicada. **La coincidencia de conteos no garantiza por sí sola que el contenido sea igual.**
- **Prueba existente:** se aprueba que `test_herramienta_de_carga_inicial` pase el `--sha256`, ahora obligatorio.
- **Saldos de los SKU pendientes:** completan la carga inicial histórica del 30/11. **No son un recuento físico actualizado.** La primera conciliación ordinaria se hace con un PDF nuevo. No se crean productos, saldos ni exclusiones sin aprobación funcional. *(Reemplazado por DEC-AJ-72 y 74: los pendientes no se incorporan antes de `CONC-0000`, que los registra sin producto, 25.3. La verificación de solo lectura del 03/12 y su resultado están en el listado privado.)*

### 25.1 E5-B.1: la herramienta de `CONC-0000` en remoto

`scripts.conciliacion_inventario` ([diseño, §20.4](ajuste-inventario-pdf-discovery.md)). La lógica de `CONC-0000` no cambió: es la del motor y el caso de uso. Lo nuevo son los controles para ejecutarla en un entorno remoto.

**Controles, en orden** (si alguno falla, no se escribe nada):

| # | Control | Cómo |
|---|---|---|
| 1 | Entorno explícito | `--entorno` de `entornos.json`. En remoto, solo los marcados con `conciliacion_remota`: hoy el UAT, y producción no está. Además, tienen que exigir respaldo y usuario vinculado, no ser de solo lectura y tener los buckets de documentos y de respaldos |
| 2 | Proyecto y base inequívocos | `RMA_CARGA_DATABASE_URL`, solo en la sesión. Tiene que coincidir en host, puerto, base y usuario; el usuario del pooler lleva la referencia del proyecto (`rma_api.pcdnmhzwhzymznojndrn`). El servidor confirma la base y el rol con una conexión de solo lectura |
| 3 | Vista previa por defecto | `carga-inicial` es de solo lectura (una transacción `READ ONLY`). Registrar es otro comando |
| 4 | Confirmación explícita | `--confirmar uat/registrar-carga-inicial`, más la huella de la vista previa, recalculada dentro de la transacción |
| 5 | Fecha efectiva explícita | `--corte` es obligatorio y **con zona horaria**: una fecha ambigua se rechaza. El motor exige que su día sea el de la referencia `INV-INICIAL-AAAA-MM-DD`, que no sea futura y, si difiere de la del PDF, un motivo |
| 6 | PDF y SHA-256 | `--sha256` del archivo revisado. El original va al bucket privado como `conciliaciones/<sha256>.pdf`, sin pisar otro (`ifGenerationMatch=0`) |
| 7 | Operador | Administrador activo y vinculado. El caso de uso exige además `INVENTARIO_CONCILIAR` |
| 8 | Respaldo previo **verificado** | `--respaldo uat/<marca>` del Job. Se comprueba en `rt-rma-uat-respaldos`:<br>• existen `SHA256SUMS`, el manifiesto y los dos volcados, y los tres coinciden con sus sumas;<br>• la copia tiene menos de 24 h;<br>• las tablas del inventario y su configuración (productos, movimientos, exclusiones, conciliaciones y `cambio_configuracion`) tienen **los mismos conteos que el manifiesto**, así que nada cambió desde la copia, tampoco una edición auditada sin filas nuevas.<br>**Se repite dentro de la transacción**, con el cerrojo y los productos bloqueados (`RESPALDO_DESACTUALIZADO`) |
| 9 | P2-11 | El bucket de documentos tiene versionado, verificado antes de escribir |
| 9b | Plan antes de subir | Antes de guardar el PDF, el plan de hoy tiene que ser el de `--huella` y aplicable. Así, un plan cambiado o con excepciones que bloquean no deja el archivo en el bucket |
| 9c | Sesión limpia | En remoto se rechazan las variables `PG*` de libpq. La zona del negocio y la CA quedan fijas: ninguna variable de la sesión las cambia |
| 10 | Carga inicial | El motor exige, producto por producto:<br>• ingresos `INV-INICIAL` con una sola referencia, del día del corte, sin lote y uno por producto;<br>• stock al corte igual al recuento (si no, `CARGA_INICIAL_INCONSISTENTE`);<br>• ninguna otra duda sobre un producto (duplicados, etcétera).<br>Un SKU desconocido no bloquea: queda pendiente en el historial (DEC-AJ-74) |
| 11 | Todo o nada, idempotente y auditado | Una transacción con el cerrojo y todos los productos bloqueados. Repetida con el mismo PDF: `ya_registrada` sin cambios. La acción `AUTORIZAR_CARGA_INICIAL_INVENTARIO` guarda en la misma transacción la autorización, el SHA-256, el corte, la huella, los ingresos vinculados, el entorno, el destino sin contraseña y el respaldo verificado |
| 12 | Sin tocar el libro | No crea, modifica ni elimina movimientos y **no genera saldos**: solo vincula los ingresos existentes. El trigger de la migración cierra después la referencia `INV-INICIAL` |

**Credenciales:**

- La URL de la base, solo en `RMA_CARGA_DATABASE_URL`: nunca un argumento ni un archivo.
- El token de Cloud Storage sale de la sesión de `gcloud` del operador (`gcloud auth print-access-token`) y queda solo en memoria.
- Ningún mensaje, informe ni auditoría lleva la URL con contraseña ni el token.

**Pruebas locales** (`tests/postgres/test_conc_0000_herramienta_postgres.py`, 36 casos, con PostgreSQL local y Cloud Storage simulado):

| Escenario | Resultado esperado y verificado |
|---|---|
| Carga inicial sin movimientos posteriores | Registra. El libro y los saldos no cambian; 1 conciliación, sus líneas, 2 vínculos y 1 auditoría |
| Con consumos, reservas, un ajuste y un ingreso posteriores | Registra, con 0 diferencias. El stock actual difiere del contado, y la diferencia es exactamente el efecto de los posteriores. Las reservas siguen iguales y el libro concilia |
| Producto creado después del corte, fuera del recuento | Teórico al corte 0, sin diferencia |
| Pendiente incorporado después del corte con su `INV-INICIAL` | Se vincula, aunque después se haya consumido |
| Pendiente incorporado con un ingreso común | `CARGA_INICIAL_INCONSISTENTE`: bloquea, porque si no duplicaría el saldo |
| SKU desconocido (DEC-AJ-74) | Registra; el SKU queda pendiente, sin producto ni movimiento |
| Exclusión conocida | Línea excluida; registra |
| Fecha sin zona, de otro día o futura | Rechazo, `CARGA_INICIAL_ORIGEN_INVALIDO` y `CORTE_FUTURO`, sin escribir |
| Remoto correcto | Sube el PDF una vez al bucket, registra y audita el respaldo verificado sin el token |
| Respaldo inexistente, incompleto, alterado, viejo, futuro, con el inventario cambiado o de otro prefijo; bucket sin versionado | Rechazo con su motivo; ni la base ni el bucket cambian |
| Entorno desconocido, remoto no habilitado, de solo lectura o sin buckets; otra base; otro rol; sin confirmar o confirmado para otro entorno; `--almacen-dir` en remoto; otro SHA-256; operador no vinculado o que no es Administrador; local sin `--almacen-dir` | Rechazo con su motivo; nada escrito |
| Reintento | Con el respaldo viejo se rechaza, porque el inventario cambió con la conciliación. Con uno nuevo: `ya_registrada`, sin cambios ni otra subida |
| Falla dentro de la transacción | No queda nada (el PDF puede quedar como huérfano); el reintento registra |
| Vista previa | No escribe ni en la base (tampoco el cerrojo ni la auditoría) ni en el bucket |
| Huella equivocada en remoto | Se rechaza antes de subir: el bucket queda vacío |
| Exclusión modificada después del respaldo, sin filas nuevas | Se rechaza por `cambio_configuracion` |
| Inventario cambiado entre la verificación y la transacción | `RESPALDO_DESACTUALIZADO` dentro de la transacción; nada escrito |
| Variables `PG*`; remoto sin bucket de respaldos, sin prefijo o sin respaldo obligatorio | Se rechaza |
| Error inesperado | Código 1, solo el tipo del error, sin detalle ni traceback |

**Revisión independiente** (un agente que no escribió el código; 03/12/2026): 0 bloqueantes, 1 mayor, 5 menores y algunas observaciones.

- **Corregidos:**
  - el mayor (los conteos dentro de la transacción y `cambio_configuracion`);
  - el PDF que se subía antes de validar el plan;
  - las variables de la sesión;
  - el informe y las excepciones no capturadas;
  - `gcloud` resuelto en el directorio actual.
- **Quedan:** ver 25.6.

### 25.2 Movimientos posteriores a la carga inicial

- **El teórico al corte es el stock actual menos el efecto de los movimientos posteriores al corte** que no estén vinculados a una conciliación. Los ingresos `INV-INICIAL`, registrados el 01/12 después del corte, se cuentan **en el corte**. Las reservas no cambian el físico.
- `CONC-0000` exige que el recuento coincida con ese teórico en todos los productos, así que no asume que el stock actual sea el inicial. Las Órdenes, consumos, reservas, ajustes e ingresos del UAT desde el 30/11 quedan como posteriores, sin tocarse.
- **Productos creados después del corte:** su teórico al corte es 0. Si no están en el recuento, no hay diferencia.
- **Los 15 SKU pendientes no se incorporan antes de `CONC-0000`** (DEC-AJ-72 y 74): la herramienta los registra sola como pendientes (25.3). Más adelante se dan de alta con su SKU original y stock cero, y su stock físico entra con un ajuste individual (DEC-AJ-73) o con una conciliación. Después de `CONC-0000` la referencia `INV-INICIAL` queda cerrada: **nunca** se usa para ellos.

### 25.3 E5-B.2: exclusiones y `CONC-0000`

**Decisiones del PO** (DEC-AJ-72 a 74; [diseño, sección 22](ajuste-inventario-pdf-discovery.md)):

- **Los 15 SKU** (105 unidades) **no se incorporan en esta iteración** ni se clasifican como servicios. `CONC-0000` los registra como pendientes, con la cantidad del PDF. El listado y la verificación del 03/12 siguen en `datos-catalogo/salida/conciliacion/sku_pendientes_para_decision.md` (carpeta hermana, fuera del repositorio por los datos comerciales).
- **No hace falta resolverlos** para las conciliaciones siguientes: si vuelven a figurar, quedan pendientes otra vez y el resto se ajusta.
- **Exclusiones:** las de los **19 servicios** del listado (sección 4 del documento privado), cuando el PO apruebe la lista. **Antes de `CONC-0000`:** sin ellas, los servicios quedarían en el historial como pendientes, y ese registro no se modifica.

**Orden de E5-B.2** (cada paso con su autorización; cada escritura con un respaldo y su ensayo inmediatamente antes):

1. **Aprobaciones:**
   - la lista de los 19 servicios a excluir;
   - la **fecha y hora efectivas del recuento**, con zona. Si difieren de la generación del PDF (30/11 19:40:08 -03:00), el motivo. El día tiene que ser el 30/11, el de la referencia `INV-INICIAL-2026-11-30`.
2. **Corte de E5-B.3, pasos 0 a 4** (25.4): la migración, y el backend y el frontend nuevos con el tráfico. Hace falta antes de las exclusiones, porque **se registran desde la pantalla**, auditadas; no hay herramienta de línea de comandos para eso y no se improvisa.
   - Mientras no exista `CONC-0000`, ninguna conciliación se puede aplicar: el plan tiene `CARGA_INICIAL_SIN_REGISTRAR`.
   - La pantalla muestra la vista previa, pero no se aplica nada.
3. **Exclusiones:** las 19 de servicios. Las registra Administración desde la pantalla de Inventario.
4. **Validar la carga inicial** (solo lectura): `carga-inicial --entorno uat` con el PDF del 30/11 y la fecha confirmada. Se espera:
   - `aplicable: true`; como excepciones, **solo 15 `SKU_DESCONOCIDO`**, que tienen que ser exactamente los del listado privado. Cualquier otro SKU se investiga antes de seguir;
   - en `reconstruccion_al_corte`, `filas_pendientes: 15` y `unidades_pendientes: 105`;
   - en `reconstruccion_al_corte`: los productos del recuento, los 239 ingresos iniciales vinculados, `productos_con_diferencia: 0` y las 19 filas excluidas;
   - las unidades actuales distintas de las contadas, explicadas por los movimientos posteriores.

   Revisar el informe (fuera del repositorio) con el responsable de inventario.
5. **Ventana controlada y respaldo con su ensayo** (decisión del PO del 03/12/2026):
   - se avisa y empieza la ventana: sin movimientos de stock (tampoco ajustes individuales), altas, exclusiones, cambios de configuración ni ninguna operación que pueda cambiar el plan;
   - **huellas antes del respaldo** (solo lectura, como en 24.8): saldos, libro de movimientos, productos, exclusiones, conciliaciones, `cambio_configuracion` y los ingresos `INV-INICIAL`;
   - respaldo con el Job, y su ensayo (`ENSAYO_RESTAURACION_OK`);
   - **las mismas huellas después del respaldo** y otra vez **inmediatamente antes del paso 6**: tienen que ser idénticas a las de antes;
   - **cualquier diferencia no explicada detiene el procedimiento**: se investiga, y con la ventana de nuevo se toma otro respaldo;
   - la herramienta verifica los conteos del respaldo fuera y dentro de la transacción, y la huella del plan dentro de la transacción. **Esos conteos no prueban por sí solos que el contenido sea igual**: por eso se comparan las huellas.
6. **Registrar `CONC-0000`**, con autorización:

   ```powershell
   # app/backend; la URL de rma_api solo en la sesión, desde Secret Manager
   $env:RMA_CARGA_DATABASE_URL = gcloud secrets versions access 1 --secret rma-uat-sp-database-url --project rosariotecno-460217
   .venv\Scripts\python -m scripts.conciliacion_inventario registrar-carga-inicial --entorno uat `
     --pdf <ruta fuera del repo>\INVENTARIO_30_11_2026.pdf --sha256 <sha256 revisado> `
     --usuario ADMIN-001 --corte <fecha con zona> [--motivo <si difiere del PDF>] `
     --huella <la de la vista previa del paso 4> --autorizacion <referencia> `
     --respaldo uat/<marca del paso 5> --confirmar uat/registrar-carga-inicial --informe <fuera del repo>
   Remove-Item Env:RMA_CARGA_DATABASE_URL
   ```
7. **Verificar** (lectura):
   - `CONC-0000` existe y es la única conciliación;
   - sus líneas, el universo y los vínculos son los del plan;
   - 15 líneas `EXCEPCION` sin producto, con 105 unidades, visibles en el historial; ningún producto ni exclusión con esos SKU;
   - `movimiento_inventario` y los saldos, iguales a antes (las huellas de 24.8);
   - el libro concilia y `verificar_integridad()` no da problemas;
   - el PDF está en el bucket con su SHA-256, y la acción auditada existe;
   - B7: el evento `aplicacion_conciliacion` con `operacion` de carga inicial, `aplicada` y `confirmada`.
8. **Respaldo posterior** y su ensayo.

### 25.4 E5-B.3: publicación y primera conciliación

0. **Migración `20261207000100`** (DEC-AJ-74), antes que el backend nuevo, con un respaldo y su ensayo inmediatamente antes:
   - es aditiva: un estado y una columna en `conciliacion_inventario_linea`, que en el UAT está vacía. Verificar que sea la única pendiente;
   - **compatible con la revisión actual** (`00052-gev`, que no usa esas tablas) y con `conc` (`00054-xal`, que nunca escribe el estado nuevo);
   - el backend nuevo **sin** la migración falla al guardar o consultar una conciliación y en algunas vistas previas (no pierde datos: la transacción se revierte). Por eso va primero;
   - después, huellas de las tablas, `verificar_integridad()`, y un respaldo con su ensayo.
1. **Backend:** una revisión etiquetada nueva, construida desde el commit integrado de `mvp-v2` que incluya DEC-AJ-73 y 74, como en 24.9:
   - sin tráfico, con la plantilla de `00052-gev` más `RMA_PDF_*`;
   - pruebas de humo;
   - B1 con las cuatro cuentas (permisos, vista previa sintética y `orphan-documents` sin aplicar).
2. **Frontend** del mismo commit, sin publicar: `vercel deploy --prod --skip-domain` y la verificación del bundle (ref de São Paulo, la URL pública de la API, solo `sb_publishable_` y la pantalla de Inventario). Requiere `vercel login`.
3. **Corte coordinado** (14.2, paso 8):
   - `update-traffic --to-revisions <nueva>=100` y `vercel promote`;
   - `--remove-tags` de la etiqueta temporal;
   - `verificar_escalado_uat.py`.

   **Vuelta atrás:** el tráfico a `00052-gev` y `vercel promote` del despliegue actual. Las dos migraciones son compatibles con `00052-gev`; no se revierten.
4. **Permisos reales en la URL pública:** B1. Lectura autenticada de Órdenes e Inventario.
5. *(E5-B.2, pasos 3 a 8: las exclusiones y `CONC-0000`.)*
6. **Respaldo con su ensayo**, inmediatamente antes de la primera conciliación.
7. **Ventana de baja actividad**, avisada, sin detener el uso.
8. **Un PDF nuevo de un recuento completo:** el responsable de inventario lo genera con su fecha y hora. **No se usa el del 30/11:** ya es `CONC-0000`, y el motor lo rechaza (`ARCHIVO_YA_APLICADO`).
9. **Vista previa desde la pantalla**, revisada con el responsable de inventario: las diferencias, las ausencias que quedan en cero, la cobertura, la huella y **cada excepción**: las que bloquean tienen que ser 0; las demás quedan sin ajustar, y se confirma que sean las esperadas (los 15 SKU y las que se expliquen). Entre la generación del PDF y la aplicación conviene **no hacer ajustes manuales**: dejan al producto en excepción (DEC-AJ-74).
10. **Aplicar**, solo con autorización explícita: desde la pantalla, confirmando el recuento completo.
11. **Medir con B7** (24.7.4): `transaccion_ms`, `bloqueo_productos_ms`, `espera_bloqueos_ms`, los 409 y 5xx concurrentes y la memoria de B2.
12. **Verificar:**
   - **Saldos:** iguales al contado más los posteriores.
   - **Movimientos:** los ajustes son exactamente los del plan, cada uno vinculado; ninguno en una línea `EXCEPCION`.
   - **Reservas:** sin cambios.
   - **Snapshot:** todas las líneas del universo.
   - **Documento:** se descarga con su SHA-256 verificado.
   - **Integridad:** el libro concilia y `verificar_integridad()` no da problemas.
13. **Respaldo posterior** y su ensayo.

### 25.5 Recuperación

- **Antes de `CONC-0000`:** nada que revertir. Si la herramienta se negó, no escribió nada. Una falla en la transacción revierte todo. Si el PDF ya se había subido, queda como huérfano y se limpia pasadas 24 h (`orphan-documents`).
- **`CONC-0000` registrada por error:** es inmutable. La vuelta atrás es restaurar el respaldo del paso 6 (13.2), que es el último recurso y necesita su autorización.
- **Primera conciliación con un problema:** se corrige con otra conciliación o con ajustes auditados. Restaurar es el último recurso.

- **Volver a la versión anterior con conciliaciones parciales ya registradas** (ensayado en local el 07/12/2026: una conciliación parcial creada con el código nuevo, la misma base operada con el código anterior y de nuevo con el nuevo):
  - **`00052-gev` (`5a2f7f3`)**, la vuelta atrás: inventario, movimientos, Órdenes, ingresos y ajustes funcionan. No tiene conciliación: el historial no se ve, pero se conserva. El frontend anterior tampoco tiene la pantalla.
  - **`conc` (`4c4cf31`)**: además lee el historial, sin los motivos de las excepciones. **No se usa para conciliar:** no tiene las protecciones de DEC-AJ-74 (ajuste manual y alta posteriores al corte).
  - **Al volver al código nuevo**, el historial es idéntico, el libro concilia y se puede conciliar otra vez.
  - **No se revierte la migración:** con líneas `EXCEPCION` no se puede sin borrar historial. Los ajustes ya aplicados quedan: volver el código no los deshace.
  - **Límite:** es el código anterior en local, no la imagen desplegada, y con datos ficticios.

### 25.6 Riesgos y decisiones pendientes

| Tema | Detalle | Decide |
|---|---|---|
| Unificar un SKU pendiente con un producto existente | Si el producto deja de figurar en el PDF con su código, cuenta como ausente y va a cero, porque `CONC-0000` es evidencia de que son cosas distintas. Revisarlo antes de unificar, sobre todo los 2 candidatos del listado privado | Negocio |
| Un ingreso usado como corrección | Es indistinguible de una recepción y se suma al recuento. Para corregir se usa el ajuste | Operación |
| Excluir como servicio un SKU que es un producto | Deja de proteger a los ausentes, y vale para todos los PDF futuros | Negocio |
| Cantidad fuera de rango en el PDF | Error interno al aplicar, sin cambios (ya existía) | Aceptado |
| Los 15 SKU | **Postergados** (DEC-AJ-72 y 74): `CONC-0000` los registra como pendientes. Su clasificación, los **duplicados** (2 pares dentro del PDF y 2 candidatos a producto existente con otro SKU) y las marcas quedan para la iteración que los regularice. No se resuelven sumando saldos ni editando el PDF a mano | Negocio y PO, más adelante |
| Un SKU desconocido nuevo | La primera vez que aparece, todo producto **ausente** con stock queda en excepción, porque podría ser ese SKU. Se resuelve dando de alta el SKU o excluyéndolo, o cuando ambos figuren juntos en una conciliación | Aceptado (diseño) |
| Fecha efectiva | La fecha y hora del conteo físico, y si hubo movimientos entre el conteo y la generación del PDF (§19.8) | Negocio |
| Orden del corte | Publicar el backend y el frontend antes de las exclusiones, porque se registran desde la pantalla (25.3, paso 2) | **Aprobado** por el PO (03/12/2026) |
| UAT en uso diario | El respaldo tiene que coincidir con el inventario: el registro necesita una ventana controlada **sin operaciones que cambien el plan** (25.3, paso 6), aunque se puedan seguir usando otras funciones | Operación |
| Huérfanos | Si la base falla después de subir el PDF, el objeto queda en el bucket; la limpieza es pasadas 24 h | Aceptado (diseño) |
| Producción | Sin entrada en `entornos.json`: la herramienta la rechaza. Habilitarla exige otra decisión, sus buckets, P2-11 en producción y el respaldo real verificado con la clave bajo custodia | PO |
| Sesiones del operador | `gcloud` (el token vence en el día), el secreto de `rma_api` desde Secret Manager y `vercel login` | Operación |
| El servidor no confirma el proyecto | La base y el rol se verifican, pero los de producción serían iguales (`postgres` y `rma_api`). El proyecto se distingue por el usuario del pooler en la URL verificada (`rma_api.<ref>`). Una marca propia en la base requiere datos o una migración | **Riesgo aceptado en el UAT** por el PO (03/12/2026). En producción, requisito previo (P2-35) |
| Conteos frente a contenido | El control del respaldo compara conteos, no contenido. Una edición directa en la base sin auditoría no se detectaría, aunque la huella del plan sí cubre lo que ve la vista previa. Además, el Job arma el manifiesto en una sesión aparte del volcado. Una huella de contenido en el manifiesto exige cambiar el Job | El Job no cambia en esta iteración (P2-36). **Mitigación** decidida por el PO: las huellas antes y después del respaldo (25.3, paso 6) |
| Integridad del respaldo | `SHA256SUMS` está en el mismo bucket: detecta corrupción, no manipulación. El ensayo de restauración se hace aparte, con el Job | Aceptado (procedimiento) |
| Saldos de los pendientes | Son los del 30/11. Si un pendiente se usó después sin registrarse, la diferencia aparece en la primera conciliación ordinaria con el PDF nuevo | Aceptado (decisión del PO) |
| Idempotencia en remoto | Repetir el registro exige un respaldo nuevo, porque la conciliación cambia los conteos | Documentado |

### 25.7 Validación funcional en el UAT (DEC-AJ-73 y 74, pedida por el PO el 07/12/2026)

Desde el navegador, con cada escritura autorizada. Los ajustes sobre datos reales se acuerdan antes: los movimientos no se borran.

| # | Verificación | Cuándo | Esperado |
|---|---|---|---|
| 1 | Ajuste individual positivo y negativo | Después del corte (25.4, paso 4), **antes de generar el PDF** | Confirmación siempre; un movimiento por ajuste; reservas iguales; el disponible resultante es el mostrado |
| 2 | Doble clic, reintento y stock cambiado con el formulario abierto | Igual | Un solo movimiento; `STOCK_CAMBIADO` muestra los valores nuevos y pide confirmar otra vez |
| 3 | Vista previa de una conciliación | Antes de `CONC-0000` | «Impiden aplicar» incluye la falta de la carga inicial; no se puede aplicar |
| 4 | `CONC-0000` en el historial | Después de 25.3 | 15 pendientes con su SKU, cantidad y motivo; sin movimientos |
| 5 | Conciliación parcial con productos válidos y SKU desconocidos | Primera conciliación (25.4, pasos 8 a 12) | Se ajusta solo lo válido; lo demás, en «Quedan sin ajustar» y en el historial con su motivo; la cobertura no llega al 100 % |
| 6 | Productos ausentes | Igual, en la vista previa | Cada uno que va a cero, confirmado con el responsable de inventario; los dudosos, en excepción |
| 7 | Sin duplicar ajustes ni ingresos | Igual | Todo producto con un ajuste manual posterior al corte y diferencia, o dado de alta y con stock después del corte, en excepción; saldo final = contado + posteriores; el mismo PDF se rechaza (`ARCHIVO_YA_APLICADO`) |

### 25.8 Exclusiones y `CONC-0000` (ejecutado el 08/12/2026)

**Punto de partida.** El corte se hizo el 08/12/2026 a las 21:34 UTC: backend `rt-rma-uat-api-00057-jiy` (`4b016a0`), frontend `dpl_3Zi6LCy9pAm6YBNjHdHnkhw3qczP`, sin etiquetas. Vuelta atrás: `00052-gev` y `dpl_CgUypXbSPuMCpZtMGeZVGGwvWwJU`. Quedaban los pasos 1 y 3 a 8 de 25.3, que manda en el detalle.

**Simulación** (el motor real en memoria, con los datos del UAT leídos en solo lectura): con las 19 exclusiones, `CONC-0000` es aplicable, con 239 ingresos vinculados, 0 diferencias y como únicas excepciones los 15 SKU del listado (105 unidades). Los ajustes de prueba de DEC-AJ-73 no la afectan.

**Decisiones previas (negocio):**

1. La lista de los 19 servicios, y que los códigos `0` a `3` no sean productos físicos.
2. La fecha y hora efectivas del recuento. Si el negocio no tiene otra, la del PDF (`2026-11-30T19:40:08-03:00`), que no necesita motivo.
3. Las pruebas de ajuste pendientes: terminarlas antes de la ventana o darlas por cerradas.

**Etapas, cada una con su autorización:**

| Etapa | Qué se hace | Escribe |
|---|---|---|
| A. Exclusiones | Respaldo y ensayo; Administración carga las 19 en Inventario › Conciliar inventario desde PDF › Exclusiones; se comparan con la lista | 19 exclusiones |
| B. Validación | `carga-inicial --entorno uat` con el PDF y la fecha aprobada; se presentan el plan y su huella | Nada |
| C. `CONC-0000` | Ventana sin operaciones de inventario ni configuración; huellas, respaldo y ensayo; huellas iguales; registro; verificación (25.3, paso 7); respaldo posterior y ensayo | `CONC-0000`, el PDF en el bucket y la auditoría |
| D. Evaluación de UX | Vista previa de un PDF **nuevo**, sin aplicar (P-40) | Nada |

**Detenerse** si el plan de B no es el simulado, cambia una huella, falla un ensayo o la herramienta rechaza el registro.

**Para la etapa D:** si el PDF nuevo sale del sistema anterior sin un recuento físico, no refleja lo consumido en RMA desde el 30/11, y la vista previa propondría volver a sumarlo. Sirve para evaluar la pantalla, pero no para aplicar.

**Etapas A y B ejecutadas** (08/12/2026, autorizadas por el PO):

- **A:** respaldo `uat/20261208T230724Z` con su ensayo correcto. Las 19 exclusiones activas son las de la lista; ningún SKU pendiente quedó excluido. Las cargó `COORD-001` con el motivo «Es servicio», distinto del texto aprobado, que el PO aceptó. Los códigos `0` a `3` son solo servicios en el PDF y no existen en el catálogo; el sistema anterior no se consultó.
- **Pruebas de ajuste:** 4 movimientos, `paños` y `limpiezafinal` otra vez en 3. Saldos iguales, 303 movimientos, integridad sin problemas.
- **Fecha efectiva:** `2026-11-30T19:40:08-03:00`. Se adopta la de generación del PDF ante la ausencia de otra hora de recuento confirmada; va también en `--motivo`.
- **B:** aplicable; 239 ingresos vinculados, 0 diferencias, 19 excluidas y los 15 SKU pendientes (105 unidades). Huella `f00b422d9cd4…`: cambia si cambia el inventario o el motivo de una exclusión, y entonces se repite B.

**Etapa C ejecutada** (08/12/2026, autorizada por el PO y con la pausa confirmada): **`CONC-0000` registrada a las 23:23:54 UTC.**

- **Respaldos**, los dos con `ENSAYO_RESTAURACION_OK`: previo `uat/20261208T232215Z` (punto de recuperación) y posterior `uat/20261208T232447Z`.
- **Antes de registrar:** huellas de contenido iguales antes y después del respaldo y justo antes del registro; la huella del plan, la aprobada.
- **Registro:** 315 líneas (281 sin diferencia, 19 excluidas y 15 pendientes sin producto, con 105 unidades) y 239 ingresos vinculados (1985 unidades). Transacción de 3,2 s.
- **Sin cambios** en productos, saldos, los 303 movimientos, exclusiones, configuración y Órdenes (mismas huellas). Integridad sin problemas; el PDF en el bucket con su SHA-256; la autorización, auditada.
- **Control:** la vista previa del mismo PDF da `ARCHIVO_YA_APLICADO`.

**Falta:** la etapa D. La primera conciliación ordinaria necesita otra autorización (25.4, pasos 6 a 13).

## 26. Entrega 1 de los ajustes del UAT: REQ001, 003, 005, 010 y 011 (publicada el 09/12/2026)

**Alcance:** P-41 ([`pendientes-producto.md`](pendientes-producto.md)), con DEC-AJ-75 a 79 en `rt-rma-app` `spec/uat-ajustes-e1` `31c3215`. Backend, frontend y una migración aditiva. No toca inventario, la conciliación ni P-40.

**Punto de partida** (08 y 09/12/2026, sección 25.8 y [`ESTADO_PROYECTO.md`](ESTADO_PROYECTO.md)): backend `rt-rma-uat-api-00057-jiy` (`4b016a0`), frontend `dpl_9gVosAxJgzUTQY6mYfUpmwiHSnLx` (P-40) y 67 migraciones. Se vuelve a verificar en el paso 2.

### 26.1 Compatibilidad

| Combinación | Resultado |
|---|---|
| Base con la migración y backend `00057-jiy` | Compatible. La migración solo agrega una fila de equivalencia (`ACC-REP-087`), que el backend anterior no usa |
| Backend anterior leyendo datos escritos por el nuevo | Compatible, con una limitación: las Órdenes anuladas con devolución pendiente **no aparecen en las bandejas** del código anterior. Se encuentran en el listado y se completan por el circuito heredado (26.5) |
| Backend nuevo sin la migración | **Falla al editar los datos del cliente:** el evento `ACC-REP-087` no tiene equivalencia y la transacción se revierte, sin pérdida de datos. Por eso la migración va primero |
| Frontend anterior con el backend nuevo | Compatible. Anula sin indicar quién la pidió, y esas anulaciones quedan **sin clasificar** en el reporte (DEC-AJ-75). No muestra las funciones nuevas |
| Frontend nuevo con el backend anterior | **Incompatible:** faltan `/client`, `/price-change` y los campos del reporte. Por eso el corte es coordinado |

### 26.2 Procedimiento

Cada paso remoto necesita su autorización. Las credenciales quedan solo en la sesión del operador.

0. **Sesiones:** `gcloud auth login`, `vercel login` y la Supabase CLI.
1. **Integración** (después de aprobar el PR y con el CI en verde):
   - `feat/uat-ajustes-e1` se integra en `mvp-v2`;
   - `spec/uat-ajustes-e1` se publica en `rt-rma-app`.
2. **Preflight de solo lectura:**
   - [`precheck_entrega1.sql`](../supabase/scripts/validacion_uat/precheck_entrega1.sql) en el SQL Editor, o con `db query --read-only`.
   - **Bloque 1 (caso residual B2):** si devuelve filas, se regulariza la recepción de esas Órdenes antes de anularlas, o se decide con el PO.
   - **Bloque 3:** sin filas.
   - Verificar además: 67 migraciones, la revisión y el despliegue de frontend actuales, y la cantidad de Órdenes.
3. **Respaldo previo y su ensayo** (como en 14.2, paso 4): `ENSAYO_RESTAURACION_OK`. Anotar `uat/<marca>`: es el punto de recuperación.
4. **Migración:**

   ```bash
   npx -y supabase@3.1.0 db push --dry-run --remote=pcdnmhzwhzymznojndrn   # SOLO 20261209000100
   npx -y supabase@3.1.0 db push --remote=pcdnmhzwhzymznojndrn
   gcloud storage cp supabase/migrations/20261209000100_uat_ajustes_entrega_1.sql gs://rt-rma-uat-respaldos/_herramientas/migraciones/
   ```

   Verificar:
   - 68 migraciones y las mismas tablas;
   - el bloque 3 del precheck, ahora con una fila;
   - `verificar_integridad()` vacío;
   - `00057-jiy` sigue atendiendo.
5. **Backend nuevo sin tráfico,** desde el commit integrado de `mvp-v2`, como en 14.2, paso 6:
   - `--no-traffic --tag ent1` (Cloud Run exige etiquetas de 3 caracteres o más), con la plantilla de `00057-jiy`;
   - **Humo:** `/health` 200; sin token, 401 en `/api/orders`, `/api/orders/<id>/client` y `/api/reports/operational`; `/docs` 404.
   - **Con cada rol,** sin escribir: `GET /api/orders/<id>/client` con Recepción da 200; con Técnico, 403. El reporte operativo trae `cancelaciones` con `ordenes_sin_clasificar`.
6. **Frontend sin dominio:**
   - `vercel deploy --prod --skip-domain` del mismo commit;
   - verificar en el bundle la ref de São Paulo, la URL pública de la API y que solo aparezca `sb_publishable_`;
   - se prueba contra la etiqueta `ent1` solo si hay una forma de apuntarlo sin cambiar el dominio. Si no, la prueba visual va en el paso 8.
7. **Corte coordinado,** en una ventana sin uso:
   - `update-traffic --to-revisions <nueva>=100` y `vercel promote <nuevo>`, uno inmediatamente después del otro;
   - después, `--remove-tags ent1` y `verificar_escalado_uat.py`.
8. **Validación en la URL pública** (26.3), con cada escritura autorizada y sobre Órdenes de prueba acordadas.
9. **Respaldo posterior y su ensayo.**

### 26.3 Validaciones después del corte

| # | Qué | Esperado |
|---|---|---|
| 1 | Anular una Orden de prueba con el equipo en el local | Sale del Taller; aparece en «Órdenes pendientes de devolución»; se cierra al devolver |
| 2 | Reporte operativo | La anulación figura con quién la pidió, el motivo, el usuario y la fecha |
| 3 | Editar el cliente de una Orden abierta | El registro del cliente cambia y el DNI no se puede editar. Los documentos emitidos no cambian |
| 4 | Modificar el precio de un trabajo de prueba | Queda en el historial con el precio anterior, el nuevo y el motivo; el saldo se recalcula; el pago no cambia |
| 5 | Compras: tildar, destildar y volver a tildar una solicitud | La cantidad no se duplica y la línea muestra el stock actual |
| 6 | Recepción | No ve la sección Historial de la Orden; el Técnico sí |
| 7 | Inventario y conciliación | Sin cambios: el historial de `CONC-0000` y P-40 se ven igual |

### 26.4 Recuperación

- **Falla antes del corte:** no se mueve el tráfico. La migración queda aplicada y es inocua para `00057-jiy`.
- **Problema después del corte:**
  - `update-traffic --to-revisions rt-rma-uat-api-00057-jiy=100`;
  - `vercel promote dpl_9gVosAxJgzUTQY6mYfUpmwiHSnLx --scope ismaeldarruizbis-projects`;
  - **la migración no se revierte.**
- **Datos que deja la versión nueva al volver a la anterior** (ensayo local, 26.5):
  - las anulaciones con devolución pendiente se terminan por el circuito de las Órdenes heredadas: devolver el equipo y el dinero;
  - **no aparecen en las bandejas:** antes de volver atrás, se listan las Órdenes `CANCELADA` abiertas;
  - los datos del cliente y los precios modificados se conservan;
  - las acciones nuevas del historial se ven con su nombre técnico.
- **Restaurar el respaldo del paso 3** es el último recurso y pierde lo registrado después. Necesita su propia autorización.

### 26.5 Ensayo local de la vuelta atrás (09/12/2026)

**Base:** PostgreSQL local con las 68 migraciones.

**Con el código nuevo** se crearon cinco Órdenes:
- una anulada a pedido del cliente, con el equipo en el local y $1000 cobrados;
- una anulada sin indicar quién la pidió;
- una con el cliente editado;
- una con el precio modificado y aceptado, en reparación lista;
- una con el precio modificado durante la ejecución, sin decisión del cliente.

**Con el código de `00057-jiy` (`4b016a0`)** sobre esa misma base:
- **Lectura:** las cinco se leen (200), con los datos nuevos: nombre corregido, precio 95000 y `SIN_DECISION`.
- **Reporte y bandejas:** el reporte responde 200. Las bandejas responden 200, pero **la anulada abierta no figura en ninguna**.
- **Anulada:** se le registró la devolución del equipo (200) y el reintegro (200), y quedó cerrada.
- **Precio modificado:** se notificó, se cobraron los $95000 y se entregó.

**De vuelta al código nuevo:**
- las cinco se leen;
- la anulada figura cerrada, con todo su historial;
- el reporte cuenta una anulación pedida por el cliente y una sin clasificar.

**Límite:** es el código anterior en local, no la imagen desplegada, y con datos ficticios.

### 26.6 Checklist

- [ ] PR aprobado y CI en verde.
- [ ] `spec/uat-ajustes-e1` publicada.
- [ ] Precheck: bloque 1 revisado (B2).
- [ ] Respaldo previo con `ENSAYO_RESTAURACION_OK`.
- [ ] Migración `20261209000100`: 68 migraciones e integridad sin problemas.
- [ ] Backend `e1` sin tráfico, con humo y permisos.
- [ ] Frontend sin dominio, con el bundle verificado.
- [ ] Corte coordinado y escalado verificado.
- [ ] Validaciones 1 a 7 de 26.3.
- [ ] Respaldo posterior con su ensayo.
- [ ] `ESTADO_PROYECTO.md` y esta sección con el resultado.

### 26.7 Resultado (09/12/2026): publicada

Lo autorizó el PO el 09/12/2026. Todo el checklist quedó cumplido, salvo la validación funcional del PO.

| Paso | Resultado |
|---|---|
| Integración | PR #2, por avance rápido: `mvp-v2` `cbc7497..099cccf`. Los cinco workflows en verde sobre `mvp-v2` |
| Precheck (solo lectura) | Bloques 1 y 2: 0 filas, ninguna Orden puede quedar sin seguimiento. Bloque 3: sin filas |
| Diagnóstico | 67 migraciones (la última, `20261207000100`), 90 tablas, 53 Órdenes (8 abiertas y 0 anuladas abiertas), 49 clientes, 303 movimientos. `verificar_integridad()`: 0. Backend `00057-jiy` con el 100 %; frontend `dpl_9gVosAxJgzUTQY6mYfUpmwiHSnLx` |
| Respaldo previo | `uat/20261209T143245Z`, con `ENSAYO_RESTAURACION_OK`. El primer intento de ensayo no arrancó porque Git Bash convirtió la ruta del argumento; desde PowerShell anduvo bien |
| Migración | `20261209000100` aplicada y copiada a `_herramientas/migraciones/`. 68 migraciones y 90 tablas; la equivalencia de `ACC-REP-087`, presente. Huellas md5 de `orden`, `cliente`, `movimiento_inventario` y `evento_negocio` **idénticas** antes y después. `verificar_integridad()`: 0 |
| Backend sin tráfico | `rt-rma-uat-api-00060-naw` (`099cccf`), etiqueta `ent1`. Misma configuración que `00057-jiy`: variables, recursos, cuenta de servicio y concurrencia |
| Humo | `/health` 200; `/docs` 404; sin token, 401 en Órdenes, `/client`, `/price-change`, el reporte, administración y compras |
| Permisos con las cuatro cuentas (los corrió el operador, solo lectura) | Todo OK: Recepción sin Historial y con precio; Técnico con Historial, sin precio y con 403 en `/client`; Coordinación y Administración con todo. El reporte trae `ordenes_sin_clasificar`: 2 anulaciones anteriores a REQ001 |
| Frontend sin dominio | `dpl_Hc3Pqti9YDJ5Sushx3yEZNhpGcVc`. Bundle con la ref de São Paulo, la URL pública de la API y solo `sb_publishable_`; `sb_secret_` aparece solo en el control que rechaza claves secretas. Incluye las pantallas nuevas |
| Corte | `update-traffic` a `00060-naw`=100 y `vercel promote` enseguida; después, la etiqueta quitada. `verificar_escalado_uat.py`: OK |
| Verificación publicada | La API pública responde como en el humo; el frontend público sirve el bundle nuevo (`index-DsClPw1h.js`); sin errores en los registros de `00060-naw` |
| Respaldo posterior | `uat/20261209T153818Z`, con `ENSAYO_RESTAURACION_OK` |

**Vuelta atrás:**
- `update-traffic --to-revisions rt-rma-uat-api-00057-jiy=100`;
- `vercel promote dpl_9gVosAxJgzUTQY6mYfUpmwiHSnLx --scope ismaeldarruizbis-projects`;
- la migración se queda: es compatible con la versión anterior (26.1 y 26.5).

**Falta:** la validación funcional del PO en el UAT. P-41 sigue pendiente de su aprobación.

## 27. Entrega 1.1 de los ajustes del UAT: REQ001.1, 005.1 y 010.1 (publicada el 09/12/2026)

**Alcance:** P-41, entrega 1.1 ([`pendientes-producto.md`](pendientes-producto.md)), con DEC-AJ-80 a 82 en `rt-rma-app` `spec/uat-ajustes-e1` `956a343`. Backend, frontend y una migración aditiva e idempotente (`20261209000200`, solo agrega el motivo `CANC-CLIENTE`). No toca inventario, la conciliación ni P-40.

**Punto de partida** (sección 26.7): backend `rt-rma-uat-api-00060-naw` (`099cccf`), frontend `dpl_Hc3Pqti9YDJ5Sushx3yEZNhpGcVc` y 68 migraciones. Se vuelve a verificar en el paso 2.

### 27.1 Compatibilidad

| Combinación | Resultado |
|---|---|
| Base con la migración y backend `00060-naw` | Compatible. El motivo nuevo aparece en el catálogo de cancelación y se puede elegir; no pide descripción |
| Backend nuevo sin la migración | Funciona, sin el motivo predeterminado: el formulario vuelve a pedir el motivo. «Editar datos del equipo» usa la equivalencia existente de `ACC-REP-023`. Igual la migración va primero |
| Frontend anterior con el backend nuevo | Compatible. No muestra «Editar datos del equipo» (solo ofrece las acciones cuyo formulario conoce, VAL-36) |
| Frontend nuevo con el backend anterior | Compatible salvo «Editar datos del equipo», que el backend anterior no publica, así que no aparece. La anulación y «Ver solicitud» funcionan. El corte se hace igual coordinado |

### 27.2 Procedimiento

Igual que la sección 26.2. Cada paso remoto necesita su autorización. **No se crean Órdenes, clientes, solicitudes de compra ni pagos de prueba en el UAT.**

0. **Sesiones:** `gcloud auth login`, `vercel login` y la Supabase CLI.
1. **Integración:** el PR de `feat/uat-ajustes-e1-1` aprobado, con el CI en verde, se integra en `mvp-v2`.
2. **Preflight de solo lectura:**
   - 68 migraciones (la última, `20261209000100`), la revisión y el despliegue actuales, y la cantidad de Órdenes;
   - `select codigo, tipo, nombre, activo, orden from rma.motivo_operativo where tipo = 'CANCELACION' order by orden, codigo;`: `CANC-CLIENTE` no existe todavía.
3. **Respaldo previo y su ensayo:** `ENSAYO_RESTAURACION_OK`. Anotar `uat/<marca>`.
4. **Migración:**

   ```bash
   npx -y supabase@3.1.0 db push --dry-run --remote=pcdnmhzwhzymznojndrn   # SOLO 20261209000200
   npx -y supabase@3.1.0 db push --remote=pcdnmhzwhzymznojndrn
   gcloud storage cp supabase/migrations/20261209000200_uat_ajustes_entrega_1_1.sql gs://rt-rma-uat-respaldos/_herramientas/migraciones/
   ```

   Verificar:
   - 69 migraciones y las mismas tablas;
   - `CANC-CLIENTE` activo, sin descripción obligatoria;
   - `verificar_integridad()` vacío;
   - `00060-naw` sigue atendiendo.
5. **Backend nuevo sin tráfico,** desde el commit integrado de `mvp-v2`, con la plantilla de `00060-naw` y `--no-traffic --tag e11`:
   - **Humo:** `/health` 200; `/docs` 404; sin token, 401 en `/api/orders` y en `PUT /api/orders/<id>/equipment`.
   - **Con cada rol, solo lectura** (el operador, como en 26.7): en una Orden abierta, Recepción, Coordinación y Administración ven `EDITAR_DATOS_EQUIPO` en `acciones_custodia`, y el Técnico no. `GET /api/catalogs/reasons?tipo=CANCELACION` trae `CANC-CLIENTE` primero.
6. **Frontend sin dominio:** `vercel deploy --prod --skip-domain` del mismo commit; bundle con la ref de São Paulo, la URL pública de la API y solo `sb_publishable_`.
7. **Corte coordinado:** `update-traffic --to-revisions <nueva>=100` y `vercel promote <nuevo>`, uno inmediatamente después del otro; después, `--remove-tags e11` y `verificar_escalado_uat.py`.
8. **Validación en la URL pública** (27.3), sin escribir.
9. **Respaldo posterior y su ensayo.**

### 27.3 Validaciones después del corte (sin escribir)

| # | Qué | Esperado |
|---|---|---|
| 1 | Abrir «Anular la Orden» en una Orden abierta y **cerrarlo sin anular** | «El cliente» y «Cliente confirma y luego cancela» ya elegidos, «Observaciones (opcional)», sin casilla y con el botón habilitado |
| 2 | Abrir «Editar datos del equipo» y **cerrarlo sin guardar** | El formulario con los datos actuales; al cambiar el modelo aparece el aviso de precios y piezas |
| 3 | Nueva orden de compra: abrir y cerrar «Ver solicitud» de una solicitud existente, **sin guardar la orden** | Se ve el detalle; la selección y las cantidades no cambian |
| 4 | Inventario y conciliación | Sin cambios: `CONC-0000` y P-40 se ven igual |

Anular, editar un equipo o emitir una orden de compra con datos reales lo hace el PO en su validación funcional, sobre Órdenes que él elija.

### 27.4 Recuperación

- **Falla antes del corte:** no se mueve el tráfico. La migración queda aplicada y es inocua para `00060-naw`.
- **Problema después del corte:**
  - `update-traffic --to-revisions rt-rma-uat-api-00060-naw=100`;
  - `vercel promote dpl_Hc3Pqti9YDJ5Sushx3yEZNhpGcVc --scope ismaeldarruizbis-projects`;
  - **la migración no se revierte.**
- **Datos de la versión nueva con la anterior:** las ediciones de equipo se guardan con las mismas estructuras que la corrección del ingreso (versión de la recepción y evento `ACC-REP-023`), y el paso del historial se vería con su nombre técnico. Las anulaciones con `CANC-CLIENTE` guardan el texto del motivo. Es lo esperado por diseño, y se ensayó en local (27.6).
- **Restaurar el respaldo del paso 3** es el último recurso y necesita su propia autorización.

### 27.5 Checklist

- [ ] PR aprobado y CI en verde; integrado en `mvp-v2`.
- [ ] Preflight: 68 migraciones y `CANC-CLIENTE` inexistente.
- [ ] Respaldo previo con `ENSAYO_RESTAURACION_OK`.
- [ ] Migración `20261209000200`: 69 migraciones e integridad sin problemas.
- [ ] Backend `e11` sin tráfico, con humo y permisos de solo lectura.
- [ ] Frontend sin dominio, con el bundle verificado.
- [ ] Corte coordinado y escalado verificado.
- [ ] Validaciones 1 a 4 de 27.3, sin escribir.
- [ ] Respaldo posterior con su ensayo.
- [ ] `ESTADO_PROYECTO.md` y esta sección con el resultado.

### 27.6 Resultado (09/12/2026): publicada

Lo autorizó el PO el 09/12/2026. Todo el checklist quedó cumplido, salvo las validaciones de 27.3, que se hacen desde el navegador sin escribir, y la validación funcional del PO.

| Paso | Resultado |
|---|---|
| Ensayo de vuelta atrás (local, datos ficticios) | Código nuevo → anterior (`099cccf`) → nuevo, contra PostgreSQL con la migración. Con el anterior: las Órdenes editadas se leen con sus datos y versiones, una editada se entrega, y `CANC-CLIENTE` se lista y se usa. Con el nuevo otra vez: una Orden entregada ya no ofrece la edición (409) y el reporte clasifica las anulaciones. `verificar_integridad()` vacío en cada fase |
| rt-rma-app | `spec/uat-ajustes-e1` publicada (`31c3215..956a343`) |
| Integración | PR #3, por avance rápido: `mvp-v2` `2a3821f..8489afe`. Los cinco workflows en verde sobre `mvp-v2` |
| Preflight (solo lectura) | 68 migraciones (la última, `20261209000100`), 90 tablas, `CANC-CLIENTE` inexistente, `verificar_integridad()`: 0. `00060-naw` con el 100 %; frontend `dpl_Hc3Pqti9YDJ5Sushx3yEZNhpGcVc` |
| Respaldo previo | `uat/20261209T214339Z`, con `ENSAYO_RESTAURACION_OK` |
| Migración | El primer `db push` falló con un 502 de la API de Supabase antes de conectarse: no aplicó nada (seguían 68). El segundo aplicó `20261209000200`, copiada a `_herramientas/migraciones/`. 69 migraciones y 90 tablas; `CANC-CLIENTE` activo, primero y sin descripción obligatoria. Huellas md5 de `orden`, `cliente`, `movimiento_inventario` y `evento_negocio` **idénticas** antes y después. `verificar_integridad()`: 0 |
| Backend sin tráfico | `rt-rma-uat-api-00063-luk` (`8489afe`), etiqueta `e11`. Misma configuración que `00060-naw` |
| Humo | `/health` 200; `/docs` 404; sin token o con un token inválido, 401 en Órdenes, motivos, el reporte, administración y `PUT /equipment` |
| Permisos con las cuatro cuentas (los corrió el operador, solo lectura) | Todo OK: Recepción, Coordinación y Administración con permiso de corregir el ingreso, y el Técnico sin él; `CANC-CLIENTE` primero para todos; `EDITAR_DATOS_EQUIPO` publicado en una Orden abierta |
| Frontend sin dominio | `dpl_6qERHJ499XagyK33jeqcPk8NBbeT`. Bundle con la ref de São Paulo, la URL pública de la API y solo `sb_publishable_`; `sb_secret_` aparece solo en el control que rechaza claves secretas. Incluye las pantallas nuevas |
| Corte | Sin pedidos a `00060-naw` en la hora previa ni eventos de negocio en dos horas. `update-traffic` a `00063-luk`=100 y `vercel promote` 23 segundos después; la etiqueta quitada. `verificar_escalado_uat.py`: OK |
| Verificación publicada | La API pública responde como en el humo (401 también en `/api/reports/operational`); el frontend público sirve el bundle nuevo (`index-MewFG3Rk.js`); sin errores en los registros |
| Respaldo posterior | `uat/20261210T000933Z`, con `ENSAYO_RESTAURACION_OK` (69 migraciones, 90 tablas, integridad sin problemas) |

**Vuelta atrás:**
- `update-traffic --to-revisions rt-rma-uat-api-00060-naw=100`;
- `vercel promote dpl_Hc3Pqti9YDJ5Sushx3yEZNhpGcVc --scope ismaeldarruizbis-projects`;
- la migración se queda: es compatible con la versión anterior (27.1 y el ensayo de arriba).

**Falta:** las validaciones de 27.3 desde el navegador y la validación funcional del PO en el UAT. P-41 sigue pendiente de su aprobación.

## 28. Entrega 2 de los ajustes del UAT: REQ007, 004, 002 y 006 (publicada el 10/12/2026)

**Alcance:** P-42, entrega 2 ([`pendientes-producto.md`](pendientes-producto.md)), con DEC-AJ-83 a 86 en `rt-rma-app` `spec/uat-ajustes-e2`. Rama `feat/uat-ajustes-e2`, desde `mvp-v2` `07c674d`. Backend, frontend, una migración aditiva (`20261210000100`) y un secreto nuevo (`RMA_PIN_CLAVE`). D6 (REQ006) queda pendiente de definición; no incluye REQ008 ni REQ009. No toca la conciliación ni P-40.

**Punto de partida** (sección 27.6): backend `rt-rma-uat-api-00063-luk` (`8489afe`), frontend `dpl_6qERHJ499XagyK33jeqcPk8NBbeT`, 69 migraciones y 90 tablas. Se vuelve a verificar en el paso 2.

### 28.1 Compatibilidad

Ensayada en local con datos ficticios (28.4).

| Combinación | Resultado |
|---|---|
| Base con la migración y backend `00063-luk` | Compatible. Lee las Órdenes nuevas y sus documentos (ignora `formato`), completa trabajos con piezas agregadas y libera sus reservas al interrumpir. No conoce el PIN: **al entregar, devolver o marcar «no recibido» no lo borra** (ver 28.3) |
| Backend nuevo sin la migración | No: el alta, el PIN y las piezas agregadas necesitan la tabla y las columnas nuevas. La migración va primero |
| Backend nuevo sin `RMA_PIN_CLAVE` | La app funciona; el PIN responde 503 `PIN_NO_DISPONIBLE` y la Nueva Orden no lo puede guardar. El secreto se monta en la revisión sin tráfico, antes del corte |
| Frontend anterior con el backend nuevo | No se combina: el alta de una sola pantalla y el PIN solo existen en el frontend nuevo. El corte es coordinado |
| Frontend nuevo con el backend anterior | No se combina: el alta atómica y el PIN no existen en el backend anterior. El corte es coordinado |
| Documentos históricos | Se conservan. Los comprobantes de autorización emitidos antes siguen en el historial y se leen; ya no se emiten nuevos (409) |

### 28.2 Procedimiento

Igual que 27.2. Cada paso remoto necesita su autorización. **No se crean Órdenes, clientes, pagos, solicitudes de compra ni otros datos de prueba en el UAT.**

0. **Sesiones:** `gcloud auth login`, `vercel login` y la Supabase CLI.
1. **Integración:** el PR de `feat/uat-ajustes-e2` aprobado, con el CI en verde, se integra en `mvp-v2`.
2. **Preflight de solo lectura:**
   - 69 migraciones (la última, `20261209000200`), 90 tablas, la revisión y el despliegue actuales, y la cantidad de Órdenes;
   - `supabase/scripts/validacion_uat/precheck_entrega2.sql` (todo en una transacción de solo lectura). Antes de la migración, el bloque 1 da la tabla del PIN y la columna `adicional` inexistentes, y el 3, cero equivalencias de `ACC-REP-084`. El bloque 2 lista los Detalles en progreso: siguen funcionando, y sus piezas pasan a «previstas» (no agregadas). `verificar_integridad()` vacío;
   - el servicio no tiene todavía `RMA_PIN_CLAVE` (`gcloud run services describe … --format` de las variables, sin valores de secretos).
3. **Respaldo previo y su ensayo:** `ENSAYO_RESTAURACION_OK`. Anotar `uat/<marca>`.
4. **Clave del PIN en Secret Manager** (`RMA_PIN_CLAVE`, decisión de 28.5). La clave se genera y se sube en el mismo comando, por la entrada estándar: **nunca se imprime, no se guarda en un archivo y no va al repositorio, al frontend, a Vercel ni a los registros.**

   ```bash
   P=rosariotecno-460217; SA=rt-rma-uat-api@rosariotecno-460217.iam.gserviceaccount.com
   gcloud secrets create rma-uat-pin-clave --project $P --replication-policy automatic \
     --labels entorno=uat,proposito=pin-desbloqueo
   openssl rand -base64 32 | tr -d '\n' | gcloud secrets versions add rma-uat-pin-clave --project $P --data-file=-
   gcloud secrets add-iam-policy-binding rma-uat-pin-clave --project $P \
     --member "serviceAccount:$SA" --role roles/secretmanager.secretAccessor
   ```

   Verificar, sin leer el valor:
   - `gcloud secrets versions list rma-uat-pin-clave`: una sola versión, la 1, habilitada;
   - `gcloud secrets get-iam-policy rma-uat-pin-clave`: solo `rt-rma-uat-api@…` como lector (además de los dueños del proyecto);
   - la longitud del secreto no se comprueba leyéndolo: la comprueba el backend en el paso 6 (con una clave inválida, el PIN responde 503).
5. **Migración:**

   ```bash
   npx -y supabase@3.1.0 db push --dry-run --remote=pcdnmhzwhzymznojndrn   # SOLO 20261210000100
   npx -y supabase@3.1.0 db push --remote=pcdnmhzwhzymznojndrn
   gcloud storage cp supabase/migrations/20261210000100_uat_ajustes_entrega_2.sql gs://rt-rma-uat-respaldos/_herramientas/migraciones/
   ```

   **Verificación de integridad:**
   - 70 migraciones y 91 tablas;
   - `precheck_entrega2.sql` otra vez: la tabla `rma.orden_pin_desbloqueo` vacía, la columna `adicional` presente y las dos equivalencias de `ACC-REP-084` (`AGREGAR_PIEZA_RESERVADA` y `QUITAR_PIEZA_RESERVADA`);
   - huellas md5 de `orden`, `cliente`, `movimiento_inventario` y `evento_negocio` idénticas antes y después (como en 27.6);
   - `verificar_integridad()` vacío;
   - `00063-luk` sigue atendiendo.
6. **Backend nuevo sin tráfico,** desde el commit integrado de `mvp-v2`, con la plantilla de `00063-luk`, `--no-traffic --tag ent2` (Cloud Run exige al menos 3 caracteres) y además `--update-secrets RMA_PIN_CLAVE=rma-uat-pin-clave:1` (versión fijada, nunca `latest`). Verificar con `gcloud run revisions describe` que la revisión tiene `RMA_PIN_CLAVE` desde el secreto y el resto de la configuración igual que `00063-luk`.
   - **Humo:** `/health` 200; `/docs` 404; sin token o con un token inválido, 401 en `/api/orders`, `GET /api/orders/<id>/unlock-pin`, `/unlock-pin/value` y `PUT /unlock-pin`.
   - **Permisos con cada rol, solo lectura** (los corre el operador con sus cuentas, como en 27.6; las contraseñas no pasan por el agente):
     - `GET /api/me` (campo `permisos`): Recepción, Técnico, Coordinación y Administración tienen `PIN_DESBLOQUEO_VER` y `PIN_DESBLOQUEO_GESTIONAR` (DEC-AJ-85 modificada el 10/12/2026);
     - en una Orden abierta existente, `GET /unlock-pin` responde 200 con `registrado: false` para los cuatro roles (la tabla está vacía): eso comprueba que la clave se cargó, porque sin clave válida respondería 503;
     - `GET /api/orders/<id>` y los documentos no tienen ningún campo del PIN;
     - **no se carga ni se modifica un PIN en el UAT** desde la revisión etiquetada: sería escribir en una Orden real. La carga, la modificación y el borrado por rol quedan cubiertos por las pruebas (`test_uat_entrega2_pin.py` y `test_autenticacion_postgres.py`) y por la validación funcional del PO.
7. **Frontend sin dominio:** `vercel deploy --prod --skip-domain` del mismo commit; bundle con la ref de São Paulo, la URL pública de la API y solo `sb_publishable_`; sin `RMA_PIN_CLAVE` (`grep` de `PIN_CLAVE` en el bundle: la clave solo existe en el backend). Incluye la Nueva Orden de una pantalla.
8. **Corte coordinado sin usuarios operando:** el PO avisa a los usuarios y confirma que nadie está cargando Órdenes. Se comprueba que no hubo pedidos de escritura a `00063-luk` en la última hora ni eventos de negocio recientes. `update-traffic --to-revisions <nueva>=100` y `vercel promote <nuevo>`, uno inmediatamente después del otro; después, `--remove-tags ent2` y `verificar_escalado_uat.py`.
9. **Validación en la URL pública** (sin escribir): la API responde como en el humo; el frontend sirve el bundle nuevo; abrir la Nueva Orden y **cerrarla sin guardar**; en una Orden abierta, ver «PIN de desbloqueo: sin registrar» y la Orden de Recepción en sus documentos; sin errores en los registros. Cargar un PIN, crear una Orden o agregar piezas lo hace el PO en su validación funcional, sobre Órdenes que él elija.
10. **Respaldo posterior y su ensayo:** `ENSAYO_RESTAURACION_OK` con 70 migraciones y 91 tablas. Es el primer respaldo que puede contener PIN cifrados.

### 28.3 Vuelta atrás

- **Falla antes del corte:** no se mueve el tráfico. La migración y el secreto quedan; son inocuos para `00063-luk`.
- **Problema después del corte:**
  - `update-traffic --to-revisions rt-rma-uat-api-00063-luk=100`;
  - `vercel promote dpl_6qERHJ499XagyK33jeqcPk8NBbeT --scope ismaeldarruizbis-projects`;
  - **la migración no se revierte** y el secreto no se borra (se necesita para volver a la versión nueva).
- **Riesgos de operar con la versión anterior durante la vuelta atrás** (ensayados en 28.4):
  - **El PIN no se borra al entregar, devolver o marcar «no recibido».** La versión anterior no conoce la tabla. La versión nueva ya no lo muestra cuando el equipo salió (lo oculta aunque quede la fila), pero la fila cifrada queda. **Al volver a la versión nueva**, con autorización y después de un respaldo, se corre `supabase/scripts/validacion_uat/pin_tras_vuelta_atras.sql`: el paso 1 (solo lectura) lista esas filas y el paso 2 (comentado) las borra.
  - Las Órdenes creadas con la versión anterior no tienen los datos de la entrega 2 (garantía según el check-in, piezas agregadas) y siguen las reglas anteriores, como las Órdenes previas a la entrega.
  - La versión anterior puede emitir comprobantes de autorización: quedan como documentos históricos.
  - Los trabajos con piezas agregadas se completan o se interrumpen bien: consume o libera también las agregadas, y la integridad no cambia.
  - Ninguno de estos casos deja datos que la versión nueva no pueda leer.
- **Restaurar el respaldo del paso 3** es el último recurso y necesita su propia autorización. Restaurar un respaldo posterior al corte necesita además la misma clave del PIN (28.5).

### 28.4 Ensayo local de compatibilidad (10/12/2026)

Código nuevo → anterior (`07c674d`) → nuevo, contra PostgreSQL local con todas las migraciones, datos ficticios y una clave descartable. Nada remoto.

| Fase | Resultado |
|---|---|
| A, versión nueva | Seis Órdenes: alta completa en una pantalla (reparación, check-in, seña y PIN), alta sin reparaciones con PIN, pieza agregada antes de iniciar, pieza agregada durante la ejecución (reservada), una reparada lista para entregar con PIN y una cancelada con el equipo en el local con PIN. Orden de Recepción (y recibo) con `formato` nuevo; PDF 200; integridad vacía |
| B, versión anterior | Todas las lecturas 200 (Órdenes, detalles, documentos y PDF). Completó el trabajo con las piezas agregadas (consumió ambas) e interrumpió el otro (reservas en 0). Entregó y devolvió las Órdenes con PIN: **la fila del PIN quedó**. El comprobante de autorización respondió 200 sin crear uno nuevo; reemitir la Orden de Recepción no creó versión (mismo contenido). Una Orden nueva con el alta anterior. Integridad vacía |
| C, versión nueva otra vez | Todo se lee; los documentos conservan su `formato`. Los PIN de las Órdenes entregada y devuelta **no se muestran** (`registrado: false`) aunque quedan las filas; los de las Órdenes abiertas sí. El comprobante de autorización responde 409. Integridad vacía |
| Scripts | `precheck_entrega2.sql`: 91 tablas, las dos equivalencias e integridad vacía. `pin_tras_vuelta_atras.sql`: el paso 1 listó exactamente las dos Órdenes que salieron; el paso 2 borró esas dos y dejó las de las Órdenes abiertas |

### 28.5 La clave del PIN (`RMA_PIN_CLAVE`)

- **Qué es:** 32 bytes aleatorios en base64 (AES-256-GCM). La conoce solo el backend. Cada PIN se cifra con la Orden como dato asociado: una fila copiada a otra Orden no se descifra.
- **Dónde está:** solo en el secreto `rma-uat-pin-clave` de Secret Manager, con la versión fijada en la revisión y acceso de lectura solo para `rt-rma-uat-api@…`. No está en el repositorio, el frontend, Vercel, los respaldos ni los registros. Producción usará su propio secreto y su propia clave.
- **Respaldos:** guardan el PIN **cifrado**, nunca en claro. Se borran a los 35 días (más el borrado suave de 7 del bucket; ver [`RESPALDOS.md`](RESPALDOS.md)). Un respaldo solo se puede usar con la versión de la clave vigente cuando se hizo.
- **Una versión de la clave no se destruye** mientras pueda quedar un respaldo cifrado con ella: al menos 42 días después de dejar de usarla. Mientras tanto se **deshabilita** (`gcloud secrets versions disable`), que es reversible.
- **Rotación:** no hay recifrado. Una versión nueva de la clave deja ilegibles los PIN guardados con la anterior: el sistema responde 503 «no se puede leer con la clave actual» y permite reemplazarlos o borrarlos. El local vuelve a pedirle el PIN al cliente. Se rota solo ante una sospecha de exposición.
- **Si la clave se pierde:** el resto de la app funciona; los PIN guardados quedan ilegibles y se vuelven a cargar. No hay forma de recuperarlos sin la clave, por diseño.
- **Restaurar un respaldo** en el mismo entorno: con la versión de la clave vigente cuando se hizo, que sigue montada mientras no se rote. En otro entorno (por ejemplo, un ensayo local) los PIN no se leen, salvo que se use esa misma clave, que no sale de Secret Manager.

### 28.6 Checklist

- [x] PR aprobado y CI en verde; integrado en `mvp-v2`.
- [x] Preflight: 69 migraciones, 90 tablas, `precheck_entrega2.sql` sin la tabla del PIN y sin `RMA_PIN_CLAVE` en el servicio.
- [x] Respaldo previo con `ENSAYO_RESTAURACION_OK`.
- [x] Secreto `rma-uat-pin-clave` creado, versión 1, acceso solo para `rt-rma-uat-api@…`; la clave no se imprimió ni se guardó.
- [x] Migración `20261210000100`: 70 migraciones, 91 tablas, huellas idénticas e integridad sin problemas.
- [x] Backend `ent2` sin tráfico, con `RMA_PIN_CLAVE=rma-uat-pin-clave:1`, humo y permisos de solo lectura por rol.
- [x] Frontend sin dominio, con el bundle verificado y sin la clave.
- [x] Corte coordinado sin usuarios operando y escalado verificado.
- [x] Validación en la URL pública, sin escribir.
- [x] Respaldo posterior con su ensayo.
- [x] `ESTADO_PROYECTO.md` y esta sección con el resultado.

### 28.7 Resultado (10/12/2026): publicada

Lo autorizó el PO el 10/12/2026. El checklist de 28.6 quedó cumplido.

| Paso | Resultado |
|---|---|
| rt-rma-app | `spec/uat-ajustes-e2` publicada: `e311040` (DEC-AJ-83 a 86) y `7fd1580` (DEC-AJ-85 modificada: Administración también gestiona el PIN) |
| Integración | PR #4 por avance rápido (`mvp-v2` `07c674d..01ef33f`) y PR #5 (`01ef33f..be714f5`, DEC-AJ-85 modificada). CI en verde sobre `mvp-v2` en los dos casos (`postgres` corrió sobre `01ef33f`; el PR #5 no toca sus rutas) |
| Ensayo de compatibilidad | Local, con datos ficticios (28.4) |
| Secreto | `rma-uat-pin-clave` creado antes de la ventana. Versión 1 habilitada; solo `rt-rma-uat-api@…` como lector del secreto. La clave se generó y se subió por tubería: no se imprimió ni quedó en disco. A nivel del proyecto, los dueños también pueden leer secretos ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P1-20) |
| Ventana | Hubo actividad hasta las 21:07:22 UTC: Recepción entregó `OR-000071`. Con la confirmación del PO, sin pedidos desde las 21:07:30 hasta el corte |
| Preflight (solo lectura) | 69 migraciones, 90 tablas, 67 Órdenes, sin la tabla del PIN, sin trabajos en ejecución y `verificar_integridad()` vacío. `verificar_integridad()` se corre con la sesión administrativa en una transacción de solo lectura revertida (`--yes`, como en 24.7); `precheck_entrega2.sql` se corre por bloques, porque `--read-only` no admite `BEGIN` |
| Respaldo previo | `uat/20261210T211617Z`, con `ENSAYO_RESTAURACION_OK` (69 migraciones, 90 tablas, integridad sin problemas) |
| Migración | Simulación: solo `20261210000100`; aplicada y copiada a `_herramientas/migraciones/` (70 archivos; el contenido coincide con el commit salvo los finales de línea). 70 migraciones y 91 tablas; `rma.orden_pin_desbloqueo` vacía; las dos equivalencias de `ACC-REP-084`; integridad vacía |
| Conservación de datos | Huellas md5 de `orden`, `cliente`, `movimiento_inventario` y `evento_negocio` idénticas antes y después. La de `detalle_pieza` cambia porque la migración le agrega dos columnas: calculada sobre las columnas originales, es idéntica, y ninguna fila tiene valor en las nuevas |
| Backend sin tráfico | Primero `00066-mak` (`01ef33f`, etiqueta `ent2`; `e2` es muy corta para Cloud Run). La validación de permisos mostró que Administración gestionaba el PIN solo porque la cuenta del UAT tiene los cuatro roles; el PO aprobó que Administración lo gestione (DEC-AJ-85 modificada). `00066-mak` quedó descartada, sin tráfico ni etiqueta. **Definitiva: `rt-rma-uat-api-00067-keg` (`be714f5`)**, etiqueta `ent2b`; misma configuración que `00063-luk` más `RMA_PIN_CLAVE=rma-uat-pin-clave:1` |
| Humo | `/health` 200; `/docs` y `/openapi.json` 404; sin token o con uno inválido, 401 en Órdenes, en las cuatro rutas del PIN (el `PUT` y el `DELETE` también), el reporte y `/api/me`. Sin errores ni rastros de la clave en los registros |
| Permisos con las cuatro cuentas (los corrió el operador, solo lectura) | Todo OK en `OR-000086`, una Orden abierta con el equipo en el local: los cuatro roles con `PIN_DESBLOQUEO_VER` y `PIN_DESBLOQUEO_GESTIONAR`, `GET /unlock-pin` 200 con `registrado: false` (la clave se cargó bien) y `puede_gestionar: true`, y ningún campo del PIN en la Orden ni en sus documentos. No se cargó ningún PIN |
| Frontend sin dominio | `dpl_GXApHu43TnrREVR7yqoFGqSZRvho` (de `01ef33f`, descartado) y **`dpl_9cwtNKfeKF6GPrRqiXVbnSd6j9oW` (`be714f5`, definitivo)**. Bundle con la ref de São Paulo, la URL pública de la API y solo `sb_publishable_`; `sb_secret_` y `service_role` aparecen solo en la guarda que rechaza claves secretas; sin `PIN_CLAVE` |
| Corte | Huellas iguales a las del preflight. `update-traffic` a `00067-keg`=100 (21:55:47 UTC) y `vercel promote` 6 segundos después; la etiqueta quitada. `verificar_escalado_uat.py`: OK |
| Verificación publicada | La API pública responde como en el humo; el frontend público sirve el bundle nuevo (`index-CchdctUK.js`). Los usuarios volvieron a operar a las 21:57 sin errores: 43 respuestas 200 en el primer minuto |
| Respaldo posterior | `uat/20261210T215740Z`, con `ENSAYO_RESTAURACION_OK` (70 migraciones, 91 tablas, integridad sin problemas) |

**Vuelta atrás** (28.3):
- `update-traffic --to-revisions rt-rma-uat-api-00063-luk=100`;
- `vercel promote dpl_6qERHJ499XagyK33jeqcPk8NBbeT --scope ismaeldarruizbis-projects`;
- la migración y el secreto se quedan;
- al volver a la versión nueva, con un respaldo previo y una autorización específica, `pin_tras_vuelta_atras.sql`.

**Falta:** la validación funcional del PO en el UAT (28.8). P-42 sigue pendiente de su aprobación.

### 28.8 Recorrido para la validación del PO (desde el navegador)

Son operaciones reales: las hace el PO sobre Órdenes que él elige. No se crean datos de prueba.

1. **Nueva Orden en una pantalla.** Cliente, equipo y PIN. Agregar una reparación: el precio y la garantía vienen de la configuración y, si se cambian, piden motivo. Con check-in, la garantía de «Otros» es de 90 días; sin check-in, de 30. Una seña mayor que el total se rechaza. Revisar el resumen y crear: se abre la Orden de Recepción.
2. **Orden de Recepción.** Es el documento principal: tiene las firmas «Recibió por el local» y «Conformidad del cliente», y no muestra el PIN ni el tiempo estimado. En Documentos ya no aparece «Comprobante de autorización».
3. **PIN** (Cliente y equipo → PIN de desbloqueo). Aparece oculto; «Ver» lo muestra. Modificarlo y eliminarlo con cada rol (Recepción, Técnico, Coordinación y Administración). El historial dice quién y cuándo, sin el valor.
4. **Repuestos durante la ejecución** (Taller, en un trabajo iniciado). Primero aparecen los repuestos configurados; después se busca en todo el catálogo. Uno incompatible con el modelo pide confirmar el aviso y un motivo. Al quitarlo antes de consumirlo, la reserva se libera. No pide una nueva autorización del cliente.
5. **Salida del equipo.** Al entregar o devolver una Orden con PIN, el PIN desaparece.

## 29. REQ012: el Técnico crea y define las Órdenes de Equipos RT (publicado el 12/12/2026)

**Alcance:** P-43 ([`pendientes-producto.md`](pendientes-producto.md)), con DEC-AJ-87 en `rt-rma-app` `spec/uat-req012` `44aa3ba` (incluye la ampliación del 11/12/2026: la Orden RT entra sola a la cola con prioridad 4 al habilitarse). Rama `feat/uat-req012-rt-tecnico`, desde `mvp-v2` `69f1353`. Cambia el backend y el frontend, y agrega una migración de datos de permisos (`20261211000100_req012_orden_rt_crear`). No cambia tablas, columnas ni secretos.

**Punto de partida** (sección 28.7):
- backend `rt-rma-uat-api-00067-keg` (`be714f5`);
- frontend `dpl_9cwtNKfeKF6GPrRqiXVbnSd6j9oW`;
- 70 migraciones y 91 tablas.

Se vuelve a verificar en el paso 2.

### 29.1 Compatibilidad

| Combinación | Resultado |
|---|---|
| Base con la migración y backend `00067-keg` | Compatible. El backend anterior solo lee los permisos que conoce: ignora la fila de `ORDEN_RT_CREAR` y sigue usando `ORDEN_CREAR`, que la migración no toca, para las dos clases de Órdenes. Si `PRODUCTOS_RT_CONSULTAR` estaba configurado, el Técnico conserva la consulta de Equipos RT |
| Backend nuevo sin la migración | Funciona, pero **sin la configuración del UAT**: `ORDEN_RT_CREAR` rige con su predeterminado (Recepción y Técnico). Coordinación RMA, que hoy crea Órdenes por la configuración de `ORDEN_CREAR`, perdería el alta de Equipos RT hasta migrar. Por eso **la migración va primero** |
| Frontend anterior con el backend nuevo | Funciona. El frontend anterior habilita «+ Crear Orden» de Equipos RT con `ORDEN_CREAR` y oculta Equipos RT al Técnico con el predeterminado anterior; el backend decide igual con `ORDEN_RT_CREAR`. El corte es coordinado de todos modos |
| Frontend nuevo con el backend anterior | No se combina: el Técnico vería el botón y el backend anterior se lo rechazaría (409) |
| Órdenes RT ya habilitadas sin prioridad | El backend nuevo no las ingresa a la cola: solo entra sola la Orden que se habilita después del corte. Siguen en «Priorizar e ingresar a la cola» |
| Inicialización nueva o reinicio del UAT | Sin filas en `rma.permiso`, rigen los predeterminados del código. El reinicio conserva `rma.permiso` (`c_maestras`), así que se conserva lo migrado. Ningún script de inicialización enumera permisos |

### 29.2 Procedimiento

Cada paso remoto necesita su autorización. **No se crean Órdenes ni otros datos de prueba en el UAT.**

0. **Sesiones:** `gcloud auth login`, `vercel login` y la Supabase CLI.
1. **Integración:** se integra en `mvp-v2` el PR de `feat/uat-req012-rt-tecnico`, aprobado y con el CI en verde. `rt-rma-app` `spec/uat-req012` ya está publicada.
2. **Preflight de solo lectura:**
   - 70 migraciones (la última, `20261210000100`), 91 tablas, la revisión y el despliegue actuales, y la cantidad de Órdenes;
   - `supabase/scripts/validacion_uat/precheck_req012.sql`:
     - **bloque 1:** se anotan las filas actuales de `ORDEN_CREAR` y `PRODUCTOS_RT_CONSULTAR`; se esperan `COORDINADOR_RMA, RECEPCION` en `ORDEN_CREAR` y ninguna fila de `ORDEN_RT_CREAR`;
     - **bloque 2:** debe dar `false`. Si da `true`, el Técnico ya crea Órdenes de clientes externos por configuración: se avisa al PO antes de seguir;
     - **bloque 4b:** se anota la cantidad de Órdenes RT habilitadas sin prioridad;
     - **bloque 5:** vacío.
3. **Respaldo previo y su ensayo:** `ENSAYO_RESTAURACION_OK`. Anotar `uat/<marca>`.
4. **Migración:**

   ```bash
   npx -y supabase@3.1.0 db push --dry-run --remote=pcdnmhzwhzymznojndrn   # SOLO 20261211000100
   npx -y supabase@3.1.0 db push --remote=pcdnmhzwhzymznojndrn
   gcloud storage cp supabase/migrations/20261211000100_req012_orden_rt_crear.sql gs://rt-rma-uat-respaldos/_herramientas/migraciones/
   ```

   Verificación:
   - 71 migraciones y 91 tablas, sin tablas nuevas;
   - `precheck_req012.sql` otra vez:
     - `ORDEN_RT_CREAR` tiene los roles anotados de `ORDEN_CREAR` más `TECNICO`;
     - `ORDEN_CREAR` no cambia;
     - `PRODUCTOS_RT_CONSULTAR`, si tenía fila, suma `TECNICO`;
     - la auditoría tiene una fila con «REQ012» por cada permiso migrado. Si no había un cambio previo auditado de ese permiso, no queda fila (ver 29.4);
   - huellas md5 de `orden`, `cliente`, `movimiento_inventario` y `evento_negocio` idénticas antes y después;
   - `verificar_integridad()` vacío;
   - `00067-keg` sigue atendiendo.
5. **Backend nuevo sin tráfico,** desde el commit integrado, con la plantilla de `00067-keg` (que ya incluye `RMA_PIN_CLAVE`) y `--no-traffic --tag req12`.
   - **Humo:** `/health` 200; `/docs` 404; sin token, 401 en `/api/orders`, `/api/orders/rt-interno` y `/api/rt-products`.
   - **Permisos con cada rol, solo lectura.** Los corre el operador con sus cuentas; las contraseñas no pasan por el agente. Se revisa `GET /api/me`, campo `permisos`:
     - **Técnico:** tiene `ORDEN_RT_CREAR` y `PRODUCTOS_RT_CONSULTAR`, y **no** tiene `ORDEN_CREAR`;
     - **Recepción:** tiene los tres;
     - **Coordinación:** tiene `ORDEN_RT_CREAR` y `ORDEN_CREAR`, por la configuración conservada;
     - **Administración:** sin cambios;
     - además, `GET /api/rt-products` responde 200 para el Técnico.
   - **No se crea ninguna Orden en el UAT.** Crear, definir y rechazar el alta externa quedan cubiertos por las pruebas: `test_req012_rt_tecnico.py`, `test_equipos_rt_postgres.py` y `test_req012_migracion_postgres.py`.
6. **Frontend sin dominio:** `vercel deploy --prod --skip-domain` del mismo commit. El bundle debe tener la ref de São Paulo, la URL pública de la API y solo `sb_publishable_`.
7. **Corte coordinado, sin usuarios operando** (como 28.2, paso 8):
   - `update-traffic` a la revisión nueva y `vercel promote` del despliegue nuevo;
   - se quita la etiqueta `req12`;
   - `verificar_escalado_uat.py`.
8. **Validación en la URL pública, sin escribir.** Con la cuenta del Técnico se ve el menú Equipos RT, el listado y «+ Crear Orden de Reparación», y el formulario se cierra sin guardar. Inicio muestra «Definir trabajos de Equipos RT». `precheck_req012.sql`, bloque 4b: la misma cantidad que en el paso 2 (el despliegue no encoló Órdenes históricas).
9. **Respaldo posterior y su ensayo:** `ENSAYO_RESTAURACION_OK` con 71 migraciones.

### 29.3 Vuelta atrás

- **Falla antes del corte:** no se mueve el tráfico. La migración queda y no afecta a `00067-keg` (29.1).
- **Problema después del corte:**
  - `update-traffic --to-revisions rt-rma-uat-api-00067-keg=100`;
  - `vercel promote dpl_9cwtNKfeKF6GPrRqiXVbnSd6j9oW --scope ismaeldarruizbis-projects`;
  - **la migración no se revierte**: la fila de `ORDEN_RT_CREAR` hace falta para volver a la versión nueva sin perder la configuración.
- **Mientras se opera con la versión anterior** (aceptado por el PO el 11/12/2026):
  - el Técnico deja de crear Órdenes de Equipos RT y de definir sus trabajos en el ingreso;
  - el Técnico conserva la consulta de Equipos RT solo si `PRODUCTOS_RT_CONSULTAR` estaba configurado;
  - las Órdenes ya creadas por el Técnico se conservan y siguen su circuito con los roles anteriores;
  - las Órdenes RT que entraron solas a la cola siguen en cola con prioridad 4; las que se habiliten con la versión anterior vuelven a esperar la priorización manual.
- **Si hiciera falta deshacer los permisos**, sin revertir la migración: Administración los cambia desde Configuración → Roles y permisos, con auditoría.

### 29.4 Riesgos y puntos de atención

- **Auditoría de la migración:**
  - Se atribuye al último usuario que cambió cada permiso, como en `20261120000200`, porque `usuario_id` es obligatorio y no hay un usuario técnico.
  - Si después de un reinicio del UAT no queda auditoría previa de ese permiso, la fila se crea sin registro en `cambio_configuracion`. El preflight (bloque 3) lo muestra.
- **Repetir el bloque de `PRODUCTOS_RT_CONSULTAR`:**
  - Ejecutarlo a mano después de que Administración le quitó la consulta al Técnico se la devuelve.
  - Las migraciones corren una sola vez, así que no aplica al despliegue.
- **Definición en el ingreso:**
  - En las Órdenes RT, la definición depende también de `DETALLE_DEFINIR_TECNICO`. Si Configuración se lo quita al Técnico, crea Órdenes RT que no puede definir.
  - Delegar `ORDEN_RT_CREAR` a Coordinación no le da la definición, igual que antes con `ORDEN_CREAR`.
- **Bandeja `DEFINICION_RT`:** muestra solo Órdenes RT en el ingreso (`REQUERIMIENTO`). Las que están en revisión técnica siguen en «Revisiones técnicas».
- **Ingreso automático a la cola:** solo la Orden RT que se habilita en el mismo comando (el último paso es PROC-REP-140). Una Orden RT habilitada antes del corte no entra sola, aunque se la vuelva a evaluar; la prioriza Recepción o Coordinación. El control de la reparación sigue en `CONTROL_TECNICO` (Recepción por defecto).

### 29.5 Checklist

- [x] PR integrado en `mvp-v2`, con el CI en verde; `spec/uat-req012` publicada.
- [x] Preflight y `precheck_req012.sql` antes de migrar; bloque 2 en `false`.
- [x] Respaldo previo con `ENSAYO_RESTAURACION_OK`.
- [x] Migración simulada (solo `20261211000100`) y aplicada; `precheck_req012.sql` después; huellas iguales; integridad vacía.
- [x] Backend y frontend sin tráfico; humo y permisos de los cuatro roles verificados por el operador.
- [x] Corte sin usuarios operando; etiqueta quitada; escalado verificado.
- [x] Validación pública sin escribir; respaldo posterior con su ensayo.

### 29.6 Resultado (12/12/2026): publicado

Lo autorizó el PO el 11/12/2026; el corte, con la ventana confirmada otra vez el 12/12/2026. El checklist de 29.5 quedó cumplido.

| Paso | Resultado |
|---|---|
| rt-rma-app | `spec/uat-req012` publicada: `44aa3ba` (DEC-AJ-87 con la ampliación del ingreso automático a la cola) |
| Integración | PR #7 por avance rápido (`mvp-v2` `69f1353..e7a399c`). CI en verde sobre `mvp-v2`: frontend, seguridad, funcional, backend y postgres |
| Preflight (12/12, 00:22 UTC) | 70 migraciones, 91 tablas, 73 Órdenes. `ORDEN_CREAR` = Coordinación RMA y Recepción; sin filas de `ORDEN_RT_CREAR` ni de `PRODUCTOS_RT_CONSULTAR`; bloque 2 `false`; bloque 4b en 0; integridad vacía. `DETALLE_DEFINIR_RECEPCION` ya incluía al Técnico por configuración del 01/12 (anterior a REQ012; se informó al PO) |
| Respaldo previo | `uat/20261212T002533Z`, con `ENSAYO_RESTAURACION_OK` (70 migraciones, 91 tablas, integridad sin problemas) |
| Migración (00:32 UTC) | Simulación: solo `20261211000100`; aplicada y copiada a `_herramientas/migraciones/` (71 archivos). 71 migraciones y 91 tablas. `ORDEN_RT_CREAR` = Coordinación RMA, Recepción y Técnico, con su fila de auditoría «REQ012»; `ORDEN_CREAR` sin cambios; `PRODUCTOS_RT_CONSULTAR` sigue sin fila (rige el predeterminado, que incluye al Técnico). Huellas md5 de `orden`, `cliente`, `movimiento_inventario`, `evento_negocio` y `detalle_pieza` idénticas antes y después; bloque 4b en 0; integridad vacía |
| Backend sin tráfico | **`rt-rma-uat-api-00071-wow` (`e7a399c`)**, etiqueta `req12`. Misma configuración que `00067-keg` (variables, secretos, cuenta de servicio, recursos, concurrencia y tiempo de espera); solo cambia la etiqueta `commit` |
| Humo | `/health` 200; `/docs` y `/openapi.json` 404; sin token o con uno inválido, 401 en `/api/orders`, `/api/rt-products`, `/api/me`, `/api/work/inbox` y `POST /api/orders/rt-interno` |
| Frontend sin dominio | **`dpl_GsgCjdwTxgP2f5xAB1CfadF77jaw` (`e7a399c`)**. Bundle `index-B-okArs5.js` con la ref de São Paulo, la URL pública de la API y solo `sb_publishable_`; `service_role` solo en la guarda que rechaza claves secretas; sin `PIN_CLAVE`; incluye `ORDEN_RT_CREAR` |
| Permisos con las cuatro cuentas (los corrió el operador, solo lectura) | Todo OK. **Técnico:** `ORDEN_RT_CREAR` y `PRODUCTOS_RT_CONSULTAR`, sin `ORDEN_CREAR` ni `PRIORIDAD_DEFINIR`; `GET /api/rt-products` 200; bandeja `DEFINICION_RT`. **Recepción:** `ORDEN_RT_CREAR`, `ORDEN_CREAR` y `PRODUCTOS_RT_CONSULTAR`. **Coordinación:** `ORDEN_RT_CREAR` y `ORDEN_CREAR`. **Administración:** la cuenta del UAT tiene los cuatro roles, solo se informa |
| Ventana | El 12/12 hubo operación real con `00067-keg` entre las 12:13 y las 17:51 UTC (`OR-000093` creada y entregada, y otra Orden; última escritura 15:36:45), sin errores. Se suspendió el corte, se repitió el preflight y se hizo un respaldo nuevo. Con la confirmación del PO, sin pedidos desde las 17:51:53 hasta el corte |
| Preflight repetido (18:21 UTC) | 71 migraciones, 91 tablas, 75 Órdenes; permisos y auditoría iguales a los posteriores a la migración; bloque 4b en 0; integridad vacía. Huellas nuevas: `orden` `83d62ed6…`, `cliente` `41ebb996…`, `movimiento_inventario` `2b9cd5de…`, `evento_negocio` `d0eed545…`, `detalle_pieza` `3b312986…` |
| Respaldo previo al corte | `uat/20261212T182340Z`, con `ENSAYO_RESTAURACION_OK` (71 migraciones, 91 tablas, integridad sin problemas) |
| Corte | Sin actividad y huellas iguales al preflight repetido. `update-traffic` a `00071-wow`=100 y `vercel promote` a continuación (18:25 UTC); la etiqueta quitada. `verificar_escalado_uat.py`: OK |
| Verificación publicada (sin escribir) | La API pública responde como en el humo; el frontend público sirve `index-B-okArs5.js`; sin errores en los registros de `00071-wow`; huellas sin cambios; bloque 4b en 0 (no se encolaron Órdenes históricas); integridad vacía |
| Respaldo posterior | `uat/20261212T182632Z`, con `ENSAYO_RESTAURACION_OK` (71 migraciones, 91 tablas, integridad sin problemas) |

No se crearon datos en el UAT ni se modificaron Órdenes reales. La validación en el navegador con la cuenta del Técnico (paso 8) queda para el recorrido del PO.

**Vuelta atrás** (29.3):
- `update-traffic --to-revisions rt-rma-uat-api-00067-keg=100`;
- `vercel promote dpl_9cwtNKfeKF6GPrRqiXVbnSd6j9oW --scope ismaeldarruizbis-projects`;
- la migración se queda.

**Falta:** la validación funcional del PO en el UAT (29.7). P-43 queda pendiente de su aprobación.

### 29.7 Recorrido para la validación del PO (desde el navegador)

Son operaciones reales: las hace el PO sobre equipos que elige. No se crean datos de prueba.

1. **Con la cuenta del Técnico:** el menú Equipos RT, el listado y «+ Crear Orden de Reparación». En el listado general no aparece «+ Nueva orden» de clientes externos.
2. **Alta y definición:** el Técnico crea una Orden RT, carga los trabajos y finaliza la definición. Inicio muestra «Definir trabajos de Equipos RT» mientras está en el ingreso.
3. **Ingreso a la cola:** al habilitarse, la Orden entra sola a la cola con prioridad 4 - Normal, sin pasar por «Priorizar e ingresar a la cola». Si falta un recurso, espera y entra sola al revalidarse.
4. **Prioridad:** Recepción o Coordinación pueden cambiarla después; el Técnico no prioriza Órdenes que esperan priorización.
5. **Clientes externos:** sin cambios; el control de la reparación sigue en Recepción.

## 30. Entregas 1 y 2 de Recepción: REQ007.1, 007.2, 007.4, 002.1, 016 y REQ013 (publicado el 14/12/2026)

**Alcance:** P-45 y P-46 ([`pendientes-producto.md`](pendientes-producto.md)), con DEC-AJ-88, DEC-AJ-89 y DEC-AJ-85 modificada en `rt-rma-app` `spec/uat-recepcion-e1e2` `b5fe0f7`. Rama `feat/uat-recepcion-e1e2`, desde `mvp-v2` `d8d39fb`, con un commit por entrega: `7a2dc24` (Entrega 1, solo frontend) y `cae7349` (Entrega 2, backend y frontend). **Sin migraciones, tablas, columnas, secretos ni cambios de permisos.**

**Punto de partida** (sección 29.6):
- backend `rt-rma-uat-api-00071-wow` (`e7a399c`);
- frontend `dpl_GsgCjdwTxgP2f5xAB1CfadF77jaw`;
- 71 migraciones y 91 tablas.

Se vuelve a verificar en el paso 2.

### 30.1 Compatibilidad

| Combinación | Resultado |
|---|---|
| Backend nuevo con el frontend anterior | Compatible. Solo se agrega `GET /api/clients/search`; las demás rutas no cambian. El alta sigue aceptando `sena` |
| Frontend nuevo con el backend anterior | No se combina: «Buscar cliente o equipo» recibiría 404 y mostraría un error (la Entrega 1 sola sí funciona con el backend anterior). Por eso **el backend va primero** |
| Solo la Entrega 1 | Posible: es solo frontend. Se despliega el frontend del commit `7a2dc24` y el backend no cambia |
| Base de datos | Sin cambios: el buscador solo lee `rma.cliente`, `rma.documento_cliente`, `rma.equipo` y `rma.orden` |
| Permisos | Sin cambios: usa `CLIENTE_BUSCAR` y `ORDENES_CONSULTAR` con la configuración vigente del UAT |

### 30.2 Procedimiento

Cada paso remoto necesita su autorización. **No se crean Órdenes ni otros datos de prueba en el UAT.**

0. **Sesiones:** `gcloud auth login` y `vercel login`. La Supabase CLI no hace falta: no hay migración.
1. **Publicación e integración:**
   - publicar `rt-rma-app` `spec/uat-recepcion-e1e2` (`b5fe0f7`);
   - publicar `feat/uat-recepcion-e1e2` y abrir el PR hacia `mvp-v2`; integrarlo aprobado y con el CI en verde.
2. **Preflight de solo lectura:** 71 migraciones (la última, `20261211000100`), 91 tablas, la revisión y el despliegue actuales, y la cantidad de Órdenes.
3. **Respaldo previo y su ensayo:** `ENSAYO_RESTAURACION_OK`. Anotar `uat/<marca>`. No hay migración; el respaldo deja un punto de restauración conocido.
4. **Backend nuevo sin tráfico,** desde el commit integrado, con la plantilla de `00071-wow` (incluye `RMA_PIN_CLAVE`) y `--no-traffic --tag recep12`.
   - **Humo:** `/health` 200; `/docs` 404; sin token, 401 en `/api/orders` y `/api/clients/search`.
   - **Permisos, solo lectura.** Los corre el operador con sus cuentas; las contraseñas no pasan por el agente.
     - Con Recepción, `GET /api/clients/search?q=<un DNI que ya existe>&usuario_id=<su id>` responde 200. Ningún equipo trae PIN, observaciones, precios ni pagos.
     - Con el Técnico (sin `CLIENTE_BUSCAR`), la misma búsqueda responde 403.
5. **Frontend sin dominio:** `vercel deploy --prod --skip-domain` del mismo commit. El bundle debe tener la ref de São Paulo, la URL pública de la API y solo `sb_publishable_`.
6. **Corte coordinado, sin usuarios operando** (como 29.2, paso 7):
   - `update-traffic` a la revisión nueva y `vercel promote` del despliegue nuevo;
   - se quita la etiqueta `recep12`;
   - `verificar_escalado_uat.py`.
7. **Validación en la URL pública, sin escribir.** Con Recepción:
   - Nueva Orden muestra el orden nuevo de los campos, sin seña y con «Total estimado»;
   - «Consultar datos por DNI» y «Buscar cliente o equipo» aparecen por separado;
   - la búsqueda de un cliente existente muestra sus equipos;
   - se cierra sin guardar.
8. **Respaldo posterior y su ensayo:** `ENSAYO_RESTAURACION_OK` con 71 migraciones.

### 30.3 Vuelta atrás

- **Falla antes del corte:** no se mueve el tráfico; se borra la etiqueta `recep12`.
- **Problema después del corte:**
  - `update-traffic --to-revisions rt-rma-uat-api-00071-wow=100`;
  - `vercel promote dpl_GsgCjdwTxgP2f5xAB1CfadF77jaw --scope ismaeldarruizbis-projects`.
- **Datos:** no hay nada que revertir. El buscador no escribe. Las Órdenes creadas con la versión nueva son Órdenes normales sin seña en el alta, y la versión anterior las opera igual.
- **Solo la Entrega 2:** si el problema es del buscador, se puede volver al frontend del commit `7a2dc24` con el backend nuevo, que es compatible (30.1).

### 30.4 Riesgos y puntos de atención

- **Rendimiento:** con el volumen del UAT la búsqueda responde en decenas de milisegundos (medición local, P-46). Si en el UAT se notara lenta, medir antes de proponer índices ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-37).
- **Autocompletado del PIN:** depende del navegador (P-45).
- **Ventanas emergentes:** «Enviar WhatsApp» puede quedar bloqueado; se ofrece el enlace.

### 30.5 Checklist

- [x] `spec/uat-recepcion-e1e2` publicada; PR integrado en `mvp-v2` con el CI en verde.
- [x] Preflight: 71 migraciones y 91 tablas.
- [x] Respaldo previo con `ENSAYO_RESTAURACION_OK`.
- [x] Backend y frontend sin tráfico; humo y permisos verificados por el operador.
- [x] Corte sin usuarios operando; etiqueta quitada; escalado verificado.
- [x] Validación pública sin escribir; respaldo posterior con su ensayo.

### 30.6 Resultado (14/12/2026): publicado

Lo autorizó el PO el 14/12/2026; el corte, con la ventana confirmada otra vez ese día. El checklist de 30.5 quedó cumplido.

| Paso | Resultado |
|---|---|
| rt-rma-app | `spec/uat-recepcion-e1e2` publicada: `b5fe0f7` (DEC-AJ-88, DEC-AJ-89 y DEC-AJ-85 modificada) |
| Integración | PR #8 por avance rápido (`mvp-v2` `d8d39fb..d0073d0`), con `d0073d0` (P2-37, hipótesis de 300 Órdenes mensuales aprobada). CI en verde en el PR y sobre `mvp-v2`: frontend, seguridad, funcional, backend y postgres. `business/` idéntico a `b5fe0f7` (16 archivos) |
| Backend sin tráfico | **`rt-rma-uat-api-00074-pol` (`d0073d0`)**, etiqueta `recep12`. Misma configuración que `00071-wow` (22 variables, los mismos tres secretos, cuenta de servicio, recursos, concurrencia y tiempo de espera); solo cambia la etiqueta `commit` |
| Humo | `/health` 200; `/docs` y `/openapi.json` 404; sin token o con uno inválido, 401 en `/api/orders`, `/api/me`, `/api/clients/search` y `/api/clients/lookup` |
| Frontend sin dominio | **`dpl_4nfuUWXTbimkouKaiocmrwwkju9C` (`d0073d0`)**. Bundle `index-BqqXQt1w.js` con la ref de São Paulo, la URL pública de la API y solo `sb_publishable_`; `service_role` solo en la guarda que rechaza claves secretas; sin `PIN_CLAVE`. Incluye «Buscar cliente o equipo», «Consultar datos por DNI», `/api/clients/search` y los atributos del PIN; no incluye «Buscar datos» ni «seña y saldo» |
| Permisos con las cuatro cuentas (los corrió el operador, solo lectura) | Todo OK. Búsqueda «mar»: **Recepción, Coordinación y Administración** 200, 9 clientes y 9 equipos, sin campos sensibles ni campos fuera del contrato; **Técnico** (sin `CLIENTE_BUSCAR`) 403; `q` de 101 caracteres, 422. Ningún equipo encontrado tenía una Orden abierta de otro cliente: esa variante del aviso queda cubierta por las pruebas automatizadas |
| Ventana | El 14/12 hubo operación real con `00071-wow` (última escritura: entrega de `OR-000099`, 21:08:30 UTC). El primer preflight (21:11) la detectó y se suspendió el corte. Con la nueva confirmación del PO, sin escrituras desde las 21:08:30; dos cargas de solo lectura de una pestaña abierta (21:15 y 21:25) y ningún pedido desde las 21:25:30 hasta el corte |
| Preflight definitivo (21:25 UTC) | 71 migraciones (la última, `20261211000100`), 91 tablas, 80 Órdenes; integridad vacía. Huellas nuevas como línea base: `orden` `3225924c…`, `cliente` `763c9f67…`, `movimiento_inventario` `e86d70e8…`, `evento_negocio` `84b2dfef…`, `detalle_pieza` `e3ad5857…` |
| Respaldo previo al corte | `uat/20261214T212623Z`, con `ENSAYO_RESTAURACION_OK` (71 migraciones, 91 tablas, integridad sin problemas) |
| Corte | Sin actividad y huellas iguales al preflight definitivo (21:27). `update-traffic` a `00074-pol`=100 y `vercel promote` a continuación (21:28 UTC); la etiqueta quitada. `verificar_escalado_uat.py`: OK |
| Verificación publicada (sin escribir) | La API pública responde como en el humo; el frontend público sirve `index-BqqXQt1w.js`; sin errores en los registros de `00074-pol`; huellas sin cambios; integridad vacía |
| Respaldo posterior | `uat/20261214T212926Z`, con `ENSAYO_RESTAURACION_OK` (71 migraciones, 91 tablas, integridad sin problemas) |

No se crearon datos en el UAT ni se modificaron Órdenes reales, permisos, secretos ni el esquema.

**Vuelta atrás** (30.3):
- `update-traffic --to-revisions rt-rma-uat-api-00071-wow=100`;
- `vercel promote dpl_GsgCjdwTxgP2f5xAB1CfadF77jaw --scope ismaeldarruizbis-projects`;
- no hay datos que revertir.

**Falta:** la validación funcional del PO en el UAT (30.7). P-45 y P-46 quedan pendientes de su aprobación.

### 30.7 Recorrido para la validación del PO (desde el navegador)

Son operaciones reales: las hace el PO con clientes y equipos reales que elige. No se crean datos de prueba. Conviene recargar la página (Ctrl+F5) para tomar el frontend nuevo.

1. **Nueva Orden, con Recepción:** cliente en el orden nombre y apellido, DNI, teléfono; equipo en el orden IMEI, marca, modelo y variante, color, PIN. No hay campo de seña; el resumen muestra «Total estimado».
2. **PIN:** se ve al escribirlo y el navegador no ofrece guardarlo ni autocompletarlo. En una Orden existente, con «Cliente y equipo» abierta, el PIN se ve sin apretar «Ver»; al cerrar la sección o pasar a otra Orden deja de verse.
3. **Dos botones:** «Consultar datos por DNI» (fuente externa, como antes «Buscar datos») y «Buscar cliente o equipo» (historial interno).
4. **Buscador:** buscar un cliente conocido por DNI, por nombre y por el IMEI de un equipo suyo. Se ven sus datos actuales y sus equipos, sin PIN, observaciones, precios ni pagos. «Cargar solo el cliente» y «Cargar cliente y equipo» completan el formulario y todo queda editable. Un equipo con una Orden abierta muestra el aviso, sin bloquear. Se puede cerrar sin guardar.
5. **WhatsApp (al crear una Orden real):** se abre la Orden de Recepción con Imprimir, Descargar y «Enviar WhatsApp»; el mensaje es el aprobado, con el nombre y el teléfono del cliente. Si el navegador bloquea la ventana, se ofrece el enlace.
6. **Documentos:** la descripción de la Orden de Recepción ya no menciona la seña; los documentos emitidos antes no cambian.

## 31. Entrega 3 de Recepción: REQ017, REQ020 y REQ007.5 (preparado, sin ejecutar)

**Estado:** procedimiento preparado el 15/12/2026. **No se ejecutó ningún paso remoto.** La publicación, la integración y cada paso remoto necesitan una autorización posterior y explícita del PO.

**Alcance:** P-47 ([`pendientes-producto.md`](pendientes-producto.md)), con DEC-AJ-90 a 92 en `rt-rma-app` `spec/recepcion-e3` `e98d166` (DEC-AJ-90 a 92 en `e71ed6f`; sobre `spec/uat-recepcion-e1e2` `b5fe0f7`). Rama `feat/recepcion-e3`, desde `mvp-v2` `058b67a` (igual a `origin/mvp-v2` el 15/12/2026), con un commit por requerimiento: `2ca80ad` (REQ020), `26108c4` (REQ007.5) y `fbc2e29` (REQ017, con la migración). Cambia el backend y el frontend y agrega **una migración** (`20261215000100_req017_correccion_ingreso`), que solo reemplaza la función del trigger `rma.recepcion_decidida_no_cambia`. No cambia tablas, columnas, datos, permisos ni secretos.

**Punto de partida** (sección 30.6):
- backend `rt-rma-uat-api-00074-pol` (`d0073d0`);
- frontend `dpl_4nfuUWXTbimkouKaiocmrwwkju9C`;
- 71 migraciones y 91 tablas.

Se vuelve a verificar en el paso 2.

### 31.1 Compatibilidad

| Combinación | Resultado |
|---|---|
| Base con la migración y backend `00074-pol` | Compatible. El backend anterior nunca cambia una recepción confirmada, así que la regla nueva del trigger no lo afecta. Todo lo demás del trigger queda igual: la recepción no se borra, la decisión de custodia no cambia y una recepción «no recibida» no cambia en nada |
| Backend nuevo sin la migración | **No.** Corregir el estado físico o las observaciones de una recepción confirmada choca con el trigger anterior. Por eso **la migración va primero** |
| Frontend anterior con el backend nuevo | Compatible. Solo se agregan `PUT /api/orders/{id}/reception/correction`, `GET /api/inventory/catalog-changes`, los filtros `usuario_id`, `desde` y `hasta` de `GET /api/inventory/movements` y el campo `custodia.orden_recepcion_desactualizada` |
| Frontend nuevo con el backend anterior | No se combina: la corrección y la auditoría del catálogo darían 404. Por eso **el backend va primero**. Los filtros de movimientos se vuelven a aplicar en el navegador, de modo que con el backend anterior la lista no aparenta un filtrado que no hizo |
| Permisos | Sin cambios ni migración de permisos. La corrección usa `INGRESO_CORREGIR`; la auditoría, `INSUMO_CONSULTAR`, `CATEGORIA_INSUMO_CONSULTAR` y `MARCA_CONSULTAR`; los movimientos, `INVENTARIO_CONSULTAR`, con la configuración vigente del UAT |
| Inicialización nueva o reinicio del UAT | La migración es una función (`create or replace`): no tiene datos que conservar |

### 31.2 Procedimiento

Cada paso remoto necesita su autorización. **No se crean Órdenes ni otros datos de prueba en el UAT, ni se corrigen Órdenes reales para probar.**

0. **Sesiones:** `gcloud auth login`, `vercel login` y la Supabase CLI.
1. **Publicación e integración:**
   - publicar `rt-rma-app` `spec/recepcion-e3` (`e98d166`);
   - publicar `feat/recepcion-e3` y abrir el PR hacia `mvp-v2`, que **parte de `origin/mvp-v2`** (no de una rama local desactualizada); integrarlo aprobado y con el CI en verde.
2. **Preflight de solo lectura:**
   - 71 migraciones (la última, `20261211000100`), 91 tablas, la revisión y el despliegue actuales, y la cantidad de Órdenes;
   - huellas md5 de `orden`, `cliente`, `recepcion`, `recepcion_version`, `movimiento_inventario` y `evento_negocio`;
   - `verificar_integridad()` vacío.
3. **Respaldo previo y su ensayo:** `ENSAYO_RESTAURACION_OK`. Anotar `uat/<marca>`.
4. **Migración:**

   ```bash
   npx -y supabase@3.1.0 db push --dry-run --remote=pcdnmhzwhzymznojndrn   # SOLO 20261215000100
   npx -y supabase@3.1.0 db push --remote=pcdnmhzwhzymznojndrn
   gcloud storage cp supabase/migrations/20261215000100_req017_correccion_ingreso.sql gs://rt-rma-uat-respaldos/_herramientas/migraciones/
   ```

   Verificación:
   - 72 migraciones y 91 tablas, sin tablas nuevas;
   - `select obj_description('rma.recepcion_decidida_no_cambia'::regproc)` menciona REQ017;
   - las huellas del paso 2 idénticas: la migración no toca datos;
   - `verificar_integridad()` vacío;
   - `00074-pol` sigue atendiendo.
5. **Backend nuevo sin tráfico,** desde el commit integrado, con la plantilla de `00074-pol` (incluye `RMA_PIN_CLAVE`) y `--no-traffic --tag recep3`.
   - **Humo:** `/health` 200; `/docs` 404; sin token, 401 en `/api/orders`, `/api/inventory/movements` y `/api/inventory/catalog-changes`.
   - **Permisos, solo lectura.** Los corre el operador con sus cuentas; las contraseñas no pasan por el agente:
     - Recepción y Administración: `GET /api/inventory/catalog-changes` responde 200; el Técnico, 403;
     - Recepción: `GET /api/inventory/movements?desde=<hace 7 días>&hasta=<hoy>` responde 200;
     - `GET /api/me` de Recepción incluye `INGRESO_CORREGIR`.
   - **No se corrige ninguna Orden en el UAT.** La corrección, su auditoría, la atomicidad y el trigger quedan cubiertos por `test_recepcion_e3_correcciones.py`, `tests/postgres/test_recepcion_e3_correcciones_postgres.py`, `test_recepcion_documentos_postgres.py` y `test_recepcion_e3_permisos_postgres.py`.
6. **Frontend sin dominio:** `vercel deploy --prod --skip-domain` del mismo commit. El bundle debe tener la ref de São Paulo, la URL pública de la API y solo `sb_publishable_`.
7. **Corte coordinado, sin usuarios operando** (como 30.2, paso 6):
   - `update-traffic` a la revisión nueva y `vercel promote` del despliegue nuevo;
   - se quita la etiqueta `recep3`;
   - `verificar_escalado_uat.py`.
8. **Validación en la URL pública, sin escribir.** Con Recepción:
   - en una Orden en custodia, «Cliente y equipo» muestra «Corregir falla y observaciones del ingreso»; el formulario se cierra sin guardar;
   - Inventario → «Movimientos y cambios» muestra los dos listados, con los filtros;
   - Nueva Orden abre con «Cliente externo» elegido y se cierra sin guardar;
   - las huellas siguen iguales.
9. **Respaldo posterior y su ensayo:** `ENSAYO_RESTAURACION_OK` con 72 migraciones.

### 31.3 Vuelta atrás

- **Falla antes del corte:** no se mueve el tráfico; se borra la etiqueta `recep3`. La migración queda: es compatible con `00074-pol` (31.1).
- **Problema después del corte:**
  - `update-traffic --to-revisions rt-rma-uat-api-00074-pol=100`;
  - `vercel promote dpl_4nfuUWXTbimkouKaiocmrwwkju9C --scope ismaeldarruizbis-projects`;
  - **la migración no se revierte**: el backend anterior funciona con ella y volver a la versión nueva la necesita.
- **Datos:** las correcciones hechas con la versión nueva quedan (versiones de la recepción con motivo y cambios, y el paso en el historial). La versión anterior las lee como las demás versiones de la recepción (DEC-MI-07) y no muestra el aviso de Orden de Recepción desactualizada. Nada que revertir.
- **Revertir la función del trigger** (solo si se pidiera): `create or replace` con la definición anterior de `20261102000600_m2_ordenes_reparaciones.sql`, en una migración nueva, y **solo** si no hay recepciones confirmadas corregidas que deban conservarse. No se recomienda.

### 31.4 Riesgos y puntos de atención

- **Rendimiento de la vista global de movimientos:** lee todas las Órdenes con movimientos y filtra en memoria, como el historial anterior. Medición local en P-47; sin índices ni migraciones adicionales mientras la medición sea satisfactoria.
- **Aviso de Orden de Recepción desactualizada:** solo con evidencia registrada después de la emisión. Una Orden anterior sin esa evidencia no avisa aunque su documento no tenga un dato (decisión del PO, 15/12/2026).
- **Movimientos sin usuario:** las reservas y los consumos de las Órdenes los registra el sistema («Sistema (proceso)»); el filtro por usuario alcanza a los ingresos y ajustes.
- **Zona horaria:** los días de los filtros se interpretan en America/Argentina/Cordoba en el navegador; el backend usa la zona del negocio configurada (UTC−3, la misma).

### 31.5 Checklist

- [ ] Autorización del PO para publicar, integrar y desplegar.
- [ ] `spec/recepcion-e3` publicada; PR desde `origin/mvp-v2` integrado con el CI en verde.
- [ ] Preflight: 71 migraciones, 91 tablas, huellas e integridad.
- [ ] Respaldo previo con `ENSAYO_RESTAURACION_OK`.
- [ ] Migración simulada (solo `20261215000100`) y aplicada; 72 migraciones; huellas iguales; integridad vacía.
- [ ] Backend y frontend sin tráfico; humo y permisos verificados por el operador.
- [ ] Corte sin usuarios operando; etiqueta quitada; escalado verificado.
- [ ] Validación pública sin escribir; respaldo posterior con su ensayo.
## 32. Entrega 4: garantía única por Orden y check-in OK / NO OK (REQ015 y REQ007.3) — preparada, sin publicar

**Alcance:** P-48 ([`pendientes-producto.md`](pendientes-producto.md)), con DEC-AJ-93 y DEC-AJ-94 en `rt-rma-app` `spec/garantias-e4` `d7c89c4` (sobre `spec/recepcion-e3` `e98d166`). Rama `feat/garantias-e4`, **commiteada en local sobre la Entrega 3** (`feat/recepcion-e3` `3beca62`, orden definitivo E3 → E4 → E5, aprobado por el PO el 16/12/2026), sin publicar. El despliegue conjunto de las Entregas 3, 4 y 5 está en la sección 34.

**Migración:** `supabase/migrations/20261216000100_req015_garantia_orden.sql`, **aditiva e idempotente**:

- `rma.orden`: `modelo_garantia` (`POR_DETALLE` por omisión, inmutable por trigger) y cinco columnas nulas (`garantia_dias_ok`, `garantia_dias_no_ok`, `garantia_dias_sugeridos`, `garantia_dias`, `garantia_vence_referencia`), con controles de 0 a 730, «POR_DETALLE sin campos de Orden» y «POR_ORDEN siempre con los plazos de OK y NO OK»;
- `rma.checkin.resultado` nulo (`OK`, `FALLA` o `NO_COMPROBABLE`, coherente con `realizado`);
- tabla nueva `rma.ajuste_garantia_orden`, inalterable (sin UPDATE ni DELETE), solo con la Orden abierta; `select, insert` para `rma_backend`;
- parámetros `GARANTIA_CHECKIN_OK_DIAS` = 90 y `GARANTIA_CHECKIN_NO_OK_DIAS` = 30 (`on conflict do nothing`: no pisa un valor ya cargado).

Con la tabla nueva el esquema pasa de 91 a 92 tablas. Quedó registrada como operativa y dependiente de la Orden en `scripts/inicializacion_uat.py` (`TABLAS_DEPENDIENTES`), `supabase/scripts/reinicio_uat/00_exportar.sql`, `01_reiniciar.sql`, `02_restaurar.sql` y `06_limpiar_e2e.sql`, y en `supabase/tests/10_esquema.sql`, igual que `orden_pin_desbloqueo` (DEC-AJ-85).

No borra ni reescribe datos, no cambia permisos ni Términos. Detalle: [`postgresql/diseno-fisico.md`](postgresql/diseno-fisico.md) (sección de REQ015).

### 32.1 Compatibilidad

| Combinación | Resultado |
|---|---|
| Migración con el backend anterior (`mvp-v2`) | Compatible. El backend anterior no lee las columnas nuevas (su `UPDATE rma.orden` no las nombra); sus INSERT quedan `POR_DETALLE` y los check-in sin `resultado`. Probado: `test_el_backend_anterior_sigue_escribiendo` |
| Órdenes existentes con el backend nuevo | Siguen `POR_DETALLE` (D-G15): garantía por trabajo, ajuste por trabajo y documentos de siempre. Repetir la migración, leerlas y operar otras Órdenes no cambia sus huellas (Orden, trabajos, documentos emitidos, check-in y ajustes por trabajo). Probado: `test_una_orden_anterior_conserva_su_modelo_y_sus_documentos` |
| Órdenes nuevas con el backend anterior (vuelta atrás) | Las lee como Órdenes por trabajo: cada trabajo tiene la copia sincronizada del plazo, así que calcula lo mismo. Sin ajuste: `garantia_dias`, los plazos de OK y NO OK y `PLAZO_RESTANTE` en una Garantía RMA. **Con un ajuste manual** (0 incluido): los dos plazos y el sugerido son los días ajustados y la Garantía RMA queda sin política, para que recalcular el check-in o entregar dé el mismo valor (`test_m3_con_ajuste_el_backend_anterior_recalcula_lo_mismo`). No ve el ajuste por Orden ni el resultado del check-in (quedan guardados) |
| Nuevo despliegue después de una vuelta atrás | Lo que escribió el backend anterior en una Orden nueva se reconcilia al leerla y queda guardado en el próximo cambio: un ajuste por trabajo pasa a ser un ajuste de la Orden (el más reciente, con su motivo, usuario y fecha); los trabajos que agregó reciben la copia de la Orden. Su check-in sin resultado no se reinterpreta: en una Orden abierta la garantía queda a definir y la entrega pide el resultado; en una que entregó él, rige la garantía que aplicó y documentó. La entrega nunca sale con la garantía a definir ni con un check-in sin resultado. Ver 32.3 |
| Frontend nuevo con el backend anterior | No se combina: el alta envía `checkin.resultado` y `garantia`, que el backend anterior no conoce. **El backend va primero** |
| Backend nuevo con el frontend anterior (en caché) | Funciona con límites, probado con sus cuerpos (`test_payloads_del_frontend_anterior` y `test_m1_*`): en una Orden con garantía única, check-in o entrega con `realizado` igual a un resultado explícito vigente: reintento, se conserva la causa; cualquier otro pedido solo con `realizado` (también en el alta, y también `true`): 422 con «Falta el resultado del check-in… Actualizá la página», sin registrar nada (decisión del PO del 16/12/2026); alta con garantía por trabajo: se rechaza con «actualizá la página». En una Orden anterior (por trabajo) el check-in booleano sigue funcionando. Por eso el corte es coordinado |
| Documentos | `documento_emitido.contenido` no cambia. Los nuevos llevan `garantia_orden` y `resultado_checkin`; los anteriores se muestran con su texto de siempre |

### 32.2 Lista de control del despliegue

Cada paso remoto necesita su autorización. **No se crean Órdenes ni datos de prueba en el UAT.**

1. **Integración:** publicar `rt-rma-app` `spec/garantias-e4` y `feat/garantias-e4`; PR hacia `mvp-v2` con el CI en verde; sincronizar `business/` desde `rt-rma-app` en ese momento (no antes).
2. **Preflight de solo lectura:** cantidad de migraciones y tablas, última migración, revisión y despliegue actuales, Órdenes abiertas.
3. **Respaldo previo y su ensayo** (`ENSAYO_RESTAURACION_OK`). Anotar `uat/<marca>`.
4. **Migración** `20261216000100` en el UAT. Verificar: 72 migraciones (sin la Entrega 3) y 92 tablas, columnas nuevas nulas, todas las Órdenes `POR_DETALLE`, dos parámetros, `rma.ajuste_garantia_orden` vacía, permisos y Términos sin cambios.
5. **Backend nuevo sin tráfico** (`--no-traffic --tag garantia4`): humo (`/health` 200, `/docs` 404, 401 sin token) y `GET /api/orders/warranty-parameters` con una cuenta (90 y 30).
6. **Frontend sin dominio** del mismo commit (bundle con la ref de São Paulo y solo `sb_publishable_`).
7. **Corte coordinado sin usuarios operando:** tráfico y `vercel promote`; quitar la etiqueta; `verificar_escalado_uat.py`.
8. **Términos v3 (aprobado por el PO el 15/12/2026):** con Administración, publicar desde **Configuración › Términos y condiciones** la versión 3 con el texto de [`terminos-condiciones-v3-propuesta.md`](terminos-condiciones-v3-propuesta.md). No se carga por migración. Hacerlo inmediatamente después del corte, antes de la primera entrega con la versión nueva.
9. **`GARANTIA_AJUSTAR` para Administración (aprobado por el PO el 15/12/2026):** desde **Configuración › Permisos**, sumar `ADMINISTRADOR` a «Ajustar el plazo de garantía» (quedan Recepción, Coordinación RMA y Administración). No se hace por migración; queda auditado en la configuración. Verificado en local: `test_garantia_ajustar_configurable_para_administracion`.
10. **Validación en la URL pública, sin escribir:** Nueva Orden muestra «Check-in OK» / «Check-in NO OK» con la causa y «Garantía a definir según check-in»; Configuración › Garantía de las Órdenes muestra 90 y 30; una Orden anterior sigue mostrando la garantía por trabajo.
11. **Respaldo posterior y su ensayo.**

### 32.3 Vuelta atrás

- **Antes del corte:** no se mueve el tráfico; se borra la etiqueta. La migración puede quedar: es compatible con el backend anterior (32.1).
- **Después del corte:** tráfico a la revisión anterior y `vercel promote` del despliegue anterior. **No se revierte la migración** (no hace falta y borraría datos de las Órdenes nuevas).
- **Datos:** las Órdenes creadas con la versión nueva quedan con la copia del plazo en cada trabajo (con un ajuste manual, los dos plazos y el sugerido en los días ajustados) y el backend anterior las opera por trabajo con el mismo resultado. Anotar las Órdenes nuevas que se operen durante la vuelta atrás.
- **Nuevo despliegue de la versión nueva** (mismo procedimiento de 32.2, pasos 2 a 7 y 10 y 11; la migración ya está aplicada y no se repite): las Órdenes nuevas que tocó el backend anterior se reconcilian solas (`garantia_orden.normalizar`, al leerlas y antes de cada cambio):
  - un check-in que registró el backend anterior queda como registro anterior, sin resultado: no se reescribe ni se completa, y nunca se interpreta como OK (DEC-AJ-94, punto 5, decisión del PO del 16/12/2026). **Orden abierta:** la garantía queda a definir (salvo un ajuste manual, que no se pisa) y la entrega pide el resultado (409 «registro anterior, sin resultado» si no viene); registrarlo agrega un registro nuevo y conserva los anteriores, y si contradice el «realizado» anterior es una corrección con motivo (422 sin él). **Orden que entregó el backend anterior:** rige la garantía que ese backend aplicó y documentó (los días de OK si registró «realizado», los de NO OK si no), calculada al leerla: una Orden cerrada no se guarda y sus registros y documentos quedan como están (`test_garantia_orden_compatibilidad.py`);
  - un ajuste por trabajo pasa a ser un ajuste de la Orden: si hubo varios, el más reciente (anotar las Órdenes con ajustes distintos por trabajo para revisarlas);
  - los trabajos que agregó reciben la copia de la Orden;
  - una Garantía RMA que entregó el backend anterior (por trabajo, con la garantía de la Orden a definir) toma los días que le quedaban a la garantía original al entregarla (D-G14): no se muestra «sin garantía» ni se extiende. Lo encontró el ensayo con el código real del backend anterior (16/12/2026); lo cubre `test_m4_la_rma_que_entrego_el_backend_anterior_conserva_su_garantia`;
  - la entrega exige la garantía definida y un resultado explícito vigente.
- **Resultado del ensayo local** (PostgreSQL, `test_vuelta_atras_y_nuevo_despliegue`): con la migración aplicada, el SQL del backend anterior agregó un check-in «no realizado» sin resultado, un ajuste por trabajo a 200 días y otra copia de plazos en un segundo trabajo. Al leer la Orden con el backend nuevo: primero, garantía a definir (el check-in sin resultado no la define); después, 200 por el ajuste (`dias_anteriores` vacío, su motivo), con todas las copias en 200, sin guardar. Leerla dos veces no duplicó nada. El primer cambio con el backend nuevo (el resultado explícito NO OK) guardó la garantía de la Orden (sugerida 30, definitiva 200), una fila en `rma.ajuste_garantia_orden` y las copias en 200. Un trabajo agregado después heredó los 200 días. En el JSON (`test_m4_*`): entrega y comprobante con la garantía reconciliada, y la entrega rechazada si la garantía siguiera a definir.
- **Términos v3:** si se vuelve atrás, se puede dejar la v3 (no menciona plazos fijos) o publicar una v4 igual a la v2.
- **Permiso:** quitar `ADMINISTRADOR` de `GARANTIA_AJUSTAR` desde Permisos si el PO lo pide.

### 32.4 Riesgos y puntos de atención

- **Órdenes abiertas al corte:** siguen por trabajo (D-G15) hasta cerrarse; conviven los dos modelos en la operación por un tiempo.
- **Frontend en caché:** una pestaña abierta con el frontend anterior no puede dar de alta con garantía por trabajo (mensaje «actualizá la página»). Pedir Ctrl+F5.
- **Términos:** hasta publicar la v3, el apartado 6 de la v2 contradice la garantía de NO OK (P-08).
- **Garantía RMA sobre una Orden anterior:** usa la vigencia de siempre de los trabajos originales; el vencimiento de referencia se toma de esa vigencia.
- **Garantía RMA (D-G14 y D-G7, aprobado por el PO el 16/12/2026):** vence el mismo día que la garantía original, también si se entrega ese último día (`test_b2_la_rma_entregada_vence_con_la_garantia_original`). No se extiende sola. **La única vía para extenderla es el ajuste manual** con `GARANTIA_AJUSTAR`, motivo y auditoría, como excepción comercial; entonces vence a los días ajustados desde la entrega.
- **Orden interna RT (D-G12):** sin garantía comercial. El ajuste manual no se ofrece en la pantalla y el backend lo rechaza con 409 (conflicto con una regla de negocio; los datos incompletos son 422 y la falta de permiso 403, decisión del PO del 16/12/2026).
- **Elegibilidad de una Garantía RMA:** en una Orden origen POR_ORDEN, solo los trabajos terminados y aprobados en control (D-G13). En una POR_DETALLE, el criterio de siempre: terminados, sin exigir el control.

### 32.5 Checklist

- [ ] `spec/garantias-e4` y `feat/garantias-e4` publicadas; PR integrado con el CI en verde; `business/` sincronizado.
- [ ] Preflight; respaldo previo con su ensayo.
- [ ] Migración `20261216000100` aplicada y verificada.
- [ ] Backend y frontend sin tráfico; humo.
- [ ] Corte sin usuarios operando; etiqueta quitada; escalado verificado.
- [ ] **Términos v3 publicados desde Configuración.**
- [ ] **`GARANTIA_AJUSTAR` configurado para Administración desde Permisos.**
- [ ] Validación pública sin escribir; respaldo posterior con su ensayo.

### 32.6 Integración con la Entrega 3

**Hecha el 16/12/2026** al reubicar esta rama sobre `feat/recepcion-e3`: los conflictos fueron solo de documentación, y el aviso de Orden de Recepción desactualizada quedó unificado (la acción de reemitir también se ofrece cuando cambió la garantía o el check-in; commit propio con su prueba, `test_integracion_e3_e4_avisos.py`). Lo que sigue es el análisis previo.

La Entrega 3 (§31, migración `20261215000100`) toca los mismos archivos en: `services/documentos.py` (aviso de Orden de Recepción desactualizada), `CustodiaOrden.tsx`, `DocumentosOrden.tsx`, `api/ordenes.py`, `api/schemas.py` y `ESTADO_PROYECTO.md`. Al integrar la segunda de las dos ramas hay que resolver esos conflictos y **unificar los dos avisos** (`cambios_sin_reflejar_en_orden_de_recepcion` de la E3 y `garantia_en_orden_de_recepcion_desactualizada` de esta entrega) en uno solo. Las migraciones no se pisan (fechas distintas, tablas distintas).
## 33. Entrega 5: dashboard operativo de Reportes, REQ022 (preparado, sin publicar)

**Alcance:** P-49 ([`pendientes-producto.md`](pendientes-producto.md)), con DEC-AJ-95 en `rt-rma-app` `spec/reportes-e5` (`35346ac`, local). Rama `feat/reportes-e5`, commiteada en local sobre la Entrega 4. **Nada de esta sección está autorizado todavía:** cada paso remoto necesita su autorización. Para el despliegue conjunto con las Entregas 3 y 4 rige la sección 34.

### 33.1 Compatibilidad

| Combinación | Resultado |
|---|---|
| Backend nuevo con el frontend anterior | Compatible. Solo se agregan seis rutas `GET` bajo `/api/reports/dashboard`; `GET /api/reports/operational` y las demás no cambian |
| Frontend nuevo con el backend anterior | No se combina: la pestaña Operativo recibiría 404 y mostraría errores en cada bloque (la pestaña Detalle seguiría funcionando). **El backend va primero** |
| Base de datos | Sin cambios ni migraciones: las consultas solo leen `rma.orden`, `rma.evento_negocio`, `rma.detalle`, `rma.detalle_version`, `rma.tipo_reparacion`, `rma.ejecucion` y `rma.usuario`, con los privilegios vigentes de `rma_backend` (la prueba PostgreSQL lo verifica) |
| Permisos | Sin cambios: `REPORTES_CONSULTAR` para el dashboard y `ORDENES_CONSULTAR` para el enlace a la Orden, con la configuración vigente del UAT |
| Secretos y variables | Sin cambios |

### 33.2 Procedimiento

Como la sección 30.2, con estas diferencias:

1. **Publicación e integración:** `rt-rma-app` `spec/reportes-e5` (DEC-AJ-95) y `feat/reportes-e5` con su PR hacia `mvp-v2`, integrado con el CI en verde. Si las Entregas 3 o 4 se integran antes, resolver los conflictos previstos en P-49 y volver a correr las suites.
2. **Preflight de solo lectura:** la cantidad de migraciones y tablas no cambia con esta entrega.
3. **Respaldo previo y su ensayo**, como siempre.
4. **Backend sin tráfico** con la plantilla de la revisión vigente y una etiqueta propia (por ejemplo `rep5`).
   - **Humo:** `/health` 200; sin token, 401 en `/api/reports/dashboard/summary`.
   - **Permisos, solo lectura,** con las cuentas del operador: `GET /api/reports/dashboard/summary` 200 con cada rol que tenga `REPORTES_CONSULTAR`; si el PO lo restringió, 403 con los demás. `GET /api/reports/dashboard/orders.csv` no trae columnas de cliente, IMEI, PIN ni importes.
5. **Frontend sin dominio** del mismo commit (bundle con la ref de São Paulo, la URL pública de la API y solo `sb_publishable_`).
6. **Corte coordinado** (30.2, paso 6).
7. **Permiso de Reportes (D-E5-12, decisión del PO del 15/12/2026), acción manual con la autorización del PO:** desde Configuración → Roles y permisos, `REPORTES_CONSULTAR` solo para Coordinación RMA y Administración (D-E5-12 modificada por el PO el 17/12/2026: también Recepción; ver 34.7). **Efecto:** Recepción y Técnico dejan de ver Reportes en el menú y pierden **también la pestaña Detalle** (el reporte operativo de siempre); si entran por la URL ven «No tenés permiso para ver los reportes», y la API les responde 403. Se verifica con las cuentas del operador: Coordinación y Administración 200 en `/api/reports/dashboard/summary` y `/api/reports/operational`; Recepción y Técnico 403. Vuelta atrás: devolver el permiso a los cuatro roles desde la misma pantalla.
8. **Validación en la URL pública, sin escribir:** Reportes abre en Operativo; los números de Hoy y Situación actual coinciden con el total del histórico al tocarlos; la pestaña Detalle muestra las tablas de siempre.
9. **Respaldo posterior y su ensayo.**

**Lista de control:**

- [ ] `spec/reportes-e5` publicada (DEC-AJ-95, consolidada con DEC-AJ-90 a 94) y PR integrado en `mvp-v2` con el CI en verde.
- [ ] Preflight y respaldo previo con `ENSAYO_RESTAURACION_OK`.
- [ ] Backend y frontend sin tráfico; humo y permisos verificados por el operador.
- [ ] Corte sin usuarios operando; etiqueta quitada; escalado verificado.
- [ ] `REPORTES_CONSULTAR` configurado solo para Coordinación RMA y Administración, con la autorización del PO (paso 7); Recepción y Técnico sin Reportes, tampoco la pestaña Detalle.
- [ ] Validación pública sin escribir; respaldo posterior con su ensayo.

### 33.3 Vuelta atrás

- **Antes del corte:** no se mueve el tráfico; se borra la etiqueta.
- **Después del corte:** `update-traffic` a la revisión anterior y `vercel promote` del despliegue anterior. No hay datos que revertir: el dashboard no escribe.

### 33.4 Riesgos y puntos de atención

- **Rendimiento:** con el volumen del UAT (decenas de Órdenes) las respuestas medidas en local son de decenas de milisegundos. La primera consulta de cada instancia calcula las situaciones de las Órdenes abiertas ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-45 y P2-46).
- **Quién ve Reportes:** el PO decidió restringir `REPORTES_CONSULTAR` a Coordinación RMA y Administración al desplegar (paso 7). Recepción y Técnico pierden también la pestaña Detalle.

### 33.5 Recorrido para la revisión del PO (desde el navegador)

1. **Reportes → Operativo:** filtros arriba; Hoy (Ingresadas y Cerradas, con «vs. ayer a las HH:MM») y Situación actual (Pendientes y Listas para entregar).
2. **Drill-down:** tocar cada KPI, una fecha del gráfico («Ver ingresadas» o «Ver cerradas»), un punto de los pendientes, una etapa y un tramo de antigüedad. El histórico muestra el chip del filtro y su total coincide con el número tocado; la «×» lo quita.
3. **Filtros:** elegir un origen, un técnico y un tipo; todos los bloques cambian, y «Limpiar filtros» los quita.
4. **Histórico:** ordenar por cada columna, buscar por número o equipo, pasar de página, abrir una Orden y descargar el CSV (sin datos del cliente, IMEI, PIN ni importes).
5. **Celular:** la misma pantalla en 390 px, sin desplazamiento horizontal de la página.
6. **Reportes → Detalle:** las diez tablas de siempre.

## 34. Despliegue conjunto de las Entregas 3, 4 y 5 (publicado el 17/12/2026)

**Estado:** procedimiento preparado el 16/12/2026 y **ejecutado el 16 y 17/12/2026, con la autorización del PO** (resultado en 34.7). Para un despliegue conjunto reemplaza a los procedimientos separados de las secciones 31.2, 32.2 y 33.2; sus tablas de compatibilidad (31.1, 32.1 y 33.1) y sus riesgos siguen vigentes.

**Alcance:**
- P-47 (Entrega 3: REQ017, REQ007.5 y REQ020), P-48 (Entrega 4: REQ015 y REQ007.3) y P-49 (Entrega 5: REQ022), en [`pendientes-producto.md`](pendientes-producto.md).
- Decisiones DEC-AJ-90 a 95, en una sola cadena de `rt-rma-app`.
- **P-50 (REQ007.6) queda fuera:** registrado como requerimiento pendiente.

**Punto de partida** (sección 30.6):
- backend `rt-rma-uat-api-00074-pol` (`d0073d0`);
- frontend `dpl_4nfuUWXTbimkouKaiocmrwwkju9C`;
- 71 migraciones y 91 tablas;
- Términos y condiciones v2 vigentes; `GARANTIA_AJUSTAR` y `REPORTES_CONSULTAR` con los roles actuales.

**Punto de llegada:** 73 migraciones (`20261215000100` de la Entrega 3 y `20261216000100` de la Entrega 4) y 92 tablas (`rma.ajuste_garantia_orden`). La Entrega 5 no tiene migraciones.

### 34.1 Ramas y orden de integración (preparado en local el 16/12/2026)

Cada rama está sobre la anterior, así que cada PR muestra solo su entrega:

| Orden | `rt-rma-mvp` | `rt-rma-app` | Estado |
|---|---|---|---|
| 1 | `feat/recepcion-e3` (`3beca62`), PR #9 | `spec/recepcion-e3` (`e98d166`, DEC-AJ-90 a 92) | Publicadas, CI en verde, sin integrar |
| 2 | `feat/garantias-e4`, sobre `3beca62` | `spec/garantias-e4` (`d7c89c4`, DEC-AJ-93 y 94), sobre `e98d166` | Commiteadas en local |
| 3 | `feat/reportes-e5`, sobre la Entrega 4 | `spec/reportes-e5` (`35346ac`, DEC-AJ-95), sobre `d7c89c4` | Commiteadas en local |

- **`business/`:** cada rama se sincronizó desde su commit de `rt-rma-app`. Como las especificaciones también están encadenadas, ese commit reúne las decisiones de las entregas anteriores: la Entrega 5 queda con DEC-AJ-90 a 95 (`35346ac`). No se sincroniza desde una rama que no incluya las anteriores, porque borraría sus decisiones.
- **Ajuste de integración de E3 y E4** (commit propio en la Entrega 4): con el comprobante de ingreso emitido, la Entrega 3 solo ofrecía la versión nueva de la Orden de Recepción si cambiaba un dato del ingreso; si cambiaban la garantía o el check-in (D-G5), la Entrega 4 avisaba sin ofrecerla. `application/acciones.py` la ofrece en los dos casos; lo cubre `tests/test_integracion_e3_e4_avisos.py`.
- **Integración en `mvp-v2`:** en el orden de la tabla, cada PR con el CI en verde, conservando la historia lineal (como el PR #8). Si un PR se integra con commits nuevos (squash o rebase de GitHub), la rama siguiente se rebasa sobre `mvp-v2` antes de integrarla y se repite su CI.
- **`rt-rma-app`:** los commits `e98d166`, `d7c89c4` y `35346ac` no se reescriben después de publicarlos: `business/` registra `35346ac` como commit esperado y `verify:functional-copy` lo busca.

### 34.2 Compatibilidad del conjunto

| Combinación | Resultado |
|---|---|
| Base con las dos migraciones y backend `00074-pol` | Compatible. Probado en local con el código real de `d0073d0` (34.5) |
| Backend nuevo sin las migraciones | **No.** El trigger anterior rechaza la corrección del ingreso y faltan las columnas de la garantía de la Orden. **Las migraciones van primero** |
| Frontend anterior con el backend nuevo | Compatible con los límites de 32.1. En una Orden nueva, el check-in solo con «realizado» se rechaza con 422 y el mensaje pide actualizar la página |
| Frontend nuevo con el backend anterior | No se combina. **El backend va primero** |
| Permisos y secretos | Sin migraciones de permisos ni secretos nuevos. Hay dos cambios de permisos manuales, con autorización (34.3, pasos 10 y 11) |

### 34.3 Procedimiento

Cada paso remoto necesita su autorización. **No se crean Órdenes ni datos de prueba en el UAT, ni se modifican Órdenes reales para probar.**

0. **Sesiones:** `gcloud auth login`, `vercel login` y la Supabase CLI.
1. **Integración** (34.1), con el CI en verde en cada PR.
2. **Preflight de solo lectura:**
   - 71 migraciones (la última, `20261211000100`) y 91 tablas;
   - la revisión y el despliegue actuales, y la cantidad de Órdenes (abiertas y totales);
   - huellas md5 de `orden`, `detalle`, `checkin`, `cliente`, `recepcion`, `recepcion_version`, `documento_emitido`, `movimiento_inventario`, `evento_negocio`, `pago` y `texto_legal`;
   - `verificar_integridad()` vacío;
   - **estado para poder revertirlo:** los roles que tienen hoy `GARANTIA_AJUSTAR` y `REPORTES_CONSULTAR`, y la versión vigente de los Términos (v2) con su fecha.
3. **Respaldo previo y su ensayo de restauración** ([`RESPALDOS.md`](RESPALDOS.md)): `ENSAYO_RESTAURACION_OK` con 71 migraciones y 91 tablas. Anotar `uat/<marca>`. Es el punto de restauración si hubiera que volver al esquema anterior (34.4).
4. **Migraciones 72 y 73, en una sola ventana:**

   ```bash
   npx -y supabase@3.1.0 db push --dry-run --remote=pcdnmhzwhzymznojndrn   # SOLO 20261215000100 y 20261216000100
   npx -y supabase@3.1.0 db push --remote=pcdnmhzwhzymznojndrn
   gcloud storage cp supabase/migrations/20261215000100_req017_correccion_ingreso.sql supabase/migrations/20261216000100_req015_garantia_orden.sql gs://rt-rma-uat-respaldos/_herramientas/migraciones/
   ```

   Verificación:
   - 73 migraciones y 92 tablas;
   - `obj_description('rma.recepcion_decidida_no_cambia'::regproc)` menciona REQ017;
   - todas las Órdenes `POR_DETALLE`, con las cinco columnas de garantía nulas;
   - `rma.checkin.resultado` nulo en todas las filas;
   - `rma.ajuste_garantia_orden` vacía;
   - `GARANTIA_CHECKIN_OK_DIAS` = 90 y `GARANTIA_CHECKIN_NO_OK_DIAS` = 30;
   - permisos y Términos sin cambios;
   - las huellas del paso 2, idénticas (sobre las columnas anteriores);
   - `verificar_integridad()` vacío;
   - `00074-pol` sigue atendiendo.
5. **Backend nuevo sin tráfico,** desde el commit integrado, con la plantilla de `00074-pol` (incluye `RMA_PIN_CLAVE`) y `--no-traffic --tag e345`.
6. **Frontend sin dominio:** `vercel deploy --prod --skip-domain` del mismo commit. El bundle debe tener la ref de São Paulo, la URL pública de la API y solo `sb_publishable_`.
7. **Validaciones técnicas antes del corte** (contra la URL etiquetada `e345`; nada escribe):
   - **Humo:** `/health` 200 y `/docs` 404. Sin token, 401 en `/api/orders`, `/api/inventory/catalog-changes`, `/api/orders/warranty-parameters` y `/api/reports/dashboard/summary`.
   - **Con las cuentas del operador** (las contraseñas no pasan por el agente):
     - Recepción: `GET /api/inventory/catalog-changes` 200; Técnico, 403;
     - `GET /api/orders/warranty-parameters` devuelve 90 y 30;
     - Coordinación o Administración: `GET /api/reports/dashboard/summary` 200, y los totales coinciden con el histórico;
     - `GET /api/reports/dashboard/orders.csv` sin columnas de cliente, IMEI, PIN ni importes;
     - **Órdenes reales, solo lectura:** el mismo `GET /api/orders/{id}` de una muestra de Órdenes abiertas y entregadas contra `00074-pol` y contra `e345`. La garantía por trabajo, el check-in y los documentos tienen que coincidir: todas son `POR_DETALLE`.
   - Las huellas del paso 2, idénticas.
   - El frontend nuevo usa la URL pública de la API, que hasta el corte atiende `00074-pol`: antes del corte solo se verifica el bundle.
8. **Corte coordinado, sin usuarios operando** (como 30.2, paso 6):
   - `update-traffic` a la revisión nueva y `vercel promote` del despliegue nuevo;
   - se quita la etiqueta `e345` y se corre `verificar_escalado_uat.py`;
   - se pide a los usuarios Ctrl+F5: un frontend en caché no registra el resultado del check-in (32.4).
9. **Términos v3** (aprobado por el PO el 15/12/2026; acción manual con su autorización, inmediatamente después del corte): con Administración, desde **Configuración › Términos y condiciones**, publicar la versión 3 con el texto de [`terminos-condiciones-v3-propuesta.md`](terminos-condiciones-v3-propuesta.md). No hay circuito nuevo de aceptación. La v2 queda en el historial y los comprobantes ya emitidos no cambian.
10. **`GARANTIA_AJUSTAR` para Administración** (aprobado el 15/12/2026; acción manual): desde **Configuración › Permisos**, sumar `ADMINISTRADOR` a «Ajustar el plazo de garantía». No se cambia ningún otro rol.
11. **`REPORTES_CONSULTAR` para Coordinación RMA, Administración y Recepción** (D-E5-12, modificada por el PO el 17/12/2026 al desplegar; antes, solo Coordinación RMA y Administración; acción manual), desde **Configuración › Permisos**. **Efecto:** el Técnico deja de ver Reportes y pierde también la pestaña Detalle (el reporte operativo de siempre).
12. **Validación en la URL pública, sin escribir ni modificar Órdenes reales:**
    - **Entrega 3:**
      - en una Orden en custodia, «Corregir falla y observaciones del ingreso» se ofrece y se cierra sin guardar;
      - Inventario › «Movimientos y cambios» muestra los dos listados;
      - Nueva Orden abre con «Cliente externo» y se cierra sin guardar.
    - **Entrega 4:**
      - Nueva Orden muestra «Check-in OK» / «Check-in NO OK» con la causa y «Garantía a definir según check-in»;
      - Configuración › Garantía de las Órdenes muestra 90 y 30;
      - una Orden abierta anterior sigue mostrando su garantía por trabajo;
      - Términos muestra la v3;
      - Permisos muestra Administración en `GARANTIA_AJUSTAR`.
    - **Entrega 5:**
      - Reportes abre en Operativo, y cada KPI coincide con el total del histórico al tocarlo;
      - el Técnico ya no ve Reportes; Recepción sí (D-E5-12 modificada).
    - Las huellas del paso 2 siguen iguales (salvo `texto_legal`, con la v3 agregada).
13. **Respaldo posterior y su ensayo de restauración:** `ENSAYO_RESTAURACION_OK` con 73 migraciones y 92 tablas, incluida `rma.ajuste_garantia_orden`.

### 34.4 Vuelta atrás y nuevo despliegue

- **Falla antes del corte:**
  - no se mueve el tráfico y se borra la etiqueta `e345`;
  - las migraciones quedan: son compatibles con `00074-pol` (34.2 y 34.5);
  - Términos y permisos no se tocaron todavía.
- **Problema después del corte:**
  - `update-traffic --to-revisions rt-rma-uat-api-00074-pol=100`;
  - `vercel promote dpl_4nfuUWXTbimkouKaiocmrwwkju9C --scope ismaeldarruizbis-projects`;
  - **las migraciones no se revierten:** el backend anterior funciona con ellas, revertirlas borraría las garantías de las Órdenes nuevas, y el nuevo despliegue las necesita;
  - se anotan las Órdenes nuevas (`POR_ORDEN`) que se operen durante la vuelta atrás.
- **Permisos** (con la autorización del PO, desde Configuración › Permisos, con los roles anotados en el paso 2):
  - `REPORTES_CONSULTAR`: con el backend anterior no hay dashboard, y la restricción le quita a Recepción y Técnico el reporte de siempre. **Se restituyen los roles anteriores** si la vuelta atrás dura más que la jornada o si el PO lo pide.
  - `GARANTIA_AJUSTAR` para Administración: el backend anterior lo usa para el ajuste por trabajo, sin las restricciones de M2 (Equipos RT y Garantía RMA), como ya lo tienen Recepción y Coordinación. **Se quita a `ADMINISTRADOR`** mientras dure la vuelta atrás, salvo que el PO decida lo contrario.
  - En el nuevo despliegue se vuelven a aplicar los pasos 10 y 11.
- **Términos y condiciones:**
  - las versiones no se borran ni se reactivan: publicar solo agrega una versión vigente desde ese momento;
  - cada comprobante guarda la versión con la que se emitió (DEC-AJ-09); los ya emitidos no se modifican;
  - **coherencia de la v3 con el backend anterior:** la v3 no escribe días y remite al plazo y al vencimiento del comprobante, que siempre son los que aplicó el backend que entregó. Con el backend anterior, el comprobante muestra el plazo por trabajo: en las Órdenes nuevas es el mismo en todos los trabajos (la copia de la Orden). En las Órdenes que cree el backend anterior, las reglas por trabajo pueden dar plazos distintos, y la v3 habla de «la garantía de la Orden»;
  - **criterio:** en una vuelta atrás corta se deja la v3. Si se prolonga, o si el backend anterior va a crear Órdenes nuevas con trabajos de plazos distintos, se publica una **versión 4 con el texto de la v2** (autorización del PO). En el nuevo despliegue, si se publicó la v4, se publica una **versión 5 con el texto de la v3** (paso 9).
- **Garantías de las Órdenes nuevas, si el backend anterior las opera** (DEC-AJ-94, punto 5; [`DESPLIEGUE_UAT.md`](DESPLIEGUE_UAT.md) 32.3; `tests/test_garantia_orden_compatibilidad.py` y `tests/postgres/test_garantia_orden_postgres.py`):
  - **durante la vuelta atrás:** el backend anterior opera por trabajo con la copia del plazo de la Orden y da el mismo resultado. Su check-in es booleano (sin OK / NO OK ni causa). Las Órdenes que crea son `POR_DETALLE` y lo siguen siendo;
  - **al volver, Orden abierta:** el check-in del backend anterior queda como «registro anterior», sin resultado. No se reescribe, no se completa y nunca se interpreta como OK. La garantía queda a definir, salvo un ajuste manual, que se conserva. La entrega se rechaza (409) hasta registrar un resultado explícito, que se agrega como registro nuevo; si contradice el «realizado» anterior, exige motivo (422 sin él). Un resultado explícito previo no se pisa: el registro del backend anterior queda después, y es el que rige;
  - **al volver, Orden entregada por el backend anterior:** está cerrada y no se modifica. Su garantía es la que ese backend aplicó y documentó (su regla sobre la copia de la Orden), calculada al leerla, sin inventar un resultado y sin tocar sus registros ni sus documentos. Si antes hubo un OK con la versión nueva y el backend anterior lo corrigió a «no realizado» antes de entregar, rige lo que entregó (30 días) y el registro OK se conserva. Una Garantía RMA entregada por el backend anterior conserva los días que le quedaban a la garantía original;
  - **límite:** en esas Órdenes cerradas la garantía calculada no se guarda en `rma.orden.garantia_dias` ([`DEUDA_TECNICA.md`](DEUDA_TECNICA.md), P2-41). El dashboard no usa la garantía.
- **Nuevo despliegue:** se repiten los pasos 2, 3 y 5 a 13, sin el 4 (las migraciones ya están).
- **Restaurar el respaldo del paso 3:** solo como último recurso y con autorización, porque pierde todo lo operado después.

### 34.5 Ensayo local de vuelta atrás y nuevo despliegue

Ensayos del 16/12/2026, **solo en PostgreSQL local y con datos sintéticos**. Cada fase corrió con el código real de su versión: el backend anterior `d0073d0` y el backend nuevo. La base se borró al terminar.

1. **Base como el UAT:** 71 migraciones y 91 tablas. El backend anterior crea cuatro Órdenes históricas: dos entregadas (con check-in, sin check-in y ajuste por trabajo), una en reparación con una corrección del ingreso y una en cola. Se guarda la huella md5 de cada fila (496 filas de las 91 tablas).
2. **Las dos migraciones:**
   - 73 migraciones y 92 tablas;
   - las 496 filas, idénticas; solo aparecen 2 filas nuevas, los parámetros de 90 y 30 días;
   - todas las Órdenes quedan `POR_DETALLE`.
3. **Backend nuevo:**
   - las históricas siguen igual;
   - se crean Órdenes nuevas: check-in NO OK corregido a OK con motivo, más una corrección del ingreso de la Entrega 3 (A); sin check-in (B); NO OK con falla (C); ajustada a 150 días (D); interna RT (E); y una entregada (G) con su Garantía RMA (F).
4. **Vuelta atrás al backend anterior:**
   - lee todas sin errores;
   - la garantía que calcula por trabajo coincide con la de la Orden (90, 30, 150 y 0, y el mismo vencimiento de la RMA);
   - opera: registra un check-in «no realizado» en B, ajusta un trabajo de D a 180, agrega un trabajo en A, entrega C y la Garantía RMA, y crea una Orden nueva (H).
5. **Nuevo despliegue del backend nuevo:**
   - **B (abierta, check-in del anterior sin resultado):** la garantía queda a definir y el registro no se interpreta como OK. Al registrar NO OK con la versión nueva, toma 30 días; `rma.checkin` conserva el registro anterior sin resultado y agrega el nuevo;
   - el ajuste por trabajo de D pasa a la Orden con su motivo (150 y luego 180); el trabajo agregado en A recibe la copia; C mantiene su causa NO OK y los 30 días con el vencimiento de su entrega; F conserva el vencimiento original; H sigue `POR_DETALLE`; las históricas devuelven el mismo JSON;
   - leer no escribe ninguna fila. Después de modificarlas con el backend nuevo, lo reconciliado queda guardado sin duplicar ajustes;
   - **huellas:** de las 496 filas anteriores al despliegue, 495 iguales y 1 cambiada por la operación (el stock de un insumo), ninguna borrada. De las filas de la fase 3: 751 iguales; 9 cambiadas, todas de las Órdenes operadas a propósito; ninguna borrada.

**Resultados por corrida:**
- **Primera corrida** (antes de las decisiones del 16/12): 112 verificaciones, 111 OK y 1 defecto real del backend nuevo. Una Garantía RMA entregada por el backend anterior se mostraba «sin garantía», aunque el dato de la base estaba intacto. Se corrigió en la Entrega 4 (32.3), con su prueba.
- **Segunda corrida,** con la corrección: 118 verificaciones, 117 OK.
- **Tercera corrida, con el código final** (`feat/reportes-e5`, que incluye las Entregas 3 y 4 y la regla del check-in sin resultado): 120 verificaciones, 119 OK. El único resultado no OK es esperado y es el mismo de la segunda corrida: la Orden RMA ya entregada está cerrada y rechaza escrituras (409 `ORDEN_CERRADA`). Iniciar otra Garantía RMA desde ella funciona y conserva el vencimiento.
- **Límite:** en una Orden cerrada así, la garantía reconciliada se calcula al leerla y no se guarda en `rma.orden` (P2-41). El dashboard no usa la garantía.

### 34.6 Lista de control

- [x] Autorización del PO para publicar las ramas, integrar y desplegar.
- [x] PR #9 (Entrega 3) integrado; PR de la Entrega 4 (con el ajuste de 34.1) y PR de la Entrega 5, cada uno con el CI en verde.
- [x] `rt-rma-app` `spec/garantias-e4` y `spec/reportes-e5` publicadas sin reescribir; `business/` de `mvp-v2` con `35346ac`; `verify:functional-copy` y `validate:all` OK.
- [x] Preflight: 71 migraciones, 91 tablas, huellas, integridad, roles de los dos permisos y versión vigente de los Términos anotados.
- [x] Respaldo previo con `ENSAYO_RESTAURACION_OK`.
- [x] Migraciones 72 y 73 simuladas (solo `20261215000100` y `20261216000100`) y aplicadas: 73 migraciones y 92 tablas, huellas iguales, integridad vacía.
- [x] Backend sin tráfico y frontend sin dominio; validaciones técnicas del paso 7 (humo, lecturas del operador y Órdenes reales comparadas).
- [x] Corte sin usuarios operando; etiqueta quitada; escalado verificado; aviso de Ctrl+F5.
- [x] **Términos v3 publicados desde Configuración.**
- [x] **`GARANTIA_AJUSTAR` configurado para Administración desde Permisos.**
- [x] **`REPORTES_CONSULTAR` para Coordinación RMA, Administración y Recepción desde Permisos** (D-E5-12 modificada el 17/12/2026; quita la pestaña Detalle al Técnico).
- [x] Validación pública sin escribir (Entregas 3, 4 y 5).
- [x] Respaldo posterior con su ensayo: 73 migraciones y 92 tablas.
- [ ] (No aplica: sin vuelta atrás.) Si hubo vuelta atrás: permisos y Términos según 34.4, y las Órdenes nuevas operadas, anotadas.

### 34.7 Resultado (17/12/2026): publicado

Lo autorizó el PO el 16/12/2026 (Etapa A, preparación) y el 17/12/2026 (Etapa B, con la ventana de mantenimiento confirmada y los empleados sin operar). La lista de control de 34.6 quedó cumplida.

| Paso | Resultado |
|---|---|
| Integración | `mvp-v2` por avance rápido, sin squash ni reescrituras: `058b67a..3beca62` (PR #9), `..d7f7d5d` (PR #10) y `..ab14c1d` (PR #11). CI en verde en cada PR y sobre `mvp-v2` después de cada integración. `rt-rma-app` `spec/garantias-e4` (`d7c89c4`) y `spec/reportes-e5` (`35346ac`) publicadas sin reescribir |
| Etapa A (16/12, solo lectura) | `00074-pol` (`d0073d0`) al 100 %, con 22 variables y 3 secretos fijados; `dpl_4nfuUWXTbimkouKaiocmrwwkju9C` en producción y el proyecto de Vercel sin vínculo con Git. Job de respaldo, scripts y 71 migraciones de `_herramientas` verificados (3 con CRLF, contenido idéntico al de Git). `db push --dry-run`: solo `20261215000100` y `20261216000100`. Términos v3 armados desde la v2 real del UAT (solo los apartados 1 y 6) y aprobados por el PO |
| Línea base definitiva (16/12, 23:25 UTC) | 71 migraciones, 91 tablas, 94 Órdenes; integridad vacía; dos corridas idénticas. Última escritura 21:28 UTC, último pedido a la API 21:42 (lectura). `GARANTIA_AJUSTAR` y `REPORTES_CONSULTAR` sin fila (predeterminados); Términos v2 vigentes. Huellas md5 de 11 tablas (`orden` `8ef20eef…`, `checkin` `86d566aa…`, `documento_emitido` `115ec598…`, `texto_legal` `10ddbde8…`) |
| Respaldo previo | `uat/20261216T232718Z` (`rt-rma-respaldo-db-bt79x`): 71 migraciones, 91 tablas, 9 cuentas. Ensayo `x685w`: `ENSAYO_RESTAURACION_OK` (91 tablas con sus conteos e integridad, secuencias, 9 cuentas) |
| Migraciones | Actividad sin cambios y dry-run repetido; `db push --yes` aplicó `20261215000100` y `20261216000100`; subidas a `_herramientas/migraciones/` desde `git show ab14c1d` (73). Verificación: 73 migraciones y 92 tablas; trigger REQ017; 94 Órdenes `POR_DETALLE` sin garantía de Orden; `checkin.resultado` nulo en las 87 filas; `ajuste_garantia_orden` vacía; parámetros 90 y 30; **las 11 huellas idénticas a la línea base** (sobre las columnas anteriores); integridad vacía; `00074-pol` atendiendo sin errores |
| Backend sin tráfico | **`rt-rma-uat-api-00077-tuz` (`ab14c1d`)**, etiqueta `e345`. Configuración idéntica a `00074-pol` (22 variables, los mismos tres secretos, cuenta de servicio, recursos, escalado, concurrencia y tiempo de espera); solo cambian la etiqueta `commit` y la imagen. Humo: `/health` 200; `/docs` y `/openapi.json` 404; 401 sin token y con token inválido en 8 rutas, incluidas las del dashboard |
| Frontend sin dominio | **`dpl_Hgx9B5bcKHo53MzZd2YLxp66hLBa` (`ab14c1d`)**, bundle `index-Du8GR9WQ.js`: ref de São Paulo, URL pública de la API, solo `sb_publishable_`, sin JWT ni `PIN_CLAVE`; incluye el dashboard, «Check-in OK», «Movimientos y cambios» y «Garantía a definir» |
| Validaciones antes del corte (operador, solo lectura) | Todo OK salvo la comparación de Órdenes: 88 de 94 idénticas y 94 de 94 documentos idénticos. Las 6 restantes (OR-000092, 102, 103, 111, 112 y 113, las abiertas de clientes externos con la recepción confirmada) solo suman la acción `CORREGIR_DATOS_INGRESO` de REQ017 y los campos nuevos de REQ015 y REQ007.3 (`modelo_garantia` `POR_DETALLE`, `garantia` nula, `resultado` del check-in nulo, `orden_recepcion_desactualizada` vacía); ninguna acción quitada ni cambiada y ningún valor anterior modificado. En los documentos, `garantia_orden` y `resultado_checkin` aparecen nulos al leerlos: el documento guardado no cambia (huella de `documento_emitido` igual). Aprobado por el PO como cambio funcional aprobado |
| Corte (17/12, 00:18 UTC) | Sin escrituras desde la línea base (huellas, conteos y actividad iguales; solo lecturas de las validaciones). `update-traffic` a `00077-tuz`=100 y `vercel promote` a continuación; etiqueta `e345` quitada; `verificar_escalado_uat.py`: OK. Sin errores en `00077-tuz` |
| Términos v3 (paso 9) | Publicados por Administración desde Configuración: versión 3 vigente desde 00:24:59 UTC; contenido idéntico al aprobado (la v2 con los apartados 1 y 6 reemplazados) |
| `GARANTIA_AJUSTAR` (paso 10) | Recepción, Coordinación RMA y Administración (00:25:49 UTC, auditado) |
| `REPORTES_CONSULTAR` (paso 11) | **Administración, Coordinación RMA y Recepción**; el Técnico no (00:26:07 UTC, auditado). El PO aprobó esta configuración el 17/12/2026: D-E5-12 modificada (DEC-AJ-95, `rt-rma-app` `a0c4647`) |
| Validación pública (paso 12) | Corrida por el operador con sus cuatro cuentas (00:40 UTC, solo lectura, contra la URL pública): **16 de 16 controles OK.** Cuentas y permisos efectivos: Recepción y Coordinación RMA con `GARANTIA_AJUSTAR` y `REPORTES_CONSULTAR`, Técnico sin ninguno de los dos. «Movimientos y cambios»: Recepción 200, Técnico 403. Parámetros 90 y 30. Dashboard: Coordinación RMA y Administración 200 (286 y 226 ms), el KPI de pendientes igual al total del histórico (6 y 6), Recepción 200 y Técnico 403. CSV sin cliente, IMEI, PIN ni importes. 94 Órdenes, todas `POR_DETALLE`. Verificación final de la base (00:41 UTC): huellas, conteos y actividad iguales a los de las 00:28; integridad vacía |
| Huellas finales (00:28 UTC) | 10 de 11 iguales a la línea base; solo `texto_legal` cambió (2 → 3 filas, la v3). 94 Órdenes `POR_DETALLE`, `checkin.resultado` nulo, `ajuste_garantia_orden` vacía; integridad vacía; la única actividad nueva son los dos cambios de permisos |
| Respaldo posterior | `uat/20261217T002906Z` (`x8mbv`): 73 migraciones, 92 tablas (incluida `ajuste_garantia_orden`, 0 filas), 3 Términos, 9 cuentas. Ensayo `djr9c`: `ENSAYO_RESTAURACION_OK` (73 migraciones aplicadas, 92 tablas con sus conteos e integridad, secuencias, 9 cuentas) |

No se crearon datos de prueba en el UAT ni se modificaron Órdenes reales, documentos históricos, secretos ni el entorno de producción.

**Vuelta atrás** (34.4):
- `gcloud run services update-traffic rt-rma-uat-api --region southamerica-east1 --project rosariotecno-460217 --to-revisions rt-rma-uat-api-00074-pol=100`;
- `vercel promote dpl_4nfuUWXTbimkouKaiocmrwwkju9C --scope ismaeldarruizbis-projects`;
- las migraciones no se revierten;
- permisos desde Configuración: `GARANTIA_AJUSTAR` vuelve a Recepción y Coordinación RMA; `REPORTES_CONSULTAR` a los cuatro roles si la vuelta atrás se prolonga;
- Términos: con una vuelta atrás corta se deja la v3. Si se prolonga, la versión compatible con el modelo anterior **no repone la contradicción de la v2** entre «no cuentan con garantía» y los 30 días que otorga el sistema (aclaración del PO del 16/12/2026): su texto se acuerda con el PO antes de publicarla.

**Mejora menor para las próximas validaciones (aceptada por el PO el 17/12/2026, sin repetir este despliegue ni sus validaciones):** el script de validación pública del paso 12 lee la cabecera del CSV de Reportes como una sola columna, porque el CSV usa `;` como separador. El control de este despliegue es válido igual: busca las columnas prohibidas en el texto completo de la cabecera, y la cabecera se revisó a mano. Para la próxima, el script tiene que separar las columnas por `;`.

**Falta:** la validación funcional del PO en el UAT (33.5 y el recorrido de las Entregas 3 y 4). P-47, P-48 y P-49 quedan pendientes de su aprobación.

## 35. P-50, REQ007.6: precio no obligatorio en Nueva Orden (preparado, sin publicar)

Commit local autorizado por el PO el 17/12/2026 (validaciones finales); rama publicada en el PR #13, sin integrar. Revisión del PO del 20/12/2026 (DEC-AJ-98, autorización automática) y cierre aprobado el 21/12/2026: commit local `57870ba`, sin publicar. **Sin integración, migración remota ni despliegue:** cada paso remoto necesita su autorización. Decisiones: DEC-AJ-96 y DEC-AJ-98, que reemplaza a DEC-AJ-97 ([`pendientes-producto.md`](pendientes-producto.md), P-50).

### 35.1 Compatibilidad

- **Dos migraciones** ([`postgresql/diseno-fisico.md`](postgresql/diseno-fisico.md)):
  - `20261217000100_p50_precio_pendiente.sql`, la 74: reemplaza la vista `rma.v_orden_saldo` y actualiza dos comentarios.
  - `20261220000100_p50_autorizacion_automatica.sql`, la 75 (DEC-AJ-98): amplía los `CHECK` `decision_cliente_origen_valido` y `decision_cliente_canal_segun_origen` de `rma.decision_cliente` con el origen `AUTOMATICA` (sin canal y siempre AUTORIZADO) y actualiza dos comentarios. Sin ella, la primera autorización automática de un trabajo del Taller se rechazaría al guardar.
  - Ninguna de las dos agrega tablas ni columnas ni cambia datos: siguen 92 tablas. Las dos son idempotentes.
  - La vista conserva columnas, orden, tipos, dueño, permisos y comentarios.
  - Solo cambia `estado_pago` de las Órdenes de Cliente Externo con trabajos vigentes de precio pendiente y saldo 0: deja de decir `PAGADO`.
- **Backend desplegado (`00077-tuz`, `3dba549`) con las migraciones:** no consulta `v_orden_saldo` y no escribe `AUTOMATICA`, así que funciona igual. Las dos se pueden aplicar antes del corte y no se revierten.
- **Backend anterior con filas `AUTOMATICA`:** no las lee, porque su modelo solo admite `DECISION_REGISTRADA` y `TRABAJO_DE_RECEPCION`. Una vez que el backend nuevo registra la primera autorización automática, volver al código anterior deja sin poder abrir esas Órdenes (ver 35.3).
- **Backend nuevo con datos existentes:** no cambia el almacenamiento: el precio pendiente sigue siendo `origen_precio = 'PENDIENTE'` con importe 0. Las Órdenes abiertas no se modifican ni se migran, y los documentos emitidos no cambian.
- **Cambios de comportamiento que ven los usuarios:**
  - el ingreso no exige precio y la Orden de Recepción muestra «Precio pendiente de definición»;
  - DEC-AJ-98: todo trabajo con precio queda autorizado al definirse, también el del Taller, y uno sin precio se autoriza al definirle el precio. Ninguna Orden nueva espera la autorización del cliente;
  - las Órdenes anteriores que ya esperan la decisión conservan la bandeja «Autorizar trabajos del taller» hasta decidirse (tratamiento definitivo: decisión del PO, [`pendientes-producto.md`](pendientes-producto.md), P-50);
  - situación y etapa del tablero nuevas: «Precio pendiente de definición»;
  - con precios pendientes, Cobros muestra «saldo parcial» y no «cuenta saldada».
- **Frontend:** los textos y el formulario «+ Trabajo» cambian. Con el backend anterior, el frontend nuevo dejaría crear una Orden sin precio y el backend la rechazaría: se publican juntos.

### 35.2 Procedimiento

1. **Integración** en `mvp-v2` (rama `feat/p50-precio-pendiente`), con el CI en verde. Antes, `business/` sincronizado desde el commit de `spec/p50-precio-pendiente` integrado en `rt-rma-app`.
2. **Preflight de solo lectura:**
   - 73 migraciones (la última, `20261216000100`) y 92 tablas;
   - la definición de los `CHECK` de `rma.decision_cliente` (`pg_get_constraintdef`) y el conteo de `decision_cliente` por `origen`;
   - con autorización de lectura, el conteo de las Órdenes abiertas de Cliente Externo con trabajos que esperan la decisión del cliente (insumo de la decisión del PO sobre su tratamiento);
   - la revisión actual;
   - la definición, el dueño y los permisos actuales de `rma.v_orden_saldo`: `pg_get_viewdef`, `relacl` y `has_table_privilege('rma_backend', 'rma.v_orden_saldo', 'SELECT')`;
   - el conteo de `estado_pago` de la vista;
   - huellas md5 de `orden`, `detalle`, `detalle_version`, `pago`, `devolucion_dinero` y `documento_emitido`;
   - `verificar_integridad()` vacío.
3. **Respaldo previo y su ensayo de restauración** ([`RESPALDOS.md`](RESPALDOS.md)): `ENSAYO_RESTAURACION_OK` con 73 migraciones. Anotar `uat/<marca>`. `restaurar.sh` exige las mismas migraciones que el manifiesto, así que este respaldo se restaura sobre una base sin la 74 ni la 75.
4. **Migraciones 74 y 75:**

   ```bash
   npx -y supabase@3.1.0 db push --dry-run --remote=pcdnmhzwhzymznojndrn   # SOLO 20261217000100 y 20261220000100
   npx -y supabase@3.1.0 db push --remote=pcdnmhzwhzymznojndrn
   gcloud storage cp supabase/migrations/20261217000100_p50_precio_pendiente.sql gs://rt-rma-uat-respaldos/_herramientas/migraciones/
   gcloud storage cp supabase/migrations/20261220000100_p50_autorizacion_automatica.sql gs://rt-rma-uat-respaldos/_herramientas/migraciones/
   ```

   Verificación:
   - 75 migraciones y 92 tablas;
   - los `CHECK` de `rma.decision_cliente` admiten `AUTOMATICA`; el conteo por `origen`, igual al paso 2;
   - columnas, tipos, dueño y `relacl` de la vista, iguales al paso 2;
   - `rma_backend` conserva el `SELECT`;
   - las huellas del paso 2, idénticas;
   - `estado_pago` solo puede pasar de `PAGADO` a `PARCIAL` o `PENDIENTE` en Órdenes con trabajos vigentes de precio pendiente; anotar cuáles;
   - `verificar_integridad()` vacío;
   - `00077-tuz` sigue atendiendo.
5. **Backend nuevo sin tráfico,** desde el commit integrado, con la plantilla de la revisión actual y `--no-traffic --tag p50`.
6. **Frontend sin dominio:** `vercel deploy --prod --skip-domain` del mismo commit.
7. **Validaciones antes del corte,** contra la URL etiquetada y sin escribir. Con las cuentas del operador, el mismo `GET /api/orders/{id}` sobre una muestra de Órdenes reales abiertas y entregadas: totales, saldos y autorizaciones tienen que coincidir. Las que tengan precios pendientes muestran el total parcial y no «cuenta saldada».
8. **Corte coordinado,** sin usuarios operando: `update-traffic` y `vercel promote`, se quita la etiqueta y se pide Ctrl+F5.
9. **Validación en la URL pública, sin crear ni modificar Órdenes reales:**
   - Nueva Orden deja continuar sin precio y se cierra sin guardar;
   - en una Orden con precios pendientes, Cobros muestra el saldo parcial;
   - Reportes muestra la cantidad de Órdenes abiertas con precios pendientes.
10. **Respaldo posterior y su ensayo de restauración:** `ENSAYO_RESTAURACION_OK` con 75 migraciones.

### 35.3 Vuelta atrás

- **Falla antes del corte:** no se mueve el tráfico y se borra la etiqueta. La migración queda, porque el backend anterior no lee la vista.
- **Problema después del corte con DEC-AJ-98 (autorización automática):** la vuelta atrás es **funcional, no de código**. Desde el cierre conjunto con REQ023 es un ajuste: una revisión nueva de la misma imagen con `RMA_AUTORIZACION_AUTOMATICA=false` (sección 36.3). Antes era un cambio de una línea en `domain/politicas.py`. Vuelve la regla anterior: los trabajos del Taller esperan la autorización de Recepción y el trabajo sin precio se autoriza al definirse solo si lo agregó Recepción. Las filas `AUTOMATICA` ya guardadas se siguen leyendo.
- **Problema después del corte, fuera de DEC-AJ-98:**
  - si todavía no hay ninguna fila `AUTOMATICA` en `rma.decision_cliente`, `update-traffic` a la revisión anterior y `vercel promote` del despliegue anterior;
  - si ya las hay, el backend anterior no puede abrir esas Órdenes. Se corrige hacia adelante, sobre el backend nuevo. Convertir las filas exigiría modificar `rma.decision_cliente`, que es inmutable, y solo se haría con autorización expresa y un respaldo previo;
  - **las migraciones no se revierten:** el backend anterior no usa la vista, y los `CHECK` ampliados no rechazan nada de lo que escribe.
- **Lo que cambia al volver:**
  - con el backend anterior, el ingreso vuelve a pedir el precio;
  - una Orden creada con precios pendientes sigue abierta y se completa con «Definir precio», como cualquier Orden anterior con precio pendiente;
  - un trabajo que se incorporó sin precio vuelve a quedar autorizado al definirse si lo agregó Recepción (DEC-AJ-23 anterior), y los del Taller vuelven a esperar a Recepción; se anotan las Órdenes en las que pase durante la vuelta atrás;
  - las Órdenes de Recepción emitidas con precios pendientes se leen igual, porque la lista nueva es opcional en el JSON.
- **Revertir solo la vista:** solo si se pide expresamente y con autorización. Se ejecuta el bloque `create or replace view rma.v_orden_saldo` de `20261124000100_ajuste_comercial_reversion.sql`. No toca datos ni permisos y está probado en `tests/postgres/test_p50_precio_pendiente_postgres.py`. La fila de la migración queda en `supabase_migrations.schema_migrations`; el próximo despliegue vuelve a aplicar la definición nueva con `psql` (la migración es idempotente).
- **Restaurar el respaldo del paso 3:** solo como último recurso y con autorización, porque pierde todo lo operado después. Exige un destino sin las migraciones 74 y 75.

## 36. Cierre conjunto de P-50 y REQ023 (P-51): edición de Órdenes entregadas (integrado en `mvp-v2`, sin desplegar; intento del 26/12 suspendido, 36.7)

Autorización de implementación del PO del 20/12/2026 (REQ023, decisiones 16.1 a 16.15; cierre funcional de P-50); aprobación funcional del PO del 21/12/2026 con controles de cierre, resueltos. Commits en `feat/p50-precio-pendiente`: `57870ba` (código, pruebas y migraciones), `bcea4f1` (`business/` desde `rt-rma-app` `60d3411`), `b14ab14` (documentación) y `0456be1` (P2-47). **Integrado en `mvp-v2` el 24/12/2026 por avance rápido** (PR #13, `3dba549..0456be1`, sin squash ni reescritura), con el CI en verde en el PR y sobre `mvp-v2`. **Sin migración remota ni despliegue:** cada paso remoto necesita su autorización. Decisiones: DEC-AJ-98 y DEC-AJ-99 ([`pendientes-producto.md`](pendientes-producto.md), P-50 y P-51). Se publica junto con la sección 35: la misma rama lleva las dos. Totales después de publicar: 78 migraciones (5 nuevas desde el UAT actual) y 94 tablas.

### 36.1 Compatibilidad

- **Tres migraciones nuevas, aditivas** ([`postgresql/diseno-fisico.md`](postgresql/diseno-fisico.md)), después de las dos de P-50:

  | # | Archivo | Qué hace |
  |---|---|---|
  | 76 | `20261221000100_req023_edicion_administrativa.sql` | M1, núcleo: tabla `rma.edicion_administrativa` (JSONB de cambios), función `rma.override_vigente(orden)`, `exigir_orden_abierta`, `orden_cerrada_no_cambia` y `descuento_validar` con el override, y el evento EV-REP-053 (ACC-REP-088) |
  | 77 | `20261221000200_req023_correccion_entrega.sql` | M2: tabla `rma.correccion_entrega` (fecha efectiva, 16.7) |
  | 78 | `20261221000300_req023_trabajos_movimientos_correccion.sql` | M3: `rma.detalle.registrado_por_correccion`, `cancelacion_origen` con `CORRECCION_ADMINISTRATIVA`, el tipo de movimiento `CONSUMO_POR_CORRECCION` (devolvible con una `DEVOLUCION`, P2-47), `aplicar_movimiento_inventario` y las vistas `v_saldo_lote` y `v_conciliacion_inventario` |

  - No modifican filas ni permisos. Pasan de 92 a 94 tablas.
  - Las dos tablas nuevas quedan clasificadas como dependientes de las Órdenes en las herramientas que se detienen ante una tabla sin revisar: `scripts/inicializacion_uat.py` (`TABLAS_DEPENDIENTES`), los scripts de `supabase/scripts/reinicio_uat/` (`00_exportar`, `01_reiniciar`, `02_restaurar`, que restaura `edicion_administrativa` antes de `detalle` por `registrado_por_correccion`, y `06_limpiar_e2e`) y `supabase/tests/10_esquema.sql` (94 entidades).
  - El permiso `ORDEN_ENTREGADA_EDITAR` no necesita migración: sus roles predeterminados (Administración y Recepción) viven en el código y `rma.permiso` guarda solo las excepciones que se configuren.
- **El override en la base:** `rma.override_vigente(orden)` es verdadero solo si la transacción en curso registró una fila de `rma.edicion_administrativa` de esa Orden (su columna `transaccion xid8` es `pg_current_xact_id()`). Sin esa fila, todos los guardas de Orden cerrada se comportan como antes. Con ella:
  - solo se admiten altas en la lista blanca: notas, check-in, Detalles, pagos, devoluciones de dinero, ajustes comerciales, sus recálculos y ajustes de garantía. Fotos, tomas, ejecuciones y overrides de recursos se siguen rechazando;
  - en `rma.orden` nunca cambian `codigo`, `origen`, `estado_workflow`, `posicion_proceso`, `cerrada_en`, `creada_en` ni `orden_origen_id`;
  - en el libro de inventario solo `DEVOLUCION` y `CONSUMO_POR_CORRECCION`, que nunca deja el disponible negativo (16.8).
- **Backend desplegado (`00077-tuz`) sobre el esquema nuevo:** no escribe ni lee lo nuevo y nunca registra una edición, así que funciona igual. Las migraciones se pueden aplicar antes del corte.
- **Backend anterior después de las primeras ediciones:** no lee `CORRECCION_ADMINISTRATIVA`, `CONSUMO_POR_CORRECCION` ni `AUTOMATICA` (sus enums no los conocen), así que no podría abrir esas Órdenes. Por eso la vuelta atrás después del corte es la revisión de contingencia (36.3), no el código anterior.
- **Frontend:** «Editar Orden» aparece solo con `edicion_administrativa_disponible` y el permiso. Con el backend anterior el campo no existe y el botón no aparece.

### 36.2 Publicación en dos etapas

1. **Integración y CI:** hecho el 24/12/2026. `mvp-v2` en `0456be1`, con `business/` desde `rt-rma-app` `60d3411` (DEC-AJ-98 y DEC-AJ-99). Las imágenes de las etapas 2a y 2b se construyen desde ese commit.
2. **Preflight de solo lectura, dentro de la ventana sin usuarios operando** (lista de control en 36.6): el de 35.2, paso 2, más:
   - las definiciones actuales de `rma.exigir_orden_abierta`, `rma.orden_cerrada_no_cambia`, `rma.descuento_validar` y `rma.aplicar_movimiento_inventario` (`pg_get_functiondef`), para comparar después;
   - el conteo de `movimiento_inventario` por `tipo` y `v_conciliacion_inventario` sin filas que no concilien.
3. **Respaldo previo y su ensayo** con 73 migraciones (35.2, paso 3).
4. **Etapa 1, esquema:** las migraciones 74 a 78, en orden (`db push --dry-run` debe listar solo esas cinco). Verificación:
   - 78 migraciones y 94 tablas;
   - huellas del paso 2 idénticas;
   - `v_conciliacion_inventario` sigue conciliando;
   - `select rma.override_vigente(id) from rma.orden limit 1` devuelve `false`;
   - `verificar_integridad()` vacío y `00077-tuz` sigue atendiendo.
5. **Etapa 2a, revisión de contingencia (intermedia):** la imagen nueva sin tráfico (`--no-traffic --tag p51c`) con `RMA_EDICION_ADMINISTRATIVA=false` y `RMA_AUTORIZACION_AUTOMATICA=false`; frontend con `--skip-domain`.
   - Validaciones sin escribir contra la URL etiquetada: la misma muestra de Órdenes reales que en 35.2, paso 7.
   - Corte coordinado (35.2, paso 8).
   - Con las funciones nuevas apagadas, la operación es la de `00077-tuz` y la revisión ya lee todos los valores nuevos.
   - Esta revisión queda registrada como **revisión de contingencia**: es el destino de toda vuelta atrás posterior.
   - Anotar el nombre de esta revisión (`<rev-contingencia>`).
5.1. **Etapa 2b, versión nueva:** una revisión nueva de la misma imagen, sin tráfico y etiquetada, con las funciones encendidas:

   ```bash
   gcloud run services update rt-rma-uat-api --region=<región> --no-traffic --tag p51 \
     --update-env-vars=RMA_EDICION_ADMINISTRATIVA=true,RMA_AUTORIZACION_AUTOMATICA=true
   ```

   - Validaciones sin escribir contra la URL etiquetada: en una Orden entregada, `version_edicion` presente, «Editar Orden» visible para Recepción y Administración, y oculto, con 403 en la vista previa, para Coordinador RMA y Técnico (36.6).
   - Corte: `gcloud run services update-traffic rt-rma-uat-api --region=<región> --to-revisions=<rev-nueva>=100` y se quita la etiqueta. El frontend no cambia: es el de la etapa 2a.
   - Después del corte el tráfico queda fijado a una revisión con nombre. Un `services update` posterior crea una revisión **sin tráfico**: todo cambio de revisión se hace con `update-traffic`.
6. **Validación pública sin modificar Órdenes reales:** abrir «Editar Orden» en una entregada, preparar un cambio, pedir «Revisar cambios» (vista previa, no escribe) y cancelar.
7. **Respaldo posterior y su ensayo** con 78 migraciones.

### 36.3 Contingencia, vuelta atrás y redespliegue

- **Revisión de contingencia** (16.13): la misma imagen del backend nuevo, en una revisión nueva, con los dos ajustes apagados (la de la etapa 2a). Se puede apagar uno solo. Es compatible con `AUTOMATICA`, `CORRECCION_ADMINISTRATIVA`, `CONSUMO_POR_CORRECCION` y los campos y tablas nuevos. Lee correctamente las Órdenes ya modificadas: fechas efectivas, datos vigentes de las ejecuciones, trabajos registrados por corrección y consumos con lote. No hace falta revertir migraciones y se conservan todos los datos registrados después del corte.
  - `RMA_EDICION_ADMINISTRATIVA=false`: la edición responde 409 `EDICION_DESACTIVADA` y «Editar Orden» desaparece. Las ediciones, correcciones de la entrega, trabajos y movimientos ya guardados se siguen leyendo y mostrando.
  - `RMA_AUTORIZACION_AUTOMATICA=false`: vuelve la regla anterior a DEC-AJ-98. Las autorizaciones `AUTOMATICA` guardadas se siguen leyendo.

  La vuelta atrás mueve el tráfico a esa revisión, que ya existe y está probada. No crea una revisión nueva:

  ```bash
  gcloud run services update-traffic rt-rma-uat-api --region=<región> \
    --to-revisions=<rev-contingencia>=100
  ```

  Volver a activar es lo mismo hacia `<rev-nueva>`, sin cambio de código. Para apagar una sola función: una revisión nueva con `--no-traffic --tag` y la variable en `false`, validada en su URL y después `update-traffic` hacia ella.
- **Falla antes del corte:** no se mueve el tráfico; las migraciones quedan, porque el backend anterior las tolera (36.1).
- **Después del corte, sin ninguna edición ni autorización automática registrada:** `update-traffic` a `00077-tuz` (`ab14c1d`) y `vercel promote` del despliegue anterior. Antes de hacerlo, comprobar que no existan valores nuevos: `select count(*) from rma.decision_cliente where origen = 'AUTOMATICA'`, `select count(*) from rma.edicion_administrativa`, y lo mismo con `rma.detalle where cancelacion_origen = 'CORRECCION_ADMINISTRATIVA'` y `rma.movimiento_inventario where tipo = 'CONSUMO_POR_CORRECCION'`. Los cuatro tienen que dar 0.
- **Después del corte, con datos nuevos:** `update-traffic` a la revisión de contingencia (etapa 2a), **nunca** a `00077-tuz`. En el ensayo (36.5), el código desplegado no pudo leer el listado, el tablero, el inventario ni las Órdenes con esos valores (error de validación, un 500 en el UAT).
- **Las migraciones no se revierten.** Restaurar el respaldo del paso 3 solo como último recurso y con autorización, porque pierde todo lo operado después.
- **Ensayo local:** hecho el 21/12/2026 y repetido sobre la versión definitiva `0456be1` el 24/12/2026 (36.5).

### 36.4 Regularización de las Órdenes que esperan la autorización (opción B)

Solo con autorización expresa, después del corte, con un respaldo y sin usuarios operando. **No se ejecutó en ninguna base.**

```bash
cd app/backend   # con la persistencia del entorno configurada como la de la app
python -m scripts.regularizar_autorizaciones --usuario <USR-...>             # vista previa, solo lectura
python -m scripts.regularizar_autorizaciones --usuario <USR-...> --aplicar   # con autorización
```

- La vista previa lista las Órdenes y sus trabajos: con precio (se autorizarían con origen `AUTOMATICA` y seguirían a factibilidad y habilitación) y sin precio (quedan pendientes de la definición del precio). Solo códigos, nunca datos de clientes.
- `--aplicar` exige `RMA_AUTORIZACION_AUTOMATICA=true`, registra cada Orden en su transacción y es idempotente: repetido, no encuentra nada.
- No toca cancelaciones, desistimientos ni Órdenes en el ingreso inicial.
- Después, la bandeja «Autorizar trabajos del taller» y la etapa «Autorización del cliente» del tablero desaparecen solas (se muestran solo con alguna Orden).

### 36.5 Ensayo local de compatibilidad, contingencia, vuelta atrás y redespliegue (21/12/2026)

Hecho en PostgreSQL 17 local (127.0.0.1), con una base descartable `rma_ensayo_contingencia` y datos sintéticos. No se tocaron el UAT ni producción. Cada fase corrió en su propio proceso, con el código de la revisión que corresponde: el desplegado es `3dba549`, con el mismo `app/` y `supabase/` que `ab14c1d`, el commit de `00077-tuz`; el nuevo es el de esta rama. Script en el scratchpad de la sesión, sin versionar.

| # | Fase | Resultado |
|---|---|---|
| 1 | Migraciones hasta la 73 y después las cinco nuevas (74 a 78) | 92 → 94 tablas |
| 2 | Código desplegado, antes de que existan valores nuevos | Crea, entrega y lee sin fallas |
| 3 | Revisión de contingencia (funciones apagadas) | Lee todo; el trabajo del Taller queda PENDIENTE (regla anterior); la edición responde 409 `EDICION_DESACTIVADA` |
| 4 | Versión nueva | Autorización `AUTOMATICA`; ediciones con trabajo registrado y anulado, precio, anulación y registro de pago, repuesto con lote, garantía, ejecución corregida y entrega corregida con reemisión |
| 5 | Código desplegado con los valores nuevos | **No los lee:** `/api/orders`, el tablero, el inventario, los lotes y las Órdenes con `AUTOMATICA` o `CORRECCION_ADMINISTRATIVA` fallan con un error de validación |
| 6 | Vuelta a la revisión de contingencia | Lee todo: fechas efectivas, ejecución corregida, `CORRECCION_ADMINISTRATIVA`, `AUTOMATICA` y `registrado_por_correccion`. Opera (crea y entrega) y rechaza la edición |
| 7 | Redespliegue de la versión nueva | Lee todo; edita otra vez una Orden editada (3 ediciones) y una entregada durante la contingencia |
| 8 | Integridad | `verificar_integridad()` vacío en cada fase; ningún conteo de tabla bajó; las huellas de las filas con valores nuevos no cambiaron desde la fase 4 |

Conclusión: la vuelta atrás a `00077-tuz` solo es segura mientras no exista ningún valor nuevo (36.3). Desde el primero, el destino es la revisión de contingencia.

#### 36.5.1 Repetición sobre la versión definitiva (24/12/2026)

Mismas fases, con el código de `mvp-v2` `0456be1` y las migraciones definitivas. El código desplegado es `3dba549`, igual a `ab14c1d` en `app/` y `supabase/`. Después del primer ensayo se amplió `aplicar_movimiento_inventario` dentro de la migración 78 (P2-47: una `DEVOLUCION` también referencia un `CONSUMO_POR_CORRECCION`). Este ensayo agrega la devolución de esos consumos y la foto del inventario en cada fase: stock, saldos por lote, conciliación, movimientos por tipo y huella de los movimientos de la Orden editada.

| # | Fase | Resultado |
|---|---|---|
| 1 | Migraciones 1 a 73 y después 74 a 78 | 92 → 94 tablas |
| 2 | Código desplegado sin valores nuevos | Crea, entrega y lee sin fallas |
| 3 | Revisión de contingencia | Lee todo; trabajo del Taller PENDIENTE; edición 409 `EDICION_DESACTIVADA` |
| 4 | Versión nueva | Autorización `AUTOMATICA` y las ediciones de 36.5 con un repuesto de 2 del lote L-ENSAYO (saldo 3 → 1). En otra edición se devuelve 1 de ese consumo por corrección (lote → 2); devolver 2 más responde 409. El libro concilia |
| 5 | Código desplegado con valores nuevos | **No los lee** (igual que en 36.5): listado, tablero, inventario, lotes y las Órdenes con valores nuevos fallan con `ValidationError` |
| 6 | Vuelta a la contingencia | Lee todo. Los movimientos de la Orden editada no cambiaron (misma huella) y el lote sigue en 2. El consumo se lista con 2 consumidos y 1 devuelto. Devolverlo por la ruta de Inventario responde 409 (Orden cerrada) y por la edición, 409 (apagada). Opera: crea y entrega |
| 7 | Redespliegue | Lee todo y edita otra vez; los movimientos de la editada siguen iguales. Se devuelve el resto del consumo por corrección (lote 2 → 3, consumo 2 de 2 devueltos) |
| 8 | Integridad e inventario | `verificar_integridad()` vacío en cada fase y ningún conteo de tabla bajó. Las huellas de las filas con valores nuevos, incluidas las devoluciones de consumos por corrección, no cambiaron. `v_conciliacion_inventario` sin diferencias en cada fase. Stock de INS-001: 197 tras la fase 4, 196 tras la Orden entregada en contingencia y 197 tras la última devolución |

Conclusión: la de 36.5. La revisión de contingencia conserva el inventario registrado por las ediciones, incluidas las devoluciones de consumos por corrección. Después del redespliegue esas correcciones se pueden corregir otra vez.

### 36.6 Lista de control del despliegue

Se usa el día del despliegue, en orden. Cada casilla remite al paso de 36.2 o 36.3 que la detalla. **Requisitos para empezar:** autorización expresa del PO para el despliegue y una ventana confirmada sin usuarios operando. La regularización (36.4) no forma parte de esta lista: necesita su propia autorización.

**Antes de la ventana**

- [ ] `mvp-v2` en el commit autorizado, con el CI en verde, y `business/` verificado contra `rt-rma-app` `60d3411` (`npm run verify:functional-copy:source`).
- [ ] La revisión actual del backend (`00077-tuz`) y el despliegue actual del frontend, anotados como destino de la vuelta atrás sin datos nuevos.

**Dentro de la ventana, sin usuarios operando**

- [ ] **Preflight definitivo de solo lectura** (36.2, paso 2), hecho ya dentro de la ventana para que las huellas no cambien antes de migrar: 73 migraciones y 92 tablas, definiciones de funciones, huellas md5, movimientos por tipo, conciliación sin diferencias y `verificar_integridad()` vacío.
- [ ] **Respaldo previo y ensayo de restauración** (36.2, paso 3): `ENSAYO_RESTAURACION_OK` con 73 migraciones. Anotar `uat/<marca>`.
- [ ] **Las cinco migraciones pendientes** (74 a 78, 36.2, paso 4): `db push --dry-run` lista solo esas cinco y después se aplican.
- [ ] **78 migraciones y 94 tablas;** huellas del preflight idénticas; conciliación sin diferencias; `override_vigente` en `false`; `verificar_integridad()` vacío; `00077-tuz` sigue atendiendo.
- [ ] **Revisión de contingencia** (etapa 2a): imagen del commit autorizado, `--no-traffic --tag p51c`, con `RMA_EDICION_ADMINISTRATIVA=false` y `RMA_AUTORIZACION_AUTOMATICA=false`. Validada sin escribir contra su URL etiquetada. Anotar `<rev-contingencia>`.
- [ ] **Frontend de la etapa 2a:** `vercel deploy --prod --skip-domain` del mismo commit, validado contra la URL etiquetada.
- [ ] **Corte de la etapa 2a, coordinado:** `update-traffic --to-revisions=<rev-contingencia>=100` y `vercel promote` del frontend nuevo, en el mismo momento; se quita la etiqueta y se pide Ctrl+F5. Con los dos interruptores apagados, «Editar Orden» no aparece.
- [ ] **Revisión definitiva** (etapa 2b): `--no-traffic --tag p51` con los dos interruptores en `true`, validada sin escribir contra su URL etiquetada. Anotar `<rev-nueva>`.
- [ ] **Corte de la etapa 2b:** `update-traffic --to-revisions=<rev-nueva>=100` y se quita la etiqueta. El frontend no cambia: es el de la etapa 2a y lee del backend si la edición está disponible (`edicion_administrativa_disponible`).
- [ ] **Permisos por rol, sin escribir,** con las cuentas del operador sobre una Orden entregada real:
  - Recepción y Administración ven «Editar Orden» y obtienen la vista previa (`POST /api/orders/{id}/administrative-edit/preview`, que no guarda);
  - Coordinador RMA y Técnico no ven el botón, y la misma vista previa les responde 403;
  - si `rma.permiso` tiene excepciones configuradas para `ORDEN_ENTREGADA_EDITAR`, se comprueban esos roles en lugar de los predeterminados.
- [ ] **Verificación pública sin modificar Órdenes reales** (36.2, paso 6): «Editar Orden», un cambio preparado, «Revisar cambios» (vista previa) y cancelar. Se verifica que la versión de la Orden y su historial no cambiaron.
- [ ] **Respaldo posterior y ensayo de restauración** (36.2, paso 7): `ENSAYO_RESTAURACION_OK` con 78 migraciones.

**Compatibilidad del frontend en una vuelta atrás** (36.3)

| Vuelta atrás | Backend | Frontend |
|---|---|---|
| Antes del corte de 2a | Sin cambios (`00077-tuz`) | Sin cambios: el despliegue `--skip-domain` no recibe el dominio |
| A la contingencia, con o sin datos nuevos | `update-traffic` a `<rev-contingencia>` | El nuevo, sin cambios: el backend informa que la edición no está disponible y «Editar Orden» desaparece; la edición directa responde 409 `EDICION_DESACTIVADA` |
| A `00077-tuz`, solo con las cuatro consultas de 36.3 en 0 | `update-traffic` a `00077-tuz` | `vercel promote` del despliegue anterior, en el mismo momento: el frontend nuevo deja continuar sin precio y el backend anterior lo rechazaría |
| Redespliegue después de una contingencia | `update-traffic` a `<rev-nueva>` | El nuevo, sin cambios |

### 36.7 Intento del 25 y 26/12/2026: suspendido sin cambios en el UAT

Autorizado por el PO sobre `mvp-v2` `bde134a`, con la ventana confirmada. Se detuvo en el primer control.

| Paso | Resultado |
|---|---|
| Línea base 1 (25/12, 13:21 UTC, solo lectura) | 73 migraciones, 92 tablas, 146 Órdenes; integridad vacía y conciliación sin diferencias; sin conexiones activas. Última escritura: 24/12, 15:24 UTC |
| Simulacro de las migraciones | Solo las cinco previstas (74 a 78) |
| Línea base 2 (26/12, 13:05 UTC) | **Actividad operativa:** tres Órdenes reales de Cliente Externo creadas el 26/12 entre las 12:18 y las 13:02 UTC (OR-000166 a OR-000168), con escrituras en la API a las 12:19, 12:41-12:44 y 13:02. Integridad vacía y conciliación sin diferencias |
| Decisión | Despliegue detenido antes del respaldo previo. Sin migraciones, revisiones, cambios de tráfico ni datos modificados; `00077-tuz` sigue al 100 % |

El PO decidió sumar REQ024 a REQ027 (P-53 a P-56) y hacer un despliegue conjunto ([`reunion-2212-discovery.md`](reunion-2212-discovery.md)). El próximo intento toma una línea base nueva, con dos corridas iguales y sin escrituras en los registros de la API entre ellas, más un respaldo nuevo y una ventana nueva. **No se reutilizan las huellas de este intento.** El procedimiento vigente es el de la sección 37.

## 37. Despliegue conjunto: P-50, DEC-AJ-98, P-51, P2-47, REQ024, REQ025, REQ027 y C-02 (procedimiento definitivo, sin desplegar)

Cierre técnico aprobado por el PO el 29/12/2026 y cierre funcional y técnico el 30/12/2026, con correcciones finales ([`reunion-2212-discovery.md`](reunion-2212-discovery.md), «Cierre técnico conjunto» y «Correcciones finales del cierre»). Reemplaza el plan de la sección 36, que queda como antecedente: el intento del 26/12 se suspendió sin cambios (36.7). **Commits locales (`fe06e89` y `be4d58e`), sin push, integración, migraciones remotas ni despliegue:** cada paso remoto necesita su autorización. Totales después de publicar: **80 migraciones (7 nuevas desde las 73 del UAT) y 95 tablas.**

### 37.1 Compatibilidad

| # | Archivo | Qué hace |
|---|---|---|
| 74 y 75 | P-50 (sección 35) | Precio pendiente y autorización automática |
| 76 a 78 | REQ023 y P2-47 (36.1) | Edición administrativa, corrección de la entrega, trabajos y movimientos por corrección |
| 79 | `20261228000100_req024_indicador_garantia.sql` | `rma.orden.es_garantia` (falso por omisión, sin completar datos) y el evento EV-REP-055 (ACC-REP-090, C-02) |
| 80 | `20261228000200_req025_reclasificacion_orden.sql` | Tabla inmutable `rma.reclasificacion_orden`, triggers `orden_origen_validar` y `reclasificacion_orden_sin_huerfanas` (diferido), `orden_garantia_con_origen` relajada, el evento EV-REP-054 (ACC-REP-089) y la ejecución de sus tres funciones trigger revocada a PUBLIC y a los roles de la API |

- Ninguna migración modifica filas existentes, permisos ni parámetros. La tabla nueva queda clasificada como dependiente de las Órdenes en `supabase/tests/10_esquema.sql` (95 entidades) y en `test_base_local.py`. También es operativa en los scripts de reinicio del UAT (`supabase/scripts/reinicio_uat/00`, `01`, `02` y `06`) y en `scripts/inicializacion_uat.py`. Sin eso, el reinicio aborta con «Tablas de rma sin clasificar» y la inicialización, con «no son las revisadas» (lo detectó la suite completa de PostgreSQL el 30/12).
- **Backend desplegado (`00077-tuz`) sobre el esquema nuevo, sin datos nuevos:** crea, entrega y lee sin fallas (ensayo, 37.5). Las migraciones se pueden aplicar antes del corte.
- **Backend desplegado con datos nuevos:** no puede leer los valores de P-50 y P-51 (36.1). Las Órdenes marcadas, reclasificadas, con PIN y regularizadas sí las lee, pero toma la Orden de origen de una Orden reclasificada como señal de garantía: una Orden de Recepción nueva saldría con la leyenda de garantía. Por eso **con cualquier reclasificación registrada** la vuelta atrás es la revisión de contingencia, nunca `00077-tuz`.
- **Interruptores de contingencia** (sin revertir migraciones): `RMA_EDICION_ADMINISTRATIVA`, `RMA_AUTORIZACION_AUTOMATICA` y, nuevo, `RMA_RECLASIFICACION`. Con `false` la reclasificación responde 409 `RECLASIFICACION_DESACTIVADA`, el botón desaparece (`accion_reclasificacion` vacío) y las Órdenes reclasificadas se siguen leyendo.
- **Sin interruptor, por ser seguros en cualquier revisión nueva:** el indicador «Es una garantía» (informativo) y el PIN en la impresión (no escribe nada). La regularización de C-02 no es una función de la API: es un script con autorización propia (37.4).
- **Frontend:** «Reclasificar» y el aviso del PIN dependen de lo que informe el backend (`accion_reclasificacion`, `X-Aviso-Pin`). Con un backend anterior no aparecen.

### 37.2 Procedimiento

Igual que 36.2 y 36.6, con estas diferencias:

1. **Publicación, integración y CI**, cada paso con su autorización:
   - publicar `spec/reunion-2212` (`626a96a`) en `rt-rma-app`;
   - publicar `feat/pen-reunion-2212` (`fe06e89`, `be4d58e` y el commit de documentación) y abrir el PR hacia `mvp-v2`;
   - CI completo en verde e integración.
   - Las imágenes de las etapas 2a y 2b se construyen desde el commit integrado. `business/` sale de `626a96a`; se verifica con `npm run verify:functional-copy:source`.
2. **Línea base nueva, dentro de la ventana:** dos corridas iguales del preflight de solo lectura (36.2, paso 2), sin escrituras en los registros de la API entre ellas (36.7). No se reutilizan huellas anteriores.
3. **Respaldo previo y su ensayo** con 73 migraciones.
4. **Etapa 1, esquema:** `db push --dry-run` lista **solo las siete** (74 a 80) y después se aplican. Verificación:
   - 80 migraciones y 95 tablas;
   - huellas de la línea base idénticas;
   - conciliación sin diferencias;
   - `override_vigente` en `false`;
   - los siete controles de vuelta atrás en 0 (`control_vuelta_atras_00077.sql`, 37.3);
   - `verificar_integridad()` vacío;
   - `00077-tuz` sigue atendiendo.
5. **Etapa 2a, revisión de contingencia:** `--no-traffic --tag conjc` con `RMA_EDICION_ADMINISTRATIVA=false`, `RMA_AUTORIZACION_AUTOMATICA=false` y `RMA_RECLASIFICACION=false`; frontend con `--skip-domain`; validación sin escribir y corte coordinado (36.2, paso 5). Anotar `<rev-contingencia>`.
6. **Etapa 2b, revisión definitiva:** `--no-traffic --tag conj` con los tres interruptores en `true`; validación sin escribir y `update-traffic` (36.2, paso 5.1).
   - Además de 36.6, se verifica en una Garantía RMA real revisada que «Reclasificar como cliente externo» aparece solo para Recepción, Coordinación RMA y Administración. **No se reclasifica ninguna Orden real.**
7. **Configuración, solo con autorización y por Administración desde Configuración:**
   - C-01: roles de Brenda;
   - C-02: `GARANTIA_CHECKIN_OK_DIAS` = 180. Se anotan los valores anteriores para poder volver atrás.
8. **Respaldo posterior y su ensayo** con 80 migraciones.
9. **Regularizaciones:** P-50 (36.4) y C-02 (37.4), cada una con su propia autorización, después del corte y del respaldo.

### 37.3 Contingencia, vuelta atrás y redespliegue

**Estrategia:** la vuelta atrás normal después del corte es la **revisión de contingencia** de la etapa 2a. Es la misma imagen del backend nuevo, con los **tres** interruptores en `false`: `RMA_EDICION_ADMINISTRATIVA`, `RMA_AUTORIZACION_AUTOMATICA` y `RMA_RECLASIFICACION`. Lee y conserva todos los datos nuevos (ensayo, 37.5). Volver a `00077-tuz` es la excepción y exige el control de abajo completo.

| Situación | Backend | Frontend |
|---|---|---|
| Falla antes del corte | Sin cambios (`00077-tuz`); las migraciones quedan | Sin cambios |
| Después del corte, con **cualquiera** de los siete controles distinto de 0 | `update-traffic` a `<rev-contingencia>` (tres interruptores apagados), **nunca** a `00077-tuz` | El nuevo, sin cambios |
| Después del corte, con **los siete** controles en 0 | Se puede `update-traffic` a `00077-tuz`; la revisión de contingencia sigue siendo válida | `vercel promote` del anterior, en el mismo momento |
| Apagar solo una función | Revisión nueva con `--no-traffic --tag` y esa variable en `false`, validada y después `update-traffic` | El nuevo |
| Redespliegue | `update-traffic` a `<rev-nueva>` | El nuevo |

**Control previo a una vuelta atrás a `00077-tuz`** ([`control_vuelta_atras_00077.sql`](../supabase/scripts/validacion_uat/control_vuelta_atras_00077.sql), de solo lectura, probado en `tests/postgres/test_reunion_2212_postgres.py`). Se corre en el momento de mover el tráfico, nunca con un resultado anterior. **Los siete tienen que dar 0.** Que la tabla de reclasificaciones esté vacía no alcanza: siguen valiendo las cuatro verificaciones de 36.3 (P-50, DEC-AJ-98 y REQ023), que el backend anterior tampoco puede leer.

```sql
select
  -- 36.3 (P-50, DEC-AJ-98 y REQ023): el backend anterior no las lee.
  (select count(*) from rma.decision_cliente where origen = 'AUTOMATICA') as autorizaciones_automaticas,
  (select count(*) from rma.edicion_administrativa) as ediciones_administrativas,
  (select count(*) from rma.detalle where cancelacion_origen = 'CORRECCION_ADMINISTRATIVA') as detalles_por_correccion,
  (select count(*) from rma.movimiento_inventario where tipo = 'CONSUMO_POR_CORRECCION') as consumos_por_correccion,
  -- REQ025: el backend anterior tomaría la Orden de origen como señal de
  -- garantía (leyenda de garantía en una Orden de Recepción nueva).
  (select count(*) from rma.reclasificacion_orden) as reclasificaciones,
  (select count(*) from rma.orden where origen = 'CLIENTE_EXTERNO' and orden_origen_id is not null) as ordenes_reclasificadas,
  (select count(*) from rma.evento_negocio ev join rma.tipo_evento t on t.id = ev.tipo_evento_id
    where t.codigo = 'EV-REP-054') as eventos_de_reclasificacion;
```

- Los tres controles de REQ025 se cruzan entre sí. Los triggers impiden una Orden de Cliente Externo con Orden de origen sin su reclasificación, así que en una base íntegra dan lo mismo. Si alguno da distinto, no se vuelve atrás: se revisa la integridad (`rma.verificar_integridad()`).
- **No impiden volver:** el indicador «Es una garantía» (`rma.orden.es_garantia`), el PIN en la impresión, el parámetro de C-02 y los plazos regularizados (EV-REP-055). En el ensayo, el backend anterior los leyó sin fallas. El parámetro se puede volver a 90 desde Configuración. Las Órdenes ya regularizadas conservan sus plazos, porque la regularización es auditada y no se revierte.
- **Las migraciones no se revierten.** Restaurar el respaldo previo solo como último recurso y con autorización, porque pierde todo lo operado después.

### 37.4 Regularización de C-02: plazos de las Órdenes abiertas

Solo con autorización expresa, después del corte, de cambiar el parámetro (37.2, paso 7) y de un respaldo, sin usuarios operando. **No se ejecutó en ninguna base real.**

```bash
cd app/backend   # con la persistencia del entorno configurada como la de la app
python -m scripts.regularizar_garantias --usuario <USR-ADMIN>             # vista previa (diagnóstico), solo lectura
python -m scripts.regularizar_garantias --usuario <USR-ADMIN> --aplicar   # con autorización
```

- Exige un usuario activo con `CONFIGURACION_ADMINISTRAR` (Administración por omisión).
- **Vista previa:** los plazos vigentes y cada Orden alcanzada, con los plazos que copió y la garantía actual y la nueva. Solo códigos, nunca datos de clientes.
- **Alcance:** Órdenes abiertas de Cliente Externo, sin entregar, sin ajuste manual, con garantía por Orden.
- **No toca:** garantías entregadas, ajustes manuales, Garantías RMA, Equipos RT, Órdenes con garantía por trabajo ni documentos emitidos.
- **`--aplicar`:** cada Orden en su transacción, recalculada sobre la Orden bloqueada, con ACC-REP-090 en el historial (plazos anteriores y nuevos). Idempotente: repetido, no encuentra nada.
- **Después:** una Orden cuya Orden de Recepción ya se emitió conserva ese documento con el plazo anterior. Se emite una versión nueva solo si se la quiere entregar al cliente.

### 37.5 Ensayo local conjunto de compatibilidad, contingencia, vuelta atrás y redespliegue (30/12/2026)

- **Entorno:** PostgreSQL 17 local (127.0.0.1), base descartable `rma_ensayo_conjunto`, datos sintéticos. Borrada al terminar. No se tocaron el UAT ni producción.
- **Código:** cada fase en su propio proceso.
  - Desplegado: `3dba549`, extraído con `git archive`; igual a `ab14c1d` en `app/` y `supabase/`.
  - Nuevo: el de `feat/pen-reunion-2212` con los cambios del cierre.
- **Script:** extiende el de 36.5.1. Está en el scratchpad de la sesión, sin versionar.

| # | Fase | Resultado |
|---|---|---|
| 1 | Migraciones 1 a 73 y después 74 a 80 | 80 migraciones; 92 → 95 tablas; integridad vacía |
| 2 | Código desplegado sin valores nuevos | Crea, entrega y lee sin fallas |
| 3 | Revisión de contingencia (tres interruptores apagados) | Lee todo; trabajo del Taller PENDIENTE; edición 409 `EDICION_DESACTIVADA`; reclasificación 409 `RECLASIFICACION_DESACTIVADA` sin el botón; el indicador sigue disponible |
| 4 | Versión nueva | P-50, P-51 y P2-47 como en 36.5.1 (lote 3 → 1 → 2, exceso 409, libro conciliado). Además: alta con el indicador; reclasificación con la definición abierta y con la definición cerrada (el trabajo cobrable de Recepción queda AUTORIZADO y la Orden HABILITADA; stock sin cambios); PIN solo en la impresión (`no-store`; ni en la descarga ni en claro en la base); C-02: parámetro a 180, vista previa de 8 Órdenes abiertas, 8 actualizadas, repetida 0, Orden nueva 180/30. Integridad vacía |
| 5 | Código desplegado con valores nuevos | **No lee** el listado, el tablero, el inventario ni las Órdenes con `AUTOMATICA` o `CORRECCION_ADMINISTRATIVA` (`ValidationError`, igual que en 36.5). Sí lee, sin fallas, las Órdenes reclasificadas, la marcada, la del PIN y las regularizadas |
| 6 | Vuelta a la contingencia | Lee todo, también las reclasificadas (origen, Orden de origen, trabajos cancelados e indicador desmarcado) y las regularizadas (180/30). Movimientos de la Orden editada sin cambios, lote en 2, conciliación sin diferencias. Opera: crea, entrega y crea una Garantía RMA, que no se puede reclasificar (409) |
| 7 | Redespliegue | Lee todo y edita otra vez; reclasifica la Garantía RMA creada durante la contingencia (200); la regularización no encuentra pendientes. Devolución del resto del consumo por corrección (lote 2 → 3) |
| 8 | Integridad | `verificar_integridad()` vacío en cada fase; ningún conteo bajó; conciliación sin diferencias. Las huellas de las filas con valores nuevos (ediciones, correcciones, autorizaciones automáticas, consumos y devoluciones por corrección, reclasificaciones y sus Órdenes, eventos de C-02) no cambiaron. La única huella distinta en el redespliegue, la del indicador, se debe a una Orden nueva marcada durante la contingencia (`OR-000022`); ninguna fila existente cambió |

Conclusión: la de 36.5, ampliada. La revisión de contingencia con los tres interruptores apagados conserva y lee todos los datos nuevos, y desde la primera reclasificación es el único destino de una vuelta atrás.

### 37.6 Lista de control del despliegue

Es la de 36.6, con estos cambios:

- [ ] `business/` verificado contra el commit autorizado de `rt-rma-app` (DEC-AJ-100, 101 y 103).
- [ ] Línea base nueva con dos corridas iguales y sin escrituras entre ellas (37.2, paso 2).
- [ ] `db push --dry-run` lista solo las **siete** migraciones (74 a 80); después, **80 migraciones y 95 tablas** y `rma.reclasificacion_orden` vacía.
- [ ] Revisión de contingencia con **tres** interruptores en `false` (incluido `RMA_RECLASIFICACION`); revisión definitiva con los tres en `true`.
- [ ] Verificación sin escribir de «Reclasificar como cliente externo» por rol en una Garantía RMA real revisada; no se reclasifica ninguna Orden real.
- [ ] Antes de una vuelta atrás a `00077-tuz`: los **siete** controles de 37.3 en 0, corridos en ese momento (las cuatro consultas de 36.3 y las tres de REQ025). Si no, revisión de contingencia.
- [ ] C-01 y C-02 desde Configuración, con autorización, anotando los valores anteriores.
- [ ] Respaldo posterior y su ensayo con **80** migraciones.
- [ ] Regularizaciones de P-50 (36.4) y C-02 (37.4): fuera de esta lista, cada una con su autorización.
