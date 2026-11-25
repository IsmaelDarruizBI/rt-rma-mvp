-- Rosario Tecno RMA — Catálogos administrables: Mesas de trabajo, eliminación
-- segura y permisos por operación (iteración 3 de ajustes funcionales,
-- VAL-11, DEC-AJ-22).
--
-- Aditiva e idempotente:
--
--   1. Mesas de trabajo con código automático EST-NNN (alta y edición desde
--      Configuración). Las existentes conservan su código.
--   2. Eliminación física SOLO de un catálogo sin relaciones ni historial:
--      tipos de reparación, mesas, insumos, categorías y subcategorías,
--      marcas (fabricantes de repuestos), modelos de equipo y proveedores.
--        * El backend no tiene DELETE sobre estas tablas: elimina solo con
--          `rma.eliminar_de_catalogo`, que marca la eliminación como
--          autorizada dentro de la transacción. El trigger `*_sin_borrado`
--          deja pasar solo esa; cualquier otro DELETE se sigue rechazando.
--        * Ninguna clave foránea es en cascada: si algo referencia la fila,
--          la base rechaza el borrado. `rma.referencias_a` cuenta esas
--          referencias para decir por qué no se puede (y entonces se
--          desactiva).
--        * La auditoría (`cambio_configuracion`, clave en texto) se conserva.
--   3. Permisos por operación (consultar, crear, editar, desactivar y
--      eliminar) en lugar de un `*_GESTIONAR` por catálogo. Sin fila en
--      `rma.permiso` rige el predeterminado del código. Si Administración
--      había cambiado el permiso anterior, sus roles se copian a consultar,
--      crear, editar y desactivar del catálogo correspondiente (eliminar es
--      nuevo: queda en su predeterminado, Administración). Las filas
--      anteriores no se borran: un backend anterior las sigue leyendo.

-- ---------------------------------------------------------------------------
-- 1. Código automático de las Mesas (EST)
-- ---------------------------------------------------------------------------
create sequence if not exists rma.codigo_est_seq;
comment on sequence rma.codigo_est_seq is 'Número de los códigos EST-NNN de mesa_trabajo (rma.siguiente_codigo).';

select setval(
  'rma.codigo_est_seq',
  greatest(coalesce((
    select max(substring(codigo from '^EST-([0-9]+)$')::bigint)
    from rma.mesa_trabajo
    where codigo ~ '^EST-[0-9]+$'
  ), 0), 1),
  exists (select 1 from rma.mesa_trabajo where codigo ~ '^EST-[0-9]+$')
);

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
    end;
    exit when not v_usado;
  end loop;
  return v_codigo;
end;
$$;

revoke all on sequence rma.codigo_est_seq from public;
do $$
declare
  v_rol text;
begin
  foreach v_rol in array array['anon', 'authenticated', 'service_role'] loop
    if exists (select 1 from pg_roles where rolname = v_rol) then
      execute format('revoke all on sequence rma.codigo_est_seq from %I', v_rol);
    end if;
  end loop;
end;
$$;
grant usage on sequence rma.codigo_est_seq to rma_backend;

-- ---------------------------------------------------------------------------
-- 2. Eliminación segura de catálogos sin relaciones
-- ---------------------------------------------------------------------------
create or replace function rma.impedir_borrado_salvo_eliminacion()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if coalesce(current_setting('rma.borrado_catalogo', true), '') = 'permitido' then
    return old;
  end if;
  raise exception 'En %.% no se borran filas: se desactivan (o se eliminan desde Configuración si no tienen relaciones).',
    tg_table_schema, tg_table_name
    using errcode = 'restrict_violation';
end;
$$;

comment on function rma.impedir_borrado_salvo_eliminacion() is
  'VAL-11: rechaza DELETE salvo dentro de una eliminación de catálogo autorizada por el backend (set local rma.borrado_catalogo). Las claves foráneas, sin cascada, impiden borrar lo que tiene relaciones.';

revoke all on function rma.impedir_borrado_salvo_eliminacion() from public;

do $$
declare
  v_tabla text;
begin
  foreach v_tabla in array array[
    'tipo_reparacion', 'mesa_trabajo', 'insumo', 'categoria_insumo',
    'fabricante_repuesto', 'modelo_equipo', 'proveedor'
  ] loop
    execute format('drop trigger if exists %I on rma.%I', v_tabla || '_sin_borrado', v_tabla);
    execute format(
      'create trigger %I before delete on rma.%I for each row execute function rma.impedir_borrado_salvo_eliminacion()',
      v_tabla || '_sin_borrado', v_tabla);
  end loop;
end;
$$;

-- La única forma de eliminar una fila de un catálogo administrable.
create or replace function rma.eliminar_de_catalogo(p_tabla text, p_id uuid)
returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
  if p_tabla not in (
    'tipo_reparacion', 'mesa_trabajo', 'insumo', 'categoria_insumo',
    'fabricante_repuesto', 'modelo_equipo', 'proveedor'
  ) then
    raise exception 'Tabla no administrable: %', p_tabla using errcode = 'invalid_parameter_value';
  end if;
  perform set_config('rma.borrado_catalogo', 'permitido', true);
  execute format('delete from rma.%I where id = $1', p_tabla) using p_id;
  perform set_config('rma.borrado_catalogo', '', true);
