-- Rosario Tecno RMA — Consultas de la Entrega 2 del UAT (SOLO LECTURA).
--
-- Correr en el SQL Editor del UAT, o con `db query --read-only`, ANTES y
-- DESPUÉS de aplicar la migración 20261210000100_uat_ajustes_entrega_2.sql
-- (docs/DESPLIEGUE_UAT.md, sección 28). No modifican nada: la transacción
-- es de solo lectura y termina en rollback. Sirven antes y después de la
-- migración: no nombran la tabla nueva (la buscan por catálogo).

begin transaction read only;

-- 1. Estado de la migración. Antes: pin = null, adicional = false.
--    Después: pin = 'rma.orden_pin_desbloqueo', adicional = true.
select to_regclass('rma.orden_pin_desbloqueo') as pin,
       exists (
         select 1 from information_schema.columns
          where table_schema = 'rma' and table_name = 'detalle_pieza'
            and column_name = 'adicional'
       ) as adicional,
       (select count(*) from information_schema.tables
         where table_schema = 'rma' and table_type = 'BASE TABLE') as tablas_rma;

-- 2. Trabajos en ejecución al momento del corte (informativo). La versión
--    nueva los sigue sin cambios; el corte se hace sin usuarios operando.
select o.codigo, d.codigo as detalle, d.estado
  from rma.detalle d join rma.orden o on o.id = d.orden_id
 where d.estado = 'EN_PROGRESO'
 order by o.codigo, d.codigo;

-- 3. Equivalencias de la migración (después: dos filas, agregar y quitar
--    un repuesto; antes: ninguna).
select referencia_id, accion
  from rma.equivalencia_historial
 where tipo_referencia = 'FUNCTIONAL_ACTION' and referencia_id = 'ACC-REP-084'
   and accion in ('AGREGAR_PIEZA_RESERVADA', 'QUITAR_PIEZA_RESERVADA')
 order by accion;

-- 4. Integridad (siempre vacío).
select * from rma.verificar_integridad();

rollback;
