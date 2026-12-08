"""DEC-AJ-74 sobre PostgreSQL: conciliacion parcial automatica.

Datos ficticios y PDF sinteticos; almacenamiento en memoria.

- se ajusta lo valido, en una sola transaccion, y lo dudoso queda en el
  historial con su motivo y sin ningun movimiento;
- productos ausentes con y sin evidencia en el historial, cambios de codigo
  y productos nuevos;
- un ajuste manual posterior al recuento no se corrige dos veces;
- conciliaciones consecutivas, PLAN_CAMBIADO, concurrencia e idempotencia;
- CONC-0000 con SKU pendientes;
- la migracion: historial inmutable, restricciones y compatibilidad con lo
  que escribe la revision anterior.
"""

import hashlib
import json
import threading
from decimal import Decimal

import pytest

pytest.importorskip("psycopg_pool")
pytest.importorskip("pdfplumber")

import psycopg  # noqa: E402

from app.storage.postgres.conciliaciones import (  # noqa: E402
    PostgresConciliacionesRepository,
)
from scripts import conciliacion_inventario as herramienta  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures.recuento_pdf import fila, pdf_recuento  # noqa: E402
from tests.postgres.test_ajuste_conteo_conc0000_postgres import (  # noqa: E402
    _argumentos,
    _conteo,
    _vista_carga,
)
from tests.postgres.test_conc_0000_herramienta_postgres import (  # noqa: E402
    _carga_inicial,
    _preparar,
    usar,
)
from tests.postgres.test_conciliacion_aplicar_postgres import (  # noqa: E402
    RUTA,
    _aplicacion_lenta,
    _aplicar,
    _concilia,
    _estado,
    _lectura_en_proceso,
    _stock,
    entorno,
)
from tests.postgres.test_conciliacion_inventario_postgres import (  # noqa: E402
    _corte,
    _filas,
    _ingreso,
    _ingreso_inicial,
    _inventario,
    _linea,
    _productos,
    _vista,
)
from tests.postgres.test_ordenes_postgres import _ejecutar, _sql  # noqa: E402
from tests.postgres.test_requisitos_pieza_postgres import (  # noqa: E402
    IPHONE_8,
    _alta,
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
    "_lectura_en_proceso",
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

A, B, C = "INS-P-1", "INS-P-2", "INS-P-3"


def _sembrar(base, cliente, cantidad=5):
    _productos(base, A, B, C)
    for clave in (A, B, C):
        _ingreso(cliente, clave, cantidad)


def _pdf(base, *, cambios=None, sin=(), extra=()):
    return pdf_recuento(
        [*_filas(_inventario(base), cambios=cambios, sin=sin), *extra],
        generado=None,
    )


class Recuento:
    """Un PDF con su corte y su vista previa."""

    def __init__(self, base, cliente, contenido, corte=None):
        self.cliente, self.contenido = cliente, contenido
        self.corte = (corte or _corte(base)).isoformat()
        self.ver()

    def ver(self):
        self.vista = f.ok(
            _vista(self.cliente, self.contenido, corte=self.corte)
        )
        return self.vista

    def aplicar(self, **kw):
        return _aplicar(
            self.cliente,
            self.contenido,
            self.vista["huella"],
            corte=self.corte,
            **kw,
        )

    def aplicar_ok(self):
        r = self.aplicar()
        assert r.status_code == 201, r.text
        return r.json()["codigo"]


def _historial(cliente, codigo):
    return f.ok(
        cliente.get(f"{RUTA}/{codigo}", params={"usuario_id": f.ADMINISTRADOR})
    )


def _movidos(base, codigo) -> list[str]:
    """Los productos con un movimiento de esa conciliacion."""
    return [
        clave
        for (clave,) in _sql(
            base,
            "select i.clave from rma.movimiento_inventario m "
            "join rma.insumo i on i.id = m.insumo_id "
            "where m.referencia = %s order by 1",
            (codigo,),
        )
    ]


# --- Validos y excepciones ---------------------------------------------------


def test_ajusta_lo_valido_y_registra_lo_pendiente(entorno, base):
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    _ejecutar(
        base, "update rma.insumo set activo = false where clave = %s", (C,)
    )
    r = Recuento(
        base,
        cliente,
        _pdf(base, cambios={A: 8, C: 1}, extra=[fila("NUEVO-1", 43, "Nuevo")]),
    )
    assert r.vista["aplicable"]
    assert {e["codigo"]: e["bloqueante"] for e in r.vista["excepciones"]} == {
        "SKU_DESCONOCIDO": False,
        "PRODUCTO_INACTIVO_CON_DIFERENCIA": False,
    }
    productos = _sql(base, "select count(*) from rma.insumo")
    codigo = r.aplicar_ok()

    assert _movidos(base, codigo) == [A]
    assert (_stock(base, A), _stock(base, B), _stock(base, C)) == (8, 5, 5)
    assert _sql(base, "select count(*) from rma.insumo") == productos
    assert _sql(base, "select count(*) from rma.inventario_exclusion") == [
        (0,)
    ]
    assert _concilia(base)

    h = _historial(cliente, codigo)
    excepciones = [x for x in h["detalle"] if x["estado"] == "EXCEPCION"]
    assert len(excepciones) == 2
    (pendiente,) = [x for x in excepciones if x["producto_id"] is None]
    assert (pendiente["sku_archivo"], pendiente["contada"]) == (
        "NUEVO-1",
        "43",
    )
    assert pendiente["excepciones"] == ["SKU_DESCONOCIDO"]
    assert "NUEVO-1" in pendiente["motivos"][0]
    inactivo = _linea({"lineas": h["detalle"]}, C)
    assert (inactivo["contada"], inactivo["diferencia"]) == ("1", "-4")
    assert inactivo["fisico_despues"] is None and inactivo["movimientos"] == []
    i = h["indicadores"]
    assert (i["productos_en_excepcion"], i["filas_pendientes"]) == (1, 1)
    assert i["unidades_pendientes"] == "43"
    assert Decimal(i["cobertura_en_unidades"]) < 100
    # Las lineas validas no llevan motivos.
    assert all(
        x["excepciones"] == [] for x in h["detalle"] if x not in excepciones
    )


def test_un_sku_repetido_no_mueve_el_producto(entorno, base):
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    codigo_a = _inventario(base)[A][0]
    r = Recuento(
        base,
        cliente,
        _pdf(base, cambios={A: 1, B: 7}, extra=[fila(codigo_a.lower(), 2)]),
    )
    codigo = r.aplicar_ok()
    assert _movidos(base, codigo) == [B]
    assert _stock(base, A) == 5
    detalle = _historial(cliente, codigo)["detalle"]
    assert _linea({"lineas": detalle}, A)["contada"] is None
    filas = [
        x["contada"]
        for x in detalle
        if x["producto_id"] is None and "SKU_DUPLICADO" in x["excepciones"]
    ]
    assert filas == ["1", "2"]


def test_reservas_y_consumos_de_un_producto_en_excepcion(
    catalogo, entorno, base
):
    """Contado por debajo de lo reservado: no se ajusta, la reserva sigue y
    la Orden la consume; los demas se ajustan."""
    _, _, acme, _, _ = catalogo
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    orden = _orden(cliente)
    f.ok(_elegir(cliente, orden, acme))
    ejecucion = _iniciar(cliente, orden)
    antes = _stock(base, acme)
    r = Recuento(base, cliente, _pdf(base, cambios={A: 6, acme: 0}))
    codigo = r.aplicar_ok()
    assert _movidos(base, codigo) == [A]
    assert _linea(r.vista, acme)["excepciones"] == [
        "FISICO_FINAL_BAJO_RESERVADO"
    ]
    assert _sql(
        base,
        "select stock_fisico, stock_reservado from rma.insumo "
        "where clave = %s",
        (acme,),
    ) == [(antes, 1)]
    f.ok(
        cliente.post(
            f"/api/orders/{orden}/executions/{ejecucion}/complete",
            json={
                "usuario_id": f.TECNICO,
                "insumos_utilizados": [
                    {"insumo_id": acme, "cantidad": "1"},
                    {"insumo_id": f.INSUMO_BATERIA, "cantidad": "1"},
                ],
            },
        )
    )
    assert _stock(base, acme) == antes - 1
    assert _concilia(base)


def test_sin_nada_para_ajustar_igual_queda_registrada(entorno, base):
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    r = Recuento(base, cliente, _pdf(base, extra=[fila("NUEVO-1", 3)]))
    antes = _estado(base)
    codigo = r.aplicar_ok()
    despues = _estado(base)
    assert (despues[0], despues[4]) == (antes[0], antes[4])
    assert _movidos(base, codigo) == []


# --- Ausentes ----------------------------------------------------------------


def test_ausentes_con_y_sin_evidencia_en_conciliaciones_consecutivas(
    entorno, base
):
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    pendiente = [fila("NUEVO-1", 9)]
    # 1. Primera vez que aparece NUEVO-1, y A no figura: podria ser A.
    r1 = Recuento(base, cliente, _pdf(base, sin={A}, extra=pendiente))
    assert _linea(r1.vista, A)["excepciones"] == ["AUSENTE_SIN_EVIDENCIA"]
    codigo = r1.aplicar_ok()
    assert (_movidos(base, codigo), _stock(base, A)) == ([], 5)
    # 2. Otra vez sin A: nunca figuraron juntos, sigue sin ir a cero.
    r2 = Recuento(
        base, cliente, _pdf(base, sin={A}, extra=[fila("NUEVO-1", 8)])
    )
    assert _linea(r2.vista, A)["estado"] == "EXCEPCION"
    r2.aplicar_ok()
    # 3. Figuran los dos: son cosas distintas.
    r3 = Recuento(base, cliente, _pdf(base, extra=pendiente))
    r3.aplicar_ok()
    # 4. Ahora la ausencia de A si significa cero. B tambien tiene evidencia;
    #    un desconocido nuevo se la quita a los dos.
    r4 = Recuento(base, cliente, _pdf(base, sin={A, B}, extra=pendiente))
    assert _linea(r4.vista, A)["estado"] == "AJUSTE_NEGATIVO"
    otro = Recuento(
        base,
        cliente,
        _pdf(base, sin={A, B}, extra=[*pendiente, fila("NUEVO-2", 1)]),
    )
    assert _linea(otro.vista, A)["estado"] == "EXCEPCION"
    r4.ver()
    codigo = r4.aplicar_ok()
    assert _movidos(base, codigo) == [A, B]
    assert (_stock(base, A), _stock(base, B)) == (0, 0)


def test_un_cambio_de_codigo_o_un_producto_nuevo_no_tienen_evidencia(
    entorno, base
):
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    pendiente = [fila("NUEVO-1", 9)]
    Recuento(base, cliente, _pdf(base, extra=pendiente)).aplicar_ok()
    # A cambia de codigo en RMA: en el PDF sigue con el anterior, que ahora
    # es un SKU desconocido, y A parece ausente.
    codigo_viejo = _inventario(base)[A][0]
    _ejecutar(
        base,
        "update rma.insumo set codigo = 'CODIGO-NUEVO' where clave = %s",
        (A,),
    )
    # Y un producto que no existia en la conciliacion anterior.
    _productos(base, "INS-P-9")
    _ingreso(cliente, "INS-P-9", 4)
    r = Recuento(
        base,
        cliente,
        _pdf(
            base,
            sin={A, "INS-P-9"},
            extra=[*pendiente, fila(codigo_viejo, 5)],
        ),
    )
    for clave in (A, "INS-P-9"):
        assert _linea(r.vista, clave)["excepciones"] == [
            "AUSENTE_SIN_EVIDENCIA"
        ]
    assert _movidos(base, r.aplicar_ok()) == []
    # Solo con el pendiente conocido: A cambio de codigo, la evidencia
    # anterior ya no vale; B la conserva.
    r = Recuento(base, cliente, _pdf(base, sin={A, B}, extra=pendiente))
    assert _linea(r.vista, A)["estado"] == "EXCEPCION"
    assert _linea(r.vista, B)["estado"] == "AJUSTE_NEGATIVO"


# --- Ajustes manuales posteriores --------------------------------------------


def test_un_ajuste_manual_posterior_no_se_corrige_dos_veces(entorno, base):
    """El sistema decia 5 y se contaron 3. Antes de aplicar, alguien lo
    ajusta a 3 desde Inventario. Antes quedaba en 1."""
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    r = Recuento(base, cliente, _pdf(base, cambios={A: 3, B: 4}))
    assert _linea(r.vista, A)["estado"] == "AJUSTE_NEGATIVO"
    f.ok(_conteo(cliente, A, 3, 5))
    # La vista previa anterior ya no vale.
    rechazo = r.aplicar()
    assert rechazo.json()["error"]["codigo"] == "PLAN_CAMBIADO"
    r.ver()
    assert _linea(r.vista, A)["excepciones"] == ["AJUSTE_MANUAL_POSTERIOR"]
    codigo = r.aplicar_ok()
    assert _movidos(base, codigo) == [B]
    assert (_stock(base, A), _stock(base, B)) == (3, 4)
    # En la siguiente, el ajuste es anterior al corte: se concilia normal.
    r = Recuento(base, cliente, _pdf(base, cambios={A: 2}))
    assert _linea(r.vista, A)["excepciones"] == []
    assert _movidos(base, r.aplicar_ok()) == [A]
    assert _stock(base, A) == 2
    assert _concilia(base)


def test_dar_de_alta_un_pendiente_y_cargarle_stock_no_lo_duplica(
    entorno, base
):
    """Revision independiente, M-1: quedaba en 12."""
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    r = Recuento(base, cliente, _pdf(base, extra=[fila("TST-INS-P-8", 6)]))
    _productos(base, "INS-P-8")
    _ingreso(cliente, "INS-P-8", 6)
    r.ver()
    assert _linea(r.vista, "INS-P-8")["excepciones"] == [
        "ALTA_POSTERIOR_CON_STOCK"
    ]
    assert _movidos(base, r.aplicar_ok()) == []
    assert _stock(base, "INS-P-8") == 6


def _pieza_nueva(cliente, cantidad, referencia=None, nombre="nueva") -> str:
    """Una bateria dada de alta ahora, con su ingreso (comun o inicial)."""
    pieza = _alta(
        cliente,
        "/api/admin/supplies",
        nombre=f"Batería ficticia {nombre}",
        categoria_id="CAT-001",
        modelos_compatibles=[IPHONE_8],
    )["id"]
    if referencia:
        _ingreso_inicial(cliente, pieza, cantidad, referencia)
    else:
        _ingreso(cliente, pieza, cantidad)
    return pieza


def _consumir(cliente, pieza) -> None:
    """Una reparacion real que reserva y consume una unidad."""
    orden = _orden(cliente)
    f.ok(_elegir(cliente, orden, pieza))
    ejecucion = _iniciar(cliente, orden)
    f.ok(
        cliente.post(
            f"/api/orders/{orden}/executions/{ejecucion}/complete",
            json={
                "usuario_id": f.TECNICO,
                "insumos_utilizados": [
                    {"insumo_id": pieza, "cantidad": "1"},
                    {"insumo_id": f.INSUMO_BATERIA, "cantidad": "1"},
                ],
            },
        )
    )


@pytest.mark.parametrize("cargado", [1, 2], ids=["todo", "parte"])
def test_un_alta_posterior_consumida_no_se_vuelve_a_sumar(
    catalogo, entorno, base, cargado
):
    """El defecto del UAT: dada de alta, cargada y consumida por una Orden
    despues del recuento. Con neto cero se sumaba otra vez lo contado."""
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    corte = _corte(base)
    pieza = _pieza_nueva(cliente, cargado)
    _consumir(cliente, pieza)
    # La bateria de siempre: existia antes y su consumo se respeta.
    bateria = int(_stock(base, f.INSUMO_BATERIA))
    r = Recuento(
        base,
        cliente,
        _pdf(
            base, cambios={pieza: cargado, A: 3, f.INSUMO_BATERIA: bateria}
        ),
        corte,
    )
    assert _linea(r.vista, pieza)["excepciones"] == [
        "ALTA_POSTERIOR_CON_STOCK"
    ]
    x = _linea(r.vista, f.INSUMO_BATERIA)
    assert (x["excepciones"], x["diferencia"]) == ([], "-1")
    codigo = r.aplicar_ok()
    assert _movidos(base, codigo) == sorted([f.INSUMO_BATERIA, A])
    assert _stock(base, pieza) == cargado - 1
    assert _stock(base, f.INSUMO_BATERIA) == bateria - 1
    assert _concilia(base)


@pytest.mark.parametrize("cargado", [1, 2], ids=["todo", "parte"])
def test_conc_0000_vincula_la_carga_inicial_consumida(
    catalogo, entorno, base, tmp_path, usar, cargado
):
    """La pieza se dio de alta con la carga inicial, despues del recuento, y
    una Orden la consumio: CONC-0000 la reconoce sin diferencia. La misma
    pieza con un ingreso comun bloquea."""
    app, cliente, _ = entorno
    corte, referencia, _ = _carga_inicial(base, cliente, app)
    filas = _filas(_inventario(base))
    inicial = _pieza_nueva(cliente, cargado, referencia)
    _consumir(cliente, inicial)
    ((sku,),) = _sql(
        base, "select codigo from rma.insumo where clave = %s", (inicial,)
    )
    pdf = tmp_path / "recuento.pdf"
    pdf.write_bytes(pdf_recuento([*filas, fila(sku, cargado)], generado=None))
    usar()
    plan = _vista_carga(tmp_path, pdf, corte)
    assert plan["aplicable"], plan["excepciones"]
    x = _linea(plan, inicial)
    assert (x["estado"], x["diferencia"]) == ("SIN_DIFERENCIA", "0")
    assert len(x["movimientos_vinculados"]) == 1
    # Otra igual, pero con un ingreso comun.
    comun = _pieza_nueva(cliente, cargado, nombre="comun")
    _consumir(cliente, comun)
    ((otro,),) = _sql(
        base, "select codigo from rma.insumo where clave = %s", (comun,)
    )
    pdf.write_bytes(
        pdf_recuento(
            [*filas, fila(sku, cargado), fila(otro, cargado)], generado=None
        )
    )
    plan = _vista_carga(tmp_path, pdf, corte)
    assert not plan["aplicable"]
    assert {e["producto"] for e in plan["excepciones"]} == {comun}


def test_una_reserva_sola_no_es_stock_cargado(catalogo, entorno, base):
    """Las reservas no cuentan como movimientos del fisico."""
    _, _, acme, _, _ = catalogo
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    corte = _corte(base)
    orden = _orden(cliente)
    f.ok(_elegir(cliente, orden, acme))
    _iniciar(cliente, orden)
    assert _sql(
        base,
        "select stock_reservado from rma.insumo where clave = %s",
        (acme,),
    ) == [(1,)]
    _ingreso(cliente, A, 1)
    operaciones = {
        p.id: p.operaciones_posteriores
        for p in cliente.app.state.contexto.conciliaciones.productos_al_corte(
            corte
        )
    }
    assert (operaciones[acme], operaciones[A], operaciones[B]) == (0, 1, 0)


def test_ingresos_y_consumos_posteriores_no_son_ajustes(entorno, base):
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    contenido = _pdf(base, cambios={A: 3})
    corte = _corte(base)
    _ingreso(cliente, A, 10)
    r = Recuento(base, cliente, contenido, corte)
    x = _linea(r.vista, A)
    assert (x["estado"], x["movimientos_posteriores"]) == (
        "AJUSTE_NEGATIVO",
        "10",
    )
    r.aplicar_ok()
    assert _stock(base, A) == 13


def test_los_ajustes_de_otra_conciliacion_no_son_manuales(entorno, base):
    """Los ajustes de una conciliacion se registran al aplicarla, despues
    del corte de la siguiente; su fecha efectiva es la suya."""
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    primero = Recuento(base, cliente, _pdf(base, cambios={A: 4}))
    segundo_pdf = _pdf(base, cambios={A: 3})
    segundo_corte = _corte(base)
    primero.aplicar_ok()  # despues de segundo_corte
    r = Recuento(base, cliente, segundo_pdf, segundo_corte)
    assert _linea(r.vista, A)["excepciones"] == []
    r.aplicar_ok()
    assert _stock(base, A) == 3


# --- Atomicidad, idempotencia y concurrencia ---------------------------------


def test_una_falla_revierte_los_validos_y_las_excepciones(
    entorno, base, monkeypatch
):
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    r = Recuento(
        base, cliente, _pdf(base, cambios={A: 8}, extra=[fila("NUEVO-1", 1)])
    )
    antes = _estado(base)
    with monkeypatch.context() as m:
        m.setattr(
            PostgresConciliacionesRepository,
            "saldos_descuadrados",
            lambda self: ["INS-FICTICIO"],
        )
        assert r.aplicar().status_code == 500
    assert _estado(base) == antes
    r.aplicar_ok()


def test_el_mismo_envio_no_se_aplica_dos_veces(entorno, base):
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    r = Recuento(
        base, cliente, _pdf(base, cambios={A: 8}, extra=[fila("NUEVO-1", 1)])
    )
    uno, dos = r.aplicar(clave="k-parcial"), r.aplicar(clave="k-parcial")
    assert (uno.status_code, dos.status_code) == (201, 201)
    assert uno.json() == dos.json()
    assert _sql(base, "select count(*) from rma.conciliacion_inventario") == [
        (1,)
    ]
    assert _stock(base, A) == 8


def test_resolver_un_pendiente_despues_de_la_vista_previa(entorno, base):
    """Dar de alta el SKU que era desconocido cambia el plan."""
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    r = Recuento(base, cliente, _pdf(base, extra=[fila("TST-INS-P-8", 6)]))
    _productos(base, "INS-P-8")
    assert r.aplicar().json()["error"]["codigo"] == "PLAN_CAMBIADO"
    r.ver()
    x = _linea(r.vista, "INS-P-8")
    # El alta es posterior al corte y con stock cero: entran los 6 contados.
    assert (x["estado"], x["diferencia"]) == ("AJUSTE_POSITIVO", "6")
    r.aplicar_ok()
    assert _stock(base, "INS-P-8") == 6


def test_un_ajuste_a_un_producto_en_excepcion_espera_a_la_conciliacion(
    entorno, base, monkeypatch
):
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    r = Recuento(
        base,
        cliente,
        _pdf(base, cambios={B: 9}, sin={A}, extra=[fila("NUEVO-1", 1)]),
    )
    dentro = threading.Event()
    _aplicacion_lenta(monkeypatch, 1.5, dentro)
    estados = {}

    def aplicar():
        estados["aplicar"] = r.aplicar().status_code

    def ajustar():
        dentro.wait(30)
        # A quedo en excepcion: su stock no cambio y el ajuste vale.
        estados["ajuste"] = _conteo(cliente, A, 2, 5).status_code

    hilos = [
        threading.Thread(target=aplicar),
        threading.Thread(target=ajustar),
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join(60)
    assert estados == {"aplicar": 201, "ajuste": 200}
    assert (_stock(base, A), _stock(base, B)) == (2, 9)
    assert _concilia(base)


# --- CONC-0000 ---------------------------------------------------------------


def test_conc_0000_con_pendientes_y_la_primera_conciliacion_comun(
    entorno, base, tmp_path, usar, capsys
):
    app, cliente, _ = entorno
    pendientes = [fila("PEND-X", 43, "Pendiente X"), fila("PEND-Y", 0)]
    corte, _, pdf = _preparar(base, cliente, app, tmp_path, pendientes)
    usar()
    plan = _vista_carga(tmp_path, pdf, corte)
    assert plan["aplicable"], plan["excepciones"]
    situacion = plan["reconstruccion_al_corte"]
    assert situacion["filas_pendientes"] == 2
    assert situacion["unidades_pendientes"] == "43"
    antes = _estado(base)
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
            "AUT-DEC-AJ-74",
            "--respaldo",
            "local",
            "--almacen-dir",
            str(tmp_path / "almacen"),
        )
    )
    assert codigo == 0, capsys.readouterr().err
    despues = _estado(base)
    # Ni movimientos ni saldos.
    assert (despues[0], despues[4]) == (antes[0], antes[4])
    h = _historial(cliente, "CONC-0000")
    assert [
        (x["sku_archivo"], x["nombre_archivo"], x["contada"])
        for x in h["detalle"]
        if x["estado"] == "EXCEPCION"
    ] == [
        ("PEND-X", "Pendiente X", "43"),
        ("PEND-Y", "Producto ficticio PEND-Y", "0"),
    ]
    assert h["filas_archivo"] == len(h["detalle"]) - sum(
        not x["presente_en_archivo"] for x in h["detalle"]
    )
    # El PDF original, entero.
    (guardado,) = (tmp_path / "almacen" / "conciliaciones").iterdir()
    assert guardado.read_bytes() == pdf.read_bytes()
    # Los pendientes siguen en el PDF siguiente: no impiden nada, y ya hay
    # evidencia de que no son los productos que figuraban con ellos.
    r = Recuento(
        base,
        cliente,
        _pdf(
            base, cambios={"INS-CI-1": 9}, sin={"INS-CI-2"}, extra=pendientes
        ),
    )
    assert r.vista["aplicable"]
    codigo = r.aplicar_ok()
    assert _movidos(base, codigo) == ["INS-CI-1", "INS-CI-2"]
    assert (_stock(base, "INS-CI-1"), _stock(base, "INS-CI-2")) == (9, 0)


