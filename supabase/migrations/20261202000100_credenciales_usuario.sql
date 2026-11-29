-- Rosario Tecno RMA — VAL-37 (DEC-AJ-48): gestión de usuarios y
-- contraseñas desde Configuración → Usuarios.
--
-- Aditiva e idempotente. No modifica ninguna fila existente: los usuarios
-- actuales quedan como estaban (sin cambio obligatorio de contraseña y con
-- sus sesiones vigentes). Ninguna cuenta se invalida.
--
-- La contraseña sigue siendo de Supabase Auth (bcrypt): RMA no guarda
-- contraseñas ni hashes. Lo que se agrega es el estado de la credencial
-- que RMA hace cumplir en el backend:
--
--   * `debe_cambiar_contrasena`: la contraseña es temporal (alta o
--     restablecimiento). Con sesión real, el backend solo admite `GET /api/me`
--     y `POST /api/me/password` hasta que la persona fija la suya;
--   * `contrasena_temporal_hasta`: después de ese momento la temporal ya no
--     sirve (403): Administración la restablece de nuevo;
--   * `sesiones_desde`: un token autenticado antes de este momento se
--     rechaza (401), aunque se haya renovado. Así un restablecimiento o un
--     cambio cierra las sesiones anteriores aunque el token se verifique
--     localmente;
--   * `intentos_contrasena` y `contrasena_bloqueada_hasta`: los intentos
--     fallidos de la contraseña actual al cambiarla (la protección del inicio
--     de sesión es el límite de Supabase Auth);
--   * `contrasena_cambiada_en`: el último cambio hecho por la persona.
--
-- Los eventos (alta, rol, estado, restablecimiento y cambio) se auditan en
-- `rma.cambio_configuracion` (entidad USUARIO), nunca con el secreto.

alter table rma.usuario
  add column if not exists debe_cambiar_contrasena boolean not null default false,
  add column if not exists contrasena_temporal_hasta timestamptz,
  add column if not exists sesiones_desde timestamptz,
  add column if not exists intentos_contrasena integer not null default 0,
  add column if not exists contrasena_bloqueada_hasta timestamptz,
  add column if not exists contrasena_cambiada_en timestamptz;

alter table rma.usuario drop constraint if exists usuario_intentos_contrasena_check;
alter table rma.usuario add constraint usuario_intentos_contrasena_check
  check (intentos_contrasena >= 0);

-- Una contraseña temporal siempre tiene vencimiento.
alter table rma.usuario drop constraint if exists usuario_temporal_con_vencimiento;
alter table rma.usuario add constraint usuario_temporal_con_vencimiento
  check (not debe_cambiar_contrasena or contrasena_temporal_hasta is not null);

comment on column rma.usuario.debe_cambiar_contrasena is
  'VAL-37: la contraseña es temporal (alta o restablecimiento por Administración). Con sesión real solo puede consultar su usuario y fijar su contraseña personal.';
comment on column rma.usuario.contrasena_temporal_hasta is
  'VAL-37: hasta cuándo sirve la contraseña temporal; después, Administración la restablece de nuevo.';
comment on column rma.usuario.sesiones_desde is
  'VAL-37: las sesiones iniciadas antes de este momento se rechazan (restablecimiento o cambio de contraseña); vacío: todas las vigentes.';
comment on column rma.usuario.intentos_contrasena is
  'VAL-37: intentos fallidos seguidos de la contraseña actual al cambiarla.';
comment on column rma.usuario.contrasena_bloqueada_hasta is
  'VAL-37: el cambio de contraseña queda bloqueado hasta este momento por intentos fallidos.';
comment on column rma.usuario.contrasena_cambiada_en is
  'VAL-37: último cambio de contraseña hecho por la persona (nunca el secreto).';

-- La identidad interna de acceso (`<usuario>@<dominio>`) ya es única sin
-- distinguir mayúsculas (`usuario_email_unico`).

-- ---------------------------------------------------------------------------
-- Código de los usuarios nuevos: USR-NNN
-- ---------------------------------------------------------------------------
-- Los usuarios existentes conservan su código (ADMIN-001, RECEP-001…): lo
-- registran los eventos y documentos. Los nuevos usan un prefijo que no
-- depende del rol (el rol puede cambiar; el código, no).
create sequence if not exists rma.codigo_usr_seq;
comment on sequence rma.codigo_usr_seq is 'Número de los códigos USR-NNN de usuario (rma.siguiente_codigo).';

do $$
declare
  v_maximo bigint;
begin
  select coalesce(max(substring(codigo from '^USR-([0-9]{1,18})$')::bigint), 0)
    into v_maximo from rma.usuario;
  if v_maximo > 0 then
    perform setval('rma.codigo_usr_seq', v_maximo, true);
  end if;
