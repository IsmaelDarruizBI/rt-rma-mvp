"""Detalles de Reparacion: definicion, factibilidad, control y puntaje.

Nodos cubiertos: PROC-REP-045/070 y PROC-REP-068/075 (agregar Detalles),
PROC-REP-080/090 (factibilidad), PROC-REP-220/230 (control tecnico) y
PROC-REP-245 (puntaje).

Agregar un Detalle y finalizar la definicion son intenciones distintas:
los ``definir_reparacion_detail*`` solo agregan; la definicion se cierra
con ``exigir_definicion_finalizable`` + factibilidad (``application``), y
queda cerrada desde que se valida la factibilidad (PROC-REP-080,
``definicion_finalizada``).

Features: FEAT-REP-002, FEAT-REP-003, FEAT-REP-006, FEAT-REP-007 (el
precio snapshot se registra al crear el Detalle).
"""

from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from decimal import Decimal

from app.domain.garantia import (
    GARANTIA_SIN_CHECKIN_DIAS,
    garantia_sugerida,
)
from app.domain.models import (
    NOMBRE_TIPO_REPARACION_OTROS,
    TIPO_REPARACION_OTROS,
    CondicionReparacionDetail,
    EstadoControl,
    EstadoEjecucion,
    EstadoReparacionDetail,
    EstadoWorkflow,
    Insumo,
    OrdenReparacion,
    OrigenDiagnostico,
    OrigenOrden,
    RegistroControlTecnico,
    ReparacionDetail,
    ResultadoControl,
    TipoReparacion,
    TipoReparacionInsumos,
    Usuario,
)
from app.domain.models.recepcion import (
    estado_fisico_registrado,
)
from app.domain.politicas import politica_de

from . import garantia_orden, permisos
from .autorizacion import validar_actor
from .autorizacion_cliente import (
    NODO_ESPERA_AUTORIZACION,
    autorizar_al_definirse,
    es_trabajable,
    pendiente_de_autorizacion,
)
from .compatibilidad import exigir_compatible
from .custodia import checkin_de
from .exceptions import EntidadNoEncontradaError, PrecondicionInvalidaError
from .piezas import RequisitosInsumo, faltantes_con_requisitos
from .precio_trabajo import (
    PrecioManual,
    PrecioResuelto,
    copia_de_precio,
    modelo_de,
    resolver_precio,
)
from .recursos import (
    detalles_bloqueados_por_recursos,
    tiene_override_factibilidad,
)
from .revisiones import (
    ACCION_TRABAJO_RECEPCION,
    finalizada_sin_reparacion,
    revision_tecnica_realizada,
)
from .workflow import registrar_accion_funcional, registrar_paso


def definicion_finalizada(orden: OrdenReparacion) -> bool:
    """La carga de Detalles ya se cerro: la Orden paso por PROC-REP-080.

    Vale para los dos caminos de definicion (070 y 075): en ambos la
    factibilidad es lo primero que ocurre al finalizar, salvo cuando todos
    los Detalles esperan la autorizacion del cliente (CLIENTE_EXTERNO): ahi
    la Orden pasa a esperarla (PROC-REP-129) y la factibilidad llega recien
    con la autorizacion. Derivado del historial, sin flag persistido.
    """
    return any(
        paso.process_id in ("PROC-REP-080", NODO_ESPERA_AUTORIZACION)
        for paso in orden.historial
    )


def _exigir_definicion_abierta(orden: OrdenReparacion) -> None:
    if definicion_finalizada(orden):
        raise PrecondicionInvalidaError(
            "La definicion de Detalles ya fue finalizada: no se agregan "
            "mas Detalles."
        )


def roles_para_definir_en_requerimiento(orden: OrdenReparacion) -> tuple:
    """Quien carga y cierra los trabajos de una Orden en REQUERIMIENTO.

    Recepcion (DETALLE_DEFINIR_RECEPCION). REQ012 (DEC-AJ-87): en una Orden
    de Equipos RT tambien quien define los trabajos desde el diagnostico
    tecnico (DETALLE_DEFINIR_TECNICO), sin pasar por Recepcion ni por
    Coordinacion. Los clientes externos no cambian.
    """
    if orden.origen is OrigenOrden.RT_INTERNO:
        return permisos.alguno(
            permisos.DETALLE_DEFINIR_RECEPCION,
            permisos.DETALLE_DEFINIR_TECNICO,
        )
    return permisos.DETALLE_DEFINIR_RECEPCION


def roles_para_finalizar_definicion(orden: OrdenReparacion) -> tuple:
    """Quien cierra la carga de trabajos: Recepcion en REQUERIMIENTO (en
    Equipos RT, tambien el tecnico: REQ012); el Taller EN_REVISION y,
    VAL-16, tambien Recepcion en Cliente Externo."""
    if orden.estado_workflow is not EstadoWorkflow.EN_REVISION:
        return roles_para_definir_en_requerimiento(orden)
    if politica_de(orden.origen).requiere_autorizacion_cliente:
        return permisos.alguno(
            permisos.DETALLE_DEFINIR_TECNICO,
            permisos.DETALLE_DEFINIR_RECEPCION,
        )
    return permisos.DETALLE_DEFINIR_TECNICO


def exigir_definicion_finalizable(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
) -> None:
    """Precondiciones de "Finalizar definicion".

    Cierra la carga de Detalles de una Orden en REQUERIMIENTO (camino
    070, ACT-RECEP) o EN_REVISION ya revisada (camino 075, ACT-TECH: V1.4,
    DC06). Exige al menos un Detalle y que la definicion siga abierta. Lo
    que sigue (comprobante si corresponde, factibilidad, habilitacion o
    espera de recursos) lo compone la capa de aplicacion reutilizando los
    services existentes.

    VAL-16 (DEC-AJ-24): en Cliente Externo Recepcion tambien finaliza la
    definicion EN_REVISION, con o sin la revision del tecnico. Cerrar la
    carga no confirma ni autoriza nada: los trabajos de Recepcion siguen
    exigiendo la evaluacion tecnica antes de ejecutarse (BR-REP-035) y los
    del Taller, la autorizacion de Recepcion.
    """
    validar_actor(usuario, roles_para_finalizar_definicion(orden))

    if orden.estado_workflow not in (
        EstadoWorkflow.REQUERIMIENTO,
        EstadoWorkflow.EN_REVISION,
    ):
        raise PrecondicionInvalidaError(
            f"Solo se finaliza la definicion de una Orden en REQUERIMIENTO "
            f"o EN_REVISION; esta en {orden.estado_workflow.value}."
        )
    _exigir_definicion_abierta(orden)
    if not orden.reparaciones_detail:
        raise PrecondicionInvalidaError(
            "No se puede finalizar la definicion sin al menos un Detalle."
        )


def es_ingreso_inicial(orden: OrdenReparacion) -> bool:
    """La Orden esta en su ingreso inicial de CLIENTE_EXTERNO (MVP v2).

    REQUERIMIENTO con la definicion abierta, en un Origen que exige la
    confirmacion fisica y la autorizacion del cliente. Ahi Recepcion
    carga los trabajos y genera el comprobante de ingreso y autorizacion,
    que confirma, finaliza y autoriza en un solo paso. Una Orden enviada a
    revision (EN_REVISION) ya no lo esta.
    """
    politica = politica_de(orden.origen)
    return (
        politica.requiere_autorizacion_cliente
        and politica.requiere_confirmacion_recepcion
        and orden.estado_workflow is EstadoWorkflow.REQUERIMIENTO
        and not definicion_finalizada(orden)
    )


