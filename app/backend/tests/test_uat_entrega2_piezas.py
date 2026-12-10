"""REQ006 (DEC-AJ-86): repuestos fuera de la parametrizacion del Tipo.

Mismo catalogo que ``test_requisitos_pieza`` (TR-003 con el requisito de
bateria; ``INS-030`` es un flex de otra categoria, compatible con el
iPhone 8; ``INS-012`` es la bateria del iPhone 11).
"""

from decimal import Decimal

import pytest

from app.domain.models import TipoMovimientoInsumo
from tests.fixtures import api_salidas as f
from tests.test_requisitos_pieza import (
    BATERIA_11,
    BATERIA_A,
    FLEX,
    _cliente,
    _ejecucion_activa,
    _elegir,
    _en_cola,
    _iniciar,
    _movimientos,
    _orden,
    _requisitos,
    _reservado,
    _sembrar,
)


@pytest.fixture
def directorio(tmp_path):
    _sembrar(tmp_path)
    return tmp_path


@pytest.fixture
def cliente(directorio):
    with _cliente(directorio) as http:
        yield http


def _agregar(
    cliente,
    orden_id,
    insumo,
    *,
    cantidad="1",
    motivo=None,
    usuario=f.TECNICO,
    detalle="DET-001",
):
    return cliente.post(
        f"/api/orders/{orden_id}/details/{detalle}/pieces/additional",
        json={
            "usuario_id": usuario,
            "insumo_id": insumo,
            "cantidad": cantidad,
            "motivo": motivo,
        },
    )


def _quitar(cliente, orden_id, adicional, usuario=f.TECNICO):
    return cliente.post(
        f"/api/orders/{orden_id}/details/DET-001/pieces/additional/"
        f"{adicional}/remove",
        json={"usuario_id": usuario},
    )


def _adicionales(orden) -> list[dict]:
    return [
        r
        for r in f.detalle(orden, "DET-001")["requisitos_insumo"]
        if r["adicional"]
    ]


def test_se_agrega_un_repuesto_de_otra_categoria_antes_de_iniciar(
    cliente, directorio
):
    orden_id = _orden(cliente)
    antes = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    orden = f.ok(_agregar(cliente, orden_id, FLEX))
    (fila,) = _adicionales(orden)
    assert (fila["insumo_id"], fila["cantidad"], fila["estado"]) == (
        FLEX,
        "1",
        "ELEGIDA",
    )
    assert fila["fuera_de_compatibilidad"] is False
    assert fila["compatible_con_modelo"] is True
    # Se suma a lo previsto del trabajo (se reserva al iniciar).
    previstos = {
        p["insumo_id"]: p["cantidad_prevista"]
        for p in f.detalle(orden, "DET-001")["insumos_previstos"]
    }
    assert previstos[FLEX] == "1"
    # Sin movimientos todavia; ni precio ni autorizacion cambian.
    assert _movimientos(directorio, orden_id) == []
    detalle_antes = f.detalle(antes, "DET-001")
    detalle_despues = f.detalle(orden, "DET-001")
    assert detalle_despues["precio"] == detalle_antes["precio"]
    campos = ("estado_autorizacion", "autorizaciones", "version_definicion")
    for campo in campos:
        assert detalle_despues[campo] == detalle_antes[campo], campo
    assert orden["historial"][-1]["accion"] == "AGREGAR_PIEZA"
    # El requisito del Tipo sigue pendiente: el agregado no lo reemplaza.
    assert _requisitos(orden)["REQ-BAT"]["estado"] == "PENDIENTE"


def test_el_agregado_se_reserva_al_iniciar_con_los_demas(
    cliente, directorio
):
    orden_id = _en_cola(cliente)
    f.ok(_elegir(cliente, orden_id, BATERIA_A))
    f.ok(_agregar(cliente, orden_id, FLEX))
    f.tomada(cliente, orden_id)
    f.ok(_iniciar(cliente, orden_id))
    reservas = {
        m.insumo_id: m.cantidad
        for m in _movimientos(directorio, orden_id)
        if m.tipo is TipoMovimientoInsumo.RESERVA
    }
    assert reservas[BATERIA_A] == Decimal("1")
    assert reservas[FLEX] == Decimal("1")


