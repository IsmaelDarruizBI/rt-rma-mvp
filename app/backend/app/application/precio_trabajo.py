"""Precio de un trabajo (DEC-AJ-12): definir un precio pendiente y volver a
determinarlo cuando cambia el modelo del equipo.

    modificar_precio_trabajo REQ011: cambiar un precio ya definido
    definir_precio_trabajo   «Definir precio»: el de catalogo o un precio
                             manual autorizado (PRECIO_MANUAL)
    redeterminar_precios     tras corregir el modelo del equipo, antes de
                             la autorizacion del cliente (D-12.6)

Las reglas viven en ``services.precio_trabajo``.
"""

from datetime import datetime
from decimal import Decimal

from app.domain.models import CanalComunicacion, OrdenReparacion, Usuario
from app.services import (
    definicion_finalizada,
    evaluar_situacion_orden,
)
from app.services.autorizacion_cliente import (
    detalles_pendientes_de_autorizacion,
    situacion_de_la_orden,
)
from app.services.exceptions import PrecondicionInvalidaError
from app.services.precio_trabajo import (
    ORIGENES_POR_MODELO,
    definir_precio,
    modificar_precio,
    redeterminar_por_cambio_de_modelo,
)
from app.services.resolucion import ResultadoEvaluacionOrden

from .autorizacion_cliente import continuar_si_se_autorizaron
from .contexto import ApplicationContext
from .ingreso import precio_manual_de, tipo_para_detalle
from .modificacion import orden_para_modificar


def definir_precio_trabajo(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    detalle_id: str,
    usuario_id: str,
    precio: Decimal | None = None,
    motivo: str | None = None,
) -> OrdenReparacion:
    """Sin ``precio``, toma el precio de catalogo que ahora existe para el
    modelo de la Orden; con ``precio`` y ``motivo``, un precio manual."""
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with (
        contexto.transaccion(),
        orden_para_modificar(contexto, orden_id) as anterior,
    ):
        orden = anterior
        detalle = next(
            (d for d in orden.reparaciones_detail if d.id == detalle_id), None
        )
        if detalle is not None and detalle.es_otros:
            # P-50 (DEC-AJ-96): el precio de «Otros» lo carga Recepcion,
            # sin motivo, como al agregarlo (BR-REP-047).
            if precio is None:
                raise PrecondicionInvalidaError(
                    "Una reparacion «Otros» se define con su precio."
                )
            tipo, manual = tipo_para_detalle(
                contexto, detalle.tipo_reparacion_id, precio, motivo
            )
        else:
            manual = precio_manual_de(precio, motivo)
            tipo = (
                contexto.catalogos.obtener_tipo_reparacion(
                    detalle.tipo_reparacion_id
                )
                if detalle is not None
                else None
            )
        orden = definir_precio(
            orden,
            detalle_id=detalle_id,
            tipo=tipo,
            usuario=usuario,
            fecha=fecha,
            manual=manual,
        )
        # DEC-AJ-98 (P-50): con el precio definido el trabajo queda autorizado
        # y, con la carga cerrada, sigue a su factibilidad, sin pedir otra
        # autorizacion al cliente.
        orden = continuar_si_se_autorizaron(
            contexto, anterior, orden, usuario_id=usuario.id, fecha=fecha
        )
        contexto.ordenes.guardar(orden)
    return orden


def modificar_precio_trabajo(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    detalle_id: str,
    usuario_id: str,
    precio: Decimal,
    motivo: str,
    canal_aceptacion: CanalComunicacion | None = None,
) -> OrdenReparacion:
    """REQ011: cambiar el precio de un trabajo hasta la entrega, con motivo.

    DEC-AJ-98 (P-50): el precio nuevo no vuelve a pedir la autorizacion del
    cliente; si la version nueva queda autorizada con la carga cerrada,
    sigue a su factibilidad. Solo un trabajo de una Orden anterior que
    todavia espera la decision puede dejar la Orden en 129, como siempre.
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    with (
        contexto.transaccion(),
        orden_para_modificar(contexto, orden_id) as anterior,
    ):
        orden = modificar_precio(
            anterior,
            detalle_id=detalle_id,
            precio=precio,
            motivo=motivo,
            usuario=usuario,
            fecha=fecha,
            canal_aceptacion=canal_aceptacion,
        )
        orden = continuar_si_se_autorizaron(
            contexto, anterior, orden, usuario_id=usuario.id, fecha=fecha
        )
        esperando = detalles_pendientes_de_autorizacion(orden)
        if (
            detalle_id in esperando
            and detalle_id not in detalles_pendientes_de_autorizacion(anterior)
            and definicion_finalizada(orden)
            and situacion_de_la_orden(orden)
            is ResultadoEvaluacionOrden.PENDIENTE_AUTORIZACION
        ):
            orden, _ = evaluar_situacion_orden(orden, fecha=fecha)
        contexto.ordenes.guardar(orden)
    return orden


def redeterminar_precios(
    contexto: ApplicationContext,
    orden: OrdenReparacion,
    *,
    modelo_anterior: str | None,
    usuario: Usuario,
    fecha: datetime,
) -> OrdenReparacion:
    """D-12.6: si el modelo tecnico del equipo cambio, vuelve a determinar
    el precio de los trabajos que dependen del modelo y todavia esperan la
    autorizacion del cliente. Dentro de la transaccion del comando."""
    if orden.equipo.modelo_tecnico_id == modelo_anterior:
        return orden
    ids = {
        detalle.tipo_reparacion_id
        for detalle in orden.reparaciones_detail
        if detalle.origen_precio in ORIGENES_POR_MODELO
    }
    if not ids:
        return orden
    tipos = {
        tipo.id: tipo
        for tipo in contexto.catalogos.listar_tipos_reparacion()
        if tipo.id in ids
    }
    # DEC-AJ-98: si un trabajo quedo autorizado con el precio nuevo, la
    # continuacion (factibilidad) la hace quien llama, despues de conciliar
    # las piezas con el modelo nuevo (DEC-AJ-14).
    return redeterminar_por_cambio_de_modelo(
        orden, tipos=tipos, usuario=usuario, fecha=fecha
    )
