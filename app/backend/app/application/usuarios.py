"""Usuarios y contrasenas desde Configuracion -> Usuarios (VAL-37,
DEC-AJ-48).

Supabase Auth autentica y guarda las contrasenas; RMA administra a la
persona (nombre, roles, estado) y el estado de su credencial. Lo hace
Administracion (``permisos.ROLES_ADMINISTRAR``, el permiso de Usuarios y
roles) y solo sobre PostgreSQL (DC23); la contrasena propia la cambia cada
persona.

- **Alta**: usuario de RMA (``USR-NNN``), sus roles y su cuenta de acceso
  con una contrasena temporal: la fija de UAT (``123456``) solo si el
  entorno lo habilita; si no, una aleatoria que Administracion ve una vez.
  Queda «Debe cambiar contrasena».
- **Datos y estado**: nombre, activar o desactivar (nunca el ultimo
  Administrador activo ni el propio usuario).
- **Restablecer**: otra temporal, «Debe cambiar contrasena» y las sesiones
  anteriores cerradas. Administracion nunca conoce la anterior.
- **Habilitar acceso**: la cuenta de un usuario existente que no tiene.
- **Cambiar la propia**: verifica la actual, exige una personal segura,
  cierra las demas sesiones y quita la obligacion de cambio.

Cada evento queda en ``rma.cambio_configuracion`` (entidad USUARIO) con
actor, fecha, accion y usuario afectado; nunca con el secreto.

Orden de las operaciones: la cuenta de Supabase se toca al final de la
transaccion de RMA. Si Supabase falla, la transaccion se revierte y nada
cambia; si se creo una cuenta y despues falla RMA, se elimina.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.domain.models import (
    CambioConfiguracion,
    EntidadConfiguracion,
    RolUsuario,
    Usuario,
)
from app.integraciones.cuentas_auth import (
    CuentasError,
    CuentasNoDisponiblesError,
    ProveedorCuentas,
)
from app.repositories.usuarios import (
    EstadoCredencial,
    NuevoUsuario,
    UsuariosRepository,
)
from app.services import permisos
from app.services.autorizacion import validar_alguno_de
from app.services.contrasenas import (
    MENSAJES,
    ContrasenaTemporal,
    TipoTemporal,
    motivos_contrasena_debil,
)
from app.services.exceptions import (
    DemasiadosIntentosError,
    EntidadNoEncontradaError,
    PrecondicionInvalidaError,
)
from app.services.roles import CAMPO_ROLES, ORDEN_ROLES, texto_roles

from .contexto import ApplicationContext

registro = logging.getLogger(__name__)

FORMATO_USUARIO = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")
MAXIMO_INTENTOS = 5
BLOQUEO_INTENTOS = timedelta(minutes=15)
# Un restablecimiento cierra todas las sesiones iniciadas hasta ese
# instante. El cambio de la propia, las anteriores: la persona vuelve a
# entrar enseguida con la nueva y ese inicio (con el reloj de Supabase
# apenas atrasado) no se rechaza; se toleran 2 s.
TOLERANCIA_SESIONES = timedelta(seconds=2)

CAMPO_ALTA = "alta"
CAMPO_NOMBRE = "nombre"
CAMPO_ACTIVO = "activo"
CAMPO_ACCESO = "acceso"
CAMPO_CONTRASENA = "contrasena"


class UsuarioAccesoEnUsoError(PrecondicionInvalidaError):
    codigo = "USUARIO_ACCESO_EN_USO"


class UsuarioSinAccesoError(PrecondicionInvalidaError):
    codigo = "USUARIO_SIN_ACCESO"


class AccesoDemoError(PrecondicionInvalidaError):
    """Sin inicio de sesion real (modo demo) no hay contrasenas."""

    codigo = "SIN_AUTENTICACION_REAL"


class ContrasenaInvalidaError(PrecondicionInvalidaError):
    """La contrasena nueva no se acepta (409, con su motivo)."""

    def __init__(self, codigo: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.codigo = codigo


class ContrasenaActualIncorrectaError(PrecondicionInvalidaError):
    codigo = "CONTRASENA_ACTUAL_INCORRECTA"


@dataclass(frozen=True)
class ResultadoAcceso:
    """El usuario y, si se emitio, su contrasena temporal."""

    usuario: Usuario
    temporal: ContrasenaTemporal | None = None


def _repositorio(contexto: ApplicationContext) -> UsuariosRepository:
    if contexto.usuarios is None:
        raise PrecondicionInvalidaError(
            "La administracion de usuarios funciona sobre la base "
            "PostgreSQL (DC23); en el modo JSON es de solo lectura."
        )
    return contexto.usuarios


def _cuentas(contexto: ApplicationContext) -> ProveedorCuentas:
    if not contexto.acceso_real:
        raise AccesoDemoError(
            "Sin inicio de sesion real (modo demo) no hay contraseñas que "
            "administrar."
        )
    if contexto.cuentas is None:
        raise CuentasNoDisponiblesError(
            "La administracion de cuentas de acceso no esta configurada en "
            "este entorno."
        )
    return contexto.cuentas


def _administrador(contexto: ApplicationContext, usuario_id: str) -> Usuario:
    actor = contexto.catalogos.obtener_usuario(usuario_id)
    validar_alguno_de(actor, permisos.ROLES_ADMINISTRAR)
    return actor


def normalizar_usuario_acceso(texto: str) -> str:
    usuario = (texto or "").strip().lower()
    if not FORMATO_USUARIO.fullmatch(usuario):
        raise PrecondicionInvalidaError(
            "Usuario de acceso invalido: 3 a 32 caracteres, minusculas, "
            "digitos, punto, guion o guion bajo, empezando con letra o "
            "digito."
        )
    return usuario


def identidad_de_acceso(contexto: ApplicationContext, usuario: str) -> str:
    return f"{normalizar_usuario_acceso(usuario)}@{contexto.dominio_usuarios}"


def _corte_de_sesiones(fecha: datetime) -> datetime:
    return fecha.replace(microsecond=0) - TOLERANCIA_SESIONES


def _cambio(
    destino: str, campo: str, anterior, nuevo, *, actor: str, fecha
) -> CambioConfiguracion:
    return CambioConfiguracion(
        entidad=EntidadConfiguracion.USUARIO,
        clave=destino,
        campo=campo,
        valor_anterior=anterior,
        valor_nuevo=nuevo,
        usuario_id=actor,
        fecha=fecha,
    )


def _texto_temporal(temporal: ContrasenaTemporal) -> str:
    # Solo el tipo: nunca el valor.
    return f"TEMPORAL_{temporal.tipo.value}"


def _estado(repo: UsuariosRepository, codigo: str) -> EstadoCredencial:
    estado = repo.estado(codigo)
    if estado is None:
        raise EntidadNoEncontradaError(f"No existe el usuario {codigo}")
    return estado


def _roles_ordenados(roles: Collection[RolUsuario]) -> tuple[RolUsuario, ...]:
    pedidos = tuple(dict.fromkeys(roles))
    if not pedidos:
        raise PrecondicionInvalidaError("El usuario necesita al menos un rol.")
    # El primero elegido es el principal; el resto, en el orden de siempre.
    principal = pedidos[0]
    return (principal, *(r for r in ORDEN_ROLES if r in pedidos[1:]))


def _eliminar_cuenta(cuentas: ProveedorCuentas, cuenta_id: str) -> None:
    try:
        cuentas.eliminar(cuenta_id)
    except CuentasError:
        # Una cuenta sin vincular no entra a RMA (403 USUARIO_NO_HABILITADO).
        registro.warning(
            "No se pudo eliminar la cuenta de acceso recien creada de un "
            "alta que fallo; queda sin vincular."
        )


def _usuario(contexto: ApplicationContext, codigo: str) -> Usuario:
    with contexto.lectura():
        return contexto.catalogos.obtener_usuario(codigo)


def crear_usuario(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    nombre: str,
    usuario_acceso: str | None,
    roles: Collection[RolUsuario],
) -> ResultadoAcceso:
    """Alta de un usuario con sus roles y, con sesion real, su cuenta de
    acceso con contrasena temporal («Debe cambiar contrasena»)."""
    repo = _repositorio(contexto)
    actor = _administrador(contexto, usuario_id)
    nombre = (nombre or "").strip()
    if not nombre:
        raise PrecondicionInvalidaError("El nombre es obligatorio.")
    ordenados = _roles_ordenados(roles)
    cuentas = _cuentas(contexto) if contexto.acceso_real else None
    if cuentas is not None and not usuario_acceso:
        raise PrecondicionInvalidaError("El usuario de acceso es obligatorio.")
    identidad = (
        identidad_de_acceso(contexto, usuario_acceso)
        if usuario_acceso
        else None
    )
    temporal = contexto.politica_temporal.nueva() if cuentas else None
    fecha = contexto.ahora()
    cuenta_id: str | None = None
    try:
        with contexto.transaccion():
            if identidad and repo.codigo_de_acceso(identidad):
                raise UsuarioAccesoEnUsoError(
                    "Ya hay un usuario con ese usuario de acceso."
                )
            codigo = repo.siguiente_codigo()
            repo.insertar(
                NuevoUsuario(
                    codigo=codigo,
                    nombre=nombre,
                    email=identidad,
                    roles=ordenados,
                    contrasena_temporal_hasta=(
                        fecha + contexto.politica_temporal.vigencia
                        if temporal
                        else None
                    ),
                ),
                actor=actor.id,
                fecha=fecha,
            )
            cambios = [
                _cambio(
                    codigo,
                    CAMPO_ALTA,
                    None,
                    nombre,
                    actor=actor.id,
                    fecha=fecha,
                ),
                _cambio(
                    codigo,
                    CAMPO_ROLES,
                    None,
                    texto_roles(ordenados),
                    actor=actor.id,
                    fecha=fecha,
                ),
            ]
            if identidad:
                cambios.append(
                    _cambio(
                        codigo,
                        CAMPO_ACCESO,
                        None,
                        identidad.split("@", 1)[0],
                        actor=actor.id,
                        fecha=fecha,
                    )
                )
            if temporal:
                cambios.append(
                    _cambio(
                        codigo,
                        CAMPO_CONTRASENA,
                        None,
                        _texto_temporal(temporal),
                        actor=actor.id,
                        fecha=fecha,
                    )
                )
            repo.auditar(cambios)
            if cuentas is not None and temporal is not None and identidad:
                cuenta_id = cuentas.crear(identidad, temporal.valor)
                repo.vincular(codigo, cuenta_id=cuenta_id, email=identidad)
    except Exception:
        if cuentas is not None and cuenta_id is not None:
            _eliminar_cuenta(cuentas, cuenta_id)
        raise
    return ResultadoAcceso(_usuario(contexto, codigo), temporal)


def editar_usuario(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    destino_id: str,
    nombre: str | None = None,
    activo: bool | None = None,
) -> Usuario:
    """Nombre y estado. Nunca deja el sistema sin un Administrador activo
    ni desactiva al propio usuario."""
    repo = _repositorio(contexto)
    actor = _administrador(contexto, usuario_id)
    fecha = contexto.ahora()
    with contexto.transaccion():
        # Primero los Administradores (en orden de codigo) y despues el
        # usuario: dos desactivaciones a la vez no se bloquean entre si.
        activos = repo.administradores_activos() if activo is False else []
        estado = _estado(repo, destino_id)
        nuevo_nombre = estado.nombre if nombre is None else nombre.strip()
        if not nuevo_nombre:
            raise PrecondicionInvalidaError("El nombre es obligatorio.")
        nuevo_activo = estado.activo if activo is None else activo
        cambios = []
        if nuevo_nombre != estado.nombre:
            cambios.append(
                _cambio(
                    destino_id,
                    CAMPO_NOMBRE,
                    estado.nombre,
                    nuevo_nombre,
                    actor=actor.id,
                    fecha=fecha,
                )
            )
        if nuevo_activo != estado.activo:
            if not nuevo_activo:
                if destino_id == actor.id:
                    raise PrecondicionInvalidaError(
                        "No podés desactivar tu propio usuario."
                    )
                administradores = [c for c in activos if c != destino_id]
                if not administradores:
                    raise PrecondicionInvalidaError(
                        "El cambio dejaria el sistema sin un Administrador "
                        "activo."
                    )
            cambios.append(
                _cambio(
                    destino_id,
                    CAMPO_ACTIVO,
                    "ACTIVO" if estado.activo else "INACTIVO",
                    "ACTIVO" if nuevo_activo else "INACTIVO",
                    actor=actor.id,
                    fecha=fecha,
                )
            )
        if not cambios:
            raise PrecondicionInvalidaError(
                f"El usuario {destino_id} ya tiene esos datos: no hay cambios."
            )
        repo.guardar_datos(
            destino_id, nombre=nuevo_nombre, activo=nuevo_activo
        )
        repo.auditar(cambios)
    return _usuario(contexto, destino_id)


def restablecer_contrasena(
    contexto: ApplicationContext, *, usuario_id: str, destino_id: str
) -> ResultadoAcceso:
    """Otra contrasena temporal, «Debe cambiar contrasena» y las sesiones
    anteriores cerradas. No hace falta (ni se conoce) la anterior."""
    repo = _repositorio(contexto)
    cuentas = _cuentas(contexto)
    actor = _administrador(contexto, usuario_id)
    temporal = contexto.politica_temporal.nueva()
    fecha = contexto.ahora()
    with contexto.transaccion():
        estado = _estado(repo, destino_id)
        if not estado.cuenta_id:
            raise UsuarioSinAccesoError(
                f"El usuario {destino_id} no tiene cuenta de acceso: "
                "habilitá su acceso."
            )
        repo.marcar_temporal(
            destino_id,
            hasta=fecha + contexto.politica_temporal.vigencia,
            sesiones_desde=fecha,
        )
        repo.auditar(
            [
                _cambio(
                    destino_id,
                    CAMPO_CONTRASENA,
                    None,
                    f"RESTABLECIDA_{_texto_temporal(temporal)}",
                    actor=actor.id,
                    fecha=fecha,
                )
            ]
        )
        # Ultimo paso: si Supabase falla, nada de lo anterior queda.
        cuentas.fijar_contrasena(estado.cuenta_id, temporal.valor)
    return ResultadoAcceso(_usuario(contexto, destino_id), temporal)


def habilitar_acceso(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    destino_id: str,
    usuario_acceso: str,
) -> ResultadoAcceso:
    """La cuenta de acceso de un usuario existente que no la tiene
    (transicion de los usuarios sin inicio de sesion real)."""
    repo = _repositorio(contexto)
    cuentas = _cuentas(contexto)
    actor = _administrador(contexto, usuario_id)
    identidad = identidad_de_acceso(contexto, usuario_acceso)
    temporal = contexto.politica_temporal.nueva()
    fecha = contexto.ahora()
    cuenta_id: str | None = None
    try:
        with contexto.transaccion():
            estado = _estado(repo, destino_id)
            if estado.cuenta_id:
                raise PrecondicionInvalidaError(
                    f"El usuario {destino_id} ya tiene cuenta de acceso: "
                    "restablecé su contraseña."
                )
            otro = repo.codigo_de_acceso(identidad)
            if otro and otro != destino_id:
                raise UsuarioAccesoEnUsoError(
                    "Ya hay un usuario con ese usuario de acceso."
                )
            repo.marcar_temporal(
                destino_id,
                hasta=fecha + contexto.politica_temporal.vigencia,
                sesiones_desde=fecha,
            )
            repo.auditar(
                [
                    _cambio(
                        destino_id,
                        CAMPO_ACCESO,
                        estado.usuario_acceso,
                        identidad.split("@", 1)[0],
                        actor=actor.id,
                        fecha=fecha,
                    ),
                    _cambio(
                        destino_id,
                        CAMPO_CONTRASENA,
                        None,
                        _texto_temporal(temporal),
                        actor=actor.id,
                        fecha=fecha,
                    ),
                ]
            )
            cuenta_id = cuentas.crear(identidad, temporal.valor)
            repo.vincular(destino_id, cuenta_id=cuenta_id, email=identidad)
    except Exception:
        if cuenta_id is not None:
            _eliminar_cuenta(cuentas, cuenta_id)
        raise
    return ResultadoAcceso(_usuario(contexto, destino_id), temporal)


def cambiar_contrasena_propia(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    actual: str,
    nueva: str,
    confirmacion: str,
) -> Usuario:
    """La persona fija su contrasena personal: verifica la actual (5
    intentos fallidos bloquean el cambio 15 minutos), exige la politica,
    cierra las sesiones anteriores y quita «Debe cambiar contrasena»."""
    repo = _repositorio(contexto)
    cuentas = _cuentas(contexto)
    ahora = contexto.ahora()
    with contexto.transaccion():
        estado = _estado(repo, usuario_id)
    if not estado.cuenta_id or not estado.email:
        raise UsuarioSinAccesoError("Tu usuario no tiene cuenta de acceso.")
    bloqueo = estado.contrasena_bloqueada_hasta
    if bloqueo is not None and bloqueo > ahora:
        raise DemasiadosIntentosError(_mensaje_bloqueo(bloqueo, ahora))
    if nueva != confirmacion:
        raise ContrasenaInvalidaError(
            "CONFIRMACION_NO_COINCIDE",
            "La contraseña nueva y su confirmación no coinciden.",
        )
    motivos = motivos_contrasena_debil(
        nueva, usuario_acceso=estado.usuario_acceso
    )
    if motivos:
        raise ContrasenaInvalidaError(
            "CONTRASENA_DEBIL",
            "La contraseña nueva no es segura: "
            + " ".join(MENSAJES[m] for m in motivos),
        )
    if nueva == actual:
        raise ContrasenaInvalidaError(
            "CONTRASENA_REPETIDA",
            "La contraseña nueva tiene que ser distinta de la actual.",
        )
    if not cuentas.verificar(estado.email, actual):
        with contexto.transaccion():
            bloqueo = repo.registrar_fallo(
                usuario_id,
                maximo=MAXIMO_INTENTOS,
                bloqueo_hasta=ahora + BLOQUEO_INTENTOS,
            )
        if bloqueo is not None and bloqueo > ahora:
            raise DemasiadosIntentosError(_mensaje_bloqueo(bloqueo, ahora))
        raise ContrasenaActualIncorrectaError(
            "La contraseña actual no es correcta."
        )
    with contexto.transaccion():
        repo.contrasena_personal(
            usuario_id, fecha=ahora, sesiones_desde=_corte_de_sesiones(ahora)
        )
        repo.auditar(
            [
                _cambio(
                    usuario_id,
                    CAMPO_CONTRASENA,
                    None,
                    "CAMBIADA_POR_EL_USUARIO",
                    actor=usuario_id,
                    fecha=ahora,
                )
            ]
        )
        cuentas.fijar_contrasena(estado.cuenta_id, nueva)
    return _usuario(contexto, usuario_id)


def _mensaje_bloqueo(bloqueo: datetime, ahora: datetime) -> str:
    minutos = max(1, int((bloqueo - ahora).total_seconds() // 60) + 1)
    return (
        "Demasiados intentos con la contraseña actual. Probá de nuevo en "
        f"{minutos} min."
    )


def temporal_para_mostrar(temporal: ContrasenaTemporal | None) -> dict | None:
    """Lo que la respuesta puede llevar de la temporal: el tipo y, solo si
    es aleatoria, el valor (una sola vez, para entregarlo en persona)."""
    if temporal is None:
        return None
    if temporal.tipo is TipoTemporal.FIJA_UAT:
        return {"tipo": temporal.tipo.value}
    return {"tipo": temporal.tipo.value, "valor": temporal.valor}
