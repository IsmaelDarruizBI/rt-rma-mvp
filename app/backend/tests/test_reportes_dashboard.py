"""Dashboard operativo (REQ022, DEC-AJ-95) en modo JSON.

- Definiciones: cortes de dia en Cordoba, ventanas, baldes, tramos (y que
  el CASE de PostgreSQL use los mismos limites) y etapas.
- Referencia en Python (``ReportesEnMemoria``) sobre hechos armados a mano:
  una Orden se cuenta una vez aunque tenga varios trabajos o tecnicos,
  «ayer» hasta el mismo horario (D-E5-07), pendientes reconstruidos con
  fechas (B3) y cada numero igual a su drill-down.
- API sobre flujos reales: KPI = drill-down, etapas = pendientes, Garantia
  RMA como ingreso (D-E5-09), filtros, CSV sin datos personales,
  parametros invalidos y el permiso configurable.

Datos ficticios.
"""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.application.reporting import definiciones as d
from app.application.reporting.dashboard import vaciar_cache
from app.application.reporting.etapas import ETAPAS, etapa_de
from app.application.reporting.referencia import ReportesEnMemoria
from app.application.situacion import CodigoSituacion
from app.domain.models import RolUsuario
from app.repositories.reportes import (
    TRAMOS_ANTIGUEDAD,
    ColumnaOrden,
    Filtros,
    Profundizacion,
    TipoCierre,
    TipoProfundizacion,
    Ventana,
)
from tests import test_autenticacion as auth
from tests.fixtures import api_salidas as f
from tests.fixtures import iteracion1 as it1

app_supabase = auth.app_supabase

UTC = timezone.utc
# 15/12/2026 10:00 de Cordoba.
AHORA = datetime(2026, 12, 15, 13, 0, tzinfo=UTC)
HOY = date(2026, 12, 15)
AYER = date(2026, 12, 14)
RUTA = "/api/reports/dashboard"


@pytest.fixture(autouse=True)
def _sin_cache():
    vaciar_cache()
    yield
    vaciar_cache()


# --- Definiciones ------------------------------------------------------------


def test_el_dia_se_corta_en_cordoba():
    # 02:59 UTC del 15 = 23:59 del 14 en Cordoba; 03:00 UTC = 00:00 del 15.
    assert d.dia_de(datetime(2026, 12, 15, 2, 59, tzinfo=UTC)) == AYER
    assert d.dia_de(datetime(2026, 12, 15, 3, 0, tzinfo=UTC)) == HOY
    assert d.inicio_del_dia(HOY) == datetime(2026, 12, 15, 3, tzinfo=UTC)
    # Fin de mes y de año.
    assert d.dia_de(datetime(2027, 1, 1, 2, 0, tzinfo=UTC)) == date(
        2026, 12, 31
    )
    ventana = d.ventana_de_dias(date(2026, 12, 1), date(2026, 12, 31))
    assert ventana.inicio == datetime(2026, 12, 1, 3, tzinfo=UTC)
    assert ventana.fin == datetime(2027, 1, 1, 3, tzinfo=UTC)


def test_granularidad_y_baldes():
    assert d.granularidad_para(date(2026, 11, 1), date(2026, 12, 15)) == "dia"
    assert (
        d.granularidad_para(date(2026, 10, 1), date(2026, 12, 15)) == "semana"
    )
    assert d.granularidad_para(date(2026, 1, 1), date(2026, 12, 15)) == "mes"
    semanas = d.baldes(
        date(2026, 12, 2), date(2026, 12, 15), d.Granularidad.SEMANA
    )
    # Miercoles 2 al domingo 6; lunes 7 al 13; lunes 14 al martes 15.
    assert [(b.desde, b.hasta) for b in semanas] == [
        (date(2026, 12, 2), date(2026, 12, 6)),
        (date(2026, 12, 7), date(2026, 12, 13)),
        (date(2026, 12, 14), date(2026, 12, 15)),
    ]
    meses = d.baldes(date(2026, 11, 20), date(2027, 1, 3), d.Granularidad.MES)
    assert [b.clave for b in meses] == [
        date(2026, 11, 1),
        date(2026, 12, 1),
        date(2027, 1, 1),
    ]


