-- Rosario Tecno RMA — Ajustes del UAT, entrega 1.1 (P-41, REQ001.1).
--
-- Aditiva e idempotente. Agrega al catálogo de motivos de cancelación
-- (DEC-MI-15) el motivo «Cliente confirma y luego cancela», que la pantalla
-- de anulación propone por defecto. No exige descripción: las observaciones
-- son opcionales y, sin ellas, queda registrado el nombre del motivo.
-- Va primero en la lista (orden 0); los demás motivos no cambian.
--
-- No cambia tablas, columnas, permisos ni otros datos existentes.

insert into rma.motivo_operativo (codigo, tipo, nombre, requiere_descripcion, orden)
values ('CANC-CLIENTE', 'CANCELACION', 'Cliente confirma y luego cancela', false, 0)
on conflict (codigo) do nothing;
