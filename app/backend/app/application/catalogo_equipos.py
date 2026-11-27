"""Catalogo de equipos de Gestion de Ventas.

    sincronizar_catalogo_equipos  lee el origen configurado y actualiza la
                                  copia (manual; Administracion o
                                  Coordinacion RMA)
    estado_catalogo_equipos       ultima sincronizacion y que hay en la copia
    catalogo_para_seleccion       el arbol del selector del alta
    equipo_desde_catalogo         completa el Equipo con el producto elegido

La sincronizacion habla con el origen SOLO a traves de
``ProveedorCatalogo``: no sabe si es Google Sheets, un CSV o una base de
datos. El ciclo (reserva entre instancias, lectura fuera de la
transaccion, aplicacion atomica, intentos fallidos registrados) es el del
motor comun ``application.sincronizacion_origen``. Si el origen falla o
responde algo no confiable, el intento queda registrado y la copia no
cambia (sigue la de la ultima sincronizacion exitosa). El alta de una
Orden nunca consulta el origen: lee la copia.
"""

from dataclasses import dataclass
from datetime import timedelta

from app.domain.models import (
    Equipo,
    ReservaSincronizacion,
    ResultadoSincronizacion,
    SincronizacionCatalogo,
    Usuario,
)
from app.integraciones.catalogo import LecturaCatalogo, ProveedorCatalogo
from app.repositories import CatalogoEquiposRepository
from app.services import (
    CAMPOS_COMERCIALES,
    ROLES_SINCRONIZACION_CATALOGO,
    CatalogoRechazadoError,
    OpcionModelo,
    PrecondicionInvalidaError,
    equipo_carga_manual,
    equipo_con_modelo,
    equipo_con_producto,
    fusionar_catalogo,
    modelo_elegible,
    opciones_de_seleccion,
    producto_elegible,
    validar_alguno_de,
    validar_informados,
)

from .contexto import ApplicationContext
from .sincronizacion_origen import ejecutar_sincronizacion


def _copia(contexto: ApplicationContext) -> CatalogoEquiposRepository:
    if contexto.catalogo_equipos is None:
        raise PrecondicionInvalidaError(
            "El catálogo de equipos no está habilitado en este entorno."
        )
    return contexto.catalogo_equipos


def sincronizar_catalogo_equipos(
    contexto: ApplicationContext, *, usuario_id: str
) -> SincronizacionCatalogo:
    """Actualiza la copia desde el origen y registra el resultado.

    Lanza ``CatalogoOrigenNoDisponibleError`` (no se pudo leer) o
    ``CatalogoRechazadoError`` (datos no confiables) DESPUES de registrar
    el intento; en los dos casos la copia queda como estaba. Con otra
    sincronizacion en curso, ``SincronizacionEnCursoError``.
    """
    if contexto.unidad_de_trabajo.en_curso():
        # La reserva se confirma sola y el origen se lee fuera de toda
        # transaccion: dentro de una, la reserva no se veria desde otras
        # instancias y un intento fallido se revertiria.
        raise RuntimeError(
            "La sincronización no puede correr dentro de una transacción."
        )
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    validar_alguno_de(usuario, ROLES_SINCRONIZACION_CATALOGO)
    copia = _copia(contexto)
    proveedor = contexto.proveedor_catalogo
    if proveedor is None:
        raise PrecondicionInvalidaError(
            "No hay un origen del catálogo configurado "
            "(RMA_CATALOGO_ORIGEN): no se puede sincronizar."
        )
    resultado = ejecutar_sincronizacion(
        _CopiaCatalogoVentas(contexto, copia, proveedor, usuario),
        duracion=contexto.reserva_sincronizacion,
    )
    # DEC-AJ-36: equivalencias de los productos con el catalogo maestro.
    from .equivalencias_modelo import proponer_tras_sincronizar

    proponer_tras_sincronizar(contexto, usuario.id)
    return resultado


