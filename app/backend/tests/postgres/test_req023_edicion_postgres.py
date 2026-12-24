"""REQ023 (DEC-AJ-99): edicion administrativa de una Orden entregada sobre
PostgreSQL (migraciones 20261221000100, 0200 y 0300).

- la edicion se guarda en una transaccion y se relee igual; la Orden sigue
  ENTREGADA y su cierre (``cerrada_en``) no cambia;
- trabajos, pagos, repuestos y la correccion de la entrega pasan los guardas
  de la base solo con el override de la transaccion;
- sin override, la base sigue rechazando cambios en una Orden cerrada;
- una operacion que falla no deja nada; la clave de idempotencia no repite.
"""

import psycopg
import pytest

pytest.importorskip("psycopg_pool")

from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures import iteracion1 as it  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api

URL = "/api/orders/{}/administrative-edit"


def _cuerpo(orden, *operaciones, usuario=f.ADMINISTRADOR, motivo=None):
    return {
        "usuario_id": usuario,
        "version_esperada": orden["version_edicion"],
        "motivo": motivo,
        "operaciones": [{"tipo": t, "datos": d} for t, d in operaciones],
    }


def _orden(cliente, orden_id):
    return f.ok(cliente.get(f"/api/orders/{orden_id}"))


def _cierre(url, orden_id):
    return _sql(
        url,
        "select cerrada_en, estado_workflow, posicion_proceso "
        "from rma.orden where codigo = %s",
        (orden_id,),
    )


def test_edicion_integral_se_guarda_y_se_relee(api, base):
    _, cliente = api
    orden_id = it.entregada(cliente)
    cierre = _cierre(base, orden_id)
    orden = _orden(cliente, orden_id)
    pago = orden["pagos"][0]
    efectiva = orden["created_at"]

    operaciones = (
        (
            "EDITAR_CLIENTE",
            {"nombre_apellido": "Ana Correcta", "telefono": "1155550000"},
        ),
        ("CORREGIR_INGRESO", {"falla_reportada": "No carga"}),
        ("ANULAR_PAGO", {"pago_id": pago["id"]}),
        ("REGISTRAR_PAGO", {"monto": pago["monto"], "metodo": pago["metodo"]}),
        ("REGISTRAR_TRABAJO_REALIZADO", {"tipo_reparacion_id": f.BATERIA}),
        (
            "REGISTRAR_REPUESTO",
            {
                "detalle_id": "DET-001",
                "insumo_id": f.INSUMO_BATERIA,
                "cantidad": "1",
            },
        ),
        ("CORREGIR_ENTREGA", {"fecha_efectiva": efectiva}),
    )
    editada = f.ok(
        cliente.post(
            URL.format(orden_id),
            json=_cuerpo(orden, *operaciones, usuario=f.RECEPCION),
        )
    )["orden"]

    leida = _orden(cliente, orden_id)
    assert leida["estado_workflow"] == "ENTREGADA"
    assert leida["cliente"]["nombre_apellido"] == "Ana Correcta"
    assert leida["equipo"]["falla_reportada"] == "No carga"
    assert len(editada["ediciones_administrativas"]) == 1
    (edicion,) = leida["ediciones_administrativas"]
    assert edicion["motivo"] is None
    assert edicion["cambios"]
    nuevo = leida["reparaciones_detail"][-1]
    assert nuevo["estado"] == "COMPLETO"
    assert nuevo["registrado_por_correccion"] == edicion["id"]
    assert _sql(
        base,
        "select m.tipo, m.ejecucion_id is null "
        "from rma.movimiento_inventario m "
        "join rma.orden o on o.id = m.orden_id where o.codigo = %s "
        "order by m.registrado_en desc, m.codigo desc limit 1",
        (orden_id,),
    ) == [("CONSUMO_POR_CORRECCION", True)]
    assert leida["correcciones_entrega"][0]["fecha_efectiva"]
    assert leida["entrega_registrada"] is not None
    # El cierre, el estado y la posicion no cambian (D2).
    assert _cierre(base, orden_id) == cierre
    # El libro concilia con el consumo por correccion.
    assert _sql(
        base,
        "select count(*) from rma.v_conciliacion_inventario "
        "where not concilia",
    ) == [(0,)]
    # Una segunda edicion, sobre la version releida.
    f.ok(
        cliente.post(
            URL.format(orden_id),
            json=_cuerpo(
                leida,
                ("ANULAR_TRABAJO", {"detalle_id": nuevo["id"]}),
                motivo="Cargado por error",
            ),
        )
    )
    final = _orden(cliente, orden_id)
    assert final["reparaciones_detail"][-1]["estado"] == "CANCELADO"
    assert len(final["ediciones_administrativas"]) == 2
    assert _cierre(base, orden_id) == cierre


