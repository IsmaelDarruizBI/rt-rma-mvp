"""Normalizacion de la matriz de precios Apple para el importador existente.

Prepara la carga de precios por modelo (DEC-AJ-12) con la importacion
masiva ya implementada (DEC-AJ-13), sin cambiar backend, frontend ni base.
No escribe en ninguna base ni llama a la API: lee archivos locales y
escribe archivos locales, fuera del repositorio. Procedimiento completo en
``README.md``.

Dos pasos:

- ``proponer``: lee la matriz del negocio y la instantanea del catalogo y
  escribe las plantillas de correspondencias (filas de la matriz -> MOD,
  columnas -> TR). Solo completa una coincidencia exacta y unica, como
  PROPUESTA_EXACTA; todo lo demas queda PENDIENTE. Nada se usa hasta que
  una persona lo marca CONFIRMADA.
- ``normalizar``: con las correspondencias revisadas, arma la tabla
  normalizada (una fila por celda y modelo), separa lo importable de lo
  que requiere una decision del negocio, escribe la matriz en el formato
  del importador (codigos MOD por TR) y la verifica con la misma vista
  previa del importador, contra la instantanea.

Reglas: no inventa valores ni correspondencias; CONSULTAR, NO HAY,
NO TIENEN, falta, 0 y cualquier texto no reconocido nunca son un precio;
los importes se leen con las reglas del importador o, si se elige de forma
explicita, con coma para los miles (``--formato-importes miles-coma``),
siempre conservando el valor original; una celda vacia no cambia nada;
un precio sin compatibilidad activa no se importa (la importacion no crea
compatibilidades); un modelo agrupado se importa solo
si cada uno de sus MOD se confirmo por separado.
"""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

RAIZ_REPO = Path(__file__).resolve().parents[2]
BACKEND = RAIZ_REPO / "app" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.domain.models import (  # noqa: E402
    AlcanceMarca,
    FormatoImportacion,
    ModeloEquipo,
    TipoReparacion,
)
from app.domain.models.catalogos import TIPO_REPARACION_OTROS  # noqa: E402
from app.integraciones.planillas import (  # noqa: E402
    escribir_csv,
    escribir_xlsx,
    leer_planilla,
)
from app.services.importacion_precios import (  # noqa: E402
    MAX_COLUMNAS,
    MAX_FILAS,
    ImporteInvalidoError,
    es_tipo_importable,
    letra_de_columna,
    parsear_importe,
    previsualizar,
)

Valor = str | Decimal | None

# Estados de una correspondencia (fila -> MOD o columna -> TR).
CONFIRMADA = "CONFIRMADA"
PROPUESTA_EXACTA = "PROPUESTA_EXACTA"
PENDIENTE = "PENDIENTE"
IGNORAR = "IGNORAR"
ESTADOS_CORRESPONDENCIA = (CONFIRMADA, PROPUESTA_EXACTA, PENDIENTE, IGNORAR)

# Estado comercial original de la celda.
PRECIO = "PRECIO"
CERO = "CERO"
CONSULTAR = "CONSULTAR"
NO_HAY = "NO_HAY"
FALTA = "FALTA"
NO_TIENEN = "NO_TIENEN"
VACIO = "VACIO"
NO_RECONOCIDO = "NO_RECONOCIDO"
_PALABRAS = {
    "consultar": CONSULTAR,
    "no hay": NO_HAY,
    "falta": FALTA,
    "no tienen": NO_TIENEN,
    "no tiene": NO_TIENEN,
}

# Formato de los importes escritos como texto en la matriz.
# - importador: las reglas de ``parsear_importe`` (80.000,50 u 80000.50;
#   «80,000» es ambiguo y se rechaza).
# - miles-coma: el formato de la hoja de Google del negocio, elegido de forma
#   explicita: coma para los miles y punto para los decimales ($67,800 o
#   $38,400.00). Solo acepta ese patron exacto; cualquier otro texto queda
#   NO_RECONOCIDO. No infiere decimales ocultos: lee el importe visible.
FORMATO_IMPORTADOR = "importador"
FORMATO_MILES_COMA = "miles-coma"
FORMATOS_IMPORTE = (FORMATO_IMPORTADOR, FORMATO_MILES_COMA)
_IMPORTE_MILES_COMA = re.compile(r"\$?(\d{1,3}(?:,\d{3})+|\d+)(\.\d{1,2})?")

# Estado de validacion de cada registro.
IMPORTABLE = "IMPORTABLE"
SIN_CAMBIO = "SIN_CAMBIO"
REQUIERE_DECISION = "REQUIERE_DECISION"
SIN_EFECTO = "SIN_EFECTO"

ARCHIVO_MODELOS = "correspondencia_modelos.csv"
ARCHIVO_COLUMNAS = "correspondencia_columnas.csv"
CAMPOS_MODELOS = [
    "etiqueta_matriz",
    "fila",
    "modelo_codigo",
    "modelo_catalogo",
    "estado",
    "nota",
]
CAMPOS_COLUMNAS = [
    "columna",
    "encabezado_matriz",
    "tipo_codigo",
    "tipo_catalogo",
    "estado",
    "nota",
]
CAMPOS_REGISTRO = [
    "celda",
    "fila",
    "columna",
    "etiqueta_modelo",
    "modelo_codigo",
    "modelo_nombre",
    "encabezado_columna",
    "tipo_codigo",
    "tipo_reparacion",
    "variante",
    "valor_original",
    "precio",
    "estado_comercial",
    "compatibilidad_activa",
    "precio_actual_uat",
    "estado_validacion",
    "motivo",
]

MOTIVO_ESTADO = {
    CONSULTAR: (
        "CONSULTAR: falta decidir como se representa (D2); no se importa "
        "ni se convierte en 0"
    ),
    NO_HAY: (
        "NO HAY: falta decidir si es falta de repuesto o reparacion no "
        "ofrecida para el modelo (D3); no se importa"
    ),
    FALTA: "falta: la matriz no informa el precio (D2); no se importa",
    CERO: "precio 0: confirmar si es un precio real o falta (D4)",
}
MOTIVO_NO_TIENEN = (
    "NO TIENEN: el modelo no tiene esa pieza; no se carga precio"
)
MOTIVO_NO_TIENEN_COMPATIBLE = (
    "NO TIENEN con compatibilidad activa: revisar la compatibilidad "
    "(la normalizacion no la modifica); no se carga precio"
)


