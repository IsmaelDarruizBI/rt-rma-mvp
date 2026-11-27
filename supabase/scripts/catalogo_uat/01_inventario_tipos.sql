-- Inventario de SOLO LECTURA de los Tipos de reparación y los modelos de un
-- entorno (UAT), para preparar su archivo de vínculos
-- (app/backend/app/datos/catalogo_reparaciones/vinculos/<entorno>.json) y
-- conciliar los modelos antes de la carga del catálogo de reparaciones.
--
-- Una sola consulta SELECT: no escribe nada. Sirve con las 42 migraciones
-- que tiene hoy el UAT y con las 58 (solo usa tablas y columnas que ya
-- existían). No devuelve datos personales: de los usuarios, solo el código.
--
-- Requiere autorización explícita para cada ejecución. Uso (CLI de Supabase
-- con la sesión administrativa):
--
--   npx -y supabase@3.1.0 db query --yes --remote=<ref> \
--     --file supabase/scripts/catalogo_uat/01_inventario_tipos.sql
--
-- Procedimiento completo: docs/catalogo-reparaciones.md, sección «Carga en
-- el UAT».

select jsonb_pretty(jsonb_build_object(
  'migraciones', (select count(*) from supabase_migrations.schema_migrations),
  'ultima_migracion', (select max(version) from supabase_migrations.schema_migrations),
  'ordenes', (select count(*) from rma.orden),
  'tipos', (
    select coalesce(jsonb_agg(jsonb_build_object(
             'codigo', t.codigo,
             'nombre', t.nombre,
             'activo', t.activo,
             'precio', t.precio,
             'puntaje', t.puntaje,
             'garantia_dias', t.garantia_dias,
             'versiones', (select count(*) from rma.detalle_version v where v.tipo_reparacion_id = t.id),
             'ordenes', (select count(distinct d.orden_id) from rma.detalle_version v
                           join rma.detalle d on d.id = v.detalle_id where v.tipo_reparacion_id = t.id),
             'insumos_previstos', (select count(*) from rma.tipo_reparacion_insumo i where i.tipo_reparacion_id = t.id),
             'mesas', (select coalesce(jsonb_agg(m.codigo order by m.codigo), '[]') from rma.mesa_tipo_reparacion x
                         join rma.mesa_trabajo m on m.id = x.mesa_trabajo_id where x.tipo_reparacion_id = t.id)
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
