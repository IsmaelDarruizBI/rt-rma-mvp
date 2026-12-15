"""Entrega 3 de Recepcion, REQ020 (DEC-AJ-92), sobre PostgreSQL.

La auditoria existente de Productos y Categorias (``cambio_configuracion``)
se consulta junto al inventario, sin permiso de edicion, filtrada por
periodo, usuario y entidad. No se registra nada nuevo: es la misma
auditoria que ve Administracion.
"""

from datetime import UTC, date, datetime, timedelta

import pytest

pytest.importorskip("psycopg_pool")

from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres.test_requisitos_pieza_postgres import (  # noqa: E402
    _alta,
    admin,
    api,
    armar,
    base,
    corpus,
    plantilla,
)

__all__ = ["admin", "api", "armar", "base", "corpus", "plantilla"]


def _cambios(cliente, **params) -> list[dict]:
    return f.ok(cliente.get("/api/inventory/catalog-changes", params=params))


def test_la_auditoria_del_catalogo_se_consulta_desde_inventario(admin, base):
    _, cliente = admin
    categoria = _alta(
        cliente, "/api/admin/supply-categories", nombre="Pantallas E3"
    )["id"]

    cambios = _cambios(cliente)
    de_la_categoria = [c for c in cambios if c["clave"] == categoria]
    assert de_la_categoria
    assert {c["entidad"] for c in de_la_categoria} == {"CATEGORIA_INSUMO"}
    assert {c["usuario_id"] for c in de_la_categoria} == {f.ADMINISTRADOR}
    assert any(c["valor_nuevo"] == "Pantallas E3" for c in de_la_categoria)
    # La mas reciente primero.
    fechas = [c["fecha"] for c in cambios]
    assert fechas == sorted(fechas, reverse=True)

    hoy = date.today()
    assert _cambios(cliente, desde=(hoy + timedelta(days=2)).isoformat()) == []
    assert _cambios(cliente, usuario_id=f.RECEPCION) == [
        c for c in cambios if c["usuario_id"] == f.RECEPCION
    ]
    solo_categorias = _cambios(cliente, entidad="CATEGORIA_INSUMO")
    assert solo_categorias
    assert {c["entidad"] for c in solo_categorias} == {"CATEGORIA_INSUMO"}
    # Otra entidad de la configuracion no se expone por aca.
    assert _cambios(cliente, entidad="PERMISO") == []


def test_los_movimientos_cargan_solo_las_ordenes_del_periodo(admin, base):
    """Medicion de P-47: la vista global carga solo las Ordenes con algun
    movimiento en el periodo (el filtro de la base), completas; el
    resultado es el mismo que filtrando todas."""
    app, cliente = admin
    orden_id = f.definida(cliente, f.BATERIA)
    f.tomada(cliente, orden_id)
    f.ejecutar(cliente, orden_id)
    contexto = app.state.contexto
    ahora = datetime.now(UTC)
    antes = ahora - timedelta(days=400)
    with contexto.lectura():
        del_periodo = contexto.ordenes.listar_con_movimientos(
            desde=ahora - timedelta(days=1), hasta=ahora + timedelta(days=1)
        )
        viejas = contexto.ordenes.listar_con_movimientos(
            desde=antes, hasta=antes + timedelta(days=1)
        )
        otro_insumo = contexto.ordenes.listar_con_movimientos(
            f.INSUMO_PANTALLA, desde=ahora - timedelta(days=1)
        )
        todas = contexto.ordenes.listar_con_movimientos()
    assert [o.id for o in del_periodo] == [orden_id]
    assert del_periodo == todas
    assert del_periodo[0].movimientos_insumo
    assert viejas == []
    assert otro_insumo == []

    hoy = date.today().isoformat()
    ayer = (date.today() - timedelta(days=1)).isoformat()
    de_hoy = f.ok(
        cliente.get(
            "/api/inventory/movements", params={"desde": ayer, "hasta": hoy}
        )
    )
    assert {m["orden_id"] for m in de_hoy if m["origen"] == "ORDEN"} == {
        orden_id
    }
    hace_un_anio = (date.today() - timedelta(days=400)).isoformat()
    sin_nada = f.ok(
        cliente.get(
            "/api/inventory/movements",
            params={"desde": hace_un_anio, "hasta": hace_un_anio},
        )
    )
    assert sin_nada == []