end;
$$;

comment on function rma.eliminar_de_catalogo(text, uuid) is
  'VAL-11: elimina una fila de un catálogo administrable. Las claves foráneas (sin cascada) la rechazan si tiene relaciones; el backend lo verifica antes con rma.referencias_a.';

revoke all on function rma.eliminar_de_catalogo(text, uuid) from public;
grant execute on function rma.eliminar_de_catalogo(text, uuid) to rma_backend;

-- Cuántas filas referencian una fila de un catálogo, por tabla: lo que impide
-- eliminarla. Recorre las claves foráneas de una columna hacia la tabla.
create or replace function rma.referencias_a(p_tabla text, p_id uuid)
returns table (tabla text, cantidad bigint)
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_fk record;
  v_cantidad bigint;
begin
  if p_tabla not in (
    'tipo_reparacion', 'mesa_trabajo', 'insumo', 'categoria_insumo',
    'fabricante_repuesto', 'modelo_equipo', 'proveedor'
  ) then
    raise exception 'Tabla no administrable: %', p_tabla using errcode = 'invalid_parameter_value';
  end if;
  for v_fk in
    select h.relname as hija, a.attname as columna, ap.attname as referida
    from pg_constraint c
    join pg_class h on h.oid = c.conrelid
    join pg_namespace n on n.oid = h.relnamespace
    join pg_attribute a on a.attrelid = c.conrelid and a.attnum = c.conkey[1]
    join pg_attribute ap on ap.attrelid = c.confrelid and ap.attnum = c.confkey[1]
    where c.contype = 'f'
      and c.confrelid = format('rma.%I', p_tabla)::regclass
      and n.nspname = 'rma'
      and array_length(c.conkey, 1) = 1
  loop
    execute format(
      'select count(*) from rma.%I h where h.%I = (select p.%I from rma.%I p where p.id = $1)',
      v_fk.hija, v_fk.columna, v_fk.referida, p_tabla)
      into v_cantidad using p_id;
    if v_cantidad > 0 then
      tabla := v_fk.hija;
      cantidad := v_cantidad;
      return next;
    end if;
  end loop;
end;
$$;

comment on function rma.referencias_a(text, uuid) is
  'VAL-11: por tabla, cuántas filas referencian (clave foránea) una fila de un catálogo administrable. Sin filas, se puede eliminar; con alguna, se desactiva.';

revoke all on function rma.referencias_a(text, uuid) from public;
grant execute on function rma.referencias_a(text, uuid) to rma_backend;

-- ---------------------------------------------------------------------------
-- 3. Permisos por operación: copiar lo configurado de los anteriores
-- ---------------------------------------------------------------------------
do $$
declare
  v_mapa constant jsonb := jsonb_build_object(
    'TIPO_REPARACION_GESTIONAR', jsonb_build_array('TIPO_REPARACION'),
    'MESA_TIPOS_GESTIONAR', jsonb_build_array('MESA'),
    'INSUMO_GESTIONAR', jsonb_build_array('INSUMO', 'CATEGORIA_INSUMO', 'MARCA'),
    'MODELO_EQUIPO_GESTIONAR', jsonb_build_array('MODELO_EQUIPO'),
    'PROVEEDOR_GESTIONAR', jsonb_build_array('PROVEEDOR')
  );
  v_anterior text;
  v_prefijo text;
  v_accion text;
  v_codigo text;
  v_roles text[];
  v_usuario uuid;
begin
  for v_anterior in select jsonb_object_keys(v_mapa) loop
    select roles into v_roles from rma.permiso where codigo = v_anterior;
    continue when v_roles is null;
    select usuario_id into v_usuario
      from rma.cambio_configuracion
     where entidad = 'PERMISO' and clave = v_anterior
     order by secuencia desc
     limit 1;
    for v_prefijo in select jsonb_array_elements_text(v_mapa -> v_anterior) loop
      foreach v_accion in array array['CONSULTAR', 'CREAR', 'EDITAR', 'DESACTIVAR'] loop
        v_codigo := v_prefijo || '_' || v_accion;
        insert into rma.permiso (codigo, roles, modificado_en)
        values (
          v_codigo,
          -- VAL-11: crear (y ver) tipos, insumos y mesas es también de
          -- Recepción y Coordinación RMA desde ahora.
          case
            when v_prefijo in ('TIPO_REPARACION', 'INSUMO', 'MESA')
                 and v_accion in ('CONSULTAR', 'CREAR')
              then (select array_agg(distinct r order by r)
                      from unnest(v_roles || array['RECEPCION', 'COORDINADOR_RMA']) as r)
            else v_roles
          end,
          now())
        on conflict (codigo) do nothing;
        if found and v_usuario is not null then
          insert into rma.cambio_configuracion
            (entidad, clave, campo, valor_anterior, valor_nuevo, usuario_id, registrado_en)
          select 'PERMISO', v_codigo, 'roles', '(predeterminados)',
                 array_to_string(p.roles, ', ') || ' (copiado de ' || v_anterior || ')',
                 v_usuario, now()
            from rma.permiso p where p.codigo = v_codigo;
        end if;
      end loop;
    end loop;
  end loop;
end;
$$;