class EntradaInvalidaError(Exception):
    """Un archivo de entrada no tiene la forma esperada."""


# --- Textos ------------------------------------------------------------------


def normalizado(texto: str) -> str:
    """Sin acentos, sin mayusculas y con los signos como espacios."""
    sin_acentos = unicodedata.normalize("NFKD", texto)
    sin_acentos = "".join(
        c for c in sin_acentos if not unicodedata.combining(c)
    )
    return " ".join(re.sub(r"[^0-9a-z]+", " ", sin_acentos.casefold()).split())


def texto_original(valor: Valor) -> str:
    """El valor de la celda como texto, sin agregar ni quitar datos."""
    if valor is None:
        return ""
    if isinstance(valor, Decimal):
        if valor == valor.to_integral_value():
            return str(valor.quantize(Decimal(1)))
        return format(valor.normalize(), "f")
    return valor.strip()


def pesos(valor: Decimal | None) -> str:
    """«85000,00»: coma decimal, como el CSV del importador."""
    return "" if valor is None else f"{valor:.2f}".replace(".", ",")


def sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


# --- Estado comercial de una celda -------------------------------------------


@dataclass(frozen=True)
class Clasificacion:
    estado: str
    precio: Decimal | None = None
    detalle: str = ""


def _importe_miles_coma(texto: str) -> Decimal:
    """«$67,800» -> 67800 y «$38,400.00» -> 38400.00, solo con ese patron."""
    coincidencia = _IMPORTE_MILES_COMA.fullmatch(re.sub(r"\s+", "", texto))
    if coincidencia is None:
        raise ImporteInvalidoError(
            f"«{texto}» no es un importe con el formato miles-coma "
            "($1,234 o $1,234.56)"
        )
    entero, decimales = coincidencia.groups()
    return Decimal(entero.replace(",", "") + (decimales or ""))


def clasificar(
    valor: Valor, formato: str = FORMATO_IMPORTADOR
) -> Clasificacion:
    """El estado comercial original de la celda.

    Un importe valido es PRECIO o CERO: con las reglas del importador
    (``parsear_importe``) o, con ``formato="miles-coma"``, con coma para los
    miles y punto para los decimales. CONSULTAR, NO HAY, NO TIENEN y falta
    se reconocen solo escritos asi (sin distinguir mayusculas, acentos ni
    signos al borde); cualquier otro texto es NO_RECONOCIDO. Nunca se
    convierte un texto en 0.
    """
    if formato not in FORMATOS_IMPORTE:
        raise ValueError(f"formato de importes desconocido: {formato}")
    texto = texto_original(valor)
    if not texto:
        return Clasificacion(VACIO)
    palabra = _PALABRAS.get(normalizado(texto))
    if palabra is not None:
        return Clasificacion(palabra)
    try:
        if formato == FORMATO_MILES_COMA and not isinstance(valor, Decimal):
            precio = parsear_importe(_importe_miles_coma(texto))
        else:
            precio = parsear_importe(valor)
    except ImporteInvalidoError as error:
        return Clasificacion(NO_RECONOCIDO, detalle=str(error))
    return Clasificacion(CERO if precio == 0 else PRECIO, precio)


# --- Matriz del negocio ------------------------------------------------------


@dataclass
class Matriz:
    """Las celdas (filas y columnas desde 0) y las celdas combinadas."""

    celdas: list[list[Valor]]
    combinadas: dict[tuple[int, int], str] = field(default_factory=dict)
    hoja: str | None = None
    hojas: list[str] = field(default_factory=list)

    def valor(self, fila: int, columna: int) -> Valor:
        if fila >= len(self.celdas):
            return None
        renglon = self.celdas[fila]
        return renglon[columna] if columna < len(renglon) else None


def _valor_xlsx(valor: object) -> Valor:
    if valor is None:
        return None
    if isinstance(valor, bool):
        return str(valor)
    if isinstance(valor, (int, float)):
        return Decimal(str(valor))
    if isinstance(valor, datetime):
        return valor.isoformat()
    texto = str(valor)
    return texto if texto.strip() else None


def leer_matriz(ruta: Path, hoja: str | None = None) -> Matriz:
    """La matriz de un .xlsx (la hoja pedida o la primera) o de un CSV.

    En el .xlsx, el valor de una celda combinada se repite en todas las
    celdas del rango, que quedan marcadas para revision.
    """
    if ruta.suffix.lower() in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook

        libro = load_workbook(ruta, data_only=True)
        nombres = list(libro.sheetnames)
        if hoja is not None and hoja not in nombres:
            raise EntradaInvalidaError(
                f"La hoja «{hoja}» no existe. Hojas: {', '.join(nombres)}."
            )
        planilla = libro[hoja] if hoja else libro.worksheets[0]
        celdas = [
            [_valor_xlsx(v) for v in fila]
            for fila in planilla.iter_rows(values_only=True)
        ]
        combinadas: dict[tuple[int, int], str] = {}
        for rango in planilla.merged_cells.ranges:
            origen = planilla.cell(rango.min_row, rango.min_col)
            valor = _valor_xlsx(origen.value)
            for f in range(rango.min_row - 1, rango.max_row):
                for c in range(rango.min_col - 1, rango.max_col):
                    while len(celdas) <= f:
                        celdas.append([])
                    while len(celdas[f]) <= c:
                        celdas[f].append(None)
                    celdas[f][c] = valor
                    combinadas[(f, c)] = str(rango.coord)
        return Matriz(celdas, combinadas, planilla.title, nombres)
    if ruta.suffix.lower() in (".csv", ".txt", ".tsv"):
        crudo = ruta.read_bytes()
        try:
            texto = crudo.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = crudo.decode("cp1252")
        try:
            dialecto = csv.Sniffer().sniff(texto[:4096], delimiters=";,\t")
            separador = dialecto.delimiter
        except csv.Error:
            separador = ";"
        filas = csv.reader(io.StringIO(texto), delimiter=separador)
        celdas = [[v if v.strip() else None for v in fila] for fila in filas]
        return Matriz(celdas)
    raise EntradaInvalidaError(
        f"{ruta.name}: se espera un .xlsx o un .csv con la matriz."
    )


