"""REQ023 (DEC-AJ-99): edicion administrativa de una Orden entregada (JSON).

Comando compuesto sobre los casos de uso de siempre: una sola escritura,
la Orden sigue ENTREGADA, el override no amplia permisos fuera de su Orden
y una operacion que falla no deja nada a medias.
"""

from decimal import Decimal

import pytest

from app.application.edicion_administrativa import (
    OperacionEdicion,
    OrdenModificadaError,
    OrdenNoEditableError,
    editar_orden_entregada,
    version_de,
)
from app.application.finanzas import anular_pago_de_orden
from app.services.edicion_administrativa import (
    override_vigente,
    referencia_automatica,
)
from app.services.exceptions import PrecondicionInvalidaError
from tests.fixtures import api_salidas as f
from tests.fixtures import iteracion1 as it


@pytest.fixture
def cliente(tmp_path):
    with f.cliente_http(tmp_path) as test_client:
        yield test_client


@pytest.fixture
def contexto(cliente):
    return cliente.app.state.contexto


@pytest.fixture
def entregada(cliente):
    return it.entregada(cliente)


def _orden(contexto, orden_id):
    return contexto.ordenes.obtener(orden_id)


def _editar(contexto, orden_id, *operaciones, usuario=f.ADMINISTRADOR,
            motivo=None, aplicar=True):
    return editar_orden_entregada(
        contexto,
        orden_id=orden_id,
        usuario_id=usuario,
        version_esperada=version_de(_orden(contexto, orden_id)),
        operaciones=list(operaciones),
        motivo=motivo,
        aplicar=aplicar,
    )


def test_corrige_cliente_e_ingreso_y_sigue_entregada(contexto, entregada):
    antes = _orden(contexto, entregada)
    resultado = _editar(
        contexto,
        entregada,
        OperacionEdicion(
            "EDITAR_CLIENTE",
            {"nombre_apellido": "Ana Correcta", "telefono": "1155550000"},
        ),
        OperacionEdicion(
            "CORREGIR_INGRESO", {"falla_reportada": "No carga (corregida)"}
        ),
        usuario=f.RECEPCION,
    )
    despues = _orden(contexto, entregada)
    assert despues.estado_workflow is antes.estado_workflow
    assert despues.current_process == antes.current_process
    assert despues.cliente.nombre_apellido == "Ana Correcta"
    assert despues.equipo.falla_reportada == "No carga (corregida)"
    (edicion,) = despues.ediciones_administrativas
    assert edicion.motivo is None
    assert edicion.version_anterior == version_de(antes)
    assert {c.operacion for c in edicion.cambios} >= {
        "EDITAR_CLIENTE",
        "CORREGIR_INGRESO",
    }
    assert despues.historial[-1].referencia_id == "ACC-REP-088"
    assert resultado.aplicada


def test_sin_motivo_los_servicios_reciben_la_referencia_automatica(
    contexto, entregada
):
    orden = _orden(contexto, entregada)
    pago = orden.resumen_pago.pagos[0]
    _editar(contexto, entregada, OperacionEdicion("ANULAR_PAGO",
                                                   {"pago_id": pago.id}))
    despues = _orden(contexto, entregada)
    anulado = next(p for p in despues.resumen_pago.pagos if p.id == pago.id)
    edicion = despues.ediciones_administrativas[-1]
    assert anulado.anulacion.motivo == referencia_automatica(edicion.id)
    assert despues.saldo == pago.monto
    assert despues.estado_workflow.value == "ENTREGADA"


def test_con_motivo_queda_el_escrito(contexto, entregada):
    pago = _orden(contexto, entregada).resumen_pago.pagos[0]
    _editar(
        contexto,
        entregada,
        OperacionEdicion("ANULAR_PAGO", {"pago_id": pago.id}),
        motivo="Pago cargado dos veces",
    )
    despues = _orden(contexto, entregada)
    anulado = next(p for p in despues.resumen_pago.pagos if p.id == pago.id)
    assert anulado.anulacion.motivo == "Pago cargado dos veces"
    assert despues.ediciones_administrativas[-1].motivo == (
        "Pago cargado dos veces"
    )


def test_pago_posterior_a_la_entrega_por_el_saldo(contexto, entregada):
    pago = _orden(contexto, entregada).resumen_pago.pagos[0]
    _editar(
        contexto,
        entregada,
        OperacionEdicion("ANULAR_PAGO", {"pago_id": pago.id}),
        OperacionEdicion(
            "REGISTRAR_PAGO",
            {"monto": str(pago.monto), "metodo": pago.metodo},
        ),
    )
    despues = _orden(contexto, entregada)
    assert despues.saldo == Decimal("0")
    assert despues.resumen_pago.pagos[-1].tipo_pago.value == "FINAL"


