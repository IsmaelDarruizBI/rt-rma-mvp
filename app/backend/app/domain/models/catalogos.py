"""Catalogos y configuracion referenciados por ID desde la Orden.

Ninguna de estas entidades se embebe en OrdenReparacion: las entidades
transaccionales las referencian por ID para que un cambio de catalogo no
reescriba historia ya registrada.
"""

from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field, model_validator

from .enums import PoliticaGarantiaRma
from .lotes import ControlInsumo

# Reparacion no tipificada: un tipo del sistema, no una fila del catalogo.
# El Detalle lleva su descripcion y su precio manual; asi se distingue en
# reportes de un tipo parametrizado sin crear un tipo por cada caso.
TIPO_REPARACION_OTROS = "TR-OTROS"
NOMBRE_TIPO_REPARACION_OTROS = "Otros — Reparación no tipificada"


class TipoReparacion(BaseModel):
    """Tipo de reparacion ofrecido, con sus valores vigentes de catalogo.

    ``precio``, ``puntaje`` y ``garantia_dias`` son los valores ACTUALES.
    Al asignarse a un ReparacionDetail se copian alli como snapshot.
    """

    id: str
    nombre: str
    precio: Decimal = Field(ge=0)
    puntaje: int = Field(ge=0)
    garantia_dias: int = Field(ge=0)
    activo: bool = True
    # DEC-MI-01: plazos segun el check-in de entrega (90 y 30 al inicio) y
    # la politica para los trabajos hechos dentro de una garantia RMA (sin
    # definir: ABI-38). ``garantia_dias`` sigue siendo el plazo cuando no
    # hay check-in exigible (ABI-39).
    garantia_con_checkin: int = Field(default=90, ge=0)
    garantia_sin_checkin: int = Field(default=30, ge=0)
    politica_garantia_rma: PoliticaGarantiaRma | None = None
    # DEC-AJ-12 (D-12.1): con ``precio_por_modelo`` el precio sale de
    # ``precios_modelo`` (codigo del modelo -> precio vigente) y ``precio``
    # no se usa: nunca es un respaldo. Sin precio para el modelo, el trabajo
    # lleva un precio manual autorizado o queda pendiente. Por defecto,
    # precio unico: los tipos existentes (y el modo JSON) no cambian.
    precio_por_modelo: bool = False
    precios_modelo: dict[str, Decimal] = Field(default_factory=dict)
    # DEC-AJ-31: el Tipo de Reparacion de nivel 1 (``CR-…``) y la Variante
    # (``APPLE``, ``APPLE_EXPRESS``, ``MULTIMARCA``) de esta fila: con ambos,
    # la fila es la combinacion Tipo + Variante. Sin ninguno, un tipo sin
    # clasificar (los anteriores y el modo JSON), que no cambia.
    clase_id: str | None = None
    variante_id: str | None = None
    # DEC-AJ-32: codigos de los modelos compatibles vigentes, ordenados.
    # ``None`` en los tipos sin clasificar: se ofrecen para cualquier modelo,
    # como antes. En un tipo clasificado, una tupla (vacia: ningun modelo).
    modelos_compatibles: tuple[str, ...] | None = None
    # La marca que admite su Variante (copia de lectura): sirve para el
    # equipo sin modelo tecnico identificado.
    alcance_marca: "AlcanceMarca | None" = None
    # Copia de lectura: un Tipo de nivel 1 desactivado deja de ofrecer sus
    # variantes sin cambiar la vigencia propia de cada una.
    clase_activa: bool = True
    # Copias de lectura para agrupar en «+ Trabajo» y en Configuracion.
    clase_nombre: str | None = None
    variante_nombre: str | None = None
    # DEC-AJ-47 (ABI-55): compatibilidad general de una combinacion
    # Multimarca. ``MARCAS_NO_APPLE``: se ofrece para cualquier equipo de
    # marca conocida que no sea Apple, con modelo tecnico o sin el, sin
    # filas por modelo. ``None``: solo sus compatibilidades por modelo.
    compatibilidad_general: "CompatibilidadGeneral | None" = None

    @model_validator(mode="after")
    def _clasificacion_completa(self) -> "TipoReparacion":
        if (self.clase_id is None) != (self.variante_id is None):
            raise ValueError(
                "Un Tipo clasificado lleva su Tipo de nivel 1 y su Variante."
            )
        if self.compatibilidad_general is not None and not self.clasificado:
            raise ValueError(
                "La compatibilidad general es de una combinacion Tipo + "
                "Variante."
            )
        return self

    @property
    def clasificado(self) -> bool:
        """Si la fila es una combinacion Tipo + Variante (DEC-AJ-31)."""
        return self.clase_id is not None


