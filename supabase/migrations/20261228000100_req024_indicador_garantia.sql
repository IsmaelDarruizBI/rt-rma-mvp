-- Rosario Tecno RMA — Indicador informativo «Es una garantía» (REQ024, P-53,
-- DEC-AJ-100; reunión del 22/12/2026).
--
-- Una sola columna, aditiva. El indicador es puramente informativo: no cambia
-- el origen, los precios, los pagos, las autorizaciones, la garantía, los
-- estados ni la factibilidad. Ningún trigger ni ninguna vista lo consulta para
-- decidir algo.
--
-- Órdenes históricas: no se modifica ninguna fila. Todas quedan en false. Una
-- Orden de Garantía RMA se muestra como garantía por su origen (el backend
-- deriva el indicador: es_garantia OR origen = 'RMA_GARANTIA_REPARACION'), así
-- que no hace falta completarla y el valor guardado sigue siendo solo lo que
-- marcó un usuario.
--
-- Compatibilidad: el backend anterior no la lee ni la escribe. Las Órdenes que
-- cree tienen el valor por omisión (false). Vuelta atrás: no se revierte; la
-- columna queda sin uso.
--
-- C-02 (PO, 29/12/2026), en esta misma migración: el evento EV-REP-055 para la
-- acción transversal ACC-REP-090 («Actualización de los plazos de garantía»),
-- que deja en el historial la regularización de los plazos de check-in de una
-- Orden abierta (scripts/regularizar_garantias.py). Solo catálogo: no cambia
-- ninguna Orden ni ningún parámetro. El backend anterior no la usa.

alter table rma.orden
  add column if not exists es_garantia boolean not null default false;

comment on column rma.orden.es_garantia is
  'REQ024 (DEC-AJ-100): «Es una garantía», marcado por un usuario. Solo informativo: no cambia origen, precios, pagos, autorizaciones, garantía, estados ni factibilidad. Una Orden de Garantía RMA se considera garantía por su origen aunque esté en false.';

-- --- C-02: historial de la actualización de los plazos de garantía ---------

insert into rma.tipo_evento (codigo, nombre, entidad, es_negocio, visible_historial_actual)
values ('EV-REP-055', 'Actualización de los plazos de garantía de una Orden abierta', 'orden', true, true)
on conflict (codigo) do nothing;

insert into rma.equivalencia_historial (tipo_referencia, referencia_id, accion, tipo_evento_id)
select v.tipo_referencia, v.referencia_id, v.accion, t.id
from (values
  ('FUNCTIONAL_ACTION', 'ACC-REP-090', null, 'EV-REP-055')
) as v (tipo_referencia, referencia_id, accion, codigo)
join rma.tipo_evento t on t.codigo = v.codigo
on conflict do nothing;
