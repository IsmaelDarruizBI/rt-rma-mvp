# Backend MVP - Rosario Tecno RMA App

Backend FastAPI del MVP. Convive con el tooling de modelado funcional de
la raiz del repositorio (`business/`, `scripts/`, `generated/`) sin
reemplazarlo: la fuente de verdad funcional sigue siendo `business/`. Desde
DC02 (24/10/2026) es la copia generada de la baseline V1.4; lo que el
backend todavia no hace como dice V1.4 esta en
`traceability/discrepancias-baseline-v1.4.md`. El backend no lee
`business/` en ejecucion.

Implementa el escenario `HP-REP-001` ("Reparacion estandar de cliente
externo") de `PROC-REP` V1.3, de punta a punta. Los caminos alternativos
del proceso -revision tecnica, overrides, reserva fallida, retrabajo,
cancelacion, origenes distintos de CLIENTE_EXTERNO- **no** estan
implementados: fallan con un error de dominio explicito en vez de
inventar comportamiento.

## Stack

- Python >= 3.11
- FastAPI
- Pydantic v2 (+ pydantic-settings para la configuracion)
- Uvicorn
- openpyxl (DEC-AJ-13): lee el `.xlsx` de la importacion de precios por
  modelo, en modo de solo lectura, y genera su plantilla
- Persistencia: JSON sobre el filesystem. **No hay base de datos.**

## Estructura

```text
app/
  main.py         Construye la app, monta el contexto y registra routers
  api/            Routers finos, DTOs y mapeo de errores a HTTP
  application/    Casos de uso: load -> services -> persistir
  domain/
    models/       Modelos Pydantic del dominio (sin FastAPI ni storage)
  services/       Logica de negocio pura, un caso de uso por nodo/tramo
  repositories/   Contratos (Protocol) de acceso a datos
  storage/
    json/         Implementacion JSON con escritura atomica
  core/           Configuracion tecnica transversal
data/
  ordenes/        Ordenes persistidas (una por archivo)
  catalogs/       Catalogos DEMO versionados
tests/            Tests del backend
```

Regla de dependencia: `api -> application -> services -> repositories
<- storage`, y `domain` no depende de ninguna de las otras. `services`
no conoce HTTP ni el formato de persistencia; `storage` puede
reemplazarse sin tocar `domain` ni `services`.

## Instalacion

Desde `app/backend/`:

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
source .venv/bin/activate     # Linux / macOS
pip install -e ".[dev]"
```

## Ejecucion

```bash
uvicorn app.main:app --reload --port 8000 --workers 1
```

- API: http://localhost:8000
- Health: http://localhost:8000/health
- Docs: http://localhost:8000/docs

**Un solo worker, a proposito.** Toda operacion que modifica una Orden o
el stock corre dentro de `contexto.transaccion()`; con JSON es un unico
lock de proceso (`threading.RLock`, `app/application/concurrencia.py`)
que cubre la seccion critica completa de cada comando: leer la Orden,
validar, aplicar y guardar (incluida la reserva de `PROC-REP-185`, que
lee la disponibilidad global). Por debajo,
el repositorio JSON rechaza con 409 `CONFLICTO_CONCURRENTE` cualquier
version obsoleta de una Orden (su historial persistido tiene que ser un
prefijo del que se guarda) y no sobrescribe una Orden cerrada; las
colisiones transitorias de archivos en Windows se reintentan.

Esa proteccion vale **solo dentro de un proceso**: el lock no es
distribuido, y con varios workers o instancias sobre el mismo directorio
de datos dos pedidos podrian volver a pisarse (el control de version
achica la ventana, pero no es atomico entre procesos). JSON es el
almacenamiento de las pruebas funcionales, no la solucion definitiva para
operar con varias instancias: con una base de datos, la exclusion mutua
debera resolverla el motor de persistencia (transacciones, bloqueo de
fila o control de version en la base).

## Endpoints

Lectura:

```text
GET  /health
GET  /api/orders
GET  /api/orders/{orden_id}
GET  /api/orders/{orden_id}/finances
GET  /api/orders/{orden_id}/custody
GET  /api/orders/{orden_id}/documents
GET  /api/orders/{orden_id}/documents/{documento_id}
GET  /api/orders/{orden_id}/documents/{documento_id}/pdf
GET  /api/orders/{orden_id}/documents/preview/{tipo}
GET  /api/catalogs/repair-types | stations | users | payment-methods | priorities
GET  /api/inventory?buscar=&solo_faltantes=
GET  /api/inventory/movements?insumo_id=&tipo=
GET  /api/inventory/{insumo_id}
```

Comandos del Happy Path. Cada uno representa UNA intencion de una
persona y arrastra los nodos ACT-SYSTEM que la siguen hasta la proxima
frontera de actor humano:

| Endpoint | Actor | Nodos |
|---|---|---|
| `POST /api/orders` | RECEPCION | 010 → 030 → 040 |
| `POST /api/orders/{id}/details` | RECEPCION | 045 → 070 → 050 → 060 → 080 → 090 → 140 |
| `POST /api/orders/{id}/queue` | COORDINADOR_RMA o RECEPCION | 150 → 170 |
| `POST /api/orders/{id}/take` | TECNICO | 172 → 180 |
| `POST /api/orders/{id}/details/{detalle_id}/start` | TECNICO | 181 → 174 → 185 |
| `POST /api/orders/{id}/executions/{ejecucion_id}/complete` | TECNICO propietario | 190 → 200 → 210 → 211 |
| `POST /api/orders/{id}/control/approve` | RECEPCION | 220 → 230 → 245 → 240 |
| `POST /api/orders/{id}/notify` | RECEPCION | 250 → 260 → 265 [→ 266] |
| `POST /api/orders/{id}/payments` | ADMINISTRADOR, RECEPCION o COORDINADOR_RMA | `ACC-REP-020` [→ 265 \| 266] |
| `POST /api/orders/{id}/deliver` | ADMINISTRADOR o RECEPCION | 280 → 270 → EVT-REP-999 (+ comprobante final y garantia) |

Salidas del proceso (cancelacion y rechazo de control). El motivo es
obligatorio en todas; la Orden se reevalua con el resolver de siempre
(PROC-REP-211):

| Endpoint | Actor | Nodos |
|---|---|---|
| `POST /api/orders/{id}/control/reject` | RECEPCION | 220 → 230 (No) → 235 → 211 [→ 170] |
| `POST /api/orders/{id}/details/{detalle_id}/cancel` | RECEPCION o COORDINADOR_RMA | 300 → 211 |
| `POST /api/orders/{id}/cancel` | RECEPCION o COORDINADOR_RMA | 305 → 211, o 306 sin Detalles |
| `POST /api/orders/{id}/return-equipment` | ADMINISTRADOR o RECEPCION | 270 (devolucion sin reparar, + comprobante) [→ 268] → EVT-REP-999 |

`GET /api/orders/{id}` publica las cancelaciones posibles en
`acciones_cancelacion`, aparte de `acciones_disponibles`. Una Orden
CANCELADA no es ENTREGADA: si el equipo esta en custodia, queda abierta
(`devolucion_pendiente`) hasta registrar su devolucion.

Autorizacion del cliente por Detalle (BR-REP-028/029/037, V1.4 acotada):

| Endpoint | Actor | Nodos |
|---|---|---|
| `POST /api/orders/{id}/authorizations` | RECEPCION | 046 (por Detalle) → 047 [→ 300 \| 305] → 080 → 090 → 140 \| 100 \| 211 |
| `POST /api/orders/{id}/details/{detalle_id}/withdrawal` | RECEPCION | 046 (desiste) → 047 → 300 \| 305 → 211 |
| `POST /api/orders/{id}/withdrawal` | RECEPCION | 046 (rechaza pendientes / desiste de autorizados) → 047 → 305 → 211 |
| `GET /api/orders/{id}/authorizations` | lectura | decision vigente e historia por Detalle |
| `GET /api/orders/authorizations/pending` | lectura | Detalles que esperan decision |

Solo la exige `CLIENTE_EXTERNO` (`PoliticaOrigen.requiere_autorizacion_cliente`);
RT_INTERNO y RMA_GARANTIA_REPARACION siguen igual. Al finalizar la
definicion, los Detalles quedan pendientes y la Orden espera en
PROC-REP-129, sin factibilidad. Recepcion registra, en una operacion, que
Detalles autoriza el cliente y cuales rechaza (canal y observaciones); los
no respondidos no se envian y siguen pendientes sin bloquear a los demas.
Un autorizado pasa a factibilidad; un rechazado se cancela con origen
`RECHAZO_CLIENTE`. La decision queda en `ReparacionDetail.autorizaciones`
(append-only) atada a la version de la definicion: un PROC-REP-127 la deja
sin efecto y la definicion nueva vuelve a estar pendiente. Un Detalle
pendiente no se toma, selecciona, reserva ni ejecuta (409), y la Orden no
llega al control final mientras quede alguno.

Desistimiento: si el cliente ya habia autorizado un trabajo y lo deja sin
efecto antes de que se realice, se registra su desistimiento (motivo
obligatorio): la autorizacion queda en la historia y el Detalle se cancela
con origen `DESISTIMIENTO_CLIENTE`. El desistimiento de todos los trabajos
rechaza lo pendiente, desiste de lo autorizado y conserva lo COMPLETO (que
sigue al control y al cierre); con una Ejecucion activa o reservas sin
conciliar no se aplica nada (409 con los Detalles que lo impiden).
`OrdenOut.desistimiento` muestra de antemano que se cancelaria y que lo
impide.

Compatibilidad: una Orden CLIENTE_EXTERNO guardada antes, sin
`autorizaciones`, sigue cargando; sus Detalles DEFINIDO quedan pendientes
(no se presume ninguna autorizacion) y lo ya ejecutado figura
`SIN_DECISION`. Fuera de alcance: confirmacion tecnica previa
(V1.4 182–184) y reparaciones adicionales del tecnico (128).

Pagos, saldos y devoluciones de dinero (FEAT-REP-007, V1.4 265–268
acotada):

| Endpoint | Actor | Nodos |
|---|---|---|
| `POST /api/orders/{id}/payments` | ADMINISTRADOR, RECEPCION o COORDINADOR_RMA | `ACC-REP-020` [→ 265 \| 266] |
| `POST /api/orders/{id}/payments/{pago_id}/void` | ADMINISTRADOR | `ACC-REP-021` [→ 265 \| 266 \| 268] |
| `POST /api/orders/{id}/refunds` | ADMINISTRADOR o RECEPCION | `ACC-REP-022` [→ 265 \| 268 → EVT-REP-999] |
| `GET /api/orders/{id}/finances` | lectura | saldo, credito, situacion y movimientos |
| `GET /api/catalogs/payment-methods` | lectura | medios de pago activos |

Pago, anulacion y devolucion son acciones funcionales transversales: no
mueven `current_process` por si mismas y dejan traza en el historial.
Despues de cada una, la Orden se reevalua: si esperaba en 265/266 se
vuelve a validar la condicion de entrega; si esta CANCELADA y ya no
espera la devolucion fisica, se verifica el cierre financiero (268). La
logica vive en `services/pagos.py` y `application/finanzas.py`, no en
los endpoints.

- **Saldo** = total de la Orden − pagado vigente + devuelto. Positivo:
  el cliente debe. Cero: saldada. Negativo: credito a favor del cliente
  (`resumen.credito_a_favor`). Importes en `Decimal`, mayores a cero y
  con hasta dos decimales (no se redondean: se rechazan).
- **Pago**: solo en Ordenes cobrables (CLIENTE_EXTERNO), abiertas y no
  CANCELADAS; nunca con saldo ≤ 0 ni por encima del saldo. Antes de
  definir la reparacion se admite una seña sin tope. El tipo (ANTICIPO,
  PARCIAL, FINAL) lo decide el backend. Un reintento con el mismo
  `operacion_id` o una `referencia` ya usada en un pago vigente se
  rechaza (409).
- **Anulacion**: corrige un pago cargado por error; no es una devolucion
  de dinero. Solo ADMINISTRADOR, motivo obligatorio, una sola vez, nunca
  sobre un pago con devoluciones ni en una Orden cerrada. El pago queda
  en la historia con su anulacion y deja de contar como pagado.
- **Devolucion de dinero**: registra dinero efectivamente devuelto,
  vinculado a un pago vigente; motivo, medio, usuario y fecha
  obligatorios; no supera el credito a favor ni lo que queda devolvible
  de ese pago; no toca inventario. Mismas reglas de duplicados que el
  pago.
- **Cierre financiero**: una Orden cobrable se entrega solo con saldo
  cero. Una Orden CANCELADA con credito no llega a EVT-REP-999 hasta
  devolver el dinero; la devolucion fisica y la financiera pueden
  ocurrir en cualquier orden y la Orden sigue CANCELADA. RT_INTERNO y
  RMA_GARANTIA_REPARACION no se cobran ni registran movimientos.

Los medios de pago salen de `data/catalogs/medios_pago.json` (`id`,
`nombre`, `activo`, `admite_devolucion`); si el archivo no existe se
usan EFECTIVO, TRANSFERENCIA, TARJETA_DEBITO, TARJETA_CREDITO y OTRO.
Los roles de anulacion y devolucion son una propuesta del MVP: **negocio
debe validar la politica final**.

Recepcion fisica, custodia, entrega y documentos:

| Endpoint | Actor | Efecto |
|---|---|---|
| `PUT /api/orders/{id}/reception` | RECEPCION o ADMINISTRADOR | `ACC-REP-023`: registra o corrige los datos del ingreso (antes de confirmar) |
| `POST /api/orders/{id}/reception/confirm` | RECEPCION o ADMINISTRADOR | `ACC-REP-024`: el equipo quedo en el local (custodia) |
| `POST /api/orders/{id}/reception/not-received` | RECEPCION o ADMINISTRADOR | `ACC-REP-027`: el equipo nunca ingreso (Orden cancelada, motivo obligatorio) [→ 268 → EVT-REP-999] |
| `POST /api/orders/{id}/reception/notes` | RECEPCION o ADMINISTRADOR | `ACC-REP-025`: observacion complementaria |
| `POST /api/orders/{id}/documents/reception-receipt` | RECEPCION o ADMINISTRADOR | `ACC-REP-002`: version nueva del comprobante de recepcion (con motivo) |
| `POST /api/orders/{id}/documents/authorization-receipt` | RECEPCION | `ACC-REP-060`: comprobante de los trabajos autorizados (solo a pedido; version nueva solo si cambio lo autorizado, con motivo calculado). El PDF: `GET .../documents/{documento_id}/pdf` |

- **Comprobante != custodia.** El comprobante de recepcion es un
  documento; la custodia es una decision explicita, con usuario y fecha:
  se confirma que el equipo esta en el local, o se registra "Equipo no
  recibido" con motivo. Se consultan por separado (`OrdenOut.custodia`):
  ninguno implica al otro y nada se deduce. El estado de custodia es
  derivado (`PENDIENTE_CONFIRMACION`, `SIN_REGISTRO`, `EN_CUSTODIA`,
  `ENTREGADO`, `DEVUELTO`, `NO_RECIBIDO`).
- **Cancelacion y custodia.** Una Orden CANCELADA solo cierra cuando el
  equipo ya no condiciona el cierre (devuelto o "no recibido") y la cuenta
  esta saldada (PROC-REP-268). Con la custodia sin definir queda abierta:
  `OrdenOut.pendientes_de_cierre` dice que falta. "Equipo no recibido" se
  registra una sola vez, solo en una Orden cancelada, y se rechaza si la
  Orden prueba que el equipo estuvo en el local (recepcion confirmada,
  salida registrada, tomas, ejecuciones, revision tecnica o control): ese
  caso se regulariza confirmando la recepcion y devolviendo el equipo.
  Nunca se emite comprobante de devolucion para un equipo no recibido.
- **Datos del ingreso.** El alta (`POST /api/orders`, `.../rt-interno`,
  `.../warranty-rma`) acepta `recepcion` (estado fisico, accesorios,
  observaciones). IMEI y numero de serie son opcionales. Antes de
  confirmar se corrigen (equipo incluido) y cada version anterior queda
  en `recepcion.versiones_anteriores`; confirmada, solo se agregan
  observaciones. Confirmar exige el estado fisico registrado.
- **Entrega.** Exige, despues de la condicion comercial de siempre, la
  custodia confirmada y quien retira (`recibido_por`; DNI u otra
  identificacion opcional). Queda en `orden.entrega` y en la misma
  operacion se emiten el comprobante final y la garantia. La devolucion
  de una Orden CANCELADA exige la custodia confirmada, emite el
  comprobante de devolucion sin reparacion y la Orden sigue CANCELADA.
  RT_INTERNO conserva su circuito: llega y vuelve a Gestion RT sin
  confirmacion de recepcion ni documentos al cliente.
- **Documentos.** Cada emision guarda un snapshot inmutable
  (`documentos.emitidos`): el comprobante de recepcion al pasar por
  PROC-REP-060, y el comprobante final y la garantia al entregar. Una
  version nueva exige motivo y conserva la anterior; volver a emitir el
  mismo contenido devuelve la vigente (un reintento no duplica). La vista
  previa (`.../preview/{tipo}`) no emite ni guarda nada. Los documentos
  de una Orden cerrada se siguen consultando.
- **Garantia.** Un trabajo realizado y aprobado por Detalle, con su
  propio `garantia_dias` (snapshot). Empieza con la entrega efectiva;
  vence el dia local de la entrega + el plazo (`RMA_UTC_OFFSET_HORAS`).
  En una garantia RMA conserva la Orden original y los Detalles
  reclamados. Sin cobros: una Orden no cobrable no muestra importes.
- **Ordenes anteriores.** Sin registro de recepcion no se presume la
  custodia: para entregarlas o devolverlas se regulariza (datos del
  ingreso + confirmacion con una observacion obligatoria, marcada como
  `REGULARIZACION`). Sus marcas de documentos se conservan, sin inventar
  una copia del contenido.

- **Custodia antes de ejecutar.** Un tecnico no inicia la ejecucion
  fisica (`.../details/{detalle_id}/start`) sin la recepcion confirmada.
  CLIENTE_EXTERNO y RMA_GARANTIA_REPARACION exigen `EN_CUSTODIA`;
  `PENDIENTE_CONFIRMACION`, `SIN_REGISTRO` y `NO_RECIBIDO` responden 409
  ("Debe confirmarse la recepcion fisica del equipo antes de iniciar la
  reparacion") antes de reservar stock, abrir la Ejecucion o mover el
  workflow. RT_INTERNO conserva su politica
  (`requiere_confirmacion_recepcion = False`). La accion `INICIAR_DETALLE`
  publica el motivo en `bloqueo` para que la interfaz lo muestre. Las
  Ordenes anteriores (`SIN_REGISTRO`) se regularizan confirmando la
  recepcion: no se presume la custodia.

Los roles de recepcion y custodia son una propuesta del MVP: **negocio
debe validar la politica final**.

Inventario operativo (consulta, ingresos, ajustes y revalidacion):

| Endpoint | Actor | Efecto |
|---|---|---|
| `GET /api/inventory` | todos | fisico, reservado, disponible y faltante por insumo (`buscar`, `solo_faltantes`) |
| `GET /api/inventory/{insumo_id}` | todos | reservas vigentes, faltantes registrados y movimientos del insumo |
| `GET /api/inventory/movements` | todos | historial unificado (`insumo_id`, `tipo`) |
| `POST /api/inventory/{insumo_id}/receipts` | ADMINISTRADOR o COORDINADOR_RMA | `INGRESO`: suma al fisico (cantidad > 0, motivo, referencia opcional) |
| `POST /api/inventory/{insumo_id}/adjustments` | ADMINISTRADOR o COORDINADOR_RMA | `AJUSTE_POSITIVO` / `AJUSTE_NEGATIVO`: diferencia en unidades con motivo |
| `POST /api/inventory/revalidate-orders` | ADMINISTRADOR o COORDINADOR_RMA | `ACC-REP-028`: revalida los Detalles bloqueados por recursos |

- **Una sola fuente de stock fisico.** `catalogs/insumos.json`
  (`Insumo.stock_fisico`). `reservado` = reservas activas de las Ordenes
  (RESERVA sin consumir ni liberar); `disponible = fisico - reservado`,
  que puede ser negativo. Nada de esto se guarda: se calcula al leer.
- **Dos tipos de movimiento, un historial.** Los de las Ordenes
  (`RESERVA`, `CONSUMO`, `LIBERACION_RESERVA`, `DEVOLUCION`) siguen dentro
  de cada Orden, atados a su Detalle. Los operativos (`INGRESO`,
  `AJUSTE_POSITIVO`, `AJUSTE_NEGATIVO`) van al libro append-only
  `catalogs/movimientos_stock.json`, con usuario, fecha, motivo,
  referencia, fisico anterior y resultante, reservado y disponible
  resultante. El historial une ambos al leer, ordenado por fecha; no se
  reconstruye ni se inventa ningun movimiento anterior.
- **Ingresos y ajustes.** Nunca tocan reservas. Motivo obligatorio;
  diferencia cero, cantidades no finitas o un fisico resultante menor
  que cero se rechazan (409). Todo ajuste negativo exige
  `confirmado: true` (409 `CONFIRMACION_REQUERIDA` sin ella, con el
  impacto en fisico y disponible); si deja el disponible negativo, el
  aviso lo dice y queda como faltante registrado. Un ingreso o un ajuste
  positivo solo suman y no piden confirmacion. Un reintento con el mismo
  `operacion_id`, o la misma `referencia` para el mismo insumo y tipo, se
  rechaza (409). El libro y el stock se escriben juntos: si el stock
  cambio desde la lectura (`stock_anterior`), se rechaza; si falla la
  escritura del stock, el libro se restaura.
- **Faltantes.** Un consumo que deja el fisico negativo queda en el
  historial de la Orden (PROC-REP-210, "Faltante fisico"); un ajuste
  negativo confirmado, en el libro. Se corrigen con movimientos nuevos
  (ingreso o ajuste positivo); la evidencia se conserva.
- **Revalidacion masiva.** Candidatas: Ordenes abiertas en PROC-REP-100
  o 120, o con algun Detalle realmente bloqueado por recursos (DEFINIDO,
  `BLOQUEADO_POR_RECURSOS`, sin decision pendiente del cliente), este en
  el nodo que este. Cada una se evalua por separado con la pregunta de
  PROC-REP-080 sobre sus Detalles bloqueados:
  - Si ninguno tiene recursos todavia, la Orden no se toca
    (`SIGUE_ESPERANDO`): revalidar de nuevo no duplica transiciones.
  - Esperando en 100/120: las transiciones existentes (110 No → 120 →
    080 → 090 → 140 \| 100).
  - Factibilidad parcial (ya habilitada y operando, con otros Detalles
    trabajables o en ejecucion): cada Detalle con recursos pasa a
    SIN_BLOQUEO con una accion funcional `ACC-REP-028` por Detalle. No
    recorre nodos ni repite 140, no cambia `current_process`, el estado,
    la prioridad, la toma ni la Ejecucion en curso.
  - En otra espera (revision tecnica, decision del cliente):
    `OTRA_INTERVENCION`, sin modificarla.

  No reserva stock (la reserva sigue ocurriendo al iniciar cada Detalle)
  y nunca evalua Detalles pendientes de autorizacion o de revision.
  `detalles_revalidados` lista los que quedaron trabajables; `SIN_CAMBIOS`
  es una Orden que cambio mientras se evaluaba y `ERROR` no detiene a las
  demas.

Las reglas viven en `services/inventario_operativo.py` y
`application/inventario.py`; los endpoints solo traducen. Los roles de
ingreso, ajuste y revalidacion son una propuesta del MVP: **negocio debe
validar la politica final**.

Errores: `404` no encontrado · `409` precondicion invalida o recurso no
disponible · `422` request mal formado · `500` fallo de infraestructura
(sin filtrar detalle interno).

## Prioridad de la Orden

Convencion unica (`app/domain/prioridad.py`): **cuanto menor el numero,
mayor la prioridad**.

| Prioridad | Significado |
|---|---|
| 1 | Urgente: maxima prioridad |
| 2 | Alta |
| 3 | Media |
| 4 | Normal: la predeterminada |

- `GET /api/catalogs/priorities` publica la tabla; el formulario de
  priorizacion propone la predeterminada (4 — Normal) y se puede elegir
  1, 2 o 3. `POST /api/orders/{id}/queue` admite solo 1-4 (`422` fuera
  de rango); sin `prioridad` registra 4.
- La prioridad se asigna **una sola vez**, al priorizar (PROC-REP-150,
  inmediatamente despues de la habilitacion, que tampoco se repite). Antes
  la Orden no tiene prioridad (`prioridad = 0`). Los regresos a la cola
  conservan la prioridad asignada.
- Orden por prioridad (listado y futura cola de taller,
  `clave_de_prioridad`): 1, 2, 3, 4; despues los valores historicos
  mayores; al final las Ordenes sin prioridad vigente (sin asignar,
  cerradas o canceladas). Con la misma prioridad va primero la que
  ingreso antes y, a igual ingreso, el menor numero de Orden.
  `GET /api/orders` publica en cada fila `posicion_por_prioridad` y
  `prioridad_texto` («Prioridad 1 · Urgente»): el frontend no vuelve a
  interpretar los numeros.

## Configuracion

Variables de entorno con prefijo `RMA_` (ver `app/core/config.py`):

| Variable | Default |
|---|---|
| `RMA_APP_NAME` | `Rosario Tecno RMA API` |
| `RMA_APP_VERSION` | `0.1.0` |
| `RMA_DATA_DIR` | `app/backend/data` |
| `RMA_CORS_ALLOW_ORIGINS` | `["http://localhost:5173","http://127.0.0.1:5173"]` |
| `RMA_UTC_OFFSET_HORAS` | `-3` (dia local de los vencimientos de garantia) |
| `RMA_PERSISTENCIA` | `json` (por defecto local y en los tests). `postgres`: la app entera sobre PostgreSQL; es la persistencia del UAT |
| `RMA_DATABASE_URL` | sin valor; solo con `postgres` |
| `RMA_DB_SSLROOTCERT` | `app/datos/supabase-ca.crt` |
| `RMA_DB_POOL_MIN` / `RMA_DB_POOL_MAX` | `1` / `4` conexiones (maximo 20) |
| `RMA_DB_POOL_ESPERA_S` | `5` (despues, 503) |
| `RMA_DB_POOL_MAX_IDLE_S` | `300`: las conexiones que superan `RMA_DB_POOL_MIN` y estan ociosas mas tiempo se cierran (provisorio, E3) |
| `RMA_DB_LOCK_TIMEOUT_MS` | `5000` (`SET LOCAL` por transaccion; maximo 2147483647) |
| `RMA_DB_STATEMENT_TIMEOUT_MS` | `15000` (`SET LOCAL` por transaccion; maximo 2147483647) |
| `RMA_AUTH_MODO` | `demo` (solo local y tests). `supabase`: token de Supabase Auth obligatorio. Cloud Run o una base remota no arrancan en `demo` ([`docs/autenticacion.md`](../../docs/autenticacion.md)) |
| `RMA_AUTH_SUPABASE_URL` | sin valor; con `supabase`, `https://<proyecto>.supabase.co` (emisor y JWKS) |
| `RMA_AUTH_ALGORITMOS` | `["ES256"]` (solo asimetricos) |
| `RMA_AUTH_AUDIENCIA` | `authenticated` |
| `RMA_AUTH_MARGEN_RELOJ_S` | `10` |
| `RMA_AUTH_SUPABASE_SECRET_KEY` | sin valor. VAL-37: la clave secreta de Supabase Auth, desde Secret Manager, para crear cuentas y fijar contraseñas desde Configuración → Usuarios. Sin ella, esas funciones responden 503 ([`docs/autenticacion.md`](../../docs/autenticacion.md), sección 7) |
| `RMA_ENTORNO` | `desarrollo`; `uat` o `produccion` |
| `RMA_CONTRASENA_TEMPORAL_FIJA` | `false`. `true` solo con `RMA_ENTORNO=uat`: la temporal es `123456`; en otro entorno la app no arranca |
| `RMA_CONTRASENA_TEMPORAL_HORAS` | `72` (de 1 a 720): vigencia de la contraseña temporal |
| `RMA_AUTH_DOMINIO_USUARIOS` | `usuarios.rma.invalid`: el de `VITE_AUTH_DOMINIO_USUARIOS` |
| `RMA_SINCRONIZACION_RESERVA_S` | `600` (10 a 3600): cuánto dura la reserva de una sincronización de una copia de un origen externo (catálogo de Ventas y Productos RT). Con `postgres`, la copia vive en la base ([`docs/persistencia-catalogos.md`](../../docs/persistencia-catalogos.md)) |
| `RMA_PRODUCTOS_RT_ORIGEN` | `ninguno` (por defecto), `google_sheets` o `archivo`: origen de los Productos de Gestión RT en reparación (Reparación RT, solo con `postgres`; [`docs/reparacion-rt-discovery.md`](../../docs/reparacion-rt-discovery.md), sección 10) |
| `RMA_PRODUCTOS_RT_PLANILLA` / `RMA_PRODUCTOS_RT_GID` | con `google_sheets`: la planilla y el GID de la hoja Producto. En el UAT, la **planilla de prueba**, nunca la real. TipoProducto y la credencial son los del catálogo (`RMA_CATALOGO_SHEETS_*`) |
| `RMA_PRODUCTOS_RT_ARCHIVO` / `RMA_PRODUCTOS_RT_TIPOS_ARCHIVO` | con `archivo`: los CSV de Producto y de TipoProducto (este último, por defecto, `RMA_CATALOGO_ARCHIVO`) |
| `RMA_PRODUCTOS_RT_TIPOS_PLANILLA` y `RMA_PRODUCTOS_RT_TIPOS_HOJA` | Planilla y hoja de TipoProducto para Productos RT con `google_sheets`; por defecto, las del catálogo de Ventas. En el UAT, la hoja `TipoProducto` ficticia de la planilla de prueba |
| `RMA_PRODUCTOS_RT_ESTADO` | `Reparacion`: el `producto_status` que cuenta como en reparación (comparación exacta) |
| `RMA_PRODUCTOS_RT_SEDES` | `["Alippi","Centro","eCommerce","Fisherton","RMA"]`: sedes confirmadas (otra se guarda y se avisa) |
| `RMA_PRODUCTOS_RT_UMBRAL_DESAPARICION` / `RMA_PRODUCTOS_RT_MINIMO_PROTECCION` | `0.5` / `10`: si una lectura no trae más de esa fracción de los productos presentes (con al menos ese mínimo), se rechaza |
| `RMA_PRODUCTOS_RT_ANTIGUEDAD_AVISO_H` | `24`: desde cuántas horas la pantalla avisa que los datos están viejos |
| `RMA_PDF_LECTURA_AISLADA` | `1`: el PDF del recuento de la conciliación de inventario se lee en un proceso aparte, con tiempo máximo y, en Linux, tope de memoria ([`docs/ajuste-inventario-pdf-discovery.md`](../../docs/ajuste-inventario-pdf-discovery.md), sección 17). `0` solo en pruebas |
| `RMA_PDF_MEMORIA_MB` | `200`: tope de memoria de datos del proceso lector del PDF (Linux; Cloud Run tiene 512 MiB por instancia) |

`RMA_DATA_DIR` decide donde viven `ordenes/` y `catalogs/`. Los tests
siempre usan `tmp_path`: nunca escriben sobre los catalogos DEMO
versionados.

## Persistencia

**JSON** es la persistencia por defecto y la unica operativa. Un lock
de proceso serializa los comandos (por eso un solo worker y una sola
instancia), pero no hace atomica una operacion que escribe varios
archivos: el consumo de insumos escribe el stock y despues la Orden, y
si falla a mitad depende de su compensacion manual.

**PostgreSQL** (esquema y migraciones en `supabase/`) es la persistencia
del UAT desde la migracion E0 a E8: con `RMA_PERSISTENCIA=postgres` la app
entera (Ordenes, inventario, catalogos, acciones e idempotencia, modelos
tecnicos) usa la base; la copia del catalogo de Ventas y las fotos tienen
su almacenamiento propio. No hay modo mixto ni vuelta a JSON: si la base
no responde, la app no arranca. Estado y etapas:
[`docs/ESTADO_PROYECTO.md`](../../docs/ESTADO_PROYECTO.md), seccion C.

Diferencias de funcionalidad entre los modos:

- La idempotencia (`Idempotency-Key`) solo actua con PostgreSQL.
- La administracion de catalogos con auditoria (DC23, pantalla
  «Configuracion») solo escribe con PostgreSQL; en JSON los catalogos son
  de solo lectura.
- Las pruebas `tests/postgres` piden `RMA_TEST_DATABASE_URL` (una base
  local descartable); sin ella se omiten. Entorno local completo:
  [`docs/CHECKPOINT_PRE_DEPLOY.md`](../../docs/CHECKPOINT_PRE_DEPLOY.md),
  seccion 7.

- Dependencias opcionales: `pip install -e ".[postgres]"` (psycopg 3 y
  psycopg-pool). El modo JSON no las necesita.
- `RMA_DATABASE_URL`: `postgresql://usuario:contrasena@host:puerto/base`.
  En Cloud Run llegara desde Secret Manager. Nunca se versiona, ni se
  muestra en mensajes o logs.
- TLS: contra un servidor remoto siempre `verify-full`, con la CA de
  `RMA_DB_SSLROOTCERT` (por defecto la raiz publica de Supabase, copia de
  `supabase/certs/supabase-ca.crt`). Otro `sslmode`, o un `sslrootcert`
  dentro de la URL, detiene el arranque. Solo `localhost` admite
  conexiones sin TLS.
- Sin sentencias preparadas del lado del servidor: el pooler de
  Supabase en modo transaccion no las admite.

### Unidad de trabajo

Los casos de uso abren `with contexto.transaccion():` alrededor de
cargar, validar, aplicar y guardar (`orden_para_modificar` lo hace por
ellos). El contrato esta en `app/repositories/unidad_de_trabajo.py`:

- Reentrante: una transaccion abierta dentro de otra se une a la
  exterior; no hay savepoints y solo la exterior termina.
- Se abre en la capa de aplicacion, nunca en una dependencia de FastAPI.
- Adentro no se llama a servicios externos (fotos, fuente por DNI,
  catalogo de Ventas). `tests/test_unidad_de_trabajo.py` lo verifica.
- Solo la unidad de trabajo envia `BEGIN`, `COMMIT` y `ROLLBACK`: los
  repositories nunca confirman, revierten ni ejecutan SQL de control
  transaccional.
- La transaccion es del hilo y la tarea que la abrieron: una tarea o un
  hilo creados adentro heredan el contexto, pero no pueden usarla.
  Mientras sigue abierta tampoco pueden abrir otra; cuando termino,
  abren la suya.

Con JSON es el lock de proceso: exclusion mutua, **sin** rollback. Con
PostgreSQL (`app/storage/postgres/transaccion.py`) es una transaccion de
la base sobre una conexion del pool, guardada en una `ContextVar`:
`BEGIN` con `SET LOCAL lock_timeout` y `statement_timeout`, `COMMIT` si
el bloque termina bien y `ROLLBACK` ante cualquier excepcion. Si una
excepcion sale de una transaccion anidada, o la base aborto la
transaccion, y el bloque exterior la atrapa, igual se revierte la
transaccion (`TransaccionInvalidadaError`). Si algo envio un `COMMIT` o
un `ROLLBACK` por su cuenta, el mismo error avisa que lo ejecutado pudo
quedar confirmado: eso ya no se puede revertir. Sin reintentos
automaticos: un conflicto es 409 y conserva `sqlstate` y `reintentable`;
sin conexion libre a tiempo, 503 `PERSISTENCIA_NO_DISPONIBLE`; si la
base no responde, 503 `PERSISTENCIA_SIN_CONEXION`. Una conexion ociosa
cortada se reemplaza una sola vez antes de ejecutar nada; si el reemplazo
tambien esta cortado, 503 `PERSISTENCIA_SIN_CONEXION`.

Desde E3 los repositories no reciben la conexion: piden a la unidad
`lectura()` (la transaccion en curso o una breve `READ ONLY`) o
`ejecutor()` (la del comando), y solo ejecutan consultas registradas con
`consulta(..., modo=LECTURA | ESCRITURA)`
(`app/storage/postgres/consultas.py`): SQL estatico, una sentencia, sin
control transaccional ni de sesion, con protocolo extendido. El lector
solo ejecuta consultas `LECTURA`. El registro es una red contra errores
de programacion, no una barrera de seguridad completa. Diseno:
`docs/postgresql/e3-catalogos-diseno.md`.
Pendientes de la revision: `docs/postgresql/integracion-pendientes.md`.

Pruebas contra un PostgreSQL **local** y descartable (15 o posterior,
con un usuario que pueda crear bases y roles):

```bash
RMA_TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:5432/postgres pytest tests/postgres
```

Cada corrida crea una base `rma_prueba_<hex>` con las migraciones y las
cargas de `supabase/`, y la borra al terminar. Sin la variable, esas
pruebas se saltean; una URL que no sea local se rechaza. Incluyen la
unidad de trabajo y un servidor uvicorn real con pedidos concurrentes,
para verificar la `ContextVar` bajo el threadpool de FastAPI.

## Catalogos DEMO

`data/catalogs/` trae datos ficticios para poder probar sin cargar nada:

```text
TR-001    Cambio bateria iPhone 14   precio 80000 · puntaje 10 · garantia 90
INS-001   BAT-IP14 Bateria iPhone 14 · stock_fisico 2
EST-001   Mesa tecnica 1
RECEP-001 · COORD-001 · TECH-001 · ADMIN-001
```

No contienen datos reales ni informacion personal.

Opcional: `empresa.json` (un objeto: `nombre`, `razon_social`, `cuit`,
`direccion`, `telefono`, `email`, `condiciones_garantia`) identifica a la
empresa en los documentos. Sin el archivo figura "Rosario Tecno" sin
condiciones de garantia: el sistema no las inventa.

## Compatibilidad de persistencia del MVP

**Los datos JSON locales del MVP son descartables. No se garantiza
compatibilidad hacia atras para Ordenes persistidas antes de
`mvp-reconcile`.**

Concretamente:

- `HistorialWorkflow` **si** mantiene compatibilidad: acepta el nombre
  historico `process_id` al construirse y al validar JSON, y esas
  entradas se cargan como `PROCESS_NODE`.
- `Pago.tipo_pago` **no** hace backfill automatico y es obligatorio. Una
  Orden guardada antes de esta version, con pagos sin ese campo, falla
  al cargarse.
- No se agrega un default como `tipo_pago = PAGO`: desde el objeto
  `Pago` no se puede inferir si aquel cobro fue un anticipo o el pago
  del cierre, y un default inventado seria trazabilidad falsa.
- Pagos, saldos y devoluciones **si** cargan Ordenes anteriores:
  `referencia`, `operacion_id`, `anulacion` y `resumen_pago.devoluciones`
  tienen default, y el tipo historico `PAGO` sigue aceptandose (los pagos
  nuevos son ANTICIPO, PARCIAL o FINAL).
- Recepcion, custodia y documentos **si** cargan Ordenes anteriores:
  `recepcion`, `entrega` y `documentos.emitidos` tienen default, y una
  `devolucion` sin `tipo` se lee como DEVOLUCION_SIN_REPARACION (era la
  unica posible). La custodia de esas Ordenes queda `SIN_REGISTRO`, y
  un registro sin `no_recibido` sigue pendiente: "no recibido" nunca se
  infiere. Por eso tampoco se pueden iniciar en el taller hasta
  regularizar la recepcion.
- Prioridad **si** carga datos anteriores y **no se migra**: un valor
  fuera de 1-4 guardado antes de la convencion 1 (Urgente) - 4 (Normal)
  se conserva tal cual, no se invierte ni se corrige. Se muestra como
  «Fuera de la escala 1-4» y se ordena despues de 4 (de menor a mayor)
  y antes de las Ordenes sin prioridad. Solo las priorizaciones nuevas
  se validan contra 1-4.
- Inventario operativo **si** carga datos anteriores: sin
  `catalogs/movimientos_stock.json` el libro esta vacio (los movimientos
  de las Ordenes siguen visibles) y `Insumo.unidad` es opcional.
- Para el MVP se espera **recrear o resetear** los datos locales
  generados con versiones anteriores: borrar `data/ordenes/*.json`.
- Esto debera resolverse con migraciones reales cuando exista una
  persistencia estable o una base de datos.

## Tests

```bash
pytest
ruff check .
```

Cubren los modelos de dominio, los services en memoria, las invariantes
(una sola toma activa, una sola ejecucion activa, idempotencia de
`PROC-REP-210`), la autorizacion por actor, la persistencia JSON, el
inventario global y operativo (ingresos, ajustes, faltantes,
revalidacion, custodia antes de ejecutar) y `HP-REP-001` completo en tres
niveles: services en memoria, services contra JSON, y HTTP real con
`TestClient`.
