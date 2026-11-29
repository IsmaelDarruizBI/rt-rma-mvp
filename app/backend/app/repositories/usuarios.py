"""Administracion de usuarios y de su credencial (VAL-37, DEC-AJ-48).

Solo PostgreSQL, como los roles (DC23). Todo metodo exige la transaccion
del caso de uso. Nunca hay contrasenas ni hashes: el estado de la
credencial es lo que RMA hace cumplir (cambio obligatorio, vencimiento de
la temporal, sesiones validas desde, intentos fallidos).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.domain.models import CambioConfiguracion, RolUsuario


@dataclass(frozen=True)
class EstadoCredencial:
    codigo: str
    nombre: str
    activo: bool
    email: str | None
    cuenta_id: str | None
    debe_cambiar_contrasena: bool
    contrasena_temporal_hasta: datetime | None
    intentos_contrasena: int
    contrasena_bloqueada_hasta: datetime | None

    @property
    def usuario_acceso(self) -> str | None:
        if not self.email or "@" not in self.email:
            return None
        return self.email.split("@", 1)[0].lower()


@dataclass(frozen=True)
class NuevoUsuario:
    codigo: str
    nombre: str
    email: str | None
    roles: tuple[RolUsuario, ...]
    contrasena_temporal_hasta: datetime | None


class UsuariosRepository(Protocol):
    def estado(self, codigo: str) -> EstadoCredencial | None:
        """El estado de la credencial, con la fila bloqueada."""

    def administradores_activos(self) -> list[str]:
        """Los Administradores activos, con sus filas bloqueadas: dos
        desactivaciones a la vez no dejan el sistema sin ninguno."""

    def codigo_de_acceso(self, email: str) -> str | None:
        """El usuario que ya usa esa identidad de acceso (o ``None``)."""

    def siguiente_codigo(self) -> str:
        """USR-NNN libre (serializado dentro de la transaccion)."""

    def insertar(
        self, usuario: NuevoUsuario, *, actor: str, fecha: datetime
    ) -> None: ...

    def vincular(self, codigo: str, *, cuenta_id: str, email: str) -> None: ...

    def guardar_datos(
        self, codigo: str, *, nombre: str, activo: bool
    ) -> None: ...

    def marcar_temporal(
        self, codigo: str, *, hasta: datetime, sesiones_desde: datetime
    ) -> None: ...

    def registrar_fallo(
        self, codigo: str, *, maximo: int, bloqueo_hasta: datetime
    ) -> datetime | None:
        """Suma un intento fallido; devuelve el bloqueo si quedo activo."""

    def contrasena_personal(
        self, codigo: str, *, fecha: datetime, sesiones_desde: datetime
    ) -> None: ...

    def auditar(self, cambios: Sequence[CambioConfiguracion]) -> None: ...
