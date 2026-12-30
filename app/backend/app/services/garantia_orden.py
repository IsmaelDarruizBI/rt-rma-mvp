"""Garantia unica por Orden (REQ015, DEC-AJ-93) y su copia en los trabajos.

En el modelo POR_ORDEN la Orden es la unica fuente del plazo:

- al crearla copia los parametros generales (OK y NO OK, D-G1 y D-G2) y la
  garantia queda a definir segun el check-in (D-G3);
- el check-in vigente sugiere los dias de OK o de NO OK (las dos causas de
  NO OK comparten el plazo); el definitivo los sigue, salvo que haya un
  ajuste manual, que nunca se pisa (D-G5, D-G7);
- ``detalle.garantia_dias`` de cada trabajo no cancelado es la copia de la
  garantia de la Orden (0 mientras esta a definir), para que los documentos,
  la vigencia de la Garantia RMA, los antecedentes y los reportes sigan
  leyendo lo mismo. La copia no se edita por separado: se escribe aca;
- agregar o cancelar trabajos no cambia la garantia de la Orden (D-G10);
- una Orden interna RT no tiene garantia comercial (D-G12);
- una Orden de Garantia RMA conserva el vencimiento de la garantia original
  (D-G14): al entregarla, su garantia son los dias que quedan hasta esa
  fecha, sin un check-in nuevo, y vence ese mismo dia (aunque se entregue el
  ultimo). Solo un ajuste manual autorizado (D-G7) la cambia;
- el check-in define la garantia solo con un resultado explicito (OK, o
  NO OK con su causa, DEC-AJ-94); un registro sin resultado nunca se
  interpreta como OK;
- vuelta atras y nuevo despliegue: lo que haya escrito el backend anterior
  en una Orden POR_ORDEN (un check-in sin resultado, un trabajo agregado o
  un ajuste por trabajo) se incorpora con ``normalizar`` al leerla o antes
  de modificarla. La regla exacta esta en ``normalizar``.

Las Ordenes POR_DETALLE (anteriores a REQ015) no pasan por aca: conservan
sus reglas de siempre (D-G15).
"""

from datetime import date, datetime, timezone, tzinfo

from app.domain.garantia import (
    GARANTIA_MAXIMA_DIAS,
    ParametrosGarantia,
    vencimiento_garantia,
)
from app.domain.models import (
    AjusteGarantiaOrden,
    EstadoReparacionDetail,
    EstadoWorkflow,
    GarantiaOrden,
    ModeloGarantia,
    OrdenReparacion,
    OrigenOrden,
    PoliticaGarantiaRma,
    ResultadoCheckin,
    Usuario,
    VigenciaGarantiaOrigen,
)

from .exceptions import DatosInvalidosError, PrecondicionInvalidaError


def es_por_orden(orden: OrdenReparacion) -> bool:
    return orden.modelo_garantia is ModeloGarantia.POR_ORDEN


def garantia_inicial(
    origen: OrigenOrden,
    parametros: ParametrosGarantia,
    vigencias_origen: list[VigenciaGarantiaOrigen] | None = None,
) -> GarantiaOrden:
    """La garantia con la que nace una Orden POR_ORDEN.

    Cliente Externo: a definir segun el check-in. RT interno: sin garantia
    comercial (0 dias, D-G12). Garantia RMA: a definir al entregarla, con el
    vencimiento de la garantia original como referencia (D-G14): el mas
    lejano de los trabajos reclamados, que con una garantia por Orden es el
    mismo para todos.
    """
    if origen is OrigenOrden.RT_INTERNO:
        return GarantiaOrden(dias_ok=0, dias_no_ok=0, dias_sugeridos=0, dias=0)
    vence = None
    if origen is OrigenOrden.RMA_GARANTIA_REPARACION:
        vencimientos = [v.vence for v in vigencias_origen or [] if v.vence]
        vence = max(vencimientos) if vencimientos else None
    return GarantiaOrden(
        dias_ok=parametros.dias_ok,
        dias_no_ok=parametros.dias_no_ok,
        vence_referencia=vence,
    )


def campos_por_orden(
    origen: OrigenOrden,
    parametros: ParametrosGarantia | None,
    vigencias_origen: list[VigenciaGarantiaOrigen] | None = None,
) -> dict:
    """Los campos de garantia de una Orden nueva: POR_ORDEN con
    ``parametros`` (el backend de REQ015); sin ellos, el modelo anterior."""
    if parametros is None:
        return {}
    return {
        "modelo_garantia": ModeloGarantia.POR_ORDEN,
        "garantia": garantia_inicial(origen, parametros, vigencias_origen),
    }


