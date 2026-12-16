"""Dashboard operativo (REQ022, DEC-AJ-95) sobre PostgreSQL local.

La app corre entera en PostgreSQL (``RMA_PERSISTENCIA=postgres``) con un
rol de login con los permisos de ``rma_backend``, como en Supabase. Un
escenario armado por la API (con el reloj corrido: Ordenes de hace 40, 10,
5 y 1 dias, entregas, cancelaciones devueltas y sin devolver, una Garantia
RMA, una Orden con dos trabajos del mismo tipo y una creada a las 23:30 de
Cordoba) se consulta de tres formas que tienen que coincidir:

1. el SQL agregado (``PostgresReportesRepository``);
2. la referencia en Python sobre las mismas Ordenes
   (``ReportesEnMemoria`` con ``hechos_de``);
3. la API: cada KPI con su drill-down, las etapas con los pendientes y el
   CSV sin datos personales.

Ademas: el permiso configurable (403 por rol con sesion real). Datos
ficticios; solo lectura sobre el escenario.
"""

import os
import uuid
from dataclasses import fields
from datetime import timedelta
from urllib.parse import urlsplit, urlunsplit

import pytest

psycopg = pytest.importorskip("psycopg")
pytest.importorskip("psycopg_pool")

from fastapi.testclient import TestClient  # noqa: E402

from app.application.reporting import definiciones as d  # noqa: E402
from app.application.reporting.dashboard import vaciar_cache  # noqa: E402
from app.application.reporting.referencia import ReportesEnMemoria  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.repositories.reportes import (  # noqa: E402
    ColumnaOrden,
    Filtros,
    Profundizacion,
    TipoCierre,
    TipoProfundizacion,
    Ventana,
)
from app.storage.postgres.reporting import PostgresReportesRepository  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures import iteracion1 as it1  # noqa: E402
from tests.postgres.base_local import (  # noqa: E402
    VARIABLE,
    borrar_base,
    clonar_base,
    crear_base,
    url_admin_local,
)
from tests.postgres.sembrado import fijar_stock  # noqa: E402

pytestmark = pytest.mark.postgres

ROL = "rma_api_prueba"
RUTA = "/api/reports/dashboard"
PRIVADOS = (
    "Zulema Privada",
    "341-999888",
    "356938035643809",
    "Falla privada XYZ",
)


def _como_rol(url: str) -> str:
    partes = urlsplit(url)
    return urlunsplit(
        partes._replace(netloc=f"{ROL}@{partes.hostname}:{partes.port}")
    )


def _sql(url, sentencia, parametros=()):
    with psycopg.connect(url, autocommit=True) as conexion:
        cursor = conexion.execute(sentencia, parametros)
        return cursor.fetchall() if cursor.description else []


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
        fijar_stock(conexion, "INS-001", 200)
    nombre = urlsplit(base).path.lstrip("/")
    yield admin, nombre
    borrar_base(admin, nombre)


@pytest.fixture(scope="module")
def base(plantilla):
    admin, nombre = plantilla
    url = clonar_base(admin, nombre)
    yield url
    borrar_base(admin, urlsplit(url).path.lstrip("/"))


def _crear_privada(cliente) -> str:
    return f.ok(
        cliente.post(
            "/api/orders",
            json={
                "usuario_id": f.RECEPCION,
                "cliente": {
                    "nombre_apellido": PRIVADOS[0],
                    "telefono": PRIVADOS[1],
                },
                "equipo": {
                    "marca": "Apple",
                    "modelo": "iPhone 13",
                    "imei": PRIVADOS[2],
                    "falla_reportada": PRIVADOS[3],
                },
            },
        )
    )["id"]


