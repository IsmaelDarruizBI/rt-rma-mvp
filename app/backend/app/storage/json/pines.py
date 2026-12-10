"""PIN de desbloqueo cifrado en un archivo JSON (DEC-AJ-85).

Un solo archivo con el texto cifrado de cada Orden, escrito de forma
atomica dentro del lock de proceso de la unidad de trabajo JSON. El valor
nunca se guarda en claro.
"""

from datetime import datetime
from pathlib import Path

from app.services.pin_desbloqueo import RegistroPin

from .base import asegurar_directorio, escribir_json_atomico, leer_json


class JsonPinesRepository:
    def __init__(self, directorio: Path) -> None:
        self._ruta = asegurar_directorio(directorio) / "pines.json"

    def _todos(self) -> dict[str, dict]:
        if not self._ruta.exists():
            return {}
        return dict(leer_json(self._ruta))

    def obtener(self, orden_id: str) -> RegistroPin | None:
        fila = self._todos().get(orden_id)
        if fila is None:
            return None
        return RegistroPin(
            orden_id=orden_id,
            cifrado=fila["cifrado"],
            actualizado_por=fila["actualizado_por"],
            actualizado_en=datetime.fromisoformat(fila["actualizado_en"]),
        )

    def guardar(self, registro: RegistroPin) -> None:
        todos = self._todos()
        todos[registro.orden_id] = {
            "cifrado": registro.cifrado,
            "actualizado_por": registro.actualizado_por,
            "actualizado_en": registro.actualizado_en.isoformat(),
        }
        escribir_json_atomico(self._ruta, todos)

    def eliminar(self, orden_id: str) -> bool:
        todos = self._todos()
        if todos.pop(orden_id, None) is None:
            return False
        escribir_json_atomico(self._ruta, todos)
        return True
