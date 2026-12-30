-- Rosario Tecno RMA — Reclasificación de una Orden de Garantía RMA como Cliente
-- Externo (REQ025, P-54, DEC-AJ-101; reunión del 22/12/2026).
--
-- La revisión técnica concluye que el problema no está cubierto por la
-- garantía. La MISMA Orden, con el mismo código, pasa de
-- RMA_GARANTIA_REPARACION a CLIENTE_EXTERNO, después de la revisión técnica y
-- antes de ejecutar trabajos. No se crea otra Orden, ni movimientos ni
-- ejecuciones.
--
-- Qué agrega:
--
-- 1. rma.reclasificacion_orden: una fila por reclasificación (como mucho una
--    por Orden). Origen anterior y nuevo, quién, cuándo, el motivo (opcional),
--    los trabajos de garantía cancelados y si quedó marcado «Es una garantía».
--    Append-only. Guarda la transacción que la insertó, como la edición
--    administrativa (REQ023). Al confirmar la transacción, la Orden tiene que
--    haber quedado como Cliente Externo: no quedan reclasificaciones
--    huérfanas (trigger diferido reclasificacion_orden_sin_huerfanas).
-- 2. rma.orden_origen_validar(): el origen de una Orden solo cambia de
--    RMA_GARANTIA_REPARACION a CLIENTE_EXTERNO, con la Orden abierta y con una
--    reclasificación registrada en la MISMA transacción. orden_origen_id nunca
--    cambia: la Orden conserva la referencia a la Orden original y a sus
--    Detalles de origen (rma.orden_detalle_origen tiene una FK a ese par).
-- 3. orden_garantia_con_origen: una Orden de Cliente Externo puede tener Orden
--    de origen solo si fue reclasificada (lo garantiza el trigger del punto 2,
--    que rechaza crear una Orden así y cualquier otro cambio de origen).
-- 4. Historial: la acción transversal ACC-REP-089 («Reclasificación de la
--    Orden») es el evento nuevo EV-REP-054.
--
-- Qué no cambia: ninguna fila existente ni ningún permiso (el permiso
-- ORDEN_RECLASIFICAR tiene sus roles predeterminados en el código y
-- rma.permiso guarda solo las excepciones).
--
-- Compatibilidad: el backend anterior no escribe la tabla nueva y nunca cambia
-- el origen, así que sigue igual mientras no haya Órdenes reclasificadas. Una
-- Orden reclasificada la lee y la guarda como Cliente Externo con Orden de
-- origen (su modelo lo admite), pero toma la Orden de origen como señal de
-- garantía: una Orden de Recepción nueva saldría con la leyenda de garantía.
-- Por eso, con alguna fila en rma.reclasificacion_orden, la vuelta atrás es la
-- revisión de contingencia (RMA_RECLASIFICACION=false), nunca el backend
-- anterior: docs/DESPLIEGUE_UAT.md, sección 37. Vuelta atrás del esquema: no
-- se revierte.

-- --- 1. Reclasificaciones --------------------------------------------------

create table if not exists rma.reclasificacion_orden (
  id uuid primary key default gen_random_uuid(),
  codigo text not null unique check (btrim(codigo) <> ''),
  orden_id uuid not null unique references rma.orden (id),
  origen_anterior text not null check (origen_anterior = 'RMA_GARANTIA_REPARACION'),
  origen_nuevo text not null check (origen_nuevo = 'CLIENTE_EXTERNO'),
  usuario_id uuid not null references rma.usuario (id),
  motivo text check (motivo is null or btrim(motivo) <> ''),
  detalles_cancelados jsonb not null default '[]'::jsonb
    check (jsonb_typeof(detalles_cancelados) = 'array'),
  es_garantia boolean not null default false,
  registrada_en timestamptz not null default now(),
  transaccion xid8 not null default pg_current_xact_id()
);

create or replace function rma.reclasificacion_orden_validar()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
declare
  v_origen text;
  v_cerrada timestamptz;
