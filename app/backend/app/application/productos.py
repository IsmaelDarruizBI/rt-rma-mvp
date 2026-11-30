"""Catalogo de productos v2 (DEC-AJ-51 a 54): Configuracion → Productos.

El Producto es el ``Insumo`` de siempre (``rma.insumo``, ``INS-NNN``): un
SKU real con su stock, lotes y movimientos. Se agregan la Clase
(REPUESTO, INSUMO o HERRAMIENTA), la Categoria de esa Clase, la marca del
equipo y las compatibilidades pendientes de aprobacion. El alta y la edicion
pasan por ``guardar_insumo`` (las mismas validaciones, permisos y
auditoria) con Clase y Categoria obligatorias.

**Cambio de Clase (DEC-AJ-53).** Se permite aunque el producto tenga
compras, movimientos o historial: conserva su ID y todo lo registrado, y
las reglas de la Clase nueva rigen desde el cambio. Si deja de ser
Repuesto, en la misma transaccion:

1. una reserva activa (un trabajo **en ejecucion** con esa pieza
   reservada) **bloquea** el cambio: se sustituye la pieza o se termina el
   trabajo y despues se reclasifica (decision del 30/11/2026);
2. la pieza elegida en un trabajo **que no empezo** se anula (o se
   reemplaza por la unica compatible), con causa ``RECLASIFICACION``: el
   trabajo vuelve a pedir su pieza antes de iniciar;
3. se quita de los insumos previstos de los Tipos de Reparacion, con su
   auditoria;
4. pierde la marca del equipo y las compatibilidades (solo de Repuestos),
   auditadas como un campo mas.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from app.domain.models import ClaseProducto, Insumo
from app.domain.models.lotes import ControlInsumo
from app.services.clasificacion_insumos import (
    categoria_padre,
    categorias_por_id,
    duplicado_de,
    misma_marca,
)
from app.services.configuracion import insumos_necesarios
from app.services.exceptions import PrecondicionInvalidaError
from app.services.inventario import piezas_vigentes, reservas_activas

from .configuracion import _repositorio
from .contexto import ApplicationContext
from .modificacion import orden_para_modificar
from .operativa import MANTENER, guardar_insumo
from .piezas import conciliar


@dataclass
class ProductoGuardado:
    """El producto y lo que el cambio de Clase reviso."""

    producto: Insumo
    ordenes_revisadas: list[str] = field(default_factory=list)
    tipos_actualizados: list[str] = field(default_factory=list)


def listar_productos(
    contexto: ApplicationContext,
    *,
    clase: ClaseProducto | None = None,
    categoria_id: str | None = None,
    fabricante_id: str | None = None,
    marca_equipo: str | None = None,
    modelo_equipo_id: str | None = None,
    texto: str | None = None,
    activos: bool | None = None,
) -> list[Insumo]:
    """La tabla de Productos con sus filtros. Una categoria incluye a sus
    subcategorias. El modelo filtra los Repuestos que lo tienen (aprobado o
    pendiente). El texto busca en el codigo, el nombre, las caracteristicas
    y el codigo del fabricante, sin distinguir mayusculas."""
    with contexto.lectura():
        productos = contexto.catalogos.listar_insumos()
        categorias = (
            categorias_por_id(contexto.operativa.listar_categorias_insumo())
            if categoria_id
            else {}
        )
    buscado = " ".join((texto or "").split()).casefold()

    def coincide(p: Insumo) -> bool:
        if clase is not None and p.clase is not clase:
            return False
        if categoria_id and categoria_id not in (
            p.categoria_id,
            categoria_padre(p.categoria_id, categorias),
        ):
            return False
        if fabricante_id and p.fabricante_id != fabricante_id:
            return False
        if marca_equipo and not misma_marca(p.marca_equipo, marca_equipo):
            return False
        if modelo_equipo_id and modelo_equipo_id not in (
            *p.modelos_compatibles,
            *p.modelos_pendientes,
        ):
            return False
        if activos is not None and p.activo is not activos:
            return False
        if buscado:
            campos = (
                p.id,
                p.codigo,
                p.nombre,
                p.variante,
                p.codigo_fabricante,
            )
            return any(buscado in (c or "").casefold() for c in campos)
        return True

    return [p for p in productos if coincide(p)]


def guardar_producto(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
    nuevo: bool,
    clave: str | None = None,
    nombre: str,
    clase: ClaseProducto | str,
    categoria_id: str | None,
    fabricante_id: str | None = None,
    caracteristicas: str | None = None,
    unidad: str | None = None,
    marca_equipo: str | None = None,
    modelos_compatibles: Sequence[str] = (),
    modelos_pendientes: Sequence[str] = (),
    activo: bool = True,
    codigo_fabricante: str | None | object = MANTENER,
    control: ControlInsumo | None = None,
    precio: Decimal | None | object = MANTENER,
    stock_minimo: Decimal | None | object = MANTENER,
) -> ProductoGuardado:
    """Alta o edicion completa de un producto desde Productos (DEC-AJ-51).

    El control por lote, el precio y el stock minimo son opcionales: sin
    informarlos se conservan (el precio exige ``PRECIOS_GESTIONAR``). El
    codigo no cambia. Ver el cambio de Clase en el modulo."""
    resultado = ProductoGuardado(producto=None)  # type: ignore[arg-type]

    def al_guardar(anterior: Insumo | None, producto: Insumo) -> None:
        repetido = duplicado_de(producto, contexto.catalogos.listar_insumos())
        if repetido is not None:
            # DEC-AJ-51: no duplicar por diferencias menores de escritura.
            raise PrecondicionInvalidaError(
                f"Ya existe {repetido.id} «{repetido.nombre}» con la misma "
                "Clase, Categoria, Marca y caracteristicas: edita ese."
            )
        if anterior is None or anterior.clase is producto.clase:
            return
        if (
            anterior.clase is ClaseProducto.REPUESTO
            and producto.clase is not ClaseProducto.REPUESTO
        ):
            _sale_de_repuestos(
                contexto,
                producto,
                usuario_id=usuario_id,
                fecha=contexto.ahora(),
                resultado=resultado,
            )

    resultado.producto = guardar_insumo(
        contexto,
        usuario_id=usuario_id,
        clave=clave,
        nombre=nombre,
        unidad=unidad,
        activo=activo,
        nuevo=nuevo,
        control=control,
        precio=(
            _precio_actual(contexto, clave, nuevo)
            if precio is MANTENER
            else precio
        ),
        stock_minimo=stock_minimo,
        categoria_id=categoria_id,
        fabricante_id=fabricante_id,
        variante=caracteristicas,
        codigo_fabricante=codigo_fabricante,
        modelos_compatibles=modelos_compatibles,
        clase=clase,
        marca_equipo=marca_equipo,
        modelos_pendientes=modelos_pendientes,
        exigir_categoria=True,
        al_guardar=al_guardar,
    )
    return resultado


def _precio_actual(
    contexto: ApplicationContext, clave: str | None, nuevo: bool
) -> Decimal | None:
    """Productos no edita el precio (va con ``PRECIOS_GESTIONAR``): se
    conserva el que tenga."""
    if nuevo or clave is None:
        return None
    with contexto.lectura():
        actual = next(
            (i for i in contexto.catalogos.listar_insumos() if i.id == clave),
            None,
        )
    return actual.precio if actual else None


def _sale_de_repuestos(
    contexto: ApplicationContext,
    producto: Insumo,
    *,
    usuario_id: str,
    fecha: datetime,
    resultado: ProductoGuardado,
) -> None:
    """Pasos 1 a 3 del cambio de Clase (el 4 lo hizo la validacion)."""
    abiertas = contexto.ordenes.listar_abiertas()
    # 1. Una reserva activa es un trabajo en ejecucion: bloquea.
    en_ejecucion = sorted(
        {
            f"{orden.id} ({reserva.reparacion_detail_id})"
            for orden in abiertas
            for reserva in reservas_activas(orden.movimientos_insumo)
            if reserva.insumo_id == producto.id
        }
    )
    if en_ejecucion:
        raise PrecondicionInvalidaError(
            f"{producto.codigo} esta reservado en trabajos en ejecucion: "
            + ", ".join(en_ejecucion)
            + ". Sustitui la pieza o termina esos trabajos y despues cambia "
            "la Clase."
        )
    # 2. Las piezas elegidas en trabajos que no empezaron.
    for orden in abiertas:
        if not any(
            eleccion.insumo_id == producto.id
            for detalle in orden.reparaciones_detail
            for eleccion in piezas_vigentes(detalle).values()
        ):
            continue
        with orden_para_modificar(contexto, orden.id) as actual:
            revisada = conciliar(
                contexto, actual, usuario_id=usuario_id, fecha=fecha
            )
            if revisada is not actual:
                contexto.ordenes.guardar(revisada)
                resultado.ordenes_revisadas.append(orden.id)
    # 3. Los insumos previstos de los Tipos.
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    repositorio = _repositorio(contexto)
    previstos = contexto.catalogos.listar_tipo_reparacion_insumos()
    requisitos = contexto.catalogos.listar_tipo_reparacion_requisitos()
    insumos = {i.id: i for i in contexto.catalogos.listar_insumos()}
    categorias = {
        c.id: c for c in contexto.operativa.listar_categorias_insumo()
    }
    tipos = sorted(
        {p.tipo_reparacion_id for p in previstos if p.insumo_id == producto.id}
    )
    for tipo_id in tipos:
        tipo = contexto.catalogos.obtener_tipo_reparacion(tipo_id)
        del_tipo = [p for p in previstos if p.tipo_reparacion_id == tipo_id]
        efectivos, todos, cambios = insumos_necesarios(
            tipo,
            previstos_actuales=del_tipo,
            requisitos_actuales=requisitos,
            previstos=[
                (p.insumo_id, p.cantidad)
                for p in del_tipo
                if p.insumo_id != producto.id
            ],
            requisitos=[
                (r.categoria_id, r.cantidad)
                for r in sorted(
                    (
                        r
                        for r in requisitos
                        if r.tipo_reparacion_id == tipo_id and r.activo
                    ),
                    key=lambda r: r.posicion,
                )
            ],
            insumos=insumos,
            categorias=categorias,
            usuario=usuario,
            fecha=fecha,
            nuevo_id=lambda: "",
        )
        repositorio.guardar_insumos_necesarios(
            tipo.id, efectivos, todos, cambios
        )
        resultado.tipos_actualizados.append(tipo_id)


__all__ = ["ProductoGuardado", "guardar_producto", "listar_productos"]
