"""Documentos de la Orden: marcas del proceso y documentos emitidos.

Dos cosas distintas:

- ``Documento`` (``generado``/``fecha_generacion``) es la MARCA de que el
  proceso paso por el nodo que emite el documento (PROC-REP-060/280). Es
  lo unico que guardaban las Ordenes anteriores.
- ``DocumentoEmitido`` es el documento entregado al cliente: un snapshot
  de los datos con que se emitio, para poder reproducirlo tal cual aunque
  la Orden o los catalogos cambien despues. Nunca se modifica; una
  correccion es una version nueva que referencia a la anterior.

No se guarda ningun PDF ni binario: el snapshot alcanza para reproducir la
version imprimible (y el PDF del comprobante de autorizacion, que se arma
del snapshot cada vez que se descarga).
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from .catalogos import DatosEmpresa
from .enums import (
    CanalComunicacion,
    ClaseAjuste,
    EstadoCustodia,
    EstadoWorkflow,
    OrigenCancelacion,
    OrigenOrden,
    TipoDocumento,
    TipoEntrega,
    TipoPago,
)
from .equipos import Equipo
from .personas import Cliente
from .recepcion import ResultadoCheckin
from .textos_legales import TextoLegal


class Documento(BaseModel):
    """Marca de emision de un documento del proceso (PROC-REP-060/280)."""

    generado: bool = False
    fecha_generacion: datetime | None = None


# --- Contenido (snapshot) ------------------------------------------------


class UsuarioEnDocumento(BaseModel):
    """Usuario tal como figuraba al emitir el documento."""

    id: str
    nombre: str


class AjusteEnDocumento(BaseModel):
    """Un Ajuste Comercial tal como figura en el comprobante (DEC-AJ-10,
    D-10.5): la clase («Descuento» o «Cortesia»), como se expreso y cuanto
    descuenta. Usuario, fecha y motivo quedan en el registro interno."""

    clase: ClaseAjuste
    descripcion: str
    importe: Decimal


class TrabajoEnDocumento(BaseModel):
    """Un Detalle de reparacion tal como figura en el documento.

    ``precio`` es ``None`` cuando la Orden no se cobra (RT_INTERNO o
    garantia RMA): el documento no muestra cobros inexistentes.

    DEC-AJ-10 (D-10.5): ``precio`` es el precio original del trabajo;
    ``ajuste``, su Ajuste Comercial vigente (si descuenta algo), y
    ``precio_final``, el precio menos ese ajuste. Vacios en los documentos
    anteriores y sin cobro.
    """

    detalle_id: str
    tipo_reparacion_id: str
    nombre: str
    precio: Decimal | None = None
    detalle_origen_id: str | None = None
    ajuste: AjusteEnDocumento | None = None
    precio_final: Decimal | None = None


class TrabajoRealizadoEnDocumento(TrabajoEnDocumento):
    """Un trabajo realizado en el comprobante final, con su garantia.

    ``garantia_dias`` es el plazo definitivo del Detalle (el del check-in
    o el ajustado); ``garantia_vence``, la entrega mas ese plazo (``None``
    sin entrega todavia o con 0 dias). Ambos ``None`` en un comprobante
    anterior.
    """

    garantia_dias: int | None = Field(default=None, ge=0)
    garantia_vence: date | None = None
    # DEC-UX-13: parte del recargo cobrado incorporada a este trabajo. Lo
    # que se presenta es ``precio + recargo``; 0 en los documentos previos.
    recargo: Decimal = Decimal("0")


class TrabajoCanceladoEnDocumento(TrabajoEnDocumento):
    """Un Detalle cancelado: figura como no realizado y no cobrado."""

    motivo: str | None = None
    origen_cancelacion: OrigenCancelacion | None = None


class DescuentoEnDocumento(BaseModel):
    """El descuento comercial tal como figura en el documento.

    ``descripcion`` es como se expreso ("10 %" o un importe fijo) e
    ``importe`` lo que efectivamente descuenta sobre el subtotal del
    documento.
    """

    descripcion: str
    motivo: str
    importe: Decimal


class PagoEnDocumento(BaseModel):
    """Un Pago vigente (los anulados no figuran)."""

    id: str
    fecha: datetime
    tipo_pago: TipoPago
    medio: str
    monto: Decimal
    referencia: str | None = None
    # DEC-UX-13: recargo de ese pago; se presenta ``monto + recargo``.
    recargo: Decimal = Decimal("0")


class DevolucionDineroEnDocumento(BaseModel):
    """Dinero devuelto al cliente."""

    id: str
    pago_id: str
    fecha: datetime
    medio: str
    monto: Decimal
    motivo: str
    # DEC-UX-14: recargo reintegrado; se presenta ``monto + recargo``.
    recargo: Decimal = Decimal("0")


class CoberturaGarantia(BaseModel):
    """Garantia de UN trabajo realizado, con el plazo de su Detalle.

    ``vence`` es la fecha de inicio (entrega efectiva) mas
    ``garantia_dias``; ``None`` si el Detalle no tiene plazo (0 dias) o si
    todavia no hubo entrega (vista previa).
    """

    detalle_id: str
    tipo_reparacion_id: str
    nombre: str
    garantia_dias: int = Field(ge=0)
    vence: date | None = None
    detalle_origen_id: str | None = None
    observaciones: str | None = None


# VAL-40 (DEC-AJ-50): la plantilla con que se dibujan los documentos que se
# emiten desde ahora (cabecera institucional). Va en el contenido copiado del
# documento: uno emitido antes no la tiene (``None``) y se sigue dibujando
# con la cabecera anterior, asi que los documentos historicos no cambian.
PLANTILLA_INSTITUCIONAL = "institucional-1"

# REQ004 (DEC-AJ-84): los comprobantes de recepcion y de ingreso emitidos
# desde ahora se presentan como «Orden de Recepcion» (check-in, garantia por
# trabajo, sena, saldo y firmas). Como la plantilla, solo marca como se
# dibuja: un documento anterior (``None``) se sigue viendo igual.
FORMATO_ORDEN_RECEPCION = "orden-recepcion-1"


class _ContenidoBase(BaseModel):
    """Datos comunes a todos los documentos."""

    empresa: DatosEmpresa
    orden_id: str
    origen: OrigenOrden
    fecha_ingreso: datetime
    cliente: Cliente | None = None
    referencia_rt: str | None = None
    equipo: Equipo
    # Garantia RMA (BR-REP-019): Orden original y Detalles reclamados.
    orden_origen_id: str | None = None
    detalles_reclamados: list[TrabajoEnDocumento] = Field(default_factory=list)
    # VAL-40: la plantilla con que se emitio (``None``: la anterior). La
    # pone la emision; no cuenta para saber si el contenido cambio.
    plantilla: str | None = None
    # DEC-AJ-84: «Orden de Recepcion» (``None``: el formato anterior). Como
    # la plantilla, no cuenta para saber si el contenido cambio.
    formato: str | None = None


class GarantiaOrdenEnDocumento(BaseModel):
    """DEC-AJ-93: la garantia de la Orden en un documento.

    ``pendiente``: a definir segun el check-in (D-G18), sin ``dias``.
    ``vence``: solo en la entrega (la entrega mas los dias).
    ``vence_referencia``: en una Garantia RMA, el vencimiento de la garantia
    original (D-G14). ``rma``: es una Garantia RMA (sin check-in): sin
    referencia no se muestra «a definir segun check-in».
    """

    pendiente: bool
    dias: int | None = Field(default=None, ge=0)
    vence: date | None = None
    vence_referencia: date | None = None
    rma: bool = False


class ContenidoComprobanteRecepcion(_ContenidoBase):
    """Comprobante de recepcion (PROC-REP-060, FEAT-REP-001).

    Acredita que se recibio el equipo y en que condiciones. NO lista
    reparaciones ni precios: no implica que el cliente autorizo ningun
    trabajo. ``recepcion_fisica`` es el estado de custodia al emitirlo.
    """

    tipo: Literal[TipoDocumento.COMPROBANTE_RECEPCION] = (
        TipoDocumento.COMPROBANTE_RECEPCION
    )
    estado_fisico: str | None = None
    accesorios: list[str] = Field(default_factory=list)
    observaciones: str | None = None
    # DEC-UX-03: ``observaciones`` es el texto unico del equipo.
    observaciones_unificadas: bool = False
    notas: list[str] = Field(default_factory=list)
    # DEC-AJ-05, DEC-AJ-07 y DEC-AJ-06: vacios en los emitidos antes.
    trabajo_solicitado: str | None = None
    funcionalidades_verificadas: bool | None = None
    observaciones_verificacion: str | None = None
    imei_no_disponible: bool = False
    registrado_por: UsuarioEnDocumento | None = None
    registrado_en: datetime | None = None
    recepcion_fisica: EstadoCustodia
    confirmada_por: UsuarioEnDocumento | None = None
    confirmada_en: datetime | None = None
    leyenda: str
    # DEC-AJ-84 (Orden de Recepcion): el check-in registrado en el ingreso
    # (``None`` sin registrar) y lo cobrado como sena. Vacios en los
    # emitidos antes.
    checkin: bool | None = None
    pagado: Decimal | None = None
    saldo: Decimal | None = None
    # DEC-AJ-93 y 94: la garantia de la Orden (POR_ORDEN) y el resultado
    # del check-in con su causa. Vacios en los emitidos antes y en una
    # Orden con garantia por trabajo: se presentan como siempre.
    garantia_orden: GarantiaOrdenEnDocumento | None = None
    resultado_checkin: ResultadoCheckin | None = None


class ContenidoComprobanteEntrega(_ContenidoBase):
    """Comprobante final: entrega o devolucion del equipo.

    ``tipo_entrega`` distingue una reparacion terminada de una devolucion
    sin reparacion. Los importes solo figuran si la Orden es cobrable.
    Sin entrega registrada (vista previa) los datos de la entrega quedan
    vacios. ``checkin``: si se pudieron verificar las funciones basicas
    antes de entregar (``None`` sin el dato); cada trabajo realizado
    lleva su garantia definitiva.
    """

    tipo: Literal[TipoDocumento.COMPROBANTE_ENTREGA] = (
        TipoDocumento.COMPROBANTE_ENTREGA
    )
    estado_final: EstadoWorkflow
    tipo_entrega: TipoEntrega
    # DEC-AJ-04: "Comprobante de entrega y garantia", un solo documento con
    # la garantia de cada trabajo, sus condiciones y los terminos y
    # condiciones (no se emite el certificado aparte). False en los
    # comprobantes emitidos antes, que conservan su presentacion.
    entrega_y_garantia: bool = False
    condiciones_garantia: str | None = None
    # DEC-AJ-09: copia de la version de los terminos y condiciones vigente
    # al emitirlo, la que se imprime siempre con este comprobante. ``None``
    # en los emitidos antes (se imprimen con el texto anterior) y en una
    # devolucion sin reparacion, que no lleva terminos.
    terminos: TextoLegal | None = None
    resultado: str
    fecha_entrega: datetime | None = None
    entregado_por: UsuarioEnDocumento | None = None
    recibido_por: str | None = None
    identificacion_receptor: str | None = None
    # DEC-AJ-09: si retiro otra persona y su telefono (``None``: anterior).
    retira_otra_persona: bool | None = None
    telefono_receptor: str | None = None
    observaciones_entrega: str | None = None
    checkin: bool | None = None
    trabajos_realizados: list[TrabajoRealizadoEnDocumento] = Field(
        default_factory=list
    )
    trabajos_cancelados: list[TrabajoCanceladoEnDocumento] = Field(
        default_factory=list
    )
    cobrable: bool
    # Con descuento: el subtotal de lo realizado y el descuento aplicado.
    subtotal: Decimal | None = None
    descuento: DescuentoEnDocumento | None = None
    # DEC-AJ-10 (D-10.5): el ajuste de la Orden, en una linea aparte del de
    # cada trabajo. ``ajustes_por_trabajo`` marca los emitidos desde
    # DEC-AJ-10, que presentan el ajuste por trabajo; False en los
    # anteriores, que conservan la linea unica de ``descuento``.
    ajuste_orden: AjusteEnDocumento | None = None
    ajustes_por_trabajo: bool = False
    total: Decimal | None = None
    pagado: Decimal | None = None
    devuelto: Decimal | None = None
    saldo: Decimal | None = None
    # DEC-UX-13/14: recargos de la Orden (copias). Los importes base de
    # arriba no los incluyen; el comprobante los presenta incorporados:
    # subtotal y total + ``recargo_incorporado``, pagado + ``recargo_cobrado``
    # y devuelto + ``recargo_devuelto``. El saldo no cambia.
    recargo_incorporado: Decimal = Decimal("0")
    recargo_cobrado: Decimal = Decimal("0")
    recargo_devuelto: Decimal = Decimal("0")
    pagos: list[PagoEnDocumento] = Field(default_factory=list)
    devoluciones_dinero: list[DevolucionDineroEnDocumento] = Field(
        default_factory=list
    )
    # DEC-AJ-93 y 94: la garantia de la Orden (POR_ORDEN) y el resultado
    # del check-in con su causa. Vacios en los emitidos antes y en una
    # Orden con garantia por trabajo: se presentan como siempre.
    garantia_orden: GarantiaOrdenEnDocumento | None = None
    resultado_checkin: ResultadoCheckin | None = None


class ContenidoGarantia(_ContenidoBase):
    """Garantia de los trabajos realizados (PROC-REP-280).

    DEC-AJ-04: ya no se emite para las entregas nuevas (la garantia va en
    el Comprobante de entrega y garantia); se conserva para leer los
    certificados ya emitidos, que son inmutables.

    Cada trabajo con su propio plazo: no hay una duracion general. La
    vigencia empieza con la entrega efectiva del equipo (``fecha_inicio``).
    """

    tipo: Literal[TipoDocumento.GARANTIA] = TipoDocumento.GARANTIA
    fecha_inicio: datetime | None = None
    coberturas: list[CoberturaGarantia] = Field(default_factory=list)
    condiciones: str | None = None
    observaciones_entrega: str | None = None


class TrabajoAutorizadoEnDocumento(TrabajoEnDocumento):
    """Un Detalle autorizado, con la decision vigente que lo autorizo.

    ``version_definicion`` es la definicion del Detalle que el cliente
    autorizo: una redefinicion posterior abre otra version y pide otra
    decision (BR-REP-029). Fecha, canal y quien la registro son los de esa
    decision. VAL-15: un trabajo que agrego Recepcion queda autorizado sin
    canal (``canal`` ``None``, ``agregado_por_recepcion``). DEC-AJ-98: un
    trabajo que no agrego Recepcion y quedo autorizado al definirse con
    precio, tambien sin canal (``autorizacion_automatica``). Los documentos
    anteriores no tienen el campo y se leen igual.
    """

    precio: Decimal
    version_definicion: int = Field(ge=1)
    autorizado_en: datetime
    canal: CanalComunicacion | None = None
    agregado_por_recepcion: bool = False
    autorizacion_automatica: bool = False
    registrado_por: UsuarioEnDocumento | None = None
    # DEC-AJ-84: la garantia del trabajo en la Orden de Recepcion (dias).
    # ``None`` en los documentos anteriores.
    garantia_dias: int | None = None


class TrabajoPrecioPendienteEnDocumento(BaseModel):
    """P-50 (REQ007.6): un trabajo de la Orden de Recepcion con el precio
    pendiente de definicion. No tiene precio (no es $0) ni esta autorizado:
    figura para que el cliente sepa que se va a hacer y que su precio se
    informa despues. ``garantia_dias``, como en un trabajo autorizado, solo
    en una Orden con garantia por trabajo."""

    detalle_id: str
    tipo_reparacion_id: str
    nombre: str
    version_definicion: int = Field(ge=1)
    garantia_dias: int | None = None


class ContenidoComprobanteAutorizacion(_ContenidoBase):
    """Comprobante de autorizacion: lo que el cliente autorizo y su precio.

    Lo emite Recepcion a pedido, no un nodo del proceso. Lista solo los
    Detalles con una decision AUTORIZADO vigente que no fueron cancelados:
    los pendientes, rechazados, desistidos y cancelados no figuran.
    ``total_autorizado`` es la suma de sus precios. No es un comprobante de
    pago ni lleva firma (``leyenda``).
    """

    tipo: Literal[TipoDocumento.COMPROBANTE_AUTORIZACION] = (
        TipoDocumento.COMPROBANTE_AUTORIZACION
    )
    trabajos: list[TrabajoAutorizadoEnDocumento] = Field(default_factory=list)
    # Con descuento: subtotal de lo autorizado y el descuento sobre el.
    # ``None`` sin descuento (y en las versiones anteriores).
    subtotal_autorizado: Decimal | None = None
    descuento: DescuentoEnDocumento | None = None
    # DEC-AJ-10 (D-10.5): el ajuste de la Orden, en una linea aparte del de
    # cada trabajo. ``ajustes_por_trabajo`` marca los emitidos desde
    # DEC-AJ-10, que presentan el ajuste por trabajo; False en los
    # anteriores, que conservan la linea unica de ``descuento``.
    ajuste_orden: AjusteEnDocumento | None = None
    ajustes_por_trabajo: bool = False
    total_autorizado: Decimal
    leyenda: str
    # DEC-UX-03: el ingreso se registro con el texto unico; la falla
    # declarada se rotula «Observaciones del equipo». False en los
    # documentos anteriores (conservan «Falla declarada»).
    observaciones_unificadas: bool = False


class ContenidoComprobanteIngreso(_ContenidoBase):
    """Comprobante de ingreso y autorizacion (ingreso inicial, MVP v2).

    Un solo documento para el cliente al ingresar el equipo: acredita la
    recepcion fisica (estado, accesorios, observaciones del equipo) y la
    autorizacion de los trabajos incluidos, con su precio, el descuento y
    el total. Las notas internas nunca figuran. No es un comprobante de
    pago ni lleva firma. ``checkin`` solo en un comprobante anterior a
    UAT-009 (hoy el check-in se registra antes de la entrega).
    """

    tipo: Literal[TipoDocumento.COMPROBANTE_INGRESO] = (
        TipoDocumento.COMPROBANTE_INGRESO
    )
    estado_fisico: str | None = None
    accesorios: list[str] = Field(default_factory=list)
    observaciones: str | None = None
    # DEC-UX-03: ``observaciones`` es el texto unico del equipo.
    observaciones_unificadas: bool = False
    notas: list[str] = Field(default_factory=list)
    checkin: bool | None = None
    # DEC-AJ-05, DEC-AJ-07 y DEC-AJ-06: vacios en los emitidos antes. La
    # verificacion del ingreso es informativa: no es ``checkin``.
    trabajo_solicitado: str | None = None
    funcionalidades_verificadas: bool | None = None
    observaciones_verificacion: str | None = None
    imei_no_disponible: bool = False
    registrado_por: UsuarioEnDocumento | None = None
    recepcion_fisica: EstadoCustodia
    confirmada_por: UsuarioEnDocumento | None = None
    confirmada_en: datetime | None = None
    trabajos: list[TrabajoAutorizadoEnDocumento] = Field(default_factory=list)
    subtotal: Decimal
    descuento: DescuentoEnDocumento | None = None
    # DEC-AJ-10 (D-10.5): el ajuste de la Orden, en una linea aparte del de
    # cada trabajo. ``ajustes_por_trabajo`` marca los emitidos desde
    # DEC-AJ-10, que presentan el ajuste por trabajo; False en los
    # anteriores, que conservan la linea unica de ``descuento``.
    ajuste_orden: AjusteEnDocumento | None = None
    ajustes_por_trabajo: bool = False
    total: Decimal
    leyenda: str
    # DEC-AJ-84 (Orden de Recepcion): lo cobrado como sena y el saldo.
    # Vacios en los emitidos antes.
    pagado: Decimal | None = None
    saldo: Decimal | None = None
    # DEC-AJ-93 y 94: la garantia de la Orden (POR_ORDEN) y el resultado
    # del check-in con su causa. Vacios en los emitidos antes y en una
    # Orden con garantia por trabajo: se presentan como siempre.
    garantia_orden: GarantiaOrdenEnDocumento | None = None
    resultado_checkin: ResultadoCheckin | None = None
    # P-50 (REQ007.6): los trabajos con el precio pendiente de definicion.
    # ``subtotal``, ``total`` y ``saldo`` suman solo los precios definidos:
    # con pendientes son parciales (o, sin ningun precio definido, no hay
    # total). Vacio en los emitidos antes y sin pendientes.
    trabajos_precio_pendiente: list[TrabajoPrecioPendienteEnDocumento] = (
        Field(default_factory=list)
    )


ContenidoDocumento = Annotated[
    ContenidoComprobanteRecepcion
    | ContenidoComprobanteEntrega
    | ContenidoGarantia
    | ContenidoComprobanteAutorizacion
    | ContenidoComprobanteIngreso,
    Field(discriminator="tipo"),
]


class DocumentoEmitido(BaseModel):
    """Documento entregado al cliente, inmutable.

    ``version`` cuenta las emisiones del mismo tipo; una version nueva
    exige ``motivo`` y apunta a la que reemplaza (``reemplaza_a``). La
    anterior se conserva. ``usuario_id`` es quien ejecuto la accion que lo
    emitio.
    """

    id: str
    tipo: TipoDocumento
    orden_id: str
    version: int = Field(ge=1)
    fecha_emision: datetime
    usuario_id: str | None = None
    motivo: str | None = None
    reemplaza_a: str | None = None
    contenido: ContenidoDocumento


class DocumentosOrden(BaseModel):
    """Marcas del proceso y documentos emitidos de la Orden.

    ``emitidos`` tiene default vacio: una Orden anterior conserva sus
    marcas pero no tiene copia de lo que se le entrego al cliente, y no se
    inventa.
    """

    comprobante_recepcion: Documento = Field(default_factory=Documento)
    comprobante_final: Documento = Field(default_factory=Documento)
    garantia_reparacion: Documento = Field(default_factory=Documento)
    emitidos: list[DocumentoEmitido] = Field(default_factory=list)
