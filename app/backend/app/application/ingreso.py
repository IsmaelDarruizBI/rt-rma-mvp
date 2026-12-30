"""Tramo de Recepcion: ingreso del equipo y definicion de la reparacion.

Comandos, uno por intencion humana de ACT-RECEP:

    crear_orden          PROC-REP-010 -> 030 -> 040
    definir_reparacion   agrega UN Detalle: PROC-REP-045 (Si, una vez)
                         -> 070
    enviar_a_revision    PROC-REP-045 (No) -> 055 -> 050 -> 060 si
                         corresponde (VAR-REP-001/002); en CLIENTE_EXTERNO
                         confirma la custodia con el comprobante de
                         recepcion (DEC-AJ-05)
    definir_reparacion_desde_revision
                         agrega UN Detalle: PROC-REP-068 (Si, una vez)
                         -> 075
    finalizar_definicion cierra la carga de Detalles: [050 -> 060 si
                         todavia no se evaluo el comprobante] -> 080 ->
                         090 -> 140 | 100
    finalizar_sin_reparacion
                         PROC-REP-068 (No) -> 069 (SIN_REPARACION)
    iniciar_garantia_rma PROC-REP-035 (1..N Detalles origen) -> 040 ->
                         045 (No) -> 055 -> 050 -> 060 (HP-REP-003)

Agregar un Detalle y finalizar la definicion son intenciones distintas:
agregar nunca genera comprobante, valida factibilidad ni habilita. Dentro
de cada comando, los nodos ACT-SYSTEM y las decisiones que siguen se
encadenan sin volver a preguntar.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal

from app.domain.models import (
    TIPO_REPARACION_OTROS,
    Cliente,
    DatosRecepcion,
    Equipo,
    EstadoWorkflow,
    OrdenReparacion,
    TipoReparacion,
)
from app.services import (
    ROLES_EXCEPCION_GARANTIA,
    PrecondicionInvalidaError,
    ResultadoEvaluacionOrden,
    cargar_reservas_externas,
    cliente_para_orden,
    confirmar_recepcion_fisica,
    contenido_comprobante_ingreso,
    crear_orden_cliente_externo,
    crear_orden_garantia_rma,
    crear_orden_rt_interno,
    definir_reparacion_detail,
    definir_reparacion_detail_luego_revision,
    detalles_pendientes_de_autorizacion,
    emitir_comprobante_ingreso,
    evaluar_situacion_orden,
    exigir_definicion_finalizable,
    exigir_fuera_del_ingreso_inicial,
    exigir_imei_coherente,
    faltantes_para_recepcion,
    generar_comprobante_recepcion,
    habilitar_o_reevaluar,
    hay_detalles_para_factibilidad,
    marcar_orden_en_revision,
    marcar_pendiente_autorizacion,
    permisos,
    recepcion_con_el_comprobante,
    registrar_finalizacion_sin_reparacion,
    requiere_autorizacion_cliente,
    tipo_reparacion_otros,
    validar_actor,
    validar_factibilidad_detalles,
)
from app.services.exceptions import GarantiaVencidaError
from app.services.precio_trabajo import PrecioManual
from app.services.reparaciones import (
    agregar_trabajo_recepcion,
    definicion_tecnica_iniciada,
)
from app.services.revisiones import (
    revision_tecnica_realizada,
    solo_trabajos_de_recepcion,
)
from app.services.workflow import registrar_paso

from .autorizacion_cliente import continuar_si_se_autorizaron
from .catalogo_equipos import equipo_desde_catalogo
from .clientes import con_datos_vigentes
from .cola import encolar_si_ingreso_automatico
from .contexto import ApplicationContext
from .documentos import (
    contexto_documentos,
    emitir_comprobante_recepcion_inicial,
)
from .identidad import validar_equipo_del_ingreso
from .identificadores import siguiente_detalle_id, siguiente_orden_id
from .modificacion import orden_para_modificar
from .operativa import parametros_garantia
from .piezas import conciliar, requisitos_de_insumo


def crear_orden(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    cliente: Cliente,
    equipo: Equipo,
    datos_recepcion: DatosRecepcion | None = None,
    cliente_reutilizado: bool = False,
    trabajo_inicial: str | None = None,
    trabajo_inicial_precio: Decimal | None = None,
    trabajo_inicial_motivo: str | None = None,
    es_garantia: bool = False,
) -> OrdenReparacion:
    """Ingreso de un equipo de CLIENTE_EXTERNO (PROC-REP-010/030/040).

    La Orden nace en REQUERIMIENTO y sin Detalles: el proceso continua
    cuando Recepcion define la reparacion. Los datos del ingreso (estado
    fisico, accesorios, observaciones) quedan registrados, con la
    recepcion fisica pendiente de confirmar.

    La numeracion se calcula sobre lo persistido, asi que se asigna
    dentro de la seccion critica: dos altas simultaneas no pueden
    quedarse con el mismo ``OR-XXXXXX``. Por la misma razon ahi se
    comprueba el DNI del cliente (UAT-010): dos altas simultaneas no
    pueden crear dos clientes con el mismo DNI. ``cliente_reutilizado``:
    viene el ID de un cliente conocido (con sus datos, quiza corregidos).
    Un equipo elegido del catalogo de Ventas (``tipo_producto_id``) toma
    sus caracteristicas comerciales de la copia local del catalogo.
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    equipo = equipo_desde_catalogo(contexto, equipo)
    # VAL-21 (DEC-AJ-30): la Orden de Cliente Externo se crea sin trabajos;
    # se agregan despues, desde la Orden («+ Trabajo»).
    if trabajo_inicial:
        raise PrecondicionInvalidaError(
            "La Orden de Cliente Externo se crea sin trabajos: se agregan "
            "despues, desde la Orden («+ Trabajo»)."
        )

    # DEC-AJ-06: «IMEI no disponible» deja el IMEI vacio.
    exigir_imei_coherente(equipo, datos_recepcion)

    with contexto.transaccion():
        orden = nueva_orden_cliente_externo(
            contexto,
            usuario=usuario,
            fecha=fecha,
            cliente=cliente,
            equipo=equipo,
            datos_recepcion=datos_recepcion,
            cliente_reutilizado=cliente_reutilizado,
            es_garantia=es_garantia,
        )
        contexto.ordenes.guardar(orden)

    return orden


