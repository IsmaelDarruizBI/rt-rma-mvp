# ruff: noqa: E501  (textos y mensajes largos)
"""Carga inicial del catalogo de reparaciones (DEC-AJ-31 a 33).

Desde ``app/backend``::

    python -m scripts.catalogo_reparaciones validar [--informe ARCHIVO]
    python -m scripts.catalogo_reparaciones generar
    python -m scripts.catalogo_reparaciones proponer ORIGEN --tipo CR-002 \\
        --variante MULTIMARCA --repuesto Modulo [--columna COL] [--escribir]
    python -m scripts.catalogo_reparaciones cargar [--api URL] \\
        [--usuario USR-…] [--aplicar] [--informe ARCHIVO]
    python -m scripts.catalogo_reparaciones inventario --entorno NOMBRE
    python -m scripts.catalogo_reparaciones cargar-base --entorno NOMBRE \\
        --usuario USR-… [--vinculos ARCHIVO] [--aplicar --huella H \\
        --autorizacion REF --respaldo REF]
    python -m scripts.catalogo_reparaciones depurar-tipos --entorno NOMBRE \
        --usuario USR-… --tipos TR-… [TR-…] [--aplicar --huella H \
        --autorizacion REF --respaldo REF]
    python -m scripts.catalogo_reparaciones inicializar-uat --entorno NOMBRE \
        --usuario USR-… [--clientes-de-prueba CLI-…] [--ordenes-descartables N \
        --aplicar --huella H --autorizacion REF --respaldo REF]

Archivos (``app/datos/catalogo_reparaciones``, versionados):

- ``tipos_reparacion.json``: Variantes y Tipos de nivel 1 (``CR-NNN``) con
  las variantes en que se ofrece cada uno.
- ``modelos.csv``: modelos normalizados (marca, modelo, variante). Los 27
  Apple del catalogo inicial llevan el grupo ``APPLE_INICIAL``.
- ``equivalencias_origen.csv``: cada denominacion ORIGINAL del listado de
  origen (sin modificarla) con su Tipo, Variante, marca, los modelos
  normalizados que cubre, los numeros de modelo, la variante del repuesto
  (calidad, marco), su estado (``APROBADA``, ``REVISAR``, ``AMBIGUA`` o
  ``DESCARTADA``) y el ``insumo_id`` futuro (vacio). Solo las aprobadas
  generan compatibilidades.
- ``compatibilidades.csv``: Tipo + Variante + Modelo, GENERADO por
  ``generar``: el producto de cada Tipo con variante Apple o Apple-express
  por los modelos ``APPLE_INICIAL`` y las equivalencias aprobadas
  (nunca un producto de los modelos Multimarca). La columna ``incluir``
  (si/no) es editable y se conserva al regenerar.
- ``pendientes_revision.csv``: GENERADO por ``generar``: lo que hay que
  revisar (REVISAR, AMBIGUA y posibles duplicados).
- ``origen/``: los listados tal como se reciben.

``validar`` revisa todo sin conectarse a nada. ``proponer`` normaliza un
listado de origen (TXT, CSV o XLSX) en equivalencias para revisar; nunca
las aprueba. ``cargar`` valida, pide la vista previa al
backend y, con ``--aplicar``, aplica la carga (todo o nada, idempotente:
crea solo lo que falta y no sobrescribe nada). Solo contra un backend
LOCAL: se rechaza cualquier otro host.

``inventario`` y ``cargar-base`` son la ejecucion administrativa aislada
para un entorno de ``entornos.json`` (el UAT): sin HTTP, con la URL de
``RMA_CARGA_DATABASE_URL``, vista previa obligatoria, huella, autorizacion
y verificacion posterior (``scripts/carga_entorno.py``). ``depurar-tipos``
(VAL-35, DEC-AJ-42) elimina Tipos heredados sin historial con su
configuracion propia, con las mismas garantias; si alguno pedido esta
bloqueado no elimina ninguno. ``inicializar-uat`` (DEC-AJ-44,
``scripts/inicializacion_uat.py``) deja UAT 1 sin Ordenes anteriores, sin
Tipos heredados y con el catalogo aprobado, en una transaccion verificada.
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

from app.services.equivalencia_modelos import clave_marca, tokens_modelo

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
    "numeros_modelo",
    "tipo_repuesto",
    "calidad",
    "marco",
    "estado",
    "observacion",
    "insumo_id",
)
# Columnas agregadas en la iteracion 2: un archivo anterior sin ellas se
# sigue leyendo. ``insumo_id`` queda vacio: es el vinculo futuro con el
# catalogo de insumos (``INS-…``); no se crean SKU ni stock.
OPCIONALES_EQUIVALENCIAS = ("numeros_modelo", "insumo_id")
PENDIENTES = "pendientes_revision.csv"
COLUMNAS_PENDIENTES = (
    "descripcion_original",
    "marca",
    "tipo",
    "variante",
    "propuesta",
    "estado",
    "motivo",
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
# DEC-AJ-47 (ABI-55): la unica compatibilidad general, solo en Multimarca.
COMPATIBILIDADES_GENERALES = {"MARCAS_NO_APPLE"}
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
    directorio: Path | None = None


def _csv(
    ruta: Path,
    columnas: tuple[str, ...],
    opcionales: tuple[str, ...] = (),
) -> list[dict]:
    """Las filas con sus columnas. La descripcion original se conserva tal
    cual (sin recortar espacios); el resto se recorta."""
    with ruta.open(encoding="utf-8", newline="") as archivo:
        lector = csv.DictReader(archivo)
        faltan = set(columnas) - set(opcionales) - set(lector.fieldnames or ())
        if faltan:
            raise ValueError(
                f"{ruta.name}: faltan las columnas {sorted(faltan)}"
            )
        return [
            {
                c: (fila.get(c) or "")
                if c == "descripcion_original"
                else (fila.get(c) or "").strip()
                for c in columnas
            }
            for fila in lector
        ]


def escribir_csv(ruta: Path, filas: list[dict], columnas) -> None:
    salida = io.StringIO()
    escritor = csv.DictWriter(
        salida, fieldnames=columnas, lineterminator=LF, extrasaction="ignore"
    )
    escritor.writeheader()
    escritor.writerows(filas)
    ruta.write_text(salida.getvalue(), encoding="utf-8", newline=LF)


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
            directorio / EQUIVALENCIAS,
            COLUMNAS_EQUIVALENCIAS,
            OPCIONALES_EQUIVALENCIAS,
        ),
        compatibilidades=(
            _csv(ruta_compat, COLUMNAS_COMPATIBILIDADES)
            if ruta_compat.exists()
            else None
        ),
        huella=huella.hexdigest(),
        directorio=directorio,
    )


# --- Claves -------------------------------------------------------------------


def _limpio(texto: str | None) -> str:
    return " ".join((texto or "").split())


def _clave(texto: str | None) -> str:
    return _limpio(texto).casefold()


def clave_modelo(marca: str, modelo: str, variante: str | None) -> tuple:
    """DEC-AJ-35: la clave de equivalencia unica del backend (marca y
    tokens del modelo): «iPhone XR» = «iPhone Xr»; «15» no es «15 Plus»."""
    return (clave_marca(marca), tokens_modelo(marca, modelo, variante))


def texto_clave(clave: tuple) -> str:
    return " ".join([clave[0], *clave[1]])


def _clave_de(fila: dict, campo_variante: str = "variante") -> tuple:
    return clave_modelo(fila["marca"], fila["modelo"], fila[campo_variante])


def es_apple(marca: str) -> bool:
    return _clave(marca) == "apple"


def clave_semantica(texto: str) -> str:
    """Para detectar POSIBLES duplicados (no exactos): sin mayusculas, con
    los espacios colapsados y sin espacios alrededor de «/»."""
    return re.sub(r"\s*/\s*", "/", _clave(texto))


def posibles_duplicados(textos: list[str]) -> list[list[str]]:
    """Grupos de textos distintos con la misma clave semantica."""
    grupos: dict[str, list[str]] = {}
    for texto in textos:
        grupo = grupos.setdefault(clave_semantica(texto), [])
        if texto not in grupo:
            grupo.append(texto)
    return [g for g in grupos.values() if len(g) > 1]


def _modelo_por_nombre(modelos: list[dict]) -> dict[tuple, dict]:
    """(marca, «modelo variante») -> fila: como se escriben los modelos en
    las equivalencias («Galaxy A35», «Moto G04s»)."""
    return {
        clave_modelo(m["marca"], m["modelo"], m["variante"]): m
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
        modelo = por_nombre.get(clave_modelo(fila["marca"], nombre, None))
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


def generar_pendientes(archivos: Archivos) -> list[dict]:
    """``pendientes_revision.csv``: las equivalencias que hay que revisar
    (REVISAR o AMBIGUA) con el motivo, y los posibles duplicados. Se
    regenera con ``generar``; no se edita a mano."""
    duplicados = {
        texto: grupo
        for grupo in posibles_duplicados(
            [f["descripcion_original"] for f in archivos.equivalencias]
        )
        for texto in grupo
    }
    filas = []
    for fila in archivos.equivalencias:
        original = fila["descripcion_original"]
        motivos = []
        if fila["estado"] in ("REVISAR", "AMBIGUA"):
            motivos.append(fila["observacion"] or "Sin revisar.")
        if original in duplicados:
            otros = [t for t in duplicados[original] if t != original]
            motivos.append(
                "Posible duplicado de " + ", ".join(f"«{t}»" for t in otros)
            )
        if not motivos:
            continue
        filas.append(
            {
                "descripcion_original": original,
                "marca": fila["marca"],
                "tipo": fila["tipo"],
                "variante": fila["variante"],
                "propuesta": fila["modelos"],
                "estado": fila["estado"],
                "motivo": " ".join(motivos),
            }
        )
    return filas


def generar_archivos(directorio: Path = DIRECTORIO) -> tuple[int, int]:
    """Regenera ``compatibilidades.csv`` y ``pendientes_revision.csv``;
    devuelve cuantas filas tiene cada uno."""
    archivos = leer(directorio)
    filas = generar_compatibilidades(archivos)
    escribir_compatibilidades(filas, directorio)
    pendientes = generar_pendientes(archivos)
    escribir_csv(directorio / PENDIENTES, pendientes, COLUMNAS_PENDIENTES)
    return len(filas), len(pendientes)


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
        alcances = {v.get("codigo"): v.get("alcance_marca") for v in variantes}
        for codigo_variante, regla in (t.get("compatibilidad_general") or {}).items():
            if regla not in COMPATIBILIDADES_GENERALES:
                informe.errores.append(
                    f"{codigo}/{codigo_variante}: compatibilidad general "
                    f"«{regla}» desconocida ({sorted(COMPATIBILIDADES_GENERALES)})."
                )
            if codigo_variante not in propias:
                informe.errores.append(
                    f"{codigo}: la compatibilidad general es de "
                    f"{codigo_variante}, que no es una de sus variantes."
                )
            elif alcances.get(codigo_variante) != "OTRAS_MARCAS":
                informe.errores.append(
                    f"{codigo}/{codigo_variante}: la compatibilidad general "
                    "es solo de una variante Multimarca (otras marcas)."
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
        informe.errores.append(f"Modelo repetido: {texto_clave(clave)}.")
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
    for grupo in posibles_duplicados(originales):
        informe.advertencias.append(
            "Posible registro repetido (difiere en mayusculas, espacios o "
            "barras): " + ", ".join(f"«{t}»" for t in grupo) + ". No se "
            "fusionan: revisar si son el mismo repuesto."
        )
    for fila in archivos.equivalencias:
        original = fila["descripcion_original"]
        estado = fila["estado"]
        if not original.strip():
            informe.errores.append("Equivalencia sin descripcion original.")
            continue
        insumo = fila.get("insumo_id", "")
        if insumo and not re.fullmatch(r"INS-\d{3,}", insumo):
            informe.errores.append(
                f"«{original}»: insumo_id {insumo!r} invalido (INS-NNN)."
            )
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


def _validar_pendientes(
    archivos: Archivos, informe: Informe, directorio: Path | None
) -> None:
    if directorio is None:
        return
    ruta = directorio / PENDIENTES
    if not ruta.exists():
        informe.errores.append(f"Falta {PENDIENTES}: correr «generar».")
        return
    if _csv(ruta, COLUMNAS_PENDIENTES) != [
        {c: f[c] for c in COLUMNAS_PENDIENTES}
        for f in generar_pendientes(archivos)
    ]:
        informe.errores.append(
            f"{PENDIENTES} no coincide con las equivalencias: correr «generar»."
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
            f"{texto_clave(clave[2])}."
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
    _validar_pendientes(archivos, informe, archivos.directorio)
    compat = archivos.compatibilidades or []
    vigentes = [
        f for f in archivos.equivalencias if f["estado"] != "DESCARTADA"
    ]

    def modelos_de(filas):
        return {
            (_clave(f["marca"]), _clave(nombre))
            for f in filas
            for nombre in f["modelos"].split(SEPARADOR_MODELOS)
            if _limpio(nombre)
        }

    por_modelo: dict[tuple, int] = {}
    for f in vigentes:
        for clave in {
            (_clave(f["marca"]), _clave(n))
            for n in f["modelos"].split(SEPARADOR_MODELOS)
            if _limpio(n)
        }:
            por_modelo[clave] = por_modelo.get(clave, 0) + 1
    por_marca: dict[str, int] = {}
    for f in archivos.equivalencias:
        marca = f["marca"] or "(sin marca)"
        por_marca[marca] = por_marca.get(marca, 0) + 1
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
        "equivalencias_por_marca": dict(sorted(por_marca.items())),
        "modelos_propuestos_unicos": len(modelos_de(vigentes)),
        "modelos_aprobados_unicos": len(
            modelos_de(
                [f for f in vigentes if f["estado"] == "APROBADA"]
            )
        ),
        # Un modelo cubierto por varios repuestos distintos (no se fusionan).
        "modelos_en_varios_registros": sum(
            1 for n in por_modelo.values() if n > 1
        ),
        "posibles_duplicados": len(
            posibles_duplicados(
                [f["descripcion_original"] for f in archivos.equivalencias]
            )
        ),
    }
    return informe


# --- Plan para el backend -----------------------------------------------------


def leer_vinculos(ruta: Path | None) -> list[dict]:
    """DEC-AJ-38: los Tipos existentes a reutilizar en un entorno, como
    ``{"vinculos": [{"clase", "variante", "tipo", ...}]}``. Sin archivo,
    ninguno (la carga crea cada Tipo + Variante, como antes)."""
    if ruta is None:
        return []
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    return [
        {"clase": v["clase"], "variante": v["variante"], "tipo": v["tipo"]}
        for v in datos.get("vinculos", [])
    ]


def validar_vinculos(
    archivos: Archivos, vinculos: list[dict], informe: Informe
) -> None:
    """Sin conexion: la combinacion tiene que estar en el catalogo y cada
    Tipo y cada combinacion, una sola vez. Que el Tipo exista y no este
    clasificado lo verifica la vista previa contra la base."""
    tipos = _tipos(archivos)
    for clave in _repetidos([(v["clase"], v["variante"]) for v in vinculos]):
        informe.errores.append(f"Vínculo repetido para {clave[0]}/{clave[1]}.")
    for tipo in _repetidos([v["tipo"] for v in vinculos]):
        informe.errores.append(f"El Tipo {tipo} se vincula dos veces.")
    for v in vinculos:
        tipo = tipos.get(v["clase"])
        if tipo is None or v["variante"] not in tipo.get("variantes", []):
            informe.errores.append(
                f"Vínculo {v['clase']}/{v['variante']} → {v['tipo']}: la "
                "combinación no está en el catálogo."
            )
    informe.cantidades["vinculos"] = len(vinculos)


def construir_plan(archivos: Archivos, vinculos: list[dict] | None = None) -> dict:
    """El ``PlanCarga`` que recibe ``/api/admin/repair-catalog/load``. La
    huella incluye los vinculos del entorno, si los hay."""
    huella = archivos.huella
    if vinculos:
        huella = hashlib.sha256(
            (huella + json.dumps(vinculos, sort_keys=True)).encode()
        ).hexdigest()
    return {
        "vinculos": list(vinculos or []),
        "huella": huella,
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
                # DEC-AJ-47: solo si el Tipo la declara (variante -> regla).
                **(
                    {"compatibilidad_general": dict(t["compatibilidad_general"])}
                    if t.get("compatibilidad_general")
                    else {}
                ),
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
    "ORI",
}
_MARCO = re.compile(r"\b([CS])\s*/\s*MARCO\b|\b(CON|SIN)\s+MARCO\b", re.I)
_RED = re.compile(r"^[45]G$", re.I)
# Numero de modelo del fabricante en una denominacion de Samsung (A325F):
# identifica el equipo, no es parte del nombre comercial.
_NUMERO_SAMSUNG = re.compile(r"^[A-Z]\d{3}[A-Z]{1,2}\d?$", re.I)


def _palabra(token: str) -> str:
    return token.upper() if any(c.isdigit() for c in token) else token.title()


def proponer(
    descripcion: str, *, tipo: str, variante: str, repuesto: str
) -> dict:
    """Una equivalencia PROPUESTA para una denominacion original (nunca
    aprobada): marca, modelos normalizados, numeros de modelo, calidad y
    marco (la variante del repuesto). La descripcion se conserva tal cual.
    Las que tienen marca desconocida, una red (4G/5G) sin numero de modelo
    que la aclare u otra duda quedan AMBIGUA."""
    original = descripcion.rstrip("\r\n")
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
    numeros: list[str] = []
    if marca == "Samsung":
        for parte in partes:
            for palabra in [p for p in parte if _NUMERO_SAMSUNG.match(p)]:
                numeros.append(palabra.upper())
                parte.remove(palabra)
        partes = [p for p in partes if p]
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
            if any(_RED.match(p) for p in palabras) and not numeros:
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
        "numeros_modelo": SEPARADOR_MODELOS.join(numeros),
        "tipo_repuesto": repuesto,
        "calidad": " ".join(calidad),
        "marco": marco,
        "estado": "AMBIGUA" if dudas else "REVISAR",
        "observacion": observacion,
        "insumo_id": "",
    }


COLUMNAS_ORIGEN = ("descripcion_original", "descripcion", "producto", "detalle")


def leer_origen(ruta: Path, columna: str | None = None) -> list[str]:
    """Las denominaciones de un listado de origen, sin modificarlas.

    TXT: una por linea. CSV o XLSX (primera hoja): la columna ``columna``,
    o la primera que se llame como en ``COLUMNAS_ORIGEN``, o la primera
    columna; la primera fila es el encabezado. Las vacias se omiten.
    """
    sufijo = ruta.suffix.lower()
    if sufijo == ".txt":
        return [
            linea
            for linea in ruta.read_text(encoding="utf-8-sig").splitlines()
            if linea.strip()
        ]
    if sufijo == ".csv":
        with ruta.open(encoding="utf-8-sig", newline="") as archivo:
            filas = [list(f) for f in csv.reader(archivo)]
    elif sufijo == ".xlsx":
        import openpyxl  # noqa: PLC0415

        libro = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
        hoja = libro.worksheets[0]
        filas = [
            ["" if v is None else str(v) for v in fila]
            for fila in hoja.iter_rows(values_only=True)
        ]
        libro.close()
    else:
        raise ValueError(f"Formato no admitido: {ruta.name} (TXT, CSV o XLSX)")
    if not filas:
        return []
    encabezado = [_clave(c) for c in filas[0]]
    buscadas = [_clave(columna)] if columna else list(COLUMNAS_ORIGEN)
    indice = next(
        (encabezado.index(c) for c in buscadas if c in encabezado), None
    )
    if indice is None:
        if columna:
            raise ValueError(f"{ruta.name}: no hay una columna «{columna}».")
        indice = 0
    return [
        f[indice] for f in filas[1:] if len(f) > indice and f[indice].strip()
    ]


def procesar_origen(
    archivos: Archivos,
    descripciones: list[str],
    *,
    tipo: str,
    variante: str,
    repuesto: str,
) -> dict:
    """Propone una equivalencia por cada denominacion que no estaba (exacta)
    y resume: procesadas, nuevas, repetidas exactas (en el listado o ya
    cargadas), posibles duplicados y cantidades por marca y por estado."""
    ya = {f["descripcion_original"] for f in archivos.equivalencias}
    nuevas: list[dict] = []
    repetidas_listado = repetidas_existentes = 0
    vistas: set[str] = set()
    for descripcion in descripciones:
        if descripcion in vistas:
            repetidas_listado += 1
            continue
        vistas.add(descripcion)
        if descripcion in ya:
            repetidas_existentes += 1
            continue
        nuevas.append(
            proponer(descripcion, tipo=tipo, variante=variante, repuesto=repuesto)
        )
    todas = [f["descripcion_original"] for f in archivos.equivalencias] + [
        f["descripcion_original"] for f in nuevas
    ]
    grupos = posibles_duplicados(todas)
    for fila in nuevas:
        for grupo in grupos:
            if fila["descripcion_original"] in grupo:
                otros = [t for t in grupo if t != fila["descripcion_original"]]
                fila["observacion"] += (
                    " Posible duplicado de "
                    + ", ".join(f"«{t}»" for t in otros)
                    + ": no se fusiona."
                )
    por_marca: dict[str, int] = {}
    por_estado: dict[str, int] = {}
    for fila in nuevas:
        marca = fila["marca"] or "(sin marca)"
        por_marca[marca] = por_marca.get(marca, 0) + 1
        por_estado[fila["estado"]] = por_estado.get(fila["estado"], 0) + 1
    modelos = {
        (_clave(f["marca"]), _clave(n))
        for f in nuevas
        for n in f["modelos"].split(SEPARADOR_MODELOS)
        if _limpio(n)
    }
    return {
        "nuevas": nuevas,
        "resumen": {
            "procesadas": len(descripciones),
            "propuestas_nuevas": len(nuevas),
            "repetidas_en_el_listado": repetidas_listado,
            "ya_estaban": repetidas_existentes,
            "posibles_duplicados": len(grupos),
            "por_marca": dict(sorted(por_marca.items())),
            "por_estado": dict(sorted(por_estado.items())),
            "modelos_propuestos_unicos": len(modelos),
        },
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


def _inventario_uat1(args) -> int:
    """Solo lectura (scripts/inicializacion_uat.py, inventario_uat1)."""
    from scripts import carga_entorno as ce
    from scripts import inicializacion_uat as iu

    try:
        entorno = ce.entorno_permitido(args.entorno, ce.leer_entornos())
        if not entorno.solo_lectura and entorno.remoto:
            raise ce.Rechazo(
                "En un entorno remoto el inventario va con el de solo lectura "
                "(uat-lectura)."
            )
        url = ce.url_del_entorno()
        print(f"Entorno: {entorno.nombre} — {entorno.descripcion}")
        print(f"Destino: {ce.describir(url)}")
        r = iu.inventario_uat1(entorno, url)
    except ce.Rechazo as error:
        print(f"Rechazado: {error}", file=sys.stderr)
        return 2
    m = r["migraciones"] or {}
    print(f"Migraciones: {m.get('cantidad')} (última {m.get('ultima')}); tablas: {r['tablas']}")
    print(f"Órdenes: {len(r['ordenes'])} ({', '.join(r['ordenes']) or '—'})")
    print("Se eliminarían:")
    for tabla, cantidad in r["eliminar"].items():
        print(f"  {tabla}: {cantidad} (quedan {r['conservar'][tabla]})")
    print("Tipos de Reparación:")
    for tipo in r["tipos"]:
        print(f"  {tipo['codigo']} {tipo['nombre']} [{'activo' if tipo['activo'] else 'inactivo'}] → {tipo['destino']}")
    print(
        f"Categorías: {r['categorias']}; variantes: {r['variantes']}; modelos: {r['modelos']}; "
        f"Clientes: {r['clientes']}; usuarios: {len(r['usuarios'])}"
    )
    print(f"Insumos: {r['insumos']}")
    print(f"Ventas: {r['ventas']}; Productos RT: {r['productos_rt']}; equivalencias: {r['equivalencias_modelo']}")
    print(f"Archivos: {r['archivos']}; verificar_integridad(): {r['integridad']}")
    escenarios = r["candidatos_escenarios"]
    if escenarios is None:
        print("Escenarios B y D: después de migrar y sincronizar Productos RT.")
    else:
        print(f"Escenario B ({escenarios['total_b']}): " + ", ".join(f"{x['producto']} {x['modelo']} → {x['modelo_tecnico']}" for x in escenarios["b"]))
        print(f"Escenario D ({escenarios['total_d']}): " + ", ".join(f"{x['producto']} {x['modelo']} ({x['equivalencia']})" for x in escenarios["d"]))
    print("Bloqueos: " + ("; ".join(r["bloqueos"]) or "ninguno"))
    _guardar(args.informe, r)
    return 0


def _entorno(args, directorio: Path) -> int:
    """``inventario`` y ``cargar-base`` (scripts/carga_entorno.py)."""
    from app.repositories.exceptions import RepositoryError
    from app.services.exceptions import DomainError
    from scripts import carga_entorno as ce

    try:
        entorno = ce.entorno_permitido(args.entorno, ce.leer_entornos())
        url = ce.url_del_entorno()
        archivos = leer(directorio)
        print(f"Entorno: {entorno.nombre} — {entorno.descripcion}")
        print(f"Destino: {ce.describir(url)}")
        if args.comando == "inventario":
            resultado = ce.inventario(entorno, url, archivos)
            print(f"Migraciones: {resultado['migraciones']}; Órdenes: {resultado['ordenes']}; Tipos: {len(resultado['tipos'])}; modelos: {len(resultado['modelos'])}")
            for fila in resultado["analisis"]:
                candidatos = ", ".join(f"{c['clase']}/{c['variante']}" for c in fila["candidatos"]) or "—"
                print(f"  [{fila['estado']}] {fila['codigo']} {fila['nombre']} → {candidatos}")
                for conflicto in fila["conflictos"]:
                    print(f"      - {conflicto}")
            if args.propuesta:
                _guardar(args.propuesta, ce.propuesta_de_vinculos(entorno, resultado["analisis"]))
                print("Propuesta SIN aprobar: revisarla y agregarle «aprobacion» antes de usarla.")
            _guardar(args.informe, resultado)
            return 0
        resultado = ce.cargar_base(
            entorno,
            url,
            archivos=archivos,
            usuario=args.usuario,
            vinculos=Path(args.vinculos) if args.vinculos else None,
            aplicar=args.aplicar,
            huella=args.huella,
            autorizacion=args.autorizacion,
            respaldo=args.respaldo,
        )
    except ce.Rechazo as error:
        print(f"RECHAZADO: {error}", file=sys.stderr)
        return 2
    except (DomainError, RepositoryError) as error:
        print(f"ERROR (no se aplicó nada): {error}", file=sys.stderr)
        return 1
    previa = resultado["vista_previa"]
    print(json.dumps({k: previa[k] for k in ("variantes", "clases", "tipos_variante", "modelos", "compatibilidades")}, ensure_ascii=False))
    for titulo in ("vinculos", "advertencias", "errores"):
        print(f"{titulo}: {len(previa[titulo])}")
        for linea in previa[titulo]:
            print(f"  - {linea}")
    print(f"Huella de la vista previa: {resultado['huella_vista_previa']}")
    _guardar(args.informe, resultado)
    if "carga" not in resultado:
        print(
            "No se aplicó nada. Para aplicar, con la autorización explícita: "
            f"--aplicar --huella {resultado['huella_vista_previa']} --autorizacion <referencia>"
            + (" --respaldo <copia previa>" if entorno.exige_respaldo else "")
        )
        return 1 if previa["errores"] else 0
    carga = resultado["carga"]
    print(("Aplicada: carga " + str(carga["carga_id"])) if carga["aplicada"] else "Sin cambios: no se registró otra carga.")
    verificacion = resultado["verificacion"]
    print(f"Verificación posterior: {'CORRECTA' if verificacion['correcta'] else 'CON DIFERENCIAS'} {json.dumps(verificacion, ensure_ascii=False)}")
    return 0 if verificacion["correcta"] else 1


def _depurar(args) -> int:
    """``depurar-tipos`` (VAL-35, scripts/carga_entorno.py)."""
    from scripts import carga_entorno as ce

    try:
        entorno = ce.entorno_permitido(args.entorno, ce.leer_entornos())
        url = ce.url_del_entorno()
        print(f"Entorno: {entorno.nombre} — {entorno.descripcion}")
        print(f"Destino: {ce.describir(url)}")
        resultado = ce.depurar_tipos(
            entorno,
            url,
            codigos=args.tipos,
            usuario=args.usuario,
            aplicar=args.aplicar,
            huella=args.huella,
            autorizacion=args.autorizacion,
            respaldo=args.respaldo,
        )
    except ce.Rechazo as error:
        print(f"RECHAZADO: {error}", file=sys.stderr)
        return 2
    except Exception as error:  # psycopg: la transaccion ya se revirtio
        print(f"ERROR (no se aplicó nada): {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    for tipo in resultado["diagnostico"]:
        print(f"  [{tipo['estado']}] {tipo['codigo']} {tipo.get('nombre', '')}")
        for clave in ("configuracion", "historial"):
            if tipo.get(clave):
                print(f"      {clave}: {json.dumps(tipo[clave], ensure_ascii=False)}")
        for motivo in tipo.get("motivos", []):
            print(f"      - {motivo}")
    print(f"Huella de la vista previa: {resultado['huella_vista_previa']}")
    _guardar(args.informe, resultado)
    if "depuracion" not in resultado:
        if resultado["por_estado"]["BLOQUEADO"]:
            print("Hay Tipos BLOQUEADOS: así no se puede aplicar (no se eliminaría ninguno).")
            return 1
        print(
            "No se eliminó nada. Para aplicar, con la autorización explícita: "
            f"--aplicar --huella {resultado['huella_vista_previa']} --autorizacion <referencia>"
            + (" --respaldo <copia previa>" if entorno.exige_respaldo else "")
        )
        return 0
    depuracion = resultado["depuracion"]
    print(("Eliminados: " + ", ".join(depuracion["eliminados"])) if depuracion["aplicada"] else "Sin cambios: ninguno existía.")
    verificacion = resultado["verificacion"]
    print(f"Verificación posterior: {'CORRECTA' if verificacion['correcta'] else 'CON DIFERENCIAS'} {json.dumps(verificacion, ensure_ascii=False)}")
    return 0 if verificacion["correcta"] else 1


def _inicializar(args, directorio: Path) -> int:
    """``inicializar-uat`` (DEC-AJ-44, scripts/inicializacion_uat.py)."""
    from scripts import carga_entorno as ce
    from scripts import inicializacion_uat as ini

    try:
        entorno = ce.entorno_permitido(args.entorno, ce.leer_entornos())
        url = ce.url_del_entorno()
        print(f"Entorno: {entorno.nombre} — {entorno.descripcion}")
        print(f"Destino: {ce.describir(url)}")
        resultado = ini.inicializar(
            entorno,
            url,
            usuario=args.usuario,
            clientes_de_prueba=args.clientes_de_prueba,
            ordenes_descartables=args.ordenes_descartables,
            conservar_ordenes=args.conservar_ordenes,
            aplicar=args.aplicar,
            huella=args.huella,
            autorizacion=args.autorizacion,
            respaldo=args.respaldo,
            archivos=leer(directorio),
        )
    except ce.Rechazo as error:
        print(f"RECHAZADO: {error}", file=sys.stderr)
        return 2
    except Exception as error:  # psycopg: la transaccion ya se revirtio
        print(f"ERROR (no se aplicó nada): {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    informe = resultado["informe"]
    print(f"Órdenes a eliminar: {informe['ordenes']['cantidad']}")
    print(f"Filas a eliminar por tabla: {json.dumps(informe['eliminadas'], ensure_ascii=False)}")
    print(f"Stock que vuelve al libro: {json.dumps(informe['stock'], ensure_ascii=False)}")
    for tipo in informe["tipos_heredados"]:
        print(f"  [{tipo['estado']}] {tipo['codigo']} {tipo.get('nombre', '')}")
    previa = informe["catalogo"]["vista_previa"]
    print("Catálogo: " + json.dumps({k: previa[k] for k in ("clases", "variantes", "tipos_variante", "modelos", "compatibilidades", "compatibilidad_general")}, ensure_ascii=False))
    archivos = informe["archivos_sin_orden"]
    print(f"Archivos del almacenamiento que quedan sin Orden (se borran por nombre, aparte): {len(archivos['fotos'])} fotos y {len(archivos['documentos'])} PDF; la lista, en el informe.")
    print(f"Huella de la vista previa: {resultado['huella']}")
    _guardar(args.informe, resultado)
    if informe["bloqueados"]:
        print("Hay Tipos heredados BLOQUEADOS: no se puede aplicar.")
        return 1
    if not resultado.get("aplicada"):
        if informe["sin_cambios"]:
            print("Sin cambios: el entorno ya está inicializado.")
            return 0
        print(
            "No se aplicó nada. Para aplicar, con la autorización explícita: "
            f"--ordenes-descartables {informe['ordenes']['cantidad']} --aplicar --huella {resultado['huella']} "
            "--autorizacion <referencia>" + (" --respaldo <respaldo verificado>" if entorno.exige_respaldo else "")
        )
        return 0
    verificacion = resultado["verificacion"]
    print(f"Verificación: {'CORRECTA' if verificacion['correcta'] else 'CON DIFERENCIAS'} {json.dumps(verificacion['catalogo'], ensure_ascii=False)}")
    print(f"Repetida: {'sin cambios' if resultado.get('repeticion_sin_cambios') else 'CON CAMBIOS'}")
    return 0 if verificacion["correcta"] and resultado.get("repeticion_sin_cambios") else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", default=str(DIRECTORIO))
    sub = parser.add_subparsers(dest="comando", required=True)
    v = sub.add_parser("validar")
    v.add_argument("--informe")
    v.add_argument("--vinculos", help="Tipos existentes a reutilizar (JSON).")
    sub.add_parser("generar")
    p = sub.add_parser("proponer")
    p.add_argument(
        "origen", help="Listado de origen: TXT (una por linea), CSV o XLSX."
    )
    p.add_argument("--columna", help="Columna de la descripcion (CSV o XLSX).")
    p.add_argument("--tipo", required=True)
    p.add_argument("--variante", required=True)
    p.add_argument("--repuesto", required=True)
    p.add_argument("--escribir", action="store_true")
    c = sub.add_parser("cargar")
    c.add_argument("--api", default="http://127.0.0.1:8000")
    c.add_argument("--usuario")
    c.add_argument("--aplicar", action="store_true")
    c.add_argument("--informe")
    c.add_argument("--vinculos", help="Tipos existentes a reutilizar (JSON).")
    i = sub.add_parser("inventario", help="Solo lectura: Tipos del entorno y su conciliación.")
    i.add_argument("--entorno", required=True)
    i.add_argument("--informe")
    i.add_argument("--propuesta", help="Escribe una propuesta de vínculos SIN aprobar.")
    b = sub.add_parser("cargar-base", help="Carga aislada en un entorno permitido, sin HTTP.")
    b.add_argument("--entorno", required=True)
    b.add_argument("--usuario", required=True, help="Código de un usuario de Administración del entorno.")
    b.add_argument("--vinculos", help="Archivo de vínculos APROBADO del mismo entorno.")
    b.add_argument("--aplicar", action="store_true")
    b.add_argument("--huella", help="Huella de la vista previa autorizada.")
    b.add_argument("--autorizacion", help="Referencia de la autorización explícita.")
    b.add_argument("--respaldo", help="Copia previa (obligatoria donde el entorno lo exige).")
    b.add_argument("--informe")
    d = sub.add_parser("depurar-tipos", help="VAL-35: elimina Tipos heredados sin historial, en un entorno permitido.")
    d.add_argument("--entorno", required=True)
    d.add_argument("--usuario", required=True, help="Código de un usuario de Administración del entorno.")
    d.add_argument("--tipos", nargs="+", required=True, help="Códigos TR del entorno (se verifican por nombre en la vista previa).")
    d.add_argument("--aplicar", action="store_true")
    d.add_argument("--huella", help="Huella de la vista previa autorizada.")
    d.add_argument("--autorizacion", help="Referencia de la autorización explícita.")
    d.add_argument("--respaldo", help="Copia previa (obligatoria donde el entorno lo exige).")
    d.add_argument("--informe")
    iu = sub.add_parser(
        "inventario-uat1",
        help="Solo lectura: lo que la inicialización de UAT 1 eliminaría y conservaría.",
    )
    iu.add_argument("--entorno", required=True)
    iu.add_argument("--informe")
    n = sub.add_parser("inicializar-uat", help="DEC-AJ-44: UAT 1 sin Órdenes anteriores ni Tipos heredados, con el catálogo aprobado.")
    n.add_argument("--entorno", required=True)
    n.add_argument("--usuario", required=True, help="Código de un usuario de Administración del entorno.")
    n.add_argument("--clientes-de-prueba", nargs="*", default=[], help="Códigos de Clientes de prueba aprobados para eliminar (por defecto, ninguno).")
    n.add_argument("--conservar-ordenes", nargs="*", default=[], help="Códigos de Órdenes que se conservan con todo lo suyo (por defecto, ninguna). --ordenes-descartables cuenta las demás.")
    n.add_argument("--ordenes-descartables", type=int, help="Cantidad de Órdenes confirmadas como descartables.")
    n.add_argument("--aplicar", action="store_true")
    n.add_argument("--huella", help="Huella de la vista previa autorizada.")
    n.add_argument("--autorizacion", help="Referencia de la autorización explícita.")
    n.add_argument("--respaldo", help="Respaldo completo verificado (obligatorio donde el entorno lo exige).")
    n.add_argument("--informe")
    args = parser.parse_args(argv)
    directorio = Path(args.dir)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if args.comando == "generar":
        filas, pendientes = generar_archivos(directorio)
        print(f"{COMPATIBILIDADES}: {filas} filas.")
        print(f"{PENDIENTES}: {pendientes} filas.")
        return 0

    if args.comando == "proponer":
        archivos = leer(directorio)
        resultado = procesar_origen(
            archivos,
            leer_origen(Path(args.origen), args.columna),
            tipo=args.tipo,
            variante=args.variante,
            repuesto=args.repuesto,
        )
        for fila in resultado["nuevas"]:
            print(
                f"[{fila['estado']}] {fila['descripcion_original']} -> "
                f"{fila['marca'] or '?'}: {fila['modelos']}"
                + (f" ({fila['numeros_modelo']})" if fila["numeros_modelo"] else "")
            )
        print(json.dumps(resultado["resumen"], ensure_ascii=False, indent=2))
        if args.escribir and resultado["nuevas"]:
            escribir_csv(
                directorio / EQUIVALENCIAS,
                archivos.equivalencias + resultado["nuevas"],
                COLUMNAS_EQUIVALENCIAS,
            )
            print(
                f"Agregadas a {EQUIVALENCIAS} (estado REVISAR o AMBIGUA). "
                "Revisar, aprobar a mano y correr «generar»."
            )
        return 0

    if args.comando == "inventario-uat1":
        return _inventario_uat1(args)
    if args.comando in ("inventario", "cargar-base"):
        return _entorno(args, directorio)

    if args.comando == "depurar-tipos":
        return _depurar(args)

    if args.comando == "inicializar-uat":
        return _inicializar(args, directorio)

    archivos = leer(directorio)
    informe = validar(archivos)
    vinculos = leer_vinculos(getattr(args, "vinculos", None))
    if vinculos:
        validar_vinculos(archivos, vinculos, informe)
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
        cuerpo = {
            "usuario_id": usuario,
            "plan": construir_plan(archivos, vinculos),
        }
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
