-- Rosario Tecno RMA — Conciliación de inventario con el recuento físico
-- (DEC-AJ-59 a 67; diseño: docs/ajuste-inventario-pdf-discovery.md, §8).
--
-- Aditiva: cinco tablas nuevas (cuatro de datos y el cerrojo) y ninguna
-- columna en las existentes. En las existentes agrega: un trigger de
-- sentencia en rma.insumo (cerrojo compartido al dar de alta), un trigger en
-- rma.movimiento_inventario (la carga inicial no se reabre después de
-- CONC-0000) y la entidad INVENTARIO_EXCLUSION en cambio_configuracion.
--
--   inventario_exclusion                SKU conocidos que no son inventario
--                                       gestionado (servicios), persistentes y
--                                       auditados (DEC-AJ-63).
--   conciliacion_inventario             una fila por conciliación aplicada,
--                                       con el archivo, su huella y su corte.
--   conciliacion_inventario_linea       snapshot de todo el universo de
--                                       productos y de las filas excluidas.
--   conciliacion_inventario_movimiento  los movimientos que representa cada
--                                       línea: su fecha efectiva es el corte
--                                       de la conciliación (§4.3). Permite
--                                       vincular, sin modificarlos, los
--                                       ingresos de la carga inicial (CONC-0000).
--
-- La etapa 2 (vista previa) solo las lee; la aplicación (etapa 3) las
-- escribe. Las tres de la conciliación son inmutables, como el libro.

create table if not exists rma.inventario_exclusion (
  id uuid primary key default gen_random_uuid(),
  sku text not null check (btrim(sku) <> '' and sku = btrim(sku)),
  tipo text not null default 'SERVICIO' check (tipo in ('SERVICIO')),
  motivo text not null check (btrim(motivo) <> ''),
  activo boolean not null default true,
  creado_por uuid not null references rma.usuario (id),
  creado_en timestamptz not null default now(),
  modificado_en timestamptz not null default now()
);
create unique index if not exists inventario_exclusion_sku
  on rma.inventario_exclusion (lower(sku));

drop trigger if exists inventario_exclusion_modificacion on rma.inventario_exclusion;
create trigger inventario_exclusion_modificacion before update on rma.inventario_exclusion
  for each row execute function rma.marcar_modificacion();
drop trigger if exists inventario_exclusion_sin_borrado on rma.inventario_exclusion;
create trigger inventario_exclusion_sin_borrado before delete on rma.inventario_exclusion
  for each row execute function rma.impedir_borrado();

comment on table rma.inventario_exclusion is
  'SKU conocidos que no son inventario gestionado por RMA (servicios): la conciliación los ignora (DEC-AJ-63). No se borran: se desactivan; los cambios se auditan en cambio_configuracion.';
comment on column rma.inventario_exclusion.sku is 'SKU tal como figura en el recuento; único sin distinguir mayúsculas.';
comment on column rma.inventario_exclusion.tipo is 'Por qué se excluye: SERVICIO (el único en esta versión).';
comment on column rma.inventario_exclusion.motivo is 'Justificación de la exclusión.';
comment on column rma.inventario_exclusion.activo is 'Si la exclusión rige en las conciliaciones nuevas.';

create table if not exists rma.conciliacion_inventario (
  id uuid primary key default gen_random_uuid(),
  codigo text not null unique check (codigo ~ '^CONC-[0-9]{4,}$'),
  fuente text not null check (fuente in ('PDF_RECUENTO', 'CARGA_INICIAL')),
  archivo_nombre text not null check (btrim(archivo_nombre) <> ''),
  archivo_sha256 text not null unique check (archivo_sha256 ~ '^[0-9a-f]{64}$'),
  objeto_clave text not null unique check (btrim(objeto_clave) <> ''),
  archivo_bytes integer not null check (archivo_bytes > 0),
  archivo_paginas integer not null check (archivo_paginas > 0),
  generado_en timestamptz,
  corte timestamptz not null,
  corte_motivo text check (corte_motivo is null or btrim(corte_motivo) <> ''),
  filas_archivo integer not null check (filas_archivo >= 0),
  unidades_archivo numeric(12, 3) not null check (unidades_archivo >= 0),
  indicadores jsonb not null,
  valorizacion jsonb,
  huella_plan text not null check (huella_plan ~ '^[0-9a-f]{64}$'),
  usuario_id uuid not null references rma.usuario (id),
  accion_id uuid not null references rma.accion_usuario (id),
  aplicada_en timestamptz not null default now(),
  recuento_completo_confirmado boolean not null check (recuento_completo_confirmado),
  -- DEC-AJ-68: el corte se justifica si difiere de la fecha del PDF o si el
  -- PDF no la tiene (fecha manual).
  constraint conciliacion_corte_justificado
    check (corte_motivo is not null or (generado_en is not null and corte = generado_en)),
  -- CONC-0000 es, y solo es, la carga inicial.
  constraint conciliacion_carga_inicial
    check ((codigo = 'CONC-0000') = (fuente = 'CARGA_INICIAL'))
);
create unique index if not exists conciliacion_inventario_corte
  on rma.conciliacion_inventario (corte);

