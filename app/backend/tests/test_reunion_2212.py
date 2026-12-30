"""Reunion del 22/12/2026: REQ024 (P-53), REQ025 (P-54) y REQ027 (P-56).

- REQ024 (DEC-AJ-100): «Es una garantia», indicador puramente informativo.
- REQ025 (DEC-AJ-101): reclasificar una Orden de Garantia RMA como Cliente
  Externo, la misma Orden, despues de la revision y antes de ejecutar.
- REQ027 (DEC-AJ-103): el PIN de desbloqueo en la impresion del comprobante
  de ingreso, leido al imprimir y nunca guardado en el documento.

Modo JSON (``auth_modo=demo``), datos sinteticos.
"""

import pytest

from app.application.edicion_administrativa import (
    OperacionEdicion,
    editar_orden_entregada,
    version_de,
)
from app.application.indicador_garantia import marcar_indicador_garantia
from app.application.reporting.definiciones import hechos_de
from app.application.reporting.referencia import cumple
from app.repositories.reportes import Filtros
from app.services import reclasificacion as servicio_reclasificacion
from app.services.exceptions import PrecondicionInvalidaError
from tests.fixtures import api_salidas as f
from tests.fixtures import iteracion1 as it
from tests.fixtures.custodia import confirmar_recepcion

PIN = "Clave 7391-xq"


@pytest.fixture
def directorio(tmp_path):
    f.sembrar(tmp_path)
    return tmp_path


@pytest.fixture
def cliente(directorio):
    with f.cliente_http(directorio) as http:
        yield http


@pytest.fixture
def contexto(cliente):
    return cliente.app.state.contexto


def _orden(cliente, orden_id) -> dict:
    return f.ok(cliente.get(f"/api/orders/{orden_id}"))


def _crear(cliente, es_garantia=None) -> dict:
    cuerpo = {
        "usuario_id": f.RECEPCION,
        "cliente": {"nombre_apellido": "Cliente", "telefono": "341-1"},
        "equipo": {
            "marca": "Apple",
            "modelo": "iPhone 14",
            "falla_reportada": "No carga.",
        },
    }
    if es_garantia is not None:
        cuerpo["es_garantia"] = es_garantia
    return f.ok(cliente.post("/api/orders", json=cuerpo))


def _indicador(cliente, orden_id, valor, usuario=f.RECEPCION, motivo=None):
    return cliente.put(
        f"/api/orders/{orden_id}/warranty-indicator",
        json={"usuario_id": usuario, "es_garantia": valor, "motivo": motivo},
    )


def _codigos_custodia(orden) -> set[str]:
    return {a["codigo"] for a in orden["acciones_custodia"]}


def _pasos(orden, accion) -> list[dict]:
    return [p for p in orden["historial"] if p["accion"] == accion]


# --- REQ024: indicador informativo -------------------------------------------


def test_req024_se_marca_al_crear_y_se_muestra(cliente):
    orden = _crear(cliente, es_garantia=True)

    assert orden["origen"] == "CLIENTE_EXTERNO"
    assert orden["es_garantia"] is True
    assert orden["indicador_garantia"] is True
    (fila,) = [
        o for o in f.ok(cliente.get("/api/orders")) if o["id"] == orden["id"]
    ]
    assert fila["indicador_garantia"] is True
    assert fila["es_garantia"] is True


def test_req024_sin_efecto_operativo(cliente, contexto):
    """Dos Ordenes iguales, una marcada: mismo Origen, cobro, estados,
    acciones y autorizaciones."""
    marcada = _crear(cliente, es_garantia=True)["id"]
    comun = _crear(cliente)["id"]
    for orden_id in (marcada, comun):
        f.agregar(cliente, orden_id)
        f.generar_ingreso(cliente, orden_id)

    a, b = _orden(cliente, marcada), _orden(cliente, comun)

    for campo in (
        "origen",
        "estado_workflow",
        "current_process",
        "modelo_garantia",
        "garantia",
    ):
        assert a[campo] == b[campo], campo
    da, db = (contexto.ordenes.obtener(o) for o in (marcada, comun))
    assert (da.total, da.saldo, da.estado_pago) == (
        db.total,
        db.saldo,
        db.estado_pago,
    )
    assert [d["estado_autorizacion"] for d in a["reparaciones_detail"]] == [
        d["estado_autorizacion"] for d in b["reparaciones_detail"]
    ]
    assert {x["codigo"] for x in a["acciones_disponibles"]} == {
        x["codigo"] for x in b["acciones_disponibles"]
    }
    assert a["es_garantia"] and not b["es_garantia"]


