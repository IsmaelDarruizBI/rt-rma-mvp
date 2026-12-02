"""Lector del PDF del recuento (DEC-AJ-59, 65 y 67): extraccion por
posicion, controles de integridad y limites. Solo PDF sinteticos con datos
ficticios (``tests/fixtures/recuento_pdf.py``); el PDF real se verifica en
local y no se versiona.
"""

from datetime import datetime

import pytest

pytest.importorskip("pdfplumber")

from app.domain.models.recuento import clave_sku  # noqa: E402
from app.integraciones import inventario_pdf  # noqa: E402
from app.integraciones.inventario_pdf import (  # noqa: E402
    CodigoLectura,
    RecuentoIlegibleError,
    leer_recuento_pdf,
)
from tests.fixtures.recuento_pdf import (  # noqa: E402
    fila,
    filas_ficticias,
    pdf_con_flujo,
    pdf_recuento,
)


def _rechazo(contenido: bytes, **opciones) -> RecuentoIlegibleError:
    with pytest.raises(RecuentoIlegibleError) as error:
        leer_recuento_pdf(contenido, **opciones)
    return error.value


def test_lee_todas_las_filas_de_varias_paginas():
    filas = filas_ficticias(65)
    recuento = leer_recuento_pdf(pdf_recuento(filas))
    assert recuento.paginas == 3
    assert len(recuento.filas) == 65
    assert recuento.unidades == sum(int(f[3]) for f in filas)
    assert recuento.sku_distintos == 65
    assert recuento.generado_en == datetime(2026, 11, 30, 19, 40, 8)
    assert recuento.fuente == "PDF_RECUENTO"
    assert recuento.formato == "LISTA_DE_PRECIOS"
    assert [f.numero for f in recuento.filas] == list(range(1, 66))
    assert [f.sku for f in recuento.filas] == [f[0] for f in filas]
    assert [f.pagina for f in recuento.filas][29:31] == [1, 2]
    primera = recuento.filas[0]
    assert (primera.nombre, primera.categoria) == (
        "Producto ficticio TST-0001",
        "GENERICO",
    )
    assert len(recuento.huella) == 64


def test_es_deterministico():
    contenido = pdf_recuento(filas_ficticias(40))
    assert leer_recuento_pdf(contenido) == leer_recuento_pdf(contenido)


def test_conserva_acentos_simbolos_y_categorias_de_varias_palabras():
    (leida,) = leer_recuento_pdf(
        pdf_recuento(
            [
                fila(
                    "ÑANDÚ-12/12pro",
                    3,
                    "Batería «autoprogramable» iPhone 12/12 Pro",
                    "BEEWAN Autoprogramables",
                )
            ]
        )
    ).filas
    assert leida.sku == "ÑANDÚ-12/12pro"
    assert leida.nombre == "Batería «autoprogramable» iPhone 12/12 Pro"
    assert leida.categoria == "BEEWAN Autoprogramables"
    assert leida.cantidad == 3


def test_cantidad_cero_es_una_cantidad_valida():
    (leida,) = leer_recuento_pdf(pdf_recuento([fila("TST-0", 0)])).filas
    assert leida.cantidad == 0


def test_detecta_skus_repetidos_sin_distinguir_mayusculas():
    recuento = leer_recuento_pdf(
        pdf_recuento([fila("abc-1", 1), fila("TST-2", 2), fila("ABC-1", 3)])
    )
    assert recuento.duplicados() == {clave_sku("ABC-1"): [1, 3]}
    assert recuento.sku_distintos == 2


def test_sin_fecha_de_generacion():
    recuento = leer_recuento_pdf(
        pdf_recuento([fila("TST-1", 1)], generado=None)
    )
    assert recuento.generado_en is None


# --- Archivos invalidos ------------------------------------------------------


@pytest.mark.parametrize(
    "contenido",
    [b"", b"hola, no soy un PDF", b"%PDF-1.4\n%%EOF"],
)
def test_archivo_vacio_o_que_no_es_pdf(contenido):
    assert _rechazo(contenido).codigo is CodigoLectura.PDF_ILEGIBLE