def resultado_vigente(orden: OrdenReparacion) -> ResultadoCheckin | None:
    """El resultado del check-in vigente; ``None`` sin check-in o si el
    vigente es un registro anterior a DEC-AJ-94 (solo ``realizado``)."""
    recepcion = orden.recepcion
    if recepcion is None or not recepcion.registros_checkin:
        return None
    return recepcion.registros_checkin[-1].resultado


def checkin_sin_resultado(orden: OrdenReparacion) -> bool:
    """Hay check-in vigente pero sin resultado explicito: en una Orden
    POR_ORDEN solo lo deja el backend anterior (vuelta atras), que conoce
    solo «realizado»."""
    checkin = orden.recepcion.datos.checkin if orden.recepcion else None
    return checkin is not None and resultado_vigente(orden) is None


def dias_sugeridos_por_checkin(orden: OrdenReparacion) -> int | None:
    """Los dias que sugiere el resultado del check-in vigente: OK, o NO OK
    con cualquiera de sus causas (D-G2). ``None`` sin check-in o con un
    registro sin resultado, que no se interpreta (DEC-AJ-94)."""
    garantia = orden.garantia
    resultado = resultado_vigente(orden)
    if garantia is None or resultado is None:
        return None
    if resultado is ResultadoCheckin.OK:
        return garantia.dias_ok
    return garantia.dias_no_ok


def _plazo_aplicado_por_el_backend_anterior(
    orden: OrdenReparacion,
) -> int | None:
    """El plazo que el backend anterior aplico al entregar una Orden
    POR_ORDEN de Cliente Externo con su check-in sin resultado: su regla
    de siempre sobre la copia de la Orden en los trabajos (realizado: los
    dias de OK; no realizado: los de NO OK). Es lo que dijo su comprobante
    de entrega; no afirma que el check-in fuera OK."""
    garantia = orden.garantia
    checkin = orden.recepcion.datos.checkin if orden.recepcion else None
    if garantia is None or checkin is None:
        return None
    return garantia.dias_ok if checkin else garantia.dias_no_ok


def dias_de_la_copia(orden: OrdenReparacion) -> int:
    """Lo que se copia en cada trabajo: los dias de la Orden, 0 a definir."""
    garantia = orden.garantia
    return 0 if garantia is None or garantia.dias is None else garantia.dias


def copia_para_detalle(orden: OrdenReparacion) -> dict:
    """Los campos de garantia de un trabajo de una Orden POR_ORDEN: la
    copia de la Orden. Los plazos de OK y NO OK y la politica RMA tambien se
    copian, para que un backend anterior (vuelta atras) calcule lo mismo.

    Con un ajuste manual, el backend anterior no lo conoce (esta en la
    Orden): los dos plazos y el sugerido son los dias ajustados (0 incluido)
    y la Garantia RMA queda sin politica, para que recalcular el check-in o
    entregar den el mismo valor."""
    garantia = orden.garantia
    dias = dias_de_la_copia(orden)
    if garantia.ajustes:
        return {
            "garantia_dias": dias,
            "garantia_dias_sugerida": dias,
            "garantia_con_checkin": dias,
            "garantia_sin_checkin": dias,
            "politica_garantia_rma": None,
        }
    return {
        "garantia_dias": dias,
        "garantia_dias_sugerida": dias,
        "garantia_con_checkin": garantia.dias_ok,
        "garantia_sin_checkin": garantia.dias_no_ok,
        "politica_garantia_rma": (
            PoliticaGarantiaRma.PLAZO_RESTANTE
            if orden.origen is OrigenOrden.RMA_GARANTIA_REPARACION
            else None
        ),
    }


def sincronizar_copias(orden: OrdenReparacion) -> OrdenReparacion:
    """Escribe la garantia de la Orden en cada trabajo no cancelado.

    Un trabajo cancelado conserva lo que tenia: no tiene garantia ni genera
    elegibilidad (D-G13). Sin cambios, devuelve la misma Orden."""
    if not es_por_orden(orden):
        return orden
    campos = copia_para_detalle(orden)
    pendientes = [
        d
        for d in orden.reparaciones_detail
        if d.estado is not EstadoReparacionDetail.CANCELADO
        and any(getattr(d, k) != v for k, v in campos.items())
    ]
    if not pendientes:
        return orden
    nueva = orden.model_copy(deep=True)
    ids = {d.id for d in pendientes}
    for detalle in nueva.reparaciones_detail:
        if detalle.id in ids:
            for campo, valor in campos.items():
                setattr(detalle, campo, valor)
    return nueva