def test_una_operacion_que_falla_no_deja_nada(contexto, entregada, tmp_path):
    antes = f.archivo(tmp_path, entregada)
    with pytest.raises(Exception):
        _editar(
            contexto,
            entregada,
            OperacionEdicion(
                "EDITAR_CLIENTE",
                {"nombre_apellido": "No debe quedar", "telefono": "11"},
            ),
            OperacionEdicion("ANULAR_PAGO", {"pago_id": "PAG-INEXISTENTE"}),
        )
    assert f.archivo(tmp_path, entregada) == antes
    assert override_vigente() is None


def test_la_vista_previa_no_escribe(contexto, entregada, tmp_path):
    antes = f.archivo(tmp_path, entregada)
    resultado = _editar(
        contexto,
        entregada,
        OperacionEdicion(
            "CORREGIR_INGRESO", {"falla_reportada": "Solo vista previa"}
        ),
        aplicar=False,
    )
    assert not resultado.aplicada
    assert resultado.orden.equipo.falla_reportada == "Solo vista previa"
    assert f.archivo(tmp_path, entregada) == antes


def test_version_vieja_rechaza_con_409(contexto, entregada):
    vieja = version_de(_orden(contexto, entregada))
    _editar(
        contexto,
        entregada,
        OperacionEdicion("CORREGIR_INGRESO", {"falla_reportada": "Primera"}),
    )
    with pytest.raises(OrdenModificadaError):
        editar_orden_entregada(
            contexto,
            orden_id=entregada,
            usuario_id=f.ADMINISTRADOR,
            version_esperada=vieja,
            operaciones=[
                OperacionEdicion(
                    "CORREGIR_INGRESO", {"falla_reportada": "Segunda"}
                )
            ],
        )
    assert _orden(contexto, entregada).equipo.falla_reportada == "Primera"


def test_tecnico_no_edita(contexto, entregada):
    with pytest.raises(PrecondicionInvalidaError):
        _editar(
            contexto,
            entregada,
            OperacionEdicion("CORREGIR_INGRESO", {"falla_reportada": "x"}),
            usuario=f.TECNICO,
        )


def test_orden_abierta_no_se_edita_por_aca(cliente, contexto):
    abierta = f.definida(cliente)
    with pytest.raises(OrdenNoEditableError):
        _editar(
            contexto,
            abierta,
            OperacionEdicion("CORREGIR_INGRESO", {"falla_reportada": "x"}),
        )


def test_fuera_del_override_la_orden_entregada_sigue_cerrada(
    contexto, entregada
):
    pago = _orden(contexto, entregada).resumen_pago.pagos[0]
    with pytest.raises(PrecondicionInvalidaError):
        anular_pago_de_orden(
            contexto,
            orden_id=entregada,
            pago_id=pago.id,
            usuario_id=f.ADMINISTRADOR,
            motivo="Fuera de la edicion",
        )


def test_recepcion_anula_pago_solo_dentro_del_override(contexto, entregada):
    """16.1 (opcion D): Recepcion no tiene PAGO_ANULAR; dentro de la edicion
    de ESTA Orden, ORDEN_ENTREGADA_EDITAR lo habilita."""
    pago = _orden(contexto, entregada).resumen_pago.pagos[0]
    _editar(
        contexto,
        entregada,
        OperacionEdicion("ANULAR_PAGO", {"pago_id": pago.id}),
        usuario=f.RECEPCION,
    )
    assert _orden(contexto, entregada).saldo == pago.monto


def test_registrar_y_anular_trabajo(contexto, entregada):
    total = _orden(contexto, entregada).total
    _editar(
        contexto,
        entregada,
        OperacionEdicion(
            "REGISTRAR_TRABAJO_REALIZADO", {"tipo_reparacion_id": f.BATERIA}
        ),
    )
    orden = _orden(contexto, entregada)
    nuevo = orden.reparaciones_detail[-1]
    assert nuevo.estado.value == "COMPLETO"
    assert nuevo.registrado_por_correccion == (
        orden.ediciones_administrativas[-1].id
    )
    assert not nuevo.autorizaciones
    assert orden.total == total + nuevo.precio
    assert len(orden.ejecuciones) == 1
    _editar(
        contexto,
        entregada,
        OperacionEdicion("ANULAR_TRABAJO", {"detalle_id": nuevo.id}),
    )
    orden = _orden(contexto, entregada)
    anulado = orden.reparaciones_detail[-1]
    assert anulado.estado.value == "CANCELADO"
    assert anulado.cancelacion.origen.value == "CORRECCION_ADMINISTRATIVA"
    assert orden.total == total
    assert orden.estado_workflow.value == "ENTREGADA"


def test_corregir_la_fecha_efectiva_de_la_entrega(contexto, entregada):
    from app.services.ordenes import fecha_de_entrega

    orden = _orden(contexto, entregada)
    efectiva = orden.created_at + (orden.entrega.fecha - orden.created_at) / 2
    _editar(
        contexto,
        entregada,
        OperacionEdicion(
            "CORREGIR_ENTREGA", {"fecha_efectiva": efectiva.isoformat()}
        ),
    )
    despues = _orden(contexto, entregada)
    assert despues.entrega == orden.entrega
    assert fecha_de_entrega(despues) == efectiva
    assert despues.correcciones_entrega[-1].fecha_efectiva == efectiva


