-- Rosario Tecno RMA — Equivalencias entre productos comerciales de origen
-- y el catálogo maestro de modelos técnicos (DEC-AJ-35 a 37).
--
-- Aditiva e idempotente:
--
--   * `equivalencia_modelo` (nueva): vincula un producto comercial de
--     origen (un `tp_id` del TipoProducto de Ventas, que usan la copia del
--     catálogo de Ventas y los Productos RT) con un modelo técnico de
--     `modelo_equipo`. No copia el producto al catálogo: capacidad y color
--     no se guardan en `modelo_equipo`. Varios productos pueden apuntar al
--     mismo modelo.
--   * Cada fila es una versión. Una corrección agrega otra que reemplaza a
--     la anterior (`reemplaza_a`) y deja la anterior no vigente; solo una
--     es vigente por (fuente, producto). Las filas no se modifican salvo
--     ese paso a no vigente, ni se borran.
--   * `cambio_configuracion` admite la entidad EQUIVALENCIA_MODELO.
--
-- Ningún dato existente cambia: ni los modelos, ni las Órdenes, ni las
-- copias de Gestión RT.

create table if not exists rma.equivalencia_modelo (
  id uuid primary key,
  fuente text not null check (fuente in ('VENTAS_TIPO_PRODUCTO')),
  clave_origen text not null
    check (btrim(clave_origen) <> '' and clave_origen = btrim(clave_origen)),
  denominacion_original text not null check (btrim(denominacion_original) <> ''),
  marca_origen text,
  modelo_origen text,
  variante_origen text,
  valores_origen jsonb not null default '{}' check (jsonb_typeof(valores_origen) = 'object'),
  modelo_equipo_id uuid references rma.modelo_equipo (id),
  estado text not null check (estado in ('APROBADA', 'PENDIENTE', 'AMBIGUA', 'DESCARTADA')),
  metodo text not null check (metodo in ('AUTOMATICO', 'MANUAL')),
  motivo text check (motivo is null or btrim(motivo) <> ''),
  candidatos text[] not null default '{}',
  vigente boolean not null default true,
  reemplaza_a uuid references rma.equivalencia_modelo (id),
  usuario_id uuid not null references rma.usuario (id),
  registrada_en timestamptz not null,
  constraint equivalencia_modelo_aprobada_con_modelo
    check ((estado = 'APROBADA') = (modelo_equipo_id is not null)),
  constraint equivalencia_modelo_descartada_con_motivo
    check (estado <> 'DESCARTADA' or motivo is not null),
  constraint equivalencia_modelo_reemplazo_unico unique (reemplaza_a)
);
create unique index if not exists equivalencia_modelo_vigente
  on rma.equivalencia_modelo (fuente, clave_origen) where vigente;
create index if not exists equivalencia_modelo_modelo
  on rma.equivalencia_modelo (modelo_equipo_id) where modelo_equipo_id is not null;
create index if not exists equivalencia_modelo_origen
  on rma.equivalencia_modelo (fuente, clave_origen, registrada_en);

create or replace function rma.equivalencia_modelo_inmutable()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if tg_op = 'DELETE' then
    raise exception 'Una equivalencia no se borra: se reemplaza por otra versión.'
      using errcode = 'restrict_violation';
  end if;
  if (to_jsonb(new) - 'vigente') is distinct from (to_jsonb(old) - 'vigente')
     or (old.vigente = false and new.vigente = true) then
    raise exception 'Una equivalencia no cambia: se agrega otra versión que la reemplaza.'
      using errcode = 'restrict_violation';
  end if;
  return new;
end;
$$;
revoke all on function rma.equivalencia_modelo_inmutable() from public;

drop trigger if exists equivalencia_modelo_inmutable on rma.equivalencia_modelo;
create trigger equivalencia_modelo_inmutable before update or delete on rma.equivalencia_modelo
  for each row execute function rma.equivalencia_modelo_inmutable();