def recepcion_con_el_comprobante(orden: OrdenReparacion) -> bool:
    """DEC-AJ-05 (BF-04): el comprobante de recepcion que se genera al
    enviar la Orden a revision tecnica confirma tambien la custodia, en el
    mismo acto: entregar el comprobante y recibir el equipo es una sola
    operacion (BR-REP-033).

    Vale en los Origenes que reciben el equipo en el mostrador y emiten
    comprobante (CLIENTE_EXTERNO), mientras la custodia no este decidida.
    RT_INTERNO (VAR-REP-002) conserva su circuito: ni comprobante ni
    confirmacion.
    """
    politica = politica_de(orden.origen)
    return (
        politica.requiere_confirmacion_recepcion
        and politica.requiere_comprobante_recepcion
        and not (orden.recepcion is not None and orden.recepcion.decidida)
    )


def exigir_fuera_del_ingreso_inicial(
    orden: OrdenReparacion, accion: str
) -> None:
    """Rechaza un paso suelto del circuito explicito en el ingreso inicial.

    En el ingreso inicial de CLIENTE_EXTERNO, confirmar la recepcion,
    finalizar la definicion y registrar la autorizacion inicial se hacen
    juntos al generar el comprobante de ingreso y autorizacion, con sus
    validaciones (estado fisico, al menos un trabajo). Por
    separado dejarian la Orden fuera de ese recorrido. Los demas Origenes
    y los demas caminos (revision, autorizaciones posteriores) no cambian.
    """
    if es_ingreso_inicial(orden):
        raise PrecondicionInvalidaError(
            f"En el ingreso inicial de Cliente Externo no se puede {accion} "
            "por separado: se hace al generar el comprobante de ingreso y "
            "autorizacion."
        )


def faltantes_para_ingreso(orden: OrdenReparacion) -> list[str]:
    """Lo que Recepcion tiene que completar antes de generar el comprobante
    de ingreso: trabajos y lo que exige recibir el equipo
    (``faltantes_para_recepcion``). El check-in no: se registra antes de la
    entrega (UAT-009)."""
    faltan = []
    if not any(
        detalle.estado is not EstadoReparacionDetail.CANCELADO
        for detalle in orden.reparaciones_detail
    ):
        faltan.append("cargar al menos un trabajo")
    # P-50 (REQ007.6): el precio no es condicion del ingreso. Un trabajo
    # con el precio pendiente entra en la Orden de Recepcion como «Precio
    # pendiente de definicion»; lo que exige el precio es su autorizacion
    # (DEC-AJ-12, punto 3 de 11.1), que queda para cuando se defina.
    return faltan + faltantes_para_recepcion(orden)


def faltantes_para_recepcion(orden: OrdenReparacion) -> list[str]:
    """Lo que exige recibir el equipo en el mostrador (confirmar la
    custodia junto con el comprobante): el estado fisico (DEC-UX-03: en el
    formato unificado, las observaciones del equipo).

    VAL-30 (DEC-AJ-39): la pregunta «¿Se pudieron verificar las
    funcionalidades del equipo?» ya no se pide en el alta ni la exige el
    comprobante: la verificacion es el check-in, que se registra desde la
    Orden. Lo ya respondido se conserva y se sigue mostrando."""
    faltan = []
    datos = orden.recepcion.datos if orden.recepcion else None
    if not estado_fisico_registrado(datos):
        faltan.append("registrar el estado fisico del equipo")
    return faltan


def nombre_del_trabajo(
    detalle: ReparacionDetail, nombres_de_tipo: Mapping[str, str]
) -> str:
    """Como se nombra un Detalle: el Tipo, o "Otros: <descripcion>".

    DEC-AJ-12 (D-12.4): la copia del nombre que guardo el Detalle; un
    Detalle anterior, sin copia, se nombra con el catalogo actual.
    """
    if detalle.es_otros:
        return f"Otros: {detalle.descripcion or 'sin descripcion'}"
    if detalle.nombre_trabajo:
        return detalle.nombre_trabajo
    return nombres_de_tipo.get(
        detalle.tipo_reparacion_id, detalle.tipo_reparacion_id
    )


def tipo_reparacion_otros(precio: Decimal | None) -> TipoReparacion:
    """El tipo del sistema para una reparacion no tipificada.

    No es una fila del catalogo: lleva el precio manual que carga
    Recepcion, puntaje 0 y, sin check-in, la garantia reducida. No prevé
    insumos ni restringe estaciones.
    """
    if precio is None:
        # P-50 (DEC-AJ-96): «Otros» sin precio. Se marca como un Tipo sin
        # precio para ningun modelo: ``resolver_precio`` lo deja pendiente
        # de definicion (nunca $ 0).
        return TipoReparacion(
            id=TIPO_REPARACION_OTROS,
            nombre=NOMBRE_TIPO_REPARACION_OTROS,
            precio=Decimal("0"),
            precio_por_modelo=True,
            precios_modelo={},
            puntaje=0,
            garantia_dias=GARANTIA_SIN_CHECKIN_DIAS,
        )
    return TipoReparacion(
        id=TIPO_REPARACION_OTROS,
        nombre=NOMBRE_TIPO_REPARACION_OTROS,
        precio=precio,
        puntaje=0,
        garantia_dias=GARANTIA_SIN_CHECKIN_DIAS,
    )


def _descripcion_para(
    tipo_reparacion: TipoReparacion, descripcion: str | None
) -> str | None:
    """La descripcion es obligatoria en "Otros" y no existe en los demas."""
    texto = (descripcion or "").strip() or None
    if tipo_reparacion.id == TIPO_REPARACION_OTROS:
        if texto is None:
            raise PrecondicionInvalidaError(
                "Una reparacion «Otros» necesita la descripcion de lo que "
                "se repara."
            )
        return texto
    if texto is not None:
        raise PrecondicionInvalidaError(
            "La descripcion manual es solo para una reparacion «Otros»."
        )
    return None