@dataclass(frozen=True)
class Forma:
    """Donde esta el encabezado y cual es la columna de los modelos."""

    fila_encabezado: int  # desde 0
    filas_encabezado: int
    columna_modelo: int  # desde 0


def _indice_de_columna(letras: str) -> int:
    numero = 0
    for letra in letras.strip().upper():
        if not "A" <= letra <= "Z":
            raise EntradaInvalidaError(f"«{letras}» no es una columna (A).")
        numero = numero * 26 + ord(letra) - ord("A") + 1
    return numero - 1


def forma_de(
    matriz: Matriz,
    fila_encabezado: int | None,
    filas_encabezado: int,
    columna_modelo: str | None,
) -> Forma:
    con_datos = [
        i
        for i, fila in enumerate(matriz.celdas)
        if any(texto_original(v) for v in fila)
    ]
    if not con_datos:
        raise EntradaInvalidaError("La matriz esta vacia.")
    inicio = fila_encabezado - 1 if fila_encabezado else con_datos[0]
    if columna_modelo:
        clave = _indice_de_columna(columna_modelo)
    else:
        ancho = max(len(f) for f in matriz.celdas)
        clave = next(
            c
            for c in range(ancho)
            if any(
                texto_original(matriz.valor(f, c))
                for f in range(inicio, len(matriz.celdas))
            )
        )
    return Forma(inicio, max(1, filas_encabezado), clave)


@dataclass(frozen=True)
class Columna:
    indice: int
    letra: str
    encabezado: str


@dataclass(frozen=True)
class Fila:
    indice: int
    numero: int  # de planilla, desde 1
    etiqueta: str


def columnas_de_precios(matriz: Matriz, forma: Forma) -> list[Columna]:
    """Las columnas con encabezado o con datos, salvo la de los modelos.

    Con varias filas de encabezado, el encabezado une sus textos con « / »
    (por ejemplo «Cambio de bateria / Express»).
    """
    ancho = max(len(f) for f in matriz.celdas)
    cuerpo = range(
        forma.fila_encabezado + forma.filas_encabezado, len(matriz.celdas)
    )
    columnas = []
    for c in range(ancho):
        if c == forma.columna_modelo:
            continue
        partes: list[str] = []
        for f in range(
            forma.fila_encabezado,
            forma.fila_encabezado + forma.filas_encabezado,
        ):
            texto = texto_original(matriz.valor(f, c))
            if texto and texto not in partes:
                partes.append(texto)
        encabezado = " / ".join(partes)
        con_datos = any(texto_original(matriz.valor(f, c)) for f in cuerpo)
        if encabezado or con_datos:
            columnas.append(Columna(c, letra_de_columna(c + 1), encabezado))
    return columnas


def filas_de_modelos(matriz: Matriz, forma: Forma) -> list[Fila]:
    """Las filas del cuerpo con algun dato."""
    filas = []
    for f in range(
        forma.fila_encabezado + forma.filas_encabezado, len(matriz.celdas)
    ):
        if any(texto_original(v) for v in matriz.celdas[f]):
            etiqueta = texto_original(matriz.valor(f, forma.columna_modelo))
            filas.append(Fila(f, f + 1, etiqueta))
    return filas


# --- Catalogo ----------------------------------------------------------------


@dataclass
class Catalogo:
    """La instantanea del catalogo (``catalogo_uat.sql``)."""

    extraido_en: str | None
    modelos: dict[str, ModeloEquipo]
    tipos: dict[str, TipoReparacion]
    compatibles: dict[str, frozenset[str]]


def leer_catalogo(ruta: Path) -> Catalogo:
    """Lee la salida de ``supabase db query --output-format json`` (o el
    JSON del catalogo directamente)."""
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if isinstance(datos, dict) and "error" in datos and "rows" not in datos:
        mensaje = (datos.get("error") or {}).get("message", "sin detalle")
        raise EntradaInvalidaError(
            f"{ruta.name} es un error de la consulta, no la instantanea: "
            f"{mensaje}"
        )
    if isinstance(datos, dict) and "rows" in datos:
        datos = datos["rows"][0]["catalogo"]
    if isinstance(datos, str):
        datos = json.loads(datos)
    if not isinstance(datos, dict) or "modelos" not in datos:
        raise EntradaInvalidaError(
            f"{ruta.name} no es la instantanea de catalogo_uat.sql."
        )
    modelos = {
        m["codigo"]: ModeloEquipo(
            id=m["codigo"],
            marca=m["marca"],
            modelo=m["modelo"],
            variante=m.get("variante") or None,
            activo=m["activo"],
        )
        for m in datos["modelos"]
    }
    tipos: dict[str, TipoReparacion] = {}
    compatibles: dict[str, frozenset[str]] = {}
    for t in datos["tipos"]:
        alcance = t.get("alcance_marca")
        clasificado = bool(t.get("clase_codigo"))
        tipos[t["codigo"]] = TipoReparacion(
            id=t["codigo"],
            nombre=t["nombre"],
            precio=Decimal(0),
            puntaje=0,
            garantia_dias=0,
            activo=t["activo"],
            precio_por_modelo=t["precio_por_modelo"],
            precios_modelo={
                k: Decimal(v) for k, v in (t.get("precios") or {}).items()
            },
            clase_id=t.get("clase_codigo"),
            variante_id=t.get("variante_codigo"),
            clase_activa=t.get("clase_activa", True),
            clase_nombre=t.get("clase_nombre"),
            variante_nombre=t.get("variante_nombre"),
            alcance_marca=AlcanceMarca(alcance) if alcance else None,
            modelos_compatibles=(
                tuple(t.get("compatibles") or ()) if clasificado else None
            ),
        )
        compatibles[t["codigo"]] = frozenset(t.get("compatibles") or ())
    return Catalogo(datos.get("extraido_en"), modelos, tipos, compatibles)


def es_apple(modelo: ModeloEquipo) -> bool:
    return normalizado(modelo.marca) == "apple"


def nombre_tipo(tipo: TipoReparacion) -> str:
    return tipo.clase_nombre or tipo.nombre


# --- Correspondencias: propuesta ---------------------------------------------

