"""Registros de medicion: una linea JSON por evento, en la salida estandar.

El backend no configura ``logging`` (uvicorn solo configura sus propios
registros): los ``logger.info`` de la aplicacion no llegan a Cloud Run,
porque el registro raiz queda en WARNING. Las mediciones usan un registro
propio (``rma.medicion``), con su manejador, que no depende de esa
configuracion ni la cambia.

Cloud Logging interpreta una linea JSON de la salida estandar como un
registro estructurado: ``severity`` y ``message`` son campos reconocidos y
el resto queda en ``jsonPayload``, filtrable (por ejemplo,
``jsonPayload.evento="lectura_pdf_recuento"``).

Solo valores simples y ya filtrados por quien registra: nunca contenido de
archivos, datos comerciales ni credenciales.
"""

from __future__ import annotations

import json
import logging
import sys
from typing import Any

NOMBRE = "rma.medicion"


class _Manejador(logging.StreamHandler):
    """Escribe en la salida estandar vigente en cada evento, no en la del
    primer uso (que pudo cerrarse). Si no se puede escribir, el evento se
    pierde en silencio: ``logging`` mostraria el traceback entero, con el
    detalle de la excepcion en curso."""

    def emit(self, record: logging.LogRecord) -> None:
        if sys.stdout is not None:
            self.stream = sys.stdout
            super().emit(record)

    def flush(self) -> None:
        try:
            super().flush()
        except (OSError, ValueError):
            pass

    def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802
        pass


def _registro() -> logging.Logger:
    registro = logging.getLogger(NOMBRE)
    if not registro.handlers:
        manejador = _Manejador()
        manejador.setFormatter(logging.Formatter("%(message)s"))
        registro.addHandler(manejador)
        registro.setLevel(logging.INFO)
        registro.propagate = False
    return registro


def registrar(evento: str, datos: dict[str, Any]) -> None:
    """Una linea JSON con el evento y sus datos. Nunca falla."""
    try:
        linea = json.dumps(
            {
                "severity": "INFO",
                "message": evento,
                "evento": evento,
                **datos,
            },
            sort_keys=True,
            default=str,
        )
        _registro().info(linea)
    except Exception:  # noqa: BLE001 - medir nunca cambia el resultado
        pass


__all__ = ["NOMBRE", "registrar"]
