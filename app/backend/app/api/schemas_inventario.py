"""DTOs HTTP del inventario operativo.

Aparte de ``schemas`` para no mezclar la Orden con el stock. Igual que
alli: los ``Decimal`` viajan como string y las cantidades derivadas
(reservado, disponible) se calculan al leer, nunca se persisten.
"""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.application import (
    DetalleInsumo,
    ResultadoMovimientoStock,
    ResultadoRevalidacionMasiva,
)
from app.domain.models import TipoMovimientoInsumo
from app.services import (
    EstadoReposicion,
    EvidenciaFaltante,
    MovimientoHistorial,
    ReservaVigente,
    SituacionInsumo,
)

# --- Entrada -----------------------------------------------------------------


class IngresoStockIn(BaseModel):
    """``POST /api/inventory/{insumo_id}/receipts``: entrada de stock.

    ``operacion_id`` (generado por quien envia) evita aplicar dos veces un
    reintento.
    """

    usuario_id: str = Field(min_length=1)
    cantidad: Decimal = Field(gt=0)
    motivo: str = Field(min_length=1)
    referencia: str | None = None
    operacion_id: str | None = None
    # DEC-MI-10: numero de lote o de serie (obligatorio si el insumo se
    # controla por lote o serie).
    lote: str | None = None


class AjusteStockIn(BaseModel):
    """``POST /api/inventory/{insumo_id}/adjustments``.

    Dos modalidades, excluyentes (422 si llegan las dos o ninguna):

    - ``diferencia`` en unidades: positiva suma, negativa resta. Todo
      ajuste negativo exige ``confirmado: true`` (409
      CONFIRMACION_REQUERIDA, con el impacto en el mensaje).
    - DEC-AJ-73: ``stock_contado`` (la cantidad fisica contada) con
      ``stock_fisico_esperado`` (el fisico que vio el usuario). Exige
      ``confirmado: true`` siempre; si el fisico cambio, 409 STOCK_CAMBIADO
      con los valores actuales en ``error.datos``. Sin ``lote_id``: solo
      productos sin lote ni serie.
    """

    usuario_id: str = Field(min_length=1)
    diferencia: Decimal | None = None
    motivo: str = Field(min_length=1)
    referencia: str | None = None
    operacion_id: str | None = None
    confirmado: bool = False
    # DEC-MI-10: lote ajustado; sin lote, el stock sin lote identificado.
    lote_id: str | None = None
    # Como la base (numeric(12,3)): una escala mayor se redondearia.
    stock_contado: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=3
    )
    stock_fisico_esperado: Decimal | None = Field(
        default=None, max_digits=12, decimal_places=3
    )
    observacion: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _una_modalidad(self) -> "AjusteStockIn":
        if (self.diferencia is None) == (self.stock_contado is None):
            raise ValueError(
                "indicá la diferencia o la cantidad contada (stock_contado):"
                " una de las dos"
            )
        if self.stock_contado is not None:
            if self.stock_fisico_esperado is None:
                raise ValueError(
                    "stock_contado exige stock_fisico_esperado"
                )
            if self.lote_id is not None:
                raise ValueError("stock_contado no admite lote_id")
        elif self.stock_fisico_esperado is not None:
            raise ValueError(
                "stock_fisico_esperado solo acompaña a stock_contado"
            )
        return self


class RevalidacionIn(BaseModel):
    """``POST /api/inventory/revalidate-orders`` (Administracion o
    Coordinacion)."""

    usuario_id: str = Field(min_length=1)


# --- Salida ------------------------------------------------------------------


class ReservaVigenteOut(BaseModel):
    orden_id: str
    detalle_id: str
    movimiento_id: str
    ejecucion_id: str | None = None
    cantidad: Decimal
    fecha: datetime

    @classmethod
    def desde_servicio(cls, reserva: ReservaVigente) -> "ReservaVigenteOut":
        return cls(**reserva.__dict__)


class SituacionInsumoOut(BaseModel):
    """Un insumo con sus tres cantidades.

    ``disponible = stock_fisico - reservado``; puede ser negativo (override
    o faltante): ``faltante`` lo marca, igual que un fisico negativo.
    """

    id: str
    codigo: str
    nombre: str
    unidad: str | None = None
    activo: bool
    stock_fisico: Decimal
    reservado: Decimal
    disponible: Decimal
    faltante: bool
    disponible_negativo: bool
    fisico_negativo: bool
    ordenes_con_reserva: int
    detalles_con_reserva: int
    # DEC-AJ-11: minimo opcional, lo pedido y no recibido y el estado de
    # reposicion (no es un faltante).
    stock_minimo: Decimal | None = None
    en_camino: Decimal = Decimal("0")
    estado_reposicion: EstadoReposicion = EstadoReposicion.SIN_MINIMO
    bajo_minimo: bool = False
    # DEC-AJ-14: clasificacion (codigos CAT y FAB) y modelos compatibles
    # (vacio: universal). Los nombres salen de
    # /api/catalogs/supply-classification.
    categoria_id: str | None = None
    fabricante_id: str | None = None
    variante: str | None = None
    codigo_fabricante: str | None = None
    modelos_compatibles: list[str] = []

    @classmethod
    def desde_servicio(
        cls, situacion: SituacionInsumo
    ) -> "SituacionInsumoOut":
        insumo = situacion.insumo
        return cls(
            id=insumo.id,
            codigo=insumo.codigo,
            nombre=insumo.nombre,
            unidad=insumo.unidad,
            activo=insumo.activo,
            stock_fisico=insumo.stock_fisico,
            reservado=situacion.reservado,
            disponible=situacion.disponible,
            faltante=situacion.faltante,
            disponible_negativo=situacion.disponible < 0,
            fisico_negativo=insumo.stock_fisico < 0,
            ordenes_con_reserva=situacion.ordenes_con_reserva,
            detalles_con_reserva=situacion.detalles_con_reserva,
            stock_minimo=insumo.stock_minimo,
            en_camino=situacion.en_camino,
            estado_reposicion=situacion.estado_reposicion,
            bajo_minimo=situacion.bajo_minimo,
            categoria_id=insumo.categoria_id,
            fabricante_id=insumo.fabricante_id,
            variante=insumo.variante,
            codigo_fabricante=insumo.codigo_fabricante,
            modelos_compatibles=list(insumo.modelos_compatibles),
        )


