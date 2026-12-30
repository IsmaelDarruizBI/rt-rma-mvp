"""PIN de desbloqueo del equipo (REQ002, DEC-AJ-85).

    estado_pin      si hay PIN, quien lo toco por ultima vez y cuando
                    (sin el valor) y que puede hacer el usuario
    ver_pin         el valor, a pedido («Mostrar»): PIN_DESBLOQUEO_VER
    guardar_pin     cargar o modificar: PIN_DESBLOQUEO_GESTIONAR, sin motivo
    eliminar_pin    eliminar: PIN_DESBLOQUEO_GESTIONAR
    retirar_pin     al entregar o devolver el equipo, dentro del comando

Las reglas viven en ``services.pin_desbloqueo``. El valor solo existe en
claro en memoria, durante el pedido: no va al historial, a los documentos
ni a los mensajes de error.
"""

from dataclasses import dataclass
from datetime import datetime

from app.domain.models import OrdenReparacion
from app.services import permisos
from app.services.pin_desbloqueo import (
    CifradorPin,
    PinNoDisponibleError,
    RegistroPin,
    equipo_en_el_servicio,
    normalizar_pin,
    registrar_en_historial,
    validar_gestionar,
    validar_ver,
)

from .contexto import ApplicationContext
from .modificacion import orden_para_modificar


@dataclass(frozen=True)
class EstadoPin:
    registrado: bool
    actualizado_por: str | None
    actualizado_en: datetime | None
    puede_ver: bool
    puede_gestionar: bool
    # El equipo sigue en el servicio tecnico (se puede cargar o cambiar).
    equipo_en_servicio: bool


def _servicio(contexto: ApplicationContext) -> tuple:
    if contexto.pines is None or contexto.cifrador_pin is None:
        raise PinNoDisponibleError(
            "El PIN de desbloqueo no esta disponible en este entorno."
        )
    return contexto.pines, contexto.cifrador_pin


def estado_pin(
    contexto: ApplicationContext, *, orden_id: str, usuario_id: str
) -> EstadoPin:
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    validar_ver(usuario)
    pines, _ = _servicio(contexto)
    with contexto.lectura():
        orden = contexto.ordenes.obtener(orden_id)
        registro = _vigente(orden, pines.obtener(orden_id))
    return EstadoPin(
        registrado=registro is not None,
        actualizado_por=registro.actualizado_por if registro else None,
        actualizado_en=registro.actualizado_en if registro else None,
        puede_ver=True,
        puede_gestionar=usuario.tiene_alguno(
            tuple(permisos.PIN_DESBLOQUEO_GESTIONAR)
        ),
        equipo_en_servicio=equipo_en_el_servicio(orden),
    )


def ver_pin(
    contexto: ApplicationContext, *, orden_id: str, usuario_id: str
) -> str | None:
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    validar_ver(usuario)
    pines, cifrador = _servicio(contexto)
    with contexto.lectura():
        orden = contexto.ordenes.obtener(orden_id)
        registro = _vigente(orden, pines.obtener(orden_id))
    if registro is None:
        return None
    return cifrador.descifrar(orden_id, registro.cifrado)


@dataclass(frozen=True)
class PinParaImpresion:
    """REQ027: el PIN para la impresion, o por que no sale. ``ilegible``:
    hay un PIN vigente pero no se pudo leer (sin clave o con una clave
    rotada); la impresion sale sin el y la pantalla lo avisa."""

    pin: str | None = None
    ilegible: bool = False


