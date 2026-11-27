"""Equivalencia de modelos con el catalogo maestro ``modelo_equipo``
(DEC-AJ-35). Unica regla, sin E/S: la usan la conciliacion
(``scripts/conciliar_modelos``), el alta y la edicion de modelos en
Configuracion, la carga del catalogo de reparaciones y las equivalencias
de los productos comerciales de Ventas (DEC-AJ-36).

``tokens_modelo`` no compara texto exacto: quita la marca y la serie
(iPhone, Galaxy, Moto), las mayusculas, los acentos y la capacidad, separa
letras de numeros y trata «+» como «Plus» y «ProMax» como «Pro Max». Asi
«IPHONE 15 PRO», «Iphone 15Pro» e «iPhone 15» + «Pro» son el mismo modelo.
Pero los tokens tienen que coincidir EXACTAMENTE: iPhone 15 no es 15 Plus,
15 Pro no es 15 Pro Max, 16 no es 16e y A14 4G no es A14 5G.

``resolver`` nunca fusiona ni crea: con un unico equivalente activo
aprueba; con varios, con uno menos o mas especifico o con uno inactivo, la
equivalencia queda para revisar; sin ninguno, pendiente (el modelo se da
de alta por el procedimiento de Configuracion).
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Protocol, TypeVar

from app.domain.models import EstadoEquivalencia

# Prefijos de serie que no distinguen el modelo («iPhone 15» = «15»).
SERIES = {
    "apple": ("apple", "iphone"),
    "samsung": ("samsung", "sam", "galaxy"),
    "motorola": ("motorola", "moto"),
    "xiaomi": ("xiaomi",),
    "lg": ("lg",),
}
_CAPACIDAD = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:gb|tb)\b")
_SEPARADOS = {"promax": "pro max", "+": " plus "}


def _sin_acentos(texto: str) -> str:
    return "".join(
        c
        for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )


def clave_marca(marca: str | None) -> str:
    return " ".join(_sin_acentos(marca or "").casefold().split())


def misma_marca(a: str | None, b: str | None) -> bool:
    return clave_marca(a) == clave_marca(b)


def tokens_modelo(
    marca: str | None, modelo: str | None, variante: str | None = None
) -> tuple[str, ...]:
    """La clave de equivalencia de un modelo (ver el modulo)."""
    texto = _sin_acentos(f"{modelo or ''} {variante or ''}").casefold()
    for junto, separado in _SEPARADOS.items():
        texto = texto.replace(junto, separado)
    texto = _CAPACIDAD.sub(" ", texto)
    tokens = re.findall(r"[a-z]+|\d+", texto)
    series = SERIES.get(clave_marca(marca), ())
    while tokens and tokens[0] in series:
        tokens.pop(0)
    return tuple(tokens)


class ModeloComparable(Protocol):
    @property
    def marca(self) -> str: ...

    @property
    def modelo(self) -> str: ...

    @property
    def variante(self) -> str | None: ...


M = TypeVar("M", bound=ModeloComparable)


def tokens_de(modelo: ModeloComparable) -> tuple[str, ...]:
    return tokens_modelo(modelo.marca, modelo.modelo, modelo.variante)


@dataclass(frozen=True)
class Clasificacion:
    """Los modelos de la misma marca que se parecen a uno dado."""

    tokens: tuple[str, ...]
    # Mismos tokens: el mismo modelo.
    exactos: list = field(default_factory=list)
    # Mas especificos que el dado («A14» -> A14 4G y A14 5G): ambiguo.
    mas_especificos: list = field(default_factory=list)
    # Menos especificos (el dado tiene datos de mas), el mas largo primero.
    menos_especificos: list = field(default_factory=list)


def clasificar(
    marca: str | None,
    modelo: str | None,
    variante: str | None,
    modelos: Iterable[M],
) -> Clasificacion:
    tokens = tokens_modelo(marca, modelo, variante)
    propios = [m for m in modelos if misma_marca(m.marca, marca)]
    if not tokens:
        return Clasificacion(tokens)
    exactos = [m for m in propios if tokens_de(m) == tokens]
    mas = [
        m
        for m in propios
        if len(tokens_de(m)) > len(tokens)
        and tokens_de(m)[: len(tokens)] == tokens
    ]
    menos = sorted(
        (
            m
            for m in propios
            if 0 < len(tokens_de(m)) < len(tokens)
            and tokens[: len(tokens_de(m))] == tokens_de(m)
        ),
        key=lambda m: -len(tokens_de(m)),
    )
    return Clasificacion(tokens, exactos, mas, menos)


def equivalentes(
    marca: str | None,
    modelo: str | None,
    variante: str | None,
    modelos: Iterable[M],
    *,
    excluir: str | None = None,
) -> list[M]:
    """Los modelos con los mismos tokens (sin ``excluir``, por su id)."""
    return [
        m
        for m in clasificar(marca, modelo, variante, modelos).exactos
        if getattr(m, "id", None) != excluir
    ]


@dataclass(frozen=True)
class Resolucion:
    estado: EstadoEquivalencia
    modelo_equipo_id: str | None
    candidatos: tuple[str, ...]
    motivo: str


def _nombres(modelos: Sequence) -> str:
    return " o ".join(f"{m.id} «{m.nombre}»" for m in modelos)


def resolver(
    marca: str | None,
    modelo: str | None,
    variante: str | None,
    modelos: Iterable,
) -> Resolucion:
    """La equivalencia de un modelo de origen con el maestro (ver el
    modulo). ``modelos``: ``ModeloEquipo`` (con ``id``, ``nombre`` y
    ``activo``)."""
    if not (marca or "").strip():
        return Resolucion(
            EstadoEquivalencia.PENDIENTE,
            None,
            (),
            "Sin marca: no se deduce el modelo técnico.",
        )
    c = clasificar(marca, modelo, variante, modelos)
    if not c.tokens:
        return Resolucion(
            EstadoEquivalencia.PENDIENTE,
            None,
            (),
            "Sin modelo en el origen: no se deduce el modelo técnico.",
        )
    if len(c.exactos) == 1:
        unico = c.exactos[0]
        if unico.activo:
            return Resolucion(
                EstadoEquivalencia.APROBADA,
                unico.id,
                (unico.id,),
                f"Equivalente único: {unico.id} «{unico.nombre}».",
            )
        return Resolucion(
            EstadoEquivalencia.PENDIENTE,
            None,
            (unico.id,),
            f"El equivalente {unico.id} «{unico.nombre}» no está activo: "
            "no se reactiva solo.",
        )
    if len(c.exactos) > 1:
        return Resolucion(
            EstadoEquivalencia.AMBIGUA,
            None,
            tuple(m.id for m in c.exactos),
            f"Varios equivalentes en el maestro: {_nombres(c.exactos)}. "
            "No se fusionan.",
        )
    if c.mas_especificos:
        return Resolucion(
            EstadoEquivalencia.AMBIGUA,
            None,
            tuple(m.id for m in c.mas_especificos),
            f"Ambiguo: puede ser {_nombres(c.mas_especificos)}.",
        )
    if c.menos_especificos:
        posible = c.menos_especificos[0]
        return Resolucion(
            EstadoEquivalencia.AMBIGUA,
            None,
            (posible.id,),
            f"Posible {posible.id} «{posible.nombre}»: el origen tiene "
            "datos de más.",
        )
    return Resolucion(
        EstadoEquivalencia.PENDIENTE,
        None,
        (),
        "No existe el modelo técnico: se da de alta en Configuración y "
        "después se asocia.",
    )
