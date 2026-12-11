-- Rosario Tecno RMA — REQ012 (DEC-AJ-87): el Técnico crea las Órdenes de
-- Equipos RT y define sus trabajos sin depender de Coordinación.
--
-- El backend separa ORDEN_RT_CREAR («Crear Órdenes de Equipos RT») de
-- ORDEN_CREAR, que queda para los clientes externos. También suma al Técnico
-- a PRODUCTOS_RT_CONSULTAR (ver el apartado Equipos RT).
--
-- Sin fila en rma.permiso rige el predeterminado del código:
--   ORDEN_RT_CREAR          Recepción y Técnico (el de ORDEN_CREAR más el
--                           Técnico);
--   PRODUCTOS_RT_CONSULTAR  Recepción, Técnico, Coordinación RMA y
--                           Administración.
--
-- Si Administración había cambiado ORDEN_CREAR, esos roles se copian a
-- ORDEN_RT_CREAR más el Técnico: nadie que hoy crea Órdenes de Equipos RT
-- pierde el acceso. Si había cambiado PRODUCTOS_RT_CONSULTAR, se le suma el
-- Técnico. Cada cambio queda en la auditoría con el usuario que hizo el
-- último cambio de ese permiso (como 20261120000200_permisos_operativos).
--
-- La fila de ORDEN_CREAR NO cambia: un backend anterior (vuelta atrás) la
-- sigue usando para las dos clases de Órdenes. El backend anterior ignora
-- ORDEN_RT_CREAR.
--
-- No cambia tablas ni columnas. Idempotente: una fila existente de
-- ORDEN_RT_CREAR no se pisa, y el Técnico no se agrega dos veces.

do $$
declare
  v_roles text[];
  v_nuevos text[];
  v_usuario uuid;
begin
  -- ORDEN_RT_CREAR: la configuración vigente de ORDEN_CREAR más el Técnico.
  select roles into v_roles from rma.permiso where codigo = 'ORDEN_CREAR';
  if v_roles is not null then
    v_nuevos := case
      when 'TECNICO' = any (v_roles) then v_roles
      else v_roles || array['TECNICO']
    end;
    insert into rma.permiso (codigo, roles, modificado_en)
    values ('ORDEN_RT_CREAR', v_nuevos, now())
    on conflict (codigo) do nothing;
    if found then
      select usuario_id into v_usuario
        from rma.cambio_configuracion
       where entidad = 'PERMISO' and clave = 'ORDEN_CREAR'
       order by secuencia desc
       limit 1;
      if v_usuario is not null then
        insert into rma.cambio_configuracion
          (entidad, clave, campo, valor_anterior, valor_nuevo, usuario_id, registrado_en)
        values
          ('PERMISO', 'ORDEN_RT_CREAR', 'roles', '(predeterminados)',
           array_to_string(v_nuevos, ', ')
             || ' (copiado de ORDEN_CREAR, más el Técnico: REQ012)',
           v_usuario, now());
      end if;
    end if;
  end if;

  -- PRODUCTOS_RT_CONSULTAR: si estaba configurado, se suma el Técnico.
  select roles into v_roles from rma.permiso where codigo = 'PRODUCTOS_RT_CONSULTAR';
  if v_roles is not null and not ('TECNICO' = any (v_roles)) then
    update rma.permiso
       set roles = v_roles || array['TECNICO'], modificado_en = now()
     where codigo = 'PRODUCTOS_RT_CONSULTAR';
    select usuario_id into v_usuario
      from rma.cambio_configuracion
     where entidad = 'PERMISO' and clave = 'PRODUCTOS_RT_CONSULTAR'
     order by secuencia desc
     limit 1;
    if v_usuario is not null then
      insert into rma.cambio_configuracion
        (entidad, clave, campo, valor_anterior, valor_nuevo, usuario_id, registrado_en)
      values
        ('PERMISO', 'PRODUCTOS_RT_CONSULTAR', 'roles', array_to_string(v_roles, ', '),
         array_to_string(v_roles || array['TECNICO'], ', ') || ' (REQ012)',
         v_usuario, now());
    end if;
  end if;
end;
$$;
