"""Lector del PDF del recuento fisico: reporte «Lista de Precios» del
sistema de gestion anterior (DEC-AJ-59, 65 y 67).

Lee por POSICION, no por el texto corrido (en el texto corrido las
columnas salen desalineadas): agrupa las palabras de cada pagina en
renglones por su coordenada vertical y separa las columnas de un renglon
por los huecos horizontales entre palabras. El formato esperado:

- pagina 1: encabezado de columnas ``SKU  Nombre  Categoria  Cant``;
- cada pagina: pie ``Pagina N de M`` y ``Nombre del reporte: Lista de
  Precios``, y ``Generado el: DD/MM/AAAA HH:MM:SS`` (tambien arriba, en la
  pagina 1);
- cada renglon de datos: SKU, nombre, categoria (fabricante u origen, no
  la categoria de RMA) y cantidad entera >= 0.

Falla cerrado: un archivo que no cumple el formato se rechaza entero, con
un codigo (``RecuentoIlegibleError``); nunca se interpreta a medias, porque
un producto ausente cuenta cero al corte (DEC-AJ-62). No conoce productos
ni stock: devuelve un ``RecuentoLeido`` (``app.domain.models.recuento``),
el mismo contrato que usaria un recuento hecho en RMA.

Limites (archivo no confiable): tamano, paginas, palabras por pagina y
tiempo total de lectura (se controla entre paginas). ``pdfminer`` no
ejecuta contenido activo. Un PDF cifrado se rechaza.

Antes de leer las paginas se recorren todos los objetos del documento:
cada flujo que no es una imagen (contenido, formularios, fuentes, CMaps)
se mide con una descompresion acotada, con un tope por flujo y otro para
el total (etapa 3: el riesgo residual de las fuentes).

``leer_recuento_pdf_aislado`` (lo que usa la aplicacion) lee en un proceso
aparte: si la lectura supera el tiempo, el proceso se termina; en Linux
(Cloud Run) ademas tiene un tope de memoria del sistema operativo. Un PDF
que agote cualquiera de los dos se rechaza sin afectar al servidor.
"""

import io
import multiprocessing
import os
import re
import threading
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from app.domain.models.recuento import (
    FUENTE_PDF_RECUENTO,
    FilaRecuento,
    RecuentoLeido,
    huella_de,
)
from app.integraciones.memoria import pico_del_proceso_kb

FORMATO_LISTA_DE_PRECIOS = "LISTA_DE_PRECIOS"
NOMBRE_REPORTE = "Lista de Precios"
ENCABEZADO = ("SKU", "Nombre", "Categoria", "Cant")

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGINAS = 50
MAX_PALABRAS_POR_PAGINA = 6000
MAX_SEGUNDOS = 30.0
# Contenido descomprimido por pagina (flujos de contenido y formularios):
# una pagina del reporte real ocupa unas decenas de KB. Se controla antes de
# interpretar la pagina, con una descompresion acotada (QA M-2: un archivo
# chico con un flujo comprimido enorme no puede demorar ni agotar memoria).
MAX_CONTENIDO_POR_PAGINA = 2 * 1024 * 1024
# Errores de renglon que se informan juntos antes de rechazar.
MAX_ERRORES_INFORMADOS = 20
# Todos los flujos del documento que no son imagenes (fuentes, CMaps,
# contenido): por flujo y en total, descomprimidos. El reporte real usa
# unos cientos de KB en total.
MAX_FLUJO = 4 * 1024 * 1024
MAX_FLUJOS_TOTAL = 24 * 1024 * 1024
MAX_OBJETOS = 50_000
# Proceso lector aparte: tope de memoria de datos (Linux) y margen para
# arrancar el proceso e importar pdfplumber, que se suma al tiempo maximo.
# Cloud Run tiene 512 MiB por instancia: el lector no puede usar la mitad.
MAX_MEMORIA_LECTURA = (
    int(os.environ.get("RMA_PDF_MEMORIA_MB", "200")) * 1024 * 1024
)
MARGEN_ARRANQUE_SEGUNDOS = 20.0
# QA etapa 3, F5: un solo proceso lector por instancia (512 MiB). Otro
# pedido espera hasta ESPERA_LECTOR_SEGUNDOS y, si sigue ocupado, se
# rechaza con LECTOR_OCUPADO (se reintenta).
MAX_LECTORES_SIMULTANEOS = 1
ESPERA_LECTOR_SEGUNDOS = 15.0
_LECTORES = threading.BoundedSemaphore(MAX_LECTORES_SIMULTANEOS)