def test_tramos_sin_huecos_y_iguales_al_sql():
    pytest.importorskip("psycopg_pool")
    from app.storage.postgres import reporting

    assert TRAMOS_ANTIGUEDAD[0].minimo == 0
    for anterior, siguiente in zip(TRAMOS_ANTIGUEDAD, TRAMOS_ANTIGUEDAD[1:]):
        assert anterior.maximo == siguiente.minimo
    assert TRAMOS_ANTIGUEDAD[-1].maximo is None
    sql = reporting._ANTIGUEDAD.sql
    for tramo in TRAMOS_ANTIGUEDAD[:-1]:
        assert f"x.dias < {tramo.maximo} THEN '{tramo.clave}'" in sql
    assert f"ELSE '{TRAMOS_ANTIGUEDAD[-1].clave}'" in sql
    assert [d.tramo_de(n) for n in (0, 2, 3, 7, 8, 14, 15, 30, 31, 400)] == [
        "0-2",
        "0-2",
        "3-7",
        "3-7",
        "8-14",
        "8-14",
        "15-30",
        "15-30",
        "31+",
        "31+",
    ]


def test_cada_situacion_esta_en_una_sola_etapa():
    codigos = [
        valor
        for nombre, valor in vars(CodigoSituacion).items()
        if nombre.isupper()
    ]
    for codigo in codigos:
        assert sum(codigo in e.situaciones for e in ETAPAS) == 1, codigo
    assert etapa_de("CODIGO_FUTURO").clave == "OTRAS"


# --- Referencia sobre hechos armados a mano ----------------------------------


def _h(codigo, creada, cerrada=None, tipo_cierre=None, **extra):
    datos = dict(
        codigo=codigo,
        origen="CLIENTE_EXTERNO",
        estado_workflow="EN_COLA" if cerrada is None else "ENTREGADA",
        creada_en=creada,
        cerrada_en=cerrada,
        tipo_cierre=tipo_cierre,
        anulada_en=None,
        lista_en=None,
        equipo="Apple iPhone 14",
        tecnicos=frozenset(),
        tecnico_ultimo=None,
        tipos=frozenset(),
    )
    datos.update(extra)
    return d.HechosOrden(**datos)


def _cba(dia: date, hora: int, minuto: int = 0) -> datetime:
    return datetime(
        dia.year, dia.month, dia.day, hora, minuto, tzinfo=d.ZONA_CORDOBA
    )


HECHOS = [
    # Hoy 09:00, dos trabajos del mismo tipo y dos tecnicos: una sola Orden.
    _h(
        "OR-000001",
        _cba(HOY, 9),
        tecnicos=frozenset({"TECH-001", "TECH-002"}),
        tecnico_ultimo="TECH-002",
        tipos=frozenset({"TR-001"}),
    ),
    # Ayer 09:30: dentro de «ayer hasta el mismo horario» (10:00).
    _h("OR-000002", _cba(AYER, 9, 30)),
    # Ayer 11:00: ayer, pero despues del horario de hoy.
    _h("OR-000003", _cba(AYER, 11)),
    # Ayer 23:30 de Cordoba = 15/12 02:30 UTC: es de AYER.
    _h("OR-000004", datetime(2026, 12, 15, 2, 30, tzinfo=UTC)),
    # Cerrada hoy, entregada; ingreso hace 10 dias.
    _h(
        "OR-000005",
        _cba(HOY - timedelta(10), 12),
        _cba(HOY, 8),
        TipoCierre.ENTREGADA,
        lista_en=_cba(HOY - timedelta(2), 12),
    ),
    # Cerrada hoy, cancelada (anulada ayer, devuelta hoy).
    _h(
        "OR-000006",
        _cba(HOY - timedelta(3), 12),
        _cba(HOY, 9),
        TipoCierre.CANCELADA,
        estado_workflow="CANCELADA",
        anulada_en=_cba(AYER, 8),
    ),
    # Abierta hace 40 dias.
    _h("OR-000007", _cba(HOY - timedelta(40), 12)),
    # Garantia RMA abierta hoy: ingreso nuevo (R5).
    _h("OR-000008", _cba(HOY, 7), origen="RMA_GARANTIA_REPARACION"),
]


