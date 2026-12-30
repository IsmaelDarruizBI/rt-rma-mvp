"""Endpoints de Ordenes de Reparacion.

Cada POST representa UNA intencion de una persona, no un nodo del
proceso. Una accion humana arrastra los nodos ACT-SYSTEM que la siguen
hasta la proxima frontera de actor humano; ahi se corta. Por eso no hay
un endpoint por nodo ni nada que ejecute el escenario completo de una.

El router es fino a proposito: valida la forma del request, delega en
``app.application`` y arma la respuesta. No decide nada de negocio y no
atrapa excepciones -de eso se ocupa ``errores.py``-.
"""

import hashlib
from dataclasses import replace
from decimal import Decimal

from fastapi import APIRouter, Request, Response, status
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from app.application import (
    AccionDisponible,
    ApplicationContext,
    accion_de_reclasificacion,
    acciones_complementarias,
    acciones_de_autorizacion,
    acciones_de_cancelacion,
    acciones_de_custodia,
    acciones_disponibles,
    acciones_financieras,
    agregar_foto,
    agregar_observacion_recepcion,
    ajustar_garantia,
    ajustar_garantia_orden,
    anular_pago_de_orden,
    aplicar_descuento_de_orden,
    aprobar_control,
    autorizaciones_de_orden,
    cambiar_prioridad_de_orden,
    cancelar_detalle,
    cancelar_orden,
    combinaciones_por_detalle,
    completar_ejecucion,
    confirmar_recepcion,
    corregir_ajuste_de_orden,
    crear_orden,
    crear_orden_rt,
    definir_reparacion,
    definir_reparacion_desde_revision,
    detalles_origen_de,
    devolver_rt,
    documento_de_orden,
    documentos_de_orden,
    emitir_comprobante_autorizacion,
    emitir_comprobante_recepcion,
    encolar_orden,
    entregar,
    enviar_a_revision,
    esperar_recursos,
    finalizar_definicion,
    finalizar_sin_reparacion,
    forzar_detalle_por_recursos,
    foto_de_orden,
    generar_comprobante_ingreso,
    impacto_override,
    informar_rt,
    iniciar_detalle,
    iniciar_garantia_rma,
    insumos_previstos_por_detalle,
    interrumpir_ejecucion,
    liberar_orden,
    listar_ordenes,
    nombres_de_tipo_por_detalle,
    notificar,
    obtener_orden,
    pdf_para_imprimir,
    pendientes_de_autorizacion,
    progreso,
    realizar_revision,
    rechazar_control,
    recibir_equipo_en_el_alta,
    redefinir_detalle,
    registrar_checkin,
    registrar_decision_cliente,
    registrar_desistimiento,
    registrar_devolucion,
    registrar_devolucion_de_dinero,
    registrar_imei_real,
    registrar_no_recepcion,
    registrar_pago_de_orden,
    registrar_recepcion,
    requerir_redefinicion_ejecucion,
    revalidar_recursos,
    revertir_ajuste_de_orden,
    revisar_detalle,
    situacion_de_orden,
    situacion_operativa,
    tomar_orden_en_estacion,
    vista_previa_documento,
)
from app.application.acciones import ACCION_INICIAR_GARANTIA_RMA
from app.application.alta_recepcion import (
    CheckinDelAlta,
    GarantiaDelAlta,
    SenaDelAlta,
    ingresar_orden,
)
from app.application.checklist import (
    confirmar_faltantes,
    registrar_checklist_de_orden,
)
from app.application.clientes import (
    cliente_vigente,
    editar_cliente_de_orden,
)
from app.application.custodia import corregir_ingreso, editar_equipo
from app.application.edicion_administrativa import (
    OperacionEdicion,
    editar_orden_entregada,
)
from app.application.evaluacion import (
    PedidoAdicional,
    agregar_trabajo_adicional,
    evaluar_detalle,
)
from app.application.indicador_garantia import marcar_indicador_garantia
from app.application.ingreso import agregar_trabajo_por_recepcion
from app.application.lotes import registrar_devolucion_insumo
from app.application.operativa import (
    parametros_garantia,
    plazo_retiro_dias,
    registrar_seguimiento,
)
from app.application.piezas import (
    agregar_pieza_adicional,
    buscar_repuestos,
    elegir_pieza,
    opciones_de_pieza,
    piezas_por_detalle,
    quitar_pieza_adicional,
)
from app.application.precio_trabajo import (
    definir_precio_trabajo,
    modificar_precio_trabajo,
)
from app.application.reclasificacion import (
    reclasificar_como_cliente_externo,
)
from app.domain.models import (
    EstadoWorkflow,
    OrdenReparacion,
    OrigenOrden,
    TipoDocumento,
    VigenciaGarantiaOrigen,
)
from app.domain.prioridad import clave_de_prioridad
from app.domain.retiro import (
    dias_de_retiro_demorado,
    fecha_aviso_listo,
    fecha_lista_para_retirar,
)
from app.repositories import EntidadPersistidaNoEncontradaError
from app.services import (
    MAX_BYTES_FOTO,
    ROLES_EXCEPCION_GARANTIA,
    ROLES_FOTOS,
    DatosRetiro,
    DecisionDetalle,
    PrecondicionInvalidaError,
    evaluar_vigencia_garantia,
    garantia_orden,
)
from app.services.documentos import (
    garantia_en_orden_de_recepcion_desactualizada,
)
from app.services.ordenes import (
    fecha_de_entrega,
    trabajo_con_garantia_elegible,
)
from app.services.permisos import INGRESO_CORREGIR, ORDENES_CONSULTAR

from .dependencias import ContextoDep
from .idempotencia import ClaveDep, con_clave, id_de_foto, idempotente
from .schemas import (
    AgregarPiezaIn,
    AgregarTrabajoAdicionalIn,
    AjustarGarantiaIn,
    AjustarGarantiaOrdenIn,
    AnularPagoIn,
    AprobarControlIn,
    AutorizacionesOrdenOut,
    CambiarPrioridadIn,
    CancelarDetalleIn,
    CancelarOrdenIn,
    ClienteOut,
    CompletarEjecucionIn,
    ConfirmarRecepcionIn,
    CorregirAjusteIn,
    CorregirIngresoIn,
    CrearOrdenIn,
    CrearOrdenRtIn,
    CustodiaOut,
    DefinirPrecioIn,
    DefinirReparacionDesdeRevisionIn,
    DefinirReparacionIn,
    DescuentoIn,
    DesistimientoIn,
    DevolucionDineroIn,
    DevolverRtIn,
    DocumentoEmitidoOut,
    DocumentosOrdenOut,
    DocumentosOut,
    EdicionAdministrativaIn,
    EdicionAdministrativaOut,
    EditarClienteIn,
    EditarEquipoIn,
    ElegirPiezaIn,
    EmitirComprobanteAutorizacionIn,
    EmitirDocumentoIn,
    EncolarIn,
    EntregarIn,
    EnviarARevisionIn,
    EquipoIn,
    EquipoNoRecibidoIn,
    EvaluarDetalleIn,
    FinalizarDefinicionIn,
    FinalizarSinReparacionIn,
    FinanzasOrdenOut,
    GarantiaOrdenOut,
    GenerarComprobanteIngresoIn,
    ImpactoOverrideOut,
    IndicadorGarantiaIn,
    IniciarDetalleIn,
    IniciarGarantiaRmaIn,
    InterrumpirEjecucionIn,
    LiberarOrdenIn,
    ModificarPrecioIn,
    NotificarIn,
    ObservacionRecepcionIn,
    OpcionesPiezaOut,
    OrdenConEntregaOut,
    OrdenOut,
    OrdenResumenOut,
    OverrideRecursosIn,
    PagoIn,
    PendienteAutorizacionOut,
    QuitarPiezaIn,
    RecepcionOut,
    RechazarControlIn,
    RecibirEquipoAltaIn,
    ReclasificarOrdenIn,
    RedefinirDetalleIn,
    RegistrarCheckinIn,
    RegistrarDecisionClienteIn,
    RegistrarDevolucionIn,
    RegistrarImeiRealIn,
    RegistrarRecepcionIn,
    RepuestoCatalogoOut,
    RequiereRedefinicionIn,
    RevertirAjusteIn,
    RevisionDetalleIn,
    RevisionTecnicaIn,
    TomarIn,
    VistaPreviaDocumentoOut,
)
from .seguridad import exigir_rol

# DC27B: la consulta de las Ordenes es un permiso configurable.
_consulta = [exigir_rol(ORDENES_CONSULTAR)]

router = APIRouter(prefix="/api/orders", tags=["ordenes"])


