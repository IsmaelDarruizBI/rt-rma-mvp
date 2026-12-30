"""Situacion operativa de la Orden: que pasa, a quien le toca, que sigue.

Lectura para la pantalla, derivada de lo que la Orden ya expone: los
grupos de acciones (``application.acciones``), la custodia, la
autorizacion del cliente, el resolver de PROC-REP-211 y la cuenta. No es
otra maquina de estados: no se persiste, no habilita nada y no decide
ninguna regla. Cada tarea apunta a las acciones que la resuelven tal como
la API ya las ofrece; si hay varias se listan todas. En el ingreso siguen
la secuencia recomendada (cargar los trabajos, confirmar la recepcion
fisica, finalizar la definicion), que es solo un orden de presentacion:
ninguna depende de la otra.

    situacion_operativa   codigo, titulo, descripcion, responsable, desde,
                          tareas, avisos (bloqueos secundarios) y las seis
                          etapas del negocio

Los textos son de presentacion (en castellano, para el empleado); los
codigos son estables para la UI y los tests.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from app.domain.models import (
    EstadoCustodia,
    EstadoReparacionDetail,
    EstadoWorkflow,
    OrdenReparacion,
    RolUsuario,
    SolicitanteAnulacion,
)
from app.domain.politicas import CondicionComercial, politica_de
from app.domain.prioridad import nombre_de_prioridad
from app.services import (
    EstadoAutorizacion,
    ResultadoEvaluacionOrden,
    checkin_pendiente_para_entrega,
    control_tecnico_completo,
    credito_pendiente,
    definicion_finalizada,
    detalles_bloqueados_por_recursos,
    detalles_pendientes_de_autorizacion,
    ejecucion_activa,
    es_ingreso_inicial,
    estado_autorizacion,
    estado_custodia,
    faltantes_para_ingreso,
    finalizada_sin_reparacion,
    lista_para_cierre,
    pendiente_de_retrabajo,
    requiere_definicion,
    situacion_de_la_orden,
    toma_activa,
)
from app.services.cancelaciones import (
    anulacion_de,
    espera_trabajos_tras_reclasificar,
    sin_trabajos_vigentes,
)
from app.services.precio_trabajo import (
    detalles_con_precio_de_otro_modelo,
    detalles_con_precio_pendiente,
    precio_pendiente_bloquea,
)
from app.services.reclasificacion import espera_trabajos_cobrables

from .acciones import (
    ACCION_AGREGAR_TRABAJO_RECEPCION,
    ACCION_DEFINIR_PRECIO,
    AccionDisponible,
    acciones_complementarias,
    acciones_de_autorizacion,
    acciones_de_cancelacion,
    acciones_de_custodia,
    acciones_de_precio,
    acciones_disponibles,
    acciones_financieras,
)
from .progreso import nodos_alcanzados


class CodigoSituacion:
    """Valores de ``SituacionOperativa.codigo``."""

    PENDIENTE_RECEPCION = "PENDIENTE_RECEPCION"
    PENDIENTE_DEFINICION = "PENDIENTE_DEFINICION"
    # VAL-20 (DEC-AJ-29): Cliente Externo recien creada, sin trabajos.
    REQUIERE_AGREGAR_TRABAJOS = "REQUIERE_AGREGAR_TRABAJOS"
    # DEC-AJ-98 (P-50): solo trabajos de una Orden anterior que esperan la
    # decision del cliente; las nuevas ya no la esperan.
    ESPERANDO_AUTORIZACION = "ESPERANDO_AUTORIZACION"
    # DEC-AJ-98 (P-50): lo unico que falta para seguir es el precio de algun
    # trabajo; al definirlo queda autorizado.
    PRECIO_PENDIENTE = "PRECIO_PENDIENTE"
    ESPERANDO_RECURSOS = "ESPERANDO_RECURSOS"
    PENDIENTE_PRIORIDAD = "PENDIENTE_PRIORIDAD"
    EN_COLA = "EN_COLA"
    TOMADA = "TOMADA"
    EN_REPARACION = "EN_REPARACION"
    REQUIERE_REVISION_TECNICA = "REQUIERE_REVISION_TECNICA"
    CONTROL_TECNICO = "CONTROL_TECNICO"
    PENDIENTE_NOTIFICACION = "PENDIENTE_NOTIFICACION"
    PENDIENTE_COBRO = "PENDIENTE_COBRO"
    # Avisada y saldada, pero sin el check-in que exige la entrega (UAT-009).
    # Solo presentacion: el workflow sigue en REPARACION_LISTA.
    PENDIENTE_CHECKIN = "PENDIENTE_CHECKIN"
    LISTA_PARA_ENTREGAR = "LISTA_PARA_ENTREGAR"
    # DC31: todos los trabajos cancelados; la Orden sigue abierta hasta
    # que se cancele de forma explicita.
    SIN_TRABAJOS_VIGENTES = "SIN_TRABAJOS_VIGENTES"
    # Solo Ordenes CANCELADA y abiertas del circuito anterior a DC31.
    CANCELADA_PENDIENTE_DEVOLUCION = "CANCELADA_PENDIENTE_DEVOLUCION"
    CERRADA = "CERRADA"
    SIN_TAREAS = "SIN_TAREAS"


class EstadoEtapa:
    """Valores de ``EtapaOperativa.estado``."""

    COMPLETA = "COMPLETA"
    EN_CURSO = "EN_CURSO"
    PENDIENTE = "PENDIENTE"
    NO_APLICA = "NO_APLICA"


@dataclass(frozen=True)
class TareaOperativa:
    """Algo que hay que hacer ahora y las acciones que lo resuelven."""

    titulo: str
    motivo: str
    responsable: str
    acciones: tuple[AccionDisponible, ...]


@dataclass(frozen=True)
class AvisoOperativo:
    """Un bloqueo secundario que la situacion principal no debe ocultar."""

    codigo: str
    titulo: str
    responsable: str | None = None
    acciones: tuple[AccionDisponible, ...] = ()


@dataclass(frozen=True)
class EtapaOperativa:
    """Una de las seis etapas del negocio, con su estado actual.

    Cada etapa se evalua por separado: el proceso no es lineal y dos
    pueden estar en curso a la vez (por ejemplo, un trabajo en el taller y
    otro esperando al cliente).
    """

    codigo: str
    titulo: str
    estado: str
    detalle: str | None = None


@dataclass(frozen=True)
class SituacionOperativa:
    """Que esta pasando con la Orden, quien debe actuar y que sigue."""

    codigo: str
    titulo: str
    descripcion: str
    responsable: str | None
    desde: datetime | None
    tareas: tuple[TareaOperativa, ...] = ()
    avisos: tuple[AvisoOperativo, ...] = ()
    etapas: tuple[EtapaOperativa, ...] = ()
    # Los roles del sector que debe actuar (todos si es un paso de sistema
    # o sin rol definido) y el tecnico titular si la tarea es de el. Sirven
    # para filtrar "lo pendiente de mi sector"; no autorizan nada.
    roles: tuple[RolUsuario, ...] = ()
    titular_id: str | None = None


_NOMBRE_ROL = {
    RolUsuario.RECEPCION: "Recepción",
    RolUsuario.TECNICO: "Técnico",
    RolUsuario.COORDINADOR_RMA: "Coordinación RMA",
    RolUsuario.ADMINISTRADOR: "Administración",
}
_NODOS_RECURSOS = ("PROC-REP-100", "PROC-REP-120")
_NODOS_REVISION_POSTERIOR = ("PROC-REP-125", "PROC-REP-126")


def responsable_de(acciones: Iterable[AccionDisponible]) -> str:
    """Quien puede resolver las acciones, en palabras del negocio.

    El titular de la toma cuando la accion es de una persona; "Cualquier
    usuario" para un paso de sistema o sin rol definido; si no, los roles
    autorizados, sin jerarquia entre ellos.
    """
    acciones = list(acciones)
    if any(accion.usuario_id for accion in acciones):
        return "Técnico titular"
    if any(
        not accion.requiere_actor or not accion.roles for accion in acciones
    ):
        return "Cualquier usuario"
    roles = {rol for accion in acciones for rol in accion.roles}
    return _unir([_NOMBRE_ROL[rol] for rol in _NOMBRE_ROL if rol in roles])


def _unir(partes: Sequence[str], conector: str = "o") -> str:
    if len(partes) <= 1:
        return "".join(partes)
    return f"{', '.join(partes[:-1])} {conector} {partes[-1]}"


def _importe(valor: Decimal) -> str:
    """$ 80.000,00, como lo muestra la UI."""
    texto = f"{valor:,.2f}".replace(",", "_").replace(".", ",")
    return f"$ {texto.replace('_', '.')}"


def _ultimo_paso(orden: OrdenReparacion, *nodos: str) -> datetime | None:
    """Fecha del ultimo paso del historial en alguno de esos nodos."""
    return next(
        (
            paso.fecha
            for paso in reversed(orden.historial)
            if paso.process_id in nodos
        ),
        None,
    )


def _tarea(
    titulo: str, motivo: str, acciones: Sequence[AccionDisponible]
) -> TareaOperativa:
    return TareaOperativa(
        titulo=titulo,
        motivo=motivo,
        responsable=responsable_de(acciones),
        acciones=tuple(acciones),
    )


@dataclass(frozen=True)
class _Datos:
    """La Orden y las acciones que ya calculo la capa de aplicacion."""

    orden: OrdenReparacion
    acciones: Sequence[AccionDisponible]
    autorizacion: Sequence[AccionDisponible]
    financieras: Sequence[AccionDisponible]
    custodia: Sequence[AccionDisponible]
    nombres: Mapping[str, str] = field(default_factory=dict)

    @staticmethod
    def _de(grupo: Sequence[AccionDisponible], codigos: tuple[str, ...]):
        return [accion for accion in grupo if accion.codigo in codigos]

    def flujo(self, *codigos: str) -> list[AccionDisponible]:
        return self._de(self.acciones, codigos)

    def cliente(self, *codigos: str) -> list[AccionDisponible]:
        return self._de(self.autorizacion, codigos)

    def dinero(self, *codigos: str) -> list[AccionDisponible]:
        return self._de(self.financieras, codigos)

    def equipo(self, *codigos: str) -> list[AccionDisponible]:
        return self._de(self.custodia, codigos)

    def nombre(self, detalle_id: str) -> str:
        return self.nombres.get(detalle_id, detalle_id)

    def nombres_de(self, detalle_ids: Iterable[str]) -> str:
        return _unir([self.nombre(d) for d in detalle_ids], "y")

    @property
    def cobrable(self) -> bool:
        politica = politica_de(self.orden.origen)
        return politica.condicion_comercial == CondicionComercial.COBRABLE


@dataclass(frozen=True)
class _Principal:
    codigo: str
    titulo: str
    descripcion: str
    desde: datetime | None = None
    tareas: tuple[TareaOperativa, ...] = ()
    responsable: str | None = None
    roles: tuple[RolUsuario, ...] = ()


# Avisos que también son trabajo pendiente de un sector (BF-12): un trabajo
# adicional que espera la decisión del cliente es tarea de Recepción aunque
# la situación principal sea otra (por ejemplo, otro trabajo en ejecución).
# Los demás avisos no suman roles: siguen siendo solo informativos para el
# filtro «Pendientes de mi sector».
_AVISOS_DEL_SECTOR = frozenset({"AUTORIZACION_PENDIENTE"})


def _roles_del_sector(
    principal: _Principal, avisos: Sequence[AvisoOperativo] = ()
) -> tuple[RolUsuario, ...]:
    """Los roles que pueden resolver las tareas principales y los avisos
    que son tarea de un sector (``_AVISOS_DEL_SECTOR``)."""
    roles = set(_roles_de_la_principal(principal))
    for aviso in avisos:
        if aviso.codigo in _AVISOS_DEL_SECTOR:
            roles.update(
                rol
                for accion in aviso.acciones
                if accion.requiere_actor
                for rol in accion.roles
            )
    return tuple(rol for rol in _NOMBRE_ROL if rol in roles)


def _roles_de_la_principal(principal: _Principal) -> tuple[RolUsuario, ...]:
    """Los roles que pueden resolver las tareas principales."""
    if principal.roles:
        return principal.roles
    acciones = [
        accion for tarea in principal.tareas for accion in tarea.acciones
    ]
    if not acciones:
        return ()
    if any(
        not accion.requiere_actor or not accion.roles for accion in acciones
    ):
        return tuple(_NOMBRE_ROL)
    roles = {rol for accion in acciones for rol in accion.roles}
    return tuple(rol for rol in _NOMBRE_ROL if rol in roles)


def situacion_operativa(
    orden: OrdenReparacion,
    *,
    acciones: Sequence[AccionDisponible],
    acciones_autorizacion: Sequence[AccionDisponible] = (),
    acciones_financieras: Sequence[AccionDisponible] = (),
    acciones_custodia: Sequence[AccionDisponible] = (),
    nombres_de_detalle: Mapping[str, str] | None = None,
) -> SituacionOperativa:
    """La situacion de la Orden para quien la abre.

    ``codigo`` y ``titulo`` dicen que esta pasando; ``responsable``, a
    quien le toca; ``tareas``, que hay que hacer y con que acciones (las
    mismas que la API ya ofrece, con sus roles); ``avisos``, lo que queda
    pendiente aparte de lo principal; ``desde``, cuando empezo la
    situacion, solo si el historial lo registra.
    """
    datos = _Datos(
        orden=orden,
        acciones=acciones,
        autorizacion=acciones_autorizacion,
        financieras=acciones_financieras,
        custodia=acciones_custodia,
        nombres=nombres_de_detalle or {},
    )
    principal = _principal(datos)
    responsable = principal.responsable or (
        principal.tareas[0].responsable if principal.tareas else None
    )
    avisos = _avisos(datos, principal.codigo)
    return SituacionOperativa(
        codigo=principal.codigo,
        titulo=principal.titulo,
        descripcion=principal.descripcion,
        responsable=responsable,
        desde=principal.desde,
        tareas=principal.tareas,
        avisos=avisos,
        etapas=_etapas(datos),
        roles=_roles_del_sector(principal, avisos),
        titular_id=next(
            (
                accion.usuario_id
                for tarea in principal.tareas
                for accion in tarea.acciones
                if accion.usuario_id
            ),
            None,
        ),
    )


def situacion_de_orden(
    orden: OrdenReparacion,
    *,
    nombres_de_detalle: Mapping[str, str] | None = None,
) -> SituacionOperativa:
    """La situacion calculando antes las acciones de la Orden.

    Para el listado, que no arma la vista completa de cada Orden. Solo
    lee: no modifica la Orden ni su historial.
    """
    return situacion_operativa(
        orden,
        acciones=acciones_disponibles(orden),
        acciones_autorizacion=acciones_de_autorizacion(orden),
        acciones_financieras=acciones_financieras(orden),
        acciones_custodia=acciones_de_custodia(orden),
        nombres_de_detalle=nombres_de_detalle,
    )


# --- Situacion principal -----------------------------------------------------


def _principal(datos: _Datos) -> _Principal:
    orden = datos.orden
    if orden.esta_cerrada:
        return _cerrada(datos)
    if orden.estado_workflow is EstadoWorkflow.CANCELADA:
        return _cancelada(datos)
    reclasificada = _reclasificada_sin_trabajos(datos)
    if reclasificada is not None:
        return reclasificada
    if sin_trabajos_vigentes(orden):
        return _sin_trabajos_vigentes(datos)
    if lista_para_cierre(orden):
        cierre = _cierre(datos)
        if cierre is not None:
            return cierre
    for derivar in (
        _control,
        _en_reparacion,
        _revision,
        _tomada,
        _recursos,
        _autorizacion,
        _definicion,
        _prioridad,
        _cola,
    ):
        principal = derivar(datos)
        if principal is not None:
            return principal
    return _Principal(
        codigo=CodigoSituacion.SIN_TAREAS,
        titulo="Sin tareas pendientes",
        descripcion="No hay acciones disponibles para la Orden en este "
        "momento.",
    )


def _cerrada(datos: _Datos) -> _Principal:
    orden = datos.orden
    salida = orden.entrega or orden.devolucion
    if orden.estado_workflow is EstadoWorkflow.ENTREGADA:
        titulo = (
            "Entregada sin reparación"
            if finalizada_sin_reparacion(orden)
            else "Entregada"
        )
        descripcion = (
            f"El equipo se entregó a {salida.recibido_por}."
            if salida
            else "El equipo se entregó al cliente."
        )
    elif orden.estado_workflow is EstadoWorkflow.CANCELADA:
        titulo = "Cancelada"
        if orden.devolucion is not None:
            descripcion = (
                "Cancelada. El equipo se devolvió a "
                f"{orden.devolucion.recibido_por}."
            )
        elif estado_custodia(orden) is EstadoCustodia.NO_RECIBIDO:
            descripcion = "Cancelada. El equipo nunca ingresó al local."
        else:
            descripcion = "Cancelada y cerrada."
        if anulacion_de(orden) is not None:
            descripcion = f"{descripcion} {_texto_anulacion(orden)}"
    else:
        titulo = "Devuelta a Gestión RT"
        descripcion = "El equipo volvió a Gestión RT."
    return _Principal(
        codigo=CodigoSituacion.CERRADA,
        titulo=titulo,
        descripcion=descripcion,
        desde=salida.fecha if salida else None,
    )


def _reclasificada_sin_trabajos(datos: _Datos) -> _Principal | None:
    """REQ025 (DEC-AJ-101): reclasificada a cliente externo, con los
    trabajos de garantia cancelados y sin trabajos nuevos todavia."""
    orden = datos.orden
    if not espera_trabajos_cobrables(orden):
        return None
    if espera_trabajos_tras_reclasificar(orden):
        # Definicion abierta: el tecnico, desde la revision.
        agregar = datos.flujo(
            "AGREGAR_DETALLE_DESDE_REVISION", "AGREGAR_DETALLE"
        )
        como = "y después finalizar la definición."
    else:
        # Definicion cerrada: Recepcion, con «Agregar un trabajo» (VAL-07).
        agregar = [
            accion
            for accion in acciones_complementarias(orden)
            if accion.codigo == ACCION_AGREGAR_TRABAJO_RECEPCION
        ]
        como = "con la definición cerrada: siguen a su factibilidad."
    return _Principal(
        codigo=CodigoSituacion.REQUIERE_AGREGAR_TRABAJOS,
        titulo="Requiere agregar trabajos",
        descripcion=(
            "La Orden se reclasificó a cliente externo y sus trabajos de "
            "garantía se cancelaron: faltan los trabajos cobrables."
        ),
        desde=orden.reclasificaciones[-1].fecha,
        tareas=(
            _tarea(
                "Agregar los trabajos cobrables",
                f"Agregar uno o varios trabajos con «+ Trabajo» {como}",
                agregar,
            ),
        ),
    )


def _sin_trabajos_vigentes(datos: _Datos) -> _Principal:
    """DC31: todos los trabajos cancelados y la Orden abierta.

    No hay trabajo tecnico. Recepcion resuelve lo que impide cerrar
    (custodia, devolucion del equipo, dinero) y, sin nada pendiente, cancela
    la Orden: es la unica forma de cerrarla.
    """
    orden = datos.orden
    custodia = datos.equipo(
        "CONFIRMAR_RECEPCION", "REGISTRAR_EQUIPO_NO_RECIBIDO"
    )
    devolver = datos.flujo("REGISTRAR_DEVOLUCION")
    dinero = datos.dinero("REGISTRAR_DEVOLUCION_DINERO")
    tareas: list[TareaOperativa] = []
    faltan: list[str] = []
    if custodia:
        tareas.append(
            _tarea(
                "Resolver la custodia del equipo",
                "Confirmar que está en el local (y después devolverlo) o "
                "registrar que nunca ingresó.",
                custodia,
            )
        )
        faltan.append("definir si el equipo está en el local")
    if devolver:
        tareas.append(
            _tarea(
                "Registrar la devolución del equipo",
                "El equipo sigue en el local: se devuelve sin cobro, sin "
                "garantía ni comprobante de entrega.",
                devolver,
            )
        )
        faltan.append("devolver el equipo")
    if dinero:
        credito = _importe(credito_pendiente(orden))
        tareas.append(
            _tarea(
                "Devolver el dinero al cliente",
                f"Hay {credito} a favor del cliente.",
                dinero,
            )
        )
        faltan.append(f"devolverle {credito} al cliente")
    cancelar = [
        accion
        for accion in acciones_de_cancelacion(orden)
        if accion.codigo == "CANCELAR_ORDEN" and accion.bloqueo is None
    ]
    if cancelar and not tareas:
        tareas.append(
            _tarea(
                "Anular la Orden",
                "No quedan trabajos ni nada pendiente: la anulación la "
                "cierra definitivamente.",
                cancelar,
            )
        )
    desde = _ultimo_paso(orden, "PROC-REP-307", "PROC-REP-270")
    if faltan:
        descripcion = (
            f"Todos los trabajos se cancelaron. Falta {_unir(faltan, 'y')} y "
            "anular la Orden."
        )
    elif cancelar:
        descripcion = (
            "Todos los trabajos se cancelaron y no queda nada pendiente: "
            "la Orden ya se puede anular."
        )
    else:
        descripcion = (
            "Todos los trabajos se cancelaron. La Orden sigue abierta."
        )
    return _Principal(
        codigo=CodigoSituacion.SIN_TRABAJOS_VIGENTES,
        titulo="Sin trabajos vigentes",
        descripcion=descripcion,
        desde=desde,
        tareas=tuple(tareas),
    )


def _texto_anulacion(orden: OrdenReparacion) -> str:
    """REQ001: quien la pidio y por que (Recepcion no ve el historial)."""
    anulacion = anulacion_de(orden)
    if anulacion is None:
        return "La Orden se canceló."
    quien = {
        SolicitanteAnulacion.CLIENTE: " a pedido del cliente",
        SolicitanteAnulacion.INTERNA: " internamente",
    }.get(anulacion.solicitada_por, "")
    return f"La Orden se anuló{quien}. Motivo: {anulacion.motivo.rstrip('.')}."


def _cancelada(datos: _Datos) -> _Principal:
    orden = datos.orden
    devolver = datos.flujo("REGISTRAR_DEVOLUCION")
    custodia = datos.equipo(
        "CONFIRMAR_RECEPCION", "REGISTRAR_EQUIPO_NO_RECIBIDO"
    )
    dinero = datos.dinero("REGISTRAR_DEVOLUCION_DINERO")
    tareas: list[TareaOperativa] = []
    faltan: list[str] = []
    if devolver:
        tareas.append(
            _tarea(
                "Registrar la devolución del equipo",
                "El equipo sigue en el local: se devuelve sin cobro.",
                devolver,
            )
        )
        faltan.append("devolver el equipo")
    if custodia:
        tareas.append(
            _tarea(
                "Definir qué pasó con el equipo",
                "Confirmar que está en el local (y después devolverlo) o "
                "registrar que nunca ingresó.",
                custodia,
            )
        )
        faltan.append("definir si el equipo está en el local")
    if dinero:
        credito = _importe(credito_pendiente(orden))
        tareas.append(
            _tarea(
                "Devolver el dinero al cliente",
                f"Hay {credito} a favor del cliente.",
                dinero,
            )
        )
        faltan.append(f"devolverle {credito} al cliente")
    if not tareas:
        return _Principal(
            codigo=CodigoSituacion.SIN_TAREAS,
            titulo="Cancelada",
            descripcion=_texto_anulacion(orden),
            desde=_ultimo_paso(
                orden, "PROC-REP-305", "PROC-REP-306", "PROC-REP-308"
            ),
        )
    titulo = (
        "Cancelada: devolver el equipo"
        if devolver
        else (
            "Cancelada: definir la custodia del equipo"
            if custodia
            else "Cancelada: devolver dinero"
        )
    )
    return _Principal(
        codigo=CodigoSituacion.CANCELADA_PENDIENTE_DEVOLUCION,
        titulo=titulo,
        descripcion=f"{_texto_anulacion(orden)} Para cerrarla falta "
        f"{_unir(faltan, 'y')}.",
        desde=_ultimo_paso(
            orden, "PROC-REP-305", "PROC-REP-306", "PROC-REP-308"
        ),
        tareas=tuple(tareas),
    )


def _cierre(datos: _Datos) -> _Principal | None:
    """Reparacion lista (o concluida sin reparacion): cobrar, entregar o
    devolver a Gestion RT.

    DEC-AJ-03: avisar al cliente es opcional. La Orden lista para retirar
    no queda escondida detras de un aviso pendiente: el aviso, si todavia
    no se dio, es una tarea sugerida junto a la principal.
    """
    orden = datos.orden
    sin_reparacion = finalizada_sin_reparacion(orden)
    lista_desde = _ultimo_paso(orden, "PROC-REP-240", "PROC-REP-069")
    informar = datos.flujo("INFORMAR_RT")
    if informar:
        return _Principal(
            codigo=CodigoSituacion.PENDIENTE_NOTIFICACION,
            titulo="Pendiente de informar a Gestión RT",
            descripcion="El trabajo terminó: falta informar el resultado "
            "a Gestión RT.",
            desde=lista_desde,
            tareas=(
                _tarea(
                    "Informar el resultado a Gestión RT",
                    "Después se devuelve el equipo a Gestión RT.",
                    informar,
                ),
            ),
        )
    notificar = datos.flujo("NOTIFICAR")
    aviso_sugerido = (
        (
            _tarea(
                "Avisar al cliente (opcional)",
                "Sugerido: avisarle que puede retirar el equipo. No es "
                "necesario para entregar.",
                notificar,
            ),
        )
        if notificar
        else ()
    )
    resultado = (
        "La revisión concluyó sin reparación"
        if sin_reparacion
        else "La reparación está lista"
    )
    cobro = datos.dinero("REGISTRAR_PAGO")
    if cobro and datos.cobrable and orden.saldo > 0:
        return _Principal(
            codigo=CodigoSituacion.PENDIENTE_COBRO,
            titulo="Pendiente de cobro",
            descripcion=f"{resultado}: falta cobrar "
            f"{_importe(orden.saldo)} para poder entregar.",
            desde=lista_desde,
            tareas=(
                _tarea(
                    "Registrar el pago pendiente",
                    "La entrega exige la cuenta saldada.",
                    cobro,
                ),
                *aviso_sugerido,
            ),
        )
    entregar = datos.flujo("ENTREGAR")
    if entregar:
        # DEC-AJ-04: el check-in que falte se registra en el mismo
        # formulario de entrega; no es una situacion aparte.
        tarea_entrega = _tarea(
            "Entregar el equipo",
            (
                "Registrar quién lo retira y si se pudieron verificar las "
                "funciones básicas (check-in)"
                if checkin_pendiente_para_entrega(orden)
                else "Registrar quién lo retira"
            )
            + "; se emite el comprobante de entrega y garantía.",
            entregar,
        )
        return _Principal(
            codigo=CodigoSituacion.LISTA_PARA_ENTREGAR,
            titulo="Lista para entregar",
            descripcion=f"{resultado} y la cuenta está saldada: el cliente "
            "puede retirar el equipo.",
            desde=lista_desde,
            tareas=(tarea_entrega, *aviso_sugerido),
        )
    if notificar:
        # Sin entrega posible por otro motivo (por ejemplo, dinero a favor
        # del cliente para devolver): el aviso sigue disponible.
        return _Principal(
            codigo=CodigoSituacion.PENDIENTE_NOTIFICACION,
            titulo="Lista para retirar",
            descripcion=f"{resultado}. Avisarle al cliente es opcional.",
            desde=lista_desde,
            tareas=aviso_sugerido,
        )
    devolver_rt = datos.flujo("DEVOLVER_RT")
    if devolver_rt:
        return _Principal(
            codigo=CodigoSituacion.LISTA_PARA_ENTREGAR,
            titulo="Lista para devolver a Gestión RT",
            descripcion="El resultado ya se informó: falta devolver el "
            "equipo a Gestión RT.",
            desde=_ultimo_paso(orden, "PROC-REP-290"),
            tareas=(
                _tarea(
                    "Devolver el equipo a Gestión RT",
                    "Cierra la Orden.",
                    devolver_rt,
                ),
            ),
        )
    return None


def _control(datos: _Datos) -> _Principal | None:
    control = datos.flujo("APROBAR_CONTROL", "RECHAZAR_CONTROL")
    if not control:
        return None
    fines = [
        ejecucion.fin
        for ejecucion in datos.orden.ejecuciones
        if ejecucion.fin is not None
    ]
    return _Principal(
        codigo=CodigoSituacion.CONTROL_TECNICO,
        titulo="Control de la reparación",
        descripcion="El taller terminó los trabajos: falta controlarlos.",
        desde=max(fines) if fines else None,
        tareas=(
            _tarea(
                "Controlar la reparación",
                "Cada trabajo realizado se aprueba, o se rechaza para "
                "retrabajo.",
                control,
            ),
        ),
    )


def _en_reparacion(datos: _Datos) -> _Principal | None:
    completar = datos.flujo("COMPLETAR_EJECUCION")
    ejecucion = ejecucion_activa(datos.orden)
    if ejecucion is None:
        return None
    trabajo = datos.nombre(ejecucion.reparacion_detail_id)
    # Interrumpir es la otra salida de la misma Ejecucion (VAR-REP-003):
    # va junto a completar, como opcion secundaria. Pedir la redefinicion
    # sigue siendo una situacion especial.
    interrumpir = datos.flujo("INTERRUMPIR_EJECUCION")
    if not completar:
        # DC07 / VAR-REP-042: el cliente pidio desistir de este trabajo;
        # al tecnico solo le queda interrumpirlo.
        if not interrumpir:
            return None
        return _Principal(
            codigo=CodigoSituacion.EN_REPARACION,
            titulo="En reparación · el cliente pidió desistir",
            descripcion=(
                f"El cliente pidió desistir de «{trabajo}» mientras se "
                "reparaba."
            ),
            desde=ejecucion.inicio,
            tareas=(
                _tarea(
                    "Interrumpir el trabajo",
                    "Indicar cómo queda el trabajo y si se puede revertir; "
                    "al interrumpir, el trabajo se cancela y no se cobra.",
                    interrumpir,
                ),
            ),
        )
    return _Principal(
        codigo=CodigoSituacion.EN_REPARACION,
        titulo="En reparación",
        descripcion=f"El técnico está trabajando en «{trabajo}».",
        desde=ejecucion.inicio,
        tareas=(
            _tarea(
                "Completar la reparación",
                "Al terminar, registrar lo realizado y los insumos usados. "
                "Si hay que dejarla a medias, se interrumpe con su motivo.",
                [*completar, *interrumpir],
            ),
        ),
    )


def _revision(datos: _Datos) -> _Principal | None:
    revisar = datos.flujo("REVISAR_DETALLE", "REALIZAR_REVISION")
    redefinir = datos.flujo("REDEFINIR_DETALLE")
    if not revisar and not redefinir:
        return None
    tareas = []
    if revisar:
        tareas.append(
            _tarea(
                "Revisar el equipo",
                "El técnico revisa el equipo y deja su diagnóstico.",
                revisar,
            )
        )
    if redefinir:
        tareas.append(
            _tarea(
                "Redefinir el trabajo",
                "Con la revisión hecha, el técnico redefine el trabajo que "
                "corresponde.",
                redefinir,
            )
        )
    # VAL-16/17: con trabajos cargados por Recepcion, Recepcion puede cerrar
    # la carga sin esperar la revision (VAL-18: emite el comprobante de
    # ingreso y la Orden entra a la cola).
    finalizar = datos.flujo("FINALIZAR_DEFINICION")
    if finalizar:
        tareas.append(
            _tarea(
                "Finalizar la definición",
                "Cierra la carga de trabajos, genera el comprobante de "
                "ingreso y deja la Orden en la cola del taller.",
                finalizar,
            )
        )
    posterior = datos.orden.current_process in _NODOS_REVISION_POSTERIOR
    return _Principal(
        codigo=CodigoSituacion.REQUIERE_REVISION_TECNICA,
        titulo="Requiere revisión técnica",
        descripcion=(
            "Un trabajo necesita revisión técnica antes de seguir."
            if posterior
            else "El equipo ingresó sin diagnóstico: lo revisa el taller."
        ),
        desde=_ultimo_paso(datos.orden, "PROC-REP-125", "PROC-REP-055"),
        tareas=tuple(tareas),
    )


def _tomada(datos: _Datos) -> _Principal | None:
    iniciar = datos.flujo("INICIAR_DETALLE")
    # BR-REP-035: un trabajo de Recepcion se evalua antes de iniciarse.
    evaluar = datos.flujo("EVALUAR_DETALLE")
    toma = toma_activa(datos.orden)
    if (not iniciar and not evaluar) or toma is None:
        return None
    confirmar = datos.equipo("CONFIRMAR_RECEPCION")
    if confirmar and iniciar and all(accion.bloqueo for accion in iniciar):
        return _Principal(
            codigo=CodigoSituacion.PENDIENTE_RECEPCION,
            titulo="Pendiente de recepción",
            descripcion="El técnico ya tomó la Orden, pero no puede empezar "
            "hasta que se confirme que el equipo está en el local.",
            desde=toma.inicio,
            tareas=(
                _tarea(
                    "Confirmar la recepción física del equipo",
                    "La reparación no puede empezar sin el equipo en "
                    "custodia.",
                    confirmar,
                ),
            ),
        )
    return _Principal(
        codigo=CodigoSituacion.TOMADA,
        titulo="Tomada por el técnico",
        descripcion="El técnico tomó la Orden y puede empezar un trabajo.",
        desde=toma.inicio,
        tareas=tuple(
            tarea
            for tarea, acciones in (
                (
                    _tarea(
                        "Evaluar el trabajo antes de empezar",
                        "Lo diagnosticó Recepción: confirmarlo, descartarlo "
                        "o redefinirlo antes de reservar insumos.",
                        evaluar,
                    ),
                    evaluar,
                ),
                (
                    _tarea(
                        "Iniciar la reparación",
                        "Elegir el trabajo; al iniciarlo se reservan los "
                        "insumos.",
                        iniciar,
                    ),
                    iniciar,
                ),
            )
            if acciones
        ),
    )


def _recursos(datos: _Datos) -> _Principal | None:
    orden = datos.orden
    if orden.current_process not in _NODOS_RECURSOS:
        return None
    tareas = []
    for accion in datos.flujo("ESPERAR_RECURSOS", "REVALIDAR_RECURSOS"):
        if accion.codigo == "ESPERAR_RECURSOS":
            tareas.append(
                _tarea(
                    "Dejar la Orden esperando repuestos",
                    "Sin forzar el trabajo: se revalida cuando ingrese stock.",
                    [accion],
                )
            )
        else:
            tareas.append(
                _tarea(
                    "Revalidar cuando ingresen los repuestos",
                    "Comprueba el stock actual; no reserva nada.",
                    [accion],
                )
            )
    forzar = datos.flujo("OVERRIDE_RECURSOS")
    if forzar:
        tareas.append(
            _tarea(
                "Forzar el trabajo sin stock",
                "Con motivo: el impacto en el inventario se confirma antes "
                "de registrarlo.",
                forzar,
            )
        )
    bloqueados = detalles_bloqueados_por_recursos(orden)
    return _Principal(
        codigo=CodigoSituacion.ESPERANDO_RECURSOS,
        titulo="Esperando repuestos",
        descripcion=(
            f"Faltan insumos para {datos.nombres_de(bloqueados)}."
            if bloqueados
            else "Faltan insumos para los trabajos."
        ),
        desde=_ultimo_paso(orden, *_NODOS_RECURSOS),
        tareas=tuple(tareas),
        responsable=_NOMBRE_ROL[RolUsuario.COORDINADOR_RMA],
        roles=(RolUsuario.COORDINADOR_RMA,),
    )


#: DEC-AJ-98 (P-50): que sigue cuando se define el precio de un trabajo.
DESPUES_DEL_PRECIO = (
    ". Al definir el precio, el trabajo queda autorizado y sigue su curso."
)


def _pendientes_de_decision(orden: OrdenReparacion) -> list[str]:
    """Los trabajos que esperan la decision del cliente con su precio ya
    definido: con DEC-AJ-98 solo los de una Orden anterior (los de precio
    pendiente esperan el precio, no al cliente)."""
    sin_precio = set(detalles_con_precio_pendiente(orden))
    return sorted(
        d
        for d in detalles_pendientes_de_autorizacion(orden)
        if d not in sin_precio
    )


def _autorizacion(datos: _Datos) -> _Principal | None:
    if (
        situacion_de_la_orden(datos.orden)
        is not ResultadoEvaluacionOrden.PENDIENTE_AUTORIZACION
    ):
        return None
    pendientes = sorted(detalles_pendientes_de_autorizacion(datos.orden))
    # P-50 (REQ007.6) y DEC-AJ-98: un trabajo sin precio no se autoriza
    # todavia (DEC-AJ-12); si es lo unico que espera, la tarea es definir el
    # precio, y al definirlo queda autorizado.
    sin_precio = set(detalles_con_precio_pendiente(datos.orden))
    if pendientes and all(d in sin_precio for d in pendientes):
        definir = [
            accion
            for accion in acciones_de_precio(datos.orden)
            if accion.codigo == ACCION_DEFINIR_PRECIO
            and accion.detalle_id in sin_precio
        ]
        return _Principal(
            codigo=CodigoSituacion.PRECIO_PENDIENTE,
            titulo="Precio pendiente de definición",
            descripcion=f"Falta definir el precio de "
            f"{datos.nombres_de(pendientes)}" + DESPUES_DEL_PRECIO,
            desde=_ultimo_paso(datos.orden, "PROC-REP-129"),
            tareas=(
                _tarea(
                    "Definir el precio",
                    "Con el precio de la configuración o un precio manual "
                    "autorizado (DEC-AJ-12).",
                    definir,
                ),
            ),
        )
    decision = datos.cliente("REGISTRAR_DECISION_CLIENTE")
    if not decision:
        return None
    return _Principal(
        codigo=CodigoSituacion.ESPERANDO_AUTORIZACION,
        # DEC-AJ-98 (P-50): solo trabajos de una Orden anterior a la
        # autorizacion automatica; Recepcion registra la decision.
        titulo="Trabajos por autorizar",
        descripcion="Recepción tiene que autorizar o rechazar "
        f"{datos.nombres_de(_pendientes_de_decision(datos.orden))}.",
        desde=_ultimo_paso(datos.orden, "PROC-REP-129"),
        tareas=(
            _tarea(
                "Autorizar o rechazar los trabajos",
                "Sin la autorización de Recepción esos trabajos no avanzan.",
                decision,
            ),
        ),
    )


def _definicion(datos: _Datos) -> _Principal | None:
    definir = datos.flujo(
        "AGREGAR_DETALLE",
        "FINALIZAR_DEFINICION",
        "GENERAR_COMPROBANTE_INGRESO",
        "ENVIAR_A_REVISION",
        "AGREGAR_DETALLE_DESDE_REVISION",
        "FINALIZAR_SIN_REPARACION",
    )
    if not definir:
        return None
    orden = datos.orden
    con_trabajos = bool(orden.reparaciones_detail)
    if es_ingreso_inicial(orden):
        return _ingreso_inicial(datos, definir, con_trabajos)
    tarea = (
        _tarea(
            "Finalizar la definición",
            "Revisar los trabajos cargados (se pueden agregar otros) y "
            "cerrar la carga."
            + (
                " En Cliente Externo genera el comprobante de ingreso y "
                "deja la Orden en la cola del taller."
                if politica_de(orden.origen).requiere_autorizacion_cliente
                else ""
            ),
            definir,
        )
        if con_trabajos
        else _tarea(
            "Cargar los trabajos",
            "Cargar los trabajos a realizar o enviar el equipo a revisión "
            "técnica.",
            definir,
        )
    )
    confirmar = datos.equipo("CONFIRMAR_RECEPCION")
    if confirmar:
        recepcion = _tarea(
            "Confirmar la recepción física del equipo",
            "Sin el equipo en custodia la reparación no puede empezar.",
            confirmar,
        )
        # Secuencia recomendada: 1 crear, 2 cargar los trabajos, 3
        # confirmar la recepcion, 4 finalizar. Ninguna espera a la otra.
        return _Principal(
            codigo=CodigoSituacion.PENDIENTE_RECEPCION,
            titulo="Pendiente de recepción",
            descripcion=(
                "Orden recién ingresada: falta confirmar que el equipo quedó "
                "en el local y finalizar la definición."
                if con_trabajos
                else "Orden recién ingresada: falta cargar los trabajos y "
                "confirmar que el equipo quedó en el local."
            ),
            desde=orden.created_at,
            tareas=(recepcion, tarea) if con_trabajos else (tarea, recepcion),
        )
    return _Principal(
        codigo=CodigoSituacion.PENDIENTE_DEFINICION,
        titulo="Pendiente de definición",
        descripcion="Falta definir qué trabajos se van a hacer.",
        desde=_ultimo_paso(orden, "PROC-REP-065") or orden.created_at,
        tareas=(tarea,),
    )


def _ingreso_inicial(
    datos: _Datos, definir: Sequence[AccionDisponible], con_trabajos: bool
) -> _Principal:
    """Ingreso de CLIENTE_EXTERNO: crear, cargar los trabajos y generar el
    comprobante de ingreso y autorizacion (MVP v2). La confirmacion fisica
    y la autorizacion inicial son parte de ese comprobante."""
    orden = datos.orden
    faltan = faltantes_para_ingreso(orden)
    if con_trabajos:
        # VAL-17 (DEC-AJ-26): en el ingreso es «Finalizar la definición».
        tarea = _tarea(
            "Finalizar la definición",
            (
                "Antes falta " + _unir(faltan, "y") + "."
                if faltan
                else "Confirma que el equipo quedó en el local, genera el "
                "comprobante de ingreso y deja la Orden en la cola del "
                "taller (los trabajos que carga Recepción quedan "
                "autorizados)."
            ),
            definir,
        )
    else:
        # VAL-20 (DEC-AJ-29): a cargo de Recepcion; el Taller solo si se
        # pide la revision tecnica.
        agregar = [a for a in definir if a.codigo != "ENVIAR_A_REVISION"]
        revision = [a for a in definir if a.codigo == "ENVIAR_A_REVISION"]
        tareas = [
            _tarea(
                "Agregar los trabajos",
                "Agregar uno o varios trabajos con «+ Trabajo» y después "
                "finalizar la definición.",
                agregar,
            )
        ]
        if revision:
            tareas.append(
                _tarea(
                    "Solicitar revisión técnica",
                    "Solo si no se sabe qué trabajo corresponde: el taller "
                    "revisa el equipo y define los trabajos.",
                    revision,
                )
            )
        return _Principal(
            codigo=CodigoSituacion.REQUIERE_AGREGAR_TRABAJOS,
            titulo="Requiere agregar trabajos",
            descripcion=(
                "Orden recién ingresada, sin trabajos: Recepción los agrega "
                "y finaliza la definición."
            ),
            desde=orden.created_at,
            tareas=tuple(tareas),
        )
    # El comprobante confirma la recepcion; si ya estaba confirmada (por
    # el circuito explicito) solo falta la definicion.
    recibido = estado_custodia(orden) is EstadoCustodia.EN_CUSTODIA
    return _Principal(
        codigo=(
            CodigoSituacion.PENDIENTE_DEFINICION
            if recibido
            else CodigoSituacion.PENDIENTE_RECEPCION
        ),
        titulo=(
            "Pendiente de definición" if recibido else "Pendiente de recepción"
        ),
        descripcion=(
            "Orden recién ingresada: falta generar el comprobante de ingreso "
            "y autorización."
            if con_trabajos
            else "Orden recién ingresada: falta cargar los trabajos y "
            "generar el comprobante de ingreso y autorización."
        ),
        desde=orden.created_at,
        tareas=(tarea,),
    )


def _prioridad(datos: _Datos) -> _Principal | None:
    encolar = datos.flujo("ENCOLAR")
    if not encolar:
        return None
    return _Principal(
        codigo=CodigoSituacion.PENDIENTE_PRIORIDAD,
        titulo="Pendiente de prioridad",
        descripcion="Lista para el taller: falta asignarle prioridad e "
        "ingresarla a la cola.",
        desde=_ultimo_paso(datos.orden, "PROC-REP-140"),
        tareas=(
            _tarea(
                "Priorizar la Orden",
                "Define el orden de atención en la cola del taller.",
                encolar,
            ),
        ),
    )


def _cola(datos: _Datos) -> _Principal | None:
    tomar = datos.flujo("TOMAR")
    if not tomar:
        return None
    nombre = nombre_de_prioridad(datos.orden.prioridad)
    return _Principal(
        codigo=CodigoSituacion.EN_COLA,
        titulo=(
            f"En cola (prioridad {datos.orden.prioridad} · {nombre})"
            if nombre
            else "En cola"
        ),
        descripcion="Esperando que un técnico la tome.",
        desde=_ultimo_paso(datos.orden, "PROC-REP-170"),
        tareas=(
            _tarea(
                "Tomar la Orden para repararla",
                "El técnico elige su estación de trabajo.",
                tomar,
            ),
        ),
    )


# --- Bloqueos secundarios ----------------------------------------------------


def _aviso(
    codigo: str, titulo: str, acciones: Sequence[AccionDisponible] = ()
) -> AvisoOperativo:
    return AvisoOperativo(
        codigo=codigo,
        titulo=titulo,
        responsable=responsable_de(acciones) if acciones else None,
        acciones=tuple(acciones),
    )


def _avisos(datos: _Datos, principal: str) -> tuple[AvisoOperativo, ...]:
    """Lo pendiente aparte de la situacion principal (estados mixtos)."""
    orden = datos.orden
    if orden.esta_cerrada or orden.estado_workflow is EstadoWorkflow.CANCELADA:
        return ()
    avisos: list[AvisoOperativo] = []
    confirmar = datos.equipo("CONFIRMAR_RECEPCION")
    if confirmar and principal != CodigoSituacion.PENDIENTE_RECEPCION:
        avisos.append(
            _aviso(
                "RECEPCION_PENDIENTE",
                "Falta confirmar la recepción física del equipo: sin ella "
                "no puede empezar la reparación.",
                confirmar,
            )
        )
    # Solo despues de presentarle los trabajos al cliente (definicion
    # finalizada): antes nadie espera su decision. DEC-AJ-98: solo los de
    # una Orden anterior; los de precio pendiente los avisa PRECIO_PENDIENTE.
    pendientes = _pendientes_de_decision(orden)
    if (
        pendientes
        and definicion_finalizada(orden)
        and principal != CodigoSituacion.ESPERANDO_AUTORIZACION
    ):
        avisos.append(
            _aviso(
                "AUTORIZACION_PENDIENTE",
                "Trabajos por autorizar en Recepción: "
                f"{datos.nombres_de(pendientes)}.",
                datos.cliente("REGISTRAR_DECISION_CLIENTE"),
            )
        )
    bloqueados = detalles_bloqueados_por_recursos(orden)
    if bloqueados and principal != CodigoSituacion.ESPERANDO_RECURSOS:
        avisos.append(
            _aviso(
                "SIN_REPUESTOS",
                f"Sin repuestos para {datos.nombres_de(bloqueados)}.",
                [
                    accion
                    for accion in datos.flujo("OVERRIDE_RECURSOS")
                    if accion.detalle_id in bloqueados
                ],
            )
        )
    # DEC-AJ-12: trabajos sin precio y precios de otro modelo.
    sin_precio = detalles_con_precio_pendiente(orden)
    if sin_precio:
        avisos.append(
            _aviso(
                "PRECIO_PENDIENTE",
                f"Precio pendiente de definición: "
                f"{datos.nombres_de(sin_precio)}"
                + (
                    # P-50 (REQ007.6): no frena el ingreso ni la Orden de
                    # Recepcion; definido el precio, queda autorizado
                    # (DEC-AJ-98).
                    DESPUES_DEL_PRECIO
                    if precio_pendiente_bloquea(orden)
                    else "."
                ),
                [
                    a
                    for a in acciones_de_precio(orden)
                    if a.codigo == ACCION_DEFINIR_PRECIO
                ],
            )
        )
    otro_modelo = detalles_con_precio_de_otro_modelo(orden)
    if otro_modelo:
        avisos.append(
            _aviso(
                "PRECIO_OTRO_MODELO",
                f"El precio de {datos.nombres_de(otro_modelo)} corresponde a "
                "otro modelo del equipo: se conserva el precio definido; para "
                "cambiarlo hay que redefinir el trabajo.",
            )
        )
    revision = [
        d.id for d in orden.reparaciones_detail if requiere_definicion(d)
    ]
    if revision and principal != CodigoSituacion.REQUIERE_REVISION_TECNICA:
        avisos.append(
            _aviso(
                "REVISION_PENDIENTE",
                f"{datos.nombres_de(revision)} requiere revisión técnica.",
            )
        )
    retrabajo = [
        d.id for d in orden.reparaciones_detail if pendiente_de_retrabajo(d)
    ]
    if retrabajo:
        avisos.append(
            _aviso(
                "RETRABAJO",
                f"Retrabajo pendiente: {datos.nombres_de(retrabajo)} (el "
                "control lo rechazó).",
            )
        )
    if (
        lista_para_cierre(orden)
        and principal != CodigoSituacion.PENDIENTE_COBRO
        and datos.cobrable
        and orden.saldo > 0
    ):
        avisos.append(
            _aviso(
                "SALDO_PENDIENTE",
                f"Saldo pendiente de cobro: {_importe(orden.saldo)}.",
                datos.dinero("REGISTRAR_PAGO"),
            )
        )
    credito = credito_pendiente(orden)
    if credito > 0:
        avisos.append(
            _aviso(
                "CREDITO_A_FAVOR",
                f"Hay {_importe(credito)} a favor del cliente para devolver.",
                datos.dinero("REGISTRAR_DEVOLUCION_DINERO"),
            )
        )
    return tuple(avisos)


# --- Etapas del negocio ------------------------------------------------------


def _etapa(
    codigo: str, titulo: str, estado: str, detalle: str | None = None
) -> EtapaOperativa:
    return EtapaOperativa(
        codigo=codigo, titulo=titulo, estado=estado, detalle=detalle
    )


def _etapas(datos: _Datos) -> tuple[EtapaOperativa, ...]:
    """Ingreso, Autorizacion, Repuestos, Taller, Control y Entrega.

    Cada una se deriva por separado de lo que la Orden registra; ninguna
    se infiere de la posicion de las otras.
    """
    return (
        _etapa_ingreso(datos),
        _etapa_autorizacion(datos),
        _etapa_repuestos(datos),
        _etapa_taller(datos),
        _etapa_control(datos),
        _etapa_entrega(datos),
    )


def _es_cancelada(orden: OrdenReparacion) -> bool:
    return orden.estado_workflow is EstadoWorkflow.CANCELADA


def _etapa_ingreso(datos: _Datos) -> EtapaOperativa:
    orden = datos.orden
    custodia = estado_custodia(orden)
    if custodia is EstadoCustodia.NO_RECIBIDO:
        return _etapa(
            "INGRESO", "Ingreso", EstadoEtapa.NO_APLICA, "Equipo no recibido"
        )
    recibido = (
        custodia
        in (
            EstadoCustodia.EN_CUSTODIA,
            EstadoCustodia.ENTREGADO,
            EstadoCustodia.DEVUELTO,
        )
        or not politica_de(orden.origen).requiere_confirmacion_recepcion
    )
    definida = definicion_finalizada(orden) or finalizada_sin_reparacion(orden)
    # En una cancelada ya no importa la definicion: solo si el equipo esta.
    if recibido and (definida or _es_cancelada(orden)):
        return _etapa("INGRESO", "Ingreso", EstadoEtapa.COMPLETA)
    if _es_cancelada(orden):
        if datos.equipo("CONFIRMAR_RECEPCION", "REGISTRAR_EQUIPO_NO_RECIBIDO"):
            return _etapa(
                "INGRESO",
                "Ingreso",
                EstadoEtapa.EN_CURSO,
                "Falta definir si el equipo está en el local",
            )
        return _etapa("INGRESO", "Ingreso", EstadoEtapa.NO_APLICA, "Cancelada")
    return _etapa(
        "INGRESO",
        "Ingreso",
        EstadoEtapa.EN_CURSO,
        (
            "Falta generar el comprobante de ingreso"
            if es_ingreso_inicial(orden)
            else "Falta confirmar la recepción"
            if not recibido
            else "Falta definir los trabajos"
        ),
    )


def _etapa_autorizacion(datos: _Datos) -> EtapaOperativa:
    orden = datos.orden
    # DEC-AJ-98 (cierre conjunto con REQ023): con la autorizacion automatica
    # lo que espera un trabajo es su precio; «Autorización» queda para las
    # Ordenes anteriores con decisiones del cliente pendientes. La clave no
    # cambia.
    titulo = (
        "Precio"
        if politica_de(orden.origen).autoriza_trabajos_al_definirse
        and not _pendientes_de_decision(orden)
        else "Autorización"
    )
    if not politica_de(orden.origen).requiere_autorizacion_cliente:
        return _etapa(
            "AUTORIZACION", titulo, EstadoEtapa.NO_APLICA, "No requiere"
        )
    if finalizada_sin_reparacion(orden):
        return _etapa(
            "AUTORIZACION", titulo, EstadoEtapa.NO_APLICA, "Sin reparación"
        )
    if not definicion_finalizada(orden) and not _es_cancelada(orden):
        # VAL-15: los trabajos de Recepcion ya estan autorizados aunque la
        # carga siga abierta.
        vigentes = [
            detalle
            for detalle in orden.reparaciones_detail
            if detalle.estado is not EstadoReparacionDetail.CANCELADO
        ]
        autorizado = EstadoAutorizacion.AUTORIZADO
        if vigentes and all(
            estado_autorizacion(orden, detalle) is autorizado
            for detalle in vigentes
        ):
            return _etapa("AUTORIZACION", titulo, EstadoEtapa.COMPLETA)
        return _etapa("AUTORIZACION", titulo, EstadoEtapa.PENDIENTE)
    pendientes = detalles_pendientes_de_autorizacion(orden)
    if pendientes and not _es_cancelada(orden):
        # DEC-AJ-98 (P-50): un trabajo de precio pendiente espera el precio,
        # no al cliente.
        por_decidir = len(_pendientes_de_decision(orden))
        cantidad = por_decidir or len(pendientes)
        plural = "s" if cantidad > 1 else ""
        return _etapa(
            "AUTORIZACION",
            titulo,
            EstadoEtapa.EN_CURSO,
            f"{cantidad} trabajo{plural} por autorizar"
            if por_decidir
            else f"{cantidad} trabajo{plural} con precio pendiente",
        )
    decididos = [
        detalle
        for detalle in orden.reparaciones_detail
        if detalle.autorizaciones
    ]
    if decididos:
        return _etapa("AUTORIZACION", titulo, EstadoEtapa.COMPLETA)
    if _es_cancelada(orden):
        return _etapa(
            "AUTORIZACION", titulo, EstadoEtapa.NO_APLICA, "Cancelada"
        )
    return _etapa("AUTORIZACION", titulo, EstadoEtapa.PENDIENTE)


def _etapa_repuestos(datos: _Datos) -> EtapaOperativa:
    orden = datos.orden
    titulo = "Repuestos"
    if finalizada_sin_reparacion(orden):
        return _etapa(
            "REPUESTOS", titulo, EstadoEtapa.NO_APLICA, "Sin reparación"
        )
    bloqueados = detalles_bloqueados_por_recursos(orden)
    if bloqueados and not _es_cancelada(orden):
        return _etapa(
            "REPUESTOS",
            titulo,
            EstadoEtapa.EN_CURSO,
            f"Faltan para {datos.nombres_de(bloqueados)}",
        )
    if "PROC-REP-080" in nodos_alcanzados(orden):
        return _etapa("REPUESTOS", titulo, EstadoEtapa.COMPLETA)
    if _es_cancelada(orden):
        return _etapa("REPUESTOS", titulo, EstadoEtapa.NO_APLICA, "Cancelada")
    return _etapa("REPUESTOS", titulo, EstadoEtapa.PENDIENTE)


def _etapa_taller(datos: _Datos) -> EtapaOperativa:
    orden = datos.orden
    titulo = "Taller"
    if finalizada_sin_reparacion(orden):
        return _etapa(
            "TALLER", titulo, EstadoEtapa.NO_APLICA, "Sin reparación"
        )
    vigentes = [
        detalle
        for detalle in orden.reparaciones_detail
        if detalle.estado is not EstadoReparacionDetail.CANCELADO
    ]
    completos = [
        detalle
        for detalle in vigentes
        if detalle.estado is EstadoReparacionDetail.COMPLETO
    ]
    retrabajo = any(pendiente_de_retrabajo(d) for d in vigentes)
    if vigentes and len(completos) == len(vigentes) and not retrabajo:
        return _etapa("TALLER", titulo, EstadoEtapa.COMPLETA)
    if _es_cancelada(orden):
        return _etapa(
            "TALLER",
            titulo,
            EstadoEtapa.COMPLETA if completos else EstadoEtapa.NO_APLICA,
            "Cancelada",
        )
    if ejecucion_activa(orden) is not None:
        return _etapa("TALLER", titulo, EstadoEtapa.EN_CURSO, "En reparación")
    if toma_activa(orden) is not None:
        return _etapa(
            "TALLER", titulo, EstadoEtapa.EN_CURSO, "Tomada por el técnico"
        )
    if retrabajo:
        return _etapa(
            "TALLER", titulo, EstadoEtapa.EN_CURSO, "Retrabajo pendiente"
        )
    if completos:
        return _etapa(
            "TALLER",
            titulo,
            EstadoEtapa.EN_CURSO,
            f"{len(completos)} de {len(vigentes)} trabajos realizados",
        )
    if orden.estado_workflow is EstadoWorkflow.EN_COLA:
        return _etapa("TALLER", titulo, EstadoEtapa.EN_CURSO, "En cola")
    return _etapa("TALLER", titulo, EstadoEtapa.PENDIENTE)


def _etapa_control(datos: _Datos) -> EtapaOperativa:
    orden = datos.orden
    titulo = "Control"
    if finalizada_sin_reparacion(orden):
        return _etapa(
            "CONTROL", titulo, EstadoEtapa.NO_APLICA, "Sin reparación"
        )
    retrabajo = any(
        pendiente_de_retrabajo(d) for d in orden.reparaciones_detail
    )
    if control_tecnico_completo(orden) and not retrabajo:
        return _etapa("CONTROL", titulo, EstadoEtapa.COMPLETA)
    if datos.flujo("APROBAR_CONTROL"):
        return _etapa("CONTROL", titulo, EstadoEtapa.EN_CURSO)
    if _es_cancelada(orden):
        return _etapa("CONTROL", titulo, EstadoEtapa.NO_APLICA, "Cancelada")
    return _etapa("CONTROL", titulo, EstadoEtapa.PENDIENTE)


def _etapa_entrega(datos: _Datos) -> EtapaOperativa:
    orden = datos.orden
    titulo = "Entrega"
    if _es_cancelada(orden):
        if orden.devolucion is not None:
            return _etapa(
                "ENTREGA",
                titulo,
                EstadoEtapa.COMPLETA,
                "Devuelto sin reparar",
            )
        if datos.flujo("REGISTRAR_DEVOLUCION"):
            return _etapa(
                "ENTREGA",
                titulo,
                EstadoEtapa.EN_CURSO,
                "Devolver el equipo",
            )
        return _etapa("ENTREGA", titulo, EstadoEtapa.NO_APLICA, "Cancelada")
    if orden.esta_cerrada:
        return _etapa(
            "ENTREGA",
            titulo,
            EstadoEtapa.COMPLETA,
            (
                "Entregado"
                if orden.estado_workflow is EstadoWorkflow.ENTREGADA
                else "Devuelto a Gestión RT"
            ),
        )
    if lista_para_cierre(orden):
        return _etapa("ENTREGA", titulo, EstadoEtapa.EN_CURSO)
    return _etapa("ENTREGA", titulo, EstadoEtapa.PENDIENTE)
