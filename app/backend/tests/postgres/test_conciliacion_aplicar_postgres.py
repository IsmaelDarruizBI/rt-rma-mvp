"""Aplicacion de la conciliacion de inventario sobre PostgreSQL (etapa 3,
DEC-AJ-59 a 68). Datos ficticios y PDF sinteticos; almacenamiento en
memoria.

- todo o nada: un fallo a mitad de camino no deja ajustes, conciliacion
  ni vinculos; la huella del plan y la confirmacion de recuento completo;
- concurrencia: dos conciliaciones, doble clic y reintento, consumos e
  ingresos durante la aplicacion, altas de productos, permisos y
  exclusiones que cambian entre la vista previa y la aplicacion;
- el PDF original: falla al guardarlo, falla despues de guardarlo, limpieza
  de huerfanos concurrente, integridad y autorizacion de la descarga;
- el snapshot es inmutable y no depende del catalogo; el libro concilia;
- CONC-0000: registro sin tocar movimientos, idempotente, coherente con el
  recuento, y la carga inicial no se reabre.
"""

import threading
import time
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

pytest.importorskip("psycopg_pool")
pytest.importorskip("pdfplumber")

import psycopg  # noqa: E402

from app.application import conciliacion_inventario as app_conc  # noqa: E402
from app.domain.models.recuento import huella_de  # noqa: E402
from app.services import inventario_operativo  # noqa: E402
from app.services.conciliacion_inventario import (  # noqa: E402
    RecuentoInvalidoError,
)
from app.storage import AlmacenFotosError, AlmacenFotosMemoria  # noqa: E402
from app.storage.documentos import clave_documento  # noqa: E402
from app.storage.postgres.conciliaciones import (  # noqa: E402
    PostgresConciliacionesRepository,
)
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures.recuento_pdf import fila, pdf_recuento  # noqa: E402
from tests.postgres.test_conciliacion_inventario_postgres import (  # noqa: E402
    MOTIVO_MANUAL,
    _codigos,
    _corte,
    _filas,
    _ingreso,
    _ingreso_inicial,
    _inventario,
    _libre,
    _linea,
    _productos,
    _vista,
)
from tests.postgres.test_ordenes_postgres import _ejecutar, _sql  # noqa: E402
from tests.postgres.test_requisitos_pieza_postgres import (  # noqa: E402
    _elegir,
    _iniciar,
    _orden,
    admin,
    api,
    armar,
    base,
    catalogo,
    corpus,
    plantilla,
)

__all__ = ["admin", "api", "armar", "base", "catalogo", "corpus", "plantilla"]

RUTA = "/api/inventory/reconciliations"


@pytest.fixture(autouse=True)
def _lectura_en_proceso(monkeypatch):
    # Un proceso por lectura demoraria cada caso; la lectura aislada tiene
    # su prueba propia (test_lectura_aislada_en_la_api).
    monkeypatch.setenv("RMA_PDF_LECTURA_AISLADA", "0")


@pytest.fixture
def entorno(admin):
    app, cliente = admin
    contexto = app.state.contexto
    almacen = AlmacenFotosMemoria()
    app.state.contexto = replace(
        contexto,
        conciliaciones=PostgresConciliacionesRepository(
            contexto.unidad_de_trabajo
        ),
        fotos=almacen,
    )
    return app, cliente, almacen


def _ok(respuesta, estado=200) -> dict:
    assert respuesta.status_code == estado, respuesta.text
    return respuesta.json()


def _error(respuesta, estado=409) -> str:
    assert respuesta.status_code == estado, respuesta.text
    return respuesta.json()["error"]["codigo"]


def _aplicar(
    cliente,
    contenido,
    huella,
    *,
    usuario=f.ADMINISTRADOR,
    clave=None,
    completo=True,
    **params,
):
    if "corte" in params and "motivo_corte" not in params:
        params["motivo_corte"] = MOTIVO_MANUAL
    encabezados = {"content-type": "application/pdf"}
    if clave:
        encabezados["Idempotency-Key"] = clave
    return cliente.post(
        RUTA,
        params={
            "usuario_id": usuario,
            "nombre": "recuento.pdf",
            "huella": huella,
            "recuento_completo": "true" if completo else "false",
            **params,
        },
        content=contenido,
        headers=encabezados,
    )


def _estado(base) -> tuple:
    """Lo que una aplicacion rechazada no puede cambiar."""
    return tuple(
        _sql(base, sql)[0]
        for sql in (
            "select count(*) from rma.movimiento_inventario",
            "select count(*) from rma.conciliacion_inventario",
            "select count(*) from rma.conciliacion_inventario_linea",
            "select count(*) from rma.conciliacion_inventario_movimiento",
            "select md5(string_agg(clave || ':' || stock_fisico || ':' || "
            "stock_reservado, ',' order by clave)) from rma.insumo",
        )
    )


def _concilia(base) -> bool:
    ((todo,),) = _sql(
        base, "select bool_and(concilia) from rma.v_conciliacion_inventario"
    )
    return bool(todo)


def _stock(base, clave) -> Decimal:
    ((fisico,),) = _sql(
        base, "select stock_fisico from rma.insumo where clave = %s", (clave,)
    )
    return fisico


def _escenario(base, cliente):
    """Un recuento con diferencias: el primer producto libre +2, el segundo
    -1 (si tiene stock) y el tercero ausente. Devuelve el PDF, la vista y
    las claves. Tres productos ficticios con stock, para no depender del
    corpus."""
    _productos(base, "INS-ESC-1", "INS-ESC-2", "INS-ESC-3")
    for clave in ("INS-ESC-1", "INS-ESC-2", "INS-ESC-3"):
        _ingreso(cliente, clave, 5)
    inventario = _inventario(base)
    a, b, c = "INS-ESC-1", "INS-ESC-2", "INS-ESC-3"
    fisico = {k: int(v[1]) for k, v in inventario.items()}
    cambios = {a: fisico[a] + 2}
    if fisico[b] > 0:
        cambios[b] = fisico[b] - 1
    corte = _corte(base)
    contenido = pdf_recuento(
        _filas(inventario, cambios=cambios, sin={c}), generado=None
    )
    vista = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    return contenido, vista, corte, (a, b, c), fisico


# --- Aplicacion completa -----------------------------------------------------