_AGRUPADO = re.compile(r"[/,+&]|\s+y\s+|\s+-\s+", re.IGNORECASE)


def _claves_modelo(modelo: ModeloEquipo) -> set[str]:
    sin_marca = " ".join(p for p in (modelo.modelo, modelo.variante) if p)
    return {normalizado(sin_marca), normalizado(modelo.nombre)}


def proponer_modelos(
    filas: Sequence[Fila], catalogo: Catalogo
) -> list[dict[str, str]]:
    """Una linea por etiqueta: el MOD solo si coincide exactamente con un
    unico modelo Apple; si parece agrupado o no coincide, PENDIENTE."""
    indice: dict[str, list[str]] = defaultdict(list)
    for codigo, modelo in catalogo.modelos.items():
        if es_apple(modelo):
            for clave in _claves_modelo(modelo):
                indice[clave].append(codigo)
    lineas = []
    vistas: set[str] = set()
    for fila in filas:
        if not fila.etiqueta:
            continue
        clave = normalizado(fila.etiqueta)
        if clave in vistas:
            continue
        vistas.add(clave)
        linea = {
            "etiqueta_matriz": fila.etiqueta,
            "fila": str(fila.numero),
            "modelo_codigo": "",
            "modelo_catalogo": "",
            "estado": PENDIENTE,
            "nota": "",
        }
        candidatos = sorted(set(indice.get(clave, [])))
        if _AGRUPADO.search(fila.etiqueta):
            linea["nota"] = (
                "posible modelo agrupado: una linea por MOD, cada una "
                "confirmada por separado"
            )
        elif len(candidatos) == 1:
            modelo = catalogo.modelos[candidatos[0]]
            linea.update(
                modelo_codigo=modelo.id,
                modelo_catalogo=modelo.nombre,
                estado=PROPUESTA_EXACTA,
                nota="coincidencia exacta del nombre: confirmar",
            )
        else:
            linea["nota"] = "sin coincidencia exacta en el catalogo"
        lineas.append(linea)
    return lineas


def proponer_columnas(
    columnas: Sequence[Columna], catalogo: Catalogo
) -> list[dict[str, str]]:
    """Una linea por columna: el TR solo si el encabezado coincide
    exactamente con un unico Tipo importable (por su nombre completo o por
    el nombre de su Tipo de nivel 1, si tiene una sola variante Apple)."""
    importables = [t for t in catalogo.tipos.values() if es_tipo_importable(t)]
    lineas = []
    for columna in columnas:
        linea = {
            "columna": columna.letra,
            "encabezado_matriz": columna.encabezado,
            "tipo_codigo": "",
            "tipo_catalogo": "",
            "estado": PENDIENTE,
            "nota": "",
        }
        clave = normalizado(columna.encabezado)
        exactos = [t for t in importables if normalizado(t.nombre) == clave]
        por_clase = [
            t
            for t in importables
            if t.clase_nombre and normalizado(t.clase_nombre) == clave
        ]
        if not clave:
            linea["nota"] = "columna sin encabezado"
        elif len(exactos) == 1:
            tipo = exactos[0]
            linea.update(
                tipo_codigo=tipo.id,
                tipo_catalogo=tipo.nombre,
                estado=PROPUESTA_EXACTA,
                nota="coincidencia exacta del nombre: confirmar",
            )
        elif len(por_clase) == 1:
            tipo = por_clase[0]
            linea.update(
                tipo_codigo=tipo.id,
                tipo_catalogo=tipo.nombre,
                estado=PROPUESTA_EXACTA,
                nota=(
                    "coincide con el Tipo, que tiene una sola variante "
                    "importable: confirmar"
                ),
            )
        elif len(por_clase) > 1:
            opciones = ", ".join(
                f"{t.id} {t.variante_nombre or ''}".strip()
                for t in sorted(por_clase, key=lambda t: t.id)
            )
            linea["nota"] = f"ambigua: varias variantes ({opciones})"
        else:
            linea["nota"] = "sin coincidencia exacta en el catalogo"
        lineas.append(linea)
    return lineas


def referencia_catalogo(catalogo: Catalogo) -> list[dict[str, str]]:
    """Los modelos Apple y los Tipos importables con sus codigos, para
    completar las correspondencias."""
    lineas = []
    for modelo in sorted(catalogo.modelos.values(), key=lambda m: m.id):
        if es_apple(modelo):
            compat = sum(
                1 for c in catalogo.compatibles.values() if modelo.id in c
            )
            lineas.append(
                {
                    "clase": "MODELO",
                    "codigo": modelo.id,
                    "nombre": modelo.nombre,
                    "activo": "SI" if modelo.activo else "NO",
                    "compatibilidades_activas": str(compat),
                }
            )
    for tipo in sorted(catalogo.tipos.values(), key=lambda t: t.id):
        if es_tipo_importable(tipo):
            lineas.append(
                {
                    "clase": "TIPO",
                    "codigo": tipo.id,
                    "nombre": tipo.nombre,
                    "activo": "SI" if tipo.activo else "NO",
                    "compatibilidades_activas": str(
                        len(catalogo.compatibles.get(tipo.id, ()))
                    ),
                }
            )
    return lineas


# --- Correspondencias: lectura -----------------------------------------------


def leer_csv(ruta: Path) -> list[dict[str, str]]:
    texto = ruta.read_bytes().decode("utf-8-sig")
    try:
        dialecto = csv.Sniffer().sniff(texto[:4096], delimiters=";,")
        separador = dialecto.delimiter
    except csv.Error:
        separador = ";"
    return [
        {k.strip(): (v or "").strip() for k, v in fila.items() if k}
        for fila in csv.DictReader(io.StringIO(texto), delimiter=separador)
    ]


def escribir_tabla(
    ruta: Path, campos: Sequence[str], filas: Iterable[dict[str, str]]
) -> None:
    """CSV con punto y coma y BOM, para abrirlo en Excel en castellano."""
    salida = io.StringIO(newline="")
    escritor = csv.DictWriter(
        salida, fieldnames=list(campos), delimiter=";", lineterminator="\r\n"
    )
    escritor.writeheader()
    for fila in filas:
        escritor.writerow({k: fila.get(k, "") for k in campos})
    ruta.write_bytes(("﻿" + salida.getvalue()).encode("utf-8"))