class AlcanceMarca(str, Enum):
    """Que equipos admite una Variante de Reparacion (DEC-AJ-31)."""

    APPLE = "APPLE"
    OTRAS_MARCAS = "OTRAS_MARCAS"


class CompatibilidadGeneral(str, Enum):
    """DEC-AJ-47: compatibilidad de una combinacion sin filas por modelo."""

    # Cualquier equipo de marca conocida que no sea Apple (Multimarca).
    MARCAS_NO_APPLE = "MARCAS_NO_APPLE"


MARCA_APPLE = "apple"


def es_marca_apple(marca: str) -> bool:
    return marca.strip().casefold() == MARCA_APPLE


class VarianteReparacion(BaseModel):
    """Modalidad del trabajo y su familia de equipos (DEC-AJ-31).

    ``id`` es el codigo estable (``APPLE_EXPRESS``). ``alcance_marca``
    limita los modelos compatibles: Apple y Apple-express, solo equipos
    Apple; Multimarca, solo los que no son Apple.
    """

    id: str = Field(pattern=r"^[A-Z][A-Z0-9_]*$")
    nombre: str = Field(min_length=1)
    alcance_marca: AlcanceMarca
    posicion: int = Field(default=1, ge=1)
    activo: bool = True

    def admite_marca(self, marca: str) -> bool:
        apple = es_marca_apple(marca)
        return apple if self.alcance_marca is AlcanceMarca.APPLE else not apple


class ClaseReparacion(BaseModel):
    """Tipo de Reparacion de nivel 1: que trabajo se hace (DEC-AJ-31).

    Sus variantes son las filas de ``TipoReparacion`` con este
    ``clase_id``; cada una tiene su precio, puntaje, garantias, insumos y
    Mesas. No se borra: se desactiva.
    """

    id: str = Field(pattern=r"^CR-\d{3,}$")
    nombre: str = Field(min_length=1)
    descripcion: str | None = None
    activo: bool = True


class OrigenCompatibilidad(str, Enum):
    """De donde salio una compatibilidad (DEC-AJ-32)."""

    GENERADA_APPLE = "GENERADA_APPLE"
    LISTADO_ORIGEN = "LISTADO_ORIGEN"
    MANUAL = "MANUAL"


class CompatibilidadReparacion(BaseModel):
    """Tipo + Variante (``TR-…`` clasificado) compatible con un Modelo
    (``MOD-…``), DEC-AJ-32. Independiente de la compatibilidad de los
    insumos y del stock. No se borra: ``activo`` en falso excluye el
    modelo."""

    tipo_reparacion_id: str = Field(min_length=1)
    modelo_equipo_id: str = Field(pattern=r"^MOD-\d{4,}$")
    activo: bool = True
    origen: OrigenCompatibilidad = OrigenCompatibilidad.MANUAL


class PrecioTipoModelo(BaseModel):
    """Precio de catalogo de un Tipo para un Modelo de equipo (DEC-AJ-12).

    Es lo que se pide guardar: ``precio`` ``None`` retira el precio de la
    combinacion (queda sin precio de catalogo; la fila no se borra). Los
    codigos son estables (``TR-…`` y ``MOD-…``), no los nombres.
    """

    tipo_reparacion_id: str = Field(min_length=1)
    modelo_equipo_id: str = Field(min_length=1)
    precio: Decimal | None = Field(default=None, ge=0)


class ClaseProducto(str, Enum):
    """Clase de un producto del catalogo (DEC-AJ-51).

    ``REPUESTO``: se reserva y se consume por Detalle de Reparacion (las
    reglas actuales del workflow). ``INSUMO`` y ``HERRAMIENTA``: registran
    compras e ingresos, pero no se descuentan automaticamente por Detalle
    (los descuentos llegan despues, en una funcionalidad propia).
    """

    REPUESTO = "REPUESTO"
    INSUMO = "INSUMO"
    HERRAMIENTA = "HERRAMIENTA"


