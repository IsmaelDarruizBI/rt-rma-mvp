-- Rosario Tecno RMA — VAL-41 (DEC-AJ-56): depuración controlada del
-- catálogo de productos heredado (insumo.heredado), para reemplazarlo por el
-- catálogo normalizado sin romper la integridad de las Órdenes.
--
-- Aditiva e idempotente. No borra tablas ni el módulo de inventario y nunca
-- usa cascada. Dos funciones:
--
--   1. `rma.diagnosticar_producto_heredado(clave)` (solo lectura) clasifica
--      un producto heredado en
--        * ELIMINABLE: sin historial; se borra con su configuración propia
--          (compatibilidades e insumos previstos de los Tipos);
--        * CONSERVAR_INACTIVO: con historial (movimientos, lotes, compras,
--          consumos, piezas elegidas u otras referencias); se conserva,
--          inactivo y fuera de los insumos previstos, para no perderlo;
--        * REQUIERE_TRATAMIENTO: con stock, reservas, una pieza elegida en
--          una Orden abierta sin consumir o una compra pendiente; no se toca
--          hasta resolverlo (ajuste de stock, sustitución, recepción o
--          cancelación);
--        * SIN_CAMBIOS (ya conservado), NO_HEREDADO o NO_EXISTE.
--      Recorre TODAS las claves foráneas hacia el producto: una tabla nueva
--      que lo referencie cuenta como historial en lugar de quedar huérfana.
--   2. `rma.depurar_producto_heredado(clave, usuario, motivo)` bloquea el
--      producto, vuelve a diagnosticarlo y aplica lo que corresponde, con
--      auditoría (cambio_configuracion, entidad INSUMO). REQUIERE_TRATAMIENTO
--      se rechaza con el detalle; NO_EXISTE y SIN_CAMBIOS no hacen nada.
--
-- Las categorías, las marcas, los modelos y los Tipos no se depuran acá.

create or replace function rma.diagnosticar_producto_heredado(p_clave text)
returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_configuracion constant text[] := array['insumo_compatibilidad', 'tipo_reparacion_insumo'];
  v_p record;
  v_fk record;
  v_cantidad bigint;
  v_config jsonb := '{}';
  v_historial jsonb := '{}';
  v_tratamiento jsonb := '[]';
  v_estado text;
