"""Acciones humanas disponibles, derivadas del estado real de la Orden.

Dos preguntas que la UI necesita y que no le corresponde responder a
ella, porque dependen del proceso funcional y no de la pantalla: que
accion humana corresponde ahora, y a que rol. Nada de esto autoriza
nada: la autorizacion y las precondiciones las siguen validando los
services cuando el comando llega. Esto es solo lo que la pantalla puede
ofrecer.

Las acciones se derivan de:

    estado_workflow, origen/politica, situacion tecnica de los
    Detalles, toma activa, ejecucion activa, condicion comercial

NUNCA de a que Scenario "pertenece" la Orden: no hay ningun
``if origen == ...: acciones_de_hp1()`` ni equivalente. La politica
(``domain.politicas.politica_de``) es lo unico que distingue el
comportamiento por Origen -CLIENTE_EXTERNO (HP-REP-001) y RT_INTERNO
(HP-REP-002) comparten esta misma funcion-, nunca un ``if`` sobre el
Origen o el Scenario.
"""

from dataclasses import dataclass
from decimal import Decimal

from app.domain.models import (
    ClaseAjuste,
    CondicionReparacionDetail,
    EstadoControl,
    EstadoCustodia,
    EstadoReparacionDetail,
    EstadoWorkflow,
    ModeloGarantia,
    OrdenReparacion,
    OrigenOrden,
    RolUsuario,
    TipoDocumento,
    Usuario,
)
from app.domain.politicas import CondicionComercial, politica_de
from app.services import (
    ROLES_AJUSTE_GARANTIA,
    ROLES_CAMBIO_PRIORIDAD,
    ROLES_CANCELACION,
    ROLES_CHECKIN,
    ROLES_COMPROBANTE_AUTORIZACION,
    ROLES_CORTESIA,
    ROLES_DESCUENTO,
    ROLES_LIBERACION_AJENA,
    ROLES_OVERRIDE_RECURSOS,
    ROLES_RECEPCION_EQUIPO,
    bloqueo_de_entrega,
    cambios_sin_reflejar_en_orden_de_recepcion,
    checkin_exigible_para_entrega,
    checkin_registrable,
    comprobante_autorizacion_emitible,
    custodia_por_definir,
    datos_ingreso_corregibles,
    descuento_editable,
    devolucion_pendiente,
    ejecucion_activa,
    es_ingreso_inicial,
    es_trabajable,
    estado_custodia,
    evidencias_de_equipo,
    faltantes_para_ingreso,
    faltantes_para_recepcion,
    fue_priorizada,
    garantia_ajustable,
    garantia_orden,
    imei_real_registrable,
    motivo_bloqueo_ejecucion,
    orden_de_recepcion_reemitible,
    pendiente_de_autorizacion,
    permisos,
    recepcion_con_el_comprobante,
    requiere_autorizacion_cliente,
    requiere_definicion,
    revision_vigente,
    toma_activa,
    ultimo_documento,
)
from app.services.cancelaciones import (
    admite_devolucion_sin_reparar,
    desistimiento_pendiente,
    impedimentos_cancelacion,
    sin_trabajos_vigentes,
)
from app.services.documentos import (
    garantia_en_orden_de_recepcion_desactualizada,
)
from app.services.evaluacion_tecnica import requiere_evaluacion
from app.services.ordenes import ROLES_ENTREGA, ROLES_PRIORIZACION
from app.services.pagos import (
    ROLES_ANULACION_PAGO,
    ROLES_DEVOLUCION_DINERO,
    ROLES_PAGO,
    admite_pago,
    anulable,
    condicion_entrega_cumplida,
    credito_pendiente,
)
from app.services.precio_trabajo import (
    detalles_con_precio_modificable,
    detalles_con_precio_pendiente,
    roles_para_precio_de_otros,
    roles_para_tomar_precio_de_catalogo,
)
from app.services.reclasificacion import (
    impedimento_reclasificacion,
    reclasificacion_habilitada,
)
from app.services.reparaciones import (
    definicion_finalizada,
    motivo_sin_trabajo_recepcion,
    roles_para_definir_en_requerimiento,
    roles_para_finalizar_definicion,
)
from app.services.revisiones import (
    finalizada_sin_reparacion,
    lista_para_cierre,
    revision_tecnica_realizada,
)

from . import documentos as documentos_app
from .autorizacion_cliente import (
    decision_registrable,
    desistimiento_total_ofrecible,
    detalles_desistibles,
)
from .progreso import nodos_alcanzados

