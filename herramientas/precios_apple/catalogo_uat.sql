-- Rosario Tecno RMA — Instantánea del catálogo para normalizar los precios
-- Apple (herramientas/precios_apple/README.md). SOLO LECTURA: no escribe nada.
--
-- Devuelve un único JSON con los modelos, los Tipos de Reparación (con su
-- Tipo de nivel 1, su Variante, sus precios por modelo vigentes y sus
-- compatibilidades activas) y la fecha de la extracción. Se ejecuta con
-- `supabase db query --read-only` y el resultado se guarda fuera del
-- repositorio, junto con los demás archivos de entrada.

select json_build_object(
  'extraido_en', now(),
  'migraciones', (select count(*) from supabase_migrations.schema_migrations),
  'modelos', (
    select coalesce(json_agg(json_build_object(
      'codigo', m.codigo,
      'marca', m.marca,
      'modelo', m.modelo,
      'variante', m.variante,
      'activo', m.activo
    ) order by m.codigo), '[]'::json)
    from rma.modelo_equipo m
  ),
  'tipos', (
    select coalesce(json_agg(json_build_object(
      'codigo', t.codigo,
      'nombre', t.nombre,
      'activo', t.activo,
      'precio_por_modelo', t.precio_por_modelo,
      'clase_codigo', c.codigo,
      'clase_nombre', c.nombre,
      'clase_activa', coalesce(c.activo, true),
      'variante_codigo', v.codigo,
      'variante_nombre', v.nombre,
      'alcance_marca', v.alcance_marca,
      'precios', (
        select coalesce(json_object_agg(mp.codigo, p.precio::text), '{}'::json)
        from rma.precio_tipo_modelo p
        join rma.modelo_equipo mp on mp.id = p.modelo_equipo_id
        where p.tipo_reparacion_id = t.id and p.activo
      ),
      'compatibles', (
        select coalesce(json_agg(mc.codigo order by mc.codigo), '[]'::json)
        from rma.compatibilidad_reparacion x
        join rma.modelo_equipo mc on mc.id = x.modelo_equipo_id
        where x.tipo_reparacion_id = t.id and x.activo
      )
    ) order by t.codigo), '[]'::json)
    from rma.tipo_reparacion t
    left join rma.clase_reparacion c on c.id = t.clase_reparacion_id
    left join rma.variante_reparacion v on v.id = t.variante_reparacion_id
  )
) as catalogo;