def definir_reparacion_detail(
    orden: OrdenReparacion,
    *,
    detalle_id: str,
    tipo_reparacion: TipoReparacion,
    usuario: Usuario,
    fecha: datetime,
    observaciones: str | None = None,
    descripcion: str | None = None,
    precio_manual: PrecioManual | None = None,
) -> OrdenReparacion:
    """PROC-REP-045 ("Si") -> PROC-REP-070 (FEAT-REP-002 / FEAT-REP-007).

    Crea un Detalle tomando de ``TipoReparacion`` un snapshot de precio,
    puntaje y garantia (BR-REP-015): el Detalle guarda solo el ID del
    tipo, nunca el objeto, para que un cambio posterior de catalogo no
    reescriba una Orden ya registrada.

    ``detalle_origen_id`` (HP-REP-003, BR-REP-019) deja vinculado el
    Detalle de garantia con el Detalle de la Orden origen; el snapshot se
    toma igual del TipoReparacion, nunca del Detalle viejo.

    El Detalle nace DEFINIDO con control PENDIENTE. La decision
    PROC-REP-045 se registra una sola vez, al definir el primer Detalle.

    Cubre el camino "los Detalles se conocen desde el ingreso". Solo
    AGREGA el Detalle: no genera comprobante, no valida factibilidad ni
    habilita (eso es "Finalizar definicion"). La revision tecnica previa
    (PROC-REP-075) es ``definir_reparacion_detail_luego_revision``; la
    redefinicion de un Detalle existente (PROC-REP-127) vive en
    ``services.redefinicion``.

    Una garantia RMA nunca pasa por aqui: su revision tecnica es
    obligatoria (BR-REP-019) y define sus Detalles por PROC-REP-075.
    """
    validar_actor(usuario, roles_para_definir_en_requerimiento(orden))

    if orden.estado_workflow is not EstadoWorkflow.REQUERIMIENTO:
        raise PrecondicionInvalidaError(
            f"Solo se definen Detalles sobre una Orden en REQUERIMIENTO; "
            f"esta en {orden.estado_workflow.value}."
        )
    if orden.origen is OrigenOrden.RMA_GARANTIA_REPARACION:
        raise PrecondicionInvalidaError(
            "Una garantia RMA define sus Detalles luego de la revision "
            "tecnica obligatoria (PROC-REP-075, BR-REP-019)."
        )
    _exigir_definicion_abierta(orden)
    if not tipo_reparacion.activo:
        raise PrecondicionInvalidaError(
            f"El Tipo de Reparacion {tipo_reparacion.id} no esta activo."
        )
    # DEC-AJ-32: solo un trabajo que se ofrece para el equipo.
    exigir_compatible(tipo_reparacion, orden)
    if any(detalle.id == detalle_id for detalle in orden.reparaciones_detail):
        raise PrecondicionInvalidaError(
            f"La Orden ya tiene un Detalle con id {detalle_id}."
        )
    descripcion = _descripcion_para(tipo_reparacion, descripcion)
    precio = resolver_precio(
        tipo_reparacion,
        modelo_equipo_id=modelo_de(orden),
        usuario=usuario,
        fecha=fecha,
        manual=precio_manual,
    )

    nueva_orden = orden
    if not orden.reparaciones_detail:
        nueva_orden = registrar_paso(
            nueva_orden,
            process_id="PROC-REP-045",
            accion="DETALLES_CONOCIDOS",
            fecha=fecha,
            usuario_id=usuario.id,
            observacion="Si",
        )

    nueva_orden = registrar_paso(
        nueva_orden,
        process_id="PROC-REP-070",
        accion="DEFINIR_DETALLES",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle_id,
    )
    nueva_orden.reparaciones_detail.append(
        _detalle_con_snapshot(
            detalle_id=detalle_id,
            tipo_reparacion=tipo_reparacion,
            precio=precio,
            observaciones=observaciones,
            detalle_origen_id=None,
            checkin=checkin_de(orden),
            orden=orden,
            descripcion=descripcion,
        )
    )
    # VAL-15 y DEC-AJ-98: en Cliente Externo el trabajo queda autorizado al
    # agregarlo (si tiene precio; si no, al definirse el precio).
    return autorizar_al_definirse(
        nueva_orden,
        detalle_ids={detalle_id},
        usuario_id=usuario.id,
        fecha=fecha,
    )


def _detalle_con_snapshot(
    *,
    detalle_id: str,
    tipo_reparacion: TipoReparacion,
    precio: PrecioResuelto,
    observaciones: str | None,
    detalle_origen_id: str | None,
    checkin: bool | None = None,
    descripcion: str | None = None,
    origen_diagnostico: OrigenDiagnostico = OrigenDiagnostico.RECEPCION,
    orden: OrdenReparacion | None = None,
) -> ReparacionDetail:
    """Detalle DEFINIDO con el snapshot del Tipo (BR-REP-015).

    Compartido por PROC-REP-070 y PROC-REP-075: mismo snapshot, nodos
    funcionales distintos. La garantia nace con la del Tipo (el check-in
    se registra antes de la entrega y la reasigna) o, en una Orden
    anterior con el check-in del ingreso, la que este sugiere: sugerida y
    definitiva nacen iguales. El precio y su copia (nombre, modelo, origen)
    los determina ``precio_trabajo.resolver_precio`` (DEC-AJ-12).

    DEC-AJ-93 (D-G10): en una Orden POR_ORDEN el trabajo nace con la copia
    de la garantia de la Orden, no con la de su Tipo.
    """
    dias = garantia_sugerida(
        checkin,
        tipo_reparacion.garantia_dias,
        tipo_reparacion.garantia_con_checkin,
        tipo_reparacion.garantia_sin_checkin,
    )
    detalle = ReparacionDetail(
        id=detalle_id,
        tipo_reparacion_id=tipo_reparacion.id,
        descripcion=descripcion,
        **copia_de_precio(tipo_reparacion, precio),
        puntaje=tipo_reparacion.puntaje,
        garantia_dias=dias,
        garantia_dias_sugerida=dias,
        garantia_con_checkin=tipo_reparacion.garantia_con_checkin,
        garantia_sin_checkin=tipo_reparacion.garantia_sin_checkin,
        politica_garantia_rma=tipo_reparacion.politica_garantia_rma,
        estado=EstadoReparacionDetail.DEFINIDO,
        control_estado=EstadoControl.PENDIENTE,
        observaciones=observaciones,
        detalle_origen_id=detalle_origen_id,
        origen_diagnostico=origen_diagnostico,
    )
    if orden is not None and garantia_orden.es_por_orden(orden):
        return detalle.model_copy(
            update=garantia_orden.copia_para_detalle(orden)
        )
    return detalle


def reaplicar_garantia_sugerida(orden: OrdenReparacion) -> OrdenReparacion:
    """Tras registrar el check-in: actualiza la garantia sugerida.

    En los Detalles no cancelados: 90 dias si se pudieron verificar las
    funciones basicas, 30 si no. El plazo definitivo la sigue, salvo que
    tenga un ajuste manual (ese plazo lo decidio una persona y nunca se
    pisa). Sin check-in registrado no cambia nada.
    """
    checkin = checkin_de(orden)
    if checkin is None:
        return orden
    nueva_orden = orden.model_copy(deep=True)
    for detalle in nueva_orden.reparaciones_detail:
        if detalle.estado is EstadoReparacionDetail.CANCELADO:
            continue
        dias = garantia_sugerida(
            checkin,
            detalle.garantia_dias,
            detalle.garantia_con_checkin,
            detalle.garantia_sin_checkin,
        )
        detalle.garantia_dias_sugerida = dias
        if not detalle.ajustes_garantia:
            detalle.garantia_dias = dias
    return nueva_orden


