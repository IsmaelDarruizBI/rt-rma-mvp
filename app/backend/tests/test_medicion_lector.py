"""B2 de E5-A: medicion del lector del PDF del recuento.

El registro estructurado de cada lectura (tiempo, memoria del lector, del
backend y del contenedor, paginas, correlacion y codigo del rechazo) sin
contenido del PDF ni datos comerciales, y sin cambiar los limites ni el
resultado del lector. PDF sinteticos.
"""

import json
import logging
import sys

import pytest

pytest.importorskip("pdfplumber")

from app.application import conciliacion_inventario as aplicacion  # noqa: E402
from app.core import correlacion, medicion  # noqa: E402
from app.integraciones import inventario_pdf, memoria  # noqa: E402
from app.integraciones.inventario_pdf import (  # noqa: E402
    CodigoLectura,
    RecuentoIlegibleError,
    leer_recuento_pdf,
    leer_recuento_pdf_aislado,
)
from app.services.conciliacion_inventario import (  # noqa: E402
    RecuentoInvalidoError,
)
from tests.fixtures.recuento_pdf import (  # noqa: E402
    fila,
    filas_ficticias,
    pdf_recuento,
)

CAMPOS = {
    "aislada",
    "backend_pico_kb",
    "backend_rss_kb",
    "bytes",
    "codigo",
    "contenedor_actual_kb",
    "contenedor_limite_kb",
    "contenedor_pico_kb",
    "correlacion",
    "duracion_ms",
    "lector_limite_kb",
    "lector_pico_kb",
    "lector_salida",
    "paginas",
    "resultado",
}
POSIX = sys.platform != "win32"


@pytest.fixture
def registros(monkeypatch):
    vistos: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        aplicacion.mediciones,
        "registrar",
        lambda evento, datos: vistos.append((evento, dict(datos))),
    )
    return vistos


# --- Memoria -----------------------------------------------------------------


def _escribir(ruta, texto):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="ascii")
    return ruta


def test_memoria_lee_proc_y_cgroup_v2(tmp_path):
    proc = _escribir(
        tmp_path / "status",
        "Name:\tpython\nVmHWM:\t  204800 kB\nVmRSS:\t  102400 kB\n",
    )
    v2 = (
        _escribir(tmp_path / "v2/memory.current", "314572800\n"),
        _escribir(tmp_path / "v2/memory.peak", "419430400\n"),
        _escribir(tmp_path / "v2/memory.max", "536870912\n"),
    )
    assert memoria.memoria_actual(proc=proc, cgroup_v2=v2, cgroup_v1=()) == {
        "backend_rss_kb": 102400,
        "backend_pico_kb": 204800,
        "contenedor_actual_kb": 307200,
        "contenedor_pico_kb": 409600,
        "contenedor_limite_kb": 524288,
    }


def test_memoria_usa_cgroup_v1_y_sin_limite_es_none(tmp_path):
    v1 = (
        _escribir(tmp_path / "v1/usage", "1048576\n"),
        _escribir(tmp_path / "v1/max_usage", "2097152\n"),
        _escribir(tmp_path / "v1/limit", str(1 << 62) + "\n"),
    )
    faltan = (tmp_path / "no1", tmp_path / "no2", tmp_path / "no3")
    datos = memoria.memoria_actual(
        proc=tmp_path / "sin_proc", cgroup_v2=faltan, cgroup_v1=v1
    )
    assert datos["contenedor_actual_kb"] == 1024
    assert datos["contenedor_pico_kb"] == 2048
    assert datos["contenedor_limite_kb"] is None
    assert datos["backend_rss_kb"] is None


def test_memoria_sin_nada_que_leer_no_falla(tmp_path):
    faltan = (tmp_path / "a", tmp_path / "b", tmp_path / "c")
    max_v2 = (
        _escribir(tmp_path / "x/memory.current", "1024\n"),
        tmp_path / "x/memory.peak",
        _escribir(tmp_path / "x/memory.max", "max\n"),
    )
    datos = memoria.memoria_actual(
        proc=tmp_path / "nada", cgroup_v2=max_v2, cgroup_v1=faltan
    )
    assert datos["contenedor_actual_kb"] == 1
    assert datos["contenedor_pico_kb"] is None
    assert datos["contenedor_limite_kb"] is None


