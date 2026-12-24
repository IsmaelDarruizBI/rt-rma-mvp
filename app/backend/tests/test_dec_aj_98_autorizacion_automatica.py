"""DEC-AJ-98 (P-50, REQ007.6; decision del PO del 20/12/2026): la
autorizacion del cliente deja de ser una etapa que detiene los trabajos.

En Cliente Externo todo trabajo con precio queda autorizado al definirse,
sin importar quien lo agrega (Recepcion o el Taller) ni cuando (en el
ingreso, despues o durante la reparacion); un trabajo sin precio queda
pendiente de la definicion del precio y, al definirlo, se autoriza solo. Se
conservan la factibilidad, los recursos, la evaluacion tecnica, los cobros y
la entrega. Las Ordenes anteriores que todavia esperan la decision del
cliente conservan su circuito.

Recorridos por HTTP en modo JSON, con datos sinteticos.
"""

import pytest

from app.application.reporting.etapas import etapa_de
from tests.fixtures import api_salidas as f
from tests.test_precio_por_modelo import (
    CON_PRECIO,
    POR_MODELO,
    SIN_PRECIO,
    _escribir_tipos,
    _precio,
)

AUTORIZACION_AUTOMATICA = "ACC-REP-086"
DECISION = "REGISTRAR_DECISION_CLIENTE"


@pytest.fixture
def cliente(tmp_path):
    with f.cliente_http(tmp_path, "10") as test_client:
        yield test_client


@pytest.fixture
def directorio_precios(tmp_path):
    f.sembrar(tmp_path, "10")
    _escribir_tipos(tmp_path, {CON_PRECIO: "60000"})
    return tmp_path


@pytest.fixture
def cliente_precios(directorio_precios):
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    with TestClient(
        create_app(Settings(data_dir=directorio_precios))
    ) as http:
        yield http


def _orden(cliente, orden_id) -> dict:
    return f.ok(cliente.get(f"/api/orders/{orden_id}"))


def _acciones(orden) -> set[str]:
    return {a["codigo"] for a in orden["acciones_autorizacion"]}


def _sin_espera_del_cliente(orden) -> None:
    """Nada de la Orden espera la decision del cliente."""
    assert DECISION not in _acciones(orden)
    assert orden["current_process"] != "PROC-REP-129"
    assert orden["situacion"]["codigo"] != "ESPERANDO_AUTORIZACION"
    assert "AUTORIZACION_PENDIENTE" not in {
        a["codigo"] for a in orden["situacion"]["avisos"]
    }


def _autorizacion(detalle) -> dict:
    (vigente,) = [
        a
        for a in detalle["autorizaciones"]
        if a["version_definicion"] == detalle["version_definicion"]
    ]
    return vigente


def _alta(cliente, modelo, trabajos):
    return f.ok(
        cliente.post(
            "/api/orders",
            json={
                "usuario_id": f.RECEPCION,
                "cliente": {
                    "nombre_apellido": "Cliente Sintetico",
                    "telefono": "341-555-0000",
                },
                "equipo": {
                    "modelo_tecnico_id": modelo,
                    "falla_reportada": "No enciende.",
                    "imei": "356789012345678",
                },
                "recepcion": {
                    "estado_fisico": "Sin golpes.",
                    "funcionalidades_verificadas": True,
                },
                "ingreso_completo": True,
                "trabajos": trabajos,
            },
        )
    )


# --- Trabajos del Taller: ya no esperan a Recepcion ni al cliente -----------


def test_el_taller_define_tras_la_revision_y_la_orden_sigue_sola(cliente):
    """075 -> finalizar: el trabajo del Taller queda autorizado (AUTOMATICA,
    sin canal), la Orden entra a la cola y se repara sin otra decision."""
    orden_id = f.por_revision(cliente)
    orden = _orden(cliente, orden_id)

    detalle = f.detalle(orden, "DET-001")
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    registro = _autorizacion(detalle)
    assert registro["origen"] == "AUTOMATICA"
    assert registro["canal"] is None
    assert AUTORIZACION_AUTOMATICA in f.ids(orden)
    _sin_espera_del_cliente(orden)
    assert orden["prioridad"] == 4

    f.tomar(cliente, orden_id)
    f.ejecutar(cliente, orden_id)
    orden = f.ok(f.aprobar(cliente, orden_id, "DET-001"))
    assert orden["estado_workflow"] == "REPARACION_LISTA"


