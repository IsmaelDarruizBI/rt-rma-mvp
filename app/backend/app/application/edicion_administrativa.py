"""REQ023 (DEC-AJ-99): edicion administrativa de una Orden entregada.

Un unico comando guarda, en una sola transaccion, todas las correcciones
que el usuario preparo sobre una Orden entregada. No hay un mecanismo de
edicion paralelo: cada operacion es el caso de uso de siempre (editar el
cliente, registrar un pago, ajustar la garantia...) ejecutado bajo el
override (``services.edicion_administrativa``), que es lo unico que levanta
la restriccion por estado. Las validaciones de integridad de cada caso de
uso siguen igual.

Como se encadenan sin escribir nada hasta el final:

- el contexto se reemplaza (``dataclasses.replace``) por uno cuyo
  repositorio de Ordenes y de catalogos son **capas en memoria**: la Orden
  se lee una vez (con su bloqueo) y cada caso de uso lee y "guarda" la copia
  en memoria; los cambios de stock se acumulan igual. Solo la Orden de la
  edicion puede guardarse: cualquier otra se rechaza;
- al terminar, si nada fallo, se aplica el stock acumulado y se guarda la
  Orden una sola vez, con la edicion (quien, rol, cuando, motivo, cambios
  con valor anterior y nuevo) agregada y el paso ACC-REP-088 en el
  historial. Si algo falla, no se escribe nada;
- la vista previa hace lo mismo y descarta el resultado.

Concurrencia (Z-01): el pedido trae ``version_esperada``, la huella de la
Orden que vio el usuario (``version_de``). Si la Orden cambio, 409
``ORDEN_MODIFICADA`` y no se aplica nada. La idempotencia de los reintentos
la da la clave del encabezado (``api.idempotencia``).

La Orden sigue ENTREGADA (D2): el estado, el proceso y la fecha de cierre
no se mueven, y no se registra ninguna Ejecucion, entrega, autorizacion del
cliente ni movimiento financiero que no se haya pedido.
"""

import dataclasses
import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import ValidationError

from app.domain.models import (
    CambioEdicion,
    ClaseAjuste,
    EdicionAdministrativa,
    Equipo,
    OrdenReparacion,
    ResultadoCheckin,
    TipoDescuento,
)
from app.repositories.exceptions import EntidadPersistidaNoEncontradaError
from app.services import permisos
from app.services.autorizacion import validar_actor
from app.services.correcciones_administrativas import (
    anular_trabajo,
    avisos_de_anulacion,
    corregir_entrega,
    registrar_repuesto_usado,
    registrar_trabajo_realizado,
)
from app.services.documentos import (
    contenido_comprobante_entrega,
    registrar_documento,
)
from app.services.edicion_administrativa import (
    ACCION_EDICION_ADMINISTRATIVA,
    OverrideAdministrativo,
    correcciones_de_ejecucion,
    edicion_habilitada,
    entrega_vigente,
    es_editable_administrativamente,
    motivo_de_la_edicion,
    override_administrativo,
)
from app.services.exceptions import (
    DatosInvalidosError,
    EntidadNoEncontradaError,
    PrecondicionInvalidaError,
)
from app.services.identificadores import nuevo_id
from app.services.inventario_global import cantidad_reservada_global
from app.services.workflow import registrar_accion_funcional

from .cierre import registrar_checkin, registrar_pago_de_orden
from .clientes import editar_cliente_de_orden
from .contexto import ApplicationContext
from .custodia import (
    agregar_observacion_recepcion,
    corregir_ingreso,
    editar_equipo,
    registrar_imei_real,
)
from .documentos import (
    contexto_documentos,
    emitir_comprobante_recepcion,
)
from .finanzas import (
    anular_pago_de_orden,
    aplicar_descuento_de_orden,
    corregir_ajuste_de_orden,
    registrar_devolucion_de_dinero,
    revertir_ajuste_de_orden,
)
from .garantias import ajustar_garantia, ajustar_garantia_orden
from .identificadores import siguiente_detalle_id
from .indicador_garantia import marcar_indicador_garantia
from .ingreso import tipo_para_detalle
from .lotes import estado_de_lotes, registrar_devolucion_insumo
from .precio_trabajo import modificar_precio_trabajo


class OrdenModificadaError(PrecondicionInvalidaError):
    """La Orden cambio desde que el usuario la abrio (409)."""

    codigo = "ORDEN_MODIFICADA"


class EdicionDesactivadaError(PrecondicionInvalidaError):
    """La edicion administrativa esta desactivada (contingencia, 409)."""

    codigo = "EDICION_DESACTIVADA"


class OrdenNoEditableError(PrecondicionInvalidaError):
    """La Orden no admite la edicion administrativa (409)."""

    codigo = "ORDEN_NO_EDITABLE"


def version_de(orden: OrdenReparacion) -> str:
    """La huella de la Orden para el control de concurrencia (Z-01)."""
    return hashlib.sha256(
        orden.model_dump_json().encode("utf-8")
    ).hexdigest()[:32]


