"""Recepcion fisica del equipo, custodia y su salida del local.

Reglas centrales:

- Comprobante != custodia. Emitir el comprobante de recepcion no prueba
  por si solo que el equipo este en el local: la custodia se confirma
  explicitamente (``confirmar_recepcion_fisica``), con usuario y fecha.
  En el ingreso de CLIENTE_EXTERNO esa confirmacion va en el mismo acto
  que el comprobante: el de ingreso y autorizacion (BR-REP-046) o, sin
  trabajos, el de recepcion al enviar a revision tecnica (DEC-AJ-05).
- Los datos del ingreso se corrigen solo antes de confirmar; cada
  correccion conserva la version anterior. Despues se agregan
  observaciones complementarias, nunca se reescribe lo confirmado.
- La custodia se decide de forma explicita, una sola vez: se confirma la
  recepcion, o se registra "Equipo no recibido" con motivo
  (``registrar_equipo_no_recibido``). Ninguna de las dos se deduce del
  comprobante ni de la falta de confirmacion.
- El equipo se entrega o se devuelve solo si esta en custodia. Una Orden
  anterior a este registro no tiene custodia presumida: se regulariza
  (datos de ingreso + confirmacion con motivo) antes de entregarla.
- RT_INTERNO conserva su circuito (``PoliticaOrigen``): el equipo llega
  desde Gestion RT y vuelve a ella sin confirmacion.

Las acciones de recepcion son transversales: dejan traza en el historial
(``ACC-REP-023/024/025/027``, IDs del MVP) y no mueven
``current_process``.
"""

from dataclasses import dataclass
from datetime import datetime

from app.domain.identidad import normalizar
from app.domain.identificador_provisional import es_identificador_provisional
from app.domain.models import (
    CambioDatoIngreso,
    ConfirmacionRecepcion,
    DatosRecepcion,
    EntregaEquipo,
    Equipo,
    EstadoCustodia,
    EstadoReparacionDetail,
    EstadoWorkflow,
    NoRecepcion,
    NotaRecepcion,
    OrdenReparacion,
    OrigenOrden,
    RecepcionEquipo,
    RegistroRecepcion,
    TipoEntrega,
    Usuario,
    VersionRecepcion,
)
from app.domain.models.recepcion import estado_fisico_registrado
from app.domain.politicas import politica_de

from . import permisos
from .autorizacion import validar_alguno_de
from .edicion_administrativa import override_vigente_para
from .exceptions import ConfirmacionRequeridaError, PrecondicionInvalidaError
from .revisiones import finalizada_sin_reparacion
from .workflow import registrar_accion_funcional

ACCION_DATOS_RECEPCION = "ACC-REP-023"
ACCION_CONFIRMAR_RECEPCION = "ACC-REP-024"
ACCION_NOTA_RECEPCION = "ACC-REP-025"
ACCION_EQUIPO_NO_RECIBIDO = "ACC-REP-027"

# Nodos del historial que solo ocurren con el equipo en la mano: revision
# tecnica (065, 126), control final (220) y salida fisica (270).
_NODOS_CON_EQUIPO = (
    "PROC-REP-065",
    "PROC-REP-126",
    "PROC-REP-220",
    "PROC-REP-270",
)

# Quien registra el ingreso es Recepcion; Administracion puede corregirlo o
# regularizarlo. Pendiente de validacion del negocio.
ROLES_RECEPCION_EQUIPO = permisos.CUSTODIA


# --- Estado de custodia ------------------------------------------------------


def estado_custodia(orden: OrdenReparacion) -> EstadoCustodia:
    """Donde esta el equipo, derivado de la Orden (nunca persistido).

    No mira el comprobante de recepcion ni deduce nada de que la Orden este
    cerrada: solo la decision registrada sobre la recepcion (confirmada o
    "no recibido") y la salida del equipo. Sin decision, queda pendiente.
    """
    if orden.estado_workflow is EstadoWorkflow.ENTREGADA:
        return EstadoCustodia.ENTREGADO
    if orden.devolucion is not None:
        return EstadoCustodia.DEVUELTO
    if not politica_de(orden.origen).requiere_confirmacion_recepcion:
        # RT_INTERNO: llega por el circuito de Gestion RT (PROC-REP-020) y,
        # al terminar, vuelve a ella.
        if orden.esta_cerrada:
            return EstadoCustodia.DEVUELTO
        return EstadoCustodia.EN_CUSTODIA
    if orden.recepcion is not None and orden.recepcion.confirmada:
        return EstadoCustodia.EN_CUSTODIA
    if orden.recepcion is not None and orden.recepcion.no_recibido:
        return EstadoCustodia.NO_RECIBIDO
    if orden.recepcion is None:
        return EstadoCustodia.SIN_REGISTRO
    return EstadoCustodia.PENDIENTE_CONFIRMACION


def equipo_bajo_custodia(orden: OrdenReparacion) -> bool:
    """El equipo esta en el local y hay que entregarlo o devolverlo."""
    return estado_custodia(orden) is EstadoCustodia.EN_CUSTODIA


MENSAJE_SIN_CUSTODIA_PARA_EJECUTAR = (
    "Debe confirmarse la recepcion fisica del equipo antes de iniciar la "
    "reparacion"
)


