"""DEC-AJ-47 (ABI-55): compatibilidad general Multimarca.

Diagnostico y Limpieza y mantenimiento · Multimarca se ofrecen para
cualquier equipo de marca conocida que no sea Apple, con modelo tecnico o
sin el; nunca para Apple ni para un equipo sin marca; no se extiende a
otras combinaciones. La tabla de casos es la misma que prueba el frontend
(``tests/fixtures/compatibilidad_casos.json``).
"""

import dataclasses
import json
from pathlib import Path

import pytest

from app.domain.models import TipoReparacion
from app.services.compatibilidad import (
    TrabajoIncompatibleError,
    es_compatible,
    exigir_compatible,
)
from scripts import catalogo_reparaciones as carga

CASOS = json.loads(
    (Path(__file__).parent / "fixtures" / "compatibilidad_casos.json")
    .read_text(encoding="utf-8")
)


def _tipo(clave: str) -> TipoReparacion:
    datos = CASOS["tipos"][clave]
    return TipoReparacion(
        precio=0,
        puntaje=0,
        garantia_dias=90,
        **{
            **datos,
            "modelos_compatibles": (
                None
                if datos["modelos_compatibles"] is None
                else tuple(datos["modelos_compatibles"])
            ),
        },
    )


@pytest.mark.parametrize(
    "caso", CASOS["casos"], ids=lambda c: f"{c['tipo']}-{c['motivo']}"
)
def test_la_regla_de_la_tabla_compartida(caso):
    assert (
        es_compatible(
            _tipo(caso["tipo"]),
            modelo_equipo_id=caso["modelo"],
            marca=caso["marca"],
        )
        is caso["compatible"]
    )


def test_el_rechazo_dice_por_que(monkeypatch):
    class Equipo:
        marca = "Apple"
        modelo_tecnico_id = "MOD-0001"

    class Orden:
        equipo = Equipo()

    with pytest.raises(TrabajoIncompatibleError) as error:
        exigir_compatible(_tipo("DIAGNOSTICO_MULTIMARCA"), Orden())
    assert "no sea Apple" in str(error.value)


def test_la_compatibilidad_general_exige_una_combinacion():
    with pytest.raises(ValueError):
        TipoReparacion(
            id="TR-1",
            nombre="x",
            precio=0,
            puntaje=0,
            garantia_dias=0,
            compatibilidad_general="MARCAS_NO_APPLE",
        )


def test_solo_diagnostico_y_limpieza_multimarca_la_tienen():
    archivos = carga.leer()
    con_general = {
        (t["codigo"], variante, regla)
        for t in archivos.tipos["tipos"]
        for variante, regla in (t.get("compatibilidad_general") or {}).items()
    }
    assert con_general == {
        ("CR-016", "MULTIMARCA", "MARCAS_NO_APPLE"),
        ("CR-017", "MULTIMARCA", "MARCAS_NO_APPLE"),
    }
    plan = carga.construir_plan(archivos)
    generales = {
        c["codigo"]: c["compatibilidad_general"]
        for c in plan["clases"]
        if "compatibilidad_general" in c
    }
    assert generales == {
        "CR-016": {"MULTIMARCA": "MARCAS_NO_APPLE"},
        "CR-017": {"MULTIMARCA": "MARCAS_NO_APPLE"},
    }
    # Sin filas por modelo: Multimarca no tiene compatibilidades en el CSV.
    assert not [
        f
        for f in archivos.compatibilidades
        if f["tipo"] in ("CR-016", "CR-017")
        and f["variante"] == "MULTIMARCA"
    ]


def test_la_validacion_rechaza_una_general_fuera_de_multimarca():
    archivos = carga.leer()
    tipos = json.loads(json.dumps(archivos.tipos))
    for t in tipos["tipos"]:
        if t["codigo"] == "CR-001":
            t["compatibilidad_general"] = {"APPLE": "MARCAS_NO_APPLE"}
        if t["codigo"] == "CR-016":
            t["compatibilidad_general"] = {"MULTIMARCA": "TODO"}
    informe = carga.validar(dataclasses.replace(archivos, tipos=tipos))
    assert any("solo de una variante Multimarca" in e for e in informe.errores)
    assert any("desconocida" in e for e in informe.errores)