def nueva_orden_cliente_externo(
    contexto: ApplicationContext,
    *,
    usuario,
    fecha: datetime,
    cliente: Cliente,
    equipo: Equipo,
    datos_recepcion: DatosRecepcion | None,
    cliente_reutilizado: bool,
    es_garantia: bool = False,
) -> OrdenReparacion:
    """La Orden recien creada, en memoria, dentro de la transaccion del
    comando (que la guarda). ``equipo`` ya completado desde el catalogo.
    ``es_garantia``: REQ024, informativo."""
    # DEC-MI-11: reusar una identidad exige el mismo IMEI o serie.
    validar_equipo_del_ingreso(contexto, equipo)
    cliente = cliente_para_orden(
        # Sin DNI no hay con quien compararlo (cliente_para_orden).
        contexto.ordenes.listar_por_dni_cliente(cliente.dni)
        if cliente.dni is not None
        else [],
        cliente=cliente,
        reutilizado=cliente_reutilizado,
        # VAL-38: tambien los Clientes registrados sin Ordenes.
        registrados=contexto.ordenes.clientes_por_dni(cliente.dni)
        if cliente.dni is not None
        else (),
    )
    orden = crear_orden_cliente_externo(
        orden_id=siguiente_orden_id(contexto.ordenes),
        cliente=cliente,
        equipo=equipo,
        usuario=usuario,
        fecha=fecha,
        datos_recepcion=datos_recepcion,
        parametros_garantia=parametros_garantia(contexto),
        es_garantia=es_garantia,
    )
    # DEC-AJ-14: la pieza de los requisitos con una sola compatible.
    orden = conciliar(contexto, orden, usuario_id=usuario.id, fecha=fecha)
    return orden


def _tipo_inicial(
    contexto: ApplicationContext,
    tipo_reparacion_id: str | None,
    precio: Decimal | None = None,
    motivo: str | None = None,
) -> tuple[TipoReparacion, PrecioManual | None] | None:
    """DEC-UX-04: el Tipo del trabajo inicial, con las mismas validaciones
    que al agregar un Detalle. «Otros» necesita descripcion y precio: se
    carga en la Orden. DEC-AJ-12: el precio es el del Tipo para el modelo
    elegido en el mismo alta; sin el, un precio manual autorizado (con
    motivo) o el precio pendiente."""
    if not tipo_reparacion_id:
        return None
    if tipo_reparacion_id == TIPO_REPARACION_OTROS:
        raise PrecondicionInvalidaError(
            "«Otros» se agrega desde la Orden, con su descripcion y precio."
        )
    return tipo_para_detalle(contexto, tipo_reparacion_id, precio, motivo)


