"""QA independiente de la etapa 3 de la conciliacion de inventario.

Cada prueba documenta un escenario de riesgo. Las que fallan son
hallazgos (ver el informe de QA); las que pasan, verificaciones. Datos
ficticios y PDF sinteticos; almacenamiento en memoria.
"""

import threading
import time

import pytest

pytest.importorskip("psycopg_pool")
pytest.importorskip("pdfplumber")

import psycopg  # noqa: E402

from app.application import conciliacion_inventario as app_conc  # noqa: E402
from app.storage import AlmacenObjetoInexistenteError  # noqa: E402
from app.storage.documentos import clave_documento  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures.recuento_pdf import pdf_recuento  # noqa: E402
from tests.postgres.test_conciliacion_aplicar_postgres import (  # noqa: E402
    _aplicar,
    _carga_inicial,
    _concilia,
    _escenario,
    _estado,
    _ok,
    _preparar,
    admin,
    api,
    armar,
    base,
    catalogo,
    corpus,
    entorno,
    plantilla,
)
from tests.postgres.test_conciliacion_inventario_postgres import (  # noqa: E402
    MOTIVO_MANUAL,
    _codigos,
    _corte,
    _filas,
    _inventario,
    _vista,
)
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402

__all__ = [
    "admin",
    "api",
    "armar",
    "base",
    "catalogo",
    "corpus",
    "entorno",
    "plantilla",
]


@pytest.fixture(autouse=True)
def _lectura_en_proceso(monkeypatch):
    monkeypatch.setenv("RMA_PDF_LECTURA_AISLADA", "0")


# --- Escenario 11: la carga inicial despues de una conciliacion comun --------


def test_qa_inv_inicial_despues_de_conc_0001_sin_conc_0000(entorno, base):
    """Sin carga inicial, se aplica CONC-0001. Despues un ingreso con la
    referencia de la carga inicial NO se rechaza (el trigger y
    ``_exigir_carga_inicial_abierta`` solo miran CONC-0000) y deja el
    sistema sin salida: toda conciliacion comun bloquea por
    CARGA_INICIAL_SIN_REGISTRAR y CONC-0000 ya no es registrable
    (CARGA_INICIAL_NO_ES_PRIMERA). Los movimientos son inmutables."""
    app, cliente, _ = entorno
    contenido, vista, corte, (a, *_), _ = _escenario(base, cliente)
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )
    # Esperado: rechazado (como despues de CONC-0000). Observado: 200.
    respuesta = cliente.post(
        f"/api/inventory/{a}/receipts",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "cantidad": "1",
            "motivo": "Saldo inicial tardio ficticio",
            "referencia": "INV-INICIAL-2026-12-01",
        },
    )
    aceptado = respuesta.status_code == 200
    siguiente = _corte(base)
    nuevo = pdf_recuento(_filas(_inventario(base)), generado=None)
    comun = _ok(_vista(cliente, nuevo, corte=siguiente.isoformat()))
    inicial = app_conc.previsualizar_carga_inicial(
        app.state.contexto,
        usuario_id=f.ADMINISTRADOR,
        contenido=nuevo,
        corte=siguiente,
        corte_motivo=MOTIVO_MANUAL,
    ).plan
    bloqueado = (
        "CARGA_INICIAL_SIN_REGISTRAR" in _codigos(comun)
        and not inicial.aplicable
    )
    assert not (aceptado and bloqueado), (
        "Un INGRESO INV-INICIAL despues de CONC-0001 se acepto y bloquea "
        f"para siempre: comun={_codigos(comun)}, carga inicial="
        f"{[e.codigo for e in inicial.excepciones]}"
    )