class Insumo(BaseModel):
    """Producto del catalogo (DEC-AJ-51): Repuesto, Insumo o Herramienta.

    Conserva el nombre ``Insumo`` (``rma.insumo``, codigos ``INS-NNN``):
    es el mismo SKU real de DEC-AJ-14 con su stock, lotes y movimientos.

    Solo se persiste el stock fisico. El stock disponible
    (``stock_fisico - reservas_activas``) es un calculo posterior sobre
    los MovimientoInsumo, no un campo de esta entidad.
    """

    id: str
    codigo: str
    nombre: str
    # Opcional: el catalogo DEMO no la trae (unidades por defecto).
    unidad: str | None = None
    # Puede ser negativo: un override de factibilidad autorizado (BR-REP-003,
    # ACC-REP-049) permite consumir sin stock suficiente. La proteccion
    # vive en los services (solo un Detalle con override vigente puede
    # llevarlo a negativo), no en el tipo.
    stock_fisico: Decimal
    activo: bool = True
    # DEC-MI-10: control por lote o por numero de serie (Administracion).
    control: ControlInsumo = ControlInsumo.SIN_LOTE
    # DEC-MI-09: precio que configura Administracion (sin uso automatico).
    precio: Decimal | None = None
    # DEC-AJ-11: stock minimo opcional, comparado con el DISPONIBLE (no con
    # el fisico). Sin minimo (None) el insumo no alerta: los existentes
    # siguen igual.
    stock_minimo: Decimal | None = Field(default=None, ge=0)
    # DEC-AJ-14 (D-14.2): clasificacion opcional y gradual. ``categoria_id``
    # es el nivel mas especifico (una subcategoria o, si no tiene, una
    # categoria; la categoria padre se deriva del catalogo). Codigos
    # estables: ``CAT-…``, ``FAB-…`` y ``MOD-…``.
    categoria_id: str | None = None
    fabricante_id: str | None = None
    variante: str | None = None
    # Numero de parte del fabricante o del proveedor, para buscar: no es
    # unico y no reemplaza al codigo INS.
    codigo_fabricante: str | None = None
    # Modelos de equipo compatibles, ordenados. Vacio: universal (compatible
    # con todos). Los insumos existentes (y el modo JSON) quedan asi.
    modelos_compatibles: tuple[str, ...] = ()
    # DEC-AJ-51: la Clase (obligatoria; los existentes son Repuestos).
    clase: ClaseProducto = ClaseProducto.REPUESTO
    # DEC-AJ-52 (solo Repuestos): la marca del equipo. Sin modelos, el
    # repuesto sirve para todos los modelos de esa marca.
    marca_equipo: str | None = None
    # DEC-AJ-52: compatibilidades compartidas en revision. Se conservan,
    # pero no cuentan para elegir la pieza (solo ``modelos_compatibles``).
    modelos_pendientes: tuple[str, ...] = ()
    # Productos anteriores al catalogo v2: el catalogo heredado (VAL-41).
    heredado: bool = False


class CategoriaInsumo(BaseModel):
    """Categoria o subcategoria de insumos (DEC-AJ-14), dos niveles fijos.

    ``padre_id`` ``None``: una categoria («Baterias»). Con padre: una
    subcategoria de esa categoria («Modulos › OLED»). El padre no cambia
    despues del alta. No se borra: se desactiva.
    """

    id: str = Field(pattern=r"^CAT-\d{3,}$")
    nombre: str = Field(min_length=1)
    padre_id: str | None = None
    activo: bool = True
    # DEC-AJ-51: la Clase de la categoria, fija (la de su padre si es una
    # subcategoria). Solo se asigna a productos de esa Clase.
    clase: ClaseProducto = ClaseProducto.REPUESTO

    @property
    def es_subcategoria(self) -> bool:
        return self.padre_id is not None


class FabricanteRepuesto(BaseModel):
    """Fabricante o marca de repuestos (DEC-AJ-14), distinto de la marca
    del equipo. No cambia el Tipo ni el precio de venta (D-14.3)."""

    id: str = Field(pattern=r"^FAB-\d{3,}$")
    nombre: str = Field(min_length=1)
    activo: bool = True