class MovimientoInventarioOut(BaseModel):
    """Un movimiento tal como se registro.

    ``origen``: ORDEN (trazado a un Detalle) o INVENTARIO (ingreso o
    ajuste). ``usuario_id`` en ``null`` es un paso de sistema (185/210):
    la trazabilidad al tecnico sigue por la Ejecucion.
    """

    id: str
    origen: str
    tipo: TipoMovimientoInsumo
    insumo_id: str
    cantidad: Decimal
    fecha: datetime
    usuario_id: str | None = None
    orden_id: str | None = None
    detalle_id: str | None = None
    ejecucion_id: str | None = None
    movimiento_origen_id: str | None = None
    observacion: str | None = None
    referencia: str | None = None
    stock_anterior: Decimal | None = None
    stock_resultante: Decimal | None = None
    disponible_resultante: Decimal | None = None
    # DEC-MI-10: lote o unidad serializada; sin lote, el stock sin lote
    # identificado.
    lote_id: str | None = None
    # DEC-AJ-73: observaciones del usuario en un ingreso o ajuste manual.
    observaciones: str | None = None

    @classmethod
    def desde_servicio(
        cls, movimiento: MovimientoHistorial
    ) -> "MovimientoInventarioOut":
        return cls(**movimiento.__dict__)


class EvidenciaFaltanteOut(BaseModel):
    fecha: datetime
    origen: str
    descripcion: str
    orden_id: str | None = None
    movimiento_id: str | None = None

    @classmethod
    def desde_servicio(
        cls, evidencia: EvidenciaFaltante
    ) -> "EvidenciaFaltanteOut":
        return cls(**evidencia.__dict__)


class DetalleInsumoOut(BaseModel):
    """``GET /api/inventory/{insumo_id}``."""

    insumo: SituacionInsumoOut
    reservas: list[ReservaVigenteOut]
    movimientos: list[MovimientoInventarioOut]
    faltantes: list[EvidenciaFaltanteOut]

    @classmethod
    def desde_aplicacion(cls, detalle: DetalleInsumo) -> "DetalleInsumoOut":
        return cls(
            insumo=SituacionInsumoOut.desde_servicio(detalle.situacion),
            reservas=[
                ReservaVigenteOut.desde_servicio(reserva)
                for reserva in detalle.situacion.reservas
            ],
            movimientos=[
                MovimientoInventarioOut.desde_servicio(movimiento)
                for movimiento in detalle.movimientos
            ],
            faltantes=[
                EvidenciaFaltanteOut.desde_servicio(evidencia)
                for evidencia in detalle.faltantes
            ],
        )


class MovimientoStockOut(BaseModel):
    """Resultado de un ingreso o ajuste: el movimiento y el insumo."""

    movimiento: MovimientoInventarioOut
    insumo: SituacionInsumoOut

    @classmethod
    def desde_aplicacion(
        cls, resultado: ResultadoMovimientoStock
    ) -> "MovimientoStockOut":
        movimiento = resultado.movimiento
        return cls(
            movimiento=MovimientoInventarioOut(
                id=movimiento.id,
                origen="INVENTARIO",
                tipo=movimiento.tipo,
                insumo_id=movimiento.insumo_id,
                cantidad=movimiento.cantidad,
                fecha=movimiento.fecha,
                usuario_id=movimiento.usuario_id,
                observacion=movimiento.motivo,
                referencia=movimiento.referencia,
                stock_anterior=movimiento.stock_anterior,
                stock_resultante=movimiento.stock_resultante,
                disponible_resultante=movimiento.disponible_resultante,
                lote_id=movimiento.lote_id,
                observaciones=movimiento.observacion,
            ),
            insumo=SituacionInsumoOut.desde_servicio(resultado.situacion),
        )


class RevalidacionOrdenOut(BaseModel):
    orden_id: str
    resultado: str
    detalle: str
    current_process: str | None = None
    estado_workflow: str | None = None
    detalles_revalidados: list[str] = []


class RevalidacionOut(BaseModel):
    """Resumen de la revalidacion masiva, con una fila por Orden."""

    usuario_id: str
    fecha: datetime
    evaluadas: int
    trabajables: int
    siguen_esperando: int
    otra_intervencion: int
    sin_cambios: int
    errores: int
    ordenes: list[RevalidacionOrdenOut]

    @classmethod
    def desde_aplicacion(
        cls, resultado: ResultadoRevalidacionMasiva
    ) -> "RevalidacionOut":
        return cls(
            usuario_id=resultado.usuario_id,
            fecha=resultado.fecha,
            evaluadas=resultado.evaluadas,
            trabajables=resultado.trabajables,
            siguen_esperando=resultado.siguen_esperando,
            otra_intervencion=resultado.otra_intervencion,
            sin_cambios=resultado.sin_cambios,
            errores=resultado.errores,
            ordenes=[
                RevalidacionOrdenOut(**orden.__dict__)
                for orden in resultado.ordenes
            ],
        )
