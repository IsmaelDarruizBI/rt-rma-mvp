"""Buscador de clientes y equipos (REQ013).

Reglas puras, sin persistencia: como se interpreta lo que escribe
Recepcion, como se normaliza un nombre para compararlo y que devuelve la
busqueda. Las dos persistencias (JSON y PostgreSQL) implementan la misma
consulta sobre estas reglas.

Interpretacion de ``q`` (``clasificar_busqueda``):

    7-8 digitos      DNI exacto (normalizado: sin ceros a la izquierda)
    14-16 digitos    IMEI o identificador provisional (VAL-01) de un
                     Equipo de alguna Orden del cliente
    texto            nombre y apellido: cada palabra (>= 3 caracteres en
                     total) debe estar contenida, sin distinguir
                     mayusculas ni acentos
    otro             ``INSUFICIENTE``: no se busca (lista vacia y mensaje)

Puntos, espacios y guiones se ignoran en los numeros ("30.123.456").

Orden abierta: la misma nocion que ``OrdenReparacion.esta_cerrada`` (E1)
y ``listar_abiertas``: abierta es la que no esta ENTREGADA ni termino su
proceso (EVT-REP-999). Una CANCELADA con el equipo todavia en custodia
sigue abierta.

La busqueda NO devuelve PIN, observaciones, falla, notas, trabajos,
precios, garantias, pagos, saldos ni documentos.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from app.domain.identidad import normalizar
from app.domain.models import OrdenReparacion

LIMITE_RESULTADOS = 20
MINIMO_CARACTERES = 3
# Topes de la consulta: el buscador consulta mientras se escribe.
LARGO_MAXIMO_BUSQUEDA = 100
MAXIMO_PALABRAS = 6


class CriterioBusqueda:
    DNI = "DNI"
    IMEI = "IMEI"
    NOMBRE = "NOMBRE"
    INSUFICIENTE = "INSUFICIENTE"


# Mismas letras que el ``translate`` de la consulta SQL: las dos
# persistencias deben comparar igual.
ACENTOS = "áéíóúüñÁÉÍÓÚÜÑ"
SIN_ACENTOS = "aeiouunAEIOUUN"
_TABLA_ACENTOS = str.maketrans(ACENTOS, SIN_ACENTOS)
_SEPARADORES_NUMERO = re.compile(r"[\s.\-]")
_SOLO_NUMERO = re.compile(r"\d+")


def normalizar_texto(texto: str | None) -> str:
    """Minusculas y sin acentos (las letras de ``ACENTOS``)."""
    return (texto or "").translate(_TABLA_ACENTOS).lower()


def palabras_de(texto: str) -> list[str]:
    return normalizar_texto(texto).split()


def coincide_nombre(nombre: str | None, palabras: list[str]) -> bool:
    """Cada palabra buscada esta contenida en el nombre (en cualquier
    orden: "gomez ana" encuentra "Ana Gómez")."""
    normalizado = normalizar_texto(nombre)
    return bool(palabras) and all(p in normalizado for p in palabras)


def solo_digitos(texto: str | None) -> str:
    return re.sub(r"\D", "", texto or "")


@dataclass(frozen=True)
class CriterioInterpretado:
    criterio: str
    # DNI e IMEI: el numero normalizado. NOMBRE: el texto normalizado.
    valor: str
    palabras: tuple[str, ...] = ()


def clasificar_busqueda(q: str | None) -> CriterioInterpretado:
    texto = (q or "").strip()
    numero = _SEPARADORES_NUMERO.sub("", texto)
    if numero and _SOLO_NUMERO.fullmatch(numero):
        if 7 <= len(numero) <= 8:
            sin_ceros = numero.lstrip("0")
            if len(sin_ceros) >= 7:
                return CriterioInterpretado(CriterioBusqueda.DNI, sin_ceros)
        elif 14 <= len(numero) <= 16:
            return CriterioInterpretado(CriterioBusqueda.IMEI, numero)
        return CriterioInterpretado(CriterioBusqueda.INSUFICIENTE, numero)
    palabras = tuple(palabras_de(texto))[:MAXIMO_PALABRAS]
    if len("".join(palabras)) < MINIMO_CARACTERES:
        return CriterioInterpretado(
            CriterioBusqueda.INSUFICIENTE, " ".join(palabras)
        )
    return CriterioInterpretado(
        CriterioBusqueda.NOMBRE, " ".join(palabras), palabras
    )


@dataclass(frozen=True)
class EquipoDeCliente:
    """Un Equipo que el cliente trajo, con los datos de su Orden mas
    reciente con ese Equipo."""

    equipo_id: str
    imei: str | None
    identificador_provisional: str | None
    numero_serie: str | None
    marca: str
    modelo: str
    variante: str | None
    color: str | None
    ultima_orden_id: str
    ultima_orden_en: datetime
    # D-2, ampliado el 13/12/2026: la Orden abierta mas reciente con este
    # Equipo, reconocido por su ID, su IMEI o su numero de serie, de
    # CUALQUIER cliente. Solo informativo. ``orden_abierta_otro_cliente``:
    # es de otro cliente (nunca se informan sus datos). El caso de uso
    # oculta su codigo a quien no puede consultar Ordenes
    # (``hay_orden_abierta`` sigue avisando).
    orden_abierta_id: str | None = None
    orden_abierta_otro_cliente: bool = False
    hay_orden_abierta: bool = False


@dataclass(frozen=True)
class ClienteEncontrado:
    """Datos actuales del cliente y sus Equipos distintos."""

    cliente_id: str
    nombre_apellido: str
    dni: str | None
    telefono: str
    email: str | None
    ordenes: int
    ultima_orden_en: datetime | None
    equipos: tuple[EquipoDeCliente, ...] = field(default_factory=tuple)


def ordenar_clientes(
    clientes: list[ClienteEncontrado],
) -> list[ClienteEncontrado]:
    """El de Orden mas reciente primero; los sin Ordenes al final, por
    nombre."""
    con_orden = sorted(
        (c for c in clientes if c.ultima_orden_en is not None),
        key=lambda c: (c.ultima_orden_en, c.cliente_id),
        reverse=True,
    )
    sin_orden = sorted(
        (c for c in clientes if c.ultima_orden_en is None),
        key=lambda c: (normalizar_texto(c.nombre_apellido), c.cliente_id),
    )
    return con_orden + sin_orden


def _coincide(
    criterio: CriterioInterpretado, ordenes: list[OrdenReparacion]
) -> bool:
    if criterio.criterio == CriterioBusqueda.DNI:
        return any(o.cliente.dni == criterio.valor for o in ordenes)
    if criterio.criterio == CriterioBusqueda.IMEI:
        return any(
            solo_digitos(o.equipo.imei) == criterio.valor
            or o.equipo.identificador_provisional == criterio.valor
            for o in ordenes
        )
    if criterio.criterio == CriterioBusqueda.NOMBRE:
        ultima = max(ordenes, key=lambda o: (o.created_at, o.id))
        return coincide_nombre(
            ultima.cliente.nombre_apellido, list(criterio.palabras)
        )
    return False


def misma_identidad(a: OrdenReparacion, b: OrdenReparacion) -> bool:
    """Las dos Ordenes son del mismo Equipo: mismo ID, mismo IMEI o mismo
    numero de serie (sin espacios ni mayusculas, como la identidad)."""
    if a.equipo.id == b.equipo.id:
        return True
    imei = normalizar(a.equipo.imei)
    if imei is not None and imei == normalizar(b.equipo.imei):
        return True
    serie = normalizar(a.equipo.numero_serie)
    return serie is not None and serie == normalizar(b.equipo.numero_serie)


def _equipos(
    cliente_id: str,
    ordenes: list[OrdenReparacion],
    abiertas: list[OrdenReparacion],
) -> tuple[EquipoDeCliente, ...]:
    por_equipo: dict[str, list[OrdenReparacion]] = {}
    for orden in ordenes:
        por_equipo.setdefault(orden.equipo.id, []).append(orden)
    equipos = []
    for equipo_id, del_equipo in por_equipo.items():
        recientes = sorted(
            del_equipo, key=lambda o: (o.created_at, o.id), reverse=True
        )
        ultima = recientes[0]
        abierta = max(
            (a for a in abiertas if misma_identidad(ultima, a)),
            key=lambda o: (o.created_at, o.id),
            default=None,
        )
        equipo = ultima.equipo
        equipos.append(
            EquipoDeCliente(
                equipo_id=equipo_id,
                imei=equipo.imei,
                identificador_provisional=equipo.identificador_provisional,
                numero_serie=equipo.numero_serie,
                marca=equipo.marca,
                modelo=equipo.modelo,
                variante=equipo.variante,
                color=equipo.color,
                ultima_orden_id=ultima.id,
                ultima_orden_en=ultima.created_at,
                orden_abierta_id=None if abierta is None else abierta.id,
                orden_abierta_otro_cliente=(
                    abierta is not None
                    and (
                        abierta.cliente is None
                        or abierta.cliente.id != cliente_id
                    )
                ),
                hay_orden_abierta=abierta is not None,
            )
        )
    return tuple(
        sorted(
            equipos,
            key=lambda e: (e.ultima_orden_en, e.ultima_orden_id),
            reverse=True,
        )
    )


def buscar_en_ordenes(
    ordenes: Iterable[OrdenReparacion],
    criterio: CriterioInterpretado,
    limite: int,
) -> list[ClienteEncontrado]:
    """La busqueda sobre las Ordenes (persistencia JSON: los Clientes solo
    existen en sus Ordenes). Los datos del cliente son los de la copia de
    su Orden mas reciente."""
    if criterio.criterio == CriterioBusqueda.INSUFICIENTE:
        return []
    ordenes = list(ordenes)
    abiertas = [o for o in ordenes if not o.esta_cerrada]
    por_cliente: dict[str, list[OrdenReparacion]] = {}
    for orden in ordenes:
        if orden.cliente is not None:
            por_cliente.setdefault(orden.cliente.id, []).append(orden)
    encontrados = []
    for cliente_id, del_cliente in por_cliente.items():
        if not _coincide(criterio, del_cliente):
            continue
        ultima = max(del_cliente, key=lambda o: (o.created_at, o.id))
        cliente = ultima.cliente
        encontrados.append(
            ClienteEncontrado(
                cliente_id=cliente_id,
                nombre_apellido=cliente.nombre_apellido,
                dni=cliente.dni,
                telefono=cliente.telefono,
                email=cliente.email,
                ordenes=len(del_cliente),
                ultima_orden_en=ultima.created_at,
                equipos=_equipos(cliente_id, del_cliente, abiertas),
            )
        )
    return ordenar_clientes(encontrados)[:limite]
