-- Rosario Tecno RMA — Tipo reservado «Otros — Reparación no tipificada»
-- Escrito a mano (no lo genera generar_datos_iniciales.cjs).
--
-- TR-OTROS es una fila técnica: la clave foránea de un trabajo «Otros» la
-- necesita y la pantalla siempre ofrece esa opción. No forma parte del
-- catálogo ni lleva Categoría (DEC-AJ-45). Hasta ahora solo la creaba la
-- carga de desarrollo, que nunca va a producción.

insert into rma.tipo_reparacion (codigo, nombre, precio, puntaje, garantia_dias, activo) values
  ('TR-OTROS', 'Otros — Reparación no tipificada', 0, 0, 0, true)
on conflict (codigo) do nothing;
