"""Entrega 3 de Recepcion, REQ020 (DEC-AJ-92): vista global de los
movimientos de inventario y de los cambios del catalogo.

Reutiliza el libro de movimientos y la auditoria existentes: solo se
agregan filtros (usuario y periodo) y la consulta de la auditoria de
Productos, Categorias y Marcas sin permiso de edicion. En JSON no hay
auditoria de configuracion (la de PostgreSQL esta en
``tests/postgres/test_recepcion_e3_inventario_postgres.py``).
"""

from datetime import date, timedelta

import pytest

from tests.fixtures.api_salidas import (
    ADMINISTRADOR,
    COORDINADOR,
    INSUMO_BATERIA,
    INSUMO_PANTALLA,
    cliente_http,
    ok,
)


@pytest.fixture
def cliente(tmp_path):
    with cliente_http(tmp_path, stock="8") as test_client:
        yield test_client


def _ingreso(cliente, usuario, insumo_id=INSUMO_BATERIA):
    return ok(
        cliente.post(
            f"/api/inventory/{insumo_id}/receipts",
            json={
                "usuario_id": usuario,
                "cantidad": "1",
                "motivo": "Compra al proveedor",
            },
        )
    )


def _movimientos(cliente, **params) -> list[dict]:
    return ok(cliente.get("/api/inventory/movements", params=params))


def test_filtra_por_usuario_y_periodo(cliente):
    _ingreso(cliente, COORDINADOR)
    _ingreso(cliente, ADMINISTRADOR, insumo_id=INSUMO_PANTALLA)

    todos = _movimientos(cliente)
    assert {m["usuario_id"] for m in todos} >= {COORDINADOR, ADMINISTRADOR}
    del_coordinador = _movimientos(cliente, usuario_id=COORDINADOR)
    assert del_coordinador
    assert {m["usuario_id"] for m in del_coordinador} == {COORDINADOR}
    # Cada ingreso conserva el stock anterior y el resultante, y el motivo.
    ingreso = del_coordinador[-1]
    assert ingreso["stock_anterior"] is not None
    assert ingreso["stock_resultante"] is not None
    assert ingreso["observacion"] == "Compra al proveedor"

    hoy = date.today()
    # Los dias se cuentan en la zona del negocio: un margen de un dia.
    recientes = _movimientos(
        cliente,
        desde=(hoy - timedelta(days=1)).isoformat(),
        hasta=(hoy + timedelta(days=1)).isoformat(),
    )
    assert len(recientes) == len(todos)
    futuros = _movimientos(
        cliente, desde=(hoy + timedelta(days=2)).isoformat()
    )
    assert futuros == []
    viejos = _movimientos(cliente, hasta=(hoy - timedelta(days=2)).isoformat())
    assert viejos == []
    # Combinado con los filtros que ya existian.
    combinados = _movimientos(
        cliente,
        usuario_id=ADMINISTRADOR,
        insumo_id=INSUMO_PANTALLA,
        tipo="INGRESO",
    )
    assert [m["insumo_id"] for m in combinados] == [INSUMO_PANTALLA]


def test_una_fecha_invalida_se_rechaza(cliente):
    respuesta = cliente.get(
        "/api/inventory/movements", params={"desde": "ayer"}
    )
    assert respuesta.status_code == 422


def test_los_cambios_del_catalogo_sin_postgres_estan_vacios(cliente):
    assert ok(cliente.get("/api/inventory/catalog-changes")) == []
    # Solo Productos, Categorias y Marcas: otra entidad no se expone.
    assert (
        ok(
            cliente.get(
                "/api/inventory/catalog-changes",
                params={"entidad": "PERMISO"},
            )
        )
        == []
    )


