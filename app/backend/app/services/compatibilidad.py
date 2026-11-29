"""Compatibilidad de un trabajo con el equipo de la Orden (DEC-AJ-32).

Unica fuente de la regla. Decide si un Tipo de Reparacion se OFRECE para
el equipo; es independiente de la compatibilidad de los insumos
(``Insumo.modelos_compatibles``) y del stock: un trabajo puede ser
compatible aunque no haya piezas.

- Tipo sin clasificar (los anteriores, «Otros» y el modo JSON): se ofrece
  para cualquier equipo, como antes.
- Tipo clasificado (Tipo + Variante) y equipo con modelo tecnico: solo si
  el modelo esta entre sus compatibilidades vigentes.
- Tipo clasificado y equipo sin modelo tecnico identificado: no hay
  compatibilidad que verificar y no se inventa ninguna. Se admite por el
  circuito explicito del modelo sin identificar (el precio queda manual
  autorizado o pendiente, DEC-AJ-12), siempre que la marca del equipo sea
  la de la Variante (Apple y Apple-express, solo Apple; Multimarca, el
  resto).
- DEC-AJ-47 (ABI-55): una combinacion con compatibilidad general
  ``MARCAS_NO_APPLE`` (hoy Diagnostico y Limpieza y mantenimiento ·
  Multimarca) se ofrece para cualquier equipo de marca conocida que no sea
  Apple, con modelo tecnico o sin el, sin filas por modelo. Nunca para
  Apple ni para un equipo sin marca. Sin modelo tecnico el precio sigue
  el circuito del modelo sin identificar, como cualquier otra.

Lo ya registrado no se revisa: cambiar el modelo de la Orden o desactivar
una compatibilidad no altera los trabajos existentes.
"""

from collections.abc import Iterable

from app.domain.models import (
    AlcanceMarca,
    CompatibilidadGeneral,
    OrdenReparacion,
    TipoReparacion,
    es_marca_apple,
)

from .exceptions import PrecondicionInvalidaError


class TrabajoIncompatibleError(PrecondicionInvalidaError):
    """El trabajo no se ofrece para el equipo de la Orden (409)."""

    codigo = "TRABAJO_INCOMPATIBLE"


def admite_marca(tipo: TipoReparacion, marca: str | None) -> bool:
    """Si la Variante del Tipo admite la marca (sin marca: no se decide)."""
    if tipo.alcance_marca is None or not (marca or "").strip():
        return True
    apple = es_marca_apple(marca or "")
    return apple if tipo.alcance_marca is AlcanceMarca.APPLE else not apple


def marca_no_apple_conocida(marca: str | None) -> bool:
    """DEC-AJ-47: una marca informada que no es Apple."""
    limpia = (marca or "").strip()
    return bool(limpia) and not es_marca_apple(limpia)


def es_compatible(
    tipo: TipoReparacion,
    *,
    modelo_equipo_id: str | None,
    marca: str | None = None,
) -> bool:
    """La regla del modulo para un Tipo y un equipo."""
    if tipo.compatibilidad_general is CompatibilidadGeneral.MARCAS_NO_APPLE:
        return marca_no_apple_conocida(marca)
    if not tipo.clasificado or tipo.modelos_compatibles is None:
        return True
    if modelo_equipo_id is None:
        return admite_marca(tipo, marca)
    return modelo_equipo_id in tipo.modelos_compatibles


def compatibilidad_verificada(
    tipo: TipoReparacion, modelo_equipo_id: str | None
) -> bool:
    """Falso cuando un Tipo clasificado se usa sin modelo identificado."""
    return not (tipo.clasificado and modelo_equipo_id is None)


def exigir_compatible(tipo: TipoReparacion, orden: OrdenReparacion) -> None:
    """Rechaza (409) un trabajo que no se ofrece para el equipo."""
    if not tipo.clase_activa:
        raise PrecondicionInvalidaError(
            f"El Tipo de Reparacion de «{tipo.nombre}» no esta activo."
        )
    equipo = orden.equipo
    modelo = equipo.modelo_tecnico_id
    if es_compatible(tipo, modelo_equipo_id=modelo, marca=equipo.marca):
        return
    if tipo.compatibilidad_general is CompatibilidadGeneral.MARCAS_NO_APPLE:
        raise TrabajoIncompatibleError(
            f"«{tipo.nombre}» es para equipos de una marca conocida que no "
            f"sea Apple: no se ofrece para «{equipo.marca or 'sin marca'}»."
        )
    if modelo is None:
        raise TrabajoIncompatibleError(
            f"«{tipo.nombre}» es para otra marca de equipo: no se ofrece "
            f"para un {equipo.marca}."
        )
    raise TrabajoIncompatibleError(
        f"«{tipo.nombre}» no es compatible con el modelo del equipo "
        f"({modelo}). Elegí un trabajo compatible o pedí a Administración "
        "que agregue el modelo a sus compatibilidades."
    )


def tipos_compatibles(
    tipos: Iterable[TipoReparacion], orden: OrdenReparacion
) -> list[TipoReparacion]:
    """Los Tipos activos que se ofrecen para el equipo de la Orden."""
    equipo = orden.equipo
    return [
        tipo
        for tipo in tipos
        if tipo.activo
        and tipo.clase_activa
        and es_compatible(
            tipo,
            modelo_equipo_id=equipo.modelo_tecnico_id,
            marca=equipo.marca,
        )
    ]
