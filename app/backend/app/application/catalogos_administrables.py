"""Catalogos administrables (VAL-11, DEC-AJ-22): Mesas de trabajo y
eliminacion segura.

- **Mesas:** alta (codigo ``EST-NNN`` generado por la base), nombre y
  vigencia, con auditoria (entidad MESA_TRABAJO). Los Tipos habilitados en
  cada Mesa siguen en ``application.configuracion`` (editar la Mesa).
- **Eliminar:** solo sin relaciones ni historial. Lo que referencia la fila
  se informa (``relaciones``) y, si hay algo, no se elimina: se desactiva.
  La configuracion propia de la fila (los Tipos habilitados de una Mesa, las
  Mesas que habilitan un Tipo, la compatibilidad de un insumo) se borra con
  ella: no es historial. La auditoria se conserva (su clave es texto).
  Nunca en cascada: la base rechaza borrar lo que tiene relaciones.

Solo PostgreSQL (como el resto de la administracion de catalogos).
"""

from dataclasses import dataclass

from app.domain.models import (
    TIPO_REPARACION_OTROS,
    CambioConfiguracion,
    EntidadConfiguracion,
    EstacionTrabajo,
)
from app.domain.models.configuracion import RelacionCatalogo
from app.repositories.exceptions import EntidadPersistidaNoEncontradaError
from app.services import permisos
from app.services.autorizacion import (
    validar_alguno_de,
    validar_cambio_de_catalogo,
)
from app.services.exceptions import (
    CodigoDuplicadoError,
    EntidadNoEncontradaError,
    PrecondicionInvalidaError,
)

from .codigos import con_reintento_de_codigo
from .configuracion import _repositorio
from .contexto import ApplicationContext


class CatalogoConRelacionesError(PrecondicionInvalidaError):
    """La fila tiene relaciones o historial: no se elimina, se desactiva."""

    codigo = "CATALOGO_CON_RELACIONES"


@dataclass(frozen=True)
class CatalogoAdministrable:
    tabla: str
    nombre: str
    entidad: EntidadConfiguracion
    permisos: permisos.PermisosCatalogo
    # Configuracion propia que se borra junto con la fila.
    con_configuracion: tuple[str, ...] = ()


#: Por el segmento de la ruta de la API (el mismo de sus altas y ediciones).
CATALOGOS = {
    "repair-types": CatalogoAdministrable(
        "tipo_reparacion",
        "Tipo de reparación",
        EntidadConfiguracion.TIPO_REPARACION,
        permisos.TIPOS_REPARACION,
        # DEC-AJ-32: sus compatibilidades con modelos son configuracion
        # propia (un Tipo con trabajos o precios no se elimina igual).
        ("mesa_tipo_reparacion", "compatibilidad_reparacion"),
    ),
    "stations": CatalogoAdministrable(
        "mesa_trabajo",
        "Mesa de trabajo",
        EntidadConfiguracion.MESA_TRABAJO,
        permisos.MESAS,
        ("mesa_tipo_reparacion",),
    ),
    "supplies": CatalogoAdministrable(
        "insumo",
        "Insumo",
        EntidadConfiguracion.INSUMO,
        permisos.INSUMOS,
        ("insumo_compatibilidad",),
    ),
    "supply-categories": CatalogoAdministrable(
        "categoria_insumo",
        "Categoría",
        EntidadConfiguracion.CATEGORIA_INSUMO,
        permisos.CATEGORIAS_INSUMO,
    ),
    "supply-manufacturers": CatalogoAdministrable(
        "fabricante_repuesto",
        "Marca",
        EntidadConfiguracion.FABRICANTE_REPUESTO,
        permisos.MARCAS,
    ),
    "device-models": CatalogoAdministrable(
        "modelo_equipo",
        "Modelo de equipo",
        EntidadConfiguracion.MODELO_EQUIPO,
        permisos.MODELOS_EQUIPO,
    ),
    "suppliers": CatalogoAdministrable(
        "proveedor",
        "Proveedor",
        EntidadConfiguracion.PROVEEDOR,
        permisos.PROVEEDORES,
    ),
}