def definir_reparacion_detail_luego_revision(
    orden: OrdenReparacion,
    *,
    detalle_id: str,
    tipo_reparacion: TipoReparacion,
    usuario: Usuario,
    fecha: datetime,
    observaciones: str | None = None,
    detalle_origen_id: str | None = None,
    descripcion: str | None = None,
    precio_manual: PrecioManual | None = None,
) -> OrdenReparacion:
    """PROC-REP-068 ("Si") -> PROC-REP-075 (VAR-REP-001/002).

    El TECNICO define un Detalle usando el resultado de la revision
    tecnica de una Orden EN_REVISION (V1.4, DC06). DEC-AJ-98 (P-50): con
    precio queda autorizado al definirse, sin la decision del cliente. Mismo
    snapshot que PROC-REP-070, pero la traza es la del proceso real: NO
    registra PROC-REP-045 "Si" ni PROC-REP-070.

    PROC-REP-068 se registra una sola vez, con el primer Detalle; cada
    Detalle registra su propio PROC-REP-075 (Multi-Detalle). Solo AGREGA:
    la definicion se cierra con "Finalizar definicion". El camino "No"
    (PROC-REP-069, SIN_REPARACION) es
    ``services.revisiones.registrar_finalizacion_sin_reparacion``.

    En una garantia RMA cada Detalle referencia a uno de los Detalles
    origen de ``orden.detalles_origen_ids`` -nunca del historial-: con
    exactamente uno se usa ese; con mas de uno hay que indicarlo. No hay
    relacion 1:1: un Detalle origen puede originar mas de un Detalle.
    """
    validar_actor(usuario, permisos.DETALLE_DEFINIR_TECNICO)

    if orden.estado_workflow is not EstadoWorkflow.EN_REVISION:
        raise PrecondicionInvalidaError(
            f"Solo se definen Detalles luego de revision sobre una Orden "
            f"EN_REVISION; esta en {orden.estado_workflow.value}."
        )
    if not revision_tecnica_realizada(orden):
        raise PrecondicionInvalidaError(
            "Falta la revision tecnica (PROC-REP-065) antes de definir "
            "los Detalles."
        )
    if finalizada_sin_reparacion(orden):
        raise PrecondicionInvalidaError(
            "La Orden ya finalizo SIN_REPARACION (PROC-REP-069)."
        )
    _exigir_definicion_abierta(orden)
    if not tipo_reparacion.activo:
        raise PrecondicionInvalidaError(
            f"El Tipo de Reparacion {tipo_reparacion.id} no esta activo."
        )
    # DEC-AJ-32: solo un trabajo que se ofrece para el equipo.
    exigir_compatible(tipo_reparacion, orden)
    if any(detalle.id == detalle_id for detalle in orden.reparaciones_detail):
        raise PrecondicionInvalidaError(
            f"La Orden ya tiene un Detalle con id {detalle_id}."
        )

    origen_del_detalle = _detalle_origen_para(orden, detalle_origen_id)
    descripcion = _descripcion_para(tipo_reparacion, descripcion)
    precio = resolver_precio(
        tipo_reparacion,
        modelo_equipo_id=modelo_de(orden),
        usuario=usuario,
        fecha=fecha,
        manual=precio_manual,
    )

    nueva_orden = orden
    # PROC-REP-068 una sola vez. VAL-07: puede haber trabajos que agrego
    # Recepcion antes; el 068 lo sigue registrando el primero del tecnico.
    if not definicion_tecnica_iniciada(orden):
        nueva_orden = registrar_paso(
            nueva_orden,
            process_id="PROC-REP-068",
            accion="SE_PUDO_DEFINIR_REPARACION",
            fecha=fecha,
            usuario_id=usuario.id,
            observacion="Si",
        )

    nueva_orden = registrar_paso(
        nueva_orden,
        process_id="PROC-REP-075",
        accion="DEFINIR_DETALLES_LUEGO_DE_REVISION",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle_id,
    )
    nueva_orden.reparaciones_detail.append(
        _detalle_con_snapshot(
            detalle_id=detalle_id,
            tipo_reparacion=tipo_reparacion,
            precio=precio,
            observaciones=observaciones,
            detalle_origen_id=origen_del_detalle,
            checkin=checkin_de(orden),
            orden=orden,
            descripcion=descripcion,
            # 075: lo diagnostico el tecnico en la revision (BR-REP-035).
            origen_diagnostico=OrigenDiagnostico.REVISION_TECNICA,
        )
    )
    # DEC-AJ-98 (P-50): con precio queda autorizado al definirse, sin esperar
    # al cliente; sin precio, al definirse el precio.
    return autorizar_al_definirse(
        nueva_orden,
        detalle_ids={detalle_id},
        usuario_id=usuario.id,
        fecha=fecha,
    )


def agregar_detalle_adicional(
    orden: OrdenReparacion,
    *,
    detalle_id: str,
    tipo_reparacion: TipoReparacion,
    usuario: Usuario,
    fecha: datetime,
    observaciones: str | None = None,
    detalle_origen_id: str | None = None,
    detectado_en: str | None = None,
    precio_manual: PrecioManual | None = None,
) -> OrdenReparacion:
    """PROC-REP-128: el tecnico agrega una reparacion adicional detectada.

    V1.4 (BR-REP-037): el titular de la toma registra un Detalle NUEVO
    durante su participacion -en la ejecucion (desde 190) o en la
    evaluacion tecnica de otro Detalle (184, ``detectado_en``)-. Lo define
    el tecnico: origen del diagnostico REVISION_TECNICA (BR-REP-026,
    BR-REP-035) y snapshot del Tipo (BR-REP-015). DEC-AJ-98 (P-50): en
    CLIENTE_EXTERNO queda autorizado al definirse si tiene precio (sin
    precio, cuando se defina), sin pedir otra autorizacion al cliente; en
    todos los origenes sigue a la factibilidad (080, la compone el caller).
    No inicia ejecucion, no reserva insumos, no toca la Ejecucion activa ni
    la toma y no invalida la autorizacion ni la definicion de los demas
    Detalles.

    Solo Tipos del catalogo: el precio manual de «Otros» lo carga Recepcion
    (``tipo_reparacion_otros``); el tecnico no fija precios. DEC-AJ-12: sin
    precio de catalogo para el modelo, el trabajo queda con el precio
    pendiente, salvo que el actor tenga ``PRECIO_MANUAL`` y lo informe.
    """
    from .tomas import buscar_detalle, validar_titular_de_la_toma

    validar_actor(usuario, permisos.DETALLE_ADICIONAL)
    validar_titular_de_la_toma(
        orden,
        usuario,
        sin_toma=(
            "Una reparacion adicional se registra con la Orden tomada "
            "(PROC-REP-128)."
        ),
    )
    if tipo_reparacion.id == TIPO_REPARACION_OTROS:
        raise PrecondicionInvalidaError(
            "El tecnico registra reparaciones adicionales del catalogo; una "
            "reparacion «Otros» lleva un precio manual que carga Recepcion."
        )
    if not tipo_reparacion.activo:
        raise PrecondicionInvalidaError(
            f"El Tipo de Reparacion {tipo_reparacion.id} no esta activo."
        )
    # DEC-AJ-32: solo un trabajo que se ofrece para el equipo.
    exigir_compatible(tipo_reparacion, orden)
    if any(detalle.id == detalle_id for detalle in orden.reparaciones_detail):
        raise PrecondicionInvalidaError(
            f"La Orden ya tiene un Detalle con id {detalle_id}."
        )
    if detectado_en is not None:
        buscar_detalle(orden, detectado_en)
    origen_del_detalle = _detalle_origen_para(orden, detalle_origen_id)
    precio = resolver_precio(
        tipo_reparacion,
        modelo_equipo_id=modelo_de(orden),
        usuario=usuario,
        fecha=fecha,
        manual=precio_manual,
    )

    nueva_orden = registrar_paso(
        orden,
        process_id="PROC-REP-128",
        accion="AGREGAR_DETALLE_DETECTADO",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle_id,
        observacion=(
            f"Detectado en la evaluacion tecnica de {detectado_en}"
            if detectado_en
            else "Detectado durante la ejecucion"
        ),
    )
    nueva_orden.reparaciones_detail.append(
        _detalle_con_snapshot(
            detalle_id=detalle_id,
            tipo_reparacion=tipo_reparacion,
            precio=precio,
            observaciones=observaciones,
            detalle_origen_id=origen_del_detalle,
            checkin=checkin_de(orden),
            orden=orden,
            origen_diagnostico=OrigenDiagnostico.REVISION_TECNICA,
        )
    )
    # DEC-AJ-98 (P-50): el adicional no pide una autorizacion nueva al
    # cliente; con precio queda autorizado, sin precio espera el precio.
    return autorizar_al_definirse(
        nueva_orden,
        detalle_ids={detalle_id},
        usuario_id=usuario.id,
        fecha=fecha,
    )


