-- Rosario Tecno RMA — Recepción agrega trabajos a una Orden ya creada
-- (iteración 3 de ajustes funcionales, VAL-07, DEC-AJ-19).
--
-- Aditiva e idempotente. El trabajo que agrega Recepción después de crear la
-- Orden (en revisión técnica o, en Cliente Externo, pendiente de la decisión
-- del cliente) queda en el historial como la acción transversal ACC-REP-085,
-- sin mover la posición del proceso. Es un Detalle definido, igual que los de
-- PROC-REP-070 y 075: en el libro de eventos, EV-REP-010.
--
-- No cambia tablas, columnas, permisos ni datos existentes.

insert into rma.equivalencia_historial (tipo_referencia, referencia_id, accion, tipo_evento_id)
select v.tipo_referencia, v.referencia_id, v.accion, t.id
from (values
  ('FUNCTIONAL_ACTION', 'ACC-REP-085', null, 'EV-REP-010')
) as v (tipo_referencia, referencia_id, accion, codigo)
join rma.tipo_evento t on t.codigo = v.codigo
on conflict do nothing;
