"""Politica de proceso y comercial por Origen de la Orden.

BR-REP-016 fija que la condicion comercial depende del Origen, no de
ajustes manuales: cada Origen trae consigo si corresponde comprobante de
recepcion, notificacion al cliente, entrega al cliente e informe a
Gestion RT, ademas de si la Orden es cobrable. Antes de MVP v2 esto
estaba disperso como condicionales ``if orden.origen == CLIENTE_EXTERNO``
en ``services.documentos`` y ``services.pagos``; centralizarlo aqui evita
que la misma decision se repita -y eventualmente diverja- en cada lugar
que la necesita.

Es deliberadamente una tabla de datos, no un mecanismo: un
``dict`` de ``PoliticaOrigen`` (``frozen=True``, sin comportamiento)
indexado por ``OrigenOrden``. No hay motor de reglas ni DSL: agregar un
Origen nuevo es agregar una entrada a ``_POLITICAS``.

Las tres politicas tienen flujo operativo: ``CLIENTE_EXTERNO``
(HP-REP-001), ``RT_INTERNO`` (HP-REP-002) y ``RMA_GARANTIA_REPARACION``
(HP-REP-003, que nace de una Orden origen ENTREGADA).
"""

from dataclasses import dataclass, replace

from .models.enums import OrigenOrden


class CondicionComercial:
    """Constantes de la condicion comercial de BR-REP-016.

    No es un ``Enum`` de dominio persistido -ninguna entidad guarda este
    valor-: es una clasificacion derivada del Origen, consultada al
    vuelo por ``politica_de()``. Por eso vive como constantes de clase en
    vez de sumarse a ``domain.models.enums``, que reune los valores que
    SI se persisten en algun modelo.
    """

    COBRABLE = "COBRABLE"
    NO_COBRABLE_AL_CLIENTE = "NO_COBRABLE_AL_CLIENTE"
    NO_COBRABLE = "NO_COBRABLE"


@dataclass(frozen=True)
class PoliticaOrigen:
    """Que exige el proceso y el comercio para un Origen de Orden.

    ``condicion_comercial`` distingue si el cliente debe pagar
    (``COBRABLE``), si el equipo es interno y no se le cobra a ningun
    cliente (``NO_COBRABLE_AL_CLIENTE``) o si la Orden completa esta
    exenta de cobro (``NO_COBRABLE``, garantia). Es independiente del
    precio snapshot de cada Detalle: una Orden ``NO_COBRABLE`` sigue
    teniendo ``total`` -lo que hubiera costado-, solo que nadie debe
    pagarlo.

    ``requiere_autorizacion_cliente`` (BR-REP-028): cada Detalle necesita
    la decision del cliente sobre su definicion vigente antes de pasar a
    factibilidad o ejecucion. Solo CLIENTE_EXTERNO: un equipo interno no
    tiene cliente que decida, y una garantia RMA no se le cobra.

    ``requiere_confirmacion_recepcion``: el equipo se entrega o se devuelve
    solo si su recepcion fisica fue confirmada (custodia). El comprobante
    de recepcion no la prueba. RT_INTERNO conserva su circuito: el equipo
    llega desde Gestion RT (PROC-REP-020) y vuelve a ella sin confirmacion.

    ``requiere_checkin_en_entrega`` (MVP v2, UAT-009): con trabajos
    realizados, el equipo no se entrega sin el check-in (si se pudieron
    verificar sus funciones basicas), que se registra despues del control
    y define la garantia de cada trabajo. Solo CLIENTE_EXTERNO: RT_INTERNO
    no se entrega a un cliente y la garantia RMA conserva su circuito.

    ``autoriza_trabajos_al_definirse`` (DEC-AJ-98, P-50): donde se exige la
    autorizacion, todo trabajo con precio queda autorizado al definirse y
    la decision del cliente deja de ser una etapa que lo detiene. Con
    ``False`` rige la regla anterior (DEC-AJ-23 y DEC-AJ-97): solo el
    trabajo que agrego Recepcion con precio se autoriza solo; los del
    Taller y los que se incorporaron sin precio esperan la decision. Es la
    regla con la que se crearon las Ordenes anteriores que todavia esperan
    al cliente.
    """

    condicion_comercial: str
    requiere_comprobante_recepcion: bool
    requiere_notificacion: bool
    requiere_entrega_cliente: bool
    requiere_informar_rt: bool
    requiere_autorizacion_cliente: bool
    requiere_confirmacion_recepcion: bool
    requiere_checkin_en_entrega: bool
    autoriza_trabajos_al_definirse: bool = False


_POLITICAS: dict[OrigenOrden, PoliticaOrigen] = {
    OrigenOrden.CLIENTE_EXTERNO: PoliticaOrigen(
        condicion_comercial=CondicionComercial.COBRABLE,
        requiere_comprobante_recepcion=True,
        requiere_notificacion=True,
        requiere_entrega_cliente=True,
        requiere_informar_rt=False,
        requiere_autorizacion_cliente=True,
        requiere_confirmacion_recepcion=True,
        requiere_checkin_en_entrega=True,
        autoriza_trabajos_al_definirse=True,
    ),
    OrigenOrden.RT_INTERNO: PoliticaOrigen(
        condicion_comercial=CondicionComercial.NO_COBRABLE_AL_CLIENTE,
        requiere_comprobante_recepcion=False,
        requiere_notificacion=False,
        requiere_entrega_cliente=False,
        requiere_informar_rt=True,
        requiere_autorizacion_cliente=False,
        requiere_confirmacion_recepcion=False,
        requiere_checkin_en_entrega=False,
    ),
    OrigenOrden.RMA_GARANTIA_REPARACION: PoliticaOrigen(
        condicion_comercial=CondicionComercial.NO_COBRABLE,
        requiere_comprobante_recepcion=True,
        requiere_notificacion=True,
        requiere_entrega_cliente=True,
        requiere_informar_rt=False,
        requiere_autorizacion_cliente=False,
        requiere_confirmacion_recepcion=True,
        requiere_checkin_en_entrega=False,
    ),
}


def configurar_autorizacion_automatica(activa: bool) -> None:
    """Contingencia de DEC-AJ-98 (P-50): con ``False`` rige la regla
    anterior (``autoriza_trabajos_al_definirse`` apagada en Cliente
    Externo). Las autorizaciones AUTOMATICA ya registradas se siguen
    leyendo. Lo llama el arranque con ``RMA_AUTORIZACION_AUTOMATICA``."""
    actual = _POLITICAS[OrigenOrden.CLIENTE_EXTERNO]
    _POLITICAS[OrigenOrden.CLIENTE_EXTERNO] = replace(
        actual, autoriza_trabajos_al_definirse=activa
    )


def politica_de(origen: OrigenOrden) -> PoliticaOrigen:
    """La ``PoliticaOrigen`` declarada para ese Origen.

    Los tres valores de ``OrigenOrden`` tienen entrada en ``_POLITICAS``,
    asi que esto nunca deberia fallar con los origenes actuales del
    dominio; si en el futuro se agrega un Origen al enum sin agregarle
    politica, es un error de programacion y ``KeyError`` es lo correcto.
    """
    return _POLITICAS[origen]