def _con_trabajo_inicial(
    orden: OrdenReparacion,
    inicial: tuple[TipoReparacion, PrecioManual | None] | None,
    usuario,
    fecha: datetime,
) -> OrdenReparacion:
    """DEC-UX-04: agrega el primer Detalle con el MISMO servicio que
    ``definir_reparacion`` (evaluacion tecnica, autorizacion y estados
    iguales), dentro de la transaccion del alta: si falla, no queda ni la
    Orden ni el Detalle."""
    if inicial is None:
        return orden
    tipo, manual = inicial
    return definir_reparacion_detail(
        orden,
        detalle_id=siguiente_detalle_id(orden),
        tipo_reparacion=tipo,
        usuario=usuario,
        fecha=fecha,
        precio_manual=manual,
    )


def crear_orden_rt(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    equipo: Equipo,
    referencia_rt: str,
    datos_recepcion: DatosRecepcion | None = None,
    trabajo_inicial: str | None = None,
    trabajo_inicial_precio: Decimal | None = None,
    trabajo_inicial_motivo: str | None = None,
    producto_rt_id: str | None = None,
    es_garantia: bool = False,
) -> OrdenReparacion:
    """Ingreso de un equipo RT_INTERNO (PROC-REP-010/020/040, HP-REP-002).

    VAL-09 (DEC-AJ-20): con ``producto_rt_id`` la Orden queda vinculada al
    Producto de Gestion RT desde el que se crea; dentro de la misma
    transaccion se verifica que no tenga otra Orden activa (DEC-RT-02).

    Analoga a ``crear_orden`` pero sin Cliente: el equipo es de Rosario
    Tecno. El resto del recorrido -definir la reparacion, factibilidad,
    habilitar- es exactamente el mismo comando (``definir_reparacion``):
    la diferencia por Origen queda contenida en los services, no
    duplicada aqui.
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    equipo = equipo_desde_catalogo(contexto, equipo)
    tipo_inicial = _tipo_inicial(
        contexto,
        trabajo_inicial,
        trabajo_inicial_precio,
        trabajo_inicial_motivo,
    )
    exigir_imei_coherente(equipo, datos_recepcion)

    with contexto.transaccion():
        validar_equipo_del_ingreso(contexto, equipo)
        if producto_rt_id is not None:
            exigir_producto_rt_sin_orden_activa(contexto, producto_rt_id)
        orden = crear_orden_rt_interno(
            orden_id=siguiente_orden_id(contexto.ordenes),
            equipo=equipo,
            referencia_rt=referencia_rt,
            usuario=usuario,
            fecha=fecha,
            datos_recepcion=datos_recepcion,
            parametros_garantia=parametros_garantia(contexto),
            es_garantia=es_garantia,
        )
        if producto_rt_id is not None:
            orden = orden.model_copy(update={"producto_rt_id": producto_rt_id})
        orden = _con_trabajo_inicial(orden, tipo_inicial, usuario, fecha)
        # DEC-AJ-14: la pieza de los requisitos con una sola compatible.
        orden = conciliar(contexto, orden, usuario_id=usuario.id, fecha=fecha)
        contexto.ordenes.guardar(orden)

    return orden


class OrdenActivaDelProductoError(PrecondicionInvalidaError):
    """VAL-09: el Producto RT ya tiene una Orden activa vinculada."""

    codigo = "ORDEN_ACTIVA_PRODUCTO_RT"


def orden_activa(orden: OrdenReparacion) -> bool:
    """Ni cerrada ni cancelada (DEC-RT-02)."""
    return (
        not orden.esta_cerrada
        and orden.estado_workflow is not EstadoWorkflow.CANCELADA
    )


def exigir_producto_rt_sin_orden_activa(
    contexto: ApplicationContext, producto_rt_id: str
) -> None:
    activas = [
        orden.id
        for orden in contexto.ordenes.listar_por_producto_rt(producto_rt_id)
        if orden_activa(orden)
    ]
    if activas:
        raise OrdenActivaDelProductoError(
            f"El Producto RT {producto_rt_id} ya tiene la Orden activa "
            f"{', '.join(activas)}: se sigue en esa Orden."
        )


def tipo_para_detalle(
    contexto: ApplicationContext,
    tipo_reparacion_id: str,
    precio: Decimal | None,
    motivo: str | None = None,
) -> tuple[TipoReparacion, PrecioManual | None]:
    """El Tipo del catalogo, o el de "Otros" con su precio manual.

    En "Otros" el precio es el que carga Recepcion; sin precio queda
    pendiente de definicion (P-50, DEC-AJ-96). En un Tipo de catalogo
    (DEC-AJ-12) un precio informado es un pedido de precio manual con
    motivo: ``resolver_precio`` lo admite solo si falta el precio de
    catalogo para el modelo y el actor tiene ``PRECIO_MANUAL``.
    """
    if tipo_reparacion_id == TIPO_REPARACION_OTROS:
        if (motivo or "").strip():
            raise PrecondicionInvalidaError(
                "Una reparacion «Otros» lleva su descripcion, no un motivo "
                "de precio manual."
            )
        return tipo_reparacion_otros(precio), None
    tipo = contexto.catalogos.obtener_tipo_reparacion(tipo_reparacion_id)
    return tipo, precio_manual_de(precio, motivo)


def precio_manual_de(
    precio: Decimal | None, motivo: str | None
) -> PrecioManual | None:
    """El pedido de precio manual (DEC-AJ-12) que trae un comando, si trae."""
    if precio is None:
        if (motivo or "").strip():
            raise PrecondicionInvalidaError(
                "El motivo acompana a un precio manual: falta el precio."
            )
        return None
    return PrecioManual(precio=precio, motivo=motivo or "")


def definir_reparacion(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    tipo_reparacion_id: str,
    observaciones: str | None = None,
    descripcion: str | None = None,
    precio: Decimal | None = None,
    precio_motivo: str | None = None,
) -> OrdenReparacion:
    """Recepcion AGREGA un Detalle de la reparacion (Multi-Detalle).

    Registra PROC-REP-045 ("Si", solo con el primer Detalle) -> 070, con
    el precio snapshot del Tipo. Una sola intencion: no genera el
    comprobante, no valida factibilidad ni habilita la Orden. La Orden
    sigue en REQUERIMIENTO, lista para recibir otro Detalle o para que
    Recepcion finalice la definicion (``finalizar_definicion``).
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    tipo, manual = tipo_para_detalle(
        contexto, tipo_reparacion_id, precio, precio_motivo
    )
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        orden = definir_reparacion_detail(
            orden,
            detalle_id=siguiente_detalle_id(orden),
            tipo_reparacion=tipo,
            usuario=usuario,
            fecha=fecha,
            observaciones=observaciones,
            descripcion=descripcion,
            precio_manual=manual,
        )
        orden = conciliar(contexto, orden, usuario_id=usuario.id, fecha=fecha)
        contexto.ordenes.guardar(orden)
    return orden


