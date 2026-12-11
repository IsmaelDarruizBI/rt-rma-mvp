-- Rosario Tecno RMA — Consultas de REQ012 en el UAT (SOLO LECTURA).
--
-- Correr con `db query --read-only` (o en el SQL Editor) ANTES y DESPUÉS de
-- aplicar la migración 20261211000100_req012_orden_rt_crear.sql
-- (docs/DESPLIEGUE_UAT.md, sección 29). No modifican nada: la transacción
-- es de solo lectura y termina en rollback.

begin transaction read only;

-- 1. Permisos involucrados. Sin fila rige el predeterminado del código.
--    Antes: ORDEN_RT_CREAR sin fila. Después: si ORDEN_CREAR tenía fila,
--    ORDEN_RT_CREAR = esos roles más TECNICO; ORDEN_CREAR igual que antes;
--    PRODUCTOS_RT_CONSULTAR (si tenía fila) con TECNICO.
select codigo, roles, modificado_en
  from rma.permiso
 where codigo in ('ORDEN_CREAR', 'ORDEN_RT_CREAR', 'PRODUCTOS_RT_CONSULTAR',
                  'DETALLE_DEFINIR_TECNICO', 'DETALLE_DEFINIR_RECEPCION')
 order by codigo;

-- 2. Aviso: si ORDEN_CREAR ya incluye al Técnico, el Técnico seguiría
--    creando Órdenes de clientes externos (es configuración vigente; se
--    corrige desde Roles y permisos si no corresponde). Esperado: false.
select coalesce(bool_or('TECNICO' = any (roles)), false) as tecnico_en_orden_crear
  from rma.permiso where codigo = 'ORDEN_CREAR';

-- 3. Auditoría de esos permisos (después: una fila de ORDEN_RT_CREAR con
--    «REQ012», si había un cambio previo auditado de ORDEN_CREAR).
select clave, valor_anterior, valor_nuevo, registrado_en
  from rma.cambio_configuracion
 where entidad = 'PERMISO'
   and clave in ('ORDEN_CREAR', 'ORDEN_RT_CREAR', 'PRODUCTOS_RT_CONSULTAR')
 order by secuencia;

-- 4. Órdenes de Equipos RT abiertas en el ingreso (informativo: aparecen en
--    la bandeja nueva del Técnico).
select count(*) as rt_en_ingreso
  from rma.orden
 where origen = 'RT_INTERNO' and estado_workflow = 'REQUERIMIENTO';

-- 4b. Órdenes de Equipos RT habilitadas y esperando su prioridad
--     (informativo). El despliegue no las ingresa a la cola: solo entra
--     sola la que se habilita después. Esperado: el mismo número antes y
--     después del corte, y siguen en «Priorizar e ingresar a la cola».
select count(*) as rt_habilitadas_sin_prioridad
  from rma.orden
 where origen = 'RT_INTERNO' and estado_workflow = 'HABILITADA'
   and prioridad = 0;

-- 5. Integridad (siempre vacío).
select * from rma.verificar_integridad();

rollback;
