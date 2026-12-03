"""Identificador de correlacion de un pedido, para unir sus registros.

Lo fija el endpoint que lo necesita (hoy, los que reciben el PDF del
recuento) y lo leen los registros del mismo pedido: ``run_in_threadpool``
copia el contexto, asi que llega a las funciones sincronicas.

Origen, en este orden:

1. ``X-Request-ID`` del cliente, si tiene un formato seguro (8 a 64
   caracteres alfanumericos, punto, guion o guion bajo): asi una
   herramienta de validacion encuentra sus propios registros;
2. el identificador de traza de Cloud Run (``X-Cloud-Trace-Context``);
3. uno nuevo, al azar.

Nunca se usa un valor del cliente que no cumpla el formato: un registro no
puede recibir texto arbitrario.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Mapping
from contextvars import ContextVar

_ACTUAL: ContextVar[str | None] = ContextVar("rma_correlacion", default=None)
_VALIDO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{7,63}$")
_TRAZA = re.compile(r"^([0-9a-fA-F]{32})(?:/|$)")


def desde_encabezados(encabezados: Mapping[str, str]) -> str:
    propio = (encabezados.get("x-request-id") or "").strip()
    if _VALIDO.match(propio):
        return propio
    cabecera = encabezados.get("x-cloud-trace-context") or ""
    traza = _TRAZA.match(cabecera.strip())
    if traza:
        return traza.group(1).lower()
    return uuid.uuid4().hex


def fijar(valor: str) -> None:
    _ACTUAL.set(valor)


def actual() -> str | None:
    return _ACTUAL.get()


__all__ = ["actual", "desde_encabezados", "fijar"]