def test_aplica_todo_el_plan_con_snapshot_documento_y_auditoria(entorno, base):
    _, cliente, almacen = entorno
    contenido, vista, corte, (a, b, c), fisico = _escenario(base, cliente)
    assert vista["aplicable"], vista["excepciones"]
    movimientos_antes = _sql(
        base, "select count(*) from rma.movimiento_inventario"
    )[0][0]

    resultado = _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    assert resultado["codigo"] == "CONC-0001"
    con_diferencia = [
        x for x in vista["lineas"] if x.get("diferencia") not in (None, "0")
    ]
    assert resultado["movimientos"] == len(con_diferencia)
    # Un ajuste por producto con diferencia, con la referencia y el motivo.
    ajustes = _sql(
        base,
        "select i.clave, m.tipo, m.cantidad, m.referencia, m.motivo_texto "
        "from rma.movimiento_inventario m join rma.insumo i "
        "on i.id = m.insumo_id where m.referencia = 'CONC-0001' "
        "order by i.clave",
    )
    assert len(ajustes) == len(con_diferencia)
    assert _sql(base, "select count(*) from rma.movimiento_inventario")[0][
        0
    ] == movimientos_antes + len(con_diferencia)
    assert all(
        x[4].startswith("Conciliación de inventario CONC-0001")
        for x in ajustes
    )
    assert _stock(base, a) == fisico[a] + 2
    assert _stock(base, c) == 0
    for linea in vista["lineas"]:
        if linea["producto_id"]:
            assert _stock(base, linea["producto_id"]) == Decimal(
                linea["fisico_despues"]
            )
    assert _concilia(base)

    # Snapshot completo: todo el universo, aun sin diferencia.
    detalle = _ok(
        cliente.get(
            f"{RUTA}/CONC-0001", params={"usuario_id": f.ADMINISTRADOR}
        )
    )
    assert len(detalle["detalle"]) == len(vista["lineas"])
    ausente = [x for x in detalle["detalle"] if x["producto_id"] == c][0]
    assert ausente["presente_en_archivo"] is False
    assert ausente["contada"] == "0"
    assert ausente["fisico_despues"] == "0"
    assert detalle["corte_motivo"] == MOTIVO_MANUAL
    assert detalle["generado_en"] is None
    assert detalle["indicadores"]["productos_conciliados"] == len(
        _inventario(base)
    )
    assert detalle["indicadores"]["ausencias"]["productos_ausentes"] == 1
    movimientos = _ok(
        cliente.get(
            f"{RUTA}/CONC-0001/movements",
            params={"usuario_id": f.ADMINISTRADOR},
        )
    )
    assert len(movimientos) == len(con_diferencia)

    # El original, por su huella, verificado al descargar.
    huella = huella_de(contenido)
    assert almacen.objetos[clave_documento(huella)][0] == contenido
    descarga = cliente.get(
        f"{RUTA}/CONC-0001/document", params={"usuario_id": f.ADMINISTRADOR}
    )
    assert descarga.status_code == 200
    assert descarga.content == contenido
    assert descarga.headers["content-type"] == "application/pdf"
    assert "attachment" in descarga.headers["content-disposition"]

    # Auditoria: la accion del comando y la de la descarga.
    operaciones = {
        o
        for (o,) in _sql(
            base,
            "select operacion from rma.accion_usuario where operacion in "
            "('CONCILIAR_INVENTARIO', 'DESCARGAR_DOCUMENTO_CONCILIACION')",
        )
    }
    assert operaciones == {
        "CONCILIAR_INVENTARIO",
        "DESCARGAR_DOCUMENTO_CONCILIACION",
    }
    historial = _ok(cliente.get(RUTA, params={"usuario_id": f.ADMINISTRADOR}))
    assert [h["codigo"] for h in historial] == ["CONC-0001"]


def test_exige_confirmar_el_recuento_completo(entorno, base):
    _, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    antes = _estado(base)
    codigo = _error(
        _aplicar(
            cliente,
            contenido,
            vista["huella"],
            completo=False,
            corte=corte.isoformat(),
        )
    )
    assert codigo == "CONFIRMACION_REQUERIDA"
    assert _estado(base) == antes


def test_un_plan_con_excepciones_generales_no_se_aplica(entorno, base):
    """DEC-AJ-74: solo las generales bloquean (y solo ellas se nombran)."""
    _, cliente, _ = entorno
    inventario = _inventario(base)
    corte = _corte(base)
    contenido = pdf_recuento(
        _filas(inventario) + [fila("PEND-01", 4)], generado=None
    )
    sin_motivo = {"corte": corte.isoformat(), "motivo_corte": ""}
    vista = _ok(_vista(cliente, contenido, **sin_motivo))
    assert _codigos(vista) == ["CORTE_SIN_JUSTIFICACION", "SKU_DESCONOCIDO"]
    assert not vista["aplicable"]
    antes = _estado(base)
    respuesta = _aplicar(cliente, contenido, vista["huella"], **sin_motivo)
    assert _error(respuesta) == "PLAN_NO_APLICABLE"
    mensaje = respuesta.json()["error"]["mensaje"]
    assert "CORTE_SIN_JUSTIFICACION" in mensaje
    assert "SKU_DESCONOCIDO" not in mensaje
    assert _estado(base) == antes


def test_ausentes_y_ceros_explicitos(entorno, base):
    _, cliente, _ = entorno
    inventario = _inventario(base)
    libres = [k for k in _libre(inventario) if int(inventario[k][1]) > 0]
    explicito, ausente = libres[:2]
    corte = _corte(base)
    contenido = pdf_recuento(
        _filas(inventario, cambios={explicito: 0}, sin={ausente}),
        generado=None,
    )
    vista = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    assert _linea(vista, explicito)["cero_explicito"] is True
    assert _linea(vista, ausente)["cero_por_ausencia"] is True
    assert vista["ausencias"]["productos_ausentes"] == 1
    assert vista["ausencias"]["ausentes_con_ajuste_negativo"] == 1
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    assert _stock(base, explicito) == 0
    assert _stock(base, ausente) == 0
    filas = dict(
        _sql(
            base,
            "select producto_codigo, presente_en_archivo from "
            "rma.conciliacion_inventario_linea where producto_codigo in "
            "(%s, %s)",
            (inventario[explicito][0], inventario[ausente][0]),
        )
    )
    assert filas == {
        inventario[explicito][0]: True,
        inventario[ausente][0]: False,
    }


# --- Atomicidad --------------------------------------------------------------


def test_un_fallo_en_un_ajuste_intermedio_revierte_todo(
    entorno, base, monkeypatch
):
    """El segundo ajuste repite el codigo del primero: el trigger del libro
    lo rechaza a mitad del lote y no queda nada."""
    _, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    assert vista["indicadores"]["productos_con_diferencias"] >= 2
    antes = _estado(base)
    monkeypatch.setattr(
        inventario_operativo, "nuevo_id", lambda _: "MST-REPETIDO"
    )
    respuesta = _aplicar(
        cliente, contenido, vista["huella"], corte=corte.isoformat()
    )
    assert respuesta.status_code >= 409, respuesta.text
    assert _estado(base) == antes
    assert _concilia(base)


def test_un_fallo_despues_de_los_ajustes_revierte_todo(
    entorno, base, monkeypatch
):
    """Falla la verificacion final: ni ajustes, ni conciliacion, ni
    vinculos. El PDF queda guardado y un reintento lo reutiliza."""
    app, cliente, almacen = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    antes = _estado(base)
    repo = app.state.contexto.conciliaciones

    def descuadrado():
        return ["INS-FICTICIO"]

    monkeypatch.setattr(repo, "saldos_descuadrados", descuadrado)
    respuesta = _aplicar(
        cliente, contenido, vista["huella"], corte=corte.isoformat()
    )
    assert respuesta.status_code == 500, respuesta.text
    assert _estado(base) == antes
    clave = clave_documento(huella_de(contenido))
    assert clave in almacen.objetos  # huerfano controlado
    monkeypatch.undo()
    monkeypatch.setenv("RMA_PDF_LECTURA_AISLADA", "0")
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    assert list(almacen.objetos) == [clave]


# --- Idempotencia ------------------------------------------------------------