def aplicar_checkin(orden: OrdenReparacion) -> OrdenReparacion:
    """Tras registrar o corregir el check-in: la garantia sugerida de la
    Orden y, sin ajuste manual, la definitiva (D-G5). Copia a los trabajos.

    Un check-in vigente sin resultado (del backend anterior) no define la
    garantia: queda a definir hasta registrar el resultado, salvo un ajuste
    manual, que nunca se pisa. Los registros no se tocan.
    """
    if (
        not es_por_orden(orden)
        or orden.origen is not OrigenOrden.CLIENTE_EXTERNO
    ):
        return sincronizar_copias(orden)
    if checkin_sin_resultado(orden):
        garantia = orden.garantia
        if garantia.dias_sugeridos is None and (
            garantia.ajustes or garantia.dias is None
        ):
            return sincronizar_copias(orden)
        nueva = orden.model_copy(deep=True)
        nueva.garantia.dias_sugeridos = None
        if not nueva.garantia.ajustes:
            nueva.garantia.dias = None
        return sincronizar_copias(nueva)
    sugeridos = dias_sugeridos_por_checkin(orden)
    if sugeridos is None:
        return sincronizar_copias(orden)
    nueva = orden.model_copy(deep=True)
    nueva.garantia.dias_sugeridos = sugeridos
    if not nueva.garantia.ajustes:
        nueva.garantia.dias = sugeridos
    return sincronizar_copias(nueva)


def tiene_garantia(orden: OrdenReparacion) -> bool:
    """D-G6: la Orden tiene garantia que definir o mayor a cero. Una
    garantia a definir segun el check-in cuenta: no permite eludir el
    control del check-in antes de entregar."""
    garantia = orden.garantia
    return garantia is not None and (
        garantia.dias is None or garantia.dias > 0
    )


def ajustar(
    orden: OrdenReparacion,
    *,
    dias: int,
    motivo: str,
    usuario: Usuario,
    fecha: datetime,
) -> OrdenReparacion:
    """D-G7: cambia la garantia definitiva de la Orden, con motivo.

    El permiso, la Orden abierta y no entregada los controla quien llama
    (``services.garantias``). De 0 a 730 dias. El sugerido no se toca."""
    if not es_por_orden(orden):
        raise PrecondicionInvalidaError(
            "Esta Orden conserva la garantia por trabajo (anterior a la "
            "garantia unica): se ajusta en cada trabajo."
        )
    if not garantia_ajustable_por_origen(orden):
        raise PrecondicionInvalidaError(
            "Una Orden interna RT no tiene garantia comercial (D-G12): no "
            "se ajusta."
        )
    if dias < 0 or dias > GARANTIA_MAXIMA_DIAS:
        raise DatosInvalidosError(
            f"La garantia debe estar entre 0 y {GARANTIA_MAXIMA_DIAS} dias."
        )
    motivo = (motivo or "").strip()
    if not motivo:
        raise DatosInvalidosError(
            "Ajustar la garantia exige indicar el motivo."
        )
    if orden.garantia.dias == dias:
        raise PrecondicionInvalidaError(
            f"La Orden ya tiene {dias} dias de garantia."
        )
    nueva = orden.model_copy(deep=True)
    nueva.garantia.ajustes.append(
        AjusteGarantiaOrden(
            dias_anteriores=nueva.garantia.dias,
            dias_nuevos=dias,
            motivo=motivo,
            usuario_id=usuario.id,
            fecha=fecha,
        )
    )
    nueva.garantia.dias = dias
    nueva.updated_at = fecha
    return sincronizar_copias(nueva)


def aplicar_garantia_rma(
    orden: OrdenReparacion, entrega: date
) -> OrdenReparacion:
    """D-G14: al entregar una Garantia RMA POR_ORDEN, su garantia son los
    dias que quedan hasta el vencimiento original (nunca negativos), sin
    extenderlo. Un ajuste manual no se pisa."""
    garantia = orden.garantia
    if (
        not es_por_orden(orden)
        or orden.origen is not OrigenOrden.RMA_GARANTIA_REPARACION
    ):
        return orden
    restante = (
        max((garantia.vence_referencia - entrega).days, 0)
        if garantia.vence_referencia is not None
        else 0
    )
    nueva = orden.model_copy(deep=True)
    nueva.garantia.dias_sugeridos = restante
    if not nueva.garantia.ajustes:
        nueva.garantia.dias = restante
    return sincronizar_copias(nueva)


