"""Inventario operativo: consulta, ingresos, ajustes y revalidacion.

    consultar_inventario          fisico, reservado y disponible por insumo
    detalle_de_insumo             reservas vigentes, historial y faltantes
    movimientos_de_inventario     historial de todos los movimientos
    registrar_ingreso_stock       INGRESO (Administracion, Coordinacion)
    registrar_ajuste_stock        AJUSTE_POSITIVO / AJUSTE_NEGATIVO
    revalidar_ordenes_pendientes  revalidacion masiva de recursos, tambien
                                  con factibilidad parcial

Los ingresos y ajustes leen las reservas de todas las Ordenes y reescriben
el stock del catalogo: corren en la seccion critica de inventario, la misma
que la reserva (185) y el consumo (210). Las reglas viven en
``services.inventario_operativo``; aca solo se cargan datos y se persiste.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from app.domain.models import (
    CambioConfiguracion,
    EntidadConfiguracion,
    EstadoWorkflow,
    MovimientoStock,
    OrdenReparacion,
    TipoMovimientoInsumo,
)
from app.domain.models.lotes import ControlInsumo, OrigenLote
from app.repositories import RepositoryError
from app.services import (
    ACCION_REVALIDAR_RECURSOS,
    ROLES_REVALIDACION_RECURSOS,
    ConfirmacionRequeridaError,
    DomainError,
    EvidenciaFaltante,
    MovimientoHistorial,
    PrecondicionInvalidaError,
    ResultadoEvaluacionOrden,
    SituacionInsumo,
    cargar_reservas_externas,
    desbloquear_detalles_con_recursos,
    detalles_bloqueados_por_recursos,
    detalles_pendientes_de_autorizacion,
    evidencias_de_faltante,
    faltantes_de_detalles_bloqueados,
    filtrar_situaciones,
    fue_habilitada,
    historial_movimientos,
    registrar_accion_funcional,
    registrar_espera_recursos,
    registrar_movimiento_operativo,
    situacion_de_la_orden,
    situacion_inventario,
    tipo_de_ajuste,
    validar_alguno_de,
)
from app.services.compras import en_camino
from app.services.exceptions import StockCambiadoError
from app.services.inventario_operativo import (
    ROLES_GESTION_STOCK,
    exigir_operacion_nueva,
)
from app.services.lotes import (
    lote_para_ingreso,
    validar_ingreso,
    validar_salidas,
)

from .contexto import ApplicationContext
from .ingreso import _validar_y_habilitar
from .lotes import estado_de_lotes
from .modificacion import orden_para_modificar
from .piezas import requisitos_de_insumo

NODOS_ESPERANDO_RECURSOS = ("PROC-REP-100", "PROC-REP-120")


@dataclass(frozen=True)
class DetalleInsumo:
    """Un insumo con sus reservas, su historial y sus faltantes."""

    situacion: SituacionInsumo
    movimientos: list[MovimientoHistorial]
    faltantes: list[EvidenciaFaltante]


@dataclass(frozen=True)
class ResultadoMovimientoStock:
    """El movimiento registrado y como quedo el insumo."""

    movimiento: MovimientoStock
    situacion: SituacionInsumo


# --- Consultas ---------------------------------------------------------------


def en_camino_de_compras(contexto: ApplicationContext) -> dict[str, Decimal]:
    """Lo pedido y no recibido, por insumo (DEC-AJ-11, punto 7 de 11.1):
    solicitudes pendientes y Ordenes de compra en borrador, confirmadas o
    parciales. Sin Compras (modo JSON), vacio. Se llama dentro de la
    lectura del caller, para ver todo en un solo instante."""
    if contexto.compras is None:
        return {}
    compras = contexto.compras
    return en_camino(compras.listar_ordenes(), compras.listar_solicitudes())


def consultar_inventario(
    contexto: ApplicationContext,
    *,
    buscar: str | None = None,
    solo_faltantes: bool = False,
    bajo_minimo: bool = False,
) -> list[SituacionInsumo]:
    """Todos los insumos (o los que coinciden), con sus tres cantidades, lo
    que esta en camino y su estado frente al stock minimo (DEC-AJ-11)."""
    with contexto.lectura():
        contexto.catalogos.anticipar()
        contexto.ordenes.precargar(con_reservas=True)
        insumos = contexto.catalogos.listar_insumos()
        con_reservas = contexto.ordenes.listar_con_reservas()
        camino = en_camino_de_compras(contexto)
    situaciones = situacion_inventario(insumos, con_reservas, camino)
    return filtrar_situaciones(
        situaciones,
        buscar=buscar,
        solo_faltantes=solo_faltantes,
        bajo_minimo=bajo_minimo,
    )


def detalle_de_insumo(
    contexto: ApplicationContext,
    insumo_id: str,
) -> DetalleInsumo:
    """Situacion, reservas vigentes, historial y evidencia de faltantes."""
    ordenes = contexto.ordenes
    # Las lecturas, en un solo instante (QA-E2-1): una escritura no se
    # mete entre la de reservas y la de movimientos.
    with contexto.lectura():
        contexto.catalogos.anticipar(insumo_id=insumo_id, movimientos=True)
        ordenes.precargar(todas=True, insumo_id=insumo_id)
        insumo = contexto.catalogos.obtener_insumo(insumo_id)
        movimientos_stock = contexto.catalogos.listar_movimientos_stock()
        con_reservas = ordenes.listar_con_reservas([insumo_id])
        con_movimientos = ordenes.listar_con_movimientos(insumo_id)
        # Todas las Ordenes: la evidencia se busca en el texto del
        # historial y puede estar en una sin movimientos de este insumo
        # (F-03, docs/postgresql/e2-consultas-dedicadas.md).
        todas = ordenes.listar()
        camino = en_camino_de_compras(contexto)
    (situacion,) = situacion_inventario([insumo], con_reservas, camino)
    return DetalleInsumo(
        situacion=situacion,
        movimientos=historial_movimientos(
            con_movimientos, movimientos_stock, insumo_id=insumo_id
        ),
        faltantes=evidencias_de_faltante(insumo_id, todas, movimientos_stock),
    )


def movimientos_de_inventario(
    contexto: ApplicationContext,
    *,
    insumo_id: str | None = None,
    tipo: TipoMovimientoInsumo | None = None,
    usuario_id: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
) -> list[MovimientoHistorial]:
    """Historial de movimientos, opcionalmente de un insumo, un tipo, un
    usuario o un periodo (REQ020: dias de la zona horaria del negocio,
    ``hasta`` incluido)."""
    inicio, fin = periodo_del_negocio(contexto, desde, hasta)
    with contexto.lectura():
        contexto.catalogos.anticipar(movimientos=True)
        # Solo las Ordenes con movimientos en el periodo (medicion de P-47).
        con_movimientos = contexto.ordenes.listar_con_movimientos(
            insumo_id, desde=inicio, hasta=fin
        )
        movimientos_stock = contexto.catalogos.listar_movimientos_stock()
    return historial_movimientos(
        con_movimientos,
        movimientos_stock,
        insumo_id=insumo_id,
        tipo=tipo,
        usuario_id=usuario_id,
        desde=inicio,
        hasta=fin,
    )


def periodo_del_negocio(
    contexto: ApplicationContext,
    desde: date | None,
    hasta: date | None,
) -> tuple[datetime | None, datetime | None]:
    """REQ020: los dias ``desde`` y ``hasta`` (incluido) en la zona horaria
    del negocio, como instantes: ``[desde 00:00, hasta + 1 dia 00:00)``."""
    zona = contexto.zona_horaria
    inicio = datetime.combine(desde, time(), zona) if desde else None
    fin = (
        datetime.combine(hasta + timedelta(days=1), time(), zona)
        if hasta
        else None
    )
    return inicio, fin


# REQ020: los datos maestros del inventario cuya auditoria se consulta junto
# con los movimientos (Productos, Categorias y Marcas de repuestos).
ENTIDADES_CATALOGO_INVENTARIO = (
    EntidadConfiguracion.INSUMO,
    EntidadConfiguracion.CATEGORIA_INSUMO,
    EntidadConfiguracion.FABRICANTE_REPUESTO,
)


def cambios_de_catalogo_inventario(
    contexto: ApplicationContext,
    *,
    entidad: EntidadConfiguracion | None = None,
    clave: str | None = None,
    usuario_id: str | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    entidades_visibles: tuple[EntidadConfiguracion, ...] = (
        ENTIDADES_CATALOGO_INVENTARIO
    ),
    campos_ocultos: frozenset[tuple[EntidadConfiguracion, str]] = frozenset(),
) -> list[CambioConfiguracion]:
    """REQ020: altas y modificaciones de Productos, Categorias y Marcas,
    de la auditoria existente (``cambio_configuracion``, campo a campo),
    sin poder editarlos. La mas reciente primero. Sin PostgreSQL no hay
    auditoria (como ``historial_de_cambios``).

    ``entidades_visibles``: las que quien consulta puede ver (cada una con
    su permiso de consulta); ``campos_ocultos``: los datos economicos
    (entidad, campo) que quien consulta no puede ver, cada uno con el
    permiso de consulta de su tipo de precio (ver ``CAMPOS_ECONOMICOS``)."""
    if contexto.configuracion is None:
        return []
    inicio, fin = periodo_del_negocio(contexto, desde, hasta)
    entidades = tuple(
        una
        for una in ((entidad,) if entidad else ENTIDADES_CATALOGO_INVENTARIO)
        if una in entidades_visibles
    )
    cambios = [
        cambio
        for una in entidades
        for cambio in contexto.configuracion.listar_cambios(
            entidad=una, clave=clave
        )
        if (usuario_id is None or cambio.usuario_id == usuario_id)
        and (inicio is None or cambio.fecha >= inicio)
        and (fin is None or cambio.fecha < fin)
        and (cambio.entidad, cambio.campo) not in campos_ocultos
    ]
    return sorted(cambios, key=lambda cambio: cambio.fecha, reverse=True)


# --- Ingresos y ajustes ------------------------------------------------------


def _registrar_movimiento(
    contexto: ApplicationContext,
    *,
    insumo_id: str,
    usuario_id: str,
    tipo: TipoMovimientoInsumo | None,
    cantidad: Decimal | None,
    motivo: str,
    referencia: str | None,
    operacion_id: str | None,
    confirmado: bool,
    lote: str | None = None,
    lote_id: str | None = None,
    origen_lote: OrigenLote = OrigenLote.INGRESO_MANUAL,
    roles=None,
    carga_inicial: bool = False,
    conteo: tuple[Decimal, Decimal] | None = None,
    observacion: str | None = None,
) -> ResultadoMovimientoStock:
    """``lote``: numero del lote o serie de un ingreso (se crea si no
    existe); ``lote_id``: el lote existente de un ajuste (DEC-MI-10).
    ``carga_inicial``: solo la herramienta de saldos iniciales usa la
    referencia reservada ``INV-INICIAL-…`` (DEC-AJ-68).
    ``conteo``: (contado, fisico esperado) del ajuste por cantidad contada
    (DEC-AJ-73); el tipo y la cantidad salen de ahi, con el insumo
    bloqueado."""
    _exigir_referencia_no_reservada(referencia, carga_inicial)
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()

    with contexto.transaccion():
        # DI-2: el insumo bloqueado antes de leer su stock, sus reservas y
        # los movimientos existentes (duplicados): dos ingresos o ajustes
        # del mismo insumo se aplican de a uno.
        contexto.catalogos.bloquear_insumos([insumo_id])
        insumo = contexto.catalogos.obtener_insumo(insumo_id)
        ordenes = contexto.ordenes.listar_con_reservas([insumo_id])
        (situacion,) = situacion_inventario([insumo], ordenes)
        existentes = contexto.catalogos.listar_movimientos_stock()
        if conteo is not None:
            # El permiso primero: STOCK_CAMBIADO trae valores. Despues, un
            # reintento de un ajuste ya registrado se informa como tal,
            # antes de comparar el stock (que ese ajuste ya cambio).
            validar_alguno_de(
                usuario, ROLES_GESTION_STOCK if roles is None else roles
            )
            exigir_operacion_nueva(existentes, operacion_id)
            tipo, cantidad = _ajuste_por_conteo(
                insumo, situacion, *conteo, confirmado
            )
        lote_id = _lote_del_movimiento(
            contexto,
            insumo,
            tipo=tipo,
            cantidad=cantidad,
            lote=lote,
            lote_id=lote_id,
            origen=origen_lote,
            referencia=referencia,
            usuario=usuario,
            fecha=fecha,
        )
        movimiento = registrar_movimiento_operativo(
            situacion,
            tipo=tipo,
            cantidad=cantidad,
            usuario=usuario,
            fecha=fecha,
            motivo=motivo,
            existentes=existentes,
            referencia=referencia,
            operacion_id=operacion_id,
            confirmado=confirmado,
            lote_id=lote_id,
            roles=roles,
            observacion=observacion,
        )
        insumo = contexto.catalogos.registrar_movimiento_stock(movimiento)
        (situacion,) = situacion_inventario([insumo], ordenes)
    return ResultadoMovimientoStock(movimiento=movimiento, situacion=situacion)


PREFIJO_CARGA_INICIAL = "INV-INICIAL-"


def _exigir_referencia_no_reservada(
    referencia: str | None, carga_inicial: bool
) -> None:
    """DEC-AJ-68: la referencia ``INV-INICIAL-…`` (sin distinguir
    mayusculas) es de la carga inicial, un evento unico que se registra con
    su herramienta. Un ingreso o ajuste manual con esa referencia quedaria
    sin vincular a CONC-0000 y bloquearia toda conciliacion posterior. La
    base tambien la protege (trigger)."""
    usa = (referencia or "").strip().upper().startswith(PREFIJO_CARGA_INICIAL)
    if usa and not carga_inicial:
        raise PrecondicionInvalidaError(
            f"La referencia {referencia.strip()} está reservada para la carga "
            "inicial del inventario: registrá el movimiento con su origen "
            "real (compra, devolución o ajuste)."
        )


def registrar_ingreso_stock(
    contexto: ApplicationContext,
    *,
    insumo_id: str,
    usuario_id: str,
    cantidad: Decimal,
    motivo: str,
    referencia: str | None = None,
    operacion_id: str | None = None,
    lote: str | None = None,
    carga_inicial: bool = False,
) -> ResultadoMovimientoStock:
    """Entrada de existencias: suma al fisico, no toca reservas. En un
    insumo controlado por lote o serie, ``lote`` es obligatorio.
    ``carga_inicial``: solo para ``registrar_saldos`` (DEC-AJ-68)."""
    return _registrar_movimiento(
        contexto,
        insumo_id=insumo_id,
        usuario_id=usuario_id,
        tipo=TipoMovimientoInsumo.INGRESO,
        cantidad=cantidad,
        motivo=motivo,
        referencia=referencia,
        operacion_id=operacion_id,
        confirmado=True,
        lote=lote,
        carga_inicial=carga_inicial,
    )


def registrar_ajuste_stock(
    contexto: ApplicationContext,
    *,
    insumo_id: str,
    usuario_id: str,
    motivo: str,
    diferencia: Decimal | None = None,
    referencia: str | None = None,
    operacion_id: str | None = None,
    confirmado: bool = False,
    lote_id: str | None = None,
    stock_contado: Decimal | None = None,
    stock_fisico_esperado: Decimal | None = None,
    observacion: str | None = None,
) -> ResultadoMovimientoStock:
    """Ajuste manual con motivo; las reservas nunca se modifican. Dos
    modalidades, excluyentes:

    - ``diferencia`` en unidades (+ suma, - resta), como siempre.
      ``lote_id``: el lote ajustado (sin lote: stock sin lote
      identificado). Todo ajuste negativo exige ``confirmado``.
    - DEC-AJ-73, ``stock_contado``: la cantidad fisica contada, con
      ``stock_fisico_esperado`` (el fisico que vio el usuario). La
      diferencia se calcula dentro de la transaccion, con el producto
      bloqueado: si el fisico ya no es el esperado, ``STOCK_CAMBIADO`` con
      los valores actuales y no se ajusta nada; sin diferencia, se
      rechaza. Exige ``confirmado`` siempre (positivo o negativo). Solo
      productos sin lote ni serie.

    En las dos, las mismas reglas del movimiento operativo (fisico no
    negativo ni por debajo de lo reservado, motivo, reintentos).
    ``observacion``: opcional, queda en el movimiento.
    """
    if (diferencia is None) == (stock_contado is None):
        raise PrecondicionInvalidaError(
            "Un ajuste indica la diferencia o la cantidad contada: una de "
            "las dos, no ambas."
        )
    if stock_contado is None:
        if stock_fisico_esperado is not None:
            raise PrecondicionInvalidaError(
                "El stock esperado solo acompaña a la cantidad contada."
            )
        return _registrar_movimiento(
            contexto,
            insumo_id=insumo_id,
            usuario_id=usuario_id,
            tipo=tipo_de_ajuste(diferencia),
            cantidad=abs(diferencia),
            motivo=motivo,
            referencia=referencia,
            operacion_id=operacion_id,
            confirmado=confirmado,
            lote_id=lote_id,
            observacion=observacion,
        )
    if stock_fisico_esperado is None:
        raise PrecondicionInvalidaError(
            "La cantidad contada exige el stock físico que se vio al abrir "
            "el ajuste."
        )
    if lote_id is not None:
        raise PrecondicionInvalidaError(
            "El ajuste por cantidad contada es para productos sin lote ni "
            "serie: no indica un lote."
        )
    if not (motivo or "").strip():
        raise PrecondicionInvalidaError(
            "El ingreso o ajuste de stock exige un motivo."
        )
    if not stock_contado.is_finite() or stock_contado < 0:
        raise PrecondicionInvalidaError(
            "La cantidad contada tiene que ser un número mayor o igual a "
            "cero."
        )
    return _registrar_movimiento(
        contexto,
        insumo_id=insumo_id,
        usuario_id=usuario_id,
        tipo=None,
        cantidad=None,
        motivo=motivo,
        referencia=referencia,
        operacion_id=operacion_id,
        confirmado=confirmado,
        conteo=(stock_contado, stock_fisico_esperado),
        observacion=observacion,
    )


def _ajuste_por_conteo(
    insumo,
    situacion: SituacionInsumo,
    contado: Decimal,
    esperado: Decimal,
    confirmado: bool,
) -> tuple[TipoMovimientoInsumo, Decimal]:
    """DEC-AJ-73: el tipo y la cantidad del ajuste que lleva el fisico a lo
    contado, con el producto ya bloqueado. No aplica un ajuste recalculado
    sobre un stock distinto del que vio el usuario."""
    if insumo.control is not ControlInsumo.SIN_LOTE:
        raise PrecondicionInvalidaError(
            f"{insumo.codigo} se controla por lote o serie: ajustá el lote "
            "o la unidad, no la cantidad total."
        )
    fisico = insumo.stock_fisico
    if fisico != esperado:
        raise StockCambiadoError(
            f"El stock de {insumo.codigo} cambió mientras ajustabas: el "
            f"físico era {esperado} y ahora es {fisico} (reservado "
            f"{situacion.reservado}, disponible {situacion.disponible}). "
            "No se ajustó nada: revisá la cantidad contada y confirmá de "
            "nuevo.",
            {
                "insumo_id": insumo.id,
                # Como texto, igual que las cantidades del resto de la API.
                "stock_fisico": str(fisico),
                "reservado": str(situacion.reservado),
                "disponible": str(situacion.disponible),
            },
        )
    diferencia = contado - fisico
    if diferencia == 0:
        raise PrecondicionInvalidaError(
            f"La cantidad contada ({contado}) es igual al stock físico de "
            f"{insumo.codigo}: no hay diferencia que ajustar."
        )
    if contado < situacion.reservado:
        # H-1 antes de pedir la confirmacion: no se confirma algo que no se
        # puede registrar (la regla del movimiento operativo lo repite).
        ordenes = ", ".join(
            sorted({reserva.orden_id for reserva in situacion.reservas})
        )
        raise PrecondicionInvalidaError(
            f"La cantidad contada ({contado}) deja el stock físico de "
            f"{insumo.codigo} por debajo de lo reservado "
            f"({situacion.reservado} por {ordenes}): el disponible no puede "
            "quedar negativo. Regulariza antes esas reservas."
        )
    if not confirmado:
        raise ConfirmacionRequeridaError(
            f"El ajuste lleva el físico de {insumo.codigo} de {fisico} a "
            f"{contado} (diferencia {diferencia:+}); disponible "
            f"{situacion.disponible} -> {contado - situacion.reservado}. "
            "Confirmá el ajuste para registrarlo."
        )
    return tipo_de_ajuste(diferencia), abs(diferencia)


def _lote_del_movimiento(
    contexto: ApplicationContext,
    insumo,
    *,
    tipo: TipoMovimientoInsumo,
    cantidad: Decimal,
    lote: str | None,
    lote_id: str | None,
    origen: OrigenLote,
    referencia: str | None,
    usuario,
    fecha: datetime,
) -> str | None:
    """DEC-MI-10: el lote de un ingreso (se crea si es nuevo) o de un
    ajuste (existente); valida saldos con el insumo ya bloqueado."""
    if insumo.control is ControlInsumo.SIN_LOTE and not lote and not lote_id:
        return None
    estado = estado_de_lotes(contexto, insumo)
    if tipo is TipoMovimientoInsumo.INGRESO:
        validar_ingreso(insumo, estado, numero=lote, cantidad=cantidad)
        existentes = [s.lote for s in estado.lotes]
        nuevo_lote, es_nuevo = lote_para_ingreso(
            insumo,
            existentes,
            numero=lote,
            origen=origen,
            referencia=referencia,
            usuario=usuario,
            fecha=fecha,
        )
        if nuevo_lote is None:
            return None
        if es_nuevo:
            if contexto.lotes is None:
                raise PrecondicionInvalidaError(
                    "Esta persistencia no registra lotes."
                )
            contexto.lotes.agregar(nuevo_lote)
        return nuevo_lote.id
    if lote:
        raise PrecondicionInvalidaError(
            "Un ajuste nombra un lote existente, no un numero nuevo."
        )
    if tipo is TipoMovimientoInsumo.AJUSTE_NEGATIVO:
        validar_salidas(insumo, estado, [(lote_id, cantidad)])
    elif lote_id is not None:
        if insumo.control is ControlInsumo.SIN_LOTE:
            raise PrecondicionInvalidaError(
                f"El insumo {insumo.id} no se controla por lote."
            )
        saldo = next((s for s in estado.lotes if s.lote.id == lote_id), None)
        if saldo is None:
            raise PrecondicionInvalidaError(
                f"El lote {lote_id} no es del insumo {insumo.id}."
            )
        if saldo.lote.serie and saldo.saldo + cantidad > 1:
            raise PrecondicionInvalidaError(
                "Una unidad serializada no puede estar mas de una vez en "
                "stock."
            )
    return lote_id


# --- Revalidacion masiva de recursos -----------------------------------------


class ResultadoRevalidacion:
    """Valores de ``ResultadoRevalidacionOrden.resultado``."""

    TRABAJABLE = "TRABAJABLE"
    SIGUE_ESPERANDO = "SIGUE_ESPERANDO"
    OTRA_INTERVENCION = "OTRA_INTERVENCION"
    SIN_CAMBIOS = "SIN_CAMBIOS"
    ERROR = "ERROR"


@dataclass(frozen=True)
class ResultadoRevalidacionOrden:
    """Que paso con una Orden en la revalidacion masiva.

    ``detalles_revalidados``: los Detalles que tenian recursos y quedaron
    trabajables en esta revalidacion.
    """

    orden_id: str
    resultado: str
    detalle: str
    current_process: str | None = None
    estado_workflow: str | None = None
    detalles_revalidados: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResultadoRevalidacionMasiva:
    """Resumen de la revalidacion: una entrada por Orden evaluada."""

    usuario_id: str
    fecha: datetime
    ordenes: Sequence[ResultadoRevalidacionOrden]

    def _contar(self, resultado: str) -> int:
        return sum(1 for orden in self.ordenes if orden.resultado == resultado)

    @property
    def evaluadas(self) -> int:
        return len(self.ordenes)

    @property
    def trabajables(self) -> int:
        return self._contar(ResultadoRevalidacion.TRABAJABLE)

    @property
    def siguen_esperando(self) -> int:
        return self._contar(ResultadoRevalidacion.SIGUE_ESPERANDO)

    @property
    def otra_intervencion(self) -> int:
        return self._contar(ResultadoRevalidacion.OTRA_INTERVENCION)

    @property
    def sin_cambios(self) -> int:
        return self._contar(ResultadoRevalidacion.SIN_CAMBIOS)

    @property
    def errores(self) -> int:
        return self._contar(ResultadoRevalidacion.ERROR)


# La Orden sigue operando: hay Detalles trabajables o uno en ejecucion.
_OPERANDO = (
    ResultadoEvaluacionOrden.ABIERTA_TRABAJABLE,
    ResultadoEvaluacionOrden.EN_EJECUCION,
)


def _candidata(orden: OrdenReparacion) -> bool:
    """Orden abierta que espera recursos (100/120) o que tiene algun
    Detalle realmente bloqueado por recursos, este en el nodo que este."""
    if orden.esta_cerrada or orden.estado_workflow in (
        EstadoWorkflow.CANCELADA,
        EstadoWorkflow.ENTREGADA,
    ):
        return False
    return orden.current_process in NODOS_ESPERANDO_RECURSOS or bool(
        detalles_bloqueados_por_recursos(orden)
    )


def _con_factibilidad_parcial(orden: OrdenReparacion) -> bool:
    """Ya habilitada (PROC-REP-140 ocurrio) y operando mientras algun
    Detalle espera recursos."""
    return (
        orden.current_process not in NODOS_ESPERANDO_RECURSOS
        and fue_habilitada(orden)
        and situacion_de_la_orden(orden) in _OPERANDO
    )


def _describir_faltantes(faltantes: Mapping[str, Sequence[str]]) -> str:
    return "; ".join(
        f"{detalle_id} [{', '.join(insumos)}]"
        for detalle_id, insumos in sorted(faltantes.items())
        if insumos
    )


def _resultado(
    orden: OrdenReparacion,
    resultado: str,
    detalle: str,
    revalidados: Sequence[str] = (),
) -> ResultadoRevalidacionOrden:
    return ResultadoRevalidacionOrden(
        orden_id=orden.id,
        resultado=resultado,
        detalle=detalle,
        current_process=orden.current_process,
        estado_workflow=orden.estado_workflow.value,
        detalles_revalidados=tuple(revalidados),
    )


def _clasificar(
    orden: OrdenReparacion,
    revalidados: Sequence[str],
) -> ResultadoRevalidacionOrden:
    """Resultado de una Orden que esperaba en 100/120, tras 080 -> 090."""
    proceso = orden.current_process
    ultimo = orden.historial[-1].observacion if orden.historial else None
    recientes = [paso.process_id for paso in orden.historial[-3:]]
    if proceso == "PROC-REP-140" or recientes == [
        "PROC-REP-140",
        "PROC-REP-150",
        "PROC-REP-170",
    ]:
        resultado = ResultadoRevalidacion.TRABAJABLE
        detalle = "Habilitada: tiene Detalles trabajables (PROC-REP-140)."
        if proceso == "PROC-REP-170":
            detalle += " Entro a la cola con la prioridad predeterminada."
        if detalles_bloqueados_por_recursos(orden):
            detalle += " Algun Detalle sigue bloqueado por recursos."
    elif proceso in ("PROC-REP-170", "PROC-REP-211") and (
        situacion_de_la_orden(orden) in _OPERANDO
    ):
        resultado = ResultadoRevalidacion.TRABAJABLE
        detalle = (
            "Ya habilitada: sigue sin repetir PROC-REP-140, "
            f"{orden.estado_workflow.value} y con su prioridad ({proceso})."
        )
        if detalles_bloqueados_por_recursos(orden):
            detalle += " Algun Detalle sigue bloqueado por recursos."
    elif proceso == "PROC-REP-100":
        resultado = ResultadoRevalidacion.SIGUE_ESPERANDO
        detalle = f"Sigue sin recursos suficientes. {ultimo or ''}".strip()
    elif proceso == "PROC-REP-129":
        resultado = ResultadoRevalidacion.OTRA_INTERVENCION
        detalle = "Espera la autorizacion del cliente (PROC-REP-129)."
    else:
        resultado = ResultadoRevalidacion.OTRA_INTERVENCION
        detalle = f"Quedo en {proceso}: requiere revisarla."
    return _resultado(orden, resultado, detalle, revalidados)


def revalidar_ordenes_pendientes(
    contexto: ApplicationContext,
    *,
    usuario_id: str,
) -> ResultadoRevalidacionMasiva:
    """Revalida contra el stock actual los Detalles bloqueados por recursos.

    Candidatas: Ordenes abiertas en PROC-REP-100/120 o con algun Detalle
    realmente bloqueado por recursos, sin depender del nodo principal.
    Cada una se procesa por separado, en su seccion critica, con la misma
    pregunta de PROC-REP-080 (``faltantes_de_detalles_bloqueados``):

    - Si ningun Detalle bloqueado tiene recursos todavia, la Orden no se
      toca (SIGUE_ESPERANDO): revalidar otra vez no duplica transiciones.
    - Esperando recursos (100/120): las transiciones existentes -110 No ->
      120 desde 100, y 120 -> 080 -> 090 -> 140 | 100-; una Orden ya
      habilitada no repite 140: 090 -> 211 y vuelve a la cola con su
      prioridad (``habilitar_o_reevaluar``).
    - Factibilidad parcial (habilitada y operando): los Detalles con
      recursos pasan a SIN_BLOQUEO como accion funcional, sin recorrer
      nodos ni repetir 140, sin tocar la toma, la Ejecucion en curso ni la
      prioridad (``desbloquear_detalles_con_recursos``).
    - En otra espera (revision tecnica, decision del cliente): se informa
      sin modificarla.

    Nunca reserva stock (la reserva sigue en PROC-REP-185) ni evalua
    Detalles pendientes de autorizacion o de revision. Una Orden que
    cambio en el medio no se toca (SIN_CAMBIOS); un error en una no frena
    a las demas.
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    validar_alguno_de(usuario, ROLES_REVALIDACION_RECURSOS)
    fecha = contexto.ahora()

    candidatas = sorted(
        (
            orden
            for orden in contexto.ordenes.listar_abiertas()
            if _candidata(orden)
        ),
        key=lambda orden: (orden.created_at, orden.id),
    )
    resultados: list[ResultadoRevalidacionOrden] = []
    for candidata in candidatas:
        try:
            resultados.append(
                _revalidar_una(contexto, candidata.id, usuario.id, fecha)
            )
        except PrecondicionInvalidaError as error:
            pendientes = sorted(detalles_pendientes_de_autorizacion(candidata))
            detalle = str(error)
            if pendientes:
                detalle = (
                    "Espera tambien la decision del cliente sobre "
                    f"{', '.join(pendientes)}: la revalidacion no la presume. "
                    "Registra la decision (o forza el Detalle bloqueado)."
                )
            resultados.append(
                _resultado(
                    candidata, ResultadoRevalidacion.OTRA_INTERVENCION, detalle
                )
            )
        except (DomainError, RepositoryError) as error:
            resultados.append(
                ResultadoRevalidacionOrden(
                    orden_id=candidata.id,
                    resultado=ResultadoRevalidacion.ERROR,
                    detalle=str(error),
                )
            )
    return ResultadoRevalidacionMasiva(
        usuario_id=usuario.id, fecha=fecha, ordenes=resultados
    )


