"""REQ023 (DEC-AJ-99): politica central del override administrativo.

Una Orden entregada no se modifica (E1, ``exigir_orden_abierta``). La
edicion administrativa de una Orden entregada es la unica excepcion, y vive
solo aca:

- **Alcance.** El override vale para UNA Orden, UN usuario y UNA
  transaccion: lo abre el comando compuesto
  (``application.edicion_administrativa``) con ``override_administrativo``
  y se cierra al salir del bloque, guarde o no. Fuera de ese bloque el
  ``ContextVar`` esta vacio y todo se comporta como antes.
- **Estado.** Las guardas de los servicios separan la restriccion por
  estado (Orden cerrada, equipo entregado) de las validaciones de
  integridad. Solo la primera consulta esta politica: ``admite_cambios``
  y ``admite_cambios_tras_la_entrega`` reemplazan ``not esta_cerrada`` y
  ``entrega is None``. Las validaciones de integridad no cambian.
- **Permisos (16.1, opcion D).** Dentro del override, el permiso
  ``ORDEN_ENTREGADA_EDITAR`` habilita las operaciones de
  ``PERMISOS_DEL_OVERRIDE`` aunque el usuario no tenga el permiso propio
  de cada una. Solo para el usuario del override y solo mientras dure: no
  amplia permisos en otras Ordenes ni en operaciones generales
  (inventario, configuracion, altas).
- **Motivo (16.3).** Es opcional. Los servicios que exigen un motivo
  reciben el del usuario o, sin el, una referencia automatica al override
  que se distingue de una justificacion escrita
  (``referencia_automatica``).

La Orden sigue ENTREGADA: el override no mueve el estado ni el proceso
(D2). Las Ordenes de Equipos RT devueltas (EVT-REP-999) quedan fuera de
esta primera implementacion (16.2).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from app.domain.models import EstadoWorkflow, OrdenReparacion

#: El ACC del historial de la edicion administrativa (DEC-AJ-99). Los pasos
#: propios de cada servicio reutilizado conservan su ACC.
ACCION_EDICION_ADMINISTRATIVA = "ACC-REP-088"

#: Los permisos que ``ORDEN_ENTREGADA_EDITAR`` reemplaza dentro del override
#: (16.1, opcion D): las correcciones de la Orden entregada. Quedan afuera,
#: con su permiso propio, los ingresos y ajustes generales de stock
#: (``STOCK_GESTIONAR``), la configuracion y las altas.
PERMISOS_DEL_OVERRIDE = frozenset(
    {
        "INGRESO_CORREGIR",
        "CUSTODIA",
        "ENTREGA",
        "CHECKIN",
        "PRECIO_MODIFICAR",
        "PRECIO_MANUAL",
        "PAGO_REGISTRAR",
        "PAGO_ANULAR",
        "DEVOLUCION_DINERO",
        "DESCUENTO",
        "CORTESIA",
        "AJUSTE_REVERTIR",
        "GARANTIA_AJUSTAR",
        "DEVOLUCION_STOCK",
        "CANCELACION",
    }
)


@dataclass(frozen=True)
class OverrideAdministrativo:
    """El override vigente: que Orden, quien y con que motivo."""

    edicion_id: str
    orden_id: str
    usuario_id: str
    motivo: str | None = None


_VIGENTE: ContextVar[OverrideAdministrativo | None] = ContextVar(
    "override_administrativo", default=None
)


@contextmanager
def override_administrativo(
    override: OverrideAdministrativo,
) -> Iterator[OverrideAdministrativo]:
    """Abre el override para el bloque y lo cierra siempre al salir."""
    if _VIGENTE.get() is not None:
        raise RuntimeError("Ya hay un override administrativo abierto.")
    token = _VIGENTE.set(override)
    try:
        yield override
    finally:
        _VIGENTE.reset(token)


def override_vigente() -> OverrideAdministrativo | None:
    """El override abierto en este contexto, si lo hay."""
    return _VIGENTE.get()


#: Contingencia (16.13): ``RMA_EDICION_ADMINISTRATIVA=false`` la apaga. Las
#: ediciones y correcciones ya guardadas se siguen leyendo y mostrando.
_HABILITADA = True


def configurar_edicion_administrativa(activa: bool) -> None:
    """Lo llama el arranque con ``RMA_EDICION_ADMINISTRATIVA``."""
    global _HABILITADA
    _HABILITADA = activa


def edicion_habilitada() -> bool:
    return _HABILITADA


def es_editable_administrativamente(orden: OrdenReparacion) -> bool:
    """La Orden admite la edicion administrativa: entregada (16.2: no las
    devueltas a Gestion RT ni las canceladas) y la funcion habilitada."""
    return _HABILITADA and orden.estado_workflow is EstadoWorkflow.ENTREGADA


def override_vigente_para(orden: OrdenReparacion) -> bool:
    """Hay un override abierto para ESTA Orden, y la Orden es editable."""
    vigente = _VIGENTE.get()
    return (
        vigente is not None
        and vigente.orden_id == orden.id
        and es_editable_administrativamente(orden)
    )


def admite_cambios(orden: OrdenReparacion) -> bool:
    """Reemplaza ``not orden.esta_cerrada`` en las guardas por estado."""
    return not orden.esta_cerrada or override_vigente_para(orden)


def admite_cambios_tras_la_entrega(orden: OrdenReparacion) -> bool:
    """Reemplaza ``orden.entrega is None`` en las guardas por estado."""
    return orden.entrega is None or override_vigente_para(orden)


def rol_por_override(usuario, codigo_permiso: str):
    """El rol con el que ``ORDEN_ENTREGADA_EDITAR`` habilita ``codigo_permiso``
    dentro del override, o ``None`` (16.1, opcion D).

    Solo para el usuario del override y solo para los permisos de
    ``PERMISOS_DEL_OVERRIDE``.
    """
    vigente = _VIGENTE.get()
    if (
        vigente is None
        or vigente.usuario_id != usuario.id
        or codigo_permiso not in PERMISOS_DEL_OVERRIDE
    ):
        return None
    from app.services import permisos

    return usuario.rol_habilitante(permisos.ORDEN_ENTREGADA_EDITAR.roles)


def referencia_automatica(edicion_id: str) -> str:
    """El motivo que reciben los servicios cuando el usuario no escribio
    uno (16.3). Se distingue de una justificacion por su forma fija."""
    return f"[Edición administrativa {edicion_id}, sin motivo informado]"


def motivo_de_la_edicion(motivo: str | None = None) -> str | None:
    """El motivo para un servicio: el escrito o, dentro del override, el del
    override o su referencia automatica."""
    escrito = (motivo or "").strip()
    if escrito:
        return escrito
    vigente = _VIGENTE.get()
    if vigente is None:
        return motivo
    return vigente.motivo or referencia_automatica(vigente.edicion_id)


def correcciones_de_ejecucion(
    orden: OrdenReparacion,
) -> dict[str, dict[str, str | None]]:
    """T-05: los datos corregidos de cada Ejecucion (``usuario_id``,
    ``inicio``, ``fin``, ``observaciones``), por Ejecucion y campo, con el
    valor vigente (la ultima correccion). Salen del detalle de las ediciones
    (16.12): la Ejecucion registrada no cambia y no hay una ejecucion nueva.
    """
    vigentes: dict[str, dict[str, str | None]] = {}
    for edicion in orden.ediciones_administrativas:
        for cambio in edicion.cambios:
            if (
                cambio.operacion == "CORREGIR_EJECUCION"
                and cambio.entidad == "EJECUCION"
                and cambio.entidad_id
            ):
                vigentes.setdefault(cambio.entidad_id, {})[cambio.campo] = (
                    cambio.nuevo
                )
    return vigentes


def tecnico_vigente(orden: OrdenReparacion, ejecucion) -> str:
    """El tecnico de la Ejecucion con la correccion T-05 aplicada: el que
    usan los reportes. La Ejecucion registrada conserva el original."""
    corregidos = correcciones_de_ejecucion(orden).get(ejecucion.id, {})
    corregido = corregidos.get("usuario_id")
    return corregido or ejecucion.usuario_id


def fecha_efectiva_corregida(orden: OrdenReparacion):
    """La fecha efectiva de la ultima correccion de la entrega que la
    corrigio, o ``None`` si nunca se corrigio (16.7)."""
    for correccion in reversed(orden.correcciones_entrega):
        if correccion.fecha_efectiva is not None:
            return correccion.fecha_efectiva
    return None


def entrega_vigente(orden: OrdenReparacion):
    """La entrega registrada con las correcciones aplicadas, para mostrarla
    y para los documentos nuevos. La registrada no cambia (16.7)."""
    entrega = orden.entrega
    if entrega is None or not orden.correcciones_entrega:
        return entrega
    datos = {}
    for correccion in orden.correcciones_entrega:
        for campo in (
            "recibido_por",
            "identificacion_receptor",
            "telefono_receptor",
            "retira_otra_persona",
            "observaciones",
        ):
            valor = getattr(correccion, campo)
            if valor is not None:
                datos[campo] = valor
        if correccion.fecha_efectiva is not None:
            datos["fecha"] = correccion.fecha_efectiva
    return entrega.model_copy(update=datos)
