"""VAL-18 (DEC-AJ-27) sobre PostgreSQL: «Finalizar la definicion» de
Cliente Externo se guarda completa en una operacion.

- El comprobante de ingreso, la Orden en la cola y su historial quedan
  juntos; un reintento con la misma clave de idempotencia devuelve lo ya
  hecho, sin un segundo comprobante ni un segundo ingreso a la cola.
- Sin migracion: reutiliza los documentos, la cola y las equivalencias.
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

_DOCUMENTOS = (
    "select d.tipo, d.version from rma.documento_emitido d "
    "join rma.orden o on o.id = d.orden_id "
    "where o.codigo = %s order by d.tipo, d.version"
)


def test_finalizar_guarda_comprobante_y_cola_una_sola_vez(api, base):
    _, cliente = api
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

    def finalizar():
        return cliente.post(
            f"/api/orders/{orden_id}/definition/finalize",
            json={"usuario_id": f.RECEPCION},
            headers={"Idempotency-Key": "finalizar-1"},
        )

    primera = f.ok(finalizar())
    segunda = f.ok(finalizar())

    assert segunda["historial"] == primera["historial"]
    leida = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert leida["estado_workflow"] == "EN_COLA"
    assert f.ids(leida).count("PROC-REP-170") == 1
    tipos = [tipo for tipo, _ in _sql(base, _DOCUMENTOS, (orden_id,))]
    assert tipos.count("COMPROBANTE_INGRESO") == 1
    assert "COMPROBANTE_RECEPCION" in tipos
