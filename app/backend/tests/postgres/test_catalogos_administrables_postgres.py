"""VAL-11 (DEC-AJ-22) sobre PostgreSQL: migracion ``20261124001000``.

- Mesas de trabajo: alta con codigo ``EST-NNN`` de la base, edicion y
  vigencia, con auditoria; permisos por operacion.
- Eliminacion segura: sin relaciones se elimina (y queda en la auditoria);
  con relaciones o historial se rechaza diciendo cuales (se desactiva). La
  base no deja borrar por fuera de ``rma.eliminar_de_catalogo``.
- Permisos por operacion: Recepcion crea tipos, insumos y mesas, pero no
  los edita ni los elimina.
"""

from dataclasses import replace

import pytest

pytest.importorskip("psycopg_pool")

import psycopg  # noqa: E402

from app.storage.postgres.catalogos import (  # noqa: E402
    PostgresCatalogosRepository,
)
from app.storage.postgres.configuracion import (  # noqa: E402
    PostgresConfiguracionRepository,
)
from app.storage.postgres.operativa import (  # noqa: E402
    PostgresConfiguracionOperativa,
)
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.datos_anteriores import SIN_CATEGORIA, variante  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api

pytestmark = pytest.mark.postgres


@pytest.fixture
def admin(api):
    app, cliente = api
    contexto = app.state.contexto
    unidad = contexto.unidad_de_trabajo
    app.state.contexto = replace(
        contexto,
        catalogos=PostgresCatalogosRepository(unidad),
        configuracion=PostgresConfiguracionRepository(unidad),
        operativa=PostgresConfiguracionOperativa(unidad),
    )
    return cliente


def _relaciones(cliente, segmento, codigo):
    return f.ok(
        cliente.get(f"/api/admin/catalog-items/{segmento}/{codigo}/relations")
    )


def _eliminar(cliente, segmento, codigo, usuario=f.ADMINISTRADOR):
    return cliente.delete(
        f"/api/admin/catalog-items/{segmento}/{codigo}",
        params={"usuario_id": usuario},
    )


def _auditoria(base, entidad, clave):
    return _sql(
        base,
        "select campo, valor_anterior, valor_nuevo from "
        "rma.cambio_configuracion where entidad = %s and clave = %s "
        "order by secuencia",
        (entidad, clave),
    )


def test_mesas_alta_edicion_y_vigencia_con_auditoria(admin, base):
    mesa = f.ok(
        admin.post(
            "/api/admin/stations",
            json={"usuario_id": f.ADMINISTRADOR, "nombre": "Mesa 2"},
        )
    )
    codigo = mesa["id"]
    assert codigo.startswith("EST-") and codigo != "EST-001"
    f.ok(
        admin.put(
            f"/api/admin/stations/{codigo}",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": "Mesa de microsoldadura",
                "activa": False,
            },
        )
    )
    assert _sql(
        base,
        "select nombre, activa from rma.mesa_trabajo where codigo = %s",
        (codigo,),
    ) == [("Mesa de microsoldadura", False)]
    assert [c[0] for c in _auditoria(base, "MESA_TRABAJO", codigo)] == [
        "nombre",
        "activa",
        "nombre",
        "activa",
    ]
    catalogo = f.ok(admin.get("/api/admin/catalog"))
    assert codigo in [m["id"] for m in catalogo["mesas"]]


def test_recepcion_crea_tipos_insumos_y_mesas_pero_no_los_edita(admin, base):
    mesa = f.ok(
        admin.post(
            "/api/admin/stations",
            json={"usuario_id": f.RECEPCION, "nombre": "Mesa de Recepción"},
        )
    )
    # DEC-AJ-45: un Tipo suelto no se crea, ni con precio ni pendiente.
    for precio, por_modelo in (("80000", False), ("0", True)):
        f.conflicto(
            admin.post(
                "/api/admin/repair-types",
                json={
                    "usuario_id": f.RECEPCION,
                    "nombre": "Cambio de flex",
                    "precio": precio,
                    "precio_por_modelo": por_modelo,
                    "puntaje": 1,
                },
            ),
            SIN_CATEGORIA,
        )
    # Se crea dentro de su Categoria y Variante, con el precio pendiente.
    variante(base)
    clase = f.ok(
        admin.post(
            "/api/admin/repair-classes",
            json={"usuario_id": f.RECEPCION, "nombre": "Cambio de flex"},
        )
    )
    tipo = f.ok(
        admin.post(
            f"/api/admin/repair-classes/{clase['id']}/variants",
            json={"usuario_id": f.RECEPCION, "variante_id": "APPLE"},
        )
    )
    assert tipo["precio_por_modelo"] is True
    insumo = f.ok(
        admin.post(
            "/api/admin/supplies",
            json={
                "usuario_id": f.RECEPCION,
                "nombre": "Flex de carga",
                "unidad": "UNIDAD",
                "categoria_id": f.categoria_repuesto(admin),
            },
        )
    )
    # Editar, desactivar o eliminar: Administracion (por defecto).
    f.conflicto(
        admin.put(
            f"/api/admin/stations/{mesa['id']}",
            json={"usuario_id": f.RECEPCION, "nombre": "Otra", "activa": True},
        )
    )
    f.conflicto(_eliminar(admin, "supplies", insumo["id"], f.RECEPCION))
    assert tipo["id"]


