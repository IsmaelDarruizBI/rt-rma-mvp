"""REQ024 (DEC-AJ-100), D3 del PO (29/12/2026): «Es una garantia» tambien
en el alta desde Equipos RT. Informativo: la Orden RT nace igual (origen,
cliente, equipo y vinculo con el producto), solo con el indicador marcado.
"""

import pytest

pytest.importorskip("psycopg_pool")

from tests.fixtures.api_salidas import ok  # noqa: E402
from tests.postgres import test_equipos_rt_postgres as rt  # noqa: E402

plantilla = rt.plantilla
base = rt.base
cliente = rt.cliente


def test_d3_alta_desde_equipos_rt_con_el_indicador(cliente, base):
    marcada = ok(rt._crear(cliente, rt.CON_IMEI, es_garantia=True))
    comun = ok(rt._crear(cliente, rt.SIN_IMEI))

    assert marcada["origen"] == "RT_INTERNO"
    assert marcada["es_garantia"] is True
    assert marcada["indicador_garantia"] is True
    assert comun["es_garantia"] is False
    # Sin efecto operativo: nacen en el mismo punto del proceso.
    assert marcada["estado_workflow"] == comun["estado_workflow"]
    assert marcada["current_process"] == comun["current_process"]
    assert rt._sql(
        base,
        "select codigo, es_garantia from rma.orden where codigo in (%s, %s) "
        "order by codigo",
        (marcada["id"], comun["id"]),
    ) == sorted([(marcada["id"], True), (comun["id"], False)])
