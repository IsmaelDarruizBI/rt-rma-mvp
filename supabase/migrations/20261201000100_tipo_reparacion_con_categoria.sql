-- Rosario Tecno RMA — DEC-AJ-45: todo Tipo de Reparación operativo pertenece
-- a una Categoría de Reparación (CR → Variante → Modelo).
--
-- Aditiva e idempotente. No modifica ninguna fila existente.
--
-- Por qué un trigger y no NOT NULL ni un CHECK:
--
--   * `TR-OTROS` (el trabajo «Otros», reservado) no tiene categoría por
--     diseño: el CHECK `tipo_reparacion_otros_sin_clase` lo exige.
--   * Los entornos con datos anteriores tienen Tipos heredados, sin
--     categoría, que conservan historial (en `rma_validacion`, TR-001 con
--     versiones de trabajos de Órdenes). NOT NULL o un CHECK validado
--     romperían esos datos, y un CHECK `NOT VALID` también rechazaría
--     cualquier UPDATE de esas filas (por ejemplo, desactivarlas).
--
-- Regla (trigger `tipo_reparacion_exige_categoria`):
--
--   1. INSERT: un Tipo nuevo lleva su categoría (y su Variante, por el CHECK
--      `tipo_reparacion_clasificacion_completa`), salvo `TR-OTROS`.
--   2. UPDATE: un Tipo con categoría no la pierde.
--   3. Transición: un heredado que ya existe se puede seguir editando o
--      desactivando hasta que se depure (DEC-AJ-42) o se vincule a su
--      combinación (DEC-AJ-38); nunca se crea uno nuevo.
--
-- Datos anteriores: las cargas de desarrollo y las pruebas que reproducen una
-- base anterior insertan heredados dentro de una transacción marcada con
-- `set_config('rma.tipo_sin_categoria', 'datos_anteriores', ...)`. La
-- aplicación nunca la marca. Mismo patrón que `rma.borrado_catalogo` y
-- `rma.depuracion_tipo`.
--
-- Una Categoría o una Variante no se borran mientras un Tipo las referencie:
-- las claves foráneas, sin cascada, y los triggers `*_sin_borrado` lo
-- impiden. Desactivar una categoría no deja huérfanos sus Tipos: dejan de
-- ofrecerse.
--
-- Cierre de la transición (posterior, con su propia migración): cuando
-- ningún entorno tenga heredados, un CHECK validado
-- `codigo = 'TR-OTROS' or clase_reparacion_id is not null`.

create or replace function rma.exigir_categoria_tipo_reparacion()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if new.codigo = 'TR-OTROS' or new.clase_reparacion_id is not null then
    return new;
  end if;
  if tg_op = 'INSERT' then
    if coalesce(current_setting('rma.tipo_sin_categoria', true), '') = 'datos_anteriores' then
      return new;
    end if;
    raise exception 'El Tipo de Reparación % no tiene Categoría: se crea desde su Categoría (CR) y su Variante.', new.codigo
      using errcode = 'check_violation';
  end if;
  if old.clase_reparacion_id is not null then
    raise exception 'El Tipo de Reparación % no puede quedar sin su Categoría (CR).', new.codigo
      using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

comment on function rma.exigir_categoria_tipo_reparacion() is
  'DEC-AJ-45: un Tipo de Reparación nuevo lleva su Categoría (salvo TR-OTROS) y uno con Categoría no la pierde. Los heredados existentes se conservan (transición); solo los datos anteriores marcados con rma.tipo_sin_categoria = datos_anteriores insertan uno.';

revoke all on function rma.exigir_categoria_tipo_reparacion() from public;

drop trigger if exists tipo_reparacion_exige_categoria on rma.tipo_reparacion;
create trigger tipo_reparacion_exige_categoria
  before insert or update on rma.tipo_reparacion
  for each row execute function rma.exigir_categoria_tipo_reparacion();

-- Los Tipos sin Categoría (heredados), para la verificación de cada entorno:
-- en UAT 1, después de la inicialización, ninguno.
create or replace view rma.v_tipo_reparacion_sin_categoria as
select t.codigo, t.nombre, t.activo
  from rma.tipo_reparacion t
 where t.clase_reparacion_id is null
   and t.codigo <> 'TR-OTROS';

comment on view rma.v_tipo_reparacion_sin_categoria is
  'DEC-AJ-45: Tipos de Reparación heredados (sin Categoría), salvo TR-OTROS. En una base inicializada para UAT 1 está vacía.';

comment on column rma.v_tipo_reparacion_sin_categoria.codigo is 'Código del Tipo heredado (TR-…).';
comment on column rma.v_tipo_reparacion_sin_categoria.nombre is 'Nombre del Tipo heredado.';
comment on column rma.v_tipo_reparacion_sin_categoria.activo is 'Si el Tipo heredado sigue vigente («Pendientes de migrar») o está inactivo.';

revoke all on rma.v_tipo_reparacion_sin_categoria from public;
grant select on rma.v_tipo_reparacion_sin_categoria to rma_backend;
