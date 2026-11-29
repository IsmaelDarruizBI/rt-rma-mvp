"""Usuarios y contrasenas (VAL-37, DEC-AJ-48).

    POST /api/admin/users                        alta (rol y acceso)
    PUT  /api/admin/users/{codigo}               nombre, activar o desactivar
    POST /api/admin/users/{codigo}/password-reset
                                                 restablecer la contrasena
    POST /api/admin/users/{codigo}/access        habilitar el acceso de un
                                                 usuario existente sin cuenta
    POST /api/me/password                        cambiar la propia

Las de ``/api/admin`` son de Administracion (``ROLES_ADMINISTRAR``, el
permiso de Usuarios y roles): 403 con sesion real para los demas roles, y
el caso de uso lo vuelve a validar. ``GET /api/admin/users`` y los roles
(``PUT /api/admin/users/{codigo}/roles``) siguen en ``configuracion.py``.

Las respuestas nunca llevan contrasenas ni hashes. Unica excepcion: la
temporal ALEATORIA del alta o del restablecimiento (fuera de UAT), que se
muestra una sola vez a Administracion para entregarla en persona; va con
``Cache-Control: no-store``. La fija de UAT no se devuelve.
"""

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field, SecretStr

from app.application.usuarios import (
    AccesoDemoError,
    ResultadoAcceso,
    cambiar_contrasena_propia,
    crear_usuario,
    editar_usuario,
    habilitar_acceso,
    restablecer_contrasena,
    temporal_para_mostrar,
)
from app.domain.models import RolUsuario
from app.services import permisos

from .dependencias import ContextoDep
from .schemas import UsuarioAccesoOut
from .seguridad import _usuario_del_token, exigir_rol

router = APIRouter(prefix="/api", tags=["usuarios"])
_admin = [exigir_rol(permisos.ROLES_ADMINISTRAR)]


class AltaUsuarioIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    nombre: str = Field(min_length=1, max_length=120)
    # Obligatorio con sesion real; en el modo demo, opcional.
    usuario_acceso: str | None = Field(default=None, max_length=32)
    roles: list[RolUsuario] = Field(min_length=1)


class EdicionUsuarioIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    activo: bool | None = None


class ActorIn(BaseModel):
    usuario_id: str = Field(min_length=1)


class AccesoIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    usuario_acceso: str = Field(min_length=1, max_length=32)


class CambioContrasenaIn(BaseModel):
    # Opcional: el usuario es el de la sesion (si viene, tiene que ser el).
    usuario_id: str | None = None
    actual: SecretStr = Field(min_length=1, max_length=200)
    nueva: SecretStr = Field(min_length=1, max_length=200)
    confirmacion: SecretStr = Field(min_length=1, max_length=200)


class ResultadoAccesoOut(BaseModel):
    usuario: UsuarioAccesoOut
    # {"tipo": "FIJA_UAT"} o {"tipo": "ALEATORIA", "valor": "..."}.
    contrasena_temporal: dict | None = None


def _salida(
    resultado: ResultadoAcceso, respuesta: Response
) -> ResultadoAccesoOut:
    respuesta.headers["Cache-Control"] = "no-store"
    return ResultadoAccesoOut(
        usuario=UsuarioAccesoOut.desde_dominio(resultado.usuario),
        contrasena_temporal=temporal_para_mostrar(resultado.temporal),
    )


@router.post("/admin/users", dependencies=_admin, status_code=201)
def post_usuario(
    cuerpo: AltaUsuarioIn, contexto: ContextoDep, respuesta: Response
) -> ResultadoAccesoOut:
    return _salida(
        crear_usuario(
            contexto,
            usuario_id=cuerpo.usuario_id,
            nombre=cuerpo.nombre,
            usuario_acceso=cuerpo.usuario_acceso,
            roles=cuerpo.roles,
        ),
        respuesta,
    )


@router.put("/admin/users/{codigo}", dependencies=_admin)
def put_usuario(
    codigo: str, cuerpo: EdicionUsuarioIn, contexto: ContextoDep
) -> UsuarioAccesoOut:
    return UsuarioAccesoOut.desde_dominio(
        editar_usuario(
            contexto,
            usuario_id=cuerpo.usuario_id,
            destino_id=codigo,
            nombre=cuerpo.nombre,
            activo=cuerpo.activo,
        )
    )


@router.post("/admin/users/{codigo}/password-reset", dependencies=_admin)
def post_restablecer(
    codigo: str, cuerpo: ActorIn, contexto: ContextoDep, respuesta: Response
) -> ResultadoAccesoOut:
    return _salida(
        restablecer_contrasena(
            contexto, usuario_id=cuerpo.usuario_id, destino_id=codigo
        ),
        respuesta,
    )


@router.post("/admin/users/{codigo}/access", dependencies=_admin)
def post_habilitar_acceso(
    codigo: str, cuerpo: AccesoIn, contexto: ContextoDep, respuesta: Response
) -> ResultadoAccesoOut:
    return _salida(
        habilitar_acceso(
            contexto,
            usuario_id=cuerpo.usuario_id,
            destino_id=codigo,
            usuario_acceso=cuerpo.usuario_acceso,
        ),
        respuesta,
    )


@router.post("/me/password")
def post_cambiar_contrasena(
    request: Request, cuerpo: CambioContrasenaIn, contexto: ContextoDep
) -> UsuarioAccesoOut:
    """La persona cambia su contrasena. Cierra todas sus sesiones (tambien
    esta): el frontend vuelve a iniciar sesion con la nueva."""
    usuario = _usuario_del_token(request, contexto)
    if usuario is None:
        raise AccesoDemoError(
            "Sin inicio de sesion real (modo demo) no hay contraseñas que "
            "cambiar."
        )
    return UsuarioAccesoOut.desde_dominio(
        cambiar_contrasena_propia(
            contexto,
            usuario_id=usuario.id,
            actual=cuerpo.actual.get_secret_value(),
            nueva=cuerpo.nueva.get_secret_value(),
            confirmacion=cuerpo.confirmacion.get_secret_value(),
        )
    )
