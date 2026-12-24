"""P-50 (REQ007.6): cierre financiero y entrega con precios pendientes.

Validaciones finales del PO (17/12/2026). Recorridos de punta a punta, por
HTTP y en modo JSON:

- Una Orden con trabajos vigentes de precio pendiente nunca figura pagada
  ni saldada, y un saldo parcial de cero no es un cierre financiero.
- La entrega no se alcanza mientras haya un trabajo vigente sin precio:
  REPARACION_LISTA exige el control de todos los trabajos vigentes, y uno
  sin precio no se autoriza (DEC-AJ-12) ni se ejecuta. Se destraba
  definiendo el precio (queda autorizado al definirse, DEC-AJ-98), o con
  el desistimiento o la cancelacion del trabajo. No hay un bloqueo nuevo de
  la entrega fisica.
- Cancelacion, desistimiento y devolucion del equipo siguen como siempre.

Catalogo de ``test_precio_por_modelo``: ``TR-010`` con precio solo para
``MOD-0001``; la bateria (``TR-001``) vale 80000 en todos los modelos.
"""

import json
from decimal import Decimal

import pytest

from app.services.pagos import (
    cierre_financiero_resuelto,
    condicion_entrega_cumplida,
    motivo_de_entrega_bloqueada,
)
from tests.fixtures import api_salidas as f
from tests.fixtures import custodia
from tests.test_p50_precio_pendiente import _alta
from tests.test_precio_por_modelo import (
    CON_PRECIO,
    POR_MODELO,
    SIN_PRECIO,
    _agregar,
    _crear,
    _escribir_tipos,
    _ingreso,
    _precio,
)

pytestmark = pytest.mark.v14_evaluacion


@pytest.fixture
def directorio(tmp_path):
    f.sembrar(tmp_path, "10")
    _escribir_tipos(tmp_path, {CON_PRECIO: "60000"})
    # La mesa de prueba tambien hace el trabajo por modelo.
    ruta = tmp_path / "catalogs" / "tipo_reparacion_estaciones.json"
    compatibles = json.loads(ruta.read_text("utf-8"))
    compatibles.append(
        {"tipo_reparacion_id": POR_MODELO, "estacion_id": f.ESTACION}
    )
    ruta.write_text(json.dumps(compatibles), encoding="utf-8")
    return tmp_path


@pytest.fixture
def cliente(directorio):
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    with TestClient(create_app(Settings(data_dir=directorio))) as http:
        yield http


def _mixta(cliente) -> str:
    """Bateria (80000, autorizada en el ingreso) y un trabajo sin precio."""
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
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"
    assert f.detalle(orden, "DET-002")["precio_pendiente"] is True
    return orden["id"]


def _pagar(cliente, orden_id, monto):
    return cliente.post(
        f"/api/orders/{orden_id}/payments",
        json={
            "usuario_id": f.RECEPCION,
            "monto": str(monto),
            "metodo": "EFECTIVO",
        },
    )


def _orden(cliente, orden_id) -> dict:
    return f.ok(cliente.get(f"/api/orders/{orden_id}"))


def _modelo(directorio, orden_id):
    return f.repo_ordenes(directorio).obtener(orden_id)


def _ejecutar_bateria(cliente, orden_id) -> dict:
    f.tomada(cliente, orden_id)
    return f.ejecutar(cliente, orden_id, "DET-001")


def _ejecutar_sin_insumos(cliente, orden_id, detalle_id) -> dict:
    ejecucion = f.iniciar(cliente, orden_id, detalle_id)
    return f.ok(
        f.cerrar_ejecucion(cliente, orden_id, ejecucion, cantidad=None)
    )


def _aprobar(cliente, orden_id, *detalles) -> dict:
    for detalle_id in detalles:
        orden = f.ok(f.aprobar(cliente, orden_id, detalle_id))
    return orden


def _codigos(orden) -> set[str]:
    return set(f.codigos(orden))


