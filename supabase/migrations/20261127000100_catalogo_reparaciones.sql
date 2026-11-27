-- Rosario Tecno RMA — Catálogo de reparaciones: Tipo de Reparación →
-- Variante de Reparación → Modelo de Equipo (DEC-AJ-31 a 34).
--
-- Aditiva, idempotente y compatible con lo existente:
--
--   * `variante_reparacion` (nueva): la modalidad del trabajo y su familia de
--     equipos (Apple, Apple-express, Multimarca), con el alcance de marca que
--     admite. La carga inicial la crea el script de carga, no la migración.
--   * `clase_reparacion` (nueva): el Tipo de Reparación de nivel 1, qué
--     trabajo se hace («Cambio de batería»). Código CR-NNN con su secuencia.
--   * `tipo_reparacion` (existente) gana `clase_reparacion_id` y
--     `variante_reparacion_id`: cada fila clasificada es la combinación
--     Tipo + Variante, la unidad que ya tiene precio único o por modelo,
--     puntaje, garantías, insumos necesarios, Mesas y la copia en cada
--     Detalle. Única por (clase, variante). Los tipos existentes quedan sin
--     clasificar (ambas columnas vacías) y siguen funcionando igual.
--   * `compatibilidad_reparacion` (nueva): Tipo + Variante + Modelo. Decide
--     si el trabajo se ofrece para el modelo; es independiente de la
--     compatibilidad de los insumos (`insumo_compatibilidad`) y del stock.
--     Única por (tipo_reparacion, modelo); no se borra: se desactiva. Solo
--     rige para los tipos clasificados.
--   * `carga_catalogo_reparaciones` (nueva): cada carga inicial aplicada,
--     con el resumen y la huella de los archivos. Inmutable.
--   * `cambio_configuracion` admite las entidades CLASE_REPARACION,
--     VARIANTE_REPARACION y COMPATIBILIDAD_REPARACION.
--
-- Ningún dato existente cambia.

-- ---------------------------------------------------------------------------
-- Variantes de reparación
-- ---------------------------------------------------------------------------
create table if not exists rma.variante_reparacion (
  id uuid primary key default gen_random_uuid(),
  codigo text not null unique check (codigo ~ '^[A-Z][A-Z0-9_]*$'),
  nombre text not null check (btrim(nombre) <> ''),
  alcance_marca text not null check (alcance_marca in ('APPLE', 'OTRAS_MARCAS')),
  posicion integer not null default 1 check (posicion >= 1),
  activo boolean not null default true,
  creado_en timestamptz not null default now(),
  modificado_en timestamptz not null default now()
);
create unique index if not exists variante_reparacion_nombre
  on rma.variante_reparacion (lower(btrim(nombre)));

drop trigger if exists variante_reparacion_modificacion on rma.variante_reparacion;
create trigger variante_reparacion_modificacion before update on rma.variante_reparacion
  for each row execute function rma.marcar_modificacion();
drop trigger if exists variante_reparacion_sin_borrado on rma.variante_reparacion;
create trigger variante_reparacion_sin_borrado before delete on rma.variante_reparacion
  for each row execute function rma.impedir_borrado();
drop trigger if exists variante_reparacion_codigo_fijo on rma.variante_reparacion;
create trigger variante_reparacion_codigo_fijo before update of codigo on rma.variante_reparacion
  for each row execute function rma.impedir_cambio_codigo();

comment on table rma.variante_reparacion is
  'Variante de Reparación (DEC-AJ-31): la modalidad del trabajo y su familia de equipos, por ejemplo Apple, Apple-express o Multimarca. No todos los Tipos tienen todas las variantes. No se borra: se desactiva.';
comment on column rma.variante_reparacion.id is 'Identificador interno.';
comment on column rma.variante_reparacion.codigo is 'Código estable de la variante (APPLE, APPLE_EXPRESS, MULTIMARCA). No cambia.';
comment on column rma.variante_reparacion.nombre is 'Nombre visible («Apple-express»).';
comment on column rma.variante_reparacion.alcance_marca is 'Qué modelos admite: APPLE (solo equipos Apple) u OTRAS_MARCAS (solo equipos no Apple).';
comment on column rma.variante_reparacion.posicion is 'Orden en las pantallas.';
comment on column rma.variante_reparacion.activo is 'Falso: la variante deja de ofrecerse para Tipos nuevos.';
comment on column rma.variante_reparacion.creado_en is 'Fecha y hora del alta.';
comment on column rma.variante_reparacion.modificado_en is 'Fecha y hora del último cambio.';