def test_uno_no_compatible_exige_motivo_y_queda_marcado(cliente):
    orden_id = _orden(cliente)
    respuesta = _agregar(cliente, orden_id, BATERIA_11)
    assert respuesta.status_code == 409
    assert (
        respuesta.json()["error"]["codigo"] == "MOTIVO_FUERA_DE_COMPATIBILIDAD"
    )
    orden = f.ok(
        _agregar(cliente, orden_id, BATERIA_11, motivo="Prueba de banco.")
    )
    (fila,) = _adicionales(orden)
    assert fila["fuera_de_compatibilidad"] is True
    assert fila["compatible_con_modelo"] is False
    assert fila["motivo"] == "Prueba de banco."


def test_no_se_repite_un_repuesto_ya_elegido(cliente):
    orden_id = _orden(cliente)
    f.ok(_elegir(cliente, orden_id, BATERIA_A))
    assert "ya esta entre las piezas" in f.conflicto(
        _agregar(cliente, orden_id, BATERIA_A)
    )
    f.ok(_agregar(cliente, orden_id, FLEX))
    assert "ya esta entre las piezas" in f.conflicto(
        _agregar(cliente, orden_id, FLEX)
    )


def test_recepcion_no_agrega_repuestos(cliente):
    orden_id = _orden(cliente)
    respuesta = _agregar(cliente, orden_id, FLEX, usuario=f.RECEPCION)
    # Modo demo: el caso de uso rechaza el rol (PIEZA_ELEGIR).
    assert respuesta.status_code in (403, 409)
    assert "PIEZA" in respuesta.text or "rol" in respuesta.text.lower()


def test_con_el_trabajo_iniciado_se_reserva_en_la_misma_operacion(
    cliente, directorio
):
    orden_id = _en_cola(cliente)
    f.ok(_elegir(cliente, orden_id, BATERIA_A))
    f.tomada(cliente, orden_id)
    orden = f.ok(_iniciar(cliente, orden_id))
    ejecucion = _ejecucion_activa(orden)
    antes = len(_movimientos(directorio, orden_id))
    orden = f.ok(_agregar(cliente, orden_id, FLEX))
    (reserva,) = _movimientos(directorio, orden_id)[antes:]
    assert (
        reserva.tipo,
        reserva.insumo_id,
        reserva.cantidad,
        reserva.ejecucion_id,
    ) == (TipoMovimientoInsumo.RESERVA, FLEX, Decimal("1"), ejecucion)
    assert orden["historial"][-1]["accion"] == "AGREGAR_PIEZA_RESERVADA"
    assert _reservado(directorio)[FLEX] == Decimal("1")
    # Sin una autorizacion nueva del cliente: el trabajo sigue en curso.
    assert f.detalle(orden, "DET-001")["estado"] == "EN_PROGRESO"

    # Quitarlo libera lo reservado, trazado a la Ejecucion.
    (fila,) = _adicionales(orden)
    orden = f.ok(_quitar(cliente, orden_id, fila["adicional"]))
    liberacion = _movimientos(directorio, orden_id)[-1]
    assert (
        liberacion.tipo,
        liberacion.insumo_id,
        liberacion.movimiento_origen_id,
    ) == (TipoMovimientoInsumo.LIBERACION_RESERVA, FLEX, reserva.id)
    assert _adicionales(orden) == []
    assert _reservado(directorio).get(FLEX, Decimal("0")) == Decimal("0")
    assert orden["historial"][-1]["accion"] == "QUITAR_PIEZA_RESERVADA"


def test_sin_disponible_con_el_trabajo_iniciado_no_cambia_nada(
    cliente, directorio
):
    orden_id = _en_cola(cliente)
    f.ok(_elegir(cliente, orden_id, BATERIA_A))
    f.tomada(cliente, orden_id)
    f.ok(_iniciar(cliente, orden_id))
    antes = f.archivo(directorio, orden_id)
    respuesta = _agregar(cliente, orden_id, FLEX, cantidad="5")
    assert respuesta.status_code == 409
    assert respuesta.json()["error"]["codigo"] == "RECURSO_NO_DISPONIBLE"
    assert f.archivo(directorio, orden_id) == antes


def test_un_agregado_consumido_no_se_quita(cliente, directorio):
    orden_id = _en_cola(cliente)
    f.ok(_elegir(cliente, orden_id, BATERIA_A))
    f.tomada(cliente, orden_id)
    orden = f.ok(_iniciar(cliente, orden_id))
    ejecucion = _ejecucion_activa(orden)
    orden = f.ok(_agregar(cliente, orden_id, FLEX))
    (fila,) = _adicionales(orden)
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/executions/{ejecucion}/interrupt",
            json={
                "usuario_id": f.TECNICO,
                "motivo": "Falta una herramienta.",
                "insumos_utilizados": [{"insumo_id": FLEX, "cantidad": "1"}],
            },
        )
    )
    antes = f.archivo(directorio, orden_id)
    assert "ya se consumio" in f.conflicto(
        _quitar(cliente, orden_id, fila["adicional"])
    )
    assert f.archivo(directorio, orden_id) == antes


