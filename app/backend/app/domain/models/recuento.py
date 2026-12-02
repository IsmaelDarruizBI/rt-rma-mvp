"""Recuento fisico de inventario, independiente de su origen (DEC-AJ-59).

Es el contrato entre el lector de un formato (hoy el PDF «Lista de
Precios», ``app.integraciones.inventario_pdf``) y el motor de
conciliacion (``app.services.conciliacion_inventario``): una lista de SKU
con la cantidad contada, la fecha de generacion del documento si la tiene
y la huella del archivo. Un recuento hecho en RMA, a futuro, produciria el
mismo objeto con otra ``fuente``.
"""

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

FUENTE_PDF_RECUENTO = "PDF_RECUENTO"


def clave_sku(sku: str) -> str:
    """Como se comparan dos SKU (DEC-AJ-63, §4.4 del diseño): exactos,
    sin distinguir mayusculas y sin los espacios de los extremos. ``lower``
    y no ``casefold``, como el indice unico de las exclusiones en la base
    (QA O-4)."""
    return sku.strip().lower()


def huella_de(contenido: bytes) -> str:
    """SHA-256 del archivo, en hexadecimal (64 caracteres)."""
    return hashlib.sha256(contenido).hexdigest()


@dataclass(frozen=True)
class FilaRecuento:
    """Un renglon del recuento: el SKU y lo contado, tal como figuran."""

    numero: int  # 1, 2, ... en el orden del documento
    pagina: int
    sku: str
    nombre: str
    categoria: str
    cantidad: int  # entero >= 0


@dataclass(frozen=True)
class RecuentoLeido:
    """Un recuento completo, ya validado por su lector."""

    fuente: str
    formato: str
    huella: str
    bytes: int
    paginas: int
    # Fecha y hora de generacion del documento, sin zona: es la hora local
    # del negocio en que se genero. Quien la usa le asigna la zona.
    generado_en: datetime | None
    filas: tuple[FilaRecuento, ...] = field(default_factory=tuple)

    @property
    def unidades(self) -> int:
        return sum(f.cantidad for f in self.filas)

    @property
    def sku_distintos(self) -> int:
        return len({clave_sku(f.sku) for f in self.filas})

    def duplicados(self) -> dict[str, list[int]]:
        """Los SKU repetidos (por ``clave_sku``) con los numeros de fila."""
        return _repetidos((clave_sku(f.sku), f.numero) for f in self.filas)


def _repetidos(pares: Iterable[tuple[str, int]]) -> dict[str, list[int]]:
    vistos: dict[str, list[int]] = {}
    for clave, numero in pares:
        vistos.setdefault(clave, []).append(numero)
    return {k: v for k, v in vistos.items() if len(v) > 1}


__all__ = [
    "FUENTE_PDF_RECUENTO",
    "FilaRecuento",
    "RecuentoLeido",
    "clave_sku",
    "huella_de",
]
