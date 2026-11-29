-- Rosario Tecno RMA — VAL-35 (DEC-AJ-42): depuración de los Tipos de
-- Reparación heredados (anteriores al catálogo Tipo → Variante → Modelo).
--
-- Aditiva e idempotente. Dos funciones y un trigger más preciso:
--
--   1. `rma.diagnosticar_tipo_heredado(codigo)` (solo lectura): si el Tipo
--      existe, si es heredado (sin Tipo general ni Variante) y qué lo
--      referencia, separado en
--        * configuración propia, que se borra con el Tipo: Mesas que lo
--          habilitan, compatibilidades, precios por modelo, requisitos e
--          insumos previstos;
--        * cualquier otra referencia (trabajos de Órdenes, piezas elegidas,
--          tablas futuras): historial. Con alguna, el Tipo queda
--          BLOQUEADO y no se borra.
--      Recorre TODAS las claves foráneas hacia el Tipo y hacia su
--      configuración (también las compuestas), así que una tabla nueva que
--      lo referencie bloquea en lugar de quedar huérfana.
--   2. `rma.depurar_tipo_heredado(codigo, usuario, motivo)`: bloquea el
--      Tipo, vuelve a diagnosticarlo y, solo si es ELIMINABLE, borra su
--      configuración y el Tipo, y lo audita (cambio_configuracion, entidad
--      TIPO_REPARACION). Si no existe, no hace nada (idempotente); si está
--      BLOQUEADO, lo rechaza con el detalle. Nunca en cascada: las claves
--      foráneas, sin cascada, rechazan cualquier referencia que aparezca
--      entre el diagnóstico y el borrado, y la transacción entera se
--      revierte.
--   3. Precios por modelo y requisitos siguen sin borrarse, salvo dentro de
--      esa depuración y solo los del Tipo que se depura (`set local
--      rma.depuracion_tipo`). El backend sigue sin DELETE sobre esas tablas.
--
-- La auditoría y el historial de precios (vista sobre cambio_configuracion,
-- con el código en texto) se conservan. Los códigos TR salen de una
-- secuencia que no retrocede: un código depurado no se vuelve a asignar.

-- ---------------------------------------------------------------------------
-- 1. Borrado de precios por modelo y requisitos solo en la depuración
-- ---------------------------------------------------------------------------
create or replace function rma.impedir_borrado_salvo_depuracion()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if coalesce(current_setting('rma.depuracion_tipo', true), '') = old.tipo_reparacion_id::text then
    return old;
  end if;
  raise exception 'En %.% no se borran filas: se desactivan o se corrigen con un registro nuevo.',
    tg_table_schema, tg_table_name
    using errcode = 'restrict_violation';
end;
$$;

comment on function rma.impedir_borrado_salvo_depuracion() is
  'VAL-35: rechaza DELETE salvo las filas del Tipo que se depura dentro de rma.depurar_tipo_heredado (set local rma.depuracion_tipo).';

revoke all on function rma.impedir_borrado_salvo_depuracion() from public;

drop trigger if exists precio_tipo_modelo_sin_borrado on rma.precio_tipo_modelo;
create trigger precio_tipo_modelo_sin_borrado before delete on rma.precio_tipo_modelo
  for each row execute function rma.impedir_borrado_salvo_depuracion();
drop trigger if exists tipo_reparacion_requisito_sin_borrado on rma.tipo_reparacion_requisito;
create trigger tipo_reparacion_requisito_sin_borrado before delete on rma.tipo_reparacion_requisito
  for each row execute function rma.impedir_borrado_salvo_depuracion();

-- ---------------------------------------------------------------------------
-- 2. Diagnóstico (solo lectura)
-- ---------------------------------------------------------------------------
create or replace function rma.diagnosticar_tipo_heredado(p_codigo text)
returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_configuracion constant text[] := array[
    'mesa_tipo_reparacion', 'compatibilidad_reparacion', 'precio_tipo_modelo',
    'tipo_reparacion_requisito', 'tipo_reparacion_insumo'];
  v_tipo record;
  v_fk record;
  v_cantidad bigint;
  v_clave text;
  v_config jsonb := '{}';
  v_historial jsonb := '{}';
  v_motivos jsonb := '[]';
