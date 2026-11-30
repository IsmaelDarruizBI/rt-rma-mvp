# ruff: noqa: E501  (SQL y datos de prueba)
"""Equivalencias de productos de Ventas con el catalogo maestro de modelos
(DEC-AJ-35 a 37), de punta a punta por la API, con el origen ``archivo`` de
Productos RT y TipoProducto ficticios.

Migracion ``20261128000100_equivalencia_modelo.sql``: unica vigente por
producto, versiones inmutables. La sincronizacion propone (caso A: un
equivalente; B: ambiguo; C: inexistente, sin crear nada); Administracion
aprueba, corrige o descarta; la Orden de Equipos RT toma el modelo tecnico
de la equivalencia aprobada y «+ Trabajo» usa sus compatibilidades.
"""

import hashlib

import pytest

psycopg = pytest.importorskip("psycopg")
pytest.importorskip("psycopg_pool")

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from scripts import catalogo_reparaciones as carga  # noqa: E402
from tests.fixtures import catalogo_ventas  # noqa: E402
from tests.fixtures import productos_rt as ficticios  # noqa: E402
from tests.fixtures.api_salidas import ADMINISTRADOR, RECEPCION, ok  # noqa: E402
from tests.fixtures.productos_rt import imei_ficticio, producto  # noqa: E402
from tests.postgres.test_equipos_rt_postgres import (  # noqa: E402, F401
    _como_rol,
    base,
    plantilla,
)

pytestmark = pytest.mark.postgres

RUTA_RT = "/api/rt-products"
RUTA = "/api/admin/model-equivalences"
TP_12 = ficticios.TP_12_NEGRO
TP_12_NUEVO = ficticios.TP_NUEVO  # otro producto comercial del iPhone 12
TP_SE = "apple_usados_iPhone_SE_Nada_64gb_black"  # SE 2020 o SE 2022
TP_18 = "apple_usados_iPhone_18_Nada_256gb_black"  # no existe en el maestro
IPHONE_12 = "MOD-0006"


def _tipos():
    return [
        *ficticios.tipos_base(),
        catalogo_ventas.fila("SE", "Nada", "64gb", "black"),
        catalogo_ventas.fila("18", "Nada", "256gb", "black"),
    ]


def _productos():
    return [
        producto("910001", tp=TP_12, imei=imei_ficticio(41), sede="RMA"),
        producto("910002", tp=TP_12_NUEVO, imei=imei_ficticio(42), sede="RMA"),
        producto("910003", tp=TP_SE, imei=imei_ficticio(43), sede="RMA"),
        producto("910004", tp=TP_18, imei=imei_ficticio(44), sede="RMA"),
    ]


@pytest.fixture
def entorno(base, tmp_path):  # noqa: F811
    productos = ficticios.escribir_csv(tmp_path / "producto.csv", _productos())
    tipos = ficticios.escribir_tipos(tmp_path / "tipo_producto.csv", _tipos())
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
    with TestClient(create_app(ajustes)) as cliente:
        yield cliente, base, (productos, tipos)


def _sincronizar(cliente):
    return ok(cliente.post(f"{RUTA_RT}/sync", params={"usuario_id": ADMINISTRADOR}))


def _sql(url, sentencia, parametros=()):
    with psycopg.connect(url) as conexion:
        return conexion.execute(sentencia, parametros).fetchall()


def _vigentes(cliente) -> dict:
    datos = ok(cliente.get(RUTA, params={"usuario_id": ADMINISTRADOR}))
    return {e["clave_origen"]: e for e in datos["equivalencias"]}


def _decidir(cliente, clave, accion, modelo=None, motivo=None, usuario=ADMINISTRADOR):
    return cliente.put(
        f"{RUTA}/{clave}",
        json={
            "usuario_id": usuario,
            "accion": accion,
            "modelo_equipo_id": modelo,
            "motivo": motivo,
        },
    )


def _crear_orden(cliente, producto_id):
    return ok(
        cliente.post(
            f"{RUTA_RT}/{producto_id}/orders",
            json={"usuario_id": RECEPCION, "observacion": "No carga."},
        )
    )


def _huella(rutas) -> list[str]:
    return [hashlib.sha256(r.read_bytes()).hexdigest() for r in rutas]


# --- Esquema -----------------------------------------------------------------


