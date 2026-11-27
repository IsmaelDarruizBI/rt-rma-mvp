"""Contrato de persistencia de los catalogos del MVP.

Un unico contrato cohesivo en vez de seis repositories separados: las
seis entidades se consultan siempre juntas para resolver una misma
pregunta operativa (que reparacion, con que insumos, en que estacion,
por quien).

No es un CRUD generico: solo estan las operaciones que el flujo de
HP-REP-001 necesita. La unica escritura es la del stock fisico, que
cambia cuando un CONSUMO se materializa (PROC-REP-210).
"""

from collections.abc import Collection
from decimal import Decimal
from typing import Protocol, runtime_checkable

from app.domain.models import (
    ClaseReparacion,
    CompatibilidadReparacion,
    DatosEmpresa,
    EstacionTrabajo,
    Insumo,
    MedioPago,
    MovimientoStock,
    TextoLegal,
    TipoReparacion,
    TipoReparacionEstacion,
    TipoReparacionInsumos,
    TipoReparacionRequisito,
    TipoTextoLegal,
    Usuario,
    VarianteReparacion,
)


@runtime_checkable
class CatalogosRepository(Protocol):
    """Acceso a los catalogos que las Ordenes referencian por ID."""

    def anticipar(
        self,
        *,
        usuario_id: str | None = None,
        insumo_id: str | None = None,
        movimientos: bool = False,
    ) -> None:
        """Aviso de que el caso de uso va a leer los catalogos enseguida:
        los tipos, los insumos, sus relaciones, las estaciones y lo que se
        indique. No cambia ningun resultado: PostgreSQL los trae en el
        proximo envio de la transaccion en curso (ahorra viajes a la base);
        JSON no hace nada."""
        ...

    # --- Tipos de Reparacion ---

    def obtener_tipo_reparacion(self, tipo_id: str) -> TipoReparacion:
        """Lanza ``EntidadPersistidaNoEncontradaError`` si no existe."""
        ...

    def listar_tipos_reparacion(self) -> list[TipoReparacion]: ...

    # --- Insumos ---

    def obtener_insumo(self, insumo_id: str) -> Insumo:
        """Lanza ``EntidadPersistidaNoEncontradaError`` si no existe."""
        ...

    def listar_insumos(self) -> list[Insumo]: ...

    def bloquear_insumos(self, insumo_ids: Collection[str]) -> None:
        """Nadie mas reserva, consume ni ajusta esos insumos hasta el final
        de la transaccion en curso (DI-2, A6).

        Se llama despues de bloquear la Orden y antes de decidir con el
        disponible: entonces lo que se lee de reservas y stock ya no cambia
        hasta confirmar. Exige una transaccion en curso. Un id inexistente
        se ignora: lo informa quien lo busca. JSON no hace nada, porque su
        unidad de trabajo ya serializa los comandos.
        """
        ...

    def actualizar_stock_insumo(
        self,
        insumo_id: str,
        nuevo_stock: Decimal,
    ) -> Insumo:
        """Fija el stock fisico del insumo y devuelve como quedo.

        Unica escritura del contrato. Quien la invoca ya valido que el
        nuevo stock sea coherente; aqui no hay regla de negocio.
        """
        ...

    # --- Movimientos operativos de stock (ingresos y ajustes) ---

    def listar_movimientos_stock(self) -> list[MovimientoStock]:
        """Ingresos y ajustes manuales, del mas antiguo al mas reciente."""
        ...

    def registrar_movimiento_stock(
        self,
        movimiento: MovimientoStock,
    ) -> Insumo:
        """Agrega el movimiento y fija el stock fisico resultante.

        Lanza ``ConflictoDeEscrituraError`` si el stock fisico ya no es el
        ``stock_anterior`` del movimiento (alguien lo cambio en el medio).
        Nunca toca reservas.
        """
        ...

    # --- Insumos previstos por Tipo de Reparacion ---

    def listar_tipo_reparacion_insumos(
        self,
    ) -> list[TipoReparacionInsumos]: ...

    # DEC-AJ-14 (D-14.4): requisitos por categoria de cada Tipo, activos o
    # no (las elecciones de pieza los referencian). Sin requisitos, lista
    # vacia: todo funciona como antes.
    def listar_tipo_reparacion_requisitos(
        self,
    ) -> list[TipoReparacionRequisito]: ...

    # --- Estaciones de trabajo ---

    def listar_clases_reparacion(self) -> list[ClaseReparacion]:
        """DEC-AJ-31: los Tipos de Reparacion de nivel 1, activos o no."""
        ...

    def listar_variantes_reparacion(self) -> list[VarianteReparacion]:
        """DEC-AJ-31: las Variantes de Reparacion, activas o no."""
        ...

    def listar_compatibilidades_reparacion(
        self,
    ) -> list[CompatibilidadReparacion]:
        """DEC-AJ-32: las compatibilidades Tipo + Variante + Modelo, tambien
        las desactivadas."""
        ...

    def obtener_estacion(self, estacion_id: str) -> EstacionTrabajo:
        """Lanza ``EntidadPersistidaNoEncontradaError`` si no existe."""
        ...

    def listar_estaciones(self) -> list[EstacionTrabajo]: ...

    def listar_tipo_reparacion_estaciones(
        self,
    ) -> list[TipoReparacionEstacion]: ...

    # --- Usuarios ---

    def obtener_usuario(self, usuario_id: str) -> Usuario:
        """Lanza ``EntidadPersistidaNoEncontradaError`` si no existe."""
        ...

    def listar_usuarios(self) -> list[Usuario]: ...

    def obtener_usuario_por_identidad(
        self, auth_user_id: str
    ) -> Usuario | None:
        """La persona vinculada a esa identidad de Supabase Auth
        (``rma.usuario.auth_user_id``), o ``None`` si no hay ninguna."""
        ...

    # --- Medios de pago ---

    def listar_medios_pago(self) -> list[MedioPago]:
        """Medios configurados (o los predeterminados si no hay)."""
        ...

    def obtener_medio_pago(self, medio_id: str) -> MedioPago:
        """Lanza ``EntidadPersistidaNoEncontradaError`` si no existe."""
        ...

    # --- Identificacion de la empresa en los documentos ---

    def obtener_datos_empresa(self) -> DatosEmpresa:
        """Datos configurados (o los predeterminados si no hay)."""
        ...

    # --- Textos legales versionados (DEC-AJ-09) ---

    def listar_textos_legales(self, tipo: TipoTextoLegal) -> list[TextoLegal]:
        """Las versiones publicadas del tipo, de la primera a la ultima."""
        ...

    def obtener_texto_legal_vigente(
        self, tipo: TipoTextoLegal
    ) -> TextoLegal | None:
        """La version que rige: la de mayor numero, que se publica vigente
        desde ese momento (``None`` si no hay ninguna)."""
        ...
