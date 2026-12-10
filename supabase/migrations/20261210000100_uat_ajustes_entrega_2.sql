-- Rosario Tecno RMA — Ajustes del UAT, entrega 2 (REQ002 y REQ006).
--
-- Aditiva e idempotente. No borra ni modifica datos existentes.
--
-- 1. REQ002 (DEC-AJ-85): PIN o clave de desbloqueo del equipo, cifrado por el
--    backend (AES-GCM; la clave no está en la base). Una fila por Orden; se
--    borra al entregar o devolver el equipo. El historial de la Orden registra
--    quién lo cargó, modificó o eliminó, sin el valor (ACC-REP-023, que ya
--    tiene su equivalencia).
-- 2. REQ006 (DEC-AJ-86): piezas fuera de la parametrización. Un repuesto
--    agregado a un trabajo sin requisito del Tipo («adicional») y la marca de
--    una pieza elegida fuera de la compatibilidad del modelo, con motivo. Las
--    elecciones existentes no cambian: todas tienen requisito y quedan sin la
--    marca.

-- ---------------------------------------------------------------------------
-- 1. PIN de desbloqueo
-- ---------------------------------------------------------------------------
create table if not exists rma.orden_pin_desbloqueo (
  orden_id uuid primary key references rma.orden (id),
  cifrado text not null check (cifrado ~ '^v1:[A-Za-z0-9+/=]+$'),
  actualizado_por uuid not null references rma.usuario (id),
  actualizado_en timestamptz not null
);

comment on table rma.orden_pin_desbloqueo is
  'PIN o clave de desbloqueo del equipo de una Orden (REQ002, DEC-AJ-85), cifrado por el backend con AES-GCM (la clave no está en la base). Se borra al entregar o devolver el equipo, o si el equipo no se recibió. No aparece en documentos, reportes ni historial.';
comment on column rma.orden_pin_desbloqueo.orden_id is 'Orden del equipo (referencia a orden).';
comment on column rma.orden_pin_desbloqueo.cifrado is 'PIN cifrado (versión, nonce y texto cifrado en base64), atado a su Orden.';
comment on column rma.orden_pin_desbloqueo.actualizado_por is 'Quién lo cargó o modificó por última vez (referencia a usuario).';
comment on column rma.orden_pin_desbloqueo.actualizado_en is 'Cuándo se cargó o modificó por última vez.';

grant select, insert, delete on rma.orden_pin_desbloqueo to rma_backend;
grant update (cifrado, actualizado_por, actualizado_en) on rma.orden_pin_desbloqueo to rma_backend;

-- ---------------------------------------------------------------------------
-- 2. Piezas fuera de la parametrización
-- ---------------------------------------------------------------------------
alter table rma.detalle_pieza add column if not exists adicional text;
alter table rma.detalle_pieza add column if not exists fuera_de_compatibilidad boolean not null default false;
alter table rma.detalle_pieza alter column requisito_id drop not null;
-- Un repuesto adicional puede no tener categoría; la pieza de un requisito
-- siempre la tiene (la del requisito).
alter table rma.detalle_pieza alter column categoria_id drop not null;
alter table rma.detalle_pieza drop constraint if exists detalle_pieza_categoria;
alter table rma.detalle_pieza add constraint detalle_pieza_categoria check (
  categoria_id is not null or adicional is not null
);

alter table rma.detalle_pieza drop constraint if exists detalle_pieza_adicional_texto;
alter table rma.detalle_pieza add constraint detalle_pieza_adicional_texto check (
  adicional is null or btrim(adicional) <> ''
);
-- Cada elección es de un requisito del Tipo o un repuesto adicional.
alter table rma.detalle_pieza drop constraint if exists detalle_pieza_requisito_o_adicional;
alter table rma.detalle_pieza add constraint detalle_pieza_requisito_o_adicional check (
  (requisito_id is null) <> (adicional is null)
);
-- Fuera de la compatibilidad del modelo: con pieza y con motivo.
alter table rma.detalle_pieza drop constraint if exists detalle_pieza_fuera_de_compatibilidad;
alter table rma.detalle_pieza add constraint detalle_pieza_fuera_de_compatibilidad check (
  not fuera_de_compatibilidad or (motivo is not null and insumo_id is not null)
);
alter table rma.detalle_pieza drop constraint if exists detalle_pieza_causa_check;
alter table rma.detalle_pieza add constraint detalle_pieza_causa_check check (causa in (
  'AUTOMATICA', 'ELECCION', 'SUSTITUCION', 'CAMBIO_MODELO', 'REDEFINICION',
  'RECLASIFICACION', 'ADICIONAL', 'QUITADA'
));
alter table rma.detalle_pieza drop constraint if exists detalle_pieza_anulacion;
alter table rma.detalle_pieza add constraint detalle_pieza_anulacion check (
  insumo_id is not null
  or causa in ('CAMBIO_MODELO', 'REDEFINICION', 'RECLASIFICACION', 'QUITADA')
);
-- Un adicional nace con su pieza; quitarlo reemplaza al registro vigente.
alter table rma.detalle_pieza drop constraint if exists detalle_pieza_adicional_causa;
alter table rma.detalle_pieza add constraint detalle_pieza_adicional_causa check (
  (adicional is null and causa not in ('ADICIONAL', 'QUITADA'))
  or (adicional is not null and (
    (causa = 'ADICIONAL' and reemplaza_a is null and insumo_id is not null)
    or (causa = 'QUITADA' and reemplaza_a is not null and insumo_id is null)
    or causa in ('REDEFINICION', 'RECLASIFICACION')
  ))
);

