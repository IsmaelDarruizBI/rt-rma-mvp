-- Rosario Tecno RMA — Edición administrativa de Órdenes entregadas, núcleo
-- (REQ023, P-51, DEC-AJ-99; autorización del PO del 20/12/2026). M1 de 3.
--
-- Qué agrega:
--
-- 1. rma.edicion_administrativa: una fila por edición guardada (el override).
--    Quién, con qué rol, cuándo, el motivo (opcional, 16.3), la huella de la
--    Orden antes y después y el detalle agrupado de los cambios en JSONB
--    (16.12). Append-only.
-- 2. rma.override_vigente(orden): verdadero solo si en ESTA transacción el
--    backend registró una edición de ESA Orden. La fila guarda el
--    identificador de la transacción que la insertó (transaccion, por omisión
--    pg_current_xact_id(), el de la transacción de primer nivel aunque se
--    inserte en un savepoint) y la función lo compara con el de la
--    transacción en curso. El override vale para una Orden y una
--    transacción; termina con ella.
-- 3. Los guardas de Orden cerrada lo consultan:
--    - rma.exigir_orden_abierta(): con el override, admite registros nuevos
--      solo en las tablas de la lista blanca de la edición (notas, check-in,
--      Detalles, pagos, devoluciones de dinero, ajustes comerciales y sus
--      recálculos, ajustes de garantía). Fotos (16.9), tomas, ejecuciones y
--      overrides de recursos siguen rechazándose: la edición no inventa
--      trabajo técnico.
--    - rma.orden_cerrada_no_cambia(): con el override, admite cambios en la
--      Orden salvo en codigo, origen, estado_workflow, posicion_proceso,
--      cerrada_en, creada_en y orden_origen_id. La Orden sigue entregada (D2).
--    - rma.descuento_validar(): con el override, la reversión de un ajuste
--      comercial de una Orden cerrada.
-- 4. Historial: la acción transversal ACC-REP-088 («Edición administrativa»)
--    es el evento nuevo EV-REP-053.
--
-- Qué no cambia: ninguna fila existente, ningún permiso (el permiso
-- ORDEN_ENTREGADA_EDITAR tiene sus roles predeterminados en el código y
-- rma.permiso guarda solo las excepciones), ninguna Orden. Sin una fila en
-- rma.edicion_administrativa registrada en la transacción, todos los guardas
-- se comportan exactamente como antes.
--
-- Compatibilidad: el backend anterior no escribe ni lee la tabla nueva y nunca
-- registra una edición, así que sigue igual sobre este esquema. Las funciones
-- reemplazadas conservan su comportamiento sin override.
--
-- Vuelta atrás: no se revierte. Desactivar la edición es funcional (la
-- revisión de contingencia del backend con RMA_EDICION_ADMINISTRATIVA=false):
-- ver docs/DESPLIEGUE_UAT.md, sección 36.

-- --- 1. Ediciones ----------------------------------------------------------

create table if not exists rma.edicion_administrativa (
  id uuid primary key default gen_random_uuid(),
  codigo text not null unique check (btrim(codigo) <> ''),
  orden_id uuid not null references rma.orden (id),
  usuario_id uuid not null references rma.usuario (id),
  rol text,
  motivo text check (motivo is null or btrim(motivo) <> ''),
  version_anterior text not null check (btrim(version_anterior) <> ''),
  version_nueva text,
  cambios jsonb not null default '[]'::jsonb check (jsonb_typeof(cambios) = 'array'),
  referencias jsonb not null default '[]'::jsonb check (jsonb_typeof(referencias) = 'array'),
  registrada_en timestamptz not null default now(),
  transaccion xid8 not null default pg_current_xact_id(),
  posicion integer not null check (posicion >= 1),
  unique (id, orden_id)
);
create unique index if not exists edicion_administrativa_posicion
  on rma.edicion_administrativa (orden_id, posicion);

drop trigger if exists edicion_administrativa_inmutable on rma.edicion_administrativa;
create trigger edicion_administrativa_inmutable before update or delete on rma.edicion_administrativa
  for each row execute function rma.impedir_modificacion();