drop trigger if exists conciliacion_inventario_inmutable on rma.conciliacion_inventario;
create trigger conciliacion_inventario_inmutable before update or delete on rma.conciliacion_inventario
  for each row execute function rma.impedir_modificacion();

comment on table rma.conciliacion_inventario is
  'Conciliación aplicada del inventario con un recuento físico completo (DEC-AJ-59 a 67). Inmutable. CONC-0000 es la carga inicial.';
comment on column rma.conciliacion_inventario.fuente is 'PDF_RECUENTO (reporte del sistema anterior) o CARGA_INICIAL (CONC-0000).';
comment on column rma.conciliacion_inventario.archivo_sha256 is 'Huella SHA-256 del PDF original: un archivo, una conciliación.';
comment on column rma.conciliacion_inventario.objeto_clave is 'Clave del PDF original en el almacenamiento privado (conciliaciones/<sha256>.pdf).';
comment on column rma.conciliacion_inventario.generado_en is 'Fecha y hora de generación que dice el PDF.';
comment on column rma.conciliacion_inventario.corte is 'Fecha efectiva del recuento: los movimientos registrados después se respetan. Estrictamente creciente entre conciliaciones.';
comment on column rma.conciliacion_inventario.corte_motivo is 'Justificación obligatoria cuando el corte difiere de la fecha de generación.';
comment on column rma.conciliacion_inventario.indicadores is 'Indicadores de exactitud del plan aplicado, con su versión de fórmulas (§9).';
comment on column rma.conciliacion_inventario.valorizacion is 'Totales económicos por moneda y cobertura; nulo mientras no haya costos confiables (ABI-58).';
comment on column rma.conciliacion_inventario.huella_plan is 'Huella del plan revisado en la vista previa y revalidado al aplicar.';

create table if not exists rma.conciliacion_inventario_linea (
  id uuid primary key default gen_random_uuid(),
  conciliacion_id uuid not null references rma.conciliacion_inventario (id),
  numero integer not null check (numero > 0),
  presente_en_archivo boolean not null,
  fila_archivo integer check (fila_archivo is null or fila_archivo > 0),
  sku_archivo text,
  nombre_archivo text,
  categoria_archivo text,
  exclusion_id uuid references rma.inventario_exclusion (id),
  insumo_id uuid references rma.insumo (id),
  producto_codigo text,
  producto_nombre text,
  clase text,
  categoria text,
  subcategoria text,
  marca_fabricante text,
  activo boolean,
  control text,
  creado_despues_del_corte boolean,
  contada numeric(12, 3) check (contada is null or contada >= 0),
  teorico_al_corte numeric(12, 3),
  diferencia numeric(12, 3),
  movimientos_posteriores numeric(12, 3),
  fisico_antes numeric(12, 3),
  reservado numeric(12, 3),
  disponible_antes numeric(12, 3),
  fisico_despues numeric(12, 3) check (fisico_despues is null or fisico_despues >= 0),
  estado text not null
    check (estado in ('SIN_DIFERENCIA', 'AJUSTE_POSITIVO', 'AJUSTE_NEGATIVO', 'EXCLUIDA')),
  costo_unitario numeric(14, 4),
  moneda text,
  criterio_costo text,
  costo_fuente text,
  valor_teorico numeric(14, 2),
  valor_contado numeric(14, 2),
  valor_diferencia numeric(14, 2),
  exclusion_sku text,
  exclusion_motivo text,
  unique (conciliacion_id, numero),
  constraint linea_producto_o_exclusion
    check ((insumo_id is not null) <> (exclusion_id is not null)),
  constraint linea_presente_con_fila
    check (presente_en_archivo = (fila_archivo is not null)),
  constraint linea_excluida_sin_producto
    check ((estado = 'EXCLUIDA') = (exclusion_id is not null)),
  constraint linea_exclusion_copiada
    check ((exclusion_id is null) = (exclusion_sku is null)
           and (exclusion_id is null) = (exclusion_motivo is null)),
  constraint linea_producto_completa
    check (insumo_id is null or (contada is not null and teorico_al_corte is not null
           and diferencia is not null and movimientos_posteriores is not null
           and fisico_antes is not null and reservado is not null
           and disponible_antes is not null and fisico_despues is not null
           and diferencia = contada - teorico_al_corte
           and fisico_despues = contada + movimientos_posteriores
           and fisico_despues >= reservado))
);
create unique index if not exists conciliacion_linea_insumo
  on rma.conciliacion_inventario_linea (conciliacion_id, insumo_id) where insumo_id is not null;
