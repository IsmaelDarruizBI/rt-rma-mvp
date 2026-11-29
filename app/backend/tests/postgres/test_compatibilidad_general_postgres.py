# ruff: noqa: E501  (SQL largas)
"""DEC-AJ-47 (ABI-55): compatibilidad general Multimarca en PostgreSQL.

Migracion ``20261201000200_compatibilidad_general_multimarca.sql`` y la
carga del catalogo:

- la base solo admite la regla en una combinacion Multimarca;
- la carga la fija en Diagnostico y Limpieza y mantenimiento · Multimarca,
  sin filas por modelo, y la completa en una combinacion existente que no
  la tenga (repetida, sin cambios);
- la edicion del Tipo la conserva.
"""

import psycopg
import pytest

pytest.importorskip("psycopg_pool")

from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_catalogo_reparaciones_postgres as tcr  # noqa: E402
from tests.postgres.test_ordenes_postgres import _ejecutar, _sql  # noqa: E402

pytestmark = pytest.mark.postgres

armar = tcr.armar
base = tcr.base
corpus = tcr.corpus
plantilla = tcr.plantilla
api = tcr.api
admin = tcr.admin

GENERALES = """
select c.codigo, v.codigo, t.compatibilidad_general
  from rma.tipo_reparacion t
  join rma.clase_reparacion c on c.id = t.clase_reparacion_id
  join rma.variante_reparacion v on v.id = t.variante_reparacion_id
 where t.compatibilidad_general is not null
 order by 1
"""


def test_la_carga_fija_la_regla_sin_filas_por_modelo(admin, base):
    previa = f.ok(tcr._cargar(admin, aplicar=False))
    assert previa["compatibilidad_general"] == {"nuevas": 2, "existentes": 0}
    f.ok(tcr._cargar(admin))
    assert _sql(base, GENERALES) == [
        ("CR-016", "MULTIMARCA", "MARCAS_NO_APPLE"),
        ("CR-017", "MULTIMARCA", "MARCAS_NO_APPLE"),
    ]
    assert _sql(
        base,
        "select count(*) from rma.compatibilidad_reparacion x join rma.tipo_reparacion t"
        " on t.id = x.tipo_reparacion_id where t.compatibilidad_general is not null",
    ) == [(0,)]
    # Auditada en el alta.
    tipo = tcr._tipo_de(admin, "CR-016", "MULTIMARCA")["id"]
    assert _sql(
        base,
        "select valor_nuevo from rma.cambio_configuracion where entidad = 'TIPO_REPARACION'"
        " and clave = %s and campo = 'compatibilidad_general'",
        (tipo,),
    ) == [("MARCAS_NO_APPLE",)]
    repetida = f.ok(tcr._cargar(admin, aplicar=False))
    assert repetida["compatibilidad_general"] == {"nuevas": 0, "existentes": 2}


def test_una_combinacion_existente_la_recibe_y_la_edicion_la_conserva(admin, base):
    f.ok(tcr._cargar(admin))
    tipo = tcr._tipo_de(admin, "CR-017", "MULTIMARCA")
    # Como una base que cargo VAL-35 antes de DEC-AJ-47.
    _ejecutar(base, "update rma.tipo_reparacion set compatibilidad_general = null where codigo = %s", (tipo["id"],))
    previa = f.ok(tcr._cargar(admin, aplicar=False))
    assert previa["compatibilidad_general"] == {"nuevas": 1, "existentes": 1}
    resultado = f.ok(tcr._cargar(admin))
    assert resultado["aplicada"] is True
    assert ("CR-017", "MULTIMARCA", "MARCAS_NO_APPLE") in _sql(base, GENERALES)
    assert f.ok(tcr._cargar(admin, aplicar=False))["compatibilidad_general"] == {"nuevas": 0, "existentes": 2}
    # La edicion (nombre y puntaje) no la pierde.
    f.ok(
        admin.put(
            f"/api/admin/repair-types/{tipo['id']}",
            json={"usuario_id": f.ADMINISTRADOR, "nombre": "Limpieza · Multimarca", "precio": "0", "puntaje": 2},
        )
    )
    assert tcr._tipo_de(admin, "CR-017", "MULTIMARCA")["compatibilidad_general"] == "MARCAS_NO_APPLE"


def test_la_base_la_admite_solo_en_multimarca(admin, base):
    f.ok(tcr._cargar(admin))
    apple = tcr._tipo_de(admin, "CR-016", "APPLE")["id"]
    with pytest.raises(psycopg.errors.CheckViolation, match="Multimarca"):
        _ejecutar(base, "update rma.tipo_reparacion set compatibilidad_general = 'MARCAS_NO_APPLE' where codigo = %s", (apple,))
    with pytest.raises(psycopg.errors.CheckViolation):
        _ejecutar(base, "update rma.tipo_reparacion set compatibilidad_general = 'TODAS' where codigo = %s", (apple,))
