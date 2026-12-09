"""Ajustes del UAT, entrega 1.1 (P-41), sobre PostgreSQL.

- Migracion ``20261209000200``: el motivo «Cliente confirma y luego
  cancela» (``CANC-CLIENTE``) va primero y no exige descripcion; anular con
  el, sin observaciones, guarda su nombre.
- REQ005.1: editar los datos del equipo con la recepcion confirmada se
  guarda y se relee (equipo, version con cada cambio e historial), con el
  evento de los datos del ingreso (EV-REP-002).
"""

import pytest

pytest.importorskip("psycopg_pool")

from tests import test_uat_entrega1_1 as e11  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api


def _leer(cliente, orden_id):
    return f.ok(cliente.get(f"/api/orders/{orden_id}"))


def test_el_motivo_predeterminado_esta_migrado(api, base):
    _, cliente = api
    assert _sql(
        base,
        "select codigo, nombre, requiere_descripcion, activo "
        "from rma.motivo_operativo where tipo = 'CANCELACION' "
        "order by orden, codigo limit 1",
    ) == [(e11.PREDETERMINADO, e11.NOMBRE, False, True)]

    orden_id = f.definida(cliente, f.BATERIA)
    f.ok(e11._anular(cliente, orden_id))
    leida = _leer(cliente, orden_id)
    assert leida["estado_workflow"] == "CANCELADA"
    observaciones = [p["observacion"] or "" for p in leida["historial"]]
    assert any(e11.NOMBRE in texto for texto in observaciones)


def test_editar_el_equipo_se_guarda_y_se_relee(api, base):
    _, cliente = api
    orden_id = f.definida(cliente, f.BATERIA)
    antes = _leer(cliente, orden_id)
    assert antes["custodia"]["estado"] == "EN_CUSTODIA"

    f.ok(
        e11._editar(cliente, orden_id, imei=e11.IMEI, numero_serie="SN-1")
    )

    leida = _leer(cliente, orden_id)
    assert leida["equipo"]["modelo"] == "iPhone 15"
    assert leida["equipo"]["imei"] == e11.IMEI
    assert leida["equipo"]["numero_serie"] == "SN-1"
    assert leida["equipo"]["id"] == antes["equipo"]["id"]
    version = leida["recepcion"]["versiones_anteriores"][-1]
    assert version["motivo"] == "Mal cargado."
    assert version["reemplazado_por"] == f.RECEPCION
    assert ("equipo.modelo", "iPhone 14", "iPhone 15") in {
        (c["campo"], c["anterior"], c["nuevo"]) for c in version["cambios"]
    }
    paso = leida["historial"][-1]
    assert paso["accion"] == "EDITAR_DATOS_EQUIPO"
    assert e11.IMEI not in paso["observacion"]
    assert leida["documentos_emitidos"] == antes["documentos_emitidos"]
    eventos = _sql(
        base,
        "select count(*) from rma.evento_negocio e "
        "join rma.tipo_evento t on t.id = e.tipo_evento_id "
        "join rma.orden o on o.id = e.orden_id "
        "where o.codigo = %s and t.codigo = 'EV-REP-002'",
        (orden_id,),
    )
    assert eventos[0][0] >= 1