def test_req024_editar_queda_en_el_historial(cliente):
    orden_id = _crear(cliente)["id"]
    assert "MARCAR_INDICADOR_GARANTIA" in _codigos_custodia(
        _orden(cliente, orden_id)
    )

    orden = f.ok(_indicador(cliente, orden_id, True, motivo="Venta 4521"))

    assert orden["indicador_garantia"] is True
    (paso,) = _pasos(orden, "MARCAR_INDICADOR_GARANTIA")
    assert paso["referencia_id"] == "ACC-REP-023"
    assert paso["usuario_id"] == f.RECEPCION
    assert "No -> Sí" in paso["observacion"]
    assert "Venta 4521" in paso["observacion"]
    # El mismo valor no es un cambio.
    f.conflicto(_indicador(cliente, orden_id, True))
    orden = f.ok(_indicador(cliente, orden_id, False))
    assert orden["indicador_garantia"] is False
    assert len(_pasos(orden, "MARCAR_INDICADOR_GARANTIA")) == 2


def test_req024_permiso_de_corregir_el_ingreso(cliente):
    orden_id = _crear(cliente)["id"]
    f.conflicto(_indicador(cliente, orden_id, True, usuario=f.TECNICO))
    f.ok(_indicador(cliente, orden_id, True, usuario=f.COORDINADOR))


def test_req024_entregada_solo_por_la_edicion_administrativa(
    cliente, contexto
):
    orden_id = it.entregada(cliente)
    f.conflicto(_indicador(cliente, orden_id, True), "ORDEN_CERRADA")

    resultado = editar_orden_entregada(
        contexto,
        orden_id=orden_id,
        usuario_id=f.ADMINISTRADOR,
        version_esperada=version_de(contexto.ordenes.obtener(orden_id)),
        operaciones=[
            OperacionEdicion(
                "MARCAR_INDICADOR_GARANTIA", {"es_garantia": True}
            )
        ],
        motivo=None,
        aplicar=True,
    )

    assert resultado.orden.es_garantia is True
    assert resultado.orden.estado_workflow.value == "ENTREGADA"
    cambios = {
        (c.entidad, c.campo, c.anterior, c.nuevo)
        for c in resultado.edicion.cambios
    }
    assert ("INDICADOR_GARANTIA", "es_garantia", "False", "True") in cambios


def test_req024_p51_basta_el_permiso_de_editar_la_orden_entregada(
    cliente, contexto
):
    """Correccion del PO (cierre del 30/12/2026, DEC-AJ-99): dentro de la
    edicion administrativa, ORDEN_ENTREGADA_EDITAR habilita el indicador
    sin exigir ademas INGRESO_CORREGIR. Fuera de esa edicion no amplia
    nada."""
    from app.domain.models import RolUsuario
    from app.services.permisos import politica_vigente

    entregada = it.entregada(cliente)
    abierta = _crear(cliente)["id"]
    sin_corregir_ingreso = {
        "INGRESO_CORREGIR": (RolUsuario.ADMINISTRADOR,),
        "ORDEN_ENTREGADA_EDITAR": (
            RolUsuario.RECEPCION,
            RolUsuario.ADMINISTRADOR,
        ),
    }
    with politica_vigente(lambda: sin_corregir_ingreso):
        resultado = editar_orden_entregada(
            contexto,
            orden_id=entregada,
            usuario_id=f.RECEPCION,
            version_esperada=version_de(contexto.ordenes.obtener(entregada)),
            operaciones=[
                OperacionEdicion(
                    "MARCAR_INDICADOR_GARANTIA", {"es_garantia": True}
                )
            ],
            motivo=None,
            aplicar=True,
        )
        assert resultado.orden.es_garantia is True
        # Fuera de la edicion administrativa, Recepcion sigue sin el
        # permiso: el de editar la Orden entregada no se extiende.
        with pytest.raises(PrecondicionInvalidaError):
            marcar_indicador_garantia(
                contexto,
                orden_id=abierta,
                usuario_id=f.RECEPCION,
                es_garantia=True,
            )
    assert contexto.ordenes.obtener(abierta).es_garantia is False