def _repo(hechos=HECHOS):
    return ReportesEnMemoria(
        lambda: list(hechos), lambda: {"TECH-002": "Tecnico B"}
    )


HOY_V = d.ventana_de_dias(HOY, HOY)
# Ayer hasta las 10:00 (el mismo horario transcurrido que AHORA).
AYER_V = Ventana(
    d.inicio_del_dia(AYER),
    d.inicio_del_dia(AYER) + (AHORA - d.inicio_del_dia(HOY)),
)


def _total(repo, profundizacion, filtros=Filtros()):
    return repo.historico(
        filtros,
        profundizacion,
        ahora=AHORA,
        busqueda=None,
        columna=ColumnaOrden.CREADA_EN,
        descendente=True,
        limite=None,
        desplazamiento=0,
    ).total


def test_conteos_de_hoy_y_ayer_al_mismo_horario():
    repo = _repo()
    c = repo.conteos_hoy(Filtros(), hoy=HOY_V, ayer=AYER_V, dias=(HOY_V,))
    assert c.ingresadas_hoy == 2  # OR-000001 y la garantia OR-000008
    assert c.ingresadas_ayer == 1  # solo OR-000002 (09:30)
    assert (
        c.cierres_hoy.total,
        c.cierres_hoy.entregadas,
        c.cierres_hoy.canceladas,
    ) == (2, 1, 1)
    assert c.cierres_hoy.exitosas == 1
    assert c.anuladas_hoy == 0
    assert c.pendientes == 6
    # Abiertas ayer a las 10:00: 002, 005, 006, 007 (001, 003, 004 y 008
    # todavia no existian).
    assert c.pendientes_ayer == 4


def test_cada_numero_es_su_drill_down():
    repo = _repo()
    c = repo.conteos_hoy(Filtros(), hoy=HOY_V, ayer=AYER_V, dias=(HOY_V,))
    ing, cer, anu, pen = (
        TipoProfundizacion.INGRESADAS,
        TipoProfundizacion.CERRADAS,
        TipoProfundizacion.ANULADAS,
        TipoProfundizacion.PENDIENTES,
    )
    assert (
        _total(repo, Profundizacion(ing, HOY_V.inicio, HOY_V.fin))
        == c.ingresadas_hoy
    )
    assert (
        _total(repo, Profundizacion(cer, HOY_V.inicio, HOY_V.fin))
        == c.cierres_hoy.total
    )
    assert (
        _total(
            repo,
            Profundizacion(
                cer, HOY_V.inicio, HOY_V.fin, cierres=(TipoCierre.CANCELADA,)
            ),
        )
        == c.cierres_hoy.canceladas
    )
    assert (
        _total(repo, Profundizacion(anu, HOY_V.inicio, HOY_V.fin))
        == c.anuladas_hoy
    )
    assert _total(repo, Profundizacion(pen)) == c.pendientes
    assert (
        _total(
            repo, Profundizacion(TipoProfundizacion.PENDIENTES_AL, AYER_V.fin)
        )
        == c.pendientes_ayer
    )
    tramos = repo.antiguedad(Filtros(), AHORA)
    # 001, 002, 003, 004 y 008 (0 a 2 dias) y 007 (40 dias).
    assert tramos == {"0-2": 5, "31+": 1}
    for clave, cantidad in tramos.items():
        assert (
            _total(repo, Profundizacion(TipoProfundizacion.TRAMO, tramo=clave))
            == cantidad
        )
    assert sum(tramos.values()) == c.pendientes