comment on table rma.equivalencia_modelo is
  'Equivalencia de un producto comercial de origen (TipoProducto de Ventas, tp_id) con un modelo técnico del catálogo maestro (DEC-AJ-36). Versionada: una corrección agrega otra fila que reemplaza a la anterior; solo una vigente por fuente y producto. La resolución automática la propone cada sincronización; Administración aprueba, corrige o descarta. Nunca escribe en Gestión RT.';
comment on column rma.equivalencia_modelo.id is 'Identificador de la versión.';
comment on column rma.equivalencia_modelo.fuente is 'Sistema de origen: VENTAS_TIPO_PRODUCTO (TipoProducto de Gestión RT).';
comment on column rma.equivalencia_modelo.clave_origen is 'Identificador estable del producto en el origen (tp_id).';
comment on column rma.equivalencia_modelo.denominacion_original is 'Descripción del producto en el origen, sin modificar (tp_modelo).';
comment on column rma.equivalencia_modelo.marca_origen is 'Marca identificada en el origen (por su categoría).';
comment on column rma.equivalencia_modelo.modelo_origen is 'Modelo identificado en el origen (por ejemplo «iPhone 12»).';
comment on column rma.equivalencia_modelo.variante_origen is 'Variante identificada en el origen (por ejemplo «Pro Max»); vacía, la estándar.';
comment on column rma.equivalencia_modelo.valores_origen is 'Atributos de origen que identifican el modelo (tp_number, tp_promaxness, tp_categoria), tal cual. Nunca capacidad ni color.';
comment on column rma.equivalencia_modelo.modelo_equipo_id is 'Modelo técnico equivalente (referencia a modelo_equipo). Solo en una equivalencia APROBADA.';
comment on column rma.equivalencia_modelo.estado is 'APROBADA (vinculada), PENDIENTE (sin modelo técnico seguro), AMBIGUA (varias interpretaciones) o DESCARTADA (no corresponde un modelo).';
comment on column rma.equivalencia_modelo.metodo is 'AUTOMATICO (propuesta de la sincronización) o MANUAL (Administración).';
comment on column rma.equivalencia_modelo.motivo is 'Por qué quedó así: el equivalente, los candidatos o la decisión de Administración.';
comment on column rma.equivalencia_modelo.candidatos is 'Códigos MOD de los modelos posibles, para revisar.';
comment on column rma.equivalencia_modelo.vigente is 'Falso: la reemplazó otra versión.';
comment on column rma.equivalencia_modelo.reemplaza_a is 'Versión anterior que esta reemplaza (referencia a sí misma).';
comment on column rma.equivalencia_modelo.usuario_id is 'Quién la registró: el que sincronizó (automática) o el que decidió (manual).';
comment on column rma.equivalencia_modelo.registrada_en is 'Fecha y hora de la versión.';

alter table rma.cambio_configuracion drop constraint if exists cambio_configuracion_entidad_check;
alter table rma.cambio_configuracion add constraint cambio_configuracion_entidad_check
  check (entidad in (
    'TIPO_REPARACION', 'MESA_TRABAJO', 'USUARIO', 'PERMISO', 'INSUMO',
    'MOTIVO', 'PLANTILLA', 'PARAMETRO', 'CHECKLIST', 'PROVEEDOR', 'MEDIO_PAGO',
    'EMPRESA', 'TEXTO_LEGAL', 'MODELO_EQUIPO', 'PRECIO_MODELO',
    'CATEGORIA_INSUMO', 'FABRICANTE_REPUESTO',
    'CLASE_REPARACION', 'VARIANTE_REPARACION', 'COMPATIBILIDAD_REPARACION',
    'EQUIVALENCIA_MODELO'
  ));

do $$
declare
  v_rol text;
begin
  foreach v_rol in array array['anon', 'authenticated', 'service_role'] loop
    if exists (select 1 from pg_roles where rolname = v_rol) then
      execute format('revoke all on rma.equivalencia_modelo from %I', v_rol);
    end if;
  end loop;
end;
$$;
grant select, insert on rma.equivalencia_modelo to rma_backend;
grant update (vigente) on rma.equivalencia_modelo to rma_backend;