begin
  select t.id, t.codigo, t.nombre, t.activo,
         t.clase_reparacion_id is not null or t.variante_reparacion_id is not null as clasificado
    into v_tipo
    from rma.tipo_reparacion t
   where upper(t.codigo) = upper(btrim(p_codigo));
  if not found then
    return jsonb_build_object('codigo', upper(btrim(p_codigo)), 'estado', 'NO_EXISTE');
  end if;

  -- Quién referencia al Tipo, y quién referencia a su configuración.
  for v_fk in
    select h.relname as hija, p.relname as padre,
           (select string_agg(format('h.%I = p.%I', ah.attname, ap.attname), ' and ' order by k.n)
              from unnest(c.conkey, c.confkey) with ordinality as k(hijo, referido, n)
              join pg_attribute ah on ah.attrelid = c.conrelid and ah.attnum = k.hijo
              join pg_attribute ap on ap.attrelid = c.confrelid and ap.attnum = k.referido) as union_
      from pg_constraint c
      join pg_class h on h.oid = c.conrelid
      join pg_class p on p.oid = c.confrelid
      join pg_namespace n on n.oid = p.relnamespace
     where c.contype = 'f'
       and n.nspname = 'rma'
       and (p.relname = 'tipo_reparacion' or p.relname = any (v_configuracion))
     order by p.relname <> 'tipo_reparacion', p.relname, h.relname
  loop
    if v_fk.padre = 'tipo_reparacion' then
      execute format('select count(*) from rma.%I h join rma.tipo_reparacion p on %s where p.id = $1',
                     v_fk.hija, v_fk.union_)
        into v_cantidad using v_tipo.id;
    else
      execute format('select count(*) from rma.%I h join rma.%I p on %s where p.tipo_reparacion_id = $1',
                     v_fk.hija, v_fk.padre, v_fk.union_)
        into v_cantidad using v_tipo.id;
    end if;
    continue when v_cantidad = 0;
    if v_fk.padre = 'tipo_reparacion' and v_fk.hija = any (v_configuracion) then
      v_config := v_config || jsonb_build_object(v_fk.hija, v_cantidad);
    else
      -- Historial: lo que referencia al Tipo fuera de su configuración, o a
      -- su configuración (por ejemplo, la pieza elegida para un requisito).
      v_clave := case when v_fk.padre = 'tipo_reparacion' then v_fk.hija
                      else v_fk.hija || ' (por ' || v_fk.padre || ')' end;
      v_historial := v_historial || jsonb_build_object(
        v_clave, coalesce((v_historial ->> v_clave)::bigint, 0) + v_cantidad);
    end if;
  end loop;

  if upper(v_tipo.codigo) = 'TR-OTROS' then
    v_motivos := v_motivos || to_jsonb('TR-OTROS está reservado: no se elimina.'::text);
  end if;
  if v_tipo.clasificado then
    v_motivos := v_motivos || to_jsonb('Es una combinación del catálogo (Tipo general y Variante): no es heredado.'::text);
  end if;
  if v_historial <> '{}' then
    v_motivos := v_motivos || to_jsonb('Tiene historial (trabajos u otras referencias): no se elimina sin perderlo.'::text);
  end if;

  return jsonb_build_object(
    'codigo', v_tipo.codigo,
    'nombre', v_tipo.nombre,
    'activo', v_tipo.activo,
    'clasificado', v_tipo.clasificado,
    'estado', case when jsonb_array_length(v_motivos) = 0 then 'ELIMINABLE' else 'BLOQUEADO' end,
    'configuracion', v_config,
    'historial', v_historial,
    'motivos', v_motivos);
end;
$$;

comment on function rma.diagnosticar_tipo_heredado(text) is
  'VAL-35: si un Tipo heredado (sin Tipo general ni Variante) se puede eliminar. NO_EXISTE, BLOQUEADO (reservado, clasificado o con historial) o ELIMINABLE, con la configuración propia que se borraría y el historial que lo impide, por tabla.';