# --- Correlacion -------------------------------------------------------------


def test_correlacion_toma_el_identificador_del_cliente_si_es_seguro():
    assert (
        correlacion.desde_encabezados({"x-request-id": "e5a-20261202-0001"})
        == "e5a-20261202-0001"
    )


@pytest.mark.parametrize(
    "inseguro",
    [
        "corto",
        "con espacio 1234",
        "a\nINYECTADO-1234",
        "x" * 65,
        "-empieza-mal",
    ],
)
def test_correlacion_descarta_lo_inseguro(inseguro):
    traza = "0123456789abcdef0123456789ABCDEF/123;o=1"
    assert (
        correlacion.desde_encabezados(
            {"x-request-id": inseguro, "x-cloud-trace-context": traza}
        )
        == "0123456789abcdef0123456789abcdef"
    )
    nuevo = correlacion.desde_encabezados({"x-request-id": inseguro})
    assert len(nuevo) == 32 and nuevo != inseguro


# --- El lector ---------------------------------------------------------------


def test_el_lector_informa_su_pico_y_su_salida_sin_cambiar_el_resultado():
    contenido = pdf_recuento(filas_ficticias(40))
    datos: dict = {}
    leido = leer_recuento_pdf_aislado(contenido, medicion=datos)
    assert leido == leer_recuento_pdf(contenido)
    assert datos["lector_salida"] == 0
    if POSIX:
        assert datos["lector_pico_kb"] > 0
    else:
        assert datos["lector_pico_kb"] is None


def test_el_lector_informa_aunque_rechace():
    contenido = pdf_recuento(filas_ficticias(5), nombre_reporte="Otro")
    datos: dict = {}
    with pytest.raises(RecuentoIlegibleError) as error:
        leer_recuento_pdf_aislado(contenido, medicion=datos)
    assert error.value.codigo is CodigoLectura.FORMATO_NO_RECONOCIDO
    assert datos["lector_salida"] == 0
    assert "lector_pico_kb" in datos


def _objetivo_que_muere(conexion, *_):
    import os

    os._exit(3)


def test_si_el_lector_muere_se_informa_su_salida():
    contenido = pdf_recuento(filas_ficticias(5))
    datos: dict = {}
    with pytest.raises(RecuentoIlegibleError):
        leer_recuento_pdf_aislado(
            contenido, medicion=datos, _objetivo=_objetivo_que_muere
        )
    assert datos["lector_salida"] == 3
    assert "lector_pico_kb" not in datos


def _objetivo_antiguo(conexion, contenido, *_):
    """Un lector que responde sin medicion (el contrato anterior)."""
    conexion.send(("error", ("PDF_ILEGIBLE", "x", [])))
    conexion.close()


def test_acepta_una_respuesta_sin_medicion():
    datos: dict = {}
    with pytest.raises(RecuentoIlegibleError):
        leer_recuento_pdf_aislado(
            pdf_recuento(filas_ficticias(3)),
            medicion=datos,
            _objetivo=_objetivo_antiguo,
        )
    assert "lector_pico_kb" not in datos


def test_los_limites_no_cambian():
    assert inventario_pdf.MAX_BYTES == 5 * 1024 * 1024
    assert inventario_pdf.MAX_PAGINAS == 50
    assert inventario_pdf.MAX_SEGUNDOS == 30.0
    assert inventario_pdf.MAX_LECTORES_SIMULTANEOS == 1


# --- El registro de la aplicacion --------------------------------------------


