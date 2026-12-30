"""Aggregate raiz del MVP: la Orden de Reparacion."""

from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field, computed_field, model_validator

from ..recargos import distribuir
from .checklist import ConfirmacionInformacionFaltante, RegistroChecklist
from .comunicaciones import ComunicacionCliente
from .descuentos import (
    RecalculoAjuste,
    RegistroDescuento,
    importe_de_descuento,
)
from .documentos import DocumentosOrden
from .edicion import (
    CorreccionEntrega,
    EdicionAdministrativa,
    ReclasificacionOrden,
)
from .enums import (
    EstadoControl,
    EstadoPago,
    EstadoReparacionDetail,
    EstadoWorkflow,
    OrigenOrden,
)
from .equipos import CorreccionVinculoEquipo, EntregaEquipo, Equipo
from .fotos import FotoOrden
from .inventario import MovimientoInsumo
from .operativa import SeguimientoRetiro
from .pagos import ResumenPago
from .personas import Cliente
from .recepcion import RecepcionEquipo
from .reparacion import EjecucionReparacion, ReparacionDetail, TomaOrden
from .workflow import HistorialWorkflow


class ExcepcionGarantia(BaseModel):
    """Un Detalle origen vencido admitido en garantia como excepcion.

    VAR-REP-039 (DEC-IT1-01): un usuario autorizado lo admite con motivo
    obligatorio; queda auditado quien, cuando y por que. Es de UN Detalle
    (DEC-IT1-03): el Detalle y su vencimiento estan en la
    ``VigenciaGarantiaOrigen`` que la contiene.
    """

    usuario_id: str
    fecha: datetime
    motivo: str


class ModeloGarantia(str, Enum):
    """DEC-AJ-93 (REQ015): de donde sale el plazo de garantia de la Orden.

    POR_DETALLE: las Ordenes anteriores a REQ015 (y las que crea un backend
    anterior): cada trabajo tiene su plazo (BR-REP-041 original), sin
    cambios. POR_ORDEN: una sola garantia de la Orden (``GarantiaOrden``);
    el plazo de cada trabajo es su copia sincronizada, no una
    configuracion propia. No cambia despues del alta (D-G15).
    """

    POR_DETALLE = "POR_DETALLE"
    POR_ORDEN = "POR_ORDEN"


class AjusteGarantiaOrden(BaseModel):
    """Cambio manual de la garantia de la Orden (D-G7, append-only).

    ``dias_anteriores`` en ``None``: la garantia estaba a definir segun el
    check-in."""

    dias_anteriores: int | None = Field(default=None, ge=0)
    dias_nuevos: int = Field(ge=0)
    motivo: str
    usuario_id: str
    fecha: datetime


class GarantiaOrden(BaseModel):
    """La garantia de una Orden POR_ORDEN (DEC-AJ-93).

    ``dias_ok`` y ``dias_no_ok``: la copia de los parametros generales al
    crear la Orden (D-G1, D-G2, D-G11; un cambio posterior de la
    configuracion no altera una Orden ya creada). ``dias_sugeridos``: los
    del check-in vigente; ``dias``: los definitivos (los sugeridos o el
    ultimo ajuste manual). Sin check-in ni ajuste los dos quedan en
    ``None``: la garantia esta a definir segun el check-in (D-G3, D-G18).
    ``vence_referencia``: en una Garantia RMA, el vencimiento de la
    garantia original (D-G14).
    """

    dias_ok: int = Field(ge=0)
    dias_no_ok: int = Field(ge=0)
    dias_sugeridos: int | None = Field(default=None, ge=0)
    dias: int | None = Field(default=None, ge=0)
    vence_referencia: date | None = None
    ajustes: list[AjusteGarantiaOrden] = Field(default_factory=list)

    @property
    def pendiente(self) -> bool:
        """A definir segun el check-in: sin check-in ni ajuste manual."""
        return self.dias is None


class VigenciaGarantiaOrigen(BaseModel):
    """Resultado de PROC-REP-036 para UN Detalle origen (DC15B).

    ``garantia_dias`` es el plazo definitivo del Detalle origen y ``vence``
    su ultimo dia, contado desde la entrega de la Orden origen
    (BR-REP-041). ``vence`` en ``None``: el Detalle no tenia garantia
    (0 dias) o la Orden origen no registra la fecha de entrega; en ambos
    casos no esta vigente. Un Detalle vencido solo se admite con su
    ``excepcion`` (DEC-IT1-03: la vigencia y la excepcion son por Detalle).
    """

    detalle_id: str
    garantia_dias: int = Field(ge=0)
    vence: date | None = None
    vigente: bool
    excepcion: ExcepcionGarantia | None = None


