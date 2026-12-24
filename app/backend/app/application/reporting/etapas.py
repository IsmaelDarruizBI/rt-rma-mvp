"""Etapas del dashboard (REQ022, D-E5-06).

Agrupan las situaciones operativas que ya calcula
``app.application.situacion`` para presentarlas. No son estados de
negocio, no se persisten y no hay otra maquina de estados. Cada situacion
pertenece a una sola etapa, asi que cada Orden abierta cae en exactamente
una barra: la de su situacion principal (la precedencia es la de
``situacion._principal``). La suma de las barras es el total de
pendientes (A3).
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.situacion import CodigoSituacion as S


@dataclass(frozen=True)
class Etapa:
    clave: str
    nombre: str
    situaciones: tuple[str, ...]


ETAPAS: tuple[Etapa, ...] = (
    Etapa(
        "DIAGNOSTICO",
        "Ingreso y diagnóstico",
        (
            S.PENDIENTE_RECEPCION,
            S.REQUIERE_AGREGAR_TRABAJOS,
            S.PENDIENTE_DEFINICION,
            S.REQUIERE_REVISION_TECNICA,
        ),
    ),
    # DEC-AJ-98 (P-50): la autorizacion del cliente ya no detiene a las
    # Ordenes nuevas; lo que espera es el precio. Decision del PO del
    # 20/12/2026 (cierre conjunto con REQ023): «Precio pendiente de
    # definición» reemplaza a «Autorización del cliente», que solo se
    # muestra mientras queden Ordenes anteriores que la esperan
    # (``ETAPAS_DE_TRANSICION``).
    Etapa("PRECIO", "Precio pendiente de definición", (S.PRECIO_PENDIENTE,)),
    Etapa(
        "AUTORIZACION", "Autorización del cliente", (S.ESPERANDO_AUTORIZACION,)
    ),
    Etapa("REPUESTOS", "Esperando repuestos", (S.ESPERANDO_RECURSOS,)),
    Etapa("COLA", "En cola de taller", (S.PENDIENTE_PRIORIDAD, S.EN_COLA)),
    Etapa("REPARACION", "En reparación", (S.TOMADA, S.EN_REPARACION)),
    Etapa("CONTROL", "Control técnico", (S.CONTROL_TECNICO,)),
    Etapa(
        "AVISO_COBRO",
        "Aviso, cobro y verificación",
        (S.PENDIENTE_NOTIFICACION, S.PENDIENTE_COBRO, S.PENDIENTE_CHECKIN),
    ),
    # D-E5-15: en Equipos RT, lista para devolver a Gestion RT.
    Etapa("ENTREGA", "Lista para entregar", (S.LISTA_PARA_ENTREGAR,)),
    # D-E5-03: las canceladas a devolver siguen pendientes.
    Etapa(
        "DEVOLUCION",
        "Cancelada, a devolver",
        (S.SIN_TRABAJOS_VIGENTES, S.CANCELADA_PENDIENTE_DEVOLUCION),
    ),
    # SIN_TAREAS y cualquier codigo futuro no clasificado; CERRADA no
    # deberia aparecer en una Orden abierta.
    Etapa("OTRAS", "Sin tareas asignadas", (S.SIN_TAREAS, S.CERRADA)),
)

#: Etapas que el tablero muestra solo con alguna Orden (las de las Ordenes
#: anteriores a DEC-AJ-98, hasta regularizarlas).
ETAPAS_DE_TRANSICION = frozenset({"AUTORIZACION"})

_POR_SITUACION = {
    situacion: etapa for etapa in ETAPAS for situacion in etapa.situaciones
}

ETAPA_OTRAS = ETAPAS[-1]


def etapa_de(situacion: str) -> Etapa:
    """La etapa de una situacion; las desconocidas van a «otras»."""
    return _POR_SITUACION.get(situacion, ETAPA_OTRAS)


def etapa_por_clave(clave: str) -> Etapa:
    for etapa in ETAPAS:
        if etapa.clave == clave:
            return etapa
    raise KeyError(clave)