def test_archivo_ya_aplicado_no_genera_movimientos(entorno, base):
    _, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    antes = _estado(base)
    respuesta = _aplicar(
        cliente, contenido, vista["huella"], corte=corte.isoformat()
    )
    assert _error(respuesta) == "ARCHIVO_YA_APLICADO"
    assert "CONC-0001" in respuesta.json()["error"]["mensaje"]
    assert _estado(base) == antes
    otra = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    assert _codigos(otra) == ["ARCHIVO_YA_APLICADO"]
    assert otra["lineas"] == []


def test_reintento_con_la_misma_clave_devuelve_lo_mismo(entorno, base):
    _, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    primera = _aplicar(
        cliente,
        contenido,
        vista["huella"],
        clave="conciliar-1",
        corte=corte.isoformat(),
    )
    cuerpo = _ok(primera, 201)
    antes = _estado(base)
    segunda = _aplicar(
        cliente,
        contenido,
        vista["huella"],
        clave="conciliar-1",
        corte=corte.isoformat(),
    )
    assert segunda.status_code == 201
    assert segunda.json() == cuerpo
    assert _estado(base) == antes


def test_doble_clic_concurrente_aplica_una_sola_vez(entorno, base):
    app, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    antes = _sql(base, "select count(*) from rma.movimiento_inventario")[0][0]
    barrera = threading.Barrier(2)
    respuestas = []

    def enviar(clave):
        barrera.wait(10)
        respuestas.append(
            _aplicar(
                cliente,
                contenido,
                vista["huella"],
                clave=clave,
                corte=corte.isoformat(),
            )
        )

    hilos = [
        threading.Thread(target=enviar, args=(c,)) for c in ("a-1", "a-2")
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(60)
    estados = sorted(r.status_code for r in respuestas)
    assert estados == [201, 409], [r.text for r in respuestas]
    perdida = [r for r in respuestas if r.status_code == 409][0]
    assert perdida.json()["error"]["codigo"] in (
        "ARCHIVO_YA_APLICADO",
        "PLAN_CAMBIADO",
    )
    ganadora = [r for r in respuestas if r.status_code == 201][0].json()
    assert _sql(base, "select count(*) from rma.conciliacion_inventario") == [
        (1,)
    ]
    assert (
        _sql(base, "select count(*) from rma.movimiento_inventario")[0][0]
        == antes + ganadora["movimientos"]
    )
    assert _concilia(base)


def test_dos_conciliaciones_simultaneas_de_archivos_distintos(entorno, base):
    app, cliente, _ = entorno
    inventario = _inventario(base)
    a, b = _libre(inventario)[:2]
    corte = _corte(base)
    fisico = {k: int(v[1]) for k, v in inventario.items()}
    pdfs = [
        pdf_recuento(
            _filas(inventario, cambios={a: fisico[a] + 1}), generado=None
        ),
        pdf_recuento(
            _filas(inventario, cambios={b: fisico[b] + 3}), generado=None
        ),
    ]
    vistas = [_ok(_vista(cliente, p, corte=corte.isoformat())) for p in pdfs]
    barrera = threading.Barrier(2)
    respuestas = []

    def enviar(i):
        barrera.wait(10)
        respuestas.append(
            _aplicar(
                cliente, pdfs[i], vistas[i]["huella"], corte=corte.isoformat()
            )
        )

    hilos = [threading.Thread(target=enviar, args=(i,)) for i in (0, 1)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(60)
    assert sorted(r.status_code for r in respuestas) == [201, 409]
    perdida = [r for r in respuestas if r.status_code == 409][0]
    assert perdida.json()["error"]["codigo"] == "PLAN_CAMBIADO"
    assert _sql(base, "select codigo from rma.conciliacion_inventario") == [
        ("CONC-0001",)
    ]
    assert _concilia(base)


# --- Cambios entre la vista previa y la aplicacion ---------------------------


def test_un_ingreso_despues_de_la_vista_previa_cambia_el_plan(entorno, base):
    _, cliente, _ = entorno
    contenido, vista, corte, (a, *_), _ = _escenario(base, cliente)
    _ingreso(cliente, a, 1)
    antes = _estado(base)
    assert (
        _error(
            _aplicar(
                cliente, contenido, vista["huella"], corte=corte.isoformat()
            )
        )
        == "PLAN_CAMBIADO"
    )
    assert _estado(base) == antes


def test_un_alta_de_producto_despues_de_la_vista_previa(entorno, base):
    _, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    _productos(base, "INS-NUEVO-1")
    antes = _estado(base)
    assert (
        _error(
            _aplicar(
                cliente, contenido, vista["huella"], corte=corte.isoformat()
            )
        )
        == "PLAN_CAMBIADO"
    )
    assert _estado(base) == antes


def test_un_cambio_de_exclusiones_despues_de_la_vista_previa(entorno, base):
    _, cliente, _ = entorno
    inventario = _inventario(base)
    corte = _corte(base)
    contenido = pdf_recuento(
        _filas(inventario) + [fila("SRV-ENVIO", 1)], generado=None
    )
    exclusion = _ok(
        cliente.post(
            "/api/inventory/exclusions",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "sku": "SRV-ENVIO",
                "motivo": "Servicio de envío ficticio",
            },
        ),
        201,
    )
    vista = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    assert vista["aplicable"], vista["excepciones"]
    _ok(
        cliente.put(
            f"/api/inventory/exclusions/{exclusion['id']}",
            json={"usuario_id": f.ADMINISTRADOR, "motivo": "Otro motivo"},
        )
    )
    antes = _estado(base)
    assert (
        _error(
            _aplicar(
                cliente, contenido, vista["huella"], corte=corte.isoformat()
            )
        )
        == "PLAN_CAMBIADO"
    )
    assert _estado(base) == antes


def test_un_cambio_de_permisos_despues_de_la_vista_previa(entorno, base):
    _, cliente, _ = entorno
    inventario = _inventario(base)
    corte = _corte(base)
    contenido = pdf_recuento(_filas(inventario), generado=None)
    vista = _ok(
        _vista(
            cliente, contenido, usuario=f.COORDINADOR, corte=corte.isoformat()
        )
    )
    _ok(
        cliente.put(
            "/api/admin/permissions/INVENTARIO_CONCILIAR",
            json={"usuario_id": f.ADMINISTRADOR, "roles": ["ADMINISTRADOR"]},
        )
    )
    antes = _estado(base)
    respuesta = _aplicar(
        cliente,
        contenido,
        vista["huella"],
        usuario=f.COORDINADOR,
        corte=corte.isoformat(),
    )
    assert respuesta.status_code == 409, respuesta.text
    assert "requiere el rol" in respuesta.json()["error"]["mensaje"]
    assert _estado(base) == antes
    # Un rol que nunca lo tuvo, tampoco.
    assert (
        _aplicar(
            cliente,
            contenido,
            vista["huella"],
            usuario=f.TECNICO,
            corte=corte.isoformat(),
        ).status_code
        == 409
    )


# --- Concurrencia con la operacion -------------------------------------------


def _aplicacion_lenta(monkeypatch, demora, dentro):
    """La aplicacion se detiene ``demora`` segundos dentro de la
    transaccion, con el cerrojo y los productos bloqueados."""
    original = app_conc._asegurar_documento

    def lenta(documentos, preparado):
        clave = original(documentos, preparado)
        dentro.set()
        time.sleep(demora)
        return clave

    monkeypatch.setattr(app_conc, "_asegurar_documento", lenta)


def test_un_ingreso_concurrente_espera_y_el_libro_concilia(
    entorno, base, monkeypatch
):
    app, cliente, _ = entorno
    contenido, vista, corte, (a, *_), fisico = _escenario(base, cliente)
    dentro = threading.Event()
    _aplicacion_lenta(monkeypatch, 2.0, dentro)
    tiempos = {}

    def aplicar():
        r = _aplicar(
            cliente, contenido, vista["huella"], corte=corte.isoformat()
        )
        tiempos["aplicar"] = (time.monotonic(), r.status_code)

    def ingresar():
        dentro.wait(30)
        _ingreso(cliente, a, 5)
        tiempos["ingreso"] = time.monotonic()

    hilos = [
        threading.Thread(target=aplicar),
        threading.Thread(target=ingresar),
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(60)
    assert tiempos["aplicar"][1] == 201
    # El ingreso espero al bloqueo del producto y entro despues.
    assert tiempos["ingreso"] >= tiempos["aplicar"][0] - 0.5
    assert _stock(base, a) == fisico[a] + 2 + 5
    assert _concilia(base)


def test_una_reserva_concurrente_espera_y_las_reservas_no_cambian(
    entorno, catalogo, base, monkeypatch
):
    app, cliente, _ = entorno
    _, _, acme, *_ = catalogo
    inventario = _inventario(base)
    corte = _corte(base)
    contenido = pdf_recuento(_filas(inventario), generado=None)
    vista = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    assert vista["aplicable"], vista["excepciones"]
    orden_id = _orden(cliente)
    dentro = threading.Event()
    _aplicacion_lenta(monkeypatch, 2.0, dentro)
    resultado = {}

    def aplicar():
        resultado["aplicar"] = _aplicar(
            cliente, contenido, vista["huella"], corte=corte.isoformat()
        ).status_code

    def reservar():
        dentro.wait(30)
        f.ok(_elegir(cliente, orden_id, acme))
        _iniciar(cliente, orden_id)
        resultado["reserva"] = True

    hilos = [
        threading.Thread(target=aplicar),
        threading.Thread(target=reservar),
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(90)
    # La vista previa se hizo antes de que la Orden existiera: si la reserva
    # hubiera entrado antes, el plan habria cambiado.
    assert resultado == {"aplicar": 201, "reserva": True}
    ((reservado,),) = _sql(
        base,
        "select stock_reservado from rma.insumo where clave = %s",
        (acme,),
    )
    assert reservado == 1
    assert _concilia(base)


def test_un_alta_de_producto_espera_a_la_conciliacion(
    entorno, base, monkeypatch
):
    _, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    dentro = threading.Event()
    _aplicacion_lenta(monkeypatch, 2.0, dentro)
    tiempos = {}

    def aplicar():
        r = _aplicar(
            cliente, contenido, vista["huella"], corte=corte.isoformat()
        )
        tiempos["aplicar"] = (time.monotonic(), r.status_code)

    def alta():
        dentro.wait(30)
        _productos(base, "INS-DURANTE")
        tiempos["alta"] = time.monotonic()

    hilos = [threading.Thread(target=aplicar), threading.Thread(target=alta)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(60)
    assert tiempos["aplicar"][1] == 201
    assert tiempos["alta"] >= tiempos["aplicar"][0] - 0.5
    # El producto nuevo no esta en CONC-0001: se creo despues.
    assert _sql(
        base,
        "select count(*) from rma.conciliacion_inventario_linea l join "
        "rma.insumo i on i.id = l.insumo_id where i.clave = 'INS-DURANTE'",
    ) == [(0,)]


def test_un_alta_sin_confirmar_hace_esperar_a_la_conciliacion(entorno, base):
    """Un alta abierta (sin COMMIT) cuando empieza la aplicacion: la
    conciliacion espera el cerrojo, despues ve el producto y el plan
    cambio. Nunca se aplica un plan sin un producto confirmado."""
    _, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    antes = _estado(base)
    abierta = threading.Event()
    soltar = threading.Event()

    def alta_lenta():
        with psycopg.connect(base) as conexion:
            conexion.execute(
                "insert into rma.insumo (clave, codigo, nombre) values "
                "('INS-LENTO', 'TST-LENTO', 'Producto ficticio lento')"
            )
            abierta.set()
            soltar.wait(30)
            conexion.commit()

    hilo = threading.Thread(target=alta_lenta)
    hilo.start()
    abierta.wait(30)
    resultado = {}

    def aplicar():
        resultado["r"] = _aplicar(
            cliente, contenido, vista["huella"], corte=corte.isoformat()
        )

    aplicador = threading.Thread(target=aplicar)
    aplicador.start()
    time.sleep(1.5)
    assert "r" not in resultado  # espera el cerrojo
    soltar.set()
    hilo.join(30)
    aplicador.join(60)
    assert _error(resultado["r"]) == "PLAN_CAMBIADO"
    assert _estado(base)[:4] == antes[:4]


# --- Documento original ------------------------------------------------------


class _AlmacenQueFalla(AlmacenFotosMemoria):
    def guardar(self, clave, contenido, tipo):
        raise AlmacenFotosError("Cloud Storage no respondio (prueba).")


def test_si_no_se_puede_guardar_el_pdf_no_se_aplica_nada(entorno, base):
    app, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    app.state.contexto = replace(app.state.contexto, fotos=_AlmacenQueFalla())
    antes = _estado(base)
    respuesta = _aplicar(
        cliente, contenido, vista["huella"], corte=corte.isoformat()
    )
    assert _error(respuesta, 503) == "DOCUMENTO_NO_DISPONIBLE"
    assert _estado(base) == antes


def test_si_el_pdf_desaparece_antes_de_la_transaccion_se_repone(entorno, base):
    """La limpieza gano la carrera antes del cerrojo: con el cerrojo tomado,
    la aplicacion lo vuelve a guardar y confirma con el documento."""
    app, _, almacen = entorno
    cliente = entorno[1]
    contenido, vista, corte, *_ = _escenario(base, cliente)
    contexto = app.state.contexto
    preparado = app_conc.preparar_recuento(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        contenido=contenido,
        nombre_archivo="recuento.pdf",
        corte=corte,
        corte_motivo=MOTIVO_MANUAL,
    )
    almacen.eliminar(preparado.objeto_clave)
    app_conc.aplicar_conciliacion(
        contexto,
        preparado,
        huella_plan=vista["huella"],
        recuento_completo_confirmado=True,
    )
    assert almacen.objetos[preparado.objeto_clave][0] == contenido


def test_un_pdf_alterado_en_el_almacenamiento(entorno, base):
    app, cliente, almacen = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    clave = clave_documento(huella_de(contenido))
    almacen.objetos[clave] = (b"%PDF-1.4 otro contenido", "application/pdf")
    antes = _estado(base)
    respuesta = _aplicar(
        cliente, contenido, vista["huella"], corte=corte.isoformat()
    )
    assert respuesta.status_code in (409, 503), respuesta.text
    assert _estado(base) == antes
    # Se repone el original, se aplica, y despues se altera: la descarga lo
    # detecta, no entrega nada y lo audita.
    almacen.objetos[clave] = (contenido, "application/pdf")
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    almacen.objetos[clave] = (contenido + b"x", "application/pdf")
    descarga = cliente.get(
        f"{RUTA}/CONC-0001/document", params={"usuario_id": f.ADMINISTRADOR}
    )
    assert _error(descarga) == "DOCUMENTO_ALTERADO"
    assert _sql(
        base,
        "select resultado from rma.accion_usuario where operacion = "
        "'DESCARGAR_DOCUMENTO_CONCILIACION'",
    ) == [("RECHAZADA",)]
    # Sin el objeto: 503, sin entregar nada.
    del almacen.objetos[clave]
    sin_objeto = cliente.get(
        f"{RUTA}/CONC-0001/document", params={"usuario_id": f.ADMINISTRADOR}
    )
    assert _error(sin_objeto, 503) == "DOCUMENTO_NO_DISPONIBLE"


def test_la_descarga_exige_el_permiso(entorno, base):
    _, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    for ruta in (
        "",
        "/CONC-0001",
        "/CONC-0001/movements",
        "/CONC-0001/document",
    ):
        respuesta = cliente.get(RUTA + ruta, params={"usuario_id": f.TECNICO})
        assert respuesta.status_code == 409, (ruta, respuesta.text)
    assert (
        cliente.get(
            f"{RUTA}/CONC-9999", params={"usuario_id": f.ADMINISTRADOR}
        ).status_code
        == 404
    )
    assert (
        _error(
            cliente.get(
                f"{RUTA}/x' or 1=1", params={"usuario_id": f.ADMINISTRADOR}
            )
        )
        == "CODIGO_INVALIDO"
    )


def test_limpieza_de_huerfanos(entorno, base, monkeypatch):
    app, cliente, almacen = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    usado = clave_documento(huella_de(contenido))
    huerfano = clave_documento("a" * 64)
    reciente = clave_documento("b" * 64)
    almacen.guardar(huerfano, b"%PDF-1.4 viejo", "application/pdf")
    almacen.guardar(reciente, b"%PDF-1.4 nuevo", "application/pdf")
    viejo = app.state.contexto.ahora() - timedelta(days=3)
    almacen.fechas[huerfano] = viejo
    almacen.fechas[usado] = viejo
    informe = _ok(
        cliente.post(
            f"{RUTA}/orphan-documents", params={"usuario_id": f.ADMINISTRADOR}
        )
    )
    assert informe["huerfanos"] == [huerfano]
    assert informe["eliminados"] == []
    assert informe["recientes_conservados"] == [reciente]
    assert huerfano in almacen.objetos  # solo informa
    informe = _ok(
        cliente.post(
            f"{RUTA}/orphan-documents",
            params={"usuario_id": f.ADMINISTRADOR, "aplicar": "true"},
        )
    )
    assert informe["eliminados"] == [huerfano]
    assert set(almacen.objetos) == {usado, reciente}
    assert _sql(
        base,
        "select count(*) from rma.accion_usuario where operacion = "
        "'LIMPIAR_DOCUMENTOS_CONCILIACION'",
    ) == [(1,)]


def test_la_limpieza_concurrente_no_borra_el_pdf_en_aplicacion(
    entorno, base, monkeypatch
):
    """La aplicacion reutiliza un objeto viejo (de un intento fallido) y la
    limpieza corre mientras la transaccion sigue abierta: la limpieza
    espera el cerrojo y despues lo ve referenciado."""
    app, cliente, almacen = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    clave = clave_documento(huella_de(contenido))
    almacen.guardar(clave, contenido, "application/pdf")
    almacen.fechas[clave] = app.state.contexto.ahora() - timedelta(days=3)
    dentro = threading.Event()
    _aplicacion_lenta(monkeypatch, 2.0, dentro)
    resultado = {}

    def aplicar():
        resultado["aplicar"] = _aplicar(
            cliente, contenido, vista["huella"], corte=corte.isoformat()
        ).status_code

    def limpiar():
        dentro.wait(30)
        # Tambien la vio huerfana al listar: solo el cerrojo la protege.
        resultado["limpieza"] = app_conc.limpiar_documentos_huerfanos(
            app.state.contexto, usuario_id=f.ADMINISTRADOR, aplicar=True
        )

    hilos = [
        threading.Thread(target=aplicar),
        threading.Thread(target=limpiar),
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(60)
    assert resultado["aplicar"] == 201
    assert resultado["limpieza"].eliminados == ()
    assert almacen.objetos[clave][0] == contenido


# --- Snapshot e historial ----------------------------------------------------


def test_el_snapshot_es_inmutable_y_no_depende_del_catalogo(entorno, base):
    _, cliente, _ = entorno
    contenido, vista, corte, (a, *_), _ = _escenario(base, cliente)
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    antes = _ok(
        cliente.get(
            f"{RUTA}/CONC-0001", params={"usuario_id": f.ADMINISTRADOR}
        )
    )
    _ejecutar(
        base,
        "update rma.insumo set nombre = 'Renombrado', codigo = 'TST-OTRO' "
        "where clave = %s",
        (a,),
    )
    for sql in (
        "update rma.conciliacion_inventario_linea set contada = 99",
        "delete from rma.conciliacion_inventario_movimiento",
        "update rma.conciliacion_inventario set corte = now()",
        "delete from rma.conciliacion_inventario",
    ):
        with pytest.raises(psycopg.Error):
            _ejecutar(base, sql)
    despues = _ok(
        cliente.get(
            f"{RUTA}/CONC-0001", params={"usuario_id": f.ADMINISTRADOR}
        )
    )
    assert despues == antes
    linea = [x for x in despues["detalle"] if x["producto_id"] == a][0]
    assert linea["producto_nombre"] != "Renombrado"


def test_exclusiones_auditadas_y_copiadas_al_snapshot(entorno, base):
    _, cliente, _ = entorno
    inventario = _inventario(base)
    (codigo_producto,) = [inventario[_libre(inventario)[0]][0]]
    rechazo = cliente.post(
        "/api/inventory/exclusions",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "sku": codigo_producto.lower(),
            "motivo": "No es un servicio",
        },
    )
    assert _error(rechazo) == "EXCLUSION_CON_PRODUCTO"
    creada = _ok(
        cliente.post(
            "/api/inventory/exclusions",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "sku": "SRV-LIMPIEZA",
                "motivo": "Servicio de limpieza ficticio",
            },
        ),
        201,
    )
    repetida = cliente.post(
        "/api/inventory/exclusions",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "sku": "srv-limpieza",
            "motivo": "Otra vez",
        },
    )
    assert _error(repetida) == "EXCLUSION_EXISTENTE"
    corte = _corte(base)
    contenido = pdf_recuento(
        _filas(inventario) + [fila("srv-limpieza", 3)], generado=None
    )
    vista = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    _ok(
        cliente.put(
            f"/api/inventory/exclusions/{creada['id']}",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "motivo": "Motivo nuevo",
                "activo": False,
            },
        )
    )
    detalle = _ok(
        cliente.get(
            f"{RUTA}/CONC-0001", params={"usuario_id": f.ADMINISTRADOR}
        )
    )
    (excluida,) = [x for x in detalle["detalle"] if x["estado"] == "EXCLUIDA"]
    assert excluida["exclusion_sku"] == "SRV-LIMPIEZA"
    assert excluida["exclusion_motivo"] == "Servicio de limpieza ficticio"
    assert excluida["contada"] == "3"
    auditoria = _sql(
        base,
        "select campo, valor_anterior, valor_nuevo from "
        "rma.cambio_configuracion where entidad = 'INVENTARIO_EXCLUSION' "
        "order by secuencia",
    )
    assert auditoria == [
        ("alta", None, "SERVICIO"),
        ("motivo", None, "Servicio de limpieza ficticio"),
        ("motivo", "Servicio de limpieza ficticio", "Motivo nuevo"),
        ("activo", "true", "false"),
    ]
    listado = _ok(
        cliente.get(
            "/api/inventory/exclusions", params={"usuario_id": f.ADMINISTRADOR}
        )
    )
    assert [(e["sku"], e["activo"]) for e in listado] == [
        ("SRV-LIMPIEZA", False)
    ]
    with pytest.raises(psycopg.Error):
        _ejecutar(base, "delete from rma.inventario_exclusion")


def test_cortes_crecientes_entre_conciliaciones(entorno, base):
    _, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    inventario = _inventario(base)
    anterior = pdf_recuento(_filas(inventario) + [], generado=None)
    vista = _ok(
        _vista(
            cliente,
            anterior,
            corte=(corte - timedelta(seconds=1)).isoformat(),
        )
    )
    assert "CORTE_NO_POSTERIOR" in _codigos(vista)
    siguiente = _corte(base)
    vista = _ok(_vista(cliente, anterior, corte=siguiente.isoformat()))
    assert vista["aplicable"], vista["excepciones"]
    assert (
        _ok(
            _aplicar(
                cliente, anterior, vista["huella"], corte=siguiente.isoformat()
            ),
            201,
        )["codigo"]
        == "CONC-0002"
    )
    assert _concilia(base)


def test_lectura_aislada_en_la_api(entorno, base, monkeypatch):
    """El camino de produccion: el PDF se lee en un proceso aparte."""
    monkeypatch.setenv("RMA_PDF_LECTURA_AISLADA", "1")
    _, cliente, _ = entorno
    inventario = _inventario(base)
    corte = _corte(base)
    contenido = pdf_recuento(_filas(inventario), generado=None)
    vista = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    assert vista["aplicable"], vista["excepciones"]
    assert vista["archivo"]["filas"] == len(inventario)


# --- Carga inicial (CONC-0000) -----------------------------------------------


def _carga_inicial(base, cliente, entorno_app):
    """Productos ficticios con su ingreso INV-INICIAL del dia del corte y el
    PDF del recuento que los cuenta. El resto del universo, con lo que tiene
    (el recuento lo cuenta tal cual)."""
    _productos(base, "INS-CI-1", "INS-CI-2", "INS-CI-3")
    corte = _corte(base)
    zona = entorno_app.state.contexto.zona_horaria
    dia = corte.astimezone(zona).date().isoformat()
    referencia = f"INV-INICIAL-{dia}"
    time.sleep(0.3)
    for clave, cantidad in (("INS-CI-1", 7), ("INS-CI-2", 3)):
        _ingreso_inicial(cliente, clave, cantidad, referencia)
    inventario = _inventario(base)
    contadas = {"INS-CI-1": 7, "INS-CI-2": 3, "INS-CI-3": 0}
    filas = [
        fila(codigo, contadas.get(clave, int(fisico)))
        for clave, (codigo, fisico, *_r) in inventario.items()
    ]
    return corte, referencia, filas


def _preparar(contexto, contenido, corte, usuario=f.ADMINISTRADOR):
    return app_conc.preparar_recuento(
        contexto,
        usuario_id=usuario,
        contenido=contenido,
        nombre_archivo="inventario.pdf",
        corte=corte,
        corte_motivo=MOTIVO_MANUAL,
    )


def test_conc_0000_registra_sin_tocar_movimientos_y_es_idempotente(
    entorno, base
):
    app, cliente, almacen = entorno
    contexto = app.state.contexto
    corte, referencia, filas = _carga_inicial(base, cliente, app)
    contenido = pdf_recuento(filas, generado=None)
    # Mientras no se registre, una conciliacion comun bloquea.
    vista = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    assert "CARGA_INICIAL_SIN_REGISTRAR" in _codigos(vista)
    # Sin la fecha efectiva explicita, no hay vista previa de CONC-0000.
    with pytest.raises(RecuentoInvalidoError) as error:
        app_conc.previsualizar_carga_inicial(
            contexto, usuario_id=f.ADMINISTRADOR, contenido=contenido
        )
    assert error.value.codigo == "CORTE_REQUERIDO"
    plan = app_conc.previsualizar_carga_inicial(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        contenido=contenido,
        corte=corte,
        corte_motivo=MOTIVO_MANUAL,
    ).plan
    assert plan.aplicable, plan.excepciones
    vinculadas = {
        x.producto_id: x.movimientos_vinculados
        for x in plan.lineas
        if x.movimientos_vinculados
    }
    assert set(vinculadas) == {"INS-CI-1", "INS-CI-2"}
    libro_antes = _sql(
        base,
        "select codigo, tipo, cantidad, stock_fisico_resultante, "
        "registrado_en from rma.movimiento_inventario order by codigo",
    )
    stock_antes = _estado(base)[4]

    resultado = app_conc.registrar_carga_inicial(
        contexto,
        _preparar(contexto, contenido, corte),
        huella_plan=plan.huella,
        autorizacion="AUT-PRUEBA-1",
    )
    assert (resultado.codigo, resultado.movimientos) == ("CONC-0000", 2)
    # Ningun movimiento creado, modificado ni eliminado.
    assert (
        _sql(
            base,
            "select codigo, tipo, cantidad, stock_fisico_resultante, "
            "registrado_en from rma.movimiento_inventario order by codigo",
        )
        == libro_antes
    )
    assert _estado(base)[4] == stock_antes
    vinculos = _sql(
        base,
        "select m.referencia from rma.conciliacion_inventario_movimiento cm "
        "join rma.movimiento_inventario m on m.id = cm.movimiento_id",
    )
    assert vinculos == [(referencia,), (referencia,)]
    assert _sql(
        base,
        "select fuente, recuento_completo_confirmado from "
        "rma.conciliacion_inventario",
    ) == [("CARGA_INICIAL", True)]
    assert _sql(
        base,
        "select respuesta->>'autorizacion' from rma.accion_usuario where "
        "operacion = 'AUTORIZAR_CARGA_INICIAL_INVENTARIO'",
    ) == [("AUT-PRUEBA-1",)]
    assert clave_documento(huella_de(contenido)) in almacen.objetos

    # Idempotente: con el mismo PDF, la misma CONC-0000 y nada nuevo.
    antes = _estado(base)
    otra = app_conc.registrar_carga_inicial(
        contexto,
        _preparar(contexto, contenido, corte),
        huella_plan=plan.huella,
        autorizacion="AUT-PRUEBA-1",
    )
    assert (otra.codigo, otra.ya_registrada) == ("CONC-0000", True)
    assert _estado(base) == antes

    # El PDF original ya no se puede reprocesar como conciliacion comun, y
    # uno nuevo ya no bloquea por la carga inicial.
    vista = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    assert _codigos(vista) == ["ARCHIVO_YA_APLICADO"]
    assert vista["conciliacion_aplicada"] == "CONC-0000"
    siguiente = _corte(base)
    nuevo = pdf_recuento(list(reversed(filas)), generado=None)
    assert huella_de(nuevo) != huella_de(contenido)
    vista = _ok(_vista(cliente, nuevo, corte=siguiente.isoformat()))
    assert "CARGA_INICIAL_SIN_REGISTRAR" not in _codigos(vista)
    assert vista["aplicable"], vista["excepciones"]
    assert _linea(vista, "INS-CI-1")["diferencia"] == "0"


def test_conc_0000_exige_coincidencia_con_el_recuento(entorno, base):
    app, cliente, _ = entorno
    contexto = app.state.contexto
    corte, _, filas = _carga_inicial(base, cliente, app)
    inventario = _inventario(base)
    codigo = inventario["INS-CI-1"][0]
    distintas = [fila(x[0], 9) if x[0] == codigo else x for x in filas]
    contenido = pdf_recuento(distintas, generado=None)
    plan = app_conc.previsualizar_carga_inicial(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        contenido=contenido,
        corte=corte,
        corte_motivo=MOTIVO_MANUAL,
    ).plan
    assert not plan.aplicable
    assert {e.codigo for e in plan.excepciones} == {
        "CARGA_INICIAL_INCONSISTENTE"
    }
    antes = _estado(base)
    with pytest.raises(RecuentoInvalidoError) as error:
        app_conc.registrar_carga_inicial(
            contexto,
            _preparar(contexto, contenido, corte),
            huella_plan=plan.huella,
            autorizacion="AUT-PRUEBA-2",
        )
    assert error.value.codigo == "PLAN_NO_APLICABLE"
    assert _estado(base) == antes


def test_conc_0000_verifica_el_origen_de_los_ingresos(entorno, base):
    app, cliente, _ = entorno
    contexto = app.state.contexto
    corte, referencia, filas = _carga_inicial(base, cliente, app)
    # Un segundo ingreso de la carga en el mismo producto: no es un evento
    # unico por producto.
    _ingreso_inicial(cliente, "INS-CI-3", 1, referencia)
    _ingreso_inicial(cliente, "INS-CI-1", 1, "INV-INICIAL-2020-01-01")
    plan = app_conc.previsualizar_carga_inicial(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        contenido=pdf_recuento(filas, generado=None),
        corte=corte,
        corte_motivo=MOTIVO_MANUAL,
    ).plan
    codigos = {e.codigo for e in plan.excepciones}
    assert "CARGA_INICIAL_ORIGEN_INVALIDO" in codigos
    assert not plan.aplicable


def test_no_se_reabre_la_carga_inicial_despues_de_conc_0000(entorno, base):
    app, cliente, _ = entorno
    contexto = app.state.contexto
    corte, referencia, filas = _carga_inicial(base, cliente, app)
    contenido = pdf_recuento(filas, generado=None)
    plan = app_conc.previsualizar_carga_inicial(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        contenido=contenido,
        corte=corte,
        corte_motivo=MOTIVO_MANUAL,
    ).plan
    app_conc.registrar_carga_inicial(
        contexto,
        _preparar(contexto, contenido, corte),
        huella_plan=plan.huella,
        autorizacion="AUT-PRUEBA-3",
    )
    antes = _estado(base)
    respuesta = cliente.post(
        "/api/inventory/INS-CI-3/receipts",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "cantidad": "2",
            "motivo": "Saldo inicial tardío",
            "referencia": referencia.lower(),
        },
    )
    assert respuesta.status_code != 200, respuesta.text
    assert _estado(base) == antes
    # Con su origen real, si (``_ingreso`` exige 200).
    _ingreso(cliente, "INS-CI-3", 2, referencia="COMPRA-FICTICIA-1")
    assert _stock(base, "INS-CI-3") == 2
    assert _concilia(base)


