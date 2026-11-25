-- Rosario Tecno RMA — Autorización según quién agrega el trabajo
-- (correcciones prioritarias, VAL-15, DEC-AJ-23).
--
-- Aditiva e idempotente. En Cliente Externo, el trabajo que agrega Recepción
-- queda autorizado al definirse: la autorización se registra en
-- rma.decision_cliente con origen TRABAJO_DE_RECEPCION, el usuario y la fecha,
-- sin canal (no hubo una respuesta aparte del cliente). Las decisiones que
-- registra Recepción (también la confirmación de un trabajo que agregó el
-- Taller) siguen como hasta ahora: origen DECISION_REGISTRADA y con canal.
--
-- Toda decisión existente queda como DECISION_REGISTRADA y con su canal: no se
-- modifica ninguna fila (la tabla es inmutable; el default no reescribe nada).
-- En el historial, la autorización automática es la acción transversal
-- ACC-REP-086, en el libro de eventos EV-REP-011 (decisión del cliente).

alter table rma.decision_cliente
  add column if not exists origen text not null default 'DECISION_REGISTRADA';

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'decision_cliente_origen_valido'
      and conrelid = 'rma.decision_cliente'::regclass
  ) then
    alter table rma.decision_cliente
      add constraint decision_cliente_origen_valido
      check (origen in ('DECISION_REGISTRADA', 'TRABAJO_DE_RECEPCION'));
  end if;
  if not exists (
    select 1 from pg_constraint
    where conname = 'decision_cliente_canal_segun_origen'
      and conrelid = 'rma.decision_cliente'::regclass
  ) then
    alter table rma.decision_cliente
      add constraint decision_cliente_canal_segun_origen
      check (
        (origen = 'DECISION_REGISTRADA' and canal is not null)
        or (
          origen = 'TRABAJO_DE_RECEPCION'
          and canal is null
          and resultado = 'AUTORIZADO'
        )
      );
  end if;
end
$$;

alter table rma.decision_cliente alter column canal drop not null;

comment on column rma.decision_cliente.canal is
  'Por dónde respondió el cliente: PRESENCIAL, TELEFONO, WHATSAPP, EMAIL u OTRO. Vacío solo en la autorización de un trabajo que agregó Recepción (origen TRABAJO_DE_RECEPCION).';
comment on column rma.decision_cliente.origen is
  'Cómo se registró: DECISION_REGISTRADA (Recepción registró la respuesta o autorizó un trabajo del Taller, con canal) o TRABAJO_DE_RECEPCION (el trabajo lo agregó Recepción y quedó autorizado al definirse, sin canal).';

insert into rma.equivalencia_historial (tipo_referencia, referencia_id, accion, tipo_evento_id)
select v.tipo_referencia, v.referencia_id, v.accion, t.id
from (values
  ('FUNCTIONAL_ACTION', 'ACC-REP-086', null, 'EV-REP-011')
) as v (tipo_referencia, referencia_id, accion, codigo)
join rma.tipo_evento t on t.codigo = v.codigo
on conflict do nothing;
