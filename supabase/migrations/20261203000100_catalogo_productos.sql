-- Rosario Tecno RMA — Catálogo de productos v2 (DEC-AJ-51 a 54).
--
-- El insumo (rma.insumo, código INS-NNN) pasa a ser el Producto maestro,
-- con una Clase obligatoria: REPUESTO, INSUMO o HERRAMIENTA. Sigue siendo
-- un SKU real con su stock, lotes, costos y movimientos (DEC-AJ-14): nada
-- de eso cambia ni se migra. Se agrega:
--   * `categoria_insumo.clase`: cada Categoría (y sus subcategorías) es de
--     una Clase, fija después del alta. Reemplaza al «tipo de repuesto /
--     familia». El mismo nombre puede repetirse solo en otra Clase;
--   * `insumo.clase`, `insumo.marca_equipo` (solo Repuestos: con marca y sin
--     modelos, sirve para todos los modelos de esa marca) e
--     `insumo.heredado` (los productos que existían antes de esta versión:
--     el catálogo heredado que reemplaza VAL-41);
--   * la Categoría de un producto es de su misma Clase;
--   * `insumo_compatibilidad.estado`: APROBADA (cuenta para elegir la
--     pieza) o PENDIENTE (compatibilidad compartida en revisión: se
--     conserva, pero no se ofrece);
--   * solo los Repuestos participan de las reparaciones: compatibilidades,
--     insumos previstos de un Tipo, requisitos (por Categoría), piezas
--     elegidas y reservas. Insumos y Herramientas registran compras e
--     ingresos, pero no se reservan ni se descuentan por Detalle;
--   * causa RECLASIFICACION en `detalle_pieza`: la elección de una pieza
--     que dejó de ser Repuesto se anula (append-only, como las demás).
--
-- Los datos existentes quedan como REPUESTO, con su categoría y sus
-- compatibilidades (aprobadas), y marcados como heredados. Ningún
-- movimiento, lote, compra, reserva ni consumo cambia.

-- ---------------------------------------------------------------------------
-- Clase de las categorías
-- ---------------------------------------------------------------------------
alter table rma.categoria_insumo
  add column if not exists clase text not null default 'REPUESTO';
alter table rma.categoria_insumo drop constraint if exists categoria_insumo_clase;
alter table rma.categoria_insumo add constraint categoria_insumo_clase
  check (clase in ('REPUESTO', 'INSUMO', 'HERRAMIENTA'));

-- El mismo nombre no se repite dentro de una Clase (entre categorías, o
-- entre las subcategorías de una categoría), sin distinguir mayúsculas.
drop index if exists rma.categoria_insumo_nombre_unico;
create unique index if not exists categoria_insumo_nombre_unico
  on rma.categoria_insumo (clase, padre_id, lower(btrim(nombre))) nulls not distinct;
create index if not exists categoria_insumo_por_clase on rma.categoria_insumo (clase);

create or replace function rma.categoria_insumo_clase_coherente()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if tg_op = 'UPDATE' and new.clase is distinct from old.clase then
    raise exception 'La clase de la categoría % no cambia: da de alta otra.', old.codigo
      using errcode = 'check_violation';
  end if;
  if new.padre_id is not null and not exists (
    select 1 from rma.categoria_insumo p where p.id = new.padre_id and p.clase = new.clase
  ) then
    raise exception 'La subcategoría % tiene que ser de la clase de su categoría.', new.codigo
      using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

drop trigger if exists categoria_insumo_clase_coherente on rma.categoria_insumo;
create trigger categoria_insumo_clase_coherente before insert or update on rma.categoria_insumo
  for each row execute function rma.categoria_insumo_clase_coherente();

comment on column rma.categoria_insumo.clase is
  'Clase de la categoría (DEC-AJ-51): REPUESTO, INSUMO o HERRAMIENTA. Fija después del alta; las subcategorías tienen la de su categoría. Solo se asigna a productos de su misma Clase.';