def test_la_referencia_de_la_carga_inicial_esta_reservada(entorno, base):
    """DEC-AJ-68 y QA etapa 3 (F1, F2): la aplicacion reserva la referencia
    a la herramienta de saldos iniciales; la base exige el formato exacto y
    la cierra con cualquier conciliacion, no solo con CONC-0000."""
    from app.application.inventario import registrar_ingreso_stock

    app, cliente, _ = entorno
    contexto = app.state.contexto
    contenido, vista, corte, (a, *_), _ = _escenario(base, cliente)
    antes = _estado(base)
    for referencia in ("INV-INICIAL-2026-12-01", "inv-inicial-compra-42"):
        respuesta = cliente.post(
            f"/api/inventory/{a}/receipts",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "cantidad": "1",
                "motivo": "Compra ficticia",
                "referencia": referencia,
            },
        )
        assert _error(respuesta) == "PRECONDICION_INVALIDA", referencia
        assert "reservada" in respuesta.json()["error"]["mensaje"]
    ajuste = cliente.post(
        f"/api/inventory/{a}/adjustments",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "diferencia": "1",
            "motivo": "Ajuste ficticio",
            "referencia": "INV-INICIAL-2026-12-01",
        },
    )
    assert ajuste.status_code == 409, ajuste.text
    # La base, aun desde la herramienta: formato exacto...
    with pytest.raises(Exception):
        registrar_ingreso_stock(
            contexto,
            insumo_id=a,
            usuario_id=f.ADMINISTRADOR,
            cantidad=Decimal(1),
            motivo="Saldo inicial ficticio",
            referencia="INV-INICIAL-compra",
            carga_inicial=True,
        )
    assert _estado(base) == antes
    # ...y cerrada por una conciliacion comun (sin CONC-0000).
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    despues = _estado(base)
    with pytest.raises(Exception) as error:
        registrar_ingreso_stock(
            contexto,
            insumo_id=a,
            usuario_id=f.ADMINISTRADOR,
            cantidad=Decimal(1),
            motivo="Saldo inicial ficticio",
            referencia="INV-INICIAL-2026-12-01",
            carga_inicial=True,
        )
    # El trigger rechaza (check_violation); el mensaje de la base no se
    # expone al cliente.
    assert "23514" in str(error.value)
    assert _estado(base) == despues