def test_la_auditoria_se_filtra_por_entidad_visible_y_oculta_el_precio():
    """Revision E3, hallazgo 4, y decision del PO del 15/12: cada entidad
    con su permiso de consulta y cada dato economico con el de su tipo de
    precio. Un repositorio de auditoria en memoria (sin PostgreSQL)."""
    from datetime import UTC, datetime
    from types import SimpleNamespace
    from zoneinfo import ZoneInfo

    from app.application import cambios_de_catalogo_inventario
    from app.domain.models import CambioConfiguracion, EntidadConfiguracion

    E = EntidadConfiguracion
    fecha = datetime(2026, 12, 1, 12, tzinfo=UTC)
    auditoria = [
        CambioConfiguracion(
            entidad=entidad,
            clave=clave,
            campo=campo,
            valor_nuevo="x",
            usuario_id=ADMINISTRADOR,
            fecha=fecha,
        )
        for entidad, clave, campo in (
            (E.INSUMO, "INS-001", "nombre"),
            (E.INSUMO, "INS-001", "precio"),
            (E.CATEGORIA_INSUMO, "CAT-001", "nombre"),
            (E.FABRICANTE_REPUESTO, "FAB-001", "nombre"),
        )
    ]
    configuracion = SimpleNamespace(
        listar_cambios=lambda entidad, clave=None: [
            c for c in auditoria if c.entidad is entidad
        ]
    )
    contexto = SimpleNamespace(
        configuracion=configuracion,
        zona_horaria=ZoneInfo("America/Argentina/Cordoba"),
    )

    def ver(**opciones):
        return {
            (c.entidad, c.campo)
            for c in cambios_de_catalogo_inventario(contexto, **opciones)
        }

    assert len(ver()) == 4
    assert ver(entidades_visibles=(E.CATEGORIA_INSUMO,)) == {
        (E.CATEGORIA_INSUMO, "nombre")
    }
    assert ver(entidades_visibles=()) == set()
    oculto = frozenset({(E.INSUMO, "precio")})
    assert (E.INSUMO, "precio") not in ver(campos_ocultos=oculto)
    assert (E.INSUMO, "nombre") in ver(campos_ocultos=oculto)


def test_el_precio_de_venta_se_ve_con_la_consulta_de_productos():
    """PO, 15/12: el precio de venta del Producto, con el permiso que ya lo
    muestra en el listado de Productos; ningun costo de compra pasa por la
    auditoria del catalogo (esos se consultan en Compras)."""
    from app.api.inventario import CAMPOS_ECONOMICOS
    from app.domain.models import EntidadConfiguracion
    from app.services import permisos
    from app.services.operativa import CAMPOS_INSUMO

    assert CAMPOS_ECONOMICOS == {
        (EntidadConfiguracion.INSUMO, "precio"): permisos.INSUMOS.consultar
    }
    assert not [campo for campo in CAMPOS_INSUMO if "costo" in campo]


def test_las_ordenes_con_movimientos_se_filtran_por_periodo():
    """El criterio compartido por JSON y PostgreSQL (``movimiento_en``)."""
    from datetime import UTC, datetime
    from decimal import Decimal

    from app.domain.models import MovimientoInsumo, TipoMovimientoInsumo
    from app.repositories.ordenes import movimiento_en

    fecha = datetime(2026, 12, 15, 3, 0, tzinfo=UTC)
    movimiento = MovimientoInsumo(
        id="MOV-1",
        tipo=TipoMovimientoInsumo.CONSUMO,
        insumo_id=INSUMO_BATERIA,
        reparacion_detail_id="DET-001",
        cantidad=Decimal(1),
        fecha=fecha,
    )
    hora = timedelta(hours=1)
    assert movimiento_en(movimiento, None, None, None)
    assert movimiento_en(movimiento, INSUMO_BATERIA, fecha, fecha + hora)
    assert not movimiento_en(movimiento, INSUMO_PANTALLA, None, None)
    assert not movimiento_en(movimiento, None, fecha + hora, None)
    # ``hasta`` excluido.
    assert not movimiento_en(movimiento, None, None, fecha)