-- ---------------------------------------------------------------------------
-- Tipos de Reparación de nivel 1 (clases)
-- ---------------------------------------------------------------------------
create sequence if not exists rma.codigo_cr_seq;
comment on sequence rma.codigo_cr_seq is 'Número de los códigos CR-NNN de clase_reparacion (rma.siguiente_codigo).';

create table if not exists rma.clase_reparacion (
  id uuid primary key default gen_random_uuid(),
  codigo text not null unique check (btrim(codigo) <> ''),
  nombre text not null check (btrim(nombre) <> ''),
  descripcion text check (descripcion is null or btrim(descripcion) <> ''),
  activo boolean not null default true,
  creado_en timestamptz not null default now(),
  modificado_en timestamptz not null default now()
);
create unique index if not exists clase_reparacion_nombre
  on rma.clase_reparacion (lower(btrim(nombre)));

drop trigger if exists clase_reparacion_modificacion on rma.clase_reparacion;
create trigger clase_reparacion_modificacion before update on rma.clase_reparacion
  for each row execute function rma.marcar_modificacion();
drop trigger if exists clase_reparacion_sin_borrado on rma.clase_reparacion;
create trigger clase_reparacion_sin_borrado before delete on rma.clase_reparacion
  for each row execute function rma.impedir_borrado();
drop trigger if exists clase_reparacion_codigo_fijo on rma.clase_reparacion;
create trigger clase_reparacion_codigo_fijo before update of codigo on rma.clase_reparacion
  for each row execute function rma.impedir_cambio_codigo();

comment on table rma.clase_reparacion is
  'Tipo de Reparación de nivel 1 (DEC-AJ-31): qué trabajo se realiza («Cambio de batería»). Cada variante disponible es una fila de tipo_reparacion vinculada (Tipo + Variante), que tiene el precio, el puntaje, las garantías, los insumos y las Mesas. No se borra: se desactiva.';
comment on column rma.clase_reparacion.id is 'Identificador interno.';
comment on column rma.clase_reparacion.codigo is 'Identificador público estable (CR-001). Lo genera la base (rma.siguiente_codigo) o lo fija la carga inicial; no cambia.';
comment on column rma.clase_reparacion.nombre is 'Nombre del Tipo de Reparación («Cambio de batería»). Único sin distinguir mayúsculas.';
comment on column rma.clase_reparacion.descripcion is 'Descripción opcional.';
comment on column rma.clase_reparacion.activo is 'Falso: no se ofrece para trabajos nuevos (tampoco sus variantes).';
comment on column rma.clase_reparacion.creado_en is 'Fecha y hora del alta.';
comment on column rma.clase_reparacion.modificado_en is 'Fecha y hora del último cambio.';

do $$
declare
  v_maximo bigint;
begin
  select coalesce(max(substring(codigo from '^CR-([0-9]{1,18})$')::bigint), 0)
    into v_maximo from rma.clase_reparacion;
  if v_maximo > 0 then
    perform setval('rma.codigo_cr_seq', v_maximo, true);
  end if;
end;
$$;

-- ---------------------------------------------------------------------------
-- Tipo + Variante: el Tipo de Reparación existente, clasificado
-- ---------------------------------------------------------------------------
alter table rma.tipo_reparacion
  add column if not exists clase_reparacion_id uuid references rma.clase_reparacion (id),
  add column if not exists variante_reparacion_id uuid references rma.variante_reparacion (id);

alter table rma.tipo_reparacion drop constraint if exists tipo_reparacion_clasificacion_completa;
alter table rma.tipo_reparacion add constraint tipo_reparacion_clasificacion_completa
  check ((clase_reparacion_id is null) = (variante_reparacion_id is null));
alter table rma.tipo_reparacion drop constraint if exists tipo_reparacion_otros_sin_clase;
alter table rma.tipo_reparacion add constraint tipo_reparacion_otros_sin_clase
  check (codigo <> 'TR-OTROS' or clase_reparacion_id is null);
create unique index if not exists tipo_reparacion_clase_variante
  on rma.tipo_reparacion (clase_reparacion_id, variante_reparacion_id)
  where clase_reparacion_id is not null;
create index if not exists tipo_reparacion_variante
  on rma.tipo_reparacion (variante_reparacion_id) where variante_reparacion_id is not null;