@dataclass(frozen=True)
class OperacionEdicion:
    """Una correccion de la edicion: su tipo y sus datos."""

    tipo: str
    datos: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ResultadoEdicion:
    orden: OrdenReparacion
    edicion: EdicionAdministrativa
    avisos: tuple[str, ...]
    aplicada: bool


# --- capas en memoria --------------------------------------------------------


class _OrdenesEnEdicion:
    """El repositorio de Ordenes visto desde la edicion: la Orden editada
    vive en memoria hasta el final; las demas solo se leen."""

    def __init__(self, real, orden_id: str) -> None:
        self._real = real
        self._orden_id = orden_id
        self.orden: OrdenReparacion | None = None
        self.clientes: list[tuple[Any, str]] = []

    def _exigir_propia(self, orden_id: str) -> None:
        if orden_id != self._orden_id:
            raise PrecondicionInvalidaError(
                "La edicion administrativa solo modifica su propia Orden."
            )

    def cargar(self) -> OrdenReparacion:
        self.orden = self._real.obtener_para_modificar(self._orden_id)
        return self.orden

    def obtener_para_modificar(self, orden_id: str) -> OrdenReparacion:
        self._exigir_propia(orden_id)
        return self.orden.model_copy(deep=True)

    def obtener(self, orden_id: str) -> OrdenReparacion:
        if orden_id == self._orden_id:
            return self.orden.model_copy(deep=True)
        return self._real.obtener(orden_id)

    def guardar(self, orden: OrdenReparacion) -> None:
        self._exigir_propia(orden.id)
        self.orden = orden.model_copy(deep=True)

    def actualizar_cliente(self, cliente, *, orden_id: str, paso=None) -> None:
        self._exigir_propia(orden_id)
        self.clientes.append((cliente, orden_id))

    def reservar_codigo(self) -> str:
        raise PrecondicionInvalidaError(
            "La edicion administrativa no crea Ordenes."
        )

    def _con_la_propia(self, ordenes) -> list[OrdenReparacion]:
        # Los saldos ven los movimientos que la edicion lleva en memoria.
        otras = [o for o in ordenes if o.id != self._orden_id]
        if self.orden is not None:
            otras.append(self.orden.model_copy(deep=True))
        return otras

    def listar_con_reservas(self, *args, **kwargs) -> list[OrdenReparacion]:
        return self._con_la_propia(
            self._real.listar_con_reservas(*args, **kwargs)
        )

    def listar_con_movimientos(
        self, *args, **kwargs
    ) -> list[OrdenReparacion]:
        return self._con_la_propia(
            self._real.listar_con_movimientos(*args, **kwargs)
        )

    def __getattr__(self, nombre: str):
        # Consultas: van al repositorio real.
        return getattr(self._real, nombre)


class _CatalogosEnEdicion:
    """El catalogo visto desde la edicion: el stock que cambia se acumula
    y se aplica al final. Los movimientos generales de stock no son parte
    de la edicion (16.1: no amplia operaciones generales de inventario)."""

    def __init__(self, real) -> None:
        self._real = real
        self.stock: dict[str, Decimal] = {}

    def obtener_insumo(self, insumo_id: str):
        insumo = self._real.obtener_insumo(insumo_id)
        if insumo_id in self.stock:
            return insumo.model_copy(
                update={"stock_fisico": self.stock[insumo_id]}
            )
        return insumo

    def actualizar_stock_insumo(self, insumo_id: str, stock) -> None:
        self.stock[insumo_id] = Decimal(stock)

    def registrar_movimiento_stock(self, *args, **kwargs):
        raise PrecondicionInvalidaError(
            "La edicion administrativa no registra movimientos generales de "
            "stock: el inventario se regulariza con sus propios servicios."
        )

    def __getattr__(self, nombre: str):
        return getattr(self._real, nombre)


# --- operaciones -------------------------------------------------------------

Manejador = Callable[[ApplicationContext, str, str, dict], None]


def _decimal(datos: dict, clave: str) -> Decimal:
    try:
        valor = Decimal(str(datos[clave]))
    except (KeyError, ArithmeticError, ValueError) as exc:
        raise DatosInvalidosError(f"Falta o no es valido «{clave}».") from exc
    if not valor.is_finite():
        raise DatosInvalidosError(f"«{clave}» no es un numero valido.")
    return valor


def _texto(datos: dict, clave: str) -> str:
    valor = datos.get(clave)
    if not isinstance(valor, str) or not valor.strip():
        raise DatosInvalidosError(f"Falta «{clave}».")
    return valor


def _editar_cliente(contexto, orden_id, usuario_id, datos) -> None:
    editar_cliente_de_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=usuario_id,
        nombre_apellido=_texto(datos, "nombre_apellido"),
        telefono=_texto(datos, "telefono"),
        email=datos.get("email"),
    )


def _editar_equipo(contexto, orden_id, usuario_id, datos) -> None:
    editar_equipo(
        contexto,
        orden_id=orden_id,
        usuario_id=usuario_id,
        equipo=Equipo.model_validate(datos["equipo"]),
        motivo=motivo_de_la_edicion(datos.get("motivo")),
        confirmado=bool(datos.get("confirmado", False)),
    )