@pytest.fixture(scope="module")
def escenario(base, tmp_path_factory):
    carpeta = tmp_path_factory.mktemp("dashboard")
    ajustes = Settings(
        _env_file=None,
        data_dir=carpeta,
        fotos_dir=carpeta / "fotos",
        persistencia="postgres",
        database_url=_como_rol(base),
    )
    with TestClient(create_app(ajustes)) as cliente:
        reloj = it1.instalar_reloj(cliente)
        o = {}

        def hace(dias, horas=0):
            reloj.desplazamiento = -timedelta(days=dias, hours=horas)

        hace(40)
        o["vieja"] = f.definida(cliente, f.BATERIA)
        hace(10)
        o["entregada"] = f.definida(cliente, f.BATERIA)
        hace(3)
        f.tomada(cliente, o["entregada"])
        f.ejecutar(cliente, o["entregada"])
        f.ok(f.aprobar(cliente, o["entregada"], "DET-001"))
        hace(1)
        f.notificar_pagar_entregar(cliente, o["entregada"])
        hace(5)
        o["cancelada"] = f.definida(cliente, f.PANTALLA)
        f.ok(f.cancelar_orden(cliente, o["cancelada"]))
        hace(4)
        f.ok(f.devolver(cliente, o["cancelada"]))
        hace(1, 2)
        o["anulada"] = f.definida(cliente, f.PANTALLA)
        f.ok(f.cancelar_orden(cliente, o["anulada"]))
        hace(0)
        o["dos_trabajos"] = f.definida(cliente, f.BATERIA, f.BATERIA)
        f.tomada(cliente, o["dos_trabajos"])
        o["privada"] = _crear_privada(cliente)
        o["garantia"] = f.ok(it1.iniciar_garantia(cliente, o["entregada"]))[
            "id"
        ]
        o["noche"] = f.crear(cliente)
        o["lista"] = f.definida(cliente, f.BATERIA)
        f.tomada(cliente, o["lista"])
        f.ejecutar(cliente, o["lista"])
        f.ok(f.aprobar(cliente, o["lista"], "DET-001"))
        reloj.desplazamiento = timedelta(0)

        # 23:30 de Cordoba de ayer = 02:30 UTC de hoy: es de AYER (R2).
        ahora = cliente.app.state.contexto.ahora()
        noche = d.inicio_del_dia(d.dia_de(ahora)) - timedelta(minutes=30)
        with psycopg.connect(base, autocommit=True) as conexion:
            conexion.execute("set session_replication_role = replica")
            conexion.execute(
                "update rma.orden set creada_en = %s where codigo = %s",
                (noche, o["noche"]),
            )
        vaciar_cache()
        contexto = cliente.app.state.contexto
        assert isinstance(contexto.reportes, PostgresReportesRepository)
        yield cliente, contexto, o, noche


@pytest.fixture
def repos(escenario):
    _, contexto, _, _ = escenario
    nombres = {u.id: u.nombre for u in contexto.catalogos.listar_usuarios()}
    hechos = [d.hechos_de(orden) for orden in contexto.ordenes.listar()]
    referencia = ReportesEnMemoria(lambda: hechos, lambda: nombres)
    return contexto.reportes, referencia, contexto.ahora()


FILTROS = (
    Filtros(),
    Filtros(origen="CLIENTE_EXTERNO"),
    Filtros(origen="RMA_GARANTIA_REPARACION"),
    Filtros(tecnico=f.TECNICO),
    Filtros(tipo=f.BATERIA),
    Filtros(tipo=f.PANTALLA),
    Filtros(origen="CLIENTE_EXTERNO", tipo=f.BATERIA, tecnico=f.TECNICO),
)


def _iguales(a, b):
    """Igualdad de dataclasses con tolerancia en los flotantes (medianas)."""
    for campo in fields(a):
        x, y = getattr(a, campo.name), getattr(b, campo.name)
        if isinstance(x, float) or isinstance(y, float):
            assert x == pytest.approx(y), campo.name
        else:
            assert x == y, campo.name


def test_el_escenario_cubre_los_casos(escenario):
    _, contexto, o, noche = escenario
    hechos = {h.codigo: h for h in map(d.hechos_de, contexto.ordenes.listar())}
    assert hechos[o["entregada"]].tipo_cierre is TipoCierre.ENTREGADA
    assert hechos[o["cancelada"]].tipo_cierre is TipoCierre.CANCELADA
    assert hechos[o["anulada"]].cerrada_en is None
    assert hechos[o["anulada"]].anulada_en is not None
    assert hechos[o["garantia"]].origen == "RMA_GARANTIA_REPARACION"
    assert hechos[o["noche"]].creada_en == noche
    assert d.dia_de(noche) == d.dia_de(contexto.ahora()) - timedelta(1)
    assert noche.date() == d.dia_de(contexto.ahora())  # UTC diria «hoy»