def motivo_bloqueo_ejecucion(orden: OrdenReparacion) -> str | None:
    """Por que no puede empezar una Ejecucion fisica, o ``None``.

    Trabajar sobre el equipo exige tenerlo: custodia EN_CUSTODIA cuando la
    politica del Origen confirma la recepcion (CLIENTE_EXTERNO, garantia
    RMA). RT_INTERNO conserva su circuito: el equipo llega por Gestion RT.
    Nunca se presume la custodia de una Orden anterior.
    """
    estado = estado_custodia(orden)
    if estado is EstadoCustodia.EN_CUSTODIA:
        return None
    if estado is EstadoCustodia.NO_RECIBIDO:
        return (
            "Se registro que el equipo no se recibio: no se puede iniciar "
            "la reparacion"
        )
    if estado is EstadoCustodia.SIN_REGISTRO:
        return (
            f"{MENSAJE_SIN_CUSTODIA_PARA_EJECUTAR} (Orden anterior al "
            "registro de recepcion: regularizala)"
        )
    if estado is EstadoCustodia.PENDIENTE_CONFIRMACION:
        return MENSAJE_SIN_CUSTODIA_PARA_EJECUTAR
    return f"El equipo no esta en el local ({estado.value})"


def exigir_custodia_para_ejecutar(orden: OrdenReparacion) -> None:
    """Rechaza el inicio de una Ejecucion sin custodia confirmada.

    Se valida antes de generar reservas, la Ejecucion o cualquier paso:
    un rechazo no deja rastro operativo.
    """
    motivo = motivo_bloqueo_ejecucion(orden)
    if motivo is not None:
        raise PrecondicionInvalidaError(f"{motivo}.")


def custodia_por_definir(orden: OrdenReparacion) -> bool:
    """Todavia no se decidio si el equipo se recibio (o es una Orden
    anterior sin registro): no se puede asumir ni que esta ni que no."""
    return estado_custodia(orden) in (
        EstadoCustodia.PENDIENTE_CONFIRMACION,
        EstadoCustodia.SIN_REGISTRO,
    )


def custodia_resuelta(orden: OrdenReparacion) -> bool:
    """El equipo ya no condiciona el cierre: salio o nunca ingreso."""
    return estado_custodia(orden) in (
        EstadoCustodia.ENTREGADO,
        EstadoCustodia.DEVUELTO,
        EstadoCustodia.NO_RECIBIDO,
    )


def evidencias_de_equipo(orden: OrdenReparacion) -> list[str]:
    """Lo que en la Orden prueba que el equipo estuvo en el local.

    Recepcion confirmada, salida registrada (entrega o devolucion), tomas,
    ejecuciones, controles y revisiones tecnicas: todo eso exige tener el
    equipo. Con alguna de estas evidencias no se puede declarar que el
    equipo nunca ingreso.
    """
    evidencias = []
    if orden.recepcion is not None and orden.recepcion.confirmada:
        evidencias.append("la recepcion fisica ya se confirmo")
    if orden.entrega is not None or orden.devolucion is not None:
        evidencias.append("ya se registro la salida fisica del equipo")
    if orden.ejecuciones:
        evidencias.append(
            "hubo ejecucion tecnica ("
            + ", ".join(ejecucion.id for ejecucion in orden.ejecuciones)
            + ")"
        )
    if orden.tomas:
        evidencias.append("un tecnico tomo la Orden")
    nodos = sorted(
        {
            paso.process_id
            for paso in orden.historial
            if paso.process_id in _NODOS_CON_EQUIPO
        }
    )
    if nodos:
        evidencias.append(
            "el historial registra trabajo sobre el equipo ("
            + ", ".join(nodos)
            + ")"
        )
    return evidencias


def exigir_equipo_en_custodia(
    orden: OrdenReparacion,
    *,
    operacion: str,
) -> None:
    """Rechaza ``operacion`` si el equipo no esta en custodia confirmada."""
    estado = estado_custodia(orden)
    if estado is EstadoCustodia.EN_CUSTODIA:
        return
    if estado is EstadoCustodia.PENDIENTE_CONFIRMACION:
        motivo = (
            "la recepcion fisica del equipo no esta confirmada: confirmala "
            f"antes de {operacion}"
        )
    elif estado is EstadoCustodia.SIN_REGISTRO:
        motivo = (
            "la Orden es anterior al registro de recepcion y no hay "
            "custodia confirmada: regulariza la recepcion (datos del "
            f"ingreso y confirmacion) antes de {operacion}"
        )
    else:
        motivo = f"el equipo no esta en custodia ({estado.value})"
    raise PrecondicionInvalidaError(f"No se puede {operacion}: {motivo}.")


# --- Datos del ingreso -------------------------------------------------------


def _texto(valor: str | None) -> str | None:
    return (valor or "").strip() or None


def normalizar_datos_recepcion(datos: DatosRecepcion | None) -> DatosRecepcion:
    """Quita espacios y accesorios vacios; ``None`` es "sin datos"."""
    if datos is None:
        return DatosRecepcion()
    return DatosRecepcion(
        estado_fisico=_texto(datos.estado_fisico),
        accesorios=[
            accesorio.strip()
            for accesorio in datos.accesorios
            if accesorio.strip()
        ],
        observaciones=_texto(datos.observaciones),
        checkin=datos.checkin,
        notas_internas=_texto(datos.notas_internas),
        observaciones_unificadas=datos.observaciones_unificadas,
        trabajo_solicitado=_texto(datos.trabajo_solicitado),
        funcionalidades_verificadas=datos.funcionalidades_verificadas,
        observaciones_verificacion=_texto(datos.observaciones_verificacion),
        imei_no_disponible=datos.imei_no_disponible,
    )


def checkin_de(orden: OrdenReparacion) -> bool | None:
    """El check-in vigente, o ``None`` si todavia no se registro."""
    return orden.recepcion.datos.checkin if orden.recepcion else None


def recepcion_inicial(
    *,
    usuario_id: str,
    fecha: datetime,
    datos: DatosRecepcion | None = None,
) -> RecepcionEquipo:
    """Registro de recepcion que nace con el alta de la Orden.

    Queda pendiente de confirmacion: crear la Orden no prueba que el
    equipo este en el local.
    """
    return RecepcionEquipo(
        registro=RegistroRecepcion.INGRESO,
        datos=normalizar_datos_recepcion(datos),
        registrado_por=usuario_id,
        registrado_en=fecha,
    )