def garantia_ajustable_por_origen(orden: OrdenReparacion) -> bool:
    """D-G7 y D-G12: Cliente Externo y Garantia RMA admiten un ajuste
    manual autorizado (en la RMA, la unica via para extender el vencimiento
    original, como excepcion comercial con motivo y auditoria); una Orden
    interna RT no tiene garantia comercial."""
    return orden.origen is not OrigenOrden.RT_INTERNO


def vencimiento(
    orden: OrdenReparacion,
    entrega: datetime | None,
    zona_horaria: tzinfo,
) -> date | None:
    """El ultimo dia de la garantia de una Orden POR_ORDEN entregada.

    El de siempre (dia de la entrega + dias), salvo en una Garantia RMA sin
    ajuste manual (D-G14): vence el mismo dia que la garantia original,
    tambien si se entrego ese ultimo dia (la regla es inclusiva: los 0 dias
    restantes no la dejan sin garantia). Entregada despues, no tiene."""
    garantia = orden.garantia
    if garantia is None or garantia.dias is None or entrega is None:
        return None
    if (
        orden.origen is OrigenOrden.RMA_GARANTIA_REPARACION
        and not garantia.ajustes
        and garantia.vence_referencia is not None
    ):
        dia = entrega.astimezone(zona_horaria).date()
        return (
            garantia.vence_referencia
            if dia <= garantia.vence_referencia
            else None
        )
    return vencimiento_garantia(entrega, garantia.dias, zona_horaria)


def _ajuste_del_backend_anterior(
    orden: OrdenReparacion,
) -> AjusteGarantiaOrden | None:
    """Vuelta atras: el backend anterior no conoce la garantia de la Orden y
    ajusta trabajo por trabajo. El ajuste por trabajo mas reciente,
    posterior al ultimo de la Orden, pasa a ser un ajuste de la Orden (con
    su motivo, usuario y fecha). El backend nuevo nunca ajusta por trabajo
    una Orden POR_ORDEN, asi que todo ajuste por trabajo viene de alli."""
    ajustes = orden.garantia.ajustes
    ultimo = ajustes[-1].fecha if ajustes else None
    candidatos = [
        ajuste
        for detalle in orden.reparaciones_detail
        if detalle.estado is not EstadoReparacionDetail.CANCELADO
        for ajuste in detalle.ajustes_garantia
        if ultimo is None or ajuste.fecha > ultimo
    ]
    if not candidatos:
        return None
    reciente = max(candidatos, key=lambda a: a.fecha)
    return AjusteGarantiaOrden(
        dias_anteriores=orden.garantia.dias,
        dias_nuevos=reciente.dias_nuevos,
        motivo=reciente.motivo,
        usuario_id=reciente.usuario_id,
        fecha=reciente.fecha,
    )


def _fecha_de_entrega(orden: OrdenReparacion) -> datetime | None:
    """La de ``services.ordenes.fecha_de_entrega`` (sin importarla: ese
    modulo importa este)."""
    if orden.entrega is not None:
        return orden.entrega.fecha
    pasos = [
        paso.fecha
        for paso in orden.historial
        if paso.referencia_id == "PROC-REP-270"
    ]
    return max(pasos) if pasos else None


def _entregada_por_el_backend_anterior(
    orden: OrdenReparacion, entregada: datetime, zona_horaria: tzinfo
) -> OrdenReparacion:
    """La garantia de una Orden POR_ORDEN que entrego el backend anterior.

    El backend nuevo nunca entrega con la garantia a definir ni con un
    check-in vigente sin resultado (``exigir_checkin_para_entrega``): si la
    Orden entregada tiene alguna de las dos cosas, la entrego el anterior.
    Su garantia es la que ese backend aplico y documento:

    - Garantia RMA: los dias que le quedaban a la garantia original al
      entregarla (D-G14), sin extenderla;
    - Cliente Externo: el plazo de su regla sobre la copia de la Orden
      (``_plazo_aplicado_por_el_backend_anterior``). Un ajuste manual de la
      Orden no se pisa.

    Se calcula al leerla: una Orden cerrada no se modifica ni se guarda, y
    sus registros de check-in y documentos quedan como estan."""
    garantia = orden.garantia
    if garantia.dias is not None and not checkin_sin_resultado(orden):
        return orden
    if orden.origen is OrigenOrden.RMA_GARANTIA_REPARACION:
        if garantia.dias is not None:
            return orden
        return aplicar_garantia_rma(
            orden, entregada.astimezone(zona_horaria).date()
        )
    if orden.origen is not OrigenOrden.CLIENTE_EXTERNO:
        return orden
    plazo = _plazo_aplicado_por_el_backend_anterior(orden)
    if plazo is None:
        return orden
    nueva = orden.model_copy(deep=True)
    nueva.garantia.dias_sugeridos = plazo
    if not nueva.garantia.ajustes:
        nueva.garantia.dias = plazo
    return nueva


