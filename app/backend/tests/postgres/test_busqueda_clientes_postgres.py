"""Buscador de clientes y equipos (REQ013) sobre PostgreSQL local.

Los casos principales de ``tests/test_busqueda_clientes.py`` con la
consulta SQL (``app.storage.postgres.busqueda_clientes``), mas lo que solo
existe en PostgreSQL: el Cliente registrado sin Ordenes (VAL-38) y los
datos ACTUALES del registro del cliente (no los de la copia de la Orden).
Datos ficticios. Corre en modo demostracion (sin sesion real).
"""

import os
from urllib.parse import urlsplit, urlunsplit

import pytest

psycopg = pytest.importorskip("psycopg")
pytest.importorskip("psycopg_pool")

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.fixtures.api_salidas import (  # noqa: E402
    RECEPCION,
    TECNICO,
    conflicto,
    ok,
)
from tests.postgres.base_local import (  # noqa: E402
    VARIABLE,
    borrar_base,
    clonar_base,
    crear_base,
    url_admin_local,
)
from tests.test_busqueda_clientes import (  # noqa: E402
    IMEI_A,
    IMEI_B,
    PROHIBIDOS,
    _claves,
)

pytestmark = pytest.mark.postgres

ROL = "rma_api_prueba"


def _como_rol(url: str) -> str:
    partes = urlsplit(url)
    return urlunsplit(
        partes._replace(netloc=f"{ROL}@{partes.hostname}:{partes.port}")
    )


@pytest.fixture(scope="module")
def plantilla():
    url = os.environ.get(VARIABLE)
    if not url:
        pytest.skip(f"{VARIABLE} no esta definida: sin PostgreSQL local.")
    admin = url_admin_local(url)
    base = crear_base(admin)
    with psycopg.connect(base, autocommit=True) as conexion:
        if not conexion.execute(
            "select 1 from pg_roles where rolname = %s", (ROL,)
        ).fetchone():
            conexion.execute(
                f"create role {ROL} login inherit in role rma_backend"
            )
    nombre = urlsplit(base).path.lstrip("/")
    yield admin, nombre
    borrar_base(admin, nombre)


@pytest.fixture
def base(plantilla):
    admin, nombre = plantilla
    url = clonar_base(admin, nombre)
    yield url
    borrar_base(admin, urlsplit(url).path.lstrip("/"))


@pytest.fixture
def api(base, tmp_path):
    carpeta = tmp_path / "datos"
    carpeta.mkdir()
    ajustes = Settings(
        _env_file=None,
        data_dir=carpeta,
        fotos_dir=carpeta / "fotos",
        persistencia="postgres",
        database_url=_como_rol(base),
    )
    with TestClient(create_app(ajustes)) as abierto:
        yield abierto


def _sql(base, sentencia, parametros=()):
    with psycopg.connect(base, autocommit=True) as conexion:
        cursor = conexion.execute(sentencia, parametros)
        return cursor.fetchall() if cursor.description else []


def _crear(
    api,
    nombre="Ana Gómez",
    dni=None,
    imei=None,
    cliente_id=None,
    equipo_id=None,
    telefono="341-555",
):
    cliente = {"nombre_apellido": nombre, "telefono": telefono}
    if dni:
        cliente["dni"] = dni
    if cliente_id:
        cliente["id"] = cliente_id
    equipo = {
        "marca": "Apple",
        "modelo": "iPhone 14",
        "color": "Negro",
        "falla_reportada": "No carga (dato privado).",
    }
    if imei:
        equipo["imei"] = imei
    if equipo_id:
        equipo["id"] = equipo_id
    return ok(
        api.post(
            "/api/orders",
            json={
                "usuario_id": RECEPCION,
                "cliente": cliente,
                "equipo": equipo,
            },
        )
    )


def _entregar(base, orden_id):
    """Cierra la Orden (E1: ENTREGADA) directamente en la base."""
    _sql(
        base,
        "update rma.orden set estado_workflow = 'ENTREGADA',"
        " cerrada_en = now()"
        " where codigo = %s",
        (orden_id,),
    )


def _buscar(api, q, usuario=RECEPCION):
    return api.get(
        "/api/clients/search", params={"q": q, "usuario_id": usuario}
    )


def test_dni_nombre_e_imei(api):
    creada = _crear(
        api, nombre="María José Pérez", dni="30123456", imei=IMEI_A
    )
    _crear(api, nombre="Juan Gómez", dni="20111222", imei=IMEI_B)
    cliente_id = creada["cliente"]["id"]

    for q, criterio in (
        ("30.123.456", "DNI"),
        ("PEREZ maría", "NOMBRE"),
        ("jose pér", "NOMBRE"),
        (IMEI_A, "IMEI"),
    ):
        resultado = ok(_buscar(api, q))
        assert resultado["criterio"] == criterio, q
        assert [c["cliente_id"] for c in resultado["clientes"]] == [
            cliente_id
        ], q
    (cliente,) = ok(_buscar(api, "30123456"))["clientes"]
    assert cliente["dni"] == "30123456"
    (equipo,) = cliente["equipos"]
    assert equipo["imei"] == IMEI_A
    assert equipo["orden_abierta_id"] == creada["id"]
    assert not set(_claves(cliente)) & PROHIBIDOS


