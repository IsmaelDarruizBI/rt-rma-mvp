"""Endpoints del inventario operativo.

Consulta abierta a todos los roles (el MVP no autentica lecturas). Los
ingresos, ajustes y la revalidacion masiva validan el rol en el dominio
(Administracion o Coordinacion, provisorio). El router no calcula stock:
delega en ``app.application``.
"""

from datetime import date

from fastapi import APIRouter, Request

from app.application import (
    cambios_de_catalogo_inventario,
    consultar_inventario,
    detalle_de_insumo,
    movimientos_de_inventario,
    registrar_ajuste_stock,
    registrar_ingreso_stock,
    revalidar_ordenes_pendientes,
)
from app.application.inventario import ENTIDADES_CATALOGO_INVENTARIO
from app.application.lotes import saldos_de_insumo
from app.domain.models import (
    CambioConfiguracion,
    EntidadConfiguracion,
    TipoMovimientoInsumo,
)
from app.domain.models.lotes import SaldosDeInsumo
from app.services import (
    ROLES_GESTION_STOCK,
    ROLES_REVALIDACION_RECURSOS,
    permisos,
)

from .dependencias import ContextoDep
from .idempotencia import idempotente
from .schemas_inventario import (
    AjusteStockIn,
    DetalleInsumoOut,
    IngresoStockIn,
    MovimientoInventarioOut,
    MovimientoStockOut,
    RevalidacionIn,
    RevalidacionOut,
    SituacionInsumoOut,
)
from .seguridad import exigir_rol, puede_en_sesion

_consulta = [exigir_rol(permisos.INVENTARIO_CONSULTAR)]

router = APIRouter(prefix="/api/inventory", tags=["inventario"])


@router.get("", dependencies=_consulta)
def get_inventario(
    contexto: ContextoDep,
    buscar: str | None = None,
    solo_faltantes: bool = False,
    bajo_minimo: bool = False,
) -> list[SituacionInsumoOut]:
    """Insumos con stock fisico, reservado y disponible, lo que esta en
    camino y su estado frente al stock minimo (DEC-AJ-11).

    ``buscar`` filtra por codigo o nombre; ``solo_faltantes`` deja los que
    tienen disponible o fisico negativo; ``bajo_minimo``, los vigentes por
    debajo de su minimo (con o sin reposicion solicitada).
    """
    return [
        SituacionInsumoOut.desde_servicio(situacion)
        for situacion in consultar_inventario(
            contexto,
            buscar=buscar,
            solo_faltantes=solo_faltantes,
            bajo_minimo=bajo_minimo,
        )
    ]


@router.get("/movements", dependencies=_consulta)
def get_movimientos(
    contexto: ContextoDep,
    insumo_id: str | None = None,
    tipo: TipoMovimientoInsumo | None = None,
    usuario_id: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
) -> list[MovimientoInventarioOut]:
    """Historial de movimientos (de las Ordenes y operativos), por fecha.

    REQ020: tambien por usuario responsable y por periodo (``desde`` y
    ``hasta``, dias de la zona horaria del negocio, los dos incluidos).
    """
    return [
        MovimientoInventarioOut.desde_servicio(movimiento)
        for movimiento in movimientos_de_inventario(
            contexto,
            insumo_id=insumo_id,
            tipo=tipo,
            usuario_id=usuario_id,
            desde=desde,
            hasta=hasta,
        )
    ]


# REQ020: quien consulta Productos, Categorias o Marcas ve su auditoria,
# sin editar; cada entidad, con su propio permiso de consulta.
_PERMISO_CONSULTA_CATALOGO = {
    EntidadConfiguracion.INSUMO: permisos.INSUMOS.consultar,
    EntidadConfiguracion.CATEGORIA_INSUMO: (
        permisos.CATEGORIAS_INSUMO.consultar
    ),
    EntidadConfiguracion.FABRICANTE_REPUESTO: permisos.MARCAS.consultar,
}
_cambios_catalogo = [exigir_rol(*_PERMISO_CONSULTA_CATALOGO.values())]

# REQ020 (PO, 15/12/2026): cada dato economico de la auditoria se ve con el
# permiso de consulta existente de su tipo de precio, sin ampliar ninguno.
# El precio de venta del Producto es el que ya muestra el listado de
# Productos (consulta de Productos). Los costos de compra no estan en esta
# auditoria ni en los movimientos: se consultan en Compras
# (``COMPRAS_CONSULTAR``); si un campo de costo llegara a auditarse aca, se
# agrega con ese permiso.
CAMPOS_ECONOMICOS = {
    (EntidadConfiguracion.INSUMO, "precio"): permisos.INSUMOS.consultar,
}


