"""Contrato de persistencia de Ordenes de Reparacion.

Define QUE necesita la aplicacion, nunca COMO se guarda. La
implementacion JSON vive en ``app.storage.json``; manana puede ser
Cloud Storage o una base de datos sin que el dominio ni los services se
enteren.

Consultas dedicadas (E2, ``docs/postgresql/e2-consultas-dedicadas.md``):
el repository filtra por datos persistidos; las reglas (situacion,
autorizacion, reservas pendientes) siguen en los services. Toda lista se
devuelve ordenada por numero de Orden ascendente, como ``listar()``.
"""

from collections.abc import Collection
from datetime import datetime
from typing import Protocol, runtime_checkable

from app.domain.busqueda_clientes import (
    ClienteEncontrado,
    CriterioInterpretado,
)
from app.domain.models import (
    Cliente,
    HistorialWorkflow,
    MovimientoInsumo,
    OrdenReparacion,
)

# Numero de Orden: ``OR-000001``. Es el que una persona lee y dicta,
# distinto de los IDs tecnicos de las entidades internas.
PREFIJO_CODIGO_ORDEN = "OR"
DIGITOS_CODIGO_ORDEN = 6


def movimiento_en(
    movimiento: MovimientoInsumo,
    insumo_id: str | None,
    desde: datetime | None,
    hasta: datetime | None,
) -> bool:
    """El criterio de ``listar_con_movimientos``: del insumo (si se indica)
    y registrado en ``[desde, hasta)`` (si se indican)."""
    return (
        (insumo_id is None or movimiento.insumo_id == insumo_id)
        and (desde is None or movimiento.fecha >= desde)
        and (hasta is None or movimiento.fecha < hasta)
    )


