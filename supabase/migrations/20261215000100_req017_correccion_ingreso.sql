-- Rosario Tecno RMA — REQ017 (F1, DEC-AJ-90): con la recepción confirmada,
-- Recepción, Coordinación RMA y Administración corrigen la falla declarada,
-- el estado físico y las observaciones del ingreso hasta la entrega, con
-- motivo (cierra ABI-41).
--
-- Antes, rma.recepcion_decidida_no_cambia rechazaba cualquier cambio de la
-- fila una vez decidida la custodia. Desde ahora, con la recepción
-- CONFIRMADA solo pueden cambiar estado_fisico y observaciones (y
-- modificado_en, que pone el trigger). Todo lo demás sigue igual:
--
--   - la decisión de custodia (confirmación o «no recibido») no cambia;
--   - una recepción «no recibida» no cambia en nada;
--   - la fila no se borra;
--   - el valor anterior queda en rma.recepcion_version (inmutable), que el
--     backend inserta en la misma transacción, con el motivo y cada dato
--     anterior y nuevo. La falla declarada está en rma.orden, sin cambios.
--
-- Compatible con el backend anterior (vuelta atrás): nunca intenta cambiar
-- una recepción confirmada, así que el trigger nuevo no lo afecta. No cambia
-- tablas, columnas ni datos. Idempotente (create or replace).

create or replace function rma.recepcion_decidida_no_cambia()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
declare
  v_comparable rma.recepcion;
begin
  if tg_op = 'DELETE' then
    raise exception 'La recepción de una Orden no se borra.' using errcode = 'restrict_violation';
  end if;
  if old.no_recibido_en is not null then
    raise exception 'La custodia ya se decidió: los datos de recepción no se corrigen; se agregan notas.'
      using errcode = 'restrict_violation';
  end if;
  if old.confirmada_en is not null then
    -- REQ017 (F1): solo el estado físico y las observaciones.
    v_comparable := new;
    v_comparable.estado_fisico := old.estado_fisico;
    v_comparable.observaciones := old.observaciones;
    v_comparable.modificado_en := old.modificado_en;
    if v_comparable is distinct from old then
      raise exception 'La recepción ya se confirmó: solo se corrigen el estado físico y las observaciones del equipo.'
        using errcode = 'restrict_violation';
    end if;
  end if;
  new.modificado_en := now();
  return new;
end;
$$;

comment on function rma.recepcion_decidida_no_cambia() is
  'Impide borrar la recepción y corregirla una vez decidida la custodia. REQ017 (F1): con la recepción confirmada, solo cambian el estado físico y las observaciones (la versión anterior queda en recepcion_version); una recepción no recibida no cambia.';

comment on table rma.recepcion_version is
  'Datos del ingreso y del equipo reemplazados por una corrección: antes de decidir la custodia y, con la recepción confirmada, las correcciones del equipo (REQ005.1, DEC-AJ-06) y de la falla, el estado físico y las observaciones (REQ017).';
