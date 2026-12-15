"""Autenticacion y autorizacion de la API.

Con ``RMA_AUTH_MODO=supabase`` todo endpoint, salvo ``/health``, exige
``Authorization: Bearer <token de Supabase Auth>``:

- **401** sin token, con un token invalido o vencido;
- **403** si la identidad no esta vinculada a un usuario de RMA
  (``rma.usuario.auth_user_id``), si el usuario esta inactivo, si el
  ``usuario_id`` que llega en la consulta o en el cuerpo no es el del
  token (no se acepta actuar en nombre de otro), o si su rol no puede usar
  una ruta administrativa (``exigir_rol``).

Las reglas de negocio no cambian: los casos de uso siguen recibiendo el
``usuario_id`` y validando rol, titular y estado como siempre. Lo nuevo
es que ese ``usuario_id`` ahora esta probado. Como el alcance de las
claves de idempotencia es ``(usuario_id, clave)``, cada identidad tiene
sus propias claves.

VAL-37 (DEC-AJ-48), tambien con sesion real:

- **401** si la sesion se inicio antes de ``rma.usuario.sesiones_desde``
  (un restablecimiento o un cambio de contrasena cerro las anteriores);
- **403 CAMBIO_CONTRASENA_REQUERIDO** mientras la contrasena sea temporal:
  solo ``GET /api/me`` y ``POST /api/me/password`` responden. No alcanza
  con ocultar pantallas: lo corta la API;
- **403 CONTRASENA_TEMPORAL_VENCIDA** si la temporal vencio (tambien para
  cambiarla): la restablece Administracion.

Con ``RMA_AUTH_MODO=demo`` (desarrollo local y tests) nada de esto se
aplica: la API se comporta como antes.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from app.core.autenticacion import (
    AutenticacionNoDisponibleError,
    TokenInvalidoError,
    VerificadorDeTokens,
)
from app.domain.models import RolUsuario, Usuario

from .dependencias import ContextoDep
from .schemas import UsuarioAccesoOut


class AccesoDenegadoError(Exception):
    """Autenticado, pero sin permiso para este pedido (403)."""

    def __init__(self, codigo: str, mensaje: str) -> None:
        super().__init__(mensaje)
        self.codigo = codigo


class SesionRevocadaError(TokenInvalidoError):
    """La sesion es anterior a un restablecimiento o cambio (401)."""


# Lo unico que responde con una contrasena temporal (VAL-37).
RUTAS_CON_TEMPORAL = frozenset({"/api/me", "/api/me/password"})


class Autenticacion:
    """Lo que la app necesita para identificar a quien llama."""

    def __init__(self, verificador: VerificadorDeTokens | None) -> None:
        self.verificador = verificador

    @property
    def activa(self) -> bool:
        return self.verificador is not None


def _usuario_del_token(request: Request, contexto) -> Usuario | None:
    autenticacion: Autenticacion = request.app.state.autenticacion
    if not autenticacion.activa:
        return None
    if hasattr(request.state, "usuario"):
        _exigir_credencial_vigente(
            request, request.state.usuario, contexto.ahora()
        )
        return request.state.usuario
    encabezado = request.headers.get("authorization", "")
    esquema, _, token = encabezado.partition(" ")
    if esquema.lower() != "bearer" or not token.strip():
        raise TokenInvalidoError("Falta iniciar sesion.")
    identidad = autenticacion.verificador.verificar(token.strip())
    # Sin memoria entre pedidos: desactivar a alguien o cambiarle el rol en
    # la base vale desde el pedido siguiente (el token se verifica local).
    usuario = contexto.catalogos.obtener_usuario_por_identidad(identidad.sub)
    if usuario is None:
        raise AccesoDenegadoError(
            "USUARIO_NO_HABILITADO",
            "La cuenta no esta habilitada en RMA. Pedile acceso a "
            "Administracion.",
        )
    if not usuario.activo:
        raise AccesoDenegadoError(
            "USUARIO_INACTIVO", "La cuenta esta inactiva en RMA."
        )
    desde = usuario.sesiones_desde
    # ``amr`` tiene resolucion de segundos: se compara al segundo.
    if desde is not None and identidad.autenticado_en < int(desde.timestamp()):
        raise SesionRevocadaError(
            "La sesion se cerro porque cambio la contrasena. Volve a "
            "iniciar sesion."
        )
    request.state.usuario = usuario
    _exigir_credencial_vigente(request, usuario, contexto.ahora())
    return usuario


def _exigir_credencial_vigente(
    request: Request, usuario: Usuario, ahora: datetime
) -> None:
    """VAL-37: con contrasena temporal, solo la sesion y el cambio."""
    if not usuario.debe_cambiar_contrasena:
        return
    hasta = usuario.contrasena_temporal_hasta
    if hasta is not None and hasta <= ahora:
        raise AccesoDenegadoError(
            "CONTRASENA_TEMPORAL_VENCIDA",
            "La contraseña temporal venció. Pedile a Administración que la "
            "restablezca.",
        )
    if request.url.path not in RUTAS_CON_TEMPORAL:
        raise AccesoDenegadoError(
            "CAMBIO_CONTRASENA_REQUERIDO",
            "Tenés que cambiar la contraseña temporal antes de seguir.",
        )


async def _usuarios_declarados(request: Request) -> list[str]:
    """Los ``usuario_id`` que el pedido dice traer (consulta y cuerpo)."""
    declarados = request.query_params.getlist("usuario_id")
    tipo = request.headers.get("content-type", "")
    if request.method in ("POST", "PUT", "PATCH") and tipo.startswith(
        "application/json"
    ):
        try:
            cuerpo: Any = json.loads(await request.body() or b"null")
        except ValueError:
            cuerpo = None  # FastAPI responde 422 al validar el cuerpo.
        if isinstance(cuerpo, dict) and "usuario_id" in cuerpo:
            declarados.append(cuerpo["usuario_id"])
    return declarados


async def exigir_identidad(request: Request, contexto: ContextoDep) -> None:
    """Dependencia de todos los routers (salvo ``/health``).

    La busqueda del usuario puede ir a la base: corre en el pool de hilos
    para no bloquear el bucle de eventos."""
    usuario = await run_in_threadpool(_usuario_del_token, request, contexto)
    if usuario is None:
        return
    for declarado in await _usuarios_declarados(request):
        if declarado != usuario.id:
            raise AccesoDenegadoError(
                "IDENTIDAD_NO_COINCIDE",
                "El pedido indica otro usuario que el de la sesion.",
            )


def exigir_rol(*permitidos: Sequence[RolUsuario]):
    """Ruta protegida: con sesion real, solo quien tiene ALGUNO de esos
    permisos (403). Cada argumento es un ``Permiso`` configurable o una
    tupla fija de roles.

    Son los mismos permisos que valida el caso de uso; aca se corta antes,
    sin ejecutar nada. En modo ``demo`` no hace nada. La dependencia lleva
    sus permisos en ``permisos`` para la prueba de la matriz de rutas
    (CFG-02).
    """

    def dependencia(request: Request, contexto: ContextoDep) -> None:
        usuario = _usuario_del_token(request, contexto)
        # Un Permiso configurable se resuelve en cada pedido, con la
        # politica vigente.
        if usuario is not None and not any(
            usuario.tiene_alguno(tuple(roles)) for roles in permitidos
        ):
            raise AccesoDenegadoError(
                "ROL_NO_AUTORIZADO",
                "Tu rol no puede usar esta funcion.",
            )

    dependencia.permisos = permitidos
    return Depends(dependencia)


def verificar_permiso(
    request: Request, contexto, *permitidos: Sequence[RolUsuario]
) -> None:
    """Como ``exigir_rol``, dentro de una ruta: cuando el permiso depende
    de un parametro (la auditoria de una entidad, CFG-03)."""
    usuario = _usuario_del_token(request, contexto)
    if usuario is not None and not any(
        usuario.tiene_alguno(tuple(roles)) for roles in permitidos
    ):
        raise AccesoDenegadoError(
            "ROL_NO_AUTORIZADO",
            "Tu rol no puede usar esta funcion.",
        )


def puede_en_sesion(
    request: Request, contexto, *permitidos: Sequence[RolUsuario]
) -> bool:
    """Si la sesion tiene ALGUNO de esos permisos, sin cortar el pedido:
    para mostrar u ocultar parte de una respuesta. En modo ``demo`` (sin
    sesion), si."""
    usuario = _usuario_del_token(request, contexto)
    return usuario is None or any(
        usuario.tiene_alguno(tuple(roles)) for roles in permitidos
    )


router = APIRouter(prefix="/api", tags=["sesion"])


@router.get("/me")
def get_me(request: Request, contexto: ContextoDep) -> UsuarioAccesoOut:
    """El usuario de RMA de la sesion actual, con el estado de su acceso
    (VAL-37: ``debe_cambiar_contrasena`` decide la pantalla)."""
    usuario = _usuario_del_token(request, contexto)
    if usuario is None:
        raise AccesoDenegadoError(
            "AUTENTICACION_DEMO",
            "La API corre sin autenticacion (modo demo): no hay sesion.",
        )
    return UsuarioAccesoOut.desde_dominio(usuario)


def registrar_manejadores_de_seguridad(application: FastAPI) -> None:
    def _respuesta(codigo: str, mensaje: str, estado: int, **extra):
        return JSONResponse(
            {"error": {"codigo": codigo, "mensaje": mensaje}},
            status_code=estado,
            **extra,
        )

    @application.exception_handler(TokenInvalidoError)
    async def _sin_sesion(_: Request, error: TokenInvalidoError):
        return _respuesta(
            "NO_AUTENTICADO",
            str(error),
            status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": "Bearer"},
        )

    @application.exception_handler(AccesoDenegadoError)
    async def _denegado(_: Request, error: AccesoDenegadoError):
        return _respuesta(error.codigo, str(error), status.HTTP_403_FORBIDDEN)

    @application.exception_handler(AutenticacionNoDisponibleError)
    async def _sin_claves(_: Request, error: AutenticacionNoDisponibleError):
        return _respuesta(
            "AUTENTICACION_NO_DISPONIBLE",
            str(error),
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )
