"""DEC-AJ-73 sobre PostgreSQL: el ajuste por cantidad contada y su
interaccion con la conciliacion. Datos ficticios, PDF sinteticos y
almacenamiento en memoria o en un directorio temporal.

- clave de idempotencia (reintento tras una respuesta perdida, nueva
  confirmacion despues de STOCK_CAMBIADO como otra operacion), dos ajustes
  concurrentes del mismo producto, reservas;
- ajustes antes y despues de CONC-0000 (reconstruccion al corte), entre dos
  conciliaciones comunes, entre la vista previa y la aplicacion
  (PLAN_CAMBIADO) y durante la aplicacion (espera el bloqueo).
"""

import hashlib
import json
import threading
import time
from decimal import Decimal

import pytest

pytest.importorskip("psycopg_pool")
pytest.importorskip("pdfplumber")

from scripts import conciliacion_inventario as herramienta  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures.recuento_pdf import pdf_recuento  # noqa: E402
from tests.postgres.test_conc_0000_herramienta_postgres import (  # noqa: E402
    _preparar,
    usar,
)
from tests.postgres.test_conciliacion_aplicar_postgres import (  # noqa: E402
    MOTIVO_MANUAL,
    _aplicacion_lenta,
    _aplicar,
    _concilia,
    _escenario,
    _estado,
    _stock,
    entorno,
)
from tests.postgres.test_conciliacion_inventario_postgres import (  # noqa: E402
    _corte,
    _filas,
    _inventario,
    _linea,
    _vista,
)
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402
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

__all__ = [
    "admin",
    "api",
    "armar",
    "base",
    "catalogo",
    "corpus",
    "entorno",
    "plantilla",
    "usar",
]

pytestmark = pytest.mark.postgres


def _conteo(cliente, clave, contado, esperado, *, llave=None, **extra):
    cuerpo = {
        "usuario_id": f.ADMINISTRADOR,
        "stock_contado": str(contado),
        "stock_fisico_esperado": str(esperado),
        "motivo": "Conteo ficticio",
        "confirmado": True,
        **extra,
    }
    return cliente.post(
        f"/api/inventory/{clave}/adjustments",
        json=cuerpo,
        headers={"Idempotency-Key": llave} if llave else None,
    )


def _movimientos(base, clave=None) -> int:
    if clave is None:
        return _sql(base, "select count(*) from rma.movimiento_inventario")[0][
            0
        ]
    return _sql(
        base,
        "select count(*) from rma.movimiento_inventario m "
        "join rma.insumo i on i.id = m.insumo_id where i.clave = %s",
        (clave,),
    )[0][0]


# --- Herramienta de CONC-0000 ------------------------------------------------


def _argumentos(comando, pdf, corte, *extra):
    return [
        comando,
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
        *extra,
    ]


def _vista_carga(tmp_path, pdf, corte, *extra):
    informe = tmp_path / "plan.json"
    codigo = herramienta.main(
        _argumentos(
            "carga-inicial", pdf, corte, *extra, "--informe", str(informe)
        )
    )
    assert codigo == 0
    return json.loads(informe.read_text(encoding="utf-8"))


# --- Ajuste por cantidad contada: idempotencia y concurrencia ----------------


def test_reintento_con_la_misma_clave_y_nueva_confirmacion(entorno, base):
    _, cliente, _ = entorno
    clave = f.INSUMO_BATERIA
    fisico = _stock(base, clave)
    contado = fisico + 3

    primera = f.ok(_conteo(cliente, clave, contado, fisico, llave="k-1"))
    # La respuesta se perdio: el reintento con la misma clave devuelve lo
    # mismo y no ajusta dos veces.
    segunda = f.ok(_conteo(cliente, clave, contado, fisico, llave="k-1"))
    assert segunda == primera
    assert _stock(base, clave) == contado
    assert _movimientos(base, clave) == 1 + _movimientos_previos(base, clave)

    # Otro ajuste con el fisico viejo: STOCK_CAMBIADO, con los valores.
    r = _conteo(cliente, clave, fisico, fisico, llave="k-2")
    assert r.status_code == 409
    error = r.json()["error"]
    assert error["codigo"] == "STOCK_CAMBIADO"
    assert Decimal(error["datos"]["stock_fisico"]) == contado
    assert _stock(base, clave) == contado
    # La nueva confirmacion es otra operacion (otro cuerpo, otra clave).
    f.ok(_conteo(cliente, clave, fisico, contado, llave="k-3"))
    assert _stock(base, clave) == fisico
    # La misma clave con otro cuerpo no se reutiliza.
    r = _conteo(cliente, clave, fisico + 1, fisico, llave="k-3")
    assert r.status_code == 422
    assert r.json()["error"]["codigo"] == "CLAVE_REUTILIZADA"
    assert _stock(base, clave) == fisico