@runtime_checkable
class OrdenReparacionRepository(Protocol):
    """Acceso a las Ordenes persistidas."""

    def obtener(self, orden_id: str) -> OrdenReparacion:
        """Devuelve la Orden.

        Lanza ``EntidadPersistidaNoEncontradaError`` si no existe.
        """
        ...

    def guardar(self, orden: OrdenReparacion) -> None:
        """Crea la Orden o reemplaza la version guardada.

        Es idempotente: guardar dos veces la misma Orden deja una sola
        copia.

        Nunca pisa en silencio otra escritura (E4): si la version guardada
        cambio desde que se leyo la que llega -o ya esta cerrada-, lanza
        ``ConflictoDeEscrituraError`` y no escribe nada.

        PostgreSQL es mas estricto (QA-A2-H1): una Orden que ya existe solo
        se guarda si viene de ``obtener_para_modificar`` en esta misma
        transaccion; si no, ``PersistenciaError``. JSON lo exigira en B4.
        """
        ...

    def listar(self) -> list[OrdenReparacion]:
        """Todas las Ordenes, por numero de Orden ascendente.

        Solo para el listado general, las evidencias de faltante y las
        pruebas: los demas casos de uso usan una consulta dedicada.
        """
        ...

    # --- Consultas dedicadas (E2) ---------------------------------------

    def obtener_para_modificar(self, orden_id: str) -> OrdenReparacion:
        """La Orden que el comando va a modificar, sin que nadie mas la
        modifique hasta el final de la transaccion.

        Exige una transaccion en curso: sin ella lanza
        ``PersistenciaError`` y no lee nada. Si no existe:
        ``EntidadPersistidaNoEncontradaError``. No verifica que la Orden
        este abierta: esa regla es del caso de uso.
        """
        ...

    def reservar_codigo(self) -> str:
        """Numero de una Orden nueva (``OR-NNNNNN``).

        Exige una transaccion en curso, y quien lo pide guarda la Orden
        con ese numero dentro de la misma transaccion. Nunca devuelve un
        numero ya guardado; no garantiza correlatividad (un alta revertida
        puede dejar un hueco). Los IDs que no siguen el patron no cuentan.
        """
        ...

    def listar_abiertas(self) -> list[OrdenReparacion]:
        """Las Ordenes no cerradas (``not esta_cerrada``): ni ENTREGADAS
        ni devueltas a Gestion RT. Las CANCELADAS se incluyen."""
        ...

    def listar_por_dni_cliente(self, dni: str) -> list[OrdenReparacion]:
        """Las Ordenes cuyo cliente tiene exactamente ese DNI, ya
        normalizado por quien llama. No agrupa ni elige clientes.

        ``dni`` no puede ser ``None``: ``ValueError``.
        """
        ...

    def clientes_por_dni(self, dni: str) -> list[Cliente]:
        """VAL-38: los Clientes registrados con ese DNI vigente, tengan o
        no Ordenes (en JSON los Clientes solo existen en sus Ordenes:
        ninguno aparte)."""
        ...

    def cliente_registrado(self, cliente_id: str) -> Cliente | None:
        """REQ005: el Cliente con sus datos vigentes, fuera de las copias de
        sus Ordenes (en JSON no existe aparte: ``None``)."""
        ...

    def actualizar_cliente(
        self,
        cliente: Cliente,
        *,
        orden_id: str,
        paso: HistorialWorkflow | None,
    ) -> None:
        """REQ005: cambia nombre, telefono y email del Cliente registrado.
        ``paso``: el registro en el historial de ``orden_id`` cuando esa
        Orden esta cerrada (no se guarda entera)."""
        ...

    def buscar_clientes(
        self, criterio: CriterioInterpretado, limite: int
    ) -> list[ClienteEncontrado]:
        """REQ013: hasta ``limite`` clientes que coinciden con ``criterio``
        (DNI, IMEI/identificador provisional o nombre), el de Orden mas
        reciente primero, con sus datos actuales y sus Equipos distintos.
        Incluye los Clientes registrados sin Ordenes. Solo lectura."""
        ...

    def listar_por_equipo(self, equipo_id: str) -> list[OrdenReparacion]:
        """Las Ordenes vinculadas a esa identidad de Equipo (DEC-MI-11)."""
        ...

    def listar_por_producto_rt(
        self, producto_id: str
    ) -> list[OrdenReparacion]:
        """VAL-09: las Ordenes creadas desde ese Producto RT (vinculo
        ``producto_rt_id``), abiertas o no."""
        ...

    def listar_por_identificador_provisional(
        self, valor: str
    ) -> list[OrdenReparacion]:
        """VAL-01: las Ordenes cuyo Equipo tiene ese identificador
        provisional (exacto). Sirve para no repetirlo: es unico."""
        ...

    def listar_por_identificacion_equipo(
        self, *, imei: str | None, numero_serie: str | None
    ) -> list[OrdenReparacion]:
        """Las Ordenes cuyo Equipo tiene exactamente ese IMEI o ese numero
        de serie (BR-REP-022). Solo consulta: no decide si es el mismo
        Equipo fisico (la reutilizacion confirmada sigue pendiente, ABI-05).
        Con los dos en ``None``: ``ValueError``.
        """
        ...

    def listar_con_reservas(
        self, insumo_ids: Collection[str] | None = None
    ) -> list[OrdenReparacion]:
        """Ordenes candidatas para calcular reservas pendientes (de esos
        insumos, si se indican).

        Garantiza:
        - toda Orden con alguna RESERVA pendiente esta incluida;
        - ninguna Orden sin RESERVA (de esos insumos) esta incluida.

        Puede incluir Ordenes cuyas reservas ya se consumieron o
        liberaron: cuales siguen pendientes lo decide el service
        (``cantidad_pendiente``), nunca el repository. Asi JSON devuelve
        toda Orden con alguna RESERVA y PostgreSQL puede limitarse a las
        pendientes del libro de inventario.

        Una coleccion vacia no devuelve nada. ``insumo_ids`` como ``str``
        (un solo id, no una coleccion): ``ValueError``.
        """
        ...

    def listar_con_movimientos(
        self,
        insumo_id: str | None = None,
        *,
        desde: datetime | None = None,
        hasta: datetime | None = None,
    ) -> list[OrdenReparacion]:
        """Las Ordenes con algun movimiento de insumo (de ese insumo, si
        se indica; registrado en ``[desde, hasta)``, si se indica: REQ020,
        para no cargar las Ordenes sin movimientos en el periodo). Cada
        Orden se entrega completa, con todos sus movimientos. El orden por
        numero es parte del contrato: el historial desempata fechas
        iguales por el orden de llegada."""
        ...

    def precargar(
        self,
        *,
        todas: bool = False,
        abiertas: bool = False,
        con_reservas: bool = False,
        insumo_id: str | None = None,
    ) -> None:
        """Aviso de las consultas dedicadas que el caso de uso va a hacer
        en esta lectura: ``listar``, ``listar_abiertas``,
        ``listar_con_reservas`` o, con ``insumo_id``, las reservas y los
        movimientos de ese insumo.

        No cambia ningun resultado. Dentro de una lectura consistente,
        PostgreSQL trae las Ordenes de todas juntas (ahorra viajes a la
        base). En un comando, sin transaccion o en JSON no hace nada.
        """
        ...

    def claves_de_fotos(self) -> frozenset[str]:
        """Las claves de objeto de todas las fotos registradas, de
        cualquier Orden (abierta o cerrada)."""
        ...