def _registrar_imei(contexto, orden_id, usuario_id, datos) -> None:
    registrar_imei_real(
        contexto,
        orden_id=orden_id,
        usuario_id=usuario_id,
        imei=_texto(datos, "imei"),
        motivo=motivo_de_la_edicion(datos.get("motivo")),
        confirmado=bool(datos.get("confirmado", False)),
    )


def _corregir_ingreso(contexto, orden_id, usuario_id, datos) -> None:
    corregir_ingreso(
        contexto,
        orden_id=orden_id,
        usuario_id=usuario_id,
        motivo=motivo_de_la_edicion(datos.get("motivo")),
        falla_reportada=datos.get("falla_reportada"),
        estado_fisico=datos.get("estado_fisico"),
        observaciones=datos.get("observaciones"),
    )


def _agregar_nota(contexto, orden_id, usuario_id, datos) -> None:
    agregar_observacion_recepcion(
        contexto,
        orden_id=orden_id,
        usuario_id=usuario_id,
        texto=_texto(datos, "texto"),
        interna=bool(datos.get("interna", False)),
    )


def _corregir_checkin(contexto, orden_id, usuario_id, datos) -> None:
    registrar_checkin(
        contexto,
        orden_id=orden_id,
        usuario_id=usuario_id,
        resultado=ResultadoCheckin(_texto(datos, "resultado")),
        motivo=motivo_de_la_edicion(datos.get("motivo")),
        observaciones=datos.get("observaciones"),
    )


def _modificar_precio(contexto, orden_id, usuario_id, datos) -> None:
    modificar_precio_trabajo(
        contexto,
        orden_id=orden_id,
        detalle_id=_texto(datos, "detalle_id"),
        usuario_id=usuario_id,
        precio=_decimal(datos, "precio"),
        motivo=motivo_de_la_edicion(datos.get("motivo")),
    )


def _registrar_trabajo(contexto, orden_id, usuario_id, datos) -> None:
    precio = datos.get("precio")
    tipo, manual = tipo_para_detalle(
        contexto,
        _texto(datos, "tipo_reparacion_id"),
        None if precio is None else _decimal(datos, "precio"),
        datos.get("precio_motivo"),
    )
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    orden = contexto.ordenes.obtener_para_modificar(orden_id)
    detalle_id = siguiente_detalle_id(orden)
    orden = registrar_trabajo_realizado(
        orden,
        detalle_id=detalle_id,
        tipo_reparacion=tipo,
        usuario=usuario,
        fecha=contexto.ahora(),
        observaciones=datos.get("observaciones"),
        descripcion=datos.get("descripcion"),
        precio_manual=manual,
    )
    nuevo = next(d for d in orden.reparaciones_detail if d.id == detalle_id)
    if nuevo.precio_pendiente:
        raise PrecondicionInvalidaError(
            "Un trabajo realizado se registra con su precio."
        )
    contexto.ordenes.guardar(orden)


def _anular_trabajo(contexto, orden_id, usuario_id, datos) -> None:
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    orden = contexto.ordenes.obtener_para_modificar(orden_id)
    orden = anular_trabajo(
        orden,
        detalle_id=_texto(datos, "detalle_id"),
        usuario=usuario,
        motivo=motivo_de_la_edicion(datos.get("motivo")),
        fecha=contexto.ahora(),
    )
    contexto.ordenes.guardar(orden)


def _devolver_repuesto(contexto, orden_id, usuario_id, datos) -> None:
    registrar_devolucion_insumo(
        contexto,
        orden_id=orden_id,
        consumo_id=_texto(datos, "consumo_id"),
        cantidad=_decimal(datos, "cantidad"),
        motivo=motivo_de_la_edicion(datos.get("motivo")),
        usuario_id=usuario_id,
    )


def _registrar_repuesto(contexto, orden_id, usuario_id, datos) -> None:
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    insumo_id = _texto(datos, "insumo_id")
    contexto.catalogos.bloquear_insumos([insumo_id])
    insumo = contexto.catalogos.obtener_insumo(insumo_id)
    cantidad = _decimal(datos, "cantidad")
    reservado = cantidad_reservada_global(
        insumo_id,
        (
            o
            for o in contexto.ordenes.listar_con_reservas([insumo_id])
            if o.id != orden_id
        ),
    )
    lote_id = datos.get("lote_id") or None
    if lote_id is not None and not isinstance(lote_id, str):
        raise DatosInvalidosError("lote_id es un texto.")
    orden = registrar_repuesto_usado(
        contexto.ordenes.obtener_para_modificar(orden_id),
        detalle_id=_texto(datos, "detalle_id"),
        insumo=insumo,
        cantidad=cantidad,
        usuario=usuario,
        fecha=contexto.ahora(),
        motivo=motivo_de_la_edicion(datos.get("motivo")),
        reservado=reservado,
        lote_id=lote_id,
        lotes=estado_de_lotes(contexto, insumo),
    )
    contexto.catalogos.actualizar_stock_insumo(
        insumo.id, insumo.stock_fisico - cantidad
    )
    contexto.ordenes.guardar(orden)