def _revalidar_una(
    contexto: ApplicationContext,
    orden_id: str,
    usuario_id: str,
    fecha: datetime,
) -> ResultadoRevalidacionOrden:
    with (
        contexto.transaccion(),
        orden_para_modificar(contexto, orden_id) as orden,
    ):
        if not _candidata(orden):
            return _resultado(
                orden,
                ResultadoRevalidacion.SIN_CAMBIOS,
                f"Ya no espera recursos ({orden.current_process}): no se "
                "modifico.",
            )
        esperando = orden.current_process in NODOS_ESPERANDO_RECURSOS
        if not esperando and not _con_factibilidad_parcial(orden):
            return _resultado(
                orden,
                ResultadoRevalidacion.OTRA_INTERVENCION,
                "Tiene Detalles bloqueados por recursos, pero la Orden "
                f"espera otra intervencion ({orden.current_process}): no se "
                "modifico.",
            )

        faltantes = faltantes_de_detalles_bloqueados(
            orden,
            insumos=contexto.catalogos.listar_insumos(),
            insumos_previstos=(
                contexto.catalogos.listar_tipo_reparacion_insumos()
            ),
            reservas_externas=cargar_reservas_externas(
                orden.id, contexto.ordenes
            ),
            requisitos=requisitos_de_insumo(contexto),
        )
        con_recursos = sorted(
            detalle_id
            for detalle_id, insumos in faltantes.items()
            if not insumos
        )
        sin_recursos = _describir_faltantes(faltantes)
        ya_trabajable = (
            esperando
            and situacion_de_la_orden(orden)
            is ResultadoEvaluacionOrden.ABIERTA_TRABAJABLE
        )
        if not con_recursos and not ya_trabajable:
            detalle = (
                f"Sin recursos todavia: {sin_recursos}. No se modifico."
                if sin_recursos
                else "Sin Detalles bloqueados por recursos para revalidar."
            )
            pendientes = sorted(detalles_pendientes_de_autorizacion(orden))
            if pendientes:
                detalle += (
                    " Espera tambien la decision del cliente sobre "
                    f"{', '.join(pendientes)}."
                )
            return _resultado(
                orden, ResultadoRevalidacion.SIGUE_ESPERANDO, detalle
            )

        if not esperando:
            orden = desbloquear_detalles_con_recursos(
                orden,
                detalle_ids=con_recursos,
                usuario_id=usuario_id,
                fecha=fecha,
            )
            contexto.ordenes.guardar(orden)
            detalle = (
                f"Factibilidad parcial: {', '.join(con_recursos)} ya tiene "
                f"recursos y quedo trabajable. La Orden sigue en "
                f"{orden.current_process}: sin nueva habilitacion; toma, "
                "Ejecucion y prioridad sin cambios."
            )
            if sin_recursos:
                detalle += f" Sin recursos todavia: {sin_recursos}."
            return _resultado(
                orden, ResultadoRevalidacion.TRABAJABLE, detalle, con_recursos
            )

        orden = registrar_accion_funcional(
            orden,
            accion_id=ACCION_REVALIDAR_RECURSOS,
            accion="REVALIDAR_RECURSOS",
            fecha=fecha,
            usuario_id=usuario_id,
            observacion="Revalidacion de las Ordenes que esperan recursos",
        )
        if orden.current_process == "PROC-REP-100":
            orden = registrar_espera_recursos(orden, fecha=fecha)
        orden = _validar_y_habilitar(contexto, orden, fecha=fecha)
        contexto.ordenes.guardar(orden)
    sigue_bloqueado = set(detalles_bloqueados_por_recursos(orden))
    return _clasificar(
        orden,
        [d for d in con_recursos if d not in sigue_bloqueado],
    )