def test_una_orden_cuenta_una_vez_con_varios_trabajos_y_tecnicos():
    repo = _repo()
    for filtros in (
        Filtros(tecnico="TECH-001"),
        Filtros(tecnico="TECH-002"),
        Filtros(tipo="TR-001"),
    ):
        c = repo.conteos_hoy(filtros, hoy=HOY_V, ayer=AYER_V, dias=(HOY_V,))
        assert c.ingresadas_hoy == 1
        assert c.pendientes == 1
    assert repo.abiertas(Filtros(origen="RMA_GARANTIA_REPARACION")) == (
        "OR-000008",
    )


def test_dias_de_cordoba_y_pendientes_reconstruidos():
    repo = _repo()
    por_dia = repo.conteos_por_dia(Filtros(), d.ventana_de_dias(AYER, HOY))
    assert por_dia[AYER].ingresadas == 3  # 002, 003 y 004 (23:30 de Cordoba)
    assert por_dia[HOY].ingresadas == 2
    assert por_dia[HOY].cierres.total == 2
    # B3: al final de ayer, abiertas 002, 003, 004, 005, 006 y 007.
    (fin_ayer,) = repo.pendientes_en(Filtros(), (d.inicio_del_dia(HOY),))
    assert fin_ayer == 6


def test_resumen_del_periodo():
    repo = _repo()
    r = repo.resumen_periodo(
        Filtros(), d.ventana_de_dias(HOY - timedelta(29), HOY)
    )
    assert r.ingresadas == 7  # todas menos la de hace 40 dias
    assert r.cierres.total == 2
    # Solo el cierre exitoso: 10 dias menos 4 horas.
    assert r.resueltas_para_mediana == 1
    assert r.mediana_resolucion_dias == pytest.approx(10 - 4 / 24)
    assert r.mediana_hasta_lista_dias == pytest.approx(8)
    assert r.ingresadas_ya_cerradas == 2


def test_historico_ordena_pagina_y_busca():
    repo = _repo()

    def codigos(**extra):
        argumentos = (
            dict(
                ahora=AHORA,
                busqueda=None,
                columna=ColumnaOrden.CREADA_EN,
                descendente=True,
                limite=None,
                desplazamiento=0,
            )
            | extra
        )
        return [
            fila.codigo
            for fila in repo.historico(
                Filtros(), Profundizacion(), **argumentos
            ).filas
        ]

    assert codigos(limite=2) == ["OR-000001", "OR-000008"]
    assert codigos(limite=2, desplazamiento=2)[0] == "OR-000004"
    # Las cerradas (sin antiguedad) van al final en los dos sentidos.
    assert codigos(columna=ColumnaOrden.ANTIGUEDAD)[-2:] == [
        "OR-000006",
        "OR-000005",
    ]
    assert codigos(columna=ColumnaOrden.ANTIGUEDAD, descendente=False)[
        -2:
    ] == [
        "OR-000005",
        "OR-000006",
    ]
    assert codigos(busqueda="000007") == ["OR-000007"]
    fila = repo.historico(
        Filtros(tecnico="TECH-001"),
        Profundizacion(),
        ahora=AHORA,
        busqueda=None,
        columna=ColumnaOrden.CODIGO,
        descendente=False,
        limite=None,
        desplazamiento=0,
    ).filas[0]
    # D-E5-14: el titular de la ULTIMA ejecucion, con su nombre.
    assert (fila.tecnico_id, fila.tecnico_nombre) == ("TECH-002", "Tecnico B")


# --- API sobre flujos reales (modo JSON) -------------------------------------

