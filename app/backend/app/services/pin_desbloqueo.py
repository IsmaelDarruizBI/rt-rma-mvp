"""PIN o clave de desbloqueo del equipo (REQ002, DEC-AJ-85).

El PIN es un dato sensible del cliente: no viaja con la Orden. Se guarda
aparte (``rma.orden_pin_desbloqueo``), cifrado con AES-GCM y una clave que
solo conoce el backend (``RMA_PIN_CLAVE``). El texto cifrado queda atado a
su Orden (dato asociado): copiado a otra Orden no se descifra.

Reglas:

- opcional; admite numeros y texto (hasta ``LARGO_MAXIMO`` caracteres);
- se carga, modifica o elimina mientras el equipo esta en el servicio
  tecnico (custodia sin salida), tambien con trabajos en ejecucion y en una
  Orden anulada cuyo equipo sigue en el local; sin motivo;
- se elimina al entregar o devolver el equipo;
- nunca aparece en documentos, reportes, logs ni en el historial: el
  historial registra quien lo cargo, modifico o elimino y cuando, sin el
  valor anterior ni el nuevo (``ACC-REP-023``, accion
  ``PIN_DESBLOQUEO``).

Los permisos (``PIN_DESBLOQUEO_VER`` y ``PIN_DESBLOQUEO_GESTIONAR``) los
controla el backend en cada pedido.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
from dataclasses import dataclass
from datetime import datetime

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.domain.models import EstadoCustodia, OrdenReparacion, Usuario

from . import permisos
from .autorizacion import validar_alguno_de
from .custodia import estado_custodia
from .exceptions import DomainError, PrecondicionInvalidaError
from .workflow import registrar_accion_funcional

LARGO_MAXIMO = 64
ACCION_HISTORIAL = "ACC-REP-023"
ACCION_PIN = "PIN_DESBLOQUEO"
_VERSION = "v1"
# Solo para el modo de demostracion local (sin login real): nunca se usa con
# ``auth_modo=supabase`` (UAT y produccion exigen ``RMA_PIN_CLAVE``).
_CLAVE_DEMOSTRACION = hashlib.sha256(
    b"rt-rma: clave de demostracion local del PIN, sin uso real"
).digest()

# El equipo ya salio (o nunca llego): no hay PIN que custodiar.
_SIN_EQUIPO = (
    EstadoCustodia.ENTREGADO,
    EstadoCustodia.DEVUELTO,
    EstadoCustodia.NO_RECIBIDO,
)


class PinNoDisponibleError(DomainError):
    """El backend no tiene la clave de cifrado del PIN (503)."""

    codigo = "PIN_NO_DISPONIBLE"


class ClavePinInvalidaError(ValueError):
    """``RMA_PIN_CLAVE`` no es una clave AES-256 en base64."""


@dataclass(frozen=True)
class RegistroPin:
    """El PIN guardado de una Orden: solo el texto cifrado y quien lo toco."""

    orden_id: str
    cifrado: str
    actualizado_por: str
    actualizado_en: datetime


class CifradorPin:
    """AES-256-GCM con nonce aleatorio y la Orden como dato asociado."""

    def __init__(self, clave: bytes) -> None:
        if len(clave) != 32:
            raise ClavePinInvalidaError(
                "La clave del PIN debe tener 32 bytes (AES-256)."
            )
        self._aes = AESGCM(clave)

    @classmethod
    def desde_base64(cls, texto: str) -> CifradorPin:
        try:
            clave = base64.b64decode(texto.strip(), validate=True)
        except (binascii.Error, ValueError):
            raise ClavePinInvalidaError(
                "RMA_PIN_CLAVE debe ser una clave de 32 bytes en base64."
            ) from None
        return cls(clave)

    @classmethod
    def de_demostracion(cls) -> CifradorPin:
        return cls(_CLAVE_DEMOSTRACION)

    def cifrar(self, orden_id: str, pin: str) -> str:
        nonce = os.urandom(12)
        datos = self._aes.encrypt(
            nonce, pin.encode("utf-8"), orden_id.encode("utf-8")
        )
        return f"{_VERSION}:" + base64.b64encode(nonce + datos).decode("ascii")

    def descifrar(self, orden_id: str, cifrado: str) -> str:
        version, _, cuerpo = cifrado.partition(":")
        if version != _VERSION:
            raise PinNoDisponibleError("El PIN guardado no se puede leer.")
        try:
            crudo = base64.b64decode(cuerpo, validate=True)
            texto = self._aes.decrypt(
                crudo[:12], crudo[12:], orden_id.encode("utf-8")
            )
        except (binascii.Error, ValueError, InvalidTag):
            raise PinNoDisponibleError(
                "El PIN guardado no se puede leer con la clave actual."
            ) from None
        return texto.decode("utf-8")


def normalizar_pin(pin: str) -> str:
    """El PIN sin espacios de los extremos; vacio o demasiado largo, error."""
    limpio = (pin or "").strip()
    if not limpio:
        raise PrecondicionInvalidaError(
            "El PIN esta vacio: para quitarlo, eliminalo."
        )
    if len(limpio) > LARGO_MAXIMO:
        raise PrecondicionInvalidaError(
            f"El PIN admite hasta {LARGO_MAXIMO} caracteres."
        )
    if any(ord(c) < 32 for c in limpio):
        raise PrecondicionInvalidaError(
            "El PIN no admite saltos de linea ni caracteres de control."
        )
    return limpio


def equipo_en_el_servicio(orden: OrdenReparacion) -> bool:
    """El equipo sigue (o va a estar) en el local: el PIN se puede guardar."""
    return estado_custodia(orden) not in _SIN_EQUIPO


def validar_ver(usuario: Usuario) -> None:
    """El PIN es parte de la Orden: sin acceso a las Ordenes
    (ORDENES_CONSULTAR, configurable) no se ve, aunque el rol conserve el
    permiso del PIN."""
    validar_alguno_de(usuario, permisos.ORDENES_CONSULTAR)
    validar_alguno_de(usuario, permisos.PIN_DESBLOQUEO_VER)


def validar_gestionar(usuario: Usuario, orden: OrdenReparacion) -> None:
    validar_alguno_de(usuario, permisos.ORDENES_CONSULTAR)
    validar_alguno_de(usuario, permisos.PIN_DESBLOQUEO_GESTIONAR)
    if not equipo_en_el_servicio(orden):
        raise PrecondicionInvalidaError(
            "El equipo ya no esta en el servicio tecnico: el PIN no se "
            "guarda."
        )


def registrar_en_historial(
    orden: OrdenReparacion,
    *,
    operacion: str,
    usuario_id: str | None,
    fecha: datetime,
) -> OrdenReparacion:
    """Quien y cuando, nunca el valor (``operacion``: cargado, modificado,
    eliminado o eliminado al entregar/devolver)."""
    return registrar_accion_funcional(
        orden,
        accion_id=ACCION_HISTORIAL,
        accion=ACCION_PIN,
        fecha=fecha,
        usuario_id=usuario_id,
        observacion=f"PIN de desbloqueo {operacion}",
    )