# Geometria (en puntos). Dos palabras de un renglon pertenecen a columnas
# distintas si las separa mas que SEPARACION_COLUMNAS; dos palabras estan en
# el mismo renglon si sus bordes superiores difieren a lo sumo en
# TOLERANCIA_RENGLON. Con el PDF real, cualquier separacion entre 4 y 9
# puntos da el mismo resultado.
SEPARACION_COLUMNAS = 6.0
TOLERANCIA_RENGLON = 2.5
TOLERANCIA_PALABRA = 1.5

# Solo digitos ASCII: ``\d`` acepta digitos de cualquier escritura.
_PIE = re.compile(r"Pagina\s+([0-9]+)\s+de\s+([0-9]+)")
_GENERADO = re.compile(
    r"Generado el:\s*([0-9]{2}/[0-9]{2}/[0-9]{4}\s+[0-9]{2}:[0-9]{2}:[0-9]{2})"
)
# El nombre exacto: termina donde empieza «Generado el» o el renglon.
_NOMBRE_REPORTE = re.compile(
    r"Nombre del reporte:\s*"
    + re.escape(NOMBRE_REPORTE)
    + r"(?=\s+Generado el:|\s*$)",
    re.MULTILINE,
)
_CANTIDAD = re.compile(r"[0-9]{1,9}")


class CodigoLectura(StrEnum):
    PDF_ILEGIBLE = "PDF_ILEGIBLE"
    FORMATO_NO_RECONOCIDO = "FORMATO_NO_RECONOCIDO"
    PDF_INCOMPLETO = "PDF_INCOMPLETO"
    FILA_ILEGIBLE = "FILA_ILEGIBLE"
    LECTOR_OCUPADO = "LECTOR_OCUPADO"


class RecuentoIlegibleError(ValueError):
    """El archivo no es un recuento valido: se rechaza entero."""

    def __init__(
        self,
        codigo: CodigoLectura,
        mensaje: str,
        detalles: list[str] | None = None,
    ) -> None:
        super().__init__(mensaje)
        self.codigo = codigo
        self.detalles = list(detalles or [])


@dataclass(frozen=True)
class _Palabra:
    texto: str
    x0: float
    x1: float
    top: float


@dataclass(frozen=True)
class _Renglon:
    top: float
    palabras: tuple[_Palabra, ...]

    @property
    def texto(self) -> str:
        return " ".join(p.texto for p in self.palabras)

    def columnas(self) -> list[list[_Palabra]]:
        grupos: list[list[_Palabra]] = [[self.palabras[0]]]
        for anterior, palabra in zip(self.palabras, self.palabras[1:]):
            if palabra.x0 - anterior.x1 > SEPARACION_COLUMNAS:
                grupos.append([palabra])
            else:
                grupos[-1].append(palabra)
        return grupos


def _renglones(palabras: list[dict]) -> list[_Renglon]:
    ordenadas = sorted(
        (
            _Palabra(
                p["text"], float(p["x0"]), float(p["x1"]), float(p["top"])
            )
            for p in palabras
            if p["text"].strip()
        ),
        key=lambda p: (p.top, p.x0),
    )
    renglones: list[list[_Palabra]] = []
    for palabra in ordenadas:
        if (
            renglones
            and palabra.top - renglones[-1][0].top <= TOLERANCIA_RENGLON
        ):
            renglones[-1].append(palabra)
        else:
            renglones.append([palabra])
    return [
        _Renglon(r[0].top, tuple(sorted(r, key=lambda p: p.x0)))
        for r in renglones
    ]


def _es_encabezado(renglon: _Renglon) -> bool:
    return tuple(p.texto for p in renglon.palabras) == ENCABEZADO


def _texto(palabras: list[_Palabra]) -> str:
    return " ".join(p.texto for p in palabras).strip()


@dataclass(frozen=True)
class _Columnas:
    """Las referencias horizontales del encabezado de la pagina 1."""

    inicio_nombre: float
    fin_categoria: float

    @classmethod
    def de(cls, encabezado: _Renglon) -> "_Columnas":
        por_texto = {p.texto: p for p in encabezado.palabras}
        return cls(por_texto["Nombre"].x0, por_texto["Categoria"].x1)


