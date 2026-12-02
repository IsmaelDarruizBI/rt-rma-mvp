"""PDF sinteticos del reporte «Lista de Precios» (DEC-AJ-65).

Reproducen la estructura del reporte real del sistema de gestion anterior
(encabezado de columnas en la pagina 1, pie «Pagina N de M» y «Nombre del
reporte» en cada pagina, «Generado el» arriba y en el pie, filas de SKU,
nombre, categoria y cantidad) con datos ficticios. El PDF real no se
versiona: el repositorio es publico.

Las variantes (pagina faltante, otro reporte, fila sin cantidad...) se
arman con los parametros de ``pdf_recuento``.
"""

import zlib
from collections.abc import Sequence
from datetime import datetime

from app.core.pdf import Pdf

GENERADO = "30/11/2026 19:40:08"

# Columnas (x en puntos), como en el reporte: los rotulos van centrados
# sobre su columna y los datos empiezan a la izquierda del rotulo.
X_SKU, X_NOMBRE, X_CATEGORIA, X_CANT_DERECHA = 23, 150, 420, 545
ROTULOS = {"SKU": 60, "Nombre": 230, "Categoria": 400, "Cant": 515}
ALTO_FILA = 15.5
FILAS_POR_PAGINA = 30

Fila = tuple[str, str, str, str | int]


def fila(
    sku: str,
    cantidad: str | int,
    nombre: str = "",
    categoria: str = "GENERICO",
) -> Fila:
    return (sku, nombre or f"Producto ficticio {sku}", categoria, cantidad)


def pdf_recuento(
    filas: Sequence[Fila],
    *,
    generado: str | None = GENERADO,
    generado_por_pagina: dict[int, str] | None = None,
    encabezado: Sequence[str] = ("SKU", "Nombre", "Categoria", "Cant"),
    nombre_reporte: str = "Lista de Precios",
    filas_por_pagina: int = FILAS_POR_PAGINA,
    omitir_paginas: Sequence[int] = (),
    total_declarado: int | None = None,
    renglones_extra: dict[int, list[tuple[float, str]]] | None = None,
    sin_pie_en: Sequence[int] = (),
    fila_debajo_del_pie: Fila | None = None,
    fila_sobre_el_encabezado: Fila | None = None,
) -> bytes:
    """El PDF con ``filas`` (sku, nombre, categoria, cantidad) repartidas en
    paginas de ``filas_por_pagina``.

    ``omitir_paginas``: numeros de pagina (desde 1) que no se dibujan,
    aunque el pie siga declarando el total original (un PDF incompleto).
    ``renglones_extra``: por pagina, textos sueltos (x, texto) en un renglon
    de datos adicional, al final de la pagina."""
    trozos = [
        list(filas[i : i + filas_por_pagina])
        for i in range(0, max(len(filas), 1), filas_por_pagina)
    ] or [[]]
    total = total_declarado or len(trozos)
    documento = Pdf(titulo="Lista de Precios", fecha=datetime(2026, 11, 30))
    primera = True
    for numero, trozo in enumerate(trozos, start=1):
        if numero in omitir_paginas:
            continue
        if not primera:
            documento.pagina()
        y = 800.0
        if numero == 1:
            documento.texto(
                120, y, "Empresa Ficticia S.A.", tamano=9, negrita=True
            )
            if generado:
                documento.texto(
                    400, y - 5, f"Generado el: {generado}", tamano=6
                )
            documento.texto(120, y - 13, "30-00000000-0", tamano=8)
            documento.texto(
                400, y - 21, "Generado por: Usuario Ficticio", tamano=6
            )
            documento.texto(
                29, y - 59, "Lista de Precios", tamano=9, negrita=True
            )
            y -= 79
            for rotulo, x in zip(encabezado, ROTULOS.values()):
                documento.texto(x, y, rotulo, tamano=8, negrita=True)
            y -= 16
        if numero == 1 and fila_sobre_el_encabezado:
            _dibujar(documento, 760, fila_sobre_el_encabezado)
        for datos in trozo:
            _dibujar(documento, y, datos)
            y -= ALTO_FILA
        for x, texto in (renglones_extra or {}).get(numero, []):
            documento.texto(x, y, texto, tamano=7)
        if numero not in sin_pie_en:
            fecha = (generado_por_pagina or {}).get(numero, generado)
            documento.texto(19, 20, f"Pagina {numero} de {total}", tamano=10)
            documento.texto(
                205, 20, f"Nombre del reporte: {nombre_reporte}", tamano=8
            )
            if fecha:
                documento.texto(
                    400,
                    20,
                    f"Generado el: {fecha} PC: EQUIPO-FICTICIO",
                    tamano=8,
                )
        if numero == 1 and fila_debajo_del_pie:
            _dibujar(documento, 6, fila_debajo_del_pie)
        primera = False
    return documento.bytes()


def _dibujar(documento: Pdf, y: float, datos: Fila) -> None:
    sku, nombre, categoria, cantidad = datos
    if sku:
        documento.texto(X_SKU, y, sku, tamano=7)
    if nombre:
        documento.texto(X_NOMBRE, y, nombre, tamano=7)
    if categoria:
        documento.texto(X_CATEGORIA, y, categoria, tamano=7)
    if str(cantidad) != "":
        documento.texto(
            X_CANT_DERECHA, y, str(cantidad), tamano=7, derecha=True
        )


def pdf_con_flujo(datos: bytes, *, comprimido: bool = True) -> bytes:
    """Un PDF minimo de una pagina con ``datos`` como flujo de contenido
    (para probar los limites: un flujo chico que se descomprime enorme)."""
    flujo = zlib.compress(datos, 9) if comprimido else datos
    filtro = b"/Filter /FlateDecode " if comprimido else b""
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d %s>>\nstream\n" % (len(flujo), filtro)
        + flujo
        + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    salida = b"%PDF-1.4\n"
    posiciones = []
    for numero, objeto in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n" % numero + objeto + b"\nendobj\n"
    xref = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    salida += b"".join(b"%010d 00000 n \n" % p for p in posiciones)
    salida += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objetos) + 1)
    salida += b"startxref\n%d\n%%%%EOF\n" % xref
    return salida


def filas_ficticias(cantidad: int, prefijo: str = "TST") -> list[Fila]:
    return [fila(f"{prefijo}-{i:04d}", i % 7) for i in range(1, cantidad + 1)]


__all__ = [
    "GENERADO",
    "fila",
    "filas_ficticias",
    "pdf_con_flujo",
    "pdf_recuento",
]