def _exigir_recepcion_modificable(orden: OrdenReparacion) -> None:
    if orden.recepcion is not None and orden.recepcion.no_recibido:
        no_recibido = orden.recepcion.no_recibido
        cuando = f"{no_recibido.fecha:%Y-%m-%d %H:%M}"
        raise PrecondicionInvalidaError(
            f"Ya se registro que el equipo no se recibio ({cuando}, "
            f"{no_recibido.usuario_id}): la decision no se modifica."
        )
    if orden.recepcion is not None and orden.recepcion.confirmada:
        confirmacion = orden.recepcion.confirmacion
        cuando = f"{confirmacion.fecha:%Y-%m-%d %H:%M}"
        raise PrecondicionInvalidaError(
            f"La recepcion ya se confirmo el {cuando} "
            f"({confirmacion.usuario_id}): los datos confirmados no se "
            "modifican. Agrega una observacion complementaria."
        )
    estado = estado_custodia(orden)
    if estado in (EstadoCustodia.ENTREGADO, EstadoCustodia.DEVUELTO):
        raise PrecondicionInvalidaError(
            "El equipo ya salio del local: los datos del ingreso no se "
            "modifican."
        )


def registrar_datos_recepcion(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    fecha: datetime,
    datos: DatosRecepcion,
    equipo: Equipo | None = None,
    motivo: str | None = None,
) -> OrdenReparacion:
    """Registra o corrige los datos del ingreso, antes de confirmarlo.

    ``equipo`` corrige marca, modelo, identificadores o falla declarada
    (conserva su ID). La version reemplazada queda en
    ``versiones_anteriores``. En una Orden anterior a este registro, el
    primer registro es una REGULARIZACION. Sin cambios, no registra nada.

    DEC-MI-07: completar un dato vacio es registrarlo; cambiar un dato ya
    registrado es una correccion, que exige motivo y la pueden hacer
    Recepcion, Coordinacion RMA o Administracion (``INGRESO_CORREGIR``).
    Cada dato cambiado queda con su valor anterior y el nuevo. Hasta cuando
    se corrige sigue igual (antes de confirmar la recepcion; ABI-41).
    """
    _exigir_recepcion_modificable(orden)

    # El check-in no es un dato del ingreso: se registra antes de la
    # entrega (``services.garantias.registrar_checkin``). La correccion
    # conserva el que haya (una Orden anterior puede tenerlo del ingreso).
    datos = normalizar_datos_recepcion(datos).model_copy(
        update={"checkin": checkin_de(orden)}
    )
    equipo_nuevo = orden.equipo
    if equipo is not None:
        # VAL-01: el identificador provisional no se corrige: queda el que
        # se asigno al ingresar.
        equipo_nuevo = equipo.model_copy(
            update={
                "id": orden.equipo.id,
                "identificador_provisional": (
                    orden.equipo.identificador_provisional
                ),
            }
        )
        # VAL-39 (DEC-AJ-49, P-29): una Orden de Equipo RT puede quedar sin
        # falla declarada (como al crearla); Cliente Externo y Garantia RMA
        # la siguen exigiendo.
        obligatorios = ("marca", "modelo")
        if orden.origen == OrigenOrden.RT_INTERNO:
            if not equipo_nuevo.falla_reportada.strip():
                equipo_nuevo = equipo_nuevo.model_copy(
                    update={"falla_reportada": ""}
                )
        else:
            obligatorios += ("falla_reportada",)
        for campo in obligatorios:
            if not (getattr(equipo_nuevo, campo) or "").strip():
                raise PrecondicionInvalidaError(
                    f"El equipo no puede quedar sin {campo}."
                )
        equipo_nuevo = equipo_nuevo.model_copy(
            update={
                "imei": _texto(equipo_nuevo.imei),
                "numero_serie": _texto(equipo_nuevo.numero_serie),
            }
        )

    recepcion = orden.recepcion
    if (
        recepcion is not None
        and recepcion.datos == datos
        and equipo_nuevo == orden.equipo
    ):
        validar_alguno_de(usuario, ROLES_RECEPCION_EQUIPO)
        return orden

    cambios = cambios_del_ingreso(
        orden.equipo,
        recepcion.datos if recepcion is not None else None,
        equipo_nuevo,
        datos,
    )
    correccion = [c for c in cambios if c.anterior is not None]
    motivo = (motivo or "").strip() or None
    if correccion:
        validar_alguno_de(usuario, permisos.INGRESO_CORREGIR)
        if motivo is None:
            campos = ", ".join(c.campo for c in correccion)
            raise PrecondicionInvalidaError(
                f"Corregir datos ya registrados ({campos}) exige un motivo."
            )
    else:
        validar_alguno_de(usuario, ROLES_RECEPCION_EQUIPO)

    nueva_orden = orden.model_copy(deep=True)
    if recepcion is None:
        nueva_orden.recepcion = RecepcionEquipo(
            registro=RegistroRecepcion.REGULARIZACION,
            datos=datos,
            registrado_por=usuario.id,
            registrado_en=fecha,
        )
        observacion = "Regularizacion: datos del ingreso registrados despues"
    else:
        actual = nueva_orden.recepcion
        actual.versiones_anteriores.append(
            VersionRecepcion(
                equipo=orden.equipo.model_copy(deep=True),
                datos=recepcion.datos.model_copy(deep=True),
                registrado_por=recepcion.registrado_por,
                registrado_en=recepcion.registrado_en,
                reemplazado_por=usuario.id,
                reemplazado_en=fecha,
                motivo=motivo,
                cambios=cambios,
            )
        )
        actual.datos = datos
        actual.registrado_por = usuario.id
        actual.registrado_en = fecha
        observacion = (
            f"Correccion de los datos del ingreso (version "
            f"{len(actual.versiones_anteriores) + 1})"
        )
        if correccion:
            detalle = "; ".join(
                f"{c.campo}: {c.anterior} -> {c.nuevo or '(vacio)'}"
                for c in correccion
            )
            observacion += f". Motivo: {motivo}. {detalle}"
    nueva_orden.equipo = equipo_nuevo

    return registrar_accion_funcional(
        nueva_orden,
        accion_id=ACCION_DATOS_RECEPCION,
        accion="REGISTRAR_DATOS_RECEPCION",
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=observacion,
    )