def test_el_adicional_durante_la_reparacion_se_autoriza_y_se_inicia(cliente):
    """PROC-REP-128: el adicional con precio no pide una autorizacion nueva
    al cliente; terminado el trabajo en curso, se inicia."""
    orden_id = f.definida(cliente)
    f.tomada(cliente, orden_id)
    ejecucion_id = f.iniciar(cliente, orden_id)
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/additional",
            json={"usuario_id": f.TECNICO, "tipo_reparacion_id": f.PANTALLA},
        )
    )
    adicional = f.detalle(orden, "DET-002")
    assert adicional["estado_autorizacion"] == "AUTORIZADO"
    assert _autorizacion(adicional)["origen"] == "AUTOMATICA"
    _sin_espera_del_cliente(orden)
    # La Ejecucion en curso sigue.
    assert [e["estado"] for e in orden["ejecuciones"]] == ["EN_PROGRESO"]
    assert "RECEPCION" not in orden["situacion"]["roles"]

    f.ok(f.cerrar_ejecucion(cliente, orden_id, ejecucion_id))
    nueva = f.iniciar(cliente, orden_id, "DET-002")
    orden = _orden(cliente, orden_id)
    (activa,) = [
        e for e in orden["ejecuciones"] if e["estado"] == "EN_PROGRESO"
    ]
    assert activa["id"] == nueva


@pytest.mark.v14_evaluacion
def test_la_redefinicion_en_la_evaluacion_se_autoriza_y_sigue(cliente):
    """VAR-REP-019: la definicion nueva (otra version, BR-REP-029) queda
    autorizada al definirse; la decision anterior sigue en la historia."""
    orden_id = f.definida(cliente)
    f.tomada(cliente, orden_id)
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/DET-001/evaluation",
            json={
                "usuario_id": f.TECNICO,
                "resultado": "REQUIERE_REDEFINICION",
                "observaciones": "No es la bateria: es la pantalla.",
                "tipo_reparacion_id": f.PANTALLA,
            },
        )
    )
    detalle = f.detalle(orden, "DET-001")
    assert detalle["version_definicion"] == 2
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    assert [
        (a["version_definicion"], a["origen"])
        for a in detalle["autorizaciones"]
    ] == [(1, "TRABAJO_DE_RECEPCION"), (2, "AUTOMATICA")]
    _sin_espera_del_cliente(orden)
    # La toma sigue activa (ABIERTA_TRABAJABLE): el tecnico continua con el
    # mismo Detalle redefinido, sin esperar a nadie.
    assert [t["estado"] for t in orden["tomas"]] == ["ACTIVA"]
    f.ejecutar(cliente, orden_id, "DET-001", tipo=f.PANTALLA)


# --- Sin precio: espera el precio, no al cliente ----------------------------