def agregar_trabajo_por_recepcion(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    tipo_reparacion_id: str,
    observaciones: str | None = None,
    descripcion: str | None = None,
    precio: Decimal | None = None,
    precio_motivo: str | None = None,
) -> OrdenReparacion:
    """VAL-07 (DEC-AJ-19): Recepcion agrega un trabajo a una Orden creada.

    EN_REVISION con la definicion abierta (tambien sin trabajos, «lo define
    el tecnico») o, en Cliente Externo, con la definicion cerrada y antes de
    que la reparacion este lista. VAL-15 (DEC-AJ-23): en Cliente Externo el
    trabajo queda autorizado al agregarlo (si tiene precio); con la carga
    cerrada sigue a su factibilidad y a la habilitacion como tras una
    decision registrada. No reserva: eso ocurre al iniciar (PROC-REP-185),
    despues de la evaluacion tecnica (BR-REP-035).
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    tipo, manual = tipo_para_detalle(
        contexto, tipo_reparacion_id, precio, precio_motivo
    )
    fecha = contexto.ahora()

    with (
        contexto.transaccion(),
        orden_para_modificar(contexto, orden_id) as anterior,
    ):
        orden = agregar_trabajo_recepcion(
            anterior,
            detalle_id=siguiente_detalle_id(anterior),
            tipo_reparacion=tipo,
            usuario=usuario,
            fecha=fecha,
            observaciones=observaciones,
            descripcion=descripcion,
            precio_manual=manual,
        )
        orden = conciliar(contexto, orden, usuario_id=usuario.id, fecha=fecha)
        # VAL-15 y DEC-AJ-98: con la carga cerrada, el trabajo autorizado
        # sigue a su factibilidad, como tras una decision registrada.
        orden = continuar_si_se_autorizaron(
            contexto, anterior, orden, usuario_id=usuario.id, fecha=fecha
        )
        contexto.ordenes.guardar(orden)
    return orden


def finalizar_definicion(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
) -> OrdenReparacion:
    """Recepcion cierra la carga de Detalles (FINALIZAR_DEFINICION).

    Exige ACT-RECEP, al menos un Detalle y la definicion todavia abierta.
    Reutiliza los services existentes, sin duplicarlos:

    - camino normal (REQUERIMIENTO): PROC-REP-050 -> 060 si corresponde y
      despues 080 -> 090 -> 140 | 100;
    - camino de revision (EN_REVISION, Detalles definidos por 075): el
      comprobante ya se evaluo antes del diagnostico, asi que va directo a
      080 -> 090 -> 140 | 100, sin regenerarlo.

    La distincion sale del historial (PROC-REP-050 ya evaluado), no de un
    flag. Si ningun Detalle es trabajable, la Orden queda en PROC-REP-100
    (EXC-REP-001/002), sin error. Persiste una sola vez.

    En CLIENTE_EXTERNO los Detalles que definio el Taller esperan la
    autorizacion de Recepcion (BR-REP-028, DEC-AJ-23): no hay factibilidad
    todavia y la Orden queda en PROC-REP-129 hasta que Recepcion la
    registre (``application.autorizacion_cliente``); los de Recepcion ya
    estan autorizados. Eso vale para el camino de revision: el ingreso
    inicial se cierra con el comprobante de ingreso
    (``application.ingreso_inicial``), nunca aca.

    VAL-18 (DEC-AJ-27): en CLIENTE_EXTERNO, finalizar completa el ingreso
    en la misma operacion: con trabajos autorizados emite una version nueva
    del comprobante de ingreso (``completar_ingreso``) y, si la Orden quedo
    habilitada, la ingresa a la cola con la prioridad predeterminada. Todo
    en memoria y en la seccion critica del inventario: se guarda una sola
    vez y, si algo falla, no queda nada a medias.
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with (
        contexto.transaccion(),
        orden_para_modificar(contexto, orden_id) as orden,
    ):
        exigir_fuera_del_ingreso_inicial(orden, "finalizar la definicion")
        exigir_definicion_finalizable(orden, usuario=usuario)

        # VAL-07: si todos los trabajos los agrego Recepcion durante la
        # revision, el tecnico decide en PROC-REP-068 al cerrar la carga.
        if (
            orden.estado_workflow is EstadoWorkflow.EN_REVISION
            and revision_tecnica_realizada(orden)
            and not definicion_tecnica_iniciada(orden)
        ):
            orden = registrar_paso(
                orden,
                process_id="PROC-REP-068",
                accion="SE_PUDO_DEFINIR_REPARACION",
                fecha=fecha,
                usuario_id=usuario.id,
                observacion="Si",
            )

        if not any(
            paso.process_id == "PROC-REP-050" for paso in orden.historial
        ):
            orden = generar_comprobante_recepcion(orden, fecha=fecha)
            orden = emitir_comprobante_recepcion_inicial(
                contexto, orden, usuario_id=usuario.id, fecha=fecha
            )
        orden = _validar_y_habilitar(contexto, orden, fecha=fecha)
        orden = completar_ingreso(
            contexto, orden, usuario=usuario, fecha=fecha
        )

        contexto.ordenes.guardar(orden)
    return orden