@dataclass(frozen=True)
class Resolucion:
    """A que codigos corresponde una fila o una columna, o por que no."""

    codigos: tuple[str, ...] = ()
    problema: str | None = None
    ignorar: bool = False


def _estado_valido(estado: str, archivo: str, numero: int) -> str:
    estado = estado.upper()
    if estado not in ESTADOS_CORRESPONDENCIA:
        raise EntradaInvalidaError(
            f"{archivo}, linea {numero}: estado «{estado}» desconocido "
            f"(usar {', '.join(ESTADOS_CORRESPONDENCIA)})."
        )
    return estado


def resolver_modelos(
    lineas: Sequence[dict[str, str]], catalogo: Catalogo
) -> dict[str, Resolucion]:
    """Por etiqueta normalizada: los MOD confirmados o el problema."""
    por_etiqueta: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for numero, linea in enumerate(lineas, start=2):
        etiqueta = linea.get("etiqueta_matriz", "")
        if not etiqueta:
            continue
        estado = _estado_valido(
            linea.get("estado", ""), ARCHIVO_MODELOS, numero
        )
        codigo = linea.get("modelo_codigo", "").upper()
        if estado == CONFIRMADA and codigo not in catalogo.modelos:
            raise EntradaInvalidaError(
                f"{ARCHIVO_MODELOS}, linea {numero}: «{codigo}» no es un "
                "modelo del catalogo."
            )
        por_etiqueta[normalizado(etiqueta)].append((estado, codigo))
    resueltas: dict[str, Resolucion] = {}
    for clave, entradas in por_etiqueta.items():
        estados = {e for e, _ in entradas}
        if estados == {IGNORAR}:
            resueltas[clave] = Resolucion(ignorar=True)
        elif estados == {CONFIRMADA}:
            codigos = tuple(dict.fromkeys(c for _, c in entradas))
            resueltas[clave] = Resolucion(codigos)
        else:
            resueltas[clave] = Resolucion(
                problema="modelo sin correspondencia confirmada"
            )
    return resueltas


def resolver_columnas(
    lineas: Sequence[dict[str, str]],
    columnas: Sequence[Columna],
    catalogo: Catalogo,
) -> dict[str, Resolucion]:
    """Por letra de columna: el TR confirmado o el problema. Si el
    encabezado de la matriz cambio desde la correspondencia, no se usa."""
    por_letra: dict[str, tuple[str, str, str]] = {}
    for numero, linea in enumerate(lineas, start=2):
        letra = linea.get("columna", "").upper()
        if not letra:
            continue
        estado = _estado_valido(
            linea.get("estado", ""), ARCHIVO_COLUMNAS, numero
        )
        codigo = linea.get("tipo_codigo", "").upper()
        if estado == CONFIRMADA and codigo not in catalogo.tipos:
            raise EntradaInvalidaError(
                f"{ARCHIVO_COLUMNAS}, linea {numero}: «{codigo}» no es un "
                "Tipo del catalogo."
            )
        por_letra[letra] = (estado, codigo, linea.get("encabezado_matriz", ""))
    resueltas: dict[str, Resolucion] = {}
    for columna in columnas:
        entrada = por_letra.get(columna.letra)
        if entrada is None:
            resueltas[columna.letra] = Resolucion(
                problema="columna sin linea en la correspondencia"
            )
            continue
        estado, codigo, encabezado = entrada
        if normalizado(encabezado) != normalizado(columna.encabezado):
            resueltas[columna.letra] = Resolucion(
                problema=(
                    f"el encabezado cambio («{encabezado}» en la "
                    f"correspondencia, «{columna.encabezado}» en la matriz)"
                )
            )
        elif estado == IGNORAR:
            resueltas[columna.letra] = Resolucion(ignorar=True)
        elif estado == CONFIRMADA:
            resueltas[columna.letra] = Resolucion((codigo,))
        else:
            resueltas[columna.letra] = Resolucion(
                problema="columna sin correspondencia confirmada"
            )
    # Un TR asignado a varias columnas es ambiguo: ninguna se usa.
    asignadas: dict[str, list[str]] = defaultdict(list)
    for letra, resolucion in resueltas.items():
        for codigo in resolucion.codigos:
            asignadas[codigo].append(letra)
    for codigo, letras in asignadas.items():
        if len(letras) > 1:
            for letra in letras:
                resueltas[letra] = Resolucion(
                    problema=(
                        f"{codigo} esta asignado a varias columnas "
                        f"({', '.join(letras)})"
                    )
                )
    return resueltas


# --- Normalizacion -----------------------------------------------------------


def _problemas_de_combinacion(
    tipo: TipoReparacion | None,
    tipo_codigo: str,
    modelo: ModeloEquipo | None,
    modelo_codigo: str,
    compatible: bool,
) -> list[str]:
    problemas = []
    if tipo is None:
        problemas.append(f"no existe el Tipo {tipo_codigo}")
    elif tipo.id.upper() == TIPO_REPARACION_OTROS:
        problemas.append("«Otros» no tiene precios por modelo")
    elif not es_tipo_importable(tipo):
        problemas.append(
            f"{tipo.id} no admite la importacion (inactivo, precio unico "
            "o Multimarca)"
        )
    elif not tipo.clase_activa:
        problemas.append(f"el Tipo de nivel 1 de {tipo.id} esta inactivo")
    if modelo is None:
        problemas.append(f"no existe el modelo {modelo_codigo}")
    elif not es_apple(modelo):
        problemas.append(f"{modelo.id} no es de marca Apple")
    elif not modelo.activo:
        problemas.append(f"{modelo.id} esta de baja")
    if tipo is not None and modelo is not None and not compatible:
        problemas.append(
            "sin compatibilidad activa: el precio no se usaria y la "
            "importacion no crea compatibilidades (D6)"
        )
    return problemas