def _fila(
    renglon: _Renglon, columnas: _Columnas, *, numero: int, pagina: int
) -> FilaRecuento | str:
    """La fila del renglon, o el motivo por el que no se puede leer."""
    grupos = renglon.columnas()
    if len(grupos) != 4:
        return (
            f"tiene {len(grupos)} columnas y se esperaban 4 (SKU, nombre, "
            "categoría y cantidad)"
        )
    sku, nombre, categoria, cantidad = grupos
    if sku[-1].x1 >= columnas.inicio_nombre:
        return "el SKU no está en su columna"
    if cantidad[0].x0 <= columnas.fin_categoria:
        return "la cantidad no está en su columna"
    if len(cantidad) != 1 or not _CANTIDAD.fullmatch(cantidad[0].texto):
        return (
            f"la cantidad «{_texto(cantidad)}» no es un entero mayor o igual "
            "a cero"
        )
    texto_sku = _texto(sku)
    if not texto_sku or len(texto_sku) > 120:
        return "el SKU está vacío o es demasiado largo"
    return FilaRecuento(
        numero=numero,
        pagina=pagina,
        sku=texto_sku,
        nombre=_texto(nombre),
        categoria=_texto(categoria),
        cantidad=int(cantidad[0].texto),
    )


def _parece_fila(renglon: _Renglon) -> bool:
    grupos = renglon.columnas()
    return len(grupos) == 4 and bool(_CANTIDAD.fullmatch(grupos[-1][-1].texto))


def _contenido_acotado(flujo, disponible: int) -> int:
    """Bytes descomprimidos de un flujo, sin pasar de ``disponible + 1``.
    Solo se admite sin filtro o FlateDecode (el del reporte): otro filtro
    se rechaza (falla cerrado)."""
    if flujo.rawdata is None:
        # QA etapa 3, F3: pdfminer ya lo decodifico al abrir el archivo
        # (flujos de objetos y de referencias), acotado antes por
        # ``_controlar_estructura``: se mide lo decodificado.
        return len(flujo.data or b"")
    filtros = [getattr(f, "name", f) for f, _ in flujo.get_filters()]
    datos = flujo.rawdata
    if not filtros:
        return len(datos or b"")
    if filtros not in (["FlateDecode"], ["Fl"]):
        raise RecuentoIlegibleError(
            CodigoLectura.PDF_ILEGIBLE,
            "El PDF usa una compresión que el recuento no admite.",
        )
    try:
        return len(zlib.decompressobj().decompress(datos, disponible + 1))
    except zlib.error as error:
        raise RecuentoIlegibleError(
            CodigoLectura.PDF_ILEGIBLE, "El PDF tiene un flujo dañado."
        ) from error


def _controlar_contenido(pagina, numero: int) -> None:
    """QA M-2: el contenido descomprimido de la pagina (sus flujos y los
    formularios que usa) no supera ``MAX_CONTENIDO_POR_PAGINA``, medido
    antes de interpretarla y con una descompresion acotada."""
    from pdfminer.pdftypes import PDFStream, resolve1

    objeto = pagina.page_obj
    flujos = [resolve1(c) for c in (objeto.contents or [])]
    recursos = resolve1(objeto.resources) or {}
    for x in (resolve1(recursos.get("XObject")) or {}).values():
        flujo = resolve1(x)
        if (
            isinstance(flujo, PDFStream)
            and getattr(flujo.get("Subtype"), "name", None) == "Form"
        ):
            flujos.append(flujo)
    usado = 0
    for flujo in flujos:
        if not isinstance(flujo, PDFStream):
            continue
        usado += _contenido_acotado(flujo, MAX_CONTENIDO_POR_PAGINA - usado)
        if usado > MAX_CONTENIDO_POR_PAGINA:
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_ILEGIBLE,
                f"La página {numero} tiene demasiado contenido para un "
                "recuento.",
            )