def test_registrar_repuesto_sin_stock_suficiente_se_rechaza(
    contexto, entregada, tmp_path
):
    disponible = f.stock(tmp_path)
    with pytest.raises(PrecondicionInvalidaError):
        _editar(
            contexto,
            entregada,
            OperacionEdicion(
                "REGISTRAR_REPUESTO",
                {
                    "detalle_id": "DET-001",
                    "insumo_id": f.INSUMO_BATERIA,
                    "cantidad": str(disponible + 1),
                },
            ),
        )
    assert f.stock(tmp_path) == disponible


def test_registrar_repuesto_baja_el_stock(contexto, entregada, tmp_path):
    disponible = f.stock(tmp_path)
    _editar(
        contexto,
        entregada,
        OperacionEdicion(
            "REGISTRAR_REPUESTO",
            {
                "detalle_id": "DET-001",
                "insumo_id": f.INSUMO_BATERIA,
                "cantidad": "1",
            },
        ),
    )
    assert f.stock(tmp_path) == disponible - 1
    movimiento = _orden(contexto, entregada).movimientos_insumo[-1]
    assert movimiento.tipo.value == "CONSUMO_POR_CORRECCION"
    assert movimiento.ejecucion_id is None


def _repuesto(cantidad, lote_id=None, insumo=f.INSUMO_BATERIA):
    datos = {
        "detalle_id": "DET-001",
        "insumo_id": insumo,
        "cantidad": cantidad,
    }
    if lote_id is not None:
        datos["lote_id"] = lote_id
    return OperacionEdicion("REGISTRAR_REPUESTO", datos)


def test_i03_no_deja_negativo_el_stock_disponible(
    cliente, contexto, entregada, tmp_path
):
    """16.8: lo que reservan otras Ordenes no esta disponible. Un consumo
    por correccion que alcanzaria con el fisico pero no con el disponible
    se rechaza y no escribe nada: primero se regulariza el inventario."""
    from app.services.inventario_global import cantidad_reservada_global

    otra = f.definida(cliente)
    f.tomada(cliente, otra)
    f.iniciar(cliente, otra)
    reservado = cantidad_reservada_global(
        f.INSUMO_BATERIA,
        contexto.ordenes.listar_con_reservas([f.INSUMO_BATERIA]),
    )
    assert reservado > 0
    fisico = f.stock(tmp_path)
    antes = _orden(contexto, entregada)
    with pytest.raises(PrecondicionInvalidaError, match="disponible"):
        _editar(
            contexto,
            entregada,
            _repuesto(str(fisico - reservado + 1)),
        )
    assert f.stock(tmp_path) == fisico
    assert _orden(contexto, entregada) == antes
    # Lo disponible exacto si se registra y deja el disponible en cero.
    _editar(contexto, entregada, _repuesto(str(fisico - reservado)))
    assert f.stock(tmp_path) == reservado


@pytest.fixture
def con_lote(contexto, tmp_path):
    """INS-001 controlado por lote: el stock existente queda «sin lote
    identificado» y entra un lote L-REQ023 con 2 unidades (ingreso de
    siempre, DEC-MI-10). En JSON la configuracion es de solo lectura
    (DC23): el control se fija en el catalogo sembrado."""
    import json

    from app.application import registrar_ingreso_stock
    from app.application.lotes import saldos_de_insumo

    ruta = tmp_path / "catalogs" / "insumos.json"
    insumos = json.loads(ruta.read_text(encoding="utf-8"))
    for insumo in insumos:
        if insumo["id"] == f.INSUMO_BATERIA:
            insumo["control"] = "LOTE"
    ruta.write_text(json.dumps(insumos), encoding="utf-8")
    registrar_ingreso_stock(
        contexto,
        insumo_id=f.INSUMO_BATERIA,
        usuario_id=f.ADMINISTRADOR,
        cantidad=Decimal("2"),
        motivo="Compra.",
        lote="L-REQ023",
    )
    estado = saldos_de_insumo(contexto, f.INSUMO_BATERIA)
    (lote,) = [s.lote for s in estado.lotes if s.lote.numero == "L-REQ023"]
    return lote.id


def _saldo(contexto, lote_id):
    from app.application.lotes import saldos_de_insumo

    estado = saldos_de_insumo(contexto, f.INSUMO_BATERIA)
    (saldo,) = [s.saldo for s in estado.lotes if s.lote.id == lote_id]
    return saldo, estado.sin_lote_identificado