def test_req024_filtro_de_reportes(cliente, contexto):
    marcada = _crear(cliente, es_garantia=True)["id"]
    comun = _crear(cliente)["id"]
    hechos = {
        o: hechos_de(contexto.ordenes.obtener(o)) for o in (marcada, comun)
    }

    assert cumple(hechos[marcada], Filtros(garantia=True))
    assert not cumple(hechos[comun], Filtros(garantia=True))
    assert cumple(hechos[comun], Filtros(garantia=False))
    assert cumple(hechos[marcada], Filtros())


# --- REQ025: reclasificacion -------------------------------------------------


def _rma_en_revision(cliente, con_trabajo=True) -> tuple[str, str]:
    """Origen entregado y su Garantia RMA revisada, con un trabajo de
    garantia definido (sin cerrar la definicion)."""
    origen = it.entregada(cliente)
    rma = f.ok(
        cliente.post(
            f"/api/orders/{origen}/warranty-rma",
            json={
                "usuario_id": f.RECEPCION,
                "detalle_origen_ids": ["DET-001"],
            },
        )
    )["id"]
    confirmar_recepcion(cliente, rma)
    f.ok(
        cliente.post(
            f"/api/orders/{rma}/technical-review",
            json={"usuario_id": f.TECNICO, "resultado": "Golpe: no cubierto."},
        )
    )
    if con_trabajo:
        f.ok(
            cliente.post(
                f"/api/orders/{rma}/review/details",
                json={
                    "usuario_id": f.TECNICO,
                    "tipo_reparacion_id": f.BATERIA,
                },
            )
        )
    return origen, rma


def _reclasificar(cliente, orden_id, usuario=f.RECEPCION, **extra):
    return cliente.post(
        f"/api/orders/{orden_id}/reclassification",
        json={"usuario_id": usuario, **extra},
    )


def test_req025_misma_orden_conserva_historia_y_referencias(cliente, contexto):
    origen, rma = _rma_en_revision(cliente)
    antes = _orden(cliente, rma)
    assert antes["origen"] == "RMA_GARANTIA_REPARACION"
    assert antes["indicador_garantia"] is True
    assert antes["garantia"]["vence_referencia"] is not None
    assert antes["accion_reclasificacion"]["codigo"] == "RECLASIFICAR_ORDEN"
    documentos_antes = antes["documentos_emitidos"]

    orden = f.ok(_reclasificar(cliente, rma, motivo="Golpe en la placa."))

    assert orden["id"] == rma
    assert orden["origen"] == "CLIENTE_EXTERNO"
    assert orden["orden_origen_id"] == origen
    assert orden["detalles_origen_ids"] == antes["detalles_origen_ids"]
    assert (
        orden["vigencia_garantia_origen"] == antes["vigencia_garantia_origen"]
    )
    # El historial anterior se conserva entero, con los pasos nuevos al final.
    assert orden["historial"][: len(antes["historial"])] == antes["historial"]
    (reclasificacion,) = orden["reclasificaciones"]
    assert reclasificacion["origen_anterior"] == "RMA_GARANTIA_REPARACION"
    assert reclasificacion["origen_nuevo"] == "CLIENTE_EXTERNO"
    assert reclasificacion["usuario_id"] == f.RECEPCION
    assert reclasificacion["motivo"] == "Golpe en la placa."
    assert reclasificacion["detalles_cancelados"] == ["DET-001"]
    (paso,) = _pasos(orden, "RECLASIFICAR_ORDEN")
    assert paso["referencia_id"] == "ACC-REP-089"
    (detalle,) = orden["reparaciones_detail"]
    assert detalle["estado"] == "CANCELADO"
    assert _pasos(orden, "CANCELAR_DETALLE")
    # Garantia de Cliente Externo: sin la referencia de la original.
    assert orden["garantia"]["vence_referencia"] is None
    assert orden["garantia"]["rma"] is False
    # Indicador: por omision desmarcado; los documentos emitidos, intactos.
    assert orden["indicador_garantia"] is False
    assert orden["documentos_emitidos"] == documentos_antes
    # Sin Ordenes, movimientos ni ejecuciones nuevas.
    assert orden["ejecuciones"] == []
    assert contexto.ordenes.obtener(rma).movimientos_insumo == []
    assert orden["accion_reclasificacion"] is None
    # La Orden original no cambia.
    assert _orden(cliente, origen)["estado_workflow"] == "ENTREGADA"