def definicion_tecnica_iniciada(orden: OrdenReparacion) -> bool:
    """El tecnico ya decidio en PROC-REP-068 que la Orden se repara."""
    return any(paso.process_id == "PROC-REP-068" for paso in orden.historial)


#: Hitos en los que Recepcion agrega un trabajo con la definicion ya
#: cerrada (VAL-07): antes de que la reparacion quede lista.
ESTADOS_TRABAJO_RECEPCION_POSTERIOR = (
    EstadoWorkflow.REQUERIMIENTO,
    EstadoWorkflow.EN_REVISION,
    EstadoWorkflow.HABILITADA,
    EstadoWorkflow.EN_COLA,
    EstadoWorkflow.EN_REPARACION,
)


def motivo_sin_trabajo_recepcion(orden: OrdenReparacion) -> str | None:
    """Por que Recepcion no puede agregar un trabajo a la Orden ahora
    (VAL-07), o ``None`` si puede. No mira permisos: los valida el comando.

    - Definicion abierta en REQUERIMIENTO: se usa «Agregar un trabajo» del
      ingreso (PROC-REP-070), no este comando.
    - Definicion abierta EN_REVISION (antes o despues de la revision
      tecnica): el trabajo se suma a la definicion; el tecnico sigue
      revisando y cierra la carga.
    - Definicion cerrada: solo en Cliente Externo y antes de que la
      reparacion este lista. El trabajo queda pendiente de la decision del
      cliente; los ya autorizados o en ejecucion no cambian.
    """
    if orden.esta_cerrada or orden.estado_workflow in (
        EstadoWorkflow.CANCELADA,
        EstadoWorkflow.ENTREGADA,
    ):
        return "La Orden esta cerrada o cancelada."
    if orden.origen is OrigenOrden.RMA_GARANTIA_REPARACION:
        return (
            "Una garantia RMA define sus trabajos en la revision tecnica "
            "obligatoria (BR-REP-019)."
        )
    if finalizada_sin_reparacion(orden):
        return "La Orden ya finalizo sin reparacion (PROC-REP-069)."
    if not definicion_finalizada(orden):
        if orden.estado_workflow is EstadoWorkflow.REQUERIMIENTO:
            return (
                "En el ingreso los trabajos se agregan con «Agregar un "
                "trabajo» (PROC-REP-070)."
            )
        if orden.estado_workflow is EstadoWorkflow.EN_REVISION:
            return None
        return f"La Orden esta en {orden.estado_workflow.value}."
    if not politica_de(orden.origen).requiere_autorizacion_cliente:
        return (
            "Con la definicion cerrada, en este origen el trabajo adicional "
            "lo registra el tecnico (PROC-REP-128)."
        )
    if orden.estado_workflow not in ESTADOS_TRABAJO_RECEPCION_POSTERIOR:
        return (
            f"La reparacion ya no admite trabajos nuevos "
            f"({orden.estado_workflow.value})."
        )
    return None


def agregar_trabajo_recepcion(
    orden: OrdenReparacion,
    *,
    detalle_id: str,
    tipo_reparacion: TipoReparacion,
    usuario: Usuario,
    fecha: datetime,
    observaciones: str | None = None,
    descripcion: str | None = None,
    precio_manual: PrecioManual | None = None,
) -> OrdenReparacion:
    """VAL-07 (DEC-AJ-19): Recepcion agrega un trabajo estandarizado a una
    Orden ya creada, tambien si ingreso «sin trabajo» y espera la revision.

    Agregar no es ejecutar:

    - el Detalle nace DEFINIDO con origen del diagnostico RECEPCION, asi que
      exige la evaluacion tecnica antes de su primera Ejecucion (BR-REP-035);
    - en Cliente Externo queda autorizado al agregarlo si tiene precio
      (VAL-15, DEC-AJ-98) y, sin precio, al definirse el precio; no se
      reserva nada hasta iniciarlo (PROC-REP-185);
    - EN_REVISION con la definicion abierta, el tecnico sigue revisando
      (PROC-REP-065) y cierra la carga; con la definicion cerrada, sigue a
      su factibilidad (la compone la capa de aplicacion);
    - no toca los demas Detalles, su autorizacion ni la Ejecucion activa.

    El precio sigue ``resolver_precio`` (DEC-AJ-12). Queda en el historial
    como la accion transversal ACC-REP-085, sin mover la posicion del
    proceso.
    """
    validar_actor(usuario, permisos.DETALLE_DEFINIR_RECEPCION)
    motivo = motivo_sin_trabajo_recepcion(orden)
    if motivo is not None:
        raise PrecondicionInvalidaError(
            f"Recepcion no puede agregar un trabajo: {motivo}"
        )
    if not tipo_reparacion.activo:
        raise PrecondicionInvalidaError(
            f"El Tipo de Reparacion {tipo_reparacion.id} no esta activo."
        )
    # DEC-AJ-32: solo un trabajo que se ofrece para el equipo.
    exigir_compatible(tipo_reparacion, orden)
    if any(detalle.id == detalle_id for detalle in orden.reparaciones_detail):
        raise PrecondicionInvalidaError(
            f"La Orden ya tiene un Detalle con id {detalle_id}."
        )
    descripcion = _descripcion_para(tipo_reparacion, descripcion)
    precio = resolver_precio(
        tipo_reparacion,
        modelo_equipo_id=modelo_de(orden),
        usuario=usuario,
        fecha=fecha,
        manual=precio_manual,
    )
    nueva_orden = registrar_accion_funcional(
        orden,
        accion_id=ACCION_TRABAJO_RECEPCION,
        accion="AGREGAR_TRABAJO_RECEPCION",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle_id,
        observacion=(
            "Trabajo agregado por Recepcion con la definicion cerrada"
            if definicion_finalizada(orden)
            else "Trabajo agregado por Recepcion durante la revision"
        ),
    )
    nueva_orden.reparaciones_detail.append(
        _detalle_con_snapshot(
            detalle_id=detalle_id,
            tipo_reparacion=tipo_reparacion,
            precio=precio,
            observaciones=observaciones,
            detalle_origen_id=None,
            checkin=checkin_de(orden),
            orden=orden,
            descripcion=descripcion,
            origen_diagnostico=OrigenDiagnostico.RECEPCION,
        )
    )
    # VAL-15 y DEC-AJ-98: queda autorizado al agregarlo, si tiene precio.
    return autorizar_al_definirse(
        nueva_orden,
        detalle_ids={detalle_id},
        usuario_id=usuario.id,
        fecha=fecha,
    )


