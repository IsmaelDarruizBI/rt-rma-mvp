"""VAL-20 y VAL-21 (DEC-AJ-29 y 30): la Orden de Cliente Externo se crea
sin trabajos y queda «Requiere agregar trabajos», a cargo de Recepcion.
Modo JSON, por HTTP.

- El alta recibe el equipo (confirmacion fisica y comprobante de
  recepcion) sin enviarlo a revision tecnica: no hay PROC-REP-045/055.
- Camino A: Recepcion agrega los trabajos (autorizados, VAL-15) y finaliza
  la definicion: comprobante de ingreso y cola (VAL-18).
- Camino B: «Solicitar revision tecnica», con motivo, es lo unico que la
  deriva al Taller; sus trabajos esperan la autorizacion de Recepcion.
- Sin trabajos no se finaliza por el camino normal.
"""

import pytest

from tests.fixtures import api_salidas as f
from tests.test_ingreso_sin_trabajos import _crear

pytestmark = pytest.mark.v14_evaluacion


@pytest.fixture
def cliente(tmp_path):
    with f.cliente_http(tmp_path, "10") as test_client:
        yield test_client


def _recibir(cliente, orden_id, usuario=f.RECEPCION):
    return cliente.post(
        f"/api/orders/{orden_id}/reception/intake",
        json={"usuario_id": usuario},
    )


def _alta(cliente) -> dict:
    """Lo que hace «Nueva orden»: crear y recibir el equipo."""
    orden_id = f.ok(_crear(cliente))["id"]
    return f.ok(_recibir(cliente, orden_id))


def _documentos(cliente, orden_id) -> list[str]:
    emitidos = f.ok(cliente.get(f"/api/orders/{orden_id}/documents"))[
        "emitidos"
    ]
    return [d["tipo"] for d in emitidos]


def _bandejas(cliente, usuario) -> dict[str, list[str]]:
    bandejas = f.ok(
        cliente.get("/api/work/inbox", params={"usuario_id": usuario})
    )
    return {
        b["codigo"]: [item["orden"]["id"] for item in b["ordenes"]]
        for b in bandejas["bandejas"]
    }


def test_el_alta_queda_requiere_agregar_trabajos_a_cargo_de_recepcion(cliente):
    orden = _alta(cliente)
    orden_id = orden["id"]

    assert orden["reparaciones_detail"] == []
    assert orden["estado_workflow"] == "REQUERIMIENTO"
    situacion = orden["situacion"]
    assert situacion["codigo"] == "REQUIERE_AGREGAR_TRABAJOS"
    assert situacion["titulo"] == "Requiere agregar trabajos"
    assert situacion["responsable"] == "Recepción"
    # Sin derivar al Taller: ni 045 ni 055.
    assert "PROC-REP-045" not in f.ids(orden)
    assert "PROC-REP-055" not in f.ids(orden)
    # La recepcion fisica y su comprobante quedan registrados.
    assert orden["recepcion"]["confirmacion"] is not None
    assert "PROC-REP-060" in f.ids(orden)
    assert _documentos(cliente, orden_id) == ["COMPROBANTE_RECEPCION"]
    # En la bandeja de Recepcion; no en las del Taller.
    assert orden_id in _bandejas(cliente, f.RECEPCION)["DEFINICION"]
    tecnico = _bandejas(cliente, f.TECNICO)
    assert all(orden_id not in ids for ids in tecnico.values())
    # «+ Trabajo» y, aparte, «Solicitar revision tecnica».
    codigos = f.codigos(orden)
    assert "AGREGAR_DETALLE" in codigos
    (solicitar,) = [
        a
        for a in orden["acciones_disponibles"]
        if a["codigo"] == "ENVIAR_A_REVISION"
    ]
    assert solicitar["etiqueta"] == "Solicitar revision tecnica"


def test_recibir_dos_veces_no_duplica_y_sin_datos_no_registra(
    cliente, tmp_path
):
    orden = _alta(cliente)
    antes = f.archivo(tmp_path, orden["id"])
    f.ok(_recibir(cliente, orden["id"]))
    assert f.archivo(tmp_path, orden["id"]) == antes

    # VAL-30 (DEC-AJ-39): sin la verificacion de funcionalidades se recibe
    # (es el check-in, desde la Orden); sin el estado fisico, no.
    sin_verificacion = f.ok(_crear(cliente, verificadas=None))["id"]
    f.ok(_recibir(cliente, sin_verificacion))
    sin_datos = f.crear(cliente)  # sin datos del ingreso (cliente de la API)
    guardada = f.archivo(tmp_path, sin_datos)
    assert "estado fisico" in f.conflicto(_recibir(cliente, sin_datos))
    assert f.archivo(tmp_path, sin_datos) == guardada


def test_camino_a_recepcion_agrega_y_finaliza(cliente):
    orden_id = _alta(cliente)["id"]
    f.agregar(cliente, orden_id, f.BATERIA)
    orden = f.agregar(cliente, orden_id, f.PANTALLA)
    assert all(
        d["estado_autorizacion"] == "AUTORIZADO"
        for d in orden["reparaciones_detail"]
    )

    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/documents/intake-receipt",
            json={"usuario_id": f.RECEPCION},
        )
    )

    assert orden["estado_workflow"] == "EN_COLA"
    assert "PROC-REP-055" not in f.ids(orden)
    assert "PROC-REP-046" not in f.ids(orden)
    # Los dos comprobantes, cada uno con su historia.
    assert _documentos(cliente, orden_id) == [
        "COMPROBANTE_RECEPCION",
        "COMPROBANTE_INGRESO",
    ]


