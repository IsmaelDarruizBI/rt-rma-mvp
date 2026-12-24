"""VAL-15 (DEC-AJ-23) sobre PostgreSQL: la autorizacion segun quien agrega
el trabajo.

- Migracion ``20261125000100``: ``rma.decision_cliente.origen`` y el canal
  vacio solo en la autorizacion de un trabajo de Recepcion (constraint);
  ACC-REP-086 en el libro de eventos (EV-REP-011).
- El trabajo de Recepcion se guarda autorizado, sin canal, con su usuario y
  fecha; el del Taller queda pendiente y su autorizacion por Recepcion se
  guarda como decision registrada, con canal.
- Las decisiones existentes no cambian: el default es DECISION_REGISTRADA.
"""

import pytest

psycopg = pytest.importorskip("psycopg")
pytest.importorskip("psycopg_pool")

from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.test_ingreso_bloque3_postgres import _crear  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api

pytestmark = pytest.mark.v14_evaluacion

_DECISIONES = (
    "select d.codigo, c.origen, c.canal, c.resultado, u.codigo "
    "from rma.decision_cliente c "
    "join rma.detalle_version v on v.id = c.detalle_version_id "
    "join rma.detalle d on d.id = v.detalle_id "
    "join rma.orden o on o.id = d.orden_id "
    "join rma.usuario u on u.id = c.usuario_id "
    "where o.codigo = %s order by d.codigo, c.posicion"
)


def _en_revision_con_trabajo_de_recepcion(cliente) -> str:
    orden_id = _crear(cliente)["id"]
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/send-to-review",
            json={"usuario_id": f.RECEPCION},
        )
    )
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/reception",
            json={"usuario_id": f.RECEPCION, "tipo_reparacion_id": f.BATERIA},
        )
    )
    return orden_id


def test_el_trabajo_de_recepcion_se_guarda_autorizado_sin_canal(api, base):
    _, cliente = api
    orden_id = _en_revision_con_trabajo_de_recepcion(cliente)

    assert _sql(base, _DECISIONES, (orden_id,)) == [
        ("DET-001", "TRABAJO_DE_RECEPCION", None, "AUTORIZADO", f.RECEPCION)
    ]
    leida = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    (registro,) = f.detalle(leida, "DET-001")["autorizaciones"]
    assert registro["origen"] == "TRABAJO_DE_RECEPCION"
    assert registro["canal"] is None
    assert f.detalle(leida, "DET-001")["estado_autorizacion"] == "AUTORIZADO"
    assert _sql(
        base,
        "select t.codigo from rma.evento_negocio e "
        "join rma.tipo_evento t on t.id = e.tipo_evento_id "
        "join rma.orden o on o.id = e.orden_id "
        "where o.codigo = %s order by e.secuencia desc limit 1",
        (orden_id,),
    ) == [("EV-REP-011",)]


def test_recepcion_finaliza_y_la_orden_entra_a_la_cola(api, base):
    _, cliente = api
    orden_id = _en_revision_con_trabajo_de_recepcion(cliente)

    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/definition/finalize",
            json={"usuario_id": f.RECEPCION},
        )
    )

    # VAL-18: con el comprobante de ingreso, entra sola a la cola.
    assert orden["estado_workflow"] == "EN_COLA"
    leida = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert leida["estado_workflow"] == "EN_COLA"
    assert "PROC-REP-129" not in f.ids(leida)


@pytest.mark.usefixtures("autorizacion_anterior_a_dec_aj_98")
def test_la_autorizacion_de_recepcion_de_un_trabajo_del_taller(api, base):
    _, cliente = api
    orden_id = f.por_revision(cliente)
    assert _sql(base, _DECISIONES, (orden_id,)) == []

    f.ok(f.decidir(cliente, orden_id, {"DET-001": "AUTORIZADO"}))

    registrada = ("DECISION_REGISTRADA", "WHATSAPP", "AUTORIZADO")
    assert _sql(base, _DECISIONES, (orden_id,)) == [
        ("DET-001", *registrada, f.RECEPCION)
    ]


def test_la_base_exige_el_canal_segun_el_origen(api, base):
    _, cliente = api
    orden_id = _en_revision_con_trabajo_de_recepcion(cliente)
    ((version, usuario),) = _sql(
        base,
        "select c.detalle_version_id, c.usuario_id "
        "from rma.decision_cliente c "
        "join rma.detalle_version v on v.id = c.detalle_version_id "
        "join rma.detalle d on d.id = v.detalle_id "
        "join rma.orden o on o.id = d.orden_id where o.codigo = %s",
        (orden_id,),
    )
    insertar = (
        "insert into rma.decision_cliente "
        "(detalle_version_id, resultado, canal, usuario_id, origen) "
        "values (%s, %s, %s, %s, %s)"
    )
    for resultado, canal, origen in (
        ("AUTORIZADO", "PRESENCIAL", "TRABAJO_DE_RECEPCION"),
        ("RECHAZADO", None, "TRABAJO_DE_RECEPCION"),
        ("AUTORIZADO", None, "DECISION_REGISTRADA"),
        ("AUTORIZADO", "PRESENCIAL", "OTRO_ORIGEN"),
    ):
        with pytest.raises(psycopg.errors.CheckViolation):
            _sql(base, insertar, (version, resultado, canal, usuario, origen))