def _desistir(cliente, orden_id, detalle_id, motivo) -> dict:
    """DEC-AJ-98: el trabajo con el precio definido ya esta autorizado; si
    el cliente no lo quiere, desiste de el (se cancela)."""
    return f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details/{detalle_id}/withdrawal",
            json={
                "usuario_id": f.RECEPCION,
                "canal": "TELEFONO",
                "motivo": motivo,
            },
        )
    )


# --- Saldo parcial cero: no es pagada, ni saldada, ni cierre -----------------


def test_saldo_parcial_cero_no_es_cierre_ni_habilita_la_entrega(
    cliente, directorio
):
    orden_id = _mixta(cliente)
    orden = f.ok(_pagar(cliente, orden_id, 80000))
    resumen = orden["resumen"]
    assert Decimal(resumen["saldo"]) == 0
    assert resumen["estado_pago"] == "PARCIAL"

    # No se cobra de mas: lo definido esta pagado (no «saldada»).
    mensaje = f.conflicto(_pagar(cliente, orden_id, 1))
    assert "falta definir precios" in mensaje
    assert "saldada" not in mensaje

    # La bateria se ejecuta, pero el control (PROC-REP-220) espera a que
    # terminen todos los trabajos vigentes: el sin precio sigue vigente.
    _ejecutar_bateria(cliente, orden_id)
    assert "COMPLETO o CANCELADO" in f.conflicto(
        f.aprobar(cliente, orden_id, "DET-001")
    )
    orden = _orden(cliente, orden_id)
    assert orden["estado_workflow"] != "REPARACION_LISTA"
    assert not {"NOTIFICAR_CLIENTE", "ENTREGAR"} & _codigos(orden)
    assert "REPARACION_LISTA" in f.conflicto(
        custodia.entregar(cliente, orden_id)
    )

    # Defensa (la Orden no llega asi a la entrega): ni cierre financiero
    # ni condicion de entrega con un saldo parcial de cero.
    modelo = _modelo(directorio, orden_id)
    assert modelo.saldo == 0 and modelo.tiene_precios_pendientes
    assert not cierre_financiero_resuelto(modelo)
    assert not condicion_entrega_cumplida(modelo)
    assert "precio pendiente" in motivo_de_entrega_bloqueada(modelo)


def test_cancelar_el_trabajo_sin_precio_destraba_la_entrega(cliente):
    orden_id = _mixta(cliente)
    f.ok(_pagar(cliente, orden_id, 80000))
    _ejecutar_bateria(cliente, orden_id)
    orden = f.ok(f.cancelar_detalle(cliente, orden_id, "DET-002"))
    assert f.detalle(orden, "DET-002")["estado"] == "CANCELADO"
    assert orden["resumen"]["situacion_financiera"] == "SALDADA"
    assert orden["resumen"]["estado_pago"] == "PAGADO"
    orden = _aprobar(cliente, orden_id, "DET-001")
    assert orden["estado_workflow"] == "REPARACION_LISTA"
    entregada = f.notificar_pagar_entregar(cliente, orden_id)
    assert entregada["estado_workflow"] == "ENTREGADA"
    assert Decimal(entregada["resumen"]["total"]) == 80000


# --- Pagos registrados con precios pendientes --------------------------------


def test_pago_parcial_con_precios_pendientes(cliente, directorio):
    orden_id = _mixta(cliente)
    orden = f.ok(_pagar(cliente, orden_id, 30000))
    assert Decimal(orden["resumen"]["saldo"]) == 50000
    assert orden["resumen"]["estado_pago"] == "PARCIAL"
    assert orden["resumen"]["situacion_financiera"] == "SALDO_PENDIENTE"
    assert not cierre_financiero_resuelto(_modelo(directorio, orden_id))


# --- Saldo a favor provisorio ------------------------------------------------


def _con_sena_y_pendiente(cliente) -> str:
    """Seña de 100000 antes de los trabajos (el total todavia no se
    conoce), despues la bateria (80000) y un trabajo sin precio."""
    orden_id = f.ok(_crear(cliente, SIN_PRECIO))["id"]
    f.ok(_pagar(cliente, orden_id, 100000))
    f.ok(_agregar(cliente, orden_id, tipo_reparacion_id=f.BATERIA))
    f.ok(_agregar(cliente, orden_id))
    custodia.preparar_ingreso(cliente, orden_id)
    f.ok(_ingreso(cliente, orden_id))
    return orden_id