#: Como se dice cada relacion en la pantalla (por la tabla que referencia).
ETIQUETAS = {
    "detalle": "trabajos de Órdenes",
    "detalle_version": "trabajos de Órdenes",
    "detalle_pieza": "piezas elegidas en trabajos",
    "toma": "tomas de Órdenes en el taller",
    "ejecucion": "ejecuciones de trabajos",
    "ejecucion_insumo": "insumos usados en reparaciones",
    "movimiento_inventario": "movimientos de inventario",
    "lote": "lotes de stock",
    "override_insumo": "excepciones de stock",
    "evento_negocio": "eventos del historial",
    "equipo": "equipos registrados",
    "orden": "Órdenes",
    "precio_tipo_modelo": "precios por modelo",
    "tipo_reparacion_insumo": "insumos necesarios de tipos de reparación",
    "tipo_reparacion_requisito": "requisitos de tipos de reparación",
    "insumo": "insumos",
    "insumo_compatibilidad": "compatibilidades de insumos",
    "categoria_insumo": "subcategorías",
    "mesa_tipo_reparacion": "mesas que lo tienen habilitado",
    "compatibilidad_reparacion": "compatibilidades de tipos de reparación",
    "orden_compra": "órdenes de compra",
    "linea_orden_compra": "líneas de órdenes de compra",
    "solicitud_compra": "solicitudes de compra",
    "recepcion_compra": "recepciones de compra",
}


def catalogo(segmento: str) -> CatalogoAdministrable:
    try:
        return CATALOGOS[segmento]
    except KeyError as error:
        raise EntidadNoEncontradaError(
            f"No hay un catalogo administrable {segmento}."
        ) from error


def _relaciones(
    filas: list[tuple[str, int]], propio: CatalogoAdministrable
) -> list[RelacionCatalogo]:
    return [
        RelacionCatalogo(
            tabla=tabla,
            etiqueta=ETIQUETAS.get(tabla, tabla.replace("_", " ")),
            cantidad=cantidad,
        )
        for tabla, cantidad in filas
        if tabla not in propio.con_configuracion
    ]


def relaciones_de_catalogo(
    contexto: ApplicationContext, *, segmento: str, codigo: str
) -> list[RelacionCatalogo]:
    """Lo que impide eliminar la fila (vacio: se puede eliminar)."""
    propio = catalogo(segmento)
    repositorio = _repositorio(contexto)
    with contexto.transaccion():
        filas = repositorio.relaciones_de_catalogo(propio.tabla, codigo)
    if filas is None:
        raise EntidadNoEncontradaError(
            f"No existe {propio.nombre.lower()} {codigo}."
        )
    return _relaciones(filas, propio)


def eliminar_de_catalogo(
    contexto: ApplicationContext,
    *,
    segmento: str,
    codigo: str,
    usuario_id: str,
) -> None:
    """Elimina la fila si no tiene relaciones ni historial; si tiene, se
    rechaza (409 CATALOGO_CON_RELACIONES) diciendo cuales: se desactiva.
    Exige el permiso de eliminar del catalogo; queda en la auditoria."""
    propio = catalogo(segmento)
    repositorio = _repositorio(contexto)
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    validar_alguno_de(usuario, propio.permisos.eliminar)
    codigo = (codigo or "").strip()
    if propio.tabla == "tipo_reparacion" and (
        codigo.upper() == TIPO_REPARACION_OTROS
    ):
        raise PrecondicionInvalidaError(
            f"{TIPO_REPARACION_OTROS} esta reservado: no se elimina."
        )
    fecha = contexto.ahora()
    with contexto.transaccion():
        filas = repositorio.relaciones_de_catalogo(propio.tabla, codigo)
        if filas is None:
            raise EntidadNoEncontradaError(
                f"No existe {propio.nombre.lower()} {codigo}."
            )
        relaciones = _relaciones(filas, propio)
        if relaciones:
            detalle = "; ".join(
                f"{r.cantidad} {r.etiqueta}" for r in relaciones
            )
            raise CatalogoConRelacionesError(
                f"{propio.nombre} {codigo} no se puede eliminar porque tiene "
                f"relaciones o historial ({detalle}). Desactivalo: deja de "
                "ofrecerse y se conserva lo registrado."
            )
        try:
            repositorio.eliminar_de_catalogo(
                propio.tabla,
                codigo,
                con_configuracion=propio.con_configuracion,
                cambio=CambioConfiguracion(
                    entidad=propio.entidad,
                    clave=codigo,
                    campo="registro",
                    valor_anterior="vigente",
                    valor_nuevo="eliminado (sin relaciones)",
                    usuario_id=usuario.id,
                    fecha=fecha,
                ),
            )
        except EntidadPersistidaNoEncontradaError as error:
            raise EntidadNoEncontradaError(str(error)) from error