def test_pdf_danado():
    contenido = pdf_recuento(filas_ficticias(5))
    assert (
        _rechazo(contenido[: len(contenido) // 3]).codigo
        is CodigoLectura.PDF_ILEGIBLE
    )


def test_limite_de_tamano(monkeypatch):
    contenido = pdf_recuento(filas_ficticias(5))
    monkeypatch.setattr(inventario_pdf, "MAX_BYTES", len(contenido) - 1)
    error = _rechazo(contenido)
    assert error.codigo is CodigoLectura.PDF_ILEGIBLE
    assert "supera" in str(error)


def test_limite_de_paginas(monkeypatch):
    monkeypatch.setattr(inventario_pdf, "MAX_PAGINAS", 2)
    error = _rechazo(pdf_recuento(filas_ficticias(65)))
    assert error.codigo is CodigoLectura.PDF_ILEGIBLE
    assert "máximo" in str(error)


def test_limite_de_tiempo():
    instantes = iter([0.0, 0.0, 100.0, 100.0, 100.0])
    error = _rechazo(
        pdf_recuento(filas_ficticias(65)),
        max_segundos=10,
        reloj=lambda: next(instantes),
    )
    assert error.codigo is CodigoLectura.PDF_ILEGIBLE
    assert "tiempo" in str(error)


def test_pagina_faltante():
    error = _rechazo(pdf_recuento(filas_ficticias(65), omitir_paginas=[2]))
    assert error.codigo is CodigoLectura.PDF_INCOMPLETO


def test_ultima_pagina_faltante_por_el_total_declarado():
    error = _rechazo(pdf_recuento(filas_ficticias(65), total_declarado=4))
    assert error.codigo is CodigoLectura.PDF_INCOMPLETO


def test_pagina_sin_pie():
    error = _rechazo(pdf_recuento(filas_ficticias(65), sin_pie_en=[2]))
    assert error.codigo is CodigoLectura.PDF_INCOMPLETO


def test_otro_reporte():
    error = _rechazo(
        pdf_recuento(filas_ficticias(5), nombre_reporte="Lista de Clientes")
    )
    assert error.codigo is CodigoLectura.FORMATO_NO_RECONOCIDO


def test_otras_columnas():
    error = _rechazo(
        pdf_recuento(
            filas_ficticias(5),
            encabezado=("SKU", "Nombre", "Categoria", "Precio"),
        )
    )
    assert error.codigo is CodigoLectura.FORMATO_NO_RECONOCIDO


def test_sin_filas():
    error = _rechazo(pdf_recuento([]))
    assert error.codigo is CodigoLectura.FORMATO_NO_RECONOCIDO


def test_fechas_de_generacion_distintas_entre_paginas():
    error = _rechazo(
        pdf_recuento(
            filas_ficticias(65),
            generado_por_pagina={2: "01/12/2026 08:00:00"},
        )
    )
    assert error.codigo is CodigoLectura.FORMATO_NO_RECONOCIDO


@pytest.mark.parametrize("cantidad", ["", "-2", "1.5", "1,5", "dos", "12 3"])
def test_fila_con_cantidad_invalida_rechaza_el_archivo_entero(cantidad):
    filas = filas_ficticias(10)
    filas[4] = fila("TST-MAL", cantidad)
    error = _rechazo(pdf_recuento(filas))
    assert error.codigo is CodigoLectura.FILA_ILEGIBLE
    assert len(error.detalles) == 1
    assert "TST-MAL" in error.detalles[0]


def test_fila_sin_sku():
    filas = filas_ficticias(3)
    filas[1] = ("", "Producto sin SKU", "GENERICO", 4)
    assert _rechazo(pdf_recuento(filas)).codigo is CodigoLectura.FILA_ILEGIBLE


def test_texto_suelto_entre_las_filas():
    error = _rechazo(
        pdf_recuento(
            filas_ficticias(5),
            renglones_extra={1: [(150, "Subtotal de la página")]},
        )
    )
    assert error.codigo is CodigoLectura.FILA_ILEGIBLE


def test_informa_varias_filas_ilegibles_juntas():
    filas = filas_ficticias(10)
    filas[2] = fila("TST-A", "x")
    filas[6] = fila("TST-B", "-1")
    error = _rechazo(pdf_recuento(filas))
    assert error.codigo is CodigoLectura.FILA_ILEGIBLE
    assert len(error.detalles) == 2


# --- Revision de QA (etapas 1 y 2) ------------------------------------------


@pytest.mark.parametrize(
    "posicion", ["fila_debajo_del_pie", "fila_sobre_el_encabezado"]
)
def test_fila_fuera_de_la_zona_de_datos_rechaza_el_archivo(posicion):
    """QA m-1: un producto fuera de la banda contaria cero por ausencia."""
    error = _rechazo(
        pdf_recuento(filas_ficticias(3), **{posicion: fila("TST-FUERA", 9)})
    )
    assert error.codigo is CodigoLectura.FILA_ILEGIBLE
    assert "TST-FUERA" in error.detalles[0]


def test_otro_reporte_cuyo_nombre_empieza_igual():
    """QA m-2: «Lista de Precios Mayoristas» no es el reporte."""
    error = _rechazo(
        pdf_recuento(
            filas_ficticias(3), nombre_reporte="Lista de Precios Mayoristas"
        )
    )
    assert error.codigo is CodigoLectura.FORMATO_NO_RECONOCIDO


def test_solo_digitos_ascii_en_la_cantidad():
    """QA m-3: el patron de la cantidad no acepta digitos de otras
    escrituras (ancho completo, arabigo-indicos)."""
    assert inventario_pdf._CANTIDAD.fullmatch("12")
    assert not inventario_pdf._CANTIDAD.fullmatch("１２")
    assert not inventario_pdf._CANTIDAD.fullmatch("١٢")


def test_flujo_que_se_descomprime_enorme_se_rechaza_rapido():
    """QA M-2: 20 MB de operadores en un archivo de ~30 KB. Se mide el
    contenido con una descompresion acotada antes de interpretarlo."""
    import time

    bomba = pdf_con_flujo(b"0 0 m\n" * (20 * 1024 * 1024 // 6))
    assert len(bomba) < 100_000
    inicio = time.monotonic()
    error = _rechazo(bomba)
    assert error.codigo is CodigoLectura.PDF_ILEGIBLE
    assert "demasiado" in str(error)
    assert time.monotonic() - inicio < 5


def test_compresion_no_admitida():
    contenido = pdf_con_flujo(b"BT ET", comprimido=False).replace(
        b"/Length", b"/Filter /LZWDecode /Length"
    )
    assert _rechazo(contenido).codigo is CodigoLectura.PDF_ILEGIBLE