# Codigos de accion que la API expone. Cada uno es exactamente un
# endpoint de comando.
ACCION_AGREGAR_DETALLE = "AGREGAR_DETALLE"
ACCION_FINALIZAR_DEFINICION = "FINALIZAR_DEFINICION"
ACCION_ENCOLAR = "ENCOLAR"
ACCION_TOMAR = "TOMAR"
ACCION_INICIAR_DETALLE = "INICIAR_DETALLE"
ACCION_EVALUAR_DETALLE = "EVALUAR_DETALLE"
ACCION_AGREGAR_TRABAJO_ADICIONAL = "AGREGAR_TRABAJO_ADICIONAL"
# VAL-07 (DEC-AJ-19): Recepcion agrega un trabajo a una Orden ya creada.
ACCION_AGREGAR_TRABAJO_RECEPCION = "AGREGAR_TRABAJO_RECEPCION"
ACCION_COMPLETAR_EJECUCION = "COMPLETAR_EJECUCION"
ACCION_INTERRUMPIR_EJECUCION = "INTERRUMPIR_EJECUCION"
ACCION_APROBAR_CONTROL = "APROBAR_CONTROL"
ACCION_LIBERAR_ORDEN = "LIBERAR_ORDEN"
ACCION_NOTIFICAR = "NOTIFICAR"
ACCION_REGISTRAR_PAGO = "REGISTRAR_PAGO"
ACCION_ENTREGAR = "ENTREGAR"
ACCION_INFORMAR_RT = "INFORMAR_RT"
ACCION_DEVOLVER_RT = "DEVOLVER_RT"
ACCION_INICIAR_GARANTIA_RMA = "INICIAR_GARANTIA_RMA"
ACCION_ENVIAR_A_REVISION = "ENVIAR_A_REVISION"
ACCION_REALIZAR_REVISION = "REALIZAR_REVISION"
ACCION_AGREGAR_DETALLE_DESDE_REVISION = "AGREGAR_DETALLE_DESDE_REVISION"
ACCION_FINALIZAR_SIN_REPARACION = "FINALIZAR_SIN_REPARACION"
ACCION_ESPERAR_RECURSOS = "ESPERAR_RECURSOS"
ACCION_REVALIDAR_RECURSOS = "REVALIDAR_RECURSOS"
ACCION_OVERRIDE_RECURSOS = "OVERRIDE_RECURSOS"
ACCION_REQUIERE_REDEFINICION = "REQUIERE_REDEFINICION"
ACCION_REVISAR_DETALLE = "REVISAR_DETALLE"
ACCION_REDEFINIR_DETALLE = "REDEFINIR_DETALLE"
ACCION_RECHAZAR_CONTROL = "RECHAZAR_CONTROL"
ACCION_REGISTRAR_DEVOLUCION = "REGISTRAR_DEVOLUCION"
ACCION_CANCELAR_DETALLE = "CANCELAR_DETALLE"
ACCION_CANCELAR_ORDEN = "CANCELAR_ORDEN"
ACCION_REGISTRAR_DECISION_CLIENTE = "REGISTRAR_DECISION_CLIENTE"
ACCION_DESISTIR_DETALLE = "DESISTIR_DETALLE"
ACCION_DESISTIR_TODO = "DESISTIR_TODO"
ACCION_ANULAR_PAGO = "ANULAR_PAGO"
ACCION_DEVOLVER_DINERO = "REGISTRAR_DEVOLUCION_DINERO"
ACCION_REGISTRAR_DATOS_RECEPCION = "REGISTRAR_DATOS_RECEPCION"
ACCION_CONFIRMAR_RECEPCION = "CONFIRMAR_RECEPCION"
ACCION_EQUIPO_NO_RECIBIDO = "REGISTRAR_EQUIPO_NO_RECIBIDO"
ACCION_AGREGAR_OBSERVACION_RECEPCION = "AGREGAR_OBSERVACION_RECEPCION"
# DEC-AJ-06 (BF-05): el IMEI real de un equipo que ingreso sin el.
ACCION_REGISTRAR_IMEI_REAL = "REGISTRAR_IMEI_REAL"
ACCION_EDITAR_DATOS_EQUIPO = "EDITAR_DATOS_EQUIPO"
# REQ017 (F1): falla, estado fisico y observaciones, confirmada la recepcion.
ACCION_CORREGIR_DATOS_INGRESO = "CORREGIR_DATOS_INGRESO"
# REQ024 (DEC-AJ-100): «Es una garantia», informativo.
ACCION_MARCAR_INDICADOR_GARANTIA = "MARCAR_INDICADOR_GARANTIA"
# REQ025 (DEC-AJ-101): Garantia RMA -> Cliente Externo.
ACCION_RECLASIFICAR_ORDEN = "RECLASIFICAR_ORDEN"
ACCION_EMITIR_COMPROBANTE_RECEPCION = "EMITIR_COMPROBANTE_RECEPCION"
ACCION_EMITIR_COMPROBANTE_AUTORIZACION = "EMITIR_COMPROBANTE_AUTORIZACION"
# MVP v2 (iteracion 1 del UAT).
ACCION_GENERAR_COMPROBANTE_INGRESO = "GENERAR_COMPROBANTE_INGRESO"
ACCION_APLICAR_DESCUENTO = "APLICAR_DESCUENTO"
ACCION_OTORGAR_CORTESIA = "OTORGAR_CORTESIA"
ACCION_CAMBIAR_PRIORIDAD = "CAMBIAR_PRIORIDAD"
ACCION_LIBERAR_ORDEN_AJENA = "LIBERAR_ORDEN_AJENA"
ACCION_AJUSTAR_GARANTIA = "AJUSTAR_GARANTIA"
# DEC-AJ-93 (D-G7): la garantia de una Orden POR_ORDEN.
ACCION_AJUSTAR_GARANTIA_ORDEN = "AJUSTAR_GARANTIA_ORDEN"
# UAT-009: verificacion de funciones basicas antes de entregar.
ACCION_REGISTRAR_CHECKIN = "REGISTRAR_CHECKIN"
# DEC-AJ-12: definir el precio pendiente de un trabajo.
ACCION_DEFINIR_PRECIO = "DEFINIR_PRECIO"
ACCION_MODIFICAR_PRECIO = "MODIFICAR_PRECIO"

# Terminales de un Detalle: lo realizado y lo cancelado (BR-REP-012).
_TERMINALES = (
    EstadoReparacionDetail.COMPLETO,
    EstadoReparacionDetail.CANCELADO,
)

# EXC-REP-004: circuito de revision posterior (125 espera, 126 revision).
_NODOS_REVISION_POSTERIOR = ("PROC-REP-125", "PROC-REP-126")

# V1.4: la Orden espera la decision del cliente (ningun Detalle trabajable).
_NODO_ESPERA_AUTORIZACION = "PROC-REP-129"

CERO = Decimal("0")


@dataclass(frozen=True)
class AccionDisponible:
    """Un paso que la Orden admite ahora mismo, humano o de sistema.

    ``roles`` lista TODOS los actores autorizados: un nodo puede
    declarar ``actores_alternativos`` en PROC-REP V1.3 (por ejemplo
    PROC-REP-150 y PROC-REP-270), y entonces son varios sin jerarquia.
    ``roles: ()`` con ``requiere_actor: True`` (default) significa que el
    negocio TODAVIA no definio el rol (por ejemplo Registrar Pago antes
    de BR-REP-017): sigue siendo una accion humana, solo que cualquier
    usuario activo puede ejecutarla.

    ``requiere_actor`` es una dimension distinta: ``False`` marca un
    ``PROC-REP-*`` declarado ``actor: ACT-SYSTEM`` en el Business Process
    (por ejemplo PROC-REP-290). Ahi NO hay ningun actor humano que
    autorizar -ni "cualquiera", ni "todavia sin definir"-: no
    corresponde exigir ``usuario_id`` en el comando. El MVP igual lo
    expone como paso demostrable en la UI para poder disparar el nodo.

    ``usuario_id`` restringe la accion a UNA persona dentro del rol: el
    titular de la toma activa para las acciones tecnicas sobre ella
    (E2). ``None`` significa que cualquier usuario con el rol puede.
    ``usuario_excluido_id`` es lo opuesto: cualquiera con el rol SALVO
    esa persona (liberar una Orden de otro tecnico: el titular libera la
    suya con su propia accion).
    ``pago_id``: el Pago sobre el que actua un movimiento financiero.
    ``bloqueo``: la accion corresponde pero hoy no puede ejecutarse (por
    ejemplo, iniciar un Detalle sin la custodia del equipo confirmada); el
    backend la rechaza igual.
    """

    codigo: str
    etiqueta: str
    roles: tuple[RolUsuario, ...] = ()
    detalle_id: str | None = None
    ejecucion_id: str | None = None
    requiere_actor: bool = True
    usuario_id: str | None = None
    pago_id: str | None = None
    bloqueo: str | None = None
    usuario_excluido_id: str | None = None


def puede_ejecutar(accion: AccionDisponible, usuario: Usuario) -> bool:
    """Si la accion le corresponde a ese usuario: activo, rol y titular.

    Lo mismo que exigen los services (``validar_actor``,
    ``validar_alguno_de``, ``validar_titular_de_la_toma``) y que lee la
    pantalla para ofrecer un formulario (``puedeEjecutar`` del frontend).
    No autoriza nada: el service valida igual al recibir el comando. Un
    paso de sistema no tiene actor: lo dispara cualquiera.
    """
    if not accion.requiere_actor:
        return True
    if not usuario.activo:
        return False
    if accion.roles and not usuario.tiene_alguno(accion.roles):
        return False
    if accion.usuario_excluido_id == usuario.id:
        return False
    return accion.usuario_id is None or accion.usuario_id == usuario.id