revoke all on function rma.diagnosticar_tipo_heredado(text) from public;
grant execute on function rma.diagnosticar_tipo_heredado(text) to rma_backend;

-- ---------------------------------------------------------------------------
-- 3. Depuración (escribe; transaccional)
-- ---------------------------------------------------------------------------
create or replace function rma.depurar_tipo_heredado(p_codigo text, p_usuario text, p_motivo text)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_usuario uuid;
  v_id uuid;
  v_diagnostico jsonb;
  v_borradas jsonb := '{}';
  v_tabla text;
  v_cantidad bigint;
begin
  if coalesce(btrim(p_motivo), '') = '' then
    raise exception 'La depuración exige un motivo (la referencia de la autorización).'
      using errcode = 'invalid_parameter_value';
  end if;
  select u.id into v_usuario from rma.usuario u where u.codigo = p_usuario and u.activo;
  if v_usuario is null then
    raise exception 'El usuario % no existe o está inactivo.', p_usuario
      using errcode = 'invalid_parameter_value';
  end if;

  select t.id into v_id from rma.tipo_reparacion t
   where upper(t.codigo) = upper(btrim(p_codigo))
   for update;
  v_diagnostico := rma.diagnosticar_tipo_heredado(p_codigo);
  if v_diagnostico ->> 'estado' = 'NO_EXISTE' then
    return v_diagnostico || jsonb_build_object('eliminado', false);
  end if;
  if v_diagnostico ->> 'estado' <> 'ELIMINABLE' then
    raise exception 'El Tipo % no se elimina: %', v_diagnostico ->> 'codigo', v_diagnostico -> 'motivos'
      using errcode = 'restrict_violation', detail = v_diagnostico::text;
  end if;

  perform set_config('rma.depuracion_tipo', v_id::text, true);
  foreach v_tabla in array array[
    'mesa_tipo_reparacion', 'compatibilidad_reparacion', 'tipo_reparacion_insumo',
    'tipo_reparacion_requisito', 'precio_tipo_modelo']
  loop
    execute format('delete from rma.%I where tipo_reparacion_id = $1', v_tabla) using v_id;
    get diagnostics v_cantidad = row_count;
    if v_cantidad > 0 then
      v_borradas := v_borradas || jsonb_build_object(v_tabla, v_cantidad);
    end if;
  end loop;
  perform set_config('rma.depuracion_tipo', '', true);
  if v_borradas <> v_diagnostico -> 'configuracion' then
    raise exception 'La configuración borrada de % (%) no coincide con la diagnosticada (%).',
      v_diagnostico ->> 'codigo', v_borradas, v_diagnostico -> 'configuracion'
      using errcode = 'internal_error';
  end if;

  perform set_config('rma.borrado_catalogo', 'permitido', true);
  delete from rma.tipo_reparacion where id = v_id;
  perform set_config('rma.borrado_catalogo', '', true);

  insert into rma.cambio_configuracion
    (entidad, clave, campo, valor_anterior, valor_nuevo, usuario_id, registrado_en)
  values (
    'TIPO_REPARACION', v_diagnostico ->> 'codigo', 'registro',
    format('vigente (heredado, sin clasificar: %s; configuración %s)',
           v_diagnostico ->> 'nombre', v_borradas),
    format('eliminado (VAL-35, depuración de Tipos heredados: %s)', btrim(p_motivo)),
    v_usuario, now());

  return v_diagnostico || jsonb_build_object('eliminado', true, 'borradas', v_borradas);
end;
$$;

comment on function rma.depurar_tipo_heredado(text, text, text) is
  'VAL-35: elimina un Tipo heredado ELIMINABLE con su configuración propia (Mesas, compatibilidades, precios por modelo, requisitos e insumos previstos) y lo audita. Si no existe no hace nada; si está BLOQUEADO lo rechaza. Sin cascada.';

revoke all on function rma.depurar_tipo_heredado(text, text, text) from public;
grant execute on function rma.depurar_tipo_heredado(text, text, text) to rma_backend;
