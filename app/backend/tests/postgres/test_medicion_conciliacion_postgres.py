"""B7 con PostgreSQL: la medicion de la aplicacion por la API real, con la
clave de idempotencia, los bloqueos reales y CONC-0000. Confirma que la
medicion no cambia el resultado, que se emite una vez por operacion con
la correlacion del pedido, que distingue la espera de la retencion de los
bloqueos y que no lleva contenido del PDF. Datos ficticios."""

import json
import threading
import time

import pytest

pytest.importorskip("psycopg_pool")
pytest.importorskip("pdfplumber")

import psycopg  # noqa: E402

from app.application import conciliacion_inventario as app_conc  # noqa: E402
from app.application import medicion_conciliacion as mc  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures.recuento_pdf import pdf_recuento  # noqa: E402
from tests.postgres.test_conciliacion_aplicar_postgres import (  # noqa: E402
    MOTIVO_MANUAL,
    RUTA,
    _carga_inicial,
    _ok,
    _preparar,
    entorno,
)
from tests.postgres.test_conciliacion_inventario_postgres import (  # noqa: E402
    _corte,
    _filas,
    _inventario,
    _vista,
)
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402
from tests.postgres.test_requisitos_pieza_postgres import (  # noqa: E402
    admin,
    api,
    armar,
    base,
    corpus,
    plantilla,
)

__all__ = ["admin", "api", "armar", "base", "corpus", "entorno", "plantilla"]

pytestmark = pytest.mark.postgres


@pytest.fixture(autouse=True)
def _lectura_en_proceso(monkeypatch):
    monkeypatch.setenv("RMA_PDF_LECTURA_AISLADA", "0")


@pytest.fixture
def eventos(monkeypatch):
    vistos: list[tuple[str, dict]] = []

    def registrar(evento, datos):
        vistos.append((evento, dict(datos)))

    monkeypatch.setattr(mc.mediciones, "registrar", registrar)
    monkeypatch.setattr(app_conc.mediciones, "registrar", registrar)
    return vistos


def _de_aplicacion(eventos):
    return [d for e, d in eventos if e == mc.EVENTO]


def _con_diferencias(base, cliente):
    """Un recuento con dos diferencias sobre el inventario ficticio."""
    inventario = _inventario(base)
    claves = list(inventario)[:2]
    cambios = {c: int(inventario[c][1]) + 2 for c in claves}
    corte = _corte(base)
    filas = _filas(inventario, cambios=cambios)
    contenido = pdf_recuento(filas, generado=None)
    vista = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    return contenido, vista, corte


def _post(cliente, contenido, huella, corte, *, completo=True, clave=None,
          correlacion="b7-prueba-0001"):
    encabezados = {"content-type": "application/pdf",
                   "X-Request-ID": correlacion}
    if clave:
        encabezados["Idempotency-Key"] = clave
    return cliente.post(
        RUTA,
        params={
            "usuario_id": f.ADMINISTRADOR,
            "huella": huella,
            "recuento_completo": "true" if completo else "false",
            "corte": corte.isoformat(),
            "motivo_corte": MOTIVO_MANUAL,
        },
        content=contenido,
        headers=encabezados,
    )


def test_aplicada_con_clave_mide_todo_y_no_cambia_el_resultado(
    entorno, base, eventos
):
    _, cliente, _ = entorno
    contenido, vista, corte = _con_diferencias(base, cliente)
    respuesta = _ok(
        _post(cliente, contenido, vista["huella"], corte, clave="b7-clave-1"),
        201,
    )
    ((datos),) = _de_aplicacion(eventos)
    assert datos["resultado"] == mc.APLICADA
    assert datos["confirmada"] is True
    assert datos["correlacion"] == "b7-prueba-0001"
    assert datos["conciliacion"] == respuesta["codigo"]
    movimientos = _sql(
        base,
        "select count(*) from rma.conciliacion_inventario_movimiento cm "
        "join rma.conciliacion_inventario_linea l on l.id = cm.linea_id "
        "join rma.conciliacion_inventario c on c.id = l.conciliacion_id "
        f"where c.codigo = '{respuesta['codigo']}'",
    )[0][0]
    assert datos["movimientos"] == movimientos == 2
    lineas = _sql(
        base, "select count(*) from rma.conciliacion_inventario_linea"
    )[0][0]
    assert datos["productos"] == lineas
    for campo in ("lectura_pdf_ms", "almacenamiento_ms", "lectura_estado_ms",
                  "plan_ms", "documento_ms", "escritura_ms",
                  "espera_cerrojo_ms", "espera_productos_ms",
                  "transaccion_ms", "bloqueo_cerrojo_ms",
                  "bloqueo_productos_ms", "total_ms"):
        assert isinstance(datos[campo], int) and datos[campo] >= 0, campo
    # Se retiene al menos lo que dura la escritura, y la transaccion
    # incluye la espera.
    assert datos["bloqueo_cerrojo_ms"] >= datos["escritura_ms"]
    assert datos["transaccion_ms"] >= datos["espera_bloqueos_ms"]
    # Sin contenido del PDF.
    texto = json.dumps(datos)
    for clave in _inventario(base):
        assert clave not in texto

    # El reintento con la misma clave: repetida, sin transaccion.
    _ok(
        _post(cliente, contenido, vista["huella"], corte, clave="b7-clave-1"),
        201,
    )
    assert _de_aplicacion(eventos)[-1]["resultado"] == mc.REPETIDA
    assert _de_aplicacion(eventos)[-1]["transaccion_ms"] is None