def completar_ingreso(
    contexto: ApplicationContext,
    orden: OrdenReparacion,
    *,
    usuario,
    fecha: datetime,
) -> OrdenReparacion:
    """VAL-18 (DEC-AJ-27): lo que completa el ingreso de CLIENTE_EXTERNO al
    finalizar la definicion, en memoria.

    1. Con algun trabajo autorizado, emite el comprobante de ingreso con
       los datos vigentes y los trabajos autorizados con sus importes: la
       primera version o, si cambio, la siguiente (la anterior se
       conserva). Sin trabajos autorizados (solo del Taller, pendientes de
       Recepcion) no hay nada que comprobar todavia.
    2. Si la Orden quedo habilitada y nunca se priorizo, entra a la cola con
       la prioridad predeterminada (``encolar_si_ingreso_automatico``). Sin
       recursos queda esperando y entra sola al revalidarlos.

    Entrar a la cola no habilita la ejecucion: la evaluacion tecnica, el
    precio, la pieza y la reserva se controlan al iniciar cada trabajo.
    Los demas Origenes no cambian.
    """
    if not requiere_autorizacion_cliente(orden):
        return orden
    contenido = contenido_comprobante_ingreso(
        orden, contexto_documentos(contexto, orden)
    )
    # P-50 (REQ007.6): tambien con trabajos de Recepcion de precio
    # pendiente (figuran con «Precio pendiente de definicion»).
    if contenido.trabajos or contenido.trabajos_precio_pendiente:
        orden, _, _ = emitir_comprobante_ingreso(
            orden,
            usuario=usuario,
            contenido=contenido,
            fecha=fecha,
            al_finalizar=True,
        )
    return encolar_si_ingreso_automatico(
        orden, fecha=fecha, usuario_id=usuario.id
    )