def test_la_herramienta_cierra_sus_conexiones(
    entorno, base, tmp_path, usar, monkeypatch
):
    from app.storage.postgres import transaccion

    app, cliente, _ = entorno
    corte, _, pdf = _preparar(base, cliente, app, tmp_path)
    usar()
    abiertos = []
    original = transaccion.abrir_pool

    def abrir(*a, **k):
        abiertos.append(original(*a, **k))
        return abiertos[-1]

    monkeypatch.setattr(transaccion, "abrir_pool", abrir)
    monkeypatch.setattr(
        "app.storage.postgres.abrir_pool", abrir, raising=False
    )
    _vista_carga(tmp_path, pdf, corte)
    # Tambien cuando se rechaza (huella equivocada).
    assert (
        herramienta.main(
            _argumentos(
                herramienta.REGISTRAR,
                pdf,
                corte,
                "--sha256",
                hashlib.sha256(pdf.read_bytes()).hexdigest(),
                "--huella",
                "0" * 64,
                "--autorizacion",
                "AUT",
                "--respaldo",
                "local",
                "--almacen-dir",
                str(tmp_path / "almacen"),
            )
        )
        == 2
    )
    assert len(abiertos) == 2
    assert all(pool.closed for pool in abiertos)


# --- Historial y migracion ---------------------------------------------------


