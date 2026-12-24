"""P-50 (REQ007.6): el precio no es condicion del ingreso.

Nueva Orden (``POST /api/orders`` con ``ingreso_completo``) crea la Orden
con reparaciones sin precio configurado y sin precio manual. La Orden de
Recepcion se emite igual: las reparaciones sin precio figuran con «Precio
pendiente de definicion» (nunca $0) y el total suma solo los definidos.
Lo que exige el precio es la autorizacion del trabajo (DEC-AJ-12, sin
cambios). DEC-AJ-98 (20/12/2026, reemplaza DEC-AJ-97): al definirse el
precio el trabajo queda autorizado solo y sigue a factibilidad y cola, sin
pedir otra autorizacion al cliente. La matriz de precios no cambia.

Modo JSON, con el catalogo de ``test_precio_por_modelo``: ``TR-010`` con
precio por modelo, con precio solo para ``MOD-0001``.
"""

import json
from decimal import Decimal

import pytest

from app.domain.models import ContenidoComprobanteIngreso
from tests.fixtures import api_salidas as f
from tests.fixtures.ingreso_inicial import del_tipo
from tests.test_precio_por_modelo import (
    CON_PRECIO,
    POR_MODELO,
    SIN_PRECIO,
    _escribir_tipos,
    _precio,
)

pytestmark = pytest.mark.v14_evaluacion


@pytest.fixture
def directorio(tmp_path):
    f.sembrar(tmp_path, "10")
    _escribir_tipos(tmp_path, {CON_PRECIO: "60000"})
    return tmp_path


@pytest.fixture
def cliente(directorio):
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    with TestClient(create_app(Settings(data_dir=directorio))) as http:
        yield http


TEXTO_PENDIENTE = "Precio pendiente de defini".encode()


def _alta(cliente, modelo, trabajos, usuario=f.RECEPCION, **extra):
    return cliente.post(
        "/api/orders",
        json={
            "usuario_id": usuario,
            "cliente": {"nombre_apellido": "Ana Gomez", "telefono": "341-555"},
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
            **extra,
        },
    )


def _orden_de_recepcion(cliente, orden_id) -> dict:
    (ingreso,) = del_tipo(cliente, orden_id, "COMPROBANTE_INGRESO")
    return ingreso


def _pdf(cliente, orden_id, documento_id) -> bytes:
    respuesta = cliente.get(
        f"/api/orders/{orden_id}/documents/{documento_id}/pdf"
    )
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.content


def _tipos(directorio) -> list:
    ruta = directorio / "catalogs" / "tipos_reparacion.json"
    return json.loads(ruta.read_text("utf-8"))


# --- Creacion de la Orden ----------------------------------------------------


