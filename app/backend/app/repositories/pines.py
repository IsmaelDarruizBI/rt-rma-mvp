"""Contrato del PIN de desbloqueo cifrado de cada Orden (DEC-AJ-85)."""

from typing import Protocol

from app.services.pin_desbloqueo import RegistroPin


class PinesRepository(Protocol):
    def obtener(self, orden_id: str) -> RegistroPin | None:
        """El PIN cifrado de la Orden, o ``None`` si no tiene."""
        ...

    def guardar(self, registro: RegistroPin) -> None:
        """Alta o reemplazo, dentro de la transaccion del comando."""
        ...

    def eliminar(self, orden_id: str) -> bool:
        """Borra el PIN; ``True`` si habia uno."""
        ...
