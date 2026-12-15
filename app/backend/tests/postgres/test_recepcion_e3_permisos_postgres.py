"""Entrega 3 de Recepcion, REQ020 (DEC-AJ-92): la auditoria del catalogo
con sesion real (JWT) sobre PostgreSQL.

PO, 15/12/2026: cada entidad se ve con su permiso de consulta y cada dato
economico con el permiso de consulta existente de su tipo de precio, sin
ampliar ninguno. El precio de venta del Producto es el que ya muestra el
listado de Productos (``INSUMO_CONSULTAR``); los costos de compra no pasan
por esta auditoria (se consultan en Compras, ``COMPRAS_CONSULTAR``).
"""

import pytest

pytest.importorskip("psycopg_pool")

from tests.fixtures.api_salidas import (  # noqa: E402
    ADMINISTRADOR,
    RECEPCION,
    TECNICO,
)
from tests.postgres.test_permisos_operativos_postgres import (  # noqa: E402
    _configurar,
    api,
    base,
    plantilla,
)

__all__ = ["api", "base", "plantilla"]

pytestmark = pytest.mark.postgres


def _cambios(cliente, cabeceras) -> list[dict]:
    respuesta = cliente.get(
        "/api/inventory/catalog-changes", headers=cabeceras
    )
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def test_cada_rol_ve_la_auditoria_y_el_precio_que_ya_puede_consultar(api):
    cliente, sesion = api
    admin = sesion(ADMINISTRADOR)
    categoria = cliente.post(
        "/api/admin/supply-categories",
        json={"usuario_id": ADMINISTRADOR, "nombre": "Pantallas E3"},
        headers=admin,
    )
    assert categoria.status_code == 200, categoria.text
    alta = {
        "usuario_id": ADMINISTRADOR,
        "nombre": "Pantalla E3",
        "unidad": "unidad",
        "categoria_id": categoria.json()["id"],
        "precio": "1500",
    }
    creado = cliente.post("/api/admin/supplies", json=alta, headers=admin)
    assert creado.status_code == 200, creado.text
    clave = creado.json()["id"]
    editado = cliente.put(
        f"/api/admin/supplies/{clave}",
        json={**alta, "precio": "1800"},
        headers=admin,
    )
    assert editado.status_code == 200, editado.text

    def del_producto(cambios):
        return {
            (c["campo"], c["valor_anterior"], c["valor_nuevo"])
            for c in cambios
            if c["clave"] == clave
        }

    # Administracion: todo, con el historial del precio de venta.
    de_admin = _cambios(cliente, admin)
    assert any(
        campo == "precio"
        and anterior is not None
        and float(anterior) == 1500
        and float(nuevo) == 1800
        for campo, anterior, nuevo in del_producto(de_admin)
    )
    assert {c["entidad"] for c in de_admin} >= {"INSUMO", "CATEGORIA_INSUMO"}

    # Recepcion (por defecto consulta Productos, no Categorias): ve los
    # Productos con su precio de venta, que ya ve en el listado; no ve la
    # auditoria de las Categorias.
    recepcion = sesion(RECEPCION)
    listado = cliente.get("/api/admin/supplies", headers=recepcion)
    assert listado.status_code == 200
    assert any(
        i["id"] == clave and i["precio"] is not None
        for i in listado.json()["insumos"]
    )
    de_recepcion = _cambios(cliente, recepcion)
    assert {c["entidad"] for c in de_recepcion} == {"INSUMO"}
    assert any(campo == "precio" for campo, _, _ in del_producto(de_recepcion))

    # Sin la consulta de Productos (se quita primero la creacion, que la
    # requiere), Recepcion deja de ver los Productos y su precio; con la de
    # Categorias, ve solo las Categorias. No se amplia ningun permiso.
    for codigo in ("INSUMO_CREAR", "INSUMO_CONSULTAR"):
        quitado = _configurar(
            cliente, sesion, codigo, ["ADMINISTRADOR", "COORDINADOR_RMA"]
        )
        assert quitado.status_code == 200, quitado.text
    sin_productos = cliente.get(
        "/api/inventory/catalog-changes", headers=recepcion
    )
    assert sin_productos.status_code == 403
    dado = _configurar(
        cliente,
        sesion,
        "CATEGORIA_INSUMO_CONSULTAR",
        ["ADMINISTRADOR", "RECEPCION"],
    )
    assert dado.status_code == 200, dado.text
    solo_categorias = _cambios(cliente, recepcion)
    assert solo_categorias
    assert {c["entidad"] for c in solo_categorias} == {"CATEGORIA_INSUMO"}

    # El Tecnico no consulta ninguna de las tres: 403.
    tecnico = cliente.get(
        "/api/inventory/catalog-changes", headers=sesion(TECNICO)
    )
    assert tecnico.status_code == 403