def test_sin_ningun_precio_definido_se_crea_y_emite_la_orden_de_recepcion(
    cliente, directorio
):
    matriz = _tipos(directorio)
    orden = f.ok(
        _alta(cliente, SIN_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )

    detalle = f.detalle(orden, "DET-001")
    assert detalle["origen_precio"] == "PENDIENTE"
    assert detalle["precio_pendiente"] is True
    assert detalle["origen_diagnostico"] == "RECEPCION"
    # La autorizacion exige el precio (DEC-AJ-12): sigue esperando.
    assert detalle["estado_autorizacion"] == "PENDIENTE"
    assert orden["recepcion"]["confirmacion"] is not None
    assert orden["current_process"] == "PROC-REP-129"
    # Sin nada autorizado no se habilita ni entra a la cola.
    assert orden["prioridad"] == 0
    # Un precio pendiente no es gratis: la Orden no figura pagada.
    assert orden["resumen"]["estado_pago"] != "PAGADO"
    assert orden["situacion"]["titulo"] == "Precio pendiente de definición"
    acciones = [
        a["codigo"]
        for tarea in orden["situacion"]["tareas"]
        for a in tarea["acciones"]
    ]
    assert acciones == ["DEFINIR_PRECIO"]

    ingreso = _orden_de_recepcion(cliente, orden["id"])
    contenido = ingreso["contenido"]
    assert contenido["formato"] == "orden-recepcion-1"
    assert contenido["trabajos"] == []
    (pendiente,) = contenido["trabajos_precio_pendiente"]
    assert (pendiente["detalle_id"], pendiente["nombre"]) == (
        "DET-001",
        "Cambio de modulo",
    )
    # Leyenda aprobada por el PO el 21/12/2026.
    assert "precios pendientes de definición" in contenido["leyenda"]
    assert "El importe total podrá variar" in contenido["leyenda"]
    pdf = _pdf(cliente, orden["id"], ingreso["id"])
    assert TEXTO_PENDIENTE in pdf
    assert b"Total estimado" in pdf
    assert b"Total estimado parcial" not in pdf
    # La matriz general de precios no cambia.
    assert _tipos(directorio) == matriz


def test_precios_mixtos_total_estimado_parcial(cliente):
    orden = f.ok(
        _alta(
            cliente,
            SIN_PRECIO,
            [
                {"tipo_reparacion_id": f.BATERIA},
                {"tipo_reparacion_id": POR_MODELO},
            ],
        )
    )
    bateria, modulo = orden["reparaciones_detail"]
    assert bateria["estado_autorizacion"] == "AUTORIZADO"
    assert modulo["estado_autorizacion"] == "PENDIENTE"
    # Lo autorizado sigue su camino: se habilita y entra a la cola.
    assert orden["prioridad"] == 4
    assert Decimal(orden["resumen"]["total"]) == Decimal(bateria["precio"])
    assert orden["resumen"]["estado_pago"] == "PENDIENTE"

    ingreso = _orden_de_recepcion(cliente, orden["id"])
    contenido = ingreso["contenido"]
    assert [t["detalle_id"] for t in contenido["trabajos"]] == ["DET-001"]
    assert [
        t["detalle_id"] for t in contenido["trabajos_precio_pendiente"]
    ] == ["DET-002"]
    assert Decimal(contenido["total"]) == Decimal(bateria["precio"])
    assert Decimal(contenido["saldo"]) == Decimal(bateria["precio"])
    pdf = _pdf(cliente, orden["id"], ingreso["id"])
    assert b"Total estimado parcial" in pdf
    assert b"Saldo parcial" in pdf
    assert TEXTO_PENDIENTE in pdf
    historial = orden["historial"][-1]["observacion"] or ""
    paso = next(
        p for p in orden["historial"] if p["accion"] == "EMITIR_DOCUMENTO"
    )
    assert "total parcial" in paso["observacion"], historial


def test_pagar_el_total_parcial_no_salda_la_orden(cliente):
    orden = f.ok(
        _alta(
            cliente,
            SIN_PRECIO,
            [
                {"tipo_reparacion_id": f.BATERIA},
                {"tipo_reparacion_id": POR_MODELO},
            ],
        )
    )
    f.ok(
        cliente.post(
            f"/api/orders/{orden['id']}/payments",
            json={
                "usuario_id": f.RECEPCION,
                "monto": orden["resumen"]["total"],
                "metodo": "EFECTIVO",
            },
        )
    )
    resumen = f.ok(cliente.get(f"/api/orders/{orden['id']}"))["resumen"]
    # El saldo parcial queda en cero, pero falta definir un precio: la
    # Orden no figura pagada ni con la cuenta saldada.
    assert Decimal(resumen["saldo"]) == 0
    assert resumen["estado_pago"] == "PARCIAL"
    assert resumen["situacion_financiera"] == "SALDO_PARCIAL_CERO"


def test_cuatro_situaciones_financieras_distintas(cliente):
    """Sin movimientos, saldo pendiente con pagos, saldo parcial en cero con
    precios pendientes y cuenta saldada: cuatro lecturas distintas."""

    def resumen(orden_id):
        return f.ok(cliente.get(f"/api/orders/{orden_id}"))["resumen"]

    def pagar(orden_id, monto):
        f.ok(
            cliente.post(
                f"/api/orders/{orden_id}/payments",
                json={
                    "usuario_id": f.RECEPCION,
                    "monto": monto,
                    "metodo": "EFECTIVO",
                },
            )
        )

    ninguno = f.ok(
        _alta(cliente, SIN_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )["id"]
    assert resumen(ninguno)["situacion_financiera"] == "SIN_MOVIMIENTOS"
    assert resumen(ninguno)["estado_pago"] == "PENDIENTE"

    mixto = f.ok(
        _alta(
            cliente,
            SIN_PRECIO,
            [
                {"tipo_reparacion_id": f.BATERIA},
                {"tipo_reparacion_id": POR_MODELO},
            ],
        )
    )
    pagar(mixto["id"], "1000")
    assert resumen(mixto["id"])["situacion_financiera"] == "SALDO_PENDIENTE"
    assert resumen(mixto["id"])["estado_pago"] == "PARCIAL"
    pagar(mixto["id"], resumen(mixto["id"])["saldo"])
    assert resumen(mixto["id"])["situacion_financiera"] == "SALDO_PARCIAL_CERO"

    definido = f.ok(
        _alta(cliente, CON_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    pagar(definido["id"], definido["resumen"]["total"])
    assert resumen(definido["id"])["situacion_financiera"] == "SALDADA"
    assert resumen(definido["id"])["estado_pago"] == "PAGADO"


def test_todos_los_precios_definidos_como_siempre(cliente):
    orden = f.ok(
        _alta(cliente, CON_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    detalle = f.detalle(orden, "DET-001")
    assert detalle["origen_precio"] == "CATALOGO_MODELO"
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    assert orden["prioridad"] == 4

    ingreso = _orden_de_recepcion(cliente, orden["id"])
    contenido = ingreso["contenido"]
    assert contenido["trabajos_precio_pendiente"] == []
    assert "pendiente" not in contenido["leyenda"]
    pdf = _pdf(cliente, orden["id"], ingreso["id"])
    assert b"Total estimado" not in pdf
    assert TEXTO_PENDIENTE not in pdf


def test_un_precio_cero_definido_no_es_pendiente(cliente, directorio):
    _escribir_tipos(directorio, {CON_PRECIO: "0"})
    orden = f.ok(
        _alta(cliente, CON_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )

    detalle = f.detalle(orden, "DET-001")
    assert (detalle["precio"], detalle["origen_precio"]) == (
        "0",
        "CATALOGO_MODELO",
    )
    assert detalle["precio_pendiente"] is False
    # Un precio en cero si se autoriza: es un precio.
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    assert orden["resumen"]["estado_pago"] == "PAGADO"
    contenido = _orden_de_recepcion(cliente, orden["id"])["contenido"]
    assert contenido["trabajos_precio_pendiente"] == []
    assert [t["precio"] for t in contenido["trabajos"]] == ["0"]


# --- Permisos ----------------------------------------------------------------


def test_recepcion_no_fija_un_precio_manual_en_el_alta(cliente):
    # Los permisos no cambian: el precio manual sigue siendo de PRECIO_MANUAL.
    respuesta = _alta(
        cliente,
        SIN_PRECIO,
        [
            {
                "tipo_reparacion_id": POR_MODELO,
                "precio": "70000",
                "precio_motivo": "Cotizado",
            }
        ],
    )
    assert "permiso" in f.conflicto(respuesta)


def test_el_tecnico_no_crea_la_orden(cliente):
    respuesta = _alta(
        cliente,
        SIN_PRECIO,
        [{"tipo_reparacion_id": POR_MODELO}],
        usuario=f.TECNICO,
    )
    assert respuesta.status_code in (403, 409), respuesta.text


# --- Despues del ingreso: definir el precio y autorizar ----------------------


def test_la_autorizacion_sigue_exigiendo_el_precio(cliente):
    orden = f.ok(
        _alta(cliente, SIN_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    respuesta = f.decidir(cliente, orden["id"], {"DET-001": "AUTORIZADO"})
    assert "precio" in f.conflicto(respuesta, "PRECIO_PENDIENTE")


def test_definir_el_precio_despues_lo_autoriza_y_sigue_el_flujo(cliente):
    """DEC-AJ-98 (reemplaza DEC-AJ-97, P-19): al definirse el precio de un
    trabajo que ingreso sin precio, queda autorizado solo y la Orden sigue:
    factibilidad, habilitacion y cola. No se pide la autorizacion del
    cliente."""
    orden = f.ok(
        _alta(cliente, SIN_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    orden_id = orden["id"]
    emitida = _orden_de_recepcion(cliente, orden_id)

    # Recepcion no fija precios manuales; Coordinacion si (DEC-AJ-12).
    assert "COORDINADOR_RMA" in f.conflicto(
        _precio(cliente, orden_id, precio="70000", motivo="Cotizado")
    )
    orden = f.ok(
        _precio(
            cliente,
            orden_id,
            usuario=f.COORDINADOR,
            precio="70000",
            motivo="Cotizado con el proveedor",
        )
    )
    detalle = f.detalle(orden, "DET-001")
    assert (detalle["precio"], detalle["origen_precio"]) == ("70000", "MANUAL")
    assert detalle["precio_pendiente"] is False
    # Queda autorizado solo (lo agrego Recepcion) y entra a la cola.
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    (registro,) = detalle["autorizaciones"]
    assert registro["origen"] == "TRABAJO_DE_RECEPCION"
    assert registro["canal"] is None
    assert orden["prioridad"] == 4
    assert orden["resumen"]["total"] == "70000"
    assert orden["situacion"]["codigo"] not in (
        "PRECIO_PENDIENTE",
        "ESPERANDO_AUTORIZACION",
    )
    # Ya no hay una decision del cliente que registrar (si desistir).
    assert "REGISTRAR_DECISION_CLIENTE" not in {
        a["codigo"] for a in orden["acciones_autorizacion"]
    }
    assert "autorizado" in f.conflicto(
        f.decidir(cliente, orden_id, {"DET-001": "AUTORIZADO"})
    ).lower()
    # La Orden de Recepcion emitida no cambia (documento historico).
    vigente = _orden_de_recepcion(cliente, orden_id)
    assert vigente == emitida
    assert vigente["contenido"]["trabajos"] == []


def test_si_el_cliente_no_quiere_el_precio_definido_desiste(cliente):
    """DEC-AJ-98: autorizado al definirse, el cliente que no acepta el precio
    desiste del trabajo con el circuito de siempre (se cancela con origen
    DESISTIMIENTO_CLIENTE)."""
    orden = f.ok(
        _alta(cliente, SIN_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    f.ok(
        _precio(
            cliente,
            orden["id"],
            usuario=f.COORDINADOR,
            precio="70000",
            motivo="Cotizado con el proveedor",
        )
    )
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden['id']}/details/DET-001/withdrawal",
            json={
                "usuario_id": f.RECEPCION,
                "canal": "TELEFONO",
                "motivo": "No acepta el precio.",
            },
        )
    )
    detalle = f.detalle(orden, "DET-001")
    assert detalle["estado"] == "CANCELADO"
    assert detalle["cancelacion"]["origen"] == "DESISTIMIENTO_CLIENTE"


def test_con_precio_en_el_ingreso_sigue_autorizado_como_siempre(cliente):
    """El precio aceptado en el ingreso conserva VAL-15 (DEC-AJ-23)."""
    orden = f.ok(
        _alta(cliente, CON_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"
    assert orden["prioridad"] == 4


def test_tomar_el_precio_de_la_configuracion_cuando_se_carga(
    cliente, directorio
):
    orden = f.ok(
        _alta(cliente, SIN_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    _escribir_tipos(directorio, {CON_PRECIO: "60000", SIN_PRECIO: "65000"})
    # Recepcion puede tomar el precio de catalogo (no fija ningun importe).
    orden = f.ok(_precio(cliente, orden["id"]))
    detalle = f.detalle(orden, "DET-001")
    assert (detalle["precio"], detalle["origen_precio"]) == (
        "65000",
        "CATALOGO_MODELO",
    )
    # DEC-AJ-98: con el precio de la configuracion tambien queda autorizado.
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    assert orden["prioridad"] == 4


def _alta_con_uno_sin_precio(cliente):
    return f.ok(
        _alta(
            cliente,
            SIN_PRECIO,
            [
                {"tipo_reparacion_id": f.BATERIA},
                {"tipo_reparacion_id": POR_MODELO},
            ],
        )
    )


def test_un_trabajo_sin_precio_no_se_rechaza_como_decision(cliente):
    """Cierre de P-50 (PO, 21/12/2026): con DEC-AJ-98 el trabajo sin precio
    no espera la decision del cliente; tampoco se rechaza como decision.
    Si el cliente no lo quiere, se cancela el trabajo."""
    orden = _alta_con_uno_sin_precio(cliente)
    respuesta = f.decidir(
        cliente,
        orden["id"],
        {"DET-002": "RECHAZADO"},
        observaciones="No lo quiere.",
    )
    assert "cancela el trabajo" in f.conflicto(respuesta, "PRECIO_PENDIENTE")
    releida = f.ok(cliente.get(f"/api/orders/{orden['id']}"))
    assert f.detalle(releida, "DET-002")["estado"] != "CANCELADO"
    # La cancelacion del trabajo sigue disponible.
    cancelada = f.ok(f.cancelar_detalle(cliente, orden["id"], "DET-002"))
    assert f.detalle(cancelada, "DET-002")["estado"] == "CANCELADO"
    assert cancelada["resumen"]["estado_pago"] == "PENDIENTE"


def test_un_trabajo_sin_precio_se_cancela_y_no_se_desiste(cliente):
    """El desistimiento exige una autorizacion previa (sin cambios): un
    trabajo sin precio no la tiene. El mensaje ya no deriva al rechazo, que
    no existe para el: indica cancelar el trabajo."""
    orden = _alta_con_uno_sin_precio(cliente)
    respuesta = cliente.post(
        f"/api/orders/{orden['id']}/details/DET-002/withdrawal",
        json={
            "usuario_id": f.RECEPCION,
            "canal": "TELEFONO",
            "motivo": "No lo quiere.",
        },
    )
    mensaje = f.conflicto(respuesta)
    assert "cancela el trabajo" in mensaje
    assert "rechazo" not in mensaje


@pytest.mark.usefixtures("autorizacion_anterior_a_dec_aj_98")
def test_con_la_regla_anterior_el_rechazo_sin_precio_sigue_permitido(cliente):
    """Contingencia (``RMA_AUTORIZACION_AUTOMATICA=false``): rige el
    circuito anterior y el rechazo de un trabajo sin precio se admite como
    antes."""
    orden = _alta_con_uno_sin_precio(cliente)
    orden = f.ok(
        f.decidir(
            cliente,
            orden["id"],
            {"DET-002": "RECHAZADO"},
            observaciones="No lo quiere.",
        )
    )
    assert f.detalle(orden, "DET-002")["estado"] == "CANCELADO"
    assert orden["resumen"]["estado_pago"] == "PENDIENTE"


# --- Ordenes abiertas y documentos historicos --------------------------------


@pytest.mark.usefixtures("ordenes_por_detalle")
def test_una_orden_abierta_con_precio_pendiente_completa_el_ingreso(cliente):
    """Una Orden creada en pasos (alta, agregar trabajo) que antes quedaba
    trabada con el precio pendiente ahora emite su Orden de Recepcion."""
    from tests.test_precio_por_modelo import _agregar, _crear, _ingreso

    orden_id = f.ok(_crear(cliente, SIN_PRECIO))["id"]
    f.ok(_agregar(cliente, orden_id))
    orden = f.ok(_ingreso(cliente, orden_id))
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "PENDIENTE"
    contenido = _orden_de_recepcion(cliente, orden_id)["contenido"]
    (pendiente,) = contenido["trabajos_precio_pendiente"]
    # Garantia por trabajo (Orden anterior a REQ015): figura igual.
    assert pendiente["garantia_dias"] is not None


def test_un_documento_anterior_se_lee_igual_y_no_cambia(cliente):
    """Los comprobantes emitidos antes de P-50 no tienen el campo: se leen
    igual, sin pendientes, y siguen siendo el mismo contenido."""
    from app.services.documentos import mismo_contenido

    orden = f.ok(
        _alta(cliente, CON_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    contenido = _orden_de_recepcion(cliente, orden["id"])["contenido"]
    anterior = {
        k: v for k, v in contenido.items() if k != "trabajos_precio_pendiente"
    }
    leido = ContenidoComprobanteIngreso.model_validate(anterior)
    assert leido.trabajos_precio_pendiente == []
    assert mismo_contenido(
        leido, ContenidoComprobanteIngreso.model_validate(contenido)
    )


# --- Revision independiente --------------------------------------------------


def _modelo(directorio, orden_id):
    from app.domain.models import OrdenReparacion

    ruta = directorio / "ordenes" / f"{orden_id}.json"
    return OrdenReparacion.model_validate_json(ruta.read_text("utf-8"))


def test_variables_de_whatsapp_no_dicen_cero_con_precio_pendiente(
    cliente, directorio
):
    from datetime import UTC

    from app.services.comunicaciones import variables_de_la_orden

    def variables(orden_id):
        return variables_de_la_orden(
            _modelo(directorio, orden_id), empresa="RT", zona_horaria=UTC
        )

    ninguno = f.ok(
        _alta(cliente, SIN_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    assert variables(ninguno["id"])["total"] == "pendiente de definición"
    assert variables(ninguno["id"])["saldo"] == "pendiente de definición"
    mixto = f.ok(
        _alta(
            cliente,
            SIN_PRECIO,
            [
                {"tipo_reparacion_id": f.BATERIA},
                {"tipo_reparacion_id": POR_MODELO},
            ],
        )
    )
    assert (
        "(parcial: hay precios pendientes" in variables(mixto["id"])["total"]
    )
    definido = f.ok(
        _alta(cliente, CON_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    assert variables(definido["id"])["total"] == "$ 60.000"


def test_la_situacion_anuncia_la_autorizacion_al_definir_el_precio(cliente):
    """DEC-AJ-98: lo unico que espera la Orden es el precio (situacion
    PRECIO_PENDIENTE, no la del cliente) y, al definirlo, el trabajo queda
    autorizado; asi lo dice la situacion, sin importar quien lo agrego."""
    orden = f.ok(
        _alta(cliente, SIN_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    situacion = orden["situacion"]
    assert situacion["codigo"] == "PRECIO_PENDIENTE"
    assert situacion["titulo"] == "Precio pendiente de definición"
    assert "queda autorizado" in situacion["descripcion"]
    assert "cliente" not in situacion["descripcion"]
    # Ni la bandeja de Recepcion ni la Orden ofrecen «Autorizar o rechazar».
    assert "REGISTRAR_DECISION_CLIENTE" not in {
        a["codigo"] for a in orden["acciones_autorizacion"]
    }


# --- «Otros» sin precio (revision del PO) ------------------------------------


def test_otros_sin_precio_se_crea_y_se_define_despues(cliente):
    orden = f.ok(
        _alta(
            cliente,
            SIN_PRECIO,
            [{"tipo_reparacion_id": "TR-OTROS", "descripcion": "Tornillos"}],
        )
    )
    orden_id = orden["id"]
    detalle = f.detalle(orden, "DET-001")
    assert detalle["origen_precio"] == "PENDIENTE"
    assert detalle["estado_autorizacion"] == "PENDIENTE"
    contenido = _orden_de_recepcion(cliente, orden_id)["contenido"]
    (pendiente,) = contenido["trabajos_precio_pendiente"]
    assert pendiente["nombre"] == "Otros: Tornillos"

    # Sin precio no se define; con motivo tampoco (es el precio de
    # Recepcion, BR-REP-047, no un precio manual).
    assert "precio" in f.conflicto(_precio(cliente, orden_id)).lower()
    assert "motivo" in f.conflicto(
        _precio(cliente, orden_id, precio="5000", motivo="Cotizado")
    )
    orden = f.ok(_precio(cliente, orden_id, precio="5000"))
    detalle = f.detalle(orden, "DET-001")
    assert (detalle["precio"], detalle["origen_precio"]) == ("5000", "OTROS")
    assert detalle["descripcion"] == "Tornillos"
    # DEC-AJ-98: definido el precio, queda autorizado y la Orden sigue.
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    assert orden["prioridad"] == 4


def test_otros_con_precio_sigue_como_siempre(cliente):
    orden = f.ok(
        _alta(
            cliente,
            SIN_PRECIO,
            [
                {
                    "tipo_reparacion_id": "TR-OTROS",
                    "descripcion": "Tornillos",
                    "precio": "5000",
                }
            ],
        )
    )
    detalle = f.detalle(orden, "DET-001")
    assert (detalle["precio"], detalle["origen_precio"]) == ("5000", "OTROS")
    assert detalle["estado_autorizacion"] == "AUTORIZADO"


def test_el_reporte_operativo_marca_el_saldo_como_parcial(cliente):
    f.ok(_alta(cliente, CON_PRECIO, [{"tipo_reparacion_id": POR_MODELO}]))
    f.ok(_alta(cliente, SIN_PRECIO, [{"tipo_reparacion_id": POR_MODELO}]))
    cobros = f.ok(
        cliente.get(
            "/api/reports/operational", params={"usuario_id": f.COORDINADOR}
        )
    )["cobros"]
    # El saldo suma solo lo definido (el pendiente no es $ 0) y el reporte
    # dice cuantas Ordenes abiertas tienen precios pendientes.
    assert Decimal(cobros["saldo_pendiente_ordenes_abiertas"]) == 60000
    assert cobros["ordenes_abiertas_con_precios_pendientes"] == "1"


# --- Segunda revision independiente ------------------------------------------


def test_el_tecnico_no_fija_el_precio_de_otros(cliente):
    orden = f.ok(
        _alta(
            cliente,
            SIN_PRECIO,
            [{"tipo_reparacion_id": "TR-OTROS", "descripcion": "Tornillos"}],
        )
    )
    accion = next(
        a
        for a in orden["acciones_complementarias"]
        if a["codigo"] == "DEFINIR_PRECIO"
    )
    assert "TECNICO" not in accion["roles"]
    assert "RECEPCION" in accion["roles"]
    f.conflicto(_precio(cliente, orden["id"], usuario=f.TECNICO, precio="9"))
    detalle = f.detalle(
        f.ok(cliente.get(f"/api/orders/{orden['id']}")), "DET-001"
    )
    assert detalle["origen_precio"] == "PENDIENTE"
    # Coordinacion (PRECIO_MANUAL) si puede.
    orden = f.ok(
        _precio(cliente, orden["id"], usuario=f.COORDINADOR, precio="5000")
    )
    assert f.detalle(orden, "DET-001")["origen_precio"] == "OTROS"


# --- DEC-AJ-98: cualquier trabajo incorporado sin precio se autoriza al ----
# --- definir su precio (reemplaza DEC-AJ-97) -------------------------------


def _agregar_por_recepcion(cliente, orden_id, **trabajo):
    agregado = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/reception",
            json={"usuario_id": f.RECEPCION, **trabajo},
        )
    )
    return agregado["reparaciones_detail"][-1]


def test_un_trabajo_agregado_despues_sin_precio_se_autoriza_al_definirlo(
    cliente,
):
    """DEC-AJ-98: el trabajo que Recepcion agrega sin precio con la carga
    cerrada espera el precio y, al definirlo, queda autorizado."""
    orden = f.ok(
        _alta(cliente, CON_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    orden_id = orden["id"]
    nuevo = _agregar_por_recepcion(
        cliente,
        orden_id,
        tipo_reparacion_id="TR-OTROS",
        descripcion="Tornillos",
    )
    assert nuevo["precio_pendiente"] is True
    assert nuevo["estado_autorizacion"] == "PENDIENTE"
    orden = f.ok(
        _precio(cliente, orden_id, detalle=nuevo["id"], precio="5000")
    )
    definido = f.detalle(orden, nuevo["id"])
    assert definido["precio_pendiente"] is False
    assert definido["estado_autorizacion"] == "AUTORIZADO"
    (registro,) = definido["autorizaciones"]
    assert registro["origen"] == "TRABAJO_DE_RECEPCION"
    # El que ingreso con precio sigue autorizado.
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"


def test_un_trabajo_agregado_despues_con_precio_conserva_dec_aj_23(cliente):
    orden = f.ok(
        _alta(cliente, CON_PRECIO, [{"tipo_reparacion_id": POR_MODELO}])
    )
    nuevo = _agregar_por_recepcion(
        cliente,
        orden["id"],
        tipo_reparacion_id="TR-OTROS",
        descripcion="Tornillos",
        precio="5000",
    )
    assert nuevo["estado_autorizacion"] == "AUTORIZADO"


@pytest.mark.usefixtures("ordenes_por_detalle")
def test_con_la_carga_abierta_se_autoriza_al_definirlo(cliente):
    """DEC-AJ-98: antes del cierre de la carga (Orden creada en pasos), el
    trabajo que Recepcion agrega sin precio queda autorizado al definirlo, y
    modificar despues su precio (REQ011) no vuelve a pedir al cliente."""
    from tests.test_precio_por_modelo import _agregar, _crear

    orden_id = f.ok(_crear(cliente, SIN_PRECIO))["id"]
    orden = f.ok(_agregar(cliente, orden_id))
    assert f.detalle(orden, "DET-001")["precio_pendiente"] is True
    orden = f.ok(
        _precio(
            cliente,
            orden_id,
            usuario=f.COORDINADOR,
            precio="70000",
            motivo="Cotizado",
        )
    )
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/DET-001/price-change",
            json={
                "usuario_id": f.COORDINADOR,
                "precio": "72000",
                "motivo": "Subio la pieza",
            },
        )
    )
    detalle = f.detalle(orden, "DET-001")
    assert detalle["precio"] == "72000"
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    # Cada version con precio tiene su autorizacion (BR-REP-029).
    assert {a["version_definicion"] for a in detalle["autorizaciones"]} == {
        2,
        3,
    }


@pytest.mark.usefixtures("ordenes_por_detalle")
def test_cambio_de_modelo_autoriza_al_incorporado_sin_precio(cliente):
    """DEC-AJ-98: el cambio de modelo que le da precio lo deja autorizado."""
    from tests.test_precio_por_modelo import _agregar, _cambiar_modelo, _crear

    orden_id = f.ok(_crear(cliente, SIN_PRECIO))["id"]
    f.ok(_agregar(cliente, orden_id))
    orden = _cambiar_modelo(cliente, orden_id, CON_PRECIO)
    detalle = f.detalle(orden, "DET-001")
    assert (detalle["precio"], detalle["origen_precio"]) == (
        "60000",
        "CATALOGO_MODELO",
    )
    assert detalle["estado_autorizacion"] == "AUTORIZADO"


@pytest.mark.usefixtures("ordenes_por_detalle")
def test_cambio_de_modelo_conserva_dec_aj_23_si_ingreso_con_precio(cliente):
    """Se incorporo con precio: si un cambio de modelo se lo quita y otro se
    lo devuelve (o se define), sigue autorizado por ser de Recepcion."""
    from tests.test_precio_por_modelo import _agregar, _cambiar_modelo, _crear

    orden_id = f.ok(_crear(cliente, CON_PRECIO))["id"]
    orden = f.ok(_agregar(cliente, orden_id))
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"
    orden = _cambiar_modelo(cliente, orden_id, SIN_PRECIO)
    assert f.detalle(orden, "DET-001")["precio_pendiente"] is True
    orden = _cambiar_modelo(cliente, orden_id, CON_PRECIO)
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"
    orden = _cambiar_modelo(cliente, orden_id, SIN_PRECIO)
    orden = f.ok(
        _precio(
            cliente,
            orden_id,
            usuario=f.COORDINADOR,
            precio="70000",
            motivo="Cotizado",
        )
    )
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"


@pytest.mark.usefixtures("ordenes_por_detalle")
def test_precio_definido_antes_de_la_orden_de_recepcion_figura_en_ella(
    cliente,
):
    """DEC-AJ-98: si el precio se define antes de emitir la Orden de
    Recepcion (flujo por pasos), el trabajo queda autorizado al definirlo y
    figura en ella con su precio; el ingreso no registra otra decision."""
    from tests.test_precio_por_modelo import _agregar, _crear, _ingreso

    orden_id = f.ok(_crear(cliente, SIN_PRECIO))["id"]
    f.ok(_agregar(cliente, orden_id))
    orden = f.ok(
        _precio(
            cliente,
            orden_id,
            usuario=f.COORDINADOR,
            precio="70000",
            motivo="Cotizado",
        )
    )
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"
    orden = f.ok(_ingreso(cliente, orden_id))
    detalle = f.detalle(orden, "DET-001")
    assert detalle["estado_autorizacion"] == "AUTORIZADO"
    (registro,) = detalle["autorizaciones"]
    assert registro["origen"] == "TRABAJO_DE_RECEPCION"
    assert registro["canal"] is None
    contenido = _orden_de_recepcion(cliente, orden_id)["contenido"]
    assert contenido["trabajos_precio_pendiente"] == []
    (trabajo,) = contenido["trabajos"]
    assert Decimal(trabajo["precio"]) == 70000


def test_la_situacion_de_un_conjunto_mixto(cliente):
    """DEC-AJ-98: con un trabajo autorizado y otro de precio pendiente, la
    Orden sigue con el autorizado y avisa el precio pendiente; no espera al
    cliente."""
    orden = f.ok(
        _alta(
            cliente,
            SIN_PRECIO,
            [
                {"tipo_reparacion_id": f.BATERIA},
                {"tipo_reparacion_id": "TR-OTROS", "descripcion": "Tornillos"},
            ],
        )
    )
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"
    assert f.detalle(orden, "DET-002")["precio_pendiente"] is True
    assert orden["prioridad"] == 4
    assert orden["situacion"]["codigo"] not in (
        "PRECIO_PENDIENTE",
        "ESPERANDO_AUTORIZACION",
    )
    avisos = {a["codigo"]: a for a in orden["situacion"]["avisos"]}
    assert "queda autorizado" in avisos["PRECIO_PENDIENTE"]["titulo"]
    assert "AUTORIZACION_PENDIENTE" not in avisos
