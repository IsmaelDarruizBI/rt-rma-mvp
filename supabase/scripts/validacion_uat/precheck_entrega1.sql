-- Rosario Tecno RMA — Consultas previas de la Entrega 1 del UAT (SOLO LECTURA).
--
-- Correr en el SQL Editor del UAT ANTES de aplicar la migración
-- 20261209000100_uat_ajustes_entrega_1.sql (docs/DESPLIEGUE_UAT.md, sección
-- de la Entrega 1). No modifican nada: la transacción es de solo lectura y
-- termina en rollback. Cada bloque devuelve filas solo si hay algo que decidir.

begin transaction read only;

-- 1. Caso residual B2 (REQ001): Órdenes abiertas anteriores al registro de
--    recepción. Si se anulan, quedan sin una tarea visible (la custodia
--    está «sin registro» y no se ofrece confirmarla). Si devuelve filas,
--    regularizar la recepción ANTES de anularlas.
select o.codigo, o.origen, o.estado_workflow, o.creada_en
  from rma.orden o
 where o.cerrada_en is null
   and o.origen <> 'RT_INTERNO'
   and not exists (select 1 from rma.recepcion r where r.orden_id = o.id)
   and not exists (select 1 from rma.salida s where s.orden_id = o.id)
 order by o.creada_en;

-- 2. Las mismas, ya CANCELADAS y abiertas (anuladas antes de la Entrega 1):
--    hoy ya están sin tarea visible. Informativo.
select o.codigo, o.origen, o.creada_en
  from rma.orden o
 where o.cerrada_en is null
   and o.estado_workflow = 'CANCELADA'
   and o.origen <> 'RT_INTERNO'
   and not exists (select 1 from rma.recepcion r where r.orden_id = o.id)
   and not exists (select 1 from rma.salida s where s.orden_id = o.id)
 order by o.creada_en;

-- 3. La equivalencia que agrega la migración. Sin filas: falta aplicarla.
--    Con una fila: ya está aplicada (la migración es idempotente).
select tipo_referencia, referencia_id, accion
  from rma.equivalencia_historial
 where tipo_referencia = 'FUNCTIONAL_ACTION' and referencia_id = 'ACC-REP-087';

rollback;