def _salida(orden: OrdenReparacion, contexto: ApplicationContext) -> OrdenOut:
    """Vista HTTP de la Orden: progreso, acciones e insumos previstos.

    Los insumos previstos se resuelven contra el catalogo al responder.
    Con ellos la UI puede proponer que confirmar en PROC-REP-200 sin
    conocer ningun ID de insumo. Lo mismo con los Detalles origen de una
    garantia RMA: su Tipo se lee de la Orden origen. Lo que se lee, en una
    sola lectura: la del comando, si sigue abierta.
    """
    with contexto.lectura():
        if orden.reparaciones_detail:
            contexto.catalogos.anticipar()
        # DC12: sin ningun tipo de equipo vigente no se pide checklist.
        checklist_disponible = any(
            tipo.activo for tipo in contexto.operativa.listar_tipos_equipo()
        )
        nombres = nombres_de_tipo_por_detalle(contexto, orden)
        combinaciones, modelo_tecnico = combinaciones_por_detalle(
            contexto, orden
        )
        previstos = insumos_previstos_por_detalle(contexto, orden)
        piezas = piezas_por_detalle(contexto, orden)
        origen = detalles_origen_de(contexto, orden)
    garantia = _garantia_por_detalle(orden, contexto)
    acciones = _con_excepcion_de_garantia(
        acciones_disponibles(orden), garantia
    )
    autorizacion = acciones_de_autorizacion(orden)
    financieras = acciones_financieras(orden)
    custodia = acciones_de_custodia(orden)
    salida = OrdenOut.desde_dominio(
        orden,
        progreso=progreso(orden),
        acciones=acciones,
        insumos_previstos=previstos,
        nombres_de_tipo=nombres,
        detalles_origen=origen,
        acciones_cancelacion=acciones_de_cancelacion(orden),
        acciones_autorizacion=autorizacion,
        acciones_financieras=financieras,
        acciones_custodia=custodia,
        acciones_complementarias=acciones_complementarias(orden),
        accion_reclasificacion=accion_de_reclasificacion(orden),
        situacion=situacion_operativa(
            orden,
            acciones=acciones,
            acciones_autorizacion=autorizacion,
            acciones_financieras=financieras,
            acciones_custodia=custodia,
            nombres_de_detalle=nombres,
        ),
        fotos_habilitadas=contexto.fotos is not None,
        garantia_por_detalle=garantia,
        checklist_disponible=checklist_disponible,
        piezas_por_detalle=piezas,
        combinaciones=combinaciones,
        modelo_tecnico_nombre=modelo_tecnico,
    )
    salida.retiro_demorado_dias = dias_de_retiro_demorado(
        orden, contexto.ahora(), plazo_retiro_dias(contexto)
    )
    salida.lista_para_retirar_desde = fecha_lista_para_retirar(orden)
    salida.fecha_aviso = fecha_aviso_listo(orden)
    salida.garantia = _garantia_de_la_orden(orden, contexto)
    return salida


def _garantia_de_la_orden(
    orden: OrdenReparacion, contexto: ApplicationContext
) -> GarantiaOrdenOut | None:
    """DEC-AJ-93: la garantia de una Orden POR_ORDEN, con su vencimiento si
    ya se entrego y si la Orden de Recepcion emitida quedo desactualizada."""
    garantia = orden.garantia
    if garantia is None:
        return None
    return GarantiaOrdenOut(
        dias_ok=garantia.dias_ok,
        dias_no_ok=garantia.dias_no_ok,
        dias_sugeridos=garantia.dias_sugeridos,
        dias=garantia.dias,
        pendiente=garantia.pendiente,
        vence=garantia_orden.vencimiento(
            orden, fecha_de_entrega(orden), contexto.zona_horaria
        ),

        vence_referencia=garantia.vence_referencia,
        rma=orden.origen is OrigenOrden.RMA_GARANTIA_REPARACION,
        ajustes=list(garantia.ajustes),
        documento_desactualizado=(
            garantia_en_orden_de_recepcion_desactualizada(orden)
        ),
    )


def _con_excepcion_de_garantia(
    acciones: list[AccionDisponible],
    garantia: list[VigenciaGarantiaOrigen],
) -> list[AccionDisponible]:
    """VAR-REP-039: con algun trabajo de garantia vencida, iniciar la
    garantia RMA tambien lo puede quien autoriza la excepcion. La vigencia
    depende del dia: por eso se resuelve aca y no en el dominio."""
    if all(vigencia.vigente for vigencia in garantia):
        return acciones
    return [
        replace(
            accion,
            roles=tuple(
                dict.fromkeys((*accion.roles, *ROLES_EXCEPCION_GARANTIA))
            ),
        )
        if accion.codigo == ACCION_INICIAR_GARANTIA_RMA
        else accion
        for accion in acciones
    ]


def _garantia_por_detalle(
    orden: OrdenReparacion, contexto: ApplicationContext
) -> list[VigenciaGarantiaOrigen]:
    """Vigencia hoy de la garantia de cada trabajo de una Orden ENTREGADA.

    La misma evaluacion de PROC-REP-036 (DC15B), para que Recepcion vea
    antes de iniciar una garantia RMA que Detalles siguen cubiertos.
    """
    if (
        orden.estado_workflow is not EstadoWorkflow.ENTREGADA
        or orden.cliente is None
    ):
        return []
    # D-G13: solo los trabajos realizados (terminados y aprobados).
    realizados = [
        detalle.id
        for detalle in orden.reparaciones_detail
        if trabajo_con_garantia_elegible(orden, detalle)
    ]
    return evaluar_vigencia_garantia(
        orden,
        realizados,
        fecha=contexto.ahora(),
        zona_horaria=contexto.zona_horaria,
    )


def _salida_con_entrega(
    orden: OrdenReparacion,
    contexto: ApplicationContext,
    puede_entregar: bool,
) -> OrdenConEntregaOut:
    """Idem, mas el resultado de PROC-REP-265."""
    return OrdenConEntregaOut(
        **_salida(orden, contexto).model_dump(),
        puede_entregar=puede_entregar,
    )


# --- Lectura -----------------------------------------------------------------


@router.get("", dependencies=_consulta)
def get_ordenes(contexto: ContextoDep) -> list[OrdenResumenOut]:
    """Listado de Ordenes, con la situacion operativa de cada una.

    Cada fila trae tambien su lugar en el orden por prioridad
    (``clave_de_prioridad``). Solo lectura: calcular la situacion o la
    prioridad no modifica ninguna Orden.
    """
    ordenes = listar_ordenes(contexto)
    posiciones = {
        orden.id: posicion
        for posicion, orden in enumerate(
            sorted(ordenes, key=clave_de_prioridad)
        )
    }
    return [
        OrdenResumenOut.desde_dominio(
            orden,
            situacion=situacion_de_orden(orden),
            posicion_por_prioridad=posiciones[orden.id],
        )
        for orden in ordenes
    ]


@router.get("/authorizations/pending", dependencies=_consulta)
def get_pendientes_de_autorizacion(
    contexto: ContextoDep,
) -> list[PendienteAutorizacionOut]:
    """Detalles que esperan la decision del cliente, de todas las Ordenes.

    Solo los que Recepcion puede decidir ahora (definicion finalizada,
    Orden abierta). Solo lectura.
    """
    return [
        PendienteAutorizacionOut.desde_aplicacion(pendiente)
        for pendiente in pendientes_de_autorizacion(contexto)
    ]


@router.get("/warranty-parameters", dependencies=_consulta)
def get_parametros_garantia(contexto: ContextoDep) -> dict[str, int]:
    """DEC-AJ-93: los dias de garantia de check-in OK y NO OK vigentes
    (los que copia una Orden nueva). Solo lectura, para la Nueva Orden."""
    parametros = parametros_garantia(contexto)
    return {"dias_ok": parametros.dias_ok, "dias_no_ok": parametros.dias_no_ok}


@router.get("/{orden_id}", dependencies=_consulta)
def get_orden(orden_id: str, contexto: ContextoDep) -> OrdenOut:
    """Una Orden con su detalle completo."""
    with contexto.lectura():
        contexto.catalogos.anticipar()
        return _salida(obtener_orden(contexto, orden_id), contexto)


@router.get("/{orden_id}/finances", dependencies=_consulta)
def get_finanzas(orden_id: str, contexto: ContextoDep) -> FinanzasOrdenOut:
    """Saldo, credito a favor y movimientos de dinero, en orden cronologico.

    Pagos, anulaciones y devoluciones. Solo lectura.
    """
    return FinanzasOrdenOut.desde_dominio(obtener_orden(contexto, orden_id))


@router.get("/{orden_id}/custody", dependencies=_consulta)
def get_custodia(orden_id: str, contexto: ContextoDep) -> dict:
    """Custodia del equipo y datos del ingreso. Solo lectura.

    La custodia es independiente del comprobante de recepcion: se informa
    aparte si el comprobante se emitio.
    """
    orden = obtener_orden(contexto, orden_id)
    return {
        "orden_id": orden.id,
        "custodia": CustodiaOut.desde_dominio(orden),
        "recepcion": (
            RecepcionOut.desde_dominio(orden.recepcion)
            if orden.recepcion is not None
            else None
        ),
    }


@router.get("/{orden_id}/documents", dependencies=_consulta)
def get_documentos(orden_id: str, contexto: ContextoDep) -> DocumentosOrdenOut:
    """Documentos emitidos de la Orden, con su contenido. Solo lectura.

    Tambien de una Orden cerrada: un documento emitido se puede volver a
    ver e imprimir, sin modificar la Orden.
    """
    documentos = documentos_de_orden(contexto, orden_id)
    orden = documentos.orden
    vigentes = {
        documento.tipo: documento.id for documento in documentos.emitidos
    }
    return DocumentosOrdenOut(
        orden_id=orden.id,
        cerrada=orden.esta_cerrada,
        emitidos=[
            DocumentoEmitidoOut.desde_dominio(
                documento, vigente=vigentes[documento.tipo] == documento.id
            )
            for documento in documentos.emitidos
        ],
        marcas=DocumentosOut(**orden.documentos.model_dump()),
        previsualizables=documentos.previsualizables,
    )


@router.get("/{orden_id}/documents/preview/{tipo}", dependencies=_consulta)
def get_vista_previa_documento(
    orden_id: str,
    tipo: TipoDocumento,
    contexto: ContextoDep,
) -> VistaPreviaDocumentoOut:
    """Vista previa con los datos vigentes. NO emite ni guarda nada."""
    return VistaPreviaDocumentoOut(
        orden_id=orden_id,
        tipo=tipo,
        contenido=vista_previa_documento(contexto, orden_id, tipo),
    )


# REQ027: la impresion salio sin el PIN porque no se pudo leer. El
# frontend lo lee (CORS lo expone en ``main.py``).
ENCABEZADO_AVISO_PIN = "X-Aviso-Pin"