def _registrar_pago(contexto, orden_id, usuario_id, datos) -> None:
    registrar_pago_de_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=usuario_id,
        monto=_decimal(datos, "monto"),
        metodo=_texto(datos, "metodo"),
        referencia=datos.get("referencia"),
    )


def _anular_pago(contexto, orden_id, usuario_id, datos) -> None:
    anular_pago_de_orden(
        contexto,
        orden_id=orden_id,
        pago_id=_texto(datos, "pago_id"),
        usuario_id=usuario_id,
        motivo=motivo_de_la_edicion(datos.get("motivo")),
    )


def _devolver_dinero(contexto, orden_id, usuario_id, datos) -> None:
    registrar_devolucion_de_dinero(
        contexto,
        orden_id=orden_id,
        pago_id=_texto(datos, "pago_id"),
        usuario_id=usuario_id,
        monto=_decimal(datos, "monto"),
        medio=_texto(datos, "medio"),
        motivo=motivo_de_la_edicion(datos.get("motivo")),
        referencia=datos.get("referencia"),
    )


def _aplicar_ajuste(contexto, orden_id, usuario_id, datos) -> None:
    tipo = datos.get("tipo")
    valor = datos.get("valor")
    aplicar_descuento_de_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=usuario_id,
        tipo=None if tipo is None else TipoDescuento(tipo),
        valor=None if valor is None else _decimal(datos, "valor"),
        motivo=motivo_de_la_edicion(datos.get("motivo")),
        clase=ClaseAjuste(datos.get("clase", ClaseAjuste.DESCUENTO.value)),
        detalle_id=datos.get("detalle_id"),
    )


def _revertir_ajuste(contexto, orden_id, usuario_id, datos) -> None:
    revertir_ajuste_de_orden(
        contexto,
        orden_id=orden_id,
        ajuste_id=_texto(datos, "ajuste_id"),
        usuario_id=usuario_id,
        motivo=motivo_de_la_edicion(datos.get("motivo")),
    )


def _corregir_ajuste(contexto, orden_id, usuario_id, datos) -> None:
    corregir_ajuste_de_orden(
        contexto,
        orden_id=orden_id,
        ajuste_id=_texto(datos, "ajuste_id"),
        usuario_id=usuario_id,
        tipo=TipoDescuento(_texto(datos, "tipo")),
        valor=_decimal(datos, "valor"),
        clase=ClaseAjuste(_texto(datos, "clase")),
        motivo=motivo_de_la_edicion(datos.get("motivo")),
    )


def _ajustar_garantia_orden(contexto, orden_id, usuario_id, datos) -> None:
    ajustar_garantia_orden(
        contexto,
        orden_id=orden_id,
        usuario_id=usuario_id,
        dias=int(datos["dias"]),
        motivo=motivo_de_la_edicion(datos.get("motivo")),
    )


def _marcar_indicador_garantia(contexto, orden_id, usuario_id, datos) -> None:
    """REQ024 (DEC-AJ-100): «Es una garantia», informativo."""
    valor = datos.get("es_garantia")
    if not isinstance(valor, bool):
        raise DatosInvalidosError("Falta «es_garantia» (verdadero o falso).")
    marcar_indicador_garantia(
        contexto,
        orden_id=orden_id,
        usuario_id=usuario_id,
        es_garantia=valor,
        motivo=datos.get("motivo"),
    )


def _ajustar_garantia_trabajo(contexto, orden_id, usuario_id, datos) -> None:
    ajustar_garantia(
        contexto,
        orden_id=orden_id,
        detalle_id=_texto(datos, "detalle_id"),
        usuario_id=usuario_id,
        dias=int(datos["dias"]),
        motivo=motivo_de_la_edicion(datos.get("motivo")),
    )


def _fecha(valor) -> datetime | None:
    if valor is None or isinstance(valor, datetime):
        return valor
    try:
        return datetime.fromisoformat(str(valor))
    except ValueError as exc:
        raise DatosInvalidosError("La fecha efectiva no es valida.") from exc


def _corregir_entrega(contexto, orden_id, usuario_id, datos) -> None:
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    fecha_efectiva = _fecha(datos.get("fecha_efectiva"))
    if fecha_efectiva is not None and fecha_efectiva.tzinfo is None:
        fecha_efectiva = fecha_efectiva.replace(tzinfo=contexto.zona_horaria)
    orden = corregir_entrega(
        contexto.ordenes.obtener_para_modificar(orden_id),
        usuario=usuario,
        fecha=contexto.ahora(),
        fecha_efectiva=fecha_efectiva,
        recibido_por=datos.get("recibido_por"),
        identificacion_receptor=datos.get("identificacion_receptor"),
        telefono_receptor=datos.get("telefono_receptor"),
        retira_otra_persona=datos.get("retira_otra_persona"),
        observaciones=datos.get("observaciones"),
        motivo=datos.get("motivo"),
    )
    contexto.ordenes.guardar(orden)


#: Los datos de una Ejecucion que T-05 corrige (en el detalle de la edicion).
CAMPOS_EJECUCION_CORREGIBLES = frozenset(
    {"usuario_id", "inicio", "fin", "observaciones"}
)