CAMPOS_EQUIPO = (
    "marca",
    "modelo",
    "falla_reportada",
    "imei",
    "numero_serie",
    "tipo_producto_id",
    "variante",
    "capacidad",
    "color",
)
CAMPOS_DATOS = (
    "estado_fisico",
    "accesorios",
    "observaciones",
    "notas_internas",
    "observaciones_unificadas",
    # DEC-AJ-05, DEC-AJ-07 y DEC-AJ-06.
    "trabajo_solicitado",
    "funcionalidades_verificadas",
    "observaciones_verificacion",
    "imei_no_disponible",
)
# Respuestas Si/No: se auditan como «Si» o «No» (``None``: sin responder).
_RESPUESTAS = ("funcionalidades_verificadas",)
# Marcas que valen ``False`` cuando no se registraron: ``False`` es «sin
# dato» y marcarlas es registrar, no corregir.
_MARCAS = ("imei_no_disponible",)


def _dato_como_texto(campo: str, valor) -> str | None:
    if campo in _RESPUESTAS and valor is not None:
        return "Si" if valor else "No"
    if campo in _MARCAS:
        return "Si" if valor else None
    return _como_texto(valor)


def _como_texto(valor) -> str | None:
    if isinstance(valor, list):
        valor = ", ".join(str(v) for v in valor)
    if valor is None:
        return None
    texto = str(valor).strip()
    return texto or None


def cambios_del_ingreso(
    equipo_anterior: Equipo,
    datos_anteriores: DatosRecepcion | None,
    equipo_nuevo: Equipo,
    datos_nuevos: DatosRecepcion,
) -> list[CambioDatoIngreso]:
    """Cada dato del ingreso que cambia, con su valor anterior y el nuevo."""
    cambios = []
    for campo in CAMPOS_EQUIPO:
        antes = _como_texto(getattr(equipo_anterior, campo))
        despues = _como_texto(getattr(equipo_nuevo, campo))
        if antes != despues:
            cambios.append(
                CambioDatoIngreso(
                    campo=f"equipo.{campo}", anterior=antes, nuevo=despues
                )
            )
    for campo in CAMPOS_DATOS:
        antes = _dato_como_texto(
            campo,
            getattr(datos_anteriores, campo) if datos_anteriores else None,
        )
        despues = _dato_como_texto(campo, getattr(datos_nuevos, campo))
        if antes != despues:
            cambios.append(
                CambioDatoIngreso(campo=campo, anterior=antes, nuevo=despues)
            )
    return cambios


def exigir_imei_real_valido(imei: str | None) -> None:
    """VAL-01: un identificador provisional de RMA nunca se carga como IMEI
    real (ni por error, copiandolo del comprobante)."""
    if es_identificador_provisional(imei):
        raise PrecondicionInvalidaError(
            "Ese numero es un identificador provisional de RMA, no un IMEI: "
            "cargá el IMEI real del equipo."
        )


def exigir_imei_coherente(
    equipo: Equipo, datos: DatosRecepcion | None
) -> None:
    """DEC-AJ-06: «IMEI no disponible» deja el IMEI vacio; nunca convive
    con un IMEI cargado en el mismo ingreso.

    VAL-01 (DEC-AJ-15): el identificador provisional es el generado por RMA
    (``domain.identificador_provisional``), va solo sin IMEI y con la marca
    «IMEI no disponible»; un IMEI real nunca tiene su forma.
    """
    if datos is not None and datos.imei_no_disponible and _texto(equipo.imei):
        raise PrecondicionInvalidaError(
            "Marcaste «IMEI no disponible»: el IMEI tiene que quedar vacio. "
            "Si el equipo tiene IMEI, cargalo y quita la marca."
        )
    exigir_imei_real_valido(_texto(equipo.imei))
    provisional = _texto(equipo.identificador_provisional)
    if provisional is None:
        return
    if not es_identificador_provisional(provisional):
        raise PrecondicionInvalidaError(
            "El identificador provisional no es uno generado por RMA: "
            "generá uno nuevo."
        )
    if _texto(equipo.imei):
        raise PrecondicionInvalidaError(
            "Con IMEI no hace falta un identificador provisional: cargá uno "
            "de los dos."
        )


ACCION_REGISTRAR_IMEI_REAL = "REGISTRAR_IMEI_REAL"