def detalle_trabajable(orden: OrdenReparacion) -> str | None:
    """Primer Detalle trabajable, que es el que se puede iniciar.

    Consistente con ``services.resolucion._es_trabajable``: un Detalle
    DEFINIDO pero bloqueado (``REQUIERE_DEFINICION`` o
    ``BLOQUEADO_POR_RECURSOS``) o pendiente de autorizacion del cliente
    no es trabajable (``services.es_trabajable``).

    Se conserva para compatibilidad (``application.happy_path`` y los
    tests que ya la importan). ``acciones_disponibles`` usa la version
    plural, ``detalles_trabajables``: con Multi-Detalle puede haber mas
    de uno, y no le corresponde a este modulo elegir cual por el
    tecnico (PROC-REP-181).
    """
    trabajables = detalles_trabajables(orden)
    return trabajables[0] if trabajables else None


def detalles_trabajables(orden: OrdenReparacion) -> list[str]:
    """Todos los Detalles trabajables, en orden de aparicion.

    Con Multi-Detalle puede haber mas de un Detalle trabajable a la vez:
    la eleccion de cual iniciar ahora es del tecnico (PROC-REP-181), no
    algo que esta funcion deba decidir.
    """
    return [
        detalle.id
        for detalle in orden.reparaciones_detail
        if es_trabajable(orden, detalle)
    ]


def _detalles_en_espera_de_control(orden: OrdenReparacion) -> list[str]:
    """Detalles realizados con control PENDIENTE, controlables ahora.

    PROC-REP-220 solo se alcanza cuando la Orden ENTERA es terminal
    (todos sus Detalles COMPLETO o CANCELADO, al menos uno COMPLETO, igual
    que exige ``services.reparaciones.aprobar_control_tecnico``): mientras
    quede algun Detalle DEFINIDO o EN_PROGRESO no se ofrece ninguna accion
    de control, ni siquiera para un Detalle que ya este COMPLETO. Una vez
    ahi, el control SI es granular por Detalle (PROC-REP-220): cada uno
    se aprueba o se rechaza de forma independiente. Los CANCELADO no se
    controlan, y un Detalle ya aprobado no se vuelve a ofrecer (E14).
    """
    if ejecucion_activa(orden) is not None:
        return []
    if any(
        detalle.estado not in _TERMINALES
        for detalle in orden.reparaciones_detail
    ):
        return []
    return [
        detalle.id
        for detalle in orden.reparaciones_detail
        if detalle.estado is EstadoReparacionDetail.COMPLETO
        and detalle.control_estado is EstadoControl.PENDIENTE
    ]


def _overrides_de_recursos(
    orden: OrdenReparacion,
) -> list[AccionDisponible]:
    """EXC-REP-002 / BR-REP-003: override, capacidad transversal por Detalle.

    Una accion para cualquier usuario (``ROLES_OVERRIDE_RECURSOS``) por
    cada Detalle PENDIENTE (DEFINIDO) bloqueado por recursos, este la Orden
    detenida en PROC-REP-100/120 o con factibilidad parcial (habilitada, en
    cola, tomada o en reparacion). Nunca para uno pendiente de
    autorizacion del cliente.
    """
    return [
        AccionDisponible(
            codigo=ACCION_OVERRIDE_RECURSOS,
            etiqueta="Forzar el Detalle bloqueado (override)",
            roles=ROLES_OVERRIDE_RECURSOS,
            detalle_id=detalle.id,
        )
        for detalle in orden.reparaciones_detail
        if detalle.estado is EstadoReparacionDetail.DEFINIDO
        and detalle.condicion
        is CondicionReparacionDetail.BLOQUEADO_POR_RECURSOS
        and not pendiente_de_autorizacion(orden, detalle)
    ]