def test_i03_consume_de_un_lote_con_saldo(contexto, entregada, con_lote):
    sin_lote = _saldo(contexto, con_lote)[1]
    _editar(contexto, entregada, _repuesto("1", lote_id=con_lote))
    movimiento = _orden(contexto, entregada).movimientos_insumo[-1]
    assert movimiento.tipo.value == "CONSUMO_POR_CORRECCION"
    assert movimiento.lote_id == con_lote
    # El saldo del lote ve el consumo (la Orden no tiene una RESERVA de
    # ese lote) y el stock sin lote identificado no cambia.
    assert _saldo(contexto, con_lote) == (Decimal("1"), sin_lote)


def test_i03_no_deja_negativo_un_lote(contexto, entregada, con_lote):
    antes = _orden(contexto, entregada)
    with pytest.raises(PrecondicionInvalidaError, match="no alcanza"):
        _editar(contexto, entregada, _repuesto("3", lote_id=con_lote))
    assert _orden(contexto, entregada) == antes
    assert _saldo(contexto, con_lote)[0] == Decimal("2")


def test_i03_en_un_insumo_con_lote_sin_lote_alcanza_el_no_identificado(
    contexto, entregada, con_lote
):
    """Sin lote, sale del stock sin lote identificado; si no alcanza, hay
    que elegir el lote (como en el cierre de una ejecucion)."""
    sin_lote = _saldo(contexto, con_lote)[1]
    with pytest.raises(PrecondicionInvalidaError, match="elegi el lote"):
        _editar(contexto, entregada, _repuesto(str(sin_lote + 1)))
    # Dos consumos del mismo lote en una misma edicion cuentan juntos.
    with pytest.raises(PrecondicionInvalidaError, match="no alcanza"):
        _editar(
            contexto,
            entregada,
            _repuesto("2", lote_id=con_lote),
            _repuesto("1", lote_id=con_lote),
        )
    assert _saldo(contexto, con_lote)[0] == Decimal("2")


# --- P2-47: un consumo por correccion se corrige otra vez -----------------


def _devolver(consumo_id, cantidad):
    return OperacionEdicion(
        "DEVOLVER_REPUESTO", {"consumo_id": consumo_id, "cantidad": cantidad}
    )


def _ultimo_movimiento(contexto, orden_id):
    return _orden(contexto, orden_id).movimientos_insumo[-1]


def test_p2_47_un_consumo_por_correccion_se_devuelve_en_otra_edicion(
    cliente, contexto, entregada, tmp_path
):
    """La devolucion de siempre (DEC-MI-10) referencia el consumo por
    correccion: vuelve al stock, no supera lo consumido y la Orden sigue
    ENTREGADA. La API lo lista con lo ya devuelto."""
    disponible = f.stock(tmp_path)
    _editar(contexto, entregada, _repuesto("2"))
    consumo = _ultimo_movimiento(contexto, entregada)
    assert f.stock(tmp_path) == disponible - 2

    _editar(contexto, entregada, _devolver(consumo.id, "1"))
    devolucion = _ultimo_movimiento(contexto, entregada)
    assert devolucion.tipo.value == "DEVOLUCION"
    assert devolucion.movimiento_origen_id == consumo.id
    assert devolucion.ejecucion_id is None
    assert f.stock(tmp_path) == disponible - 1

    with pytest.raises(PrecondicionInvalidaError, match="quedan 1"):
        _editar(contexto, entregada, _devolver(consumo.id, "2"))
    _editar(contexto, entregada, _devolver(consumo.id, "1"))
    assert f.stock(tmp_path) == disponible

    orden = f.ok(cliente.get(f"/api/orders/{entregada}"))
    assert orden["estado_workflow"] == "ENTREGADA"
    (listado,) = [
        c for c in orden["consumos_insumo"] if c["id"] == consumo.id
    ]
    assert listado["tipo"] == "CONSUMO_POR_CORRECCION"
    assert Decimal(listado["devuelto"]) == Decimal("2")
    assert len(orden["ediciones_administrativas"]) == 3


def test_p2_47_la_devolucion_vuelve_al_lote_del_consumo(
    contexto, entregada, con_lote
):
    _editar(contexto, entregada, _repuesto("2", lote_id=con_lote))
    consumo = _ultimo_movimiento(contexto, entregada)
    assert _saldo(contexto, con_lote)[0] == Decimal("0")
    sin_lote = _saldo(contexto, con_lote)[1]
    _editar(contexto, entregada, _devolver(consumo.id, "1"))
    devolucion = _ultimo_movimiento(contexto, entregada)
    assert devolucion.lote_id == con_lote
    assert _saldo(contexto, con_lote) == (Decimal("1"), sin_lote)


def test_p2_47_fuera_de_la_edicion_no_se_devuelve(
    cliente, contexto, entregada
):
    """La ruta de devolucion de Inventario sigue sin tocar una Orden
    entregada: el consumo por correccion solo se corrige con otra edicion."""
    _editar(contexto, entregada, _repuesto("1"))
    consumo = _ultimo_movimiento(contexto, entregada)
    respuesta = cliente.post(
        f"/api/orders/{entregada}/consumptions/{consumo.id}/return",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "cantidad": "1",
            "motivo": "Sobraba.",
        },
    )
    assert respuesta.status_code in (409, 422)
    assert _ultimo_movimiento(contexto, entregada).id == consumo.id