comment on column rma.tipo_reparacion.clase_reparacion_id is
  'Tipo de Reparación de nivel 1 al que pertenece (referencia a clase_reparacion, DEC-AJ-31). Vacío: tipo sin clasificar (los anteriores), que se ofrece para cualquier modelo como antes.';
comment on column rma.tipo_reparacion.variante_reparacion_id is
  'Variante de la fila (referencia a variante_reparacion). Se informa junto con la clase; (clase, variante) es única.';

-- ---------------------------------------------------------------------------
-- Compatibilidad Tipo + Variante + Modelo
-- ---------------------------------------------------------------------------
create table if not exists rma.compatibilidad_reparacion (
  id uuid primary key default gen_random_uuid(),
  tipo_reparacion_id uuid not null references rma.tipo_reparacion (id),
  modelo_equipo_id uuid not null references rma.modelo_equipo (id),
  activo boolean not null default true,
  origen text not null check (origen in ('GENERADA_APPLE', 'LISTADO_ORIGEN', 'MANUAL')),
  creado_en timestamptz not null default now(),
  modificado_en timestamptz not null default now(),
  constraint compatibilidad_reparacion_unica unique (tipo_reparacion_id, modelo_equipo_id)
);
create index if not exists compatibilidad_reparacion_modelo
  on rma.compatibilidad_reparacion (modelo_equipo_id);

create or replace function rma.compatibilidad_reparacion_fija()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if new.tipo_reparacion_id is distinct from old.tipo_reparacion_id
     or new.modelo_equipo_id is distinct from old.modelo_equipo_id
     or new.origen is distinct from old.origen then
    raise exception 'Una compatibilidad no cambia de tipo, modelo ni origen: se desactiva y se agrega otra.'
      using errcode = 'restrict_violation';
  end if;
  return new;
end;
$$;
revoke all on function rma.compatibilidad_reparacion_fija() from public;

drop trigger if exists compatibilidad_reparacion_fija on rma.compatibilidad_reparacion;
create trigger compatibilidad_reparacion_fija before update on rma.compatibilidad_reparacion
  for each row execute function rma.compatibilidad_reparacion_fija();
drop trigger if exists compatibilidad_reparacion_modificacion on rma.compatibilidad_reparacion;
create trigger compatibilidad_reparacion_modificacion before update on rma.compatibilidad_reparacion
  for each row execute function rma.marcar_modificacion();

comment on table rma.compatibilidad_reparacion is
  'Compatibilidad de un Tipo + Variante (fila clasificada de tipo_reparacion) con un Modelo de equipo (DEC-AJ-32): si el trabajo se ofrece para ese modelo. Independiente de la compatibilidad de los insumos y del stock. Única por par; se desactiva en lugar de borrarse. Solo se borra junto con un Tipo que se elimina por no tener relaciones ni historial (VAL-11). Cada alta y cambio se audita en cambio_configuracion (COMPATIBILIDAD_REPARACION, clave «TR-010/MOD-0012»).';
comment on column rma.compatibilidad_reparacion.id is 'Identificador interno.';
comment on column rma.compatibilidad_reparacion.tipo_reparacion_id is 'Tipo + Variante (referencia a tipo_reparacion, clasificado).';
comment on column rma.compatibilidad_reparacion.modelo_equipo_id is 'Modelo de equipo compatible (referencia a modelo_equipo).';
comment on column rma.compatibilidad_reparacion.activo is 'Falso: el modelo quedó excluido; el trabajo no se ofrece para él.';
comment on column rma.compatibilidad_reparacion.origen is 'De dónde salió: GENERADA_APPLE (producto de los Tipos con variante Apple por los modelos Apple), LISTADO_ORIGEN (listado real de la clase, por ejemplo los módulos Multimarca) o MANUAL (Configuración).';
comment on column rma.compatibilidad_reparacion.creado_en is 'Fecha y hora del alta.';
comment on column rma.compatibilidad_reparacion.modificado_en is 'Fecha y hora del último cambio.';

-- ---------------------------------------------------------------------------
-- Cargas iniciales aplicadas
-- ---------------------------------------------------------------------------
create table if not exists rma.carga_catalogo_reparaciones (
  id uuid primary key,
  usuario_id uuid not null references rma.usuario (id),
  registrado_en timestamptz not null,
  huella text not null check (huella ~ '^[0-9a-f]{64}$'),
  resumen jsonb not null
);
drop trigger if exists carga_catalogo_reparaciones_inmutable on rma.carga_catalogo_reparaciones;
create trigger carga_catalogo_reparaciones_inmutable before update or delete on rma.carga_catalogo_reparaciones
  for each row execute function rma.impedir_modificacion();

