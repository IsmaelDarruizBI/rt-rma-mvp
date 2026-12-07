-- DEC-AJ-74: conciliación parcial automática. Una excepción de un producto o
-- de una fila del recuento ya no impide ajustar el resto: queda registrada en
-- el snapshot, con su motivo y sin movimiento.
--
-- Aditiva: un estado de línea nuevo (EXCEPCION), una columna con los motivos
-- y las restricciones relajadas SOLO para ese estado. Las líneas existentes
-- cumplen las restricciones nuevas sin cambios, y la revisión anterior del
-- backend, que nunca escribe ese estado, sigue funcionando igual.

alter table rma.conciliacion_inventario_linea
  add column if not exists excepciones jsonb;

alter table rma.conciliacion_inventario_linea
  drop constraint if exists conciliacion_inventario_linea_estado_check;
alter table rma.conciliacion_inventario_linea
  add constraint conciliacion_inventario_linea_estado_check
  check (estado in ('SIN_DIFERENCIA', 'AJUSTE_POSITIVO', 'AJUSTE_NEGATIVO', 'EXCLUIDA', 'EXCEPCION'));

-- Una fila sin producto ni exclusión (un SKU desconocido) solo puede ser una
-- excepción; nunca hay producto y exclusión a la vez.
alter table rma.conciliacion_inventario_linea
  drop constraint if exists linea_producto_o_exclusion;
alter table rma.conciliacion_inventario_linea
  add constraint linea_producto_o_exclusion
  check (case when estado = 'EXCEPCION' then exclusion_id is null
              else (insumo_id is not null) <> (exclusion_id is not null) end);

-- Las cuentas de un producto conciliado no cambian. Uno en excepción no se
-- ajusta: no tiene físico final y puede no tener cantidad objetivo.
alter table rma.conciliacion_inventario_linea
  drop constraint if exists linea_producto_completa;
alter table rma.conciliacion_inventario_linea
  add constraint linea_producto_completa
  check (insumo_id is null or estado = 'EXCEPCION'
         or (contada is not null and teorico_al_corte is not null
           and diferencia is not null and movimientos_posteriores is not null
           and fisico_antes is not null and reservado is not null
           and disponible_antes is not null and fisico_despues is not null
           and diferencia = contada - teorico_al_corte
           and fisico_despues = contada + movimientos_posteriores
           and fisico_despues >= reservado));

-- Motivos si, y solo si, es una excepción.
alter table rma.conciliacion_inventario_linea
  drop constraint if exists linea_excepcion_con_motivo;
alter table rma.conciliacion_inventario_linea
  add constraint linea_excepcion_con_motivo
  check ((estado = 'EXCEPCION') = (excepciones is not null)
         and (excepciones is null or
              case when jsonb_typeof(excepciones) = 'array'
                   then jsonb_array_length(excepciones) > 0 else false end));

-- Una excepción no se ajusta, y conserva lo que informó el recuento (una
-- fila) o la situación del producto.
alter table rma.conciliacion_inventario_linea
  drop constraint if exists linea_excepcion_sin_ajuste;
alter table rma.conciliacion_inventario_linea
  add constraint linea_excepcion_sin_ajuste
  check (estado <> 'EXCEPCION'
         or (fisico_despues is null
             and case when insumo_id is null
                      then sku_archivo is not null and fila_archivo is not null and contada is not null
                      else teorico_al_corte is not null and fisico_antes is not null and reservado is not null
                           and diferencia is not distinct from contada - teorico_al_corte end));

comment on column rma.conciliacion_inventario_linea.excepciones is
  'Motivos de una línea EXCEPCION: lista de {codigo, motivo}. Nula en las demás (DEC-AJ-74).';
comment on column rma.conciliacion_inventario_linea.estado is
  'SIN_DIFERENCIA, AJUSTE_POSITIVO, AJUSTE_NEGATIVO, EXCLUIDA o EXCEPCION (sin ajuste: se resuelve después; DEC-AJ-74).';
comment on column rma.conciliacion_inventario_linea.insumo_id is
  'Producto de la línea; nulo en las filas excluidas y en las filas en excepción sin producto.';
comment on column rma.conciliacion_inventario_linea.fisico_despues is
  'Físico después de aplicar: C + M. Nulo en una línea EXCEPCION, que no se ajusta.';
comment on column rma.conciliacion_inventario_linea.contada is
  'Cantidad contada (C); cero si el producto está ausente. Nula en un producto EXCEPCION cuya cantidad no se puede determinar (SKU repetido o ambiguo).';
