"""VAL-09 (DEC-AJ-20): Orden de Reparacion creada desde un Equipo RT.

Sobre PostgreSQL (la copia de Productos RT solo existe ahi), con productos
ficticios y la migracion ``20261124000900``:

- la Orden es RT_INTERNO (cliente «Equipos RT»), vinculada al producto
  (``orden.producto_rt_id``), con su referencia, su equipo y su IMEI si es
  utilizable; si no, un identificador provisional (VAL-01);
- solo pide la observacion;
- un producto tiene a lo sumo una Orden activa vinculada (DEC-RT-02, 409 y
  el indice unico); una cancelada no lo impide;
- una coincidencia sugerida abierta pide confirmacion (no se vincula sola);
- el listado y la ficha informan la Orden activa y la clasificacion; la
  copia no cambia (nunca se escribe en Gestion RT).

No importa ``jwt``/``cryptography``: corre en modo demostracion.
"""

import os
from urllib.parse import urlsplit, urlunsplit

import pytest

psycopg = pytest.importorskip("psycopg")
pytest.importorskip("psycopg_pool")

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.domain.identificador_provisional import (  # noqa: E402
    es_identificador_provisional,
)
from app.main import create_app  # noqa: E402
from tests.fixtures import productos_rt as ficticios  # noqa: E402
from tests.fixtures.api_salidas import (  # noqa: E402
    ADMINISTRADOR,
    COORDINADOR,
    RECEPCION,
    TECNICO,
    ok,
)
from tests.fixtures.productos_rt import imei_ficticio, producto  # noqa: E402
from tests.postgres.base_local import (  # noqa: E402
    VARIABLE,
    borrar_base,
    clonar_base,
    crear_base,
    url_admin_local,
)

pytestmark = pytest.mark.postgres

ROL = "rma_api_prueba"
RUTA = "/api/rt-products"
CON_IMEI = "910001"
SIN_IMEI = "910002"
COMPLEJA = "910003"
FUERA = "910004"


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
def cliente(base, tmp_path):
    productos = ficticios.escribir_csv(
        tmp_path / "producto.csv",
        [
            producto(CON_IMEI, imei=imei_ficticio(31), sede="RMA"),
            producto(SIN_IMEI, imei=None, sede="RMA"),
            producto(
                COMPLEJA,
                imei=imei_ficticio(33),
                tipo_reparacion="Compleja",
            ),
            producto(FUERA, imei=imei_ficticio(34), status="Vendido"),
        ],
    )
    tipos = ficticios.escribir_tipos(tmp_path / "tipo_producto.csv")
    carpeta = tmp_path / "datos"
    carpeta.mkdir()
    ajustes = Settings(
        _env_file=None,
        data_dir=carpeta,
        fotos_dir=carpeta / "fotos",
        persistencia="postgres",
        database_url=_como_rol(base),
        productos_rt_origen="archivo",
        productos_rt_archivo=productos,
        productos_rt_tipos_archivo=tipos,
    )
    with TestClient(create_app(ajustes)) as abierto:
        ok(abierto.post(f"{RUTA}/sync", params={"usuario_id": ADMINISTRADOR}))
        yield abierto


def _crear(cliente, producto_id, observacion="No enciende.", **extra):
    return cliente.post(
        f"{RUTA}/{producto_id}/orders",
        json={
            "usuario_id": RECEPCION,
            "observacion": observacion,
            **extra,
        },
    )


def _sql(base, sentencia, parametros=()):
    with psycopg.connect(base) as conexion:
        return conexion.execute(sentencia, parametros).fetchall()


def _huella_copia(base):
    return _sql(
        base,
        "select producto_id, huella, sincronizado_en from rma.producto_rt "
        "order by producto_id",
    )