grant insert (clase) on rma.categoria_insumo to rma_backend;

-- ---------------------------------------------------------------------------
-- Clase, marca del equipo y origen de los productos
-- ---------------------------------------------------------------------------
alter table rma.insumo
  add column if not exists clase text not null default 'REPUESTO',
  add column if not exists marca_equipo text,
  -- Los productos que ya existen son el catálogo heredado; los nuevos no.
  add column if not exists heredado boolean not null default true;
alter table rma.insumo alter column heredado set default false;

alter table rma.insumo drop constraint if exists insumo_clase;
alter table rma.insumo add constraint insumo_clase
  check (clase in ('REPUESTO', 'INSUMO', 'HERRAMIENTA'));
alter table rma.insumo drop constraint if exists insumo_marca_equipo;
alter table rma.insumo add constraint insumo_marca_equipo check (
  marca_equipo is null or (btrim(marca_equipo) <> '' and clase = 'REPUESTO')
);
create index if not exists insumo_por_clase on rma.insumo (clase);

create or replace function rma.insumo_clase_coherente()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if new.categoria_id is not null and not exists (
    select 1 from rma.categoria_insumo c where c.id = new.categoria_id and c.clase = new.clase
  ) then
    raise exception 'La categoría del producto % no es de la clase %.', new.clave, new.clase
      using errcode = 'check_violation';
  end if;
  if tg_op = 'UPDATE' and new.clase <> 'REPUESTO' and old.clase = 'REPUESTO' and exists (
    select 1 from rma.insumo_compatibilidad x where x.insumo_id = new.id
  ) then
    raise exception 'El producto % deja de ser Repuesto: primero se quitan sus compatibilidades.', new.clave
      using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

drop trigger if exists insumo_clase_coherente on rma.insumo;
create trigger insumo_clase_coherente before insert or update of clase, categoria_id on rma.insumo
  for each row execute function rma.insumo_clase_coherente();

comment on column rma.insumo.clase is
  'Clase del producto (DEC-AJ-51): REPUESTO (se reserva y consume por Detalle de Reparación), INSUMO o HERRAMIENTA (compras e ingresos; sin descuentos automáticos por Detalle). Se puede cambiar aun con historial (DEC-AJ-53): el historial se conserva y las reglas nuevas rigen desde el cambio.';
comment on column rma.insumo.marca_equipo is
  'Solo Repuestos: la marca del equipo (Apple, Samsung…). Sin modelos compatibles, el repuesto sirve para todos los modelos de esa marca; con modelos, solo para esos (DEC-AJ-52).';
comment on column rma.insumo.heredado is
  'Verdadero en los productos que existían antes del catálogo de productos v2: el catálogo heredado que reemplaza la depuración VAL-41. No lo cambia el backend.';

grant update (clase, marca_equipo) on rma.insumo to rma_backend;

-- ---------------------------------------------------------------------------
-- Compatibilidades aprobadas y pendientes (solo Repuestos)
-- ---------------------------------------------------------------------------
alter table rma.insumo_compatibilidad
  add column if not exists estado text not null default 'APROBADA';
alter table rma.insumo_compatibilidad drop constraint if exists insumo_compatibilidad_estado;
alter table rma.insumo_compatibilidad add constraint insumo_compatibilidad_estado
  check (estado in ('APROBADA', 'PENDIENTE'));

comment on column rma.insumo_compatibilidad.estado is
  'APROBADA: cuenta para elegir la pieza. PENDIENTE: compatibilidad compartida en revisión (DEC-AJ-52); se conserva, pero no se ofrece. Cada cambio se audita (entidad INSUMO, campos compatibilidad y compatibilidad_pendiente).';

grant update (estado) on rma.insumo_compatibilidad to rma_backend;

create or replace function rma.exigir_repuesto()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
declare
  v_insumo uuid;
  v_clase text;
