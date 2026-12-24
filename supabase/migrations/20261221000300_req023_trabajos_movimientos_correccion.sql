-- Rosario Tecno RMA — Edición administrativa: trabajos y movimientos de
-- inventario por corrección (REQ023, P-51, DEC-AJ-99). M3 de 3.
--
-- 1. rma.detalle:
--    - registrado_por_correccion: el trabajo realizado y no registrado (T-02)
--      nace COMPLETO, sin Ejecución, control ni autorización del cliente, y
--      queda marcado con la edición que lo registró;
--    - cancelacion_origen admite CORRECCION_ADMINISTRATIVA: el trabajo
--      cargado por error (T-03), anulado sin volver al circuito operativo.
-- 2. rma.movimiento_inventario admite CONSUMO_POR_CORRECCION (I-03): el
--    repuesto usado y no registrado, sin Ejecución ni reserva. Baja el físico
--    como un consumo; 16.8: nunca deja el disponible negativo (la misma regla
--    del libro). Solo se inserta en una edición administrativa vigente de la
--    Orden. La devolución de un repuesto (I-01) también se admite ahí.
-- 3. Las vistas del libro (conciliación y saldo por lote) lo restan como un
--    consumo.
--
-- Aditiva: columnas nulas, CHECK ampliados y funciones y vistas reemplazadas
-- con el mismo comportamiento para todo lo existente. No modifica filas.
--
-- Compatibilidad: el backend anterior no escribe estos valores. Una vez que
-- existen, NO los lee (su modelo no conoce CORRECCION_ADMINISTRATIVA ni
-- CONSUMO_POR_CORRECCION): la vuelta atrás después del corte es la revisión
-- de contingencia del backend nuevo con la edición desactivada, que los sigue
-- leyendo (docs/DESPLIEGUE_UAT.md, sección 36). No se revierte.

-- --- 1. Detalles -------------------------------------------------------------

alter table rma.detalle
  add column if not exists registrado_por_correccion text
    references rma.edicion_administrativa (codigo);

comment on column rma.detalle.registrado_por_correccion is
  'REQ023 (T-02): la edición administrativa que registró este trabajo realizado y no registrado (nace COMPLETO, sin Ejecución). Vacío en los demás.';

alter table rma.detalle drop constraint if exists detalle_cancelacion_origen_check;
alter table rma.detalle add constraint detalle_cancelacion_origen_check
  check (cancelacion_origen in (
    'INTERNA', 'RECHAZO_CLIENTE', 'DESISTIMIENTO_CLIENTE', 'DESCARTE_TECNICO',
    'CORRECCION_ADMINISTRATIVA'));

comment on column rma.detalle.cancelacion_origen is 'Por qué se canceló: INTERNA, RECHAZO_CLIENTE, DESISTIMIENTO_CLIENTE, DESCARTE_TECNICO o CORRECCION_ADMINISTRATIVA (REQ023: anulado por la edición administrativa de una Orden entregada); solo en un Detalle CANCELADO.';

-- --- 2. Libro de movimientos -----------------------------------------------

alter table rma.movimiento_inventario drop constraint if exists movimiento_inventario_tipo_check;
alter table rma.movimiento_inventario add constraint movimiento_inventario_tipo_check
  check (tipo in (
    'RESERVA', 'LIBERACION_RESERVA', 'CONSUMO', 'INGRESO', 'AJUSTE_POSITIVO', 'AJUSTE_NEGATIVO',
    'DESPERDICIO', 'DEVOLUCION', 'CONSUMO_POR_CORRECCION'));

alter table rma.movimiento_inventario drop constraint movimiento_vinculos_por_tipo;
alter table rma.movimiento_inventario add constraint movimiento_vinculos_por_tipo check (
  (tipo = 'RESERVA'
     and orden_id is not null and detalle_id is not null
     and movimiento_origen_id is null and motivo_ajuste_id is null)
  or (tipo in ('CONSUMO', 'LIBERACION_RESERVA', 'DESPERDICIO')
     and orden_id is not null and detalle_id is not null and ejecucion_id is not null
     and movimiento_origen_id is not null and motivo_ajuste_id is null)
  or (tipo = 'DEVOLUCION'
     and orden_id is not null and detalle_id is not null
     and movimiento_origen_id is not null and motivo_ajuste_id is null)
  or (tipo = 'CONSUMO_POR_CORRECCION'
     and orden_id is not null and detalle_id is not null and ejecucion_id is null
     and movimiento_origen_id is null and motivo_ajuste_id is null
     and usuario_id is not null)
  or (tipo = 'INGRESO'
     and orden_id is null and detalle_id is null and ejecucion_id is null
     and movimiento_origen_id is null and motivo_ajuste_id is null
     and motivo_texto is not null)
  or (tipo in ('AJUSTE_POSITIVO', 'AJUSTE_NEGATIVO')
     and orden_id is null and detalle_id is null and ejecucion_id is null
     and movimiento_origen_id is null
     and motivo_texto is not null and usuario_id is not null)
);

