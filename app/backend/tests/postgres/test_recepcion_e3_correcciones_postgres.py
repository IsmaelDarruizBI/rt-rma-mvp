"""Entrega 3 de Recepcion, REQ017 (DEC-AJ-90), sobre PostgreSQL.

- F1: corregir la falla, el estado fisico y las observaciones con la
  recepcion confirmada se guarda y se relee (version e historial).
- Migracion ``20261215000100``: con la recepcion confirmada el trigger deja
  cambiar solo el estado fisico y las observaciones; la decision de
  custodia y lo demas siguen inmutables, y la fila no se borra.
"""

import psycopg
import pytest

pytest.importorskip("psycopg_pool")

from tests import test_recepcion_e3_correcciones as e3  # noqa: E402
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


def test_corregir_el_ingreso_se_guarda_y_se_relee(api, base):
    _, cliente = api
    orden_id = f.definida(cliente, f.BATERIA)
    antes = _leer(cliente, orden_id)
    assert antes["custodia"]["estado"] == "EN_CUSTODIA"

    f.ok(
        e3._corregir(
            cliente,
            orden_id,
            falla_reportada="No carga",
            observaciones="Golpe en el marco",
        )
    )

    leida = _leer(cliente, orden_id)
    assert leida["equipo"]["falla_reportada"] == "No carga"
    assert leida["recepcion"]["datos"]["observaciones"] == "Golpe en el marco"
    assert (
        leida["recepcion"]["confirmacion"]
        == antes["recepcion"]["confirmacion"]
    )
    version = leida["recepcion"]["versiones_anteriores"][-1]
    assert version["motivo"] == "Mal cargado."
    assert version["reemplazado_por"] == f.RECEPCION
    assert leida["historial"][-1]["accion"] == e3.ACCION
    assert leida["custodia"]["orden_recepcion_desactualizada"]
    assert _sql(
        base,
        "select r.observaciones from rma.recepcion r "
        "join rma.orden o on o.id = r.orden_id where o.codigo = %s",
        (orden_id,),
    ) == [("Golpe en el marco",)]

    # La version nueva de la Orden de Recepcion la deja al dia.
    reemitida = f.ok(e3._emitir(cliente, orden_id))
    assert reemitida["custodia"]["orden_recepcion_desactualizada"] == []
    assert (
        _leer(cliente, orden_id)["custodia"]["orden_recepcion_desactualizada"]
        == []
    )


def test_el_trigger_solo_deja_corregir_estado_y_observaciones(api, base):
    _, cliente = api
    orden_id = f.definida(cliente, f.BATERIA)
    filtro = "where orden_id = (select id from rma.orden where codigo = %s)"
    with psycopg.connect(base, autocommit=True) as conexion:
        conexion.execute(
            f"update rma.recepcion set estado_fisico = 'Rayado' {filtro}",
            (orden_id,),
        )
        for cambio in (
            "confirmada_en = null, confirmada_por = null",
            "accesorios = array['Cargador']",
            "notas_internas = 'otra'",
            "registrado_en = now()",
        ):
            with pytest.raises(psycopg.errors.RestrictViolation):
                conexion.execute(
                    f"update rma.recepcion set {cambio} {filtro}", (orden_id,)
                )
        with pytest.raises(psycopg.errors.RestrictViolation):
            conexion.execute(
                f"delete from rma.recepcion {filtro}", (orden_id,)
            )
    assert _sql(
        base,
        "select r.estado_fisico from rma.recepcion r "
        "join rma.orden o on o.id = r.orden_id where o.codigo = %s",
        (orden_id,),
    ) == [("Rayado",)]