def _corregir_ejecucion(contexto, orden_id, usuario_id, datos) -> None:
    """T-05: la correccion de la informacion de una Ejecucion (tecnico,
    fechas u observaciones) no reescribe la Ejecucion registrada: queda en
    el detalle de la edicion (16.12), que se muestra junto a ella."""
    orden = contexto.ordenes.obtener_para_modificar(orden_id)
    ejecucion_id = _texto(datos, "ejecucion_id")
    ejecucion = next(
        (e for e in orden.ejecuciones if e.id == ejecucion_id), None
    )
    if ejecucion is None:
        raise EntidadNoEncontradaError(
            f"La Orden {orden_id} no tiene la Ejecucion {ejecucion_id}."
        )
    campo = _texto(datos, "campo")
    if campo not in CAMPOS_EJECUCION_CORREGIBLES:
        raise DatosInvalidosError(
            f"«{campo}» no es un dato corregible de la Ejecucion."
        )
    nuevo = datos.get("nuevo")
    if nuevo in (None, "") or _texto_de(nuevo) == _texto_de(
        getattr(ejecucion, campo)
    ):
        raise DatosInvalidosError(
            "La correccion de la Ejecucion no cambia el dato registrado."
        )
    _validar_dato_de_ejecucion(contexto, orden, ejecucion, campo, nuevo)
    # El valor anterior es el registrado, nunca el que manda el cliente.
    datos["anterior"] = getattr(ejecucion, campo)


def _validar_dato_de_ejecucion(contexto, orden, ejecucion, campo, nuevo):
    """T-05: el dato corregido tiene que ser valido como el registrado. El
    tecnico existe, esta activo y puede ejecutar trabajos (``EJECUCION``);
    las fechas son instantes validos y el inicio no queda despues del fin
    (con los datos vigentes de la Ejecucion, las correcciones previas
    incluidas)."""
    if campo == "usuario_id":
        if not isinstance(nuevo, str):
            raise DatosInvalidosError("El tecnico es un codigo de usuario.")
        try:
            tecnico = contexto.catalogos.obtener_usuario(nuevo)
        except EntidadPersistidaNoEncontradaError as exc:
            raise DatosInvalidosError(
                f"No existe el usuario {nuevo}."
            ) from exc
        try:
            validar_actor(tecnico, permisos.EJECUCION)
        except PrecondicionInvalidaError as exc:
            raise PrecondicionInvalidaError(
                f"{nuevo} no puede figurar como tecnico de la Ejecucion: "
                f"{exc}"
            ) from exc
        return
    if campo not in ("inicio", "fin"):
        return
    try:
        instante = datetime.fromisoformat(str(nuevo))
    except ValueError as exc:
        raise DatosInvalidosError(
            f"«{nuevo}» no es una fecha y hora valida."
        ) from exc
    if instante.tzinfo is None:
        raise DatosInvalidosError("La fecha y hora lleva su zona horaria.")
    vigentes = correcciones_de_ejecucion(orden).get(ejecucion.id, {})

    def vigente(nombre):
        if nombre in vigentes:
            valor = vigentes[nombre]
            return datetime.fromisoformat(valor) if valor else None
        return getattr(ejecucion, nombre)

    inicio = instante if campo == "inicio" else vigente("inicio")
    fin = instante if campo == "fin" else vigente("fin")
    if inicio is not None and fin is not None and inicio > fin:
        raise DatosInvalidosError(
            "El inicio de la Ejecucion no puede quedar despues de su fin."
        )
    if instante > contexto.ahora():
        raise DatosInvalidosError(
            "La fecha de la Ejecucion no puede ser futura."
        )


def _reemitir_comprobante_entrega(contexto, orden_id, usuario_id, datos):
    """X-01 (16.10): version nueva del comprobante de entrega y garantia,
    a pedido, con los datos vigentes (la entrega corregida incluida). La
    version anterior se conserva."""
    orden = contexto.ordenes.obtener_para_modificar(orden_id)
    if orden.entrega is None:
        raise PrecondicionInvalidaError(
            "La Orden no tiene una entrega registrada."
        )
    vigente = orden.model_copy(update={"entrega": entrega_vigente(orden)})
    contenido = contenido_comprobante_entrega(
        vigente, contexto_documentos(contexto, vigente)
    )
    orden, _, creado = registrar_documento(
        orden,
        contenido=contenido,
        fecha=contexto.ahora(),
        usuario_id=usuario_id,
        motivo=motivo_de_la_edicion(datos.get("motivo")),
    )
    if not creado:
        raise PrecondicionInvalidaError(
            "El comprobante de entrega vigente ya refleja los datos actuales."
        )
    contexto.ordenes.guardar(orden)


def _reemitir_orden_recepcion(contexto, orden_id, usuario_id, datos):
    """X-02 (16.10): version nueva de la Orden de Recepcion, con el caso de
    uso de siempre."""
    emitir_comprobante_recepcion(
        contexto,
        orden_id=orden_id,
        usuario_id=usuario_id,
        motivo=motivo_de_la_edicion(datos.get("motivo")),
    )