def test_qa_una_referencia_inv_inicial_mal_escrita_bloquea_todo(
    entorno, base
):
    """Antes de cualquier conciliacion: un solo ingreso con una referencia
    INV-INICIAL-… que no es la de la carga (texto libre del ingreso)
    hace que CONC-0000 no sea registrable (ORIGEN_INVALIDO) y que toda
    conciliacion comun bloquee (SIN_REGISTRAR), sin camino de correccion
    (el libro es inmutable y no hay forma de desvincular o anular)."""
    app, cliente, _ = entorno
    corte, referencia, filas = _carga_inicial(base, cliente, app)
    # Un operador escribe mal la referencia de una compra. Correccion de
    # F2: la referencia esta reservada y se rechaza antes de registrarse.
    rechazado = cliente.post(
        "/api/inventory/INS-CI-3/receipts",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "cantidad": "1",
            "motivo": "Compra ficticia",
            "referencia": "inv-inicial-compra-42",
        },
    )
    assert rechazado.status_code == 409, rechazado.text
    contenido = pdf_recuento(filas, generado=None)
    inicial = app_conc.previsualizar_carga_inicial(
        app.state.contexto,
        usuario_id=f.ADMINISTRADOR,
        contenido=contenido,
        corte=corte,
        corte_motivo=MOTIVO_MANUAL,
    ).plan
    comun = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    assert inicial.aplicable or "CARGA_INICIAL_SIN_REGISTRAR" not in _codigos(
        comun
    ), (
        "Sin salida: carga inicial "
        f"{sorted({e.codigo for e in inicial.excepciones})}, comun "
        f"{_codigos(comun)}"
    )


# --- Escenario 11: transaccion SERIALIZABLE contra CONC-0000 -----------------


def _ingreso_crudo(conexion, clave, referencia):
    conexion.execute(
        """
        with accion as (
          insert into rma.accion_usuario
            (usuario_id, rol_codigo, operacion, resultado)
          select u.id, 'ADMINISTRADOR', 'QA_INGRESO', 'CONFIRMADA'
            from rma.usuario u where u.codigo = %(usuario)s
          returning id, usuario_id
        )
        insert into rma.movimiento_inventario
          (codigo, tipo, insumo_id, cantidad, motivo_texto, referencia,
           usuario_id, accion_id)
        select 'MST-QA-' || md5(random()::text), 'INGRESO', i.id, 1,
               'Saldo inicial ficticio', %(referencia)s, a.usuario_id, a.id
          from rma.insumo i, accion a
         where i.clave = %(clave)s
        """,
        {"usuario": f.ADMINISTRADOR, "clave": clave, "referencia": referencia},
    )


@pytest.mark.parametrize("nivel", ["SERIALIZABLE", "REPEATABLE READ"])
def test_qa_transaccion_aislada_contra_conc_0000(entorno, base, nivel):
    """Una transaccion con instantanea tomada antes de CONC-0000 inserta
    despues un INGRESO INV-INICIAL: tiene que fallar (serializacion o
    check), nunca quedar sin vincular."""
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
    assert plan.aplicable, plan.excepciones
    preparado = _preparar(contexto, contenido, corte)
    conexion = psycopg.connect(base)
    try:
        conexion.execute(f"begin isolation level {nivel}")
        (cuenta,) = conexion.execute(
            "select count(*) from rma.conciliacion_inventario"
        ).fetchone()
        assert cuenta == 0  # instantanea tomada antes de CONC-0000
        app_conc.registrar_carga_inicial(
            contexto,
            preparado,
            huella_plan=plan.huella,
            autorizacion="AUT-QA-1",
        )
        error = None
        try:
            _ingreso_crudo(conexion, "INS-CI-3", referencia)
            conexion.commit()
        except psycopg.Error as e:
            error = e
            conexion.rollback()
    finally:
        conexion.close()
    sin_vincular = _sql(
        base,
        "select count(*) from rma.movimiento_inventario m where m.tipo = "
        "'INGRESO' and m.referencia ilike 'INV-INICIAL-%%' and not exists ("
        "select 1 from rma.conciliacion_inventario_movimiento cm where "
        "cm.movimiento_id = m.id)",
    )[0][0]
    assert error is not None and sin_vincular == 0, (
        f"{nivel}: el ingreso entro despues de CONC-0000 "
        f"(sin vincular={sin_vincular})"
    )
    assert getattr(error, "sqlstate", None) in ("40001", "23514"), error


# --- Escenario 3: doble clic con la MISMA clave ------------------------------


