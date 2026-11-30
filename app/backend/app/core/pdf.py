"""Escritor de PDF minimo, sin dependencias.

Lo justo para un comprobante de una o pocas paginas A4: texto en
Helvetica y Helvetica-Bold (las fuentes estandar que todo lector de PDF
trae, con codificacion WinAnsi: acentos, enie, comillas angulares), lineas
y rectangulos, en gris o (VAL-40) en color RGB, e imagenes JPEG o PNG (el
logo de la empresa). No embebe fuentes y el texto no se comprime: el
archivo es chico y el texto se puede buscar. Sin color ni imagenes, las
operaciones son exactamente las de antes (los documentos anteriores dan
los mismos bytes).

Es deterministico: los mismos datos dan los mismos bytes (la fecha del
documento la pasa quien lo arma), asi que un snapshot reproduce siempre
el mismo PDF.

    Pdf            paginas, dibujo y ``bytes()``
    ancho_texto    ancho de un texto en puntos, para alinear y cortar
    cortar         corta un texto en lineas que entran en un ancho
"""

import struct
import unicodedata
import zlib
from dataclasses import dataclass
from datetime import datetime

Color = tuple[float, float, float]

ANCHO_A4 = 595.28
ALTO_A4 = 841.89

# Anchos (1/1000 del tamano) de los caracteres 32..126, de los AFM de
# Helvetica y Helvetica-Bold.
_ANCHOS = {
    False: [
        278,
        278,
        355,
        556,
        556,
        889,
        667,
        191,
        333,
        333,
        389,
        584,
        278,
        333,
        278,
        278,
        556,
        556,
        556,
        556,
        556,
        556,
        556,
        556,
        556,
        556,
        278,
        278,
        584,
        584,
        584,
        556,
        1015,
        667,
        667,
        722,
        722,
        667,
        611,
        778,
        722,
        278,
        500,
        667,
        556,
        833,
        722,
        778,
        667,
        778,
        722,
        667,
        611,
        722,
        667,
        944,
        667,
        667,
        611,
        278,
        278,
        278,
        469,
        556,
        333,
        556,
        556,
        500,
        556,
        556,
        278,
        556,
        556,
        222,
        222,
        500,
        222,
        833,
        556,
        556,
        556,
        556,
        333,
        500,
        278,
        556,
        500,
        722,
        500,
        500,
        500,
        334,
        260,
        334,
        584,
    ],
    True: [
        278,
        333,
        474,
        556,
        556,
        889,
        722,
        238,
        333,
        333,
        389,
        584,
        278,
        333,
        278,
        278,
        556,
        556,
        556,
        556,
        556,
        556,
        556,
        556,
        556,
        556,
        333,
        333,
        584,
        584,
        584,
        611,
        975,
        722,
        722,
        722,
        722,
        667,
        611,
        778,
        722,
        278,
        556,
        722,
        611,
        833,
        722,
        778,
        667,
        778,
        722,
        667,
        611,
        722,
        667,
        944,
        667,
        667,
        611,
        333,
        278,
        333,
        584,
        556,
        333,
        556,
        611,
        556,
        611,
        556,
        333,
        611,
        611,
        278,
        278,
        556,
        278,
        889,
        611,
        611,
        611,
        611,
        389,
        556,
        333,
        611,
        556,
        778,
        556,
        556,
        500,
        389,
        280,
        389,
        584,
    ],
}
# Fuera de ASCII: los que no se derivan de su letra base.
_ANCHOS_EXTRA = {
    "«": 556,
    "»": 556,
    "·": 278,
    "—": 1000,
    "–": 556,
    "°": 400,
    "º": 365,
    "ª": 370,
    "¿": 611,
    "¡": 333,
    "€": 556,
    "…": 1000,
    "“": 333,
    "”": 333,
    "‘": 222,
    "’": 222,
    "•": 350,
}


def _ancho_caracter(caracter: str, negrita: bool) -> int:
    codigo = ord(caracter)
    if 32 <= codigo <= 126:
        return _ANCHOS[negrita][codigo - 32]
    if caracter in _ANCHOS_EXTRA:
        return _ANCHOS_EXTRA[caracter]
    base = unicodedata.normalize("NFD", caracter)[:1]
    if base and 32 <= ord(base) <= 126:
        return _ANCHOS[negrita][ord(base) - 32]
    return 556


