"""Identidad del Equipo (DEC-MI-11): identificar, historial y correccion.

Identificar solo lee: por IMEI y, si no hay, por numero de serie. El
historial de una identidad son todas sus Ordenes. La correccion cambia la
identidad a la que se vincula una Orden abierta, con motivo y auditoria.
"""

from app.domain.identidad import CandidatoEquipo, candidatos, normalizar
from app.domain.identificador_provisional import (
    generar_identificador_provisional,
)
from app.domain.models import Equipo, OrdenReparacion
from app.services import (
    EntidadNoEncontradaError,
    PrecondicionInvalidaError,
    nuevo_id,
)
from app.services.exceptions import IdentificadorEnUsoError
from app.services.identidad import (
    corregir_vinculo,
    exigir_vinculo_por_identidad,
)

from .contexto import ApplicationContext
from .modificacion import orden_para_modificar


def identificar(
    contexto: ApplicationContext,
    *,
    imei: str | None,
    numero_serie: str | None,
) -> tuple[str | None, list[CandidatoEquipo]]:
    if not normalizar(imei) and not normalizar(numero_serie):
        return None, []
    with contexto.lectura():
        ordenes = contexto.ordenes.listar_por_identificacion_equipo(
            imei=imei, numero_serie=numero_serie
        )
    return candidatos(ordenes, imei=imei, numero_serie=numero_serie)


def ordenes_del_equipo(
    contexto: ApplicationContext, equipo_id: str
) -> list[OrdenReparacion]:
    with contexto.lectura():
        ordenes = contexto.ordenes.listar_por_equipo(equipo_id)
    return sorted(ordenes, key=lambda o: o.created_at, reverse=True)


def equipo_registrado(
    contexto: ApplicationContext, equipo_id: str
) -> Equipo | None:
    """Los datos del Equipo con ese ID en su Orden mas reciente."""
    ordenes = contexto.ordenes.listar_por_equipo(equipo_id)
    if not ordenes:
        return None
    return max(ordenes, key=lambda o: o.created_at).equipo


def validar_equipo_del_ingreso(
    contexto: ApplicationContext, equipo: Equipo
) -> None:
    """Un ingreso que reusa la identidad de un Equipo debe compartir su
    IMEI o su numero de serie (dentro de la transaccion del ingreso).

    VAL-01: el identificador provisional es unico; otro equipo no puede
    tenerlo. Si se reusa la identidad de un equipo con provisional, se
    conserva el suyo.
    """
    registrado = equipo_registrado(contexto, equipo.id)
    exigir_vinculo_por_identidad(equipo, registrado)
    provisional = equipo.identificador_provisional
    if provisional is None:
        return
    if (
        registrado is not None
        and registrado.identificador_provisional is not None
        and registrado.identificador_provisional != provisional
    ):
        raise PrecondicionInvalidaError(
            "Ese equipo ya tiene su identificador provisional: no se genera "
            "otro."
        )
    if identificador_provisional_en_uso(
        contexto, provisional, excluir_equipo_id=equipo.id
    ):
        raise IdentificadorEnUsoError(
            "Ese identificador provisional ya lo tiene otro equipo: generá "
            "uno nuevo."
        )


def identificador_provisional_en_uso(
    contexto: ApplicationContext,
    valor: str,
    *,
    excluir_equipo_id: str | None = None,
) -> bool:
    return any(
        orden.equipo.id != excluir_equipo_id
        for orden in contexto.ordenes.listar_por_identificador_provisional(
            valor
        )
    )


#: Intentos de generar uno libre; con 10^12 posibles, el primero sirve.
INTENTOS_PROVISIONAL = 5


def nuevo_identificador_provisional(contexto: ApplicationContext) -> str:
    """VAL-01: un identificador provisional que ninguna Orden usa todavia.

    No lo reserva: al crear la Orden se vuelve a verificar y, en PostgreSQL,
    el indice unico lo garantiza (dos altas simultaneas con el mismo, muy
    improbable, se rechazan y se genera otro).
    """
    with contexto.lectura():
        for _ in range(INTENTOS_PROVISIONAL):
            candidato = generar_identificador_provisional()
            if not identificador_provisional_en_uso(contexto, candidato):
                return candidato
    raise IdentificadorEnUsoError(
        "No se pudo generar un identificador provisional libre; reintentá."
    )


def corregir_vinculo_equipo(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    equipo_id: str | None,
    motivo: str,
) -> OrdenReparacion:
    """``equipo_id`` en ``None``: «Ninguno», una identidad nueva."""
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    with orden_para_modificar(contexto, orden_id) as orden:
        existente = (
            equipo_registrado(contexto, equipo_id) if equipo_id else None
        )
        if equipo_id and existente is None:
            raise EntidadNoEncontradaError(f"No existe el Equipo {equipo_id}")
        orden = corregir_vinculo(
            orden,
            nuevo_equipo_id=equipo_id or nuevo_id("EQP"),
            existente=existente,
            motivo=motivo,
            usuario=usuario,
            fecha=fecha,
        )
        contexto.ordenes.guardar(orden)
    return orden
