"""Buscar los datos de un cliente por DNI (MVP v2, UAT-010).

    buscar_cliente_por_dni   1. nuestras Ordenes (cliente ya conocido)
                             2. si no esta y hay una fuente externa
                                autorizada configurada: esa fuente, con
                                limite de consultas
                             3. si no: se carga a mano

Solo lee: no guarda nada. Recepcion revisa y corrige el resultado antes de
crear la Orden, y la carga manual siempre sigue disponible.
"""

from dataclasses import dataclass, field, replace

from app.domain.busqueda_clientes import (
    LIMITE_RESULTADOS,
    ClienteEncontrado,
    CriterioBusqueda,
    clasificar_busqueda,
)
from app.domain.models import Cliente, OrdenReparacion
from app.integraciones import EstadoFuente, PersonaExterna
from app.services import (
    ClienteConocido,
    EntidadNoEncontradaError,
    clientes_con_dni,
    normalizar_dni,
    permisos,
    validar_alguno_de,
)
from app.services.clientes import modificar_datos_cliente
from app.services.edicion_administrativa import admite_cambios

from .contexto import ApplicationContext

ROLES_BUSQUEDA_CLIENTE = permisos.CLIENTE_BUSCAR


class EstadoBusqueda:
    ENCONTRADO = "ENCONTRADO"
    AMBIGUO = "AMBIGUO"
    SIN_RESULTADOS = "SIN_RESULTADOS"
    NO_DISPONIBLE = "NO_DISPONIBLE"
    LIMITE = "LIMITE"
    # Ninguna fuente externa autorizada configurada.
    NO_HABILITADA = "NO_HABILITADA"


ORIGEN_BASE = "BASE"
ORIGEN_EXTERNO = "EXTERNO"


@dataclass(frozen=True)
class BusquedaCliente:
    dni: str
    estado: str
    mensaje: str
    origen: str | None = None
    conocidos: tuple[ClienteConocido, ...] = field(default_factory=tuple)
    externos: tuple[PersonaExterna, ...] = field(default_factory=tuple)
    fuente: str | None = None


