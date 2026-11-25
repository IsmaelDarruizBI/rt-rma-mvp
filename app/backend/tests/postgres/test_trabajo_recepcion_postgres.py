"""VAL-07 (DEC-AJ-19) sobre PostgreSQL: Recepcion agrega un trabajo a una
Orden enviada a revision.

- Migracion ``20261124000700``: la accion transversal ACC-REP-085 tiene su
  equivalencia en el libro de eventos (EV-REP-010, Detalle definido); sin
  ella la Orden no se guardaria.
- El Detalle queda con origen RECEPCION (exige la evaluacion tecnica) y la
  Orden sigue en la posicion de la revision.
"""

import pytest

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


def test_trabajo_de_recepcion_en_revision_se_guarda(api, base):
    _, cliente = api
    orden_id = _crear(cliente)["id"]
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/send-to-review",
            json={"usuario_id": f.RECEPCION},
        )
    )
    antes = f.ok(cliente.get(f"/api/orders/{orden_id}"))

    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/reception",
            json={"usuario_id": f.RECEPCION, "tipo_reparacion_id": f.BATERIA},
        )
    )

    leida = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    (detalle,) = leida["reparaciones_detail"]
    assert detalle["origen_diagnostico"] == "RECEPCION"
    assert detalle["requiere_evaluacion"] is True
    assert leida["current_process"] == antes["current_process"]
    # VAL-15: despues de agregarlo queda autorizado (ACC-REP-086).
    assert [p["referencia_id"] for p in leida["historial"][-2:]] == [
        "ACC-REP-085",
        "ACC-REP-086",
    ]
    assert _sql(
        base,
        "select t.codigo from rma.evento_negocio e "
        "join rma.tipo_evento t on t.id = e.tipo_evento_id "
        "join rma.orden o on o.id = e.orden_id "
        "where o.codigo = %s order by e.secuencia desc limit 2",
        (orden_id,),
    ) == [("EV-REP-011",), ("EV-REP-010",)]