def test_qa_doble_clic_con_la_misma_clave(entorno, base):
    _, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    movimientos = _sql(base, "select count(*) from rma.movimiento_inventario")[
        0
    ][0]
    barrera = threading.Barrier(2)
    respuestas = []

    def enviar():
        barrera.wait(10)
        respuestas.append(
            _aplicar(
                cliente,
                contenido,
                vista["huella"],
                clave="misma-clave",
                corte=corte.isoformat(),
            )
        )

    hilos = [threading.Thread(target=enviar) for _ in range(2)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(60)
    assert [r.status_code for r in respuestas] == [201, 201], [
        r.text for r in respuestas
    ]
    assert respuestas[0].json() == respuestas[1].json()
    assert _sql(base, "select count(*) from rma.conciliacion_inventario") == [
        (1,)
    ]
    assert (
        _sql(base, "select count(*) from rma.movimiento_inventario")[0][0]
        == movimientos + respuestas[0].json()["movimientos"]
    )
    assert _concilia(base)


def test_qa_reintento_con_la_misma_clave_sin_permiso(entorno, base):
    """Reintento de red de una aplicacion ya confirmada, cuando el permiso
    cambio entre medio: la respuesta guardada no se devuelve porque
    ``preparar_recuento`` (permiso, lectura del PDF y almacenamiento) corre
    antes de ``con_clave``. Observacion: no se aplica nada de mas."""
    _, cliente, _ = entorno
    inventario = _inventario(base)
    corte = _corte(base)
    contenido = pdf_recuento(_filas(inventario), generado=None)
    vista = _ok(
        _vista(
            cliente, contenido, usuario=f.COORDINADOR, corte=corte.isoformat()
        )
    )
    primera = _aplicar(
        cliente,
        contenido,
        vista["huella"],
        usuario=f.COORDINADOR,
        clave="reintento-1",
        corte=corte.isoformat(),
    )
    assert primera.status_code == 201, primera.text
    _ok(
        cliente.put(
            "/api/admin/permissions/INVENTARIO_CONCILIAR",
            json={"usuario_id": f.ADMINISTRADOR, "roles": ["ADMINISTRADOR"]},
        )
    )
    antes = _estado(base)
    segunda = _aplicar(
        cliente,
        contenido,
        vista["huella"],
        usuario=f.COORDINADOR,
        clave="reintento-1",
        corte=corte.isoformat(),
    )
    assert _estado(base) == antes
    assert segunda.status_code == 201, (
        "El reintento con la misma clave no devuelve la respuesta guardada: "
        f"{segunda.status_code} {segunda.text[:200]}"
    )


# --- Bloqueos: orden de cerrojos con otros flujos ----------------------------


def test_qa_alta_despues_de_modificar_un_producto_bloquea_en_cruz(
    entorno, base, monkeypatch
):
    """Una transaccion (como una importacion de catalogo) modifica un
    producto existente y despues da de alta otro. Si una conciliacion
    empieza entre las dos sentencias, la conciliacion tiene el cerrojo y
    espera la fila; el alta espera el cerrojo: interbloqueo. PostgreSQL
    aborta una de las dos (40P01). Se documenta cual."""
    app, cliente, _ = entorno
    contenido, vista, corte, (a, *_), _ = _escenario(base, cliente)
    resultado = {}
    modificado = threading.Event()

    def importacion():
        conexion = psycopg.connect(base)
        try:
            # Correccion de F6: la importacion del catalogo y los saldos
            # iniciales toman primero el cerrojo compartido
            # (``_esperar_conciliaciones``), como la conciliacion. Una
            # transaccion SQL que no siga ese orden puede interbloquearse
            # y PostgreSQL aborta una (riesgo residual documentado).
            conexion.execute(
                "select id from rma.conciliacion_inventario_cerrojo "
                "where id = 1 for key share"
            )
            conexion.execute(
                "update rma.insumo set nombre = nombre || ' ' "
                "where clave = %s",
                (a,),
            )
            modificado.set()
            time.sleep(1.5)  # la conciliacion ya tomo el cerrojo
            conexion.execute(
                "insert into rma.insumo (clave, codigo, nombre) values "
                "('INS-QA-IMP', 'TST-QA-IMP', 'Producto ficticio importado')"
            )
            conexion.commit()
            resultado["importacion"] = "ok"
        except psycopg.Error as error:
            resultado["importacion"] = error.sqlstate
            conexion.rollback()
        finally:
            conexion.close()

    def aplicar():
        modificado.wait(30)
        resultado["aplicar"] = _aplicar(
            cliente, contenido, vista["huella"], corte=corte.isoformat()
        )

    hilos = [
        threading.Thread(target=importacion),
        threading.Thread(target=aplicar),
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(60)
    r = resultado["aplicar"]
    resultado["aplicar"] = (r.status_code, r.json().get("error", {}))
    print("QA interbloqueo:", resultado)
    # Ninguna de las dos deberia fallar por un interbloqueo.
    assert resultado["importacion"] != "40P01" and r.status_code in (
        201,
        409,
    ), resultado


# --- Escenario 13: limpieza concurrente doble --------------------------------


class _AlmacenGcsSimulado:
    """Como Cloud Storage: borrar un objeto que ya no esta es un 404."""

    def __init__(self, memoria):
        self._m = memoria

    def guardar(self, clave, contenido, tipo):
        self._m.guardar(clave, contenido, tipo)

    def obtener(self, clave):
        return self._m.obtener(clave)

    def listar(self, prefijo):
        return self._m.listar(prefijo)

    def eliminar(self, clave):
        if clave not in self._m.objetos:
            raise AlmacenObjetoInexistenteError("No existe el objeto.")
        self._m.eliminar(clave)


def test_qa_limpieza_con_un_objeto_ya_borrado(entorno, base):
    """Dos limpiezas a la vez (o un objeto que desaparecio entre listar y
    borrar): la segunda recibe 404 al borrar y toda la limpieza termina en
    503, sin auditar lo que si borro."""
    from dataclasses import replace
    from datetime import timedelta

    app, _, almacen = entorno
    simulado = _AlmacenGcsSimulado(almacen)
    contexto = replace(app.state.contexto, fotos=simulado)
    viejo = contexto.ahora() - timedelta(days=3)
    claves = [clave_documento(c * 64) for c in "abc"]
    for clave in claves:
        almacen.guardar(clave, b"%PDF-1.4 huerfano", "application/pdf")
        almacen.fechas[clave] = viejo
    listado = simulado.listar("conciliaciones/")
    # Otra limpieza borra el segundo despues de que esta listo.
    simulado.listar = lambda prefijo: listado
    almacen.eliminar(claves[1])
    error = None
    try:
        app_conc.limpiar_documentos_huerfanos(
            contexto, usuario_id=f.ADMINISTRADOR, aplicar=True
        )
    except Exception as e:  # noqa: BLE001
        error = e
    auditadas = _sql(
        base,
        "select count(*) from rma.accion_usuario where operacion = "
        "'LIMPIAR_DOCUMENTOS_CONCILIACION'",
    )[0][0]
    assert error is None, (
        f"La limpieza fallo con {type(error).__name__}: {error}; quedaron "
        f"{sorted(almacen.objetos)}; auditorias={auditadas}"
    )


# --- Escenario 14: encabezados de la descarga y codigos maliciosos -----------


def test_qa_descarga_con_nombre_malicioso_y_codigos_raros(entorno, base):
    _, cliente, _ = entorno
    contenido, vista, corte, *_ = _escenario(base, cliente)
    respuesta = cliente.post(
        "/api/inventory/reconciliations",
        params={
            "usuario_id": f.ADMINISTRADOR,
            "nombre": "../../x\"; filename*=UTF-8''evil.html\r\nX-QA: 1",
            "huella": vista["huella"],
            "recuento_completo": "true",
            "corte": corte.isoformat(),
            "motivo_corte": MOTIVO_MANUAL,
        },
        content=contenido,
        headers={"content-type": "application/pdf"},
    )
    assert respuesta.status_code == 201, respuesta.text
    descarga = cliente.get(
        "/api/inventory/reconciliations/CONC-0001/document",
        params={"usuario_id": f.ADMINISTRADOR},
    )
    assert descarga.status_code == 200
    assert descarga.content == contenido
    disposicion = descarga.headers["content-disposition"]
    assert disposicion.startswith('attachment; filename="')
    assert disposicion.count('"') == 2 and "\r" not in disposicion
    assert "filename*" not in disposicion.replace('filename="', "")
    assert descarga.headers["cache-control"] == "no-store"
    assert descarga.headers["x-content-type-options"] == "nosniff"
    assert descarga.headers["content-type"] == "application/pdf"
    for codigo in (
        "CONC-0001%2F..%2F..%2Fetc",
        "..%2FCONC-0001",
        "conc-0001",
        "CONC-1",
        "CONC-00001x",
    ):
        r = cliente.get(
            f"/api/inventory/reconciliations/{codigo}/document",
            params={"usuario_id": f.ADMINISTRADOR},
        )
        assert r.status_code in (404, 409), (codigo, r.status_code, r.text)
        assert r.content != contenido
