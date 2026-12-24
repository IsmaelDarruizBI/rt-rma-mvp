-- Rosario Tecno RMA — Corrección de la entrega y fecha efectiva (REQ023,
-- P-51, DEC-AJ-99, decisión 16.7). M2 de 3.
--
-- rma.salida es inmutable y es el registro original de la entrega. Una
-- corrección (D-01, D-02) no la reescribe: queda en rma.correccion_entrega,
-- con la fecha efectiva de la entrega (cuando se entregó realmente), los datos
-- corregidos de quien retiró y el momento de la corrección. Rige la última.
--
-- 16.7: los indicadores operativos de entrega y los tiempos de resolución usan
-- la fecha efectiva (coalesce con rma.orden.cerrada_en, que no cambia). Una
-- corrección no es una entrega ni un cierre nuevo.
--
-- Aditiva: una tabla nueva, sin tocar filas existentes. Solo se inserta dentro
-- de una edición administrativa vigente de la Orden (M1): la fila exige la
-- edición de la misma Orden y el override de la transacción.
--
-- Compatibilidad: el backend anterior no la lee; ve la entrega registrada y el
-- cierre original. Vuelta atrás: no se revierte (ver docs/DESPLIEGUE_UAT.md,
-- sección 36).

create table if not exists rma.correccion_entrega (
  id uuid primary key default gen_random_uuid(),
  codigo text not null unique check (btrim(codigo) <> ''),
  orden_id uuid not null references rma.orden (id),
  edicion_id uuid not null,
  fecha_efectiva timestamptz,
  recibido_por text check (recibido_por is null or btrim(recibido_por) <> ''),
  identificacion_receptor text check (identificacion_receptor is null or btrim(identificacion_receptor) <> ''),
  telefono_receptor text check (telefono_receptor is null or btrim(telefono_receptor) <> ''),
  retira_otra_persona boolean,
  observaciones text check (observaciones is null or btrim(observaciones) <> ''),
  motivo text check (motivo is null or btrim(motivo) <> ''),
  usuario_id uuid not null references rma.usuario (id),
  registrada_en timestamptz not null default now(),
  posicion integer not null check (posicion >= 1),
  constraint correccion_entrega_edicion foreign key (edicion_id, orden_id)
    references rma.edicion_administrativa (id, orden_id),
  constraint correccion_entrega_no_vacia check (
    fecha_efectiva is not null or recibido_por is not null
    or identificacion_receptor is not null or telefono_receptor is not null
    or retira_otra_persona is not null or observaciones is not null
  ),
  constraint correccion_entrega_fecha_no_futura check (
    -- Tolerancia: el reloj del backend puede ir apenas detrás del de la base.
    fecha_efectiva is null or fecha_efectiva <= registrada_en + interval '5 minutes'
  )
);
create unique index if not exists correccion_entrega_posicion
  on rma.correccion_entrega (orden_id, posicion);
create index if not exists correccion_entrega_vigente
  on rma.correccion_entrega (orden_id, registrada_en desc)
  where fecha_efectiva is not null;

create or replace function rma.correccion_entrega_validar()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if not rma.override_vigente(new.orden_id) then
    raise exception 'La entrega solo se corrige dentro de una edición administrativa de la Orden.'
      using errcode = 'restrict_violation';
  end if;
  if not exists (select 1 from rma.salida s where s.orden_id = new.orden_id) then
    raise exception 'La Orden no tiene una entrega registrada que corregir.'
      using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

drop trigger if exists correccion_entrega_validar on rma.correccion_entrega;
create trigger correccion_entrega_validar before insert on rma.correccion_entrega
  for each row execute function rma.correccion_entrega_validar();
drop trigger if exists correccion_entrega_inmutable on rma.correccion_entrega;
create trigger correccion_entrega_inmutable before update or delete on rma.correccion_entrega
  for each row execute function rma.impedir_modificacion();

comment on table rma.correccion_entrega is
  'Correcciones de la entrega de una Orden entregada (REQ023, 16.7): fecha efectiva y datos de quien retiró. rma.salida conserva el registro original. Rige la última. Append-only.';
comment on column rma.correccion_entrega.id is 'Identificador interno de la corrección.';
comment on column rma.correccion_entrega.codigo is 'Identificador público de la corrección (CEN-...).';
comment on column rma.correccion_entrega.orden_id is 'Orden corregida (referencia a orden).';
comment on column rma.correccion_entrega.edicion_id is 'Edición administrativa que la registró (referencia a edicion_administrativa de la misma Orden).';
comment on column rma.correccion_entrega.fecha_efectiva is 'Cuándo se entregó realmente el equipo; vacío si la corrección no cambia la fecha. La usan la garantía y los indicadores.';
comment on column rma.correccion_entrega.recibido_por is 'Nombre corregido de quien retiró; vacío: sin cambio.';
comment on column rma.correccion_entrega.identificacion_receptor is 'Identificación corregida de quien retiró; vacío: sin cambio.';
comment on column rma.correccion_entrega.telefono_receptor is 'Teléfono corregido de quien retiró; vacío: sin cambio.';
comment on column rma.correccion_entrega.retira_otra_persona is 'Si retiró otra persona, corregido; vacío: sin cambio.';
comment on column rma.correccion_entrega.observaciones is 'Observaciones corregidas de la entrega; vacío: sin cambio.';
comment on column rma.correccion_entrega.motivo is 'Motivo escrito de la corrección, si lo hay.';
comment on column rma.correccion_entrega.usuario_id is 'Usuario que corrigió (referencia a usuario).';
comment on column rma.correccion_entrega.registrada_en is 'Fecha y hora de la corrección.';
comment on column rma.correccion_entrega.posicion is 'Orden entre las correcciones de la Orden (1, 2, ...).';

do $$
declare
  v_rol text;
begin
  foreach v_rol in array array['anon', 'authenticated', 'service_role'] loop
    if exists (select 1 from pg_roles where rolname = v_rol) then
      execute format('revoke all on rma.correccion_entrega from %I', v_rol);
    end if;
  end loop;
end;
$$;
grant select, insert on rma.correccion_entrega to rma_backend;