def test_req025_trabajos_cobrables_con_reglas_de_cliente_externo(cliente):
    _, rma = _rma_en_revision(cliente)
    antes = f.ok(cliente.get(f"/api/orders/{rma}"))
    assert antes["detalles_origen"]
    # D4: aunque un cliente anterior pida mantenerlo, se desmarca.
    reclasificada = f.ok(_reclasificar(cliente, rma, es_garantia=True))
    assert reclasificada["indicador_garantia"] is False
    # La pantalla de agregar trabajo no pide el «Trabajo original de la
    # garantia» (el backend lo rechazaria en Cliente Externo); la
    # referencia a la Orden original se conserva.
    assert reclasificada["detalles_origen"] == []
    assert f.ok(cliente.get(f"/api/orders/{rma}"))["detalles_origen"] == []
    assert reclasificada["orden_origen_id"] == antes["orden_origen_id"]

    # P-50: un trabajo sin precio de catalogo (precio pendiente) y la
    # autorizacion automatica (DEC-AJ-98), sin autorizacion adicional.
    orden = f.ok(
        cliente.post(
            f"/api/orders/{rma}/review/details",
            json={"usuario_id": f.TECNICO, "tipo_reparacion_id": f.BATERIA},
        )
    )

    nuevo = orden["reparaciones_detail"][-1]
    assert nuevo["estado"] != "CANCELADO"
    assert nuevo["estado_autorizacion"] == "AUTORIZADO"
    assert orden["indicador_garantia"] is False
    finalizada = f.ok(
        cliente.post(
            f"/api/orders/{rma}/definition/finalize",
            json={"usuario_id": f.TECNICO},
        )
    )
    assert finalizada["origen"] == "CLIENTE_EXTERNO"


def test_req025_despues_falta_agregar_los_trabajos(cliente):
    """La Orden no queda «sin trabajos vigentes» (que lleva a devolver el
    equipo y anular): la definicion sigue abierta y el tecnico agrega los
    trabajos cobrables desde la revision."""
    _, rma = _rma_en_revision(cliente)
    orden = f.ok(_reclasificar(cliente, rma))

    assert orden["situacion"]["codigo"] == "REQUIERE_AGREGAR_TRABAJOS"
    (tarea,) = orden["situacion"]["tareas"]
    assert tarea["titulo"] == "Agregar los trabajos cobrables"
    codigos = {a["codigo"] for a in orden["acciones_disponibles"]}
    assert "AGREGAR_DETALLE_DESDE_REVISION" in codigos
    # Si el cliente no acepta, la devolucion sin reparar sigue disponible.
    assert "REGISTRAR_DEVOLUCION" in codigos
    # Finalizar sin agregar trabajos es decidir que no hay nada que hacer:
    # la regla de siempre (DC31) lleva a devolver el equipo y anular.
    finalizada = f.ok(
        cliente.post(
            f"/api/orders/{rma}/definition/finalize",
            json={"usuario_id": f.TECNICO},
        )
    )
    assert finalizada["situacion"]["codigo"] == "SIN_TRABAJOS_VIGENTES"


@pytest.mark.parametrize(
    "usuario", [f.RECEPCION, f.COORDINADOR, f.ADMINISTRADOR]
)
def test_req025_roles_habilitados(cliente, usuario):
    _, rma = _rma_en_revision(cliente)
    assert f.ok(_reclasificar(cliente, rma, usuario=usuario))["origen"] == (
        "CLIENTE_EXTERNO"
    )


def test_req025_el_tecnico_no_reclasifica(cliente):
    _, rma = _rma_en_revision(cliente)
    f.conflicto(_reclasificar(cliente, rma, usuario=f.TECNICO))
    assert _orden(cliente, rma)["origen"] == "RMA_GARANTIA_REPARACION"


def test_req025_ventana_antes_de_la_revision(cliente):
    origen = it.entregada(cliente)
    rma = f.ok(
        cliente.post(
            f"/api/orders/{origen}/warranty-rma",
            json={
                "usuario_id": f.RECEPCION,
                "detalle_origen_ids": ["DET-001"],
            },
        )
    )["id"]
    # Antes de la revision tecnica.
    assert "revisión técnica" in f.conflicto(_reclasificar(cliente, rma))

    # Una Orden de Cliente Externo no se reclasifica.
    f.conflicto(_reclasificar(cliente, origen), "ORDEN_CERRADA")