def test_una_sola_vigente_por_producto_y_versiones_inmutables(entorno):
    cliente, url, _ = entorno
    _sincronizar(cliente)
    (fila,) = _sql(
        url,
        "select id::text from rma.equivalencia_modelo where clave_origen = %s",
        (TP_12,),
    )
    with pytest.raises(psycopg.errors.UniqueViolation):
        _sql(
            url,
            """
            insert into rma.equivalencia_modelo (id, fuente, clave_origen,
                denominacion_original, estado, metodo, usuario_id, registrada_en)
            select gen_random_uuid(), 'VENTAS_TIPO_PRODUCTO', %s, 'x',
                   'PENDIENTE', 'MANUAL', id, now() from rma.usuario limit 1
            """,
            (TP_12,),
        )
    with pytest.raises(psycopg.errors.RestrictViolation):
        _sql(
            url,
            "update rma.equivalencia_modelo set motivo = 'otro' where id = %s",
            (fila[0],),
        )
    with pytest.raises(psycopg.errors.RestrictViolation):
        _sql(url, "delete from rma.equivalencia_modelo")
    with pytest.raises(psycopg.errors.CheckViolation):
        _sql(
            url,
            """
            insert into rma.equivalencia_modelo (id, fuente, clave_origen,
                denominacion_original, estado, metodo, usuario_id, registrada_en)
            select gen_random_uuid(), 'VENTAS_TIPO_PRODUCTO', 'otro', 'x',
                   'APROBADA', 'MANUAL', id, now() from rma.usuario limit 1
            """,
        )


# --- Sincronizacion (C3) -----------------------------------------------------


def test_la_sincronizacion_reutiliza_el_maestro_sin_tocar_gestion_rt(entorno):
    cliente, url, archivos = entorno
    antes = _huella(archivos)
    modelos = _sql(url, "select count(*) from rma.modelo_equipo")
    _sincronizar(cliente)
    vigentes = _vigentes(cliente)
    # Dos productos comerciales del iPhone 12 (distinta subcategoria y
    # color), el mismo MOD; sin crear modelos.
    for clave in (TP_12, TP_12_NUEVO):
        assert vigentes[clave]["estado"] == "APROBADA"
        assert vigentes[clave]["modelo_equipo_id"] == IPHONE_12
        assert vigentes[clave]["metodo"] == "AUTOMATICO"
    assert vigentes[TP_12]["denominacion_original"].startswith("iPhone 12")
    assert "tp_gb" not in vigentes[TP_12]["valores_origen"]
    assert _sql(url, "select count(*) from rma.modelo_equipo") == modelos
    # Gestion RT es de solo lectura: los archivos de origen no cambian.
    assert _huella(archivos) == antes


def test_ambiguo_e_inexistente_no_se_resuelven_solos(entorno):
    cliente, url, _ = entorno
    _sincronizar(cliente)
    vigentes = _vigentes(cliente)
    se = vigentes[TP_SE]
    assert se["estado"] == "AMBIGUA"
    assert se["modelo_equipo_id"] is None
    assert set(se["candidatos"]) == {"MOD-0031", "MOD-0032"}
    dieciocho = vigentes[TP_18]
    assert (dieciocho["estado"], dieciocho["candidatos"]) == ("PENDIENTE", [])
    assert _sql(
        url,
        "select count(*) from rma.modelo_equipo where modelo ~ '18'",
    ) == [(0,)]


def test_sincronizar_otra_vez_no_duplica(entorno):
    cliente, url, _ = entorno
    _sincronizar(cliente)
    filas = _sql(url, "select count(*) from rma.equivalencia_modelo")
    _sincronizar(cliente)
    assert _sql(url, "select count(*) from rma.equivalencia_modelo") == filas
    resumen = ok(cliente.post(f"{RUTA}/propose", json={"usuario_id": ADMINISTRADOR}))
    assert (resumen["nuevas"], resumen["actualizadas"]) == (0, 0)


# --- Administracion ----------------------------------------------------------