def test_i01_devolver_un_consumo_de_la_ejecucion(
    contexto, entregada, tmp_path
):
    """I-01 con el CONSUMO de siempre, tambien dentro de la edicion."""
    consumo = next(
        m
        for m in _orden(contexto, entregada).movimientos_insumo
        if m.tipo.value == "CONSUMO"
    )
    disponible = f.stock(tmp_path)
    _editar(contexto, entregada, _devolver(consumo.id, str(consumo.cantidad)))
    devolucion = _ultimo_movimiento(contexto, entregada)
    assert devolucion.movimiento_origen_id == consumo.id
    assert devolucion.ejecucion_id == consumo.ejecucion_id
    assert f.stock(tmp_path) == disponible + consumo.cantidad


def test_t05_conserva_la_ejecucion_y_expone_el_dato_vigente(
    cliente, contexto, entregada
):
    """T-05: la Ejecucion registrada no cambia ni hay una nueva; el dato
    corregido se consulta como vigente (API) y los reportes atribuyen la
    Orden al tecnico vigente."""
    from app.application.reporting.definiciones import hechos_de

    antes = _orden(contexto, entregada)
    (ejecucion,) = antes.ejecuciones
    assert ejecucion.usuario_id == f.TECNICO
    _editar(
        contexto,
        entregada,
        OperacionEdicion(
            "CORREGIR_EJECUCION",
            {
                "ejecucion_id": ejecucion.id,
                "campo": "usuario_id",
                "nuevo": f.TECNICO_B,
            },
        ),
        OperacionEdicion(
            "CORREGIR_EJECUCION",
            {
                "ejecucion_id": ejecucion.id,
                "campo": "observaciones",
                "nuevo": "Se cambio la bateria y el flex.",
            },
        ),
    )
    despues = _orden(contexto, entregada)
    assert despues.ejecuciones == antes.ejecuciones
    hechos = hechos_de(despues)
    assert hechos.tecnico_ultimo == f.TECNICO_B
    assert hechos.tecnicos == frozenset({f.TECNICO_B})

    leida = f.ok(cliente.get(f"/api/orders/{entregada}"))
    (salida,) = leida["ejecuciones"]
    assert salida["usuario_id"] == f.TECNICO
    assert salida["correccion_vigente"] == {
        "usuario_id": f.TECNICO_B,
        "observaciones": "Se cambio la bateria y el flex.",
    }
    filas = f.ok(
        cliente.get(
            "/api/reports/dashboard/orders",
            params={"tecnico": f.TECNICO_B},
        )
    )["filas"]
    assert entregada in [fila["codigo"] for fila in filas]
    filas = f.ok(
        cliente.get(
            "/api/reports/dashboard/orders", params={"tecnico": f.TECNICO}
        )
    )["filas"]
    assert entregada not in [fila["codigo"] for fila in filas]


@pytest.mark.parametrize(
    ("campo", "nuevo", "error"),
    [
        ("usuario_id", "TECH-999", "DatosInvalidosError"),
        ("usuario_id", f.RECEPCION, "PrecondicionInvalidaError"),
        ("inicio", "no es fecha", "DatosInvalidosError"),
        ("inicio", "2026-01-01T10:00:00", "DatosInvalidosError"),
        ("fin", "2020-01-01T10:00:00+00:00", "DatosInvalidosError"),
        ("fin", "2999-01-01T10:00:00+00:00", "DatosInvalidosError"),
    ],
)
def test_t05_valida_el_dato_corregido(
    contexto, entregada, campo, nuevo, error
):
    """El tecnico existe y puede ejecutar; las fechas son validas, con zona,
    no futuras y el inicio no queda despues del fin. Nada se guarda."""
    antes = _orden(contexto, entregada)
    (ejecucion,) = antes.ejecuciones
    with pytest.raises(Exception) as rechazo:
        _editar(
            contexto,
            entregada,
            OperacionEdicion(
                "CORREGIR_EJECUCION",
                {"ejecucion_id": ejecucion.id, "campo": campo, "nuevo": nuevo},
            ),
        )
    assert error in [c.__name__ for c in type(rechazo.value).__mro__]
    assert _orden(contexto, entregada) == antes


