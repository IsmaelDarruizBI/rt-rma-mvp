"""Documentos de la Orden: emision, consulta y vista previa.

    emitir_comprobante_recepcion      nueva version a pedido (Recepcion)
    emitir_comprobante_autorizacion   los trabajos autorizados, a pedido
                                      (Recepcion); version nueva solo si
                                      cambio lo autorizado
    documentos_de_orden               emitidos y que se puede previsualizar
    documento_de_orden                un documento emitido, tal cual se
                                      entrego
    pdf_documento_de_orden            el PDF de un documento emitido
    vista_previa_documento            contenido con datos vigentes, sin
                                      emitir

Los documentos que emite el proceso se agregan dentro de los comandos que
los disparan, en la misma operacion: el comprobante de recepcion tras
PROC-REP-060 (``emitir_comprobante_recepcion_inicial``) y el comprobante
final y la garantia en la entrega o la devolucion del equipo
(``emitir_documentos_de_salida``).

Las consultas leen tambien una Orden cerrada: un documento emitido se
puede volver a ver e imprimir siempre, sin modificar la Orden.
"""

from dataclasses import dataclass
from datetime import datetime

from app.domain.models import (
    DocumentoEmitido,
    OrdenReparacion,
    TipoDocumento,
    TipoTextoLegal,
    TrabajoEnDocumento,
)
from app.repositories import EntidadPersistidaNoEncontradaError
from app.services import (
    ContextoDocumentos,
    PrecondicionInvalidaError,
    contenido_comprobante_autorizacion,
    contenido_comprobante_entrega,
    contenido_comprobante_ingreso,
    contenido_comprobante_recepcion,
    contenido_de,
    documento_emitido,
    documentos_previsualizables,
    registrar_documento,
    ultimo_documento,
)
from app.services import (
    emitir_comprobante_autorizacion as emitir_comprobante_autorizacion_srv,
)
from app.services import (
    emitir_comprobante_recepcion as emitir_comprobante_recepcion_servicio,
)
from app.services.documentos import orden_de_recepcion_vigente

from .consultas import nombres_de_tipo_por_detalle
from .contexto import ApplicationContext
from .documentos_pdf import es_comprobante_de_ingreso, pdf_de_documento
from .modificacion import orden_para_modificar
from .pin_desbloqueo import PinParaImpresion, pin_para_impresion


@dataclass(frozen=True)
class DocumentosDeOrden:
    """Documentos de una Orden para consulta."""

    orden: OrdenReparacion
    emitidos: list[DocumentoEmitido]
    previsualizables: list[TipoDocumento]


def _detalles_reclamados(
    contexto: ApplicationContext,
    orden: OrdenReparacion,
) -> list[TrabajoEnDocumento]:
    """Detalles de la Orden original que reclama una garantia RMA.

    Se leen de la Orden origen (que nunca se modifica), con el nombre de
    su Tipo. Si ya no se encuentran, figura el ID.
    """
    if orden.orden_origen_id is None or not orden.detalles_origen_ids:
        return []
    try:
        origen = contexto.ordenes.obtener(orden.orden_origen_id)
    except EntidadPersistidaNoEncontradaError:
        origen = None
    detalles = {
        detalle.id: detalle
        for detalle in (origen.reparaciones_detail if origen else [])
    }
    nombres = nombres_de_tipo_por_detalle(contexto, origen) if origen else {}
    reclamados = []
    for detalle_id in orden.detalles_origen_ids:
        detalle = detalles.get(detalle_id)
        reclamados.append(
            TrabajoEnDocumento(
                detalle_id=detalle_id,
                tipo_reparacion_id=(
                    detalle.tipo_reparacion_id if detalle else detalle_id
                ),
                nombre=nombres.get(detalle_id, detalle_id),
            )
        )
    return reclamados