def registrar_imei_real(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    fecha: datetime,
    imei: str,
    motivo: str,
    coincidencias: list[str] | None = None,
    confirmado: bool = False,
) -> OrdenReparacion:
    """DEC-AJ-06 (BF-05): registra el IMEI real de un equipo que ingreso sin
    el (IMEI vacio o «IMEI no disponible»).

    Se puede tambien con la custodia confirmada y hasta la entrega (cierra
    ABI-41 para el IMEI), con motivo obligatorio y el permiso de la
    correccion del ingreso (``INGRESO_CORREGIR``, DEC-MI-07). El
    identificador interno del equipo no cambia. La auditoria es la de las
    correcciones del ingreso: una version con el equipo anterior, el motivo
    y el cambio (``equipo.imei``), y el paso en el historial. Los datos de
    la recepcion ya decididos no se tocan, ni los comprobantes emitidos.

    ``coincidencias``: los otros Equipos con ese IMEI (DEC-MI-11). No se
    vinculan solos: sin ``confirmado`` se rechaza con el aviso; confirmado,
    el IMEI queda en ESTE equipo y la vinculacion se corrige aparte, si
    corresponde (``identidad.corregir_vinculo``).
    """
    validar_alguno_de(usuario, permisos.INGRESO_CORREGIR)
    recepcion = orden.recepcion
    if recepcion is None:
        raise PrecondicionInvalidaError(
            "Registra primero los datos del ingreso: la Orden es anterior al "
            "registro de recepcion."
        )
    anterior = _texto(orden.equipo.imei)
    if not imei_real_registrable(orden):
        raise PrecondicionInvalidaError(
            "El IMEI real se registra hasta la entrega: el equipo ya salio "
            "del local o la Orden esta cerrada."
        )
    imei = _texto(imei)
    if imei is None:
        raise PrecondicionInvalidaError("Falta el IMEI real del equipo.")
    exigir_imei_real_valido(imei)
    # VAL-01: tambien corrige un IMEI real ya cargado, con el mismo motivo y
    # auditoria; repetir el mismo IMEI no es una correccion.
    if anterior is not None and normalizar(anterior) == normalizar(imei):
        raise PrecondicionInvalidaError(
            "El equipo ya tiene ese IMEI: no hay nada que corregir."
        )
    motivo = _texto(motivo)
    if motivo is None:
        raise PrecondicionInvalidaError(
            "Registrar el IMEI real exige un motivo."
        )
    if coincidencias and not confirmado:
        raise ConfirmacionRequeridaError(
            "Ese IMEI ya esta registrado en "
            + ("el Equipo " if len(coincidencias) == 1 else "los Equipos ")
            + ", ".join(coincidencias)
            + ". No se vinculan solos (DEC-MI-11): confirma para registrarlo "
            "en este equipo o, si es el mismo equipo, corregi la vinculacion."
        )

    nueva_orden = orden.model_copy(deep=True)
    nueva_orden.recepcion.versiones_anteriores.append(
        VersionRecepcion(
            equipo=orden.equipo.model_copy(deep=True),
            datos=recepcion.datos.model_copy(deep=True),
            registrado_por=recepcion.registrado_por,
            registrado_en=recepcion.registrado_en,
            reemplazado_por=usuario.id,
            reemplazado_en=fecha,
            motivo=motivo,
            cambios=[
                CambioDatoIngreso(
                    campo="equipo.imei", anterior=anterior, nuevo=imei
                )
            ],
        )
    )
    # El identificador provisional no cambia: queda como antecedente.
    nueva_orden.equipo = nueva_orden.equipo.model_copy(update={"imei": imei})
    # El IMEI no va en el historial (P1-18): queda en la version.
    observacion = (
        f"IMEI real corregido. Motivo: {motivo}"
        if anterior is not None
        else f"IMEI real registrado. Motivo: {motivo}"
    )
    if coincidencias:
        observacion += (
            ". Coincide con " + ", ".join(coincidencias) + " (sin vincular)"
        )
    return registrar_accion_funcional(
        nueva_orden,
        accion_id=ACCION_DATOS_RECEPCION,
        accion=ACCION_REGISTRAR_IMEI_REAL,
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=observacion,
    )


ACCION_EDITAR_DATOS_EQUIPO = "EDITAR_DATOS_EQUIPO"


def editar_datos_equipo(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    fecha: datetime,
    equipo: Equipo,
    motivo: str,
    coincidencias: list[str] | None = None,
    confirmado: bool = False,
) -> OrdenReparacion:
    """REQ005.1: corrige marca, modelo, variante, color, IMEI y numero de
    serie del equipo desde la Orden, tambien con la recepcion confirmada y
    hasta la entrega (como el IMEI real, DEC-AJ-06).

    Reutiliza la auditoria de las correcciones del ingreso (DEC-MI-07):
    permiso ``INGRESO_CORREGIR``, motivo obligatorio, una version con el
    equipo anterior y cada dato con su valor anterior y el nuevo, y el paso
    en el historial. No cambian el identificador interno ni el provisional,
    la falla declarada, los datos de la recepcion ni los comprobantes
    emitidos. ``coincidencias``: los otros Equipos con el IMEI nuevo
    (DEC-MI-11); no se vinculan solos. Sin cambios, no registra nada.
    """
    validar_alguno_de(usuario, permisos.INGRESO_CORREGIR)
    recepcion = orden.recepcion
    if recepcion is None:
        raise PrecondicionInvalidaError(
            "Registra primero los datos del ingreso: la Orden es anterior al "
            "registro de recepcion."
        )
    if not imei_real_registrable(orden):
        raise PrecondicionInvalidaError(
            "Los datos del equipo se editan hasta la entrega: el equipo ya "
            "salio del local o la Orden esta cerrada."
        )
    nuevo = equipo.model_copy(
        update={
            "id": orden.equipo.id,
            "identificador_provisional": (
                orden.equipo.identificador_provisional
            ),
            "falla_reportada": orden.equipo.falla_reportada,
            "imei": _texto(equipo.imei),
            "numero_serie": _texto(equipo.numero_serie),
        }
    )
    for campo in ("marca", "modelo"):
        if not (getattr(nuevo, campo) or "").strip():
            raise PrecondicionInvalidaError(
                f"El equipo no puede quedar sin {campo}."
            )
    exigir_imei_real_valido(nuevo.imei)
    cambios = cambios_del_ingreso(
        orden.equipo, recepcion.datos, nuevo, recepcion.datos
    )
    if not cambios:
        return orden
    motivo = _texto(motivo)
    if motivo is None:
        raise PrecondicionInvalidaError(
            "Editar los datos del equipo exige un motivo."
        )
    imei_cambia = any(c.campo == "equipo.imei" for c in cambios)
    if imei_cambia and coincidencias and not confirmado:
        raise ConfirmacionRequeridaError(
            "Ese IMEI ya esta registrado en "
            + ("el Equipo " if len(coincidencias) == 1 else "los Equipos ")
            + ", ".join(coincidencias)
            + ". No se vinculan solos (DEC-MI-11): confirma para registrarlo "
            "en este equipo o, si es el mismo equipo, corregi la vinculacion."
        )

    nueva_orden = orden.model_copy(deep=True)
    nueva_orden.recepcion.versiones_anteriores.append(
        VersionRecepcion(
            equipo=orden.equipo.model_copy(deep=True),
            datos=recepcion.datos.model_copy(deep=True),
            registrado_por=recepcion.registrado_por,
            registrado_en=recepcion.registrado_en,
            reemplazado_por=usuario.id,
            reemplazado_en=fecha,
            motivo=motivo,
            cambios=cambios,
        )
    )
    nueva_orden.equipo = nuevo
    # El IMEI no va en el historial (P1-18): sus valores quedan en la
    # version; los demas datos, con el anterior y el nuevo.
    detalle = "; ".join(
        "IMEI corregido"
        if c.campo == "equipo.imei"
        else f"{c.campo}: {c.anterior or '(vacio)'} -> {c.nuevo or '(vacio)'}"
        for c in cambios
    )
    observacion = (
        f"Datos del equipo editados. Motivo: {motivo.rstrip('.')}. {detalle}"
    )
    if imei_cambia and coincidencias:
        observacion += (
            ". Coincide con " + ", ".join(coincidencias) + " (sin vincular)"
        )
    return registrar_accion_funcional(
        nueva_orden,
        accion_id=ACCION_DATOS_RECEPCION,
        accion=ACCION_EDITAR_DATOS_EQUIPO,
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=observacion,
    )