def test_reportes_cierre_con_las_fechas_registradas(contexto, entregada):
    """DEC-AJ-99 (16.7): el cierre de una Orden editada es el registro de la
    entrega (lo que PostgreSQL guarda en cerrada_en); con la entrega
    corregida, su fecha efectiva. La edicion no es un cierre nuevo."""
    from app.application.reporting.definiciones import cerrada_en

    entregada_registrada = _orden(contexto, entregada).entrega.fecha
    assert cerrada_en(_orden(contexto, entregada)) == entregada_registrada
    _editar(
        contexto,
        entregada,
        OperacionEdicion("CORREGIR_INGRESO", {"falla_reportada": "No carga"}),
    )
    editada = _orden(contexto, entregada)
    assert editada.updated_at > entregada_registrada
    assert cerrada_en(editada) == entregada_registrada
    creada = editada.created_at
    efectiva = creada + (entregada_registrada - creada) / 2
    _editar(
        contexto,
        entregada,
        OperacionEdicion(
            "CORREGIR_ENTREGA", {"fecha_efectiva": efectiva.isoformat()}
        ),
    )
    assert cerrada_en(_orden(contexto, entregada)) == efectiva


def test_el_detalle_de_la_edicion_no_guarda_el_pin_ni_secretos(tmp_path):
    """Auditoria (16.12): el detalle JSONB guarda la trazabilidad de los
    cambios (operacion, entidad, campo, anterior, nuevo) con campos de una
    lista cerrada: nunca el PIN de desbloqueo ni credenciales."""
    import json

    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    pin = "Clave 7391-xq"
    f.sembrar(tmp_path)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as http:
        orden_id = f.definida(http)
        f.ok(
            http.put(
                f"/api/orders/{orden_id}/unlock-pin",
                json={"usuario_id": f.RECEPCION, "pin": pin},
            )
        )
        f.tomada(http, orden_id)
        f.ejecutar(http, orden_id, "DET-001", f.BATERIA)
        f.ok(f.aprobar(http, orden_id, "DET-001"))
        f.notificar_pagar_entregar(http, orden_id)
        orden = f.ok(http.get(f"/api/orders/{orden_id}"))
        (ejecucion,) = orden["ejecuciones"]
        operaciones = [
            (
                "EDITAR_CLIENTE",
                {"nombre_apellido": "Ana Correcta", "telefono": "1155550000"},
            ),
            ("CORREGIR_INGRESO", {"falla_reportada": "No carga"}),
            (
                "CORREGIR_EJECUCION",
                {
                    "ejecucion_id": ejecucion["id"],
                    "campo": "observaciones",
                    "nuevo": "Bateria nueva.",
                },
            ),
        ]
        f.ok(
            http.post(
                f"/api/orders/{orden_id}/administrative-edit",
                json={
                    "usuario_id": f.ADMINISTRADOR,
                    "version_esperada": orden["version_edicion"],
                    "operaciones": [
                        {"tipo": tipo, "datos": datos}
                        for tipo, datos in operaciones
                    ],
                },
            )
        )
        leida = http.get(f"/api/orders/{orden_id}")
        (edicion,) = leida.json()["ediciones_administrativas"]
    assert edicion["cambios"]
    assert pin not in leida.text
    for archivo in tmp_path.rglob("*.json"):
        assert pin not in archivo.read_text(encoding="utf-8"), archivo
    prohibidos = ("pin", "password", "contrasena", "token", "secret", "clave")
    for cambio in edicion["cambios"]:
        assert set(cambio) == {
            "operacion",
            "entidad",
            "entidad_id",
            "campo",
            "anterior",
            "nuevo",
        }
        assert not any(p in cambio["campo"].lower() for p in prohibidos)
    assert "Ana Correcta" in json.dumps(edicion["cambios"])


# --- API -------------------------------------------------------------------


def _cuerpo(orden: dict, usuario=f.ADMINISTRADOR, motivo=None, **datos):
    return {
        "usuario_id": usuario,
        "version_esperada": orden["version_edicion"],
        "motivo": motivo,
        "operaciones": [
            {
                "tipo": "CORREGIR_INGRESO",
                "datos": {"falla_reportada": datos.get("falla", "Por API")},
            }
        ],
    }


def test_api_vista_previa_y_guardado(cliente, entregada):
    orden = f.ok(cliente.get(f"/api/orders/{entregada}"))
    assert orden["edicion_administrativa_disponible"] is True
    assert orden["version_edicion"]
    previa = f.ok(
        cliente.post(
            f"/api/orders/{entregada}/administrative-edit/preview",
            json=_cuerpo(orden),
        )
    )
    assert previa["aplicada"] is False
    assert previa["orden"]["equipo"]["falla_reportada"] == "Por API"
    sin_cambios = f.ok(cliente.get(f"/api/orders/{entregada}"))
    assert sin_cambios["version_edicion"] == orden["version_edicion"]

    guardada = f.ok(
        cliente.post(
            f"/api/orders/{entregada}/administrative-edit",
            json=_cuerpo(orden, motivo="Error de tipeo"),
        )
    )
    assert guardada["aplicada"] is True
    assert guardada["orden"]["estado_workflow"] == "ENTREGADA"
    (edicion,) = guardada["orden"]["ediciones_administrativas"]
    assert edicion["motivo"] == "Error de tipeo"
    assert guardada["orden"]["version_edicion"] != orden["version_edicion"]