def _controlar_flujos(documento) -> None:
    """Todos los flujos del documento que no son imagenes, medidos antes de
    interpretar nada: fuentes, CMaps, contenido y formularios. Las imagenes
    no se descomprimen al extraer texto."""
    from pdfminer.pdftypes import PDFStream

    doc = documento.doc
    vistos: set[int] = set()
    total = 0
    for xref in doc.xrefs:
        for objid in xref.get_objids():
            if objid in vistos:
                continue
            vistos.add(objid)
            if len(vistos) > MAX_OBJETOS:
                raise RecuentoIlegibleError(
                    CodigoLectura.PDF_ILEGIBLE,
                    "El PDF tiene demasiados objetos para un recuento.",
                )
            try:
                objeto = doc.getobj(objid)
            except Exception:  # objeto libre o referencia rota
                continue
            if not isinstance(objeto, PDFStream):
                continue
            if getattr(objeto.get("Subtype"), "name", None) == "Image":
                continue
            medido = _contenido_acotado(objeto, MAX_FLUJO)
            if medido > MAX_FLUJO:
                raise RecuentoIlegibleError(
                    CodigoLectura.PDF_ILEGIBLE,
                    "El PDF tiene un recurso demasiado grande para un "
                    "recuento.",
                )
            total += medido
            if total > MAX_FLUJOS_TOTAL:
                raise RecuentoIlegibleError(
                    CodigoLectura.PDF_ILEGIBLE,
                    "El PDF tiene demasiado contenido para un recuento.",
                )


_INICIO_FLUJO = re.compile(rb"stream(?:\r\n|\n|\r)")
_LARGO_DIRECTO = re.compile(rb"/Length\s+([0-9]+)(?!\s+[0-9]+\s+R)")
_ESTRUCTURA = re.compile(rb"/Type\s*/(?:ObjStm|XRef)\b")


def _controlar_estructura(contenido: bytes) -> None:
    """QA etapa 3, F4: los flujos de objetos (``/ObjStm``) y de referencias
    (``/XRef``) los descomprime pdfminer al ABRIR el archivo, antes de
    cualquier otro control. Se buscan en los bytes crudos y se miden con
    una descompresion acotada; tienen que declarar su ``/Length`` directo
    (sin eso no se sabe donde terminan y se rechaza: falla cerrado)."""
    total = 0
    posicion = 0
    while True:
        hallado = _INICIO_FLUJO.search(contenido, posicion)
        if hallado is None:
            return
        posicion = hallado.end()
        antes = hallado.start()
        if contenido[max(0, antes - 3) : antes] == b"end":
            continue
        diccionario = contenido[max(0, antes - 2048) : antes]
        apertura = diccionario.rfind(b"obj")
        if apertura >= 0:
            diccionario = diccionario[apertura:]
        if not _ESTRUCTURA.search(diccionario):
            continue  # el resto se controla despues, sin decodificar al abrir
        largo = _LARGO_DIRECTO.search(diccionario)
        if largo is None:
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_ILEGIBLE,
                "El PDF tiene una estructura comprimida sin largo declarado.",
            )
        datos = contenido[posicion : posicion + int(largo.group(1))]
        if b"/FlateDecode" in diccionario or b"/Fl " in diccionario:
            try:
                medido = len(
                    zlib.decompressobj().decompress(datos, MAX_FLUJO + 1)
                )
            except zlib.error as error:
                raise RecuentoIlegibleError(
                    CodigoLectura.PDF_ILEGIBLE, "El PDF tiene un flujo dañado."
                ) from error
        elif b"/Filter" in diccionario:
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_ILEGIBLE,
                "El PDF usa una compresión que el recuento no admite.",
            )
        else:
            medido = len(datos)
        total += medido
        if medido > MAX_FLUJO or total > MAX_FLUJOS_TOTAL:
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_ILEGIBLE,
                "El PDF tiene una estructura demasiado grande para un "
                "recuento.",
            )
        posicion += len(datos)


def _controles_previos(contenido: bytes) -> None:
    if not contenido:
        raise RecuentoIlegibleError(
            CodigoLectura.PDF_ILEGIBLE, "El archivo está vacío."
        )
    if len(contenido) > MAX_BYTES:
        raise RecuentoIlegibleError(
            CodigoLectura.PDF_ILEGIBLE,
            f"El archivo supera los {MAX_BYTES // (1024 * 1024)} MB.",
        )
    if not contenido.startswith(b"%PDF-"):
        raise RecuentoIlegibleError(
            CodigoLectura.PDF_ILEGIBLE, "El archivo no es un PDF."
        )


