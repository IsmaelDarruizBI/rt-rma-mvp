"""PIN de desbloqueo cifrado sobre PostgreSQL (DEC-AJ-85).

``rma.orden_pin_desbloqueo``: una fila por Orden con el texto cifrado
(AES-GCM, la clave solo la tiene el backend), quien lo cargo o modifico por
ultima vez y cuando. Borrar la fila es la eliminacion del PIN.
"""

from datetime import timezone

from app.repositories.exceptions import PersistenciaError
from app.services.pin_desbloqueo import RegistroPin

from .consultas import ESCRITURA, LECTURA, consulta
from .transaccion import UnidadDeTrabajoPostgres

_OBTENER = consulta(
    "pines.obtener",
    """
    SELECT p.cifrado, u.codigo AS usuario, p.actualizado_en
      FROM rma.orden_pin_desbloqueo p
      JOIN rma.orden o ON o.id = p.orden_id
      JOIN rma.usuario u ON u.id = p.actualizado_por
     WHERE o.codigo = %(orden)s
    """,
    modo=LECTURA,
)
_GUARDAR = consulta(
    "pines.guardar",
    """
    INSERT INTO rma.orden_pin_desbloqueo
        (orden_id, cifrado, actualizado_por, actualizado_en)
    SELECT o.id, %(cifrado)s, u.id, %(fecha)s
      FROM rma.orden o, rma.usuario u
     WHERE o.codigo = %(orden)s AND u.codigo = %(usuario)s
    ON CONFLICT (orden_id) DO UPDATE
       SET cifrado = excluded.cifrado,
           actualizado_por = excluded.actualizado_por,
           actualizado_en = excluded.actualizado_en
    """,
    modo=ESCRITURA,
)
_ELIMINAR = consulta(
    "pines.eliminar",
    """
    DELETE FROM rma.orden_pin_desbloqueo p
     USING rma.orden o
     WHERE o.id = p.orden_id AND o.codigo = %(orden)s
    """,
    modo=ESCRITURA,
)


class PostgresPinesRepository:
    def __init__(self, unidad: UnidadDeTrabajoPostgres) -> None:
        self._unidad = unidad

    def obtener(self, orden_id: str) -> RegistroPin | None:
        with self._unidad.lectura() as lector:
            fila = lector.fila(_OBTENER, {"orden": orden_id})
        if fila is None:
            return None
        return RegistroPin(
            orden_id=orden_id,
            cifrado=fila.cifrado,
            actualizado_por=fila.usuario,
            actualizado_en=fila.actualizado_en.astimezone(timezone.utc),
        )

    def guardar(self, registro: RegistroPin) -> None:
        if not self._unidad.en_curso():
            raise PersistenciaError("Guardar el PIN exige una transaccion.")
        filas = self._unidad.ejecutor().ejecutar(
            _GUARDAR,
            {
                "orden": registro.orden_id,
                "cifrado": registro.cifrado,
                "usuario": registro.actualizado_por,
                "fecha": registro.actualizado_en,
            },
        )
        if filas != 1:
            raise PersistenciaError(
                f"No se pudo guardar el PIN de la Orden {registro.orden_id}."
            )

    def eliminar(self, orden_id: str) -> bool:
        if not self._unidad.en_curso():
            raise PersistenciaError("Eliminar el PIN exige una transaccion.")
        return self._unidad.ejecutor().ejecutar(
            _ELIMINAR, {"orden": orden_id}
        ) > 0