DATOS_PRIVADOS = (
    "Zulema Privada",
    "341-999888",
    "356938035643809",
    "Pantalla rota privada",
)


def _con_datos_privados(cliente) -> str:
    return f.ok(
        cliente.post(
            "/api/orders",
            json={
                "usuario_id": f.RECEPCION,
                "cliente": {
                    "nombre_apellido": DATOS_PRIVADOS[0],
                    "telefono": DATOS_PRIVADOS[1],
                },
                "equipo": {
                    "marca": "Apple",
                    "modelo": "iPhone 13",
                    "imei": DATOS_PRIVADOS[2],
                    "falla_reportada": DATOS_PRIVADOS[3],
                },
            },
        )
    )["id"]


@pytest.fixture
def flujos(tmp_path):
    cliente = f.cliente_http(tmp_path)
    entregada = it1.entregada(cliente)
    dos_trabajos = f.definida(cliente, f.BATERIA, f.BATERIA)
    f.tomada(cliente, dos_trabajos, f.TECNICO)
    cancelada = f.definida(cliente, f.PANTALLA)
    f.ok(f.cancelar_orden(cliente, cancelada))
    f.ok(f.devolver(cliente, cancelada))
    anulada = f.definida(cliente, f.PANTALLA)
    f.ok(f.cancelar_orden(cliente, anulada))
    privada = _con_datos_privados(cliente)
    garantia = f.ok(it1.iniciar_garantia(cliente, entregada))["id"]
    return cliente, {
        "entregada": entregada,
        "dos_trabajos": dos_trabajos,
        "cancelada": cancelada,
        "anulada": anulada,
        "privada": privada,
        "garantia": garantia,
    }


def _hoy(cliente) -> str:
    return f.ok(cliente.get(f"{RUTA}/summary"))["hoy"]


def _total_api(cliente, **params) -> int:
    return f.ok(cliente.get(f"{RUTA}/orders", params=params))["total"]


def test_api_kpis_iguales_a_su_drill_down(flujos):
    cliente, o = flujos
    r = f.ok(cliente.get(f"{RUTA}/summary"))
    hoy = r["hoy"]
    assert r["ingresadas_hoy"] == 6  # la Garantia RMA es un ingreso (R5)
    assert r["cierres_hoy"]["entregadas"] == 1
    assert r["cierres_hoy"]["canceladas"] == 1
    assert r["anuladas_hoy"] == 2
    assert r["pendientes"] == 4
    dia = {"desde": hoy, "hasta": hoy}
    assert (
        _total_api(cliente, drill="ingresadas", **dia) == r["ingresadas_hoy"]
    )
    assert (
        _total_api(cliente, drill="cerradas", **dia)
        == r["cierres_hoy"]["total"]
    )
    assert (
        _total_api(cliente, drill="cerradas", cierre="CANCELADA", **dia)
        == r["cierres_hoy"]["canceladas"]
    )
    assert _total_api(cliente, drill="anuladas", **dia) == r["anuladas_hoy"]
    assert _total_api(cliente, drill="pendientes") == r["pendientes"]
    assert (
        _total_api(cliente, drill="codigos", situacion="LISTA_PARA_ENTREGAR")
        == r["listas_para_entregar"]["cantidad"]
    )


def test_api_etapas_y_antiguedad_suman_los_pendientes(flujos):
    cliente, o = flujos
    e = f.ok(cliente.get(f"{RUTA}/stages"))
    assert sum(b["cantidad"] for b in e["etapas"]) == e["pendientes"] == 4
    assert sum(b["cantidad"] for b in e["antiguedad"]) == e["pendientes"]
    for barra in e["etapas"]:
        assert (
            _total_api(cliente, drill="codigos", etapa=barra["clave"])
            == barra["cantidad"]
        )
    for barra in e["antiguedad"]:
        assert (
            _total_api(cliente, drill="tramo", tramo=barra["clave"])
            == barra["cantidad"]
        )
    por_clave = {b["clave"]: b["cantidad"] for b in e["etapas"]}
    # D-E5-03: la anulada sin devolver sigue pendiente, «a devolver».
    assert por_clave["DEVOLUCION"] == 1
    filas = f.ok(
        cliente.get(
            f"{RUTA}/orders",
            params={"drill": "codigos", "etapa": "DEVOLUCION"},
        )
    )["filas"]
    assert [fila["codigo"] for fila in filas] == [o["anulada"]]