def test_una_operacion_que_falla_no_deja_nada(api, base):
    _, cliente = api
    orden_id = it.entregada(cliente)
    orden = _orden(cliente, orden_id)
    f.conflicto(
        cliente.post(
            URL.format(orden_id),
            json=_cuerpo(
                orden,
                ("CORREGIR_INGRESO", {"falla_reportada": "No debe quedar"}),
                (
                    "REGISTRAR_REPUESTO",
                    {
                        "detalle_id": "DET-001",
                        "insumo_id": f.INSUMO_BATERIA,
                        "cantidad": "999",
                    },
                ),
            ),
        )
    )
    assert _orden(cliente, orden_id)["version_edicion"] == orden[
        "version_edicion"
    ]
    assert _sql(
        base, "select count(*) from rma.edicion_administrativa"
    ) == [(0,)]


def test_la_clave_de_idempotencia_no_repite(api, base):
    _, cliente = api
    orden_id = it.entregada(cliente)
    orden = _orden(cliente, orden_id)
    cuerpo = _cuerpo(orden, ("CORREGIR_INGRESO", {"falla_reportada": "Una"}))
    encabezado = {"Idempotency-Key": "edicion-req023-1"}
    primera = f.ok(
        cliente.post(URL.format(orden_id), json=cuerpo, headers=encabezado)
    )
    segunda = f.ok(
        cliente.post(URL.format(orden_id), json=cuerpo, headers=encabezado)
    )
    assert primera == segunda
    assert _sql(
        base, "select count(*) from rma.edicion_administrativa"
    ) == [(1,)]


def test_version_vieja_es_409(api, base):
    _, cliente = api
    orden_id = it.entregada(cliente)
    orden = _orden(cliente, orden_id)
    f.ok(
        cliente.post(
            URL.format(orden_id),
            json=_cuerpo(
                orden, ("CORREGIR_INGRESO", {"falla_reportada": "1"})
            ),
        )
    )
    f.conflicto(
        cliente.post(
            URL.format(orden_id),
            json=_cuerpo(
                orden, ("CORREGIR_INGRESO", {"falla_reportada": "2"})
            ),
        ),
        "ORDEN_MODIFICADA",
    )


def test_sin_override_la_base_rechaza_cambios_en_la_orden_cerrada(api, base):
    _, cliente = api
    orden_id = it.entregada(cliente)
    with psycopg.connect(base) as conexion:
        with pytest.raises(psycopg.errors.RestrictViolation):
            conexion.execute(
                "update rma.orden set falla_reportada = 'x' where codigo = %s",
                (orden_id,),
            )
        conexion.rollback()
        with pytest.raises(psycopg.errors.RestrictViolation):
            conexion.execute(
                "insert into rma.recepcion_nota (orden_id, texto, interna, "
                "usuario_id) select o.id, 'x', false, "
                "(select id from rma.usuario limit 1) "
                "from rma.orden o where o.codigo = %s",
                (orden_id,),
            )
        conexion.rollback()
        assert conexion.execute(
            "select rma.override_vigente(id) from rma.orden where codigo = %s",
            (orden_id,),
        ).fetchone() == (False,)


def test_contingencia_sigue_leyendo_y_rechaza_ediciones_nuevas(api, base):
    """16.13: la revision de contingencia (RMA_EDICION_ADMINISTRATIVA=false)
    lee todo lo registrado, sin revertir migraciones, y no edita."""
    from app.services.edicion_administrativa import (
        configurar_edicion_administrativa,
    )

    _, cliente = api
    orden_id = it.entregada(cliente)
    orden = _orden(cliente, orden_id)
    f.ok(
        cliente.post(
            URL.format(orden_id),
            json=_cuerpo(
                orden,
                (
                    "REGISTRAR_TRABAJO_REALIZADO",
                    {"tipo_reparacion_id": f.BATERIA},
                ),
                (
                    "REGISTRAR_REPUESTO",
                    {
                        "detalle_id": "DET-001",
                        "insumo_id": f.INSUMO_BATERIA,
                        "cantidad": "1",
                    },
                ),
            ),
        )
    )
    configurar_edicion_administrativa(False)
    try:
        leida = _orden(cliente, orden_id)
        assert leida["edicion_administrativa_disponible"] is False
        assert len(leida["ediciones_administrativas"]) == 1
        assert leida["reparaciones_detail"][-1]["registrado_por_correccion"]
        f.conflicto(
            cliente.post(
                URL.format(orden_id),
                json={
                    **_cuerpo(
                        orden, ("CORREGIR_INGRESO", {"falla_reportada": "x"})
                    ),
                    "version_esperada": "cualquiera",
                },
            ),
            "EDICION_DESACTIVADA",
        )
    finally:
        configurar_edicion_administrativa(True)
    assert _orden(cliente, orden_id)["edicion_administrativa_disponible"]