create index if not exists conciliacion_linea_de_insumo
  on rma.conciliacion_inventario_linea (insumo_id) where insumo_id is not null;

drop trigger if exists conciliacion_inventario_linea_inmutable on rma.conciliacion_inventario_linea;
create trigger conciliacion_inventario_linea_inmutable before update or delete on rma.conciliacion_inventario_linea
  for each row execute function rma.impedir_modificacion();

comment on table rma.conciliacion_inventario_linea is
  'Snapshot de una conciliación: una línea por producto del universo (también sin diferencia) y por fila excluida. La consulta histórica no depende del catálogo actual. Inmutable.';
comment on column rma.conciliacion_inventario_linea.presente_en_archivo is 'Falso: el producto no figura en el recuento y cuenta cero al corte (DEC-AJ-62).';
comment on column rma.conciliacion_inventario_linea.contada is 'Cantidad contada (C); cero si el producto está ausente.';
comment on column rma.conciliacion_inventario_linea.teorico_al_corte is 'Stock físico del sistema al corte (T = físico − posteriores).';
comment on column rma.conciliacion_inventario_linea.diferencia is 'D = C − T: el ajuste que se aplica.';
comment on column rma.conciliacion_inventario_linea.movimientos_posteriores is 'Efecto en el físico de los movimientos registrados después del corte (M), que se respetan.';
comment on column rma.conciliacion_inventario_linea.fisico_despues is 'Físico después de aplicar: C + M.';
comment on column rma.conciliacion_inventario_linea.exclusion_sku is 'SKU de la exclusión aplicada, copiado: el historial no depende de cambios posteriores.';
comment on column rma.conciliacion_inventario_linea.exclusion_motivo is 'Motivo de la exclusión aplicada, copiado al momento de la conciliación.';
comment on column rma.conciliacion_inventario.recuento_completo_confirmado is 'Confirmación explícita de que el PDF es el recuento completo del inventario (DEC-AJ-67).';
comment on column rma.conciliacion_inventario_linea.costo_unitario is 'Costo usado para valorizar, si había uno confiable; nunca cero por defecto (ABI-58).';

create table if not exists rma.conciliacion_inventario_movimiento (
  linea_id uuid not null references rma.conciliacion_inventario_linea (id),
  movimiento_id uuid not null unique references rma.movimiento_inventario (id),
  primary key (linea_id, movimiento_id)
);

drop trigger if exists conciliacion_inventario_movimiento_inmutable on rma.conciliacion_inventario_movimiento;
create trigger conciliacion_inventario_movimiento_inmutable before update or delete on rma.conciliacion_inventario_movimiento
  for each row execute function rma.impedir_modificacion();

comment on table rma.conciliacion_inventario_movimiento is
  'Movimientos que representa una línea de conciliación (sus ajustes, o los ingresos de la carga inicial): su fecha efectiva es el corte, no la de registro (§4.3). Inmutable.';