def test_api_serie_reconstruye_los_pendientes_con_fechas(flujos):
    cliente, _ = flujos
    s = f.ok(cliente.get(f"{RUTA}/series"))
    assert s["granularidad"] == "dia" and len(s["puntos"]) == 30
    ultimo = s["puntos"][-1]
    assert ultimo["pendientes_al_final"] == 4
    assert (
        sum(p["ingresadas"] for p in s["puntos"])
        == s["resumen"]["ingresadas"]
        == 6
    )
    assert (
        sum(p["cerradas"] for p in s["puntos"])
        == s["resumen"]["cierres"]["total"]
        == 2
    )
    assert (
        _total_api(cliente, drill="pendientes_al", instante=ultimo["fin"]) == 4
    )
    assert s["resumen"]["ingresadas_ya_cerradas"] == 2
    assert s["resumen"]["resueltas_para_mediana"] == 1


def test_api_filtros_cuentan_una_vez(flujos):
    cliente, o = flujos
    por_tipo = f.ok(cliente.get(f"{RUTA}/summary", params={"tipo": f.BATERIA}))
    # Entregada, la de dos trabajos (una vez) y la privada no tiene trabajos.
    assert (
        _total_api(
            cliente,
            tipo=f.BATERIA,
            drill="ingresadas",
            desde=por_tipo["hoy"],
            hasta=por_tipo["hoy"],
        )
        == por_tipo["ingresadas_hoy"]
    )
    filas = f.ok(cliente.get(f"{RUTA}/orders", params={"tipo": f.BATERIA}))[
        "filas"
    ]
    codigos = [fila["codigo"] for fila in filas]
    assert len(codigos) == len(set(codigos))
    assert o["dos_trabajos"] in codigos
    por_tecnico = f.ok(
        cliente.get(f"{RUTA}/orders", params={"tecnico": f.TECNICO})
    )
    assert {fila["codigo"] for fila in por_tecnico["filas"]} == {
        o["entregada"]
    }
    garantias = f.ok(
        cliente.get(
            f"{RUTA}/summary", params={"origen": "RMA_GARANTIA_REPARACION"}
        )
    )
    assert garantias["ingresadas_hoy"] == 1 and garantias["pendientes"] == 1
    fila = next(
        x
        for x in f.ok(cliente.get(f"{RUTA}/orders"))["filas"]
        if x["codigo"] == o["entregada"]
    )
    assert fila["tecnico_ultima_ejecucion"] == "Tecnico A"
    assert fila["tipo_cierre"] == "ENTREGADA" and fila["situacion"] is None


def test_api_sin_datos_personales_ni_importes(flujos):
    cliente, o = flujos
    respuestas = [
        cliente.get(f"{RUTA}/{ruta}").text
        for ruta in (
            "summary",
            "series",
            "stages",
            "orders",
            "orders.csv",
            "options",
        )
    ]
    for texto in respuestas:
        for privado in DATOS_PRIVADOS:
            assert privado not in texto
        assert "saldo" not in texto and "precio" not in texto
    csv = cliente.get(f"{RUTA}/orders.csv")
    assert csv.headers["content-type"].startswith("text/csv")
    lineas = csv.content.decode("utf-8-sig").splitlines()
    assert lineas[0].split(";")[6] == "Técnico de la última ejecución"
    assert len(lineas) == 1 + 6  # todas las Ordenes, sin paginar