begin
  select i.id, i.clave, i.nombre, i.clase, i.heredado, i.activo, i.stock_fisico, i.stock_reservado
    into v_p
    from rma.insumo i
   where upper(i.clave) = upper(btrim(p_clave));
  if not found then
    return jsonb_build_object('clave', upper(btrim(p_clave)), 'estado', 'NO_EXISTE');
  end if;
  if not v_p.heredado then
    return jsonb_build_object('clave', v_p.clave, 'nombre', v_p.nombre, 'estado', 'NO_HEREDADO');
  end if;

  for v_fk in
    select h.relname as hija,
           (select string_agg(format('h.%I = p.%I', ah.attname, ap.attname), ' and ' order by k.n)
              from unnest(c.conkey, c.confkey) with ordinality as k(hijo, referido, n)
              join pg_attribute ah on ah.attrelid = c.conrelid and ah.attnum = k.hijo
              join pg_attribute ap on ap.attrelid = c.confrelid and ap.attnum = k.referido) as union_
      from pg_constraint c
      join pg_class h on h.oid = c.conrelid
      join pg_class p on p.oid = c.confrelid
      join pg_namespace n on n.oid = p.relnamespace
     where c.contype = 'f' and n.nspname = 'rma' and p.relname = 'insumo'
     order by h.relname
  loop
    execute format('select count(*) from rma.%I h join rma.insumo p on %s where p.id = $1',
                   v_fk.hija, v_fk.union_)
      into v_cantidad using v_p.id;
    continue when v_cantidad = 0;
    if v_fk.hija = any (v_configuracion) then
      v_config := v_config || jsonb_build_object(v_fk.hija, v_cantidad);
    else
      v_historial := v_historial || jsonb_build_object(
        v_fk.hija, coalesce((v_historial ->> v_fk.hija)::bigint, 0) + v_cantidad);
    end if;
  end loop;

  -- Lo que necesita una decisión antes de depurar.
  if v_p.stock_fisico <> 0 then
    v_tratamiento := v_tratamiento || to_jsonb(format(
      'Tiene stock (%s): se ajusta o se traslada antes de depurar.', v_p.stock_fisico));
  end if;
  if v_p.stock_reservado > 0 then
    v_tratamiento := v_tratamiento || to_jsonb(format(
      'Tiene %s reservado en trabajos en ejecución.', v_p.stock_reservado));
  end if;
  select count(*) into v_cantidad
    from rma.detalle_pieza dp
    join rma.detalle d on d.id = dp.detalle_id
    join rma.orden o on o.id = d.orden_id
   where dp.insumo_id = v_p.id
     and o.cerrada_en is null
     and not exists (select 1 from rma.detalle_pieza s where s.reemplaza_a = dp.id)
     and not exists (
       select 1 from rma.movimiento_inventario m
        where m.detalle_id = dp.detalle_id and m.insumo_id = v_p.id
          and m.tipo in ('CONSUMO', 'DESPERDICIO'));
  if v_cantidad > 0 then
    v_tratamiento := v_tratamiento || to_jsonb(format(
      'Es la pieza elegida en %s trabajo(s) de Órdenes abiertas sin consumir: se sustituye antes.', v_cantidad));
  end if;
  select count(*) into v_cantidad
    from rma.orden_compra_item it
    join rma.orden_compra oc on oc.id = it.orden_compra_id
   where it.insumo_id = v_p.id
     and oc.cancelada_en is null
     and it.cantidad > coalesce((
       select sum(l.cantidad) from rma.recepcion_compra_linea l
         join rma.recepcion_compra r on r.id = l.recepcion_id
        where r.orden_compra_id = oc.id and l.insumo_id = v_p.id), 0);
  if v_cantidad > 0 then
    v_tratamiento := v_tratamiento || to_jsonb(format(
      'Tiene %s orden(es) de compra pendientes de recibir: se reciben o se cancelan antes.', v_cantidad));
  end if;

  v_estado := case
    when jsonb_array_length(v_tratamiento) > 0 then 'REQUIERE_TRATAMIENTO'
    when v_historial = '{}' then 'ELIMINABLE'
    when not v_p.activo and not (v_config ? 'tipo_reparacion_insumo') then 'SIN_CAMBIOS'
    else 'CONSERVAR_INACTIVO'
  end;
  return jsonb_build_object(
    'clave', v_p.clave,
    'nombre', v_p.nombre,
    'clase', v_p.clase,
    'activo', v_p.activo,
    'stock_fisico', v_p.stock_fisico,
    'stock_reservado', v_p.stock_reservado,
    'estado', v_estado,
    'configuracion', v_config,
    'historial', v_historial,
    'tratamiento', v_tratamiento);
end;
$$;

comment on function rma.diagnosticar_producto_heredado(text) is
  'VAL-41: qué pasaría con un producto heredado al depurarlo. ELIMINABLE (sin historial), CONSERVAR_INACTIVO (con historial), REQUIERE_TRATAMIENTO (stock, reservas, pieza elegida sin consumir o compra pendiente), SIN_CAMBIOS, NO_HEREDADO o NO_EXISTE, con la configuración propia, el historial por tabla y lo que hay que resolver.';

revoke all on function rma.diagnosticar_producto_heredado(text) from public;
grant execute on function rma.diagnosticar_producto_heredado(text) to rma_backend;