def test_administracion_aprueba_corrige_y_descarta(entorno):
    cliente, url, _ = entorno
    _sincronizar(cliente)
    aprobada = ok(_decidir(cliente, TP_SE, "APROBAR", "MOD-0031"))
    assert (aprobada["estado"], aprobada["metodo"]) == ("APROBADA", "MANUAL")
    # Corregir una aprobada exige motivo; otra marca no se acepta.
    assert _decidir(cliente, TP_SE, "APROBAR", "MOD-0032").status_code == 409
    ok(_decidir(cliente, TP_SE, "APROBAR", "MOD-0032", motivo="Es el de 2022"))
    historial = ok(
        cliente.get(f"{RUTA}/{TP_SE}/history", params={"usuario_id": ADMINISTRADOR})
    )
    assert [h["estado"] for h in historial] == ["AMBIGUA", "APROBADA", "APROBADA"]
    assert [h["vigente"] for h in historial] == [False, False, True]
    # Volver a proponer no pisa la decision manual.
    ok(cliente.post(f"{RUTA}/propose", json={"usuario_id": ADMINISTRADOR}))
    assert _vigentes(cliente)[TP_SE]["modelo_equipo_id"] == "MOD-0032"
    # Descartar exige motivo.
    assert _decidir(cliente, TP_18, "DESCARTAR").status_code == 409
    ok(_decidir(cliente, TP_18, "DESCARTAR", motivo="Modelo sin verificar"))
    cambios = ok(
        cliente.get(
            "/api/admin/config-changes",
            params={
                "usuario_id": ADMINISTRADOR,
                "entidad": "EQUIVALENCIA_MODELO",
                "clave": f"VENTAS_TIPO_PRODUCTO/{TP_SE}",
            },
        )
    )
    registrados = [
        (c["campo"], c["valor_anterior"], c["valor_nuevo"]) for c in cambios
    ]
    # La propuesta automatica, la aprobacion y la correccion, auditadas.
    assert ("estado", None, "AMBIGUA") in registrados
    assert ("estado", "AMBIGUA", "APROBADA") in registrados
    assert ("modelo", None, "MOD-0031") in registrados
    assert ("modelo", "MOD-0031", "MOD-0032") in registrados


def test_sin_permiso_no_se_aprueba(entorno):
    cliente, _, _ = entorno
    _sincronizar(cliente)
    respuesta = _decidir(cliente, TP_SE, "APROBAR", "MOD-0031", usuario=RECEPCION)
    assert respuesta.status_code in (403, 409), respuesta.text
    assert _vigentes(cliente)[TP_SE]["estado"] == "AMBIGUA"


def test_el_modelo_inexistente_se_da_de_alta_y_despues_se_asocia(entorno):
    cliente, _, _ = entorno
    _sincronizar(cliente)
    alta = ok(
        cliente.post(
            "/api/admin/device-models",
            json={"usuario_id": ADMINISTRADOR, "marca": "Apple", "modelo": "iPhone 18"},
        )
    )
    # El alta de un equivalente escrito de otra forma se rechaza (C1).
    repetido = cliente.post(
        "/api/admin/device-models",
        json={"usuario_id": ADMINISTRADOR, "marca": "apple", "modelo": "IPHONE18"},
    )
    assert repetido.status_code == 409
    resumen = ok(cliente.post(f"{RUTA}/propose", json={"usuario_id": ADMINISTRADOR}))
    assert resumen["actualizadas"] == 1
    assert _vigentes(cliente)[TP_18]["modelo_equipo_id"] == alta["id"]


# --- Ordenes de Equipos RT (C4) ----------------------------------------------


def _cargar_catalogo(cliente):
    plan = carga.construir_plan(carga.leer())
    ok(
        cliente.post(
            "/api/admin/repair-catalog/load",
            json={"usuario_id": ADMINISTRADOR, "plan": plan},
        )
    )
    tipos = ok(cliente.get("/api/catalogs/repair-types"))
    return {(t["clase_id"], t["variante_id"]): t["id"] for t in tipos if t.get("clase_id")}


def _trabajo(cliente, orden_id, tipo_id):
    return cliente.post(
        f"/api/orders/{orden_id}/details",
        json={"usuario_id": RECEPCION, "tipo_reparacion_id": tipo_id},
    )


def test_la_orden_rt_identifica_el_modelo_y_sus_reparaciones(entorno):
    cliente, url, _ = entorno
    _sincronizar(cliente)
    tipos = _cargar_catalogo(cliente)
    ficha = ok(cliente.get(f"{RUTA_RT}/910001", params={"usuario_id": RECEPCION}))
    assert ficha["modelo_tecnico"]["modelo_equipo_id"] == IPHONE_12
    orden = _crear_orden(cliente, "910001")
    assert orden["equipo"]["modelo_tecnico_id"] == IPHONE_12
    assert orden["producto_rt_id"] == "910001"
    assert _sql(
        url,
        "select m.codigo from rma.orden o join rma.modelo_equipo m on m.id = o.equipo_modelo_equipo_id where o.codigo = %s",
        (orden["id"],),
    ) == [(IPHONE_12,)]
    # Las mismas reglas que una Orden de Cliente Externo.
    bateria = tipos[("CR-001", "APPLE")]
    ok(_trabajo(cliente, orden["id"], bateria))
    multimarca = _trabajo(cliente, orden["id"], tipos[("CR-001", "MULTIMARCA")])
    assert multimarca.status_code == 409
    assert "TRABAJO_INCOMPATIBLE" in multimarca.text
    # Sin modelos nuevos ni compatibilidades duplicadas.
    assert _sql(url, "select count(*) from rma.compatibilidad_reparacion") == [(433,)]
    assert _sql(url, "select count(*) from rma.modelo_equipo") == [(36,)]


