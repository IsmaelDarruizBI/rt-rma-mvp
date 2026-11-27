# ruff: noqa: E501  (textos y mensajes largos)
"""Conciliacion de modelos con el catalogo maestro (diagnostico, sin E/S
sobre la base).

Desde ``app/backend``::

    python -m scripts.conciliar_modelos [--maestro ARCHIVO.json] \\
        [--tipo-producto EXPORT.csv] [--salida ARCHIVO.csv]

El catalogo maestro de modelos tecnicos es ``modelo_equipo`` (``MOD-…``).
Por defecto se lee su carga inicial versionada (``app/datos/modelos_equipo.json``);
con ``--maestro`` se usa otro estado del maestro, en el formato de ese
archivo o en el de ``GET /api/admin/device-models`` (``{"modelos": [...]}``).

Concilia contra el maestro:

- los modelos del catalogo de reparaciones (``catalogo_reparaciones/modelos.csv``);
- los modelos del propio maestro (posibles duplicados entre si y los que
  no tienen compatibilidades de reparacion);
- con ``--tipo-producto``, una exportacion de ``TipoProducto`` de Ventas
  (el modelo tecnico sale de ``tp_number`` y ``tp_promaxness``; capacidad y
  color no identifican el modelo).

Cada fila dice la accion propuesta: REUTILIZAR (un unico equivalente),
CREAR (ninguno) o REVISAR (varios equivalentes, uno ambiguo o datos de
mas). Nunca fusiona ni crea nada: solo escribe el CSV de conciliacion.

La equivalencia no es una comparacion de texto exacta: ``tokens_modelo``
quita la marca y la serie (iPhone, Galaxy, Moto), las mayusculas, los
acentos y la capacidad, separa letras de numeros y trata «+» como «Plus»
(«IPHONE 15 PRO» = «Iphone 15Pro» = «iPhone 15» + «Pro»). Pero distingue
iPhone 15 de 15 Plus, 15 Pro de 15 Pro Max y A14 4G de A14 5G: los
tokens tienen que ser exactamente los mismos.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
MAESTRO = RAIZ / "app" / "datos" / "modelos_equipo.json"
CATALOGO = RAIZ / "app" / "datos" / "catalogo_reparaciones"
SALIDA = CATALOGO / "conciliacion_modelos.csv"
LF = "\n"

COLUMNAS = (
    "fuente",
    "id_actual",
    "denominacion_original",
    "marca",
    "nombre_normalizado",
    "modelo_equivalente_id",
    "accion",
    "motivo",
)
REUTILIZAR, CREAR, REVISAR = "REUTILIZAR", "CREAR", "REVISAR"

# Prefijos de serie que no distinguen el modelo («iPhone 15» = «15»).
SERIES = {
    "apple": ("apple", "iphone"),
    "samsung": ("samsung", "sam", "galaxy"),
    "motorola": ("motorola", "moto"),
    "xiaomi": ("xiaomi",),
    "lg": ("lg",),
}
# Marca de cada categoria de Ventas (la tabla no tiene marca).
MARCA_DE_CATEGORIA = {"iphone": "Apple"}
_CAPACIDAD = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:gb|tb)\b")
_SEPARADOS = {"promax": "pro max", "+": " plus "}


def _sin_acentos(texto: str) -> str:
    return "".join(
        c
        for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )


def tokens_modelo(marca: str, modelo: str, variante: str | None = None) -> tuple[str, ...]:
    """La clave de equivalencia de un modelo (ver el modulo)."""
    texto = _sin_acentos(f"{modelo} {variante or ''}").casefold()
    for junto, separado in _SEPARADOS.items():
        texto = texto.replace(junto, separado)
    texto = _CAPACIDAD.sub(" ", texto)
    tokens = re.findall(r"[a-z]+|\d+", texto)
    series = SERIES.get(_sin_acentos(marca).strip().casefold(), ())
    while tokens and tokens[0] in series:
        tokens.pop(0)
    return tuple(tokens)


@dataclass(frozen=True)
class Maestro:
    id: str
    marca: str
    modelo: str
    variante: str | None
    activo: bool

    @property
    def nombre(self) -> str:
        return " ".join(p for p in (self.marca, self.modelo, self.variante) if p)

    @property
    def tokens(self) -> tuple[str, ...]:
        return tokens_modelo(self.marca, self.modelo, self.variante)


def leer_maestro(ruta: Path = MAESTRO) -> list[Maestro]:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if isinstance(datos, dict):
        datos = datos.get("modelos", [])
    return [
        Maestro(
            id=m["id"],
            marca=m["marca"],
            modelo=m["modelo"],
            variante=m.get("variante") or None,
            activo=m.get("activo", True),
        )
        for m in datos
    ]


def _misma_marca(a: str, b: str) -> bool:
    return _sin_acentos(a).strip().casefold() == _sin_acentos(b).strip().casefold()


def conciliar_uno(
    marca: str, modelo: str, variante: str | None, maestro: Iterable[Maestro]
) -> tuple[str, str, str]:
    """(accion, id equivalente o «», motivo) de un modelo contra el maestro."""
    propios = [m for m in maestro if _misma_marca(m.marca, marca)]
    tokens = tokens_modelo(marca, modelo, variante)
    if not tokens:
        return REVISAR, "", "Sin modelo reconocible."
    exactos = [m for m in propios if m.tokens == tokens]
    if len(exactos) == 1:
        unico = exactos[0]
        # «Mismo modelo» solo con el mismo texto (salvo espacios); si
        # cambian mayusculas, acentos o la forma, es una equivalencia.
        literal = (
            f"{modelo} {variante or ''}".split()
            == f"{unico.modelo} {unico.variante or ''}".split()
        )
        motivo = (
            "Mismo modelo."
            if literal
            else f"Equivalente normalizado de «{unico.nombre}»."
        )
        if not unico.activo:
            motivo += " El modelo del maestro está inactivo: no se reactiva solo."
        return REUTILIZAR, unico.id, motivo
    if len(exactos) > 1:
        return (
            REVISAR,
            "",
            "El maestro tiene varios equivalentes: "
            + ", ".join(f"{m.id} «{m.nombre}»" for m in exactos)
            + ". No se fusionan solos.",
        )
    mas_especificos = [
        m for m in propios if m.tokens[: len(tokens)] == tokens
    ]
    if mas_especificos:
        return (
            REVISAR,
            "",
            "Ambiguo: puede ser "
            + " o ".join(f"{m.id} «{m.nombre}»" for m in mas_especificos)
            + ".",
        )
    menos_especificos = sorted(
        (m for m in propios if tokens[: len(m.tokens)] == m.tokens),
        key=lambda m: -len(m.tokens),
    )
    if menos_especificos:
        return (
            REVISAR,
            menos_especificos[0].id,
            f"Posible {menos_especificos[0].id} «{menos_especificos[0].nombre}»: "
            "la denominación tiene datos de más (color, variante u otro).",
        )
    return CREAR, "", "No hay un equivalente en el maestro."


def _normalizado(marca: str, modelo: str, variante: str | None) -> str:
    return " ".join(p for p in (marca, modelo, variante) if p)


def filas_catalogo_reparaciones(maestro: list[Maestro], ruta: Path) -> list[dict]:
    with ruta.open(encoding="utf-8", newline="") as archivo:
        modelos = list(csv.DictReader(archivo))
    filas = []
    for m in modelos:
        # Se concilia la denominacion tal como se pidio («iPhone XR»); la
        # normalizacion del archivo (modelo y variante) tiene que llevar al
        # mismo modelo del maestro.
        original = m["denominacion"] or _normalizado(m["marca"], m["modelo"], m["variante"])
        accion, equivalente, motivo = conciliar_uno(m["marca"], original, None, maestro)
        control = conciliar_uno(m["marca"], m["modelo"], m["variante"] or None, maestro)
        if accion == REUTILIZAR and control[:2] != (REUTILIZAR, equivalente):
            accion, equivalente, motivo = (
                REVISAR,
                "",
                f"La denominación lleva a {equivalente} pero modelo y variante del archivo no: corregir modelos.csv.",
            )
        filas.append(
            {
                "fuente": "CATALOGO_REPARACIONES",
                "id_actual": "",
                "denominacion_original": m["denominacion"] or _normalizado(m["marca"], m["modelo"], m["variante"]),
                "marca": m["marca"],
                "nombre_normalizado": _normalizado(m["marca"], m["modelo"], m["variante"] or None),
                "modelo_equivalente_id": equivalente,
                "accion": accion,
                "motivo": motivo,
            }
        )
    return filas


def filas_maestro(maestro: list[Maestro], usados: set[str]) -> list[dict]:
    """Los modelos del maestro: duplicados entre si y sin compatibilidades."""
    filas = []
    for m in maestro:
        iguales = [o for o in maestro if o.id != m.id and _misma_marca(o.marca, m.marca) and o.tokens == m.tokens]
        if iguales:
            accion, motivo = REVISAR, "Posible duplicado en el maestro: " + ", ".join(f"{o.id} «{o.nombre}»" for o in iguales) + "."
        elif m.id in usados:
            accion, motivo = REUTILIZAR, "Modelo del maestro usado por el catálogo de reparaciones."
        else:
            accion, motivo = REVISAR, "Modelo del maestro fuera del catálogo inicial de reparaciones: sin compatibilidades (decidir si se agregan)."
        if not m.activo:
            motivo += " Inactivo."
        filas.append(
            {
                "fuente": "MAESTRO_MODELO_EQUIPO",
                "id_actual": m.id,
                "denominacion_original": m.nombre,
                "marca": m.marca,
                "nombre_normalizado": m.nombre,
                "modelo_equivalente_id": m.id,
                "accion": accion,
                "motivo": motivo,
            }
        )
    return filas


def modelo_de_tipo_producto(fila: dict) -> tuple[str, str, str | None] | None:
    """(marca, modelo, variante) de un TipoProducto de Ventas, o None.

    Misma regla que generó el maestro (``scripts/generar_modelos_equipo``):
    «iPhone {tp_number}» y la variante ``tp_promaxness`` («Nada»: la
    estándar; «e» va en el nombre: «iPhone 16e»).
    """
    marca = MARCA_DE_CATEGORIA.get((fila.get("tp_categoria") or "").strip().casefold())
    numero = (fila.get("tp_number") or "").strip()
    if not marca or not numero:
        return None
    variante = (fila.get("tp_promaxness") or "").strip()
    if not variante or variante.casefold() == "nada":
        variante = None
    modelo = f"iPhone {numero}"
    if variante and variante.casefold() == "e":
        return marca, f"{modelo}e", None
    return marca, modelo, variante


def filas_tipo_producto(maestro: list[Maestro], ruta: Path) -> list[dict]:
    """Una fila por modelo de una exportacion de TipoProducto (los
    productos comerciales de un mismo modelo se agrupan: capacidad y color
    no cuentan). Lee solo las columnas de identificacion."""
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        tipos = list(csv.DictReader(archivo))
    grupos: dict[tuple, list[dict]] = {}
    sin_modelo = []
    for t in tipos:
        if (t.get("tp_generator") or "").strip().casefold() in ("true", "yes", "si", "1"):
            continue
        resultado = modelo_de_tipo_producto(t)
        if resultado is None:
            sin_modelo.append(t)
            continue
        grupos.setdefault(resultado, []).append(t)
    filas = []
    for (marca, modelo, variante), productos in sorted(
        grupos.items(), key=lambda par: tuple(p or "" for p in par[0])
    ):
        accion, equivalente, motivo = conciliar_uno(marca, modelo, variante, maestro)
        filas.append(
            {
                "fuente": "VENTAS_TIPO_PRODUCTO",
                "id_actual": "|".join(sorted(p["tp_id"] for p in productos)),
                "denominacion_original": " | ".join(sorted({p.get("tp_modelo", "") for p in productos})),
                "marca": marca,
                "nombre_normalizado": _normalizado(marca, modelo, variante),
                "modelo_equivalente_id": equivalente,
                "accion": accion,
                "motivo": f"{len(productos)} productos comerciales. {motivo}",
            }
        )
    for t in sin_modelo:
        filas.append(
            {
                "fuente": "VENTAS_TIPO_PRODUCTO",
                "id_actual": t.get("tp_id", ""),
                "denominacion_original": t.get("tp_modelo", ""),
                "marca": "",
                "nombre_normalizado": "",
                "modelo_equivalente_id": "",
                "accion": REVISAR,
                "motivo": "Sin marca conocida o sin tp_number: no se deduce el modelo técnico.",
            }
        )
    return filas


def conciliar(
    maestro: list[Maestro],
    catalogo: Path = CATALOGO / "modelos.csv",
    tipo_producto: Path | None = None,
) -> list[dict]:
    filas = filas_catalogo_reparaciones(maestro, catalogo)
    usados = {f["modelo_equivalente_id"] for f in filas if f["accion"] == REUTILIZAR}
    filas += filas_maestro(maestro, usados)
    if tipo_producto is not None:
        filas += filas_tipo_producto(maestro, tipo_producto)
    return filas


def resumen(filas: list[dict]) -> dict:
    cuenta: dict[str, dict[str, int]] = {}
    for f in filas:
        por_fuente = cuenta.setdefault(f["fuente"], {})
        por_fuente[f["accion"]] = por_fuente.get(f["accion"], 0) + 1
    return cuenta


def escribir(filas: list[dict], ruta: Path) -> None:
    salida = io.StringIO()
    escritor = csv.DictWriter(salida, fieldnames=COLUMNAS, lineterminator=LF)
    escritor.writeheader()
    escritor.writerows(filas)
    ruta.write_text(salida.getvalue(), encoding="utf-8", newline=LF)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--maestro", default=str(MAESTRO))
    parser.add_argument("--catalogo", default=str(CATALOGO / "modelos.csv"))
    parser.add_argument("--tipo-producto")
    parser.add_argument("--salida", default=str(SALIDA))
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    filas = conciliar(
        leer_maestro(Path(args.maestro)),
        Path(args.catalogo),
        Path(args.tipo_producto) if args.tipo_producto else None,
    )
    escribir(filas, Path(args.salida))
    print(json.dumps(resumen(filas), ensure_ascii=False, indent=2))
    for f in filas:
        if f["accion"] != REUTILIZAR:
            print(f"[{f['accion']}] {f['fuente']} {f['id_actual']} «{f['denominacion_original']}»: {f['motivo']}")
    print(f"Conciliación: {args.salida} ({len(filas)} filas).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