def acciones_disponibles(orden: OrdenReparacion) -> list[AccionDisponible]:
    """Acciones humanas que corresponden al estado actual de la Orden.

    Una Orden ENTREGADA solo admite INICIAR_GARANTIA_RMA (una unica
    accion a nivel Orden, si tiene Cliente y Detalles que puedan originar
    la garantia): su proceso termino. Lo mismo
    vale para RT_INTERNO al llegar a EVT-REP-999: ese origen no pasa por
    ENTREGADA (el estado terminal sigue pendiente de definicion, ver
    ``devolver_equipo_rt``), asi que el fin de proceso se detecta por
    ``current_process`` para no dejar acciones abiertas.
    """
    if (
        orden.estado_workflow is EstadoWorkflow.ENTREGADA
        and orden.cliente is not None
    ):
        # HP-REP-003: el proceso de ESTA Orden termino, pero Recepcion
        # puede iniciar UNA garantia RMA eligiendo 1..N de sus Detalles
        # (la seleccion es del formulario, no una accion por Detalle). La
        # garantia siempre entra en revision tecnica (BR-REP-019).
        if not orden.reparaciones_detail:
            return []
        return [
            AccionDisponible(
                codigo=ACCION_INICIAR_GARANTIA_RMA,
                etiqueta="Iniciar garantia RMA",
                roles=permisos.GARANTIA_RMA_CREAR,
            )
        ]

    if (
        orden.estado_workflow is EstadoWorkflow.ENTREGADA
        or orden.current_process == "EVT-REP-999"
    ):
        return []

    # Orden anulada (CANCELADA) y abierta (REQ001): lo unico que puede quedar
    # del flujo es devolver el equipo (PROC-REP-270). Sin cobro, control ni
    # entrega comercial; un anticipo a devolver es de ``acciones_financieras``.
    if orden.estado_workflow is EstadoWorkflow.CANCELADA:
        if not devolucion_pendiente(orden):
            return []
        return [_accion_devolucion()]

    # DC31: sin trabajos vigentes (todos los Detalles CANCELADO) no hay flujo
    # tecnico ni comercial: solo devolver el equipo, si esta en el local. La
    # custodia y el dinero van en sus propios grupos; cancelar la Orden, en
    # ``acciones_de_cancelacion``.
    if sin_trabajos_vigentes(orden):
        return (
            [_accion_devolucion()]
            if admite_devolucion_sin_reparar(orden)
            else []
        )

    politica = politica_de(orden.origen)

    acciones: list[AccionDisponible] = []
    estado = orden.estado_workflow
    alcanzados = nodos_alcanzados(orden)

    # EXC-REP-001: en PROC-REP-100/120 el circuito de recursos tiene
    # prioridad sobre el hito de workflow (REQUERIMIENTO / EN_REVISION
    # siguen siendo el ultimo hito, pero ya no corresponde definir ni
    # encolar). Son acciones de sistema (sin actor humano). Las
    # capacidades transversales (pago) siguen valiendo mas abajo.
    en_recursos = orden.current_process in (
        "PROC-REP-100",
        "PROC-REP-120",
    )
    overrides = _overrides_de_recursos(orden)
    if en_recursos:
        estado = None
        acciones.append(
            AccionDisponible(
                codigo=(
                    ACCION_ESPERAR_RECURSOS
                    if orden.current_process == "PROC-REP-100"
                    else ACCION_REVALIDAR_RECURSOS
                ),
                etiqueta=(
                    "Esperar recursos (no forzar el Detalle bloqueado)"
                    if orden.current_process == "PROC-REP-100"
                    else "Revalidar la disponibilidad de recursos"
                ),
                roles=(),
                requiere_actor=False,
            )
        )
        # En PROC-REP-100 el override convive con "esperar" (las dos ramas
        # de PROC-REP-110); en 120 autoriza el Detalle hasta revalidar.
        acciones.extend(overrides)

    # EXC-REP-004: en PROC-REP-125/126 cada Detalle pendiente se revisa
    # (Tecnico, PROC-REP-126) y, ya revisado en su ciclo actual, se
    # redefine (Tecnico, PROC-REP-127: V1.4, DC06). Como en 100/120, el hito de
    # workflow (EN_REPARACION) no ofrece nada propio.
    if orden.current_process in _NODOS_REVISION_POSTERIOR:
        estado = None
        for detalle in orden.reparaciones_detail:
            if not requiere_definicion(detalle):
                continue
            if revision_vigente(orden, detalle.id):
                acciones.append(
                    AccionDisponible(
                        codigo=ACCION_REDEFINIR_DETALLE,
                        etiqueta="Redefinir la reparacion del Detalle",
                        roles=permisos.DETALLE_DEFINIR_TECNICO,
                        detalle_id=detalle.id,
                    )
                )
            else:
                acciones.append(
                    AccionDisponible(
                        codigo=ACCION_REVISAR_DETALLE,
                        etiqueta="Realizar la revision tecnica del Detalle",
                        roles=permisos.DETALLE_DEFINIR_TECNICO,
                        detalle_id=detalle.id,
                    )
                )

    # V1.4: en PROC-REP-129 la Orden espera la decision del cliente; la
    # registra Recepcion por ``acciones_de_autorizacion``. El hito de
    # workflow no ofrece nada propio, igual que en 125.
    if orden.current_process == _NODO_ESPERA_AUTORIZACION:
        estado = None

    # Definicion de Detalles: agregar y finalizar son acciones distintas.
    # La definicion se cierra al validar la factibilidad (PROC-REP-080).
    definicion_abierta = not definicion_finalizada(orden)

    if estado is EstadoWorkflow.REQUERIMIENTO and definicion_abierta:
        acciones.append(
            AccionDisponible(
                codigo=ACCION_AGREGAR_DETALLE,
                etiqueta="Agregar un Detalle de reparacion",
                # REQ012: en Equipos RT tambien el tecnico.
                roles=roles_para_definir_en_requerimiento(orden),
            )
        )
        # PROC-REP-045 tiene dos ramas: Detalles conocidos o revision. Con
        # al menos un Detalle cargado la revision ya no corresponde y se
        # puede cerrar la carga. En el ingreso inicial de CLIENTE_EXTERNO
        # (MVP v2) cerrarla es generar el comprobante de ingreso, que
        # confirma, finaliza y autoriza en un solo paso.
        if not orden.reparaciones_detail:
            # DEC-AJ-05: en el ingreso de CLIENTE_EXTERNO el comprobante de
            # recepcion confirma la custodia en el mismo acto: pide lo mismo
            # que recibir el equipo (estado fisico y verificacion).
            faltan = (
                faltantes_para_recepcion(orden)
                if recepcion_con_el_comprobante(orden)
                else []
            )
            acciones.append(
                AccionDisponible(
                    codigo=ACCION_ENVIAR_A_REVISION,
                    # VAL-20 (DEC-AJ-29): solo esta accion deriva al Taller.
                    etiqueta="Solicitar revision tecnica",
                    roles=permisos.ENVIAR_A_REVISION,
                    bloqueo=(
                        "Para generar el comprobante de recepcion falta "
                        + "; ".join(faltan)
                        if faltan
                        else None
                    ),
                )
            )
        elif es_ingreso_inicial(orden):
            faltan = faltantes_para_ingreso(orden)
            acciones.append(
                AccionDisponible(
                    codigo=ACCION_GENERAR_COMPROBANTE_INGRESO,
                    # VAL-17 (DEC-AJ-26): en el ingreso inicial, finalizar
                    # la definicion es generar el comprobante de ingreso.
                    etiqueta="Finalizar la definicion",
                    roles=permisos.DETALLE_DEFINIR_RECEPCION,
                    bloqueo=(
                        "Para generarlo falta " + "; ".join(faltan)
                        if faltan
                        else None
                    ),
                )
            )
        else:
            acciones.append(
                AccionDisponible(
                    codigo=ACCION_FINALIZAR_DEFINICION,
                    etiqueta="Finalizar la definicion",
                    roles=roles_para_definir_en_requerimiento(orden),
                )
            )

    if (
        estado is EstadoWorkflow.EN_REVISION
        and definicion_abierta
        and not finalizada_sin_reparacion(orden)
    ):
        if not revision_tecnica_realizada(orden):
            acciones.append(
                AccionDisponible(
                    codigo=ACCION_REALIZAR_REVISION,
                    etiqueta="Realizar la revision tecnica",
                    roles=permisos.REVISION_TECNICA,
                )
            )
            # VAL-16 (DEC-AJ-24): en Cliente Externo, con trabajos cargados
            # por Recepcion, Recepcion cierra la carga sin esperar al tecnico
            # (la evaluacion tecnica sigue antes de ejecutar).
            if orden.reparaciones_detail and requiere_autorizacion_cliente(
                orden
            ):
                acciones.append(
                    AccionDisponible(
                        codigo=ACCION_FINALIZAR_DEFINICION,
                        etiqueta="Finalizar la definicion",
                        roles=permisos.DETALLE_DEFINIR_RECEPCION,
                    )
                )
        else:
            acciones.append(
                AccionDisponible(
                    codigo=ACCION_AGREGAR_DETALLE_DESDE_REVISION,
                    etiqueta="Agregar un Detalle luego de la revision",
                    roles=permisos.DETALLE_DEFINIR_TECNICO,
                )
            )
            # PROC-REP-068: sin Detalles todavia se puede concluir
            # SIN_REPARACION (069); con al menos uno, solo finalizar.
            acciones.append(
                AccionDisponible(
                    codigo=(
                        ACCION_FINALIZAR_DEFINICION
                        if orden.reparaciones_detail
                        else ACCION_FINALIZAR_SIN_REPARACION
                    ),
                    etiqueta=(
                        "Finalizar la definicion"
                        if orden.reparaciones_detail
                        else "Finalizar sin reparacion"
                    ),
                    # 075 (definir y cerrar la carga) es del Tecnico y,
                    # VAL-16, tambien de Recepcion en Cliente Externo; 069
                    # (finalizar sin reparacion) sigue en Recepcion.
                    roles=(
                        roles_para_finalizar_definicion(orden)
                        if orden.reparaciones_detail
                        else permisos.ENVIAR_A_REVISION
                    ),
                )
            )

    if estado is EstadoWorkflow.HABILITADA:
        acciones.append(
            AccionDisponible(
                codigo=ACCION_ENCOLAR,
                etiqueta="Priorizar e ingresar a la cola",
                roles=ROLES_PRIORIZACION,
            )
        )

    # Con solo Detalles pendientes de autorizacion (por ejemplo, un JSON
    # anterior) no hay nada que tomar: PROC-REP-172 lo rechazaria.
    if (
        estado is EstadoWorkflow.EN_COLA
        and toma_activa(orden) is None
        and detalles_trabajables(orden)
    ):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_TOMAR,
                etiqueta="Tomar la Orden",
                roles=permisos.ORDEN_TOMAR,
            )
        )

    en_curso = ejecucion_activa(orden)
    toma = toma_activa(orden)
    # E2: las acciones tecnicas sobre la toma son solo de su titular.
    titular = toma.usuario_id if toma is not None else None

    if toma is not None and en_curso is None:
        bloqueo = motivo_bloqueo_ejecucion(orden)
        for trabajable in detalles_trabajables(orden):
            # BR-REP-035 (PROC-REP-182): un Detalle de Recepcion sin
            # evaluacion vigente se evalua antes de poder iniciarse.
            evaluar = requiere_evaluacion(
                next(
                    d for d in orden.reparaciones_detail if d.id == trabajable
                )
            )
            acciones.append(
                AccionDisponible(
                    codigo=(
                        ACCION_EVALUAR_DETALLE
                        if evaluar
                        else ACCION_INICIAR_DETALLE
                    ),
                    etiqueta=(
                        "Evaluar tecnicamente el Detalle"
                        if evaluar
                        else "Iniciar el Detalle"
                    ),
                    roles=(
                        permisos.EVALUACION_TECNICA
                        if evaluar
                        else permisos.EJECUCION
                    ),
                    detalle_id=trabajable,
                    usuario_id=titular,
                    bloqueo=None if evaluar else bloqueo,
                )
            )
        acciones.append(
            AccionDisponible(
                codigo=ACCION_LIBERAR_ORDEN,
                etiqueta="Liberar la Orden (PROC-REP-212/213)",
                roles=permisos.ORDEN_TOMAR,
                usuario_id=titular,
            )
        )

    if estado is EstadoWorkflow.EN_REPARACION and en_curso is not None:
        # DC07 / VAR-REP-042: con el desistimiento solicitado sobre ese
        # Detalle el tecnico solo puede interrumpir (y decir en que estado
        # quedo el trabajo); completar o redefinir se rechazarian.
        desiste = desistimiento_pendiente(
            next(
                d
                for d in orden.reparaciones_detail
                if d.id == en_curso.reparacion_detail_id
            )
        )
        if not desiste:
            acciones.append(
                AccionDisponible(
                    codigo=ACCION_COMPLETAR_EJECUCION,
                    etiqueta="Registrar la ejecucion realizada",
                    roles=permisos.EJECUCION,
                    detalle_id=en_curso.reparacion_detail_id,
                    ejecucion_id=en_curso.id,
                    usuario_id=titular,
                )
            )
        # VAR-REP-003: la otra salida de PROC-REP-200. Continuar luego es
        # iniciar una Ejecucion nueva, no una accion propia.
        acciones.append(
            AccionDisponible(
                codigo=ACCION_INTERRUMPIR_EJECUCION,
                etiqueta=(
                    "Interrumpir: el cliente desistio de este trabajo"
                    if desiste
                    else "Interrumpir la ejecucion"
                ),
                roles=permisos.EJECUCION,
                detalle_id=en_curso.reparacion_detail_id,
                ejecucion_id=en_curso.id,
                usuario_id=titular,
            )
        )
        # EXC-REP-004: tercer resultado de PROC-REP-200. Igual que los
        # otros dos, solo lo acepta el tecnico propietario (service).
        if not desiste:
            acciones.append(
                AccionDisponible(
                    codigo=ACCION_REQUIERE_REDEFINICION,
                    etiqueta="El Detalle requiere redefinicion",
                    roles=permisos.EJECUCION,
                    detalle_id=en_curso.reparacion_detail_id,
                    ejecucion_id=en_curso.id,
                    usuario_id=titular,
                )
            )

    # Factibilidad parcial: el override se ofrece igual, despues de las
    # acciones propias del taller, sin exigir que toda la Orden este
    # bloqueada ni reiniciar nada (BR-REP-003).
    if not en_recursos:
        acciones.extend(overrides)

    # REPARACION_LISTA (240) o SIN_REPARACION (069): ambos siguen al
    # cierre por Origen (PROC-REP-250).
    lista = lista_para_cierre(orden)
    if not lista:
        for pendiente in _detalles_en_espera_de_control(orden):
            acciones.append(
                AccionDisponible(
                    codigo=ACCION_APROBAR_CONTROL,
                    etiqueta="Aprobar el control tecnico",
                    roles=permisos.CONTROL_TECNICO,
                    detalle_id=pendiente,
                )
            )
            # PROC-REP-230 "No" -> 235: la otra salida del mismo control.
            acciones.append(
                AccionDisponible(
                    codigo=ACCION_RECHAZAR_CONTROL,
                    etiqueta="Rechazar el control (retrabajo)",
                    roles=permisos.CONTROL_TECNICO,
                    detalle_id=pendiente,
                )
            )

    notificada = "PROC-REP-260" in alcanzados

    # DEC-AJ-03: el aviso es opcional y se puede registrar hasta entregar.
    if politica.requiere_notificacion and lista and not notificada:
        acciones.append(
            AccionDisponible(
                codigo=ACCION_NOTIFICAR,
                etiqueta="Notificar al cliente",
                roles=permisos.CLIENTE_NOTIFICAR,
            )
        )

    es_cobrable = politica.condicion_comercial == CondicionComercial.COBRABLE
    if orden.reparaciones_detail and es_cobrable and orden.saldo > CERO:
        acciones.append(
            AccionDisponible(
                codigo=ACCION_REGISTRAR_PAGO,
                etiqueta="Registrar un pago",
                roles=ROLES_PAGO,
            )
        )

    # UAT-009: con la reparacion lista y trabajos con garantia, el check-in
    # es parte del cierre (la entrega lo exige). Antes, VAL-30 lo ofrece
    # junto al Equipo (``acciones_de_custodia``), no como tarea del proceso.
    if checkin_exigible_para_entrega(orden):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_REGISTRAR_CHECKIN,
                etiqueta="Registrar Check-in",
                roles=ROLES_CHECKIN,
            )
        )

    # DEC-AJ-03: avisar al cliente es opcional; la entrega no lo exige. Si
    # siguen siendo condicion la cuenta saldada y, en el comando, la
    # custodia confirmada y el check-in cuando corresponde.
    entrega_habilitada = lista and condicion_entrega_cumplida(orden)
    if politica.requiere_entrega_cliente and entrega_habilitada:
        acciones.append(
            AccionDisponible(
                codigo=ACCION_ENTREGAR,
                etiqueta="Entregar el equipo",
                roles=ROLES_ENTREGA,
                # DEC-AJ-04: el check-in faltante se registra en el mismo
                # formulario de entrega; lo que bloquea es la custodia sin
                # confirmar, y lo informa el backend.
                bloqueo=bloqueo_de_entrega(orden),
            )
        )

    informado_rt = "PROC-REP-290" in alcanzados

    if politica.requiere_informar_rt and lista and not informado_rt:
        acciones.append(
            AccionDisponible(
                codigo=ACCION_INFORMAR_RT,
                etiqueta="Informar el resultado a Gestion RT",
                # PROC-REP-290 es actor: ACT-SYSTEM (no hay actor humano
                # que autorizar), distinto de "rol todavia sin definir".
                roles=(),
                requiere_actor=False,
            )
        )

    if politica.requiere_informar_rt and informado_rt:
        acciones.append(
            AccionDisponible(
                codigo=ACCION_DEVOLVER_RT,
                etiqueta="Devolver el equipo a Gestion RT",
                roles=ROLES_ENTREGA,
            )
        )

    # DC31: una Orden sin Detalles con el equipo en el local puede
    # devolverlo para despues cancelarse (situacion especial).
    if admite_devolucion_sin_reparar(orden):
        acciones.append(_accion_devolucion())
    return acciones