def test_dos_ediciones_seguidas_con_la_version_devuelta(api, base):
    """Hallazgo 1: la Orden que devuelve el guardado es la releida de la
    base; su version sirve para la edicion siguiente sin recargar."""
    _, cliente = api
    orden_id = it.entregada(cliente)
    orden = _orden(cliente, orden_id)
    primera = f.ok(
        cliente.post(
            URL.format(orden_id),
            json=_cuerpo(
                orden, ("CORREGIR_INGRESO", {"falla_reportada": "1"})
            ),
        )
    )
    assert primera["orden"]["version_edicion"] == _orden(cliente, orden_id)[
        "version_edicion"
    ]
    f.ok(
        cliente.post(
            URL.format(orden_id),
            json=_cuerpo(
                primera["orden"],
                ("CORREGIR_INGRESO", {"falla_reportada": "2"}),
            ),
        )
    )
    assert len(_orden(cliente, orden_id)["ediciones_administrativas"]) == 2


def test_p2_47_un_consumo_por_correccion_se_devuelve_en_otra_edicion(
    api, base
):
    """P2-47: la DEVOLUCION del libro (DEC-MI-10) referencia el
    CONSUMO_POR_CORRECCION, solo con el override de otra edicion; no supera
    lo consumido y el libro sigue conciliando."""
    _, cliente = api
    orden_id = it.entregada(cliente)
    repuesto = {
        "detalle_id": "DET-001",
        "insumo_id": f.INSUMO_BATERIA,
        "cantidad": "2",
    }
    f.ok(
        cliente.post(
            URL.format(orden_id),
            json=_cuerpo(
                _orden(cliente, orden_id), ("REGISTRAR_REPUESTO", repuesto)
            ),
        )
    )
    leida = _orden(cliente, orden_id)
    (consumo,) = [
        c
        for c in leida["consumos_insumo"]
        if c["tipo"] == "CONSUMO_POR_CORRECCION"
    ]
    f.ok(
        cliente.post(
            URL.format(orden_id),
            json=_cuerpo(
                leida,
                (
                    "DEVOLVER_REPUESTO",
                    {"consumo_id": consumo["id"], "cantidad": "1"},
                ),
            ),
        )
    )
    final = _orden(cliente, orden_id)
    (listado,) = [
        c for c in final["consumos_insumo"] if c["id"] == consumo["id"]
    ]
    assert listado["devuelto"] in ("1", "1.000", "1.0")
    assert final["estado_workflow"] == "ENTREGADA"
    assert _sql(
        base,
        "select d.tipo, o.tipo from rma.movimiento_inventario d "
        "join rma.movimiento_inventario o on o.id = d.movimiento_origen_id "
        "where o.codigo = %s",
        (consumo["id"],),
    ) == [("DEVOLUCION", "CONSUMO_POR_CORRECCION")]
    assert _sql(
        base,
        "select count(*) from rma.v_conciliacion_inventario "
        "where not concilia",
    ) == [(0,)]
    # Lo que queda por devolver es 1: pedir 2 se rechaza y no escribe.
    respuesta = cliente.post(
        URL.format(orden_id),
        json=_cuerpo(
            final,
            (
                "DEVOLVER_REPUESTO",
                {"consumo_id": consumo["id"], "cantidad": "2"},
            ),
        ),
    )
    assert respuesta.status_code in (409, 422)
    assert len(_orden(cliente, orden_id)["ediciones_administrativas"]) == 2
    # Sin override, la base no acepta la devolucion en la Orden cerrada.
    with psycopg.connect(base) as conexion:
        with pytest.raises(psycopg.errors.RestrictViolation):
            conexion.execute(
                "insert into rma.movimiento_inventario (codigo, tipo, "
                "insumo_id, orden_id, detalle_id, cantidad, "
                "movimiento_origen_id, usuario_id, accion_id) "
                "select 'MOV-P247', 'DEVOLUCION', m.insumo_id, m.orden_id, "
                "m.detalle_id, 1, m.id, m.usuario_id, m.accion_id "
                "from rma.movimiento_inventario m where m.codigo = %s",
                (consumo["id"],),
            )