def _cerrada(cliente) -> str:
    """Garantia RMA revisada, con la definicion cerrada y sin ejecutar."""
    _, rma = _rma_en_revision(cliente)
    f.ok(
        cliente.post(
            f"/api/orders/{rma}/definition/finalize",
            json={"usuario_id": f.TECNICO},
        )
    )
    return rma


def test_req025_d1_con_la_definicion_cerrada(cliente, contexto):
    """D1 (PO, 29/12/2026): tambien con la definicion cerrada, mientras no
    empiece la ejecucion. Recepcion agrega despues el trabajo cobrable con
    «Agregar un trabajo» (VAL-07), que se autoriza al definirse (DEC-AJ-98)
    y sigue a su factibilidad."""
    rma = _cerrada(cliente)
    antes = _orden(cliente, rma)
    assert antes["estado_workflow"] in ("HABILITADA", "EN_COLA")
    assert antes["accion_reclasificacion"]["codigo"] == "RECLASIFICAR_ORDEN"

    orden = f.ok(_reclasificar(cliente, rma, motivo="No cubre."))
    assert orden["origen"] == "CLIENTE_EXTERNO"
    assert {d["estado"] for d in orden["reparaciones_detail"]} == {"CANCELADO"}
    assert orden["situacion"]["codigo"] == "REQUIERE_AGREGAR_TRABAJOS"
    (tarea,) = orden["situacion"]["tareas"]
    assert [a["codigo"] for a in tarea["acciones"]] == [
        "AGREGAR_TRABAJO_RECEPCION"
    ]
    assert orden["documentos_emitidos"] == antes["documentos_emitidos"]
    assert orden["ejecuciones"] == []
    assert contexto.ordenes.obtener(rma).movimientos_insumo == []

    con_trabajo = f.ok(
        cliente.post(
            f"/api/orders/{rma}/details/reception",
            json={"usuario_id": f.RECEPCION, "tipo_reparacion_id": f.BATERIA},
        )
    )
    nuevo = con_trabajo["reparaciones_detail"][-1]
    assert nuevo["estado"] == "DEFINIDO"
    assert nuevo["estado_autorizacion"] == "AUTORIZADO"
    assert con_trabajo["situacion"]["codigo"] != "SIN_TRABAJOS_VIGENTES"
    assert con_trabajo["situacion"]["codigo"] != "REQUIERE_AGREGAR_TRABAJOS"


def _en_cola_del_taller(cliente, orden_id) -> bool:
    bandejas = f.ok(
        cliente.get("/api/work/workshop", params={"usuario_id": f.TECNICO})
    )["bandejas"]
    (cola,) = [b for b in bandejas if b["codigo"] == "COLA"]
    return orden_id in [item["orden"]["id"] for item in cola["ordenes"]]