ACCION_CORREGIR_DATOS_INGRESO = "CORREGIR_DATOS_INGRESO"


def datos_ingreso_corregibles(orden: OrdenReparacion) -> bool:
    """REQ017 (F1, cierra ABI-41): la falla declarada, el estado fisico y
    las observaciones del ingreso se corrigen con la recepcion ya
    confirmada y hasta la entrega. Antes de confirmar se corrigen con
    «Corregir los datos del ingreso» (``registrar_datos_recepcion``)."""
    return (
        orden.recepcion is not None
        and orden.recepcion.confirmada
        and imei_real_registrable(orden)
    )


def corregir_datos_ingreso(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    fecha: datetime,
    motivo: str,
    falla_reportada: str | None = None,
    estado_fisico: str | None = None,
    observaciones: str | None = None,
) -> OrdenReparacion:
    """REQ017 (F1): corrige la falla declarada, el estado fisico y las
    observaciones del equipo despues de confirmar la recepcion, hasta la
    entrega.

    ``None`` deja el dato como estaba; un texto vacio lo borra (salvo la
    falla, que Cliente Externo y Garantia RMA siguen exigiendo, y el estado
    del equipo, que la custodia confirmada exige descripto). Reutiliza la
    auditoria de las correcciones del ingreso (DEC-MI-07, como
    ``editar_datos_equipo``): permiso ``INGRESO_CORREGIR``, motivo
    obligatorio, una version con los datos anteriores y cada dato con su
    valor anterior y el nuevo, y el paso en el historial. Los accesorios,
    las notas, el check-in, la custodia y los comprobantes emitidos no
    cambian. Sin cambios, no registra nada.
    """
    validar_alguno_de(usuario, permisos.INGRESO_CORREGIR)
    recepcion = orden.recepcion
    if recepcion is None:
        raise PrecondicionInvalidaError(
            "Registra primero los datos del ingreso: la Orden es anterior al "
            "registro de recepcion."
        )
    if not datos_ingreso_corregibles(orden):
        if recepcion.no_recibido is not None:
            raise PrecondicionInvalidaError(
                "El equipo no se recibio: no hay datos del ingreso que "
                "corregir."
            )
        if not recepcion.confirmada:
            raise PrecondicionInvalidaError(
                "La recepcion todavia no se confirmo: usa «Corregir los "
                "datos del ingreso»."
            )
        raise PrecondicionInvalidaError(
            "Los datos del ingreso se corrigen hasta la entrega: el equipo "
            "ya salio del local o la Orden esta cerrada."
        )

    if recepcion.datos.observaciones_unificadas and (
        falla_reportada is not None or observaciones is not None
    ):
        # DEC-UX-03: con el texto unico, la falla declarada y las
        # observaciones son el mismo texto; se corrigen juntas.
        if (
            falla_reportada is not None
            and observaciones is not None
            and falla_reportada.strip() != observaciones.strip()
        ):
            raise PrecondicionInvalidaError(
                "Con el texto unico del ingreso, la falla declarada y las "
                "observaciones del equipo son el mismo texto: no pueden "
                "quedar distintas."
            )
        texto = (
            falla_reportada if falla_reportada is not None else observaciones
        )
        falla_reportada = observaciones = texto

    equipo_nuevo = orden.equipo
    if falla_reportada is not None:
        falla = falla_reportada.strip()
        if not falla and orden.origen != OrigenOrden.RT_INTERNO:
            raise PrecondicionInvalidaError(
                "El equipo no puede quedar sin falla declarada."
            )
        equipo_nuevo = orden.equipo.model_copy(
            update={"falla_reportada": falla}
        )
    cambios_datos: dict = {}
    if estado_fisico is not None:
        cambios_datos["estado_fisico"] = _texto(estado_fisico)
    if observaciones is not None:
        cambios_datos["observaciones"] = _texto(observaciones)
    datos_nuevos = recepcion.datos.model_copy(update=cambios_datos)
    if estado_fisico_registrado(recepcion.datos) and not (
        estado_fisico_registrado(datos_nuevos)
    ):
        raise PrecondicionInvalidaError(
            "La recepcion confirmada necesita describir como se recibio el "
            "equipo: "
            + (
                "las observaciones del equipo no pueden quedar vacias."
                if recepcion.datos.observaciones_unificadas
                else "el estado fisico no puede quedar vacio."
            )
        )

    cambios = cambios_del_ingreso(
        orden.equipo, recepcion.datos, equipo_nuevo, datos_nuevos
    )
    if not cambios:
        return orden
    motivo = _texto(motivo)
    if motivo is None:
        raise PrecondicionInvalidaError(
            "Corregir los datos del ingreso exige un motivo."
        )

    nueva_orden = orden.model_copy(deep=True)
    nueva_orden.recepcion.versiones_anteriores.append(
        VersionRecepcion(
            equipo=orden.equipo.model_copy(deep=True),
            datos=recepcion.datos.model_copy(deep=True),
            registrado_por=recepcion.registrado_por,
            registrado_en=recepcion.registrado_en,
            reemplazado_por=usuario.id,
            reemplazado_en=fecha,
            motivo=motivo,
            cambios=cambios,
        )
    )
    nueva_orden.equipo = equipo_nuevo
    nueva_orden.recepcion.datos = datos_nuevos
    detalle = "; ".join(
        f"{c.campo}: {c.anterior or '(vacio)'} -> {c.nuevo or '(vacio)'}"
        for c in cambios
    )
    return registrar_accion_funcional(
        nueva_orden,
        accion_id=ACCION_DATOS_RECEPCION,
        accion=ACCION_CORREGIR_DATOS_INGRESO,
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=(
            f"Datos del ingreso corregidos. Motivo: {motivo.rstrip('.')}. "
            f"{detalle}"
        ),
    )