def test_imei_en_varios_clientes(api, base):
    primera = _crear(api, nombre="Ana Gómez", imei=IMEI_A)
    _entregar(base, primera["id"])
    segunda = _crear(api, nombre="Bruno Díaz", imei=IMEI_A)

    resultado = ok(_buscar(api, IMEI_A))

    assert resultado["clientes_con_imei"] == 2
    assert {c["cliente_id"] for c in resultado["clientes"]} == {
        primera["cliente"]["id"],
        segunda["cliente"]["id"],
    }


def test_equipos_sin_duplicar_y_orden_abierta(api, base):
    primera = _crear(api, nombre="Ana Gómez", imei=IMEI_A)
    cliente_id = primera["cliente"]["id"]
    _entregar(base, primera["id"])
    segunda = _crear(
        api,
        imei=IMEI_A,
        cliente_id=cliente_id,
        equipo_id=primera["equipo"]["id"],
    )
    otra = _crear(api, imei=IMEI_B, cliente_id=cliente_id)
    _entregar(base, otra["id"])

    (cliente,) = ok(_buscar(api, "ana gomez"))["clientes"]

    assert cliente["ordenes"] == 3
    por_imei = {e["imei"]: e for e in cliente["equipos"]}
    assert len(cliente["equipos"]) == 2 == len(por_imei)
    assert por_imei[IMEI_A]["ultima_orden_id"] == segunda["id"]
    assert por_imei[IMEI_A]["orden_abierta_id"] == segunda["id"]
    assert por_imei[IMEI_B]["orden_abierta_id"] is None


def test_cliente_registrado_sin_ordenes(api, base):
    """VAL-38: se encuentra por DNI y por nombre, sin Equipos."""
    _sql(
        base,
        "insert into rma.cliente (codigo, nombre, telefono) "
        "values ('CLI-PRUEBA-SIN-ORDEN', 'Lucía Fernández', '341-999')",
    )
    _sql(
        base,
        "insert into rma.documento_cliente (cliente_id, tipo_documento_id, "
        "exige_unicidad, numero_ingresado, numero_normalizado) "
        "select c.id, t.id, t.exige_unicidad, '28.777.666', '28777666' "
        "from rma.cliente c, rma.tipo_documento t "
        "where c.codigo = 'CLI-PRUEBA-SIN-ORDEN' and t.codigo = 'DNI'",
    )

    for q in ("28777666", "LUCIA fernandez"):
        (cliente,) = ok(_buscar(api, q))["clientes"]
        assert cliente["cliente_id"] == "CLI-PRUEBA-SIN-ORDEN"
        assert cliente["dni"] == "28777666"
        assert cliente["ordenes"] == 0
        assert cliente["ultima_orden_en"] is None
        assert cliente["equipos"] == []


def test_datos_actuales_del_registro(api, base):
    """El registro del cliente manda sobre la copia de la Orden."""
    creada = _crear(api, nombre="Ana Gómez", telefono="111")
    _sql(
        base,
        "update rma.cliente set telefono = '222', email = 'ana@ejemplo.test' "
        "where codigo = %s",
        (creada["cliente"]["id"],),
    )

    (cliente,) = ok(_buscar(api, "gomez"))["clientes"]

    assert (cliente["telefono"], cliente["email"]) == (
        "222",
        "ana@ejemplo.test",
    )


def test_tope_y_orden(api):
    for i in range(22):
        _crear(api, nombre=f"Cliente Tope {i:02d}")

    resultado = ok(_buscar(api, "tope"))

    assert resultado["truncado"] is True
    assert len(resultado["clientes"]) == 20
    assert resultado["clientes"][0]["nombre"] == "Cliente Tope 21"


def test_permiso_y_q_corto(api):
    _crear(api, nombre="Ana Gómez")

    conflicto(_buscar(api, "gomez", usuario=TECNICO))
    resultado = ok(_buscar(api, "an"))
    assert (resultado["criterio"], resultado["clientes"]) == (
        "INSUFICIENTE",
        [],
    )


def test_orden_abierta_de_otro_cliente_por_imei(api, base):
    """D-2 ampliado (13/12/2026): el mismo IMEI con una Orden abierta de
    otro cliente se avisa, sin datos de ese cliente."""
    abierta = _crear(api, nombre="Ana Gómez", dni="30123456", imei=IMEI_A)
    cerrada = _crear(api, nombre="Bruno Díaz", dni="31222333", imei=IMEI_A)
    _entregar(base, cerrada["id"])

    respuesta = _buscar(api, "31222333")
    (cliente,) = ok(respuesta)["clientes"]
    (equipo,) = cliente["equipos"]

    assert equipo["hay_orden_abierta"] is True
    assert equipo["orden_abierta_otro_cliente"] is True
    assert equipo["orden_abierta_id"] == abierta["id"]
    assert "Ana" not in respuesta.text


def test_orden_abierta_propia(api):
    propia = _crear(api, nombre="Ana Gómez", dni="30123456", imei=IMEI_A)

    (cliente,) = ok(_buscar(api, "30123456"))["clientes"]
    (equipo,) = cliente["equipos"]

    assert equipo["orden_abierta_id"] == propia["id"]
    assert equipo["orden_abierta_otro_cliente"] is False
