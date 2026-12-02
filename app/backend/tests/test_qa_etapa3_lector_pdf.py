"""QA independiente de la etapa 3: endurecimiento del lector del PDF.

Datos ficticios (``tests/fixtures/recuento_pdf.py``). Las que fallan son
hallazgos del informe de QA.
"""

import re
import zlib

import pytest

pytest.importorskip("pdfplumber")

from app.integraciones import inventario_pdf as lector  # noqa: E402
from tests.fixtures.recuento_pdf import fila, pdf_recuento  # noqa: E402


def _con_flujo_de_objetos(original: bytes, relleno: int = 0) -> bytes:
    """El mismo PDF, con los objetos que no son flujos (catalogo, arbol de
    paginas, paginas, fuentes) dentro de un flujo de objetos (ObjStm,
    PDF 1.5) y una tabla de referencias en flujo: lo que produce cualquier
    generador moderno al optimizar. ``relleno``: espacios agregados al
    final del flujo de objetos (se comprimen casi a nada)."""
    objetos = {
        int(n): cuerpo
        for n, cuerpo in re.findall(
            rb"(?:^|\n)(\d+) 0 obj\n(.*?)\nendobj", original, re.S
        )
    }
    raiz = int(re.search(rb"/Root (\d+) 0 R", original).group(1))
    con_flujo = {n for n, c in objetos.items() if b"stream" in c}
    sueltos = sorted(n for n in objetos if n not in con_flujo)
    contenedor = max(objetos) + 1
    referencias = contenedor + 1
    cabecera, cuerpo = b"", b""
    for n in sueltos:
        cabecera += b"%d %d " % (n, len(cuerpo))
        cuerpo += objetos[n] + b"\n"
    datos = zlib.compress(cabecera + cuerpo + b" " * relleno)
    salida = bytearray(b"%PDF-1.5\n")
    posiciones = {}
    for n in sorted(con_flujo):
        posiciones[n] = len(salida)
        salida += b"%d 0 obj\n" % n + objetos[n] + b"\nendobj\n"
    posiciones[contenedor] = len(salida)
    salida += (
        b"%d 0 obj\n<< /Type /ObjStm /N %d /First %d /Filter /FlateDecode "
        b"/Length %d >>\nstream\n"
        % (contenedor, len(sueltos), len(cabecera), len(datos))
    )
    salida += datos + b"\nendstream\nendobj\n"
    posiciones[referencias] = len(salida)
    filas = [b"\x00" + b"\x00" * 4 + b"\xff\xff"]
    for n in range(1, referencias + 1):
        if n in sueltos:
            filas.append(
                b"\x02"
                + contenedor.to_bytes(4, "big")
                + sueltos.index(n).to_bytes(2, "big")
            )
        elif n in posiciones:
            filas.append(b"\x01" + posiciones[n].to_bytes(4, "big") + b"\0\0")
        else:
            filas.append(b"\x00" * 7)
    tabla = b"".join(filas)
    salida += (
        b"%d 0 obj\n<< /Type /XRef /Size %d /W [1 4 2] /Root %d 0 R "
        b"/Length %d >>\nstream\n"
        % (referencias, referencias + 1, raiz, len(tabla))
    )
    salida += tabla + b"\nendstream\nendobj\n"
    salida += b"startxref\n%d\n%%%%EOF\n" % posiciones[referencias]
    return bytes(salida)


FILAS = [fila(f"QA-{i:03d}", i) for i in range(1, 40)]


def test_qa_el_pdf_clasico_se_lee():
    leido = lector.leer_recuento_pdf(pdf_recuento(FILAS))
    assert len(leido.filas) == len(FILAS)


def test_qa_el_mismo_pdf_con_flujo_de_objetos_se_lee():
    """Un recuento valido, solo reorganizado con flujos de objetos (PDF
    1.5). pdfminer descomprime el ObjStm al abrir el documento (para
    encontrar el catalogo), antes de ``_controlar_flujos``; despues
    ``_contenido_acotado`` toma ``flujo.data`` (ya descomprimido) y lo
    vuelve a pasar por zlib: «flujo dañado». Un PDF legitimo se rechaza."""
    contenido = _con_flujo_de_objetos(pdf_recuento(FILAS))
    try:
        leido = lector.leer_recuento_pdf(contenido)
    except lector.RecuentoIlegibleError as error:
        pytest.fail(f"Rechazado: {error.codigo} {error}")
    assert len(leido.filas) == len(FILAS)


def test_qa_un_flujo_de_objetos_enorme_se_descomprime_antes_del_control(
    monkeypatch,
):
    """El tope por flujo (``MAX_FLUJO``) no protege los flujos que pdfminer
    descomprime al abrir: el ObjStm con el catalogo se descomprime entero
    (sin tope) dentro de ``pdfplumber.open``. Se mide cuantos bytes
    descomprime zlib en total con un archivo de ~60 KB."""
    contenido = _con_flujo_de_objetos(
        pdf_recuento(FILAS), relleno=64 * 1024 * 1024
    )
    assert len(contenido) < 200_000
    descomprimido = []
    original = zlib.decompress

    def contar(datos, *args, **kwargs):
        salida = original(datos, *args, **kwargs)
        descomprimido.append(len(salida))
        return salida

    import pdfminer.pdftypes

    monkeypatch.setattr(pdfminer.pdftypes.zlib, "decompress", contar)
    with pytest.raises(lector.RecuentoIlegibleError):
        lector.leer_recuento_pdf(contenido)
    assert max(descomprimido, default=0) <= lector.MAX_FLUJO, (
        f"pdfminer descomprimio {max(descomprimido)} bytes de un flujo "
        f"(tope declarado {lector.MAX_FLUJO})"
    )
