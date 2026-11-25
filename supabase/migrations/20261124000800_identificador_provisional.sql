-- Rosario Tecno RMA — Identificador provisional del equipo (iteración 3 de
-- ajustes funcionales, VAL-01, DEC-AJ-15; reemplaza la parte «nunca un IMEI
-- ficticio» de DEC-AJ-06 solo para el identificador, que sigue sin ser un
-- IMEI).
--
-- Aditiva e idempotente. Un equipo que ingresa sin su IMEI recibe un
-- identificador provisional generado: 15 dígitos, con forma de IMEI para
-- reconocerlo en el mostrador, pero que NUNCA es un IMEI válido:
--
--   * empieza con «00» (identificador de organismo reservado a pruebas);
--   * su dígito de control no cumple Luhn, así que ningún sistema lo acepta
--     como IMEI real.
--
-- Vive en su propia columna, separada de `imei`: las búsquedas por IMEI, los
-- antecedentes, la detección de equipos repetidos y la coincidencia con los
-- Productos de Gestión RT siguen mirando solo `imei` (y la copia de la Orden,
-- `orden.equipo_imei`, que nunca lo recibe). Es único en la aplicación y no
-- cambia una vez asignado: cuando llega el IMEI real se registra en `imei`
-- (con motivo, usuario y fecha en `rma.recepcion_version`) y el provisional
-- queda como antecedente.
--
-- No cambia datos existentes: los equipos anteriores quedan sin provisional.

create or replace function rma.luhn_valido(p_numero text)
returns boolean
language sql
immutable
set search_path = ''
as $$
  select coalesce(sum(
    case
      when (length(p_numero) - i) % 2 = 1
        then case when d * 2 > 9 then d * 2 - 9 else d * 2 end
      else d
    end
  ) % 10 = 0, false)
  from (
    select i, substr(p_numero, i, 1)::int as d
    from generate_series(1, length(p_numero)) as i
  ) as digitos
  where p_numero ~ '^[0-9]+$';
$$;

comment on function rma.luhn_valido(text) is
  'Verdadero si el número cumple el dígito de control de Luhn (el de los IMEI). Lo usa la regla del identificador provisional, que nunca lo cumple.';

alter table rma.equipo
  add column if not exists identificador_provisional text;

comment on column rma.equipo.identificador_provisional is
  'Identificador provisional generado por RMA cuando el equipo ingresa sin IMEI (VAL-01): 15 dígitos con prefijo 00 y dígito de control que no cumple Luhn, así que nunca es un IMEI válido. Separado de imei; único; no cambia una vez asignado.';

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'equipo_identificador_provisional_formato'
      and conrelid = 'rma.equipo'::regclass
  ) then
    alter table rma.equipo
      add constraint equipo_identificador_provisional_formato check (
        identificador_provisional is null
        or (
          identificador_provisional ~ '^00[0-9]{13}$'
          and not rma.luhn_valido(identificador_provisional)
        )
      );
  end if;
end
$$;

create unique index if not exists equipo_identificador_provisional_unico
  on rma.equipo (identificador_provisional)
  where identificador_provisional is not null;

comment on index rma.equipo_identificador_provisional_unico is
  'VAL-01: el identificador provisional es único en la aplicación.';

-- Una vez asignado no cambia ni se borra: la Orden y sus comprobantes lo
-- citan. El IMEI real se registra aparte, en `imei`.
create or replace function rma.equipo_identificador_provisional_fijo()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  if old.identificador_provisional is not null
     and new.identificador_provisional is distinct from old.identificador_provisional then
    raise exception 'El identificador provisional del equipo % no cambia una vez asignado.', old.codigo
      using errcode = 'check_violation';
  end if;
  return new;
end
$$;

comment on function rma.equipo_identificador_provisional_fijo() is
  'Impide cambiar o borrar el identificador provisional de un equipo ya asignado (VAL-01).';

drop trigger if exists equipo_identificador_provisional_fijo on rma.equipo;
create trigger equipo_identificador_provisional_fijo
  before update of identificador_provisional on rma.equipo
  for each row execute function rma.equipo_identificador_provisional_fijo();

-- La regla de formato la evalúa el backend al guardar el equipo.
revoke all on function rma.luhn_valido(text) from public;
revoke all on function rma.equipo_identificador_provisional_fijo() from public;
grant execute on function rma.luhn_valido(text) to rma_backend;