@pytest.mark.parametrize(
    "encolada", [False, True], ids=["habilitada", "en_cola"]
)
def test_req025_d1_cerrada_no_queda_disponible_para_ejecutar(
    cliente, encolada
):
    """Correccion del PO (cierre del 30/12/2026): reclasificada con la
    definicion cerrada, la Orden queda pendiente de los trabajos cobrables y
    no esta disponible para ejecutar (ni priorizarla ni tomarla) hasta que
    se agreguen y superen su factibilidad, con los servicios de siempre."""
    rma = _cerrada(cliente)
    if encolada:
        f.ok(f.encolar(cliente, rma, 3))
        assert _en_cola_del_taller(cliente, rma)

    orden = f.ok(_reclasificar(cliente, rma))
    assert orden["situacion"]["codigo"] == "REQUIERE_AGREGAR_TRABAJOS"
    codigos = {a["codigo"] for a in orden["acciones_disponibles"]}
    assert not codigos & {"ENCOLAR", "TOMAR"}
    assert not _en_cola_del_taller(cliente, rma)
    if not encolada:
        # PROC-REP-170: sin trabajos vigentes no entra a la cola.
        rechazo = f.encolar(cliente, rma, 3)
        assert rechazo.status_code == 409
        assert "no tiene trabajos vigentes" in rechazo.text
        assert _orden(cliente, rma)["estado_workflow"] == "HABILITADA"
    # PROC-REP-172: nada que tomar.
    tomar = cliente.post(
        f"/api/orders/{rma}/take",
        json={"usuario_id": f.TECNICO, "estacion_id": f.ESTACION},
    )
    assert tomar.status_code == 409
    assert "PROC-REP-172" in tomar.text
    if encolada:
        assert "ningun Detalle trabajable" in tomar.text

    # Recepcion agrega el trabajo cobrable (VAL-07): factibilidad y la cola
    # de siempre; una Orden ya priorizada conserva su prioridad.
    con_trabajo = f.ok(
        cliente.post(
            f"/api/orders/{rma}/details/reception",
            json={"usuario_id": f.RECEPCION, "tipo_reparacion_id": f.BATERIA},
        )
    )
    codigos = {a["codigo"] for a in con_trabajo["acciones_disponibles"]}
    if encolada:
        assert con_trabajo["situacion"]["codigo"] == "EN_COLA"
        assert "TOMAR" in codigos
    else:
        assert con_trabajo["situacion"]["codigo"] == "PENDIENTE_PRIORIDAD"
        assert "ENCOLAR" in codigos
        f.ok(f.encolar(cliente, rma, 3))
    assert _en_cola_del_taller(cliente, rma)
    tomada = f.tomar(cliente, rma)
    assert tomada["current_process"] == "PROC-REP-180"


def test_req025_d1_rechazo_con_toma_o_ejecucion(cliente):
    rma = _cerrada(cliente)
    f.tomada(cliente, rma)
    assert "liberarla" in f.conflicto(_reclasificar(cliente, rma))
    # Con la ejecucion iniciada, nunca.
    f.iniciar(cliente, rma)
    assert "ejecución" in f.conflicto(_reclasificar(cliente, rma))
    assert _orden(cliente, rma)["origen"] == "RMA_GARANTIA_REPARACION"


def test_req025_d1_ejecucion_interrumpida_no_se_reclasifica(cliente):
    """Una Ejecucion interrumpida ya empezo: tampoco."""
    rma = _cerrada(cliente)
    f.tomada(cliente, rma)
    f.iniciar(cliente, rma)
    orden = _orden(cliente, rma)
    (ejecucion,) = orden["ejecuciones"]
    f.ok(
        cliente.post(
            f"/api/orders/{rma}/executions/{ejecucion['id']}/interrupt",
            json={"usuario_id": f.TECNICO, "motivo": "Falta una pieza."},
        )
    )
    f.conflicto(_reclasificar(cliente, rma))


def test_req025_d4_historial_conserva_el_indicador_anterior(cliente):
    _, rma = _rma_en_revision(cliente)
    orden = f.ok(_reclasificar(cliente, rma))
    (paso,) = _pasos(orden, "RECLASIFICAR_ORDEN")
    assert "Sí (Garantía RMA, por su origen) -> No" in paso["observacion"]
    assert orden["reclasificaciones"][0]["es_garantia"] is False


def test_req025_una_sola_vez(cliente):
    _, rma = _rma_en_revision(cliente)
    f.ok(_reclasificar(cliente, rma))
    f.conflicto(_reclasificar(cliente, rma))


def test_req025_atomica(cliente, monkeypatch):
    """Si algo falla despues de cancelar los trabajos, no queda nada."""
    _, rma = _rma_en_revision(cliente)
    antes = _orden(cliente, rma)

    def falla(*_a, **_k):
        raise RuntimeError("falla simulada")

    monkeypatch.setattr(
        servicio_reclasificacion, "registrar_accion_funcional", falla
    )
    with pytest.raises(RuntimeError):
        _reclasificar(cliente, rma)

    despues = _orden(cliente, rma)
    assert despues["origen"] == "RMA_GARANTIA_REPARACION"
    assert despues["reparaciones_detail"] == antes["reparaciones_detail"]
    assert despues["historial"] == antes["historial"]
    assert despues["reclasificaciones"] == []


def test_req025_sin_trabajos_tambien(cliente):
    _, rma = _rma_en_revision(cliente, con_trabajo=False)
    orden = f.ok(_reclasificar(cliente, rma))
    assert orden["reclasificaciones"][0]["detalles_cancelados"] == []