class _CopiaCatalogoVentas:
    """El catalogo de Ventas como ``CopiaSincronizable``."""

    mensaje_en_curso = "Ya hay una sincronización del catálogo en curso."
    rechazos = (CatalogoRechazadoError,)

    def __init__(
        self,
        contexto: ApplicationContext,
        repositorio: CatalogoEquiposRepository,
        proveedor: ProveedorCatalogo,
        usuario: Usuario,
    ) -> None:
        self._contexto = contexto
        self._repositorio = repositorio
        self._proveedor = proveedor
        self._usuario = usuario

    def rechazo(self, mensaje: str) -> Exception:
        return CatalogoRechazadoError(mensaje)

    def reservar(
        self, *, id: str, propietario: str, duracion: timedelta
    ) -> ReservaSincronizacion:
        return self._repositorio.reservar_sincronizacion(
            id=id,
            usuario_id=self._usuario.id,
            origen=self._proveedor.descripcion,
            filtro=self._contexto.filtro_catalogo.descripcion,
            duracion=duracion,
            propietario=propietario,
        )

    def leer(self) -> LecturaCatalogo:
        return self._proveedor.leer(self._contexto.filtro_catalogo)

    def validar(self, lectura: LecturaCatalogo) -> None:
        validar_informados(lectura.productos)

    def aplicar(
        self, reserva: ReservaSincronizacion, lectura: LecturaCatalogo
    ) -> SincronizacionCatalogo:
        fusion = fusionar_catalogo(
            self._repositorio.listar_productos(),
            lectura.productos,
            fecha=reserva.iniciada_en,
        )
        sincronizacion = SincronizacionCatalogo(
            **self._base(reserva),
            resultado=ResultadoSincronizacion.EXITOSA,
            leidos=lectura.leidos,
            filtrados=lectura.filtrados,
            descartados=lectura.descartados,
            nuevos=fusion.nuevos,
            actualizados=fusion.actualizados,
            sin_cambios=fusion.sin_cambios,
            reactivados=fusion.reactivados,
            dados_de_baja=fusion.dados_de_baja,
            vigentes=fusion.vigentes,
            elegibles=fusion.elegibles,
        )
        self._repositorio.aplicar_sincronizacion(
            sincronizacion, fusion.productos, reserva
        )
        return sincronizacion

    def finalizar(
        self,
        reserva: ReservaSincronizacion,
        resultado: ResultadoSincronizacion,
        mensaje: str,
        lectura: LecturaCatalogo | None,
    ) -> None:
        self._repositorio.registrar_sincronizacion(
            SincronizacionCatalogo(
                **self._base(reserva),
                resultado=resultado,
                mensaje=mensaje,
                leidos=lectura.leidos if lectura else 0,
                filtrados=lectura.filtrados if lectura else 0,
                descartados=lectura.descartados if lectura else 0,
            ),
            reserva,
        )

    def _base(self, reserva: ReservaSincronizacion) -> dict:
        return {
            "id": reserva.id,
            "usuario_id": reserva.usuario_id,
            "origen": reserva.origen,
            "filtro": reserva.filtro,
            "iniciada_en": reserva.iniciada_en,
            "finalizada_en": max(self._contexto.ahora(), reserva.iniciada_en),
        }


@dataclass(frozen=True)
class EstadoCatalogoEquipos:
    habilitado: bool
    # Hay un origen configurado (se puede sincronizar).
    sincronizable: bool
    origen: str | None
    filtro: str
    ultima: SincronizacionCatalogo | None
    ultima_exitosa: SincronizacionCatalogo | None
    vigentes: int
    elegibles: int


def estado_catalogo_equipos(
    contexto: ApplicationContext,
) -> EstadoCatalogoEquipos:
    """Que hay en la copia y como termino la ultima sincronizacion."""
    copia = contexto.catalogo_equipos
    with contexto.lectura():
        sincronizaciones = copia.listar_sincronizaciones() if copia else []
        productos = copia.listar_productos() if copia else []
    return _estado(contexto, sincronizaciones, productos)