begin
  select o.origen, o.cerrada_en into v_origen, v_cerrada
    from rma.orden o where o.id = new.orden_id;
  if v_origen is distinct from 'RMA_GARANTIA_REPARACION' then
    raise exception 'Solo se reclasifica una Orden de Garantía RMA.'
      using errcode = 'check_violation';
  end if;
  if v_cerrada is not null then
    raise exception 'La Orden está cerrada: no se reclasifica.'
      using errcode = 'restrict_violation';
  end if;
  return new;
end;
$$;

drop trigger if exists reclasificacion_orden_validar on rma.reclasificacion_orden;
create trigger reclasificacion_orden_validar before insert on rma.reclasificacion_orden
  for each row execute function rma.reclasificacion_orden_validar();
-- Sin huérfanas: la reclasificación y el cambio de origen van juntos. Se
-- comprueba al confirmar la transacción (el backend inserta la fila antes de
-- cambiar el origen, que la exige).
create or replace function rma.reclasificacion_orden_sin_huerfanas()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if not exists (
    select 1 from rma.orden o
     where o.id = new.orden_id and o.origen = 'CLIENTE_EXTERNO'
  ) then
    raise exception 'La reclasificación % no cambió el origen de su Orden: se registra junto con el cambio a Cliente Externo (REQ025).', new.codigo
      using errcode = 'check_violation';
  end if;
  return null;
end;
$$;

drop trigger if exists reclasificacion_orden_sin_huerfanas on rma.reclasificacion_orden;
create constraint trigger reclasificacion_orden_sin_huerfanas
  after insert on rma.reclasificacion_orden
  deferrable initially deferred
  for each row execute function rma.reclasificacion_orden_sin_huerfanas();

comment on function rma.reclasificacion_orden_sin_huerfanas() is
  'REQ025: al confirmar la transacción, la Orden de cada reclasificación nueva quedó como Cliente Externo; si no, la transacción se revierte.';

drop trigger if exists reclasificacion_orden_inmutable on rma.reclasificacion_orden;
create trigger reclasificacion_orden_inmutable before update or delete on rma.reclasificacion_orden
  for each row execute function rma.impedir_modificacion();

comment on table rma.reclasificacion_orden is
  'Reclasificaciones de una Orden de Garantía RMA como Cliente Externo (REQ025, DEC-AJ-101): misma Orden, después de la revisión técnica y antes de ejecutar trabajos. Como mucho una por Orden. Append-only.';
comment on column rma.reclasificacion_orden.id is 'Identificador interno de la reclasificación.';
comment on column rma.reclasificacion_orden.codigo is 'Identificador público de la reclasificación (REC-...).';
comment on column rma.reclasificacion_orden.orden_id is 'Orden reclasificada (referencia a orden). Conserva su código y su Orden de origen.';
comment on column rma.reclasificacion_orden.origen_anterior is 'Origen antes de reclasificar: RMA_GARANTIA_REPARACION.';
comment on column rma.reclasificacion_orden.origen_nuevo is 'Origen después de reclasificar: CLIENTE_EXTERNO.';
comment on column rma.reclasificacion_orden.usuario_id is 'Usuario que reclasificó (referencia a usuario).';
comment on column rma.reclasificacion_orden.motivo is 'Motivo escrito por el usuario; vacío si no escribió ninguno (es opcional).';
comment on column rma.reclasificacion_orden.detalles_cancelados is 'Códigos de los trabajos de garantía pendientes que se cancelaron al reclasificar (con el servicio de cancelación de siempre).';
comment on column rma.reclasificacion_orden.es_garantia is 'Si la Orden quedó marcada «Es una garantía» (REQ024) después de reclasificar. Hoy siempre false: reclasificar la desmarca (D4 del PO, 29/12/2026); el valor anterior queda en el historial.';
comment on column rma.reclasificacion_orden.registrada_en is 'Fecha y hora de la reclasificación.';
comment on column rma.reclasificacion_orden.transaccion is 'Transacción que la registró (pg_current_xact_id()); con ella rma.orden_origen_validar admite el cambio de origen solo en esa transacción.';

do $$
declare
  v_rol text;