def test_api_version_vieja_es_409(cliente, entregada):
    orden = f.ok(cliente.get(f"/api/orders/{entregada}"))
    f.ok(
        cliente.post(
            f"/api/orders/{entregada}/administrative-edit",
            json=_cuerpo(orden),
        )
    )
    f.conflicto(
        cliente.post(
            f"/api/orders/{entregada}/administrative-edit",
            json=_cuerpo(orden, falla="Otra"),
        ),
        "ORDEN_MODIFICADA",
    )


def test_api_tecnico_no_edita(cliente, entregada):
    orden = f.ok(cliente.get(f"/api/orders/{entregada}"))
    respuesta = cliente.post(
        f"/api/orders/{entregada}/administrative-edit",
        json=_cuerpo(orden, usuario=f.TECNICO),
    )
    assert respuesta.status_code in (403, 409), respuesta.text


def test_api_orden_abierta_no_ofrece_edicion(cliente):
    abierta = f.ok(cliente.get(f"/api/orders/{f.definida(cliente)}"))
    assert abierta["edicion_administrativa_disponible"] is False
    assert abierta["version_edicion"] is None


# --- Contingencia (16.13) ----------------------------------------------------


@pytest.fixture
def edicion_desactivada():
    from app.services.edicion_administrativa import (
        configurar_edicion_administrativa,
    )

    configurar_edicion_administrativa(False)
    yield
    configurar_edicion_administrativa(True)


def test_desactivada_rechaza_y_sigue_leyendo_lo_guardado(
    cliente, entregada, request
):
    orden = f.ok(cliente.get(f"/api/orders/{entregada}"))
    f.ok(
        cliente.post(
            f"/api/orders/{entregada}/administrative-edit",
            json=_cuerpo(orden),
        )
    )
    request.getfixturevalue("edicion_desactivada")
    leida = f.ok(cliente.get(f"/api/orders/{entregada}"))
    assert leida["edicion_administrativa_disponible"] is False
    assert len(leida["ediciones_administrativas"]) == 1
    assert leida["equipo"]["falla_reportada"] == "Por API"
    f.conflicto(
        cliente.post(
            f"/api/orders/{entregada}/administrative-edit",
            json={**_cuerpo(orden), "version_esperada": "x"},
        ),
        "EDICION_DESACTIVADA",
    )


def test_settings_apagan_las_dos_funciones(tmp_path):
    from app.core.config import Settings
    from app.domain.models import OrigenOrden
    from app.domain.politicas import (
        configurar_autorizacion_automatica,
        politica_de,
    )
    from app.main import create_app
    from app.services.edicion_administrativa import (
        configurar_edicion_administrativa,
        edicion_habilitada,
    )

    try:
        create_app(
            Settings(
                data_dir=tmp_path,
                edicion_administrativa=False,
                autorizacion_automatica=False,
            )
        )
        assert not edicion_habilitada()
        assert not politica_de(
            OrigenOrden.CLIENTE_EXTERNO
        ).autoriza_trabajos_al_definirse
    finally:
        configurar_edicion_administrativa(True)
        configurar_autorizacion_automatica(True)


# --- Documentos (16.10) ------------------------------------------------------


def test_reemitir_el_comprobante_de_entrega_con_la_entrega_corregida(
    contexto, entregada
):
    from app.domain.models import TipoDocumento

    def de_entrega(orden):
        return [
            d
            for d in orden.documentos.emitidos
            if d.tipo is TipoDocumento.COMPROBANTE_ENTREGA
        ]

    antes = de_entrega(_orden(contexto, entregada))
    _editar(
        contexto,
        entregada,
        OperacionEdicion(
            "CORREGIR_ENTREGA",
            {"recibido_por": "Juana Perez", "retira_otra_persona": True},
        ),
        OperacionEdicion("REEMITIR_COMPROBANTE_ENTREGA", {}),
        motivo="Retiro una tercera persona",
    )
    despues = de_entrega(_orden(contexto, entregada))
    assert despues[: len(antes)] == antes
    nuevo = despues[-1]
    assert nuevo.version == len(antes) + 1
    assert nuevo.motivo == "Retiro una tercera persona"
    assert "Juana Perez" in nuevo.contenido.model_dump_json()


def test_reemitir_sin_cambios_se_rechaza(contexto, entregada):
    with pytest.raises(PrecondicionInvalidaError):
        _editar(
            contexto,
            entregada,
            OperacionEdicion("REEMITIR_COMPROBANTE_ENTREGA", {}),
        )


def test_reemitir_la_orden_de_recepcion(contexto, entregada):
    from app.domain.models import TipoDocumento

    previos = len(_orden(contexto, entregada).documentos.emitidos)
    _editar(
        contexto,
        entregada,
        OperacionEdicion(
            "CORREGIR_INGRESO", {"falla_reportada": "Falla corregida"}
        ),
        OperacionEdicion("REEMITIR_ORDEN_RECEPCION", {}),
    )
    orden = _orden(contexto, entregada)
    assert len(orden.documentos.emitidos) == previos + 1
    assert orden.documentos.emitidos[-1].tipo in (
        TipoDocumento.COMPROBANTE_INGRESO,
        TipoDocumento.COMPROBANTE_RECEPCION,
    )