def imei_real_registrable(orden: OrdenReparacion) -> bool:
    """La accion «Registrar o corregir el IMEI real» corresponde: el equipo
    todavia no salio del local (DEC-AJ-06). VAL-01: tambien con un IMEI ya
    cargado, para corregirlo."""
    return orden.recepcion is not None and (
        # REQ023: corregir los datos del equipo de una Orden entregada.
        override_vigente_para(orden)
        or (
            orden.estado_workflow is not EstadoWorkflow.ENTREGADA
            and orden.entrega is None
            and orden.devolucion is None
            and not orden.esta_cerrada
        )
    )


def confirmar_recepcion_fisica(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    fecha: datetime,
    observaciones: str | None = None,
) -> OrdenReparacion:
    """El equipo quedo fisicamente en el local: empieza la custodia.

    Exige el estado fisico registrado (se documenta en que condiciones se
    recibe). Una regularizacion exige ademas una observacion que la
    justifique. Se confirma una sola vez.
    """
    validar_alguno_de(usuario, ROLES_RECEPCION_EQUIPO)

    if not politica_de(orden.origen).requiere_confirmacion_recepcion:
        raise PrecondicionInvalidaError(
            f"Un equipo {orden.origen.value} llega por el circuito de "
            "Gestion RT: su politica no usa confirmacion de recepcion."
        )
    recepcion = orden.recepcion
    if recepcion is None:
        raise PrecondicionInvalidaError(
            "Registra primero los datos del ingreso (estado fisico y "
            "accesorios): la Orden es anterior al registro de recepcion."
        )
    _exigir_recepcion_modificable(orden)
    if not estado_fisico_registrado(recepcion.datos):
        raise PrecondicionInvalidaError(
            "No se confirma la recepcion sin registrar el estado fisico del "
            "equipo."
        )
    observaciones = _texto(observaciones)
    regularizacion = recepcion.registro is RegistroRecepcion.REGULARIZACION
    if regularizacion and observaciones is None:
        raise PrecondicionInvalidaError(
            "La regularizacion de la custodia exige una observacion que la "
            "justifique."
        )

    nueva_orden = orden.model_copy(deep=True)
    nueva_orden.recepcion.confirmacion = ConfirmacionRecepcion(
        usuario_id=usuario.id,
        fecha=fecha,
        observaciones=observaciones,
    )
    observacion = "Regularizacion de custodia" if regularizacion else None
    if observaciones:
        observacion = (
            f"{observacion}: {observaciones}" if observacion else observaciones
        )
    return registrar_accion_funcional(
        nueva_orden,
        accion_id=ACCION_CONFIRMAR_RECEPCION,
        accion="CONFIRMAR_RECEPCION_FISICA",
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=observacion,
    )