def ancho_texto(texto: str, tamano: float, negrita: bool = False) -> float:
    """Ancho del texto en puntos con esa fuente y tamano."""
    return (
        sum(_ancho_caracter(caracter, negrita) for caracter in texto)
        * tamano
        / 1000
    )


def cortar(
    texto: str, ancho: float, tamano: float, negrita: bool = False
) -> list[str]:
    """Lineas que entran en ``ancho``, cortando entre palabras.

    Una palabra mas larga que el ancho se corta donde haga falta. Los
    saltos de linea del texto se respetan.
    """
    lineas: list[str] = []
    for parrafo in texto.splitlines() or [""]:
        actual = ""
        for palabra in parrafo.split():
            candidata = f"{actual} {palabra}" if actual else palabra
            if ancho_texto(candidata, tamano, negrita) <= ancho:
                actual = candidata
                continue
            if actual:
                lineas.append(actual)
            while ancho_texto(palabra, tamano, negrita) > ancho:
                corte = len(palabra) - 1
                while (
                    corte > 1
                    and ancho_texto(palabra[:corte], tamano, negrita) > ancho
                ):
                    corte -= 1
                lineas.append(palabra[:corte])
                palabra = palabra[corte:]
            actual = palabra
        lineas.append(actual)
    return lineas


def _cadena(texto: str) -> bytes:
    """Texto como cadena literal de PDF en WinAnsi (cp1252)."""
    datos = texto.encode("cp1252", errors="replace")
    return (
        b"("
        + datos.replace(b"\\", b"\\\\")
        .replace(b"(", b"\\(")
        .replace(b")", b"\\)")
        .replace(b"\r", b"")
        .replace(b"\n", b" ")
        + b")"
    )


def _numero(valor: float) -> bytes:
    return f"{valor:.2f}".rstrip("0").rstrip(".").encode("ascii") or b"0"


