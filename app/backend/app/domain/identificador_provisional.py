"""Identificador provisional del equipo (VAL-01, DEC-AJ-15).

Un equipo que ingresa sin su IMEI recibe un identificador generado por RMA
para reconocerlo en el mostrador: 15 digitos, con la forma de un IMEI, pero
que nunca es un IMEI valido ni se declara validado:

- empieza con ``00`` (el identificador de organismo reservado a pruebas);
- su digito de control NO cumple Luhn, asi que ningun sistema lo toma como
  un IMEI real.

Vive en ``Equipo.identificador_provisional``, separado de ``Equipo.imei``:
nada de lo que busca, compara o informa IMEI lo mira. Es unico en la
aplicacion (lo garantiza la capa de aplicacion y, en PostgreSQL, un indice
unico) y no cambia una vez asignado. El IMEI real llega despues por
«Registrar o corregir el IMEI real», con motivo y auditoria.

Sin dependencias de servicios: se prueba solo.
"""

import re
import secrets

PREFIJO = "00"
LONGITUD = 15
_FORMATO = re.compile(r"^00[0-9]{13}$")


def _digito_luhn(cuerpo: str) -> int:
    """El digito de control de Luhn que le corresponde a ``cuerpo``."""
    suma = 0
    for posicion, caracter in enumerate(reversed(cuerpo)):
        digito = int(caracter)
        if posicion % 2 == 0:
            digito *= 2
            if digito > 9:
                digito -= 9
        suma += digito
    return (10 - suma % 10) % 10


def luhn_valido(numero: str) -> bool:
    """Verdadero si ``numero`` (solo digitos) cumple el control de Luhn."""
    if not numero or not numero.isascii() or not numero.isdigit():
        return False
    return _digito_luhn(numero[:-1]) == int(numero[-1])


def es_identificador_provisional(valor: str | None) -> bool:
    """``valor`` tiene la forma de un identificador provisional de RMA: 15
    digitos, prefijo ``00`` y control de Luhn que NO se cumple."""
    if valor is None:
        return False
    valor = valor.strip()
    return bool(_FORMATO.match(valor)) and not luhn_valido(valor)


def generar_identificador_provisional() -> str:
    """Un identificador provisional nuevo, al azar (``secrets``).

    La unicidad no la decide esta funcion: la capa de aplicacion descarta
    los que ya estan en uso y la base la garantiza con su indice.
    """
    largo = LONGITUD - 1 - len(PREFIJO)
    cuerpo = PREFIJO + "".join(
        secrets.choice("0123456789") for _ in range(largo)
    )
    correcto = _digito_luhn(cuerpo)
    # Cualquier digito menos el que haria valido el numero como IMEI.
    otro = (correcto + 1 + secrets.randbelow(9)) % 10
    return cuerpo + str(otro)
