"""VAL-30 (DEC-AJ-39): «Registrar Check-in» desde la Orden (PostgreSQL).

Migracion ``20261129000100_checkin_observaciones.sql`` (aditiva: una
columna opcional en ``rma.checkin``) y su uso: el check-in se registra
apenas creada la Orden, con su observacion; corregirlo agrega un registro
y conserva el anterior (la tabla no admite UPDATE ni DELETE).
"""

import pytest

pytest.importorskip("psycopg_pool")

import psycopg  # noqa: E402

from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.test_ordenes_postgres import _ejecutar, _sql  # noqa: E402

pytestmark = pytest.mark.postgres

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api


def test_la_migracion_es_aditiva(api, base):
    _, cliente = api
    _crear(cliente)
    assert _sql(
        base,
        """
        select is_nullable from information_schema.columns
         where table_schema = 'rma' and table_name = 'checkin'
           and column_name = 'observaciones'
        """,
    ) == [("YES",)]
    with pytest.raises(psycopg.errors.CheckViolation):
        _ejecutar(
            base,
            """
            insert into rma.checkin (orden_id, realizado, usuario_id,
                                     observaciones)
            select o.id, true, u.id, '   '
              from rma.orden o, rma.usuario u limit 1
            """,
        )


def _crear(cliente) -> str:
    return f.ok(
        cliente.post(
            "/api/orders",
            json={
                "usuario_id": f.RECEPCION,
                "cliente": {"nombre_apellido": "Ana", "telefono": "341-1"},
                "equipo": {
                    "marca": "Apple",
                    "modelo": "iPhone 14",
                    "falla_reportada": "No enciende.",
                },
                "recepcion": {"estado_fisico": "Sin golpes."},
            },
        )
    )["id"]


def _registrar(cliente, orden_id, realizado, **datos):
    return cliente.post(
        f"/api/orders/{orden_id}/checkin",
        json={"usuario_id": f.RECEPCION, "realizado": realizado, **datos},
    )


# D-G15 (DEC-AJ-93 y 94): el check-in booleano es el de una Orden anterior;
# el de una Orden con garantia unica: test_garantia_orden_postgres.py.
@pytest.mark.usefixtures("ordenes_por_detalle")
def test_el_checkin_se_registra_desde_la_orden_y_se_conserva(api, base):
    _, cliente = api
    orden_id = _crear(cliente)
    orden = f.ok(
        _registrar(
            cliente,
            orden_id,
            False,
            observaciones="No enciende: no se pudo comprobar.",
        )
    )
    assert orden["recepcion"]["datos"]["checkin"] is False
    # Sin motivo: dato incompleto, 422 (decision del PO del 16/12/2026).
    f.invalido(_registrar(cliente, orden_id, True))
    orden = f.ok(
        _registrar(
            cliente, orden_id, True, motivo="Con otro cargador enciende."
        )
    )
    registros = orden["recepcion"]["registros_checkin"]
    assert [
        (r["realizado"], r["motivo"], r["observaciones"]) for r in registros
    ] == [
        (False, None, "No enciende: no se pudo comprobar."),
        (True, "Con otro cargador enciende.", None),
    ]
    # Se relee igual desde la base.
    releida = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert releida["recepcion"]["registros_checkin"] == registros
    assert _sql(
        base,
        """
        select c.realizado, c.motivo, c.observaciones, c.posicion
          from rma.checkin c join rma.orden o on o.id = c.orden_id
         where o.codigo = %s order by c.posicion
        """,
        (orden_id,),
    ) == [
        (False, None, "No enciende: no se pudo comprobar.", 1),
        (True, "Con otro cargador enciende.", None, 2),
    ]
