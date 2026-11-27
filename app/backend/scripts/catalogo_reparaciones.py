# ruff: noqa: E501  (textos y mensajes largos)
"""Carga inicial del catalogo de reparaciones (DEC-AJ-31 a 33).

Desde ``app/backend``::

    python -m scripts.catalogo_reparaciones validar [--informe ARCHIVO]
    python -m scripts.catalogo_reparaciones generar
    python -m scripts.catalogo_reparaciones proponer ORIGEN --tipo CR-002 \\
        --variante MULTIMARCA --repuesto Modulo [--escribir]
    python -m scripts.catalogo_reparaciones cargar [--api URL] \\
        [--usuario USR-…] [--aplicar] [--informe ARCHIVO]

Archivos (``app/datos/catalogo_reparaciones``, versionados):

- ``tipos_reparacion.json``: Variantes y Tipos de nivel 1 (``CR-NNN``) con
  las variantes en que se ofrece cada uno.
- ``modelos.csv``: modelos normalizados (marca, modelo, variante). Los 27
  Apple del catalogo inicial llevan el grupo ``APPLE_INICIAL``.
- ``equivalencias_origen.csv``: cada denominacion ORIGINAL del listado de
  origen (sin modificarla) con su Tipo, Variante, marca, los modelos
  normalizados que cubre y su estado (``APROBADA``, ``REVISAR``,
  ``AMBIGUA`` o ``DESCARTADA``). Solo las aprobadas generan
  compatibilidades.
- ``compatibilidades.csv``: Tipo + Variante + Modelo, GENERADO por
  ``generar``: el producto de cada Tipo con variante Apple o Apple-express
  por los modelos ``APPLE_INICIAL`` y las equivalencias aprobadas
  (nunca un producto de los modelos Multimarca). La columna ``incluir``
  (si/no) es editable y se conserva al regenerar.

``validar`` revisa todo sin conectarse a nada. ``proponer`` normaliza un
listado de origen (una denominacion por linea) en equivalencias para
revisar; nunca las aprueba. ``cargar`` valida, pide la vista previa al
backend y, con ``--aplicar``, aplica la carga (todo o nada, idempotente:
crea solo lo que falta y no sobrescribe nada). Solo contra un backend
LOCAL: se rechaza cualquier otro host.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

DIRECTORIO = (
    Path(__file__).resolve().parents[1]
    / "app"
    / "datos"
    / "catalogo_reparaciones"
)
TIPOS = "tipos_reparacion.json"
MODELOS = "modelos.csv"
EQUIVALENCIAS = "equivalencias_origen.csv"
COMPATIBILIDADES = "compatibilidades.csv"

COLUMNAS_MODELOS = ("marca", "modelo", "variante", "denominacion", "grupo")
COLUMNAS_EQUIVALENCIAS = (
    "descripcion_original",
    "tipo",
    "variante",
    "marca",
    "modelos",
    "tipo_repuesto",
    "calidad",
    "marco",
    "estado",
    "observacion",
)
COLUMNAS_COMPATIBILIDADES = (
    "tipo",
    "variante",
    "marca",
    "modelo",
    "variante_modelo",
    "origen",
    "incluir",
    "referencia",
)
GRUPO_APPLE = "APPLE_INICIAL"
GRUPOS = {GRUPO_APPLE, "MULTIMARCA", ""}
ESTADOS = {"APROBADA", "REVISAR", "AMBIGUA", "DESCARTADA"}
ALCANCES = {"APPLE", "OTRAS_MARCAS"}
ORIGEN_APPLE = "GENERADA_APPLE"
ORIGEN_LISTADO = "LISTADO_ORIGEN"
SEPARADOR_MODELOS = "|"
# Los archivos se escriben con LF: la huella no depende del sistema.
LF = "\n"
HOSTS_LOCALES = {"127.0.0.1", "localhost", "::1"}

# Lo que delata una descripcion de repuesto en lugar de un modelo.
_DE_REPUESTO = re.compile(
    r"\b(INCELL|OLED|AMOLED|TFT|LCD|SVC|PREMIUM|ORIGINAL|MARCO)\b|/",
    re.IGNORECASE,
)


# --- Lectura ------------------------------------------------------------------


@dataclass
class Archivos:
    tipos: dict
    modelos: list[dict]
    equivalencias: list[dict]
    compatibilidades: list[dict] | None
    huella: str


def _csv(ruta: Path, columnas: tuple[str, ...]) -> list[dict]:
    with ruta.open(encoding="utf-8", newline="") as archivo:
        lector = csv.DictReader(archivo)
        faltan = set(columnas) - set(lector.fieldnames or ())
        if faltan:
            raise ValueError(
                f"{ruta.name}: faltan las columnas {sorted(faltan)}"
            )
        return [
            {c: (fila.get(c) or "").strip() for c in columnas}
            for fila in lector
        ]


def leer(directorio: Path = DIRECTORIO) -> Archivos:
    huella = hashlib.sha256()
    for nombre in (TIPOS, MODELOS, EQUIVALENCIAS, COMPATIBILIDADES):
        ruta = directorio / nombre
        huella.update(nombre.encode())
        if ruta.exists():
            huella.update(ruta.read_bytes())
    ruta_compat = directorio / COMPATIBILIDADES
    return Archivos(
        tipos=json.loads((directorio / TIPOS).read_text(encoding="utf-8")),
        modelos=_csv(directorio / MODELOS, COLUMNAS_MODELOS),
        equivalencias=_csv(
            directorio / EQUIVALENCIAS, COLUMNAS_EQUIVALENCIAS
        ),
        compatibilidades=(
            _csv(ruta_compat, COLUMNAS_COMPATIBILIDADES)
            if ruta_compat.exists()
            else None
        ),
        huella=huella.hexdigest(),
    )


# --- Claves -------------------------------------------------------------------


def _limpio(texto: str | None) -> str:
    return " ".join((texto or "").split())


def _clave(texto: str | None) -> str:
    return _limpio(texto).casefold()


def clave_modelo(marca: str, modelo: str, variante: str | None) -> tuple:
    return (_clave(marca), _clave(modelo), _clave(variante))


def _clave_de(fila: dict, campo_variante: str = "variante") -> tuple:
    return clave_modelo(fila["marca"], fila["modelo"], fila[campo_variante])


def es_apple(marca: str) -> bool:
    return _clave(marca) == "apple"


def _modelo_por_nombre(modelos: list[dict]) -> dict[tuple, dict]:
    """(marca, «modelo variante») -> fila: como se escriben los modelos en
    las equivalencias («Galaxy A35», «Moto G04s»)."""
    return {
        (
            _clave(m["marca"]),
            _clave(f"{m['modelo']} {m['variante']}"),
        ): m
        for m in modelos
    }


def modelos_de_equivalencia(
    fila: dict, modelos: list[dict]
) -> tuple[list[dict], list[str]]:
    """Los modelos normalizados de una equivalencia y los que no estan."""
    por_nombre = _modelo_por_nombre(modelos)
    encontrados, faltan = [], []
    for nombre in fila["modelos"].split(SEPARADOR_MODELOS):
        if not _limpio(nombre):
            continue
        modelo = por_nombre.get((_clave(fila["marca"]), _clave(nombre)))
        if modelo is None:
            faltan.append(_limpio(nombre))
        else:
            encontrados.append(modelo)
    return encontrados, faltan


# --- Generacion de compatibilidades ------------------------------------------


def _variantes(archivos: Archivos) -> dict[str, dict]:
    return {v["codigo"]: v for v in archivos.tipos.get("variantes", [])}


def _tipos(archivos: Archivos) -> dict[str, dict]:
    return {t["codigo"]: t for t in archivos.tipos.get("tipos", [])}


def _clave_compat(fila: dict) -> tuple:
    return (fila["tipo"], fila["variante"], _clave_de(fila, "variante_modelo"))


def generar_compatibilidades(archivos: Archivos) -> list[dict]:
    """Las filas de ``compatibilidades.csv``: Apple por producto con los
    modelos ``APPLE_INICIAL`` y Multimarca solo desde las equivalencias
    aprobadas. Conserva ``incluir=no`` de las filas que ya estaban."""
    variantes = _variantes(archivos)
    anteriores = {
        _clave_compat(f): f for f in (archivos.compatibilidades or [])
    }
    apple = [m for m in archivos.modelos if m["grupo"] == GRUPO_APPLE]
    filas: list[dict] = []

    def agregar(tipo, variante, modelo, origen, referencia):
        fila = {
            "tipo": tipo,
            "variante": variante,
            "marca": modelo["marca"],
            "modelo": modelo["modelo"],
            "variante_modelo": modelo["variante"],
            "origen": origen,
            "incluir": "si",
            "referencia": referencia,
        }
        anterior = anteriores.get(_clave_compat(fila))
        if anterior is not None and anterior["incluir"] == "no":
            fila["incluir"] = "no"
        if all(_clave_compat(f) != _clave_compat(fila) for f in filas):
            filas.append(fila)

    for tipo in archivos.tipos.get("tipos", []):
        for codigo_variante in tipo.get("variantes", []):
            variante = variantes.get(codigo_variante)
            if variante is None or variante["alcance_marca"] != "APPLE":
                continue
            for modelo in apple:
                agregar(
                    tipo["codigo"],
                    codigo_variante,
                    modelo,
                    ORIGEN_APPLE,
                    GRUPO_APPLE,
                )
    for equivalencia in archivos.equivalencias:
        if equivalencia["estado"] != "APROBADA":
            continue
        encontrados, _ = modelos_de_equivalencia(
            equivalencia, archivos.modelos
        )
        for modelo in encontrados:
            agregar(
                equivalencia["tipo"],
                equivalencia["variante"],
                modelo,
                ORIGEN_LISTADO,
                equivalencia["descripcion_original"],
            )
    return filas


def escribir_compatibilidades(
    filas: list[dict], directorio: Path = DIRECTORIO
) -> None:
    salida = io.StringIO()
    escritor = csv.DictWriter(
        salida, fieldnames=COLUMNAS_COMPATIBILIDADES, lineterminator="\n"
    )
    escritor.writeheader()
    escritor.writerows(filas)
    (directorio / COMPATIBILIDADES).write_text(
        salida.getvalue(), encoding="utf-8", newline=LF
    )


# --- Validacion ---------------------------------------------------------------


@dataclass
class Informe:
    errores: list[str] = field(default_factory=list)
    advertencias: list[str] = field(default_factory=list)
    # Denominaciones pendientes de normalizar (REVISAR o AMBIGUA).
    pendientes: list[dict] = field(default_factory=list)
    cantidades: dict = field(default_factory=dict)

    @property
    def valido(self) -> bool:
        return not self.errores

    def json(self) -> dict:
        return {
            "valido": self.valido,
            "cantidades": self.cantidades,
            "errores": self.errores,
            "advertencias": self.advertencias,
            "pendientes": self.pendientes,
        }


def _repetidos(valores: list) -> set:
    vistos, repetidos = set(), set()
    for valor in valores:
        (repetidos if valor in vistos else vistos).add(valor)
    return repetidos


def _validar_tipos(archivos: Archivos, informe: Informe) -> None:
    variantes = archivos.tipos.get("variantes", [])
    tipos = archivos.tipos.get("tipos", [])
    for codigo in _repetidos([v.get("codigo") for v in variantes]):
        informe.errores.append(f"Variante repetida: {codigo}.")
    for nombre in _repetidos([_clave(v.get("nombre")) for v in variantes]):
        informe.errores.append(f"Nombre de variante repetido: «{nombre}».")
    for v in variantes:
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", v.get("codigo") or ""):
            informe.errores.append(f"Codigo de variante invalido: {v}.")
        if v.get("alcance_marca") not in ALCANCES:
            informe.errores.append(
                f"Variante {v.get('codigo')}: alcance_marca debe ser "
                f"{sorted(ALCANCES)}."
            )
    codigos_variante = {v.get("codigo") for v in variantes}
    for codigo in _repetidos([t.get("codigo") for t in tipos]):
        informe.errores.append(f"Tipo repetido: {codigo}.")
    for nombre in _repetidos([_clave(t.get("nombre")) for t in tipos]):
        informe.errores.append(f"Nombre de Tipo repetido: «{nombre}».")
    for t in tipos:
        codigo = t.get("codigo") or ""
        if not re.fullmatch(r"CR-\d{3,}", codigo):
            informe.errores.append(f"Codigo de Tipo invalido: «{codigo}».")
        if not _limpio(t.get("nombre")):
            informe.errores.append(f"El Tipo {codigo} no tiene nombre.")
        propias = t.get("variantes", [])
        for repetida in _repetidos(propias):
            informe.errores.append(
                f"{codigo}: la variante {repetida} esta dos veces."
            )
        for codigo_variante in propias:
            if codigo_variante not in codigos_variante:
                informe.errores.append(
                    f"{codigo}: la variante {codigo_variante} no existe."
                )
        if not propias:
            informe.advertencias.append(
                f"{codigo} «{t.get('nombre')}» no tiene variantes: queda "
                "cargado pero no se ofrece hasta completarlas con el "
                "listado de origen."
            )
        elif not t.get("variantes_confirmadas", False):
            informe.advertencias.append(
                f"{codigo}: variantes sin confirmar con el listado de origen."
            )


def _validar_modelos(archivos: Archivos, informe: Informe) -> None:
    for clave in _repetidos([_clave_de(m) for m in archivos.modelos]):
        informe.errores.append(f"Modelo repetido: {' '.join(clave)}.")
    denominaciones = [
        _clave(m["denominacion"]) for m in archivos.modelos if m["denominacion"]
    ]
    for nombre in _repetidos(denominaciones):
        informe.errores.append(f"Denominacion de modelo repetida: «{nombre}».")
    for m in archivos.modelos:
        nombre = " ".join(p for p in (m["marca"], m["modelo"], m["variante"]) if p)
        if not m["marca"] or not m["modelo"]:
            informe.errores.append(f"Modelo sin marca o modelo: {m}.")
        if _DE_REPUESTO.search(f"{m['modelo']} {m['variante']}"):
            informe.errores.append(
                f"«{nombre}» parece una descripcion de repuesto, no un modelo."
            )
        if m["grupo"] not in GRUPOS:
            informe.errores.append(f"«{nombre}»: grupo desconocido {m['grupo']}.")
        if m["grupo"] == GRUPO_APPLE and not es_apple(m["marca"]):
            informe.errores.append(f"«{nombre}» no es Apple: no va en {GRUPO_APPLE}.")


def _validar_equivalencias(archivos: Archivos, informe: Informe) -> None:
    tipos = _tipos(archivos)
    variantes = _variantes(archivos)
    originales = [f["descripcion_original"] for f in archivos.equivalencias]
    for texto in _repetidos(originales):
        informe.errores.append(f"Registro repetido en el origen: «{texto}».")
    exactos = set(_repetidos(originales))
    for clave in _repetidos([_clave(t) for t in originales]):
        if not any(_clave(t) == clave for t in exactos):
            informe.advertencias.append(
                f"Posible registro repetido (difiere en mayusculas o "
                f"espacios): «{clave}»."
            )
    for fila in archivos.equivalencias:
        original = fila["descripcion_original"]
        estado = fila["estado"]
        if not original:
            informe.errores.append("Equivalencia sin descripcion original.")
            continue
        if estado not in ESTADOS:
            informe.errores.append(
                f"«{original}»: estado {estado!r} invalido ({sorted(ESTADOS)})."
            )
            continue
        if estado in ("REVISAR", "AMBIGUA"):
            informe.pendientes.append(
                {
                    "descripcion_original": original,
                    "estado": estado,
                    "propuesta": fila["modelos"],
                    "observacion": fila["observacion"],
                }
            )
        if estado != "APROBADA":
            continue
        tipo = tipos.get(fila["tipo"])
        if tipo is None or fila["variante"] not in tipo.get("variantes", []):
            informe.errores.append(
                f"«{original}»: el Tipo {fila['tipo']} no tiene la variante "
                f"{fila['variante']}."
            )
            continue
        variante = variantes[fila["variante"]]
        if (variante["alcance_marca"] == "APPLE") != es_apple(fila["marca"]):
            informe.errores.append(
                f"«{original}»: la marca {fila['marca']} no corresponde a la "
                f"variante {variante['nombre']}."
            )
        encontrados, faltan = modelos_de_equivalencia(fila, archivos.modelos)
        if not encontrados and not faltan:
            informe.errores.append(f"«{original}»: aprobada sin modelos.")
        for nombre in faltan:
            informe.errores.append(
                f"«{original}»: el modelo «{nombre}» no esta en {MODELOS}."
            )


def _validar_compatibilidades(archivos: Archivos, informe: Informe) -> None:
    if archivos.compatibilidades is None:
        informe.errores.append(
            f"Falta {COMPATIBILIDADES}: correr «generar»."
        )
        return
    filas = archivos.compatibilidades
    for clave in _repetidos([_clave_compat(f) for f in filas]):
        informe.errores.append(
            f"Combinacion repetida: {clave[0]}/{clave[1]} con "
            f"{' '.join(p for p in clave[2] if p)}."
        )
    tipos = _tipos(archivos)
    variantes = _variantes(archivos)
    modelos = {_clave_de(m): m for m in archivos.modelos}
    aprobadas = {
        f["descripcion_original"]: f
        for f in archivos.equivalencias
        if f["estado"] == "APROBADA"
    }
    for f in filas:
        texto = (
            f"{f['tipo']}/{f['variante']} con "
            f"{' '.join(p for p in (f['marca'], f['modelo'], f['variante_modelo']) if p)}"
        )
        tipo = tipos.get(f["tipo"])
        if tipo is None:
            informe.errores.append(f"{texto}: el Tipo no existe.")
            continue
        if f["variante"] not in tipo.get("variantes", []):
            informe.errores.append(f"{texto}: el Tipo no tiene esa variante.")
            continue
        modelo = modelos.get(_clave_de(f, "variante_modelo"))
        if modelo is None:
            informe.errores.append(f"{texto}: el modelo no esta en {MODELOS}.")
            continue
        variante = variantes[f["variante"]]
        if (variante["alcance_marca"] == "APPLE") != es_apple(f["marca"]):
            informe.errores.append(
                f"{texto}: la variante no admite esa marca."
            )
        if f["incluir"] not in ("si", "no"):
            informe.errores.append(f"{texto}: incluir debe ser si o no.")
        if f["origen"] == ORIGEN_APPLE:
            if modelo["grupo"] != GRUPO_APPLE:
                informe.errores.append(
                    f"{texto}: GENERADA_APPLE solo con modelos {GRUPO_APPLE}."
                )
        elif f["origen"] == ORIGEN_LISTADO:
            respaldo = aprobadas.get(f["referencia"])
            if respaldo is None or not any(
                _clave_de(m) == _clave_de(modelo)
                for m in modelos_de_equivalencia(respaldo, archivos.modelos)[0]
            ):
                informe.errores.append(
                    f"{texto}: sin una equivalencia aprobada que la respalde "
                    "(no se inventan compatibilidades)."
                )
        else:
            informe.errores.append(f"{texto}: origen {f['origen']!r} invalido.")
    esperadas = {_clave_compat(f) for f in generar_compatibilidades(archivos)}
    actuales = {_clave_compat(f) for f in filas}
    if esperadas != actuales:
        informe.errores.append(
            f"{COMPATIBILIDADES} no coincide con lo que generan los otros "
            f"archivos ({len(esperadas - actuales)} faltan, "
            f"{len(actuales - esperadas)} sobran): correr «generar»."
        )


def validar(archivos: Archivos) -> Informe:
    informe = Informe()
    _validar_tipos(archivos, informe)
    _validar_modelos(archivos, informe)
    _validar_equivalencias(archivos, informe)
    _validar_compatibilidades(archivos, informe)
    compat = archivos.compatibilidades or []
    informe.cantidades = {
        "tipos": len(archivos.tipos.get("tipos", [])),
        "variantes": len(archivos.tipos.get("variantes", [])),
        "tipos_variante": sum(
            len(t.get("variantes", [])) for t in archivos.tipos.get("tipos", [])
        ),
        "modelos": len(archivos.modelos),
        "modelos_apple_inicial": sum(
            1 for m in archivos.modelos if m["grupo"] == GRUPO_APPLE
        ),
        "compatibilidades": sum(1 for f in compat if f["incluir"] == "si"),
        "compatibilidades_excluidas": sum(
            1 for f in compat if f["incluir"] == "no"
        ),
        "compatibilidades_apple": sum(
            1
            for f in compat
            if f["incluir"] == "si" and f["origen"] == ORIGEN_APPLE
        ),
        "compatibilidades_listado": sum(
            1
            for f in compat
            if f["incluir"] == "si" and f["origen"] == ORIGEN_LISTADO
        ),
        "equivalencias": len(archivos.equivalencias),
        "equivalencias_aprobadas": sum(
            1 for f in archivos.equivalencias if f["estado"] == "APROBADA"
        ),
        "pendientes_de_normalizar": len(informe.pendientes),
    }
    return informe


# --- Plan para el backend -----------------------------------------------------


def construir_plan(archivos: Archivos) -> dict:
    """El ``PlanCarga`` que recibe ``/api/admin/repair-catalog/load``."""
    return {
        "huella": archivos.huella,
        "variantes": [
            {
                "codigo": v["codigo"],
                "nombre": v["nombre"],
                "alcance_marca": v["alcance_marca"],
                "posicion": v.get("posicion", 1),
            }
            for v in archivos.tipos.get("variantes", [])
        ],
        "clases": [
            {
                "codigo": t["codigo"],
                "nombre": t["nombre"],
                "descripcion": t.get("descripcion"),
                "variantes": list(t.get("variantes", [])),
            }
            for t in archivos.tipos.get("tipos", [])
        ],
        "modelos": [
            {
                "marca": m["marca"],
                "modelo": m["modelo"],
                "variante": m["variante"] or None,
            }
            for m in archivos.modelos
        ],
        "compatibilidades": [
            {
                "clase": f["tipo"],
                "variante": f["variante"],
                "marca": f["marca"],
                "modelo": f["modelo"],
                "variante_modelo": f["variante_modelo"] or None,
                "origen": f["origen"],
            }
            for f in (archivos.compatibilidades or [])
            if f["incluir"] == "si"
        ],
    }


# --- Propuesta de normalizacion de un listado de origen -----------------------

# Prefijo de la denominacion original -> (marca, serie comercial).
MARCAS = {
    "SAM": ("Samsung", "Galaxy"),
    "SAMSUNG": ("Samsung", "Galaxy"),
    "MOTO": ("Motorola", "Moto"),
    "MOTOROLA": ("Motorola", "Moto"),
    "XIAOMI": ("Xiaomi", ""),
    "XIA": ("Xiaomi", ""),
    "LG": ("LG", ""),
}
CALIDADES = {
    "INCELL",
    "OLED",
    "AMOLED",
    "TFT",
    "LCD",
    "SVC",
    "ORIGINAL",
    "ORIG",
    "PREMIUM",
    "OEM",
}
_MARCO = re.compile(r"\b([CS])\s*/\s*MARCO\b|\b(CON|SIN)\s+MARCO\b", re.I)
_RED = re.compile(r"^[45]G$", re.I)


def _palabra(token: str) -> str:
    return token.upper() if any(c.isdigit() for c in token) else token.title()


def proponer(
    descripcion: str, *, tipo: str, variante: str, repuesto: str
) -> dict:
    """Una equivalencia PROPUESTA para una denominacion original (nunca
    aprobada): marca, modelos normalizados, calidad y marco. Las que tienen
    marca desconocida, red (4G/5G) u otra duda quedan AMBIGUA."""
    original = descripcion.strip()
    texto = original
    marco = ""
    coincidencia = _MARCO.search(texto)
    if coincidencia:
        es_con = (coincidencia.group(1) or coincidencia.group(2)).upper()
        marco = "Con marco" if es_con in ("C", "CON") else "Sin marco"
        texto = _MARCO.sub(" ", texto)
    tokens = texto.split()
    dudas: list[str] = []
    marca, serie = MARCAS.get(tokens[0].upper(), ("", "")) if tokens else ("", "")
    if not marca:
        dudas.append("marca no reconocida")
    calidad = [t.upper() for t in tokens[1:] if t.upper() in CALIDADES]
    resto = " ".join(t for t in tokens[1:] if t.upper() not in CALIDADES)
    partes = [p.split() for p in resto.split("/") if p.strip()]
    modelos: list[str] = []
    if not partes:
        dudas.append("sin modelo")
    else:
        primera = partes[0]
        prefijo = []
        for palabra in primera:
            if any(c.isdigit() for c in palabra):
                break
            prefijo.append(palabra)
        for indice, parte in enumerate(partes):
            palabras = parte
            if indice > 0 and parte[0][0].isdigit():
                palabras = prefijo + parte
            if any(_RED.match(p) for p in palabras):
                dudas.append("incluye 4G/5G: confirmar si es parte del nombre")
            nombre = " ".join(_palabra(p) for p in palabras)
            if serie and not nombre.casefold().startswith(serie.casefold()):
                nombre = f"{serie} {nombre}"
            modelos.append(nombre)
    observacion = "Propuesta automatica: revisar cada modelo."
    if dudas:
        observacion += " Dudas: " + "; ".join(sorted(set(dudas))) + "."
    return {
        "descripcion_original": original,
        "tipo": tipo,
        "variante": variante,
        "marca": marca,
        "modelos": SEPARADOR_MODELOS.join(modelos),
        "tipo_repuesto": repuesto,
        "calidad": " ".join(calidad),
        "marco": marco,
        "estado": "AMBIGUA" if dudas else "REVISAR",
        "observacion": observacion,
    }


# --- Backend local ------------------------------------------------------------


class ErrorApi(Exception):
    pass


def _pedir(base: str, metodo: str, ruta: str, cuerpo=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    pedido = urllib.request.Request(
        base.rstrip("/") + ruta,
        data=datos,
        method=metodo,
        headers={"Content-Type": "application/json"} if datos else {},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=120) as respuesta:
            return json.loads(respuesta.read() or b"null")
    except urllib.error.HTTPError as error:
        detalle = error.read().decode("utf-8", "replace")
        raise ErrorApi(f"{metodo} {ruta} -> {error.code}: {detalle}") from None
    except urllib.error.URLError as error:
        raise ErrorApi(
            f"No se pudo conectar con {base}: {error.reason}. ¿Esta corriendo "
            "el backend?"
        ) from None


def host_local(url: str) -> bool:
    return urllib.parse.urlsplit(url).hostname in HOSTS_LOCALES


def _administrador(base: str) -> str:
    for usuario in _pedir(base, "GET", "/api/catalogs/users"):
        if usuario.get("activo", True) and usuario.get("rol") == "ADMINISTRADOR":
            return usuario["id"]
    raise ErrorApi("No hay un usuario activo con el rol ADMINISTRADOR.")


# --- Linea de comandos --------------------------------------------------------


def _imprimir_informe(informe: Informe) -> None:
    print("Cantidades:")
    for clave, valor in informe.cantidades.items():
        print(f"  {clave}: {valor}")
    for titulo, lista in (
        ("Errores", informe.errores),
        ("Advertencias", informe.advertencias),
    ):
        print(f"{titulo}: {len(lista)}")
        for linea in lista:
            print(f"  - {linea}")
    print(f"Pendientes de normalizar: {len(informe.pendientes)}")
    for pendiente in informe.pendientes:
        print(
            f"  - [{pendiente['estado']}] {pendiente['descripcion_original']}"
            f" -> {pendiente['propuesta'] or '(sin propuesta)'}"
        )


def _guardar(ruta: str | None, contenido: dict) -> None:
    if ruta:
        Path(ruta).write_text(
            json.dumps(contenido, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"Informe: {ruta}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", default=str(DIRECTORIO))
    sub = parser.add_subparsers(dest="comando", required=True)
    v = sub.add_parser("validar")
    v.add_argument("--informe")
    sub.add_parser("generar")
    p = sub.add_parser("proponer")
    p.add_argument("origen", help="Una denominacion original por linea.")
    p.add_argument("--tipo", required=True)
    p.add_argument("--variante", required=True)
    p.add_argument("--repuesto", required=True)
    p.add_argument("--escribir", action="store_true")
    c = sub.add_parser("cargar")
    c.add_argument("--api", default="http://127.0.0.1:8000")
    c.add_argument("--usuario")
    c.add_argument("--aplicar", action="store_true")
    c.add_argument("--informe")
    args = parser.parse_args(argv)
    directorio = Path(args.dir)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if args.comando == "generar":
        archivos = leer(directorio)
        filas = generar_compatibilidades(archivos)
        escribir_compatibilidades(filas, directorio)
        print(f"{COMPATIBILIDADES}: {len(filas)} filas.")
        return 0

    if args.comando == "proponer":
        archivos = leer(directorio)
        ya = {f["descripcion_original"] for f in archivos.equivalencias}
        lineas = Path(args.origen).read_text(encoding="utf-8").splitlines()
        nuevas, repetidas = [], 0
        for linea in lineas:
            if not linea.strip():
                continue
            if linea.strip() in ya:
                repetidas += 1
                continue
            ya.add(linea.strip())
            nuevas.append(
                proponer(
                    linea,
                    tipo=args.tipo,
                    variante=args.variante,
                    repuesto=args.repuesto,
                )
            )
        for fila in nuevas:
            print(
                f"[{fila['estado']}] {fila['descripcion_original']} -> "
                f"{fila['marca']}: {fila['modelos']}"
            )
        print(f"{len(nuevas)} propuestas; {repetidas} ya estaban.")
        if args.escribir and nuevas:
            ruta = directorio / EQUIVALENCIAS
            with ruta.open("a", encoding="utf-8", newline="") as archivo:
                csv.DictWriter(
                    archivo,
                    fieldnames=COLUMNAS_EQUIVALENCIAS,
                    lineterminator="\n",
                ).writerows(nuevas)
            print(f"Agregadas a {EQUIVALENCIAS} (estado REVISAR o AMBIGUA).")
        return 0

    archivos = leer(directorio)
    informe = validar(archivos)
    _imprimir_informe(informe)
    if args.comando == "validar":
        _guardar(args.informe, informe.json())
        return 0 if informe.valido else 1

    # cargar
    if not host_local(args.api):
        print(
            "Rechazado: la carga solo se aplica contra un backend local "
            "(127.0.0.1 o localhost).",
            file=sys.stderr,
        )
        return 2
    if not informe.valido:
        print("Los archivos tienen errores: no se envio nada.", file=sys.stderr)
        _guardar(args.informe, {"validacion": informe.json()})
        return 1
    try:
        usuario = args.usuario or _administrador(args.api)
        cuerpo = {"usuario_id": usuario, "plan": construir_plan(archivos)}
        previa = _pedir(
            args.api, "POST", "/api/admin/repair-catalog/load/preview", cuerpo
        )
        print("Vista previa del backend:")
        print(json.dumps(previa, ensure_ascii=False, indent=2))
        resultado = None
        if args.aplicar and not previa["errores"]:
            resultado = _pedir(
                args.api, "POST", "/api/admin/repair-catalog/load", cuerpo
            )
            print("Aplicada:" if resultado["aplicada"] else "Sin cambios:")
            print(json.dumps(resultado, ensure_ascii=False, indent=2))
        elif not args.aplicar:
            print("No se aplico nada (falta --aplicar).")
    except ErrorApi as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    _guardar(
        args.informe,
        {"validacion": informe.json(), "vista_previa": previa, "carga": resultado},
    )
    return 1 if previa["errores"] else 0


if __name__ == "__main__":
    sys.exit(main())