def _accion_devolucion() -> AccionDisponible:
    return AccionDisponible(
        codigo=ACCION_REGISTRAR_DEVOLUCION,
        etiqueta="Registrar la devolucion del equipo",
        roles=ROLES_ENTREGA,
    )


def acciones_de_cancelacion(orden: OrdenReparacion) -> list[AccionDisponible]:
    """Cancelaciones que la Orden admite ahora (PROC-REP-300/305/306).

    Van aparte de ``acciones_disponibles``: son capacidades excepcionales,
    posibles en casi cualquier momento del proceso, y la UI las presenta
    separadas -con confirmacion- de la accion que corresponde al flujo.
    Igual que el resto, no autorizan nada: los services validan rol y
    estado cuando el comando llega.

    - Cancelar un Detalle: cada Detalle PENDIENTE (DEFINIDO); nunca uno
      COMPLETO, CANCELADO o en ejecucion. No cancela la Orden (DC31).
    - Anular la Orden (DC31, REQ001): con trabajo en ejecucion o terminado
      se ofrece con ``bloqueo`` y el motivo.

    Ninguna sobre una Orden cerrada o CANCELADA.
    """
    if orden.esta_cerrada or orden.estado_workflow is EstadoWorkflow.CANCELADA:
        return []
    if lista_para_cierre(orden):
        # REQ001: se dice por que no se puede, en vez de no ofrecerla.
        return [
            _accion_anular(
                ["la Orden ya tiene un resultado: sigue el cobro y la entrega"]
            )
        ]

    pendientes = [
        detalle.id
        for detalle in orden.reparaciones_detail
        if detalle.estado is EstadoReparacionDetail.DEFINIDO
    ]
    acciones = [
        AccionDisponible(
            codigo=ACCION_CANCELAR_DETALLE,
            etiqueta="Cancelar el Detalle",
            roles=ROLES_CANCELACION,
            detalle_id=detalle_id,
        )
        for detalle_id in pendientes
    ]
    acciones.append(_accion_anular(impedimentos_cancelacion(orden)))
    return acciones


