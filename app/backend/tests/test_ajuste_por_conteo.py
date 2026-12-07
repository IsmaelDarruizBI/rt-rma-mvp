"""DEC-AJ-73: ajuste de inventario por la cantidad fisica contada.

El usuario informa lo que conto (``stock_contado``) y el fisico que vio
(``stock_fisico_esperado``); la diferencia se calcula con el producto
bloqueado. Mismas reglas que el ajuste por diferencia (motivo, no negativo,
no por debajo de lo reservado, reservas intactas, reintentos), con
confirmacion siempre, rechazo sin diferencia y ``STOCK_CAMBIADO`` si el
fisico cambio. Solo productos sin lote ni serie. Catalogos en ``tmp_path``.
"""

import json
from decimal import Decimal

from tests.fixtures.api_salidas import (
    ADMINISTRADOR,
    COORDINADOR,
    INSUMO_BATERIA,
    INSUMO_PANTALLA,
    RECEPCION,
    TECNICO,
    archivo,
    conflicto,
    ok,
    stock,
)
from tests.test_inventario_operativo import (
    _ajuste,
    _cliente,
    _con_reserva,
    _detalle,
    _situacion,
)


def _conteo(
    cliente,
    contado,
    esperado,
    insumo_id=INSUMO_BATERIA,
    **extra,
):
    cuerpo = {
        "usuario_id": ADMINISTRADOR,
        "stock_contado": contado,
        "stock_fisico_esperado": esperado,
        "motivo": "Conteo fisico",
        "confirmado": True,
    }
    cuerpo.update(extra)
    return cliente.post(
        f"/api/inventory/{insumo_id}/adjustments",
        json=cuerpo,
    )


def _otros_productos(cliente):
    return {
        i["id"]: (i["stock_fisico"], i["reservado"])
        for i in ok(cliente.get("/api/inventory"))
        if i["id"] != INSUMO_BATERIA
    }


def test_el_ejemplo_aprobado_con_reservas(tmp_path):
    """Fisico 15, reservado 3, contado 12: un ajuste negativo de 3; el
    fisico queda en 12, el reservado en 3 y el disponible en 9."""
    with _cliente(tmp_path, stock_bateria="15", por_detalle="3") as cliente:
        orden_id = _con_reserva(cliente)
        orden_antes = archivo(tmp_path, orden_id)
        otros = _otros_productos(cliente)
        assert _situacion(cliente)["reservado"] == "3"

        r = ok(
            _conteo(cliente, "12", "15", observacion="Faltan en el estante B")
        )

        movimiento = r["movimiento"]
        assert (movimiento["tipo"], movimiento["cantidad"]) == (
            "AJUSTE_NEGATIVO",
            "3",
        )
        assert (
            movimiento["stock_anterior"],
            movimiento["stock_resultante"],
        ) == (
            "15",
            "12",
        )
        assert movimiento["usuario_id"] == ADMINISTRADOR
        assert movimiento["observacion"] == "Conteo fisico"
        assert movimiento["observaciones"] == "Faltan en el estante B"
        assert (
            r["insumo"]["stock_fisico"],
            r["insumo"]["reservado"],
            r["insumo"]["disponible"],
        ) == ("12", "3", "9")
        # Las reservas y los demas productos no cambian.
        assert archivo(tmp_path, orden_id) == orden_antes
        assert _otros_productos(cliente) == otros
        # El historial del producto lo muestra, con las observaciones.
        ultimo = _detalle(cliente)["movimientos"][-1]
        assert ultimo["id"] == movimiento["id"]
        assert ultimo["observaciones"] == "Faltan en el estante B"


def test_ajuste_positivo_tambien_exige_confirmacion(tmp_path):
    with _cliente(tmp_path, stock_bateria="10") as cliente:
        mensaje = conflicto(
            _conteo(cliente, "14", "10", confirmado=False),
            "CONFIRMACION_REQUERIDA",
        )
        assert "de 10 a 14 (diferencia +4)" in mensaje
        assert stock(tmp_path) == Decimal("10")
        movimiento = ok(_conteo(cliente, "14", "10"))["movimiento"]
        assert (movimiento["tipo"], movimiento["cantidad"]) == (
            "AJUSTE_POSITIVO",
            "4",
        )
        assert stock(tmp_path) == Decimal("14")


def test_sin_diferencia_no_hay_movimiento(tmp_path):
    with _cliente(tmp_path, stock_bateria="10") as cliente:
        mensaje = conflicto(
            _conteo(cliente, "10", "10"), "PRECONDICION_INVALIDA"
        )
        assert "no hay diferencia" in mensaje
        assert _detalle(cliente)["movimientos"] == []


def test_stock_cambiado_devuelve_los_valores_y_no_ajusta(tmp_path):
    with _cliente(tmp_path, stock_bateria="15", por_detalle="3") as cliente:
        _con_reserva(cliente)
        # Otro usuario ajusto mientras este contaba: el fisico es 14.
        ok(_ajuste(cliente, "-1", confirmado=True, usuario_id=COORDINADOR))

        respuesta = _conteo(cliente, "12", "15")
        assert respuesta.status_code == 409
        error = respuesta.json()["error"]
        assert error["codigo"] == "STOCK_CAMBIADO"
        assert "era 15 y ahora es 14" in error["mensaje"]
        assert error["datos"] == {
            "insumo_id": INSUMO_BATERIA,
            "stock_fisico": "14",
            "reservado": "3",
            "disponible": "11",
        }
        assert stock(tmp_path) == Decimal("14")
        # Nunca se aplica solo: una nueva confirmacion, con el fisico nuevo,
        # es otra operacion y ajusta desde 14.
        movimiento = ok(_conteo(cliente, "12", "14"))["movimiento"]
        assert movimiento["cantidad"] == "2"
        assert stock(tmp_path) == Decimal("12")