def test_el_adicional_sin_precio_espera_el_precio_y_al_definirlo_sigue(
    cliente_precios,
):
    cliente = cliente_precios
    orden = _alta(cliente, SIN_PRECIO, [{"tipo_reparacion_id": f.BATERIA}])
    orden_id = orden["id"]
    f.tomada(cliente, orden_id)
    ejecucion_id = f.iniciar(cliente, orden_id)
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/additional",
            json={"usuario_id": f.TECNICO, "tipo_reparacion_id": POR_MODELO},
        )
    )
    adicional = f.detalle(orden, "DET-002")
    assert adicional["precio_pendiente"] is True
    assert adicional["autorizaciones"] == []
    _sin_espera_del_cliente(orden)
    # Sin precio no se inicia (DEC-AJ-12): se define primero.
    f.ok(f.cerrar_ejecucion(cliente, orden_id, ejecucion_id))
    sin_precio = cliente.post(
        f"/api/orders/{orden_id}/details/DET-002/start",
        json={"usuario_id": f.TECNICO},
    )
    assert sin_precio.status_code == 409

    orden = f.ok(
        _precio(
            cliente,
            orden_id,
            detalle="DET-002",
            usuario=f.COORDINADOR,
            precio="70000",
            motivo="Cotizado",
        )
    )
    adicional = f.detalle(orden, "DET-002")
    assert adicional["estado_autorizacion"] == "AUTORIZADO"
    # Lo agrego el Taller: autorizacion automatica, no la de Recepcion.
    assert _autorizacion(adicional)["origen"] == "AUTOMATICA"
    assert adicional["condicion"] == "SIN_BLOQUEO"
    _sin_espera_del_cliente(orden)
    # Vuelve sola a la cola (080 -> 090 -> 211 -> 170), lista para tomarse.
    assert orden["estado_workflow"] == "EN_COLA"
    assert orden["situacion"]["codigo"] == "EN_COLA"


def test_sin_ningun_precio_la_orden_espera_el_precio(cliente_precios):
    cliente = cliente_precios
    orden = _alta(cliente, SIN_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    assert orden["situacion"]["codigo"] == "PRECIO_PENDIENTE"
    assert DECISION not in _acciones(orden)
    # La Orden de Recepcion se emitio igual (P-50).
    emitidos = orden["documentos_emitidos"]
    assert any(d["tipo"] == "COMPROBANTE_INGRESO" for d in emitidos)
    # El dashboard la cuenta en «Precio pendiente de definición».
    assert etapa_de("PRECIO_PENDIENTE").clave == "PRECIO"
    etapas = f.ok(
        cliente.get(
            "/api/reports/dashboard/stages",
            headers={"X-Usuario-Id": f.COORDINADOR},
        )
    )
    cantidades = {e["clave"]: e["cantidad"] for e in etapas["etapas"]}
    assert cantidades["PRECIO"] == 1
    # Cierre conjunto con REQ023: la etapa de la autorizacion solo se muestra
    # mientras queden Ordenes anteriores que la esperan.
    assert "AUTORIZACION" not in cantidades


def test_modificar_el_precio_no_vuelve_a_pedir_al_cliente(cliente):
    """REQ011 con la carga cerrada y sin la aceptacion registrada: la version
    nueva queda autorizada al definirse y la Orden no vuelve a 129."""
    orden_id = f.definida(cliente)
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/DET-001/price-change",
            json={
                "usuario_id": f.COORDINADOR,
                "precio": "85000",
                "motivo": "Subio la pieza",
            },
        )
    )
    detalle = f.detalle(orden, "DET-001")
    assert detalle["precio"] == "85000"
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    assert _autorizacion(detalle)["version_definicion"] == 2
    _sin_espera_del_cliente(orden)
    assert orden["prioridad"] == 4


# --- Ordenes anteriores: conservan el circuito de la decision ---------------


def test_una_orden_anterior_que_espera_al_cliente_conserva_su_circuito(
    cliente, monkeypatch
):
    """Una Orden creada con la regla anterior (trabajo del Taller pendiente
    de la decision) no se modifica al cambiar la regla: Recepcion sigue
    viendo «Autorizar o rechazar» y su decision se registra como siempre."""
    from dataclasses import replace

    from app.domain import politicas
    from app.domain.models import OrigenOrden

    vigente = politicas._POLITICAS[OrigenOrden.CLIENTE_EXTERNO]
    monkeypatch.setitem(
        politicas._POLITICAS,
        OrigenOrden.CLIENTE_EXTERNO,
        replace(vigente, autoriza_trabajos_al_definirse=False),
    )
    orden_id = f.por_revision(cliente)
    # Se despliega DEC-AJ-98.
    monkeypatch.setitem(
        politicas._POLITICAS, OrigenOrden.CLIENTE_EXTERNO, vigente
    )

    orden = _orden(cliente, orden_id)
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "PENDIENTE"
    assert orden["current_process"] == "PROC-REP-129"
    assert orden["situacion"]["codigo"] == "ESPERANDO_AUTORIZACION"
    assert DECISION in _acciones(orden)
    pendientes = f.ok(cliente.get("/api/orders/authorizations/pending"))
    assert [p["orden_id"] for p in pendientes] == [orden_id]

    orden = f.ok(f.decidir(cliente, orden_id, {"DET-001": "AUTORIZADO"}))
    registro = _autorizacion(f.detalle(orden, "DET-001"))
    assert registro["origen"] == "DECISION_REGISTRADA"
    assert registro["canal"] is not None
    _sin_espera_del_cliente(orden)