def _accion_anular(motivos: list[str]) -> AccionDisponible:
    return AccionDisponible(
        codigo=ACCION_CANCELAR_ORDEN,
        etiqueta="Anular la Orden",
        roles=ROLES_CANCELACION,
        bloqueo=(
            "No se puede anular todavia: " + "; ".join(motivos) + "."
            if motivos
            else None
        ),
    )


def acciones_de_autorizacion(
    orden: OrdenReparacion,
) -> list[AccionDisponible]:
    """Decisiones comerciales del cliente que la Orden admite ahora.

    Aparte de ``acciones_disponibles``, como las cancelaciones: es un
    carril independiente de Recepcion (EVT-REP-003, BR-REP-037) que no
    detiene al tecnico ni depende del hito de workflow.

    - Registrar la decision (PROC-REP-046/047): una sola accion; que
      Detalles decidir lo elige el formulario.
    - Desistir de un Detalle ya autorizado y todavia cancelable.
    - Desistir de todos los trabajos cancelables, si queda trabajo ya
      autorizado sin terminar (aunque algo lo impida: la UI lo informa).
    - Generar el comprobante de autorizacion: hay trabajos autorizados que
      el ultimo comprobante no refleja (ninguno todavia, u otro trabajo
      autorizado despues). Nunca se emite solo.
    """
    acciones: list[AccionDisponible] = []
    if decision_registrable(orden):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_REGISTRAR_DECISION_CLIENTE,
                # VAL-15: Recepcion autoriza o rechaza los trabajos que
                # agrego el Taller (confirma la aceptacion del cliente).
                etiqueta="Autorizar o rechazar trabajos",
                roles=permisos.DECISION_CLIENTE,
            )
        )
    acciones.extend(
        AccionDisponible(
            codigo=ACCION_DESISTIR_DETALLE,
            etiqueta="El cliente desiste de este trabajo autorizado",
            roles=permisos.DECISION_CLIENTE,
            detalle_id=detalle_id,
        )
        for detalle_id in detalles_desistibles(orden)
    )
    if desistimiento_total_ofrecible(orden):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_DESISTIR_TODO,
                etiqueta="Cliente desiste de todos los trabajos cancelables",
                roles=permisos.DECISION_CLIENTE,
            )
        )
    # DEC-AJ-84: ya no se ofrece (la Orden de Recepcion lo reemplaza).
    if (
        documentos_app.EMISION_COMPROBANTE_AUTORIZACION
        and comprobante_autorizacion_emitible(orden)
    ):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_EMITIR_COMPROBANTE_AUTORIZACION,
                etiqueta="Generar el comprobante de autorizacion",
                roles=ROLES_COMPROBANTE_AUTORIZACION,
            )
        )
    return acciones