#: Las operaciones de la edicion: cada una reutiliza su caso de uso.
OPERACIONES: dict[str, Manejador] = {
    "EDITAR_CLIENTE": _editar_cliente,
    "EDITAR_EQUIPO": _editar_equipo,
    "REGISTRAR_IMEI": _registrar_imei,
    "CORREGIR_INGRESO": _corregir_ingreso,
    "AGREGAR_NOTA_RECEPCION": _agregar_nota,
    "CORREGIR_CHECKIN": _corregir_checkin,
    "MODIFICAR_PRECIO": _modificar_precio,
    "REGISTRAR_TRABAJO_REALIZADO": _registrar_trabajo,
    "ANULAR_TRABAJO": _anular_trabajo,
    "CORREGIR_EJECUCION": _corregir_ejecucion,
    "DEVOLVER_REPUESTO": _devolver_repuesto,
    "REGISTRAR_REPUESTO": _registrar_repuesto,
    "REGISTRAR_PAGO": _registrar_pago,
    "ANULAR_PAGO": _anular_pago,
    "DEVOLVER_DINERO": _devolver_dinero,
    "APLICAR_AJUSTE": _aplicar_ajuste,
    "REVERTIR_AJUSTE": _revertir_ajuste,
    "CORREGIR_AJUSTE": _corregir_ajuste,
    "AJUSTAR_GARANTIA_ORDEN": _ajustar_garantia_orden,
    "AJUSTAR_GARANTIA_TRABAJO": _ajustar_garantia_trabajo,
    "MARCAR_INDICADOR_GARANTIA": _marcar_indicador_garantia,
    "CORREGIR_ENTREGA": _corregir_entrega,
    "REEMITIR_COMPROBANTE_ENTREGA": _reemitir_comprobante_entrega,
    "REEMITIR_ORDEN_RECEPCION": _reemitir_orden_recepcion,
}


# --- detalle de los cambios (16.12) -----------------------------------------


def _texto_de(valor) -> str | None:
    if valor is None:
        return None
    if hasattr(valor, "value"):
        return str(valor.value)
    if isinstance(valor, datetime):
        return valor.isoformat()
    return str(valor)


def _resumen(orden: OrdenReparacion) -> dict[tuple[str, str | None, str], Any]:
    """Los valores visibles de la Orden, por entidad, para comparar."""
    datos: dict[tuple[str, str | None, str], Any] = {}
    if orden.cliente is not None:
        for campo in ("dni", "nombre_apellido", "telefono", "email"):
            datos[("CLIENTE", orden.cliente.id, campo)] = getattr(
                orden.cliente, campo
            )
    for campo in (
        "marca",
        "modelo",
        "modelo_tecnico_id",
        "variante",
        "capacidad",
        "color",
        "imei",
        "numero_serie",
        "falla_reportada",
    ):
        datos[("EQUIPO", orden.equipo.id, campo)] = getattr(
            orden.equipo, campo
        )
    if orden.recepcion is not None:
        recepcion = orden.recepcion.datos
        for campo in ("estado_fisico", "observaciones", "checkin"):
            datos[("RECEPCION", None, campo)] = getattr(recepcion, campo)
        registros = orden.recepcion.registros_checkin
        datos[("RECEPCION", None, "resultado_checkin")] = (
            registros[-1].resultado if registros else None
        )
        datos[("RECEPCION", None, "observacion_checkin")] = (
            registros[-1].observaciones if registros else None
        )
        datos[("RECEPCION", None, "notas")] = len(orden.recepcion.notas)
    for detalle in orden.reparaciones_detail:
        for campo in ("estado", "precio", "garantia_dias", "descripcion"):
            datos[("TRABAJO", detalle.id, campo)] = getattr(detalle, campo)
    for pago in orden.resumen_pago.pagos:
        datos[("PAGO", pago.id, "monto")] = pago.monto
        datos[("PAGO", pago.id, "metodo")] = pago.metodo
        datos[("PAGO", pago.id, "anulado")] = pago.anulacion is not None
    for devolucion in orden.resumen_pago.devoluciones:
        datos[("DEVOLUCION_DINERO", devolucion.id, "monto")] = devolucion.monto
    for ajuste in orden.descuentos:
        datos[("AJUSTE", ajuste.id, "importe")] = ajuste.importe_aplicado
        datos[("AJUSTE", ajuste.id, "revertido")] = (
            ajuste.reversion is not None
        )
    for movimiento in orden.movimientos_insumo:
        datos[("MOVIMIENTO_INSUMO", movimiento.id, movimiento.tipo.value)] = (
            movimiento.cantidad
        )
    if orden.garantia is not None:
        datos[("GARANTIA", None, "dias")] = orden.garantia.dias
    for correccion in orden.correcciones_entrega:
        datos[("ENTREGA", correccion.id, "fecha_efectiva")] = (
            correccion.fecha_efectiva
        )
        for campo in (
            "recibido_por",
            "identificacion_receptor",
            "telefono_receptor",
            "retira_otra_persona",
            "observaciones",
        ):
            datos[("ENTREGA", correccion.id, campo)] = getattr(
                correccion, campo
            )
    for documento in orden.documentos.emitidos:
        datos[("DOCUMENTO", documento.id, "version")] = documento.version
    # REQ024: fuera de "ORDEN" (resumen financiero, que no se lista).
    datos[("INDICADOR_GARANTIA", None, "es_garantia")] = orden.es_garantia
    datos[("ORDEN", None, "total")] = orden.total
    datos[("ORDEN", None, "saldo")] = orden.saldo
    datos[("ORDEN", None, "credito_a_favor")] = orden.credito_a_favor
    return datos


