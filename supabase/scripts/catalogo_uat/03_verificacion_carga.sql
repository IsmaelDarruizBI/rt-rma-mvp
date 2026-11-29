-- Verificación de SOLO LECTURA después de aplicar la carga del catálogo de
-- reparaciones en un entorno (UAT). Comparar sus conteos de control con los
-- de 02_preflight_carga.sql: Órdenes, versiones de trabajos y precios por
-- modelo tienen que ser iguales.
--
-- Una sola consulta SELECT: no escribe nada. «correcta» es verdadero solo si:
--   - hay al menos una carga registrada (VAL-35: en una base que ya tenía
--     el catálogo, la que suma Diagnóstico y Limpieza y mantenimiento es la
--     segunda; repetirla no registra otra);
--   - 17 Tipos de nivel 1, 3 variantes, 22 Tipos + Variante y 433
--     compatibilidades activas, sin duplicados (VAL-35: con Diagnóstico y
--     Limpieza y mantenimiento);
--   - Botón home (CR-014) solo es compatible con un modelo (iPhone 8 Plus);
--   - DEC-AJ-47: exactamente dos combinaciones con compatibilidad general
--     (Diagnóstico y Limpieza y mantenimiento · Multimarca), sin filas por
--     modelo;
--   - las combinaciones nuevas no tienen precios por modelo ni puntaje;
--   - verificar_integridad() está vacío.
-- Los Tipos vinculados (archivo de vínculos del entorno) se listan con lo
-- que conservan, para compararlos con la vista previa. DEC-AJ-45: los Tipos
-- sin Categoría (heredados, salvo TR-OTROS) se informan en
-- «tipos_sin_categoria»; en UAT 1, después de la inicialización, 0. En un
-- entorno con historial (rma_validacion) quedan los que tienen trabajos.
--
-- Requiere autorización explícita para cada ejecución. Uso:
--
--   npx -y supabase@3.1.0 db query --yes --remote=<ref> \
--     --file supabase/scripts/catalogo_uat/03_verificacion_carga.sql

with control as (
  select
    (select count(*) from rma.carga_catalogo_reparaciones) as cargas,
    (select count(*) from rma.clase_reparacion) as clases,
    (select count(*) from rma.variante_reparacion) as variantes,
    (select count(*) from rma.tipo_reparacion where clase_reparacion_id is not null) as tipos_variante,
    (select count(*) from rma.compatibilidad_reparacion where activo) as compatibilidades,
    (select count(*) from (select tipo_reparacion_id, modelo_equipo_id from rma.compatibilidad_reparacion
                            group by 1, 2 having count(*) > 1) d) as compatibilidades_duplicadas,
    (select count(*) from rma.compatibilidad_reparacion x
       join rma.tipo_reparacion t on t.id = x.tipo_reparacion_id
       join rma.clase_reparacion c on c.id = t.clase_reparacion_id
      where c.codigo = 'CR-014' and x.activo) as compatibilidades_boton_home,
    (select count(*) from rma.tipo_reparacion t
       join rma.clase_reparacion c on c.id = t.clase_reparacion_id
       join rma.variante_reparacion v on v.id = t.variante_reparacion_id
      where t.compatibilidad_general = 'MARCAS_NO_APPLE'
        and c.codigo in ('CR-016', 'CR-017') and v.codigo = 'MULTIMARCA') as compatibilidad_general_esperada,
    (select count(*) from rma.tipo_reparacion where compatibilidad_general is not null) as compatibilidad_general,
    (select count(*) from rma.compatibilidad_reparacion x
       join rma.tipo_reparacion t on t.id = x.tipo_reparacion_id
      where t.compatibilidad_general is not null) as filas_de_compatibilidad_general,
    (select count(*) from rma.tipo_reparacion
      where clase_reparacion_id is null and codigo <> 'TR-OTROS') as tipos_sin_categoria,
    (select count(*) from rma.verificar_integridad()) as problemas_integridad,
    (select count(*) from rma.orden) as ordenes,
    (select count(*) from rma.detalle_version) as versiones_trabajos,
    (select count(*) from rma.precio_tipo_modelo) as precios_por_modelo
),
nuevas as (
  -- Combinaciones creadas por la carga: nacieron junto con los Tipos de
  -- nivel 1 (las que ya existían y se vincularon son anteriores).
  select t.* from rma.tipo_reparacion t
   where t.clase_reparacion_id is not null
     and t.creado_en >= (select min(c.creado_en) from rma.clase_reparacion c)
)
select jsonb_pretty(to_jsonb(control) || jsonb_build_object(
  'correcta', cargas >= 1 and clases = 17 and variantes = 3 and tipos_variante = 22
              and compatibilidades = 433 and compatibilidades_duplicadas = 0
              and compatibilidades_boton_home = 1 and problemas_integridad = 0
              and compatibilidad_general_esperada = 2 and compatibilidad_general = 2
              and filas_de_compatibilidad_general = 0
              and (select count(*) from rma.precio_tipo_modelo p join nuevas n on n.id = p.tipo_reparacion_id) = 0
              and (select count(*) from nuevas where puntaje > 0) = 0,
  'carga', (select jsonb_build_object('id', g.id, 'registrado_en', g.registrado_en, 'huella', g.huella,
                                      'usuario', u.codigo, 'resumen', g.resumen)
              from rma.carga_catalogo_reparaciones g join rma.usuario u on u.id = g.usuario_id
             order by g.registrado_en desc limit 1),
  'tipos_vinculados', (
    select coalesce(jsonb_agg(jsonb_build_object(
             'codigo', t.codigo, 'nombre', t.nombre, 'tipo', c.codigo, 'variante', v.codigo,
             'precios_modelo', (select count(*) from rma.precio_tipo_modelo p where p.tipo_reparacion_id = t.id and p.activo),
             'requisitos', (select count(*) from rma.tipo_reparacion_requisito r where r.tipo_reparacion_id = t.id and r.activo),
             'versiones', (select count(*) from rma.detalle_version x where x.tipo_reparacion_id = t.id),
             'compatibilidades', (select count(*) from rma.compatibilidad_reparacion x where x.tipo_reparacion_id = t.id and x.activo)
           ) order by t.codigo), '[]')
      from rma.tipo_reparacion t
      join rma.clase_reparacion c on c.id = t.clase_reparacion_id
      join rma.variante_reparacion v on v.id = t.variante_reparacion_id
     where t.id not in (select id from nuevas))
)) as verificacion
from control;