def acciones_financieras(orden: OrdenReparacion) -> list[AccionDisponible]:
    """Movimientos de dinero que la Orden admite ahora (FEAT-REP-007).

    Aparte de ``acciones_disponibles``: son capacidades transversales que
    la UI presenta en "Pagos y movimientos", no un paso del flujo.

    - Registrar un anticipo o un pago: hay saldo pendiente de cobro (o es
      una seña antes de definir los Detalles).
    - Anular un Pago vigente sin devoluciones (Administracion).
    - Devolver dinero: hay saldo a favor del cliente.

    Nada en una Orden cerrada ni en un Origen sin circuito comercial.
    """
    if orden.esta_cerrada:
        return []
    acciones: list[AccionDisponible] = []
    if admite_pago(orden):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_REGISTRAR_PAGO,
                etiqueta=(
                    "Registrar un pago"
                    if lista_para_cierre(orden)
                    else "Registrar un anticipo"
                ),
                roles=ROLES_PAGO,
            )
        )
    if credito_pendiente(orden) > 0:
        acciones.append(
            AccionDisponible(
                codigo=ACCION_DEVOLVER_DINERO,
                etiqueta="Devolver dinero al cliente",
                roles=ROLES_DEVOLUCION_DINERO,
            )
        )
    if descuento_editable(orden):
        vigente = orden.descuento_vigente
        cortesia = (
            vigente is not None and vigente.clase is ClaseAjuste.CORTESIA
        )
        # Un solo Ajuste Comercial vigente: con una cortesia vigente se la
        # modifica o se la quita; el descuento se ofrece cuando no la hay.
        if not cortesia:
            acciones.append(
                AccionDisponible(
                    codigo=ACCION_APLICAR_DESCUENTO,
                    etiqueta=(
                        "Cambiar o quitar el descuento"
                        if vigente
                        else "Aplicar un descuento"
                    ),
                    roles=ROLES_DESCUENTO,
                )
            )
        # DC11 / DEC-IT1-02 (VAR-REP-041): cortesia total o parcial, aunque
        # haya Pagos previos: el saldo a favor se devuelve antes de entregar.
        acciones.append(
            AccionDisponible(
                codigo=ACCION_OTORGAR_CORTESIA,
                etiqueta=(
                    "Modificar o quitar la cortesia"
                    if cortesia
                    else "Otorgar una cortesia"
                ),
                roles=ROLES_CORTESIA,
            )
        )
    acciones.extend(
        AccionDisponible(
            codigo=ACCION_ANULAR_PAGO,
            etiqueta=f"Anular el pago {pago.id}",
            roles=ROLES_ANULACION_PAGO,
            pago_id=pago.id,
        )
        for pago in orden.resumen_pago.pagos
        if anulable(orden, pago)
    )
    return acciones


def acciones_de_precio(orden: OrdenReparacion) -> list[AccionDisponible]:
    """DEC-AJ-12: «Definir precio» por cada trabajo con el precio pendiente.

    Tomar el precio de catalogo (cuando existe) lo puede quien edita los
    trabajos; un precio manual exige ademas ``PRECIO_MANUAL`` (lo valida el
    service y la pantalla lo ofrece con ``puede``).
    """
    if orden.esta_cerrada:
        return []
    roles = roles_para_tomar_precio_de_catalogo()
    # P-50: el precio de «Otros» es un importe libre; no lo carga el tecnico.
    de_otros = {d.id for d in orden.reparaciones_detail if d.es_otros}
    return [
        AccionDisponible(
            codigo=ACCION_DEFINIR_PRECIO,
            etiqueta="Definir el precio del trabajo",
            roles=roles_para_precio_de_otros()
            if detalle_id in de_otros
            else roles,
            detalle_id=detalle_id,
        )
        for detalle_id in detalles_con_precio_pendiente(orden)
    ] + [
        # REQ011: hasta la entrega, con motivo.
        AccionDisponible(
            codigo=ACCION_MODIFICAR_PRECIO,
            etiqueta="Modificar el precio",
            roles=permisos.PRECIO_MODIFICAR,
            detalle_id=detalle_id,
        )
        for detalle_id in detalles_con_precio_modificable(orden)
    ]


def acciones_complementarias(
    orden: OrdenReparacion,
) -> list[AccionDisponible]:
    """Capacidades transversales de la iteracion 1 del UAT (MVP v2).

    Ninguna avanza el proceso por si misma; van aparte del flujo:

    - Cambiar la prioridad de una Orden que ya esta en el taller (en cola
      o en reparacion): tecnicos, Coordinacion o Recepcion (ACC-REP-007).
    - Liberar una Orden tomada por OTRO tecnico: cualquier tecnico o
      Coordinacion, salvo el titular (que libera con su propia accion).
    - Ajustar el plazo de garantia de cada Detalle no cancelado, antes de
      la entrega: Recepcion o Coordinacion.
    - Definir el precio pendiente de un trabajo (DEC-AJ-12).
    - VAL-07: Recepcion agrega un trabajo a la Orden ya creada (en revision
      o, en Cliente Externo, pendiente de la decision del cliente).
    """
    if orden.esta_cerrada:
        return []
    acciones: list[AccionDisponible] = acciones_de_precio(orden)
    if motivo_sin_trabajo_recepcion(orden) is None:
        acciones.append(
            AccionDisponible(
                codigo=ACCION_AGREGAR_TRABAJO_RECEPCION,
                etiqueta="Agregar un trabajo",
                roles=permisos.DETALLE_DEFINIR_RECEPCION,
            )
        )
    if fue_priorizada(orden) and orden.estado_workflow in (
        EstadoWorkflow.EN_COLA,
        EstadoWorkflow.EN_REPARACION,
    ):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_CAMBIAR_PRIORIDAD,
                etiqueta="Cambiar la prioridad",
                roles=ROLES_CAMBIO_PRIORIDAD,
            )
        )
    toma = toma_activa(orden)
    if toma is not None:
        # PROC-REP-128 (BR-REP-036/037): accion complementaria del titular
        # de la toma; no toca la Ejecucion en curso ni la toma.
        acciones.append(
            AccionDisponible(
                codigo=ACCION_AGREGAR_TRABAJO_ADICIONAL,
                etiqueta="Agregar una reparacion adicional detectada",
                roles=permisos.DETALLE_ADICIONAL,
                usuario_id=toma.usuario_id,
            )
        )
        acciones.append(
            AccionDisponible(
                codigo=ACCION_LIBERAR_ORDEN_AJENA,
                etiqueta=f"Liberar la Orden tomada por {toma.usuario_id}",
                roles=ROLES_LIBERACION_AJENA,
                usuario_excluido_id=toma.usuario_id,
            )
        )
    if (
        orden.cliente is not None
        and garantia_ajustable(orden)
        and orden.modelo_garantia is ModeloGarantia.POR_ORDEN
    ):
        # D-G12: una Orden interna RT no tiene garantia comercial; sin la
        # accion (el servicio tambien lo rechaza).
        if garantia_orden.garantia_ajustable_por_origen(orden):
            acciones.append(
                AccionDisponible(
                    codigo=ACCION_AJUSTAR_GARANTIA_ORDEN,
                    etiqueta="Ajustar la garantia de la Orden",
                    roles=ROLES_AJUSTE_GARANTIA,
                )
            )
    elif orden.cliente is not None and garantia_ajustable(orden):
        acciones.extend(
            AccionDisponible(
                codigo=ACCION_AJUSTAR_GARANTIA,
                etiqueta="Ajustar el plazo de garantia",
                roles=ROLES_AJUSTE_GARANTIA,
                detalle_id=detalle.id,
            )
            for detalle in orden.reparaciones_detail
            if detalle.estado is not EstadoReparacionDetail.CANCELADO
        )
    return acciones