def test_quitar_antes_de_iniciar_no_mueve_el_inventario(cliente, directorio):
    orden_id = _orden(cliente)
    orden = f.ok(_agregar(cliente, orden_id, FLEX))
    (fila,) = _adicionales(orden)
    orden = f.ok(_quitar(cliente, orden_id, fila["adicional"]))
    assert _adicionales(orden) == []
    assert _movimientos(directorio, orden_id) == []
    primera, retiro = f.detalle(orden, "DET-001")["piezas"]
    assert (retiro["causa"], retiro["insumo_id"], retiro["reemplaza_a"]) == (
        "QUITADA",
        None,
        primera["id"],
    )
    # Se puede volver a agregar.
    f.ok(_agregar(cliente, orden_id, FLEX))


def test_un_cambio_de_modelo_no_toca_los_agregados(cliente):
    orden_id = _orden(cliente)
    f.ok(_agregar(cliente, orden_id, FLEX))
    orden = f.ok(
        cliente.put(
            f"/api/orders/{orden_id}/equipment",
            json={
                "usuario_id": f.RECEPCION,
                "motivo": "Era otro modelo.",
                "equipo": {
                    "modelo_tecnico_id": "MOD-0003",
                    "falla_reportada": "No carga.",
                },
            },
        )
    )
    (fila,) = _adicionales(orden)
    assert fila["insumo_id"] == FLEX
    # Ya no figura como compatible: la pantalla lo avisa.
    assert fila["compatible_con_modelo"] is False


def test_el_catalogo_muestra_primero_lo_parametrizado(cliente):
    orden_id = _orden(cliente)
    filas = f.ok(
        cliente.get(
            f"/api/orders/{orden_id}/details/DET-001/pieces/catalog",
            params={"usuario_id": f.TECNICO},
        )
    )
    ids = [r["id"] for r in filas]
    # Las baterias (categoria del requisito) primero, compatibles antes.
    assert ids.index("INS-010") < ids.index(BATERIA_11) < ids.index(FLEX)
    por_id = {r["id"]: r for r in filas}
    assert por_id[BATERIA_11]["parametrizado"] is True
    assert por_id[BATERIA_11]["compatible_con_modelo"] is False
    assert por_id[FLEX]["parametrizado"] is False
    assert por_id[FLEX]["compatible_con_modelo"] is True
    buscados = f.ok(
        cliente.get(
            f"/api/orders/{orden_id}/details/DET-001/pieces/catalog",
            params={"texto": "flex"},
        )
    )
    assert [r["id"] for r in buscados] == [FLEX]


def test_la_parametrizacion_del_tipo_no_cambia(cliente):
    orden_id = _orden(cliente)
    antes = f.ok(cliente.get("/api/catalogs/repair-types"))
    f.ok(_agregar(cliente, orden_id, FLEX))
    assert f.ok(cliente.get("/api/catalogs/repair-types")) == antes


def test_un_agregado_que_dejo_de_ser_repuesto_no_se_reserva(
    cliente, directorio
):
    """DEC-AJ-53 y 54: si el Producto agregado deja de ser Repuesto, el
    trabajo no inicia hasta quitarlo (no se reserva ni falla en la base)."""
    import json

    from app.storage.json.base import escribir_json_atomico

    orden_id = _en_cola(cliente)
    f.ok(_elegir(cliente, orden_id, BATERIA_A))
    f.ok(_agregar(cliente, orden_id, FLEX))
    archivo = directorio / "catalogs" / "insumos.json"
    insumos = json.loads(archivo.read_text(encoding="utf-8"))
    for insumo in insumos:
        if insumo["id"] == FLEX:
            insumo["clase"] = "INSUMO"
    escribir_json_atomico(archivo, insumos)

    f.tomada(cliente, orden_id)
    respuesta = _iniciar(cliente, orden_id)
    assert respuesta.status_code == 409
    assert "ya no es un Repuesto: quitala" in respuesta.text
    assert _movimientos(directorio, orden_id) == []