comment on table rma.carga_catalogo_reparaciones is
  'Carga inicial del catálogo de reparaciones aplicada (DEC-AJ-33): variantes, Tipos, Tipo + Variante, modelos y compatibilidades, todo o nada. Sus altas están en cambio_configuracion con el mismo usuario y fecha. Inmutable.';
comment on column rma.carga_catalogo_reparaciones.id is 'Identificador de la carga.';
comment on column rma.carga_catalogo_reparaciones.usuario_id is 'Quién la aplicó (referencia a usuario).';
comment on column rma.carga_catalogo_reparaciones.registrado_en is 'Fecha y hora de la aplicación.';
comment on column rma.carga_catalogo_reparaciones.huella is 'SHA-256 del contenido de los archivos cargados.';
comment on column rma.carga_catalogo_reparaciones.resumen is 'Cantidades creadas, existentes y omitidas, y las advertencias.';

-- ---------------------------------------------------------------------------
-- Códigos CR y auditoría
-- ---------------------------------------------------------------------------
create or replace function rma.siguiente_codigo(p_prefijo text)
returns text
language plpgsql
volatile
set search_path = rma, pg_temp
as $$
declare
  v_numero bigint;
  v_ancho integer;
  v_codigo text;
  v_usado boolean;
  v_intentos integer := 0;
begin
  loop
    v_intentos := v_intentos + 1;
    if v_intentos > 100000 then
      raise exception 'No hay un código % libre.', p_prefijo using errcode = 'unique_violation';
    end if;
    case p_prefijo
      when 'TR' then v_numero := nextval('rma.codigo_tr_seq'); v_ancho := 3;
      when 'CANC' then v_numero := nextval('rma.codigo_canc_seq'); v_ancho := 3;
      when 'INT' then v_numero := nextval('rma.codigo_int_seq'); v_ancho := 3;
      when 'INS' then v_numero := nextval('rma.codigo_ins_seq'); v_ancho := 3;
      when 'PRV' then v_numero := nextval('rma.codigo_prv_seq'); v_ancho := 4;
      when 'CHK' then v_numero := nextval('rma.codigo_chk_seq'); v_ancho := 4;
      when 'SC' then v_numero := nextval('rma.codigo_sc_seq'); v_ancho := 6;
      when 'OC' then v_numero := nextval('rma.codigo_oc_seq'); v_ancho := 6;
      when 'RGA' then v_numero := nextval('rma.codigo_rga_seq'); v_ancho := 6;
      when 'MOD' then v_numero := nextval('rma.codigo_mod_seq'); v_ancho := 4;
      when 'CAT' then v_numero := nextval('rma.codigo_cat_seq'); v_ancho := 3;
      when 'FAB' then v_numero := nextval('rma.codigo_fab_seq'); v_ancho := 3;
      when 'EST' then v_numero := nextval('rma.codigo_est_seq'); v_ancho := 3;
      when 'CR' then v_numero := nextval('rma.codigo_cr_seq'); v_ancho := 3;
      else
        raise exception 'Prefijo de código desconocido: %', p_prefijo using errcode = 'invalid_parameter_value';
    end case;
    -- Sin truncar: lpad corta los números más largos que el ancho.
    v_codigo := p_prefijo || '-' || lpad(v_numero::text, greatest(v_ancho, length(v_numero::text)), '0');
    v_usado := case p_prefijo
      when 'TR' then exists (select 1 from rma.tipo_reparacion where upper(codigo) = v_codigo)
      when 'CANC' then exists (select 1 from rma.motivo_operativo where upper(codigo) = v_codigo)
      when 'INT' then exists (select 1 from rma.motivo_operativo where upper(codigo) = v_codigo)
      when 'INS' then exists (
        select 1 from rma.insumo where upper(clave) = v_codigo or upper(codigo) = v_codigo)
      when 'PRV' then exists (select 1 from rma.proveedor where upper(codigo) = v_codigo)
      when 'CHK' then exists (select 1 from rma.checklist_pregunta where upper(codigo) = v_codigo)
      when 'SC' then exists (select 1 from rma.solicitud_compra where codigo = v_codigo)
      when 'OC' then exists (select 1 from rma.orden_compra where codigo = v_codigo)
      when 'RGA' then exists (select 1 from rma.reclamo_garantia where codigo = v_codigo)
      when 'MOD' then exists (select 1 from rma.modelo_equipo where upper(codigo) = v_codigo)
      when 'CAT' then exists (select 1 from rma.categoria_insumo where codigo = v_codigo)
      when 'FAB' then exists (select 1 from rma.fabricante_repuesto where codigo = v_codigo)
      when 'EST' then exists (select 1 from rma.mesa_trabajo where upper(codigo) = v_codigo)
      when 'CR' then exists (select 1 from rma.clase_reparacion where upper(codigo) = v_codigo)
    end;
    exit when not v_usado;
  end loop;
  return v_codigo;