def test_el_historial_de_las_excepciones_es_inmutable(entorno, base):
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    r = Recuento(base, cliente, _pdf(base, extra=[fila("TST-INS-P-8", 6)]))
    codigo = r.aplicar_ok()
    antes = _historial(cliente, codigo)
    for sql in (
        "update rma.conciliacion_inventario_linea set excepciones = null "
        "where estado = 'EXCEPCION'",
        "delete from rma.conciliacion_inventario_linea "
        "where estado = 'EXCEPCION'",
    ):
        with pytest.raises(psycopg.Error, match="inmutable"):
            _ejecutar(base, sql)
    # Resolverla despues no reescribe lo que paso.
    _productos(base, "INS-P-8")
    f.ok(_conteo(cliente, "INS-P-8", 6, 0))
    assert _historial(cliente, codigo) == antes


_COLUMNAS = (
    "conciliacion_id, numero, presente_en_archivo, fila_archivo, "
    "sku_archivo, insumo_id, contada, teorico_al_corte, diferencia, "
    "movimientos_posteriores, fisico_antes, reservado, disponible_antes, "
    "fisico_despues, estado"
)
_MOTIVO = json.dumps([{"codigo": "SKU_DESCONOCIDO", "motivo": "x"}])


@pytest.mark.parametrize(
    ("valores", "excepciones", "valida"),
    [
        # Lo que escribe la revision anterior, sin la columna nueva.
        (
            "true, 1, 'X', %(p)s, 5, 5, 0, 0, 5, 0, 5, 5, 'SIN_DIFERENCIA'",
            0,
            1,
        ),
        # Excepciones validas: una fila sin producto y un producto.
        (
            "true, 1, 'X', null, 5, null, null, null, null, null, null, null,"
            " 'EXCEPCION'",
            _MOTIVO,
            1,
        ),
        (
            "true, 1, 'X', %(p)s, null, 5, null, 0, 5, 0, 5, null,"
            " 'EXCEPCION'",
            _MOTIVO,
            1,
        ),
        # Sin motivo, con una lista vacia, o con motivo sin ser excepcion.
        (
            "true, 1, 'X', null, 5, null, null, null, null, null, null, null,"
            " 'EXCEPCION'",
            0,
            0,
        ),
        (
            "true, 1, 'X', null, 5, null, null, null, null, null, null, null,"
            " 'EXCEPCION'",
            "[]",
            0,
        ),
        (
            "true, 1, 'X', null, 5, null, null, null, null, null, null, null,"
            " 'EXCEPCION'",
            '{"codigo": "X"}',
            0,
        ),
        (
            "true, 1, 'X', %(p)s, 5, 5, 0, 0, 5, 0, 5, 5, 'SIN_DIFERENCIA'",
            _MOTIVO,
            0,
        ),
        # Una excepcion con fisico final: seria un ajuste.
        (
            "true, 1, 'X', %(p)s, 3, 5, -2, 0, 5, 0, 5, 3, 'EXCEPCION'",
            _MOTIVO,
            0,
        ),
        # Sin producto ni exclusion, sin ser excepcion.
        (
            "true, 1, 'X', null, 5, 5, 0, 0, 5, 0, 5, 5, 'SIN_DIFERENCIA'",
            0,
            0,
        ),
        # Una fila pendiente sin la cantidad informada.
        (
            "true, 1, 'X', null, null, null, null, null, null, null, null,"
            " null, 'EXCEPCION'",
            _MOTIVO,
            0,
        ),
        # Las cuentas de un producto conciliado se siguen exigiendo.
        (
            "true, 1, 'X', %(p)s, 5, 5, 0, 0, 5, 0, 5, 9, 'SIN_DIFERENCIA'",
            0,
            0,
        ),
    ],
)
def test_restricciones_de_las_lineas(
    entorno, base, valores, excepciones, valida
):
    _, cliente, _ = entorno
    _sembrar(base, cliente)
    Recuento(base, cliente, _pdf(base)).aplicar_ok()
    ((conciliacion,),) = _sql(
        base, "select id from rma.conciliacion_inventario"
    )
    _productos(base, "INS-P-7")
    ((producto,),) = _sql(
        base, "select id from rma.insumo where clave = 'INS-P-7'"
    )
    datos = {"c": conciliacion, "p": producto, "e": excepciones}
    if excepciones:
        sql = (
            f"insert into rma.conciliacion_inventario_linea ({_COLUMNAS}, "
            f"excepciones) values (%(c)s, 999, {valores}, %(e)s::jsonb)"
        )
    else:
        sql = (
            f"insert into rma.conciliacion_inventario_linea ({_COLUMNAS}) "
            f"values (%(c)s, 999, {valores})"
        )
    if valida:
        _ejecutar(base, sql, datos)
    else:
        with pytest.raises(psycopg.errors.CheckViolation):
            _ejecutar(base, sql, datos)


def test_la_migracion_se_puede_repetir_sobre_un_historial_existente(
    entorno, base
):
    from tests.postgres.base_local import RAIZ_SUPABASE

    _, cliente, _ = entorno
    _sembrar(base, cliente)
    codigo = Recuento(
        base, cliente, _pdf(base, cambios={A: 8}, extra=[fila("NUEVO-1", 1)])
    ).aplicar_ok()
    antes = _historial(cliente, codigo)
    sql = (
        RAIZ_SUPABASE
        / "migrations"
        / "20261207000100_conciliacion_excepciones.sql"
    ).read_text(encoding="utf-8")
    with psycopg.connect(base, autocommit=True) as conexion:
        conexion.execute(sql)
    assert _historial(cliente, codigo) == antes