def registrar_equipo_no_recibido(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    fecha: datetime,
    motivo: str,
) -> OrdenReparacion:
    """Recepcion o Administracion registran que el equipo nunca ingreso.

    Es la alternativa explicita a confirmar la recepcion. DC31: resuelve la
    custodia ANTES de cancelar una Orden activa sin trabajo COMPLETO (el
    cliente no trajo el equipo), o cierra una Orden CANCELADA del circuito
    anterior sin devolucion fisica. Exige motivo y ninguna evidencia de que
    el equipo estuvo en el local: ante un historial contradictorio se
    rechaza para regularizar. Se
    registra una sola vez. En una Orden anterior sin registro de recepcion,
    lo crea como REGULARIZACION.
    """
    validar_alguno_de(usuario, ROLES_RECEPCION_EQUIPO)

    if not politica_de(orden.origen).requiere_confirmacion_recepcion:
        raise PrecondicionInvalidaError(
            f"Un equipo {orden.origen.value} llega por el circuito de "
            "Gestion RT: su politica no registra la recepcion."
        )
    if orden.estado_workflow is not EstadoWorkflow.CANCELADA and any(
        detalle.estado is EstadoReparacionDetail.COMPLETO
        for detalle in orden.reparaciones_detail
    ):
        raise PrecondicionInvalidaError(
            '"Equipo no recibido" no corresponde: la Orden tiene trabajos '
            "completos, que exigen el equipo en el local."
        )
    if orden.recepcion is not None and orden.recepcion.confirmada:
        confirmacion = orden.recepcion.confirmacion
        cuando = f"{confirmacion.fecha:%Y-%m-%d %H:%M}"
        raise PrecondicionInvalidaError(
            'No se puede registrar "Equipo no recibido": la recepcion '
            f"fisica ya se confirmo el {cuando} ({confirmacion.usuario_id}). "
            "El equipo esta en custodia: corresponde registrar su devolucion."
        )
    _exigir_recepcion_modificable(orden)
    evidencias = evidencias_de_equipo(orden)
    if evidencias:
        raise PrecondicionInvalidaError(
            'No se puede registrar "Equipo no recibido": '
            + "; ".join(evidencias)
            + ". Regulariza la custodia (confirmar la recepcion y registrar "
            "la devolucion)."
        )
    motivo = _texto(motivo)
    if motivo is None:
        raise PrecondicionInvalidaError(
            '"Equipo no recibido" exige un motivo.'
        )

    nueva_orden = orden.model_copy(deep=True)
    if nueva_orden.recepcion is None:
        nueva_orden.recepcion = RecepcionEquipo(
            registro=RegistroRecepcion.REGULARIZACION,
            registrado_por=usuario.id,
            registrado_en=fecha,
        )
    nueva_orden.recepcion.no_recibido = NoRecepcion(
        usuario_id=usuario.id, fecha=fecha, motivo=motivo
    )
    return registrar_accion_funcional(
        nueva_orden,
        accion_id=ACCION_EQUIPO_NO_RECIBIDO,
        accion="REGISTRAR_EQUIPO_NO_RECIBIDO",
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=motivo,
    )


def agregar_nota_recepcion(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    fecha: datetime,
    texto: str,
    interna: bool = False,
) -> OrdenReparacion:
    """Observacion complementaria del ingreso, antes o despues de confirmar.

    No reemplaza nada: se agrega con su usuario y fecha. Una nota
    ``interna`` es solo para el personal: nunca sale en un documento.
    """
    validar_alguno_de(usuario, ROLES_RECEPCION_EQUIPO)
    texto = _texto(texto)
    if texto is None:
        raise PrecondicionInvalidaError("La observacion no puede estar vacia.")
    if orden.recepcion is None:
        raise PrecondicionInvalidaError(
            "Registra primero los datos del ingreso: la Orden es anterior al "
            "registro de recepcion."
        )

    nueva_orden = orden.model_copy(deep=True)
    nueva_orden.recepcion.notas.append(
        NotaRecepcion(
            usuario_id=usuario.id, fecha=fecha, texto=texto, interna=interna
        )
    )
    return registrar_accion_funcional(
        nueva_orden,
        accion_id=ACCION_NOTA_RECEPCION,
        accion="AGREGAR_OBSERVACION_RECEPCION",
        fecha=fecha,
        usuario_id=usuario.id,
        observacion=f"Nota interna: {texto}" if interna else texto,
    )


# --- Salida del equipo -------------------------------------------------------


def tipo_de_entrega(orden: OrdenReparacion) -> TipoEntrega:
    """Que se entrega: reparacion terminada o devolucion sin reparacion."""
    if (
        orden.estado_workflow is EstadoWorkflow.CANCELADA
        or finalizada_sin_reparacion(orden)
    ):
        return TipoEntrega.DEVOLUCION_SIN_REPARACION
    return TipoEntrega.REPARACION_TERMINADA


@dataclass(frozen=True)
class DatosRetiro:
    """Lo que el formulario de entrega dice de quien retira (DEC-AJ-09).

    «¿Retira otra persona?»: si no, retira el titular y no se pide nada
    mas; si si, ``nombre``, ``apellido`` y ``telefono`` son obligatorios.
    No se piden el vinculo, el DNI ni otra identificacion, ni una
    autorizacion formal.
    """

    otra_persona: bool = False
    nombre: str | None = None
    apellido: str | None = None
    telefono: str | None = None
    observaciones: str | None = None


def nombre_del_titular(orden: OrdenReparacion) -> str:
    """El titular de la Orden: el cliente, tal como se cargo."""
    if orden.cliente is not None and _texto(orden.cliente.nombre_apellido):
        return orden.cliente.nombre_apellido.strip()
    return "Titular"


def armar_entrega(
    orden: OrdenReparacion,
    *,
    usuario: Usuario,
    fecha: datetime,
    retiro: DatosRetiro,
) -> EntregaEquipo:
    """La salida fisica del equipo hacia el cliente y quien lo retiro.

    DEC-AJ-09 (P-05): si retira el titular, queda su nombre sin pedir otro
    dato; si retira otra persona, su nombre, apellido y telefono son
    obligatorios. Que retire otra persona no modifica ni anula la garantia.
    """
    if not retiro.otra_persona:
        return EntregaEquipo(
            tipo=tipo_de_entrega(orden),
            entregado_por=usuario.id,
            recibido_por=nombre_del_titular(orden),
            retira_otra_persona=False,
            fecha=fecha,
            observaciones=_texto(retiro.observaciones),
        )
    datos = {
        "el nombre": _texto(retiro.nombre),
        "el apellido": _texto(retiro.apellido),
        "el telefono": _texto(retiro.telefono),
    }
    faltan = [campo for campo, valor in datos.items() if valor is None]
    if faltan:
        raise PrecondicionInvalidaError(
            "Si retira otra persona, indica "
            + ", ".join(faltan[:-1])
            + (" y " if len(faltan) > 1 else "")
            + faltan[-1]
            + " de quien retira."
        )
    return EntregaEquipo(
        tipo=tipo_de_entrega(orden),
        entregado_por=usuario.id,
        recibido_por=f"{datos['el nombre']} {datos['el apellido']}",
        retira_otra_persona=True,
        telefono_receptor=datos["el telefono"],
        fecha=fecha,
        observaciones=_texto(retiro.observaciones),
    )