@router.get(
    "/{orden_id}/documents/{documento_id}/pdf",
    dependencies=_consulta,
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
def get_documento_pdf(
    orden_id: str,
    documento_id: str,
    contexto: ContextoDep,
    usuario_id: str | None = None,
    con_pin: bool = False,
) -> Response:
    """El PDF de un documento emitido (ingreso o autorizacion).

    Se arma del snapshot cada vez: la misma version da el mismo PDF. Solo
    lectura: descargarlo o compartirlo no registra que el cliente lo
    recibio.

    REQ027 (DEC-AJ-103): ``con_pin`` lo pide la impresion del comprobante
    de ingreso: lleva el PIN vigente si existe y ``usuario_id`` (el de la
    sesion) puede verlo. Esa respuesta no se guarda en cache. La descarga
    y el envio por WhatsApp no lo piden.
    """
    nombre, contenido, pin = pdf_para_imprimir(
        contexto,
        orden_id,
        documento_id,
        usuario_id=usuario_id,
        con_pin=con_pin,
    )
    encabezados = {"Content-Disposition": f'attachment; filename="{nombre}"'}
    if con_pin:
        encabezados.update({"Cache-Control": "no-store", "Pragma": "no-cache"})
        if pin.ilegible:
            # Hay un PIN vigente que no se pudo leer: salio sin el.
            encabezados[ENCABEZADO_AVISO_PIN] = "ILEGIBLE"
    return Response(
        content=contenido,
        media_type="application/pdf",
        headers=encabezados,
    )


@router.get("/{orden_id}/documents/{documento_id}", dependencies=_consulta)
def get_documento(
    orden_id: str,
    documento_id: str,
    contexto: ContextoDep,
) -> DocumentoEmitidoOut:
    """Un documento emitido, tal como se entrego al cliente."""
    documento = documento_de_orden(contexto, orden_id, documento_id)
    orden = obtener_orden(contexto, orden_id)
    ultimo = [
        emitido.id
        for emitido in orden.documentos.emitidos
        if emitido.tipo is documento.tipo
    ][-1]
    return DocumentoEmitidoOut.desde_dominio(
        documento, vigente=ultimo == documento.id
    )


@router.get("/{orden_id}/authorizations", dependencies=_consulta)
def get_autorizaciones(
    orden_id: str,
    contexto: ContextoDep,
) -> AutorizacionesOrdenOut:
    """Autorizacion del cliente de cada Detalle (BR-REP-028).

    Estado y situacion de la definicion vigente, la decision vigente y la
    historia completa de decisiones. Solo lectura.
    """
    return AutorizacionesOrdenOut.desde_aplicacion(
        autorizaciones_de_orden(contexto, orden_id)
    )


@router.get(
    "/{orden_id}/details/{detalle_id}/resources/override-preview",
    dependencies=_consulta,
)
def get_impacto_override(
    orden_id: str,
    detalle_id: str,
    contexto: ContextoDep,
) -> ImpactoOverrideOut:
    """Impacto en el stock de forzar el Detalle (E3, solo lectura).

    Stock fisico, reservado por otras Ordenes y por esta, disponible,
    requerido y disponible resultante de cada insumo previsto. Es lo que
    el Coordinador confirma con ``confirmado: true`` en el override.
    """
    return ImpactoOverrideOut.desde_aplicacion(
        impacto_override(contexto, orden_id=orden_id, detalle_id=detalle_id)
    )


# --- Comandos del Happy Path -------------------------------------------------


@router.post("", status_code=status.HTTP_201_CREATED)
@idempotente("CREAR_ORDEN", estado=status.HTTP_201_CREATED)
def post_crear_orden(
    cuerpo: CrearOrdenIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Ingreso de un equipo de cliente externo (ACT-RECEP).

    Compone PROC-REP-010 -> 030 -> 040. La Orden nace en REQUERIMIENTO,
    sin Detalles. REQ007 (DEC-AJ-83), ``ingreso_completo``: el alta en una
    sola pantalla, con reparaciones, check-in, sena y la Orden de Recepcion.
    """
    if cuerpo.ingreso_completo:
        orden = ingresar_orden(
            contexto,
            usuario_id=cuerpo.usuario_id,
            cliente=cuerpo.cliente.a_dominio(),
            cliente_reutilizado=cuerpo.cliente.reutilizado,
            equipo=cuerpo.equipo.a_dominio(),
            datos_recepcion=(
                cuerpo.recepcion.a_dominio() if cuerpo.recepcion else None
            ),
            trabajos=[t.a_aplicacion() for t in cuerpo.trabajos],
            checkin=(
                CheckinDelAlta(**cuerpo.checkin.model_dump())
                if cuerpo.checkin
                else None
            ),
            sena=(
                SenaDelAlta(**cuerpo.sena.model_dump())
                if cuerpo.sena
                else None
            ),
            garantia=(
                GarantiaDelAlta(**cuerpo.garantia.model_dump())
                if cuerpo.garantia
                else None
            ),
            es_garantia=cuerpo.es_garantia,
        )
        return _salida(orden, contexto)
    if cuerpo.trabajos or cuerpo.checkin or cuerpo.sena or cuerpo.garantia:
        raise PrecondicionInvalidaError(
            "Las reparaciones, el check-in y la sena del alta van con "
            "«ingreso_completo»."
        )
    orden = crear_orden(
        contexto,
        usuario_id=cuerpo.usuario_id,
        cliente=cuerpo.cliente.a_dominio(),
        cliente_reutilizado=cuerpo.cliente.reutilizado,
        equipo=cuerpo.equipo.a_dominio(),
        datos_recepcion=(
            cuerpo.recepcion.a_dominio() if cuerpo.recepcion else None
        ),
        trabajo_inicial=cuerpo.trabajo_inicial,
        trabajo_inicial_precio=cuerpo.trabajo_inicial_precio,
        trabajo_inicial_motivo=cuerpo.trabajo_inicial_motivo,
        es_garantia=cuerpo.es_garantia,
    )
    return _salida(orden, contexto)


@router.post("/rt-interno", status_code=status.HTTP_201_CREATED)
@idempotente("CREAR_ORDEN_RT", estado=status.HTTP_201_CREATED)
def post_crear_orden_rt(
    cuerpo: CrearOrdenRtIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Ingreso de un equipo RT_INTERNO (ACT-RECEP, HP-REP-002).

    Compone PROC-REP-010 -> 020 -> 040. Sin Cliente: el equipo es de
    Rosario Tecno.
    """
    orden = crear_orden_rt(
        contexto,
        usuario_id=cuerpo.usuario_id,
        equipo=cuerpo.equipo.a_dominio(),
        referencia_rt=cuerpo.referencia_rt,
        datos_recepcion=(
            cuerpo.recepcion.a_dominio() if cuerpo.recepcion else None
        ),
        trabajo_inicial=cuerpo.trabajo_inicial,
        trabajo_inicial_precio=cuerpo.trabajo_inicial_precio,
        trabajo_inicial_motivo=cuerpo.trabajo_inicial_motivo,
        es_garantia=cuerpo.es_garantia,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details")
@idempotente("DEFINIR_REPARACION")
def post_definir_reparacion(
    orden_id: str,
    cuerpo: DefinirReparacionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Agregar UN Detalle de la reparacion (ACT-RECEP).

    Compone PROC-REP-045 (Si, con el primer Detalle) -> 070. No genera el
    comprobante, no valida factibilidad ni habilita: la Orden sigue en
    REQUERIMIENTO lista para otro Detalle o para finalizar la definicion.
    """
    orden = definir_reparacion(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        tipo_reparacion_id=cuerpo.tipo_reparacion_id,
        observaciones=cuerpo.observaciones,
        descripcion=cuerpo.descripcion,
        precio=cuerpo.precio,
        precio_motivo=cuerpo.precio_motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/reception")
@idempotente("AGREGAR_TRABAJO_RECEPCION")
def post_agregar_trabajo_recepcion(
    orden_id: str,
    cuerpo: DefinirReparacionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """VAL-07: Recepcion agrega un trabajo a una Orden ya creada (ACC-REP-085).

    EN_REVISION con la definicion abierta, o en Cliente Externo con la
    definicion cerrada y antes de que la reparacion este lista. No autoriza,
    no reserva ni habilita: el trabajo espera la definicion del tecnico o la
    decision del cliente, y la evaluacion tecnica antes de ejecutarse.
    """
    orden = agregar_trabajo_por_recepcion(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        tipo_reparacion_id=cuerpo.tipo_reparacion_id,
        observaciones=cuerpo.observaciones,
        descripcion=cuerpo.descripcion,
        precio=cuerpo.precio,
        precio_motivo=cuerpo.precio_motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/definition/finalize")
@idempotente("FINALIZAR_DEFINICION")
def post_finalizar_definicion(
    orden_id: str,
    cuerpo: FinalizarDefinicionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Finalizar la definicion de la reparacion (ACT-RECEP).

    Exige al menos un Detalle. Compone [050 -> 060, solo si el comprobante
    todavia no se evaluo] -> 080 -> 090 -> 140, o se detiene en 100 si
    ningun Detalle es trabajable. La factibilidad (080) consulta el stock
    global y NO reserva. VAL-18: en Cliente Externo emite ademas el
    comprobante de ingreso y deja la Orden en la cola, en la misma
    operacion. Un reintento con la misma clave devuelve lo ya hecho.
    """
    orden = finalizar_definicion(
        contexto, orden_id=orden_id, usuario_id=cuerpo.usuario_id
    )
    return _salida(orden, contexto)


@router.post(
    "/{orden_origen_id}/warranty-rma",
    status_code=status.HTTP_201_CREATED,
)
@idempotente("INICIAR_GARANTIA_RMA", estado=status.HTTP_201_CREATED)
def post_iniciar_garantia_rma(
    orden_origen_id: str,
    cuerpo: IniciarGarantiaRmaIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Iniciar la garantia RMA de una Orden entregada (ACT-RECEP).

    HP-REP-003. Con 1..N Detalles origen compone PROC-REP-035 -> 040 ->
    045 (No) -> 055 -> 050 -> 060 y se detiene: la NUEVA Orden queda
    EN_REVISION, sin Detalles, esperando la revision tecnica. La Orden
    origen no se modifica.
    """
    orden = iniciar_garantia_rma(
        contexto,
        orden_origen_id=orden_origen_id,
        detalle_origen_ids=cuerpo.detalle_origen_ids,
        usuario_id=cuerpo.usuario_id,
        datos_recepcion=(
            cuerpo.recepcion.a_dominio() if cuerpo.recepcion else None
        ),
        excepciones=cuerpo.motivos_de_excepcion(),
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/send-to-review")
def post_enviar_a_revision(
    orden_id: str,
    cuerpo: EnviarARevisionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Enviar una Orden sin diagnostico a revision (ACT-RECEP).

    Compone PROC-REP-045 (No) -> 055 -> 050 y, si la politica del Origen
    lo exige, 060 (VAR-REP-001/002). La Orden queda EN_REVISION. Es el
    ingreso sin trabajos estandarizados (DEC-AJ-05): en Cliente Externo el
    comprobante de recepcion confirma la custodia en el mismo acto. Un
    reintento sobre la Orden ya enviada la devuelve sin cambios.
    """
    orden = enviar_a_revision(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/reception/intake")
@idempotente("RECIBIR_EQUIPO_ALTA")
def post_recibir_equipo_alta(
    orden_id: str,
    cuerpo: RecibirEquipoAltaIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """VAL-20 (DEC-AJ-29): el alta de Cliente Externo recibe el equipo.

    Confirma la recepcion fisica y genera el comprobante de recepcion
    (PROC-REP-050/060). La Orden sigue en REQUERIMIENTO, sin trabajos:
    «Requiere agregar trabajos», a cargo de Recepcion. No la envia a
    revision tecnica. Un reintento la devuelve sin cambios.
    """
    orden = recibir_equipo_en_el_alta(
        contexto, orden_id=orden_id, usuario_id=cuerpo.usuario_id
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/technical-review")
def post_revision_tecnica(
    orden_id: str,
    cuerpo: RevisionTecnicaIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Realizar la revision tecnica y registrar su resultado (ACT-TECH).

    PROC-REP-065. No define Detalles: eso vuelve a ser de Recepcion.
    """
    orden = realizar_revision(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        resultado=cuerpo.resultado,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/review/details")
@idempotente("DEFINIR_REPARACION_DESDE_REVISION")
def post_definir_reparacion_desde_revision(
    orden_id: str,
    cuerpo: DefinirReparacionDesdeRevisionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Agregar UN Detalle luego de la revision (ACT-RECEP).

    Compone PROC-REP-068 (Si, con el primer Detalle) -> 075. La carga se
    cierra con ``/definition/finalize``, que no repite el comprobante.
    """
    orden = definir_reparacion_desde_revision(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        tipo_reparacion_id=cuerpo.tipo_reparacion_id,
        observaciones=cuerpo.observaciones,
        detalle_origen_id=cuerpo.detalle_origen_id,
        descripcion=cuerpo.descripcion,
        precio=cuerpo.precio,
        precio_motivo=cuerpo.precio_motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/review/without-repair")
def post_finalizar_sin_reparacion(
    orden_id: str,
    cuerpo: FinalizarSinReparacionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Finalizar la Orden sin reparacion (ACT-RECEP, BR-REP-010).

    Compone PROC-REP-068 (No) -> 069 (SIN_REPARACION). Sin Detalles ni
    precio. El cierre sigue segun el Origen: ``/notify`` o ``/inform-rt``.
    """
    orden = finalizar_sin_reparacion(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
        observaciones=cuerpo.observaciones,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/{detalle_id}/resources/override")
def post_override_recursos(
    orden_id: str,
    detalle_id: str,
    cuerpo: OverrideRecursosIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Override de recursos de un Detalle bloqueado (BR-REP-003, P-06).

    Lo autoriza cualquier usuario activo (``ROLES_OVERRIDE_RECURSOS``).

    Capacidad transversal (ACC-REP-049): registra la autorizacion sobre
    ESE Detalle sin reservar ni tocar el stock, tambien con factibilidad
    parcial (Orden habilitada, en cola o tomada), sin reiniciar el flujo.
    Solo si la Orden esta detenida en PROC-REP-100 continua 110 (Si) ->
    130 -> 140. Exige ``confirmado: true`` (E3): sin confirmacion
    explicita del impacto responde 409 CONFIRMACION_REQUERIDA.
    """
    orden = forzar_detalle_por_recursos(
        contexto,
        orden_id=orden_id,
        detalle_id=detalle_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
        confirmado=cuerpo.confirmado,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/resources/wait")
def post_esperar_recursos(
    orden_id: str,
    contexto: ContextoDep,
) -> OrdenOut:
    """La Orden espera por recursos (EXC-REP-001): PROC-REP-110 No -> 120.

    Evento de sistema: sin actor humano ni body. Solo valido desde
    PROC-REP-100.
    """
    orden = esperar_recursos(contexto, orden_id=orden_id)
    return _salida(orden, contexto)


@router.post("/{orden_id}/resources/revalidate")
def post_revalidar_recursos(
    orden_id: str,
    contexto: ContextoDep,
) -> OrdenOut:
    """Revalida la factibilidad (EXC-REP-001): PROC-REP-120 -> 080 -> 090.

    Evento de sistema: sin actor humano ni body. Solo valido desde
    PROC-REP-120; con un Detalle trabajable continua a PROC-REP-140, o a
    PROC-REP-211 (cola) si la Orden ya se habilito: 140 no se repite.
    """
    orden = revalidar_recursos(contexto, orden_id=orden_id)
    return _salida(orden, contexto)


@router.post("/{orden_id}/queue")
def post_encolar(
    orden_id: str,
    cuerpo: EncolarIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Priorizar e ingresar a la cola (ACT-COORD).

    Compone PROC-REP-150 -> 170.
    """
    orden = encolar_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        prioridad=cuerpo.prioridad,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/take")
def post_tomar(
    orden_id: str,
    cuerpo: TomarIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Tomar la Orden desde una Estacion (ACT-TECH).

    Compone PROC-REP-172 -> 180. Si la validacion de estacion no pasa,
    la aplicacion lo convierte en un conflicto funcional (409) con el
    motivo concreto.
    """
    orden = tomar_orden_en_estacion(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        estacion_id=cuerpo.estacion_id,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/{detalle_id}/evaluation")
def post_evaluar_detalle(
    orden_id: str,
    detalle_id: str,
    cuerpo: EvaluarDetalleIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Evaluacion tecnica de un Detalle de Recepcion (ACT-TECH, PROC-REP-183).

    BR-REP-035/036: CONFIRMADO, DESCARTADO o REQUIERE_REDEFINICION, sobre la
    definicion vigente, por el tecnico titular de la toma.
    """
    orden = evaluar_detalle(
        contexto,
        orden_id=orden_id,
        detalle_id=detalle_id,
        usuario_id=cuerpo.usuario_id,
        resultado=cuerpo.resultado,
        observaciones=cuerpo.observaciones,
        tipo_reparacion_id=cuerpo.tipo_reparacion_id,
        adicionales=[
            PedidoAdicional(**adicional.model_dump())
            for adicional in cuerpo.adicionales
        ],
        precio=cuerpo.precio,
        precio_motivo=cuerpo.precio_motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/additional")
@idempotente("AGREGAR_TRABAJO_ADICIONAL")
def post_agregar_trabajo_adicional(
    orden_id: str,
    cuerpo: AgregarTrabajoAdicionalIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Reparacion adicional detectada por el tecnico (ACT-TECH, PROC-REP-128).

    BR-REP-037: el titular de la toma registra un Detalle nuevo; en
    CLIENTE_EXTERNO queda pendiente de la decision del cliente, que gestiona
    Recepcion, y la Ejecucion en curso continua.
    """
    orden = agregar_trabajo_adicional(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        tipo_reparacion_id=cuerpo.tipo_reparacion_id,
        observaciones=cuerpo.observaciones,
        detalle_origen_id=cuerpo.detalle_origen_id,
        precio=cuerpo.precio,
        precio_motivo=cuerpo.precio_motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/{detalle_id}/start")
def post_iniciar_detalle(
    orden_id: str,
    detalle_id: str,
    cuerpo: IniciarDetalleIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Iniciar el trabajo sobre un Detalle (ACT-TECH).

    Compone PROC-REP-181 -> 174 -> 185. Aqui ocurre la RESERVA REAL de
    insumos, bajo la seccion critica de inventario.
    """
    orden = iniciar_detalle(
        contexto,
        orden_id=orden_id,
        detalle_id=detalle_id,
        usuario_id=cuerpo.usuario_id,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/executions/{ejecucion_id}/complete")
def post_completar_ejecucion(
    orden_id: str,
    ejecucion_id: str,
    cuerpo: CompletarEjecucionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Completar la Ejecucion en curso (ACT-TECH propietario).

    Compone PROC-REP-190 -> 200 -> 210 -> 211: el tecnico confirma lo
    realmente utilizado, el inventario se concilia y la situacion de la
    Orden se recalcula.
    """
    orden, _ = completar_ejecucion(
        contexto,
        orden_id=orden_id,
        ejecucion_id=ejecucion_id,
        usuario_id=cuerpo.usuario_id,
        insumos_utilizados=[
            insumo.a_dominio() for insumo in cuerpo.insumos_utilizados
        ],
        observaciones=cuerpo.observaciones,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/executions/{ejecucion_id}/interrupt")
def post_interrumpir_ejecucion(
    orden_id: str,
    ejecucion_id: str,
    cuerpo: InterrumpirEjecucionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Interrumpir la Ejecucion en curso (ACT-TECH propietario, VAR-REP-003).

    Compone PROC-REP-190 -> 200 (Interrumpido) -> 210 -> 211: lo realmente
    utilizado se consume, lo reservado que no se uso se libera, el Detalle
    vuelve a DEFINIDO y la toma sigue activa. El motivo es obligatorio.
    """
    orden, _ = interrumpir_ejecucion(
        contexto,
        orden_id=orden_id,
        ejecucion_id=ejecucion_id,
        usuario_id=cuerpo.usuario_id,
        insumos_utilizados=[
            insumo.a_dominio() for insumo in cuerpo.insumos_utilizados
        ],
        motivo=cuerpo.motivo,
        motivo_codigo=cuerpo.motivo_codigo,
        observaciones=cuerpo.observaciones,
        estado_trabajo=cuerpo.estado_trabajo,
        reversible=cuerpo.reversible,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/executions/{ejecucion_id}/requires-redefinition")
def post_requiere_redefinicion(
    orden_id: str,
    ejecucion_id: str,
    cuerpo: RequiereRedefinicionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Cerrar la Ejecucion porque el Detalle requiere redefinicion.

    ACT-TECH propietario, EXC-REP-004. Compone PROC-REP-190 -> 200
    ("Requiere redefinicion") -> 210 -> 211 [-> 125]: lo utilizado se
    consume, lo reservado sin usar se libera y el Detalle queda DEFINIDO +
    REQUIERE_DEFINICION. El motivo es obligatorio.
    """
    orden, _ = requerir_redefinicion_ejecucion(
        contexto,
        orden_id=orden_id,
        ejecucion_id=ejecucion_id,
        usuario_id=cuerpo.usuario_id,
        insumos_utilizados=[
            insumo.a_dominio() for insumo in cuerpo.insumos_utilizados
        ],
        motivo=cuerpo.motivo,
        observaciones=cuerpo.observaciones,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/{detalle_id}/technical-review")
def post_revisar_detalle(
    orden_id: str,
    detalle_id: str,
    cuerpo: RevisionDetalleIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Revision tecnica de un Detalle pendiente (ACT-TECH, PROC-REP-126)."""
    orden = revisar_detalle(
        contexto,
        orden_id=orden_id,
        detalle_id=detalle_id,
        usuario_id=cuerpo.usuario_id,
        resultado=cuerpo.resultado,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/{detalle_id}/redefine")
def post_redefinir_detalle(
    orden_id: str,
    detalle_id: str,
    cuerpo: RedefinirDetalleIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Redefinir el Detalle (ACT-RECEP, PROC-REP-127 -> 080 -> 090 ...)."""
    orden = redefinir_detalle(
        contexto,
        orden_id=orden_id,
        detalle_id=detalle_id,
        usuario_id=cuerpo.usuario_id,
        tipo_reparacion_id=cuerpo.tipo_reparacion_id,
        precio=cuerpo.precio,
        precio_motivo=cuerpo.precio_motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/{detalle_id}/price")
@idempotente("DEFINIR_PRECIO_TRABAJO")
def post_definir_precio(
    orden_id: str,
    detalle_id: str,
    cuerpo: DefinirPrecioIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """«Definir precio» de un trabajo con el precio pendiente (DEC-AJ-12).

    Sin ``precio`` toma el de catalogo para el modelo de la Orden; con
    ``precio`` y ``motivo``, un precio manual (PRECIO_MANUAL). Una version
    nueva del Detalle: no reescribe la anterior ni cambia el catalogo.
    """
    orden = definir_precio_trabajo(
        contexto,
        orden_id=orden_id,
        detalle_id=detalle_id,
        usuario_id=cuerpo.usuario_id,
        precio=cuerpo.precio,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/{detalle_id}/price-change")
@idempotente("MODIFICAR_PRECIO_TRABAJO")
def post_modificar_precio(
    orden_id: str,
    detalle_id: str,
    cuerpo: ModificarPrecioIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """REQ011: modificar el precio de un trabajo hasta la entrega, con
    motivo. ``canal_aceptacion``: el cliente ya acepto el precio nuevo."""
    orden = modificar_precio_trabajo(
        contexto,
        orden_id=orden_id,
        detalle_id=detalle_id,
        usuario_id=cuerpo.usuario_id,
        precio=cuerpo.precio,
        motivo=cuerpo.motivo,
        canal_aceptacion=cuerpo.canal_aceptacion,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/{detalle_id}/pieces")
@idempotente("ELEGIR_PIEZA")
def post_elegir_pieza(
    orden_id: str,
    detalle_id: str,
    cuerpo: ElegirPiezaIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """«Elegir pieza» / «Sustituir» la pieza de un requisito (DEC-AJ-14).

    Antes de reservar cambia la eleccion (sustituir exige motivo). Con la
    pieza ya reservada (Ejecucion en curso) libera la reserva anterior y
    reserva la nueva en la misma transaccion: sin disponible se rechaza y
    nada cambia. Una pieza ya consumida no se sustituye.
    """
    orden = elegir_pieza(
        contexto,
        orden_id=orden_id,
        detalle_id=detalle_id,
        requisito_id=cuerpo.requisito_id,
        insumo_id=cuerpo.insumo_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.get(
    "/{orden_id}/details/{detalle_id}/pieces/options",
    dependencies=_consulta,
)
def get_opciones_de_pieza(
    orden_id: str,
    detalle_id: str,
    requisito_id: str,
    contexto: ContextoDep,
) -> OpcionesPiezaOut:
    """Las piezas elegibles para un requisito del trabajo, con su
    disponible (DEC-AJ-14)."""
    return OpcionesPiezaOut.desde_aplicacion(
        opciones_de_pieza(
            contexto,
            orden_id=orden_id,
            detalle_id=detalle_id,
            requisito_id=requisito_id,
        )
    )


@router.get(
    "/{orden_id}/details/{detalle_id}/pieces/catalog",
    dependencies=_consulta,
)
def get_repuestos_del_catalogo(
    orden_id: str,
    detalle_id: str,
    contexto: ContextoDep,
    texto: str = "",
) -> list[RepuestoCatalogoOut]:
    """DEC-AJ-86: los repuestos del catalogo para agregar al trabajo:
    primero los parametrizados del Tipo, despues los compatibles con el
    modelo y al final el resto, con su disponible."""
    return [
        RepuestoCatalogoOut.desde_aplicacion(fila)
        for fila in buscar_repuestos(
            contexto, orden_id=orden_id, detalle_id=detalle_id, texto=texto
        )
    ]


@router.post("/{orden_id}/details/{detalle_id}/pieces/additional")
@idempotente("AGREGAR_PIEZA")
def post_agregar_pieza(
    orden_id: str,
    detalle_id: str,
    cuerpo: AgregarPiezaIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """DEC-AJ-86: agrega un repuesto fuera de la parametrizacion del Tipo,
    tambien con el trabajo iniciado (se reserva en la misma operacion). No
    pide una autorizacion nueva del cliente ni cambia el precio."""
    orden = agregar_pieza_adicional(
        contexto,
        orden_id=orden_id,
        detalle_id=detalle_id,
        insumo_id=cuerpo.insumo_id,
        cantidad=cuerpo.cantidad,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.post(
    "/{orden_id}/details/{detalle_id}/pieces/additional/{adicional}/remove"
)
@idempotente("QUITAR_PIEZA")
def post_quitar_pieza(
    orden_id: str,
    detalle_id: str,
    adicional: str,
    cuerpo: QuitarPiezaIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """DEC-AJ-86: quita un repuesto agregado; libera su reserva pendiente.
    Uno ya consumido no se quita."""
    orden = quitar_pieza_adicional(
        contexto,
        orden_id=orden_id,
        detalle_id=detalle_id,
        adicional=adicional,
        usuario_id=cuerpo.usuario_id,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/control/approve")
def post_aprobar_control(
    orden_id: str,
    cuerpo: AprobarControlIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Aprobar el control tecnico (ACT-RECEP).

    Compone PROC-REP-220 -> 230, y 245 -> 240 recien cuando, con
    ``detalle_id`` o sin el, todos los Detalles de la Orden quedan
    APROBADO. No notifica: avisar al cliente es otra decision de
    Recepcion.
    """
    orden = aprobar_control(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        detalle_id=cuerpo.detalle_id,
        observaciones=cuerpo.observaciones,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/control/reject")
def post_rechazar_control(
    orden_id: str,
    cuerpo: RechazarControlIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Rechazar el control de UN Detalle (ACT-RECEP).

    Compone PROC-REP-220 -> 230 ("No") -> 235 -> 211: el Detalle se
    reabre para retrabajo -una Ejecucion nueva- y la Orden vuelve a la
    cola. El motivo es obligatorio.
    """
    orden = rechazar_control(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        detalle_id=cuerpo.detalle_id,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/{detalle_id}/cancel")
def post_cancelar_detalle(
    orden_id: str,
    detalle_id: str,
    cuerpo: CancelarDetalleIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Cancelar UN Detalle pendiente (PROC-REP-300 -> 211, BR-REP-014).

    Nunca uno COMPLETO ni con una Ejecucion activa. Motivo obligatorio.
    """
    orden = cancelar_detalle(
        contexto,
        orden_id=orden_id,
        detalle_id=detalle_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
        motivo_codigo=cuerpo.motivo_codigo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/cancel")
def post_cancelar_orden(
    orden_id: str,
    cuerpo: CancelarOrdenIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Anular la Orden (PROC-REP-308 / 306, REQ001). Motivo obligatorio.

    Cancela los trabajos pendientes y deja la Orden CANCELADA: se cierra en
    el acto o al devolver el equipo y el dinero. Con trabajo en ejecucion o
    terminado no se anula (409).
    """
    orden = cancelar_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
        motivo_codigo=cuerpo.motivo_codigo,
        solicitada_por=cuerpo.solicitada_por,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/authorizations")
def post_registrar_decision_cliente(
    orden_id: str,
    cuerpo: RegistrarDecisionClienteIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Registrar la decision del cliente por Detalle (ACT-RECEP).

    Compone PROC-REP-046 (por Detalle) -> 047 -> 300/305 para los
    rechazados, y la factibilidad de los autorizados (080 -> 090 -> 140 |
    100 | 211). Un Detalle sin respuesta no se incluye y sigue pendiente.
    Respuestas duplicadas, de una definicion anterior o sobre Detalles que
    ya no esperan decision: 409, sin aplicar nada.
    """
    orden = registrar_decision_cliente(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        canal=cuerpo.canal,
        observaciones=cuerpo.observaciones,
        decisiones=[
            DecisionDetalle(
                detalle_id=decision.detalle_id,
                version_definicion=decision.version_definicion,
                resultado=decision.resultado,
            )
            for decision in cuerpo.decisiones
        ],
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/withdrawal")
def post_desistir_de_todo(
    orden_id: str,
    cuerpo: DesistimientoIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """El cliente desiste de TODOS los trabajos cancelables (ACT-RECEP).

    Los pendientes se rechazan y los autorizados se cancelan por
    desistimiento (046 -> 047 -> 305 -> 211); lo COMPLETO se conserva. Con
    una Ejecucion activa o reservas sin conciliar no se cancela nada (409,
    con los Detalles que lo impiden). Motivo obligatorio.
    """
    orden = registrar_desistimiento(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        canal=cuerpo.canal,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/{detalle_id}/withdrawal")
def post_desistir_de_detalle(
    orden_id: str,
    detalle_id: str,
    cuerpo: DesistimientoIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """El cliente desiste de UN trabajo que habia autorizado (ACT-RECEP).

    046 -> 047 -> 300 -> 211. La autorizacion anterior queda en la
    historia. Un Detalle pendiente se rechaza (``.../authorizations``), no
    se desiste. Motivo obligatorio.
    """
    orden = registrar_desistimiento(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        canal=cuerpo.canal,
        motivo=cuerpo.motivo,
        detalle_id=detalle_id,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/return-equipment")
def post_registrar_devolucion(
    orden_id: str,
    cuerpo: RegistrarDevolucionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Devolver el equipo de una Orden CANCELADA (PROC-REP-270 -> fin).

    Exige la custodia confirmada. Sin cobro ni garantia: emite el
    comprobante de devolucion sin reparacion. La Orden sigue CANCELADA y
    queda cerrada (o espera la devolucion de dinero pendiente).
    """
    orden = registrar_devolucion(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        recibido_por=cuerpo.recibido_por,
        observaciones=cuerpo.observaciones,
        identificacion_receptor=cuerpo.identificacion_receptor,
    )
    return _salida(orden, contexto)


# --- Recepcion fisica y custodia ---------------------------------------------


def _exigir_falla_al_corregir(
    contexto, orden_id: str, cuerpo: RegistrarRecepcionIn
) -> None:
    """VAL-39 (P-29): solo una Orden de Equipo RT admite corregir el
    ingreso sin falla declarada. En las demas, la misma validacion y la
    misma respuesta que antes (422 ``REQUEST_INVALIDO`` de ``EquipoIn``).
    """
    if cuerpo.equipo is None or cuerpo.equipo.falla_reportada.strip():
        return
    try:
        origen = contexto.ordenes.obtener(orden_id).origen
    except EntidadPersistidaNoEncontradaError:
        origen = None
    if origen == OrigenOrden.RT_INTERNO:
        return
    try:
        EquipoIn.model_validate(cuerpo.equipo.model_dump())
    except ValidationError as error:
        raise RequestValidationError(
            [
                {**fallo, "loc": ("body", "equipo", *fallo["loc"])}
                for fallo in error.errors()
            ]
        ) from None


@router.put("/{orden_id}/reception")
def put_recepcion(
    orden_id: str,
    cuerpo: RegistrarRecepcionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Registrar o corregir los datos del ingreso (ACT-RECEP).

    Solo antes de confirmar la recepcion; conserva la version anterior. En
    una Orden anterior al registro de recepcion, es la regularizacion.
    """
    _exigir_falla_al_corregir(contexto, orden_id, cuerpo)
    orden = registrar_recepcion(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        datos=cuerpo.datos(),
        equipo=cuerpo.equipo.a_dominio() if cuerpo.equipo else None,
        motivo=cuerpo.motivo,
        conservar=cuerpo.conservar(),
    )
    return _salida(orden, contexto)


@router.get(
    "/{orden_id}/client",
    dependencies=[exigir_rol(INGRESO_CORREGIR)],
)
def get_cliente_vigente(orden_id: str, contexto: ContextoDep) -> ClienteOut:
    """REQ005: el cliente de la Orden con sus datos de hoy."""
    cliente = cliente_vigente(contexto, orden_id)
    return ClienteOut(**cliente.model_dump())


@router.put("/{orden_id}/client")
def put_cliente(
    orden_id: str, cuerpo: EditarClienteIn, contexto: ContextoDep
) -> OrdenOut:
    """REQ005: corregir nombre, telefono y email del cliente, con la Orden
    en cualquier estado. Los documentos emitidos no cambian."""
    orden = editar_cliente_de_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        nombre_apellido=cuerpo.nombre_apellido,
        telefono=cuerpo.telefono,
        email=cuerpo.email,
    )
    return _salida(orden, contexto)


@router.put("/{orden_id}/equipment")
def put_equipo(
    orden_id: str, cuerpo: EditarEquipoIn, contexto: ContextoDep
) -> OrdenOut:
    """REQ005.1: «Editar datos del equipo», hasta la entrega, con motivo.

    Si el IMEI nuevo coincide con otro Equipo responde 409
    ``CONFIRMACION_REQUERIDA`` (DEC-MI-11). Los comprobantes emitidos no
    cambian."""
    orden = editar_equipo(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        equipo=cuerpo.equipo.a_dominio(),
        motivo=cuerpo.motivo,
        confirmado=cuerpo.confirmado,
    )
    return _salida(orden, contexto)


@router.put("/{orden_id}/warranty-indicator")
def put_indicador_garantia(
    orden_id: str, cuerpo: IndicadorGarantiaIn, contexto: ContextoDep
) -> OrdenOut:
    """REQ024 (DEC-AJ-100): marca o desmarca «Es una garantia», hasta la
    entrega (despues, en la edicion administrativa). Informativo: no cambia
    el Origen, los precios, los pagos, las autorizaciones, la garantia, los
    estados ni la factibilidad. Queda en el historial."""
    orden = marcar_indicador_garantia(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        es_garantia=cuerpo.es_garantia,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/reclassification")
@idempotente("RECLASIFICAR_ORDEN")
def post_reclasificar_orden(
    orden_id: str, cuerpo: ReclasificarOrdenIn, contexto: ContextoDep
) -> OrdenOut:
    """REQ025 (DEC-AJ-101): reclasifica una Orden de Garantia RMA como
    Cliente Externo, despues de la revision tecnica y antes de ejecutar
    trabajos. Misma Orden e identificador; cancela los trabajos de
    garantia pendientes con el servicio de siempre; todo en una
    transaccion. Permiso ``ORDEN_RECLASIFICAR``."""
    orden = reclasificar_como_cliente_externo(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.put("/{orden_id}/reception/correction")
def put_corregir_ingreso(
    orden_id: str, cuerpo: CorregirIngresoIn, contexto: ContextoDep
) -> OrdenOut:
    """REQ017 (F1): corregir la falla declarada, el estado fisico y las
    observaciones del ingreso con la recepcion confirmada, hasta la
    entrega, con motivo. Queda una version con cada dato anterior y el
    nuevo, y el paso en el historial. Los comprobantes emitidos no
    cambian."""
    orden = corregir_ingreso(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
        falla_reportada=cuerpo.falla_reportada,
        estado_fisico=cuerpo.estado_fisico,
        observaciones=cuerpo.observaciones,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/real-imei")
@idempotente("REGISTRAR_IMEI_REAL")
def post_registrar_imei_real(
    orden_id: str,
    cuerpo: RegistrarImeiRealIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Registrar el IMEI real de un equipo que ingreso sin el (DEC-AJ-06).

    Tambien con la recepcion confirmada y hasta la entrega, con motivo y
    auditoria; el identificador interno no cambia. Si el IMEI coincide con
    otro Equipo responde 409 ``CONFIRMACION_REQUERIDA`` (DEC-MI-11): con
    ``confirmado`` se registra en este equipo, sin vincularlos.
    """
    orden = registrar_imei_real(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        imei=cuerpo.imei,
        motivo=cuerpo.motivo,
        confirmado=cuerpo.confirmado,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/reception/confirm")
def post_confirmar_recepcion(
    orden_id: str,
    cuerpo: ConfirmarRecepcionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Confirmar que el equipo quedo fisicamente en el local (custodia)."""
    orden = confirmar_recepcion(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        observaciones=cuerpo.observaciones,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/reception/not-received")
def post_equipo_no_recibido(
    orden_id: str,
    cuerpo: EquipoNoRecibidoIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Confirmar que el equipo nunca ingreso (Orden cancelada, con motivo).

    Alternativa explicita a confirmar la recepcion: sin equipo que
    devolver, la Orden pasa por la verificacion financiera y cierra, o
    espera la devolucion del saldo a favor. Se rechaza si algo en la Orden
    prueba que el equipo estuvo en el local.
    """
    orden = registrar_no_recepcion(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/reception/notes")
@idempotente("AGREGAR_NOTA_RECEPCION")
def post_observacion_recepcion(
    orden_id: str,
    cuerpo: ObservacionRecepcionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Agregar una observacion complementaria del ingreso (o interna)."""
    orden = agregar_observacion_recepcion(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        texto=cuerpo.texto,
        interna=cuerpo.interna,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/documents/reception-receipt")
def post_emitir_comprobante_recepcion(
    orden_id: str,
    cuerpo: EmitirDocumentoIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Emitir una version nueva del comprobante de recepcion (ACT-RECEP).

    La primera la emite el proceso (PROC-REP-060). Una version nueva exige
    motivo y conserva la anterior; un reintento no la duplica.
    """
    orden = emitir_comprobante_recepcion(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/documents/intake-receipt")
def post_generar_comprobante_ingreso(
    orden_id: str,
    cuerpo: GenerarComprobanteIngresoIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Generar el comprobante de ingreso y autorizacion (ACT-RECEP).

    Ingreso inicial de CLIENTE_EXTERNO, en una sola operacion: confirma la
    recepcion fisica, finaliza la definicion (PROC-REP-050/060),
    factibilidad y habilitacion, registra la autorizacion de los trabajos
    cargados (046/047) y emite el comprobante; la Orden entra a la cola
    con prioridad 4. Un reintento no duplica nada. Generarlo no registra
    que el cliente lo recibio.
    """
    orden = generar_comprobante_ingreso(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        canal=cuerpo.canal,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/documents/authorization-receipt")
def post_emitir_comprobante_autorizacion(
    orden_id: str,
    cuerpo: EmitirComprobanteAutorizacionIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Emitir el comprobante de los trabajos autorizados (ACT-RECEP).

    Solo a pedido. Lista los Detalles con autorizacion vigente, sin los
    pendientes, rechazados ni cancelados. Si lo autorizado no cambio desde
    la ultima version, no se duplica; si cambio, se emite la version
    siguiente y la anterior se conserva.
    """
    orden = emitir_comprobante_autorizacion(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/release")
def post_liberar_orden(
    orden_id: str,
    cuerpo: LiberarOrdenIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Liberar la Orden sin terminarla (ACT-TECH).

    Compone PROC-REP-212 ("No") -> 213: cierra la toma activa y la
    Orden vuelve a EN_COLA. Solo tiene sentido cuando todavia queda al
    menos un Detalle trabajable -si no, ``evaluar_situacion_orden`` ya
    cerro la toma automaticamente al terminar el ultimo-.

    Otro tecnico (o Coordinacion) puede liberar la de su titular con
    motivo y confirmacion; una reparacion en curso se interrumpe antes.
    """
    orden = liberar_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
        confirmado=cuerpo.confirmado,
        insumos_utilizados=[
            insumo.a_dominio() for insumo in cuerpo.insumos_utilizados
        ],
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/priority")
def post_cambiar_prioridad(
    orden_id: str,
    cuerpo: CambiarPrioridadIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Cambiar la prioridad de una Orden en el taller (ACC-REP-007).

    Tecnico, Coordinacion o Recepcion; en cola o en reparacion. La cola se
    reordena sola. No es ingresarla a la cola: eso ya ocurrio.
    """
    orden = cambiar_prioridad_de_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        prioridad=cuerpo.prioridad,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/discount")
@idempotente("APLICAR_AJUSTE_COMERCIAL")
def post_aplicar_descuento(
    orden_id: str,
    cuerpo: DescuentoIn,
    contexto: ContextoDep,
) -> OrdenConEntregaOut:
    """Aplicar, cambiar o quitar el descuento comercial (Recepcion).

    Porcentaje o importe fijo, con motivo. No toca el precio de ningun
    trabajo ni los Pagos. De la Orden o de un trabajo (``detalle_id``).
    Por debajo de lo ya cobrado deja saldo a favor, a devolver antes de
    entregar (DEC-MI-03). En el cierre comercial se revalida PROC-REP-265.
    """
    orden, puede_entregar = aplicar_descuento_de_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        tipo=cuerpo.tipo,
        valor=cuerpo.valor,
        motivo=cuerpo.motivo,
        clase=cuerpo.clase,
        detalle_id=cuerpo.detalle_id,
    )
    return _salida_con_entrega(orden, contexto, puede_entregar)


@router.post("/{orden_id}/adjustments/{ajuste_id}/revert")
@idempotente("REVERTIR_AJUSTE_COMERCIAL")
def post_revertir_ajuste(
    orden_id: str,
    ajuste_id: str,
    cuerpo: RevertirAjusteIn,
    contexto: ContextoDep,
) -> OrdenConEntregaOut:
    """Revertir el ajuste comercial vigente de un destino (DEC-AJ-10).

    Con el permiso de reversion (por defecto Administracion) y motivo, antes
    de la entrega. Vuelve a regir el ajuste anterior; los pagos y las
    devoluciones no cambian.
    """
    orden, puede_entregar = revertir_ajuste_de_orden(
        contexto,
        orden_id=orden_id,
        ajuste_id=ajuste_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
    )
    return _salida_con_entrega(orden, contexto, puede_entregar)


@router.post("/{orden_id}/adjustments/{ajuste_id}/correct")
@idempotente("CORREGIR_AJUSTE_COMERCIAL")
def post_corregir_ajuste(
    orden_id: str,
    ajuste_id: str,
    cuerpo: CorregirAjusteIn,
    contexto: ContextoDep,
) -> OrdenConEntregaOut:
    """Corregir el ajuste comercial vigente: revertirlo y registrar el
    correcto en una sola operacion (DEC-AJ-10). Exige el permiso de
    reversion y el de la clase nueva."""
    orden, puede_entregar = corregir_ajuste_de_orden(
        contexto,
        orden_id=orden_id,
        ajuste_id=ajuste_id,
        usuario_id=cuerpo.usuario_id,
        tipo=cuerpo.tipo,
        valor=cuerpo.valor,
        clase=cuerpo.clase,
        motivo=cuerpo.motivo,
    )
    return _salida_con_entrega(orden, contexto, puede_entregar)


@router.post("/{orden_id}/warranty")
def post_ajustar_garantia_orden(
    orden_id: str,
    cuerpo: AjustarGarantiaOrdenIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Ajustar la garantia de la Orden (DEC-AJ-93, D-G7).

    Con ``GARANTIA_AJUSTAR``, antes de la entrega, de 0 a 730 dias y con
    motivo. Queda auditado, se copia a los trabajos y el check-in posterior
    no lo pisa. Solo en una Orden con garantia unica (POR_ORDEN).
    """
    orden = ajustar_garantia_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        dias=cuerpo.dias,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/details/{detalle_id}/warranty")
def post_ajustar_garantia(
    orden_id: str,
    detalle_id: str,
    cuerpo: AjustarGarantiaIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Ajustar el plazo de garantia de un trabajo (Recepcion o Coordinacion).

    Antes de la entrega, con motivo. Se conservan la sugerida y cada
    ajuste; el plazo corre desde la entrega.
    """
    orden = ajustar_garantia(
        contexto,
        orden_id=orden_id,
        detalle_id=detalle_id,
        usuario_id=cuerpo.usuario_id,
        dias=cuerpo.dias,
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/notify")
@idempotente("NOTIFICAR")
def post_notificar(
    orden_id: str,
    cuerpo: NotificarIn,
    contexto: ContextoDep,
) -> OrdenConEntregaOut:
    """Notificar al cliente y evaluar el cobro (ACT-RECEP).

    Compone PROC-REP-250 -> 260 -> 265, y PROC-REP-266 si queda saldo.
    """
    orden, puede_entregar = notificar(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
    )
    return _salida_con_entrega(orden, contexto, puede_entregar)


@router.post("/{orden_id}/payments")
@idempotente("REGISTRAR_PAGO")
def post_registrar_pago(
    orden_id: str,
    cuerpo: PagoIn,
    contexto: ContextoDep,
) -> OrdenConEntregaOut:
    """Registrar un Pago (capacidad transversal).

    FEAT-REP-007 / BR-REP-017. No corresponde a ningun PROC-REP-* propio.
    Roles: Administracion, Recepcion o Coordinacion (nunca un Tecnico).
    Medio del catalogo, importe positivo con dos decimales como maximo y
    sin superar el saldo pendiente; ``operacion_id`` evita duplicarlo.
    En el cierre comercial se revalida PROC-REP-265.
    """
    orden, puede_entregar = registrar_pago_de_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        monto=cuerpo.monto,
        metodo=cuerpo.metodo,
        referencia=cuerpo.referencia,
        operacion_id=cuerpo.operacion_id,
    )
    return _salida_con_entrega(orden, contexto, puede_entregar)


@router.post("/{orden_id}/payments/{pago_id}/void")
def post_anular_pago(
    orden_id: str,
    pago_id: str,
    cuerpo: AnularPagoIn,
    contexto: ContextoDep,
) -> OrdenConEntregaOut:
    """Anular un Pago registrado por error (Administracion, con motivo).

    El Pago se conserva con su anulacion y deja de contar como pagado. No
    se anula dos veces ni con devoluciones registradas.
    """
    orden, puede_entregar = anular_pago_de_orden(
        contexto,
        orden_id=orden_id,
        pago_id=pago_id,
        usuario_id=cuerpo.usuario_id,
        motivo=cuerpo.motivo,
    )
    return _salida_con_entrega(orden, contexto, puede_entregar)


@router.post("/{orden_id}/refunds")
@idempotente("REGISTRAR_DEVOLUCION_DINERO")
def post_devolver_dinero(
    orden_id: str,
    cuerpo: DevolucionDineroIn,
    contexto: ContextoDep,
) -> OrdenConEntregaOut:
    """Devolver dinero al cliente desde un Pago (V1.4 PROC-REP-267).

    Solo con saldo a favor del cliente y sin superarlo, ni superar lo que
    queda por devolver del Pago. Administracion o Recepcion, con motivo.
    Revalida la entrega o, en una Orden CANCELADA, su cierre.
    """
    orden, puede_entregar = registrar_devolucion_de_dinero(
        contexto,
        orden_id=orden_id,
        pago_id=cuerpo.pago_id,
        usuario_id=cuerpo.usuario_id,
        monto=cuerpo.monto,
        medio=cuerpo.medio,
        motivo=cuerpo.motivo,
        referencia=cuerpo.referencia,
        operacion_id=cuerpo.operacion_id,
    )
    return _salida_con_entrega(orden, contexto, puede_entregar)


@router.post("/{orden_id}/photos", dependencies=[exigir_rol(ROLES_FOTOS)])
async def post_agregar_foto(
    orden_id: str,
    usuario_id: str,
    request: Request,
    contexto: ContextoDep,
    nombre: str | None = None,
    clave_idempotencia: ClaveDep = None,
) -> OrdenOut:
    """Agregar UNA foto del equipo (cualquier usuario operativo).

    El cuerpo es la imagen (JPEG, PNG o WebP; el tipo se verifica por su
    contenido), hasta 8 MB. Se registra quien la subio y cuando; la imagen
    va al almacenamiento privado, nunca al JSON de la Orden.
    """
    declarado = request.headers.get("content-length")
    if declarado and declarado.isdigit() and int(declarado) > MAX_BYTES_FOTO:
        raise PrecondicionInvalidaError(
            "La foto supera los 8 MB: reducila o elegi otra."
        )
    contenido = await request.body()
    # Con clave (E6): el id de la foto sale de ella, y la huella incluye el
    # contenido. La transaccion es del hilo del threadpool.
    foto_id = (
        id_de_foto(usuario_id, clave_idempotencia)
        if clave_idempotencia and contexto.acciones is not None
        else None
    )

    def agregar():
        orden = agregar_foto(
            contexto,
            orden_id=orden_id,
            usuario_id=usuario_id,
            contenido=contenido,
            nombre_original=nombre,
            foto_id=foto_id,
        )
        return _salida(orden, contexto)

    return await run_in_threadpool(
        con_clave,
        contexto,
        clave_idempotencia,
        operacion="AGREGAR_FOTO",
        usuario_id=usuario_id,
        parametros={
            "orden_id": orden_id,
            "usuario_id": usuario_id,
            "nombre": nombre,
            "contenido": hashlib.sha256(contenido).hexdigest(),
        },
        ejecutar=agregar,
        orden_id=orden_id,
    )


@router.get("/{orden_id}/photos/{foto_id}", dependencies=_consulta)
def get_foto(
    orden_id: str,
    foto_id: str,
    contexto: ContextoDep,
) -> Response:
    """La imagen de una foto de la Orden (tambien con la Orden cerrada)."""
    contenido, tipo = foto_de_orden(
        contexto, orden_id=orden_id, foto_id=foto_id
    )
    return Response(
        content=contenido,
        media_type=tipo,
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.post("/{orden_id}/checkin")
def post_registrar_checkin(
    orden_id: str,
    cuerpo: RegistrarCheckinIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Registrar Check-in (Recepcion o Administracion), VAL-30.

    Desde el Equipo de la Orden, despues del alta y antes de la entrega:
    Verificado o No verificable, con observacion opcional; corregirlo exige
    motivo y conserva los registros anteriores (DEC-MI-05). Define la
    garantia de cada trabajo (90 o 30 dias), sin pisar los ajustes
    manuales. En Cliente Externo con trabajos realizados con garantia, la
    entrega lo exige (y lo puede registrar si falta, DEC-AJ-04).
    """
    orden = registrar_checkin(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        realizado=cuerpo.realizado,
        resultado=cuerpo.resultado,
        motivo=cuerpo.motivo,
        observaciones=cuerpo.observaciones,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/deliver")
def post_entregar(
    orden_id: str,
    cuerpo: EntregarIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Entregar el equipo (Recepcion o Administracion).

    Una sola confirmacion: [250] [269] [265] 280 -> 270 -> EVT-REP-999. La
    Orden queda ENTREGADA. Exige saldo 0 y la custodia confirmada; si
    retira otra persona, su nombre, apellido y telefono. Registra el
    check-in si falta (``checkin``) y emite el Comprobante de entrega y
    garantia, que empieza con esta entrega.
    """
    orden = entregar(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        retiro=DatosRetiro(
            otra_persona=cuerpo.retira_otra_persona,
            nombre=cuerpo.retira_nombre,
            apellido=cuerpo.retira_apellido,
            telefono=cuerpo.retira_telefono,
            observaciones=cuerpo.observaciones,
        ),
        checkin=cuerpo.checkin,
        checkin_motivo=cuerpo.checkin_motivo,
        checkin_resultado=cuerpo.checkin_resultado,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/inform-rt")
def post_informar_rt(
    orden_id: str,
    contexto: ContextoDep,
) -> OrdenOut:
    """Informar el resultado a Gestion RT (HP-REP-002).

    Compone PROC-REP-250 -> 290. Exclusivo de RT_INTERNO: no notifica,
    no cobra y no entrega a un cliente. PROC-REP-290 es ``actor:
    ACT-SYSTEM`` en el Business Process: no hay un actor humano que
    autorizar, asi que este endpoint no recibe body.
    """
    orden = informar_rt(contexto, orden_id=orden_id)
    return _salida(orden, contexto)


@router.post("/{orden_id}/return-rt")
def post_devolver_rt(
    orden_id: str,
    cuerpo: DevolverRtIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """Devolver el equipo a Gestion RT (HP-REP-002).

    Compone PROC-REP-270 (reutilizado) -> EVT-REP-999. No es una entrega
    comercial: no depende de Saldo ni de Pagos.
    """
    orden = devolver_rt(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
    )
    return _salida(orden, contexto)


class SeguimientoRetiroIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    nota: str = Field(min_length=1)
    canal: str | None = None


@router.post("/{orden_id}/pickup-followups")
def post_seguimiento_retiro(
    orden_id: str, cuerpo: SeguimientoRetiroIn, contexto: ContextoDep
) -> OrdenOut:
    """Seguimiento de un retiro demorado (DEC-MI-14). La Orden sigue
    abierta: nunca se cierra ni se dispone del equipo por el plazo."""
    orden = registrar_seguimiento(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        nota=cuerpo.nota,
        canal=cuerpo.canal,
    )
    return _salida(orden, contexto)


class DevolucionInsumoIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    cantidad: Decimal = Field(gt=0)
    motivo: str = Field(min_length=1)


@router.post("/{orden_id}/consumptions/{consumo_id}/return")
def post_devolucion_insumo(
    orden_id: str,
    consumo_id: str,
    cuerpo: DevolucionInsumoIn,
    contexto: ContextoDep,
) -> OrdenOut:
    """El insumo utilizable vuelve al stock, al lote de donde salio
    (DEC-MI-10). Referencia el consumo; no supera lo consumido."""
    orden = registrar_devolucion_insumo(
        contexto,
        orden_id=orden_id,
        consumo_id=consumo_id,
        cantidad=cuerpo.cantidad,
        motivo=cuerpo.motivo,
        usuario_id=cuerpo.usuario_id,
    )
    return _salida(orden, contexto)


class RespuestaChecklistIn(BaseModel):
    pregunta_id: str = Field(min_length=1)
    respuesta: str | None = None
    no_realizada: bool = False


class ChecklistIn(BaseModel):
    usuario_id: str = Field(min_length=1)
    tipo_equipo_id: str = Field(min_length=1)
    respuestas: list[RespuestaChecklistIn] = Field(default_factory=list)
    motivo: str | None = None


class ConfirmarFaltantesIn(BaseModel):
    usuario_id: str = Field(min_length=1)


@router.post("/{orden_id}/checklist")
def post_checklist(
    orden_id: str, cuerpo: ChecklistIn, contexto: ContextoDep
) -> OrdenOut:
    """Checklist de recepcion (DC12): todas las verificaciones son
    opcionales; corregirlo agrega una version con motivo."""
    orden = registrar_checklist_de_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        tipo_equipo_id=cuerpo.tipo_equipo_id,
        respuestas=[
            (r.pregunta_id, r.respuesta, r.no_realizada)
            for r in cuerpo.respuestas
        ],
        motivo=cuerpo.motivo,
    )
    return _salida(orden, contexto)


@router.post("/{orden_id}/missing-info-ack")
def post_confirmar_faltantes(
    orden_id: str, cuerpo: ConfirmarFaltantesIn, contexto: ContextoDep
) -> OrdenOut:
    """Continuar igualmente con informacion faltante (BR-REP-025): queda
    registrado que faltaba y quien siguio. Nunca bloquea."""
    orden = confirmar_faltantes(
        contexto, orden_id=orden_id, usuario_id=cuerpo.usuario_id
    )
    return _salida(orden, contexto)


# --- REQ023 (DEC-AJ-99): edicion administrativa de una Orden entregada ----


def _editar_entregada(
    orden_id: str,
    cuerpo: EdicionAdministrativaIn,
    contexto: ApplicationContext,
    *,
    aplicar: bool,
) -> EdicionAdministrativaOut:
    resultado = editar_orden_entregada(
        contexto,
        orden_id=orden_id,
        usuario_id=cuerpo.usuario_id,
        version_esperada=cuerpo.version_esperada,
        motivo=cuerpo.motivo,
        operaciones=[
            OperacionEdicion(tipo=op.tipo, datos=op.datos)
            for op in cuerpo.operaciones
        ],
        aplicar=aplicar,
    )
    return EdicionAdministrativaOut(
        orden=_salida(resultado.orden, contexto),
        edicion=resultado.edicion,
        avisos=list(resultado.avisos),
        aplicada=resultado.aplicada,
    )


@router.post("/{orden_id}/administrative-edit/preview")
def post_vista_previa_edicion(
    orden_id: str, cuerpo: EdicionAdministrativaIn, contexto: ContextoDep
) -> EdicionAdministrativaOut:
    """Vista previa de la edicion administrativa: aplica todo en memoria y
    devuelve la Orden resultante, los cambios y los avisos. No guarda."""
    return _editar_entregada(orden_id, cuerpo, contexto, aplicar=False)


@router.post("/{orden_id}/administrative-edit")
@idempotente("EDICION_ADMINISTRATIVA")
def post_edicion_administrativa(
    orden_id: str, cuerpo: EdicionAdministrativaIn, contexto: ContextoDep
) -> EdicionAdministrativaOut:
    """Edicion administrativa de una Orden entregada (REQ023, DEC-AJ-99).

    Permiso ``ORDEN_ENTREGADA_EDITAR``. Todas las operaciones en una sola
    transaccion, con la version esperada (409 ``ORDEN_MODIFICADA``) y la
    clave de idempotencia opcional. La Orden sigue ENTREGADA. Las acciones
    directas posteriores a la entrega (registrar un pago, devolver dinero)
    usan este mismo endpoint con una sola operacion (16.6).
    """
    return _editar_entregada(orden_id, cuerpo, contexto, aplicar=True)