def test_revocar_el_permiso_desde_configuracion_corta_la_edicion(
    contexto, entregada
):
    """16.1: el permiso es configurable. Sin RECEPCION en la politica
    vigente, Recepcion no edita ni recibe los permisos del override."""
    from app.domain.models import RolUsuario
    from app.services.permisos import politica_vigente

    with politica_vigente(
        lambda: {"ORDEN_ENTREGADA_EDITAR": (RolUsuario.ADMINISTRADOR,)}
    ):
        with pytest.raises(PrecondicionInvalidaError):
            _editar(
                contexto,
                entregada,
                OperacionEdicion("CORREGIR_INGRESO", {"falla_reportada": "x"}),
                usuario=f.RECEPCION,
            )
        _editar(
            contexto,
            entregada,
            OperacionEdicion("CORREGIR_INGRESO", {"falla_reportada": "y"}),
            usuario=f.ADMINISTRADOR,
        )
    assert _orden(contexto, entregada).equipo.falla_reportada == "y"


# --- Regresiones de la revision independiente --------------------------------


def test_corregir_solo_la_identificacion_de_quien_retiro(contexto, entregada):
    """Hallazgo 3: un campo que antes no se comparaba no es «sin cambios»."""
    resultado = _editar(
        contexto,
        entregada,
        OperacionEdicion(
            "CORREGIR_ENTREGA", {"identificacion_receptor": "DNI 30111222"}
        ),
    )
    assert any(
        c.campo == "identificacion_receptor" and c.nuevo == "DNI 30111222"
        for c in resultado.edicion.cambios
    )


def test_corregir_ejecucion_toma_el_valor_registrado(contexto, entregada):
    """Hallazgo 7: el valor anterior es el de la Ejecucion, no el enviado;
    un campo no corregible se rechaza."""
    from app.services.exceptions import DatosInvalidosError

    ejecucion = _orden(contexto, entregada).ejecuciones[0]
    with pytest.raises(DatosInvalidosError):
        _editar(
            contexto,
            entregada,
            OperacionEdicion(
                "CORREGIR_EJECUCION",
                {
                    "ejecucion_id": ejecucion.id,
                    "campo": "estado",
                    "nuevo": "X",
                },
            ),
        )
    resultado = _editar(
        contexto,
        entregada,
        OperacionEdicion(
            "CORREGIR_EJECUCION",
            {
                "ejecucion_id": ejecucion.id,
                "campo": "observaciones",
                "anterior": "inventado",
                "nuevo": "Se cambio tambien el flex",
            },
        ),
    )
    (cambio,) = [
        c for c in resultado.edicion.cambios if c.entidad == "EJECUCION"
    ]
    assert cambio.anterior != "inventado"
    assert cambio.nuevo == "Se cambio tambien el flex"


@pytest.mark.parametrize(
    "operacion",
    [
        OperacionEdicion("AJUSTAR_GARANTIA_ORDEN", {}),
        OperacionEdicion("CORREGIR_CHECKIN", {"resultado": "QUIZAS"}),
        OperacionEdicion("REGISTRAR_PAGO", {"monto": "NaN", "metodo": "X"}),
        OperacionEdicion("EDITAR_EQUIPO", {"equipo": {"marca": 1}}),
    ],
)
def test_datos_mal_formados_son_422_y_no_dejan_nada(
    contexto, entregada, tmp_path, operacion
):
    """Hallazgo 8: datos mal formados son DatosInvalidosError (422)."""
    from app.services.exceptions import DatosInvalidosError

    antes = f.archivo(tmp_path, entregada)
    with pytest.raises(DatosInvalidosError):
        _editar(contexto, entregada, operacion)
    assert f.archivo(tmp_path, entregada) == antes


def test_precio_manual_tambien_por_el_override(contexto, entregada):
    """Hallazgo 6: PRECIO_MANUAL esta en la lista del override; tambien la
    comprobacion no excepcional (``actor_valido``) lo respeta."""
    from app.services import permisos
    from app.services.autorizacion import actor_valido
    from app.services.edicion_administrativa import (
        OverrideAdministrativo,
        override_administrativo,
    )

    recepcion = contexto.catalogos.obtener_usuario(f.RECEPCION)
    assert not actor_valido(recepcion, permisos.PRECIO_MANUAL)
    with override_administrativo(
        OverrideAdministrativo("EDA-x", entregada, recepcion.id)
    ):
        assert actor_valido(recepcion, permisos.PRECIO_MANUAL)
        assert not actor_valido(recepcion, permisos.STOCK_GESTIONAR)
    assert not actor_valido(recepcion, permisos.PRECIO_MANUAL)
