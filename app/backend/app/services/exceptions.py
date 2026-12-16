"""Errores de dominio de los casos de uso del MVP.

Cuando una precondicion del proceso no se cumple, los services fallan de
forma explicita en vez de inventar un comportamiento. Los caminos de
PROC-REP V1.3 que el MVP todavia no implementa (retrabajo, cancelacion)
tampoco tienen un atajo: simplemente no hay comando que los dispare.

Cada error declara su ``codigo``: la API lo devuelve tal cual en
``{"error": {"codigo": ...}}`` para que la UI distinga, por ejemplo, una
Orden cerrada de una toma ajena sin interpretar el mensaje.
"""


class DomainError(Exception):
    """Error de negocio del dominio RMA."""

    codigo = "CONFLICTO_FUNCIONAL"


class PrecondicionInvalidaError(DomainError):
    """La Orden no esta en condiciones de recibir esta operacion."""

    codigo = "PRECONDICION_INVALIDA"


class StockCambiadoError(PrecondicionInvalidaError):
    """El stock fisico del producto ya no es el que vio el usuario al
    abrir el ajuste (DEC-AJ-73): no se ajusta nada. ``datos`` lleva los
    valores actuales para que la pantalla los muestre y pida una nueva
    confirmacion."""

    codigo = "STOCK_CAMBIADO"

    def __init__(self, mensaje: str, datos: dict) -> None:
        super().__init__(mensaje)
        self.datos = datos


class OrdenCerradaError(PrecondicionInvalidaError):
    """La Orden ya termino su proceso: solo se puede consultar (E1)."""

    codigo = "ORDEN_CERRADA"


class TomaDeOtroTecnicoError(PrecondicionInvalidaError):
    """La toma activa pertenece a otro tecnico (E2, BR-REP-018)."""

    codigo = "TOMA_DE_OTRO_TECNICO"


class ConfirmacionRequeridaError(PrecondicionInvalidaError):
    """La operacion exige una confirmacion explicita que no llego (E3)."""

    codigo = "CONFIRMACION_REQUERIDA"


class CodigoDuplicadoError(PrecondicionInvalidaError):
    """El codigo pedido ya existe, sin distinguir mayusculas (CFG-01).

    Es un conflicto esperable: 409, nunca 500. Conserva el codigo de error
    PRECONDICION_INVALIDA que ya devolvian estas altas, para no cambiar el
    contrato de los clientes publicados."""


class IdentificadorEnUsoError(PrecondicionInvalidaError):
    """VAL-01: el identificador provisional ya lo tiene otro equipo (o no
    se pudo generar uno libre). 409: la pantalla genera otro."""

    codigo = "IDENTIFICADOR_EN_USO"


class DatosInvalidosError(PrecondicionInvalidaError):
    """Los datos del pedido son invalidos o estan incompletos para la regla
    de negocio (por ejemplo, un check-in sin resultado o un ajuste de
    garantia sin motivo): 422, no 409.

    Especializa ``PrecondicionInvalidaError`` para que el codigo que ya
    atrapa los rechazos funcionales siga atrapandolo; la API le da su
    propio status."""

    codigo = "DATOS_INVALIDOS"


class PermisoInsuficienteError(PrecondicionInvalidaError):
    """El usuario no tiene el permiso que habilita la accion: 403.

    Por ahora solo lo usan las acciones de garantia (check-in y ajustes);
    el resto de los permisos conserva el 409 de siempre."""

    codigo = "PERMISO_INSUFICIENTE"


class RecursoNoDisponibleError(DomainError):
    """No hay disponibilidad suficiente para completar la operacion."""

    codigo = "RECURSO_NO_DISPONIBLE"


class EntidadNoEncontradaError(DomainError):
    """La entidad referenciada no existe en la Orden o en el catalogo."""

    codigo = "NO_ENCONTRADO"


class GarantiaVencidaError(PrecondicionInvalidaError):
    """PROC-REP-036 -> EVT-REP-998: la garantia de origen esta vencida y no
    se autorizo una excepcion. No se crea la Orden de garantia (DC15B)."""

    codigo = "GARANTIA_VENCIDA"


class DemasiadosIntentosError(DomainError):
    """VAL-37: el cambio de contrasena quedo bloqueado por intentos
    fallidos de la actual (429)."""

    codigo = "DEMASIADOS_INTENTOS"
