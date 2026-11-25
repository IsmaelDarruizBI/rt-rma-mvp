"""VAL-07 (DEC-AJ-19): Recepcion agrega trabajos a una Orden ya creada.

Modo JSON, por HTTP. Agregar no es ejecutar:

- EN_REVISION con la definicion abierta (la Orden ingreso «sin trabajo: lo
  define el tecnico»), Recepcion suma trabajos; el tecnico sigue revisando
  (065), puede agregar los suyos (075) y cierra la carga; cada trabajo de
  Recepcion exige la evaluacion tecnica antes de su primera Ejecucion
  (BR-REP-035);
- VAL-15 (DEC-AJ-23): en Cliente Externo el trabajo de Recepcion queda
  autorizado al agregarlo (ACC-REP-086); con la definicion cerrada sigue a
  su factibilidad y los ya autorizados no cambian;
- queda en el historial como ACC-REP-085, sin mover la posicion del
  proceso; nada se reserva hasta iniciar el trabajo.
"""

import pytest

from tests.fixtures import api_salidas as f
from tests.test_ingreso_sin_trabajos import _crear, _enviar

ACCION = "AGREGAR_TRABAJO_RECEPCION"

# El recorrido V1.4 completo: los Detalles guardan quien los diagnostico.
pytestmark = pytest.mark.v14_evaluacion


@pytest.fixture
def cliente(tmp_path):
    with f.cliente_http(tmp_path, "10") as test_client:
        yield test_client


def _orden(cliente, orden_id) -> dict:
    return f.ok(cliente.get(f"/api/orders/{orden_id}"))


def _complementarias(orden) -> list[str]:
    return [a["codigo"] for a in orden["acciones_complementarias"]]


def _agregar(cliente, orden_id, tipo=f.BATERIA, usuario=f.RECEPCION):
    return cliente.post(
        f"/api/orders/{orden_id}/details/reception",
        json={"usuario_id": usuario, "tipo_reparacion_id": tipo},
    )


def _revisar(cliente, orden_id):
    return f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/technical-review",
            json={"usuario_id": f.TECNICO, "resultado": "Bateria agotada."},
        )
    )


def _en_revision(cliente) -> str:
    """Ingreso «sin trabajo: lo define el tecnico», enviada a revision."""
    orden_id = f.ok(_crear(cliente))["id"]
    f.ok(_enviar(cliente, orden_id))
    return orden_id


def test_en_revision_recepcion_agrega_y_el_tecnico_revisa(cliente):
    orden_id = _en_revision(cliente)
    antes = _orden(cliente, orden_id)
    assert antes["reparaciones_detail"] == []
    assert ACCION in _complementarias(antes)

    orden = f.ok(_agregar(cliente, orden_id))

    (detalle,) = orden["reparaciones_detail"]
    assert detalle["estado"] == "DEFINIDO"
    # VAL-15: lo agrego Recepcion, queda autorizado al agregarlo.
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    # Lo diagnostico Recepcion: el tecnico lo evalua antes de ejecutarlo.
    assert detalle["requiere_evaluacion"] is True
    # Acciones transversales: la Orden sigue esperando la revision.
    assert orden["estado_workflow"] == "EN_REVISION"
    assert orden["current_process"] == antes["current_process"]
    agregado, autorizado = orden["historial"][-2:]
    assert agregado["referencia_id"] == "ACC-REP-085"
    assert agregado["reparacion_detail_id"] == detalle["id"]
    assert autorizado["referencia_id"] == "ACC-REP-086"
    assert autorizado["reparacion_detail_id"] == detalle["id"]
    assert "REALIZAR_REVISION" in f.codigos(orden)

    # El tecnico revisa igual (VAL-07: no se salta el diagnostico).
    orden = _revisar(cliente, orden_id)
    assert "PROC-REP-065" in f.ids(orden)


def test_el_tecnico_cierra_la_carga_sin_otra_autorizacion(cliente):
    orden_id = _en_revision(cliente)
    f.ok(_agregar(cliente, orden_id))
    f.ok(_agregar(cliente, orden_id, f.PANTALLA))
    _revisar(cliente, orden_id)

    orden = f.finalizar(cliente, orden_id)

    # El tecnico decidio la reparacion (068) al cerrar la carga, una vez.
    assert f.ids(orden).count("PROC-REP-068") == 1
    # VAL-15: los trabajos de Recepcion ya estan autorizados: no hay espera
    # del cliente (129) y la Orden se habilita.
    assert "PROC-REP-129" not in f.ids(orden)
    assert all(
        d["estado_autorizacion"] == "AUTORIZADO"
        for d in orden["reparaciones_detail"]
    )
    assert "REGISTRAR_DECISION_CLIENTE" not in [
        a["codigo"] for a in orden["acciones_autorizacion"]
    ]
    # VAL-18: finalizar emite el comprobante de ingreso y la Orden entra
    # sola a la cola.
    assert orden["estado_workflow"] == "EN_COLA"
    f.tomada(cliente, orden_id)
    # La evaluacion tecnica sigue siendo obligatoria antes de iniciar.
    f.iniciar(cliente, orden_id, "DET-001")