end;
$$;

create or replace function rma.siguiente_codigo(p_prefijo text)
returns text
language plpgsql
volatile
set search_path = rma, pg_temp
as $$
declare
  v_numero bigint;
  v_ancho integer;
  v_codigo text;
  v_usado boolean;
  v_intentos integer := 0;
begin
  loop
    v_intentos := v_intentos + 1;
    if v_intentos > 100000 then
      raise exception 'No hay un código % libre.', p_prefijo using errcode = 'unique_violation';
    end if;
    case p_prefijo
      when 'TR' then v_numero := nextval('rma.codigo_tr_seq'); v_ancho := 3;
      when 'CANC' then v_numero := nextval('rma.codigo_canc_seq'); v_ancho := 3;
      when 'INT' then v_numero := nextval('rma.codigo_int_seq'); v_ancho := 3;
      when 'INS' then v_numero := nextval('rma.codigo_ins_seq'); v_ancho := 3;
      when 'PRV' then v_numero := nextval('rma.codigo_prv_seq'); v_ancho := 4;
      when 'CHK' then v_numero := nextval('rma.codigo_chk_seq'); v_ancho := 4;
      when 'SC' then v_numero := nextval('rma.codigo_sc_seq'); v_ancho := 6;
      when 'OC' then v_numero := nextval('rma.codigo_oc_seq'); v_ancho := 6;
      when 'RGA' then v_numero := nextval('rma.codigo_rga_seq'); v_ancho := 6;
      when 'MOD' then v_numero := nextval('rma.codigo_mod_seq'); v_ancho := 4;
      when 'CAT' then v_numero := nextval('rma.codigo_cat_seq'); v_ancho := 3;
      when 'FAB' then v_numero := nextval('rma.codigo_fab_seq'); v_ancho := 3;
      when 'EST' then v_numero := nextval('rma.codigo_est_seq'); v_ancho := 3;
      when 'CR' then v_numero := nextval('rma.codigo_cr_seq'); v_ancho := 3;
      when 'USR' then v_numero := nextval('rma.codigo_usr_seq'); v_ancho := 3;
      else
        raise exception 'Prefijo de código desconocido: %', p_prefijo using errcode = 'invalid_parameter_value';
    end case;
    -- Sin truncar: lpad corta los números más largos que el ancho.
    v_codigo := p_prefijo || '-' || lpad(v_numero::text, greatest(v_ancho, length(v_numero::text)), '0');
    v_usado := case p_prefijo
      when 'TR' then exists (select 1 from rma.tipo_reparacion where upper(codigo) = v_codigo)
      when 'CANC' then exists (select 1 from rma.motivo_operativo where upper(codigo) = v_codigo)
      when 'INT' then exists (select 1 from rma.motivo_operativo where upper(codigo) = v_codigo)
      when 'INS' then exists (
        select 1 from rma.insumo where upper(clave) = v_codigo or upper(codigo) = v_codigo)
      when 'PRV' then exists (select 1 from rma.proveedor where upper(codigo) = v_codigo)
      when 'CHK' then exists (select 1 from rma.checklist_pregunta where upper(codigo) = v_codigo)
      when 'SC' then exists (select 1 from rma.solicitud_compra where codigo = v_codigo)
      when 'OC' then exists (select 1 from rma.orden_compra where codigo = v_codigo)
      when 'RGA' then exists (select 1 from rma.reclamo_garantia where codigo = v_codigo)
      when 'MOD' then exists (select 1 from rma.modelo_equipo where upper(codigo) = v_codigo)
      when 'CAT' then exists (select 1 from rma.categoria_insumo where codigo = v_codigo)
      when 'FAB' then exists (select 1 from rma.fabricante_repuesto where codigo = v_codigo)
      when 'EST' then exists (select 1 from rma.mesa_trabajo where upper(codigo) = v_codigo)
      when 'CR' then exists (select 1 from rma.clase_reparacion where upper(codigo) = v_codigo)
      when 'USR' then exists (select 1 from rma.usuario where upper(codigo) = v_codigo)
    end;
    exit when not v_usado;
  end loop;
  return v_codigo;
end;
$$;

comment on function rma.siguiente_codigo(text) is
  'Código siguiente libre de un prefijo (TR, CANC, INT, INS, PRV, CHK, SC, OC, RGA, MOD, CAT, FAB, EST, CR, USR): secuencia propia, ancho mínimo sin truncar y salto de los códigos ya usados. Puede dejar huecos; nunca repite.';

grant usage on sequence rma.codigo_usr_seq to rma_backend;