def test_no_por_debajo_de_lo_reservado_ni_negativo(tmp_path):
    with _cliente(tmp_path, stock_bateria="8", por_detalle="5") as cliente:
        _con_reserva(cliente)
        mensaje = conflicto(
            _conteo(cliente, "4", "8"), "PRECONDICION_INVALIDA"
        )
        assert "por debajo de lo reservado (5 por " in mensaje
        assert stock(tmp_path) == Decimal("8")
        assert _conteo(cliente, "-1", "8").status_code == 422
        # Igual a lo reservado si: el disponible queda en cero.
        ok(_conteo(cliente, "5", "8"))
        assert _situacion(cliente)["disponible"] == "0"


def test_modalidades_ambiguas_o_incompletas(tmp_path):
    with _cliente(tmp_path, stock_bateria="10") as cliente:
        base = f"/api/inventory/{INSUMO_BATERIA}/adjustments"
        cuerpos = [
            # Las dos modalidades a la vez.
            {
                "diferencia": "-1",
                "stock_contado": "9",
                "stock_fisico_esperado": "10",
            },
            # Ninguna.
            {},
            # Contado sin el fisico esperado.
            {"stock_contado": "9"},
            # Esperado sin contado.
            {"diferencia": "1", "stock_fisico_esperado": "10"},
            # Contado con lote.
            {
                "stock_contado": "9",
                "stock_fisico_esperado": "10",
                "lote_id": "L-1",
            },
        ]
        for extra in cuerpos:
            cuerpo = {
                "usuario_id": ADMINISTRADOR,
                "motivo": "Conteo",
                "confirmado": True,
                **extra,
            }
            assert cliente.post(base, json=cuerpo).status_code == 422, extra
        assert stock(tmp_path) == Decimal("10")
        # Sin motivo tampoco.
        assert _conteo(cliente, "9", "10", motivo="").status_code == 422


def test_solo_productos_sin_lote(tmp_path):
    with _cliente(tmp_path, stock_bateria="10") as cliente:
        catalogos = tmp_path / "catalogs" / "insumos.json"
        insumos = json.loads(catalogos.read_text("utf-8"))
        for insumo in insumos:
            if insumo["id"] == INSUMO_PANTALLA:
                insumo["control"] = "LOTE"
        catalogos.write_text(json.dumps(insumos), "utf-8")
        mensaje = conflicto(
            _conteo(cliente, "3", "5", insumo_id=INSUMO_PANTALLA),
            "PRECONDICION_INVALIDA",
        )
        assert "se controla por lote o serie" in mensaje


def test_permisos_existentes(tmp_path):
    with _cliente(tmp_path, stock_bateria="10") as cliente:
        for usuario in (TECNICO, RECEPCION):
            conflicto(_conteo(cliente, "9", "10", usuario_id=usuario))
        ok(_conteo(cliente, "9", "10", usuario_id=COORDINADOR))
        assert stock(tmp_path) == Decimal("9")


def test_un_reintento_con_el_mismo_operacion_id_no_duplica(tmp_path):
    """Con PostgreSQL, la clave de idempotencia ademas devuelve la misma
    respuesta (tests/postgres/test_ajuste_por_conteo_postgres.py)."""
    with _cliente(tmp_path, stock_bateria="10") as cliente:
        ok(_conteo(cliente, "6", "10", operacion_id="op-conteo"))
        mensaje = conflicto(
            _conteo(cliente, "6", "10", operacion_id="op-conteo")
        )
        assert "no se aplica dos veces" in mensaje
        assert stock(tmp_path) == Decimal("6")
        assert len(_detalle(cliente)["movimientos"]) == 1


def test_el_ajuste_por_diferencia_sigue_igual(tmp_path):
    """Compatibilidad: los consumidores actuales siguen enviando la
    diferencia, sin los campos nuevos."""
    with _cliente(tmp_path, stock_bateria="10") as cliente:
        movimiento = ok(_ajuste(cliente, "-2", confirmado=True))["movimiento"]
        assert movimiento["cantidad"] == "2"
        assert movimiento["observaciones"] is None
        assert "distinta de cero" in conflicto(_ajuste(cliente, "0"))


def test_escala_motivo_y_reservas_antes_de_confirmar(tmp_path):
    """Revision independiente, menores 2 y 4."""
    with _cliente(tmp_path, stock_bateria="8", por_detalle="5") as cliente:
        _con_reserva(cliente)
        # Mas de 3 decimales: 422, como la base (numeric(12,3)).
        assert _conteo(cliente, "7.0004", "8").status_code == 422
        assert _conteo(cliente, "7", "8.0004").status_code == 422
        # Por debajo de lo reservado, sin confirmar: el rechazo por las
        # reservas, no el pedido de confirmacion.
        mensaje = conflicto(
            _conteo(cliente, "4", "8", confirmado=False),
            "PRECONDICION_INVALIDA",
        )
        assert "por debajo de lo reservado" in mensaje
        # Un motivo de espacios se rechaza antes de mirar el stock.
        mensaje = conflicto(
            _conteo(cliente, "6", "99", motivo="   "), "PRECONDICION_INVALIDA"
        )
        assert "exige un motivo" in mensaje
        assert stock(tmp_path) == Decimal("8")