create index if not exists detalle_pieza_adicional on rma.detalle_pieza (detalle_id, adicional)
  where adicional is not null;

create or replace function rma.validar_detalle_pieza()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
declare
  v_ultimo uuid;
  v_categoria uuid;
begin
  if new.requisito_id is not null then
    -- La copia de la categoría es la del requisito.
    select categoria_id into v_categoria from rma.tipo_reparacion_requisito where id = new.requisito_id;
    if v_categoria is distinct from new.categoria_id then
      raise exception 'La categoría de la pieza elegida no es la del requisito.'
        using errcode = 'check_violation';
    end if;
    -- Cadena lineal por requisito: cada registro reemplaza al último del
    -- mismo requisito en el Detalle (el primero no reemplaza a ninguno).
    select id into v_ultimo
      from rma.detalle_pieza
     where detalle_id = new.detalle_id and requisito_id = new.requisito_id
     order by posicion desc
     limit 1;
  else
    -- DEC-AJ-86: la cadena de un repuesto adicional es la de su clave.
    select id into v_ultimo
      from rma.detalle_pieza
     where detalle_id = new.detalle_id and adicional = new.adicional
     order by posicion desc
     limit 1;
  end if;
  if new.reemplaza_a is distinct from v_ultimo then
    raise exception 'La elección de pieza % tiene que reemplazar a la última del mismo requisito.', new.codigo
      using errcode = 'check_violation';
  end if;
  -- Solo se elige una pieza vigente.
  if new.insumo_id is not null and not exists (
    select 1 from rma.insumo where id = new.insumo_id and activo
  ) then
    raise exception 'El insumo elegido está dado de baja: no se elige como pieza.'
      using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

comment on function rma.validar_detalle_pieza() is
  'Una pieza elegida (DEC-AJ-14) copia la categoría de su requisito, reemplaza a la última elección del mismo requisito en el Detalle (cadena lineal) y, si tiene pieza, es un insumo vigente. Un repuesto adicional (DEC-AJ-86) no tiene requisito: su cadena es la de su clave.';

comment on column rma.detalle_pieza.requisito_id is 'Requisito del Tipo al que corresponde la elección; vacío en un repuesto adicional (DEC-AJ-86).';
comment on column rma.detalle_pieza.adicional is 'DEC-AJ-86: clave del repuesto agregado al trabajo fuera de la parametrización del Tipo (la del primer registro de su cadena); vacío en la pieza de un requisito.';
comment on column rma.detalle_pieza.fuera_de_compatibilidad is 'DEC-AJ-86: la pieza no figura como compatible con el modelo del equipo y se eligió igual, con motivo.';
comment on column rma.detalle_pieza.causa is 'AUTOMATICA (una sola pieza compatible y activa), ELECCION (primera elección de una persona), SUSTITUCION (cambio con motivo; con la pieza reservada, la liberación y la reserva nueva van en la misma operación), CAMBIO_MODELO (la pieza dejó de ser compatible con el modelo del equipo), REDEFINICION (el trabajo pasó a otro tipo), RECLASIFICACION (el producto dejó de ser Repuesto, DEC-AJ-53), ADICIONAL (repuesto agregado fuera de la parametrización, DEC-AJ-86) o QUITADA (se quitó un repuesto adicional).';

-- Historial: agregar o quitar un repuesto con la Ejecución en curso mueve el
-- inventario (EV-REP-024); sin Ejecución, es parte de la definición del
-- trabajo (EV-REP-010, la equivalencia general de ACC-REP-084).
insert into rma.equivalencia_historial (tipo_referencia, referencia_id, accion, tipo_evento_id)
select v.tipo_referencia, v.referencia_id, v.accion, t.id
from (values
  ('FUNCTIONAL_ACTION', 'ACC-REP-084', 'AGREGAR_PIEZA_RESERVADA', 'EV-REP-024'),
  ('FUNCTIONAL_ACTION', 'ACC-REP-084', 'QUITAR_PIEZA_RESERVADA', 'EV-REP-024')
) as v (tipo_referencia, referencia_id, accion, codigo)
join rma.tipo_evento t on t.codigo = v.codigo
on conflict do nothing;
