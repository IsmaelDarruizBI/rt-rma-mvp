-- Lo que se PERDERÍA al restaurar un respaldo: de SOLO LECTURA, antes de
-- decidir una restauración del UAT (docs/DESPLIEGUE_UAT.md, sección 13.2).
--
-- «corte» es la hora del respaldo (el «creado» de su manifiesto, en UTC).
-- Se cambia en una copia del archivo, sin tocar el versionado. Sin cambiar,
-- cuenta todo desde el año 2000: informa de más, nunca de menos.
--
-- Una sola consulta SELECT: no escribe nada. Por cada tabla de rma:
--   - total de filas;
--   - «nuevas»: filas creadas o registradas después del corte (la primera
--     columna de tiempo de alta que tenga la tabla);
--   - «modificadas»: filas existentes cambiadas después del corte
--     (modificado_en o actualizado_en, si la tabla lo tiene).
-- Las tablas sin columna de tiempo se listan aparte: su total se compara con
-- el del manifiesto del respaldo. Además: las Órdenes, fotos (sus claves del
-- bucket, que la restauración no borra) y usuarios posteriores, y las
-- Órdenes que hoy bloquean la vuelta atrás a la versión anterior.
--
-- Requiere autorización explícita para cada ejecución. Uso:
--
--   npx -y supabase@3.1.0 db query --yes --remote=<ref> \
--     --file <copia de 04_posteriores_al_respaldo.sql con el corte>

with parametros as (
  select timestamptz '2000-01-01 00:00:00+00' as corte
),
tablas as (
  select c.relname as tabla,
         (select p.nombre
            from unnest(array['creado_en', 'creada_en', 'registrado_en', 'registrada_en',
                              'ocurrido_en', 'ocurrida_en', 'emitido_en', 'definida_en',
                              'elegida_en', 'confirmado_en', 'inicio', 'otorgado_en',
                              'excepcion_en', 'autorizado_en', 'iniciada_en'])
                 with ordinality p(nombre, orden)
            join pg_attribute a on a.attrelid = c.oid and a.attname = p.nombre and not a.attisdropped
           order by p.orden limit 1) as alta,
         (select p.nombre
            from unnest(array['modificado_en', 'actualizado_en']) with ordinality p(nombre, orden)
            join pg_attribute a on a.attrelid = c.oid and a.attname = p.nombre and not a.attisdropped
           order by p.orden limit 1) as cambio
    from pg_class c join pg_namespace n on n.oid = c.relnamespace
   where n.nspname = 'rma' and c.relkind = 'r'
),
conteos as (
  select t.tabla, t.alta, t.cambio,
         (xpath('/row/n/text()', query_to_xml(format('select count(*) as n from rma.%I', t.tabla),
                false, true, '')))[1]::text::bigint as total,
         case when t.alta is not null then
           (xpath('/row/n/text()', query_to_xml(format('select count(*) as n from rma.%I where %I > %L',
                  t.tabla, t.alta, p.corte), false, true, '')))[1]::text::bigint end as nuevas,
         case when t.cambio is not null then
           (xpath('/row/n/text()', query_to_xml(format('select count(*) as n from rma.%I where %I > %L',
                  t.tabla, t.cambio, p.corte), false, true, '')))[1]::text::bigint end as modificadas
    from tablas t, parametros p
)
select jsonb_pretty(jsonb_build_object(
  'corte', (select corte from parametros),
  'tablas_con_cambios', (
    select coalesce(jsonb_agg(jsonb_build_object('tabla', tabla, 'total', total, 'nuevas', nuevas,
                                                 'modificadas', modificadas) order by tabla), '[]')
      from conteos where coalesce(nuevas, 0) > 0 or coalesce(modificadas, 0) > 0),
  'sin_columna_de_tiempo', (
    select coalesce(jsonb_agg(jsonb_build_object('tabla', tabla, 'total', total) order by tabla), '[]')
      from conteos where alta is null and cambio is null),
  'ordenes_posteriores', (
    select coalesce(jsonb_agg(o.codigo order by o.codigo), '[]')
      from rma.orden o, parametros p where o.creada_en > p.corte),
  'fotos_posteriores', (
    select coalesce(jsonb_agg(f.objeto_clave order by f.objeto_clave), '[]')
      from rma.foto f, parametros p where f.registrada_en > p.corte),
  'usuarios_posteriores', (
    select coalesce(jsonb_agg(u.codigo order by u.codigo), '[]')
      from rma.usuario u, parametros p where u.creado_en > p.corte),
  'bloquean_vuelta_atras', (
    select coalesce(jsonb_agg(distinct o.codigo), '[]')
      from rma.decision_cliente dc
      join rma.detalle_version dv on dv.id = dc.detalle_version_id
      join rma.detalle d on d.id = dv.detalle_id
      join rma.orden o on o.id = d.orden_id
     where dc.origen = 'TRABAJO_DE_RECEPCION')
)) as posteriores
from parametros;