create or replace function rma.aplicar_movimiento_inventario()
returns trigger
language plpgsql
security definer
set search_path = rma, pg_temp
as $$
declare
  v_insumo rma.insumo%rowtype;
  v_origen rma.movimiento_inventario%rowtype;
  v_cerrado numeric(12, 3);
  v_aplica_a text;
  v_sentido text;
  v_cerrada_orden timestamptz;
  v_fisico numeric(12, 3);
  v_reservado numeric(12, 3);
  v_signo integer;
  v_saldo_lote numeric(12, 3);
  v_en_lotes numeric(12, 3);
begin
  select * into v_insumo from rma.insumo where id = new.insumo_id for no key update;

  if exists (select 1 from rma.movimiento_inventario where codigo = new.codigo) then
    raise exception 'El movimiento % ya existe. El libro no admite ON CONFLICT: un reintento se resuelve con la clave de idempotencia de la acción.', new.codigo
      using errcode = 'unique_violation';
  end if;

  if new.orden_id is not null then
    select cerrada_en into v_cerrada_orden from rma.orden where id = new.orden_id;
    -- REQ023: en la edicion administrativa de esa Orden, solo la devolucion
    -- de un repuesto (I-01) y el repuesto usado y no registrado (I-03).
    if v_cerrada_orden is not null
       and not (new.tipo in ('DEVOLUCION', 'CONSUMO_POR_CORRECCION')
                and rma.override_vigente(new.orden_id)) then
      raise exception 'La Orden está cerrada: no admite movimientos de inventario.'
        using errcode = 'restrict_violation';
    end if;
  end if;

  if new.tipo in ('RESERVA', 'INGRESO', 'AJUSTE_POSITIVO') and not v_insumo.activo then
    raise exception 'El insumo % está inactivo: no admite reservas ni ingresos nuevos.', v_insumo.codigo
      using errcode = 'check_violation';
  end if;

  if new.tipo in ('CONSUMO', 'LIBERACION_RESERVA', 'DESPERDICIO') then
    select * into v_origen from rma.movimiento_inventario where id = new.movimiento_origen_id;
    if v_origen.tipo <> 'RESERVA'
       or v_origen.orden_id <> new.orden_id
       or v_origen.detalle_id <> new.detalle_id then
      raise exception 'Un % debe cerrar una RESERVA del mismo insumo, Orden y Detalle.', new.tipo
        using errcode = 'check_violation';
    end if;
    select coalesce(sum(cantidad), 0) into v_cerrado
      from rma.movimiento_inventario
     where movimiento_origen_id = v_origen.id
       and tipo in ('CONSUMO', 'LIBERACION_RESERVA', 'DESPERDICIO');
    if v_cerrado + new.cantidad > v_origen.cantidad then
      raise exception 'La reserva % tiene pendiente %, menos que % de %.',
        v_origen.codigo, v_origen.cantidad - v_cerrado, new.cantidad, new.tipo
        using errcode = 'check_violation';
    end if;
  elsif new.tipo = 'DEVOLUCION' then
    select * into v_origen from rma.movimiento_inventario where id = new.movimiento_origen_id;
    -- REQ023 (P2-47): tambien un CONSUMO_POR_CORRECCION, para corregir otra
    -- vez una correccion administrativa.
    if v_origen.tipo not in ('CONSUMO', 'CONSUMO_POR_CORRECCION')
       or v_origen.insumo_id <> new.insumo_id
       or v_origen.orden_id <> new.orden_id
       or v_origen.detalle_id <> new.detalle_id then
      raise exception 'Una DEVOLUCION debe referenciar un CONSUMO o un CONSUMO_POR_CORRECCION del mismo insumo, Orden y Detalle.'
        using errcode = 'check_violation';
    end if;
    if new.lote_id is distinct from v_origen.lote_id then
      raise exception 'Una DEVOLUCION vuelve al mismo lote del CONSUMO que devuelve.'
        using errcode = 'check_violation';
    end if;
    select coalesce(sum(cantidad), 0) into v_cerrado
      from rma.movimiento_inventario
     where movimiento_origen_id = v_origen.id and tipo = 'DEVOLUCION';
    if v_cerrado + new.cantidad > v_origen.cantidad then
      raise exception 'La devolución supera lo consumido en % menos lo ya devuelto.', v_origen.codigo
        using errcode = 'check_violation';
    end if;
  elsif new.tipo = 'CONSUMO_POR_CORRECCION' then
    -- REQ023 (I-03): sin Ejecucion ni reserva, solo en una edicion
    -- administrativa de la Orden.
    if not rma.override_vigente(new.orden_id) then
      raise exception 'Un CONSUMO_POR_CORRECCION solo se registra en la edición administrativa de la Orden.'
        using errcode = 'restrict_violation';
    end if;
  elsif new.tipo in ('AJUSTE_POSITIVO', 'AJUSTE_NEGATIVO') then
    select aplica_a into v_aplica_a from rma.motivo_ajuste where id = new.motivo_ajuste_id;
    v_sentido := case new.tipo when 'AJUSTE_POSITIVO' then 'POSITIVO' else 'NEGATIVO' end;
    if v_aplica_a not in ('AMBOS', v_sentido) then
      raise exception 'El motivo elegido no aplica a un %.', new.tipo using errcode = 'check_violation';
    end if;
  end if;

  -- DEC-MI-10: lotes.
  v_signo := case
    when new.tipo in ('INGRESO', 'AJUSTE_POSITIVO', 'DEVOLUCION') then 1
    when new.tipo in ('CONSUMO', 'CONSUMO_POR_CORRECCION', 'DESPERDICIO', 'AJUSTE_NEGATIVO') then -1
    else 0 end;
  if new.lote_id is not null and v_insumo.control = 'SIN_LOTE' then
    raise exception 'El insumo % no se controla por lote.', v_insumo.codigo
      using errcode = 'check_violation';
  end if;
  if new.tipo = 'INGRESO' and v_insumo.control <> 'SIN_LOTE' and new.lote_id is null then
    raise exception 'El insumo % se controla por lote o serie: el ingreso nombra su lote.', v_insumo.codigo
      using errcode = 'check_violation';
  end if;
  if new.lote_id is not null and v_signo <> 0 then
    select coalesce(sum(case
      when tipo in ('INGRESO', 'AJUSTE_POSITIVO', 'DEVOLUCION') then cantidad
      when tipo in ('CONSUMO', 'CONSUMO_POR_CORRECCION', 'DESPERDICIO', 'AJUSTE_NEGATIVO') then -cantidad
      else 0 end), 0)
      into v_saldo_lote
      from rma.movimiento_inventario where lote_id = new.lote_id;
    v_saldo_lote := v_saldo_lote + v_signo * new.cantidad;
    if v_saldo_lote < 0 then
      raise exception 'El lote no alcanza: quedaría en %.', v_saldo_lote
        using errcode = 'check_violation';
    end if;
    if v_saldo_lote > 1 and exists (select 1 from rma.lote_insumo where id = new.lote_id and serie) then
      raise exception 'Una unidad serializada no puede estar más de una vez en stock.'
        using errcode = 'check_violation';
    end if;
  end if;

  v_fisico := v_insumo.stock_fisico;
  v_reservado := v_insumo.stock_reservado;
  case new.tipo
    when 'RESERVA' then v_reservado := v_reservado + new.cantidad;
    when 'LIBERACION_RESERVA' then v_reservado := v_reservado - new.cantidad;
    when 'CONSUMO' then v_fisico := v_fisico - new.cantidad; v_reservado := v_reservado - new.cantidad;
    when 'DESPERDICIO' then v_fisico := v_fisico - new.cantidad; v_reservado := v_reservado - new.cantidad;
    when 'CONSUMO_POR_CORRECCION' then v_fisico := v_fisico - new.cantidad;
    when 'DEVOLUCION' then v_fisico := v_fisico + new.cantidad;
    when 'INGRESO' then v_fisico := v_fisico + new.cantidad;
    when 'AJUSTE_POSITIVO' then v_fisico := v_fisico + new.cantidad;
    when 'AJUSTE_NEGATIVO' then v_fisico := v_fisico - new.cantidad;
  end case;

  if v_fisico < v_reservado then
    raise exception 'El movimiento dejaría el stock físico de % en % con % reservado: el disponible no puede ser negativo. Regularizá antes las reservas.',
      v_insumo.codigo, v_fisico, v_reservado
      using errcode = 'check_violation';
  end if;

  -- El stock sin lote identificado (físico menos lotes) nunca queda negativo.
  if v_signo <> 0 and v_insumo.control <> 'SIN_LOTE' then
    select coalesce(sum(case
      when tipo in ('INGRESO', 'AJUSTE_POSITIVO', 'DEVOLUCION') then cantidad
      when tipo in ('CONSUMO', 'CONSUMO_POR_CORRECCION', 'DESPERDICIO', 'AJUSTE_NEGATIVO') then -cantidad
      else 0 end), 0)
      into v_en_lotes
      from rma.movimiento_inventario
     where insumo_id = new.insumo_id and lote_id is not null;
    if new.lote_id is not null then
      v_en_lotes := v_en_lotes + v_signo * new.cantidad;
    end if;
    if v_fisico < v_en_lotes then
      raise exception 'El stock sin lote identificado de % quedaría negativo: elegí el lote.', v_insumo.codigo
        using errcode = 'check_violation';
    end if;
  end if;

  new.stock_fisico_anterior := v_insumo.stock_fisico;
  new.stock_fisico_resultante := v_fisico;
  new.stock_reservado_resultante := v_reservado;

  update rma.insumo
     set stock_fisico = v_fisico, stock_reservado = v_reservado
   where id = new.insumo_id;

  return new;