comment on table rma.edicion_administrativa is
  'Ediciones administrativas de Órdenes entregadas (REQ023, DEC-AJ-99): cada fila agrupa las correcciones guardadas juntas. Append-only. Los registros que generó cada corrección (pagos, movimientos, versiones) quedan además en sus propias tablas.';
comment on column rma.edicion_administrativa.id is 'Identificador interno de la edición.';
comment on column rma.edicion_administrativa.codigo is 'Identificador público de la edición (EDA-...).';
comment on column rma.edicion_administrativa.orden_id is 'Orden editada (referencia a orden). El override solo vale para esta Orden.';
comment on column rma.edicion_administrativa.usuario_id is 'Usuario que guardó la edición (referencia a usuario).';
comment on column rma.edicion_administrativa.rol is 'Rol con el que el permiso ORDEN_ENTREGADA_EDITAR habilitó la edición.';
comment on column rma.edicion_administrativa.motivo is 'Motivo escrito por el usuario; vacío si no escribió ninguno (16.3: es opcional y los servicios reciben una referencia automática a la edición).';
comment on column rma.edicion_administrativa.version_anterior is 'Huella de la Orden que vio el usuario (control de concurrencia).';
comment on column rma.edicion_administrativa.version_nueva is 'Reservada: hoy siempre vacía (la huella de la Orden después de la edición incluiría a la propia edición).';
comment on column rma.edicion_administrativa.cambios is 'Detalle agrupado (16.12): lista de {operacion, entidad, entidad_id, campo, anterior, nuevo}.';
comment on column rma.edicion_administrativa.referencias is 'Identificadores de los registros nuevos que generó la edición (pagos, devoluciones, ajustes, movimientos, Detalles, correcciones de la entrega).';
comment on column rma.edicion_administrativa.registrada_en is 'Fecha y hora de la edición (la del comando que la guardó).';
comment on column rma.edicion_administrativa.transaccion is 'Transacción que registró la edición (pg_current_xact_id()); con ella rma.override_vigente acota el override a esa transacción.';
comment on column rma.edicion_administrativa.posicion is 'Orden entre las ediciones de la Orden (1, 2, ...).';

do $$
declare
  v_rol text;
begin
  foreach v_rol in array array['anon', 'authenticated', 'service_role'] loop
    if exists (select 1 from pg_roles where rolname = v_rol) then
      execute format('revoke all on rma.edicion_administrativa from %I', v_rol);
    end if;
  end loop;
end;
$$;
grant select, insert on rma.edicion_administrativa to rma_backend;

-- --- 2. Override vigente ---------------------------------------------------

create or replace function rma.override_vigente(p_orden_id uuid)
returns boolean
language sql
stable
set search_path = rma, pg_temp
as $$
  -- Registrada en ESTA transacción: el identificador de la transacción que
  -- insertó la fila es el de la transacción en curso.
  select exists (
    select 1 from rma.edicion_administrativa e
     where e.orden_id = p_orden_id
       and e.transaccion = pg_current_xact_id()
  );
$$;

comment on function rma.override_vigente(uuid) is
  'REQ023: verdadero solo si la transacción en curso registró una edición administrativa de esa Orden. Sin eso, falso: los guardas de Orden cerrada siguen igual.';

grant execute on function rma.override_vigente(uuid) to rma_backend;

-- --- 3. Guardas de Orden cerrada -------------------------------------------

create or replace function rma.exigir_orden_abierta()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
declare
  v_cerrada timestamptz;
begin
  -- FOR SHARE: un cierre concurrente espera a este registro, o este ve el cierre confirmado.
  select cerrada_en into v_cerrada from rma.orden where id = new.orden_id for share;
  if v_cerrada is not null then
    -- REQ023: la edición administrativa de esa Orden, solo en la lista blanca.
    if tg_table_name in (
         'recepcion_nota', 'checkin', 'detalle', 'pago', 'devolucion_dinero',
         'descuento', 'descuento_recalculo', 'ajuste_garantia_orden')
       and rma.override_vigente(new.orden_id) then
      return new;
    end if;
    raise exception 'La Orden está cerrada: no admite registros nuevos en %.', tg_table_name
      using errcode = 'restrict_violation';
  end if;
  return new;
end;
$$;

