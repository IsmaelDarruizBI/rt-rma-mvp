"""Guardas de ``scripts.inicializacion_produccion``, sin base ni red.

El recorrido completo lo hace
``supabase/scripts/produccion/ensayar_produccion.py``."""

from dataclasses import replace

import pytest

from scripts import carga_entorno as ce
from scripts import inicializacion_produccion as ip

REF = "abcdefghijklmnopqrst"
PRODUCCION = ce.Entorno(
    nombre="produccion-inicializacion",
    descripcion="ficticio",
    host="aws-0-sa-east-1.pooler.supabase.com",
    puerto=5432,
    base="postgres",
    usuario_db=f"postgres.{REF}",
    rol_servidor="postgres",
    remoto=True,
    exige_respaldo=False,
    exige_usuario_vinculado=True,
)


@pytest.mark.parametrize(
    "nombre", ["uat", "uat-inicializacion", "rma_validacion"]
)
def test_no_admite_otros_entornos(nombre, capsys):
    assert ip.main(["verificar", "--entorno", nombre]) == 2
    assert "No se conectó a nada" in capsys.readouterr().err


def test_aplicar_exige_autorizacion(capsys):
    entorno = "ensayo-inicializacion"
    argumentos = ["referencia", "--entorno", entorno, "--aplicar"]
    assert ip.main(argumentos) == 2
    assert "--autorizacion" in capsys.readouterr().err


@pytest.mark.parametrize("ref", sorted(ip.PROYECTOS_UAT))
def test_nunca_un_proyecto_del_uat(ref):
    with pytest.raises(ce.Rechazo):
        otro = replace(PRODUCCION, usuario_db=f"postgres.{ref}")
        ip.exigir_fuera_del_uat(otro)
    with pytest.raises(ce.Rechazo):
        ip.exigir_fuera_del_uat(PRODUCCION, f"https://{ref}.supabase.co")


def test_la_base_y_auth_son_del_mismo_proyecto():
    ip.exigir_fuera_del_uat(PRODUCCION, f"https://{REF}.supabase.co")
    with pytest.raises(ce.Rechazo):
        ip.exigir_fuera_del_uat(PRODUCCION, "https://otroproyecto.supabase.co")


def test_las_cargas_son_las_de_referencia_y_nunca_las_de_desarrollo():
    assert ip.SEEDS.name == "referencia_operativa"
    nombres = [a.name for a in sorted(ip.SEEDS.glob("*.sql"))]
    assert "05_tipo_otros.sql" in nombres
    assert not any("demo" in n for n in nombres)
