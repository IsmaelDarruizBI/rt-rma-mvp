"""P-50 (DEC-AJ-98, opcion B del PO del 20/12/2026): regularizacion de las
Ordenes abiertas que todavia esperan la decision del cliente.

Las Ordenes creadas antes de DEC-AJ-98 pueden tener trabajos con precio que
esperan la autorizacion del cliente (PROC-REP-129). La regularizacion les
aplica la regla nueva una sola vez, con los servicios de siempre:

- autoriza con origen ``AUTOMATICA`` (o ``TRABAJO_DE_RECEPCION``) cada trabajo
  con precio que espera la decision (``autorizar_al_definirse``, la misma
  regla que rige al definirse un trabajo nuevo; ACC-REP-086 en el historial);
- continua el flujo como tras autorizar (``continuar_tras_autorizar``:
  factibilidad y habilitacion o reevaluacion);
- los trabajos sin precio quedan pendientes de definicion y se autorizan al
  definirse el precio;
- no toca cancelaciones, desistimientos (un trabajo del que el cliente pidio
  desistir no se autoriza) ni Ordenes en el ingreso inicial (las autoriza el
  comprobante de ingreso).

Por defecto es una vista previa de solo lectura (cuantas Ordenes y trabajos).
``aplicar=True`` exige la regla nueva activa y registra cada Orden en su
propia transaccion. Idempotente: repetida, no encuentra nada que autorizar.
Se ejecuta solo con autorizacion y despues de un respaldo
(docs/DESPLIEGUE_UAT.md, seccion 36).
"""

from dataclasses import dataclass, field

from app.domain.models import EstadoWorkflow, OrdenReparacion
from app.domain.politicas import politica_de
from app.repositories import RepositoryError
from app.services.autorizacion import validar_usuario_activo
from app.services.autorizacion_cliente import (
    autorizar_al_definirse,
    pendiente_de_autorizacion,
    requiere_autorizacion_cliente,
)
from app.services.exceptions import DomainError, PrecondicionInvalidaError
from app.services.reparaciones import definicion_finalizada, es_ingreso_inicial

from .autorizacion_cliente import (
    autorizados_al_definirse,
    continuar_tras_autorizar,
)
from .contexto import ApplicationContext
from .modificacion import orden_para_modificar


@dataclass(frozen=True)
class OrdenARegularizar:
    orden_id: str
    con_precio: tuple[str, ...]
    sin_precio: tuple[str, ...]


@dataclass
class ResultadoRegularizacion:
    aplicada: bool
    ordenes: list[OrdenARegularizar] = field(default_factory=list)
    autorizados: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # Las Ordenes que no se pudieron regularizar, con el motivo: no frenan a
    # las demas y se pueden reintentar (la operacion es idempotente).
    errores: dict[str, str] = field(default_factory=dict)

    @property
    def trabajos_con_precio(self) -> int:
        return sum(len(o.con_precio) for o in self.ordenes)

    @property
    def trabajos_sin_precio(self) -> int:
        return sum(len(o.sin_precio) for o in self.ordenes)


def candidata(orden: OrdenReparacion) -> OrdenARegularizar | None:
    """Los trabajos de la Orden que esperan la decision del cliente."""
    if (
        not requiere_autorizacion_cliente(orden)
        or orden.estado_workflow is EstadoWorkflow.CANCELADA
        or orden.esta_cerrada
        or es_ingreso_inicial(orden)
    ):
        return None
    pendientes = [
        d
        for d in orden.reparaciones_detail
        if pendiente_de_autorizacion(orden, d)
        and d.solicitud_desistimiento is None
    ]
    con_precio = tuple(d.id for d in pendientes if not d.precio_pendiente)
    sin_precio = tuple(d.id for d in pendientes if d.precio_pendiente)
    if not con_precio and not sin_precio:
        return None
    return OrdenARegularizar(orden.id, con_precio, sin_precio)


def regularizar_autorizaciones_pendientes(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    aplicar: bool = False,
) -> ResultadoRegularizacion:
    """Vista previa (por defecto) o aplicacion de la regularizacion."""
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    validar_usuario_activo(usuario)
    with contexto.lectura():
        ordenes = [
            encontrada
            for orden in contexto.ordenes.listar_abiertas()
            if (encontrada := candidata(orden)) is not None
        ]
    resultado = ResultadoRegularizacion(aplicada=aplicar, ordenes=ordenes)
    if not aplicar:
        return resultado
    from app.domain.models import OrigenOrden

    if not politica_de(
        OrigenOrden.CLIENTE_EXTERNO
    ).autoriza_trabajos_al_definirse:
        raise PrecondicionInvalidaError(
            "La autorizacion automatica esta desactivada "
            "(RMA_AUTORIZACION_AUTOMATICA=false): no se regulariza."
        )
    for candidata_orden in ordenes:
        if not candidata_orden.con_precio:
            continue
        try:
            autorizados = _regularizar_orden(
                contexto, candidata_orden.orden_id, usuario.id
            )
        except (DomainError, RepositoryError) as error:
            resultado.errores[candidata_orden.orden_id] = str(error)
            continue
        if autorizados:
            resultado.autorizados[candidata_orden.orden_id] = autorizados
    return resultado


def _regularizar_orden(
    contexto: ApplicationContext, orden_id: str, usuario_id: str
) -> tuple[str, ...]:
    """Una Orden, en su transaccion: los candidatos se vuelven a calcular
    sobre la Orden ya bloqueada (pudo cambiar desde la vista previa)."""
    fecha = contexto.ahora()
    with (
        contexto.transaccion(),
        orden_para_modificar(contexto, orden_id) as antes,
    ):
        vigente = candidata(antes)
        if vigente is None or not vigente.con_precio:
            return ()
        despues = autorizar_al_definirse(
            antes,
            detalle_ids=set(vigente.con_precio),
            usuario_id=usuario_id,
            fecha=fecha,
        )
        autorizados = autorizados_al_definirse(antes, despues)
        if not autorizados:
            return ()
        if definicion_finalizada(despues):
            despues = continuar_tras_autorizar(
                contexto,
                despues,
                autorizados=autorizados,
                usuario_id=usuario_id,
                fecha=fecha,
            )
        contexto.ordenes.guardar(despues)
        return tuple(autorizados)