def leer_recuento_pdf(
    contenido: bytes,
    *,
    max_segundos: float = MAX_SEGUNDOS,
    reloj: Callable[[], float] = time.monotonic,
) -> RecuentoLeido:
    """Lee y valida el PDF del recuento; ``RecuentoIlegibleError`` si no es
    un reporte «Lista de Precios» completo y legible."""
    _controles_previos(contenido)

    import pdfplumber  # dependencia propia de la conciliacion

    _controlar_estructura(contenido)
    limite = reloj() + max_segundos
    try:
        documento = pdfplumber.open(io.BytesIO(contenido))
    except Exception as error:  # pdfminer: dañado, cifrado con clave, etc.
        raise RecuentoIlegibleError(
            CodigoLectura.PDF_ILEGIBLE,
            "No se pudo abrir el PDF: está dañado o protegido.",
        ) from error
    with documento:
        if getattr(documento.doc, "encryption", None):
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_ILEGIBLE, "El PDF está cifrado."
            )
        total = len(documento.pages)
        if total == 0:
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_ILEGIBLE, "El PDF no tiene páginas."
            )
        if total > MAX_PAGINAS:
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_ILEGIBLE,
                f"El PDF tiene {total} páginas; el máximo es {MAX_PAGINAS}.",
            )
        try:
            _controlar_flujos(documento)
            return _leer_paginas(documento, total, contenido, limite, reloj)
        except RecuentoIlegibleError:
            raise
        except Exception as error:  # cualquier falla del parser es ilegible
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_ILEGIBLE,
                "No se pudo leer el contenido del PDF.",
            ) from error


def _leer_paginas(documento, total, contenido, limite, reloj) -> RecuentoLeido:
    columnas: _Columnas | None = None
    filas: list[FilaRecuento] = []
    errores: list[str] = []
    generados: set[str] = set()
    for numero_pagina, pagina in enumerate(documento.pages, start=1):
        if reloj() > limite:
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_ILEGIBLE,
                "La lectura del PDF superó el tiempo máximo.",
            )
        _controlar_contenido(pagina, numero_pagina)
        palabras = pagina.extract_words(
            x_tolerance=TOLERANCIA_PALABRA, keep_blank_chars=False
        )
        if len(palabras) > MAX_PALABRAS_POR_PAGINA:
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_ILEGIBLE,
                (
                    f"La página {numero_pagina} tiene demasiado texto para "
                    "un recuento."
                ),
            )
        renglones = _renglones(palabras)
        texto_pagina = "\n".join(r.texto for r in renglones)
        generados.update(
            re.sub(r"\s+", " ", g) for g in _GENERADO.findall(texto_pagina)
        )

        # Pie: exactamente uno, con el numero de esta pagina y el total real.
        pies = [
            (i, m)
            for i, r in enumerate(renglones)
            for m in [_PIE.search(r.texto)]
            if m
        ]
        if len(pies) != 1:
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_INCOMPLETO,
                (
                    f"La página {numero_pagina} no tiene un único pie «Pagina "
                    "N de M»."
                ),
            )
        indice_pie, pie = pies[0]
        declarada, declaradas = int(pie.group(1)), int(pie.group(2))
        if declarada != numero_pagina or declaradas != total:
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_INCOMPLETO,
                f"La página {numero_pagina} de {total} del archivo dice "
                f"«Pagina {declarada} de {declaradas}»: faltan páginas o "
                "están desordenadas.",
            )
        if not _NOMBRE_REPORTE.search(texto_pagina):
            raise RecuentoIlegibleError(
                CodigoLectura.FORMATO_NO_RECONOCIDO,
                f"La página {numero_pagina} no es del reporte "
                f"«{NOMBRE_REPORTE}».",
            )

        encabezados = [i for i, r in enumerate(renglones) if _es_encabezado(r)]
        if numero_pagina == 1:
            if len(encabezados) != 1:
                raise RecuentoIlegibleError(
                    CodigoLectura.FORMATO_NO_RECONOCIDO,
                    "La página 1 no tiene el encabezado de columnas "
                    "«SKU / Nombre / Categoria / Cant».",
                )
            columnas = _Columnas.de(renglones[encabezados[0]])
        elif len(encabezados) > 1:
            raise RecuentoIlegibleError(
                CodigoLectura.FORMATO_NO_RECONOCIDO,
                f"La página {numero_pagina} repite el encabezado de columnas.",
            )
        assert columnas is not None
        desde = encabezados[0] + 1 if encabezados else 0
        # QA m-1: falla cerrado fuera de la banda de datos. Debajo del pie no
        # puede haber nada, y arriba del encabezado no puede haber renglones
        # con forma de fila (un producto ahi contaria cero por ausencia).
        fuera = [r for r in renglones[:desde] if _parece_fila(r)] + list(
            renglones[indice_pie + 1 :]
        )
        for renglon in fuera:
            if len(errores) < MAX_ERRORES_INFORMADOS:
                errores.append(
                    f"Página {numero_pagina}, renglón "
                    f"«{renglon.texto[:80]}»: está fuera de la zona de "
                    "datos del reporte."
                )
        for indice in range(desde, indice_pie):
            renglon = renglones[indice]
            if renglon.top >= renglones[indice_pie].top:
                break
            leida = _fila(
                renglon, columnas, numero=len(filas) + 1, pagina=numero_pagina
            )
            if isinstance(leida, FilaRecuento):
                filas.append(leida)
            elif len(errores) < MAX_ERRORES_INFORMADOS:
                errores.append(
                    (
                        f"Página {numero_pagina}, renglón "
                        f"«{renglon.texto[:80]}»: {leida}."
                    )
                )
            else:
                break

    if errores:
        raise RecuentoIlegibleError(
            CodigoLectura.FILA_ILEGIBLE,
            (
                "Hay renglones que no se pueden leer: el archivo se rechaza "
                "entero."
            ),
            errores,
        )
    if not filas:
        raise RecuentoIlegibleError(
            CodigoLectura.FORMATO_NO_RECONOCIDO,
            "El PDF no tiene filas de recuento.",
        )
    if len(generados) > 1:
        raise RecuentoIlegibleError(
            CodigoLectura.FORMATO_NO_RECONOCIDO,
            (
                "Las páginas tienen fechas de generación distintas: el "
                "archivo mezcla reportes."
            ),
        )
    generado_en = (
        datetime.strptime(generados.pop(), "%d/%m/%Y %H:%M:%S")
        if generados
        else None
    )
    return RecuentoLeido(
        fuente=FUENTE_PDF_RECUENTO,
        formato=FORMATO_LISTA_DE_PRECIOS,
        huella=huella_de(contenido),
        bytes=len(contenido),
        paginas=total,
        generado_en=generado_en,
        filas=tuple(filas),
    )