def accion_de_reclasificacion(
    orden: OrdenReparacion,
) -> AccionDisponible | None:
    """REQ025 (DEC-AJ-101): «Reclasificar como cliente externo», despues de
    la revision tecnica y antes de ejecutar trabajos. Va aparte de la
    custodia: la pantalla la muestra arriba del detalle de la Orden."""
    if (
        not reclasificacion_habilitada()
        or impedimento_reclasificacion(orden) is not None
    ):
        return None
    return AccionDisponible(
        codigo=ACCION_RECLASIFICAR_ORDEN,
        etiqueta="Reclasificar como cliente externo",
        roles=permisos.ORDEN_RECLASIFICAR,
    )


def acciones_de_custodia(orden: OrdenReparacion) -> list[AccionDisponible]:
    """Recepcion fisica y comprobante de recepcion, si corresponden ahora.

    Aparte de ``acciones_disponibles``: son capacidades transversales que
    la UI presenta en "Recepcion y custodia" y en "Documentos".

    - Registrar o corregir los datos del ingreso: mientras la recepcion no
      este confirmada y el equipo no haya salido. En una Orden anterior al
      registro de recepcion, es la regularizacion.
    - Confirmar la recepcion fisica: hay datos de ingreso sin decidir.
    - Registrar "Equipo no recibido": custodia sin definir y sin evidencias
      de que el equipo estuvo en el local, en una Orden sin trabajo
      COMPLETO (DC31: se resuelve antes de cancelarla) o en una CANCELADA
      del circuito anterior.
    - Registrar o corregir el IMEI real (VAL-01): el equipo no salio del local,
      tambien con la custodia confirmada (DEC-AJ-06).
    - Agregar una observacion complementaria: hay datos de ingreso.
    - Emitir una version nueva del comprobante: el proceso ya emitio el
      primero (PROC-REP-060).

    Nada en una Orden cerrada.
    """
    if orden.esta_cerrada:
        return []
    politica = politica_de(orden.origen)
    estado = estado_custodia(orden)
    recepcion = orden.recepcion
    sin_salida = estado not in (
        EstadoCustodia.ENTREGADO,
        EstadoCustodia.DEVUELTO,
    )
    acciones: list[AccionDisponible] = []
    if sin_salida and (recepcion is None or not recepcion.decidida):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_REGISTRAR_DATOS_RECEPCION,
                etiqueta=(
                    "Regularizar: registrar los datos del ingreso"
                    if recepcion is None
                    else "Corregir los datos del ingreso"
                ),
                roles=ROLES_RECEPCION_EQUIPO,
            )
        )
    # En el ingreso inicial de CLIENTE_EXTERNO la confirmacion fisica es
    # parte del comprobante de ingreso: no se ofrece como paso suelto.
    if (
        politica.requiere_confirmacion_recepcion
        and recepcion is not None
        and not recepcion.decidida
        and sin_salida
        and not es_ingreso_inicial(orden)
    ):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_CONFIRMAR_RECEPCION,
                etiqueta="Confirmar la recepcion fisica del equipo",
                roles=ROLES_RECEPCION_EQUIPO,
            )
        )
    if (
        politica.requiere_confirmacion_recepcion
        and custodia_por_definir(orden)
        and not evidencias_de_equipo(orden)
        and not any(
            detalle.estado is EstadoReparacionDetail.COMPLETO
            for detalle in orden.reparaciones_detail
        )
    ):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_EQUIPO_NO_RECIBIDO,
                etiqueta="Confirmar equipo no recibido",
                roles=ROLES_RECEPCION_EQUIPO,
            )
        )
    # DEC-AJ-06: tambien con la custodia confirmada, hasta la entrega.
    if imei_real_registrable(orden):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_REGISTRAR_IMEI_REAL,
                etiqueta="Registrar o corregir el IMEI real",
                roles=permisos.INGRESO_CORREGIR,
            )
        )
        # REQ005.1: marca, modelo, IMEI y serie, hasta la entrega.
        acciones.append(
            AccionDisponible(
                codigo=ACCION_EDITAR_DATOS_EQUIPO,
                etiqueta="Editar datos del equipo",
                roles=permisos.INGRESO_CORREGIR,
            )
        )
    # REQ017 (F1): con la recepcion confirmada (antes, la correccion del
    # ingreso de arriba), hasta la entrega.
    if datos_ingreso_corregibles(orden):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_CORREGIR_DATOS_INGRESO,
                etiqueta="Corregir falla y observaciones del ingreso",
                roles=permisos.INGRESO_CORREGIR,
            )
        )
    # REQ024 (DEC-AJ-100): hasta la entrega; despues, en la edicion
    # administrativa (REQ023). Una Garantia RMA lo es por su Origen.
    if orden.origen is not OrigenOrden.RMA_GARANTIA_REPARACION:
        acciones.append(
            AccionDisponible(
                codigo=ACCION_MARCAR_INDICADOR_GARANTIA,
                etiqueta="Marcar o desmarcar «Es una garantía»",
                roles=permisos.INGRESO_CORREGIR,
            )
        )
    if recepcion is not None:
        acciones.append(
            AccionDisponible(
                codigo=ACCION_AGREGAR_OBSERVACION_RECEPCION,
                etiqueta="Agregar una observacion complementaria",
                roles=ROLES_RECEPCION_EQUIPO,
            )
        )
    # VAL-30 (DEC-AJ-39): «Registrar Check-in» junto al Equipo, despues del
    # alta y antes de entregar. Cuando la entrega lo exige ya esta en
    # ``acciones_disponibles`` (la misma accion: no se publica dos veces).
    if checkin_registrable(orden) and not checkin_exigible_para_entrega(
        orden
    ):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_REGISTRAR_CHECKIN,
                etiqueta="Registrar Check-in",
                roles=ROLES_CHECKIN,
            )
        )
    # Con el comprobante de ingreso (que incluye la recepcion) no se emite
    # otro comprobante de recepcion aparte.
    # REQ017 (F5): con el comprobante de ingreso, la Orden de Recepcion es
    # ese documento (DEC-AJ-84); su version nueva se ofrece cuando quedo
    # desactualizada por una correccion de los datos del ingreso o, en una
    # Orden con garantia unica (D-G5, DEC-AJ-93 y 94), porque cambiaron la
    # garantia o el check-in despues de emitirla.
    if (
        politica.requiere_comprobante_recepcion
        and orden.documentos.comprobante_recepcion.generado
        and (
            ultimo_documento(orden, TipoDocumento.COMPROBANTE_INGRESO) is None
            or (
                (
                    cambios_sin_reflejar_en_orden_de_recepcion(orden)
                    or garantia_en_orden_de_recepcion_desactualizada(orden)
                )
                and orden_de_recepcion_reemitible(orden)
            )
        )
    ):
        acciones.append(
            AccionDisponible(
                codigo=ACCION_EMITIR_COMPROBANTE_RECEPCION,
                etiqueta="Emitir otra version del comprobante de recepcion",
                roles=ROLES_RECEPCION_EQUIPO,
            )
        )
    return acciones