def test_las_ordenes_nuevas_no_aparecen_en_la_bandeja_de_autorizaciones(
    cliente,
):
    f.por_revision(cliente)
    f.definida(cliente)
    assert f.ok(cliente.get("/api/orders/authorizations/pending")) == []


def test_la_autorizacion_automatica_sobrevive_la_relectura(tmp_path):
    """Modo JSON: el origen AUTOMATICA se guarda y se relee igual."""
    from app.domain.models import OrigenAutorizacion

    with f.cliente_http(tmp_path, "10") as cliente:
        orden_id = f.por_revision(cliente)
    (detalle,) = f.repo_ordenes(tmp_path).obtener(orden_id).reparaciones_detail
    (registro,) = detalle.autorizaciones
    assert registro.origen is OrigenAutorizacion.AUTOMATICA
    assert registro.canal is None


# --- Comprobante: la autorizacion automatica figura como tal ----------------


@pytest.mark.v14_evaluacion
def test_lo_autorizado_marca_la_autorizacion_automatica(tmp_path):
    """El trabajo del Taller autorizado al definirse queda marcado
    ``autorizacion_automatica`` (sin canal) en lo autorizado del documento;
    el de Recepcion, no. Se arma el contenido sin emitir nada."""
    from app.domain.models import DatosEmpresa
    from app.services import ContextoDocumentos
    from app.services.documentos import contenido_comprobante_autorizacion

    with f.cliente_http(tmp_path, "10") as cliente:
        del_taller = f.por_revision(cliente)
        de_recepcion = f.definida(cliente)
    contexto = ContextoDocumentos(empresa=DatosEmpresa(nombre="Sintetica"))
    repo = f.repo_ordenes(tmp_path)

    (trabajo,) = contenido_comprobante_autorizacion(
        repo.obtener(del_taller), contexto
    ).trabajos
    assert trabajo.autorizacion_automatica is True
    assert trabajo.canal is None
    (trabajo,) = contenido_comprobante_autorizacion(
        repo.obtener(de_recepcion), contexto
    ).trabajos
    assert trabajo.autorizacion_automatica is False


def test_el_pdf_nombra_la_autorizacion_automatica():
    """«Automática, con precio»; los documentos anteriores (sin la marca)
    siguen diciendo «Agregado por Recepción»."""
    from types import SimpleNamespace

    from app.application.documentos_pdf import _como_se_autorizo

    automatica = SimpleNamespace(canal=None, autorizacion_automatica=True)
    anterior = SimpleNamespace(canal=None)
    assert _como_se_autorizo(automatica) == "Automática, con precio"
    assert _como_se_autorizo(anterior) == "Agregado por Recepción"


# --- Revision independiente: Orden anterior con la regla nueva y desistimiento


def _orden_anterior_esperando(cliente, monkeypatch) -> str:
    """Orden creada con la regla anterior (trabajo del Taller con precio
    esperando la decision) y despues se despliega DEC-AJ-98."""
    from dataclasses import replace

    from app.domain import politicas
    from app.domain.models import OrigenOrden

    vigente = politicas._POLITICAS[OrigenOrden.CLIENTE_EXTERNO]
    monkeypatch.setitem(
        politicas._POLITICAS,
        OrigenOrden.CLIENTE_EXTERNO,
        replace(vigente, autoriza_trabajos_al_definirse=False),
    )
    orden_id = f.por_revision(cliente)
    monkeypatch.setitem(
        politicas._POLITICAS, OrigenOrden.CLIENTE_EXTERNO, vigente
    )
    return orden_id


