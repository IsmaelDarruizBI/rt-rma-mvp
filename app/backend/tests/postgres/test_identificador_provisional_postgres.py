"""VAL-01 (DEC-AJ-15) sobre PostgreSQL: migracion ``20261124000800``.

- ``rma.equipo.identificador_provisional`` se guarda y se relee; la copia
  del IMEI de la Orden (``orden.equipo_imei``) nunca lo recibe.
- La base lo garantiza: formato (00 + 13 digitos, Luhn invalido), unico y
  fijo una vez asignado.
"""

import pytest

pytest.importorskip("psycopg_pool")

from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402
from tests.test_identificador_provisional import _crear  # noqa: E402

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api


def _generar(cliente) -> str:
    return f.ok(cliente.post("/api/equipment/provisional-identifier"))[
        "identificador"
    ]


def _fila(url, orden_id):
    return _sql(
        url,
        "select e.identificador_provisional, e.imei, o.equipo_imei "
        "from rma.orden o join rma.equipo e on e.id = o.equipo_id "
        "where o.codigo = %s",
        (orden_id,),
    )


def test_se_guarda_aparte_y_es_unico(api, base):
    _, cliente = api
    provisional = _generar(cliente)
    orden_id = f.ok(_crear(cliente, provisional=provisional))["id"]

    assert _fila(base, orden_id) == [(provisional, None, None)]
    leida = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert leida["equipo"]["identificador_provisional"] == provisional

    f.conflicto(
        _crear(cliente, provisional=provisional), "IDENTIFICADOR_EN_USO"
    )
    # El IMEI real despues: va a imei y a la copia; el provisional queda.
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/documents/intake-receipt",
            json={"usuario_id": f.RECEPCION},
        )
    )
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/real-imei",
            json={
                "usuario_id": f.RECEPCION,
                "imei": "490154203237518",
                "motivo": "Llego la caja.",
                "confirmado": False,
            },
        )
    )
    assert _fila(base, orden_id) == [
        (provisional, "490154203237518", "490154203237518")
    ]


def test_la_base_protege_formato_unicidad_y_fijeza(api, base):
    _, cliente = api
    provisional = _generar(cliente)
    orden_id = f.ok(_crear(cliente, provisional=provisional))["id"]
    (equipo,) = _sql(
        base,
        "select e.codigo from rma.orden o join rma.equipo e "
        "on e.id = o.equipo_id where o.codigo = %s",
        (orden_id,),
    )
    import psycopg

    with psycopg.connect(base, autocommit=True) as conexion:
        for sentencia, parametros in (
            # Un IMEI valido no pasa por provisional (formato).
            (
                "update rma.equipo set identificador_provisional = NULL "
                "where codigo = %s",
                (equipo[0],),
            ),
            (
                "insert into rma.equipo (codigo, identificador_provisional) "
                "values ('EQP-prueba-valido', '490154203237518')",
                None,
            ),
            (
                "insert into rma.equipo (codigo, identificador_provisional) "
                "values ('EQP-prueba-repetido', %s)",
                (provisional,),
            ),
        ):
            with pytest.raises(psycopg.errors.IntegrityError):
                conexion.execute(sentencia, parametros)
    assert _fila(base, orden_id)[0][0] == provisional