def _movimientos_previos(base, clave) -> int:
    """Los movimientos del producto que no son ajustes por conteo."""
    return _sql(
        base,
        "select count(*) from rma.movimiento_inventario m "
        "join rma.insumo i on i.id = m.insumo_id "
        "where i.clave = %s and coalesce(m.motivo_texto, '') <> "
        "'Conteo ficticio'",
        (clave,),
    )[0][0]


def test_dos_ajustes_concurrentes_del_mismo_producto(entorno, base):
    _, cliente, _ = entorno
    clave = f.INSUMO_BATERIA
    fisico = _stock(base, clave)
    otros = _sql(
        base,
        "select clave, stock_fisico, stock_reservado from rma.insumo "
        "where clave <> %s order by clave",
        (clave,),
    )
    barrera = threading.Barrier(2)
    resultados = []

    def ajustar(contado, llave):
        barrera.wait()
        r = _conteo(cliente, clave, contado, fisico, llave=llave)
        resultados.append((contado, r.status_code, r.json()))

    hilos = [
        threading.Thread(target=ajustar, args=(fisico + 2, "c-1")),
        threading.Thread(target=ajustar, args=(fisico + 5, "c-2")),
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(60)
    estados = sorted(r[1] for r in resultados)
    assert estados == [200, 409]
    (ganador,) = [r for r in resultados if r[1] == 200]
    (perdedor,) = [r for r in resultados if r[1] == 409]
    assert perdedor[2]["error"]["codigo"] == "STOCK_CAMBIADO"
    assert _stock(base, clave) == ganador[0]
    # Un solo movimiento, y ningun otro producto cambio.
    assert (
        _sql(
            base,
            "select count(*) from rma.movimiento_inventario "
            "where motivo_texto = 'Conteo ficticio'",
        )[0][0]
        == 1
    )
    assert (
        _sql(
            base,
            "select clave, stock_fisico, stock_reservado from rma.insumo "
            "where clave <> %s order by clave",
            (clave,),
        )
        == otros
    )
    assert _concilia(base)


def test_reservas_y_consumos_con_el_ajuste_por_conteo(catalogo, entorno, base):
    _, _, acme, _, _ = catalogo
    _, cliente, _ = entorno
    orden = _orden(cliente)
    f.ok(_elegir(cliente, orden, acme))
    _iniciar(cliente, orden)  # reserva una pieza acme
    ((fisico, reservado),) = _sql(
        base,
        "select stock_fisico, stock_reservado from rma.insumo "
        "where clave = %s",
        (acme,),
    )
    assert reservado == 1
    reservas = _sql(
        base,
        "select count(*), sum(cantidad) from rma.movimiento_inventario m "
        "join rma.insumo i on i.id = m.insumo_id "
        "where i.clave = %s and m.tipo = 'RESERVA'",
        (acme,),
    )
    # Por debajo de lo reservado, nunca.
    r = _conteo(cliente, acme, reservado - 1, fisico)
    assert r.status_code == 409 and "reservado" in r.json()["error"]["mensaje"]
    # Igual a lo reservado: disponible cero, reservas intactas.
    resultado = f.ok(_conteo(cliente, acme, reservado, fisico))
    assert resultado["insumo"]["disponible"] == "0"
    assert (
        _sql(
            base,
            "select count(*), sum(cantidad) from rma.movimiento_inventario m "
            "join rma.insumo i on i.id = m.insumo_id "
            "where i.clave = %s and m.tipo = 'RESERVA'",
            (acme,),
        )
        == reservas
    )
    assert _concilia(base)


# --- Interaccion con la conciliacion -----------------------------------------


def test_ajuste_entre_la_vista_previa_y_la_aplicacion(entorno, base):
    _, cliente, _ = entorno
    contenido, vista, corte, (a, *_), fisico = _escenario(base, cliente)
    f.ok(_conteo(cliente, a, fisico[a] - 1, fisico[a]))
    antes = _estado(base)
    r = _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat())
    assert r.status_code == 409
    assert r.json()["error"]["codigo"] == "PLAN_CAMBIADO"
    assert _estado(base) == antes


