# ruff: noqa: E501  (SQL)
"""REQ012 (DEC-AJ-87): la migracion ``20261211000100`` sobre PostgreSQL.

* Con ORDEN_CREAR configurado, ORDEN_RT_CREAR copia esos roles mas el
  Tecnico, con auditoria; la fila de ORDEN_CREAR no cambia.
* Sin configuracion previa no agrega filas (rige el predeterminado).
* PRODUCTOS_RT_CONSULTAR configurado suma al Tecnico.
* Una fila existente de ORDEN_RT_CREAR no se pisa; repetirla no cambia nada.
* Despues de migrar, el permiso se sigue configurando desde Roles y permisos
  y el backend lo respeta.
"""

import os
from urllib.parse import urlsplit

import pytest

psycopg = pytest.importorskip("psycopg")

from app.domain.models import RolUsuario  # noqa: E402
from app.services import permisos  # noqa: E402
from tests.postgres.base_local import (  # noqa: E402
    VARIABLE,
    archivos_sql,
    borrar_base,
    crear_base,
    url_admin_local,
)

pytestmark = pytest.mark.postgres

MIGRACION = "20261211000100_req012_orden_rt_crear.sql"


def _admin() -> str:
    url = os.environ.get(VARIABLE)
    if not url:
        pytest.skip(f"{VARIABLE} no esta definida: sin PostgreSQL local.")
    return url_admin_local(url)


@pytest.fixture
def anterior():
    """Una base con las migraciones previas a la de REQ012."""
    admin = _admin()
    url = crear_base(
        admin,
        [
            a
            for a in archivos_sql()
            if "migrations" in a.parts and a.name < MIGRACION
        ],
    )
    with psycopg.connect(url, autocommit=True) as conexion:
        yield conexion
    borrar_base(admin, urlsplit(url).path.lstrip("/"))


def _migracion() -> str:
    archivo = next(a for a in archivos_sql() if a.name == MIGRACION)
    return archivo.read_text(encoding="utf-8")


def _permisos(conexion) -> dict[str, list[str]]:
    return dict(conexion.execute("select codigo, roles from rma.permiso").fetchall())


def _configurado(conexion, codigo, roles, usuario):
    conexion.execute(
        "insert into rma.permiso (codigo, roles) values (%s, %s)",
        (codigo, roles),
    )
    conexion.execute(
        "insert into rma.cambio_configuracion (entidad, clave, campo, valor_anterior,"
        " valor_nuevo, usuario_id, registrado_en) values ('PERMISO', %s, 'roles', 'x', %s, %s, now())",
        (codigo, ", ".join(roles), usuario),
    )


def _usuario(conexion) -> str:
    return conexion.execute(
        "insert into rma.usuario (codigo, nombre) values ('ADMIN-X', 'Admin') returning id"
    ).fetchone()[0]


def test_copia_orden_crear_mas_el_tecnico_con_auditoria(anterior):
    usuario = _usuario(anterior)
    # Como en UAT: Coordinacion RMA y Recepcion crean Ordenes.
    _configurado(
        anterior, "ORDEN_CREAR", ["COORDINADOR_RMA", "RECEPCION"], usuario
    )
    anterior.execute(_migracion())

    filas = _permisos(anterior)
    assert filas["ORDEN_RT_CREAR"] == ["COORDINADOR_RMA", "RECEPCION", "TECNICO"]
    # La fila de ORDEN_CREAR queda igual (vuelta atrás).
    assert filas["ORDEN_CREAR"] == ["COORDINADOR_RMA", "RECEPCION"]
    assert "PRODUCTOS_RT_CONSULTAR" not in filas
    auditoria = anterior.execute(
        "select valor_anterior, valor_nuevo, usuario_id from rma.cambio_configuracion"
        " where clave = 'ORDEN_RT_CREAR'"
    ).fetchall()
    assert len(auditoria) == 1
    anterior_, nuevo, quien = auditoria[0]
    assert anterior_ == "(predeterminados)"
    assert nuevo.startswith("COORDINADOR_RMA, RECEPCION, TECNICO")
    assert "REQ012" in nuevo
    assert quien == usuario

    # Idempotente.
    anterior.execute(_migracion())
    assert _permisos(anterior) == filas
    assert (
        anterior.execute(
            "select count(*) from rma.cambio_configuracion where valor_nuevo like '%%REQ012%%'"
        ).fetchone()[0]
        == 1
    )


def test_un_tecnico_ya_configurado_no_se_repite(anterior):
    anterior.execute(
        "insert into rma.permiso (codigo, roles) values ('ORDEN_CREAR', array['RECEPCION', 'TECNICO'])"
    )
    anterior.execute(_migracion())
    assert _permisos(anterior)["ORDEN_RT_CREAR"] == ["RECEPCION", "TECNICO"]
    # Sin cambio previo auditado no hay usuario a quien atribuirlo.
    assert (
        anterior.execute(
            "select count(*) from rma.cambio_configuracion"
        ).fetchone()[0]
        == 0
    )


def test_sin_configuracion_previa_no_agrega_filas(anterior):
    anterior.execute(_migracion())
    assert _permisos(anterior) == {}


def test_no_pisa_una_fila_existente_de_orden_rt_crear(anterior):
    anterior.execute(
        "insert into rma.permiso (codigo, roles) values"
        " ('ORDEN_CREAR', array['RECEPCION']), ('ORDEN_RT_CREAR', array['COORDINADOR_RMA'])"
    )
    anterior.execute(_migracion())
    assert _permisos(anterior)["ORDEN_RT_CREAR"] == ["COORDINADOR_RMA"]


def test_productos_rt_consultar_configurado_suma_al_tecnico(anterior):
    usuario = _usuario(anterior)
    _configurado(
        anterior,
        "PRODUCTOS_RT_CONSULTAR",
        ["ADMINISTRADOR", "RECEPCION"],
        usuario,
    )
    anterior.execute(_migracion())
    assert _permisos(anterior)["PRODUCTOS_RT_CONSULTAR"] == [
        "ADMINISTRADOR",
        "RECEPCION",
        "TECNICO",
    ]
    anterior.execute(_migracion())
    assert _permisos(anterior)["PRODUCTOS_RT_CONSULTAR"] == [
        "ADMINISTRADOR",
        "RECEPCION",
        "TECNICO",
    ]
    assert (
        anterior.execute(
            "select count(*) from rma.cambio_configuracion"
            " where clave = 'PRODUCTOS_RT_CONSULTAR' and valor_nuevo like '%%REQ012%%'"
        ).fetchone()[0]
        == 1
    )


def test_el_backend_lee_la_politica_migrada(anterior):
    anterior.execute(
        "insert into rma.permiso (codigo, roles) values ('ORDEN_CREAR', array['COORDINADOR_RMA', 'RECEPCION'])"
    )
    anterior.execute(_migracion())
    politica = {
        codigo: tuple(RolUsuario(r) for r in roles)
        for codigo, roles in _permisos(anterior).items()
    }
    with permisos.politica_vigente(lambda: politica):
        assert set(permisos.ORDEN_RT_CREAR) == {
            RolUsuario.COORDINADOR_RMA,
            RolUsuario.RECEPCION,
            RolUsuario.TECNICO,
        }
        assert RolUsuario.TECNICO not in permisos.ORDEN_CREAR