# --- Lectura en un proceso aparte --------------------------------------------


def _limitar_proceso(max_memoria: int, max_segundos: float) -> None:
    """Topes del sistema operativo para el proceso lector (solo POSIX)."""
    try:
        import resource
    except ImportError:  # Windows: solo el tiempo, desde el proceso padre
        return
    topes = (
        (getattr(resource, "RLIMIT_DATA", None), max_memoria),
        (getattr(resource, "RLIMIT_CPU", None), int(max_segundos) + 5),
    )
    for limite, valor in topes:
        if limite is None:
            continue
        try:
            resource.setrlimit(limite, (valor, valor))
        except (ValueError, OSError):
            pass


def _lector_aislado(conexion, contenido, max_segundos, max_memoria) -> None:
    """Corre en el proceso aparte; devuelve solo valores simples."""
    _limitar_proceso(max_memoria, max_segundos)
    try:
        r = leer_recuento_pdf(contenido, max_segundos=max_segundos)
        resultado = (
            "ok",
            (
                r.fuente,
                r.formato,
                r.huella,
                r.bytes,
                r.paginas,
                r.generado_en.isoformat() if r.generado_en else None,
                [
                    (f.numero, f.pagina, f.sku, f.nombre, f.categoria,
                     f.cantidad)
                    for f in r.filas
                ],
            ),
        )
    except RecuentoIlegibleError as error:
        resultado = ("error", (error.codigo.value, str(error), error.detalles))
    except MemoryError:
        resultado = (
            "error",
            (
                CodigoLectura.PDF_ILEGIBLE.value,
                "El PDF necesita demasiada memoria para leerse.",
                [],
            ),
        )
    except BaseException:  # noqa: BLE001 - el padre solo recibe el rechazo
        resultado = (
            "error",
            (
                CodigoLectura.PDF_ILEGIBLE.value,
                "No se pudo leer el contenido del PDF.",
                [],
            ),
        )
    # B2 (E5-A): el pico de memoria del propio lector, medido al terminar.
    # Solo lectura del sistema operativo: no cambia limites ni resultado.
    try:
        medicion = {"lector_pico_kb": pico_del_proceso_kb()}
    except BaseException:  # noqa: BLE001 - medir nunca cambia el resultado
        medicion = {}
    try:
        conexion.send((*resultado, medicion))
    finally:
        conexion.close()


