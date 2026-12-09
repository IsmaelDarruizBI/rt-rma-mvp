-- Rosario Tecno RMA — Ajustes del UAT, entrega 1 (REQ005).
--
-- Aditiva e idempotente. Los datos del cliente corregidos desde una Orden
-- quedan en su historial como la acción transversal ACC-REP-087, sin mover la
-- posición del proceso: en el libro de eventos, EV-REP-050 («Datos del cliente
-- modificados»), que ya existe.
--
-- No cambia tablas, columnas, permisos ni datos existentes.

insert into rma.equivalencia_historial (tipo_referencia, referencia_id, accion, tipo_evento_id)
select v.tipo_referencia, v.referencia_id, v.accion, t.id
from (values
  ('FUNCTIONAL_ACTION', 'ACC-REP-087', null, 'EV-REP-050')
) as v (tipo_referencia, referencia_id, accion, codigo)
join rma.tipo_evento t on t.codigo = v.codigo
on conflict do nothing;