begin
  foreach v_rol in array array['anon', 'authenticated', 'service_role'] loop
    if exists (select 1 from pg_roles where rolname = v_rol) then
      execute format('revoke all on rma.reclasificacion_orden from %I', v_rol);
    end if;
  end loop;
end;
$$;
grant select, insert on rma.reclasificacion_orden to rma_backend;

-- --- 2 y 3. Origen de la Orden ---------------------------------------------

alter table rma.orden drop constraint if exists orden_garantia_con_origen;
alter table rma.orden add constraint orden_garantia_con_origen check (
  (origen = 'RMA_GARANTIA_REPARACION' and orden_origen_id is not null)
  or (origen = 'RT_INTERNO' and orden_origen_id is null)
  or origen = 'CLIENTE_EXTERNO'
);

create or replace function rma.orden_origen_validar()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if tg_op = 'INSERT' then
    if new.origen = 'CLIENTE_EXTERNO' and new.orden_origen_id is not null then
      raise exception 'Una Orden de Cliente Externo no nace con Orden de origen: solo la tiene si se reclasificó una Garantía RMA.'
        using errcode = 'check_violation';
    end if;
    return new;
  end if;
  if new.orden_origen_id is distinct from old.orden_origen_id then
    raise exception 'La Orden de origen de la Orden % no cambia.', old.codigo
      using errcode = 'restrict_violation';
  end if;
  if new.origen is distinct from old.origen then
    if not (old.origen = 'RMA_GARANTIA_REPARACION' and new.origen = 'CLIENTE_EXTERNO')
       or old.cerrada_en is not null
       or not exists (
         select 1 from rma.reclasificacion_orden r
          where r.orden_id = old.id and r.transaccion = pg_current_xact_id()
       ) then
      raise exception 'El origen de la Orden % solo cambia al reclasificar una Garantía RMA como Cliente Externo (REQ025).', old.codigo
        using errcode = 'restrict_violation';
    end if;
  end if;
  return new;
end;
$$;

drop trigger if exists orden_origen_validar on rma.orden;
create trigger orden_origen_validar before insert or update of origen, orden_origen_id on rma.orden
  for each row execute function rma.orden_origen_validar();

comment on function rma.orden_origen_validar() is
  'REQ025: el origen de una Orden solo cambia de Garantía RMA a Cliente Externo, abierta y con una reclasificación de la misma transacción; la Orden de origen nunca cambia y ninguna Orden de Cliente Externo nace con Orden de origen.';

-- --- 4. Historial ----------------------------------------------------------

insert into rma.tipo_evento (codigo, nombre, entidad, es_negocio, visible_historial_actual)
values ('EV-REP-054', 'Reclasificación de una Orden de Garantía RMA como Cliente Externo', 'orden', true, true)
on conflict (codigo) do nothing;

insert into rma.equivalencia_historial (tipo_referencia, referencia_id, accion, tipo_evento_id)
select v.tipo_referencia, v.referencia_id, v.accion, t.id
from (values
  ('FUNCTIONAL_ACTION', 'ACC-REP-089', null, 'EV-REP-054')
) as v (tipo_referencia, referencia_id, accion, codigo)
join rma.tipo_evento t on t.codigo = v.codigo
on conflict do nothing;

-- Las funciones trigger, como en acceso (1100) y en las copias de orígenes
-- externos: sin ejecución para PUBLIC ni para los roles de la API de
-- Supabase. Los triggers se siguen disparando (el privilegio se verifica
-- al crear el trigger, no al dispararlo).
revoke all on function rma.reclasificacion_orden_validar() from public;
revoke all on function rma.reclasificacion_orden_sin_huerfanas() from public;
revoke all on function rma.orden_origen_validar() from public;
do $$
declare
  v_rol text;
begin
  foreach v_rol in array array['anon', 'authenticated', 'service_role'] loop
    if exists (select 1 from pg_roles where rolname = v_rol) then
      execute format('revoke all on function rma.reclasificacion_orden_validar() from %I', v_rol);
      execute format('revoke all on function rma.reclasificacion_orden_sin_huerfanas() from %I', v_rol);
      execute format('revoke all on function rma.orden_origen_validar() from %I', v_rol);
    end if;
  end loop;
end;
$$;