@pytest.mark.usefixtures("ordenes_por_detalle")
def test_saldo_a_favor_provisorio_no_es_cierre(cliente, directorio):
    orden_id = _con_sena_y_pendiente(cliente)
    orden = _orden(cliente, orden_id)
    assert Decimal(orden["resumen"]["saldo"]) == -20000
    assert orden["resumen"]["estado_pago"] == "SALDO_A_FAVOR"
    assert orden["resumen"]["situacion_financiera"] == "SALDO_A_FAVOR"
    modelo = _modelo(directorio, orden_id)
    assert modelo.tiene_precios_pendientes
    assert not cierre_financiero_resuelto(modelo)

    # Definido el precio (y autorizado al definirse, DEC-AJ-98), el saldo
    # cambia de signo: no habia un credito definitivo para devolver.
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
    assert f.detalle(orden, "DET-002")["estado_autorizacion"] == "AUTORIZADO"
    assert Decimal(orden["resumen"]["saldo"]) == 50000
    assert orden["resumen"]["situacion_financiera"] == "SALDO_PENDIENTE"


@pytest.mark.usefixtures("ordenes_por_detalle")
def test_si_el_cliente_desiste_el_saldo_a_favor_se_devuelve(
    cliente, directorio
):
    orden_id = _con_sena_y_pendiente(cliente)
    f.ok(
        _precio(
            cliente,
            orden_id,
            detalle="DET-002",
            usuario=f.COORDINADOR,
            precio="70000",
            motivo="Cotizado",
        )
    )
    orden = _desistir(cliente, orden_id, "DET-002", "No lo quiere.")
    assert f.detalle(orden, "DET-002")["estado"] == "CANCELADO"
    # Sin precios pendientes, el credito ya es definitivo.
    assert Decimal(orden["resumen"]["saldo"]) == -20000
    modelo = _modelo(directorio, orden_id)
    assert not modelo.tiene_precios_pendientes
    assert not cierre_financiero_resuelto(modelo)
    assert "a favor" in motivo_de_entrega_bloqueada(modelo)


# --- Todos los precios definidos y saldo cero (sin cambios) ------------------


def test_todos_definidos_y_saldo_cero_se_entrega_como_siempre(
    cliente, directorio
):
    orden = f.ok(
        _alta(cliente, CON_PRECIO, [{"tipo_reparacion_id": f.BATERIA}])
    )
    orden_id = orden["id"]
    _ejecutar_bateria(cliente, orden_id)
    _aprobar(cliente, orden_id, "DET-001")
    entregada = f.notificar_pagar_entregar(cliente, orden_id)
    assert entregada["estado_workflow"] == "ENTREGADA"
    assert entregada["resumen"]["estado_pago"] == "PAGADO"
    assert entregada["resumen"]["situacion_financiera"] == "SALDADA"
    assert cierre_financiero_resuelto(_modelo(directorio, orden_id))


# --- Definicion posterior del precio hasta la entrega ------------------------


def test_definir_el_precio_despues_y_entregar(cliente):
    orden_id = _mixta(cliente)
    f.ok(_pagar(cliente, orden_id, 80000))
    _ejecutar_bateria(cliente, orden_id)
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
    # Ya no hay pendientes y el trabajo quedo autorizado al definirse
    # (DEC-AJ-98), sin pedirle nada al cliente; falta hacerlo y cobrarlo.
    assert orden["resumen"]["estado_pago"] == "PARCIAL"
    assert Decimal(orden["resumen"]["saldo"]) == 70000
    assert orden["estado_workflow"] != "REPARACION_LISTA"
    assert f.detalle(orden, "DET-002")["estado_autorizacion"] == "AUTORIZADO"
    f.tomar(cliente, orden_id)
    _ejecutar_sin_insumos(cliente, orden_id, "DET-002")
    orden = _aprobar(cliente, orden_id, "DET-001", "DET-002")
    assert orden["estado_workflow"] == "REPARACION_LISTA"
    entregada = f.notificar_pagar_entregar(cliente, orden_id)
    assert entregada["estado_workflow"] == "ENTREGADA"
    assert Decimal(entregada["resumen"]["total"]) == 150000
    assert entregada["resumen"]["situacion_financiera"] == "SALDADA"


