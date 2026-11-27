"""Equivalencias entre productos comerciales de origen y el catalogo
maestro de modelos tecnicos (DEC-AJ-36).

Un producto comercial (un ``tp_id`` de Ventas: modelo, capacidad y color)
se vincula a un modelo tecnico (``MOD-…``); no se copia al catalogo. Varios
productos pueden apuntar al mismo modelo. Cada fila es una version: una
correccion agrega otra que reemplaza a la anterior (``reemplaza_a``), y
solo una es vigente por producto y fuente.
"""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field, model_validator


class FuenteEquivalencia(str, Enum):
    # El TipoProducto de Ventas de Gestion RT (tp_id): lo usan la copia del
    # catalogo de Ventas y los Productos RT (producto_tp).
    VENTAS_TIPO_PRODUCTO = "VENTAS_TIPO_PRODUCTO"


class EstadoEquivalencia(str, Enum):
    # Vinculado a un modelo tecnico: es el que se usa.
    APROBADA = "APROBADA"
    # Sin un modelo tecnico seguro: no existe, esta inactivo o falta dato.
    PENDIENTE = "PENDIENTE"
    # Varias interpretaciones posibles: no se elige una sola.
    AMBIGUA = "AMBIGUA"
    # Administracion decidio que no corresponde un modelo (un accesorio).
    DESCARTADA = "DESCARTADA"


class MetodoResolucion(str, Enum):
    AUTOMATICO = "AUTOMATICO"
    MANUAL = "MANUAL"


class EquivalenciaModelo(BaseModel):
    """Una version de la equivalencia de un producto de origen."""

    id: str = Field(min_length=1)
    fuente: FuenteEquivalencia = FuenteEquivalencia.VENTAS_TIPO_PRODUCTO
    clave_origen: str = Field(min_length=1)
    denominacion_original: str = Field(min_length=1)
    marca_origen: str | None = None
    modelo_origen: str | None = None
    variante_origen: str | None = None
    # Los atributos de origen que identifican el modelo (tp_number,
    # tp_promaxness, tp_categoria), tal cual. Nunca capacidad ni color.
    valores_origen: dict[str, str] = Field(default_factory=dict)
    modelo_equipo_id: str | None = None
    estado: EstadoEquivalencia
    metodo: MetodoResolucion
    motivo: str | None = None
    candidatos: tuple[str, ...] = ()
    vigente: bool = True
    reemplaza_a: str | None = None
    usuario_id: str = Field(min_length=1)
    registrada_en: datetime

    @model_validator(mode="after")
    def _modelo_si_aprobada(self) -> "EquivalenciaModelo":
        if (self.estado is EstadoEquivalencia.APROBADA) != (
            self.modelo_equipo_id is not None
        ):
            raise ValueError(
                "Solo una equivalencia aprobada tiene modelo técnico."
            )
        return self


class OrigenProducto(BaseModel):
    """Un producto comercial de origen, tal como lo tienen las copias."""

    fuente: FuenteEquivalencia = FuenteEquivalencia.VENTAS_TIPO_PRODUCTO
    clave_origen: str
    denominacion_original: str
    marca: str | None = None
    modelo: str | None = None
    variante: str | None = None
    categoria: str | None = None
    valores_origen: dict[str, str] = Field(default_factory=dict)
    # De que copia salio: CATALOGO_VENTAS o PRODUCTOS_RT.
    copia: str