def _detalle_origen_para(
    orden: OrdenReparacion,
    detalle_origen_id: str | None,
) -> str | None:
    """Detalle origen que corresponde a un Detalle nuevo (BR-REP-019)."""
    if orden.origen is not OrigenOrden.RMA_GARANTIA_REPARACION:
        if detalle_origen_id is not None:
            raise PrecondicionInvalidaError(
                f"Un Detalle de una Orden {orden.origen.value} no tiene "
                f"Detalle origen."
            )
        return None

    posibles = orden.detalles_origen_ids
    if detalle_origen_id is not None:
        if detalle_origen_id not in posibles:
            raise PrecondicionInvalidaError(
                f"{detalle_origen_id} no es un Detalle origen identificado "
                f"para la Orden {orden.id}."
            )
        return detalle_origen_id
    if len(posibles) != 1:
        raise PrecondicionInvalidaError(
            f"La Orden {orden.id} tiene {len(posibles)} Detalles origen: "
            f"hay que indicar a cual corresponde el Detalle nuevo."
        )
    return posibles[0]


# Condiciones del circuito de recursos: son las unicas que PROC-REP-080
# reevalua. Otra causa de bloqueo (REQUIERE_DEFINICION, EXC-REP-004) no se
# pisa.
_CONDICIONES_DE_RECURSOS = (
    CondicionReparacionDetail.SIN_BLOQUEO,
    CondicionReparacionDetail.BLOQUEADO_POR_RECURSOS,
)


def _evaluable(orden: OrdenReparacion, detalle: ReparacionDetail) -> bool:
    """PROC-REP-080 evalua el Detalle: pendiente, de recursos, autorizado."""
    return (
        detalle.estado is EstadoReparacionDetail.DEFINIDO
        and detalle.condicion in _CONDICIONES_DE_RECURSOS
        and not pendiente_de_autorizacion(orden, detalle)
    )


def _faltantes_para_factibilidad(
    orden: OrdenReparacion,
    detalle: ReparacionDetail,
    insumos: Sequence[Insumo],
    insumos_previstos: Sequence[TipoReparacionInsumos],
    reservas_externas: Mapping[str, Decimal],
    requisitos: RequisitosInsumo | None = None,
) -> list[str]:
    """La pregunta de PROC-REP-080 para UN Detalle: que insumos faltan hoy.

    Un override vigente (EXC-REP-002) la responde de antemano: nada, el
    override persiste (BR-REP-003).

    DEC-AJ-14: los previstos concretos y las piezas elegidas como siempre;
    un requisito sin pieza elegida falta solo si ninguna pieza elegible
    tiene disponible suficiente (punto 1 de la resolucion de 11.1).
    """
    if tiene_override_factibilidad(orden, detalle.id):
        return []
    return faltantes_con_requisitos(
        orden,
        detalle,
        insumos=insumos,
        insumos_previstos=insumos_previstos,
        reservas_externas=reservas_externas,
        requisitos=requisitos,
    )


def faltantes_de_detalles_bloqueados(
    orden: OrdenReparacion,
    *,
    insumos: Sequence[Insumo],
    insumos_previstos: Sequence[TipoReparacionInsumos],
    reservas_externas: Mapping[str, Decimal] | None = None,
    requisitos: RequisitosInsumo | None = None,
) -> dict[str, list[str]]:
    """PROC-REP-080 como consulta, solo de los Detalles bloqueados.

    Por cada Detalle bloqueado por recursos, sus faltantes con el stock y
    las reservas actuales (lista vacia: ya tiene recursos). No modifica la
    Orden ni registra pasos: sirve para decidir si revalidar cambia algo.
    """
    ajenas = reservas_externas or {}
    detalles = {detalle.id: detalle for detalle in orden.reparaciones_detail}
    return {
        detalle_id: _faltantes_para_factibilidad(
            orden,
            detalles[detalle_id],
            insumos,
            insumos_previstos,
            ajenas,
            requisitos,
        )
        for detalle_id in detalles_bloqueados_por_recursos(orden)
    }


def hay_detalles_para_factibilidad(orden: OrdenReparacion) -> bool:
    """Algun Detalle puede evaluarse en PROC-REP-080.

    False cuando los unicos Detalles por evaluar esperan la autorizacion
    del cliente (BR-REP-028): no se evalua su factibilidad hasta que se
    autoricen.
    """
    return any(
        _evaluable(orden, detalle) for detalle in orden.reparaciones_detail
    )


def validar_factibilidad_detalles(
    orden: OrdenReparacion,
    *,
    insumos: Sequence[Insumo],
    insumos_previstos: Sequence[TipoReparacionInsumos],
    fecha: datetime,
    reservas_externas: Mapping[str, Decimal] | None = None,
    detalle_ids: Collection[str] | None = None,
    registrar_faltantes: bool = True,
    requisitos: RequisitosInsumo | None = None,
) -> tuple[OrdenReparacion, bool]:
    """PROC-REP-080 -> 090 [-> 100 por Detalle]: factibilidad POR Detalle.

    BR-REP-002: cada Detalle DEFINIDO se evalua por separado contra la
    disponibilidad actual (``stock_fisico`` menos reservas propias y
    ajenas) y su ``condicion`` pasa a ``SIN_BLOQUEO`` o a
    ``BLOQUEADO_POR_RECURSOS`` -en cada ejecucion, asi que un Detalle
    bloqueado puede volver a desbloquearse-. Un Detalle sin recursos NO
    bloquea a los demas.

    El ``bool`` devuelto significa **hay al menos un Detalle trabajable**
    (PROC-REP-090), no "todos son factibles". Con uno trabajable 090 es
    "Si" y la Orden puede habilitarse aunque otros sigan bloqueados. Con
    ninguno, 090 es "Ninguno trabajable" y se registra PROC-REP-100 por
    cada Detalle bloqueado con SUS faltantes; la Orden queda en
    PROC-REP-100 (frontera de EXC-REP-001/002): no se encadena 110/120.

    Solo CONSULTA: no reserva, no genera movimientos y no toca el stock.
    La reserva real ocurre recien en PROC-REP-185 (BR-REP-006).

    Un Detalle pendiente de autorizacion del cliente (BR-REP-028) no se
    evalua ni cuenta como trabajable. ``detalle_ids`` limita la evaluacion
    a esos Detalles -los recien autorizados-: los demas conservan su
    condicion. ``registrar_faltantes=False`` es para una Orden ya
    habilitada: 090 no lleva a 100 sino de vuelta a PROC-REP-211, que
    compone el caller (V1.4).
    """
    ajenas = reservas_externas or {}

    if not orden.reparaciones_detail:
        raise PrecondicionInvalidaError(
            "No se puede validar factibilidad sin Detalles de Reparacion."
        )

    nueva_orden = orden.model_copy(deep=True)

    faltantes_por_detalle: dict[str, list[str]] = {}
    for detalle in nueva_orden.reparaciones_detail:
        if not _evaluable(nueva_orden, detalle):
            continue
        if detalle_ids is not None and detalle.id not in detalle_ids:
            continue
        faltantes = _faltantes_para_factibilidad(
            nueva_orden,
            detalle,
            insumos,
            insumos_previstos,
            ajenas,
            requisitos,
        )
        if faltantes:
            detalle.condicion = (
                CondicionReparacionDetail.BLOQUEADO_POR_RECURSOS
            )
            faltantes_por_detalle[detalle.id] = faltantes
        else:
            detalle.condicion = CondicionReparacionDetail.SIN_BLOQUEO

    hay_trabajable = any(
        es_trabajable(nueva_orden, detalle)
        for detalle in nueva_orden.reparaciones_detail
    )

    bloqueados = (
        "; ".join(
            f"{detalle_id} [{', '.join(faltantes)}]"
            for detalle_id, faltantes in faltantes_por_detalle.items()
        )
        or None
    )
    nueva_orden = registrar_paso(
        nueva_orden,
        process_id="PROC-REP-080",
        accion="VALIDAR_FACTIBILIDAD",
        fecha=fecha,
        observacion=f"Bloqueados: {bloqueados}" if bloqueados else None,
    )
    nueva_orden = registrar_paso(
        nueva_orden,
        process_id="PROC-REP-090",
        accion="EXISTE_DETALLE_TRABAJABLE",
        fecha=fecha,
        observacion="Si" if hay_trabajable else "Ninguno trabajable",
    )
    if hay_trabajable or not registrar_faltantes:
        return nueva_orden, hay_trabajable

    for detalle_id, faltantes in faltantes_por_detalle.items():
        nueva_orden = registrar_paso(
            nueva_orden,
            process_id="PROC-REP-100",
            accion="REGISTRAR_ADVERTENCIA_DE_FALTANTE",
            fecha=fecha,
            reparacion_detail_id=detalle_id,
            observacion=f"Faltantes: {', '.join(faltantes)}",
        )
    return nueva_orden, False