def test_conc_0000_solo_es_la_primera(entorno, base):
    app, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    otro = pdf_recuento(_filas(_inventario(base)), generado=None)
    plan = app_conc.previsualizar_carga_inicial(
        app.state.contexto,
        usuario_id=f.ADMINISTRADOR,
        contenido=otro,
        corte=_corte(base),
        corte_motivo=MOTIVO_MANUAL,
    ).plan
    assert [e.codigo for e in plan.excepciones] == [
        "CARGA_INICIAL_NO_ES_PRIMERA"
    ]


# --- Herramienta de linea de comandos ----------------------------------------


def test_herramienta_de_carga_inicial(entorno, base, tmp_path, monkeypatch):
    """vista previa, registro con autorizacion y respaldo, repeticion
    idempotente; un entorno remoto se rechaza antes de conectarse."""
    import json

    from scripts import carga_entorno
    from scripts import conciliacion_inventario as herramienta

    app, cliente, _ = entorno
    corte, _, filas = _carga_inicial(base, cliente, app)
    pdf = tmp_path / "recuento.pdf"
    pdf.write_bytes(pdf_recuento(filas, generado=None))

    def _entorno(remoto):
        return carga_entorno.Entorno(
            nombre="prueba",
            descripcion="Base descartable de la prueba",
            host="127.0.0.1",
            puerto=54329,
            base="prueba",
            usuario_db=None,
            rol_servidor=None,
            remoto=remoto,
            exige_respaldo=False,
            exige_usuario_vinculado=False,
        )

    monkeypatch.setattr(
        carga_entorno, "leer_entornos", lambda *a: {"prueba": _entorno(False)}
    )
    monkeypatch.setattr(carga_entorno, "url_del_entorno", lambda: base)
    monkeypatch.setattr(carga_entorno, "verificar_url", lambda *a: None)
    comunes = [
        "--entorno",
        "prueba",
        "--pdf",
        str(pdf),
        "--usuario",
        f.ADMINISTRADOR,
        "--corte",
        corte.isoformat(),
        "--motivo",
        MOTIVO_MANUAL,
    ]
    informe = tmp_path / "plan.json"
    assert (
        herramienta.main(
            ["carga-inicial", *comunes, "--informe", str(informe)]
        )
        == 0
    )
    plan = json.loads(informe.read_text(encoding="utf-8"))
    assert plan["aplicable"], plan["excepciones"]
    import hashlib

    registrar = [
        "registrar-carga-inicial",
        *comunes,
        "--sha256",
        hashlib.sha256(pdf.read_bytes()).hexdigest(),
        "--huella",
        plan["huella"],
        "--autorizacion",
        "AUT-PRUEBA-4",
        "--respaldo",
        "respaldo-ficticio",
        "--almacen-dir",
        str(tmp_path / "almacen"),
        "--informe",
        str(informe),
    ]
    assert herramienta.main(registrar) == 0
    resultado = json.loads(informe.read_text(encoding="utf-8"))
    assert (resultado["codigo"], resultado["movimientos"]) == ("CONC-0000", 2)
    assert list((tmp_path / "almacen" / "conciliaciones").iterdir())
    assert herramienta.main(registrar) == 0
    assert json.loads(informe.read_text(encoding="utf-8"))["ya_registrada"]
    # Sin respaldo no registra; un entorno remoto no se conecta.
    sin_respaldo = [x if x != "respaldo-ficticio" else " " for x in registrar]
    assert herramienta.main(sin_respaldo) == 2
    monkeypatch.setattr(
        carga_entorno, "leer_entornos", lambda *a: {"prueba": _entorno(True)}
    )
    assert herramienta.main(["carga-inicial", *comunes]) == 2