def test_api_parametros_invalidos(flujos):
    cliente, _ = flujos
    hoy = date.fromisoformat(_hoy(cliente))
    manana = (hoy + timedelta(1)).isoformat()
    for params in (
        {"desde": manana, "hasta": hoy.isoformat()},
        {"hasta": manana},
        {"desde": "2020-01-01", "hasta": hoy.isoformat()},
    ):
        respuesta = cliente.get(f"{RUTA}/series", params=params)
        assert respuesta.status_code == 422, params
        assert respuesta.json()["error"]["codigo"] == "CONSULTA_INVALIDA"
    for params in (
        {"drill": "ingresadas"},
        {"drill": "tramo", "tramo": "99"},
        {"drill": "codigos", "etapa": "NO_EXISTE"},
    ):
        assert cliente.get(f"{RUTA}/orders", params=params).status_code == 422
    assert (
        cliente.get(f"{RUTA}/orders", params={"por_pagina": 101}).status_code
        == 422
    )
    assert (
        cliente.get(f"{RUTA}/orders", params={"origen": "OTRO"}).status_code
        == 422
    )


def test_api_ayer_hasta_el_mismo_horario(tmp_path):
    cliente = f.cliente_http(tmp_path)
    momento = {"valor": AHORA - timedelta(days=1, minutes=30)}
    app = cliente.app
    app.state.contexto = replace(
        app.state.contexto, ahora=lambda: momento["valor"]
    )
    f.crear(cliente)  # ayer 09:30
    momento["valor"] = AHORA - timedelta(days=1) + timedelta(minutes=30)
    f.crear(cliente)  # ayer 10:30: despues del horario de hoy
    momento["valor"] = AHORA
    r = f.ok(cliente.get(f"{RUTA}/summary"))
    assert r["hoy"] == "2026-12-15"
    assert r["ingresadas_hoy"] == 0
    assert r["ingresadas_ayer"] == 1
    assert r["pendientes"] == 2 and r["pendientes_ayer"] == 1
    assert r["minigrafico"]["ingresadas"][-2:] == [2, 0]


def test_api_opciones_de_los_filtros(tmp_path):
    cliente = f.cliente_http(tmp_path)
    o = f.ok(cliente.get(f"{RUTA}/options"))
    assert [t["valor"] for t in o["tecnicos"]] == [f.TECNICO, f.TECNICO_B]
    assert f.BATERIA in {t["valor"] for t in o["tipos"]}


def test_el_dashboard_respeta_el_permiso_configurado(app_supabase):
    from tests.test_roles_permisos import _ConfiguracionDePrueba

    app_supabase.state.contexto = replace(
        app_supabase.state.contexto,
        configuracion=_ConfiguracionDePrueba(
            {
                "REPORTES_CONSULTAR": (
                    RolUsuario.COORDINADOR_RMA,
                    RolUsuario.ADMINISTRADOR,
                )
            }
        ),
    )
    cliente = TestClient(app_supabase)
    for ruta in (
        "summary",
        "series",
        "stages",
        "orders",
        "orders.csv",
        "options",
    ):
        for usuario in (f.TECNICO, f.RECEPCION):
            auth._error(
                cliente.get(f"{RUTA}/{ruta}", headers=auth.sesion(usuario)),
                403,
                "ROL_NO_AUTORIZADO",
            )
        for usuario in (f.COORDINADOR, f.ADMINISTRADOR):
            assert (
                cliente.get(
                    f"{RUTA}/{ruta}", headers=auth.sesion(usuario)
                ).status_code
                == 200
            ), (ruta, usuario)
        assert cliente.get(f"{RUTA}/{ruta}").status_code == 401


# --- Revision independiente (15/12/2026) ------------------------------------

FORMULA = '=HYPERLINK("http://ejemplo.invalido","x")'


