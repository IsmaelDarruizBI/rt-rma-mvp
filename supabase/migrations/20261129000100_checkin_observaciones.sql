-- VAL-30 (DEC-AJ-39): «Registrar Check-in» desde la Orden.
--
-- El check-in (si se pudieron verificar las funcionalidades del equipo, que
-- define la garantía de cada trabajo) se registra desde el Equipo de la
-- Orden en cualquier momento después del alta y antes de la entrega, con su
-- resultado, quién, cuándo y una observación opcional. La pregunta
-- informativa del alta (DEC-AJ-07) deja de pedirse; lo ya respondido queda
-- en rma.recepcion como dato histórico.
--
-- Aditiva: una columna opcional en rma.checkin. Los registros existentes
-- quedan sin observación y no cambian (la tabla no admite UPDATE ni
-- DELETE); la versión anterior del backend inserta sin ella.

alter table rma.checkin add column if not exists observaciones text;

alter table rma.checkin drop constraint if exists checkin_observaciones_no_vacia;
alter table rma.checkin add constraint checkin_observaciones_no_vacia
  check (observaciones is null or btrim(observaciones) <> '');

comment on table rma.checkin is
  'Registros del check-in: si se pudieron verificar las funcionalidades del equipo (Verificado) o no fue posible (No verificable). Sin registros, está pendiente. Se registra desde la Orden después del alta y antes de la entrega (VAL-30), o en la entrega si falta. El vigente es el último; corregirlo exige motivo y los anteriores se conservan (DEC-MI-05). Registrarlo reasigna la garantía sugerida de cada Detalle en la misma transacción.';
comment on column rma.checkin.observaciones is
  'Observación opcional del registro (VAL-30), además del motivo de una corrección.';