def test_crea_la_orden_vinculada_con_el_imei_del_producto(cliente, base):
    copia = _huella_copia(base)

    orden = ok(_crear(cliente, CON_IMEI, observacion="Pantalla con lineas."))

    assert orden["origen"] == "RT_INTERNO"
    assert orden["cliente"] is None
    assert orden["referencia_rt"] == CON_IMEI
    assert orden["producto_rt_id"] == CON_IMEI
    assert orden["equipo"]["imei"] == imei_ficticio(31)
    assert orden["equipo"]["identificador_provisional"] is None
    assert orden["equipo"]["falla_reportada"] == "Pantalla con lineas."
    assert orden["equipo"]["marca"] and orden["equipo"]["modelo"]
    assert _sql(
        base,
        "select producto_rt_id from rma.orden where codigo = %s",
        (orden["id"],),
    ) == [(CON_IMEI,)]
    # La copia de Gestion RT no cambia.
    assert _huella_copia(base) == copia
    # El listado informa la Orden activa del producto.
    listado = ok(cliente.get(RUTA, params={"q": CON_IMEI}))
    (fila,) = listado["productos"]
    assert fila["orden_activa_id"] == orden["id"]
    assert fila["ordenes_vinculadas"][0]["activa"] is True
    # Y el listado de Ordenes lo muestra como «Equipos RT».
    (resumen,) = [
        o for o in ok(cliente.get("/api/orders")) if o["id"] == orden["id"]
    ]
    assert resumen["cliente_nombre"].startswith("Equipos RT")


def test_sin_imei_valido_usa_un_identificador_provisional(cliente):
    orden = ok(_crear(cliente, SIN_IMEI))

    assert orden["equipo"]["imei"] is None
    assert es_identificador_provisional(
        orden["equipo"]["identificador_provisional"]
    )
    assert orden["recepcion"]["datos"]["imei_no_disponible"] is True


def test_una_sola_orden_activa_por_producto(cliente, base):
    primera = ok(_crear(cliente, CON_IMEI))

    respuesta = _crear(cliente, CON_IMEI)

    assert respuesta.status_code == 409, respuesta.text
    error = respuesta.json()["error"]
    assert error["codigo"] == "ORDEN_ACTIVA_PRODUCTO_RT"
    assert primera["id"] in error["mensaje"]
    assert _sql(
        base,
        "select count(*) from rma.orden where producto_rt_id = %s",
        (CON_IMEI,),
    ) == [(1,)]
    # La base tambien lo impide.
    with psycopg.connect(base, autocommit=True) as conexion:
        with pytest.raises(psycopg.errors.UniqueViolation):
            conexion.execute(
                "insert into rma.orden (codigo, origen, estado_workflow, "
                "posicion_proceso, equipo_id, equipo_marca, equipo_modelo, "
                "falla_reportada, creada_en, actualizado_en, producto_rt_id) "
                "select 'OR-999999', 'RT_INTERNO', 'REQUERIMIENTO', "
                "'PROC-REP-040', "
                "equipo_id, equipo_marca, equipo_modelo, falla_reportada, "
                "now(), now(), producto_rt_id from rma.orden "
                "where codigo = %s",
                (primera["id"],),
            )
        # Y el vinculo no cambia una vez creado.
        with pytest.raises(psycopg.errors.CheckViolation):
            conexion.execute(
                "update rma.orden set producto_rt_id = %s where codigo = %s",
                (SIN_IMEI, primera["id"]),
            )


def test_una_orden_cancelada_no_impide_crear_otra(cliente, base):
    primera = ok(_crear(cliente, CON_IMEI))
    # Cancelarla de verdad exige registrar antes la devolucion del equipo
    # (DC31); aca alcanza con su estado: el indice y la regla miran solo
    # «ni cerrada ni cancelada».
    with psycopg.connect(base, autocommit=True) as conexion:
        conexion.execute(
            "update rma.orden set estado_workflow = 'CANCELADA', "
            "posicion_proceso = 'PROC-REP-306' where codigo = %s",
            (primera["id"],),
        )

    segunda = ok(_crear(cliente, CON_IMEI))

    assert segunda["id"] != primera["id"]


def test_coincidencia_abierta_sin_vinculo_pide_confirmacion(cliente):
    manual = ok(
        cliente.post(
            "/api/orders/rt-interno",
            json={
                "usuario_id": RECEPCION,
                "referencia_rt": CON_IMEI,
                "equipo": {
                    "marca": "Apple",
                    "modelo": "iPhone 12",
                    "falla_reportada": "Ingreso manual (ficticio).",
                },
            },
        )
    )

    respuesta = _crear(cliente, CON_IMEI)

    assert respuesta.status_code == 409, respuesta.text
    error = respuesta.json()["error"]
    assert error["codigo"] == "CONFIRMACION_REQUERIDA"
    assert manual["id"] in error["mensaje"]
    orden = ok(_crear(cliente, CON_IMEI, confirmado=True))
    assert orden["producto_rt_id"] == CON_IMEI