def catalogo_con_estado(
    contexto: ApplicationContext,
) -> tuple[EstadoCatalogoEquipos, tuple[OpcionModelo, ...]]:
    """El estado y el arbol del selector, de UNA lectura consistente (un
    solo instante y un solo viaje por consulta en PostgreSQL)."""
    copia = contexto.catalogo_equipos
    with contexto.lectura():
        sincronizaciones = copia.listar_sincronizaciones() if copia else []
        productos = copia.listar_productos() if copia else []
    return (
        _estado(contexto, sincronizaciones, productos),
        opciones_de_seleccion(productos) if copia else (),
    )


def _estado(contexto, sincronizaciones, productos) -> EstadoCatalogoEquipos:
    proveedor = contexto.proveedor_catalogo
    copia = contexto.catalogo_equipos
    exitosas = [
        registro
        for registro in sincronizaciones
        if registro.resultado == ResultadoSincronizacion.EXITOSA
    ]
    return EstadoCatalogoEquipos(
        habilitado=copia is not None,
        sincronizable=copia is not None and proveedor is not None,
        origen=proveedor.descripcion if proveedor else None,
        filtro=contexto.filtro_catalogo.descripcion,
        ultima=sincronizaciones[-1] if sincronizaciones else None,
        ultima_exitosa=exitosas[-1] if exitosas else None,
        vigentes=sum(1 for producto in productos if producto.vigente),
        elegibles=sum(1 for producto in productos if producto.elegible),
    )


def catalogo_para_seleccion(
    contexto: ApplicationContext,
) -> tuple[OpcionModelo, ...]:
    """Modelo -> Variante -> Capacidad -> Color, de la copia local."""
    copia = contexto.catalogo_equipos
    if copia is None:
        return ()
    return opciones_de_seleccion(copia.listar_productos())


def equipo_desde_catalogo(
    contexto: ApplicationContext,
    equipo: Equipo,
    *,
    actual: Equipo | None = None,
) -> Equipo:
    """El Equipo con su marca, modelo y variante resueltos.

    Con ``modelo_tecnico_id`` (el alta y la correccion de hoy): los del
    modelo del catalogo tecnico, no los que mando la pantalla; el color es
    el que se cargo. Si es el mismo modelo que ya tenia la Orden
    (``actual``), se conserva su copia: corregir el IMEI no depende de que
    el modelo siga activo.

    Con ``tipo_producto_id`` (Ordenes anteriores): los del producto de la
    copia del catalogo de Ventas, o los que ya tenia la Orden si es el
    mismo producto. Sin ninguno de los dos: carga manual.
    """
    modelo_id = (equipo.modelo_tecnico_id or "").strip()
    if modelo_id:
        if actual is not None and actual.modelo_tecnico_id == modelo_id:
            return equipo.model_copy(
                update={
                    "modelo_tecnico_id": modelo_id,
                    "marca": actual.marca,
                    "modelo": actual.modelo,
                    "variante": actual.variante,
                    "tipo_producto_id": None,
                    "capacidad": None,
                }
            )
        modelos = contexto.modelos_equipo
        modelo = modelo_elegible(
            modelos.obtener_modelo(modelo_id) if modelos else None, modelo_id
        )
        return equipo_con_modelo(equipo, modelo)
    tipo_id = (equipo.tipo_producto_id or "").strip()
    if not tipo_id:
        return equipo_carga_manual(equipo)
    if actual is not None and actual.tipo_producto_id == tipo_id:
        return equipo.model_copy(
            update={
                campo: getattr(actual, campo) for campo in CAMPOS_COMERCIALES
            }
        )
    copia = contexto.catalogo_equipos
    producto = producto_elegible(
        copia.obtener_producto(tipo_id) if copia else None, tipo_id
    )
    return equipo_con_producto(equipo, producto)
