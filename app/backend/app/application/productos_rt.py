"""Reparacion RT, etapa 1: Productos de Gestion RT en reparacion.

    sincronizar_productos_rt   lee el origen y actualiza la copia (a pedido;
                               Administracion, DEC-RT-05)
    estado_productos_rt        de cuando son los datos y como termino el
                               ultimo intento
    listar_productos_rt        busqueda, filtros, paginas y coincidencias
    ficha_producto_rt          datos tecnicos y coincidencias sugeridas
    sincronizaciones_productos_rt  los ultimos intentos

La sincronizacion usa el motor comun del bloque C
(``application.sincronizacion_origen``): una sola por copia entre todas las
instancias, lectura fuera de toda transaccion, aplicacion atomica, y la
copia anterior intacta si el origen falla o no es confiable. Habla con el
origen solo a traves de ``ProveedorProductosRt``. Solo lectura de Gestion
RT: nada se escribe alla (DEC-RT-01).

Solo sobre PostgreSQL (como Compras): en el modo JSON la copia no existe y
la pantalla lo informa. Las coincidencias con Ordenes son sugerencias:
nunca un vinculo, una Orden activa ni historial (DEC-RT-03).
"""

from dataclasses import dataclass
from datetime import timedelta

from app.core.config import get_settings
from app.domain.models import (
    CoincidenciaSugerida,
    DatosRecepcion,
    Equipo,
    OrdenReparacion,
    ProductoRt,
    ReservaSincronizacion,
    ResultadoSincronizacion,
    SincronizacionProductosRt,
    Usuario,
)
from app.domain.models.productos_rt import OrdenVinculadaRt
from app.integraciones.gestion_rt import (
    LecturaProductosRt,
    ProveedorProductosRt,
)
from app.repositories.productos_rt import (
    FiltroProductosRt,
    PaginaProductosRt,
    ProductosRtRepository,
)
from app.services import (
    ConfirmacionRequeridaError,
    PrecondicionInvalidaError,
    nuevo_id,
    permisos,
    validar_alguno_de,
)
from app.services.productos_rt import (
    FusionProductosRt,
    ProductoRtNoEncontradoError,
    ProductosRtNoHabilitadoError,
    ProductosRtRechazadoError,
    fusionar_productos_rt,
    imei_utilizable,
    marca_de_producto,
)

from .contexto import ApplicationContext
from .sincronizacion_origen import ejecutar_sincronizacion

MENSAJE_SOLO_POSTGRES = (
    "Reparación RT funciona sobre la base PostgreSQL; en el modo JSON no "
    "está disponible."
)


def _copia(contexto: ApplicationContext) -> ProductosRtRepository:
    if contexto.productos_rt is None:
        raise ProductosRtNoHabilitadoError(MENSAJE_SOLO_POSTGRES)
    return contexto.productos_rt


def sincronizar_productos_rt(
    contexto: ApplicationContext, *, usuario_id: str
) -> SincronizacionProductosRt:
    """Actualiza la copia desde el origen y registra el resultado.

    Lanza ``ProductosRtOrigenNoDisponibleError`` (no se pudo leer) o
    ``ProductosRtRechazadoError`` (datos no confiables) DESPUES de
    registrar el intento; en los dos casos la copia queda como estaba. Con
    otra sincronizacion en curso, ``SincronizacionEnCursoError``.
    """
    if contexto.unidad_de_trabajo.en_curso():
        # La reserva se confirma sola y el origen se lee fuera de toda
        # transaccion (como el catalogo de Ventas).
        raise RuntimeError(
            "La sincronización no puede correr dentro de una transacción."
        )
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    validar_alguno_de(usuario, permisos.PRODUCTOS_RT_SINCRONIZAR)
    copia = _copia(contexto)
    proveedor = contexto.proveedor_productos_rt
    if proveedor is None:
        raise ProductosRtNoHabilitadoError(
            "No hay un origen de Productos RT configurado "
            "(RMA_PRODUCTOS_RT_ORIGEN): no se puede sincronizar."
        )
    resultado = ejecutar_sincronizacion(
        _CopiaProductosRt(contexto, copia, proveedor, usuario),
        duracion=contexto.reserva_sincronizacion,
    )
    # DEC-AJ-36: equivalencias de sus TipoProducto con el catalogo maestro.
    from .equivalencias_modelo import proponer_tras_sincronizar

    proponer_tras_sincronizar(contexto, usuario.id)
    return resultado