end;
$$;

comment on function rma.aplicar_movimiento_inventario() is
  'Valida el vínculo de origen de cada movimiento y aplica su efecto en los saldos y en los lotes (DEC-MI-10). En una Orden cerrada solo admite la devolución y el consumo por corrección dentro de una edición administrativa vigente (REQ023).';


-- --- 3. Vistas del libro -----------------------------------------------------

create or replace view rma.v_saldo_lote as
select
  l.id as lote_id,
  l.insumo_id,
  l.numero,
  l.serie,
  coalesce(sum(case
    when m.tipo in ('INGRESO', 'AJUSTE_POSITIVO', 'DEVOLUCION') then m.cantidad
    when m.tipo in ('CONSUMO', 'CONSUMO_POR_CORRECCION', 'DESPERDICIO', 'AJUSTE_NEGATIVO') then -m.cantidad
    else 0 end), 0) as saldo
from rma.lote_insumo l
left join rma.movimiento_inventario m on m.lote_id = l.id
group by l.id;

create or replace view rma.v_conciliacion_inventario as
with libro as (
  select
    insumo_id,
    sum(case
          when tipo in ('INGRESO', 'AJUSTE_POSITIVO', 'DEVOLUCION') then cantidad
          when tipo in ('CONSUMO', 'CONSUMO_POR_CORRECCION', 'DESPERDICIO', 'AJUSTE_NEGATIVO') then -cantidad
          else 0
        end) as fisico,
    sum(case
          when tipo = 'RESERVA' then cantidad
          when tipo in ('CONSUMO', 'LIBERACION_RESERVA', 'DESPERDICIO') then -cantidad
          else 0
        end) as reservado
  from rma.movimiento_inventario
  group by insumo_id
)
select
  i.id as insumo_id,
  i.codigo,
  i.stock_fisico,
  coalesce(l.fisico, 0) as stock_fisico_libro,
  i.stock_reservado,
  coalesce(l.reservado, 0) as stock_reservado_libro,
  i.stock_fisico = coalesce(l.fisico, 0) and i.stock_reservado = coalesce(l.reservado, 0) as concilia
from rma.insumo i
left join libro l on l.insumo_id = i.id;

comment on column rma.v_conciliacion_inventario.stock_fisico_libro is 'Stock físico según el libro: ingresos, ajustes positivos y devoluciones menos consumos (también por corrección, REQ023), desperdicios y ajustes negativos.';
