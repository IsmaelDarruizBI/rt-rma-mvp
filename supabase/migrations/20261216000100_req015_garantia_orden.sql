-- Rosario Tecno RMA — REQ015 y REQ007.3 (DEC-AJ-93 y DEC-AJ-94): garantía
-- única por Orden y check-in OK / NO OK con causa.
--
-- Aditiva y compatible con el backend anterior (vuelta atrás):
--
--   * `orden.modelo_garantia`: POR_DETALLE (las Órdenes existentes y las que
--     cree un backend anterior, por el valor predeterminado) o POR_ORDEN (las
--     que crea el backend nuevo). No cambia después del alta.
--   * `orden.garantia_*`: la garantía de la Orden en el modelo POR_ORDEN. Los
--     plazos de check-in OK y NO OK son la copia de los parámetros generales
--     al crear la Orden; el sugerido y el definitivo quedan vacíos hasta el
--     check-in («garantía a definir según el check-in»). En una Garantía RMA,
--     `garantia_vence_referencia` es el vencimiento de la garantía original
--     (D-G14). Vacías en POR_DETALLE.
--   * `checkin.resultado`: OK, FALLA o NO_COMPROBABLE. `realizado` se sigue
--     escribiendo (derivado: verdadero solo con OK). Los registros anteriores
--     quedan vacíos y no se reinterpretan.
--   * `ajuste_garantia_orden` (nueva): ajustes manuales de la garantía de la
--     Orden, append-only, con el patrón de `ajuste_garantia`.
--   * `parametro`: GARANTIA_CHECKIN_OK_DIAS (90) y GARANTIA_CHECKIN_NO_OK_DIAS
--     (30), valores iniciales aprobados por el PO. Una fila existente no se
--     pisa.
--
-- El backend anterior ignora las columnas, la tabla y los parámetros nuevos:
-- sus Órdenes quedan en POR_DETALLE y sus check-in sin `resultado`. El plazo
-- de cada trabajo (`detalle.garantia_dias`) sigue siendo la copia que leen
-- los documentos, la Garantía RMA y los reportes.
--
-- No cambia datos existentes, permisos ni textos legales. Idempotente.

alter table rma.orden
  add column if not exists modelo_garantia text not null default 'POR_DETALLE',
  add column if not exists garantia_dias_ok integer,
  add column if not exists garantia_dias_no_ok integer,
  add column if not exists garantia_dias_sugeridos integer,
  add column if not exists garantia_dias integer,
  add column if not exists garantia_vence_referencia date;

alter table rma.orden drop constraint if exists orden_modelo_garantia_check;
alter table rma.orden add constraint orden_modelo_garantia_check
  check (modelo_garantia in ('POR_DETALLE', 'POR_ORDEN'));
alter table rma.orden drop constraint if exists orden_garantia_dias_check;
alter table rma.orden add constraint orden_garantia_dias_check
  check (
    (garantia_dias_ok is null or garantia_dias_ok between 0 and 730)
    and (garantia_dias_no_ok is null or garantia_dias_no_ok between 0 and 730)
    and (garantia_dias_sugeridos is null or garantia_dias_sugeridos between 0 and 730)
    and (garantia_dias is null or garantia_dias between 0 and 730)
  );
-- POR_DETALLE no tiene garantía de la Orden: nada se mezcla.
alter table rma.orden drop constraint if exists orden_garantia_por_detalle_check;
alter table rma.orden add constraint orden_garantia_por_detalle_check
  check (
    modelo_garantia = 'POR_ORDEN'
    or (garantia_dias_ok is null and garantia_dias_no_ok is null
        and garantia_dias_sugeridos is null and garantia_dias is null
        and garantia_vence_referencia is null)
  );
-- POR_ORDEN siempre tiene los plazos de OK y NO OK (copiados al crearla).
alter table rma.orden drop constraint if exists orden_garantia_por_orden_check;
alter table rma.orden add constraint orden_garantia_por_orden_check
  check (
    modelo_garantia = 'POR_DETALLE'
    or (garantia_dias_ok is not null and garantia_dias_no_ok is not null)
  );

create or replace function rma.orden_modelo_garantia_fijo()
returns trigger
language plpgsql
set search_path = rma, pg_temp
as $$
begin
  if new.modelo_garantia is distinct from old.modelo_garantia then
    raise exception 'El modelo de garantía de la Orden % no cambia después del alta.', old.codigo
      using errcode = 'restrict_violation';
  end if;
  return new;
end;
$$;
revoke all on function rma.orden_modelo_garantia_fijo() from public;

drop trigger if exists orden_modelo_garantia_fijo on rma.orden;
create trigger orden_modelo_garantia_fijo before update of modelo_garantia on rma.orden
  for each row execute function rma.orden_modelo_garantia_fijo();

comment on column rma.orden.modelo_garantia is
  'Modelo de garantía (DEC-AJ-93): POR_DETALLE (Órdenes anteriores a REQ015: el plazo es de cada trabajo) o POR_ORDEN (una garantía de la Orden; el plazo de cada trabajo es su copia). No cambia después del alta.';