@pytest.mark.usefixtures("autorizacion_anterior_a_dec_aj_98")
def test_camino_b_solo_la_solicitud_deriva_al_taller(cliente):
    orden_id = _alta(cliente)["id"]

    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/send-to-review",
            json={"usuario_id": f.RECEPCION, "motivo": "No enciende."},
        )
    )

    assert orden["estado_workflow"] == "EN_REVISION"
    paso = next(
        p for p in orden["historial"] if p["referencia_id"] == "PROC-REP-055"
    )
    assert paso["observacion"] == "Revision tecnica solicitada: No enciende."
    assert paso["usuario_id"] == f.RECEPCION
    # El comprobante de recepcion del alta no se repite.
    assert _documentos(cliente, orden_id) == ["COMPROBANTE_RECEPCION"]
    assert f.ids(orden).count("PROC-REP-060") == 1
    assert orden_id in _bandejas(cliente, f.TECNICO)["REVISIONES"]

    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/technical-review",
            json={"usuario_id": f.TECNICO, "resultado": "Bateria agotada."},
        )
    )
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/review/details",
            json={"usuario_id": f.TECNICO, "tipo_reparacion_id": f.BATERIA},
        )
    )
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/definition/finalize",
            json={"usuario_id": f.TECNICO},
        )
    )
    # Trabajo del Taller: espera la autorizacion de Recepcion (VAL-15).
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "PENDIENTE"
    assert orden["current_process"] == "PROC-REP-129"
    orden = f.ok(f.decidir(cliente, orden_id, {"DET-001": "AUTORIZADO"}))
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"


def test_sin_trabajos_no_se_finaliza(cliente):
    orden_id = _alta(cliente)["id"]
    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    codigos = f.codigos(orden)
    assert "GENERAR_COMPROBANTE_INGRESO" not in codigos
    assert "FINALIZAR_DEFINICION" not in codigos

    for ruta in ("documents/intake-receipt", "definition/finalize"):
        f.conflicto(
            cliente.post(
                f"/api/orders/{orden_id}/{ruta}",
                json={"usuario_id": f.RECEPCION},
            )
        )
    assert f.ok(cliente.get(f"/api/orders/{orden_id}"))["estado_workflow"] == (
        "REQUERIMIENTO"
    )


def test_el_alta_rechaza_el_trabajo_inicial(cliente):
    respuesta = cliente.post(
        "/api/orders",
        json={
            "usuario_id": f.RECEPCION,
            "cliente": {"nombre_apellido": "Ana", "telefono": "341-1"},
            "equipo": {
                "marca": "Apple",
                "modelo": "iPhone 13",
                "falla_reportada": "No carga.",
            },
            "trabajo_inicial": f.BATERIA,
        },
    )
    assert "sin trabajos" in f.conflicto(respuesta)


def test_val34_el_alta_sin_checkin_crea_recibe_y_genera_el_ingreso(cliente):
    """VAL-34: lo que manda «Nueva orden» desde VAL-30 (sin el campo de la
    verificacion): la Orden se crea y se recibe con el check-in pendiente,
    el comprobante de ingreso no lo exige y el check-in se registra despues
    desde la Orden, con su efecto sobre la garantia."""
    respuesta = cliente.post(
        "/api/orders",
        json={
            "usuario_id": f.RECEPCION,
            "cliente": {"nombre_apellido": "Ana Gomez", "telefono": "341-555"},
            "equipo": {
                "marca": "Apple",
                "modelo": "iPhone 13",
                "falla_reportada": "No carga.",
            },
            "recepcion": {
                "observaciones": "No carga. Rayon en la tapa.",
                "observaciones_unificadas": True,
                "trabajo_solicitado": None,
                "imei_no_disponible": False,
            },
        },
    )
    assert respuesta.status_code == 201, respuesta.text
    orden_id = respuesta.json()["id"]
    orden = f.ok(_recibir(cliente, orden_id))
    datos = orden["recepcion"]["datos"]
    assert datos["checkin"] is None
    assert datos["funcionalidades_verificadas"] is None
    assert orden["custodia"]["estado"] == "EN_CUSTODIA"
    assert "REGISTRAR_CHECKIN" in [
        a["codigo"] for a in orden["acciones_custodia"]
    ]

    f.agregar(cliente, orden_id, f.BATERIA)
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/documents/intake-receipt",
            json={"usuario_id": f.RECEPCION},
        )
    )
    assert orden["estado_workflow"] == "EN_COLA"
    assert orden["recepcion"]["datos"]["checkin"] is None
    assert _documentos(cliente, orden_id)[-1] == "COMPROBANTE_INGRESO"

    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/checkin",
            json={
                "usuario_id": f.RECEPCION,
                # DEC-AJ-94: la Orden nueva exige el resultado explicito.
                "resultado": "OK",
                "observaciones": "Enciende y carga.",
            },
        )
    )
    (detalle,) = orden["reparaciones_detail"]
    assert orden["recepcion"]["datos"]["checkin"] is True
    assert detalle["garantia_dias"] == detalle["garantia_dias_sugerida"] == 90