-- Comentarios de las columnas restantes.
comment on column rma.inventario_exclusion.id is 'Identificador interno de la exclusión.';
comment on column rma.inventario_exclusion.creado_por is 'Usuario que registró la exclusión.';
comment on column rma.inventario_exclusion.creado_en is 'Fecha y hora del alta de la exclusión.';
comment on column rma.inventario_exclusion.modificado_en is 'Fecha y hora de la última modificación de la fila.';
comment on column rma.conciliacion_inventario.id is 'Identificador interno de la conciliación.';
comment on column rma.conciliacion_inventario.codigo is 'Código de la conciliación: CONC-NNNN (CONC-0000 es la carga inicial).';
comment on column rma.conciliacion_inventario.archivo_nombre is 'Nombre del PDF original, tal como se subió.';
comment on column rma.conciliacion_inventario.archivo_bytes is 'Tamaño del PDF original en bytes.';
comment on column rma.conciliacion_inventario.archivo_paginas is 'Cantidad de páginas del PDF original.';
comment on column rma.conciliacion_inventario.filas_archivo is 'Filas de recuento leídas del PDF.';
comment on column rma.conciliacion_inventario.unidades_archivo is 'Suma de las cantidades contadas en el PDF.';
comment on column rma.conciliacion_inventario.usuario_id is 'Usuario que aplicó la conciliación.';
comment on column rma.conciliacion_inventario.accion_id is 'Acción auditada que aplicó la conciliación.';
comment on column rma.conciliacion_inventario.aplicada_en is 'Fecha y hora en que se aplicó la conciliación.';
comment on column rma.conciliacion_inventario_linea.id is 'Identificador interno de la línea.';
comment on column rma.conciliacion_inventario_linea.conciliacion_id is 'Conciliación a la que pertenece la línea.';
comment on column rma.conciliacion_inventario_linea.numero is 'Número de la línea dentro de la conciliación.';
comment on column rma.conciliacion_inventario_linea.fila_archivo is 'Número de la fila del PDF; nulo si el producto está ausente.';
comment on column rma.conciliacion_inventario_linea.sku_archivo is 'SKU tal como figura en el PDF.';
comment on column rma.conciliacion_inventario_linea.nombre_archivo is 'Nombre tal como figura en el PDF.';
comment on column rma.conciliacion_inventario_linea.categoria_archivo is 'Columna Categoria del PDF (fabricante u origen, no la categoría de RMA).';
comment on column rma.conciliacion_inventario_linea.exclusion_id is 'Exclusión que se aplicó a la fila (servicio); nula en las líneas de producto.';
comment on column rma.conciliacion_inventario_linea.insumo_id is 'Producto de la línea; nulo en las filas excluidas.';
comment on column rma.conciliacion_inventario_linea.producto_codigo is 'SKU del producto al momento de la conciliación.';
comment on column rma.conciliacion_inventario_linea.producto_nombre is 'Nombre del producto al momento de la conciliación.';
comment on column rma.conciliacion_inventario_linea.clase is 'Clase del producto al momento de la conciliación.';
comment on column rma.conciliacion_inventario_linea.categoria is 'Categoría del producto al momento de la conciliación.';
comment on column rma.conciliacion_inventario_linea.subcategoria is 'Subcategoría del producto al momento de la conciliación.';
comment on column rma.conciliacion_inventario_linea.marca_fabricante is 'Marca fabricante del producto al momento de la conciliación.';
comment on column rma.conciliacion_inventario_linea.activo is 'Si el producto estaba activo al momento de la conciliación.';
comment on column rma.conciliacion_inventario_linea.control is 'Control por lote o serie del producto al momento de la conciliación.';
comment on column rma.conciliacion_inventario_linea.creado_despues_del_corte is 'Si el producto se dio de alta después del corte del recuento.';
comment on column rma.conciliacion_inventario_linea.fisico_antes is 'Stock físico inmediatamente antes de aplicar.';
comment on column rma.conciliacion_inventario_linea.reservado is 'Stock reservado al aplicar (las reservas no cambian).';
comment on column rma.conciliacion_inventario_linea.disponible_antes is 'Stock disponible inmediatamente antes de aplicar.';
comment on column rma.conciliacion_inventario_linea.estado is 'SIN_DIFERENCIA, AJUSTE_POSITIVO, AJUSTE_NEGATIVO o EXCLUIDA.';
comment on column rma.conciliacion_inventario_linea.moneda is 'Moneda del costo usado; nula sin costo confiable.';
comment on column rma.conciliacion_inventario_linea.criterio_costo is 'Criterio de valorización del costo; nulo sin costo confiable.';
comment on column rma.conciliacion_inventario_linea.costo_fuente is 'Origen del costo (por ejemplo, la recepción de compra); nulo sin costo.';
comment on column rma.conciliacion_inventario_linea.valor_teorico is 'Valor del stock teórico al corte; nulo sin costo.';
comment on column rma.conciliacion_inventario_linea.valor_contado is 'Valor de lo contado; nulo sin costo.';
comment on column rma.conciliacion_inventario_linea.valor_diferencia is 'Valor de la diferencia; nulo sin costo.';
comment on column rma.conciliacion_inventario_movimiento.linea_id is 'Línea de conciliación que representa el movimiento.';
comment on column rma.conciliacion_inventario_movimiento.movimiento_id is 'Movimiento del libro vinculado (un movimiento pertenece a una sola línea).';