def normalizar(
    matriz: Matriz,
    forma: Forma,
    catalogo: Catalogo,
    modelos: dict[str, Resolucion],
    columnas_resueltas: dict[str, Resolucion],
    columnas: Sequence[Columna],
    filas: Sequence[Fila],
    formato_importes: str = FORMATO_IMPORTADOR,
) -> list[dict[str, str]]:
    """Un registro por celda de precio y por modelo de su fila."""
    etiquetas: dict[str, list[int]] = defaultdict(list)
    for fila in filas:
        if fila.etiqueta:
            etiquetas[normalizado(fila.etiqueta)].append(fila.numero)
    # Un MOD que sale de varias filas es ambiguo: ninguna se usa.
    origen_mod: dict[str, set[str]] = defaultdict(set)
    for clave, resolucion in modelos.items():
        for codigo in resolucion.codigos:
            origen_mod[codigo].add(clave)

    registros: list[dict[str, str]] = []
    for fila in filas:
        clave = normalizado(fila.etiqueta) if fila.etiqueta else ""
        resolucion = modelos.get(clave) if clave else None
        if resolucion is not None and resolucion.ignorar:
            continue
        problema_fila: str | None
        if not fila.etiqueta:
            problema_fila = "fila sin nombre de modelo"
        elif len(etiquetas[clave]) > 1:
            numeros = ", ".join(str(n) for n in etiquetas[clave])
            problema_fila = f"modelo repetido en la matriz (filas {numeros})"
        elif resolucion is None:
            problema_fila = "modelo sin linea en la correspondencia"
        else:
            problema_fila = resolucion.problema
            repetidos = [
                c for c in resolucion.codigos if len(origen_mod[c]) > 1
            ]
            if repetidos:
                problema_fila = (
                    f"{', '.join(repetidos)} asignado a varias filas de la "
                    "matriz"
                )
        codigos_mod: tuple[str, ...] = (
            resolucion.codigos
            if resolucion is not None and problema_fila is None
            else ("",)
        )
        agrupado = len(codigos_mod) > 1
        for columna in columnas:
            resuelta = columnas_resueltas[columna.letra]
            if resuelta.ignorar:
                continue
            valor = matriz.valor(fila.indice, columna.indice)
            clasificacion = clasificar(valor, formato_importes)
            no_tienen = clasificacion.estado == NO_TIENEN
            tipo_codigo = resuelta.codigos[0] if resuelta.codigos else ""
            tipo = catalogo.tipos.get(tipo_codigo) if tipo_codigo else None
            for modelo_codigo in codigos_mod:
                modelo = (
                    catalogo.modelos.get(modelo_codigo)
                    if modelo_codigo
                    else None
                )
                compatible = bool(
                    tipo_codigo
                    and modelo_codigo
                    and modelo_codigo
                    in catalogo.compatibles.get(tipo_codigo, ())
                )
                actual = (
                    tipo.precios_modelo.get(modelo_codigo)
                    if tipo is not None and modelo_codigo
                    else None
                )
                notas: list[str] = []
                problemas: list[str] = []
                if clasificacion.estado == VACIO:
                    estado = SIN_EFECTO
                    notas.append(
                        "celda vacia: el importador no la modifica "
                        "(DEC-AJ-13); queda sin precio"
                    )
                else:
                    if problema_fila:
                        problemas.append(problema_fila)
                    if resuelta.problema:
                        problemas.append(resuelta.problema)
                    if clasificacion.estado in MOTIVO_ESTADO:
                        problemas.append(MOTIVO_ESTADO[clasificacion.estado])
                    elif clasificacion.estado == NO_RECONOCIDO:
                        problemas.append(
                            f"valor no reconocido ({clasificacion.detalle})"
                        )
                    coordenada = (fila.indice, columna.indice)
                    if coordenada in matriz.combinadas:
                        problemas.append(
                            "celda combinada "
                            f"({matriz.combinadas[coordenada]}): confirmar "
                            "el precio de cada combinacion"
                        )
                    if tipo_codigo and modelo_codigo:
                        # NO TIENEN sin compatibilidad es lo esperable: el
                        # modelo no tiene la pieza y no se carga precio.
                        problemas.extend(
                            _problemas_de_combinacion(
                                tipo,
                                tipo_codigo,
                                modelo,
                                modelo_codigo,
                                compatible or no_tienen,
                            )
                        )
                    if no_tienen and compatible:
                        problemas.append(MOTIVO_NO_TIENEN_COMPATIBLE)
                    if no_tienen and not problemas:
                        estado = SIN_EFECTO
                        notas.append(MOTIVO_NO_TIENEN)
                    elif no_tienen:
                        estado = REQUIERE_DECISION
                        if not compatible:
                            problemas.append(MOTIVO_NO_TIENEN)
                    elif problemas:
                        estado = REQUIERE_DECISION
                    elif actual is not None and actual == clasificacion.precio:
                        estado = SIN_CAMBIO
                        notas.append("igual al precio vigente")
                    else:
                        estado = IMPORTABLE
                        notas.append(
                            "precio nuevo"
                            if actual is None
                            else f"cambia el precio vigente ({pesos(actual)})"
                        )
                    if agrupado:
                        notas.append(
                            "modelo agrupado, confirmado por separado"
                        )
                registros.append(
                    {
                        "celda": f"{columna.letra}{fila.numero}",
                        "fila": str(fila.numero),
                        "columna": columna.letra,
                        "etiqueta_modelo": fila.etiqueta,
                        "modelo_codigo": modelo_codigo,
                        "modelo_nombre": modelo.nombre if modelo else "",
                        "encabezado_columna": columna.encabezado,
                        "tipo_codigo": tipo_codigo,
                        "tipo_reparacion": nombre_tipo(tipo) if tipo else "",
                        "variante": (tipo.variante_nombre or "")
                        if tipo
                        else "",
                        "valor_original": texto_original(valor),
                        "precio": pesos(clasificacion.precio),
                        "estado_comercial": clasificacion.estado,
                        "compatibilidad_activa": (
                            ("SI" if compatible else "NO")
                            if tipo_codigo and modelo_codigo
                            else ""
                        ),
                        "precio_actual_uat": pesos(actual),
                        "estado_validacion": estado,
                        "motivo": "; ".join(problemas + notas),
                    }
                )
    return registros


CAMPOS_IGNORADAS = [
    "celda",
    "fila",
    "columna",
    "etiqueta_modelo",
    "encabezado_columna",
    "valor_original",
    "motivo",
]