def contexto_documentos(
    contexto: ApplicationContext,
    orden: OrdenReparacion,
) -> ContextoDocumentos:
    """Datos de catalogo que se copian al documento al emitirlo."""
    catalogos = contexto.catalogos
    return ContextoDocumentos(
        empresa=catalogos.obtener_datos_empresa(),
        # DEC-AJ-09: la version vigente de los terminos y condiciones.
        terminos=catalogos.obtener_texto_legal_vigente(
            TipoTextoLegal.TERMINOS_CONDICIONES_ENTREGA
        ),
        usuarios={
            usuario.id: usuario.nombre
            for usuario in catalogos.listar_usuarios()
        },
        tipos={
            tipo.id: tipo.nombre
            for tipo in catalogos.listar_tipos_reparacion()
        },
        medios={
            medio.id: medio.nombre for medio in catalogos.listar_medios_pago()
        },
        detalles_reclamados=_detalles_reclamados(contexto, orden),
        zona_horaria=contexto.zona_horaria,
    )


# --- Emision dentro de los comandos del proceso ------------------------------


def emitir_comprobante_recepcion_inicial(
    contexto: ApplicationContext,
    orden: OrdenReparacion,
    *,
    usuario_id: str,
    fecha: datetime,
) -> OrdenReparacion:
    """Tras PROC-REP-060: emite la version 1 si todavia no hay ninguna.

    Sin la marca del nodo (el Origen no lo exige) no emite nada.
    """
    if not orden.documentos.comprobante_recepcion.generado:
        return orden
    if ultimo_documento(orden, TipoDocumento.COMPROBANTE_RECEPCION):
        return orden
    orden, _, _ = registrar_documento(
        orden,
        contenido=contenido_comprobante_recepcion(
            orden, contexto_documentos(contexto, orden)
        ),
        fecha=fecha,
        usuario_id=usuario_id,
    )
    return orden


def emitir_documentos_de_salida(
    contexto: ApplicationContext,
    orden: OrdenReparacion,
    *,
    usuario_id: str,
    fecha: datetime,
) -> OrdenReparacion:
    """El comprobante de la salida del equipo (entrega o devolucion).

    Se emite con la salida ya registrada, en la misma operacion: la
    garantia empieza con esa entrega. DEC-AJ-04: la entrega emite un solo
    documento, el Comprobante de entrega y garantia, con la garantia de
    cada trabajo y los terminos y condiciones; ya no se emite el
    certificado de garantia aparte (los emitidos antes no cambian).
    """
    datos = contexto_documentos(contexto, orden)
    orden, _, _ = registrar_documento(
        orden,
        contenido=contenido_comprobante_entrega(orden, datos),
        fecha=fecha,
        usuario_id=usuario_id,
    )
    return orden


# --- Comando -----------------------------------------------------------------