def _fecha_pdf(fecha: datetime) -> bytes:
    desfase = fecha.utcoffset()
    sufijo = "Z"
    if desfase is not None and desfase.total_seconds():
        minutos = int(desfase.total_seconds() // 60)
        signo = "+" if minutos >= 0 else "-"
        minutos = abs(minutos)
        sufijo = f"{signo}{minutos // 60:02d}'{minutos % 60:02d}'"
    return f"D:{fecha:%Y%m%d%H%M%S}{sufijo}".encode("ascii")


class ImagenNoSoportadaError(ValueError):
    """La imagen no es un JPEG ni un PNG de 8 bits no entrelazado."""


@dataclass(frozen=True)
class ImagenPdf:
    """Una imagen lista para el PDF (VAL-40: el logo de la empresa).

    ``datos``: el JPEG tal cual (``DCTDecode``) o los pixeles comprimidos
    (``FlateDecode``); ``alfa``: la transparencia de un PNG, como mascara
    en gris comprimida."""

    ancho_px: int
    alto_px: int
    espacio: str
    filtro: str
    datos: bytes
    alfa: bytes | None = None

    @property
    def proporcion(self) -> float:
        return self.ancho_px / self.alto_px


def imagen_desde_archivo(contenido: bytes) -> ImagenPdf:
    """Un JPEG o un PNG (8 bits por canal, sin entrelazar)."""
    if contenido[:2] == b"\xff\xd8":
        return _desde_jpeg(contenido)
    if contenido[:8] == b"\x89PNG\r\n\x1a\n":
        return _desde_png(contenido)
    raise ImagenNoSoportadaError("Solo se admiten imagenes JPEG o PNG.")


def _desde_jpeg(contenido: bytes) -> ImagenPdf:
    i = 2
    while i + 4 <= len(contenido):
        if contenido[i] != 0xFF:
            raise ImagenNoSoportadaError("JPEG invalido.")
        marca = contenido[i + 1]
        largo = struct.unpack(">H", contenido[i + 2 : i + 4])[0]
        if 0xC0 <= marca <= 0xCF and marca not in (0xC4, 0xC8, 0xCC):
            alto, ancho = struct.unpack(">HH", contenido[i + 5 : i + 9])
            espacio = {1: "DeviceGray", 3: "DeviceRGB", 4: "DeviceCMYK"}.get(
                contenido[i + 9]
            )
            if espacio is None:
                raise ImagenNoSoportadaError("JPEG con componentes raros.")
            return ImagenPdf(ancho, alto, espacio, "DCTDecode", contenido)
        i += 2 + largo
    raise ImagenNoSoportadaError("JPEG sin dimensiones.")


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _desfiltrar(crudo: bytes, ancho: int, alto: int, canales: int) -> bytes:
    """Los pixeles de un PNG, sin los filtros de cada fila."""
    fila = ancho * canales
    pixeles = bytearray()
    anterior = bytearray(fila)
    for y in range(alto):
        inicio = y * (fila + 1)
        filtro = crudo[inicio]
        linea = bytearray(crudo[inicio + 1 : inicio + 1 + fila])
        for x in range(fila):
            izquierda = linea[x - canales] if x >= canales else 0
            arriba = anterior[x]
            diagonal = anterior[x - canales] if x >= canales else 0
            if filtro == 1:
                linea[x] = (linea[x] + izquierda) & 0xFF
            elif filtro == 2:
                linea[x] = (linea[x] + arriba) & 0xFF
            elif filtro == 3:
                linea[x] = (linea[x] + (izquierda + arriba) // 2) & 0xFF
            elif filtro == 4:
                linea[x] = (
                    linea[x] + _paeth(izquierda, arriba, diagonal)
                ) & 0xFF
        pixeles += linea
        anterior = linea
    return bytes(pixeles)


def _desde_png(contenido: bytes) -> ImagenPdf:
    i = 8
    cabecera = None
    paleta = b""
    transparencia = b""
    datos = bytearray()
    while i + 8 <= len(contenido):
        largo = struct.unpack(">I", contenido[i : i + 4])[0]
        tipo = contenido[i + 4 : i + 8]
        cuerpo = contenido[i + 8 : i + 8 + largo]
        if tipo == b"IHDR":
            cabecera = struct.unpack(">IIBBBBB", cuerpo)
        elif tipo == b"PLTE":
            paleta = cuerpo
        elif tipo == b"tRNS":
            transparencia = cuerpo
        elif tipo == b"IDAT":
            datos += cuerpo
        elif tipo == b"IEND":
            break
        i += 12 + largo
    if cabecera is None:
        raise ImagenNoSoportadaError("PNG sin cabecera.")
    ancho, alto, bits, color, _, _, entrelazado = cabecera
    canales = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color)
    if bits != 8 or entrelazado or canales is None:
        raise ImagenNoSoportadaError(
            "Solo PNG de 8 bits por canal, sin entrelazar."
        )
    pixeles = _desfiltrar(zlib.decompress(bytes(datos)), ancho, alto, canales)
    color_px = bytearray()
    alfa = bytearray()
    con_alfa = color in (4, 6) or (color == 3 and bool(transparencia))
    for indice in range(0, len(pixeles), canales):
        px = pixeles[indice : indice + canales]
        if color == 3:
            entrada = px[0]
            color_px += paleta[entrada * 3 : entrada * 3 + 3]
            alfa.append(
                transparencia[entrada] if entrada < len(transparencia) else 255
            )
        elif color in (4, 6):
            color_px += px[:-1]
            alfa.append(px[-1])
        else:
            color_px += px
    return ImagenPdf(
        ancho,
        alto,
        "DeviceGray" if color in (0, 4) else "DeviceRGB",
        "FlateDecode",
        zlib.compress(bytes(color_px), 9),
        zlib.compress(bytes(alfa), 9) if con_alfa else None,
    )


class Pdf:
    """Un documento A4 que se dibuja pagina por pagina.

    Coordenadas en puntos, con el origen ABAJO a la izquierda (como en
    PDF). ``pagina`` empieza una pagina nueva; todo lo que se dibuja va a
    la ultima.
    """

    def __init__(self, *, titulo: str, fecha: datetime, autor: str = ""):
        self.titulo = titulo
        self.fecha = fecha
        self.autor = autor
        self._paginas: list[list[bytes]] = []
        self._imagenes: list[ImagenPdf] = []
        self.pagina()

    def registrar_imagen(self, imagen: ImagenPdf) -> str:
        """El nombre con que se dibuja la imagen (``Im1``...)."""
        if imagen not in self._imagenes:
            self._imagenes.append(imagen)
        return f"Im{self._imagenes.index(imagen) + 1}"

    @property
    def cantidad_paginas(self) -> int:
        return len(self._paginas)

    def pagina(self) -> None:
        self._paginas.append([])

    def en_pagina(self, indice: int) -> "_Lienzo":
        """Dibuja en una pagina ya creada (por ejemplo, el pie)."""
        return _Lienzo(self._paginas[indice])

    def _actual(self) -> "_Lienzo":
        return _Lienzo(self._paginas[-1])

    def texto(self, *args, **kwargs) -> None:
        self._actual().texto(*args, **kwargs)

    def linea(self, *args, **kwargs) -> None:
        self._actual().linea(*args, **kwargs)

    def rectangulo(self, *args, **kwargs) -> None:
        self._actual().rectangulo(*args, **kwargs)

    def imagen(
        self, imagen: ImagenPdf, x: float, y: float, ancho: float, alto: float
    ) -> None:
        """La imagen con esquina inferior izquierda en (x, y)."""
        self._actual().imagen(self.registrar_imagen(imagen), x, y, ancho, alto)

    def bytes(self) -> bytes:
        objetos: list[bytes] = []

        def agregar(contenido: bytes) -> int:
            objetos.append(contenido)
            return len(objetos)

        catalogo = agregar(b"")  # se completa al final
        paginas = agregar(b"")
        normal = agregar(
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
            b"/Encoding /WinAnsiEncoding >>"
        )
        negrita = agregar(
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
            b"/Encoding /WinAnsiEncoding >>"
        )
        # VAL-40: las imagenes (y su transparencia), si las hay.
        xobjetos = []
        for numero, imagen in enumerate(self._imagenes, start=1):
            dimensiones = (
                f"/Width {imagen.ancho_px} /Height {imagen.alto_px}"
            ).encode("ascii")
            mascara = None
            if imagen.alfa is not None:
                mascara = agregar(
                    _flujo(
                        b"/Type /XObject /Subtype /Image "
                        + dimensiones
                        + b" /ColorSpace /DeviceGray /BitsPerComponent 8"
                        + b" /Filter /FlateDecode",
                        imagen.alfa,
                    )
                )
            objeto = agregar(
                _flujo(
                    b"/Type /XObject /Subtype /Image "
                    + dimensiones
                    + f" /ColorSpace /{imagen.espacio} /BitsPerComponent 8"
                    f" /Filter /{imagen.filtro}".encode("ascii")
                    + (
                        f" /SMask {mascara} 0 R".encode("ascii")
                        if mascara
                        else b""
                    ),
                    imagen.datos,
                )
            )
            xobjetos.append(f"/Im{numero} {objeto} 0 R".encode("ascii"))
        recursos_imagenes = (
            b" /XObject << " + b" ".join(xobjetos) + b" >>"
            if xobjetos
            else b""
        )
        hijas = []
        for operaciones in self._paginas:
            flujo = b"\n".join(operaciones)
            contenido = agregar(
                b"<< /Length "
                + str(len(flujo)).encode("ascii")
                + b" >>\nstream\n"
                + flujo
                + b"\nendstream"
            )
            hijas.append(
                agregar(
                    b"<< /Type /Page /Parent "
                    + f"{paginas} 0 R".encode("ascii")
                    + b" /MediaBox [0 0 "
                    + _numero(ANCHO_A4)
                    + b" "
                    + _numero(ALTO_A4)
                    + b"] /Resources << /Font << /F1 "
                    + f"{normal} 0 R /F2 {negrita} 0 R".encode("ascii")
                    + b" >>"
                    + recursos_imagenes
                    + b" >> /Contents "
                    + f"{contenido} 0 R".encode("ascii")
                    + b" >>"
                )
            )
        objetos[catalogo - 1] = (
            b"<< /Type /Catalog /Pages "
            + f"{paginas} 0 R".encode("ascii")
            + b" >>"
        )
        objetos[paginas - 1] = (
            b"<< /Type /Pages /Kids ["
            + b" ".join(f"{hija} 0 R".encode("ascii") for hija in hijas)
            + b"] /Count "
            + str(len(hijas)).encode("ascii")
            + b" >>"
        )
        info = agregar(
            b"<< /Title "
            + _cadena(self.titulo)
            + b" /Author "
            + _cadena(self.autor)
            + b" /Producer (Rosario Tecno RMA) /CreationDate ("
            + _fecha_pdf(self.fecha)
            + b") >>"
        )

        salida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        posiciones = []
        for numero, contenido in enumerate(objetos, start=1):
            posiciones.append(len(salida))
            salida += f"{numero} 0 obj\n".encode("ascii")
            salida += contenido + b"\nendobj\n"
        inicio_xref = len(salida)
        salida += f"xref\n0 {len(objetos) + 1}\n".encode("ascii")
        salida += b"0000000000 65535 f \n"
        for posicion in posiciones:
            salida += f"{posicion:010d} 00000 n \n".encode("ascii")
        salida += (
            f"trailer\n<< /Size {len(objetos) + 1} /Root {catalogo} 0 R "
            f"/Info {info} 0 R >>\nstartxref\n{inicio_xref}\n%%EOF\n"
        ).encode("ascii")
        return bytes(salida)


def _flujo(diccionario: bytes, datos: bytes) -> bytes:
    return (
        b"<< "
        + diccionario
        + f" /Length {len(datos)}".encode("ascii")
        + b" >>\nstream\n"
        + datos
        + b"\nendstream"
    )


def _color(color: Color, operador: bytes) -> bytes:
    return b" ".join(_numero(c) for c in color) + b" " + operador


class _Lienzo:
    """Las operaciones de dibujo de una pagina."""

    def __init__(self, operaciones: list[bytes]):
        self._operaciones = operaciones

    def texto(
        self,
        x: float,
        y: float,
        texto: str,
        *,
        tamano: float = 10,
        negrita: bool = False,
        gris: float = 0,
        derecha: bool = False,
        color: Color | None = None,
    ) -> None:
        """Una linea de texto; con ``derecha``, ``x`` es el borde derecho.
        ``color`` (RGB, de 0 a 1) reemplaza al gris."""
        if derecha:
            x -= ancho_texto(texto, tamano, negrita)
        self._operaciones.append(
            b"BT /"
            + (b"F2 " if negrita else b"F1 ")
            + _numero(tamano)
            + b" Tf "
            + (_color(color, b"rg ") if color else _numero(gris) + b" g ")
            + _numero(x)
            + b" "
            + _numero(y)
            + b" Td "
            + _cadena(texto)
            + b" Tj ET"
        )

    def linea(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        *,
        grosor: float = 0.5,
        gris: float = 0.7,
        color: Color | None = None,
    ) -> None:
        self._operaciones.append(
            _numero(grosor)
            + b" w "
            + (_color(color, b"RG ") if color else _numero(gris) + b" G ")
            + b" ".join(_numero(v) for v in (x1, y1))
            + b" m "
            + b" ".join(_numero(v) for v in (x2, y2))
            + b" l S"
        )

    def rectangulo(
        self,
        x: float,
        y: float,
        ancho: float,
        alto: float,
        *,
        relleno: float | Color | None = None,
        borde: float | Color | None = 0.7,
        grosor: float = 0.5,
    ) -> None:
        """Rectangulo con esquina inferior izquierda en (x, y). Relleno y
        borde en gris (un numero) o en color (RGB)."""
        partes = [_numero(grosor) + b" w"]
        if relleno is not None:
            partes.append(
                _color(relleno, b"rg")
                if isinstance(relleno, tuple)
                else _numero(relleno) + b" g"
            )
        if borde is not None:
            partes.append(
                _color(borde, b"RG")
                if isinstance(borde, tuple)
                else _numero(borde) + b" G"
            )
        partes.append(
            b" ".join(_numero(v) for v in (x, y, ancho, alto)) + b" re"
        )
        if relleno is not None and borde is not None:
            partes.append(b"B")
        elif relleno is not None:
            partes.append(b"f")
        else:
            partes.append(b"S")
        self._operaciones.append(b" ".join(partes))

    def imagen(
        self, nombre: str, x: float, y: float, ancho: float, alto: float
    ) -> None:
        self._operaciones.append(
            b"q "
            + b" ".join(_numero(v) for v in (ancho, 0, 0, alto, x, y))
            + b" cm /"
            + nombre.encode("ascii")
            + b" Do Q"
        )