begin
  if tg_table_name = 'tipo_reparacion_requisito' then
    select clase into v_clase from rma.categoria_insumo where id = new.categoria_id;
    if v_clase is distinct from 'REPUESTO' then
      raise exception 'Un requisito de reparación es una categoría de Repuestos.'
        using errcode = 'check_violation';
    end if;
    return new;
  end if;
  if tg_table_name = 'movimiento_inventario' then
    -- Solo la reserva (y lo que de ella deriva) es por Detalle.
    if new.tipo <> 'RESERVA' then
      return new;
    end if;
  end if;
  v_insumo := new.insumo_id;
  if v_insumo is null then
    return new;
  end if;
  select clase into v_clase from rma.insumo where id = v_insumo;
  if v_clase is distinct from 'REPUESTO' then
    raise exception 'Solo un Repuesto % (y no un producto de clase %).',
      case tg_table_name
        when 'insumo_compatibilidad' then 'tiene modelos compatibles'
        when 'tipo_reparacion_insumo' then 'se prevé en un Tipo de Reparación'
        when 'detalle_pieza' then 'se elige como pieza de un trabajo'
        else 'se reserva para un Detalle de Reparación'
      end, v_clase
      using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

comment on function rma.exigir_repuesto() is
  'DEC-AJ-54: solo los Repuestos participan de las reparaciones (compatibilidades, insumos previstos, requisitos, piezas elegidas y reservas). Insumos y Herramientas no se descuentan automáticamente por Detalle.';

drop trigger if exists insumo_compatibilidad_solo_repuestos on rma.insumo_compatibilidad;
create trigger insumo_compatibilidad_solo_repuestos before insert or update on rma.insumo_compatibilidad
  for each row execute function rma.exigir_repuesto();
drop trigger if exists tipo_reparacion_insumo_solo_repuestos on rma.tipo_reparacion_insumo;
create trigger tipo_reparacion_insumo_solo_repuestos before insert or update on rma.tipo_reparacion_insumo
  for each row execute function rma.exigir_repuesto();
drop trigger if exists tipo_reparacion_requisito_solo_repuestos on rma.tipo_reparacion_requisito;
create trigger tipo_reparacion_requisito_solo_repuestos before insert on rma.tipo_reparacion_requisito
  for each row execute function rma.exigir_repuesto();
drop trigger if exists detalle_pieza_solo_repuestos on rma.detalle_pieza;
create trigger detalle_pieza_solo_repuestos before insert on rma.detalle_pieza
  for each row execute function rma.exigir_repuesto();
drop trigger if exists movimiento_reserva_solo_repuestos on rma.movimiento_inventario;
create trigger movimiento_reserva_solo_repuestos before insert on rma.movimiento_inventario
  for each row execute function rma.exigir_repuesto();

-- ---------------------------------------------------------------------------
-- Anulación de una pieza elegida que dejó de ser Repuesto
-- ---------------------------------------------------------------------------
alter table rma.detalle_pieza drop constraint if exists detalle_pieza_causa_check;
alter table rma.detalle_pieza add constraint detalle_pieza_causa_check check (causa in (
  'AUTOMATICA', 'ELECCION', 'SUSTITUCION', 'CAMBIO_MODELO', 'REDEFINICION', 'RECLASIFICACION'
));
alter table rma.detalle_pieza drop constraint if exists detalle_pieza_anulacion;
alter table rma.detalle_pieza add constraint detalle_pieza_anulacion check (
  insumo_id is not null or causa in ('CAMBIO_MODELO', 'REDEFINICION', 'RECLASIFICACION')
);

comment on column rma.detalle_pieza.causa is 'AUTOMATICA (una sola pieza compatible y activa), ELECCION (primera elección de una persona), SUSTITUCION (cambio con motivo; con la pieza reservada, la liberación y la reserva nueva van en la misma operación), CAMBIO_MODELO (la pieza dejó de ser compatible con el modelo del equipo), REDEFINICION (el trabajo pasó a otro tipo) o RECLASIFICACION (el producto dejó de ser Repuesto, DEC-AJ-53; se anula antes de empezar el trabajo).';
