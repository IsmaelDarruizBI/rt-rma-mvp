-- Rosario Tecno RMA — Autorización automática de los trabajos con precio
-- (P-50, REQ007.6, DEC-AJ-98; decisión del PO del 20/12/2026).
--
-- En Cliente Externo la autorización del cliente deja de ser una etapa que
-- detiene los trabajos: todo trabajo con precio queda autorizado al
-- definirse, lo agregue Recepción o el Taller, en el ingreso, después o
-- durante la reparación, y también al definirse después su precio. La
-- autorización se sigue registrando en rma.decision_cliente (la misma
-- historia de decisiones del Detalle, sin circuito paralelo):
--
-- - TRABAJO_DE_RECEPCION: el trabajo lo agregó Recepción (VAL-15, sin cambios);
-- - AUTOMATICA (nuevo): cualquier otro trabajo que quedó autorizado al
--   definirse con precio. Sin canal, porque no hubo una respuesta del cliente,
--   y siempre AUTORIZADO.
--
-- Por qué hace falta: los CHECK decision_cliente_origen_valido y
-- decision_cliente_canal_segun_origen (migración 20261125000100) solo admiten
-- DECISION_REGISTRADA y TRABAJO_DE_RECEPCION. Sin ampliarlos, la primera
-- autorización automática de un trabajo del Taller se rechazaría al guardar.
--
-- Aditiva e idempotente: no modifica ninguna fila (rma.decision_cliente es
-- inmutable) ni cambia el significado de los valores existentes. Las
-- decisiones ya registradas, y los Detalles de Órdenes anteriores que todavía
-- esperan la decisión del cliente, quedan como están. En el historial, la
-- autorización automática es la misma acción transversal ACC-REP-086
-- (EV-REP-011), ya mapeada por la migración 20261125000100.
--
-- Vuelta atrás: la migración no se revierte. Es compatible con el backend
-- anterior mientras no haya filas AUTOMATICA (ese backend no las escribe).
-- Una vez que existen, el backend anterior NO las lee: su modelo valida el
-- origen contra DECISION_REGISTRADA y TRABAJO_DE_RECEPCION, y la lectura de
-- esas Órdenes fallaría. Por eso, después del corte, la vuelta atrás de
-- DEC-AJ-98 es funcional y no de código: una revisión del backend nuevo con
-- la política autoriza_trabajos_al_definirse desactivada (las filas
-- AUTOMATICA se siguen leyendo). Ver docs/DESPLIEGUE_UAT.md, sección 35.

alter table rma.decision_cliente
  drop constraint if exists decision_cliente_origen_valido;
alter table rma.decision_cliente
  add constraint decision_cliente_origen_valido
  check (origen in ('DECISION_REGISTRADA', 'TRABAJO_DE_RECEPCION', 'AUTOMATICA'));

alter table rma.decision_cliente
  drop constraint if exists decision_cliente_canal_segun_origen;
alter table rma.decision_cliente
  add constraint decision_cliente_canal_segun_origen
  check (
    (origen = 'DECISION_REGISTRADA' and canal is not null)
    or (
      origen in ('TRABAJO_DE_RECEPCION', 'AUTOMATICA')
      and canal is null
      and resultado = 'AUTORIZADO'
    )
  );

comment on column rma.decision_cliente.canal is
  'Por dónde respondió el cliente: PRESENCIAL, TELEFONO, WHATSAPP, EMAIL u OTRO. Vacío solo en una autorización automática (origen TRABAJO_DE_RECEPCION o AUTOMATICA).';
comment on column rma.decision_cliente.origen is
  'Cómo se registró: DECISION_REGISTRADA (Recepción registró la respuesta del cliente, con canal), TRABAJO_DE_RECEPCION (el trabajo lo agregó Recepción y quedó autorizado al definirse) o AUTOMATICA (DEC-AJ-98: cualquier otro trabajo que quedó autorizado al definirse con precio). Las dos últimas, sin canal.';