create or replace function rma.depurar_producto_heredado(p_clave text, p_usuario text, p_motivo text)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_usuario uuid;
  v_id uuid;
  v_diagnostico jsonb;
  v_tipos text;
  v_cantidad bigint;
  v_borradas jsonb := '{}';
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

  select i.id into v_id from rma.insumo i where upper(i.clave) = upper(btrim(p_clave)) for update;
  v_diagnostico := rma.diagnosticar_producto_heredado(p_clave);
  if v_diagnostico ->> 'estado' in ('NO_EXISTE', 'SIN_CAMBIOS') then
    return v_diagnostico || jsonb_build_object('aplicado', 'nada');
  end if;
  if v_diagnostico ->> 'estado' = 'NO_HEREDADO' then
    raise exception 'El producto % no es del catálogo heredado: no se depura.', v_diagnostico ->> 'clave'
      using errcode = 'restrict_violation';
  end if;
  if v_diagnostico ->> 'estado' = 'REQUIERE_TRATAMIENTO' then
    raise exception 'El producto % requiere tratamiento: %', v_diagnostico ->> 'clave', v_diagnostico -> 'tratamiento'
      using errcode = 'restrict_violation', detail = v_diagnostico::text;
  end if;

  -- Fuera de los insumos previstos de los Tipos (en los dos casos).
  select string_agg(t.codigo, ', ' order by t.codigo) into v_tipos
    from rma.tipo_reparacion_insumo x join rma.tipo_reparacion t on t.id = x.tipo_reparacion_id
   where x.insumo_id = v_id;
  delete from rma.tipo_reparacion_insumo where insumo_id = v_id;
  get diagnostics v_cantidad = row_count;
  if v_cantidad > 0 then
    v_borradas := v_borradas || jsonb_build_object('tipo_reparacion_insumo', v_cantidad);
    insert into rma.cambio_configuracion
      (entidad, clave, campo, valor_anterior, valor_nuevo, usuario_id, registrado_en)
    values ('INSUMO', v_diagnostico ->> 'clave', 'previsto_en_tipos', v_tipos,
            format('quitado (VAL-41: %s)', btrim(p_motivo)), v_usuario, now());
  end if;

  if v_diagnostico ->> 'estado' = 'CONSERVAR_INACTIVO' then
    update rma.insumo set activo = false where id = v_id and activo;
    if found then
      insert into rma.cambio_configuracion
        (entidad, clave, campo, valor_anterior, valor_nuevo, usuario_id, registrado_en)
      values ('INSUMO', v_diagnostico ->> 'clave', 'activo', 'true',
              format('false (VAL-41, catálogo heredado con historial: %s)', btrim(p_motivo)),
              v_usuario, now());
    end if;
    return v_diagnostico || jsonb_build_object('aplicado', 'conservado_inactivo', 'borradas', v_borradas);
  end if;

  -- ELIMINABLE: su configuración propia y el producto, sin cascada.
  delete from rma.insumo_compatibilidad where insumo_id = v_id;
  get diagnostics v_cantidad = row_count;
  if v_cantidad > 0 then
    v_borradas := v_borradas || jsonb_build_object('insumo_compatibilidad', v_cantidad);
  end if;
  if v_borradas <> v_diagnostico -> 'configuracion' then
    raise exception 'La configuración borrada de % (%) no coincide con la diagnosticada (%).',
      v_diagnostico ->> 'clave', v_borradas, v_diagnostico -> 'configuracion'
      using errcode = 'internal_error';
  end if;
  perform set_config('rma.borrado_catalogo', 'permitido', true);
  delete from rma.insumo where id = v_id;
  perform set_config('rma.borrado_catalogo', '', true);
  insert into rma.cambio_configuracion
    (entidad, clave, campo, valor_anterior, valor_nuevo, usuario_id, registrado_en)
  values ('INSUMO', v_diagnostico ->> 'clave', 'registro',
          format('vigente (heredado, sin historial: %s; configuración %s)',
                 v_diagnostico ->> 'nombre', v_borradas),
          format('eliminado (VAL-41, depuración del catálogo heredado: %s)', btrim(p_motivo)),
          v_usuario, now());
  return v_diagnostico || jsonb_build_object('aplicado', 'eliminado', 'borradas', v_borradas);
end;
$$;

comment on function rma.depurar_producto_heredado(text, text, text) is
  'VAL-41: depura un producto heredado según su diagnóstico: ELIMINABLE se borra con su configuración propia; CONSERVAR_INACTIVO queda inactivo y fuera de los insumos previstos; REQUIERE_TRATAMIENTO se rechaza; NO_EXISTE y SIN_CAMBIOS no hacen nada. Auditado; sin cascada.';

revoke all on function rma.depurar_producto_heredado(text, text, text) from public;
grant execute on function rma.depurar_producto_heredado(text, text, text) to rma_backend;