-- ---------------------------------------------------------------------------
-- Cerrojo de la conciliación (etapa 3, §10.3 y §7.2)
-- ---------------------------------------------------------------------------
-- Una sola fila. La aplicación de una conciliación, el registro de la carga
-- inicial, los cambios de exclusiones y la limpieza de documentos huérfanos
-- la bloquean en exclusiva (FOR UPDATE) y la actualizan; el alta de un
-- producto, un cambio de exclusiones y un ingreso de la carga inicial toman
-- un bloqueo compartido (FOR KEY SHARE) con los triggers de abajo. Así:
--   * nadie da de alta un producto mientras se aplica una conciliación, y una
--     conciliación no lee el universo mientras un alta sigue sin confirmar
--     (el plan nunca queda incompleto);
--   * la limpieza no borra el PDF de una conciliación que se está aplicando;
--   * un ingreso INV-INICIAL no se cuela mientras se registra CONC-0000.
-- Una transacción SERIALIZABLE que bloquee la fila después de que una
-- conciliación la actualizó falla por serialización y no ve datos viejos.
-- Las consultas registradas del backend no admiten bloqueos advisory ni
-- LOCK TABLE: por eso una fila.
create table if not exists rma.conciliacion_inventario_cerrojo (
  id smallint primary key check (id = 1),
  actualizado_en timestamptz not null default now()
);
insert into rma.conciliacion_inventario_cerrojo (id) values (1) on conflict (id) do nothing;

drop trigger if exists conciliacion_cerrojo_sin_borrado on rma.conciliacion_inventario_cerrojo;
create trigger conciliacion_cerrojo_sin_borrado before delete on rma.conciliacion_inventario_cerrojo
  for each row execute function rma.impedir_borrado();

comment on table rma.conciliacion_inventario_cerrojo is
  'Fila única que serializa la conciliación de inventario con las altas de productos, las exclusiones, la limpieza de documentos y los ingresos de la carga inicial. No guarda datos de negocio.';
comment on column rma.conciliacion_inventario_cerrojo.id is 'Siempre 1: hay una sola fila.';
comment on column rma.conciliacion_inventario_cerrojo.actualizado_en is 'Última vez que una operación exclusiva tomó el cerrojo.';

create or replace function rma.tomar_cerrojo_conciliacion_compartido()
returns trigger
language plpgsql
security definer
set search_path = rma, pg_temp
as $$
begin
  perform 1 from rma.conciliacion_inventario_cerrojo where id = 1 for key share;
  return null;
end;
$$;

comment on function rma.tomar_cerrojo_conciliacion_compartido() is
  'Espera a que termine una conciliación en curso (cerrojo compartido) antes de dar de alta un producto o cambiar una exclusión.';

drop trigger if exists insumo_cerrojo_conciliacion on rma.insumo;
create trigger insumo_cerrojo_conciliacion before insert on rma.insumo
  for each statement execute function rma.tomar_cerrojo_conciliacion_compartido();
drop trigger if exists inventario_exclusion_cerrojo_conciliacion on rma.inventario_exclusion;
create trigger inventario_exclusion_cerrojo_conciliacion before insert or update on rma.inventario_exclusion
  for each statement execute function rma.tomar_cerrojo_conciliacion_compartido();