end;
$$;
comment on function rma.siguiente_codigo(text) is
  'Código siguiente libre de un prefijo (TR, CANC, INT, INS, PRV, CHK, SC, OC, RGA, MOD, CAT, FAB, EST, CR): secuencia propia, ancho mínimo sin truncar y salto de los códigos ya usados. Puede dejar huecos; nunca repite.';

alter table rma.cambio_configuracion drop constraint if exists cambio_configuracion_entidad_check;
alter table rma.cambio_configuracion add constraint cambio_configuracion_entidad_check
  check (entidad in (
    'TIPO_REPARACION', 'MESA_TRABAJO', 'USUARIO', 'PERMISO', 'INSUMO',
    'MOTIVO', 'PLANTILLA', 'PARAMETRO', 'CHECKLIST', 'PROVEEDOR', 'MEDIO_PAGO',
    'EMPRESA', 'TEXTO_LEGAL', 'MODELO_EQUIPO', 'PRECIO_MODELO',
    'CATEGORIA_INSUMO', 'FABRICANTE_REPUESTO',
    'CLASE_REPARACION', 'VARIANTE_REPARACION', 'COMPATIBILIDAD_REPARACION'
  ));
comment on column rma.cambio_configuracion.entidad is
  'Qué se cambió: un catálogo (TIPO_REPARACION, MESA_TRABAJO, INSUMO, MOTIVO, PLANTILLA, CHECKLIST, PROVEEDOR, MODELO_EQUIPO, CATEGORIA_INSUMO, FABRICANTE_REPUESTO, CLASE_REPARACION, VARIANTE_REPARACION), el precio de un tipo para un modelo (PRECIO_MODELO, clave «TR-001/MOD-0012»), la compatibilidad de un Tipo + Variante con un modelo (COMPATIBILIDAD_REPARACION, misma clave), la asignación de roles (USUARIO), un permiso (PERMISO), un parámetro (PARAMETRO), el recargo de un medio de pago (MEDIO_PAGO), los datos de la empresa (EMPRESA) o una versión nueva de un texto legal (TEXTO_LEGAL). La clasificación y la compatibilidad de un insumo van en INSUMO (campos categoria, fabricante, variante, codigo_fabricante y compatibilidad).';

-- ---------------------------------------------------------------------------
-- Acceso del backend
-- ---------------------------------------------------------------------------
revoke all on sequence rma.codigo_cr_seq from public;
do $$
declare
  v_rol text;
begin
  foreach v_rol in array array['anon', 'authenticated', 'service_role'] loop
    if exists (select 1 from pg_roles where rolname = v_rol) then
      execute format('revoke all on sequence rma.codigo_cr_seq from %I', v_rol);
      execute format('revoke all on rma.variante_reparacion, rma.clase_reparacion, rma.compatibilidad_reparacion, rma.carga_catalogo_reparaciones from %I', v_rol);
    end if;
  end loop;
end;
$$;
grant usage on sequence rma.codigo_cr_seq to rma_backend;
grant select, insert on rma.variante_reparacion to rma_backend;
grant update (nombre, alcance_marca, posicion, activo) on rma.variante_reparacion to rma_backend;
grant select, insert on rma.clase_reparacion to rma_backend;
grant update (nombre, descripcion, activo) on rma.clase_reparacion to rma_backend;
grant select, insert on rma.compatibilidad_reparacion to rma_backend;
grant update (activo) on rma.compatibilidad_reparacion to rma_backend;
-- Solo al eliminar un Tipo sin relaciones ni historial (su configuración).
grant delete on rma.compatibilidad_reparacion to rma_backend;
grant select, insert on rma.carga_catalogo_reparaciones to rma_backend;