def test_orden_anterior_un_precio_nuevo_sigue_la_regla_nueva(
    cliente, monkeypatch
):
    """Decision confirmada por el PO (21/12/2026): una Orden
    anterior conserva la espera mientras su trabajo no cambie; una
    definicion nueva (aqui, REQ011) sigue DEC-AJ-98 y queda AUTOMATICA. La
    version anterior sigue sin decision en la historia."""
    orden_id = _orden_anterior_esperando(cliente, monkeypatch)
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/DET-001/price-change",
            json={
                "usuario_id": f.COORDINADOR,
                "precio": "85000",
                "motivo": "Subio la pieza",
            },
        )
    )
    detalle = f.detalle(orden, "DET-001")
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    assert [
        (a["version_definicion"], a["origen"])
        for a in detalle["autorizaciones"]
    ] == [(2, "AUTOMATICA")]
    _sin_espera_del_cliente(orden)


def test_orden_anterior_al_determinar_el_precio_sigue_la_regla_nueva(
    cliente_precios, monkeypatch
):
    """Decision del PO (21/12/2026): en una Orden anterior, determinar el
    precio de un trabajo que ingreso sin precio (que con DEC-AJ-97 quedaba
    esperando al cliente) lo autoriza con DEC-AJ-98."""
    from dataclasses import replace

    from app.domain import politicas
    from app.domain.models import OrigenOrden

    vigente = politicas._POLITICAS[OrigenOrden.CLIENTE_EXTERNO]
    monkeypatch.setitem(
        politicas._POLITICAS,
        OrigenOrden.CLIENTE_EXTERNO,
        replace(vigente, autoriza_trabajos_al_definirse=False),
    )
    cliente = cliente_precios
    orden = _alta(cliente, SIN_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    assert f.detalle(orden, "DET-001")["precio_pendiente"] is True
    monkeypatch.setitem(
        politicas._POLITICAS, OrigenOrden.CLIENTE_EXTERNO, vigente
    )
    orden = f.ok(
        _precio(
            cliente,
            orden["id"],
            usuario=f.COORDINADOR,
            precio="70000",
            motivo="Cotizado",
        )
    )
    detalle = f.detalle(orden, "DET-001")
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    assert _autorizacion(detalle)["origen"] in (
        "AUTOMATICA",
        "TRABAJO_DE_RECEPCION",
    )
    _sin_espera_del_cliente(orden)


def test_un_trabajo_con_desistimiento_pendiente_no_se_autoriza_solo(
    tmp_path, monkeypatch
):
    """DC07C: el cliente pidio desistir y el trabajo todavia no se cancelo
    (se cancela al interrumpir la Ejecucion): una definicion nueva no lo
    autoriza."""
    from datetime import UTC, datetime

    from app.domain.models import CanalComunicacion
    from app.domain.models.reparacion import SolicitudDesistimiento
    from app.services.autorizacion_cliente import se_autoriza_al_definirse

    with f.cliente_http(tmp_path, "10") as cliente:
        orden_id = _orden_anterior_esperando(cliente, monkeypatch)
    orden = f.repo_ordenes(tmp_path).obtener(orden_id)
    (detalle,) = orden.reparaciones_detail
    assert se_autoriza_al_definirse(orden, detalle)

    detalle.solicitud_desistimiento = SolicitudDesistimiento(
        usuario_id=f.RECEPCION,
        fecha=datetime(2026, 12, 20, 12, tzinfo=UTC),
        motivo="Ya no lo quiere",
        canal=CanalComunicacion.WHATSAPP,
    )
    assert not se_autoriza_al_definirse(orden, detalle)
