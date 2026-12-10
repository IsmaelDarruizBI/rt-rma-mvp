"""PIN de desbloqueo del equipo (REQ002, DEC-AJ-85).

Rutas propias, fuera de la vista de la Orden: el PIN nunca viaja con ella.
El valor solo sale por ``GET .../unlock-pin/value`` («Mostrar»), sin cache.
El cuerpo de ``PUT`` (con el PIN) no se registra en ninguna parte: la ruta
no usa la idempotencia por clave, que guarda la huella de los parametros.
"""

from datetime import datetime

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from app.application.pin_desbloqueo import (
    EstadoPin,
    eliminar_pin,
    estado_pin,
    guardar_pin,
    ver_pin,
)
from app.services.permisos import (
    PIN_DESBLOQUEO_GESTIONAR,
    PIN_DESBLOQUEO_VER,
)
from app.services.pin_desbloqueo import LARGO_MAXIMO

from .dependencias import ContextoDep
from .seguridad import exigir_rol

router = APIRouter(prefix="/api/orders", tags=["pin de desbloqueo"])

# GESTIONAR requiere VER en la configuracion. El acceso a la Orden
# (ORDENES_CONSULTAR) lo exige ademas el caso de uso, en cada pedido.
_VER = [exigir_rol(PIN_DESBLOQUEO_VER)]
_GESTIONAR = [exigir_rol(PIN_DESBLOQUEO_GESTIONAR)]
_SIN_CACHE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


class EstadoPinOut(BaseModel):
    """Si la Orden tiene PIN y quien lo toco por ultima vez, sin el valor."""

    registrado: bool
    actualizado_por: str | None = None
    actualizado_en: datetime | None = None
    puede_ver: bool
    puede_gestionar: bool
    equipo_en_servicio: bool

    @classmethod
    def desde_aplicacion(cls, estado: EstadoPin) -> "EstadoPinOut":
        return cls(
            registrado=estado.registrado,
            actualizado_por=estado.actualizado_por,
            actualizado_en=estado.actualizado_en,
            puede_ver=estado.puede_ver,
            puede_gestionar=estado.puede_gestionar,
            equipo_en_servicio=estado.equipo_en_servicio,
        )


class ValorPinOut(BaseModel):
    pin: str | None = None


class GuardarPinIn(BaseModel):
    """``PUT /api/orders/{id}/unlock-pin``: cargar o modificar, sin motivo."""

    usuario_id: str = Field(min_length=1)
    pin: str = Field(min_length=1, max_length=LARGO_MAXIMO + 20)


@router.get("/{orden_id}/unlock-pin", dependencies=_VER)
def get_estado_pin(
    orden_id: str, usuario_id: str, contexto: ContextoDep, response: Response
) -> EstadoPinOut:
    response.headers.update(_SIN_CACHE)
    return EstadoPinOut.desde_aplicacion(
        estado_pin(contexto, orden_id=orden_id, usuario_id=usuario_id)
    )


@router.get("/{orden_id}/unlock-pin/value", dependencies=_VER)
def get_valor_pin(
    orden_id: str, usuario_id: str, contexto: ContextoDep, response: Response
) -> ValorPinOut:
    """«Mostrar»: el valor del PIN, sin cache."""
    response.headers.update(_SIN_CACHE)
    return ValorPinOut(
        pin=ver_pin(contexto, orden_id=orden_id, usuario_id=usuario_id)
    )


@router.put("/{orden_id}/unlock-pin", dependencies=_GESTIONAR)
def put_pin(
    orden_id: str,
    cuerpo: GuardarPinIn,
    contexto: ContextoDep,
    response: Response,
) -> EstadoPinOut:
    response.headers.update(_SIN_CACHE)
    guardar_pin(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        pin=cuerpo.pin,
    )
    return EstadoPinOut.desde_aplicacion(
        estado_pin(contexto, orden_id=orden_id, usuario_id=cuerpo.usuario_id)
    )


@router.delete("/{orden_id}/unlock-pin", dependencies=_GESTIONAR)
def delete_pin(
    orden_id: str, usuario_id: str, contexto: ContextoDep, response: Response
) -> EstadoPinOut:
    response.headers.update(_SIN_CACHE)
    eliminar_pin(contexto, orden_id=orden_id, usuario_id=usuario_id)
    return EstadoPinOut.desde_aplicacion(
        estado_pin(contexto, orden_id=orden_id, usuario_id=usuario_id)
    )
