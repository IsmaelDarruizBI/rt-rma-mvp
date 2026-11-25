-- Rosario Tecno RMA — Orden de Reparación creada desde un Equipo RT
-- (iteración 3 de ajustes funcionales, VAL-09, DEC-AJ-20; adelanta el vínculo
-- de la etapa 2 de Reparación RT, DEC-RT-02, solo para «+ Crear Orden de
-- Reparación» desde el producto).
--
-- Aditiva e idempotente. `rma.orden.producto_rt_id` es el Producto de Gestión
-- RT desde el que se creó la Orden (RT_INTERNO). Es un vínculo explícito y
-- verificable, distinto de las coincidencias sugeridas, que siguen sin serlo
-- (DEC-RT-03 y 04): no se deduce del IMEI ni de la referencia.
--
--   * Se fija al crear la Orden y no cambia (trigger).
--   * Un producto tiene a lo sumo UNA Orden activa vinculada: ni cerrada ni
--     CANCELADA (DEC-RT-02). Una cancelada o cerrada no impide crear otra.
--   * La referencia a `rma.producto_rt` no la escribe: la copia sigue siendo
--     de solo lectura y RMA nunca escribe en Gestión RT (DEC-RT-01).
--
-- No cambia datos existentes: las Órdenes anteriores quedan sin vínculo.

alter table rma.orden
  add column if not exists producto_rt_id text
    references rma.producto_rt (producto_id);

comment on column rma.orden.producto_rt_id is
  'Producto de Gestión RT desde el que se creó la Orden («+ Crear Orden de Reparación» en Equipos RT, VAL-09). Vínculo explícito: no se deduce de coincidencias. Fijo desde el alta.';

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'orden_producto_rt_solo_rt_interno'
      and conrelid = 'rma.orden'::regclass
  ) then
    alter table rma.orden
      add constraint orden_producto_rt_solo_rt_interno check (
        producto_rt_id is null or origen = 'RT_INTERNO'
      );
  end if;
end
$$;

create unique index if not exists orden_producto_rt_activa
  on rma.orden (producto_rt_id)
  where producto_rt_id is not null
    and cerrada_en is null
    and estado_workflow <> 'CANCELADA';

comment on index rma.orden_producto_rt_activa is
  'VAL-09 (DEC-RT-02): a lo sumo una Orden activa (ni cerrada ni cancelada) por Producto RT.';

create index if not exists orden_producto_rt
  on rma.orden (producto_rt_id)
  where producto_rt_id is not null;

comment on index rma.orden_producto_rt is
  'Órdenes vinculadas a cada Producto RT, para el listado de Equipos RT.';

create or replace function rma.orden_producto_rt_fijo()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if new.producto_rt_id is distinct from old.producto_rt_id then
    raise exception 'El Producto RT de la Orden % no cambia: se fija al crearla.', old.codigo
      using errcode = 'check_violation';
  end if;
  return new;
end
$$;

comment on function rma.orden_producto_rt_fijo() is
  'Impide cambiar el Producto RT vinculado a una Orden (VAL-09).';

revoke all on function rma.orden_producto_rt_fijo() from public;

drop trigger if exists orden_producto_rt_fijo on rma.orden;
create trigger orden_producto_rt_fijo
  before update of producto_rt_id on rma.orden
  for each row execute function rma.orden_producto_rt_fijo();
