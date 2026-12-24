"""Ajustes del UAT, entrega 1, sobre PostgreSQL.

- Migracion ``20261209000100``: ACC-REP-087 (datos del cliente) tiene su
  equivalencia en el libro de eventos (EV-REP-050).
- REQ005: editar el cliente cambia el registro; en una Orden cerrada solo
  agrega el evento, sin tocar su copia. Reutilizarlo no borra email ni DNI.
- REQ001 y REQ011: se guardan y se releen.
"""

from decimal import Decimal

import pytest

pytest.importorskip("psycopg_pool")

from tests import test_uat_entrega1 as e1  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api


def _registro(base, cliente_id):
    return _sql(
        base,
        "select c.nombre, c.telefono, c.email, d.numero_normalizado "
        "from rma.cliente c left join rma.documento_cliente d "
        "on d.cliente_id = c.id and d.vigente_hasta is null "
        "where c.codigo = %s",
        (cliente_id,),
    )


def _leer(cliente, orden_id):
    return f.ok(cliente.get(f"/api/orders/{orden_id}"))


def _eventos(base, orden_id):
    return _sql(
        base,
        "select t.codigo, u.codigo from rma.evento_negocio e "
        "join rma.tipo_evento t on t.id = e.tipo_evento_id "
        "join rma.orden o on o.id = e.orden_id "
        "left join rma.usuario u on u.id = e.usuario_id "
        "where o.codigo = %s and t.codigo = 'EV-REP-050'",
        (orden_id,),
    )


def test_editar_cliente_en_orden_abierta(api, base):
    _, cliente = api
    orden = f.ok(e1.alta(cliente))
    f.ok(e1.editar(cliente, orden["id"]))

    leida = _leer(cliente, orden["id"])
    assert leida["cliente"]["telefono"] == "341-9"
    assert leida["cliente"]["dni"] == e1.DNI
    assert leida["historial"][-1]["referencia_id"] == "ACC-REP-087"
    assert _eventos(base, orden["id"]) == [("EV-REP-050", f.RECEPCION)]
    assert _registro(base, orden["cliente"]["id"]) == [
        ("Ana Corregida", "341-9", "ana@example.com", e1.DNI)
    ]


def test_editar_cliente_en_orden_cerrada_no_cambia_su_copia(api, base):
    _, cliente = api
    orden = f.ok(e1.alta(cliente))
    f.ok(f.cancelar_orden(cliente, orden["id"]))
    from tests.fixtures.custodia import no_recibido

    cerrada = f.ok(no_recibido(cliente, orden["id"]))
    assert cerrada["cerrada"] is True

    f.ok(e1.editar(cliente, orden["id"]))

    leida = _leer(cliente, orden["id"])
    assert leida["cerrada"] is True
    assert leida["cliente"]["nombre_apellido"] == "Ana"
    assert leida["cliente"]["telefono"] == "341-1"
    assert leida["historial"][-1]["referencia_id"] == "ACC-REP-087"
    assert leida["historial"][-1]["usuario_id"] == f.RECEPCION
    assert _eventos(base, orden["id"]) == [("EV-REP-050", f.RECEPCION)]
    assert _registro(base, orden["cliente"]["id"]) == [
        ("Ana Corregida", "341-9", "ana@example.com", e1.DNI)
    ]
    vigente = f.ok(cliente.get(
        f"/api/orders/{orden['id']}/client",
        params={"usuario_id": f.RECEPCION},
        headers={"X-Usuario-Id": f.RECEPCION},
    ))
    assert vigente["telefono"] == "341-9"
    f.ok(e1.editar(cliente, orden["id"]))  # sin cambios: nada nuevo
    assert len(_eventos(base, orden["id"])) == 1


def test_una_orden_vieja_no_pisa_los_datos_editados(api, base):
    """Otra Orden abierta del mismo cliente conserva su copia: guardarla por
    otro motivo no devuelve el registro a los datos anteriores."""
    _, cliente = api
    primera = f.ok(e1.alta(cliente))
    segunda = f.ok(e1.alta(cliente, id=primera["cliente"]["id"]))
    f.ok(e1.editar(cliente, segunda["id"]))

    f.agregar(cliente, primera["id"])
    f.ok(f.cancelar_orden(cliente, primera["id"]))

    assert _registro(base, primera["cliente"]["id"]) == [
        ("Ana Corregida", "341-9", "ana@example.com", e1.DNI)
    ]


def test_reutilizar_sin_email_ni_dni_no_los_borra(api, base):
    _, cliente = api
    primera = f.ok(e1.alta(cliente, email="ana@example.com"))
    cliente_id = primera["cliente"]["id"]

    f.ok(e1.alta(cliente, id=cliente_id))
    f.ok(e1.alta(cliente, id=cliente_id, dni=None))

    assert _registro(base, cliente_id) == [
        ("Ana", "341-1", "ana@example.com", e1.DNI)
    ]


def test_anular_queda_abierta_y_se_cierra_al_devolver(api, base):
    _, cliente = api
    orden_id = f.definida(cliente, f.BATERIA)
    f.tomada(cliente, orden_id)
    pago = e1.pagar(cliente, orden_id, "1000")["pagos"][-1]["id"]

    f.ok(e1.anular(cliente, orden_id))
    leida = _leer(cliente, orden_id)
    assert leida["estado_workflow"] == "CANCELADA"
    assert leida["cerrada"] is False and leida["toma_activa"] is None
    assert leida["reparaciones_detail"][0]["cancelacion"]["origen"] == (
        "DESISTIMIENTO_CLIENTE"
    )
    f.ok(f.devolver(cliente, orden_id))
    assert e1.reintegrar(cliente, orden_id, pago, "1000")["cerrada"] is True
    leida = _leer(cliente, orden_id)
    assert leida["cerrada"] is True and len(leida["pagos"]) == 1
    assert any(
        p["accion"] == "CANCELAR_ORDEN_CLIENTE" for p in leida["historial"]
    )


@pytest.mark.usefixtures("autorizacion_anterior_a_dec_aj_98")
def test_modificar_el_precio_se_guarda(api, base):
    _, cliente = api
    orden_id = f.definida(cliente, f.BATERIA)
    f.ok(e1.precio(cliente, orden_id, "90000", canal="WHATSAPP"))
    trabajo = _leer(cliente, orden_id)["reparaciones_detail"][0]
    assert Decimal(trabajo["precio"]) == Decimal("90000")
    assert trabajo["estado_autorizacion"] == "AUTORIZADO"

    f.ok(e1.precio(cliente, orden_id, "95000"))
    trabajo = _leer(cliente, orden_id)["reparaciones_detail"][0]
    assert trabajo["estado_autorizacion"] == "PENDIENTE"
    f.autorizar_todo(cliente, orden_id)
    f.tomada(cliente, orden_id)
    f.iniciar(cliente, orden_id)
    f.ok(e1.precio(cliente, orden_id, "70000"))
    leida = _leer(cliente, orden_id)
    assert Decimal(leida["resumen"]["total"]) == Decimal("70000")
    assert leida["reparaciones_detail"][0]["estado"] == "EN_PROGRESO"
    f.ok(e1.precio(cliente, orden_id, "70000", canal="WHATSAPP"))
    trabajo = _leer(cliente, orden_id)["reparaciones_detail"][0]
    assert trabajo["estado_autorizacion"] == "AUTORIZADO"