def test_sin_clave_tambien_se_mide(entorno, base, eventos):
    _, cliente, _ = entorno
    contenido, vista, corte = _con_diferencias(base, cliente)
    _ok(_post(cliente, contenido, vista["huella"], corte), 201)
    ((datos),) = _de_aplicacion(eventos)
    assert (datos["resultado"], datos["confirmada"]) == (mc.APLICADA, True)


def test_sin_confirmar_se_rechaza_antes_de_la_transaccion(
    entorno, base, eventos
):
    _, cliente, _ = entorno
    contenido, vista, corte = _con_diferencias(base, cliente)
    r = _post(cliente, contenido, vista["huella"], corte, completo=False)
    assert r.status_code == 409
    ((datos),) = _de_aplicacion(eventos)
    assert (datos["resultado"], datos["codigo"]) == (
        mc.RECHAZADA, "CONFIRMACION_REQUERIDA",
    )
    assert datos["etapa"] == "confirmacion"
    assert datos["transaccion_ms"] is None
    assert datos["espera_bloqueos_ms"] is None
    assert isinstance(datos["almacenamiento_ms"], int)


def test_un_plan_cambiado_se_revierte_y_mide_hasta_la_reversion(
    entorno, base, eventos
):
    _, cliente, _ = entorno
    contenido, _, corte = _con_diferencias(base, cliente)
    r = _post(cliente, contenido, "f" * 64, corte, clave="b7-clave-2")
    assert r.status_code == 409
    ((datos),) = _de_aplicacion(eventos)
    assert (datos["resultado"], datos["codigo"]) == (
        mc.RECHAZADA, "PLAN_CAMBIADO",
    )
    assert datos["confirmada"] is False
    assert datos["bloqueo_cerrojo_ms"] is not None  # retenido hasta revertir
    assert datos["conciliacion"] is None
    assert _sql(base, "select count(*) from rma.conciliacion_inventario") == [
        (0,)
    ]


def test_la_espera_del_cerrojo_se_distingue_de_su_retencion(
    entorno, base, eventos
):
    """Otra sesion retiene el cerrojo 1,5 s: la aplicacion espera eso y
    despues lo retiene solo lo que dura su propia transaccion."""
    _, cliente, _ = entorno
    contenido, vista, corte = _con_diferencias(base, cliente)
    tomado = threading.Event()

    def retener():
        with psycopg.connect(base) as conexion:
            conexion.execute(
                "select id from rma.conciliacion_inventario_cerrojo "
                "where id = 1 for update"
            )
            tomado.set()
            time.sleep(1.5)

    hilo = threading.Thread(target=retener)
    hilo.start()
    assert tomado.wait(10)
    _ok(_post(cliente, contenido, vista["huella"], corte), 201)
    hilo.join()
    ((datos),) = _de_aplicacion(eventos)
    assert datos["espera_cerrojo_ms"] >= 1000
    assert datos["bloqueo_cerrojo_ms"] < datos["espera_cerrojo_ms"]
    assert datos["transaccion_ms"] >= datos["espera_cerrojo_ms"]


def test_conc_0000_se_mide_y_se_confirma_en_el_caso_de_uso(
    entorno, base, eventos
):
    app, cliente, _ = entorno
    contexto = app.state.contexto
    corte, _, filas = _carga_inicial(base, cliente, app)
    contenido = pdf_recuento(filas, generado=None)
    plan = app_conc.previsualizar_carga_inicial(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        contenido=contenido,
        corte=corte,
        corte_motivo=MOTIVO_MANUAL,
    ).plan
    resultado = app_conc.registrar_carga_inicial(
        contexto,
        _preparar(contexto, contenido, corte),
        huella_plan=plan.huella,
        autorizacion="AUT-PRUEBA-B7",
    )
    assert resultado.codigo == "CONC-0000"
    ((datos),) = _de_aplicacion(eventos)
    assert datos["operacion"] == app_conc.OPERACION_CARGA_INICIAL
    assert (datos["resultado"], datos["confirmada"]) == (mc.APLICADA, True)
    assert (datos["conciliacion"], datos["movimientos"]) == ("CONC-0000", 0)
    assert "AUT-PRUEBA-B7" not in json.dumps(datos)
    # Repetida con el mismo archivo: ya registrada, sin cambios.
    app_conc.registrar_carga_inicial(
        contexto,
        _preparar(contexto, contenido, corte),
        huella_plan=plan.huella,
        autorizacion="AUT-PRUEBA-B7",
    )
    assert _de_aplicacion(eventos)[-1]["resultado"] == mc.YA_REGISTRADA