class OrdenReparacion(BaseModel):
    """Unidad de gestion del proceso de reparacion.

    Contiene sus entidades transaccionales (Detalles, tomas, ejecuciones,
    movimientos, pagos, documentos e historial) y referencia los
    catalogos -TipoReparacion, Insumo, EstacionTrabajo, Usuario- solo por
    ID: nunca los copia.

    La situacion comercial (``subtotal``, ``descuento_aplicado``,
    ``total``, ``saldo``, ``estado_pago``) es siempre derivada: nada que
    deba sincronizarse a mano. Lo unico persistido es el precio snapshot
    de cada Detalle, los pagos y los registros del Ajuste Comercial (de la
    Orden o de un Detalle). Sin impuestos.

    ``cliente`` es ``None`` para RT_INTERNO (BR-REP-016): el equipo es de
    Rosario Tecno, no hay un Cliente externo que lo deje. ``referencia_rt``
    es el contexto minimo que PROC-REP-020 recibe de Gestion RT para ese
    origen; queda ``None`` para los demas.

    Es el aggregate que mas adelante se persistira como un unico JSON.
    """

    id: str

    origen: OrigenOrden
    estado_workflow: EstadoWorkflow
    current_process: str

    cliente: Cliente | None = None
    equipo: Equipo

    referencia_rt: str | None = None
    # VAL-09 (DEC-AJ-20): el Producto de Gestion RT desde el que se creo la
    # Orden (RT_INTERNO, «+ Crear Orden de Reparacion»). Vinculo explicito,
    # fijo desde el alta; nunca se deduce de una coincidencia (DEC-RT-04).
    producto_rt_id: str | None = None

    # HP-REP-003 / BR-REP-019: solo RMA_GARANTIA_REPARACION la completa
    # (ID de la Orden ENTREGADA de la que nace la garantia; nunca el
    # objeto). Default None: un JSON anterior a Slice 3 sigue cargando.
    orden_origen_id: str | None = None

    # BR-REP-019: Detalles de la Orden origen identificados en
    # PROC-REP-035 como procedencia de esta garantia. Existe aparte de
    # ``ReparacionDetail.detalle_origen_id`` (Detalle NUEVO -> Detalle
    # origen) porque una garantia que entra en revision todavia no tiene
    # Detalles propios. Vacio en los demas Origenes (y en JSON previo).
    detalles_origen_ids: list[str] = Field(default_factory=list)

    # DC15B / PROC-REP-036: vigencia de la garantia de cada Detalle origen
    # al crear la garantia RMA, con la excepcion de cada uno que estaba
    # vencido (DEC-IT1-03). Vacia en los demas Origenes y en las garantias
    # anteriores.
    vigencia_garantia_origen: list[VigenciaGarantiaOrigen] = Field(
        default_factory=list
    )

    prioridad: int = Field(default=0, ge=0)

    reparaciones_detail: list[ReparacionDetail] = Field(default_factory=list)

    tomas: list[TomaOrden] = Field(default_factory=list)

    ejecuciones: list[EjecucionReparacion] = Field(default_factory=list)

    movimientos_insumo: list[MovimientoInsumo] = Field(default_factory=list)

    resumen_pago: ResumenPago = Field(default_factory=ResumenPago)

    documentos: DocumentosOrden = Field(default_factory=DocumentosOrden)

    historial: list[HistorialWorkflow] = Field(default_factory=list)

    # Datos del ingreso fisico y confirmacion de custodia. ``None`` solo en
    # una Orden anterior a este registro: no se presume su custodia.
    recepcion: RecepcionEquipo | None = None
    # Ajuste Comercial (descuento o cortesia): todos los registros, del mas
    # antiguo al mas reciente; por destino rige el ultimo no revertido (si
    # no lo quito, DEC-AJ-10). Default vacio: un JSON anterior carga igual.
    descuentos: list[RegistroDescuento] = Field(default_factory=list)
    # DEC-AJ-10 (D-10.4): recalculos de ajustes vigentes por una
    # redefinicion o una cancelacion; solo crecen.
    recalculos_ajuste: list[RecalculoAjuste] = Field(default_factory=list)
    # DEC-MI-14: seguimientos de un retiro demorado.
    seguimientos_retiro: list[SeguimientoRetiro] = Field(default_factory=list)
    # DEC-MI-08: mensajes asistidos al cliente (intento y confirmacion
    # manual); solo crecen.
    comunicaciones: list[ComunicacionCliente] = Field(default_factory=list)
    # DEC-MI-11: correcciones de la vinculacion con el Equipo.
    correcciones_equipo: list[CorreccionVinculoEquipo] = Field(
        default_factory=list
    )
    # DC12: checklists de recepcion (versiones; rige la ultima) y las
    # confirmaciones de continuar con informacion faltante (BR-REP-025).
    checklists_recepcion: list[RegistroChecklist] = Field(default_factory=list)
    confirmaciones_informacion_faltante: list[
        ConfirmacionInformacionFaltante
    ] = Field(default_factory=list)
    # Fotos del equipo (UAT-010): solo sus datos; la imagen esta en el
    # almacenamiento de objetos. Default vacio: un JSON anterior carga.
    fotos: list[FotoOrden] = Field(default_factory=list)

    # PROC-REP-270 tras una cancelacion: devolucion fisica del equipo sin
    # reparar. Default None: un JSON anterior sigue cargando.
    devolucion: EntregaEquipo | None = None

    # PROC-REP-270 de la entrega (Orden ENTREGADA): quien retiro el equipo.
    # ``None`` en una Orden entregada antes de este registro.
    entrega: EntregaEquipo | None = None

    # DEC-AJ-93 (REQ015): POR_DETALLE en una Orden anterior (default: un
    # JSON anterior carga igual y conserva su modelo, D-G15); POR_ORDEN con
    # ``garantia``.
    modelo_garantia: ModeloGarantia = ModeloGarantia.POR_DETALLE
    garantia: GarantiaOrden | None = None

    # REQ023 (DEC-AJ-99): ediciones administrativas de la Orden entregada y
    # correcciones de su entrega, de la mas antigua a la mas reciente. Vacias
    # en las Ordenes que nunca se editaron (un JSON anterior carga igual).
    ediciones_administrativas: list[EdicionAdministrativa] = Field(
        default_factory=list
    )
    correcciones_entrega: list[CorreccionEntrega] = Field(
        default_factory=list
    )
    # REQ024 (P-53, DEC-AJ-100): «Es una garantia». Puramente informativo:
    # no cambia el Origen, los precios, los pagos, las autorizaciones, la
    # garantia, los estados ni la factibilidad. Una Orden de Garantia RMA
    # lo muestra siempre por su Origen (``indicador_garantia``), sin
    # guardarlo: las Ordenes historicas no necesitan una correccion.
    es_garantia: bool = False
    # REQ025 (P-54, DEC-AJ-101): reclasificaciones de Garantia RMA a
    # Cliente Externo, de la mas antigua a la mas reciente (append-only).
    reclasificaciones: list[ReclasificacionOrden] = Field(
        default_factory=list
    )

    created_at: datetime
    updated_at: datetime

    @property
    def indicador_garantia(self) -> bool:
        """REQ024 (DEC-AJ-100): lo que muestran el detalle, los listados y
        los reportes. Una Orden de Garantia RMA siempre es una garantia por
        su Origen; las demas, si se marco «Es una garantia»."""
        return (
            self.es_garantia
            or self.origen is OrigenOrden.RMA_GARANTIA_REPARACION
        )

    @property
    def esta_cerrada(self) -> bool:
        """True si la Orden ya termino su proceso y solo puede consultarse.

        Decision de negocio E1 (MVP v2): una Orden ENTREGADA queda cerrada
        para cualquier modificacion operativa. RT_INTERNO no pasa por
        ENTREGADA -su estado terminal sigue pendiente de definicion-: al
        devolverse a Gestion RT su proceso termina en EVT-REP-999, y
        recibe el mismo trato. Una garantia RMA nace de una Orden cerrada
        sin modificarla: es otra Orden.

        No es un campo: se deriva del estado, asi que no cambia el JSON
        persistido.
        """
        return (
            self.estado_workflow is EstadoWorkflow.ENTREGADA
            or self.current_process == "EVT-REP-999"
        )

    @model_validator(mode="after")
    def _identificar_ajustes(self) -> "OrdenReparacion":
        """D-10.2: cada registro de ajuste tiene un id estable. Los de un
        JSON anterior lo toman de su posicion, que nunca cambia (la lista
        solo crece)."""
        for posicion, registro in enumerate(self.descuentos, 1):
            if registro.id is None:
                registro.id = f"AJ-{posicion:03d}"
        return self

    @model_validator(mode="after")
    def _garantia_del_modelo(self) -> "OrdenReparacion":
        """DEC-AJ-93: solo POR_ORDEN tiene garantia de la Orden."""
        por_orden = self.modelo_garantia is ModeloGarantia.POR_ORDEN
        if por_orden != (self.garantia is not None):
            raise ValueError(
                "La garantia de la Orden existe solo en el modelo POR_ORDEN."
            )
        return self

    def ultimo_registro_de(
        self, detalle_id: str | None
    ) -> RegistroDescuento | None:
        """El ultimo registro NO revertido de ese destino (la Orden con
        ``None`` o un Detalle), aunque quite el ajuste (D-10.2)."""
        return next(
            (
                d
                for d in reversed(self.descuentos)
                if d.detalle_id == detalle_id and not d.revertido
            ),
            None,
        )

    def _ajuste_vigente(
        self, detalle_id: str | None
    ) -> RegistroDescuento | None:
        """El ultimo registro no revertido de ese destino, si no quita el
        ajuste. Un revertido no cuenta: rige el anterior (D-10.2)."""
        ultimo = self.ultimo_registro_de(detalle_id)
        return ultimo if ultimo is not None and ultimo.tipo else None

    def ajuste_vigente_de(
        self, detalle_id: str | None
    ) -> RegistroDescuento | None:
        """El ajuste vigente de un destino: la Orden (``None``) o un
        Detalle."""
        return self._ajuste_vigente(detalle_id)

    def base_de_ajuste(self, detalle_id: str | None) -> Decimal:
        """A que se aplica el ajuste de ese destino: el precio del Detalle
        (0 si esta cancelado) o, para la Orden, lo que queda despues de los
        ajustes de los Detalles."""
        if detalle_id is None:
            return self.subtotal - self.descuento_detalles
        detalle = next(
            (d for d in self.reparaciones_detail if d.id == detalle_id), None
        )
        if (
            detalle is None
            or detalle.estado is EstadoReparacionDetail.CANCELADO
        ):
            return Decimal("0")
        return detalle.precio

    def importe_de_ajuste(self, detalle_id: str | None) -> Decimal:
        """Lo que descuenta hoy el ajuste vigente de ese destino."""
        return importe_de_descuento(
            self.base_de_ajuste(detalle_id), self._ajuste_vigente(detalle_id)
        )

    @property
    def descuento_vigente(self) -> RegistroDescuento | None:
        """El Ajuste Comercial de la Orden en vigor (no el de un Detalle)."""
        return self._ajuste_vigente(None)

    def ajuste_de_detalle(self, detalle_id: str) -> RegistroDescuento | None:
        """El Ajuste Comercial vigente de ese Detalle (DC09, DEC-MI-03)."""
        return self._ajuste_vigente(detalle_id)

    @property
    def descuento_detalles(self) -> Decimal:
        """Lo que descuentan los ajustes de cada Detalle no cancelado, cada
        uno sobre el precio de su Detalle."""
        return sum(
            (
                importe_de_descuento(
                    detalle.precio, self.ajuste_de_detalle(detalle.id)
                )
                for detalle in self.reparaciones_detail
                if detalle.estado is not EstadoReparacionDetail.CANCELADO
            ),
            Decimal("0"),
        )

    @property
    def descuento_orden(self) -> Decimal:
        """Lo que descuenta el ajuste de la Orden, sobre lo que queda
        despues de los ajustes de los Detalles. No se prorratea."""
        return importe_de_descuento(
            self.subtotal - self.descuento_detalles, self.descuento_vigente
        )

    def importes_elegibles(self) -> list[tuple[str, Decimal]]:
        """ABI-45: lo cobrable de cada Detalle no cancelado, en su orden:
        su precio menos su propio Ajuste Comercial. El ajuste de la Orden
        no se prorratea (DEC-MI-03). Sin importe, no es elegible."""
        elegibles = []
        for detalle in self.reparaciones_detail:
            if detalle.estado is EstadoReparacionDetail.CANCELADO:
                continue
            neto = detalle.precio - importe_de_descuento(
                detalle.precio, self.ajuste_de_detalle(detalle.id)
            )
            if neto > 0:
                elegibles.append((detalle.id, neto))
        return elegibles

    @property
    def recargo_neto(self) -> Decimal:
        """Recargo cobrado que no se devolvio: el que se incorpora a los
        importes finales de los Detalles (ABI-45)."""
        return (
            self.resumen_pago.recargo_cobrado
            - self.resumen_pago.recargo_devuelto
        )

    def recargo_por_detalle(self) -> dict[str, Decimal]:
        """ABI-45: el recargo neto repartido entre los Detalles elegibles
        en proporcion a sus importes (centavos exactos, deterministico).
        Es lo que se suma al precio de cada trabajo en el comprobante."""
        return dict(distribuir(self.recargo_neto, self.importes_elegibles()))

    @computed_field
    @property
    def subtotal(self) -> Decimal:
        """Suma de los precios snapshot de los Detalles no cancelados.

        Un Detalle CANCELADO conserva su precio snapshot (historia), pero
        no se cobra (BR-REP-014).
        """
        return sum(
            (
                detalle.precio
                for detalle in self.reparaciones_detail
                if detalle.estado is not EstadoReparacionDetail.CANCELADO
            ),
            Decimal("0"),
        )

    @computed_field
    @property
    def descuento_aplicado(self) -> Decimal:
        """Todos los Ajustes Comerciales vigentes: los de cada Detalle mas
        el de la Orden (sobre el neto de los Detalles)."""
        return self.descuento_detalles + self.descuento_orden

    @computed_field
    @property
    def total(self) -> Decimal:
        """Total cobrable: subtotal de los trabajos menos el descuento."""
        return self.subtotal - self.descuento_aplicado

    @computed_field
    @property
    def puntaje_total(self) -> int:
        """Puntaje de la Orden: suma de sus Detalles aprobados.

        El puntaje se acredita por Detalle en el momento de su
        aprobacion (PROC-REP-245, BR-REP-009), no al cerrar la Orden.
        """
        return sum(
            detalle.puntaje
            for detalle in self.reparaciones_detail
            if detalle.control_estado is EstadoControl.APROBADO
        )

    @computed_field
    @property
    def saldo(self) -> Decimal:
        """Saldo = Total - Pagado valido + Devuelto (BR-REP-038).

        Positivo: el cliente debe. Cero: no hay diferencias. Negativo:
        credito a favor del cliente, pendiente de devolver. Los Pagos
        anulados no cuentan como pagados.
        """
        return (
            self.total - self.resumen_pago.pagado + self.resumen_pago.devuelto
        )

    @property
    def credito_a_favor(self) -> Decimal:
        """Dinero a devolver al cliente: el saldo negativo, o 0."""
        return max(-self.saldo, Decimal("0"))

    @property
    def tiene_precios_pendientes(self) -> bool:
        """P-50 (REQ007.6): algun trabajo vigente con el precio pendiente
        de definicion, en un Origen que se cobra al cliente. ``total`` y
        ``saldo`` suman solo los precios definidos: son parciales."""
        from ..politicas import politica_de

        return politica_de(self.origen).requiere_autorizacion_cliente and any(
            detalle.precio_pendiente
            and detalle.estado is not EstadoReparacionDetail.CANCELADO
            for detalle in self.reparaciones_detail
        )

    @computed_field
    @property
    def estado_pago(self) -> EstadoPago:
        """Estado de cobro derivado del saldo y de lo pagado.

        Una Orden sin Detalles todavia no tiene nada que cobrar, y no es
        lo mismo que una Orden con Detalles cuyo total da 0: la primera
        queda PENDIENTE, la segunda PAGADA. Los Detalles CANCELADO no
        cuentan: una Orden con todos cancelados no figura PAGADA. Con
        credito a favor del cliente es SALDO_A_FAVOR, haya Detalles o no.
        """
        if self.saldo < 0:
            return EstadoPago.SALDO_A_FAVOR
        if all(
            detalle.estado is EstadoReparacionDetail.CANCELADO
            for detalle in self.reparaciones_detail
        ):
            return EstadoPago.PENDIENTE
        # P-50 (REQ007.6): un precio pendiente no es un trabajo gratis; con
        # alguno, la Orden no figura PAGADA aunque el saldo conocido sea 0.
        if self.saldo == 0 and not self.tiene_precios_pendientes:
            return EstadoPago.PAGADO
        if self.resumen_pago.pagado > 0:
            return EstadoPago.PARCIAL
        return EstadoPago.PENDIENTE