def celdas_ignoradas(
    matriz: Matriz,
    modelos: dict[str, Resolucion],
    columnas_resueltas: dict[str, Resolucion],
    columnas: Sequence[Columna],
    filas: Sequence[Fila],
) -> list[dict[str, str]]:
    """Las celdas con contenido de las filas y columnas marcadas IGNORAR.
    No se importan, pero su contenido queda en el diagnostico."""
    ignoradas: list[dict[str, str]] = []
    for fila in filas:
        clave = normalizado(fila.etiqueta) if fila.etiqueta else ""
        fila_ignorada = clave in modelos and modelos[clave].ignorar
        for columna in columnas:
            columna_ignorada = columnas_resueltas[columna.letra].ignorar
            if not (fila_ignorada or columna_ignorada):
                continue
            valor = texto_original(matriz.valor(fila.indice, columna.indice))
            if not valor:
                continue
            ignoradas.append(
                {
                    "celda": f"{columna.letra}{fila.numero}",
                    "fila": str(fila.numero),
                    "columna": columna.letra,
                    "etiqueta_modelo": fila.etiqueta,
                    "encabezado_columna": columna.encabezado,
                    "valor_original": valor,
                    "motivo": "fila ignorada"
                    if fila_ignorada
                    else "columna ignorada",
                }
            )
    return ignoradas


def matriz_importable(
    registros: Sequence[dict[str, str]], catalogo: Catalogo
) -> list[list[Valor]]:
    """La matriz del importador (D-13.1): MOD en filas, TR en columnas,
    solo con los precios IMPORTABLE y SIN_CAMBIO."""
    usables = [
        r
        for r in registros
        if r["estado_validacion"] in (IMPORTABLE, SIN_CAMBIO)
    ]
    tipos = sorted({r["tipo_codigo"] for r in usables})
    modelos = sorted({r["modelo_codigo"] for r in usables})
    precios = {
        (r["modelo_codigo"], r["tipo_codigo"]): Decimal(
            r["precio"].replace(",", ".")
        )
        for r in usables
    }
    matriz: list[list[Valor]] = [
        ["Modelo", "Nombre del modelo"]
        + [f"{t} · {catalogo.tipos[t].nombre}" for t in tipos]
    ]
    for codigo in modelos:
        matriz.append(
            [codigo, catalogo.modelos[codigo].nombre]
            + [precios.get((codigo, t)) for t in tipos]
        )
    return matriz


def verificar(
    matriz: list[list[Valor]], catalogo: Catalogo
) -> dict[str, object]:
    """La vista previa del importador (``previsualizar``) sobre la matriz
    escrita y vuelta a leer como CSV, contra la instantanea."""
    contenido = escribir_csv(matriz)
    leida = leer_planilla(
        contenido,
        FormatoImportacion.CSV,
        max_filas=MAX_FILAS + 1,
        max_columnas=MAX_COLUMNAS,
    )
    vista = previsualizar(
        leida,
        tipos=catalogo.tipos,
        modelos=catalogo.modelos,
        formato=FormatoImportacion.CSV,
        nombre_archivo="matriz_importable.csv",
    )
    return {
        "aplicable": vista.aplicable,
        "nuevos": vista.resumen.nuevos,
        "actualizados": vista.resumen.actualizados,
        "sin_cambio": vista.resumen.sin_cambio,
        "errores": [
            f"{e.celda or ''} {e.mensaje}".strip() for e in vista.errores
        ],
        "avisos": [
            f"{a.celda or ''} {a.mensaje}".strip() for a in vista.avisos
        ],
        "columnas_ignoradas": [c.encabezado for c in vista.columnas_ignoradas],
    }


# --- Linea de comandos -------------------------------------------------------


def _salida_fuera_del_repo(ruta: Path) -> Path:
    destino = ruta.resolve()
    if destino == RAIZ_REPO or RAIZ_REPO in destino.parents:
        raise EntradaInvalidaError(
            "La salida tiene datos del negocio: va fuera del repositorio "
            f"(por ejemplo en datos-catalogo), no en {destino}."
        )
    destino.mkdir(parents=True, exist_ok=True)
    return destino


def _leer_entradas(args: argparse.Namespace):
    matriz = leer_matriz(Path(args.matriz), args.hoja)
    forma = forma_de(
        matriz,
        args.fila_encabezado,
        args.filas_encabezado,
        args.columna_modelo,
    )
    catalogo = leer_catalogo(Path(args.catalogo))
    return matriz, forma, catalogo


def comando_proponer(args: argparse.Namespace) -> int:
    salida = _salida_fuera_del_repo(Path(args.salida))
    matriz, forma, catalogo = _leer_entradas(args)
    filas = filas_de_modelos(matriz, forma)
    columnas = columnas_de_precios(matriz, forma)
    destinos = (salida / ARCHIVO_MODELOS, salida / ARCHIVO_COLUMNAS)
    existentes = [d.name for d in destinos if d.exists()]
    if existentes and not args.reemplazar:
        raise EntradaInvalidaError(
            f"Ya existen {', '.join(existentes)} en {salida}: no se pisan "
            "correspondencias revisadas (usar --reemplazar a proposito)."
        )
    modelos = proponer_modelos(filas, catalogo)
    cols = proponer_columnas(columnas, catalogo)
    escribir_tabla(destinos[0], CAMPOS_MODELOS, modelos)
    escribir_tabla(destinos[1], CAMPOS_COLUMNAS, cols)
    escribir_tabla(
        salida / "catalogo_referencia.csv",
        ["clase", "codigo", "nombre", "activo", "compatibilidades_activas"],
        referencia_catalogo(catalogo),
    )
    print(f"Hoja: {matriz.hoja or '(CSV)'}; encabezado en la fila "
          f"{forma.fila_encabezado + 1}; modelos en la columna "
          f"{letra_de_columna(forma.columna_modelo + 1)}.")
    for nombre, lineas in (("Modelos", modelos), ("Columnas", cols)):
        cuenta = defaultdict(int)
        for linea in lineas:
            cuenta[linea["estado"]] += 1
        print(f"{nombre}: {len(lineas)} ({dict(cuenta)})")
    print(f"Correspondencias en {salida}: revisarlas y marcar CONFIRMADA o "
          "IGNORAR antes de normalizar.")
    return 0