def leer_recuento_pdf_aislado(
    contenido: bytes,
    *,
    max_segundos: float = MAX_SEGUNDOS,
    max_memoria: int = MAX_MEMORIA_LECTURA,
    margen_arranque: float = MARGEN_ARRANQUE_SEGUNDOS,
    medicion: dict | None = None,
    _objetivo=None,
) -> RecuentoLeido:
    """``leer_recuento_pdf`` en un proceso aparte (``spawn``): si no
    responde en ``max_segundos`` mas el arranque, se termina y el archivo se
    rechaza; si se queda sin memoria (tope del sistema operativo en Linux)
    o se cae, tambien. El servidor no comparte memoria con el lector.

    ``medicion``, si se pasa, recibe lo que se pudo medir del proceso
    lector (su pico de memoria y su codigo de salida), aunque la lectura
    falle. No cambia los limites ni el resultado."""
    _controles_previos(contenido)
    if not _LECTORES.acquire(timeout=ESPERA_LECTOR_SEGUNDOS):
        raise RecuentoIlegibleError(
            CodigoLectura.LECTOR_OCUPADO,
            "Hay otro PDF de recuento leyéndose: probá de nuevo en unos "
            "segundos.",
        )
    try:
        return _leer_en_proceso(
            contenido,
            max_segundos,
            max_memoria,
            margen_arranque,
            _objetivo,
            {} if medicion is None else medicion,
        )
    finally:
        _LECTORES.release()


def _leer_en_proceso(
    contenido, max_segundos, max_memoria, margen_arranque, _objetivo, medicion
) -> RecuentoLeido:
    contexto = multiprocessing.get_context("spawn")
    receptor, emisor = contexto.Pipe(duplex=False)
    proceso = contexto.Process(
        target=_objetivo or _lector_aislado,
        args=(emisor, contenido, max_segundos, max_memoria),
        daemon=True,
    )
    proceso.start()
    emisor.close()
    limite = time.monotonic() + max_segundos + margen_arranque
    try:
        # Se espera de a poco: si el proceso muere sin responder (memoria,
        # una falla al arrancar) se rechaza enseguida, sin esperar el tope.
        while not receptor.poll(0.05):
            if not proceso.is_alive() and not receptor.poll(0.05):
                raise RecuentoIlegibleError(
                    CodigoLectura.PDF_ILEGIBLE,
                    "La lectura del PDF se interrumpió (memoria o error).",
                )
            if time.monotonic() > limite:
                raise RecuentoIlegibleError(
                    CodigoLectura.PDF_ILEGIBLE,
                    "La lectura del PDF superó el tiempo máximo.",
                )
        try:
            mensaje = receptor.recv()
            estado, datos = mensaje[0], mensaje[1]
            if len(mensaje) > 2 and isinstance(mensaje[2], dict):
                medicion.update(mensaje[2])
        except (EOFError, OSError) as error:
            raise RecuentoIlegibleError(
                CodigoLectura.PDF_ILEGIBLE,
                "La lectura del PDF se interrumpió (memoria o error).",
            ) from error
    finally:
        receptor.close()
        proceso.join(timeout=2)
        if proceso.is_alive():
            proceso.kill()
            proceso.join(timeout=5)
        # Negativo: terminado por una senal (por ejemplo, SIGKILL al agotar
        # el tiempo o la memoria).
        medicion["lector_salida"] = proceso.exitcode
    if estado != "ok":
        codigo, mensaje, detalles = datos
        raise RecuentoIlegibleError(CodigoLectura(codigo), mensaje, detalles)
    fuente, formato, huella, tamano, paginas, generado, filas = datos
    if huella != huella_de(contenido):
        raise RecuentoIlegibleError(
            CodigoLectura.PDF_ILEGIBLE, "El lector devolvió otro archivo."
        )
    return RecuentoLeido(
        fuente=fuente,
        formato=formato,
        huella=huella,
        bytes=tamano,
        paginas=paginas,
        generado_en=datetime.fromisoformat(generado) if generado else None,
        filas=tuple(FilaRecuento(*fila) for fila in filas),
    )


__all__ = [
    "ENCABEZADO",
    "FORMATO_LISTA_DE_PRECIOS",
    "MAX_BYTES",
    "MAX_PAGINAS",
    "NOMBRE_REPORTE",
    "CodigoLectura",
    "RecuentoIlegibleError",
    "leer_recuento_pdf",
    "leer_recuento_pdf_aislado",
]