_TERMINALES = (
    EstadoReparacionDetail.COMPLETO,
    EstadoReparacionDetail.CANCELADO,
)


def control_tecnico_completo(orden: OrdenReparacion) -> bool:
    """Todos los Detalles vigentes tienen el control APROBADO.

    Los CANCELADO no se controlan (no se hicieron). Hace falta al menos un
    Detalle aprobado: una Orden toda cancelada no llega a REPARACION_LISTA.
    """
    vigentes = [
        detalle
        for detalle in orden.reparaciones_detail
        if detalle.estado is not EstadoReparacionDetail.CANCELADO
    ]
    return bool(vigentes) and all(
        detalle.control_estado is EstadoControl.APROBADO
        for detalle in vigentes
    )


def pendiente_de_retrabajo(detalle: ReparacionDetail) -> bool:
    """El Detalle fue reabierto por un control rechazado y no se rehizo.

    Se deriva de ``controles`` (el ultimo registrado es un rechazo) y del
    estado: deja de estar pendiente cuando el retrabajo termina (COMPLETO),
    aunque su nuevo control todavia no se haya hecho.
    """
    return (
        detalle.estado
        in (
            EstadoReparacionDetail.DEFINIDO,
            EstadoReparacionDetail.EN_PROGRESO,
        )
        and bool(detalle.controles)
        and detalle.controles[-1].resultado is ResultadoControl.RECHAZADO
    )


def _exigir_orden_en_control(orden: OrdenReparacion) -> None:
    """PROC-REP-220 se alcanza con la Orden entera terminal (BR-REP-012).

    Todos sus Detalles COMPLETO o CANCELADO y al menos uno COMPLETO, sin
    Ejecucion activa: el mismo requisito que ``resolver_situacion_orden``
    exige para clasificar ``COMPLETA``. No alcanza con que el Detalle
    puntual este COMPLETO si todavia queda otro DEFINIDO o EN_PROGRESO.
    """
    if not orden.reparaciones_detail:
        raise PrecondicionInvalidaError("No hay Detalles que controlar.")
    if any(
        ejecucion.estado is EstadoEjecucion.EN_PROGRESO
        for ejecucion in orden.ejecuciones
    ):
        raise PrecondicionInvalidaError(
            "No se puede controlar con una Ejecucion activa."
        )
    if any(
        detalle.estado not in _TERMINALES
        for detalle in orden.reparaciones_detail
    ):
        raise PrecondicionInvalidaError(
            "El control tecnico (PROC-REP-220) solo se alcanza cuando "
            "todos los Detalles de la Orden estan terminados (COMPLETO o "
            "CANCELADO)."
        )
    if not any(
        detalle.estado is EstadoReparacionDetail.COMPLETO
        for detalle in orden.reparaciones_detail
    ):
        raise PrecondicionInvalidaError(
            "No hay trabajo realizado que controlar: todos los Detalles "
            "estan CANCELADO."
        )


def _detalle_a_controlar(
    orden: OrdenReparacion,
    detalle_id: str,
) -> ReparacionDetail:
    """El Detalle existe, se realizo y su control sigue pendiente (E14)."""
    detalle = next(
        (d for d in orden.reparaciones_detail if d.id == detalle_id), None
    )
    if detalle is None:
        raise EntidadNoEncontradaError(
            f"La Orden no tiene el Detalle {detalle_id}"
        )
    if detalle.estado is EstadoReparacionDetail.CANCELADO:
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle_id} esta CANCELADO: no se controla."
        )
    if detalle.control_estado is EstadoControl.APROBADO:
        raise PrecondicionInvalidaError(
            f"El Detalle {detalle_id} ya fue aprobado por "
            f"{detalle.control_usuario_id} el {detalle.control_fecha}: un "
            "control registrado no se vuelve a escribir."
        )
    return detalle


def _ultima_ejecucion_completada(
    orden: OrdenReparacion,
    detalle_id: str,
) -> str | None:
    """La Ejecucion cuyo resultado se controla ahora."""
    completadas = [
        ejecucion.id
        for ejecucion in orden.ejecuciones
        if ejecucion.reparacion_detail_id == detalle_id
        and ejecucion.estado is EstadoEjecucion.COMPLETADO
    ]
    return completadas[-1] if completadas else None