-- ---------------------------------------------------------------------------
-- La carga inicial es un evento único (DEC-AJ-68)
-- ---------------------------------------------------------------------------
-- La referencia INV-INICIAL-… (sin distinguir mayúsculas) está reservada:
--   * solo un INGRESO con el formato exacto INV-INICIAL-AAAA-MM-DD (una
--     referencia mal escrita no puede trabar la carga inicial);
--   * solo mientras no haya ninguna conciliación (CONC-0000 o una común): un
--     ingreso así quedaría sin vincular y bloquearía toda conciliación
--     posterior (CARGA_INICIAL_SIN_REGISTRAR).
-- Los ingresos posteriores se registran con su origen real. La aplicación
-- también la reserva a la herramienta de saldos iniciales. Corre antes del
-- trigger del libro (orden alfabético) y toma primero el cerrojo, como la
-- conciliación.
create or replace function rma.rechazar_carga_inicial_cerrada()
returns trigger
language plpgsql
security definer
set search_path = rma, pg_temp
as $$
begin
  perform 1 from rma.conciliacion_inventario_cerrojo where id = 1 for key share;
  if new.tipo <> 'INGRESO' or new.referencia !~ '^INV-INICIAL-[0-9]{4}-[0-9]{2}-[0-9]{2}$' then
    raise exception 'La referencia % está reservada para los ingresos de la carga inicial (INV-INICIAL-AAAA-MM-DD).', new.referencia
      using errcode = 'check_violation';
  end if;
  if exists (select 1 from rma.conciliacion_inventario) then
    raise exception 'Ya hay conciliaciones de inventario: la carga inicial está cerrada y un ingreso nuevo no puede usar la referencia %. Registralo con su origen real.', new.referencia
      using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

comment on function rma.rechazar_carga_inicial_cerrada() is
  'Reserva la referencia INV-INICIAL-… a los ingresos de la carga inicial con formato exacto, y la cierra cuando existe alguna conciliación.';

drop trigger if exists movimiento_antes_carga_inicial_cerrada on rma.movimiento_inventario;
create trigger movimiento_antes_carga_inicial_cerrada before insert on rma.movimiento_inventario
  for each row
  when (new.referencia ilike 'INV-INICIAL-%')
  execute function rma.rechazar_carga_inicial_cerrada();

-- ---------------------------------------------------------------------------
-- Auditoría de las exclusiones (§5.2)
-- ---------------------------------------------------------------------------
alter table rma.cambio_configuracion drop constraint if exists cambio_configuracion_entidad_check;
alter table rma.cambio_configuracion add constraint cambio_configuracion_entidad_check
  check (entidad in (
    'TIPO_REPARACION', 'MESA_TRABAJO', 'USUARIO', 'PERMISO', 'INSUMO',
    'MOTIVO', 'PLANTILLA', 'PARAMETRO', 'CHECKLIST', 'PROVEEDOR', 'MEDIO_PAGO',
    'EMPRESA', 'TEXTO_LEGAL', 'MODELO_EQUIPO', 'PRECIO_MODELO',
    'CATEGORIA_INSUMO', 'FABRICANTE_REPUESTO',
    'CLASE_REPARACION', 'VARIANTE_REPARACION', 'COMPATIBILIDAD_REPARACION',
    'EQUIVALENCIA_MODELO', 'INVENTARIO_EXCLUSION'
  ));

comment on column rma.cambio_configuracion.entidad is
  'Catálogo cambiado: TIPO_REPARACION, MESA_TRABAJO, USUARIO, PERMISO, INSUMO, MOTIVO, PLANTILLA, PARAMETRO, CHECKLIST, PROVEEDOR, MEDIO_PAGO, EMPRESA, TEXTO_LEGAL, MODELO_EQUIPO, PRECIO_MODELO, CATEGORIA_INSUMO, FABRICANTE_REPUESTO, CLASE_REPARACION, VARIANTE_REPARACION, COMPATIBILIDAD_REPARACION, EQUIVALENCIA_MODELO o INVENTARIO_EXCLUSION (SKU excluido de la conciliación de inventario).';

grant select, insert on rma.inventario_exclusion to rma_backend;
grant update (motivo, activo) on rma.inventario_exclusion to rma_backend;
grant select, insert on rma.conciliacion_inventario to rma_backend;
grant select, insert on rma.conciliacion_inventario_linea to rma_backend;
grant select, insert on rma.conciliacion_inventario_movimiento to rma_backend;
grant select, update (actualizado_en) on rma.conciliacion_inventario_cerrojo to rma_backend;