def test_la_limpieza_no_borra_con_un_respaldo_de_reinicio(entorno, base):
    """QA etapa 3, F10: mientras existe el respaldo del reinicio del UAT,
    sus conciliaciones pueden volver y sus PDF parecen huerfanos."""
    app, cliente, almacen = entorno
    huerfano = clave_documento("d" * 64)
    almacen.guardar(huerfano, b"%PDF-1.4 viejo", "application/pdf")
    almacen.fechas[huerfano] = app.state.contexto.ahora() - timedelta(days=3)
    _ejecutar(base, "create schema rma_respaldo_reinicio")
    respuesta = cliente.post(
        f"{RUTA}/orphan-documents",
        params={"usuario_id": f.ADMINISTRADOR, "aplicar": "true"},
    )
    assert _error(respuesta) == "RESPALDO_DE_REINICIO_PRESENTE"
    assert huerfano in almacen.objetos
    # Solo informar sigue permitido.
    informe = _ok(
        cliente.post(
            f"{RUTA}/orphan-documents", params={"usuario_id": f.ADMINISTRADOR}
        )
    )
    assert informe["huerfanos"] == [huerfano]


# --- Cierre de la etapa 3: ajuste individual y masivo ------------------------


def test_el_ajuste_manual_y_el_de_la_conciliacion_son_equivalentes(
    entorno, base, monkeypatch
):
    """El ajuste manual y el de la conciliacion usan la MISMA regla
    (``registrar_movimiento_operativo``), cada uno con su permiso, y dejan
    el mismo movimiento, los mismos saldos y el libro conciliado. La
    conciliacion solo agrega la persistencia en lote."""
    from app.application import inventario as app_inventario
    from app.services import permisos

    app, cliente, _ = entorno
    _productos(base, "INS-EQ-M", "INS-EQ-C")
    for clave in ("INS-EQ-M", "INS-EQ-C"):
        _ingreso(cliente, clave, 5)
    original = inventario_operativo.registrar_movimiento_operativo
    llamadas = []

    def espia(situacion, **datos):
        llamadas.append((situacion.insumo.id, datos.get("roles")))
        return original(situacion, **datos)

    monkeypatch.setattr(
        app_inventario, "registrar_movimiento_operativo", espia
    )
    monkeypatch.setattr(app_conc, "registrar_movimiento_operativo", espia)

    manual = cliente.post(
        "/api/inventory/INS-EQ-M/adjustments",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "diferencia": "-2",
            "motivo": "Ajuste ficticio",
            "confirmado": True,
        },
    )
    assert manual.status_code == 200, manual.text
    inventario = _inventario(base)
    corte = _corte(base)
    contenido = pdf_recuento(
        _filas(inventario, cambios={"INS-EQ-C": 3}), generado=None
    )
    vista = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    assert vista["indicadores"]["productos_con_diferencias"] == 1
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )

    assert ("INS-EQ-M", None) in llamadas  # roles del ajuste manual
    assert ("INS-EQ-C", permisos.INVENTARIO_CONCILIAR) in llamadas
    movimientos = dict(
        (clave, fila)
        for clave, *fila in _sql(
            base,
            "select i.clave, m.tipo, m.cantidad, m.stock_fisico_anterior, "
            "m.stock_fisico_resultante, m.stock_reservado_resultante "
            "from rma.movimiento_inventario m join rma.insumo i "
            "on i.id = m.insumo_id where i.clave in ('INS-EQ-M', 'INS-EQ-C') "
            "and m.tipo like 'AJUSTE%%'",
        )
    )
    assert movimientos["INS-EQ-M"] == movimientos["INS-EQ-C"]
    assert movimientos["INS-EQ-C"][0] == "AJUSTE_NEGATIVO"
    assert _stock(base, "INS-EQ-M") == _stock(base, "INS-EQ-C") == 3
    assert _concilia(base)


def test_la_auditoria_de_configuracion_incluye_las_exclusiones(entorno, base):
    """Integracion (E4.5): una exclusion auditada no rompe la auditoria de
    configuracion y se consulta filtrada con el permiso de conciliar."""
    _, cliente, _ = entorno
    _ok(
        cliente.post(
            "/api/inventory/exclusions",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "sku": "SRV-AUDITORIA",
                "motivo": "Servicio ficticio",
            },
        ),
        201,
    )
    completa = _ok(
        cliente.get(
            "/api/admin/config-changes",
            params={"usuario_id": f.ADMINISTRADOR},
        )
    )
    assert any(c["entidad"] == "INVENTARIO_EXCLUSION" for c in completa)
    filtrada = _ok(
        cliente.get(
            "/api/admin/config-changes",
            params={
                "usuario_id": f.COORDINADOR,
                "entidad": "INVENTARIO_EXCLUSION",
            },
        )
    )
    assert {c["clave"] for c in filtrada} == {"SRV-AUDITORIA"}
