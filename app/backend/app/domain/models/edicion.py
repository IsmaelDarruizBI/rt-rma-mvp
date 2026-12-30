"""REQ023 (DEC-AJ-99): edicion administrativa de una Orden entregada.

Una edicion agrupa, en un unico registro, todas las correcciones que un
usuario guardo juntas sobre una Orden entregada: quien, con que rol,
cuando, el motivo (opcional) y cada cambio con su valor anterior y el
nuevo. La Orden sigue ENTREGADA; los cambios los hicieron los servicios
existentes y quedan, ademas, en sus propios registros (pagos, movimientos,
versiones, historial).

``CorreccionEntrega`` corrige la fecha efectiva y los datos de quien
retiro sin tocar la entrega registrada (``EntregaEquipo``), que se
conserva como el registro original (16.7).
"""

from datetime import datetime

from pydantic import BaseModel, Field

from .enums import RolUsuario


class CambioEdicion(BaseModel):
    """Un cambio de la edicion: que operacion, sobre que y como quedo."""

    operacion: str
    entidad: str
    entidad_id: str | None = None
    campo: str
    anterior: str | None = None
    nuevo: str | None = None


class EdicionAdministrativa(BaseModel):
    """Una edicion administrativa guardada (un override).

    ``motivo``: el que escribio el usuario; ``None`` si no escribio ninguno
    (16.3: el motivo es opcional y los servicios reciben entonces la
    referencia automatica). ``version_anterior``: la huella de la Orden
    que vio el usuario (control de concurrencia). ``version_nueva``:
    reservada, hoy siempre ``None`` (la huella posterior incluiria a la
    propia edicion).
    ``referencias``: los registros que genero (pagos, movimientos,
    documentos, correcciones), por su identificador.
    """

    id: str
    usuario_id: str
    rol: RolUsuario | None = None
    fecha: datetime
    motivo: str | None = None
    version_anterior: str
    version_nueva: str | None = None
    cambios: list[CambioEdicion] = Field(default_factory=list)
    referencias: list[str] = Field(default_factory=list)


class CorreccionEntrega(BaseModel):
    """Correccion de la entrega registrada (16.7, D-01 y D-02).

    ``fecha_efectiva``: cuando se entrego realmente el equipo. Los datos de
    quien retiro, si se corrigen; ``None`` deja el registrado. ``fecha``: el
    momento de la correccion. La vigente es la ultima.
    """

    id: str
    edicion_id: str
    fecha_efectiva: datetime | None = None
    recibido_por: str | None = None
    identificacion_receptor: str | None = None
    telefono_receptor: str | None = None
    retira_otra_persona: bool | None = None
    observaciones: str | None = None
    usuario_id: str
    fecha: datetime
    motivo: str | None = None


def extiende_con_edicion(previa, nueva) -> bool:
    """La Orden cerrada ``nueva`` es ``previa`` con UNA edicion
    administrativa mas (REQ023): la unica escritura que admite una Orden
    cerrada. El estado y el proceso no cambian y las ediciones anteriores
    se conservan."""
    anteriores = previa.ediciones_administrativas
    return (
        len(nueva.ediciones_administrativas) == len(anteriores) + 1
        and nueva.ediciones_administrativas[: len(anteriores)] == anteriores
        and nueva.estado_workflow is previa.estado_workflow
        and nueva.current_process == previa.current_process
    )


class ReclasificacionOrden(BaseModel):
    """REQ025 (P-54, DEC-AJ-101): una Orden de Garantia RMA pasa a Cliente
    Externo despues de la revision tecnica y antes de ejecutar trabajos.

    Es la MISMA Orden con el mismo identificador: conserva la referencia a
    la Orden original (``orden_origen_id``, ``detalles_origen_ids``) y su
    historia. Inmutable: registra el origen anterior, el nuevo, quien,
    cuando, el motivo (opcional), los trabajos de garantia que se
    cancelaron y si quedo marcado el indicador «Es una garantia».
    """

    id: str
    origen_anterior: str
    origen_nuevo: str
    usuario_id: str
    fecha: datetime
    motivo: str | None = None
    detalles_cancelados: list[str] = Field(default_factory=list)
    es_garantia: bool = False