def normalizar(
    orden: OrdenReparacion, zona_horaria: tzinfo = timezone.utc
) -> OrdenReparacion:
    """Reconcilia una Orden POR_ORDEN con lo que haya escrito un backend
    anterior (vuelta atras y nuevo despliegue), antes de mostrarla,
    modificarla, entregarla o emitir sus documentos. Nunca reescribe un
    registro de check-in ni inventa un resultado:

    - Orden abierta: un check-in vigente sin resultado no define la
      garantia; queda a definir (salvo un ajuste manual) y la entrega pide
      registrar el resultado (``aplicar_checkin``). Un resultado explicito
      posterior la define como siempre;
    - Orden entregada por el backend anterior: la garantia que ese backend
      aplico y documento (``_entregada_por_el_backend_anterior``),
      calculada al leerla;
    - despues, un ajuste por trabajo pasa a la Orden
      (``_ajuste_del_backend_anterior``), con los dias que tenia antes;
    - los trabajos agregados reciben la copia de la Orden.

    POR_DETALLE: devuelve la misma Orden, sin tocarla."""
    if not es_por_orden(orden) or orden.garantia is None:
        return orden
    entregada = _fecha_de_entrega(orden)
    if entregada is not None:
        orden = sincronizar_copias(
            _entregada_por_el_backend_anterior(orden, entregada, zona_horaria)
        )
    else:
        orden = aplicar_checkin(orden)
    ajuste = _ajuste_del_backend_anterior(orden)
    if ajuste is None:
        return orden
    orden = orden.model_copy(deep=True)
    orden.garantia.ajustes.append(ajuste)
    orden.garantia.dias = ajuste.dias_nuevos
    return sincronizar_copias(orden)


def plazos_actualizables(
    orden: OrdenReparacion, parametros: ParametrosGarantia
) -> bool:
    """C-02 (PO, 29/12/2026): la Orden abierta de Cliente Externo cuya
    garantia todavia no se otorgo y que copio otros plazos de check-in.

    Quedan como estan: las Ordenes entregadas o cerradas (su garantia ya se
    otorgo), las canceladas, las que tienen un ajuste manual autorizado
    (D-G7), las Garantias RMA (conservan el vencimiento original, D-G14), las
    internas RT (sin garantia comercial, D-G12) y las POR_DETALLE (D-G15)."""
    garantia = orden.garantia
    return (
        es_por_orden(orden)
        and garantia is not None
        and orden.origen is OrigenOrden.CLIENTE_EXTERNO
        and not orden.esta_cerrada
        and orden.estado_workflow
        not in (EstadoWorkflow.ENTREGADA, EstadoWorkflow.CANCELADA)
        and _fecha_de_entrega(orden) is None
        and not garantia.ajustes
        and (garantia.dias_ok, garantia.dias_no_ok)
        != (parametros.dias_ok, parametros.dias_no_ok)
    )


def actualizar_plazos(
    orden: OrdenReparacion, parametros: ParametrosGarantia
) -> OrdenReparacion:
    """C-02: copia a la Orden los plazos de check-in vigentes y recalcula la
    garantia con la regla de siempre (``aplicar_checkin``: con un resultado
    de check-in, la sugerida y la definitiva; sin el, sigue a definir).
    Copia a los trabajos. Sin cambios si la Orden no es actualizable."""
    if not plazos_actualizables(orden, parametros):
        return orden
    nueva = orden.model_copy(deep=True)
    nueva.garantia.dias_ok = parametros.dias_ok
    nueva.garantia.dias_no_ok = parametros.dias_no_ok
    return aplicar_checkin(nueva)
