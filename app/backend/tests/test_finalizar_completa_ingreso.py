"""VAL-17 y VAL-18 (DEC-AJ-26 y 27): «Finalizar la definicion» completa el
ingreso de Cliente Externo. Modo JSON, por HTTP.

- Una sola operacion: cierra la carga, emite el comprobante de ingreso
  (version nueva si ya habia uno; las anteriores se conservan) y deja la
  Orden en la cola con la prioridad predeterminada. Sin acciones manuales
  de autorizacion ni de ingreso a la cola.
- Un reintento con la misma clave devuelve lo ya hecho; sin clave, la
  segunda finalizacion se rechaza sin duplicar nada. Si algo falla no
  queda nada a medias.
- Entrar a la cola no habilita la ejecucion: la evaluacion tecnica sigue.
- Los trabajos del Taller siguen esperando a Recepcion; RT Interno no
  cambia.
"""

from datetime import UTC, datetime

import pytest

from app.domain.models import OrdenReparacion, TipoDocumento
from app.services.documentos import emitir_comprobante_ingreso
from tests.fixtures import api_salidas as f
from tests.fixtures.catalogos_mvp import RECEPCION as USUARIO_RECEPCION
from tests.test_ingreso_sin_trabajos import _crear, _enviar

pytestmark = pytest.mark.v14_evaluacion


@pytest.fixture
def cliente(tmp_path):
    with f.cliente_http(tmp_path, "10") as test_client:
        yield test_client


def _documentos(cliente, orden_id, tipo=None) -> list[dict]:
    emitidos = f.ok(cliente.get(f"/api/orders/{orden_id}/documents"))[
        "emitidos"
    ]
    return [d for d in emitidos if tipo is None or d["tipo"] == tipo]


def _en_revision_con_trabajos(cliente, *tipos) -> str:
    orden_id = f.ok(_crear(cliente))["id"]
    f.ok(_enviar(cliente, orden_id))
    for tipo in tipos or (f.BATERIA,):
        f.ok(
            cliente.post(
                f"/api/orders/{orden_id}/details/reception",
                json={"usuario_id": f.RECEPCION, "tipo_reparacion_id": tipo},
            )
        )
    return orden_id


def _finalizar(cliente, orden_id, usuario=f.RECEPCION, clave=None):
    return cliente.post(
        f"/api/orders/{orden_id}/definition/finalize",
        json={"usuario_id": usuario},
        headers={"Idempotency-Key": clave} if clave else {},
    )


def _codigos_todos(orden) -> list[str]:
    grupos = (
        "acciones_disponibles",
        "acciones_autorizacion",
        "acciones_complementarias",
    )
    return [a["codigo"] for g in grupos for a in orden.get(g) or []]


def test_sin_trabajos_luego_agregados_finalizar_deja_la_orden_en_cola(
    cliente,
):
    orden_id = _en_revision_con_trabajos(cliente, f.BATERIA, f.PANTALLA)

    orden = f.ok(_finalizar(cliente, orden_id))

    # Cerrada, autorizada (VAL-15), con comprobante y en la cola (170).
    assert orden["estado_workflow"] == "EN_COLA"
    assert orden["prioridad"] == 4
    assert f.ids(orden).count("PROC-REP-170") == 1
    assert "PROC-REP-046" not in f.ids(orden)
    assert all(
        d["estado_autorizacion"] == "AUTORIZADO"
        for d in orden["reparaciones_detail"]
    )
    (ingreso,) = _documentos(cliente, orden_id, "COMPROBANTE_INGRESO")
    assert ingreso["version"] == 1
    contenido = f.ok(
        cliente.get(f"/api/orders/{orden_id}/documents/{ingreso['id']}")
    )["contenido"]
    assert [t["detalle_id"] for t in contenido["trabajos"]] == [
        "DET-001",
        "DET-002",
    ]
    assert contenido["total"]
    # El comprobante de recepcion de la revision se conserva.
    assert _documentos(cliente, orden_id, "COMPROBANTE_RECEPCION")
    # Ni autorizacion del cliente, ni comprobante de autorizacion, ni
    # ingreso manual a la cola.
    codigos = _codigos_todos(orden)
    for codigo in (
        "REGISTRAR_DECISION_CLIENTE",
        "EMITIR_COMPROBANTE_AUTORIZACION",
        "ENCOLAR",
        "FINALIZAR_DEFINICION",
    ):
        assert codigo not in codigos
    assert orden["situacion"]["codigo"] == "EN_COLA"


def test_en_el_ingreso_inicial_finalizar_es_generar_el_comprobante(cliente):
    orden = f.ok(_crear(cliente, trabajo_inicial=f.BATERIA))
    (accion,) = [
        a
        for a in orden["acciones_disponibles"]
        if a["codigo"] == "GENERAR_COMPROBANTE_INGRESO"
    ]
    assert accion["etiqueta"] == "Finalizar la definicion"
    tarea = orden["situacion"]["tareas"][0]
    assert tarea["titulo"] == "Finalizar la definición"

    orden = f.generar_ingreso(cliente, orden["id"])

    assert orden["estado_workflow"] == "EN_COLA"
    assert "PROC-REP-046" not in f.ids(orden)
    assert len(_documentos(cliente, orden["id"], "COMPROBANTE_INGRESO")) == 1