def test_recepcion_y_tecnico_suman_trabajos_con_un_solo_068(cliente):
    orden_id = _en_revision(cliente)
    f.ok(_agregar(cliente, orden_id))
    _revisar(cliente, orden_id)
    # Despues de la revision Recepcion todavia puede agregar.
    f.ok(_agregar(cliente, orden_id, f.PANTALLA))
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/review/details",
            json={"usuario_id": f.TECNICO, "tipo_reparacion_id": f.BATERIA},
        )
    )
    assert len(orden["reparaciones_detail"]) == 3
    assert f.ids(orden).count("PROC-REP-068") == 1
    origenes = [d["origen_diagnostico"] for d in orden["reparaciones_detail"]]
    assert origenes == ["RECEPCION", "RECEPCION", "REVISION_TECNICA"]

    orden = f.finalizar(cliente, orden_id)
    assert f.ids(orden).count("PROC-REP-068") == 1


def test_con_la_definicion_cerrada_queda_autorizado_y_sigue(cliente):
    # Ingreso con trabajo: la Orden queda en cola.
    orden_id = f.definida(cliente, f.BATERIA)
    antes = _orden(cliente, orden_id)
    (autorizado,) = antes["reparaciones_detail"]
    assert autorizado["estado_autorizacion"] == "AUTORIZADO"
    assert ACCION in _complementarias(antes)

    orden = f.ok(_agregar(cliente, orden_id, f.PANTALLA))

    primero, nuevo = orden["reparaciones_detail"]
    # El autorizado no cambia; el nuevo queda autorizado (VAL-15) y pasa
    # por su factibilidad (080) sin esperar una decision del cliente.
    assert primero == antes["reparaciones_detail"][0]
    assert nuevo["estado_autorizacion"] == "AUTORIZADO"
    assert orden["estado_workflow"] == antes["estado_workflow"]
    assert "REGISTRAR_DECISION_CLIENTE" not in [
        a["codigo"] for a in orden["acciones_autorizacion"]
    ]
    nuevos = [p["referencia_id"] for p in orden["historial"]][
        len(antes["historial"]) :
    ]
    assert nuevos[:2] == ["ACC-REP-085", "ACC-REP-086"]
    assert "PROC-REP-080" in nuevos


def test_no_reserva_ni_altera_la_ejecucion_en_curso(cliente, tmp_path):
    orden_id = f.definida(cliente, f.BATERIA)
    f.tomada(cliente, orden_id)
    f.iniciar(cliente, orden_id)
    antes = _orden(cliente, orden_id)
    stock = f.stock(tmp_path, f.INSUMO_PANTALLA)

    orden = f.ok(_agregar(cliente, orden_id, f.PANTALLA))

    assert orden["ejecuciones"] == antes["ejecuciones"]
    assert orden["estado_workflow"] == "EN_REPARACION"
    assert f.stock(tmp_path, f.INSUMO_PANTALLA) == stock
    assert f.detalle(orden, "DET-002")["estado_autorizacion"] == "AUTORIZADO"
    # Autorizado no es ejecutable todavia: falta la evaluacion tecnica.
    assert f.detalle(orden, "DET-002")["requiere_evaluacion"] is True


def test_en_el_ingreso_se_usa_agregar_un_trabajo(cliente):
    orden_id = f.ok(_crear(cliente))["id"]
    orden = _orden(cliente, orden_id)
    assert ACCION not in _complementarias(orden)
    assert "AGREGAR_DETALLE" in f.codigos(orden)
    f.conflicto(_agregar(cliente, orden_id))
    assert _orden(cliente, orden_id)["reparaciones_detail"] == []


def test_rt_interno_con_la_definicion_cerrada_lo_agrega_el_tecnico(cliente):
    respuesta = cliente.post(
        "/api/orders/rt-interno",
        json={
            "usuario_id": f.RECEPCION,
            "referencia_rt": "RT-1",
            "equipo": {
                "marca": "Apple",
                "modelo": "iPhone 13",
                "falla_reportada": "No enciende.",
            },
            "trabajo_inicial": f.BATERIA,
        },
    )
    orden_id = f.ok(respuesta)["id"]
    f.finalizar(cliente, orden_id)
    orden = _orden(cliente, orden_id)
    assert ACCION not in _complementarias(orden)
    f.conflicto(_agregar(cliente, orden_id, f.PANTALLA))


def test_sin_el_permiso_se_rechaza_sin_registrar_nada(cliente, tmp_path):
    orden_id = _en_revision(cliente)
    antes = f.archivo(tmp_path, orden_id)

    respuesta = _agregar(cliente, orden_id, usuario=f.TECNICO)

    assert "RECEPCION" in f.conflicto(respuesta)
    assert f.archivo(tmp_path, orden_id) == antes


def test_finalizada_sin_reparacion_ya_no_admite_trabajos(cliente):
    orden_id = _en_revision(cliente)
    _revisar(cliente, orden_id)
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/review/without-repair",
            json={"usuario_id": f.RECEPCION, "motivo": "No tiene arreglo."},
        )
    )
    orden = _orden(cliente, orden_id)
    assert ACCION not in _complementarias(orden)
    f.conflicto(_agregar(cliente, orden_id))