comment on function rma.exigir_orden_abierta() is
  'Rechaza registros nuevos sobre una Orden cerrada, salvo los de la lista blanca dentro de una edición administrativa vigente de esa Orden (REQ023). El cierre de la Orden debe ser la última actualización de la transacción que la cierra.';

create or replace function rma.orden_cerrada_no_cambia()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if tg_op = 'DELETE' then
    raise exception 'Las Órdenes no se borran.' using errcode = 'restrict_violation';
  end if;
  -- En una Orden cerrada solo avanza el contador de eventos: los eventos del
  -- propio cierre se registran después de la actualización que la cierra.
  if old.cerrada_en is not null
     and (to_jsonb(new) - 'ultima_secuencia_evento' - 'modificado_en')
         is distinct from (to_jsonb(old) - 'ultima_secuencia_evento' - 'modificado_en') then
    -- REQ023: en la edición administrativa cambian los datos, nunca la
    -- identidad, el estado, el proceso ni el cierre (D2).
    if not rma.override_vigente(old.id)
       or row(new.codigo, new.origen, new.estado_workflow, new.posicion_proceso,
              new.cerrada_en, new.creada_en, new.orden_origen_id)
          is distinct from
          row(old.codigo, old.origen, old.estado_workflow, old.posicion_proceso,
              old.cerrada_en, old.creada_en, old.orden_origen_id) then
      raise exception 'La Orden % está cerrada y no admite cambios (E1).', old.codigo
        using errcode = 'restrict_violation';
    end if;
  end if;
  new.modificado_en := now();
  return new;
end;
$$;

comment on function rma.orden_cerrada_no_cambia() is
  'Impide modificar o borrar una Orden cerrada (entregada o en EVT-REP-999), salvo el contador de secuencia de eventos y, en una edición administrativa vigente (REQ023), sus datos: nunca codigo, origen, estado, posición, cierre, alta ni Orden de origen.';

create or replace function rma.descuento_validar()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
declare
  v_cerrada timestamptz;
begin
  if tg_op = 'DELETE' then
    raise exception 'Un ajuste comercial nunca se borra: se revierte.' using errcode = 'restrict_violation';
  end if;
  if old.revertido_en is not null
     or new.revertido_en is null
     or row(new.orden_id, new.tipo, new.valor, new.motivo, new.usuario_id, new.registrado_en,
            new.posicion, new.clase, new.detalle_id, new.codigo, new.precio_original,
            new.importe_aplicado, new.precio_final, new.corrige_a)
        is distinct from
        row(old.orden_id, old.tipo, old.valor, old.motivo, old.usuario_id, old.registrado_en,
            old.posicion, old.clase, old.detalle_id, old.codigo, old.precio_original,
            old.importe_aplicado, old.precio_final, old.corrige_a) then
    raise exception 'Un ajuste comercial solo admite registrar su reversión, una única vez.'
      using errcode = 'restrict_violation';
  end if;
  select cerrada_en into v_cerrada from rma.orden where id = new.orden_id for share;
  if v_cerrada is not null and not rma.override_vigente(new.orden_id) then
    raise exception 'La Orden está cerrada: el ajuste comercial ya no se revierte.'
      using errcode = 'restrict_violation';
  end if;
  return new;
end;
$$;

comment on function rma.descuento_validar() is
  'Impide borrar un ajuste comercial y solo permite completar su reversión una única vez, con la Orden abierta (DEC-AJ-10) o en una edición administrativa vigente (REQ023).';

-- --- 4. Historial ----------------------------------------------------------

insert into rma.tipo_evento (codigo, nombre, entidad, es_negocio, visible_historial_actual)
values ('EV-REP-053', 'Edición administrativa de una Orden entregada', 'orden', true, true)
on conflict (codigo) do nothing;

insert into rma.equivalencia_historial (tipo_referencia, referencia_id, accion, tipo_evento_id)
select v.tipo_referencia, v.referencia_id, v.accion, t.id
from (values
  ('FUNCTIONAL_ACTION', 'ACC-REP-088', null, 'EV-REP-053')
) as v (tipo_referencia, referencia_id, accion, codigo)
join rma.tipo_evento t on t.codigo = v.codigo
on conflict do nothing;