# --- REQ027: PIN en la impresion del comprobante de ingreso ------------------


def _guardar_pin(cliente, orden_id, pin=PIN):
    f.ok(
        cliente.put(
            f"/api/orders/{orden_id}/unlock-pin",
            json={"usuario_id": f.RECEPCION, "pin": pin},
        )
    )


def _ingreso(cliente) -> tuple[str, str]:
    orden_id = f.crear(cliente)
    f.agregar(cliente, orden_id)
    orden = f.generar_ingreso(cliente, orden_id)
    documento = [
        d
        for d in orden["documentos_emitidos"]
        if d["tipo"] in ("COMPROBANTE_INGRESO", "COMPROBANTE_RECEPCION")
    ][-1]
    return orden_id, documento["id"]


def _pdf(cliente, orden_id, documento_id, **params):
    return cliente.get(
        f"/api/orders/{orden_id}/documents/{documento_id}/pdf", params=params
    )


def test_req027_la_impresion_lleva_el_pin_vigente(cliente, directorio):
    orden_id, documento_id = _ingreso(cliente)
    _guardar_pin(cliente, orden_id)

    impresion = _pdf(
        cliente, orden_id, documento_id, usuario_id=f.RECEPCION, con_pin=True
    )

    assert impresion.status_code == 200
    assert "PIN de desbloqueo".encode("cp1252") in impresion.content
    assert PIN.encode("cp1252") in impresion.content
    assert impresion.headers["cache-control"] == "no-store"
    # La descarga (y WhatsApp, que usa la misma) no lo lleva.
    descarga = _pdf(cliente, orden_id, documento_id)
    assert PIN.encode("cp1252") not in descarga.content
    # Ni el documento emitido, ni la Orden, ni los archivos guardados.
    for ruta in (
        f"/api/orders/{orden_id}",
        f"/api/orders/{orden_id}/documents",
        f"/api/orders/{orden_id}/documents/{documento_id}",
        "/api/orders",
    ):
        assert PIN not in cliente.get(ruta).text, ruta
    for archivo in directorio.rglob("*.json"):
        assert PIN not in archivo.read_text(encoding="utf-8"), archivo


def test_req027_reimpresion_sin_pin_si_se_elimino(cliente):
    orden_id, documento_id = _ingreso(cliente)
    _guardar_pin(cliente, orden_id)
    con = _pdf(
        cliente, orden_id, documento_id, usuario_id=f.RECEPCION, con_pin=True
    )
    assert PIN.encode("cp1252") in con.content

    f.ok(
        cliente.delete(
            f"/api/orders/{orden_id}/unlock-pin",
            params={"usuario_id": f.RECEPCION},
        )
    )
    reimpresion = _pdf(
        cliente, orden_id, documento_id, usuario_id=f.RECEPCION, con_pin=True
    )

    assert reimpresion.status_code == 200
    assert PIN.encode("cp1252") not in reimpresion.content
    assert "PIN de desbloqueo".encode("cp1252") not in reimpresion.content
    # Sin PIN, la impresion es el mismo PDF que la descarga.
    assert reimpresion.content == _pdf(cliente, orden_id, documento_id).content


def test_req027_sin_permiso_no_lleva_el_pin(cliente, contexto, monkeypatch):
    orden_id, documento_id = _ingreso(cliente)
    _guardar_pin(cliente, orden_id)
    from app.services import permisos

    monkeypatch.setattr(
        type(contexto.catalogos.obtener_usuario(f.TECNICO)),
        "tiene_alguno",
        lambda self, roles: (
            not set(roles) & set(permisos.PIN_DESBLOQUEO_VER)
            or self.id != f.TECNICO
        ),
    )
    sin = _pdf(
        cliente, orden_id, documento_id, usuario_id=f.TECNICO, con_pin=True
    )

    assert sin.status_code == 200
    assert PIN.encode("cp1252") not in sin.content