def test_solo_productos_en_reparacion(cliente):
    # Lo que no esta en Reparacion no llega a la copia: no hay producto.
    assert _crear(cliente, FUERA).status_code == 404
    assert _crear(cliente, "999999").status_code == 404


def _sin_observacion(cliente, producto_id, usuario=RECEPCION):
    """El cuerpo del formulario sin el campo (VAL-39)."""
    return cliente.post(
        f"{RUTA}/{producto_id}/orders", json={"usuario_id": usuario}
    )


def test_val39_la_observacion_es_opcional(cliente, base):
    """VAL-39 (DEC-AJ-49): sin observacion, con solo espacios o con texto;
    nunca un texto inventado. Se guarda en PostgreSQL y se consulta igual."""
    sin = ok(_sin_observacion(cliente, CON_IMEI))
    espacios = ok(_crear(cliente, SIN_IMEI, observacion="   "))
    con = ok(_crear(cliente, COMPLEJA, observacion="  No carga.  "))
    for orden in (sin, espacios):
        assert orden["equipo"]["falla_reportada"] == ""
        assert orden["recepcion"]["datos"]["observaciones"] is None
    assert con["equipo"]["falla_reportada"] == "No carga."
    assert con["recepcion"]["datos"]["observaciones"] == "No carga."
    assert _sql(
        base,
        "select codigo, falla_reportada from rma.orden where codigo = any(%s) "
        "order by codigo",
        ([sin["id"], espacios["id"], con["id"]],),
    ) == sorted(
        [(sin["id"], ""), (espacios["id"], ""), (con["id"], "No carga.")]
    )
    # La consulta posterior y el listado la leen igual.
    leida = ok(cliente.get(f"/api/orders/{sin['id']}"))
    assert (leida["origen"], leida["producto_rt_id"]) == (
        "RT_INTERNO",
        CON_IMEI,
    )
    assert leida["equipo"]["falla_reportada"] == ""
    assert sin["id"] in {o["id"] for o in ok(cliente.get("/api/orders"))}


def test_val39_roles_autorizados_y_no_autorizados(cliente, base):
    """Recepcion y el Tecnico crean (ORDEN_RT_CREAR, REQ012); Coordinacion
    no, salvo con ese permiso delegado: delegarle ORDEN_CREAR (clientes
    externos) no alcanza. Sin observacion en todos los casos."""
    # REQ012: el Tecnico crea la Orden (ver los productos con sesion real:
    # tests/test_req012_rt_tecnico.py).
    tecnico = ok(_sin_observacion(cliente, CON_IMEI, usuario=TECNICO))
    assert tecnico["historial"][0]["usuario_id"] == TECNICO
    ok(_sin_observacion(cliente, SIN_IMEI))
    ok(
        cliente.put(
            "/api/admin/permissions/ORDEN_CREAR",
            json={
                "usuario_id": ADMINISTRADOR,
                "roles": ["RECEPCION", "COORDINADOR_RMA"],
            },
        )
    )
    rechazo = _sin_observacion(cliente, COMPLEJA, usuario=COORDINADOR)
    assert rechazo.status_code == 409, rechazo.text
    assert _sql(
        base,
        "select count(*) from rma.orden where producto_rt_id = %s",
        (COMPLEJA,),
    ) == [(0,)]
    ok(
        cliente.put(
            "/api/admin/permissions/ORDEN_RT_CREAR",
            json={
                "usuario_id": ADMINISTRADOR,
                "roles": ["RECEPCION", "COORDINADOR_RMA"],
            },
        )
    )
    orden = ok(_sin_observacion(cliente, COMPLEJA, usuario=COORDINADOR))
    assert orden["producto_rt_id"] == COMPLEJA
    # Y sin el permiso, el Tecnico ya no crea (se configura por separado).
    otro = _sin_observacion(cliente, CON_IMEI, usuario=TECNICO)
    assert otro.status_code == 409, otro.text