# --- Rechazo del presupuesto por el cliente ----------------------------------


def test_desistimiento_del_presupuesto_y_entrega_de_lo_hecho(cliente):
    orden_id = _mixta(cliente)
    _ejecutar_bateria(cliente, orden_id)
    f.ok(
        _precio(
            cliente,
            orden_id,
            detalle="DET-002",
            usuario=f.COORDINADOR,
            precio="70000",
            motivo="Cotizado",
        )
    )
    orden = _desistir(cliente, orden_id, "DET-002", "Muy caro.")
    assert f.detalle(orden, "DET-002")["estado"] == "CANCELADO"
    orden = _aprobar(cliente, orden_id, "DET-001")
    assert orden["estado_workflow"] == "REPARACION_LISTA"
    entregada = f.notificar_pagar_entregar(cliente, orden_id)
    assert entregada["estado_workflow"] == "ENTREGADA"
    assert Decimal(entregada["resumen"]["total"]) == 80000


# --- Desistimiento y devolucion del equipo -----------------------------------


@pytest.mark.usefixtures("ordenes_por_detalle")
def test_desistimiento_devolucion_del_equipo_y_del_dinero(cliente):
    """El cliente desiste de una Orden con un trabajo sin precio y una
    seña: se anula, el trabajo se cancela, el equipo se devuelve y la seña
    tambien. Mismo recorrido que sin P-50."""
    orden_id = f.ok(_crear(cliente, SIN_PRECIO))["id"]
    pago = f.ok(_pagar(cliente, orden_id, 20000))["pagos"][0]
    f.ok(_agregar(cliente, orden_id))
    custodia.preparar_ingreso(cliente, orden_id)
    orden = f.ok(_ingreso(cliente, orden_id))
    assert orden["resumen"]["situacion_financiera"] == "SALDO_A_FAVOR"

    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/cancel",
            json={
                "usuario_id": f.RECEPCION,
                "motivo": "El cliente desiste.",
                "solicitada_por": "CLIENTE",
            },
        )
    )
    assert orden["estado_workflow"] == "CANCELADA"
    assert f.detalle(orden, "DET-001")["estado"] == "CANCELADO"
    orden = f.ok(f.devolver(cliente, orden_id))
    assert orden["current_process"] == "PROC-REP-268"
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/refunds",
            json={
                "usuario_id": f.RECEPCION,
                "pago_id": pago["id"],
                "monto": "20000",
                "medio": "EFECTIVO",
                "motivo": "Devolucion de la seña.",
            },
        )
    )
    assert orden["current_process"] == "EVT-REP-999"
    assert Decimal(orden["resumen"]["saldo"]) == 0


@pytest.mark.usefixtures("ordenes_por_detalle")
def test_desistimiento_sin_pagos_cierra_al_devolver_el_equipo(cliente):
    orden_id = f.ok(_crear(cliente, SIN_PRECIO))["id"]
    f.ok(_agregar(cliente, orden_id))
    custodia.preparar_ingreso(cliente, orden_id)
    f.ok(_ingreso(cliente, orden_id))
    # Cierre de P-50 (PO, 21/12/2026): el trabajo sin precio ya no se
    # rechaza como decision del cliente; si no sigue, se cancela.
    f.ok(f.cancelar_detalle(cliente, orden_id, "DET-001", motivo="No sigue."))
    orden = _orden(cliente, orden_id)
    assert orden["resumen"]["situacion_financiera"] == "SIN_MOVIMIENTOS"
    orden = f.ok(f.devolver(cliente, orden_id))
    assert orden["devolucion"] is not None
