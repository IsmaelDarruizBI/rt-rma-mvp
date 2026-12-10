-- Rosario Tecno RMA — PIN de desbloqueo después de una vuelta atrás
-- (Entrega 2, DEC-AJ-85). docs/DESPLIEGUE_UAT.md, sección 28.
--
-- La versión anterior a la Entrega 2 no conoce el PIN: si durante una
-- vuelta atrás entrega o devuelve un equipo, o registra que no se recibió,
-- el PIN cifrado de esa Orden queda guardado. La versión nueva ya no lo
-- muestra (el equipo está fuera del local), pero la fila sigue.
--
-- PASO 1 (solo lectura): las filas que quedaron. Sin filas, no hay nada que
-- hacer. PASO 2 (escribe, con autorización y un respaldo previo): las borra.
-- El borrado no deja una entrada en el historial de la Orden; el informe de
-- la operación registra quién lo corrió, cuándo y qué Órdenes eran.

-- PASO 1
begin transaction read only;
select o.codigo, p.actualizado_en,
       exists (select 1 from rma.salida s where s.orden_id = o.id) as salio,
       exists (select 1 from rma.recepcion r
                where r.orden_id = o.id and r.no_recibido_en is not null) as no_recibido
  from rma.orden_pin_desbloqueo p
  join rma.orden o on o.id = p.orden_id
 where exists (select 1 from rma.salida s where s.orden_id = o.id)
    or exists (select 1 from rma.recepcion r
                where r.orden_id = o.id and r.no_recibido_en is not null)
 order by o.codigo;
rollback;

-- PASO 2 (descomentar solo con autorización; devuelve las Órdenes borradas)
-- begin;
-- delete from rma.orden_pin_desbloqueo p
--  using rma.orden o
--  where o.id = p.orden_id
--    and (exists (select 1 from rma.salida s where s.orden_id = o.id)
--         or exists (select 1 from rma.recepcion r
--                     where r.orden_id = o.id and r.no_recibido_en is not null))
-- returning o.codigo;
-- commit;
