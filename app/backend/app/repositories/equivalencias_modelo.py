"""Contrato de las equivalencias producto de origen -> modelo tecnico
(DEC-AJ-36). Solo PostgreSQL: en JSON no hay copias de Gestion RT."""

from collections.abc import Sequence
from typing import Protocol

from app.domain.models import (
    EquivalenciaModelo,
    FuenteEquivalencia,
    OrigenProducto,
)


class EquivalenciasModeloRepository(Protocol):
    def listar(self) -> list[EquivalenciaModelo]:
        """Las equivalencias vigentes."""
        ...

    def vigente(
        self, fuente: FuenteEquivalencia, clave_origen: str
    ) -> EquivalenciaModelo | None:
        """La equivalencia vigente de un producto, o ``None``."""
        ...

    def historial(
        self, fuente: FuenteEquivalencia, clave_origen: str
    ) -> list[EquivalenciaModelo]:
        """Todas las versiones de un producto, de la mas vieja a la mas
        nueva."""
        ...

    def origenes(self) -> list[OrigenProducto]:
        """Los productos comerciales de las copias (catalogo de Ventas y
        Productos RT), uno por ``tp_id``, para proponer equivalencias. Solo
        lectura: nunca escribe en las copias ni en Gestion RT."""
        ...

    def guardar(
        self,
        nuevas: Sequence[EquivalenciaModelo],
        reemplazadas: Sequence[str],
    ) -> None:
        """Deja no vigentes las ``reemplazadas`` (ids) y agrega las
        ``nuevas``, en la transaccion en curso. Rechaza (conflicto) una
        reemplazada que ya no era vigente: otra sincronizacion o decision
        la cambio antes."""
        ...