class TipoReparacionInsumos(BaseModel):
    """Insumo previsto que consume un Tipo de Reparacion, y su cantidad."""

    tipo_reparacion_id: str
    insumo_id: str
    cantidad: Decimal = Field(gt=0)


class TipoReparacionRequisito(BaseModel):
    """Requisito de insumo de un Tipo de Reparacion (DEC-AJ-14, D-14.4).

    Una categoria o subcategoria de insumos (``CAT-…``) y la cantidad que
    necesita cada trabajo de ese Tipo («1 Bateria»), junto a los insumos
    previstos concretos (``TipoReparacionInsumos``), que se conservan. La
    pieza concreta (un SKU compatible con el modelo del equipo) la elige el
    Detalle antes de reservar (``EleccionPieza``).

    ``id`` es estable: las elecciones lo referencian. No se borra; un
    requisito retirado queda ``activo=False`` y deja de pedirse en los
    trabajos que todavia no eligieron su pieza.
    """

    id: str = Field(min_length=1)
    tipo_reparacion_id: str
    categoria_id: str = Field(pattern=r"^CAT-\d{3,}$")
    cantidad: Decimal = Field(gt=0)
    posicion: int = Field(default=1, ge=1)
    activo: bool = True


class EstacionTrabajo(BaseModel):
    """Estacion de trabajo fisica desde la que opera un tecnico."""

    id: str
    nombre: str
    activa: bool = True


class MedioPago(BaseModel):
    """Medio por el que se cobra o se devuelve dinero (catalogo).

    Los Pagos y las devoluciones guardan solo el ``id``. Un medio inactivo
    ya no se ofrece ni se acepta para movimientos nuevos, pero sigue
    nombrando a los registrados. ``admite_devolucion`` permite excluir un
    medio de las devoluciones sin tocar la logica financiera.
    """

    id: str
    nombre: str
    activo: bool = True
    admite_devolucion: bool = True
    # UX-08: recargo porcentual que se suma a cada cobro con este medio
    # (Administracion lo configura). Cero: sin recargo.
    recargo_porcentaje: Decimal = Field(
        default=Decimal("0"), ge=0, le=100, decimal_places=2
    )


class TipoReparacionEstacion(BaseModel):
    """Compatibilidad entre un Tipo de Reparacion y una Estacion."""

    tipo_reparacion_id: str
    estacion_id: str


class DatosEmpresa(BaseModel):
    """Identificacion de Rosario Tecno en los documentos (configuracion).

    ``condiciones_garantia`` es el texto comercial de la garantia, si el
    negocio lo define: el sistema no inventa condiciones. Cada documento
    emitido guarda una copia, asi que cambiar estos datos no altera lo ya
    entregado al cliente.

    DEC-AJ-09: Administracion los edita, con auditoria. ``horario`` (de
    atencion) y ``pie_comprobante`` (texto libre al pie de los
    comprobantes) son opcionales: los snapshots anteriores no los tienen.
    """

    nombre: str
    razon_social: str | None = None
    cuit: str | None = None
    direccion: str | None = None
    telefono: str | None = None
    email: str | None = None
    condiciones_garantia: str | None = None
    horario: str | None = None
    pie_comprobante: str | None = None


# Unica definicion de los medios iniciales. Se usan mientras el directorio
# de catalogos no traiga su propio ``medios_pago.json``: para ampliar o
# cambiar los medios alcanza con crear ese archivo, la logica financiera
# solo conoce IDs.
MEDIOS_PAGO_PREDETERMINADOS = (
    MedioPago(id="EFECTIVO", nombre="Efectivo"),
    # UX-08: configuracion inicial aprobada, recargo del 2 %.
    MedioPago(
        id="TRANSFERENCIA",
        nombre="Transferencia",
        recargo_porcentaje=Decimal("2"),
    ),
    MedioPago(id="TARJETA_DEBITO", nombre="Tarjeta de debito"),
    MedioPago(id="TARJETA_CREDITO", nombre="Tarjeta de credito"),
    MedioPago(id="OTRO", nombre="Otro"),
)

# Se usa mientras el directorio de catalogos no traiga ``empresa.json``.
DATOS_EMPRESA_PREDETERMINADOS = DatosEmpresa(nombre="Rosario Tecno")


TipoReparacion.model_rebuild()