def test_sin_relaciones_se_elimina_y_queda_en_la_auditoria(admin, base):
    insumo = f.ok(
        admin.post(
            "/api/admin/supplies",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": "Insumo cargado por error",
                "unidad": "UNIDAD",
                "categoria_id": f.categoria_repuesto(admin),
            },
        )
    )
    clave = insumo["id"]
    assert _relaciones(admin, "supplies", clave) == []

    assert f.ok(_eliminar(admin, "supplies", clave)) == {"eliminado": clave}

    assert _sql(
        base, "select count(*) from rma.insumo where clave = %s", (clave,)
    ) == [(0,)]
    assert _auditoria(base, "INSUMO", clave)[-1] == (
        "registro",
        "vigente",
        "eliminado (sin relaciones)",
    )
    # Ya no existe.
    assert _eliminar(admin, "supplies", clave).status_code == 404


def test_con_relaciones_no_se_elimina_y_se_dice_por_que(admin, base):
    # Una categoria con una subcategoria.
    categoria = f.ok(
        admin.post(
            "/api/admin/supply-categories",
            json={"usuario_id": f.ADMINISTRADOR, "nombre": "Pantallas"},
        )
    )
    f.ok(
        admin.post(
            "/api/admin/supply-categories",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": "OLED",
                "padre_id": categoria["id"],
            },
        )
    )
    relaciones = _relaciones(admin, "supply-categories", categoria["id"])
    assert relaciones == [
        {
            "tabla": "categoria_insumo",
            "etiqueta": "subcategorías",
            "cantidad": 1,
        }
    ]
    respuesta = _eliminar(admin, "supply-categories", categoria["id"])
    assert "subcategorías" in f.conflicto(respuesta, "CATALOGO_CON_RELACIONES")
    # Un Tipo usado en una Orden tiene historial: se desactiva.
    orden_id = f.crear(admin)
    f.agregar(admin, orden_id, f.BATERIA)
    respuesta = _eliminar(admin, "repair-types", f.BATERIA)
    assert "trabajos de Órdenes" in f.conflicto(
        respuesta, "CATALOGO_CON_RELACIONES"
    )
    assert _sql(
        base,
        "select count(*) from rma.tipo_reparacion where codigo = %s",
        (f.BATERIA,),
    ) == [(1,)]


def test_una_mesa_sin_uso_se_elimina_con_sus_tipos_habilitados(admin, base):
    mesa = f.ok(
        admin.post(
            "/api/admin/stations",
            json={"usuario_id": f.ADMINISTRADOR, "nombre": "Mesa temporal"},
        )
    )
    f.ok(
        admin.put(
            f"/api/admin/stations/{mesa['id']}/repair-types",
            json={"usuario_id": f.ADMINISTRADOR, "tipos": [f.BATERIA]},
        )
    )
    # Los tipos habilitados son su configuracion: no impiden eliminarla.
    assert _relaciones(admin, "stations", mesa["id"]) == []
    f.ok(_eliminar(admin, "stations", mesa["id"]))
    assert _sql(
        base,
        "select count(*) from rma.mesa_trabajo where codigo = %s",
        (mesa["id"],),
    ) == [(0,)]


def test_la_base_no_deja_borrar_por_fuera_de_la_eliminacion(admin, base):
    with psycopg.connect(base, autocommit=True) as conexion:
        conexion.execute("set role rma_backend")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conexion.execute(
                "delete from rma.proveedor where codigo = 'PRV-0001'"
            )
    with psycopg.connect(base, autocommit=True) as conexion:
        # Ni siquiera el duenio, sin la eliminacion autorizada.
        with pytest.raises(psycopg.errors.RestrictViolation):
            conexion.execute(
                "delete from rma.tipo_reparacion where codigo = %s",
                (f.PANTALLA,),
            )
