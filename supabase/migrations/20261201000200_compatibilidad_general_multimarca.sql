-- Rosario Tecno RMA — DEC-AJ-47 (ABI-55): compatibilidad general de una
-- combinación Multimarca con cualquier modelo no Apple.
--
-- Aditiva e idempotente. Una columna nullable en `tipo_reparacion`; ninguna
-- fila existente cambia (todas quedan sin compatibilidad general).
--
-- Representación: la regla vive en la combinación Tipo + Variante (TR), no
-- en la Variante ni en filas de `compatibilidad_reparacion`:
--
--   * `compatibilidad_general = 'MARCAS_NO_APPLE'`: la combinación se ofrece
--     para cualquier equipo de marca conocida que no sea Apple, con modelo
--     técnico o sin él. Nunca para Apple ni para un equipo sin marca. No
--     genera una fila por modelo.
--   * Solo en una combinación de Variante Multimarca (alcance OTRAS_MARCAS):
--     lo valida el trigger `tipo_reparacion_compatibilidad_general`.
--   * La fija la carga del catálogo, según `tipos_reparacion.json`: hoy solo
--     Diagnóstico · Multimarca (CR-016) y Limpieza y mantenimiento ·
--     Multimarca (CR-017). Batería, módulo, placa de carga y el resto siguen
--     con compatibilidades por modelo.
--
-- La regla se evalúa igual en el backend (`services/compatibilidad.py`) y
-- en el frontend (`ordenes-reparacion/compatibilidad.ts`).

alter table rma.tipo_reparacion
  add column if not exists compatibilidad_general text;

alter table rma.tipo_reparacion drop constraint if exists tipo_reparacion_compatibilidad_general_valor;
alter table rma.tipo_reparacion add constraint tipo_reparacion_compatibilidad_general_valor
  check (compatibilidad_general is null or compatibilidad_general = 'MARCAS_NO_APPLE');

comment on column rma.tipo_reparacion.compatibilidad_general is
  'DEC-AJ-47: MARCAS_NO_APPLE = la combinación Multimarca se ofrece para cualquier equipo de marca conocida no Apple, sin filas por modelo. NULL: solo sus compatibilidades por modelo.';

create or replace function rma.validar_compatibilidad_general()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if new.compatibilidad_general is null then
    return new;
  end if;
  if new.variante_reparacion_id is null or not exists (
    select 1 from rma.variante_reparacion v
     where v.id = new.variante_reparacion_id and v.alcance_marca = 'OTRAS_MARCAS'
  ) then
    raise exception 'La compatibilidad general (%) es solo de una combinación Multimarca: % no lo es.',
      new.compatibilidad_general, new.codigo
      using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

comment on function rma.validar_compatibilidad_general() is
  'DEC-AJ-47: la compatibilidad general solo en una combinación de Variante con alcance OTRAS_MARCAS (Multimarca).';

revoke all on function rma.validar_compatibilidad_general() from public;

drop trigger if exists tipo_reparacion_compatibilidad_general on rma.tipo_reparacion;
create trigger tipo_reparacion_compatibilidad_general
  before insert or update on rma.tipo_reparacion
  for each row execute function rma.validar_compatibilidad_general();