def test_el_sql_coincide_con_la_referencia(repos):
    sql, ref, ahora = repos
    hoy = d.dia_de(ahora)
    ventana_hoy = d.ventana_de_dias(hoy, hoy)
    inicio_ayer = d.inicio_del_dia(hoy - timedelta(1))
    ayer = Ventana(inicio_ayer, inicio_ayer + (ahora - ventana_hoy.inicio))
    dias = tuple(
        d.ventana_de_dias(hoy - timedelta(i), hoy - timedelta(i))
        for i in range(6, -1, -1)
    )
    instantes = tuple(
        d.inicio_del_dia(hoy - timedelta(i)) for i in range(45, -2, -1)
    )
    periodos = [
        d.ventana_de_dias(hoy - timedelta(n - 1), hoy) for n in (1, 7, 30, 90)
    ]
    # El escenario no es trivial: hay de todo en cada bloque.
    c = sql.conteos_hoy(Filtros(), hoy=ventana_hoy, ayer=ayer, dias=dias)
    # Hoy: dos_trabajos, privada, garantia y lista («noche» es de ayer).
    assert c.ingresadas_hoy == 4 and c.cierres_hoy.total == 0
    assert c.pendientes == 7 and c.pendientes_ayer >= 2
    assert sum(c.cierres_por_dia) == 2  # la entregada y la cancelada
    r = sql.resumen_periodo(Filtros(), periodos[2])
    assert r.cierres.total == 2 and r.cierres.canceladas == 1
    assert r.mediana_resolucion_dias is not None
    assert r.mediana_hasta_lista_dias is not None
    assert set(sql.antiguedad(Filtros(), ahora)) == {"0-2", "31+"}
    for filtros in FILTROS:
        assert sql.conteos_hoy(
            filtros, hoy=ventana_hoy, ayer=ayer, dias=dias
        ) == ref.conteos_hoy(filtros, hoy=ventana_hoy, ayer=ayer, dias=dias), (
            filtros
        )
        for periodo in periodos:
            assert sql.conteos_por_dia(
                filtros, periodo
            ) == ref.conteos_por_dia(filtros, periodo), filtros
            _iguales(
                sql.resumen_periodo(filtros, periodo),
                ref.resumen_periodo(filtros, periodo),
            )
        assert sql.pendientes_en(filtros, instantes) == ref.pendientes_en(
            filtros, instantes
        )
        assert sql.antiguedad(filtros, ahora) == ref.antiguedad(filtros, ahora)
        assert sql.abiertas(filtros) == ref.abiertas(filtros)


def _profundizaciones(ahora, codigos):
    hoy = d.dia_de(ahora)
    semana = d.ventana_de_dias(hoy - timedelta(6), hoy)
    ayer = d.ventana_de_dias(hoy - timedelta(1), hoy - timedelta(1))
    T = TipoProfundizacion
    yield Profundizacion()
    for ventana in (semana, ayer, d.ventana_de_dias(hoy - timedelta(29), hoy)):
        yield Profundizacion(T.INGRESADAS, ventana.inicio, ventana.fin)
        yield Profundizacion(T.CERRADAS, ventana.inicio, ventana.fin)
        yield Profundizacion(
            T.CERRADAS,
            ventana.inicio,
            ventana.fin,
            cierres=(TipoCierre.CANCELADA,),
        )
        yield Profundizacion(T.ANULADAS, ventana.inicio, ventana.fin)
    yield Profundizacion(T.PENDIENTES)
    for dias in (0, 2, 5, 11):
        yield Profundizacion(
            T.PENDIENTES_AL, d.inicio_del_dia(hoy - timedelta(dias))
        )
    yield Profundizacion(T.CODIGOS, codigos=codigos)
    for tramo in ("0-2", "3-7", "31+"):
        yield Profundizacion(T.TRAMO, tramo=tramo)


def test_el_historico_coincide_con_la_referencia(repos, escenario):
    sql, ref, ahora = repos
    _, _, o, _ = escenario
    codigos = (o["vieja"], o["anulada"], o["entregada"])  # la cerrada no entra
    for filtros in (
        Filtros(),
        Filtros(tipo=f.BATERIA),
        Filtros(tecnico=f.TECNICO),
    ):
        for p in _profundizaciones(ahora, codigos):
            for columna in ColumnaOrden:
                for descendente in (True, False):
                    for limite, desplazamiento in ((None, 0), (3, 0), (3, 3)):
                        argumentos = dict(
                            ahora=ahora,
                            busqueda=None,
                            columna=columna,
                            descendente=descendente,
                            limite=limite,
                            desplazamiento=desplazamiento,
                        )
                        assert sql.historico(
                            filtros, p, **argumentos
                        ) == ref.historico(filtros, p, **argumentos), (
                            filtros,
                            p,
                            columna,
                            descendente,
                            limite,
                        )
    for busqueda in ("iphone 13", o["privada"][-3:], "nada"):
        argumentos = dict(
            ahora=ahora,
            busqueda=busqueda,
            columna=ColumnaOrden.CODIGO,
            descendente=False,
            limite=None,
            desplazamiento=0,
        )
        assert sql.historico(
            Filtros(), Profundizacion(), **argumentos
        ) == ref.historico(Filtros(), Profundizacion(), **argumentos)


