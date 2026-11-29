"""Politica de contrasenas de RMA (VAL-37, DEC-AJ-48).

La contrasena es de Supabase Auth (bcrypt): RMA nunca la guarda, ni su
hash. Esta politica la hace cumplir el backend en las unicas dos vias por
las que RMA fija una contrasena: el cambio de la propia (personal) y la
temporal del alta o del restablecimiento.

Contrasena personal (la misma regla en el frontend,
``app/frontend/src/auth/contrasena.ts``, con la tabla de casos compartida
``tests/fixtures/contrasenas_casos.json``):

- al menos 10 caracteres y como mucho 72 bytes (el limite de bcrypt);
- combina letras con numeros o simbolos;
- no es una contrasena comun, ni la temporal de UAT, ni un solo caracter
  repetido, ni una secuencia;
- no contiene el usuario de acceso.

Temporal: en UAT, y solo con ``RMA_ENTORNO=uat`` y
``RMA_CONTRASENA_TEMPORAL_FIJA=true``, la fija ``123456``; en cualquier otro
caso, una aleatoria de 16 caracteres que Administracion ve una sola vez.
"""

from __future__ import annotations

import secrets
import string
import unicodedata
from dataclasses import dataclass
from datetime import timedelta
from enum import Enum

LARGO_MINIMO = 10
LARGO_MAXIMO_BYTES = 72
# La pidio negocio para las cuentas de prueba de UAT. No es un secreto: es
# publica a proposito y solo sirve como temporal (cambio obligatorio).
CONTRASENA_TEMPORAL_UAT = "123456"
LARGO_TEMPORAL_ALEATORIA = 16

# Las mas usadas (y sus variantes locales), en minusculas y sin acentos.
COMUNES = frozenset(
    {
        "1234567890",
        "0123456789",
        "12345678910",
        "123456789a",
        "a123456789",
        "1q2w3e4r5t",
        "qwertyuiop",
        "qwerty1234",
        "qwerty12345",
        "asdfghjkl1",
        "password1",
        "password12",
        "password123",
        "contrasena",
        "contrasena1",
        "contrasena12",
        "contrasena123",
        "rosariotecno",
        "rosariotecno1",
        "rosariotecno123",
        "administrador",
        "administrador1",
        "bienvenido1",
        "bienvenido123",
        "iloveyou12",
        "abc1234567",
        "abcd123456",
        "abcdef1234",
    }
)

SECUENCIAS = (
    "0123456789",
    "abcdefghijklmnopqrstuvwxyz",
    "qwertyuiopasdfghjklzxcvbnm",
)


class MotivoContrasena(str, Enum):
    """Por que una contrasena personal no se acepta."""

    CORTA = "CORTA"
    LARGA = "LARGA"
    SIN_COMBINACION = "SIN_COMBINACION"
    COMUN = "COMUN"
    CONTIENE_USUARIO = "CONTIENE_USUARIO"


MENSAJES = {
    MotivoContrasena.CORTA: (
        f"Tiene que tener al menos {LARGO_MINIMO} caracteres."
    ),
    MotivoContrasena.LARGA: "Es demasiado larga (hasta 72 caracteres).",
    MotivoContrasena.SIN_COMBINACION: (
        "Tiene que combinar letras con números o símbolos."
    ),
    MotivoContrasena.COMUN: "Es demasiado común o fácil de adivinar.",
    MotivoContrasena.CONTIENE_USUARIO: "No puede contener tu usuario.",
}


def _simple(texto: str) -> str:
    """Minusculas y sin acentos, para comparar."""
    sin_marcas = unicodedata.normalize("NFKD", texto)
    return "".join(
        c for c in sin_marcas if not unicodedata.combining(c)
    ).lower()


def _es_secuencia(texto: str) -> bool:
    if len(set(texto)) <= 1:
        return True
    for serie in SECUENCIAS:
        if texto in serie or texto in serie[::-1]:
            return True
    return False


def motivos_contrasena_debil(
    contrasena: str, *, usuario_acceso: str | None = None
) -> list[MotivoContrasena]:
    """Los motivos por los que ``contrasena`` no sirve como personal
    (vacio: sirve). El orden es el de la tabla de casos."""
    motivos: list[MotivoContrasena] = []
    if len(contrasena) < LARGO_MINIMO:
        motivos.append(MotivoContrasena.CORTA)
    if len(contrasena.encode("utf-8")) > LARGO_MAXIMO_BYTES:
        motivos.append(MotivoContrasena.LARGA)
    letras = any(c.isalpha() for c in contrasena)
    otros = any(not c.isalpha() for c in contrasena)
    if not (letras and otros):
        motivos.append(MotivoContrasena.SIN_COMBINACION)
    simple = _simple(contrasena)
    if (
        simple in COMUNES
        or simple == CONTRASENA_TEMPORAL_UAT
        or _es_secuencia(simple)
    ):
        motivos.append(MotivoContrasena.COMUN)
    usuario = _simple(usuario_acceso or "")
    if len(usuario) >= 3 and usuario in simple:
        motivos.append(MotivoContrasena.CONTIENE_USUARIO)
    return motivos


def generar_contrasena_temporal() -> str:
    """16 caracteres aleatorios, con letras y digitos."""
    alfabeto = string.ascii_letters + string.digits
    while True:
        valor = "".join(
            secrets.choice(alfabeto) for _ in range(LARGO_TEMPORAL_ALEATORIA)
        )
        if any(c.isalpha() for c in valor) and any(c.isdigit() for c in valor):
            return valor


class TipoTemporal(str, Enum):
    FIJA_UAT = "FIJA_UAT"
    ALEATORIA = "ALEATORIA"


@dataclass(frozen=True)
class ContrasenaTemporal:
    """La temporal de un alta o un restablecimiento. ``valor`` solo se
    entrega a Administracion cuando es aleatoria (una sola vez)."""

    tipo: TipoTemporal
    valor: str

    def __repr__(self) -> str:  # nunca el valor en un log o un error
        return f"ContrasenaTemporal(tipo={self.tipo.value})"


@dataclass(frozen=True)
class PoliticaTemporal:
    """Como se genera la contrasena temporal y cuanto dura.

    ``fija`` solo es verdadera con ``RMA_ENTORNO=uat`` (la app no arranca
    con la fija en otro entorno: ``exigir_politica_contrasenas``)."""

    fija: bool = False
    vigencia: timedelta = timedelta(hours=72)

    def nueva(self) -> ContrasenaTemporal:
        if self.fija:
            return ContrasenaTemporal(
                TipoTemporal.FIJA_UAT, CONTRASENA_TEMPORAL_UAT
            )
        return ContrasenaTemporal(
            TipoTemporal.ALEATORIA, generar_contrasena_temporal()
        )
