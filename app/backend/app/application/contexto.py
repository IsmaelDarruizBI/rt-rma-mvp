"""Contexto de aplicacion: dependencias que todo caso de uso necesita.

Los casos de uso de ``app.application`` no construyen repositories ni
leen configuracion: reciben este contexto. Asi la API puede armarlo una
vez al arrancar y un test puede armar otro apuntando a ``tmp_path``.

No contiene reglas de negocio: solo los dos repositories, el reloj, la
zona horaria del negocio (para fechas calendario como un vencimiento) y,
desde UAT-010, el almacenamiento de fotos y la fuente externa de datos por
DNI (ambos opcionales: sin ellos, esas funciones quedan deshabilitadas).

Catalogo de equipos de Ventas: ``catalogo_equipos`` es la copia local
(sin ella, el alta solo admite carga manual); ``proveedor_catalogo`` es el
origen que se lee al sincronizar, a traves del puerto ``ProveedorCatalogo``
(sin el, no se sincroniza); ``filtro_catalogo``, que parte se copia.

Desde E1, ``unidad_de_trabajo`` fija el limite transaccional de los
comandos (``contexto.transaccion()``). Por defecto es la seccion critica
JSON de siempre; la de PostgreSQL todavia no se usa.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone, tzinfo
from typing import TYPE_CHECKING

from app.core.config import Settings
from app.integraciones import FuentePersonas, LimitadorConsultas
from app.integraciones.catalogo import (
    FiltroCatalogo,
    ProveedorCatalogo,
    construir_proveedor_catalogo,
    filtro_catalogo,
)
from app.integraciones.cuentas_auth import CuentasSupabase, ProveedorCuentas
from app.integraciones.gestion_rt import (
    ProveedorProductosRt,
    construir_proveedor_productos_rt,
)
from app.repositories import (
    CatalogoEquiposRepository,
    CatalogosRepository,
    ModelosEquipoRepository,
    OrdenReparacionRepository,
    RegistroDeAcciones,
    UnidadDeTrabajo,
)
from app.repositories.compras import ComprasRepository
from app.repositories.configuracion import ConfiguracionRepository
from app.repositories.equivalencias_modelo import (
    EquivalenciasModeloRepository,
)
from app.repositories.lotes import LotesRepository
from app.repositories.operativa import (
    ConfiguracionOperativaRepository,
    ConsentimientosRepository,
    FirmasRepository,
)
from app.repositories.pines import PinesRepository
from app.repositories.productos_rt import ProductosRtRepository
from app.repositories.reclamos import ReclamosRepository
from app.repositories.usuarios import UsuariosRepository
from app.services.contrasenas import PoliticaTemporal
from app.services.pin_desbloqueo import CifradorPin
from app.services.productos_rt import ReglasProductosRt
from app.storage import (
    AlmacenFotos,
    AlmacenFotosDirectorio,
    AlmacenFotosGcs,
    JsonCatalogoEquiposRepository,
    JsonCatalogosRepository,
    JsonModelosEquipoRepository,
    JsonOrdenReparacionRepository,
)
from app.storage.json.consentimientos import JsonConsentimientosRepository
from app.storage.json.firmas import JsonFirmasRepository
from app.storage.json.lotes import JsonLotesRepository
from app.storage.json.operativa import JsonConfiguracionOperativa
from app.storage.json.pines import JsonPinesRepository
from app.storage.json.reclamos import JsonReclamosRepository
from app.storage.postgres import (
    ConfiguracionPersistenciaError,
    ajustes_postgres,
    configuracion_postgres,
)

from .concurrencia import UNIDAD_DE_TRABAJO_JSON

if TYPE_CHECKING:
    from app.repositories.conciliaciones import ConciliacionesRepository
    from app.repositories.reportes import ReportesRepository

# Argentina (UTC-3, sin horario de verano). Se puede cambiar por
# configuracion (``RMA_UTC_OFFSET_HORAS``).
ZONA_HORARIA_NEGOCIO = timezone(timedelta(hours=-3))


def _ahora_utc() -> datetime:
    """Momento actual en UTC, con timezone explicita."""
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class ApplicationContext:
    """Dependencias de infraestructura de los casos de uso."""

    ordenes: OrdenReparacionRepository
    catalogos: CatalogosRepository
    ahora: Callable[[], datetime] = field(default=_ahora_utc)
    zona_horaria: tzinfo = ZONA_HORARIA_NEGOCIO
    fotos: AlmacenFotos | None = None
    fuente_personas: FuentePersonas | None = None
    limitador_personas: LimitadorConsultas = field(
        default_factory=LimitadorConsultas
    )
    catalogo_equipos: CatalogoEquiposRepository | None = None
    proveedor_catalogo: ProveedorCatalogo | None = None
    # Duracion de la reserva de una sincronizacion (bloque C).
    reserva_sincronizacion: timedelta = timedelta(minutes=10)
    filtro_catalogo: FiltroCatalogo = FiltroCatalogo(("IPHONE USADOS",))
    # DC12: columna del catalogo de Ventas que da el Tipo de Equipo
    # (``RMA_TIPO_EQUIPO_CAMPO``); ``None``: sin definir.
    campo_tipo_equipo: str | None = None
    # Catalogo tecnico de modelos (propio de RMA, solo lectura).
    modelos_equipo: ModelosEquipoRepository | None = None
    # Limite transaccional de los comandos (E1). Por defecto, el lock de
    # proceso compartido por todos los contextos, como antes.
    unidad_de_trabajo: UnidadDeTrabajo = UNIDAD_DE_TRABAJO_JSON
    # Idempotencia (E6, B1): solo PostgreSQL registra acciones con clave.
    # En JSON es ``None`` y la clave del encabezado se ignora.
    acciones: RegistroDeAcciones | None = None
    # Administracion de catalogos con auditoria (DC23): solo PostgreSQL.
    configuracion: ConfiguracionRepository | None = None
    # Reclamos de garantia rechazados (DEC-MI-02): JSON y PostgreSQL.
    reclamos: ReclamosRepository | None = None
    # Motivos y parametros (DEC-MI-13/14/15): en JSON, los iniciales.
    operativa: ConfiguracionOperativaRepository = field(
        default_factory=JsonConfiguracionOperativa
    )
    # Historial de consentimiento de comunicacion (DEC-MI-08).
    consentimientos: ConsentimientosRepository | None = None
    # Firmas de los documentos emitidos (DEC-MI-06).
    firmas: FirmasRepository | None = None
    # Lotes de insumo (DEC-MI-10).
    lotes: LotesRepository | None = None
    # Compras (DEC-MI-09): solo PostgreSQL (DC23).
    compras: ComprasRepository | None = None
    # Reparacion RT (DEC-RT-01): copia de los Productos de Gestion RT en
    # reparacion. Solo PostgreSQL (como Compras); ``proveedor_productos_rt``
    # es el origen que se lee al sincronizar (sin el, no se sincroniza).
    productos_rt: ProductosRtRepository | None = None
    # DEC-AJ-36: equivalencias producto de origen -> modelo tecnico. Solo
    # PostgreSQL (como las copias de Gestion RT).
    equivalencias_modelo: "EquivalenciasModeloRepository | None" = None
    # DEC-AJ-59 a 67: conciliacion de inventario con un recuento fisico.
    # Solo PostgreSQL (``app.storage.postgres.conciliaciones``).
    conciliaciones: "ConciliacionesRepository | None" = None
    # REQ022: consultas agregadas del dashboard. Solo PostgreSQL; sin el
    # (modo JSON) el dashboard usa la referencia en Python.
    reportes: "ReportesRepository | None" = None
    proveedor_productos_rt: ProveedorProductosRt | None = None
    reglas_productos_rt: ReglasProductosRt = ReglasProductosRt()
    antiguedad_aviso_productos_rt: timedelta = timedelta(hours=24)
    # VAL-37: usuarios y contrasenas desde Configuracion. ``usuarios``
    # solo en PostgreSQL; ``cuentas``, la API de administracion de Supabase
    # Auth (solo con sesion real y la clave secreta configurada).
    usuarios: UsuariosRepository | None = None
    # REQ002 (DEC-AJ-85): el PIN de desbloqueo cifrado y su cifrador. Sin
    # alguno de los dos, el PIN no esta disponible.
    pines: PinesRepository | None = None
    cifrador_pin: CifradorPin | None = None
    cuentas: ProveedorCuentas | None = None
    acceso_real: bool = False
    politica_temporal: PoliticaTemporal = PoliticaTemporal()
    dominio_usuarios: str = "usuarios.rma.invalid"
    # Cierre de los recursos de la persistencia (el pool de PostgreSQL).
    cerrar: Callable[[], None] | None = None

    def __post_init__(self) -> None:
        # E2 (DE-2): el repository JSON exige que las lecturas para
        # modificar y la numeracion ocurran dentro de la transaccion de
        # ESTA unidad de trabajo.
        vincular = getattr(self.ordenes, "exigir_transaccion_con", None)
        if vincular is not None:
            vincular(self.unidad_de_trabajo.en_curso)

    def transaccion(self) -> AbstractContextManager[None]:
        """Abre la transaccion de un comando (o se une a la que esta en
        curso). Solo desde la capa de aplicacion."""
        return self.unidad_de_trabajo.transaccion()

    def lectura(self) -> AbstractContextManager[None]:
        """Abre una lectura de varios pasos: todo lo que lea el bloque se ve
        en un solo instante. Solo lectura y solo desde la capa de
        aplicacion."""
        return self.unidad_de_trabajo.lectura_consistente()


def _almacen_de_fotos(settings: Settings) -> AlmacenFotos | None:
    """El bucket privado si esta configurado; un directorio, solo en
    desarrollo; si no, ninguno (fotos deshabilitadas)."""
    if settings.fotos_bucket:
        return AlmacenFotosGcs(settings.fotos_bucket)
    if settings.fotos_dir:
        return AlmacenFotosDirectorio(settings.fotos_dir)
    return None


def cifrador_pin(settings: Settings) -> CifradorPin | None:
    """REQ002: con ``RMA_PIN_CLAVE``, esa clave; sin ella, solo en modo
    ``demo`` (desarrollo y pruebas) la clave de demostracion local."""
    if settings.pin_clave is not None:
        return CifradorPin.desde_base64(settings.pin_clave.get_secret_value())
    if settings.auth_modo == "demo":
        return CifradorPin.de_demostracion()
    return None


def _acceso(settings: Settings) -> dict:
    """VAL-37: lo que el contexto necesita para administrar cuentas."""
    cuentas = None
    real = settings.auth_modo == "supabase"
    clave = settings.auth_supabase_secret_key
    if real and clave and settings.auth_supabase_url:
        cuentas = CuentasSupabase(settings.auth_supabase_url, clave)
    return {
        "cuentas": cuentas,
        "acceso_real": real,
        "politica_temporal": PoliticaTemporal(
            fija=settings.contrasena_temporal_fija
            and settings.entorno == "uat",
            vigencia=timedelta(hours=settings.contrasena_temporal_horas),
        ),
        "dominio_usuarios": settings.auth_dominio_usuarios,
    }


def _contexto_postgres(settings: Settings) -> ApplicationContext:
    """B4: la app entera sobre PostgreSQL, sin modo mixto ni fallback.

    Un servidor remoto (Supabase) solo con ``RMA_DB_REMOTO_HABILITADO``
    (E8), con TLS ``verify-full``. Una sola unidad de trabajo por pool,
    compartida por todos los repositories (QA-E3-4). Si la base no
    responde, la app no arranca (nunca cae a JSON). Los datos de
    dominio -Ordenes, catalogos, acciones, modelos tecnicos y la copia
    del catalogo de Ventas (bloque C)- van a la base; las fotos
    conservan su almacenamiento propio.
    """
    from app.storage.postgres.acciones import PostgresRegistroDeAcciones
    from app.storage.postgres.catalogo_equipos import (
        PostgresCatalogoEquiposRepository,
    )
    from app.storage.postgres.catalogos import PostgresCatalogosRepository
    from app.storage.postgres.compras import PostgresComprasRepository
    from app.storage.postgres.conciliaciones import (
        PostgresConciliacionesRepository,
    )
    from app.storage.postgres.conexion import HOSTS_LOCALES, servidor_unico
    from app.storage.postgres.configuracion import (
        PostgresConfiguracionRepository,
    )
    from app.storage.postgres.consentimientos import (
        PostgresConsentimientosRepository,
    )
    from app.storage.postgres.equivalencias_modelo import (
        PostgresEquivalenciasModeloRepository,
    )
    from app.storage.postgres.firmas import PostgresFirmasRepository
    from app.storage.postgres.lotes import PostgresLotesRepository
    from app.storage.postgres.modelos_equipo import (
        PostgresModelosEquipoRepository,
    )
    from app.storage.postgres.operativa import (
        PostgresConfiguracionOperativa,
    )
    from app.storage.postgres.ordenes import PostgresOrdenReparacionRepository
    from app.storage.postgres.pines import PostgresPinesRepository
    from app.storage.postgres.productos_rt import (
        PostgresProductosRtRepository,
    )
    from app.storage.postgres.reclamos import PostgresReclamosRepository
    from app.storage.postgres.reporting import PostgresReportesRepository
    from app.storage.postgres.transaccion import (
        UnidadDeTrabajoPostgres,
        abrir_pool,
        cerrar_pool,
    )
    from app.storage.postgres.usuarios import PostgresUsuariosRepository

    configuracion = configuracion_postgres(settings)
    ajustes = ajustes_postgres(settings)
    remoto = (
        servidor_unico(configuracion.conninfo.get_secret_value())
        not in HOSTS_LOCALES
    )
    if remoto and not settings.db_remoto_habilitado:
        raise ConfiguracionPersistenciaError(
            "RMA_PERSISTENCIA=postgres solo arranca contra un servidor "
            "local: la conexion remota (Supabase) exige "
            "RMA_DB_REMOTO_HABILITADO=true (E8)."
        )
    pool = abrir_pool(configuracion, ajustes)
    try:
        pool.wait(timeout=ajustes.pool_espera_s)
    except Exception:
        cerrar_pool(pool)
        raise ConfiguracionPersistenciaError(
            "No se pudo conectar a PostgreSQL: la app no arranca sin su "
            "base (no hay fallback a JSON)."
        ) from None
    unidad = UnidadDeTrabajoPostgres(pool, ajustes)
    return ApplicationContext(
        ordenes=PostgresOrdenReparacionRepository(unidad),
        catalogos=PostgresCatalogosRepository(unidad),
        zona_horaria=timezone(timedelta(hours=settings.utc_offset_horas)),
        fotos=_almacen_de_fotos(settings),
        limitador_personas=LimitadorConsultas(
            intervalo_minimo=settings.consulta_dni_intervalo_s,
            maximo_por_minuto=settings.consulta_dni_max_por_minuto,
        ),
        # Bloque C: la copia del catalogo de Ventas en la base (antes, un
        # archivo efimero del contenedor).
        catalogo_equipos=PostgresCatalogoEquiposRepository(unidad),
        proveedor_catalogo=construir_proveedor_catalogo(settings),
        filtro_catalogo=filtro_catalogo(settings),
        reserva_sincronizacion=timedelta(
            seconds=settings.sincronizacion_reserva_s
        ),
        campo_tipo_equipo=settings.tipo_equipo_campo or None,
        modelos_equipo=PostgresModelosEquipoRepository(unidad),
        unidad_de_trabajo=unidad,
        acciones=PostgresRegistroDeAcciones(unidad),
        configuracion=PostgresConfiguracionRepository(unidad),
        reclamos=PostgresReclamosRepository(unidad),
        operativa=PostgresConfiguracionOperativa(unidad),
        consentimientos=PostgresConsentimientosRepository(unidad),
        firmas=PostgresFirmasRepository(unidad),
        lotes=PostgresLotesRepository(unidad),
        compras=PostgresComprasRepository(unidad),
        conciliaciones=PostgresConciliacionesRepository(unidad),
        reportes=PostgresReportesRepository(unidad),
        # Reparacion RT: la copia de Productos de Gestion RT en la base.
        productos_rt=PostgresProductosRtRepository(unidad),
        equivalencias_modelo=PostgresEquivalenciasModeloRepository(unidad),
        proveedor_productos_rt=construir_proveedor_productos_rt(settings),
        reglas_productos_rt=reglas_productos_rt(settings),
        antiguedad_aviso_productos_rt=timedelta(
            hours=settings.productos_rt_antiguedad_aviso_h
        ),
        usuarios=PostgresUsuariosRepository(unidad),
        pines=PostgresPinesRepository(unidad),
        cifrador_pin=cifrador_pin(settings),
        **_acceso(settings),
        cerrar=lambda: cerrar_pool(pool),
    )


def reglas_productos_rt(settings: Settings) -> ReglasProductosRt:
    """Las reglas de la copia de Productos RT (``RMA_PRODUCTOS_RT_*``)."""
    return ReglasProductosRt(
        estado=settings.productos_rt_estado.strip(),
        sedes=tuple(
            s.strip() for s in settings.productos_rt_sedes if s.strip()
        ),
        umbral_desaparicion=settings.productos_rt_umbral_desaparicion,
        minimo_proteccion=settings.productos_rt_minimo_proteccion,
    )


def construir_contexto(settings: Settings) -> ApplicationContext:
    """Arma el contexto con la persistencia configurada.

    JSON (por defecto): los directorios salen de ``RMA_DATA_DIR``; los
    repositories los crean si faltan.
    """
    if settings.persistencia == "postgres":
        return _contexto_postgres(settings)
    return ApplicationContext(
        ordenes=JsonOrdenReparacionRepository(settings.ordenes_dir),
        catalogos=JsonCatalogosRepository(settings.catalogos_dir),
        zona_horaria=timezone(timedelta(hours=settings.utc_offset_horas)),
        fotos=_almacen_de_fotos(settings),
        limitador_personas=LimitadorConsultas(
            intervalo_minimo=settings.consulta_dni_intervalo_s,
            maximo_por_minuto=settings.consulta_dni_max_por_minuto,
        ),
        catalogo_equipos=JsonCatalogoEquiposRepository(
            settings.catalogo_equipos_dir
        ),
        proveedor_catalogo=construir_proveedor_catalogo(settings),
        filtro_catalogo=filtro_catalogo(settings),
        reserva_sincronizacion=timedelta(
            seconds=settings.sincronizacion_reserva_s
        ),
        campo_tipo_equipo=settings.tipo_equipo_campo or None,
        modelos_equipo=JsonModelosEquipoRepository(
            settings.modelos_equipo_archivo
        ),
        reclamos=JsonReclamosRepository(settings.data_dir / "reclamos"),
        consentimientos=JsonConsentimientosRepository(
            settings.data_dir / "consentimientos"
        ),
        firmas=JsonFirmasRepository(settings.data_dir / "firmas"),
        lotes=JsonLotesRepository(settings.data_dir / "lotes"),
        pines=JsonPinesRepository(settings.data_dir / "pines"),
        cifrador_pin=cifrador_pin(settings),
        **_acceso(settings),
    )