def _validar_y_habilitar(
    contexto: ApplicationContext,
    orden: OrdenReparacion,
    *,
    fecha: datetime,
) -> OrdenReparacion:
    """PROC-REP-080 -> 090 -> 140: factibilidad y habilitacion.

    Tambien lo usa el camino de revision (075 -> 080), la redefinicion de
    un Detalle (127 -> 080) y la revalidacion de recursos (120 -> 080); el
    comprobante ya se genero antes. La habilitacion inicial es un hito
    unico: una Orden ya habilitada sigue 090 Si -> 211 -> cola, sin
    repetir 140 ni la priorizacion (``habilitar_o_reevaluar``).

    La factibilidad es por Detalle: basta uno trabajable para habilitar.
    Si ninguno lo es (EXC-REP-001) NO es un error: la Orden queda detenida
    en PROC-REP-100 -con los Detalles BLOQUEADO_POR_RECURSOS- y el caller
    la persiste; despues se espera (110 No -> 120) y se revalida.

    Si lo unico por evaluar son Detalles pendientes de autorizacion (con
    DEC-AJ-98, los de precio pendiente o los de una Orden anterior), la
    factibilidad no corre (BR-REP-028): PROC-REP-211 deja la Orden
    esperando en PROC-REP-129 (la definicion del precio o, en una Orden
    anterior, la decision).
    """
    if not hay_detalles_para_factibilidad(
        orden
    ) and detalles_pendientes_de_autorizacion(orden):
        orden, resultado = evaluar_situacion_orden(orden, fecha=fecha)
        if (
            resultado is ResultadoEvaluacionOrden.PENDIENTE_AUTORIZACION
            and orden.current_process == "PROC-REP-211"
        ):
            # Finalizar la definicion: es aca donde se le presentan los
            # Detalles al cliente, y la Orden pasa a esperarlo. (Tras un
            # 127 la definicion ya estaba cerrada y 211 ya fue a 129.)
            orden = marcar_pendiente_autorizacion(orden, fecha=fecha)
        return orden

    orden, factible = validar_factibilidad_detalles(
        orden,
        insumos=contexto.catalogos.listar_insumos(),
        insumos_previstos=contexto.catalogos.listar_tipo_reparacion_insumos(),
        fecha=fecha,
        reservas_externas=cargar_reservas_externas(orden.id, contexto.ordenes),
        requisitos=requisitos_de_insumo(contexto),
    )
    if not factible:
        return orden

    orden = habilitar_o_reevaluar(orden, fecha=fecha)
    return encolar_si_ingreso_automatico(orden, fecha=fecha)


def enviar_a_revision(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    motivo: str | None = None,
) -> OrdenReparacion:
    """Recepcion envia una Orden sin diagnostico a revision (VAR-REP-001/002).

    PROC-REP-045 (No) -> 055 (EN_REVISION) -> 050 y, si la politica del
    Origen exige comprobante, 060. La Orden queda EN_REVISION y sin
    Detalles: el comprobante no los lista ("reparacion pendiente de
    diagnostico"). La diferencia entre VAR-REP-001 y VAR-REP-002 sale solo
    de ``PoliticaOrigen.requiere_comprobante_recepcion``.

    DEC-AJ-05 (BF-04): es el ingreso sin trabajos estandarizados. En
    CLIENTE_EXTERNO el comprobante de recepcion confirma la custodia en el
    mismo acto (``recepcion_con_el_comprobante``): exige lo mismo que
    recibir el equipo (estado fisico y la verificacion de funcionalidades,
    DEC-AJ-07) y, si falta algo, no registra nada. RT_INTERNO no cambia.
    Los trabajos los define despues el tecnico (PROC-REP-075) y el cliente
    los autoriza (PROC-REP-129).

    Un reintento (doble clic, «Crear y generar el comprobante») sobre la
    Orden ya enviada y todavia sin revisar la devuelve tal como esta.

    VAL-20 (DEC-AJ-29): es la accion explicita «Solicitar revision tecnica»
    (con su motivo); el alta ya no la ejecuta. Si la recepcion y su
    comprobante se registraron en el alta, no se repiten.
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        if _ya_enviada_a_revision(orden):
            validar_actor(usuario, permisos.ENVIAR_A_REVISION)
            return orden
        confirmar = recepcion_con_el_comprobante(orden)
        if confirmar:
            faltan = faltantes_para_recepcion(orden)
            if faltan:
                raise PrecondicionInvalidaError(
                    "Para generar el comprobante de recepcion falta: "
                    + "; ".join(faltan)
                    + "."
                )
        orden = marcar_orden_en_revision(
            orden, usuario=usuario, fecha=fecha, motivo=motivo
        )
        if confirmar:
            orden = confirmar_recepcion_fisica(
                orden, usuario=usuario, fecha=fecha
            )
        if not orden.documentos.comprobante_recepcion.generado:
            orden = generar_comprobante_recepcion(orden, fecha=fecha)
        orden = emitir_comprobante_recepcion_inicial(
            contexto, orden, usuario_id=usuario.id, fecha=fecha
        )
        contexto.ordenes.guardar(orden)
    return orden


def recibir_equipo_en_el_alta(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
) -> OrdenReparacion:
    """VAL-20 (DEC-AJ-29): el alta de CLIENTE_EXTERNO recibe el equipo.

    Confirma la recepcion fisica y genera el comprobante de recepcion
    (PROC-REP-050/060 y su version 1), en el mismo acto en que se entrega
    al cliente (BR-REP-033). La Orden sigue en REQUERIMIENTO, sin trabajos
    y sin decidir PROC-REP-045: «Requiere agregar trabajos», a cargo de
    Recepcion. No la envia a revision tecnica (eso es «Solicitar revision
    tecnica») ni crea trabajos. Al finalizar la definicion se emite el
    comprobante de ingreso (DEC-AJ-27).

    Exige lo mismo que recibir el equipo (estado fisico y verificacion,
    DEC-AJ-07); si falta algo no registra nada. Un reintento con la
    recepcion ya registrada devuelve la Orden tal como esta.
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        validar_actor(usuario, permisos.DETALLE_DEFINIR_RECEPCION)
        if (
            orden.recepcion is not None
            and orden.recepcion.confirmada
            and orden.documentos.comprobante_recepcion.generado
        ):
            return orden
        orden = recibir_en_el_alta(
            contexto, orden, usuario=usuario, fecha=fecha
        )
        contexto.ordenes.guardar(orden)
    return orden


