"""La salida del registro de mediciones (``app/core/medicion.py``).

Regresion de la falla por orden de las suites de PostgreSQL (06/12/2026): el
manejador guardaba la salida estandar del primer uso. Si despues se cerraba
(otra prueba con ``capsys``, o una tuberia cortada), ``logging`` escribia en
la salida de errores el traceback completo, con el detalle del error que
estaba en curso y que la herramienta de CONC-0000 no muestra nunca.
"""

import io
import logging
import sys

import pytest

from app.core import medicion


@pytest.fixture
def desde_cero(monkeypatch):
    """Deja el registro sin manejadores, como un proceso recien iniciado. Se
    llama dentro de la prueba: pytest agrega el suyo al empezarla, y con
    cualquier manejador presente el registro no crea el propio."""

    def _desde_cero():
        monkeypatch.setattr(logging.getLogger(medicion.NOMBRE), "handlers", [])

    return _desde_cero


def test_usa_la_salida_vigente_y_no_la_del_primer_uso(monkeypatch, desde_cero):
    desde_cero()
    primera, segunda = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, "stdout", primera)
    medicion.registrar("uno", {})
    primera.close()
    monkeypatch.setattr(sys, "stdout", segunda)
    errores = io.StringIO()
    monkeypatch.setattr(sys, "stderr", errores)
    medicion.registrar("dos", {})
    assert '"evento": "dos"' in segunda.getvalue()
    assert errores.getvalue() == ""


@pytest.mark.parametrize("salida", ["cerrada", "ausente"])
def test_sin_salida_no_falla_ni_muestra_el_error_en_curso(
    monkeypatch, desde_cero, salida
):
    desde_cero()
    rota = None
    if salida == "cerrada":
        rota = io.StringIO()
        rota.close()
    errores = io.StringIO()
    monkeypatch.setattr(sys, "stdout", rota)
    monkeypatch.setattr(sys, "stderr", errores)
    try:
        raise RuntimeError("detalle que no se muestra")
    except RuntimeError:
        medicion.registrar("evento", {})
    assert errores.getvalue() == ""
