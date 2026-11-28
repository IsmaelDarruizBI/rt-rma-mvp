-- Inventario de SOLO LECTURA de los Tipos de reparación y los modelos de un
-- entorno (UAT), para preparar su archivo de vínculos
-- (app/backend/app/datos/catalogo_reparaciones/vinculos/<entorno>.json) y
-- conciliar los modelos antes de la carga del catálogo de reparaciones.
--
-- Una sola consulta SELECT: no escribe nada. Sirve con las 42 migraciones
-- que tiene hoy el UAT y con las 58: lo que agregan las migraciones nuevas
-- (precios por modelo, requisitos, clasificación) se lee solo si existe
-- (to_jsonb de la fila y query_to_xml, que se evalúa solo cuando la tabla
-- está). No devuelve datos personales: de los usuarios, solo el código.
--
-- La herramienta lo ejecuta en una transacción READ ONLY y le agrega las
-- correspondencias posibles y los conflictos de reutilización:
--
--   python -m scripts.catalogo_reparaciones inventario --entorno uat
--
-- O, con autorización explícita, con la CLI de Supabase (sesión
-- administrativa):
--
--   npx -y supabase@3.1.0 db query --yes --remote=<ref> \
--     --file supabase/scripts/catalogo_uat/01_inventario_tipos.sql
--
-- Procedimiento completo: docs/catalogo-reparaciones.md, sección 13.

select jsonb_pretty(jsonb_build_object(
  'migraciones', case when to_regclass('supabase_migrations.schema_migrations') is not null then
      (xpath('/row/n/text()', query_to_xml(
        'select count(*) as n from supabase_migrations.schema_migrations', false, true, '')))[1]::text::int end,
  'base', current_database(),
  'ordenes', (select count(*) from rma.orden),
  'catalogo_cargado', to_regclass('rma.carga_catalogo_reparaciones') is not null,
  'tipos', (
    select coalesce(jsonb_agg(jsonb_build_object(
             'codigo', t.codigo,
             'nombre', t.nombre,
             'activo', t.activo,
             'precio', t.precio,
             'precio_por_modelo', (to_jsonb(t) ->> 'precio_por_modelo')::boolean,
             'clasificado', (to_jsonb(t) ->> 'clase_reparacion_id') is not null,
             'combinacion', case when (to_jsonb(t) ->> 'clase_reparacion_id') is not null then
                 (xpath('/row/c/text()', query_to_xml(format(
                   'select c.codigo || ''/'' || v.codigo as c from rma.clase_reparacion c, rma.variante_reparacion v
                     where c.id = %L and v.id = %L', to_jsonb(t) ->> 'clase_reparacion_id',
                   to_jsonb(t) ->> 'variante_reparacion_id'), false, true, '')))[1]::text end,
             'puntaje', t.puntaje,
             'garantia_dias', t.garantia_dias,
             'versiones', (select count(*) from rma.detalle_version v where v.tipo_reparacion_id = t.id),
             'ordenes', (select count(distinct d.orden_id) from rma.detalle_version v
                           join rma.detalle d on d.id = v.detalle_id where v.tipo_reparacion_id = t.id),
             'insumos_previstos', (select coalesce(jsonb_agg(i.codigo order by i.codigo), '[]')
                                     from rma.tipo_reparacion_insumo x
                                     join rma.insumo i on i.id = x.insumo_id
                                    where x.tipo_reparacion_id = t.id),
             'mesas', (select coalesce(jsonb_agg(m.codigo order by m.codigo), '[]') from rma.mesa_tipo_reparacion x
                         join rma.mesa_trabajo m on m.id = x.mesa_trabajo_id where x.tipo_reparacion_id = t.id),
             'precios_modelo', case when to_regclass('rma.precio_tipo_modelo') is not null then
                 (xpath('/row/j/text()', query_to_xml(format(
                   'select coalesce(json_agg(m.codigo order by m.codigo), ''[]'') as j
                      from rma.precio_tipo_modelo p join rma.modelo_equipo m on m.id = p.modelo_equipo_id
                     where p.tipo_reparacion_id = %L and p.activo', t.id), false, true, '')))[1]::text::jsonb end,
             'requisitos', case when to_regclass('rma.tipo_reparacion_requisito') is not null then
                 (xpath('/row/n/text()', query_to_xml(format(
                   'select count(*) as n from rma.tipo_reparacion_requisito
                     where tipo_reparacion_id = %L and activo', t.id), false, true, '')))[1]::text::int end
           ) order by t.codigo), '[]')
      from rma.tipo_reparacion t),
  'modelos', (
    select coalesce(jsonb_agg(jsonb_build_object(
             'codigo', m.codigo, 'marca', m.marca, 'modelo', m.modelo,
             'variante', m.variante, 'activo', m.activo
           ) order by m.codigo), '[]')
      from rma.modelo_equipo m),
  'usuarios_administracion', (
    select coalesce(jsonb_agg(distinct u.codigo), '[]')
      from rma.usuario u
      join rma.usuario_rol ur on ur.usuario_id = u.id
      join rma.rol r on r.id = ur.rol_id
     where r.codigo = 'ADMINISTRADOR' and u.activo)
)) as inventario;