# --- Mesas de trabajo ------------------------------------------------------


def guardar_mesa(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    codigo: str | None,
    nombre: str,
    activa: bool = True,
    nuevo: bool,
) -> EstacionTrabajo:
    """Alta (``EST-NNN`` de la base) o edicion de una Mesa, con auditoria.
    Crear exige crear Mesas; cambiar el nombre, editar; la vigencia,
    desactivar. Una Mesa inactiva no se usa para tomar Ordenes."""
    repositorio = _repositorio(contexto)
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    validar_alguno_de(
        usuario,
        permisos.MESAS.crear
        if nuevo
        else permisos.alguno(permisos.MESAS.editar, permisos.MESAS.desactivar),
    )
    nombre = " ".join((nombre or "").split())
    if not nombre:
        raise PrecondicionInvalidaError("La Mesa necesita un nombre.")
    codigo = (codigo or "").strip().upper() or None
    if not nuevo and codigo is None:
        raise PrecondicionInvalidaError("Falta el codigo de la Mesa.")

    def intento() -> EstacionTrabajo:
        with contexto.transaccion():
            anterior = None
            elegido = codigo
            if not nuevo:
                anterior = contexto.catalogos.obtener_estacion(codigo)
            elif elegido is None:
                elegido = repositorio.reservar_codigo("EST")
            elif any(
                m.id.upper() == elegido
                for m in contexto.catalogos.listar_estaciones()
            ):
                raise CodigoDuplicadoError(f"Ya existe la Mesa {elegido}.")
            mesa = EstacionTrabajo(id=elegido, nombre=nombre, activa=activa)
            cambiados = [
                campo
                for campo in ("nombre", "activa")
                if anterior is None
                or getattr(anterior, campo) != getattr(mesa, campo)
            ]
            validar_cambio_de_catalogo(
                usuario,
                permisos.MESAS,
                alta=anterior is None,
                cambiados=cambiados,
                vigencia="activa",
            )
            if anterior is not None and not cambiados:
                raise PrecondicionInvalidaError(
                    f"La Mesa {elegido} ya tiene esos valores: no hay cambios."
                )
            cambios = [
                CambioConfiguracion(
                    entidad=EntidadConfiguracion.MESA_TRABAJO,
                    clave=elegido,
                    campo=campo,
                    valor_anterior=(
                        _texto(getattr(anterior, campo)) if anterior else None
                    ),
                    valor_nuevo=_texto(getattr(mesa, campo)),
                    usuario_id=usuario.id,
                    fecha=fecha,
                )
                for campo in cambiados
            ]
            repositorio.guardar_mesa(mesa, nuevo=nuevo, cambios=cambios)
        return mesa

    return con_reintento_de_codigo(intento, generado=nuevo and codigo is None)


def _texto(valor: object) -> str | None:
    if isinstance(valor, bool):
        return "true" if valor else "false"
    return None if valor is None else str(valor)
