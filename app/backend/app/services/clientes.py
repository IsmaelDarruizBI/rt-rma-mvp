"""Busqueda de clientes por DNI (MVP v2, UAT-010).

El MVP no tiene padron de clientes: los clientes viven dentro de sus
Ordenes. Buscar por DNI primero mira esas Ordenes (``clientes_con_dni``);
solo si no aparece, la capa de aplicacion puede consultar una fuente
externa autorizada. Nada se guarda en la busqueda: Recepcion revisa el
resultado, lo corrige si hace falta y recien entonces crea la Orden.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime

from app.domain.models import Cliente, OrdenReparacion, Usuario

from . import permisos
from .autorizacion import validar_alguno_de
from .edicion_administrativa import admite_cambios
from .exceptions import PrecondicionInvalidaError
from .workflow import registrar_accion_funcional

# REQ005: datos del cliente modificados desde una Orden (EV-REP-050).
ACCION_DATOS_CLIENTE = "ACC-REP-087"


class ClienteExistenteError(PrecondicionInvalidaError):
    """Ya hay otro cliente con ese DNI: se reutiliza, no se duplica."""

    codigo = "CLIENTE_EXISTENTE"


# DNI argentino: 7 u 8 digitos (sin puntos). Se aceptan puntos, espacios o
# guiones al escribirlo.
_SEPARADORES = re.compile(r"[\s.\-]")
_DNI = re.compile(r"\d{7,8}")
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_CAMPOS_EDITABLES = (
    ("nombre_apellido", "Nombre y apellido"),
    ("telefono", "Teléfono"),
    ("email", "Email"),
)


def normalizar_dni(texto: str | None) -> str:
    """El DNI solo con digitos, o un error si no es un DNI valido.

    Sin ceros a la izquierda de mas: "07.123.456" y "7123456" son el mismo
    documento.
    """
    limpio = _SEPARADORES.sub("", texto or "")
    if not _DNI.fullmatch(limpio):
        raise PrecondicionInvalidaError(
            "El DNI debe tener 7 u 8 digitos (sin letras)."
        )
    sin_ceros = limpio.lstrip("0")
    if len(sin_ceros) < 7:
        raise PrecondicionInvalidaError(
            "El DNI debe tener 7 u 8 digitos (sin letras)."
        )
    return sin_ceros


def dni_opcional(texto: str | None) -> str | None:
    """Para el alta: sin DNI es valido (carga manual); con DNI, se valida."""
    if texto is None or not texto.strip():
        return None
    return normalizar_dni(texto)


@dataclass(frozen=True)
class ClienteConocido:
    """Un cliente que ya tiene Ordenes con ese DNI (el dato mas reciente)."""

    cliente_id: str
    nombre_apellido: str
    telefono: str
    email: str | None
    # VAL-38: un Cliente registrado sin Ordenes (por ejemplo, conservado
    # por la inicializacion de UAT 1) no tiene ultima Orden.
    ultima_orden_id: str | None
    ultima_fecha: datetime | None
    ordenes: int


def clientes_con_dni(
    ordenes: Iterable[OrdenReparacion],
    dni: str,
    registrados: Iterable[Cliente] = (),
) -> list[ClienteConocido]:
    """Clientes de nuestras Ordenes con ese DNI, el mas reciente primero.

    Agrupa por ID de cliente y toma los datos de su Orden mas reciente.
    Mas de uno (por ejemplo, un DNI cargado con otro cliente) es ambiguo:
    Recepcion elige.
    """
    por_cliente: dict[str, list[OrdenReparacion]] = {}
    for orden in ordenes:
        cliente = orden.cliente
        if cliente is not None and cliente.dni == dni:
            por_cliente.setdefault(cliente.id, []).append(orden)
    conocidos = []
    for cliente_id, del_cliente in por_cliente.items():
        # Desempata por numero de Orden (correlativo): dos altas en el mismo
        # instante igual tienen un orden.
        ultima = max(
            del_cliente, key=lambda orden: (orden.created_at, orden.id)
        )
        conocidos.append(
            ClienteConocido(
                cliente_id=cliente_id,
                nombre_apellido=ultima.cliente.nombre_apellido,
                telefono=ultima.cliente.telefono,
                email=ultima.cliente.email,
                ultima_orden_id=ultima.id,
                ultima_fecha=ultima.created_at,
                ordenes=len(del_cliente),
            )
        )
    conocidos = sorted(
        conocidos,
        key=lambda conocido: (conocido.ultima_fecha, conocido.ultima_orden_id),
        reverse=True,
    )
    # VAL-38: los Clientes registrados con ese DNI que no tienen Ordenes
    # tambien son conocidos (sin ellos, el alta crearia otro Cliente con
    # el mismo DNI y la base lo rechaza: documento_cliente_numero_unico).
    vistos = {conocido.cliente_id for conocido in conocidos}
    registrados = list(registrados)
    # REQ005: los datos vigentes son los del registro del cliente (se
    # corrigen desde cualquier Orden), no los de la copia de su ultima Orden.
    vigentes = {registrado.id: registrado for registrado in registrados}
    conocidos = [
        replace(
            conocido,
            nombre_apellido=vigentes[conocido.cliente_id].nombre_apellido,
            telefono=vigentes[conocido.cliente_id].telefono
            or conocido.telefono,
            email=vigentes[conocido.cliente_id].email,
        )
        if conocido.cliente_id in vigentes
        else conocido
        for conocido in conocidos
    ]
    for registrado in registrados:
        if registrado.id not in vistos:
            vistos.add(registrado.id)
            conocidos.append(
                ClienteConocido(
                    cliente_id=registrado.id,
                    nombre_apellido=registrado.nombre_apellido,
                    telefono=registrado.telefono,
                    email=registrado.email,
                    ultima_orden_id=None,
                    ultima_fecha=None,
                    ordenes=0,
                )
            )
    return conocidos


def cliente_para_orden(
    ordenes: Iterable[OrdenReparacion],
    *,
    cliente: Cliente,
    reutilizado: bool,
    registrados: Iterable[Cliente] = (),
) -> Cliente:
    """El cliente de una Orden nueva, sin duplicar uno que ya existe.

    ``reutilizado``: Recepcion eligio un cliente conocido (viene su ID) y
    sus datos pueden traer correcciones. Sin DNI no hay como reconocerlo.
    Con DNI:

    - nuevo (sin ID) y ese DNI ya es de un cliente: se rechaza para que se
      reutilice ese cliente (o se corrija el DNI), nunca se duplica;
    - reutilizado con un DNI que es de OTRO cliente: tambien se rechaza.
      Si el DNI cambio y nadie mas lo tiene, es una correccion.
    """
    if cliente.dni is None:
        return cliente
    con_ese_dni = clientes_con_dni(ordenes, cliente.dni, registrados)
    ids = {conocido.cliente_id for conocido in con_ese_dni}
    if not ids or (reutilizado and cliente.id in ids):
        # REQ005: reutilizar un cliente sin informar el email no lo borra.
        for conocido in con_ese_dni:
            if conocido.cliente_id == cliente.id and cliente.email is None:
                return cliente.model_copy(update={"email": conocido.email})
        return cliente
    otro = con_ese_dni[0]
    raise ClienteExistenteError(
        f"Ya existe un cliente con el DNI {cliente.dni} "
        f"({otro.nombre_apellido}): usá sus datos con «Buscar datos» o "
        "corregí el DNI."
    )


def modificar_datos_cliente(
    orden: OrdenReparacion,
    *,
    vigente: Cliente | None,
    nombre_apellido: str,
    telefono: str,
    email: str | None,
    usuario: Usuario,
    fecha: datetime,
) -> tuple[OrdenReparacion, Cliente] | None:
    """REQ005: corregir nombre, telefono y email desde cualquier Orden.

    ``vigente``: el cliente como esta registrado hoy (``None``: solo existe
    en la copia de la Orden). Devuelve la Orden con el cambio anotado en el
    historial y los datos nuevos, o ``None`` si no cambia nada. El DNI no se
    modifica aca y los documentos emitidos conservan su copia.
    """
    validar_alguno_de(usuario, permisos.INGRESO_CORREGIR)
    if orden.cliente is None:
        raise PrecondicionInvalidaError(
            f"La Orden {orden.id} es de un Equipo RT: no tiene cliente."
        )
    nombre = nombre_apellido.strip()
    numero = telefono.strip()
    correo = (email or "").strip() or None
    if not nombre or not numero:
        raise PrecondicionInvalidaError(
            "El nombre y apellido y el telefono son obligatorios."
        )
    if correo is not None and not _EMAIL.fullmatch(correo):
        raise PrecondicionInvalidaError(f"El email «{correo}» no es valido.")
    nuevos = {
        "nombre_apellido": nombre,
        "telefono": numero,
        "email": correo,
    }
    actual = vigente or orden.cliente
    cambios = [
        f"{etiqueta}: {getattr(actual, campo) or '(vacio)'} -> "
        f"{nuevos[campo] or '(vacio)'}"
        for campo, etiqueta in _CAMPOS_EDITABLES
        if (getattr(actual, campo) or None) != nuevos[campo]
    ]
    cliente = orden.cliente.model_copy(update=nuevos)
    # En una Orden cerrada la copia no se toca: solo cuenta el registro.
    # REQ023 (C-01): dentro de la edicion administrativa, si.
    if not cambios and (not admite_cambios(orden) or cliente == orden.cliente):
        return None
    orden = registrar_accion_funcional(
        orden,
        accion_id=ACCION_DATOS_CLIENTE,
        accion="DATOS_CLIENTE_MODIFICADOS",
        fecha=fecha,
        usuario_id=usuario.id,
        observacion="; ".join(cambios)
        or "La Orden toma los datos vigentes del cliente",
    )
    if admite_cambios(orden):
        orden.cliente = cliente
    return orden, cliente