def test_csv_neutraliza_formulas_de_planilla(tmp_path):
    """Una celda de texto que empieza con = + - @ tab o CR sale con un
    apostrofo: la planilla no la ejecuta como formula."""
    from app.application.reporting.dashboard import _celda

    for peligrosa in (FORMULA, "+1", "-2", "@SUMA(A1)", "\tx", "\rx"):
        assert _celda(peligrosa) == "'" + peligrosa
    for inocua in ("OR-000001", "Apple iPhone 13", "", 3, None):
        assert _celda(inocua) == inocua
    cliente = f.cliente_http(tmp_path)
    f.ok(
        cliente.post(
            "/api/orders",
            json={
                "usuario_id": f.RECEPCION,
                "cliente": {"nombre_apellido": "Cliente", "telefono": "1"},
                "equipo": {
                    "marca": FORMULA,
                    "modelo": "X",
                    "falla_reportada": "No enciende",
                },
            },
        )
    )
    texto = cliente.get(f"{RUTA}/orders.csv").content.decode("utf-8-sig")
    # El modulo csv duplica las comillas; la celda empieza con apostrofo.
    assert '"\'=HYPERLINK(""http://ejemplo.invalido' in texto
    for linea in texto.splitlines()[1:]:
        for celda in linea.split(";"):
            assert not celda.lstrip('"').startswith(("=", "+", "@")), linea


def test_csv_tiene_un_tope_de_filas(flujos, monkeypatch):
    from app.application.reporting import dashboard

    cliente, _ = flujos
    monkeypatch.setattr(dashboard, "TOPE_CSV", 2)
    respuesta = cliente.get(f"{RUTA}/orders.csv")
    assert respuesta.status_code == 422
    assert "acotala" in respuesta.json()["error"]["mensaje"]
    assert (
        cliente.get(
            f"{RUTA}/orders.csv", params={"q": "no-existe-nada"}
        ).status_code
        == 200
    )


def test_instante_sin_zona_y_fechas_fuera_de_rango_dan_422(flujos):
    cliente, _ = flujos
    for params in (
        {"drill": "pendientes_al", "instante": "2026-12-15T03:00:00"},
        {"drill": "pendientes_al", "instante": "9999-12-31T23:00:00+00:00"},
        {"drill": "ingresadas", "desde": "2026-12-01", "hasta": "9999-12-31"},
        {"drill": "cerradas", "desde": "0001-01-01", "hasta": "2026-12-01"},
        {"pagina": 10_001},
    ):
        for ruta in ("orders", "orders.csv"):
            respuesta = cliente.get(f"{RUTA}/{ruta}", params=params)
            if ruta == "orders.csv" and "pagina" in params:
                continue
            assert respuesta.status_code == 422, (ruta, params)
    for params in (
        {"desde": "2026-12-01", "hasta": "9999-12-31"},
        {"desde": "0001-01-01", "hasta": "2026-12-01"},
    ):
        assert cliente.get(f"{RUTA}/series", params=params).status_code == 422
    con_zona = cliente.get(
        f"{RUTA}/orders",
        params={
            "drill": "pendientes_al",
            "instante": "2026-12-15T03:00:00-03:00",
        },
    )
    assert con_zona.status_code == 200


def test_las_situaciones_se_calculan_una_vez_en_paralelo(monkeypatch):
    """Tres pedidos simultaneos con la misma huella: un solo calculo."""
    import threading
    import time as reloj

    from app.application.reporting import dashboard

    calculos = []

    def lento(contexto):
        calculos.append(1)
        reloj.sleep(0.2)
        return {}

    class Repo:
        def huella_abiertas(self):
            return "h1"

    class Contexto:
        ordenes = object()

    monkeypatch.setattr(dashboard, "_calcular_abiertas", lento)
    contexto = Contexto()
    hilos = [
        threading.Thread(
            target=dashboard.situaciones_abiertas, args=(contexto, Repo())
        )
        for _ in range(3)
    ]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert len(calculos) == 1
