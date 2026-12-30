"""Punto de entrada de la aplicacion FastAPI del MVP.

Se limita a construir la app, configurar CORS para el frontend Vite,
montar el contexto de aplicacion y registrar los routers.

El ``ApplicationContext`` se arma una sola vez, desde ``Settings``, y
queda en ``app.state``. Un test que quiera otro directorio de datos
solo tiene que llamar a ``create_app(Settings(data_dir=tmp_path))``.
"""

import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api import (
    catalogo_equipos,
    catalogos,
    clientes,
    compras,
    comunicaciones,
    conciliacion_inventario,
    configuracion,
    consultas_operativas,
    firmas,
    health,
    identidad,
    importacion_precios,
    inventario,
    mantenimiento,
    modelos_equipo,
    ordenes,
    pin_desbloqueo,
    productos_rt,
    reclamos,
    reportes,
    seguridad,
    trabajo,
    usuarios,
)
from app.api.errores import registrar_manejadores_de_error
from app.api.seguridad import (
    Autenticacion,
    exigir_identidad,
    registrar_manejadores_de_seguridad,
)
from app.application import construir_contexto
from app.core.autenticacion import (
    VerificadorDeTokens,
    exigir_modo_seguro,
    exigir_politica_contrasenas,
    obtener_clave_jwks,
    parametros_de,
)
from app.core.config import Settings, get_settings
from app.domain.politicas import configurar_autorizacion_automatica
from app.services import permisos
from app.services.edicion_administrativa import (
    configurar_edicion_administrativa,
)
from app.services.reclasificacion import configurar_reclasificacion


@asynccontextmanager
async def _ciclo_de_vida(application: FastAPI):
    """B4: al apagar, el pool de PostgreSQL se cierra despues de que
    terminan los pedidos en curso."""
    yield
    cerrar = getattr(application.state.contexto, "cerrar", None)
    if cerrar is not None:
        cerrar()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construye y configura la instancia de FastAPI."""
    settings = settings or get_settings()
    # Contingencia de REQ023 y P-50 (16.13): interruptores funcionales.
    configurar_edicion_administrativa(settings.edicion_administrativa)
    configurar_autorizacion_automatica(settings.autorizacion_automatica)
    configurar_reclasificacion(settings.reclasificacion)

    # La documentacion interactiva (/docs, /redoc, /openapi.json) solo en
    # desarrollo local: con autenticacion real (UAT y produccion) no se
    # publica el mapa de la API.
    documentacion = settings.auth_modo == "demo"
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=_ciclo_de_vida,
        docs_url="/docs" if documentacion else None,
        redoc_url="/redoc" if documentacion else None,
        openapi_url="/openapi.json" if documentacion else None,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        # REQ027: la impresion avisa si el PIN existe pero no se pudo leer.
        expose_headers=["X-Aviso-Pin"],
    )
    # Respuestas comprimidas si el navegador las acepta: el catalogo de
    # equipos del alta pesa ~150 KB en JSON y ~7 KB comprimido. Las
    # imagenes (fotos) ya vienen comprimidas y Starlette no las toca.
    application.add_middleware(GZipMiddleware, minimum_size=1000)

    application.state.settings = settings
    application.state.contexto = construir_contexto(settings)
    try:
        application.state.autenticacion = construir_autenticacion(settings)
    except Exception:
        cerrar = getattr(application.state.contexto, "cerrar", None)
        if cerrar is not None:
            cerrar()
        raise

    registrar_manejadores_de_error(application)
    registrar_manejadores_de_seguridad(application)

    @application.middleware("http")
    async def _politica_de_permisos(request, call_next):
        """Los permisos configurados rigen en todo el pedido (DC08).

        Se leen de la base la primera vez que el pedido evalua un permiso,
        y una sola vez; sin PostgreSQL rigen los predeterminados.
        """
        repositorio = getattr(
            request.app.state.contexto, "configuracion", None
        )
        if repositorio is None:
            return await call_next(request)
        token = permisos.fijar_politica(repositorio.leer_permisos)
        try:
            return await call_next(request)
        finally:
            permisos.restablecer_politica(token)

    # ``/health`` es publico; todo lo demas pasa por la sesion.
    application.include_router(health.router)
    protegido = [Depends(exigir_identidad)]
    for modulo in (
        seguridad,
        catalogos,
        catalogo_equipos,
        modelos_equipo,
        clientes,
        ordenes,
        pin_desbloqueo,
        conciliacion_inventario,
        inventario,
        trabajo,
        mantenimiento,
        consultas_operativas,
        reportes,
        configuracion,
        importacion_precios,
        reclamos,
        comunicaciones,
        firmas,
        identidad,
        compras,
        productos_rt,
        usuarios,
    ):
        application.include_router(modulo.router, dependencies=protegido)

    return application


def construir_autenticacion(
    settings: Settings, entorno: dict[str, str] | None = None
) -> Autenticacion:
    """``demo`` sin verificador; ``supabase`` con las claves del proyecto.

    Falla al arrancar si el modo no es seguro para el entorno (Cloud Run
    o base remota en ``demo``) o si falta configuracion.
    """
    exigir_modo_seguro(
        settings, dict(os.environ) if entorno is None else entorno
    )
    exigir_politica_contrasenas(settings)
    if settings.auth_modo == "demo":
        return Autenticacion(None)
    parametros = parametros_de(settings)
    return Autenticacion(
        VerificadorDeTokens(
            parametros, obtener_clave_jwks(parametros.url_claves)
        )
    )


app = create_app()