@router.get("/catalog-changes", dependencies=_cambios_catalogo)
def get_cambios_catalogo(
    request: Request,
    contexto: ContextoDep,
    entidad: EntidadConfiguracion | None = None,
    clave: str | None = None,
    usuario_id: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
) -> list[CambioConfiguracion]:
    """REQ020: altas y modificaciones de Productos, Categorias y Marcas de
    repuestos (la auditoria existente, campo a campo), la mas reciente
    primero. Separadas de los movimientos de stock. ``entidad`` solo acepta
    esas tres; cada una se ve con su permiso de consulta, y cada dato
    economico, con el de su tipo de precio (``CAMPOS_ECONOMICOS``)."""
    if entidad is not None and entidad not in ENTIDADES_CATALOGO_INVENTARIO:
        return []
    return cambios_de_catalogo_inventario(
        contexto,
        entidad=entidad,
        clave=clave,
        usuario_id=usuario_id,
        desde=desde,
        hasta=hasta,
        entidades_visibles=tuple(
            una
            for una, permiso in _PERMISO_CONSULTA_CATALOGO.items()
            if puede_en_sesion(request, contexto, permiso)
        ),
        campos_ocultos=frozenset(
            campo
            for campo, permiso in CAMPOS_ECONOMICOS.items()
            if not puede_en_sesion(request, contexto, permiso)
        ),
    )


@router.post(
    "/revalidate-orders",
    dependencies=[exigir_rol(ROLES_REVALIDACION_RECURSOS)],
)
def post_revalidar_ordenes(
    cuerpo: RevalidacionIn,
    contexto: ContextoDep,
) -> RevalidacionOut:
    """Revalida las Ordenes que esperan recursos con el stock actual.

    Aplica las transiciones existentes (110 No -> 120 -> 080 -> 090 ->
    140 | 100) Orden por Orden, sin reservar stock ni tocar prioridades, y
    devuelve el resultado de cada una.
    """
    return RevalidacionOut.desde_aplicacion(
        revalidar_ordenes_pendientes(contexto, usuario_id=cuerpo.usuario_id)
    )


@router.get("/{insumo_id}", dependencies=_consulta)
def get_insumo(insumo_id: str, contexto: ContextoDep) -> DetalleInsumoOut:
    """Un insumo: reservas vigentes, movimientos y faltantes registrados."""
    return DetalleInsumoOut.desde_aplicacion(
        detalle_de_insumo(contexto, insumo_id)
    )


@router.post(
    "/{insumo_id}/receipts", dependencies=[exigir_rol(ROLES_GESTION_STOCK)]
)
@idempotente("REGISTRAR_INGRESO_STOCK")
def post_ingreso(
    insumo_id: str,
    cuerpo: IngresoStockIn,
    contexto: ContextoDep,
) -> MovimientoStockOut:
    """Ingreso de stock: suma al fisico; las reservas no cambian."""
    return MovimientoStockOut.desde_aplicacion(
        registrar_ingreso_stock(
            contexto,
            insumo_id=insumo_id,
            usuario_id=cuerpo.usuario_id,
            cantidad=cuerpo.cantidad,
            motivo=cuerpo.motivo,
            referencia=cuerpo.referencia,
            operacion_id=cuerpo.operacion_id,
            lote=cuerpo.lote,
        )
    )


@router.post(
    "/{insumo_id}/adjustments", dependencies=[exigir_rol(ROLES_GESTION_STOCK)]
)
@idempotente("REGISTRAR_AJUSTE_STOCK")
def post_ajuste(
    insumo_id: str,
    cuerpo: AjusteStockIn,
    contexto: ContextoDep,
) -> MovimientoStockOut:
    """Ajuste manual con motivo, por diferencia (+/- unidades) o por la
    cantidad contada (DEC-AJ-73); nunca toca reservas."""
    return MovimientoStockOut.desde_aplicacion(
        registrar_ajuste_stock(
            contexto,
            insumo_id=insumo_id,
            usuario_id=cuerpo.usuario_id,
            diferencia=cuerpo.diferencia,
            motivo=cuerpo.motivo,
            referencia=cuerpo.referencia,
            operacion_id=cuerpo.operacion_id,
            confirmado=cuerpo.confirmado,
            lote_id=cuerpo.lote_id,
            stock_contado=cuerpo.stock_contado,
            stock_fisico_esperado=cuerpo.stock_fisico_esperado,
            observacion=cuerpo.observacion,
        )
    )


@router.get("/{insumo_id}/lots", dependencies=_consulta)
def get_lotes(insumo_id: str, contexto: ContextoDep) -> SaldosDeInsumo:
    """Lotes del insumo con su saldo y el stock sin lote identificado
    (DEC-MI-10)."""
    return saldos_de_insumo(contexto, insumo_id)
