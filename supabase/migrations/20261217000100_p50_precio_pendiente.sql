-- Rosario Tecno RMA — P-50 (REQ007.6, DEC-AJ-96): el precio no es condición
-- del ingreso.
--
-- El precio indefinido se sigue guardando como hasta ahora: origen PENDIENTE
-- con importe 0, que no es un precio (el CHECK de `detalle_version` ya lo
-- exige). Esta migración no agrega columnas ni tablas y no cambia datos:
--
--   * `v_orden_saldo`: en una Orden de Cliente Externo con algún trabajo no
--     cancelado con el precio pendiente, un saldo 0 es parcial y la Orden no
--     figura PAGADO (PARCIAL si hubo pagos, PENDIENTE si no). Es la misma
--     regla que `OrdenReparacion.estado_pago` del backend. Las columnas, su
--     orden y sus tipos no cambian, así que el backend anterior (vuelta
--     atrás) la sigue leyendo igual. Sin precios pendientes el resultado es
--     el de antes.
--   * El comentario de `detalle_version.origen_precio` deja de decir que un
--     precio pendiente bloquea el comprobante de ingreso, y el de
--     `v_orden_saldo.estado_pago` explica el saldo parcial.
--
-- `create or replace view` conserva el dueño, los permisos (el SELECT de
-- `rma_backend`) y los comentarios de la vista. Vuelta atrás: el bloque
-- `create or replace view rma.v_orden_saldo` de
-- `20261124000100_ajuste_comercial_reversion.sql`, que el backend anterior
-- tampoco necesita (no lee esta vista).
--
-- No cambia datos existentes, permisos ni documentos emitidos. Idempotente.

create or replace view rma.v_orden_saldo as
with trabajos as (
  select d.orden_id, d.id as detalle_id, d.estado, v.precio
  from rma.detalle d
  join rma.v_detalle_version_vigente v on v.detalle_id = d.id
),
ajuste_detalle as (
  select distinct on (detalle_id) detalle_id, tipo, valor
  from rma.descuento
  where detalle_id is not null and revertido_en is null
  order by detalle_id, posicion desc nulls last, registrado_en desc, id desc
),
por_detalle as (
  select t.orden_id, t.estado, t.precio,
         case
           when t.estado = 'CANCELADO' or a.tipo is null or t.precio <= 0 then 0
           when a.tipo = 'PORCENTAJE' then least(round(t.precio * a.valor / 100, 2), t.precio)
           else least(a.valor, t.precio)
         end as ajuste
  from trabajos t
  left join ajuste_detalle a on a.detalle_id = t.detalle_id
),
resumen as (
  select orden_id,
         count(*) filter (where estado <> 'CANCELADO') as detalles_cobrables,
         coalesce(sum(precio) filter (where estado <> 'CANCELADO'), 0) as subtotal,
         coalesce(sum(ajuste), 0) as ajuste_detalles
  from por_detalle
  group by orden_id
),
-- P-50: trabajos no cancelados cuya versión vigente tiene el precio
-- pendiente de definición (solo cuenta en Cliente Externo, como el backend).
precios_pendientes as (
  select d.orden_id, count(*) as pendientes
  from rma.detalle d
  join lateral (
    select dv.origen_precio
    from rma.detalle_version dv
    where dv.detalle_id = d.id
    order by dv.numero desc
    limit 1
  ) vigente on true
  where d.estado <> 'CANCELADO' and vigente.origen_precio = 'PENDIENTE'
  group by d.orden_id
),
descuento_vigente as (
  select distinct on (orden_id) orden_id, tipo, valor
  from rma.descuento
  where detalle_id is null and revertido_en is null
  order by orden_id, posicion desc nulls last, registrado_en desc, id desc
),
cobros as (
  select orden_id, coalesce(sum(monto) filter (where anulado_en is null), 0) as pagado
  from rma.pago group by orden_id
),
devoluciones as (
  select orden_id, coalesce(sum(monto), 0) as devuelto
  from rma.devolucion_dinero group by orden_id
),
calculo as (
  select
    o.id as orden_id,
    coalesce(r.subtotal, 0) as subtotal,
    coalesce(r.detalles_cobrables, 0) as detalles_cobrables,
    case when o.origen = 'CLIENTE_EXTERNO' then coalesce(pp.pendientes, 0) else 0 end
      as precios_pendientes,
    coalesce(r.ajuste_detalles, 0)
      + case
          when coalesce(r.subtotal, 0) - coalesce(r.ajuste_detalles, 0) <= 0 or dv.tipo is null then 0
          when dv.tipo = 'PORCENTAJE' then least(
            round((r.subtotal - r.ajuste_detalles) * dv.valor / 100, 2),
            r.subtotal - r.ajuste_detalles
          )
          else least(dv.valor, r.subtotal - r.ajuste_detalles)
        end as descuento_aplicado,
    coalesce(c.pagado, 0) as pagado,
    coalesce(x.devuelto, 0) as devuelto
  from rma.orden o
  left join resumen r on r.orden_id = o.id
  left join precios_pendientes pp on pp.orden_id = o.id
  left join descuento_vigente dv on dv.orden_id = o.id
  left join cobros c on c.orden_id = o.id
  left join devoluciones x on x.orden_id = o.id
)
select
  orden_id,
  subtotal,
  descuento_aplicado,
  subtotal - descuento_aplicado as total,
  pagado,
  devuelto,
  subtotal - descuento_aplicado - pagado + devuelto as saldo,
  case
    when subtotal - descuento_aplicado - pagado + devuelto < 0 then 'SALDO_A_FAVOR'
    when detalles_cobrables = 0 then 'PENDIENTE'
    when subtotal - descuento_aplicado - pagado + devuelto = 0
      and precios_pendientes = 0 then 'PAGADO'
    when pagado > 0 then 'PARCIAL'
    else 'PENDIENTE'
  end as estado_pago
from calculo;

comment on column rma.detalle_version.origen_precio is
  'De dónde salió el precio: CATALOGO (precio único del tipo), CATALOGO_MODELO (precio del tipo para el modelo), MANUAL (autorizado con el permiso PRECIO_MANUAL porque faltaba el de catálogo), OTROS (reparación no tipificada) o PENDIENTE (falta definirlo; el importe 0 no es un precio). Un precio pendiente no impide el ingreso ni la Orden de Recepción (P-50); el trabajo no se autoriza hasta que se define. Vacío en versiones anteriores.';

comment on column rma.v_orden_saldo.estado_pago is
  'PENDIENTE, PARCIAL, PAGADO o SALDO_A_FAVOR, derivado del saldo y de lo pagado. Con algún trabajo no cancelado de precio pendiente (Cliente Externo) un saldo 0 es parcial: nunca PAGADO (P-50).';