def test_cada_lectura_deja_un_registro_estructurado(registros, monkeypatch):
    monkeypatch.setenv("RMA_PDF_LECTURA_AISLADA", "1")
    correlacion.fijar("prueba-b2-0001")
    contenido = pdf_recuento(filas_ficticias(30))
    leido = aplicacion.leer_recuento(contenido)
    ((evento, datos),) = registros
    assert evento == aplicacion.EVENTO_LECTURA
    assert set(datos) == CAMPOS
    assert datos["resultado"] == "ok"
    assert datos["codigo"] is None
    assert datos["correlacion"] == "prueba-b2-0001"
    assert datos["aislada"] is True
    assert datos["paginas"] == leido.paginas
    assert datos["bytes"] == len(contenido)
    assert datos["duracion_ms"] >= 0
    assert datos["lector_salida"] == 0
    limite = inventario_pdf.MAX_MEMORIA_LECTURA // 1024
    assert datos["lector_limite_kb"] == limite


def test_el_rechazo_registra_el_codigo_y_nunca_el_contenido(
    registros, monkeypatch
):
    """Un renglon ilegible: el rechazo cita el renglon en sus detalles; el
    registro solo lleva el codigo."""
    monkeypatch.setenv("RMA_PDF_LECTURA_AISLADA", "1")
    secreto = "SKU-SECRETO-777"
    contenido = pdf_recuento(
        [fila(secreto, "doce", nombre="Nombre Comercial Reservado")]
    )
    with pytest.raises(RecuentoInvalidoError) as error:
        aplicacion.leer_recuento(contenido)
    ((_, datos),) = registros
    assert datos["resultado"] == "rechazado"
    assert datos["codigo"] == error.value.codigo
    assert set(datos) == CAMPOS
    texto = json.dumps(datos)
    assert secreto not in texto
    assert "Reservado" not in texto
    assert "doce" not in texto


def test_lector_ocupado_queda_registrado(registros, monkeypatch):
    monkeypatch.setenv("RMA_PDF_LECTURA_AISLADA", "1")
    monkeypatch.setattr(inventario_pdf, "ESPERA_LECTOR_SEGUNDOS", 0.1)
    assert inventario_pdf._LECTORES.acquire(timeout=5)
    try:
        with pytest.raises(RecuentoInvalidoError):
            aplicacion.leer_recuento(pdf_recuento(filas_ficticias(3)))
    finally:
        inventario_pdf._LECTORES.release()
    ((_, datos),) = registros
    assert datos["codigo"] == CodigoLectura.LECTOR_OCUPADO.value
    assert datos["lector_salida"] is None


def test_sin_aislamiento_tambien_registra(registros, monkeypatch):
    monkeypatch.setenv("RMA_PDF_LECTURA_AISLADA", "0")
    aplicacion.leer_recuento(pdf_recuento(filas_ficticias(3)))
    ((_, datos),) = registros
    assert datos["aislada"] is False
    assert datos["lector_pico_kb"] is None


def test_una_medicion_que_falla_no_cambia_la_lectura(monkeypatch):
    monkeypatch.setenv("RMA_PDF_LECTURA_AISLADA", "0")

    def falla(**_):
        raise OSError("sin /proc")

    monkeypatch.setattr(aplicacion, "memoria_actual", falla)
    assert aplicacion.leer_recuento(pdf_recuento(filas_ficticias(3))).filas


def test_el_registro_es_una_linea_json_en_la_salida_estandar():
    vistos: list[str] = []

    class Captura(logging.Handler):
        def emit(self, record):
            vistos.append(record.getMessage())

    registro = logging.getLogger(medicion.NOMBRE)
    medicion.registrar("calentar", {})  # crea el manejador propio
    captura = Captura()
    registro.addHandler(captura)
    try:
        medicion.registrar("evento_de_prueba", {"duracion_ms": 12})
    finally:
        registro.removeHandler(captura)
    linea = json.loads(vistos[-1])
    assert linea == {
        "severity": "INFO",
        "message": "evento_de_prueba",
        "evento": "evento_de_prueba",
        "duracion_ms": 12,
    }
    assert registro.propagate is False
    assert registro.level == logging.INFO