def buscar_cliente_por_dni(
    contexto: ApplicationContext,
    *,
    dni: str,
    usuario_id: str,
    incluir_externa: bool = True,
) -> BusquedaCliente:
    """Primero nuestra base; despues, solo si hay, una fuente autorizada.

    ``incluir_externa=False``: solo nuestra base (la comprobacion previa al
    crear una Orden no consulta afuera).
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    validar_alguno_de(usuario, ROLES_BUSQUEDA_CLIENTE)
    dni = normalizar_dni(dni)

    # VAL-38: tambien los Clientes registrados sin Ordenes (por ejemplo,
    # los que conservo la inicializacion de UAT 1).
    conocidos = tuple(
        clientes_con_dni(
            contexto.ordenes.listar_por_dni_cliente(dni),
            dni,
            contexto.ordenes.clientes_por_dni(dni),
        )
    )
    if len(conocidos) == 1:
        return BusquedaCliente(
            dni=dni,
            estado=EstadoBusqueda.ENCONTRADO,
            origen=ORIGEN_BASE,
            conocidos=conocidos,
            mensaje="Ya es cliente: revisá sus datos antes de usarlos.",
        )
    if conocidos:
        return BusquedaCliente(
            dni=dni,
            estado=EstadoBusqueda.AMBIGUO,
            origen=ORIGEN_BASE,
            conocidos=conocidos,
            mensaje="Hay más de un cliente con ese DNI: elegí el correcto.",
        )

    if not incluir_externa:
        return BusquedaCliente(
            dni=dni,
            estado=EstadoBusqueda.SIN_RESULTADOS,
            mensaje="No está en nuestra base.",
        )
    fuente = contexto.fuente_personas
    if fuente is None:
        return BusquedaCliente(
            dni=dni,
            estado=EstadoBusqueda.NO_HABILITADA,
            mensaje=(
                "No está en nuestra base y no hay una fuente externa "
                "habilitada: cargá el nombre y apellido a mano."
            ),
        )
    if not contexto.limitador_personas.permitir():
        return BusquedaCliente(
            dni=dni,
            estado=EstadoBusqueda.LIMITE,
            fuente=fuente.nombre,
            mensaje="Demasiadas búsquedas seguidas: esperá unos segundos.",
        )
    try:
        resultado = fuente.consultar(dni)
    except Exception:  # una fuente caida no rompe el alta
        resultado = None
    if resultado is None or resultado.estado == EstadoFuente.NO_DISPONIBLE:
        return BusquedaCliente(
            dni=dni,
            estado=EstadoBusqueda.NO_DISPONIBLE,
            fuente=fuente.nombre,
            mensaje=(
                "La fuente externa no respondió: cargá el nombre y apellido "
                "a mano."
            ),
        )
    if not resultado.personas:
        return BusquedaCliente(
            dni=dni,
            estado=EstadoBusqueda.SIN_RESULTADOS,
            fuente=fuente.nombre,
            mensaje=(
                "La fuente externa no tiene datos para ese DNI: cargá el "
                "nombre y apellido a mano."
            ),
        )
    unica = len(resultado.personas) == 1
    return BusquedaCliente(
        dni=dni,
        estado=EstadoBusqueda.ENCONTRADO if unica else EstadoBusqueda.AMBIGUO,
        origen=ORIGEN_EXTERNO,
        externos=resultado.personas,
        fuente=fuente.nombre,
        mensaje=(
            "Revisá y corregí el nombre y apellido antes de usarlo."
            if unica
            else "Más de un resultado: elegí el correcto y revisalo."
        ),
    )


def cliente_vigente(contexto: ApplicationContext, orden_id: str) -> Cliente:
    """REQ005: el cliente de la Orden con sus datos de hoy (la copia de una
    Orden cerrada conserva los de entonces)."""
    orden = contexto.ordenes.obtener(orden_id)
    if orden.cliente is None:
        raise EntidadNoEncontradaError(
            f"La Orden {orden.id} es de un Equipo RT: no tiene cliente."
        )
    return con_datos_vigentes(contexto, orden.cliente)


def con_datos_vigentes(
    contexto: ApplicationContext, cliente: Cliente
) -> Cliente:
    """``cliente`` (la copia de una Orden) con su nombre, telefono y email
    de hoy. El DNI es el de la copia: no se edita."""
    vigente = contexto.ordenes.cliente_registrado(cliente.id)
    if vigente is None:
        return cliente
    return cliente.model_copy(
        update={
            "nombre_apellido": vigente.nombre_apellido,
            "telefono": vigente.telefono or cliente.telefono,
            "email": vigente.email,
        }
    )


def editar_cliente_de_orden(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    nombre_apellido: str,
    telefono: str,
    email: str | None,
) -> OrdenReparacion:
    """REQ005: corrige los datos del cliente desde una Orden en cualquier
    estado. Siempre cambia el registro del cliente; la copia de la Orden,
    solo si sigue abierta (E1: una cerrada no cambia, y sus documentos
    tampoco). El cambio queda en el historial de la Orden."""
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha = contexto.ahora()
    # No usa ``orden_para_modificar``: vale tambien sobre una Orden cerrada.
    with contexto.transaccion():
        previa = contexto.ordenes.obtener_para_modificar(orden_id)
        resultado = modificar_datos_cliente(
            previa,
            vigente=None
            if previa.cliente is None
            else contexto.ordenes.cliente_registrado(previa.cliente.id),
            nombre_apellido=nombre_apellido,
            telefono=telefono,
            email=email,
            usuario=usuario,
            fecha=fecha,
        )
        if resultado is None:
            return previa
        orden, cliente = resultado
        # REQ023 (C-01): en la edicion administrativa la Orden entregada se
        # guarda entera, como una abierta.
        abierta = admite_cambios(previa)
        contexto.ordenes.actualizar_cliente(
            cliente,
            orden_id=orden.id,
            # La Orden abierta se guarda entera, con su historial.
            paso=None if abierta else orden.historial[-1],
        )
        if abierta:
            contexto.ordenes.guardar(orden)
    return orden


# --- REQ013: buscador de clientes y equipos ----------------------------


@dataclass(frozen=True)
class ResultadoBusquedaClientes:
    q: str
    criterio: str
    mensaje: str
    limite: int
    # Hay mas coincidencias que el tope: conviene precisar la busqueda.
    truncado: bool
    clientes: tuple[ClienteEncontrado, ...] = field(default_factory=tuple)


def buscar_clientes(
    contexto: ApplicationContext, *, q: str, usuario_id: str
) -> ResultadoBusquedaClientes:
    """REQ013: clientes por DNI, IMEI (o identificador provisional) o
    nombre, con sus Equipos. Solo lee.

    Con menos de 3 caracteres (o un numero que no es DNI ni IMEI) no se
    busca: lista vacia y ``criterio`` INSUFICIENTE con un mensaje, no un
    error (el buscador consulta mientras se escribe).
    """
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    validar_alguno_de(usuario, ROLES_BUSQUEDA_CLIENTE)
    criterio = clasificar_busqueda(q)
    texto = (q or "").strip()
    if criterio.criterio == CriterioBusqueda.INSUFICIENTE:
        return ResultadoBusquedaClientes(
            q=texto,
            criterio=criterio.criterio,
            limite=LIMITE_RESULTADOS,
            truncado=False,
            mensaje=(
                "Escribí al menos 3 letras del nombre, un DNI (7 u 8 "
                "dígitos) o un IMEI (14 a 16 dígitos)."
            ),
        )
    encontrados = contexto.ordenes.buscar_clientes(
        criterio, LIMITE_RESULTADOS + 1
    )
    truncado = len(encontrados) > LIMITE_RESULTADOS
    encontrados = encontrados[:LIMITE_RESULTADOS]
    if not encontrados:
        mensaje = "No hay clientes que coincidan."
    elif truncado:
        mensaje = (
            f"Se muestran los {LIMITE_RESULTADOS} más recientes: precisá "
            "la búsqueda."
        )
    else:
        mensaje = f"{len(encontrados)} cliente(s) encontrado(s)."
    # D-2 (13/12/2026): el codigo de una Orden abierta de OTRO cliente solo
    # se informa a quien puede consultar Ordenes; al resto se le avisa sin
    # el codigo. Nunca se informan datos de ese otro cliente.
    if not usuario.tiene_alguno(permisos.ORDENES_CONSULTAR):
        encontrados = [
            replace(
                c,
                equipos=tuple(
                    replace(e, orden_abierta_id=None)
                    if e.orden_abierta_otro_cliente
                    else e
                    for e in c.equipos
                ),
            )
            for c in encontrados
        ]
    return ResultadoBusquedaClientes(
        q=texto,
        criterio=criterio.criterio,
        mensaje=mensaje,
        limite=LIMITE_RESULTADOS,
        truncado=truncado,
        clientes=tuple(encontrados),
    )