def test_un_ajuste_durante_la_aplicacion_espera_y_ve_el_stock_nuevo(
    entorno, base, monkeypatch
):
    """La conciliacion tiene el producto bloqueado: el ajuste espera, y como
    la conciliacion cambio el fisico, responde STOCK_CAMBIADO (no ajusta
    sobre un stock que el usuario no vio)."""
    _, cliente, _ = entorno
    contenido, vista, corte, (a, *_), fisico = _escenario(base, cliente)
    dentro = threading.Event()
    _aplicacion_lenta(monkeypatch, 2.0, dentro)
    resultados = {}

    def aplicar():
        r = _aplicar(
            cliente, contenido, vista["huella"], corte=corte.isoformat()
        )
        resultados["aplicar"] = (time.monotonic(), r.status_code)

    def ajustar():
        dentro.wait(30)
        r = _conteo(cliente, a, fisico[a] - 1, fisico[a])
        resultados["ajuste"] = (time.monotonic(), r.status_code, r.json())

    hilos = [
        threading.Thread(target=aplicar),
        threading.Thread(target=ajustar),
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(60)
    assert resultados["aplicar"][1] == 201
    assert resultados["ajuste"][0] >= resultados["aplicar"][0] - 0.5
    assert resultados["ajuste"][1] == 409
    assert resultados["ajuste"][2]["error"]["codigo"] == "STOCK_CAMBIADO"
    assert _stock(base, a) == fisico[a] + 2
    assert _concilia(base)


def test_ajustes_antes_y_despues_de_conc_0000_y_entre_conciliaciones(
    entorno, base, tmp_path, usar, capsys
):
    app, cliente, _ = entorno
    corte, _, pdf = _preparar(base, cliente, app, tmp_path)
    usar()
    # Antes de registrar CONC-0000 (despues del corte): 7 -> 5.
    f.ok(_conteo(cliente, "INS-CI-1", 5, 7))
    plan = _vista_carga(tmp_path, pdf, corte)
    assert plan["aplicable"], plan["excepciones"]
    linea = _linea(plan, "INS-CI-1")
    # El stock al corte se reconstruye: contado 7, teorico 7, posteriores -2.
    assert (
        linea["contada"],
        linea["teorico_al_corte"],
        linea["diferencia"],
    ) == (
        "7",
        "7",
        "0",
    )
    assert linea["movimientos_posteriores"] == "-2"
    assert linea["fisico_antes"] == "5"
    codigo = herramienta.main(
        _argumentos(
            herramienta.REGISTRAR,
            pdf,
            corte,
            "--sha256",
            hashlib.sha256(pdf.read_bytes()).hexdigest(),
            "--huella",
            plan["huella"],
            "--autorizacion",
            "AUT-PRUEBA",
            "--respaldo",
            "local",
            "--almacen-dir",
            str(tmp_path / "almacen"),
        )
    )
    assert codigo == 0, capsys.readouterr().err
    assert _stock(base, "INS-CI-1") == 5

    # Despues de CONC-0000: 5 -> 6. La primera conciliacion comun cuenta 6.
    f.ok(_conteo(cliente, "INS-CI-1", 6, 5))
    for numero, (antes, despues) in enumerate(((6, 6), (4, 4)), 1):
        corte_n = _corte(base)
        contenido = pdf_recuento(_filas(_inventario(base)), generado=None)
        vista = f.ok(_vista(cliente, contenido, corte=corte_n.isoformat()))
        assert vista["aplicable"], vista["excepciones"]
        assert _linea(vista, "INS-CI-1")["diferencia"] == "0"
        r = _aplicar(
            cliente, contenido, vista["huella"], corte=corte_n.isoformat()
        )
        assert r.status_code == 201, r.text
        assert _stock(base, "INS-CI-1") == despues
        if numero == 1:
            # Entre dos conciliaciones: 6 -> 4, un movimiento posterior que
            # la siguiente respeta.
            f.ok(_conteo(cliente, "INS-CI-1", 4, 6))
    assert _concilia(base)