def recibir_en_el_alta(
    contexto: ApplicationContext,
    orden: OrdenReparacion,
    *,
    usuario,
    fecha: datetime,
) -> OrdenReparacion:
    """La recepcion del alta sin trabajos (VAL-20), en memoria."""
    if not recepcion_con_el_comprobante(orden):
        raise PrecondicionInvalidaError(
            "La recepcion del equipo con su comprobante es del alta de "
            "Cliente Externo con la custodia sin decidir."
        )
    if (
        orden.estado_workflow is not EstadoWorkflow.REQUERIMIENTO
        or orden.reparaciones_detail
        or any(
            paso.process_id == "PROC-REP-045" for paso in orden.historial
        )
    ):
        raise PrecondicionInvalidaError(
            "La recepcion del alta es de una Orden recien creada, sin "
            "trabajos."
        )
    faltan = faltantes_para_recepcion(orden)
    if faltan:
        raise PrecondicionInvalidaError(
            "Para generar el comprobante de recepcion falta: "
            + "; ".join(faltan)
            + "."
        )
    orden = confirmar_recepcion_fisica(orden, usuario=usuario, fecha=fecha)
    if not orden.documentos.comprobante_recepcion.generado:
        orden = generar_comprobante_recepcion(orden, fecha=fecha)
    orden = emitir_comprobante_recepcion_inicial(
        contexto, orden, usuario_id=usuario.id, fecha=fecha
    )
    return orden


def _ya_enviada_a_revision(orden: OrdenReparacion) -> bool:
    """La Orden ya paso por «Enviar a revision» y espera la revision tecnica
    (no es una garantia RMA, que nace en revision)."""
    return (
        orden.estado_workflow is EstadoWorkflow.EN_REVISION
        and orden.orden_origen_id is None
        # VAL-07: los trabajos que agrego Recepcion no la sacan de la espera.
        and solo_trabajos_de_recepcion(orden)
        and not revision_tecnica_realizada(orden)
        and any(paso.process_id == "PROC-REP-055" for paso in orden.historial)
    )