def _cambios(
    operacion: str, antes: OrdenReparacion, despues: OrdenReparacion
) -> list[CambioEdicion]:
    previo, nuevo = _resumen(antes), _resumen(despues)
    cambios = []
    for clave in list(previo) + [k for k in nuevo if k not in previo]:
        if clave[0] == "ORDEN":
            continue
        if previo.get(clave) == nuevo.get(clave):
            continue
        entidad, entidad_id, campo = clave
        cambios.append(
            CambioEdicion(
                operacion=operacion,
                entidad=entidad,
                entidad_id=entidad_id,
                campo=campo,
                anterior=_texto_de(previo.get(clave)),
                nuevo=_texto_de(nuevo.get(clave)),
            )
        )
    return cambios


def _cambio_explicito(operacion: OperacionEdicion) -> list[CambioEdicion]:
    """Las operaciones que no cambian la Orden y solo quedan en el
    detalle de la edicion (T-05)."""
    if operacion.tipo != "CORREGIR_EJECUCION":
        return []
    datos = operacion.datos
    return [
        CambioEdicion(
            operacion=operacion.tipo,
            entidad="EJECUCION",
            entidad_id=datos.get("ejecucion_id"),
            campo=str(datos.get("campo")),
            anterior=_texto_de(datos.get("anterior")),
            nuevo=_texto_de(datos.get("nuevo")),
        )
    ]


def _resumen_financiero(
    antes: OrdenReparacion, despues: OrdenReparacion
) -> list[CambioEdicion]:
    cambios = []
    for campo in ("total", "saldo", "credito_a_favor"):
        previo, nuevo = getattr(antes, campo), getattr(despues, campo)
        if previo != nuevo:
            cambios.append(
                CambioEdicion(
                    operacion="RESUMEN",
                    entidad="ORDEN",
                    campo=campo,
                    anterior=_texto_de(previo),
                    nuevo=_texto_de(nuevo),
                )
            )
    return cambios


def _referencias(
    antes: OrdenReparacion, despues: OrdenReparacion
) -> list[str]:
    """Los registros nuevos que genero la edicion, por su identificador."""

    def ids(orden: OrdenReparacion) -> set[str]:
        return (
            {p.id for p in orden.resumen_pago.pagos}
            | {d.id for d in orden.resumen_pago.devoluciones}
            | {a.id for a in orden.descuentos}
            | {m.id for m in orden.movimientos_insumo}
            | {d.id for d in orden.reparaciones_detail}
            | {c.id for c in orden.correcciones_entrega}
        )

    return sorted(ids(despues) - ids(antes))


# --- comando -----------------------------------------------------------------


def _avisos(
    contexto: ApplicationContext,
    orden: OrdenReparacion,
    operaciones: list[OperacionEdicion],
) -> list[str]:
    avisos = []
    anulados = [
        op.datos.get("detalle_id")
        for op in operaciones
        if op.tipo == "ANULAR_TRABAJO"
    ]
    if anulados:
        relacionadas = [
            o
            for o in contexto.ordenes.listar_por_equipo(orden.equipo.id)
            if o.orden_origen_id == orden.id
        ]
        for detalle_id in anulados:
            avisos.extend(avisos_de_anulacion(orden, detalle_id, relacionadas))
    return avisos