def test_req027_pin_ilegible_imprime_sin_pin(cliente, monkeypatch):
    """Sin clave o con una clave rotada, el comprobante se imprime igual,
    sin el PIN, en vez de fallar."""
    orden_id, documento_id = _ingreso(cliente)
    _guardar_pin(cliente, orden_id)
    from app.application import pin_desbloqueo
    from app.services.pin_desbloqueo import PinNoDisponibleError

    def ilegible(*args, **kwargs):
        raise PinNoDisponibleError("El PIN guardado no se puede leer.")

    monkeypatch.setattr(pin_desbloqueo, "ver_pin", ilegible)
    respuesta = _pdf(
        cliente, orden_id, documento_id, usuario_id=f.RECEPCION, con_pin=True
    )

    assert respuesta.status_code == 200
    assert PIN.encode("cp1252") not in respuesta.content
    # La pantalla lo avisa.
    assert respuesta.headers["X-Aviso-Pin"] == "ILEGIBLE"
    # Sin PIN guardado no hay aviso.
    otra, otro_documento = _ingreso(cliente)
    sin_pin = _pdf(
        cliente, otra, otro_documento, usuario_id=f.RECEPCION, con_pin=True
    )
    assert "X-Aviso-Pin" not in sin_pin.headers


def test_req027_d5_solo_la_version_vigente(cliente):
    """D5 (PO, 29/12/2026): la reimpresion de una version anterior del
    comprobante no lleva el PIN actual; la vigente si."""
    orden_id, anterior = _ingreso(cliente)
    _guardar_pin(cliente, orden_id)
    # Un trabajo mas da una version nueva de la Orden de Recepcion.
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/reception",
            json={"usuario_id": f.RECEPCION, "tipo_reparacion_id": f.BATERIA},
        )
    )
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/documents/reception-receipt",
            json={"usuario_id": f.RECEPCION, "motivo": "Otro trabajo."},
        )
    )
    (vigente,) = [
        d
        for d in orden["documentos_emitidos"]
        if d["vigente"]
        and d["tipo"] in ("COMPROBANTE_INGRESO", "COMPROBANTE_RECEPCION")
    ]
    assert vigente["id"] != anterior

    vieja = _pdf(
        cliente, orden_id, anterior, usuario_id=f.RECEPCION, con_pin=True
    )
    nueva = _pdf(
        cliente, orden_id, vigente["id"], usuario_id=f.RECEPCION, con_pin=True
    )
    assert PIN.encode("cp1252") not in vieja.content
    assert PIN.encode("cp1252") in nueva.content


def test_req027_solo_el_comprobante_de_ingreso(cliente):
    orden_id, _ = _ingreso(cliente)
    _guardar_pin(cliente, orden_id)
    orden = _orden(cliente, orden_id)
    otros = [
        d
        for d in orden["documentos_emitidos"]
        if d["tipo"] == "COMPROBANTE_AUTORIZACION"
    ]
    for documento in otros:
        respuesta = _pdf(
            cliente,
            orden_id,
            documento["id"],
            usuario_id=f.RECEPCION,
            con_pin=True,
        )
        assert PIN.encode("cp1252") not in respuesta.content


def test_req025_contingencia_apaga_la_reclasificacion(cliente, tmp_path):
    """RMA_RECLASIFICACION=false (revision de contingencia del despliegue
    conjunto): no se ofrece ni se acepta; lo ya reclasificado se lee."""
    from app.core.config import Settings
    from app.main import create_app
    from app.services.reclasificacion import (
        configurar_reclasificacion,
        reclasificacion_habilitada,
    )

    _, reclasificada = _rma_en_revision(cliente)
    f.ok(
        cliente.post(
            f"/api/orders/{reclasificada}/reclassification",
            json={"usuario_id": f.COORDINADOR},
        )
    )
    _, otra = _rma_en_revision(cliente)
    try:
        create_app(Settings(data_dir=tmp_path, reclasificacion=False))
        assert reclasificacion_habilitada() is False
        assert _orden(cliente, otra)["accion_reclasificacion"] is None
        f.conflicto(
            cliente.post(
                f"/api/orders/{otra}/reclassification",
                json={"usuario_id": f.COORDINADOR},
            ),
            "RECLASIFICACION_DESACTIVADA",
        )
        leida = _orden(cliente, reclasificada)
        assert leida["origen"] == "CLIENTE_EXTERNO"
        assert len(leida["reclasificaciones"]) == 1
        assert _orden(cliente, otra)["origen"] == "RMA_GARANTIA_REPARACION"
    finally:
        configurar_reclasificacion(True)
    assert (
        _orden(cliente, otra)["accion_reclasificacion"]["codigo"]
        == "RECLASIFICAR_ORDEN"
    )