def test_sin_equivalencia_aprobada_la_orden_sigue_sin_modelo(entorno):
    cliente, _, _ = entorno
    _sincronizar(cliente)
    tipos = _cargar_catalogo(cliente)
    ficha = ok(cliente.get(f"{RUTA_RT}/910003", params={"usuario_id": RECEPCION}))
    assert ficha["modelo_tecnico"]["modelo_equipo_id"] is None
    assert "ambigua" in ficha["modelo_tecnico"]["motivo"]
    orden = _crear_orden(cliente, "910003")
    assert orden["equipo"]["modelo_tecnico_id"] is None
    # El backend sigue aplicando la compatibilidad: sin modelo, por marca.
    detalle = ok(_trabajo(cliente, orden["id"], tipos[("CR-001", "APPLE")]))
    assert detalle["reparaciones_detail"][0]["origen_precio"] == "PENDIENTE"
    assert _trabajo(cliente, orden["id"], tipos[("CR-001", "MULTIMARCA")]).status_code == 409


def test_aprobar_despues_no_cambia_las_ordenes_creadas(entorno):
    cliente, url, _ = entorno
    _sincronizar(cliente)
    orden = _crear_orden(cliente, "910003")
    ok(_decidir(cliente, TP_SE, "APROBAR", "MOD-0031"))
    leida = ok(cliente.get(f"/api/orders/{orden['id']}"))
    assert leida["equipo"]["modelo_tecnico_id"] is None
    assert leida["equipo"]["modelo"] == orden["equipo"]["modelo"]
    assert _sql(
        url,
        "select equipo_modelo_equipo_id from rma.orden where codigo = %s",
        (orden["id"],),
    ) == [(None,)]


def test_despues_de_inicializar_uat1_la_orden_rt_identifica_su_modelo(entorno):
    """DEC-AJ-44: la inicializacion borra las Ordenes (tambien las de
    Productos RT) y conserva la copia de Productos RT y las equivalencias;
    una Orden nueva de un Producto RT identifica su modelo y ofrece las
    combinaciones del catalogo cargado."""
    from scripts import inicializacion_uat as ini
    from tests.postgres import test_carga_entorno_postgres as tce

    cliente, url, _ = entorno
    _sincronizar(cliente)
    anterior = _crear_orden(cliente, "910002")
    productos = _sql(url, "select count(*) from rma.producto_rt")
    equivalencias = _sql(url, "select count(*) from rma.equivalencia_modelo")
    destino = tce._entorno(url, inicializacion=True)
    previa = ini.inicializar(destino, url, usuario=ADMINISTRADOR)
    assert anterior["id"] in previa["informe"]["ordenes"]["codigos"]
    aplicada = ini.inicializar(
        destino,
        url,
        usuario=ADMINISTRADOR,
        aplicar=True,
        huella=previa["huella"],
        ordenes_descartables=previa["informe"]["ordenes"]["cantidad"],
        autorizacion="PRUEBA-DEC-AJ-44",
        respaldo="local/prueba",
    )
    assert aplicada["verificacion"]["correcta"], aplicada["verificacion"]
    assert _sql(url, "select count(*) from rma.orden") == [(0,)]
    assert _sql(url, "select count(*) from rma.producto_rt") == productos
    assert _sql(url, "select count(*) from rma.equivalencia_modelo") == equivalencias
    # El inventario de solo lectura propone los Productos para los
    # escenarios B (modelo aprobado y compatible) y D (sin aprobar).
    escenarios = ini.inventario_uat1(tce._entorno(url), url)["candidatos_escenarios"]
    b = {x["producto"]: x["modelo_tecnico"] for x in escenarios["b"]}
    assert b.get("910001") == IPHONE_12
    assert not set(b) & {x["producto"] for x in escenarios["d"]}
    tipos = {
        (t["clase_id"], t["variante_id"]): t["id"]
        for t in ok(cliente.get("/api/catalogs/repair-types"))
        if t.get("clase_id")
    }
    orden = _crear_orden(cliente, "910001")
    assert orden["equipo"]["modelo_tecnico_id"] == IPHONE_12
    ok(_trabajo(cliente, orden["id"], tipos[("CR-001", "APPLE")]))
    ok(_trabajo(cliente, orden["id"], tipos[("CR-016", "APPLE")]))
    assert _trabajo(cliente, orden["id"], tipos[("CR-016", "MULTIMARCA")]).status_code == 409
    # El Producto cuya Orden se elimino admite una nueva.
    assert _crear_orden(cliente, "910002")["producto_rt_id"] == "910002"