def pin_para_impresion(
    contexto: ApplicationContext, *, orden_id: str, usuario_id: str | None
) -> PinParaImpresion:
    """REQ027 (DEC-AJ-103): el PIN para imprimir el comprobante de
    ingreso. Sin PIN (y sin error) si no hay usuario, si no tiene
    PIN_DESBLOQUEO_VER, si el entorno no guarda PIN, si no hay PIN o si el
    equipo ya salio del local: el comprobante se imprime igual. Si hay un
    PIN vigente que no se puede leer, tampoco falla: sale sin PIN y
    ``ilegible`` lo informa. Nunca devuelve ni registra el texto cifrado."""
    if usuario_id is None or contexto.pines is None:
        return PinParaImpresion()
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    if not usuario.activo or not usuario.tiene_alguno(
        tuple(permisos.PIN_DESBLOQUEO_VER)
    ):
        return PinParaImpresion()
    with contexto.lectura():
        orden = contexto.ordenes.obtener(orden_id)
        registro = _vigente(orden, contexto.pines.obtener(orden_id))
    if registro is None:
        return PinParaImpresion()
    try:
        pin = ver_pin(contexto, orden_id=orden_id, usuario_id=usuario_id)
    except PinNoDisponibleError:
        return PinParaImpresion(ilegible=True)
    return PinParaImpresion(pin=pin)


def _vigente(orden: OrdenReparacion, registro):
    """Con el equipo fuera del local no hay PIN que mostrar, aunque quede
    la fila (p. ej., una entrega registrada por una version anterior, que
    no lo borraba, durante una vuelta atras)."""
    return registro if equipo_en_el_servicio(orden) else None


def guardar_pin(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    pin: str,
) -> OrdenReparacion:
    """Carga o modifica el PIN. Sin motivo; el historial dice quien y
    cuando, sin el valor."""
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    pines, cifrador = _servicio(contexto)
    limpio = normalizar_pin(pin)
    fecha = contexto.ahora()
    with orden_para_modificar(contexto, orden_id) as orden:
        validar_gestionar(usuario, orden)
        anterior = pines.obtener(orden_id)
        if anterior is not None and (
            _descifrable(cifrador, orden_id, anterior)
            and cifrador.descifrar(orden_id, anterior.cifrado) == limpio
        ):
            return orden
        pines.guardar(
            RegistroPin(
                orden_id=orden_id,
                cifrado=cifrador.cifrar(orden_id, limpio),
                actualizado_por=usuario.id,
                actualizado_en=fecha,
            )
        )
        orden = registrar_en_historial(
            orden,
            operacion="modificado" if anterior else "cargado",
            usuario_id=usuario.id,
            fecha=fecha,
        )
        contexto.ordenes.guardar(orden)
    return orden


def _descifrable(
    cifrador: CifradorPin, orden_id: str, registro: RegistroPin
) -> bool:
    try:
        cifrador.descifrar(orden_id, registro.cifrado)
    except PinNoDisponibleError:
        return False
    return True


def eliminar_pin(
    contexto: ApplicationContext, *, orden_id: str, usuario_id: str
) -> OrdenReparacion:
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    pines, _ = _servicio(contexto)
    fecha = contexto.ahora()
    with orden_para_modificar(contexto, orden_id) as orden:
        validar_gestionar(usuario, orden)
        if not pines.eliminar(orden_id):
            return orden
        orden = registrar_en_historial(
            orden, operacion="eliminado", usuario_id=usuario.id, fecha=fecha
        )
        contexto.ordenes.guardar(orden)
    return orden


def retirar_pin(
    contexto: ApplicationContext,
    orden: OrdenReparacion,
    *,
    usuario_id: str | None,
    fecha: datetime,
) -> OrdenReparacion:
    """Al entregar o devolver el equipo: borra el PIN en la misma
    transaccion del comando (si lo habia, lo anota en el historial)."""
    if contexto.pines is None or equipo_en_el_servicio(orden):
        return orden
    if not contexto.pines.eliminar(orden.id):
        return orden
    return registrar_en_historial(
        orden,
        operacion="eliminado al retirar el equipo",
        usuario_id=usuario_id,
        fecha=fecha,
    )


__all__ = [
    "EstadoPin",
    "eliminar_pin",
    "estado_pin",
    "guardar_pin",
    "retirar_pin",
    "ver_pin",
]
