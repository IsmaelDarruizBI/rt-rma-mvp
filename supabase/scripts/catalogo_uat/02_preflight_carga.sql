-- Preflight de SOLO LECTURA, inmediatamente antes de la carga del catálogo
-- de reparaciones en un entorno (UAT): con las 58 migraciones aplicadas y
-- antes de la vista previa.
--
-- Una sola consulta SELECT: no escribe nada. «listo» es verdadero solo si:
--   - están las tablas de las dos migraciones del catálogo
--     (20261127000100 y 20261128000100; el conteo de migraciones se informa
--     cuando existe supabase_migrations, que una base local no tiene);
--   - no hay ninguna carga anterior, Tipo de nivel 1, variante ni
--     compatibilidad (la primera carga; si no, revisar con la vista previa);
--   - ningún Tipo existente está clasificado;
--   - verificar_integridad() está vacío.
-- Además devuelve los conteos de control que 03_verificacion_carga.sql
-- compara después (Órdenes, versiones de trabajos y precios por modelo).
--
-- Requiere autorización explícita para cada ejecución. Uso:
--
--   npx -y supabase@3.1.0 db query --yes --remote=<ref> \
--     --file supabase/scripts/catalogo_uat/02_preflight_carga.sql

with control as (
  select
    case when to_regclass('supabase_migrations.schema_migrations') is not null then
      (xpath('/row/n/text()', query_to_xml(
        'select count(*) as n from supabase_migrations.schema_migrations', false, true, '')))[1]::text::int
    end as migraciones,
    (to_regclass('rma.carga_catalogo_reparaciones') is not null)::int
      + (to_regclass('rma.equivalencia_modelo') is not null)::int as migraciones_catalogo,
    (select count(*) from rma.carga_catalogo_reparaciones) as cargas,
    (select count(*) from rma.clase_reparacion) as clases,
    (select count(*) from rma.variante_reparacion) as variantes,
    (select count(*) from rma.compatibilidad_reparacion) as compatibilidades,
    (select count(*) from rma.tipo_reparacion where clase_reparacion_id is not null) as tipos_clasificados,
    (select count(*) from rma.verificar_integridad()) as problemas_integridad,
    (select count(*) from rma.orden) as ordenes,
    (select count(*) from rma.detalle_version) as versiones_trabajos,
    (select count(*) from rma.precio_tipo_modelo) as precios_por_modelo,
    (select count(*) from rma.tipo_reparacion) as tipos,
    (select count(*) from rma.modelo_equipo) as modelos
)
select jsonb_pretty(to_jsonb(control) || jsonb_build_object(
  'listo', migraciones_catalogo = 2 and cargas = 0 and clases = 0 and variantes = 0
           and compatibilidades = 0 and tipos_clasificados = 0 and problemas_integridad = 0,
  'equivalencias_por_estado', (
    select coalesce(jsonb_object_agg(estado, n), '{}')
      from (select estado, count(*) as n from rma.equivalencia_modelo where vigente group by estado) e),
  'tipos_sin_clasificar', (
    select coalesce(jsonb_agg(jsonb_build_object(
             'codigo', t.codigo, 'nombre', t.nombre, 'activo', t.activo,
             'precio_por_modelo', t.precio_por_modelo,
             'precios_modelo', (select count(*) from rma.precio_tipo_modelo p where p.tipo_reparacion_id = t.id and p.activo),
             'requisitos', (select count(*) from rma.tipo_reparacion_requisito r where r.tipo_reparacion_id = t.id and r.activo)
           ) order by t.codigo), '[]')
      from rma.tipo_reparacion t where t.clase_reparacion_id is null)
)) as preflight
from control;