def test_una_segunda_finalizacion_no_duplica(cliente, tmp_path):
    # La misma clave de idempotencia se prueba sobre PostgreSQL
    # (tests/postgres/test_finalizar_completa_ingreso_postgres.py).
    orden_id = _en_revision_con_trabajos(cliente)
    f.ok(_finalizar(cliente, orden_id))
    assert len(_documentos(cliente, orden_id, "COMPROBANTE_INGRESO")) == 1
    # Una segunda finalizacion se rechaza y no cambia nada.
    guardada = f.archivo(tmp_path, orden_id)
    f.conflicto(_finalizar(cliente, orden_id))
    assert f.archivo(tmp_path, orden_id) == guardada
    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert f.ids(orden).count("PROC-REP-170") == 1


def test_si_falla_el_comprobante_no_queda_nada_a_medias(
    cliente, tmp_path, monkeypatch
):
    orden_id = _en_revision_con_trabajos(cliente)
    antes = f.archivo(tmp_path, orden_id)

    def fallar(*_args, **_kwargs):
        raise RuntimeError("falla simulada al emitir")

    monkeypatch.setattr(
        "app.application.ingreso.emitir_comprobante_ingreso", fallar
    )
    with pytest.raises(RuntimeError):
        _finalizar(cliente, orden_id)

    # Ni la definicion cerrada, ni la factibilidad, ni la cola.
    assert f.archivo(tmp_path, orden_id) == antes
    monkeypatch.undo()
    assert f.ok(_finalizar(cliente, orden_id))["estado_workflow"] == "EN_COLA"


def test_en_la_cola_la_ejecucion_sigue_esperando_la_evaluacion(cliente):
    orden_id = _en_revision_con_trabajos(cliente)
    f.ok(_finalizar(cliente, orden_id))
    f.tomar(cliente, orden_id)

    respuesta = cliente.post(
        f"/api/orders/{orden_id}/details/DET-001/start",
        json={"usuario_id": f.TECNICO},
    )

    assert "evalu" in f.conflicto(respuesta).lower()
    f.iniciar(cliente, orden_id)


@pytest.mark.usefixtures("autorizacion_anterior_a_dec_aj_98")
def test_los_trabajos_del_taller_siguen_esperando_a_recepcion(cliente):
    # El Taller revisa, define (075) y finaliza: no hay trabajos
    # autorizados, asi que ni comprobante de ingreso ni cola.
    orden_id = f.por_revision(cliente)
    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))

    assert orden["current_process"] == "PROC-REP-129"
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "PENDIENTE"
    assert _documentos(cliente, orden_id, "COMPROBANTE_INGRESO") == []
    assert orden["estado_workflow"] != "EN_COLA"


def test_rt_interno_no_cambia(cliente):
    orden = f.ok(
        cliente.post(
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
    )
    orden = f.finalizar(cliente, orden["id"])

    # Sin comprobante de ingreso. REQ012: entra sola a la cola (prioridad 4).
    assert orden["estado_workflow"] == "EN_COLA"
    assert orden["prioridad"] == 4
    assert _documentos(cliente, orden["id"], "COMPROBANTE_INGRESO") == []
    assert "ENCOLAR" not in f.codigos(orden)


def test_una_version_nueva_conserva_la_anterior(cliente, tmp_path):
    orden_id = f.definida(cliente, f.BATERIA)
    orden = OrdenReparacion.model_validate_json(f.archivo(tmp_path, orden_id))
    (v1,) = [
        d
        for d in orden.documentos.emitidos
        if d.tipo is TipoDocumento.COMPROBANTE_INGRESO
    ]
    fecha = datetime(2026, 11, 26, 12, tzinfo=UTC)

    # Mismo contenido: devuelve el vigente, sin version nueva.
    igual, documento, creado = emitir_comprobante_ingreso(
        orden,
        usuario=USUARIO_RECEPCION,
        contenido=v1.contenido,
        fecha=fecha,
        al_finalizar=True,
    )
    assert (creado, documento.id) == (False, v1.id)

    # Otro contenido: version 2 con motivo; la 1 queda tal cual.
    cambiado = v1.contenido.model_copy(
        update={"total": v1.contenido.total + 1}
    )
    nueva, documento, creado = emitir_comprobante_ingreso(
        igual,
        usuario=USUARIO_RECEPCION,
        contenido=cambiado,
        fecha=fecha,
        al_finalizar=True,
    )
    assert creado
    assert documento.version == 2
    assert documento.motivo
    versiones = [
        d
        for d in nueva.documentos.emitidos
        if d.tipo is TipoDocumento.COMPROBANTE_INGRESO
    ]
    assert [d.version for d in versiones] == [1, 2]
    assert versiones[0] == v1