class _CopiaProductosRt:
    """Los Productos RT como ``CopiaSincronizable``.

    La fusion con la copia vigente se hace al VALIDAR: si la lectura no es
    confiable (una lectura truncada), el intento queda RECHAZADA y nada
    cambia. Entre validar y aplicar nadie mas escribe la copia: la reserva
    es de esta sincronizacion."""

    mensaje_en_curso = "Ya hay una sincronización de Productos RT en curso."
    rechazos = (ProductosRtRechazadoError,)

    def __init__(
        self,
        contexto: ApplicationContext,
        repositorio: ProductosRtRepository,
        proveedor: ProveedorProductosRt,
        usuario: Usuario,
    ) -> None:
        self._contexto = contexto
        self._repositorio = repositorio
        self._proveedor = proveedor
        self._usuario = usuario
        self._reserva: ReservaSincronizacion | None = None
        self._fusion: FusionProductosRt | None = None

    def rechazo(self, mensaje: str) -> Exception:
        return ProductosRtRechazadoError(mensaje)

    def reservar(
        self, *, id: str, propietario: str, duracion: timedelta
    ) -> ReservaSincronizacion:
        self._reserva = self._repositorio.reservar_sincronizacion(
            id=id,
            usuario_id=self._usuario.id,
            origen=self._proveedor.descripcion,
            filtro=self._contexto.reglas_productos_rt.descripcion,
            duracion=duracion,
            propietario=propietario,
        )
        return self._reserva

    def leer(self) -> LecturaProductosRt:
        return self._proveedor.leer()

    def validar(self, lectura: LecturaProductosRt) -> None:
        assert self._reserva is not None
        self._fusion = fusionar_productos_rt(
            self._repositorio.listar_productos(),
            lectura.filas,
            lectura.tipos,
            fecha=self._reserva.iniciada_en,
            reglas=self._contexto.reglas_productos_rt,
            leidos=lectura.leidos,
            descartados=lectura.descartados,
            faltantes=lectura.faltantes,
        )

    def aplicar(
        self, reserva: ReservaSincronizacion, lectura: LecturaProductosRt
    ) -> SincronizacionProductosRt:
        assert self._fusion is not None
        sincronizacion = SincronizacionProductosRt(
            **self._base(reserva),
            resultado=ResultadoSincronizacion.EXITOSA,
            contadores=self._fusion.contadores,
            avisos=list(self._fusion.avisos),
        )
        self._repositorio.aplicar_sincronizacion(
            sincronizacion, self._fusion.productos, reserva
        )
        return sincronizacion

    def finalizar(
        self,
        reserva: ReservaSincronizacion,
        resultado: ResultadoSincronizacion,
        mensaje: str,
        lectura: LecturaProductosRt | None,
    ) -> None:
        self._repositorio.registrar_sincronizacion(
            SincronizacionProductosRt(
                **self._base(reserva),
                resultado=resultado,
                mensaje=mensaje,
                contadores={
                    "leidos": lectura.leidos if lectura else 0,
                    "descartados": lectura.descartados if lectura else 0,
                },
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


# --- Consultas ----------------------------------------------------------


@dataclass(frozen=True)
class EstadoProductosRt:
    """De cuando son los datos (siempre visible) y el ultimo intento."""

    habilitado: bool
    # Hay un origen configurado (se puede sincronizar).
    sincronizable: bool
    origen: str | None
    filtro: str
    ultima: SincronizacionProductosRt | None
    ultima_exitosa: SincronizacionProductosRt | None
    # La ultima exitosa es mas vieja que el umbral (o nunca la hubo).
    desactualizada: bool
    antiguedad_aviso: timedelta


def _estado(
    contexto: ApplicationContext,
    ultima: SincronizacionProductosRt | None,
    ultima_exitosa: SincronizacionProductosRt | None,
) -> EstadoProductosRt:
    proveedor = contexto.proveedor_productos_rt
    habilitado = contexto.productos_rt is not None
    umbral = contexto.antiguedad_aviso_productos_rt
    desactualizada = habilitado and (
        ultima_exitosa is None
        or contexto.ahora() - ultima_exitosa.finalizada_en > umbral
    )
    return EstadoProductosRt(
        habilitado=habilitado,
        sincronizable=habilitado and proveedor is not None,
        origen=proveedor.descripcion if proveedor else None,
        filtro=contexto.reglas_productos_rt.descripcion,
        ultima=ultima,
        ultima_exitosa=ultima_exitosa,
        desactualizada=desactualizada,
        antiguedad_aviso=umbral,
    )


def _leer_estado(
    contexto: ApplicationContext, copia: ProductosRtRepository
) -> EstadoProductosRt:
    """Dentro de una lectura abierta por el llamador."""
    ultimas = copia.listar_sincronizaciones(limite=1)
    return _estado(
        contexto, ultimas[0] if ultimas else None, copia.ultima_exitosa()
    )


def estado_productos_rt(contexto: ApplicationContext) -> EstadoProductosRt:
    copia = contexto.productos_rt
    if copia is None:
        return _estado(contexto, None, None)
    with contexto.lectura():
        return _leer_estado(contexto, copia)


def listar_productos_rt(
    contexto: ApplicationContext, filtro: FiltroProductosRt
) -> tuple[EstadoProductosRt, PaginaProductosRt]:
    """El estado de la copia y una pagina del listado, de UNA lectura
    consistente. En el modo JSON: el estado (no habilitado) y nada mas."""
    copia = contexto.productos_rt
    if copia is None:
        return _estado(contexto, None, None), PaginaProductosRt((), 0, ())
    with contexto.lectura():
        return _leer_estado(contexto, copia), copia.buscar(filtro)


@dataclass(frozen=True)
class FichaProductoRt:
    estado: EstadoProductosRt
    producto: ProductoRt
    coincidencias: tuple[CoincidenciaSugerida, ...]
    vinculadas: tuple[OrdenVinculadaRt, ...] = ()
    # DEC-AJ-37: el modelo tecnico que tendra la Orden, o por que no.
    modelo_tecnico: dict | None = None


def ficha_producto_rt(
    contexto: ApplicationContext, producto_id: str
) -> FichaProductoRt:
    copia = _copia(contexto)
    with contexto.lectura():
        producto = copia.obtener_producto(producto_id)
        if producto is None:
            raise ProductoRtNoEncontradoError(
                f"No hay un producto {producto_id} en la copia de Gestión RT."
            )
        from .equivalencias_modelo import modelo_de_producto

        identificado = modelo_de_producto(contexto, producto.tipo_producto_id)
        return FichaProductoRt(
            estado=_leer_estado(contexto, copia),
            producto=producto,
            coincidencias=copia.coincidencias(producto_id),
            vinculadas=copia.vinculadas(producto_id),
            modelo_tecnico={
                "modelo_equipo_id": (
                    identificado.modelo.id if identificado.modelo else None
                ),
                "nombre": (
                    identificado.modelo.nombre if identificado.modelo else None
                ),
                "estado": (
                    identificado.equivalencia.estado.value
                    if identificado.equivalencia
                    else None
                ),
                "motivo": identificado.motivo,
            },
        )


def crear_orden_desde_producto_rt(
    contexto: ApplicationContext,
    *,
    producto_id: str,
    usuario_id: str,
    observacion: str | None = None,
    confirmado: bool = False,
    es_garantia: bool = False,
) -> OrdenReparacion:
    """VAL-09 (DEC-AJ-20): «+ Crear Orden de Reparacion» desde Equipos RT.

    Una Orden RT_INTERNO del cliente «Equipos RT» (sin Cliente externo,
    BR-REP-016), vinculada al producto (``producto_rt_id``), con su
    referencia (``producto_id``), su equipo (marca, modelo, capacidad y
    color de la copia) y su IMEI si es utilizable; si no, un identificador
    provisional (VAL-01), nunca un IMEI inventado. Solo pide la observacion,
    y desde VAL-39 (DEC-AJ-49) es opcional: sin ella, la falla declarada
    queda vacia y la recepcion sin observaciones (nunca un texto inventado).

    - El producto tiene que estar en Reparacion en la copia.
    - Con una Orden activa vinculada se rechaza (DEC-RT-02, 409).
    - Una coincidencia sugerida abierta (por referencia o IMEI, sin vinculo)
      pide confirmarla: no se vincula sola (DEC-RT-04).
    - Nunca escribe en Gestion RT ni en la copia (DEC-RT-01).
    """
    from .equivalencias_modelo import modelo_de_producto
    from .identidad import nuevo_identificador_provisional
    from .ingreso import crear_orden_rt, exigir_producto_rt_sin_orden_activa

    copia = _copia(contexto)
    # VAL-39: opcional; solo espacios es lo mismo que sin observacion.
    texto = (observacion or "").strip()
    with contexto.lectura():
        producto = copia.obtener_producto(producto_id)
        if producto is None:
            raise ProductoRtNoEncontradoError(
                f"No hay un producto {producto_id} en la copia de Gestión RT."
            )
        coincidencias = copia.coincidencias(producto_id)
    if not producto.listable:
        raise PrecondicionInvalidaError(
            f"El producto {producto_id} no está en Reparación en la copia de "
            "Gestión RT: no se crea una Orden."
        )
    exigir_producto_rt_sin_orden_activa(contexto, producto_id)
    abiertas = [
        c.orden_id
        for c in coincidencias
        if not c.cerrada and c.estado_workflow != "CANCELADA"
    ]
    if abiertas and not confirmado:
        raise ConfirmacionRequeridaError(
            "Hay Órdenes abiertas que coinciden con este producto (sin "
            f"vínculo): {', '.join(abiertas)}. Revisalas; si es otra "
            "reparación, confirmá para crear la Orden."
        )

    imei = imei_utilizable(producto)
    # DEC-AJ-37: con una equivalencia aprobada, el modelo tecnico del
    # catalogo maestro (marca, modelo y variante salen de el, como en
    # Cliente Externo); sin ella, el texto de la copia, como antes. El
    # producto de origen queda en la copia y en la equivalencia.
    identificado = modelo_de_producto(contexto, producto.tipo_producto_id)
    equipo = Equipo(
        id=nuevo_id("EQP"),
        marca=marca_de_producto(producto, get_settings().catalogo_marcas),
        modelo=(producto.modelo or producto.descripcion_tipo or producto_id),
        falla_reportada=texto,
        imei=imei,
        capacidad=producto.capacidad,
        color=producto.color,
        identificador_provisional=(
            None if imei else nuevo_identificador_provisional(contexto)
        ),
        modelo_tecnico_id=(
            identificado.modelo.id if identificado.modelo else None
        ),
    )
    datos = DatosRecepcion(
        observaciones=texto or None,
        observaciones_unificadas=True,
        imei_no_disponible=imei is None,
    )
    return crear_orden_rt(
        contexto,
        usuario_id=usuario_id,
        equipo=equipo,
        referencia_rt=producto_id,
        datos_recepcion=datos,
        producto_rt_id=producto_id,
        # REQ024 (DEC-AJ-100, D3 del PO): informativo.
        es_garantia=es_garantia,
    )


def sincronizaciones_productos_rt(
    contexto: ApplicationContext, *, limite: int = 10
) -> list[SincronizacionProductosRt]:
    copia = contexto.productos_rt
    if copia is None:
        return []
    with contexto.lectura():
        return copia.listar_sincronizaciones(limite=limite)