def editar_orden_entregada(
    contexto: ApplicationContext,
    *,
    orden_id: str,
    usuario_id: str,
    version_esperada: str,
    operaciones: list[OperacionEdicion],
    motivo: str | None = None,
    aplicar: bool = True,
) -> ResultadoEdicion:
    """Guarda (o, con ``aplicar=False``, simula) la edicion administrativa.

    Todas las operaciones se aplican en orden sobre la misma Orden en
    memoria; si una falla, la edicion entera se rechaza y no se escribe
    nada. Una sola escritura al final: el stock acumulado y la Orden con la
    edicion agregada.
    """
    if not edicion_habilitada():
        raise EdicionDesactivadaError(
            "La edicion de Ordenes entregadas esta desactivada."
        )
    if not operaciones:
        raise DatosInvalidosError("La edicion no tiene cambios.")
    desconocidas = sorted(
        {op.tipo for op in operaciones if op.tipo not in OPERACIONES}
    )
    if desconocidas:
        raise DatosInvalidosError(
            f"Operaciones desconocidas: {', '.join(desconocidas)}."
        )
    usuario = contexto.catalogos.obtener_usuario(usuario_id)
    rol = validar_actor_y_rol(usuario)
    fecha = contexto.ahora()
    motivo = (motivo or "").strip() or None

    with contexto.transaccion():
        ordenes = _OrdenesEnEdicion(contexto.ordenes, orden_id)
        catalogos = _CatalogosEnEdicion(contexto.catalogos)
        original = ordenes.cargar()
        if not es_editable_administrativamente(original):
            raise OrdenNoEditableError(
                f"La Orden {orden_id} no esta entregada: se modifica con las "
                "acciones de siempre."
            )
        version_anterior = version_de(original)
        if version_esperada != version_anterior:
            raise OrdenModificadaError(
                f"La Orden {orden_id} cambio desde que se abrio la edicion: "
                "actualiza y volve a aplicar los cambios."
            )
        edicion_id = nuevo_id("EDA")
        en_edicion = dataclasses.replace(
            contexto,
            ordenes=ordenes,
            catalogos=catalogos,
            ahora=lambda: fecha,
        )
        cambios: list[CambioEdicion] = []
        override = OverrideAdministrativo(
            edicion_id=edicion_id,
            orden_id=orden_id,
            usuario_id=usuario.id,
            motivo=motivo,
        )
        with override_administrativo(override):
            for operacion in operaciones:
                antes = ordenes.orden
                datos = dict(operacion.datos)
                try:
                    OPERACIONES[operacion.tipo](
                        en_edicion, orden_id, usuario.id, datos
                    )
                except (
                    KeyError,
                    TypeError,
                    ValueError,
                    ValidationError,
                    InvalidOperation,
                ) as exc:
                    # Datos mal formados de una operacion: 422, nunca 500.
                    # Las excepciones del dominio pasan tal cual.
                    raise DatosInvalidosError(
                        f"Datos no validos en {operacion.tipo}: {exc}"
                    ) from exc
                cambios.extend(_cambios(operacion.tipo, antes, ordenes.orden))
                cambios.extend(
                    _cambio_explicito(OperacionEdicion(operacion.tipo, datos))
                )
            final = registrar_accion_funcional(
                ordenes.orden,
                accion_id=ACCION_EDICION_ADMINISTRATIVA,
                accion="EDICION_ADMINISTRATIVA",
                fecha=fecha,
                usuario_id=usuario.id,
                observacion=motivo or "Sin motivo informado",
            )
        if not cambios:
            raise PrecondicionInvalidaError(
                "La edicion no cambia nada de la Orden."
            )
        cambios.extend(_resumen_financiero(original, final))
        edicion = EdicionAdministrativa(
            id=edicion_id,
            usuario_id=usuario.id,
            rol=rol,
            fecha=fecha,
            motivo=motivo,
            version_anterior=version_anterior,
            cambios=cambios,
            referencias=_referencias(original, final),
        )
        final.ediciones_administrativas.append(edicion)
        # La Orden sigue entregada y cerrada (D2): ni el estado ni el
        # proceso se mueven. Si algun caso de uso los moviera, la edicion
        # se rechaza entera.
        if (
            final.estado_workflow is not original.estado_workflow
            or final.current_process != original.current_process
        ):
            raise PrecondicionInvalidaError(
                "La edicion moveria el estado o el proceso de la Orden "
                "entregada: no se aplica."
            )
        avisos = _avisos(contexto, original, operaciones)
        if not aplicar:
            return ResultadoEdicion(
                orden=final, edicion=edicion, avisos=tuple(avisos),
                aplicada=False,
            )
        for cliente, propia in ordenes.clientes:
            contexto.ordenes.actualizar_cliente(
                cliente, orden_id=propia, paso=None
            )
        if catalogos.stock:
            contexto.catalogos.bloquear_insumos(sorted(catalogos.stock))
        anteriores = {
            insumo_id: contexto.catalogos.obtener_insumo(
                insumo_id
            ).stock_fisico
            for insumo_id in catalogos.stock
        }
        for insumo_id, stock in catalogos.stock.items():
            contexto.catalogos.actualizar_stock_insumo(insumo_id, stock)
        try:
            contexto.ordenes.guardar(final)
        except Exception:
            # JSON no tiene transacciones entre archivos (E4): se compensa.
            for insumo_id, stock in anteriores.items():
                contexto.catalogos.actualizar_stock_insumo(insumo_id, stock)
            raise
    # La Orden tal como quedo guardada: su version es la que la proxima
    # edicion tiene que enviar (en PostgreSQL, releida de la base).
    guardada = contexto.ordenes.obtener(orden_id)
    return ResultadoEdicion(
        orden=guardada,
        edicion=guardada.ediciones_administrativas[-1],
        avisos=tuple(avisos),
        aplicada=True,
    )


def validar_actor_y_rol(usuario):
    """Exige ``ORDEN_ENTREGADA_EDITAR`` y ``ORDENES_CONSULTAR``; devuelve el
    rol que habilita la edicion.

    La consulta se exige aca y no como requisito del catalogo de permisos:
    asi los dos se configuran por separado (restringir la consulta no
    obliga a revocar antes la edicion), y quien no puede ver la Orden
    tampoco la edita por una llamada directa."""
    validar_actor(usuario, permisos.ORDENES_CONSULTAR)
    validar_actor(usuario, permisos.ORDEN_ENTREGADA_EDITAR)
    return usuario.rol_habilitante(permisos.ORDEN_ENTREGADA_EDITAR.roles)
