"""Evaluacion tecnica de un Detalle (PROC-REP-182 -> 183 -> 184) y
reparaciones adicionales detectadas por el tecnico (PROC-REP-128).

Un comando del tecnico titular de la toma. Despues del resultado:

- CONFIRMADO: el Detalle queda listo para iniciarse (181 -> 182 -> 174);
- DESCARTADO: 300 ya cancelo el Detalle; 211 recalcula la Orden;
- REQUIERE_REDEFINICION: 127 ya registro la definicion nueva; la
  factibilidad del Detalle redefinido (080) y despues 211. DEC-AJ-98
  (P-50): en CLIENTE_EXTERNO la definicion nueva con precio ya quedo
  autorizada, sin esperar a Recepcion ni al cliente; sin precio, 211 la
  deja esperando la definicion del precio (129).

Las reparaciones adicionales del mismo acto (184 -> 128) pasan por la
factibilidad (080) en todos los Origenes; DEC-AJ-98 (P-50): en
CLIENTE_EXTERNO quedan autorizadas al agregarlas si tienen precio y, sin
precio, esperan su definicion, sin frenar al tecnico (BR-REP-037).
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.domain.models import (
    OrdenReparacion,
    ResultadoEvaluacionTecnica,
)
from app.services import (
    cargar_reservas_externas,
    evaluar_situacion_orden,
    validar_factibilidad_detalles,
)
from app.services.autorizacion_cliente import (
    detalles_pendientes_de_autorizacion,
)
from app.services.evaluacion_tecnica import ReparacionAdicional
from app.services.evaluacion_tecnica import evaluar_detalle as evaluar_servicio
from app.services.reparaciones import agregar_detalle_adicional
from app.services.tomas import hay_ejecucion_activa

from .contexto import ApplicationContext
from .identificadores import siguiente_detalle_id, siguientes_detalle_ids
from .ingreso import precio_manual_de
from .modificacion import orden_para_modificar
from .piezas import conciliar, requisitos_de_insumo


@dataclass(frozen=True)
class PedidoAdicional:
    """Lo que el tecnico carga de cada reparacion adicional."""

    tipo_reparacion_id: str
    observaciones: str | None = None
    detalle_origen_id: str | None = None
    # DEC-AJ-12: precio manual con motivo (solo con PRECIO_MANUAL).
    precio: Decimal | None = None
    precio_motivo: str | None = None


def _factibilidad(
    contexto: ApplicationContext,
    orden: OrdenReparacion,
    detalle_ids: Collection[str],
    fecha: datetime,
) -> OrdenReparacion:
    """080 solo de esos Detalles, sobre una Orden ya habilitada."""
    orden, _ = validar_factibilidad_detalles(
        orden,
        insumos=contexto.catalogos.listar_insumos(),
        insumos_previstos=contexto.catalogos.listar_tipo_reparacion_insumos(),
        fecha=fecha,
        reservas_externas=cargar_reservas_externas(orden.id, contexto.ordenes),
        detalle_ids=set(detalle_ids),
        requisitos=requisitos_de_insumo(contexto),
        registrar_faltantes=False,
    )
    return orden


def evaluar_detalle(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    detalle_id: str,
    usuario_id: str,
    resultado: ResultadoEvaluacionTecnica,
    observaciones: str | None,
    tipo_reparacion_id: str | None = None,
    adicionales: Sequence[PedidoAdicional] = (),
    precio: Decimal | None = None,
    precio_motivo: str | None = None,
) -> OrdenReparacion:
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    tipo = (
        contexto.catalogos.obtener_tipo_reparacion(tipo_reparacion_id)
        if tipo_reparacion_id
        else None
    )
    tipos_adicionales = [
        contexto.catalogos.obtener_tipo_reparacion(a.tipo_reparacion_id)
        for a in adicionales
    ]
    fecha = contexto.ahora()

    with (
        contexto.transaccion(),
        orden_para_modificar(contexto, orden_id) as orden,
    ):
        ids_nuevos = siguientes_detalle_ids(orden, len(adicionales))
        orden = evaluar_servicio(
            orden,
            detalle_id=detalle_id,
            resultado=resultado,
            observaciones=observaciones,
            usuario=usuario,
            fecha=fecha,
            tipo_reparacion=tipo,
            precio_manual=precio_manual_de(precio, precio_motivo),
            adicionales=[
                ReparacionAdicional(
                    detalle_id=nuevo_id,
                    tipo_reparacion=tipo_adicional,
                    observaciones=pedido.observaciones,
                    detalle_origen_id=pedido.detalle_origen_id,
                    precio_manual=precio_manual_de(
                        pedido.precio, pedido.precio_motivo
                    ),
                )
                for nuevo_id, tipo_adicional, pedido in zip(
                    ids_nuevos, tipos_adicionales, adicionales, strict=True
                )
            ],
        )
        # DEC-AJ-14: piezas de los trabajos redefinidos o agregados.
        orden = conciliar(contexto, orden, usuario_id=usuario.id, fecha=fecha)
        # DEC-AJ-98 (P-50): en Cliente Externo los trabajos redefinidos o
        # agregados con precio ya quedaron autorizados, asi que siguen a la
        # factibilidad como en los demas Origenes; los que todavia esperan
        # (el precio o, con la regla anterior, al cliente) no.
        candidatos = list(ids_nuevos)
        if resultado is ResultadoEvaluacionTecnica.REQUIERE_REDEFINICION:
            candidatos.insert(0, detalle_id)
        esperando = detalles_pendientes_de_autorizacion(orden)
        por_factibilidad = [d for d in candidatos if d not in esperando]
        if por_factibilidad:
            orden = _factibilidad(contexto, orden, por_factibilidad, fecha)
        if resultado is not ResultadoEvaluacionTecnica.CONFIRMADO or (
            por_factibilidad
        ):
            orden, _ = evaluar_situacion_orden(orden, fecha=fecha)

        contexto.ordenes.guardar(orden)

    return orden


def agregar_trabajo_adicional(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    tipo_reparacion_id: str,
    observaciones: str | None = None,
    detalle_origen_id: str | None = None,
    precio: Decimal | None = None,
    precio_motivo: str | None = None,
) -> OrdenReparacion:
    """PROC-REP-128 durante la participacion del tecnico (desde 190).

    DEC-AJ-98 (P-50): en todos los Origenes pasa por la factibilidad (080)
    y, sin Ejecucion activa, el resolver (211) decide; la Ejecucion vigente
    continua. En CLIENTE_EXTERNO queda autorizado al agregarlo si tiene
    precio; sin precio, espera la definicion del precio (no la decision del
    cliente).
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    tipo = contexto.catalogos.obtener_tipo_reparacion(tipo_reparacion_id)
    fecha = contexto.ahora()

    with (
        contexto.transaccion(),
        orden_para_modificar(contexto, orden_id) as orden,
    ):
        nuevo_id = siguiente_detalle_id(orden)
        orden = agregar_detalle_adicional(
            orden,
            detalle_id=nuevo_id,
            tipo_reparacion=tipo,
            usuario=usuario,
            fecha=fecha,
            observaciones=observaciones,
            detalle_origen_id=detalle_origen_id,
            precio_manual=precio_manual_de(precio, precio_motivo),
        )
        orden = conciliar(contexto, orden, usuario_id=usuario.id, fecha=fecha)
        if nuevo_id not in detalles_pendientes_de_autorizacion(orden):
            orden = _factibilidad(contexto, orden, [nuevo_id], fecha)
            if not hay_ejecucion_activa(orden):
                orden, _ = evaluar_situacion_orden(orden, fecha=fecha)
        contexto.ordenes.guardar(orden)

    return orden
