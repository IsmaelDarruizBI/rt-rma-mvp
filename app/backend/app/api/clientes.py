"""Endpoints de clientes (MVP v2, UAT-010 y REQ013).

    GET /api/clients/lookup?dni=...&usuario_id=...
    GET /api/clients/search?q=...&usuario_id=...

``lookup`` busca los datos de un cliente por DNI para completar el
formulario: primero en nuestras Ordenes y, solo si hay una fuente externa
autorizada configurada, en esa fuente. No guarda nada.

``search`` (REQ013) es el buscador de clientes y equipos de Recepcion: por
DNI, IMEI (o identificador provisional) o nombre. Solo lee nuestra base;
no consulta fuentes externas.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.application import buscar_cliente_por_dni
from app.application.clientes import ROLES_BUSQUEDA_CLIENTE, buscar_clientes
from app.domain.busqueda_clientes import (
    LARGO_MAXIMO_BUSQUEDA,
    CriterioBusqueda,
)

from .dependencias import ContextoDep
from .schemas import BusquedaClienteOut
from .seguridad import exigir_rol

router = APIRouter(prefix="/api/clients", tags=["clientes"])


class EquipoDeClienteOut(BaseModel):
    """Un Equipo distinto del cliente, con los datos de su Orden mas
    reciente. ``hay_orden_abierta``: hay una Orden abierta (no entregada
    ni terminada, E1) con el mismo Equipo (ID, IMEI o numero de serie), de
    cualquier cliente; ``orden_abierta_otro_cliente``: es de otro cliente;
    ``orden_abierta_id``: su codigo (el de otro cliente, solo para quien
    puede consultar Ordenes). Solo informativo (D-2)."""

    equipo_id: str
    imei: str | None = None
    identificador_provisional: str | None = None
    numero_serie: str | None = None
    marca: str
    modelo: str
    variante: str | None = None
    color: str | None = None
    ultima_orden_id: str
    ultima_orden_en: datetime
    orden_abierta_id: str | None = None
    orden_abierta_otro_cliente: bool = False
    hay_orden_abierta: bool = False


class ClienteEncontradoOut(BaseModel):
    """Datos ACTUALES del cliente (sin PIN, notas, precios ni saldos)."""

    cliente_id: str
    nombre: str
    dni: str | None = None
    telefono: str
    email: str | None = None
    ordenes: int
    ultima_orden_en: datetime | None = None
    equipos: list[EquipoDeClienteOut] = Field(default_factory=list)


class BusquedaClientesOut(BaseModel):
    """``GET /api/clients/search``.

    ``criterio``: DNI, IMEI, NOMBRE o INSUFICIENTE (menos de 3 caracteres
    o un numero que no es DNI ni IMEI: no se busca, lista vacia).
    ``truncado``: hay mas de ``limite`` coincidencias. ``clientes_con_imei``:
    con criterio IMEI, cuantos clientes trajeron ese Equipo (puede ser mas
    de uno; como maximo ``limite``, ver ``truncado``); si no, ``null``.
    """

    q: str
    criterio: str
    mensaje: str
    limite: int
    truncado: bool
    clientes_con_imei: int | None = None
    clientes: list[ClienteEncontradoOut] = Field(default_factory=list)


@router.get("/lookup", dependencies=[exigir_rol(ROLES_BUSQUEDA_CLIENTE)])
def get_buscar_cliente(
    dni: str,
    usuario_id: str,
    contexto: ContextoDep,
    externa: bool = True,
) -> BusquedaClienteOut:
    """Datos de un cliente por DNI, para revisar antes de usarlos.

    ``externa=false``: solo nuestra base (la comprobacion previa al alta).
    """
    busqueda = buscar_cliente_por_dni(
        contexto, dni=dni, usuario_id=usuario_id, incluir_externa=externa
    )
    return BusquedaClienteOut.desde_aplicacion(busqueda)


@router.get("/search", dependencies=[exigir_rol(ROLES_BUSQUEDA_CLIENTE)])
def get_buscar_clientes(
    usuario_id: str,
    contexto: ContextoDep,
    q: Annotated[str, Query(max_length=LARGO_MAXIMO_BUSQUEDA)] = "",
) -> BusquedaClientesOut:
    """REQ013: clientes y sus Equipos por DNI, IMEI o nombre (tope 20, el
    de Orden mas reciente primero)."""
    resultado = buscar_clientes(contexto, q=q, usuario_id=usuario_id)
    return BusquedaClientesOut(
        q=resultado.q,
        criterio=resultado.criterio,
        mensaje=resultado.mensaje,
        limite=resultado.limite,
        truncado=resultado.truncado,
        clientes_con_imei=len(resultado.clientes)
        if resultado.criterio == CriterioBusqueda.IMEI
        else None,
        clientes=[
            ClienteEncontradoOut(
                cliente_id=c.cliente_id,
                nombre=c.nombre_apellido,
                dni=c.dni,
                telefono=c.telefono,
                email=c.email,
                ordenes=c.ordenes,
                ultima_orden_en=c.ultima_orden_en,
                equipos=[
                    EquipoDeClienteOut(**e.__dict__) for e in c.equipos
                ],
            )
            for c in resultado.clientes
        ],
    )