comment on column rma.orden.garantia_dias_ok is
  'POR_ORDEN: días de garantía con check-in OK, copiados del parámetro general al crear la Orden.';
comment on column rma.orden.garantia_dias_no_ok is
  'POR_ORDEN: días de garantía con check-in NO OK (presenta fallas o no se pudo comprobar), copiados del parámetro general al crear la Orden.';
comment on column rma.orden.garantia_dias_sugeridos is
  'POR_ORDEN: días sugeridos por el check-in vigente; vacío sin check-in (garantía a definir).';
comment on column rma.orden.garantia_dias is
  'POR_ORDEN: días de garantía definitivos de la Orden (los sugeridos o el último ajuste manual); vacío mientras está a definir según el check-in. Se copia a detalle.garantia_dias de cada trabajo no cancelado.';
comment on column rma.orden.garantia_vence_referencia is
  'POR_ORDEN, Garantía RMA: vencimiento de la garantía de la Orden original (D-G14). La garantía de la Orden RMA son los días que quedan hasta esa fecha al entregar.';

alter table rma.checkin add column if not exists resultado text;
alter table rma.checkin drop constraint if exists checkin_resultado_check;
alter table rma.checkin add constraint checkin_resultado_check
  check (
    resultado is null
    or (resultado in ('OK', 'FALLA', 'NO_COMPROBABLE') and realizado = (resultado = 'OK'))
  );
comment on column rma.checkin.resultado is
  'Resultado del check-in (DEC-AJ-94): OK, FALLA (NO OK: presenta fallas) o NO_COMPROBABLE (NO OK: no se pudo comprobar el funcionamiento). Vacío en los registros anteriores, que solo tienen realizado.';
comment on column rma.checkin.realizado is
  'Verdadero si se pudieron verificar las funciones básicas. En los registros con resultado es derivado: verdadero solo con OK.';

create table if not exists rma.ajuste_garantia_orden (
  id uuid primary key default gen_random_uuid(),
  orden_id uuid not null references rma.orden (id),
  dias_anteriores integer check (dias_anteriores between 0 and 730),
  dias_nuevos integer not null check (dias_nuevos between 0 and 730),
  motivo text not null check (btrim(motivo) <> ''),
  usuario_id uuid not null references rma.usuario (id),
  registrado_en timestamptz not null default now(),
  posicion integer not null check (posicion >= 1)
);
create unique index if not exists ajuste_garantia_orden_posicion
  on rma.ajuste_garantia_orden (orden_id, posicion);

drop trigger if exists ajuste_garantia_orden_inmutable on rma.ajuste_garantia_orden;
create trigger ajuste_garantia_orden_inmutable before update or delete on rma.ajuste_garantia_orden
  for each row execute function rma.impedir_modificacion();
drop trigger if exists ajuste_garantia_orden_abierta on rma.ajuste_garantia_orden;
create trigger ajuste_garantia_orden_abierta before insert on rma.ajuste_garantia_orden
  for each row execute function rma.exigir_orden_abierta();

comment on table rma.ajuste_garantia_orden is
  'Ajustes manuales de la garantía de una Orden POR_ORDEN (DEC-AJ-93, D-G7), con motivo. Append-only. El check-in nunca pisa un ajuste.';
comment on column rma.ajuste_garantia_orden.id is 'Identificador interno del ajuste.';
comment on column rma.ajuste_garantia_orden.orden_id is 'Orden ajustada (referencia a orden).';
comment on column rma.ajuste_garantia_orden.dias_anteriores is 'Días antes del ajuste; vacío si la garantía estaba a definir según el check-in.';
comment on column rma.ajuste_garantia_orden.dias_nuevos is 'Días después del ajuste (0 a 730).';
comment on column rma.ajuste_garantia_orden.motivo is 'Motivo del ajuste.';
comment on column rma.ajuste_garantia_orden.usuario_id is 'Usuario que ajustó la garantía (referencia a usuario).';
comment on column rma.ajuste_garantia_orden.registrado_en is 'Fecha y hora del ajuste.';
comment on column rma.ajuste_garantia_orden.posicion is 'Orden entre los ajustes de la Orden (1, 2, ...).';

do $$
declare
  v_rol text;
begin
  foreach v_rol in array array['anon', 'authenticated', 'service_role'] loop
    if exists (select 1 from pg_roles where rolname = v_rol) then
      execute format('revoke all on rma.ajuste_garantia_orden from %I', v_rol);
    end if;
  end loop;
end;
$$;
grant select, insert on rma.ajuste_garantia_orden to rma_backend;

insert into rma.parametro (clave, valor) values
  ('GARANTIA_CHECKIN_OK_DIAS', '90'),
  ('GARANTIA_CHECKIN_NO_OK_DIAS', '30')
on conflict (clave) do nothing;