def _total(cliente, **params):
    respuesta = cliente.get(f"{RUTA}/orders", params=params)
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()["total"]


def test_api_kpis_etapas_y_serie_iguales_a_su_drill_down(escenario):
    cliente, _, o, _ = escenario
    for filtros in (
        {},
        {"tipo": f.BATERIA},
        {"origen": "RMA_GARANTIA_REPARACION"},
    ):
        r = f.ok(cliente.get(f"{RUTA}/summary", params=filtros))
        dia = {"desde": r["hoy"], "hasta": r["hoy"], **filtros}
        assert (
            _total(cliente, drill="ingresadas", **dia) == r["ingresadas_hoy"]
        )
        assert (
            _total(cliente, drill="cerradas", **dia)
            == r["cierres_hoy"]["total"]
        )
        assert _total(cliente, drill="anuladas", **dia) == r["anuladas_hoy"]
        assert (
            _total(cliente, drill="pendientes", **filtros) == r["pendientes"]
        )
        assert (
            _total(
                cliente,
                drill="codigos",
                situacion="LISTA_PARA_ENTREGAR",
                **filtros,
            )
            == r["listas_para_entregar"]["cantidad"]
        )
        e = f.ok(cliente.get(f"{RUTA}/stages", params=filtros))
        assert (
            sum(b["cantidad"] for b in e["etapas"])
            == e["pendientes"]
            == r["pendientes"]
        )
        assert sum(b["cantidad"] for b in e["antiguedad"]) == r["pendientes"]
        for barra in e["etapas"]:
            assert (
                _total(
                    cliente, drill="codigos", etapa=barra["clave"], **filtros
                )
                == barra["cantidad"]
            )
        for barra in e["antiguedad"]:
            assert (
                _total(cliente, drill="tramo", tramo=barra["clave"], **filtros)
                == barra["cantidad"]
            )
        s = f.ok(cliente.get(f"{RUTA}/series", params=filtros))
        assert s["puntos"][-1]["pendientes_al_final"] == r["pendientes"]
        for punto in s["puntos"][-12:]:
            rango = {
                "desde": punto["desde"],
                "hasta": punto["hasta"],
                **filtros,
            }
            assert (
                _total(cliente, drill="ingresadas", **rango)
                == punto["ingresadas"]
            )
            assert (
                _total(cliente, drill="cerradas", **rango) == punto["cerradas"]
            )
            assert (
                _total(
                    cliente,
                    drill="pendientes_al",
                    instante=punto["fin"],
                    **filtros,
                )
                == punto["pendientes_al_final"]
            )
    # R5: la Garantia RMA es un ingreso nuevo, filtrable por origen.
    garantias = f.ok(
        cliente.get(
            f"{RUTA}/summary", params={"origen": "RMA_GARANTIA_REPARACION"}
        )
    )
    assert garantias["ingresadas_hoy"] == 1
    # La Orden de dos trabajos del mismo tipo aparece una vez.
    filas = f.ok(
        cliente.get(
            f"{RUTA}/orders", params={"tipo": f.BATERIA, "por_pagina": 100}
        )
    )["filas"]
    codigos = [fila["codigo"] for fila in filas]
    assert codigos.count(o["dos_trabajos"]) == 1
    assert len(codigos) == len(set(codigos))