def iniciar_garantia_rma(
    contexto: ApplicationContext,
    *,
    orden_origen_id: str,
    detalle_origen_ids: Sequence[str],
    usuario_id: str,
    datos_recepcion: DatosRecepcion | None = None,
    excepciones: Mapping[str, str] | None = None,
) -> OrdenReparacion:
    """Recepcion inicia la garantia RMA de una Orden ENTREGADA (HP-REP-003).

    Antes valida la vigencia de la garantia de cada Detalle origen
    (PROC-REP-036, DC15B): uno vencido sin su excepcion rechaza el pedido
    sin crear nada (``GarantiaVencidaError``); ``excepciones`` lleva el
    motivo de cada Detalle vencido que un usuario autorizado admite
    (VAR-REP-039, DEC-IT1-01/03).

    Una unica entrada canonica: PROC-REP-035 (1..N Detalles origen) ->
    040 -> 045 (No) -> 055 (EN_REVISION) -> 050 -> 060, y se detiene a
    esperar la revision tecnica (PROC-REP-065). La revision es obligatoria
    (BR-REP-019): no existe ningun camino que copie el Tipo del Detalle
    origen y deje la garantia habilitada.

    Devuelve la UNICA Orden NUEVA, sin Detalles propios todavia. La Orden
    origen solo se lee: no se guarda ni se modifica. El cliente vuelve a
    traer el equipo: sus datos de ingreso se registran en la Orden nueva,
    con la recepcion fisica pendiente de confirmar.
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    orden_origen = contexto.ordenes.obtener(orden_origen_id)

    try:
        with contexto.transaccion():
            orden = crear_orden_garantia_rma(
                orden_id=siguiente_orden_id(contexto.ordenes),
                orden_origen=orden_origen,
                detalle_origen_ids=list(detalle_origen_ids),
                usuario=usuario,
                fecha=fecha,
                datos_recepcion=datos_recepcion,
                zona_horaria=contexto.zona_horaria,
                excepciones=excepciones,
                parametros_garantia=parametros_garantia(contexto),
            )
            # REQ005: con los datos de hoy del cliente, no los de la copia de
            # la Orden original (al guardar volverian al registro).
            if orden.cliente is not None:
                orden.cliente = con_datos_vigentes(contexto, orden.cliente)
    except GarantiaVencidaError as rechazo:
        # DEC-MI-02: el reclamo rechazado queda registrado aparte.
        from .reclamos import registrar_reclamo_rechazado

        reclamo = registrar_reclamo_rechazado(
            contexto,
            rechazo,
            orden_origen=orden_origen,
            detalle_origen_ids=detalle_origen_ids,
            usuario_id=usuario.id,
            excepciones=excepciones,
        )
        rechazo.reclamo_id = reclamo.id if reclamo else None
        raise

    with contexto.transaccion():
        # VAR-REP-039: con excepcion la admite el usuario autorizado; el paso
        # automatico 055 que sigue no le exige ademas ser Recepcion.
        orden = marcar_orden_en_revision(
            orden,
            usuario=usuario,
            fecha=fecha,
            roles=(
                ROLES_EXCEPCION_GARANTIA
                if any(v.excepcion for v in orden.vigencia_garantia_origen)
                # CFG-02 (brecha 2): el permiso configurable, no el rol
                # fijo RECEPCION (su predeterminado).
                else permisos.GARANTIA_RMA_CREAR
            ),
        )
        orden = generar_comprobante_recepcion(orden, fecha=fecha)
        orden = emitir_comprobante_recepcion_inicial(
            contexto, orden, usuario_id=usuario.id, fecha=fecha
        )
        contexto.ordenes.guardar(orden)

    return orden


def definir_reparacion_desde_revision(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    tipo_reparacion_id: str,
    observaciones: str | None = None,
    detalle_origen_id: str | None = None,
    descripcion: str | None = None,
    precio: Decimal | None = None,
    precio_motivo: str | None = None,
) -> OrdenReparacion:
    """Recepcion AGREGA un Detalle luego de la revision (075).

    PROC-REP-068 ("Si", solo con el primer Detalle) -> 075. Una sola
    intencion: no valida factibilidad ni habilita; la carga se cierra con
    ``finalizar_definicion``. NO repite 050/060: el comprobante se genero
    antes del diagnostico.

    En una garantia RMA, ``detalle_origen_id`` elige a cual de los
    Detalles origen de la Orden corresponde el Detalle nuevo (obligatorio
    si hay mas de uno).
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    tipo, manual = tipo_para_detalle(
        contexto, tipo_reparacion_id, precio, precio_motivo
    )
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        orden = definir_reparacion_detail_luego_revision(
            orden,
            detalle_id=siguiente_detalle_id(orden),
            tipo_reparacion=tipo,
            usuario=usuario,
            fecha=fecha,
            observaciones=observaciones,
            detalle_origen_id=detalle_origen_id,
            descripcion=descripcion,
            precio_manual=manual,
        )
        orden = conciliar(contexto, orden, usuario_id=usuario.id, fecha=fecha)
        contexto.ordenes.guardar(orden)
    return orden


def finalizar_sin_reparacion(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    motivo: str,
    observaciones: str | None = None,
) -> OrdenReparacion:
    """Recepcion finaliza la Orden SIN_REPARACION (068 No -> 069).

    BR-REP-010: tras la revision tecnica, sin Detalles y con motivo
    obligatorio. No crea Detalles ni precio (Subtotal 0) y no cambia el
    estado de workflow. Despues sigue el cierre segun el Origen
    (``application.cierre``: notificar o informar a Gestion RT).
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        orden = registrar_finalizacion_sin_reparacion(
            orden,
            usuario=usuario,
            motivo=motivo,
            observaciones=observaciones,
            fecha=fecha,
        )
        contexto.ordenes.guardar(orden)
    return orden
