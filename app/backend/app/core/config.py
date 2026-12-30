"""Configuracion tecnica transversal del backend MVP.

Parametrizable por variables de entorno con prefijo ``RMA_`` (por
ejemplo ``RMA_CORS_ALLOW_ORIGINS`` o ``RMA_DATA_DIR``). No contiene
reglas de negocio.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# ``app/backend/data``: el directorio versionado con los catalogos DEMO
# y las Ordenes de desarrollo local.
DATA_DIR_POR_DEFECTO = Path(__file__).resolve().parents[2] / "data"

# El catalogo tecnico de modelos de equipo, versionado con el codigo.
MODELOS_EQUIPO_POR_DEFECTO = (
    Path(__file__).resolve().parents[1] / "datos" / "modelos_equipo.json"
)

# Raiz publica de Supabase (Supabase Root 2021 CA), copia de
# ``supabase/certs/supabase-ca.crt``. Viaja con el codigo para validar el
# TLS contra el pooler sin depender de las CA del sistema.
CA_POSTGRES_POR_DEFECTO = (
    Path(__file__).resolve().parents[1] / "datos" / "supabase-ca.crt"
)


class Settings(BaseSettings):
    """Ajustes de la aplicacion, con valores por defecto de desarrollo."""

    model_config = SettingsConfigDict(
        env_prefix="RMA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Rosario Tecno RMA API"
    app_version: str = "0.1.0"

    # Origenes permitidos para el frontend Vite en desarrollo local.
    cors_allow_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Raiz del almacenamiento JSON. Debajo cuelgan ``ordenes/`` y
    # ``catalogs/``. Los tests siempre apuntan a un ``tmp_path``, nunca
    # a este default, para no tocar los JSON DEMO versionados.
    data_dir: Path = DATA_DIR_POR_DEFECTO

    # Desfasaje horario del negocio respecto de UTC, en horas. Las fechas
    # se guardan en UTC; este valor solo fija el dia calendario local (por
    # ejemplo, el vencimiento de una garantia). Argentina: -3, sin horario
    # de verano. Fijo a proposito: no depende de la base de zonas horarias
    # del sistema operativo.
    utc_offset_horas: int = -3

    # Fotos del equipo (UAT-010). En Cloud Run: un bucket PRIVADO de
    # Cloud Storage (``RMA_FOTOS_BUCKET``). ``RMA_FOTOS_DIR`` es solo para
    # desarrollo local. Sin ninguno de los dos, las fotos estan
    # deshabilitadas: nunca se guardan en el disco efimero del servidor.
    fotos_bucket: str | None = None
    fotos_dir: Path | None = None

    # Consulta externa de datos por DNI: limites (solo si hay una fuente
    # autorizada configurada; hoy ninguna).
    consulta_dni_intervalo_s: float = 2.0
    consulta_dni_max_por_minuto: int = 10

    # Catalogo de equipos de Gestion de Ventas. RMA guarda una copia y la
    # actualiza a pedido (sincronizacion manual); el alta de una Orden
    # nunca consulta el origen. Toda la configuracion del origen esta aca
    # y la traduce a un adaptador ``integraciones.catalogo.configuracion``.
    #   ninguno        sin origen: no se sincroniza
    #   google_sheets  la hoja de Ventas (solo lectura)
    #   archivo        un CSV con las mismas columnas (desarrollo)
    catalogo_origen: Literal["ninguno", "google_sheets", "archivo"] = "ninguno"
    # Que parte del catalogo se copia (``tp_subcat_1``).
    catalogo_subcategorias: list[str] = ["IPHONE USADOS"]
    # Marca por ``tp_categoria`` (Ventas no tiene columna de marca). Una
    # categoria sin marca deja sus productos fuera del selector.
    catalogo_marcas: dict[str, str] = {"IPHONE": "Apple"}
    catalogo_sheets_planilla: str | None = None
    catalogo_sheets_hoja: str = "raw_TipoProducto"
    # cloud_run: la identidad del servicio (o, con ``cuenta``, la cuenta
    # que esa identidad impersona). gcloud: solo desarrollo local.
    catalogo_sheets_credencial: Literal["cloud_run", "gcloud"] = "cloud_run"
    catalogo_sheets_cuenta: str | None = None
    catalogo_archivo: Path | None = None
    catalogo_timeout_s: float = 30.0
    # Cuanto dura la reserva de una sincronizacion de una copia de un origen
    # externo (catalogo de Ventas; despues, Productos RT). Pasado ese tiempo
    # sin terminar (instancia apagada a mitad), la siguiente la marca
    # INTERRUMPIDA. La base no admite mas de una hora.
    sincronizacion_reserva_s: int = Field(default=600, ge=10, le=3600)

    # Reparacion RT (DEC-RT-01 a 07): copia de consulta de los Productos de
    # Gestion RT en reparacion, sincronizada a pedido (Administracion). Solo
    # lectura de Gestion RT; ver ``integraciones.gestion_rt.configuracion``.
    # En el UAT, la planilla es una de PRUEBA con filas ficticias.
    productos_rt_origen: Literal["ninguno", "google_sheets", "archivo"] = (
        "ninguno"
    )
    productos_rt_planilla: str | None = None
    productos_rt_gid: int | None = Field(default=None, ge=0)
    productos_rt_archivo: Path | None = None
    # TipoProducto en modo archivo; sin el, ``catalogo_archivo``.
    productos_rt_tipos_archivo: Path | None = None
    # Planilla y hoja de TipoProducto para Productos RT (google_sheets). Por
    # defecto, las del catalogo de Ventas. En el UAT apuntan a la hoja de
    # TipoProducto FICTICIA de la planilla de prueba: los productos de prueba
    # se leen con sus tipos de prueba, sin mezclarse con el catalogo real.
    productos_rt_tipos_planilla: str | None = None
    productos_rt_tipos_hoja: str | None = None
    # ``producto_status`` de los productos en reparacion: comparacion exacta
    # sin espacios al borde (otras variantes se informan como aviso).
    productos_rt_estado: str = "Reparacion"
    # Sedes confirmadas; otra se guarda igual y se informa.
    productos_rt_sedes: list[str] = [
        "Alippi",
        "Centro",
        "eCommerce",
        "Fisherton",
        "RMA",
    ]
    # Proteccion contra una lectura truncada: si desaparece mas de esta
    # fraccion de los productos presentes, la sincronizacion se rechaza.
    # Solo con al menos ``productos_rt_minimo_proteccion`` presentes.
    productos_rt_umbral_desaparicion: float = Field(default=0.5, gt=0, le=1)
    productos_rt_minimo_proteccion: int = Field(default=10, ge=1)
    # Aviso de copia antigua (sin sincronizacion automatica, DEC-RT-05).
    productos_rt_antiguedad_aviso_h: int = Field(default=24, ge=1)
    # DC12: que columna del catalogo de Ventas es el Tipo de Equipo del
    # checklist. Vacia (por defecto): no esta definido y no se copian
    # tipos. Negocio no confirmo todavia cual corresponde (ninguna equivale
    # sin ambiguedad: ver traceability/discrepancias-baseline-v1.4.md).
    tipo_equipo_campo: Literal["", "tp_categoria", "tp_subcat_1", "tp_gp"] = ""

    # Catalogo tecnico de modelos de equipo (propio de RMA). Viaja con el
    # codigo; los tests pueden apuntar a otro archivo.
    modelos_equipo_archivo: Path = MODELOS_EQUIPO_POR_DEFECTO

    # Persistencia de Ordenes, catalogos e inventario. ``json`` (por
    # defecto) usa ``RMA_DATA_DIR``. ``postgres`` se prepara por etapas
    # (``app.storage.postgres``): por ahora solo se valida su
    # configuracion y el arranque se detiene con un error explicito.
    persistencia: Literal["json", "postgres"] = "json"
    # Cadena de conexion de PostgreSQL (``postgresql://...``). En Cloud
    # Run llega desde Secret Manager. Nunca se versiona ni se escribe en
    # mensajes o logs: ``SecretStr`` la oculta en ``repr``.
    database_url: SecretStr | None = None
    # E8: conectar a un PostgreSQL remoto (Supabase) exige habilitarlo
    # explicitamente; por defecto solo se acepta un servidor local.
    db_remoto_habilitado: bool = False
    # Contingencia de REQ023 y P-50 (DEC-AJ-99, 16.13; DEC-AJ-98): apagar
    # una funcion sin revertir migraciones. Con ``False`` la revision sigue
    # leyendo todo lo registrado (ediciones, correcciones, autorizaciones
    # AUTOMATICA) pero no genera registros nuevos de ese tipo.
    edicion_administrativa: bool = True
    autorizacion_automatica: bool = True
    # Contingencia del despliegue conjunto (REQ025, DEC-AJ-101): con
    # ``False`` no se reclasifican Ordenes; las reclasificadas se leen igual.
    reclasificacion: bool = True
    # CA con que se valida el certificado (``verify-full``) de un
    # servidor remoto.
    db_sslrootcert: Path = CA_POSTGRES_POR_DEFECTO
    # Pool de conexiones: minimo abierto, maximo y cuanto espera un
    # comando por una conexion libre antes de responder 503.
    db_pool_min: int = 1
    db_pool_max: int = 4
    db_pool_espera_s: float = 5.0
    # Una conexion ociosa mas tiempo que esto se cierra (E3, provisorio:
    # se ajusta con mediciones desde Cloud Run).
    db_pool_max_idle_s: float = 300.0
    # Limites de cada transaccion (``SET LOCAL``): esperar un bloqueo y
    # ejecutar una sentencia. No pasan a la transaccion siguiente.
    db_lock_timeout_ms: int = 5000
    db_statement_timeout_ms: int = 15000

    # Autenticacion. ``demo``: sin login real, solo desarrollo local y
    # tests (la API confia en el ``usuario_id`` que recibe). ``supabase``:
    # cada pedido trae el token de Supabase Auth, que se verifica aca con
    # las claves publicas del proyecto (JWKS); la identidad sale de
    # ``rma.usuario.auth_user_id`` y los roles, de PostgreSQL. Cloud Run
    # o una base remota exigen ``supabase``: no hay fallback a ``demo``.
    auth_modo: Literal["demo", "supabase"] = "demo"
    # URL del proyecto (``https://<ref>.supabase.co``): de ella salen el
    # emisor (``/auth/v1``) y las claves (``/auth/v1/.well-known/jwks.json``).
    auth_supabase_url: str | None = None
    auth_audiencia: str = "authenticated"
    # Solo firmas asimetricas: el backend no guarda ningun secreto.
    auth_algoritmos: list[str] = ["ES256"]
    # Tolerancia de reloj al validar ``exp``/``iat``, en segundos.
    auth_margen_reloj_s: int = 10

    # VAL-37: gestion de cuentas y contrasenas desde Configuracion. Con
    # ``supabase``, el backend crea cuentas y fija contrasenas con la API de
    # administracion de Supabase Auth: necesita la clave secreta del
    # proyecto (Secret Manager; nunca en el repositorio, el frontend ni los
    # logs: ``SecretStr``). Sin ella, la app arranca igual y esas funciones
    # responden 503 CUENTAS_NO_DISPONIBLES.
    auth_supabase_secret_key: SecretStr | None = None
    # REQ002 (DEC-AJ-85): clave AES-256 (32 bytes en base64) con que el
    # backend cifra el PIN de desbloqueo de los equipos. Secret Manager;
    # nunca en el repositorio, el frontend ni los logs. Sin ella (y con
    # sesion real), el PIN responde 503 PIN_NO_DISPONIBLE; en modo ``demo``
    # se usa una clave fija de demostracion local.
    pin_clave: SecretStr | None = None
    # Entorno declarado: habilita (o no) la contrasena temporal fija de UAT.
    entorno: Literal["desarrollo", "uat", "produccion"] = "desarrollo"
    # VAL-37: solo con ``entorno=uat`` la contrasena temporal del alta y del
    # restablecimiento es la fija de UAT (``123456``); en cualquier otro
    # entorno la app NO arranca con esto activo. Por defecto, temporal
    # aleatoria que se muestra una sola vez a Administracion.
    contrasena_temporal_fija: bool = False
    # Cuanto sirve una contrasena temporal antes de vencer (horas).
    contrasena_temporal_horas: int = Field(default=72, ge=1, le=720)
    # Dominio de las identidades internas de acceso
    # (``<usuario>@<dominio>``): el mismo que ``VITE_AUTH_DOMINIO_USUARIOS``
    # y ``RMA_DOMINIO_USUARIOS`` del script de cuentas.
    auth_dominio_usuarios: str = "usuarios.rma.invalid"

    @property
    def ordenes_dir(self) -> Path:
        """Directorio de las Ordenes persistidas."""
        return self.data_dir / "ordenes"

    @property
    def catalogos_dir(self) -> Path:
        """Directorio de los catalogos persistidos."""
        return self.data_dir / "catalogs"

    @property
    def catalogo_equipos_dir(self) -> Path:
        """Copia del catalogo de equipos de Ventas y sus sincronizaciones.

        Aparte de ``catalogs/`` (los catalogos DEMO versionados): la
        sincronizacion nunca los toca.
        """
        return self.data_dir / "catalogo_equipos"


@lru_cache
def get_settings() -> Settings:
    """Devuelve los ajustes cacheados para toda la vida del proceso."""
    return Settings()