def comando_normalizar(args: argparse.Namespace) -> int:
    salida = _salida_fuera_del_repo(Path(args.salida))
    matriz, forma, catalogo = _leer_entradas(args)
    carpeta = Path(args.correspondencias)
    filas = filas_de_modelos(matriz, forma)
    columnas = columnas_de_precios(matriz, forma)
    modelos = resolver_modelos(leer_csv(carpeta / ARCHIVO_MODELOS), catalogo)
    cols = resolver_columnas(
        leer_csv(carpeta / ARCHIVO_COLUMNAS), columnas, catalogo
    )
    registros = normalizar(
        matriz,
        forma,
        catalogo,
        modelos,
        cols,
        columnas,
        filas,
        args.formato_importes,
    )
    ignoradas = celdas_ignoradas(matriz, modelos, cols, columnas, filas)
    importables = [
        r
        for r in registros
        if r["estado_validacion"] in (IMPORTABLE, SIN_CAMBIO)
    ]
    decisiones = [
        r for r in registros if r["estado_validacion"] == REQUIERE_DECISION
    ]
    escribir_tabla(
        salida / "precios_normalizados.csv", CAMPOS_REGISTRO, registros
    )
    escribir_tabla(salida / "importables.csv", CAMPOS_REGISTRO, importables)
    escribir_tabla(
        salida / "requieren_decision.csv", CAMPOS_REGISTRO, decisiones
    )
    escribir_tabla(
        salida / "celdas_ignoradas.csv", CAMPOS_IGNORADAS, ignoradas
    )
    verificacion: dict[str, object] | None = None
    if importables:
        tabla = matriz_importable(registros, catalogo)
        (salida / "matriz_importable.csv").write_bytes(escribir_csv(tabla))
        (salida / "matriz_importable.xlsx").write_bytes(escribir_xlsx(tabla))
        verificacion = verificar(tabla, catalogo)
    cuenta: dict[str, dict[str, int]] = {
        "estado_validacion": defaultdict(int),
        "estado_comercial": defaultdict(int),
    }
    for r in registros:
        cuenta["estado_validacion"][r["estado_validacion"]] += 1
        cuenta["estado_comercial"][r["estado_comercial"]] += 1
    nuevos = sum(
        1 for r in importables if r["estado_validacion"] == IMPORTABLE
    )
    # Cada precio importable tiene que tener una compatibilidad activa.
    sin_compatibilidad = [
        r["celda"] + " " + r["modelo_codigo"]
        for r in importables
        if r["compatibilidad_activa"] != "SI"
    ]
    coincide = verificacion is not None and (
        not verificacion["errores"]
        and not sin_compatibilidad
        and verificacion["nuevos"] + verificacion["actualizados"] == nuevos
    )
    resumen = {
        "generado_en": datetime.now(timezone.utc).isoformat(),
        "matriz": {
            "archivo": Path(args.matriz).name,
            "sha256": sha256(Path(args.matriz)),
            "hoja": matriz.hoja,
            "hojas": matriz.hojas,
            "fila_encabezado": forma.fila_encabezado + 1,
            "filas_encabezado": forma.filas_encabezado,
            "columna_modelo": letra_de_columna(forma.columna_modelo + 1),
            "formato_importes": args.formato_importes,
        },
        "catalogo": {
            "archivo": Path(args.catalogo).name,
            "sha256": sha256(Path(args.catalogo)),
            "extraido_en": catalogo.extraido_en,
        },
        "correspondencias": {
            nombre: sha256(carpeta / nombre)
            for nombre in (ARCHIVO_MODELOS, ARCHIVO_COLUMNAS)
        },
        "registros": len(registros),
        "por_estado_validacion": dict(cuenta["estado_validacion"]),
        "por_estado_comercial": dict(cuenta["estado_comercial"]),
        "importables_sin_compatibilidad_activa": sin_compatibilidad,
        "celdas_ignoradas": len(ignoradas),
        "verificacion_importador": verificacion,
        "lista_para_vista_previa_uat": coincide,
    }
    (salida / "resumen.json").write_text(
        json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Registros: {len(registros)} {dict(cuenta['estado_validacion'])}")
    if verificacion is None:
        print("Sin precios importables: no se genero la matriz.")
    else:
        print(
            f"Matriz importable: {verificacion['nuevos']} nuevos, "
            f"{verificacion['actualizados']} actualizados, "
            f"{verificacion['sin_cambio']} sin cambio, "
            f"{len(verificacion['errores'])} errores."
        )
    print(f"Salida en {salida}.")
    return 0 if verificacion is None or coincide else 1


def _argumentos() -> argparse.ArgumentParser:
    analizador = argparse.ArgumentParser(
        description=(
            "Normaliza la matriz de precios Apple para el importador "
            "existente (DEC-AJ-13). Solo archivos locales."
        )
    )
    sub = analizador.add_subparsers(dest="comando", required=True)
    for nombre, ayuda in (
        ("proponer", "Plantillas de correspondencias (filas y columnas)."),
        ("normalizar", "Tabla normalizada y matriz para el importador."),
    ):
        p = sub.add_parser(nombre, help=ayuda)
        p.add_argument("--matriz", required=True, help=".xlsx o .csv")
        p.add_argument(
            "--catalogo", required=True, help="salida de catalogo_uat.sql"
        )
        p.add_argument(
            "--salida", required=True, help="carpeta fuera del repositorio"
        )
        p.add_argument("--hoja", help="hoja del .xlsx (por defecto la 1.ª)")
        p.add_argument("--fila-encabezado", type=int, help="desde 1")
        p.add_argument("--filas-encabezado", type=int, default=1)
        p.add_argument("--columna-modelo", help="letra (por defecto la 1.ª)")
        if nombre == "proponer":
            p.add_argument("--reemplazar", action="store_true")
        else:
            p.add_argument(
                "--correspondencias",
                required=True,
                help="carpeta con las correspondencias revisadas",
            )
            p.add_argument(
                "--formato-importes",
                choices=FORMATOS_IMPORTE,
                default=FORMATO_IMPORTADOR,
                help=(
                    "importador (80.000,50) o miles-coma ($80,000.50), "
                    "segun la matriz"
                ),
            )
    return analizador


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = _argumentos().parse_args(argv)
    try:
        if args.comando == "proponer":
            return comando_proponer(args)
        return comando_normalizar(args)
    except (EntradaInvalidaError, FileNotFoundError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