def test_api_cancelaciones_y_tipos_de_cierre(escenario):
    cliente, _, o, _ = escenario
    filas = {
        fila["codigo"]: fila
        for fila in f.ok(
            cliente.get(f"{RUTA}/orders", params={"por_pagina": 100})
        )["filas"]
    }
    assert filas[o["cancelada"]]["tipo_cierre"] == "CANCELADA"
    assert filas[o["cancelada"]]["situacion"] is None
    assert filas[o["anulada"]]["tipo_cierre"] is None
    assert filas[o["anulada"]]["situacion"] in (
        "SIN_TRABAJOS_VIGENTES",
        "CANCELADA_PENDIENTE_DEVOLUCION",
    )
    assert filas[o["entregada"]]["tipo_cierre"] == "ENTREGADA"
    assert filas[o["entregada"]]["tecnico_ultima_ejecucion"] == "Tecnico Demo"
    assert filas[o["entregada"]]["resolucion_dias"] == pytest.approx(
        9, abs=0.01
    )
    s = f.ok(
        cliente.get(
            f"{RUTA}/series",
            params={
                "desde": (
                    d.dia_de(cliente.app.state.contexto.ahora()) - timedelta(9)
                ).isoformat()
            },
        )
    )
    assert s["resumen"]["cierres"]["canceladas"] == 1
    # La mediana usa solo los cierres exitosos (excluye la cancelada).
    assert s["resumen"]["resueltas_para_mediana"] == 1


def test_api_sin_datos_personales(escenario):
    cliente, _, _, _ = escenario
    for ruta in (
        "summary",
        "series",
        "stages",
        "orders?por_pagina=100",
        "orders.csv",
        "options",
    ):
        texto = cliente.get(f"{RUTA}/{ruta}").text
        for privado in PRIVADOS:
            assert privado not in texto, (ruta, privado)
    lineas = (
        cliente.get(f"{RUTA}/orders.csv")
        .content.decode("utf-8-sig")
        .splitlines()
    )
    assert len(lineas) == 1 + _total(cliente)


def test_el_rol_de_la_api_lee_todo_lo_que_usa(base):
    """Las consultas corren con ``rma_backend`` (el rol de la API)."""
    tablas = (
        "orden",
        "evento_negocio",
        "ejecucion",
        "usuario",
        "detalle",
        "detalle_version",
        "tipo_reparacion",
    )
    for tabla in tablas:
        ((puede,),) = _sql(
            base,
            "select has_table_privilege('rma_backend', %s, 'select')",
            (f"rma.{tabla}",),
        )
        assert puede, tabla


def test_el_permiso_configurado_limita_el_dashboard(base, escenario):
    """Con sesion real y REPORTES_CONSULTAR solo para Coordinacion y
    Administracion (D-E5-12, por configuracion): 403 para Tecnico y
    Recepcion; 200 para los demas."""
    from app.api.seguridad import Autenticacion
    from app.core.autenticacion import VerificadorDeTokens, parametros_de
    from tests.postgres import test_autenticacion_postgres as auth_pg

    cliente, contexto, _, _ = escenario
    identidades = {
        u: str(uuid.uuid4())
        for u in (f.TECNICO, f.RECEPCION, f.COORDINADOR, f.ADMINISTRADOR)
    }
    auth_pg.IDENTIDAD.update(identidades)
    with psycopg.connect(base, autocommit=True) as conexion:
        for codigo, identidad in identidades.items():
            conexion.execute(
                "update rma.usuario set auth_user_id = %s where codigo = %s",
                (identidad, codigo),
            )
        conexion.execute(
            "insert into rma.permiso (codigo, roles) values "
            "('REPORTES_CONSULTAR',"
            " array['COORDINADOR_RMA', 'ADMINISTRADOR']) "
            "on conflict (codigo) do update set roles = excluded.roles"
        )
    app = cliente.app
    anterior = app.state.autenticacion
    settings = Settings(
        _env_file=None,
        auth_modo="supabase",
        auth_supabase_url=auth_pg.PROYECTO,
    )
    app.state.autenticacion = Autenticacion(
        VerificadorDeTokens(
            parametros_de(settings), lambda _: auth_pg.CLAVE.public_key()
        )
    )
    try:
        for ruta in ("summary", "stages", "orders", "orders.csv"):
            for usuario in (f.TECNICO, f.RECEPCION):
                respuesta = cliente.get(
                    f"{RUTA}/{ruta}", headers=auth_pg._sesion(usuario)
                )
                assert respuesta.status_code == 403, (
                    ruta,
                    usuario,
                    respuesta.text,
                )
            for usuario in (f.COORDINADOR, f.ADMINISTRADOR):
                respuesta = cliente.get(
                    f"{RUTA}/{ruta}", headers=auth_pg._sesion(usuario)
                )
                assert respuesta.status_code == 200, (
                    ruta,
                    usuario,
                    respuesta.text,
                )
    finally:
        app.state.autenticacion = anterior
        with psycopg.connect(base, autocommit=True) as conexion:
            conexion.execute(
                "delete from rma.permiso where codigo = 'REPORTES_CONSULTAR'"
            )
