"""Documentos de la Orden.

Nodos cubiertos: PROC-REP-050/060 (comprobante de recepcion) y
PROC-REP-280 (comprobante final y garantia de reparacion).
Features: FEAT-REP-001, FEAT-REP-007, FEAT-REP-008.

El comprobante de autorizacion no es un nodo del proceso: lo emite
Recepcion a pedido (``emitir_comprobante_autorizacion``, ACC-REP-060) con
los trabajos que el cliente autorizo. Convive con el de recepcion, que sigue
siendo la constancia de ingreso y custodia del equipo; una version nueva de
este a pedido queda como ACC-REP-002.

Dos niveles:

- las marcas del proceso (``generar_comprobante_recepcion`` y
  ``generar_comprobante_final``): que el nodo emitio el documento;
- el documento emitido (``registrar_documento``): un snapshot inmutable de
  los datos con que se entrego, armado por ``contenido_*``. No se genera
  ningun PDF: el snapshot reproduce la version imprimible.

Una version nueva de un documento ya emitido exige motivo y conserva la
anterior. Volver a emitir el mismo contenido (un reintento) devuelve el
documento existente: nunca se duplica.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone, tzinfo
from decimal import Decimal

from app.domain.garantia import vencimiento_garantia
from app.domain.models import (
    FORMATO_ORDEN_RECEPCION,
    PLANTILLA_INSTITUCIONAL,
    AjusteEnDocumento,
    CoberturaGarantia,
    ContenidoComprobanteAutorizacion,
    ContenidoComprobanteEntrega,
    ContenidoComprobanteIngreso,
    ContenidoComprobanteRecepcion,
    ContenidoDocumento,
    ContenidoGarantia,
    DatosEmpresa,
    DescuentoEnDocumento,
    DevolucionDineroEnDocumento,
    Documento,
    DocumentoEmitido,
    EntregaEquipo,
    EstadoControl,
    EstadoCustodia,
    EstadoReparacionDetail,
    EstadoWorkflow,
    GarantiaOrdenEnDocumento,
    OrdenReparacion,
    OrigenAutorizacion,
    OrigenDiagnostico,
    OrigenOrden,
    PagoEnDocumento,
    PoliticaGarantiaRma,
    RegistroAutorizacionCliente,
    ReparacionDetail,
    ResultadoAutorizacion,
    TextoLegal,
    TipoDocumento,
    TipoEntrega,
    TrabajoAutorizadoEnDocumento,
    TrabajoCanceladoEnDocumento,
    TrabajoEnDocumento,
    TrabajoPrecioPendienteEnDocumento,
    TrabajoRealizadoEnDocumento,
    Usuario,
    UsuarioEnDocumento,
    importe_de_descuento,
)
from app.domain.politicas import CondicionComercial, politica_de

from . import garantia_orden, permisos
from .autorizacion import validar_alguno_de
from .autorizacion_cliente import (
    decision_vigente,
    requiere_autorizacion_cliente,
)
from .custodia import (
    ROLES_RECEPCION_EQUIPO,
    checkin_de,
    estado_custodia,
    tipo_de_entrega,
)
from .descuentos import descripcion_de_descuento
from .exceptions import EntidadNoEncontradaError, PrecondicionInvalidaError
from .ordenes import fecha_de_entrega
from .pagos import condicion_entrega_cumplida, motivo_de_entrega_bloqueada
from .reparaciones import nombre_del_trabajo
from .revisiones import finalizada_sin_reparacion, lista_para_cierre
from .workflow import registrar_accion_funcional, registrar_paso

# Emision a pedido de un documento: accion funcional sin nodo propio, con
# la System Action de CADA documento. ACC-REP-026 es la entrega del equipo
# (traceability/hp-rep-001.yaml) y nunca se usa para emitir documentos.
ACCION_EMITIR_COMPROBANTE_RECEPCION = "ACC-REP-002"
ACCION_EMITIR_COMPROBANTE_AUTORIZACION = "ACC-REP-060"

SIGLA_DOCUMENTO = {
    TipoDocumento.COMPROBANTE_RECEPCION: "REC",
    TipoDocumento.COMPROBANTE_ENTREGA: "ENT",
    TipoDocumento.GARANTIA: "GAR",
    TipoDocumento.COMPROBANTE_AUTORIZACION: "AUT",
    TipoDocumento.COMPROBANTE_INGRESO: "ING",
}

# Documentos que listan trabajos autorizados: el de ingreso (al ingresar)
# y el de autorizacion (autorizaciones posteriores).
_CON_TRABAJOS_AUTORIZADOS = (
    TipoDocumento.COMPROBANTE_INGRESO,
    TipoDocumento.COMPROBANTE_AUTORIZACION,
)

# Lo emite quien registra la decision del cliente (PROC-REP-046).
ROLES_COMPROBANTE_AUTORIZACION = permisos.COMPROBANTE_AUTORIZACION

# DEC-AJ-98 (P-50): la autorizacion del cliente ya no es una etapa; el
# comprobante de custodia no lista trabajos ni importes, asi que solo deja de
# decir que cada trabajo requiere la autorizacion del cliente. «No es un
# comprobante de pago.» lo anteponen el visor y el PDF a toda leyenda. Solo
# cambia lo que se emita desde ahora (cada documento conserva su leyenda).
LEYENDA_RECEPCION = (
    "Este comprobante acredita la recepción del equipo en las condiciones "
    "indicadas."
)
LEYENDA_RECEPCION_GARANTIA = (
    "Este comprobante acredita la recepcion del equipo en las condiciones "
    "indicadas para su revision en garantia. No implica que el reclamo este "
    "aceptado ni compromete ningun cobro."
)
LEYENDA_INGRESO = (
    "Constancia de recepción del equipo en las condiciones indicadas y de "
    "la autorización de los trabajos detallados con su precio. No es un "
    "comprobante de pago ni una factura, y no requiere firma."
)
# DEC-AJ-84: la Orden de Recepcion lleva las firmas del cliente y del local.
LEYENDA_ORDEN_RECEPCION = (
    "Constancia de recepción del equipo en las condiciones indicadas y de "
    "la autorización de los trabajos detallados con su precio. No es un "
    "comprobante de pago ni una factura."
)
# P-50 (REQ007.6): la Orden de Recepcion con trabajos de precio pendiente.
# Texto aprobado por el PO en el cierre conjunto con REQ023 (21/12/2026),
# tal cual. «No es un comprobante de pago.» lo anteponen el visor y el PDF a
# toda leyenda: repetirlo al final lo duplicaba. Solo cambia lo que se emita
# desde ahora: cada documento emitido conserva su leyenda.
LEYENDA_ORDEN_RECEPCION_PRECIOS_PENDIENTES = (
    "Los trabajos e importes indicados corresponden a las reparaciones "
    "registradas al momento del ingreso. Los precios pendientes de "
    "definición serán determinados posteriormente. El importe total podrá "
    "variar según los trabajos y repuestos necesarios."
)
LEYENDA_AUTORIZACION = (
    "Este comprobante detalla los trabajos que el cliente autorizó y su "
    "precio. No es un comprobante de pago ni una factura, y no requiere "
    "firma. Los trabajos pendientes, rechazados o cancelados no figuran."
)



def _es_garantia_rma(orden: OrdenReparacion) -> bool:
    """El Origen vigente es Garantia RMA (REQ025: una Orden reclasificada
    conserva ``orden_origen_id`` pero ya es de Cliente Externo)."""
    return orden.origen is OrigenOrden.RMA_GARANTIA_REPARACION

def generar_comprobante_recepcion(
    orden: OrdenReparacion,
    *,
    fecha: datetime,
) -> OrdenReparacion:
    """PROC-REP-050 -> PROC-REP-060 si corresponde (FEAT-REP-001).

    La rama la fija ``PoliticaOrigen.requiere_comprobante_recepcion``
    (BR-REP-016), no un origen hardcodeado: CLIENTE_EXTERNO y
    RMA_GARANTIA_REPARACION lo exigen, RT_INTERNO no (HP-REP-002 no
    acredita que un cliente dejo el equipo, no hay cliente). Cuando la
    politica dice "No", PROC-REP-050 igual queda registrado -la decision
    se tomo- pero PROC-REP-060 no se ejecuta.

    PROC-REP-060 es ACT-SYSTEM: no lo ejecuta una persona, asi que no
    recibe Usuario y el historial queda sin actor humano.
    """
    if orden.documentos.comprobante_recepcion.generado:
        raise PrecondicionInvalidaError(
            "El comprobante de recepcion ya fue generado."
        )

    requiere = politica_de(orden.origen).requiere_comprobante_recepcion

    nueva_orden = registrar_paso(
        orden,
        process_id="PROC-REP-050",
        accion="REQUIERE_COMPROBANTE_RECEPCION",
        fecha=fecha,
        observacion="Si" if requiere else "No",
    )
    if not requiere:
        return nueva_orden

    nueva_orden = registrar_paso(
        nueva_orden,
        process_id="PROC-REP-060",
        accion="GENERAR_COMPROBANTE_RECEPCION",
        fecha=fecha,
    )
    nueva_orden.documentos.comprobante_recepcion = Documento(
        generado=True,
        fecha_generacion=fecha,
    )
    return nueva_orden


def aplicar_politica_garantia_rma(
    orden: OrdenReparacion,
    fecha: datetime,
    zona_horaria: tzinfo = timezone.utc,
) -> OrdenReparacion:
    """DEC-MI-01: la garantia de los trabajos hechos dentro de una garantia
    RMA, segun la politica copiada de su Tipo.

    SIN_GARANTIA: 0 dias. PLAZO_RESTANTE: los dias que le quedaban a la
    garantia del Detalle origen al entregar (nunca negativos).
    NUEVO_PLAZO o sin definir (ABI-38): el plazo del Tipo, como antes. Un
    ajuste manual nunca se pisa.
    """
    if orden.origen is not OrigenOrden.RMA_GARANTIA_REPARACION:
        return orden
    if garantia_orden.es_por_orden(orden):
        # D-G14 (DEC-AJ-93): la garantia de la Orden RMA es el plazo que le
        # queda a la garantia original; no se extiende.
        return garantia_orden.aplicar_garantia_rma(
            orden, fecha.astimezone(zona_horaria).date()
        )
    vencimientos = {
        v.detalle_id: v.vence for v in orden.vigencia_garantia_origen
    }
    entrega = fecha.astimezone(zona_horaria).date()
    nueva = orden.model_copy(deep=True)
    for detalle in nueva.reparaciones_detail:
        if (
            detalle.ajustes_garantia
            or detalle.estado is EstadoReparacionDetail.CANCELADO
        ):
            continue
        politica = detalle.politica_garantia_rma
        if politica is PoliticaGarantiaRma.SIN_GARANTIA:
            detalle.garantia_dias = 0
        elif politica is PoliticaGarantiaRma.PLAZO_RESTANTE:
            vence = vencimientos.get(detalle.detalle_origen_id)
            detalle.garantia_dias = (
                max((vence - entrega).days, 0) if vence is not None else 0
            )
    return nueva


def generar_comprobante_final(
    orden: OrdenReparacion,
    *,
    fecha: datetime,
    zona_horaria: tzinfo = timezone.utc,
) -> OrdenReparacion:
    """PROC-REP-280: comprobante final y garantia de reparacion.

    Se genera DESPUES de que PROC-REP-265 confirma la condicion de
    entrega, para que el saldo informado sea el definitivo.

    La garantia de reparacion se emite unicamente si hubo reparacion: una
    Orden SIN_REPARACION (PROC-REP-069, BR-REP-010) recibe el comprobante
    final con Subtotal 0 y sin garantia.
    """
    if not lista_para_cierre(orden):
        raise PrecondicionInvalidaError(
            f"El comprobante final se emite sobre una Orden con resultado "
            f"(REPARACION_LISTA o SIN_REPARACION); esta en "
            f"{orden.estado_workflow.value}."
        )
    if orden.current_process != "PROC-REP-265":
        raise PrecondicionInvalidaError(
            "Falta validar la condicion de entrega (PROC-REP-265) "
            "antes de emitir el comprobante final; la Orden esta en "
            f"{orden.current_process}."
        )
    if not condicion_entrega_cumplida(orden):
        raise PrecondicionInvalidaError(
            f"No se emite el comprobante final con "
            f"{motivo_de_entrega_bloqueada(orden)}."
        )
    return marcar_comprobante_final(
        orden, fecha=fecha, zona_horaria=zona_horaria
    )


def marcar_comprobante_final(
    orden: OrdenReparacion,
    *,
    fecha: datetime,
    zona_horaria: tzinfo = timezone.utc,
) -> OrdenReparacion:
    """PROC-REP-280 sin volver a validar: el paso y sus marcas.

    Lo usan ``generar_comprobante_final`` despues de sus controles y la
    entrega (``services.entrega``), que ya los hizo en la misma operacion.
    DEC-AJ-04: la garantia es parte del Comprobante de entrega y garantia;
    la marca ``garantia_reparacion`` sigue diciendo que se emitio (con
    reparacion), sin un certificado aparte.
    """
    orden = aplicar_politica_garantia_rma(orden, fecha, zona_horaria)
    sin_reparacion = finalizada_sin_reparacion(orden)
    observacion = f"Total {orden.total} / Saldo {orden.saldo}"
    if sin_reparacion:
        observacion += " / SIN_REPARACION: sin garantia de reparacion"

    nueva_orden = registrar_paso(
        orden,
        process_id="PROC-REP-280",
        accion="GENERAR_COMPROBANTE_FINAL",
        fecha=fecha,
        observacion=observacion,
    )
    nueva_orden.documentos.comprobante_final = Documento(
        generado=True,
        fecha_generacion=fecha,
    )
    if not sin_reparacion:
        nueva_orden.documentos.garantia_reparacion = Documento(
            generado=True,
            fecha_generacion=fecha,
        )
    return nueva_orden


# --- Contenido de los documentos ---------------------------------------------


@dataclass(frozen=True)
class ContextoDocumentos:
    """Datos de catalogo que un documento copia al emitirse.

    Los arma la capa de aplicacion. Se copian al snapshot (nombres de
    usuario, de Tipo de Reparacion y de medio de pago, datos de la
    empresa) para que un cambio de catalogo posterior no altere lo que se
    le entrego al cliente. ``zona_horaria`` fija el dia calendario de un
    vencimiento. ``terminos`` es la version vigente de los terminos y
    condiciones (DEC-AJ-09): el Comprobante de entrega y garantia guarda
    su copia.
    """

    empresa: DatosEmpresa
    terminos: TextoLegal | None = None
    usuarios: Mapping[str, str] = field(default_factory=dict)
    tipos: Mapping[str, str] = field(default_factory=dict)
    medios: Mapping[str, str] = field(default_factory=dict)
    detalles_reclamados: Sequence[TrabajoEnDocumento] = ()
    zona_horaria: tzinfo = timezone.utc


def _usuario(
    contexto: ContextoDocumentos,
    usuario_id: str | None,
) -> UsuarioEnDocumento | None:
    if usuario_id is None:
        return None
    return UsuarioEnDocumento(
        id=usuario_id, nombre=contexto.usuarios.get(usuario_id, usuario_id)
    )


def _datos_comunes(
    orden: OrdenReparacion,
    contexto: ContextoDocumentos,
) -> dict:
    return {
        "empresa": contexto.empresa.model_copy(deep=True),
        "orden_id": orden.id,
        "origen": orden.origen,
        "fecha_ingreso": orden.created_at,
        "cliente": (
            orden.cliente.model_copy(deep=True) if orden.cliente else None
        ),
        "referencia_rt": orden.referencia_rt,
        "equipo": orden.equipo.model_copy(deep=True),
        # REQ025 (DEC-AJ-101): una Orden reclasificada conserva su Orden
        # original, pero sus documentos nuevos ya no son de una garantia.
        "orden_origen_id": (
            orden.orden_origen_id if _es_garantia_rma(orden) else None
        ),
        "detalles_reclamados": [
            trabajo.model_copy(deep=True)
            for trabajo in contexto.detalles_reclamados
        ]
        if _es_garantia_rma(orden)
        else [],
    }


def _es_cobrable(orden: OrdenReparacion) -> bool:
    return (
        politica_de(orden.origen).condicion_comercial
        == CondicionComercial.COBRABLE
    )


def _realizados(orden: OrdenReparacion):
    """Detalles realizados y aprobados en control (nunca los cancelados)."""
    return [
        detalle
        for detalle in orden.reparaciones_detail
        if detalle.estado is EstadoReparacionDetail.COMPLETO
        and detalle.control_estado is EstadoControl.APROBADO
    ]


def contenido_comprobante_recepcion(
    orden: OrdenReparacion,
    contexto: ContextoDocumentos,
) -> ContenidoComprobanteRecepcion:
    """Comprobante de recepcion con los datos vigentes del ingreso.

    No lista Detalles ni precios: acredita la recepcion, no una
    reparacion autorizada. Informa el estado de la custodia tal como esta
    (puede emitirse con la recepcion fisica todavia sin confirmar).
    """
    recepcion = orden.recepcion
    confirmacion = recepcion.confirmacion if recepcion else None
    return ContenidoComprobanteRecepcion(
        **_datos_comunes(orden, contexto),
        estado_fisico=recepcion.datos.estado_fisico if recepcion else None,
        accesorios=list(recepcion.datos.accesorios) if recepcion else [],
        observaciones=recepcion.datos.observaciones if recepcion else None,
        observaciones_unificadas=(
            recepcion.datos.observaciones_unificadas if recepcion else False
        ),
        notas=_notas_visibles(recepcion),
        **_datos_del_ingreso(recepcion.datos if recepcion else None),
        registrado_por=(
            _usuario(contexto, recepcion.registrado_por) if recepcion else None
        ),
        registrado_en=recepcion.registrado_en if recepcion else None,
        recepcion_fisica=estado_custodia(orden),
        confirmada_por=(
            _usuario(contexto, confirmacion.usuario_id)
            if confirmacion
            else None
        ),
        confirmada_en=confirmacion.fecha if confirmacion else None,
        leyenda=(
            LEYENDA_RECEPCION_GARANTIA
            if _es_garantia_rma(orden)
            else LEYENDA_RECEPCION
        ),
        # DEC-AJ-84: sin trabajos todavia no hay total; solo la sena.
        checkin=checkin_de(orden),
        pagado=_pagado(orden),
        garantia_orden=_garantia_orden_en_documento(orden, contexto),
        resultado_checkin=garantia_orden.resultado_vigente(orden),
    )


def _garantia_orden_en_documento(
    orden: OrdenReparacion,
    contexto: ContextoDocumentos,
    *,
    con_vencimiento: bool = False,
) -> GarantiaOrdenEnDocumento | None:
    """DEC-AJ-93: la garantia de la Orden POR_ORDEN para un documento;
    ``None`` en una Orden con garantia por trabajo (formato de siempre).
    ``con_vencimiento``: en la entrega, el ultimo dia de la garantia."""
    garantia = orden.garantia
    if not garantia_orden.es_por_orden(orden) or garantia is None:
        return None
    return GarantiaOrdenEnDocumento(
        pendiente=garantia.dias is None,
        dias=garantia.dias,
        vence=(
            garantia_orden.vencimiento(
                orden, fecha_de_entrega(orden), contexto.zona_horaria
            )
            if con_vencimiento
            else None
        ),
        vence_referencia=garantia.vence_referencia,
        rma=orden.origen is OrigenOrden.RMA_GARANTIA_REPARACION,
    )


def _pagado(orden: OrdenReparacion) -> Decimal | None:
    """DEC-AJ-84: lo cobrado (la sena), neto de devoluciones; ``None`` si
    no se cobro nada."""
    resumen = orden.resumen_pago
    pagado = resumen.pagado - resumen.devuelto
    return pagado if pagado > 0 else None


def _datos_del_ingreso(datos) -> dict:
    """Lo que el ingreso agrega a los comprobantes de recepcion y de
    ingreso: el trabajo solicitado (DEC-AJ-05), la verificacion de
    funcionalidades con sus observaciones (DEC-AJ-07, informativa: no es el
    check-in de entrega) y la marca «IMEI no disponible» (DEC-AJ-06)."""
    if datos is None:
        return {}
    return {
        "trabajo_solicitado": datos.trabajo_solicitado,
        "funcionalidades_verificadas": datos.funcionalidades_verificadas,
        "observaciones_verificacion": datos.observaciones_verificacion,
        "imei_no_disponible": datos.imei_no_disponible,
    }


def _notas_visibles(recepcion) -> list[str]:
    """Las notas posteriores que ve el cliente: nunca las internas."""
    if recepcion is None:
        return []
    return [nota.texto for nota in recepcion.notas if not nota.interna]


def _descuento_en_documento(
    orden: OrdenReparacion, trabajos: Iterable[tuple[str, Decimal]]
) -> DescuentoEnDocumento | None:
    """Los Ajustes Comerciales vigentes sobre esos trabajos (id, precio).

    Los de cada trabajo descuentan sobre su precio y el de la Orden sobre
    lo que queda (DC09, DEC-MI-03: no se prorratea). Un solo renglon con
    todos, si descuentan algo.
    """
    partes: list[str] = []
    motivos: list[str] = []
    subtotal = Decimal("0")
    de_trabajos = Decimal("0")
    for detalle_id, precio in trabajos:
        subtotal += precio
        registro = orden.ajuste_de_detalle(detalle_id)
        importe = importe_de_descuento(precio, registro)
        if registro is not None and importe > 0:
            de_trabajos += importe
            partes.append(
                f"{descripcion_de_descuento(registro)} ({detalle_id})"
            )
            motivos.append(registro.motivo)
    vigente = orden.descuento_vigente
    de_orden = importe_de_descuento(subtotal - de_trabajos, vigente)
    if vigente is not None and de_orden > 0:
        partes.append(
            descripcion_de_descuento(vigente)
            + (" sobre la Orden" if partes else "")
        )
        motivos.append(vigente.motivo)
    if not partes:
        return None
    return DescuentoEnDocumento(
        descripcion="; ".join(partes),
        motivo="; ".join(dict.fromkeys(motivos)),
        importe=de_trabajos + de_orden,
    )


def _ajustes_en_documento(
    orden: OrdenReparacion, trabajos: Iterable[tuple[str, Decimal]]
) -> tuple[dict[str, AjusteEnDocumento], AjusteEnDocumento | None]:
    """DEC-AJ-10 (D-10.5): el Ajuste Comercial de cada trabajo y el de la
    Orden por separado, con su clase. Las mismas cuentas que
    ``_descuento_en_documento``: el de la Orden sobre lo que queda."""
    por_trabajo: dict[str, AjusteEnDocumento] = {}
    subtotal = Decimal("0")
    de_trabajos = Decimal("0")
    for detalle_id, precio in trabajos:
        subtotal += precio
        registro = orden.ajuste_de_detalle(detalle_id)
        importe = importe_de_descuento(precio, registro)
        if registro is not None and importe > 0:
            de_trabajos += importe
            por_trabajo[detalle_id] = AjusteEnDocumento(
                clase=registro.clase,
                descripcion=descripcion_de_descuento(registro),
                importe=importe,
            )
    vigente = orden.descuento_vigente
    de_orden = importe_de_descuento(subtotal - de_trabajos, vigente)
    ajuste_orden = (
        AjusteEnDocumento(
            clase=vigente.clase,
            descripcion=descripcion_de_descuento(vigente),
            importe=de_orden,
        )
        if vigente is not None and de_orden > 0
        else None
    )
    return por_trabajo, ajuste_orden


def _con_ajuste(trabajo, por_trabajo: dict[str, AjusteEnDocumento]):
    """El trabajo con su ajuste y su precio final (sin cobro: sin nada)."""
    if trabajo.precio is None:
        return trabajo
    ajuste = por_trabajo.get(trabajo.detalle_id)
    return trabajo.model_copy(
        update={
            "ajuste": ajuste,
            "precio_final": trabajo.precio
            - (ajuste.importe if ajuste else Decimal("0")),
        }
    )


def _salida_registrada(orden: OrdenReparacion) -> EntregaEquipo | None:
    return orden.entrega or orden.devolucion


def _resultado(orden: OrdenReparacion, tipo_entrega: TipoEntrega) -> str:
    if orden.estado_workflow is EstadoWorkflow.CANCELADA:
        resultado = "Orden cancelada: el equipo se devuelve sin reparar"
    elif finalizada_sin_reparacion(orden):
        paso = next(
            paso
            for paso in orden.historial
            if paso.process_id == "PROC-REP-069"
        )
        resultado = f"Finalizada sin reparacion ({paso.observacion})"
    elif tipo_entrega is TipoEntrega.REPARACION_TERMINADA:
        resultado = "Reparacion terminada y aprobada en control"
    elif orden.reparaciones_detail and all(
        detalle.estado is EstadoReparacionDetail.CANCELADO
        for detalle in orden.reparaciones_detail
    ):
        # DC31: la devolucion se registra antes de cancelar la Orden.
        resultado = "Trabajos cancelados: el equipo se devuelve sin reparar"
    else:
        resultado = "Devolucion sin reparacion"
    if orden.orden_origen_id and not _es_cobrable(orden):
        resultado += (
            f". Garantia de la Orden {orden.orden_origen_id}: sin cargo"
        )
    return resultado


def contenido_comprobante_entrega(
    orden: OrdenReparacion,
    contexto: ContextoDocumentos,
) -> ContenidoComprobanteEntrega:
    """Comprobante final: lo realizado, lo cancelado, el cobro y la entrega.

    DEC-AJ-04: en la entrega de una reparacion es el "Comprobante de
    entrega y garantia", el unico documento de la entrega.

    Cada trabajo realizado lleva su garantia definitiva y su vencimiento
    (desde la entrega), y el comprobante el resultado del check-in. Los
    Detalles cancelados figuran aparte, como no realizados y no cobrados.
    Una Orden no cobrable no muestra importes. Si la salida del equipo
    todavia no se registro (vista previa), sus datos quedan vacios.
    """
    salida = _salida_registrada(orden)
    tipo_entrega = salida.tipo if salida else tipo_de_entrega(orden)
    cobrable = _es_cobrable(orden)
    resumen = orden.resumen_pago

    # DEC-UX-13: el recargo neto, repartido entre los trabajos elegibles.
    recargos = orden.recargo_por_detalle() if cobrable else {}

    def trabajo(detalle) -> dict:
        return {
            "detalle_id": detalle.id,
            "tipo_reparacion_id": detalle.tipo_reparacion_id,
            "nombre": nombre_del_trabajo(detalle, contexto.tipos),
            "precio": detalle.precio if cobrable else None,
            "detalle_origen_id": detalle.detalle_origen_id,
        }

    reparada = tipo_entrega is TipoEntrega.REPARACION_TERMINADA
    vigentes = [
        (d.id, d.precio)
        for d in orden.reparaciones_detail
        if d.estado is not EstadoReparacionDetail.CANCELADO
    ]
    por_trabajo, ajuste_orden = (
        _ajustes_en_documento(orden, vigentes) if cobrable else ({}, None)
    )
    return ContenidoComprobanteEntrega(
        **_datos_comunes(orden, contexto),
        estado_final=orden.estado_workflow,
        tipo_entrega=tipo_entrega,
        # DEC-AJ-04: la entrega de una reparacion es un solo documento, con
        # la garantia de cada trabajo, sus condiciones y los terminos.
        entrega_y_garantia=reparada,
        condiciones_garantia=(
            contexto.empresa.condiciones_garantia if reparada else None
        ),
        # DEC-AJ-09: la version de los terminos que se imprime con este
        # comprobante, siempre la misma aunque despues se publique otra.
        terminos=(
            contexto.terminos.model_copy(deep=True)
            if reparada and contexto.terminos is not None
            else None
        ),
        resultado=_resultado(orden, tipo_entrega),
        fecha_entrega=salida.fecha if salida else None,
        entregado_por=(
            _usuario(contexto, salida.entregado_por) if salida else None
        ),
        recibido_por=salida.recibido_por if salida else None,
        identificacion_receptor=(
            salida.identificacion_receptor if salida else None
        ),
        retira_otra_persona=salida.retira_otra_persona if salida else None,
        telefono_receptor=salida.telefono_receptor if salida else None,
        observaciones_entrega=salida.observaciones if salida else None,
        checkin=checkin_de(orden),
        trabajos_realizados=[
            _con_ajuste(
                TrabajoRealizadoEnDocumento(
                    **trabajo(detalle),
                    recargo=recargos.get(detalle.id, Decimal("0")),
                    garantia_dias=detalle.garantia_dias,
                    # BF-17: la misma fecha de entrega que el reclamo RMA y
                    # {garantia_hasta} (con el historial de una Orden
                    # anterior).
                    garantia_vence=vence_del_trabajo(
                        orden,
                        detalle,
                        fecha_de_entrega(orden),
                        contexto.zona_horaria,
                    ),
                ),
                por_trabajo,
            )
            for detalle in _realizados(orden)
        ],
        trabajos_cancelados=[
            TrabajoCanceladoEnDocumento(
                **trabajo(detalle),
                motivo=(
                    detalle.cancelacion.motivo if detalle.cancelacion else None
                ),
                origen_cancelacion=(
                    detalle.cancelacion.origen if detalle.cancelacion else None
                ),
            )
            for detalle in orden.reparaciones_detail
            if detalle.estado is EstadoReparacionDetail.CANCELADO
        ],
        cobrable=cobrable,
        subtotal=(
            orden.subtotal if cobrable and orden.descuento_aplicado else None
        ),
        descuento=(
            _descuento_en_documento(orden, vigentes) if cobrable else None
        ),
        ajuste_orden=ajuste_orden,
        ajustes_por_trabajo=cobrable,
        total=orden.total if cobrable else None,
        pagado=resumen.pagado if cobrable else None,
        devuelto=resumen.devuelto if cobrable else None,
        saldo=orden.saldo if cobrable else None,
        recargo_incorporado=(
            sum(recargos.values(), Decimal("0")) if cobrable else Decimal("0")
        ),
        recargo_cobrado=resumen.recargo_cobrado if cobrable else Decimal("0"),
        recargo_devuelto=(
            resumen.recargo_devuelto if cobrable else Decimal("0")
        ),
        pagos=[
            PagoEnDocumento(
                id=pago.id,
                fecha=pago.fecha,
                tipo_pago=pago.tipo_pago,
                medio=contexto.medios.get(pago.metodo, pago.metodo),
                monto=pago.monto,
                referencia=pago.referencia,
                recargo=pago.recargo_importe,
            )
            for pago in resumen.pagos
            if cobrable and pago.vigente
        ],
        devoluciones_dinero=[
            DevolucionDineroEnDocumento(
                id=devolucion.id,
                pago_id=devolucion.pago_id,
                fecha=devolucion.fecha,
                medio=contexto.medios.get(devolucion.medio, devolucion.medio),
                monto=devolucion.monto,
                motivo=devolucion.motivo,
                recargo=devolucion.recargo_importe,
            )
            for devolucion in resumen.devoluciones
            if cobrable
        ],
        garantia_orden=(
            _garantia_orden_en_documento(
                orden, contexto, con_vencimiento=True
            )
            if reparada
            else None
        ),
        resultado_checkin=garantia_orden.resultado_vigente(orden),
    )


def vence_del_trabajo(orden, detalle, entrega, zona_horaria):
    """El ultimo dia de garantia de un trabajo: el de su plazo o, en una
    Orden POR_ORDEN, el de la Orden (D-G14: una Garantia RMA vence con la
    original, tambien entregada el ultimo dia)."""
    if garantia_orden.es_por_orden(orden):
        return garantia_orden.vencimiento(orden, entrega, zona_horaria)
    return vencimiento_garantia(entrega, detalle.garantia_dias, zona_horaria)


def contenido_garantia(
    orden: OrdenReparacion,
    contexto: ContextoDocumentos,
) -> ContenidoGarantia:
    """Garantia de los trabajos realizados, cada uno con su plazo.

    El plazo es el snapshot de cada Detalle (``garantia_dias``): no hay una
    duracion general. Empieza con la entrega efectiva; los cancelados y no
    realizados no tienen garantia.
    """
    # BF-17: la entrega efectiva, la misma fecha que usan el reclamo RMA y
    # {garantia_hasta} (con el historial de una Orden anterior).
    fecha_inicio = fecha_de_entrega(orden)
    return ContenidoGarantia(
        **_datos_comunes(orden, contexto),
        fecha_inicio=fecha_inicio,
        coberturas=[
            CoberturaGarantia(
                detalle_id=detalle.id,
                tipo_reparacion_id=detalle.tipo_reparacion_id,
                nombre=nombre_del_trabajo(detalle, contexto.tipos),
                garantia_dias=detalle.garantia_dias,
                vence=vence_del_trabajo(
                    orden, detalle, fecha_inicio, contexto.zona_horaria
                ),
                detalle_origen_id=detalle.detalle_origen_id,
                observaciones=detalle.observaciones,
            )
            for detalle in _realizados(orden)
        ],
        condiciones=contexto.empresa.condiciones_garantia,
        observaciones_entrega=(
            orden.entrega.observaciones if orden.entrega else None
        ),
    )


# --- Comprobante de autorizacion ---------------------------------------------


def _autorizados(
    orden: OrdenReparacion,
) -> list[tuple[ReparacionDetail, RegistroAutorizacionCliente]]:
    """Detalles con una decision AUTORIZADO vigente y sin cancelar.

    Vigente es la decision sobre la definicion actual del Detalle: si se
    redefinio, la autorizacion anterior ya no cuenta (BR-REP-029). Un
    Detalle desistido o cancelado despues de autorizarse no figura.
    """
    if not requiere_autorizacion_cliente(orden):
        return []
    autorizados = []
    for detalle in orden.reparaciones_detail:
        if detalle.estado is EstadoReparacionDetail.CANCELADO:
            continue
        vigente = decision_vigente(detalle)
        if (
            vigente is not None
            and vigente.resultado is ResultadoAutorizacion.AUTORIZADO
        ):
            autorizados.append((detalle, vigente))
    return autorizados


def _trabajos_autorizados(
    orden: OrdenReparacion, contexto: ContextoDocumentos
) -> list[TrabajoAutorizadoEnDocumento]:
    return [
        TrabajoAutorizadoEnDocumento(
            detalle_id=detalle.id,
            tipo_reparacion_id=detalle.tipo_reparacion_id,
            nombre=nombre_del_trabajo(detalle, contexto.tipos),
            precio=detalle.precio,
            detalle_origen_id=detalle.detalle_origen_id,
            version_definicion=decision.version_definicion,
            autorizado_en=decision.fecha,
            canal=decision.canal,
            agregado_por_recepcion=(
                decision.origen is OrigenAutorizacion.TRABAJO_DE_RECEPCION
            ),
            autorizacion_automatica=(
                decision.origen is OrigenAutorizacion.AUTOMATICA
            ),
            registrado_por=_usuario(contexto, decision.usuario_id),
            garantia_dias=detalle.garantia_dias,
        )
        for detalle, decision in _autorizados(orden)
    ]


def _trabajos_precio_pendiente(
    orden: OrdenReparacion, contexto: ContextoDocumentos
) -> list[TrabajoPrecioPendienteEnDocumento]:
    """P-50 (REQ007.6): los trabajos vigentes (no cancelados) que cargo
    Recepcion con el precio pendiente de definicion, en un Origen que pide
    la autorizacion del cliente. No estan autorizados: el cliente no acepta
    un precio que todavia no existe (DEC-AJ-12); se autoriza al definirse
    (DEC-AJ-98). Un trabajo del Taller no figura, como hasta ahora."""
    if not requiere_autorizacion_cliente(orden):
        return []
    return [
        TrabajoPrecioPendienteEnDocumento(
            detalle_id=detalle.id,
            tipo_reparacion_id=detalle.tipo_reparacion_id,
            nombre=nombre_del_trabajo(detalle, contexto.tipos),
            version_definicion=detalle.version_definicion,
            garantia_dias=detalle.garantia_dias,
        )
        for detalle in orden.reparaciones_detail
        if precio_pendiente_en_orden_de_recepcion(detalle)
    ]


def precio_pendiente_en_orden_de_recepcion(detalle: ReparacionDetail) -> bool:
    """P-50: el trabajo figura en la Orden de Recepcion con «Precio
    pendiente de definicion». No el que definio el tecnico (no estuvo en el
    ingreso; DEC-AJ-98: se autoriza al definir su precio); si uno anterior
    a la evaluacion tecnica, sin ``origen_diagnostico``, que cargo
    Recepcion en el ingreso."""
    return (
        detalle.precio_pendiente
        and detalle.estado is not EstadoReparacionDetail.CANCELADO
        and detalle.origen_diagnostico
        is not OrigenDiagnostico.REVISION_TECNICA
    )


def contenido_comprobante_autorizacion(
    orden: OrdenReparacion,
    contexto: ContextoDocumentos,
) -> ContenidoComprobanteAutorizacion:
    """Los trabajos autorizados, cada uno con su precio y su decision.

    Con descuento vigente: el subtotal de lo autorizado, el descuento
    sobre ese subtotal y el total resultante.
    """
    trabajos = _trabajos_autorizados(orden, contexto)
    subtotal = sum((trabajo.precio for trabajo in trabajos), Decimal("0"))
    precios = [(t.detalle_id, t.precio) for t in trabajos]
    descuento = _descuento_en_documento(orden, precios)
    por_trabajo, ajuste_orden = _ajustes_en_documento(orden, precios)
    return ContenidoComprobanteAutorizacion(
        **_datos_comunes(orden, contexto),
        trabajos=[_con_ajuste(t, por_trabajo) for t in trabajos],
        subtotal_autorizado=subtotal if descuento else None,
        descuento=descuento,
        ajuste_orden=ajuste_orden,
        ajustes_por_trabajo=True,
        total_autorizado=subtotal - (descuento.importe if descuento else 0),
        leyenda=LEYENDA_AUTORIZACION,
        observaciones_unificadas=bool(
            orden.recepcion and orden.recepcion.datos.observaciones_unificadas
        ),
    )


def contenido_comprobante_ingreso(
    orden: OrdenReparacion,
    contexto: ContextoDocumentos,
) -> ContenidoComprobanteIngreso:
    """Ingreso y autorizacion en un solo documento (MVP v2).

    La recepcion (estado fisico, accesorios, observaciones del equipo,
    notas visibles y la confirmacion fisica) y los trabajos autorizados con
    su precio, el descuento y el total. Las notas internas nunca figuran.
    DEC-AJ-84 (Orden de Recepcion): tambien el check-in registrado en el
    ingreso, la garantia de cada trabajo, la sena y el saldo.
    """
    recepcion = orden.recepcion
    datos = recepcion.datos if recepcion else None
    confirmacion = recepcion.confirmacion if recepcion else None
    trabajos = _trabajos_autorizados(orden, contexto)
    subtotal = sum((trabajo.precio for trabajo in trabajos), Decimal("0"))
    precios = [(t.detalle_id, t.precio) for t in trabajos]
    descuento = _descuento_en_documento(orden, precios)
    por_trabajo, ajuste_orden = _ajustes_en_documento(orden, precios)
    trabajos = [_con_ajuste(t, por_trabajo) for t in trabajos]
    total = subtotal - (descuento.importe if descuento else 0)
    pagado = _pagado(orden)
    pendientes = _trabajos_precio_pendiente(orden, contexto)
    return ContenidoComprobanteIngreso(
        **_datos_comunes(orden, contexto),
        estado_fisico=datos.estado_fisico if datos else None,
        accesorios=list(datos.accesorios) if datos else [],
        observaciones=datos.observaciones if datos else None,
        observaciones_unificadas=(
            datos.observaciones_unificadas if datos else False
        ),
        notas=_notas_visibles(recepcion),
        **_datos_del_ingreso(datos),
        registrado_por=(
            _usuario(contexto, recepcion.registrado_por) if recepcion else None
        ),
        recepcion_fisica=estado_custodia(orden),
        confirmada_por=(
            _usuario(contexto, confirmacion.usuario_id)
            if confirmacion
            else None
        ),
        confirmada_en=confirmacion.fecha if confirmacion else None,
        trabajos=trabajos,
        subtotal=subtotal,
        descuento=descuento,
        total=total,
        leyenda=(
            LEYENDA_ORDEN_RECEPCION_PRECIOS_PENDIENTES
            if pendientes
            else LEYENDA_ORDEN_RECEPCION
        ),
        checkin=checkin_de(orden),
        pagado=pagado,
        saldo=total - (pagado or 0),
        garantia_orden=_garantia_orden_en_documento(orden, contexto),
        resultado_checkin=garantia_orden.resultado_vigente(orden),
        trabajos_precio_pendiente=pendientes,
    )


def _firma(trabajos) -> tuple:
    """Que se autorizo: Detalle, definicion autorizada y precio."""
    return tuple(
        (trabajo.detalle_id, trabajo.version_definicion, trabajo.precio)
        for trabajo in trabajos
    )


def _clases(por_trabajo, ajuste_orden) -> tuple:
    """DEC-AJ-10: la clase de cada ajuste (un cambio de descuento a
    cortesia, con el mismo valor, tambien es un cambio del comprobante)."""
    return (
        tuple(sorted((d, a.clase.value) for d, a in por_trabajo.items())),
        ajuste_orden.clase.value if ajuste_orden else None,
    )


def _firma_de(contenido) -> tuple:
    """Lo autorizado y el descuento de un documento con trabajos. Las
    clases solo en los emitidos desde DEC-AJ-10 (``None`` en los
    anteriores: no se compara lo que no guardaron)."""
    descuento = contenido.descuento
    clases = None
    if getattr(contenido, "ajustes_por_trabajo", False):
        clases = _clases(
            {t.detalle_id: t.ajuste for t in contenido.trabajos if t.ajuste},
            contenido.ajuste_orden,
        )
    return (
        _firma(contenido.trabajos),
        (descuento.descripcion, descuento.importe) if descuento else None,
        clases,
    )


def _firma_vigente(orden: OrdenReparacion) -> tuple:
    autorizados = _autorizados(orden)
    precios = [(detalle.id, detalle.precio) for detalle, _ in autorizados]
    descuento = _descuento_en_documento(orden, precios)
    return (
        tuple(
            (detalle.id, decision.version_definicion, detalle.precio)
            for detalle, decision in autorizados
        ),
        (descuento.descripcion, descuento.importe) if descuento else None,
        _clases(*_ajustes_en_documento(orden, precios)),
    )


def _firmas_distintas(documento: tuple, vigente: tuple) -> bool:
    """Un documento anterior a DEC-AJ-10 no guardo las clases: se compara
    sin ellas."""
    if documento[2] is None:
        return documento[:2] != vigente[:2]
    return documento != vigente


def autorizados_en_el_ingreso(
    orden: OrdenReparacion,
) -> frozenset[tuple[str, int]]:
    """(Detalle, version de definicion) que autorizo el comprobante de
    ingreso. Una redefinicion posterior abre otra version: esa ya no es la
    autorizacion inicial."""
    ingreso = ultimo_documento(orden, TipoDocumento.COMPROBANTE_INGRESO)
    if ingreso is None:
        return frozenset()
    return frozenset(
        (trabajo.detalle_id, trabajo.version_definicion)
        for trabajo in ingreso.contenido.trabajos
    )


def ultimo_con_trabajos_autorizados(
    orden: OrdenReparacion,
) -> DocumentoEmitido | None:
    """El ultimo documento emitido que lista lo autorizado (ingreso o
    autorizacion): contra el se decide si hace falta una version nueva."""
    for documento in reversed(orden.documentos.emitidos):
        if documento.tipo in _CON_TRABAJOS_AUTORIZADOS:
            return documento
    return None


def comprobante_autorizacion_emitible(orden: OrdenReparacion) -> bool:
    """Hay trabajos autorizados que el ultimo comprobante no refleja.

    Sin comprobante todavia, alcanza con un trabajo autorizado. Con uno ya
    emitido, solo si cambio lo autorizado (otro trabajo autorizado, uno
    cancelado o redefinido): asi un segundo clic no lo duplica.
    """
    if (
        orden.esta_cerrada
        or orden.estado_workflow is EstadoWorkflow.CANCELADA
        or not requiere_autorizacion_cliente(orden)
    ):
        return False
    vigente = _firma_vigente(orden)
    if not vigente[0]:
        return False
    ultimo = ultimo_con_trabajos_autorizados(orden)
    return ultimo is None or _firmas_distintas(
        _firma_de(ultimo.contenido), vigente
    )


def _lista(nombres: Sequence[str]) -> str:
    citados = [f"«{nombre}»" for nombre in nombres]
    if len(citados) < 2:
        return "".join(citados)
    return ", ".join(citados[:-1]) + " y " + citados[-1]


def _motivo_autorizacion(anterior, actual) -> str:
    """Motivo de una version nueva: que cambio en lo autorizado."""
    previos = {trabajo.detalle_id: trabajo for trabajo in anterior.trabajos}
    vigentes = {trabajo.detalle_id: trabajo for trabajo in actual.trabajos}
    agregados = [t.nombre for d, t in vigentes.items() if d not in previos]
    cambiados = [
        t.nombre
        for d, t in vigentes.items()
        if d in previos and _firma([t]) != _firma([previos[d]])
    ]
    quitados = [t.nombre for d, t in previos.items() if d not in vigentes]
    partes = []
    if agregados:
        partes.append(f"se autorizó {_lista(agregados)}")
    if cambiados:
        partes.append(f"cambió lo autorizado de {_lista(cambiados)}")
    if quitados:
        partes.append(
            f"{_lista(quitados)} ya no figura (cancelado o redefinido)"
        )
    if _firma_de(anterior)[1] != _firma_de(actual)[1]:
        partes.append("cambió el descuento")
    elif None not in (_firma_de(anterior)[2], _firma_de(actual)[2]) and (
        _firma_de(anterior)[2] != _firma_de(actual)[2]
    ):
        partes.append("cambió la clase del ajuste comercial")
    return "Cambiaron los trabajos autorizados: " + "; ".join(partes) + "."


def emitir_comprobante_autorizacion(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    contenido: ContenidoComprobanteAutorizacion,
    fecha: datetime,
) -> tuple[OrdenReparacion, DocumentoEmitido, bool]:
    """Recepcion emite el comprobante de los trabajos autorizados.

    Solo a pedido (nunca lo emite el proceso) y solo con algun trabajo
    autorizado. Si lo autorizado no cambio desde la ultima version, la
    devuelve sin crear otra (un doble clic no duplica). Si cambio, emite la
    version siguiente con el motivo calculado: las anteriores se conservan
    tal como se entregaron. Deja la accion en el historial (ACC-REP-060).
    """
    validar_alguno_de(usuario, ROLES_COMPROBANTE_AUTORIZACION)
    if not requiere_autorizacion_cliente(orden):
        raise PrecondicionInvalidaError(
            f"Una Orden {orden.origen.value} no registra la autorizacion "
            "del cliente: no emite comprobante de autorizacion."
        )
    if orden.estado_workflow is EstadoWorkflow.CANCELADA:
        raise PrecondicionInvalidaError(
            "La Orden esta cancelada: no emite comprobante de autorizacion."
        )
    if not contenido.trabajos:
        raise PrecondicionInvalidaError(
            "No hay trabajos autorizados por el cliente: el comprobante de "
            "autorizacion solo lista trabajos autorizados."
        )
    ultimo = ultimo_con_trabajos_autorizados(orden)
    if ultimo is not None and not _firmas_distintas(
        _firma_de(ultimo.contenido), _firma_de(contenido)
    ):
        return orden, ultimo, False

    nueva_orden, documento, creado = registrar_documento(
        orden,
        contenido=contenido,
        fecha=fecha,
        usuario_id=usuario.id,
        motivo=(
            _motivo_autorizacion(ultimo.contenido, contenido)
            if ultimo is not None
            else None
        ),
    )
    if creado:
        observacion = (
            f"{documento.id} (version {documento.version}): "
            f"{_lista([t.nombre for t in contenido.trabajos])}, total "
            f"{contenido.total_autorizado}"
        )
        if documento.motivo:
            observacion += f". {documento.motivo}"
        nueva_orden = registrar_accion_funcional(
            nueva_orden,
            accion_id=ACCION_EMITIR_COMPROBANTE_AUTORIZACION,
            accion="EMITIR_DOCUMENTO",
            fecha=fecha,
            usuario_id=usuario.id,
            observacion=observacion,
        )
    return nueva_orden, documento, creado


def emitir_comprobante_ingreso(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    contenido: ContenidoComprobanteIngreso,
    fecha: datetime,
    al_finalizar: bool = False,
) -> tuple[OrdenReparacion, DocumentoEmitido, bool]:
    """Emite el comprobante de ingreso.

    Lo emite el ingreso inicial de CLIENTE_EXTERNO (Recepcion), ya con la
    recepcion confirmada y los trabajos autorizados. Si ya existe, lo
    devuelve sin crear otro: un reintento no lo duplica. Deja ACC-REP-060
    en el historial (la recepcion ya quedo en PROC-REP-060).

    VAL-18 (DEC-AJ-27), ``al_finalizar``: lo emite «Finalizar la
    definicion», parte de una operacion que ya valido su permiso. Con un
    comprobante de ingreso anterior y otro contenido, emite la version
    siguiente con el motivo (la anterior se conserva); con el mismo
    contenido, devuelve el vigente.
    """
    if not al_finalizar:
        validar_alguno_de(usuario, ROLES_COMPROBANTE_AUTORIZACION)
    existente = ultimo_documento(orden, TipoDocumento.COMPROBANTE_INGRESO)
    if existente is not None and not al_finalizar:
        return orden, existente, False
    if not contenido.trabajos and not contenido.trabajos_precio_pendiente:
        raise PrecondicionInvalidaError(
            "El comprobante de ingreso necesita al menos un trabajo "
            "autorizado o con el precio pendiente de definicion."
        )
    motivo = None
    if existente is not None and not mismo_contenido(
        existente.contenido, contenido
    ):
        motivo = (
            _motivo_autorizacion(existente.contenido, contenido)
            if _firma_de(existente.contenido) != _firma_de(contenido)
            else "Datos de la Orden actualizados al finalizar la definicion."
        )
    nueva_orden, documento, creado = registrar_documento(
        orden,
        contenido=contenido,
        fecha=fecha,
        usuario_id=usuario.id,
        motivo=motivo,
    )
    if creado:
        observacion = (
            f"{documento.id} (comprobante de ingreso, version "
            f"{documento.version}): {_resumen_ingreso(contenido)}"
        )
        if documento.motivo:
            observacion += f". {documento.motivo}"
        nueva_orden = registrar_accion_funcional(
            nueva_orden,
            accion_id=ACCION_EMITIR_COMPROBANTE_AUTORIZACION,
            accion="EMITIR_DOCUMENTO",
            fecha=fecha,
            usuario_id=usuario.id,
            observacion=observacion,
        )
    return nueva_orden, documento, creado


def _resumen_ingreso(contenido: ContenidoComprobanteIngreso) -> str:
    """La linea del historial: los trabajos y el total; P-50, con los de
    precio pendiente aparte (el total es parcial o no hay)."""
    pendientes = [t.nombre for t in contenido.trabajos_precio_pendiente]
    if not pendientes:
        return (
            f"{_lista([t.nombre for t in contenido.trabajos])}, total "
            f"{contenido.total}"
        )
    sin_precio = f"precio pendiente de definicion: {_lista(pendientes)}"
    if not contenido.trabajos:
        return sin_precio
    return (
        f"{_lista([t.nombre for t in contenido.trabajos])}, total parcial "
        f"{contenido.total}; {sin_precio}"
    )


# --- Documentos emitidos -----------------------------------------------------


def documentos_de_tipo(
    orden: OrdenReparacion,
    tipo: TipoDocumento,
) -> list[DocumentoEmitido]:
    """Versiones emitidas de un tipo, de la primera a la ultima."""
    return [
        documento
        for documento in orden.documentos.emitidos
        if documento.tipo is tipo
    ]


def ultimo_documento(
    orden: OrdenReparacion,
    tipo: TipoDocumento,
) -> DocumentoEmitido | None:
    """La version vigente (la ultima emitida) de un tipo, si la hay."""
    versiones = documentos_de_tipo(orden, tipo)
    return versiones[-1] if versiones else None


# REQ017 (F5): lo que la Orden de Recepcion muestra de los datos del ingreso.
# Solo estos datos disparan el aviso: un pago, un precio o el check-in no
# son correcciones del ingreso. Se comparan dato por dato (no el modelo
# entero), asi un documento emitido antes de que el modelo tuviera un dato
# nuevo no aparece desactualizado por eso.
_DATOS_CLIENTE_EN_RECEPCION = ("nombre_apellido", "dni", "telefono", "email")
_DATOS_EQUIPO_EN_RECEPCION = (
    "marca",
    "modelo",
    "variante",
    "capacidad",
    "color",
    "imei",
    "numero_serie",
)


def orden_de_recepcion_vigente(
    orden: OrdenReparacion,
) -> DocumentoEmitido | None:
    """La version vigente de la Orden de Recepcion (DEC-AJ-84): el
    comprobante de ingreso si la Orden lo tiene; si no, el de recepcion."""
    return ultimo_documento(
        orden, TipoDocumento.COMPROBANTE_INGRESO
    ) or ultimo_documento(orden, TipoDocumento.COMPROBANTE_RECEPCION)


def orden_de_recepcion_reemitible(orden: OrdenReparacion) -> bool:
    """Si se puede emitir una version nueva de la Orden de Recepcion: con
    el comprobante de ingreso, solo si quedan trabajos autorizados
    vigentes (una Orden cancelada, o con todos sus trabajos cancelados, ya
    no la reemite: ``emitir_comprobante_recepcion`` la rechazaria)."""
    if ultimo_documento(orden, TipoDocumento.COMPROBANTE_INGRESO) is None:
        return True
    # P-50 (REQ007.6): tambien con trabajos de precio pendiente.
    return bool(_autorizados(orden)) or any(
        precio_pendiente_en_orden_de_recepcion(detalle)
        for detalle in orden.reparaciones_detail
    )


def _texto_comparable(valor) -> str:
    if isinstance(valor, list):
        valor = ", ".join(str(v) for v in valor)
    return " ".join(str(valor or "").split())


# El paso de la historia con el que cambian los datos del cliente de la
# Orden (``clientes.editar_datos_cliente``, ACC-REP-087).
_CLIENTE_MODIFICADO = "DATOS_CLIENTE_MODIFICADOS"


def cambios_sin_reflejar_en_orden_de_recepcion(
    orden: OrdenReparacion,
) -> list[str]:
    """REQ017 (F5): los datos del ingreso que se corrigieron despues de
    emitir la Orden de Recepcion vigente y que ese documento todavia
    muestra con el valor anterior (cliente, equipo, falla, estado fisico,
    observaciones). Vacio si no hay documento, si coincide, o si el equipo
    ya salio del local o la Orden esta cerrada (ya no se reemite).

    PO, 15/12/2026: solo con evidencia registrada de la modificacion
    posterior a la emision (la version de la recepcion que la reemplazo,
    con su fecha, o el paso «datos del cliente modificados» de la
    historia). Un dato que el documento no tenia (una Orden anterior, un
    comprobante emitido antes de registrar la recepcion) y que se completo
    sin una correccion registrada no es una modificacion: no se deduce
    historia que no existe. Registrar el IMEI real de un equipo que ingreso
    con «IMEI no disponible» si deja el documento desactualizado.

    Solo informa: el documento emitido, firmado o no, nunca cambia; la
    version nueva se emite a pedido, con motivo, y no es obligatoria.
    """
    if (
        orden.esta_cerrada
        or not politica_de(orden.origen).requiere_comprobante_recepcion
    ):
        return []
    if estado_custodia(orden) in (
        EstadoCustodia.ENTREGADO,
        EstadoCustodia.DEVUELTO,
    ):
        return []
    vigente = orden_de_recepcion_vigente(orden)
    if vigente is None:
        return []
    emitido = vigente.fecha_emision
    contenido = vigente.contenido
    datos = orden.recepcion.datos if orden.recepcion else None
    # Los estados del ingreso desde la emision: el que reemplazo cada
    # correccion posterior (su version) y el actual.
    estados = [
        (version.equipo, version.datos)
        for version in (
            orden.recepcion.versiones_anteriores if orden.recepcion else []
        )
        if version.reemplazado_en > emitido
    ]
    estados.append((orden.equipo, datos))

    def modificado(valor) -> bool:
        """Si una correccion posterior a la emision cambio ese dato."""
        return (
            len({_texto_comparable(valor(*estado)) for estado in estados}) > 1
        )

    def distinto(en_documento, actual) -> bool:
        return _texto_comparable(en_documento) != _texto_comparable(actual)

    cambios: list[str] = []
    cliente_doc, cliente = contenido.cliente, orden.cliente
    cliente_modificado = any(
        paso.accion == _CLIENTE_MODIFICADO and paso.fecha > emitido
        for paso in orden.historial
    )
    if cliente_modificado and (
        (cliente_doc is None) != (cliente is None)
        or (
            cliente is not None
            and any(
                distinto(getattr(cliente_doc, campo), getattr(cliente, campo))
                for campo in _DATOS_CLIENTE_EN_RECEPCION
            )
        )
    ):
        cambios.append("datos del cliente")
    if any(
        modificado(
            lambda equipo, _d, campo=campo: getattr(equipo, campo, None)
        )
        and distinto(
            getattr(contenido.equipo, campo, None),
            getattr(orden.equipo, campo, None),
        )
        for campo in _DATOS_EQUIPO_EN_RECEPCION
    ):
        cambios.append("datos del equipo")
    falla_cambia = modificado(
        lambda equipo, _d: equipo.falla_reportada
    ) and distinto(
        contenido.equipo.falla_reportada, orden.equipo.falla_reportada
    )
    observaciones_cambian = (
        datos is not None
        and modificado(lambda _e, d: d.observaciones if d else None)
        and distinto(
            getattr(contenido, "observaciones", None), datos.observaciones
        )
    )
    if datos is not None and datos.observaciones_unificadas:
        # DEC-UX-03: falla y observaciones son el mismo texto.
        if falla_cambia or observaciones_cambian:
            cambios.append("observaciones del equipo")
    else:
        if falla_cambia:
            cambios.append("falla declarada")
        if observaciones_cambian:
            cambios.append("observaciones del equipo")
    if (
        datos is not None
        and modificado(lambda _e, d: d.estado_fisico if d else None)
        and distinto(
            getattr(contenido, "estado_fisico", None), datos.estado_fisico
        )
    ):
        cambios.append("estado fisico")
    return cambios


def documento_emitido(
    orden: OrdenReparacion,
    documento_id: str,
) -> DocumentoEmitido:
    """Un documento emitido de la Orden, o ``EntidadNoEncontradaError``."""
    for documento in orden.documentos.emitidos:
        if documento.id == documento_id:
            return documento
    raise EntidadNoEncontradaError(
        f"La Orden {orden.id} no tiene el documento {documento_id}."
    )


# DEC-AJ-84: los que se emiten como Orden de Recepcion.
_TIPOS_ORDEN_RECEPCION = (
    TipoDocumento.COMPROBANTE_RECEPCION,
    TipoDocumento.COMPROBANTE_INGRESO,
)


def garantia_en_orden_de_recepcion_desactualizada(
    orden: OrdenReparacion,
) -> bool:
    """D-G5 (DEC-AJ-93 y 94): la ultima Orden de Recepcion emitida muestra
    otra garantia u otro resultado del check-in que los vigentes (se
    corrigio el check-in o se ajusto la garantia despues de emitirla).

    Solo con evidencia: un documento emitido sin la garantia de la Orden
    (anterior, o de una Orden con garantia por trabajo) no se compara. El
    documento emitido no cambia: se sugiere emitir una version nueva."""
    emitidos = [
        d
        for d in orden.documentos.emitidos
        if d.tipo in _TIPOS_ORDEN_RECEPCION
    ]
    if not emitidos or not garantia_orden.es_por_orden(orden):
        return False
    # Hasta la entrega (D-G5): entregada o cerrada, rige el comprobante de
    # entrega y ya no se sugiere reemitir la Orden de Recepcion.
    if orden.entrega is not None or orden.esta_cerrada:
        return False
    contenido = emitidos[-1].contenido
    documento = getattr(contenido, "garantia_orden", None)
    if documento is None:
        return False
    garantia = orden.garantia
    return (
        documento.pendiente != (garantia.dias is None)
        or documento.dias != garantia.dias
        or contenido.resultado_checkin
        != garantia_orden.resultado_vigente(orden)
    )


def mismo_contenido(
    anterior: ContenidoDocumento, nuevo: ContenidoDocumento
) -> bool:
    """El mismo contenido, sin contar la plantilla (VAL-40) ni el formato
    (DEC-AJ-84): un documento emitido antes, sin ellos, no pasa a ser
    distinto por eso. Un reintento no duplica y no aparece una version
    nueva que antes no habia. Tampoco cuenta lo que la Orden de Recepcion
    agrego o cambio (check-in, sena, saldo, garantia por trabajo, leyenda)
    si el anterior se emitio sin ese formato: no lo guardaba."""
    anterior_sin_formato = (
        anterior.tipo in _TIPOS_ORDEN_RECEPCION and anterior.formato is None
    )
    # DEC-AJ-93 y 94: un documento emitido sin la garantia de la Orden ni el
    # resultado del check-in no los guardaba: no pasa a ser distinto por eso.
    anterior_sin_garantia = (
        getattr(anterior, "garantia_orden", None) is None
        and getattr(anterior, "resultado_checkin", None) is None
        and hasattr(nuevo, "garantia_orden")
    )
    return _comparable(
        anterior, anterior_sin_formato, anterior_sin_garantia
    ) == _comparable(nuevo, anterior_sin_formato, anterior_sin_garantia)


def _comparable(
    contenido: ContenidoDocumento,
    sin_agregados: bool,
    sin_garantia_orden: bool = False,
) -> ContenidoDocumento:
    """El contenido sin las marcas de presentacion y, si ``sin_agregados``,
    sin lo que agrego la Orden de Recepcion (DEC-AJ-84)."""
    cambios: dict = {"plantilla": None, "formato": None}
    if sin_garantia_orden:
        cambios.update(garantia_orden=None, resultado_checkin=None)
    if sin_agregados:
        cambios.update(checkin=None, pagado=None, saldo=None)
        if contenido.tipo is TipoDocumento.COMPROBANTE_INGRESO:
            cambios["leyenda"] = None
            cambios["trabajos"] = [
                trabajo.model_copy(update={"garantia_dias": None})
                for trabajo in contenido.trabajos
            ]
    return contenido.model_copy(update=cambios)


def _marcas_de_emision(contenido: ContenidoDocumento) -> dict:
    marcas: dict = {"plantilla": PLANTILLA_INSTITUCIONAL}
    if contenido.tipo in _TIPOS_ORDEN_RECEPCION:
        marcas["formato"] = FORMATO_ORDEN_RECEPCION
    return marcas


def registrar_documento(
    orden: OrdenReparacion,
    *,
    contenido: ContenidoDocumento,
    fecha: datetime,
    usuario_id: str | None,
    motivo: str | None = None,
) -> tuple[OrdenReparacion, DocumentoEmitido, bool]:
    """Agrega un documento emitido; devuelve tambien si se creo.

    Mismo contenido que la ultima version: no se crea nada (un reintento
    no duplica). Contenido distinto con una version ya emitida: exige
    ``motivo`` y crea la version siguiente, que referencia a la anterior.
    Ninguna version se modifica ni se borra.
    """
    tipo = contenido.tipo
    ultimo = ultimo_documento(orden, tipo)
    if ultimo is not None and mismo_contenido(ultimo.contenido, contenido):
        return orden, ultimo, False
    motivo = (motivo or "").strip() or None
    if ultimo is not None and motivo is None:
        raise PrecondicionInvalidaError(
            f"Ya se emitio {ultimo.id} (version {ultimo.version}): una "
            "version nueva exige indicar el motivo."
        )

    version = len(documentos_de_tipo(orden, tipo)) + 1
    documento = DocumentoEmitido(
        id=f"{orden.id}-{SIGLA_DOCUMENTO[tipo]}-{version:02d}",
        tipo=tipo,
        orden_id=orden.id,
        version=version,
        fecha_emision=fecha,
        usuario_id=usuario_id,
        motivo=motivo,
        reemplaza_a=ultimo.id if ultimo else None,
        # VAL-40: lo que se emite desde ahora, con la cabecera institucional.
        # DEC-AJ-84: la recepcion y el ingreso, como Orden de Recepcion.
        contenido=contenido.model_copy(
            deep=True, update=_marcas_de_emision(contenido)
        ),
    )
    nueva_orden = orden.model_copy(deep=True)
    nueva_orden.documentos.emitidos.append(documento)
    nueva_orden.updated_at = fecha
    return nueva_orden, documento, True


def emitir_comprobante_recepcion(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    contenido: ContenidoComprobanteRecepcion | ContenidoComprobanteIngreso,
    fecha: datetime,
    motivo: str | None = None,
) -> tuple[OrdenReparacion, DocumentoEmitido]:
    """Emision a pedido del comprobante de recepcion (Recepcion).

    DEC-AJ-84: con un comprobante de ingreso ya emitido, la Orden de
    Recepcion es ese documento; la version nueva es la suya (``contenido``
    de ingreso, con los trabajos vigentes).

    La primera emision la hace el proceso en PROC-REP-060; antes de ese
    nodo solo hay vista previa. Despues se puede emitir una version nueva
    (por ejemplo, tras corregir los datos del ingreso o confirmar la
    recepcion), con motivo. Un reintento devuelve la version vigente.
    """
    validar_alguno_de(usuario, ROLES_RECEPCION_EQUIPO)
    if not politica_de(orden.origen).requiere_comprobante_recepcion:
        raise PrecondicionInvalidaError(
            f"Una Orden {orden.origen.value} no emite comprobante de "
            "recepcion (BR-REP-016)."
        )
    if not orden.documentos.comprobante_recepcion.generado:
        raise PrecondicionInvalidaError(
            "El comprobante de recepcion se emite al finalizar la definicion "
            "o al enviar la Orden a revision (PROC-REP-060); mientras tanto "
            "solo hay vista previa."
        )
    if (
        isinstance(contenido, ContenidoComprobanteIngreso)
        and not contenido.trabajos
        and not contenido.trabajos_precio_pendiente
    ):
        raise PrecondicionInvalidaError(
            "La Orden de Recepcion no tiene trabajos autorizados ni con el "
            "precio pendiente vigentes: no se emite una version nueva."
        )

    nueva_orden, documento, creado = registrar_documento(
        orden,
        contenido=contenido,
        fecha=fecha,
        usuario_id=usuario.id,
        motivo=motivo,
    )
    if creado:
        observacion = f"{documento.id} (version {documento.version})"
        if documento.motivo:
            observacion += f": {documento.motivo}"
        nueva_orden = registrar_accion_funcional(
            nueva_orden,
            accion_id=ACCION_EMITIR_COMPROBANTE_RECEPCION,
            accion="EMITIR_DOCUMENTO",
            fecha=fecha,
            usuario_id=usuario.id,
            observacion=observacion,
        )
    return nueva_orden, documento


def documentos_previsualizables(
    orden: OrdenReparacion,
) -> list[TipoDocumento]:
    """Documentos que tiene sentido previsualizar ahora.

    El comprobante de recepcion, si el Origen lo emite. El comprobante
    final (de entrega y garantia, DEC-AJ-04), cuando la Orden ya tiene
    resultado (o fue cancelada con el equipo todavia en el local) y
    todavia no se emitio. RT_INTERNO no emite documentos al cliente.
    """
    politica = politica_de(orden.origen)
    tipos: list[TipoDocumento] = []
    # Con el comprobante de ingreso, el de recepcion ya esta incluido.
    if politica.requiere_comprobante_recepcion and not ultimo_documento(
        orden, TipoDocumento.COMPROBANTE_INGRESO
    ):
        tipos.append(TipoDocumento.COMPROBANTE_RECEPCION)
    if not politica.requiere_entrega_cliente or orden.esta_cerrada:
        return tipos
    cancelada_en_custodia = (
        orden.estado_workflow is EstadoWorkflow.CANCELADA
        and estado_custodia(orden) is EstadoCustodia.EN_CUSTODIA
    )
    entrega_emitida = ultimo_documento(
        orden, TipoDocumento.COMPROBANTE_ENTREGA
    )
    if (
        lista_para_cierre(orden) or cancelada_en_custodia
    ) and entrega_emitida is None:
        tipos.append(TipoDocumento.COMPROBANTE_ENTREGA)
    # DEC-AJ-04: la garantia va en el Comprobante de entrega y garantia; el
    # certificado aparte (GARANTIA) queda solo para los ya emitidos.
    return tipos


def contenido_de(
    orden: OrdenReparacion,
    tipo: TipoDocumento,
    contexto: ContextoDocumentos,
) -> ContenidoDocumento:
    """Contenido de un documento con los datos vigentes de la Orden."""
    if tipo is TipoDocumento.COMPROBANTE_RECEPCION:
        return contenido_comprobante_recepcion(orden, contexto)
    if tipo is TipoDocumento.COMPROBANTE_ENTREGA:
        return contenido_comprobante_entrega(orden, contexto)
    if tipo is TipoDocumento.COMPROBANTE_AUTORIZACION:
        return contenido_comprobante_autorizacion(orden, contexto)
    if tipo is TipoDocumento.COMPROBANTE_INGRESO:
        return contenido_comprobante_ingreso(orden, contexto)
    return contenido_garantia(orden, contexto)