def emitir_comprobante_recepcion(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    motivo: str | None = None,
) -> OrdenReparacion:
    """Recepcion emite una version nueva del comprobante de recepcion.

    Exige motivo si ya habia una version; un reintento con el mismo
    contenido devuelve la vigente sin duplicarla.
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        datos = contexto_documentos(contexto, orden)
        # DEC-AJ-84: la Orden de Recepcion de un ingreso con trabajos es el
        # comprobante de ingreso; su version nueva es la de ese documento.
        con_ingreso = ultimo_documento(
            orden, TipoDocumento.COMPROBANTE_INGRESO
        )
        orden, _ = emitir_comprobante_recepcion_servicio(
            orden,
            usuario=usuario,
            contenido=(
                contenido_comprobante_ingreso(orden, datos)
                if con_ingreso
                else contenido_comprobante_recepcion(orden, datos)
            ),
            fecha=fecha,
            motivo=motivo,
        )
        contexto.ordenes.guardar(orden)
    return orden


# DEC-AJ-84 (REQ004): la Orden de Recepcion reemplaza al comprobante de
# autorizacion; ya no se emiten nuevos. Los emitidos se conservan y sus
# reglas siguen vigentes (las pruebas de esos documentos lo habilitan).
EMISION_COMPROBANTE_AUTORIZACION = False


def emitir_comprobante_autorizacion(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
) -> OrdenReparacion:
    """Recepcion emite el comprobante de los trabajos autorizados.

    Solo cuando lo pide (el boton): el proceso nunca lo emite. Si lo
    autorizado no cambio desde la ultima version, no se crea otra; si
    cambio, la version nueva lleva el motivo calculado y la anterior se
    conserva. DEC-AJ-84: deshabilitado (``EMISION_COMPROBANTE_AUTORIZACION``).
    """
    if not EMISION_COMPROBANTE_AUTORIZACION:
        raise PrecondicionInvalidaError(
            "El comprobante de autorizacion ya no se emite: los trabajos, "
            "sus precios y garantias figuran en la Orden de Recepcion."
        )
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with orden_para_modificar(contexto, orden_id) as orden:
        orden, _, creado = emitir_comprobante_autorizacion_srv(
            orden,
            usuario=usuario,
            contenido=contenido_comprobante_autorizacion(
                orden, contexto_documentos(contexto, orden)
            ),
            fecha=fecha,
        )
        if creado:
            contexto.ordenes.guardar(orden)
    return orden


# --- Consultas ---------------------------------------------------------------


def documentos_de_orden(
    contexto: ApplicationContext,
    orden_id: str,
) -> DocumentosDeOrden:
    """Documentos emitidos de la Orden (abierta o cerrada)."""
    orden = contexto.ordenes.obtener(orden_id)
    return DocumentosDeOrden(
        orden=orden,
        emitidos=list(orden.documentos.emitidos),
        previsualizables=documentos_previsualizables(orden),
    )


def documento_de_orden(
    contexto: ApplicationContext,
    orden_id: str,
    documento_id: str,
) -> DocumentoEmitido:
    """Un documento emitido, tal como se entrego."""
    return documento_emitido(contexto.ordenes.obtener(orden_id), documento_id)


def pdf_documento_de_orden(
    contexto: ApplicationContext,
    orden_id: str,
    documento_id: str,
    *,
    usuario_id: str | None = None,
    con_pin: bool = False,
) -> tuple[str, bytes]:
    """Nombre de archivo y PDF de un documento emitido (solo lectura).

    Se arma desde el snapshot: no modifica la Orden ni deja nada en su
    historial (descargar o compartir no prueba que el cliente lo recibio).

    REQ027 (DEC-AJ-103): ``con_pin`` (la impresion); ver
    ``pdf_para_imprimir``.
    """
    nombre, contenido, _ = pdf_para_imprimir(
        contexto,
        orden_id,
        documento_id,
        usuario_id=usuario_id,
        con_pin=con_pin,
    )
    return nombre, contenido


def pdf_para_imprimir(
    contexto: ApplicationContext,
    orden_id: str,
    documento_id: str,
    *,
    usuario_id: str | None = None,
    con_pin: bool = True,
) -> tuple[str, bytes, PinParaImpresion]:
    """REQ027 (DEC-AJ-103; D2 y D5 del PO, 29/12/2026): la impresion de la
    VERSION VIGENTE del comprobante de ingreso (la Orden de Recepcion
    vigente, DEC-AJ-84) lleva el PIN de desbloqueo vigente, leido en este
    momento: solo si existe, el equipo sigue en el servicio y
    ``usuario_id`` puede verlo. Una version anterior se reimprime sin PIN.
    El documento emitido no cambia y nunca lo guarda; si el PIN ya se
    elimino, ninguna impresion lo recupera. El tercer valor dice si habia
    un PIN que no se pudo leer (para avisarlo)."""
    orden = contexto.ordenes.obtener(orden_id)
    documento = documento_emitido(orden, documento_id)
    pin = PinParaImpresion()
    vigente = orden_de_recepcion_vigente(orden)
    if (
        con_pin
        and es_comprobante_de_ingreso(documento.contenido)
        and vigente is not None
        and vigente.id == documento.id
    ):
        pin = pin_para_impresion(
            contexto, orden_id=orden_id, usuario_id=usuario_id
        )
    nombre, contenido = pdf_de_documento(
        documento, zona_horaria=contexto.zona_horaria, pin=pin.pin
    )
    return nombre, contenido, pin


def vista_previa_documento(
    contexto: ApplicationContext,
    orden_id: str,
    tipo: TipoDocumento,
):
    """Contenido de un documento con los datos vigentes, sin emitirlo."""
    orden = contexto.ordenes.obtener(orden_id)
    if tipo not in documentos_previsualizables(orden):
        raise PrecondicionInvalidaError(
            f"La Orden {orden.id} no tiene vista previa de {tipo.value} en "
            "su estado actual."
        )
    return contenido_de(orden, tipo, contexto_documentos(contexto, orden))