def aprobar_control_tecnico(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    fecha: datetime,
    detalle_id: str | None = None,
    observaciones: str | None = None,
) -> OrdenReparacion:
    """PROC-REP-220 -> PROC-REP-230: Recepcion aprueba (BR-REP-008).

    PROC-REP-220 solo se alcanza con la Orden entera terminal
    (``_exigir_orden_en_control``), con o sin ``detalle_id``.

    Recepcion controla la Orden completa pero aprueba Detalle por
    Detalle (Multi-Detalle): con ``detalle_id`` aprueba unicamente ese
    Detalle; sin ``detalle_id`` aprueba de una vez todos los que todavia
    tienen el control PENDIENTE. El rechazo es
    ``rechazar_control_tecnico`` (PROC-REP-235).

    E14: una aprobacion registrada no se vuelve a escribir. Aprobar un
    Detalle ya APROBADO es un conflicto, y la aprobacion en bloque no toca
    los ya aprobados. Cada aprobacion agrega un registro a
    ``ReparacionDetail.controles`` -con la Ejecucion que se controlo- y
    nunca reemplaza uno anterior: aprobar despues de un retrabajo es un
    control nuevo.

    No cambia el estado tecnico del Detalle: sigue COMPLETO. La
    aprobacion es otra dimension y vive en ``control_estado``.

    PROC-REP-230 ("todos los Detalles fueron aprobados") solo se
    registra con "Si" cuando, despues de esta aprobacion, todos los
    Detalles vigentes (no CANCELADO) quedan APROBADO. Una aprobacion
    parcial no registra PROC-REP-230: la decision todavia no se tomo. El
    caller (``application.cierre.aprobar_control``) sigue el mismo
    criterio para PROC-REP-245/240.

    PROC-REP-220 es ACT-RECEP: el control lo hace Recepcion, no el
    tecnico que ejecuto el trabajo.
    """
    validar_actor(usuario, permisos.CONTROL_TECNICO)
    _exigir_orden_en_control(orden)

    if detalle_id is not None:
        _detalle_a_controlar(orden, detalle_id)
        objetivo_ids = {detalle_id}
    else:
        objetivo_ids = {
            detalle.id
            for detalle in orden.reparaciones_detail
            if detalle.estado is EstadoReparacionDetail.COMPLETO
            and detalle.control_estado is EstadoControl.PENDIENTE
        }
        if not objetivo_ids:
            raise PrecondicionInvalidaError(
                "No queda ningun Detalle con el control pendiente: un "
                "control registrado no se vuelve a escribir."
            )

    nueva_orden = registrar_paso(
        orden,
        process_id="PROC-REP-220",
        accion="REALIZAR_CONTROL_TECNICO",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle_id,
        observacion=observaciones,
    )
    for detalle in nueva_orden.reparaciones_detail:
        if detalle.id in objetivo_ids:
            detalle.control_estado = EstadoControl.APROBADO
            detalle.control_usuario_id = usuario.id
            detalle.control_fecha = fecha
            detalle.control_observaciones = observaciones
            detalle.controles.append(
                RegistroControlTecnico(
                    resultado=ResultadoControl.APROBADO,
                    usuario_id=usuario.id,
                    fecha=fecha,
                    observaciones=observaciones,
                    ejecucion_id=_ultima_ejecucion_completada(
                        nueva_orden, detalle.id
                    ),
                )
            )

    if not control_tecnico_completo(nueva_orden):
        # Todavia falta controlar otro Detalle: eso NO es PROC-REP-230 =
        # "No" -ese resultado es un rechazo (PROC-REP-235)-. No se
        # registra la decision hasta que de verdad se tome.
        return nueva_orden

    return registrar_paso(
        nueva_orden,
        process_id="PROC-REP-230",
        accion="TODOS_LOS_DETALLES_APROBADOS",
        fecha=fecha,
        usuario_id=usuario.id,
        observacion="Si",
    )


def rechazar_control_tecnico(
    orden: OrdenReparacion,
    *,
    detalle_id: str,
    usuario: Usuario,
    motivo: str,
    fecha: datetime,
) -> OrdenReparacion:
    """PROC-REP-220 -> 230 ("No") -> 235: Recepcion rechaza UN Detalle.

    BR-REP-008 / ACT-RECEP. Mismas precondiciones que la aprobacion (Orden
    terminal, Detalle COMPLETO con el control pendiente) mas un motivo
    obligatorio. PROC-REP-235 identifica el Detalle a retrabajar: vuelve a
    PENDIENTE (DEFINIDO) y su control vigente vuelve a PENDIENTE; el
    rechazo queda en ``controles`` con la Ejecucion rechazada. Solo se
    reabre ESE Detalle: los aprobados siguen aprobados y los demas no se
    tocan.

    No crea una Ejecucion ni reserva insumos: el retrabajo es una
    Ejecucion NUEVA que el tecnico inicia despues (PROC-REP-185, que
    vuelve a validar el stock). Las Ejecuciones y movimientos anteriores
    se conservan. Que sigue lo decide el resolver (PROC-REP-211), que
    compone el caller (``application.cierre.rechazar_control``).
    """
    validar_actor(usuario, permisos.CONTROL_TECNICO)
    if not motivo.strip():
        raise PrecondicionInvalidaError(
            "El rechazo del control exige un motivo (BR-REP-008)."
        )
    _exigir_orden_en_control(orden)
    _detalle_a_controlar(orden, detalle_id)

    motivo = motivo.strip()
    ejecucion_id = _ultima_ejecucion_completada(orden, detalle_id)

    nueva_orden = registrar_paso(
        orden,
        process_id="PROC-REP-220",
        accion="REALIZAR_CONTROL_TECNICO",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle_id,
        observacion=f"Rechazado: {motivo}",
    )
    nueva_orden = registrar_paso(
        nueva_orden,
        process_id="PROC-REP-230",
        accion="TODOS_LOS_DETALLES_APROBADOS",
        fecha=fecha,
        usuario_id=usuario.id,
        observacion="No",
    )
    nueva_orden = registrar_paso(
        nueva_orden,
        process_id="PROC-REP-235",
        accion="IDENTIFICAR_DETALLES_A_RETRABAJAR",
        fecha=fecha,
        usuario_id=usuario.id,
        reparacion_detail_id=detalle_id,
        observacion=f"Retrabajo: {motivo}",
    )

    detalle = next(
        d for d in nueva_orden.reparaciones_detail if d.id == detalle_id
    )
    detalle.controles.append(
        RegistroControlTecnico(
            resultado=ResultadoControl.RECHAZADO,
            usuario_id=usuario.id,
            fecha=fecha,
            observaciones=motivo,
            ejecucion_id=ejecucion_id,
        )
    )
    detalle.estado = EstadoReparacionDetail.DEFINIDO
    detalle.control_estado = EstadoControl.PENDIENTE
    detalle.control_usuario_id = None
    detalle.control_fecha = None
    detalle.control_observaciones = None
    return nueva_orden


def calcular_puntaje(
    orden: OrdenReparacion,
    *,
    fecha: datetime,
) -> OrdenReparacion:
    """PROC-REP-245: consolida el puntaje total de la Orden.

    NO acredita el puntaje de cada Detalle por primera vez: ese puntaje
    ya existe desde que ESE Detalle fue aprobado en el control tecnico
    (PROC-REP-220, BR-REP-009), y ``OrdenReparacion.puntaje_total`` ya
    lo refleja -es un computed field que suma los Detalles con control
    APROBADO, incluso antes de que la Orden entera complete su
    control-. Este
    service solo registra que la consolidacion final ocurrio, llamado
    unicamente cuando el control tecnico completo de la Orden ya
    termino (``application.cierre.aprobar_control``), justo antes de
    ``marcar_reparacion_lista``. No persiste ningun total propio.

    La distribucion del puntaje entre varios tecnicos sigue pendiente en
    V1.3 y no se asume aqui.
    """
    aprobados = [
        detalle
        for detalle in orden.reparaciones_detail
        if detalle.control_estado is EstadoControl.APROBADO
    ]
    if not aprobados:
        raise PrecondicionInvalidaError(
            "No hay Detalles aprobados a los que calcular puntaje."
        )

    return registrar_paso(
        orden,
        process_id="PROC-REP-245",
        accion="CONSOLIDAR_PUNTAJE",
        fecha=fecha,
        observacion=str(orden.puntaje_total),
    )
