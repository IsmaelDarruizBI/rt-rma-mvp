"""Decision del cliente por Detalle: PROC-REP-046 -> 047 [-> 300 | 305].

Nodos de V1.4 (FEAT-REP-002), solo para los Origenes que exigen la
autorizacion del cliente (``PoliticaOrigen.requiere_autorizacion_cliente``).
Recepcion registra, en UNA operacion, la respuesta del cliente sobre uno o
varios Detalles: cada uno se AUTORIZA o se RECHAZA sobre su definicion
vigente. "Sin respuesta" no es una decision: el Detalle no se incluye y
sigue pendiente, sin bloquear a los demas (BR-REP-037).

PROC-REP-047 enruta el resultado comercial, con las tres salidas de V1.4:

- ``ACEPTA_TRABAJOS``: todo lo decidido se autoriza.
- ``RECHAZA_ALGUNOS_DETALLES``: algun rechazo, pero queda trabajo
  pendiente o en curso; cada rechazado se cancela por PROC-REP-300.
- ``RECHAZA_TODOS_LOS_TRABAJOS``: se rechaza todo lo que quedaba por hacer;
  se cancela por PROC-REP-305. Lo COMPLETO nunca se toca.

Los rechazos se cancelan con los services de siempre
(``services.cancelaciones``), con origen ``RECHAZO_CLIENTE``. Que sigue
-factibilidad de los autorizados, habilitacion o PROC-REP-211- lo compone
la capa de aplicacion. Todo se valida antes de modificar nada: una
operacion mixta se aplica completa o no se aplica.

Desistimiento posterior (``registrar_desistimiento_cliente``): el cliente
habia autorizado un trabajo y lo deja sin efecto antes de que se realice.
Tambien es una decision de PROC-REP-046 (V1.4: "registra la autorizacion o
el desistimiento"), pero no reemplaza la autorizacion -que queda en la
historia-: se cancela el Detalle con origen ``DESISTIMIENTO_CLIENTE``. El
desistimiento de TODOS los trabajos rechaza ademas lo que seguia pendiente
y exige que nada lo impida (Ejecucion activa o reservas sin conciliar): si
algo lo impide, no se cancela nada.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from app.domain.models import (
    CanalComunicacion,
    CondicionReparacionDetail,
    EstadoReparacionDetail,
    OrdenReparacion,
    OrigenCancelacion,
    RegistroAutorizacionCliente,
    ReparacionDetail,
    ResultadoAutorizacion,
    SolicitudDesistimiento,
    Usuario,
)
from app.domain.politicas import politica_de

from . import permisos
from .autorizacion import validar_actor
from .autorizacion_cliente import (
    EstadoAutorizacion,
    decision_vigente,
    estado_autorizacion,
    pendiente_de_autorizacion,
    requiere_autorizacion_cliente,
)
from .cancelaciones import (
    cancelar_detalle,
    cancelar_trabajos_pendientes,
    exigir_orden_cancelable,
    tiene_ejecucion_activa,
    tiene_reservas_sin_conciliar,
    validar_cancelacion_detalle,
)
from .exceptions import EntidadNoEncontradaError, PrecondicionInvalidaError
from .precio_trabajo import PrecioPendienteError, exigir_precio_definido
from .reparaciones import definicion_finalizada
from .workflow import registrar_paso

NODO_DECISION_CLIENTE = "PROC-REP-046"


def _exigir_precio_para_rechazar(
    orden: OrdenReparacion, rechazados: Sequence[str]
) -> None:
    """Cierre de P-50 (PO, 21/12/2026): con DEC-AJ-98 el trabajo sin precio
    no espera la decision del cliente, asi que tampoco se rechaza como
    decision. Si el cliente no lo quiere, se cancela el trabajo o se
    registra su desistimiento. Con la regla anterior (contingencia
    ``RMA_AUTORIZACION_AUTOMATICA=false``) se sigue admitiendo, como antes.
    Las decisiones ya registradas no cambian."""
    if not politica_de(orden.origen).autoriza_trabajos_al_definirse:
        return
    sin_precio = [
        detalle.id
        for detalle in orden.reparaciones_detail
        if detalle.id in rechazados and detalle.precio_pendiente
    ]
    if sin_precio:
        raise PrecioPendienteError(
            f"{', '.join(sin_precio)} tiene el precio pendiente de "
            "definicion: no espera la decision del cliente. Si el cliente no "
            "lo quiere, cancela el trabajo."
        )
NODO_RESULTADO_CLIENTE = "PROC-REP-047"


class ResultadoComercial(str, Enum):
    """Salida de PROC-REP-047 (V1.4): que decidio el cliente."""

    ACEPTA_TRABAJOS = "ACEPTA_TRABAJOS"
    RECHAZA_ALGUNOS_DETALLES = "RECHAZA_ALGUNOS_DETALLES"
    RECHAZA_TODOS_LOS_TRABAJOS = "RECHAZA_TODOS_LOS_TRABAJOS"


@dataclass(frozen=True)
class DecisionDetalle:
    """Respuesta del cliente sobre UN Detalle.

    ``version_definicion`` es la definicion sobre la que el cliente
    respondio: si ya no es la vigente, la respuesta no se aplica
    (BR-REP-029).
    """

    detalle_id: str
    version_definicion: int
    resultado: ResultadoAutorizacion


def _motivo_del_rechazo(
    canal: CanalComunicacion,
    observaciones: str | None,
) -> str:
    motivo = f"Rechazo del cliente ({canal.value})"
    if observaciones:
        motivo += f": {observaciones}"
    return motivo


def _por_que_no_espera_decision(detalle: ReparacionDetail) -> str:
    if detalle.estado is EstadoReparacionDetail.COMPLETO:
        return "esta COMPLETO: el trabajo realizado no se autoriza ni rechaza"
    if detalle.estado is EstadoReparacionDetail.EN_PROGRESO:
        return "tiene una Ejecucion activa"
    if detalle.estado is EstadoReparacionDetail.CANCELADO:
        return "esta CANCELADO"
    if detalle.condicion is CondicionReparacionDetail.REQUIERE_DEFINICION:
        return (
            "requiere redefinicion: la definicion nueva pedira su propia "
            "decision"
        )
    return f"esta {detalle.estado.value}"


def _validar_decision(
    orden: OrdenReparacion,
    decision: DecisionDetalle,
) -> ReparacionDetail:
    """El Detalle existe, la respuesta es de su definicion vigente y espera
    decision. Una decision registrada nunca se reemplaza (reintentos)."""
    detalle = next(
        (d for d in orden.reparaciones_detail if d.id == decision.detalle_id),
        None,
    )
    if detalle is None:
        raise EntidadNoEncontradaError(
            f"La Orden {orden.id} no tiene el Detalle {decision.detalle_id}."
        )
    vigente = detalle.version_definicion
    if decision.version_definicion != vigente:
        raise PrecondicionInvalidaError(
            f"La respuesta es sobre la definicion v"
            f"{decision.version_definicion} del Detalle {detalle.id}, pero "
            f"la vigente es v{vigente}: una decision sobre otra definicion "
            "no la autoriza ni la rechaza (BR-REP-029)."
        )
    estado = estado_autorizacion(orden, detalle)
    if estado in (EstadoAutorizacion.AUTORIZADO, EstadoAutorizacion.RECHAZADO):
        registrada = decision_vigente(detalle)
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle.id} ya tiene la decision del cliente para "
            f"su definicion vigente (v{vigente}): {estado.value} por "
            f"{registrada.usuario_id} el {registrada.fecha:%Y-%m-%d %H:%M}. "
            "Una decision registrada no se reemplaza."
        )
    if estado is not EstadoAutorizacion.PENDIENTE:
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle.id} no espera una decision del cliente: "
            f"{_por_que_no_espera_decision(detalle)}."
        )
    return detalle


def _resultado_comercial(
    orden: OrdenReparacion,
    autorizados: Sequence[str],
    rechazados: Sequence[str],
) -> ResultadoComercial:
    if not rechazados:
        return ResultadoComercial.ACEPTA_TRABAJOS
    sin_terminar = {
        detalle.id
        for detalle in orden.reparaciones_detail
        if detalle.estado
        in (
            EstadoReparacionDetail.DEFINIDO,
            EstadoReparacionDetail.EN_PROGRESO,
        )
    }
    if not autorizados and set(rechazados) == sin_terminar:
        return ResultadoComercial.RECHAZA_TODOS_LOS_TRABAJOS
    return ResultadoComercial.RECHAZA_ALGUNOS_DETALLES


def registrar_decision_cliente(
    orden: OrdenReparacion,
    *,
    decisiones: Sequence[DecisionDetalle],
    usuario: Usuario,
    canal: CanalComunicacion,
    fecha: datetime,
    observaciones: str | None = None,
) -> tuple[OrdenReparacion, tuple[str, ...]]:
    """PROC-REP-046 -> 047 [-> 300 | 305]: registra la decision del cliente.

    ACT-RECEP. Exige la definicion finalizada (los Detalles y sus precios
    ya se presentaron al cliente) y al menos una decision; cada Detalle a
    lo sumo una vez, PENDIENTE y con la version vigente. Cada decision
    queda en el Detalle (``autorizaciones``) y en el historial (046, con
    canal y observaciones). Los rechazados se cancelan con origen
    ``RECHAZO_CLIENTE``; los autorizados quedan listos para PROC-REP-080.

    Devuelve la Orden y los IDs autorizados (para su factibilidad).
    """
    validar_actor(usuario, permisos.DECISION_CLIENTE)
    if not requiere_autorizacion_cliente(orden):
        raise PrecondicionInvalidaError(
            f"Una Orden {orden.origen.value} no requiere la autorizacion del "
            "cliente por Detalle."
        )
    if not orden.reparaciones_detail:
        raise PrecondicionInvalidaError(
            "La Orden no tiene Detalles: no hay trabajos que autorizar."
        )
    if not definicion_finalizada(orden):
        raise PrecondicionInvalidaError(
            "Primero hay que finalizar la definicion de los Detalles: el "
            "cliente decide sobre los trabajos y precios definitivos."
        )
    if not decisiones:
        raise PrecondicionInvalidaError(
            "No hay decisiones para registrar. Si el cliente todavia no "
            "respondio no se registra nada: los Detalles siguen pendientes."
        )
    ids = [decision.detalle_id for decision in decisiones]
    if len(set(ids)) != len(ids):
        raise PrecondicionInvalidaError(
            "Cada Detalle se decide una sola vez por operacion."
        )

    observaciones = (observaciones or "").strip() or None
    motivo_rechazo = _motivo_del_rechazo(canal, observaciones)
    for decision in decisiones:
        _validar_decision(orden, decision)
    autorizados = [
        decision.detalle_id
        for decision in decisiones
        if decision.resultado is ResultadoAutorizacion.AUTORIZADO
    ]
    # DEC-AJ-12 (punto 3 de 11.1): el cliente no autoriza un trabajo sin
    # precio; rechazarlo si puede.
    exigir_precio_definido(
        orden, autorizados, "registrar la autorizacion del cliente"
    )
    rechazados = [
        decision.detalle_id
        for decision in decisiones
        if decision.resultado is ResultadoAutorizacion.RECHAZADO
    ]
    _exigir_precio_para_rechazar(orden, rechazados)
    for detalle_id in rechazados:
        validar_cancelacion_detalle(
            orden,
            detalle_id=detalle_id,
            usuario=usuario,
            motivo=motivo_rechazo,
        )
    resultado = _resultado_comercial(orden, autorizados, rechazados)

    nueva_orden = orden
    for decision in decisiones:
        observacion = (
            f"{decision.resultado.value} (definicion v"
            f"{decision.version_definicion}, canal {canal.value})"
        )
        if observaciones:
            observacion += f": {observaciones}"
        nueva_orden = registrar_paso(
            nueva_orden,
            process_id=NODO_DECISION_CLIENTE,
            accion="REGISTRAR_DECISION_CLIENTE",
            fecha=fecha,
            usuario_id=usuario.id,
            reparacion_detail_id=decision.detalle_id,
            observacion=observacion,
        )
        detalle = next(
            d
            for d in nueva_orden.reparaciones_detail
            if d.id == decision.detalle_id
        )
        detalle.autorizaciones.append(
            RegistroAutorizacionCliente(
                version_definicion=decision.version_definicion,
                resultado=decision.resultado,
                usuario_id=usuario.id,
                fecha=fecha,
                canal=canal,
                observaciones=observaciones,
            )
        )
    nueva_orden = registrar_paso(
        nueva_orden,
        process_id=NODO_RESULTADO_CLIENTE,
        accion="QUE_DECIDIO_EL_CLIENTE",
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=resultado.value,
    )

    if resultado is ResultadoComercial.RECHAZA_TODOS_LOS_TRABAJOS:
        # DC31: cancela los trabajos, no la Orden (PROC-REP-305 -> 211).
        nueva_orden = cancelar_trabajos_pendientes(
            nueva_orden,
            usuario=usuario,
            motivo=motivo_rechazo,
            fecha=fecha,
            origen=OrigenCancelacion.RECHAZO_CLIENTE,
        )
    else:
        for detalle_id in rechazados:
            nueva_orden = cancelar_detalle(
                nueva_orden,
                detalle_id=detalle_id,
                usuario=usuario,
                motivo=motivo_rechazo,
                fecha=fecha,
                origen=OrigenCancelacion.RECHAZO_CLIENTE,
            )
    return nueva_orden, tuple(autorizados)


# --- Desistimiento posterior a la autorizacion -------------------------------


@dataclass(frozen=True)
class AnalisisDesistimiento:
    """Que pasaria si el cliente desiste de todos los trabajos cancelables.

    ``rechazables``: pendientes de autorizacion (se registra su rechazo).
    ``desistibles``: ya autorizados y todavia cancelables (desistimiento).
    ``bloqueantes``: lo que impide el desistimiento total, con el motivo.
    ``en_ejecucion``: Detalles con una Ejecucion activa; no impiden pedir el
    desistimiento total, que espera a que el tecnico interrumpa (DC07C).
    ``conservados``: lo COMPLETO, que nunca se cancela.
    """

    rechazables: tuple[str, ...]
    desistibles: tuple[str, ...]
    bloqueantes: tuple[tuple[str, str], ...]
    conservados: tuple[str, ...]
    en_ejecucion: tuple[str, ...] = ()

    @property
    def cancelables(self) -> tuple[str, ...]:
        return self.rechazables + self.desistibles


def analizar_desistimiento(orden: OrdenReparacion) -> AnalisisDesistimiento:
    """Clasifica cada Detalle frente a un desistimiento total. Solo lee.

    Usa las mismas protecciones que la cancelacion (Ejecucion activa,
    reservas sin conciliar): la UI muestra exactamente lo que el comando va
    a exigir.
    """
    rechazables: list[str] = []
    desistibles: list[str] = []
    bloqueantes: list[tuple[str, str]] = []
    en_ejecucion: list[str] = []
    conservados: list[str] = []
    for detalle in orden.reparaciones_detail:
        if detalle.estado is EstadoReparacionDetail.CANCELADO:
            continue
        if detalle.estado is EstadoReparacionDetail.COMPLETO:
            conservados.append(detalle.id)
        elif tiene_ejecucion_activa(orden, detalle.id):
            en_ejecucion.append(detalle.id)
        elif tiene_reservas_sin_conciliar(orden, detalle.id):
            bloqueantes.append(
                (detalle.id, "tiene reservas de insumos sin conciliar")
            )
        elif pendiente_de_autorizacion(orden, detalle):
            rechazables.append(detalle.id)
        else:
            desistibles.append(detalle.id)
    return AnalisisDesistimiento(
        rechazables=tuple(rechazables),
        desistibles=tuple(desistibles),
        bloqueantes=tuple(bloqueantes),
        conservados=tuple(conservados),
        en_ejecucion=tuple(en_ejecucion),
    )


def _exigir_desistimiento_posible(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    motivo: str,
) -> None:
    validar_actor(usuario, permisos.DECISION_CLIENTE)
    if not requiere_autorizacion_cliente(orden):
        raise PrecondicionInvalidaError(
            f"Una Orden {orden.origen.value} no tiene decisiones del cliente "
            "por Detalle: se cancela con la cancelacion interna."
        )
    if not motivo.strip():
        raise PrecondicionInvalidaError(
            "El desistimiento del cliente exige un motivo."
        )
    if not definicion_finalizada(orden):
        raise PrecondicionInvalidaError(
            "La definicion todavia no se le presento al cliente: no hay "
            "nada de lo que desistir (se cancela con la cancelacion "
            "interna)."
        )
    exigir_orden_cancelable(orden)


def _registrar_rechazo(
    orden: OrdenReparacion,
    detalle_id: str,
    *,
    usuario: Usuario,
    canal: CanalComunicacion,
    motivo: str,
    fecha: datetime,
) -> OrdenReparacion:
    """046 RECHAZADO de un Detalle pendiente, con su registro de decision."""
    version = next(
        d for d in orden.reparaciones_detail if d.id == detalle_id
    ).version_definicion
    nueva_orden = registrar_paso(
        orden,
        process_id=NODO_DECISION_CLIENTE,
        accion="REGISTRAR_DECISION_CLIENTE",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle_id,
        observacion=(
            f"RECHAZADO (definicion v{version}, canal {canal.value}): {motivo}"
        ),
    )
    next(
        d for d in nueva_orden.reparaciones_detail if d.id == detalle_id
    ).autorizaciones.append(
        RegistroAutorizacionCliente(
            version_definicion=version,
            resultado=ResultadoAutorizacion.RECHAZADO,
            usuario_id=usuario.id,
            fecha=fecha,
            canal=canal,
            observaciones=motivo,
        )
    )
    return nueva_orden


def _registrar_desistimiento(
    orden: OrdenReparacion,
    detalle_id: str,
    *,
    usuario: Usuario,
    canal: CanalComunicacion,
    motivo: str,
    fecha: datetime,
) -> OrdenReparacion:
    """046 DESISTE de un Detalle ya autorizado: su autorizacion no cambia.

    DC07: la solicitud queda en el Detalle (usuario, fecha, motivo y canal)
    aparte de la cancelacion efectiva, que registra PROC-REP-300. Si ya
    habia una solicitud pendiente (por ejemplo, de cuando se estaba
    ejecutando) se conserva la original.
    """
    detalle = next(d for d in orden.reparaciones_detail if d.id == detalle_id)
    previa = decision_vigente(detalle)
    antecedente = (
        f"autorizado por {previa.usuario_id} el {previa.fecha:%Y-%m-%d %H:%M}"
        if previa is not None
        else "sin decision registrada"
    )
    nueva_orden = registrar_paso(
        orden,
        process_id=NODO_DECISION_CLIENTE,
        accion="REGISTRAR_DESISTIMIENTO_CLIENTE",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle_id,
        observacion=(
            f"DESISTE (definicion v{detalle.version_definicion}, "
            f"{antecedente}; canal {canal.value}): {motivo}"
        ),
    )
    nuevo = next(
        d for d in nueva_orden.reparaciones_detail if d.id == detalle_id
    )
    if nuevo.solicitud_desistimiento is None:
        nuevo.solicitud_desistimiento = SolicitudDesistimiento(
            usuario_id=usuario.id, fecha=fecha, motivo=motivo, canal=canal
        )
    return nueva_orden


def _solicitar_desistimiento_total(
    orden: OrdenReparacion,
    analisis: "AnalisisDesistimiento",
    *,
    usuario: Usuario,
    canal: CanalComunicacion,
    motivo: str,
    fecha: datetime,
) -> OrdenReparacion:
    """DC07C: la solicitud de desistimiento de todos los trabajos con una
    Ejecucion activa. Un PROC-REP-046 por Detalle afectado (usuario,
    fecha/hora, motivo y canal); nada se cancela ni se interrumpe aca. Lo
    COMPLETO se conserva. El tecnico solo puede interrumpir; al hacerlo,
    ``resolver_desistimientos_pendientes`` aplica la cancelacion efectiva.
    """
    afectados = [
        *analisis.en_ejecucion,
        *analisis.rechazables,
        *analisis.desistibles,
    ]
    if any(
        d.solicitud_desistimiento is not None
        for d in orden.reparaciones_detail
        if d.id in afectados
    ):
        raise PrecondicionInvalidaError(
            "Ya hay un desistimiento pendiente sobre estos trabajos: se "
            "resuelve cuando el tecnico interrumpa la Ejecucion."
        )
    nueva_orden = orden
    for detalle_id in afectados:
        nueva_orden = registrar_paso(
            nueva_orden,
            process_id=NODO_DECISION_CLIENTE,
            accion="SOLICITAR_DESISTIMIENTO_CLIENTE",
            fecha=fecha,
            usuario_id=usuario.id,
            reparacion_detail_id=detalle_id,
            observacion=(
                f"SOLICITA DESISTIR DE TODO ({canal.value}; se cancela al "
                f"interrumpir {', '.join(analisis.en_ejecucion)}): {motivo}"
            ),
        )
        detalle = next(
            d for d in nueva_orden.reparaciones_detail if d.id == detalle_id
        )
        detalle.solicitud_desistimiento = SolicitudDesistimiento(
            usuario_id=usuario.id, fecha=fecha, motivo=motivo, canal=canal
        )
    nueva_orden.updated_at = fecha
    return nueva_orden


def _solicitar_desistimiento_en_ejecucion(
    orden: OrdenReparacion,
    detalle: ReparacionDetail,
    *,
    usuario: Usuario,
    canal: CanalComunicacion,
    motivo: str,
    fecha: datetime,
) -> OrdenReparacion:
    """DC07 / VAR-REP-042: el cliente desiste de un Detalle EN_PROGRESO.

    Solo se registra la SOLICITUD: el Detalle sigue en ejecucion y no se
    cancela todavia. El tecnico interrumpe la Ejecucion registrando el
    estado del trabajo, los materiales y si puede revertirse (DC07B); al
    resolverse, PROC-REP-211 deriva a la cancelacion efectiva
    (``resolver_desistimiento_solicitado``).
    """
    if detalle.solicitud_desistimiento is not None:
        raise PrecondicionInvalidaError(
            f"Ya hay una solicitud de desistimiento del Detalle {detalle.id} "
            "pendiente: se cancela cuando el tecnico interrumpa la Ejecucion."
        )
    nueva_orden = registrar_paso(
        orden,
        process_id=NODO_DECISION_CLIENTE,
        accion="SOLICITAR_DESISTIMIENTO_CLIENTE",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle.id,
        observacion=(
            f"SOLICITA DESISTIR (Detalle en ejecucion; canal {canal.value}): "
            f"{motivo}"
        ),
    )
    next(
        d for d in nueva_orden.reparaciones_detail if d.id == detalle.id
    ).solicitud_desistimiento = SolicitudDesistimiento(
        usuario_id=usuario.id, fecha=fecha, motivo=motivo, canal=canal
    )
    return nueva_orden


def registrar_desistimiento_cliente(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    canal: CanalComunicacion,
    motivo: str,
    fecha: datetime,
    detalle_id: str | None = None,
) -> OrdenReparacion:
    """El cliente desiste: de UN Detalle autorizado, o de todo lo cancelable.

    ACT-RECEP, motivo obligatorio. Con ``detalle_id``, el Detalle tiene que
    haber sido autorizado (uno pendiente se rechaza con
    ``registrar_decision_cliente``) y seguir cancelable. Sin
    ``detalle_id`` es el desistimiento TOTAL: los pendientes se rechazan,
    los autorizados se desisten y lo COMPLETO se conserva; si algun Detalle
    lo impide (``AnalisisDesistimiento.bloqueantes``) no se cancela nada.

    Registra PROC-REP-046 por Detalle (rechazo o desistimiento, con canal y
    motivo), 047 y la cancelacion (300 o 305) con origen
    ``DESISTIMIENTO_CLIENTE`` / ``RECHAZO_CLIENTE``. Las autorizaciones
    anteriores no se tocan. Que sigue lo decide PROC-REP-211 (caller).
    """
    _exigir_desistimiento_posible(orden, usuario=usuario, motivo=motivo)
    motivo = motivo.strip()

    if detalle_id is None:
        analisis = analizar_desistimiento(orden)
        if analisis.en_ejecucion and not analisis.bloqueantes:
            # DC07C (VAR-REP-043): proceso guiado. Se registra la solicitud
            # de cada trabajo afectado; nada se cancela hasta que el tecnico
            # interrumpa la Ejecucion (211 -> 305).
            return _solicitar_desistimiento_total(
                orden,
                analisis,
                usuario=usuario,
                canal=canal,
                motivo=motivo,
                fecha=fecha,
            )
        if analisis.bloqueantes:
            impedimentos = "; ".join(
                f"{bloqueado} {razon}"
                for bloqueado, razon in analisis.bloqueantes
            )
            raise PrecondicionInvalidaError(
                "No se registra el desistimiento de todos los trabajos: "
                f"{impedimentos}. Primero hay que resolverlo; no se cancelo "
                "nada."
            )
        if not analisis.cancelables:
            raise PrecondicionInvalidaError(
                "No quedan trabajos cancelables: lo que queda esta COMPLETO "
                "o ya CANCELADO."
            )
        rechazados = list(analisis.rechazables)
        desistidos = list(analisis.desistibles)
        motivo_cancelacion = (
            f"El cliente desiste de todos los trabajos ({canal.value}): "
            f"{motivo}"
        )
    else:
        detalle = next(
            (d for d in orden.reparaciones_detail if d.id == detalle_id),
            None,
        )
        if detalle is None:
            raise EntidadNoEncontradaError(
                f"La Orden {orden.id} no tiene el Detalle {detalle_id}."
            )
        if pendiente_de_autorizacion(orden, detalle):
            # Cierre de P-50: el trabajo sin precio ya no se rechaza como
            # decision (DEC-AJ-98); el camino es cancelar el trabajo.
            sin_precio = (
                detalle.precio_pendiente
                and politica_de(orden.origen).autoriza_trabajos_al_definirse
            )
            raise PrecondicionInvalidaError(
                f"El Detalle {detalle_id} sigue pendiente de autorizacion: no "
                "hubo autorizacion de la que desistir. "
                + (
                    "Tiene el precio pendiente de definicion: si el cliente "
                    "no lo quiere, cancela el trabajo."
                    if sin_precio
                    else "Corresponde registrar el rechazo del cliente."
                )
            )
        if tiene_ejecucion_activa(orden, detalle_id):
            # VAR-REP-042: solicitud ahora, cancelacion despues de
            # interrumpir.
            return _solicitar_desistimiento_en_ejecucion(
                orden,
                detalle,
                usuario=usuario,
                canal=canal,
                motivo=motivo,
                fecha=fecha,
            )
        rechazados = []
        desistidos = [detalle_id]
        motivo_cancelacion = (
            f"El cliente desiste despues de autorizar ({canal.value}): "
            f"{motivo}"
        )
    for cancelable in rechazados + desistidos:
        validar_cancelacion_detalle(
            orden,
            detalle_id=cancelable,
            usuario=usuario,
            motivo=motivo_cancelacion,
        )
    resultado = _resultado_comercial(orden, [], rechazados + desistidos)

    nueva_orden = orden
    for rechazado in rechazados:
        nueva_orden = _registrar_rechazo(
            nueva_orden,
            rechazado,
            usuario=usuario,
            canal=canal,
            motivo=motivo,
            fecha=fecha,
        )
    for desistido in desistidos:
        nueva_orden = _registrar_desistimiento(
            nueva_orden,
            desistido,
            usuario=usuario,
            canal=canal,
            motivo=motivo,
            fecha=fecha,
        )
    nueva_orden = registrar_paso(
        nueva_orden,
        process_id=NODO_RESULTADO_CLIENTE,
        accion="QUE_DECIDIO_EL_CLIENTE",
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=resultado.value,
    )

    origenes = {
        rechazado: OrigenCancelacion.RECHAZO_CLIENTE
        for rechazado in rechazados
    } | {
        desistido: OrigenCancelacion.DESISTIMIENTO_CLIENTE
        for desistido in desistidos
    }
    if resultado is ResultadoComercial.RECHAZA_TODOS_LOS_TRABAJOS:
        # DC31: cancela los trabajos, no la Orden (PROC-REP-305 -> 211).
        return cancelar_trabajos_pendientes(
            nueva_orden,
            usuario=usuario,
            motivo=motivo_cancelacion,
            fecha=fecha,
            origen=OrigenCancelacion.DESISTIMIENTO_CLIENTE,
            origenes=origenes,
        )
    for cancelable, origen in origenes.items():
        nueva_orden = cancelar_detalle(
            nueva_orden,
            detalle_id=cancelable,
            usuario=usuario,
            motivo=motivo_cancelacion,
            fecha=fecha,
            origen=origen,
        )
    return nueva_orden
