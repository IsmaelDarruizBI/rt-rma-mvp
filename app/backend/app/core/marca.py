"""Identidad visual de Rosario Tecno en los documentos (VAL-40, DEC-AJ-50).

Un solo lugar para los colores y el logo de la cabecera institucional de
los comprobantes (PDF del servidor; el frontend usa los mismos valores en
``src/features/ordenes-reparacion/marca.ts``).

- **Logo:** el oficial no esta en el repositorio todavia. Si se deja
  ``logo.png`` (o ``logo.jpg``) en ``app/datos/marca/``, la cabecera lo usa
  tal cual, con sus proporciones; mientras no este, dibuja el nombre de la
  empresa como logotipo tipografico (provisional, sin inventar un isotipo).
- **Colores:** negro, blanco y naranja (pedido de negocio). El tono exacto
  del naranja es PROVISIONAL hasta confirmarlo con el manual de marca o el
  remito de referencia: se cambia solo aca.
"""

from functools import lru_cache
from pathlib import Path

from app.core.pdf import Color, ImagenPdf, imagen_desde_archivo

NEGRO: Color = (0.07, 0.07, 0.07)
# PROVISIONAL (VAL-40): confirmar el tono con el manual de marca.
NARANJA: Color = (0.945, 0.427, 0.125)
GRIS_SUAVE = 0.34
FONDO_SUAVE = 0.965

DIRECTORIO_MARCA = Path(__file__).resolve().parents[1] / "datos" / "marca"
ARCHIVOS_LOGO = ("logo.png", "logo.jpg", "logo.jpeg")


@lru_cache
def logo_oficial(directorio: Path = DIRECTORIO_MARCA) -> ImagenPdf | None:
    """El logo oficial si esta en ``app/datos/marca``; si no, ``None``."""
    for nombre in ARCHIVOS_LOGO:
        archivo = directorio / nombre
        if archivo.is_file():
            return imagen_desde_archivo(archivo.read_bytes())
    return None
