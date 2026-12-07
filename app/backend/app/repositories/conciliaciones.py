"""Contrato de persistencia de la conciliacion de inventario (etapas 2 y 3).

Solo PostgreSQL: la conciliacion no se ofrece en el modo JSON.

Lecturas del plan (``productos_al_corte``, ``exclusiones_vigentes``,
``conciliaciones_previas``, los ingresos de la carga inicial): en la vista
previa van dentro de ``contexto.lectura()`` (un solo instante, solo
lectura); al aplicar, dentro de la transaccion, despues de ``tomar_cerrojo``
y ``bloquear_universo``.

Escrituras (etapa 3), siempre en la transaccion del llamador:

- ``tomar_cerrojo``: la fila unica ``conciliacion_inventario_cerrojo`` en
  exclusiva. La toman la aplicacion, la carga inicial, los cambios de
  exclusiones y la limpieza de documentos; las altas de productos y los
  ingresos de la carga inicial la toman compartida (triggers).
- ``bloquear_universo``: todos los productos, en orden (DI-2).
- ``registrar``: la conciliacion, su snapshot y los vinculos con los
  movimientos, todo inmutable.
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from app.domain.models import MovimientoStock
from app.services.conciliacion_inventario import (
    ConciliacionPrevia,
    ExclusionVigente,
    IngresoInicial,
    LineaPlan,
    ProductoAlCorte,
)

# Referencia de los ingresos de la carga inicial (DEC-AJ-57).
PREFIJO_CARGA_INICIAL = "INV-INICIAL-"


@dataclass(frozen=True)
class NuevaConciliacion:
    """Lo que se persiste al aplicar (o al registrar CONC-0000)."""

    codigo: str
    fuente: str  # PDF_RECUENTO o CARGA_INICIAL
    archivo_nombre: str
    archivo_sha256: str
    objeto_clave: str
    archivo_bytes: int
    archivo_paginas: int
    generado_en: datetime | None
    corte: datetime
    corte_motivo: str | None
    filas_archivo: int
    unidades_archivo: Decimal
    indicadores: dict
    huella_plan: str
    usuario_id: str  # codigo del usuario
    operacion: str  # de la accion auditada
    aplicada_en: datetime
    lineas: list[LineaPlan] = field(default_factory=list)
    # numero de linea -> codigos de los movimientos que la representan
    movimientos: dict[int, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class ResumenConciliacion:
    codigo: str
    fuente: str
    archivo_nombre: str
    archivo_sha256: str
    archivo_bytes: int
    archivo_paginas: int
    generado_en: datetime | None
    corte: datetime
    corte_motivo: str | None
    filas_archivo: int
    unidades_archivo: Decimal
    indicadores: dict
    huella_plan: str
    usuario_id: str
    usuario_nombre: str
    aplicada_en: datetime
    lineas: int
    movimientos: int


@dataclass(frozen=True)
class LineaRegistrada:
    """Una linea del snapshot, tal como quedo al aplicar."""

    numero: int
    estado: str
    presente_en_archivo: bool
    fila_archivo: int | None
    sku_archivo: str | None
    nombre_archivo: str | None
    categoria_archivo: str | None
    producto_id: str | None
    producto_codigo: str | None
    producto_nombre: str | None
    clase: str | None
    categoria: str | None
    subcategoria: str | None
    marca_fabricante: str | None
    activo: bool | None
    control: str | None
    creado_despues_del_corte: bool | None
    contada: Decimal | None
    teorico_al_corte: Decimal | None
    diferencia: Decimal | None
    movimientos_posteriores: Decimal | None
    fisico_antes: Decimal | None
    reservado: Decimal | None
    disponible_antes: Decimal | None
    fisico_despues: Decimal | None
    exclusion_sku: str | None
    exclusion_motivo: str | None
    movimientos: tuple[str, ...]
    # DEC-AJ-74: codigos y motivos de una linea EXCEPCION.
    excepciones: tuple[str, ...] = ()
    motivos: tuple[str, ...] = ()


@dataclass(frozen=True)
class MovimientoRegistrado:
    linea: int
    codigo: str
    tipo: str
    producto_id: str
    cantidad: Decimal
    fisico_anterior: Decimal
    fisico_resultante: Decimal
    reservado: Decimal
    referencia: str | None
    motivo: str | None
    registrado_en: datetime


@dataclass(frozen=True)
class DocumentoRegistrado:
    codigo: str
    archivo_nombre: str
    archivo_sha256: str
    objeto_clave: str


@dataclass(frozen=True)
class Exclusion:
    id: str
    sku: str
    tipo: str
    motivo: str
    activo: bool
    creado_por: str
    creado_en: datetime
    modificado_en: datetime


class ConciliacionesRepository(Protocol):
    # --- Lecturas del plan -------------------------------------------------

    def productos_al_corte(self, corte: datetime) -> list[ProductoAlCorte]:
        """Todo el universo (``rma.insumo``) con su clasificacion, su stock
        y el efecto en el fisico de los movimientos registrados despues de
        ``corte`` que no son de una conciliacion aplicada."""
        ...

    def exclusiones_vigentes(self) -> list[ExclusionVigente]: ...

    def conciliaciones_previas(self) -> list[ConciliacionPrevia]: ...

    def coexistencias(
        self, skus: list[str], productos: list[str]
    ) -> set[tuple[str, str]]:
        """De esos SKU desconocidos y productos, los pares (SKU, producto)
        que ya figuraron como cosas distintas en el recuento de una misma
        conciliacion (DEC-AJ-74)."""
        ...

    def conteos_inventario(self) -> dict[str, int]:
        """Filas de las tablas del inventario y su configuracion (E5-B.1:
        se comparan con el manifiesto del respaldo previo)."""
        ...

    def ingresos_iniciales_sin_conciliacion(self) -> int:
        """Ingresos de la carga inicial (``INV-INICIAL-…``) que todavia no
        estan vinculados a una conciliacion (CONC-0000)."""
        ...

    def ingresos_iniciales(self) -> list[IngresoInicial]:
        """Esos ingresos, con su detalle (para registrar CONC-0000)."""
        ...

    # --- Escritura (etapa 3) -----------------------------------------------

    def tomar_cerrojo(self) -> None: ...

    def esperar_conciliaciones(self) -> None:
        """El cerrojo compartido: espera una conciliacion en curso.
        Lo toman al empezar las transacciones que modifican productos y
        despues dan de alta otros (importacion del catalogo, saldos
        iniciales), para bloquear en el mismo orden que la conciliacion
        (cerrojo y despues productos) y no interbloquearse con ella."""
        ...

    def bloquear_universo(self) -> None: ...

    def siguiente_codigo(self) -> str:
        """``CONC-0001``, ``CONC-0002``... (CONC-0000 es la carga inicial).
        Con el cerrojo tomado: dos conciliaciones no comparten numero."""
        ...

    def insertar_movimientos(self, movimientos: list[MovimientoStock]) -> None:
        """Los ajustes en el libro, en lote, verificando que el trigger
        deje los mismos saldos que calculo el service (DI-1)."""
        ...

    def registrar(self, conciliacion: NuevaConciliacion) -> None: ...

    def saldos_descuadrados(self) -> list[str]:
        """Productos cuyo stock guardado no coincide con el libro
        (``v_conciliacion_inventario``); vacio si todo concilia."""
        ...

    def auditar(
        self,
        *,
        usuario_id: str,
        operacion: str,
        respuesta: dict,
        rechazo: str | None = None,
    ) -> None:
        """Una accion auditada propia (descarga, limpieza, integridad)."""
        ...

    # --- Historial -----------------------------------------------------------

    def listar(self) -> list[ResumenConciliacion]: ...

    def obtener(self, codigo: str) -> ResumenConciliacion | None: ...

    def lineas(self, codigo: str) -> list[LineaRegistrada]: ...

    def movimientos(self, codigo: str) -> list[MovimientoRegistrado]: ...

    def documento(self, codigo: str) -> DocumentoRegistrado | None: ...

    def claves_de_documentos(self) -> set[str]: ...

    def respaldo_de_reinicio_presente(self) -> bool:
        """Si existe el esquema del respaldo del reinicio del UAT."""
        ...

    # --- Exclusiones ---------------------------------------------------------

    def listar_exclusiones(self) -> list[Exclusion]: ...

    def obtener_exclusion(self, exclusion_id: str) -> Exclusion | None: ...

    def productos_con_sku(self, sku: str) -> list[str]:
        """Claves de los productos cuyo codigo es ``sku`` sin distinguir
        mayusculas (una exclusion no puede ser un producto)."""
        ...

    def crear_exclusion(
        self, *, sku: str, motivo: str, usuario_id: str, fecha: datetime
    ) -> str: ...

    def modificar_exclusion(
        self,
        exclusion: Exclusion,
        *,
        motivo: str,
        activo: bool,
        usuario_id: str,
        fecha: datetime,
    ) -> None: ...


__all__ = [
    "PREFIJO_CARGA_INICIAL",
    "ConciliacionesRepository",
    "DocumentoRegistrado",
    "Exclusion",
    "LineaRegistrada",
    "MovimientoRegistrado",
    "NuevaConciliacion",
    "ResumenConciliacion",
]