def test_listado_con_la_clasificacion_de_la_reparacion(cliente):
    listado = ok(cliente.get(RUTA))
    por_id = {p["producto_id"]: p for p in listado["productos"]}
    assert por_id[COMPLEJA]["complejidad"] == "Compleja"
    assert por_id[COMPLEJA]["tipo_reparacion_origen"] == "Compleja"
    # Un texto que no es una de las tres se muestra tal cual, sin inventar.
    assert por_id[CON_IMEI]["complejidad"] is None
    assert por_id[CON_IMEI]["tipo_reparacion_origen"] == "Pantalla"
    assert por_id[CON_IMEI]["imei_utilizable"] == imei_ficticio(31)
    assert por_id[SIN_IMEI]["imei_utilizable"] is None
    assert por_id[CON_IMEI]["orden_activa_id"] is None


def _campos_del_e2e():
    """CAMPOS_FICHA y EXCLUIDOS del E2E de UAT (probar_reparacion_rt.py),
    leidos del archivo sin importarlo (sus dependencias son de UAT)."""
    import ast
    from pathlib import Path

    ruta = (
        Path(__file__).resolve().parents[4]
        / "supabase/scripts/validacion_uat/probar_reparacion_rt.py"
    )
    valores = {}
    for nodo in ast.parse(ruta.read_text("utf-8")).body:
        if isinstance(nodo, ast.Assign) and isinstance(
            nodo.targets[0], ast.Name
        ):
            if nodo.targets[0].id in ("CAMPOS_FICHA", "EXCLUIDOS"):
                valores[nodo.targets[0].id] = ast.literal_eval(nodo.value)
    return set(valores["CAMPOS_FICHA"]), tuple(valores["EXCLUIDOS"])


def test_la_ficha_tiene_solo_los_campos_que_admite_el_e2e_de_uat(cliente):
    """UAT 1: la ficha (con la Orden vinculada de VAL-09) y la lista de
    campos permitidos del E2E de Reparacion RT coinciden; nada sensible."""
    permitidos, excluidos = _campos_del_e2e()
    orden = ok(_crear(cliente, CON_IMEI))
    ficha = ok(cliente.get(f"{RUTA}/{CON_IMEI}"))["producto"]
    assert set(ficha) == permitidos
    assert ficha["orden_activa_id"] == orden["id"]
    assert ficha["imei_utilizable"] == ficha["imei_normalizado"]
    assert set(ficha["ordenes_vinculadas"][0]) == {
        "orden_id",
        "estado_workflow",
        "activa",
        "creada_en",
    }
    assert not [c for c in ficha if any(x in c for x in excluidos)]


def test_val39_corregir_el_ingreso_sin_observacion(cliente, base):
    """VAL-39 (P-29): la Orden creada sin observacion se corrige sin
    escribir una; con texto, como siempre. La correccion queda en el
    historial del ingreso."""
    orden = ok(_sin_observacion(cliente, CON_IMEI))
    equipo = orden["equipo"]
    cuerpo = {
        "usuario_id": RECEPCION,
        "motivo": "Correccion de prueba.",
        "observaciones": None,
        "observaciones_unificadas": True,
        "equipo": {
            "marca": equipo["marca"],
            "modelo": equipo["modelo"],
            "modelo_tecnico_id": equipo.get("modelo_tecnico_id"),
            "imei": equipo.get("imei"),
            "numero_serie": "SERIE-PRUEBA-1",
            "falla_reportada": "",
        },
    }

    corregida = ok(
        cliente.put(f"/api/orders/{orden['id']}/reception", json=cuerpo)
    )

    assert corregida["equipo"]["falla_reportada"] == ""
    assert corregida["equipo"]["numero_serie"] == "SERIE-PRUEBA-1"
    assert corregida["recepcion"]["datos"]["observaciones"] is None
    assert corregida["recepcion"]["versiones_anteriores"]
    assert _sql(
        base,
        "select falla_reportada from rma.orden where codigo = %s",
        (orden["id"],),
    ) == [("",)]

    cuerpo["equipo"]["falla_reportada"] = "  Pantalla con lineas.  "
    cuerpo["observaciones"] = "Pantalla con lineas."
    con_texto = ok(
        cliente.put(f"/api/orders/{orden['id']}/reception", json=cuerpo)
    )
    assert con_texto["recepcion"]["datos"]["observaciones"] == (
        "Pantalla con lineas."
    )
