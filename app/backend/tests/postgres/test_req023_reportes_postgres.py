"""REQ023 (DEC-AJ-99): los reportes de las Ordenes editadas, iguales en
PostgreSQL y en la referencia en memoria (``definiciones.hechos_de``).

- El cierre de una Orden editada es el registro de la entrega (lo que
  PostgreSQL guarda en ``cerrada_en``); con la entrega corregida, su fecha
  efectiva (16.7). Una edicion no es un cierre nuevo.
- T-05: el tecnico vigente (corregido) es el que filtra y el que figura
  como ultimo tecnico; la Ejecucion registrada no cambia.

Mismo esquema que ``test_reportes_dashboard_postgres`` (base con el rol de
la API), con un escenario propio para no cambiar el de esa prueba.
"""

from datetime import timedelta

import pytest

pytest.importorskip("psycopg")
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
)
from app.storage.postgres.reporting import PostgresReportesRepository  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures import iteracion1 as it1  # noqa: E402
from tests.postgres import test_reportes_dashboard_postgres as tablero  # noqa: E402

pytestmark = pytest.mark.postgres

plantilla = tablero.plantilla
base = tablero.base


def _editar(cliente, orden_id, *operaciones):
    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    return f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/administrative-edit",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "version_esperada": orden["version_edicion"],
                "operaciones": [
                    {"tipo": tipo, "datos": datos}
                    for tipo, datos in operaciones
                ],
            },
        )
    )["orden"]


def _entregar(cliente, orden_id):
    f.tomada(cliente, orden_id)
    f.ejecutar(cliente, orden_id)
    f.ok(f.aprobar(cliente, orden_id, "DET-001"))
    f.notificar_pagar_entregar(cliente, orden_id)


SEGUNDO_TECNICO = """
with nuevo as (
    insert into rma.usuario (codigo, nombre) values (%s, 'Tecnica B')
    returning id
)
insert into rma.usuario_rol (usuario_id, rol_id)
select nuevo.id, r.id from nuevo, rma.rol r where r.codigo = 'TECNICO'
returning usuario_id
"""


@pytest.fixture(scope="module")
def escenario(base, tmp_path_factory):
    # Un segundo tecnico real: T-05 exige que exista y pueda ejecutar.
    tablero._sql(base, SEGUNDO_TECNICO, (f.TECNICO_B,))
    carpeta = tmp_path_factory.mktemp("req023_reportes")
    ajustes = Settings(
        _env_file=None,
        data_dir=carpeta,
        fotos_dir=carpeta / "fotos",
        persistencia="postgres",
        database_url=tablero._como_rol(base),
    )
    with TestClient(create_app(ajustes)) as cliente:
        reloj = it1.instalar_reloj(cliente)
        o = {}

        def hace(dias):
            reloj.desplazamiento = -timedelta(days=dias)

        hace(9)
        o["sin_editar"] = f.definida(cliente, f.BATERIA)
        o["editada"] = f.definida(cliente, f.BATERIA)
        o["corregida"] = f.definida(cliente, f.BATERIA)
        hace(5)
        _entregar(cliente, o["sin_editar"])
        _entregar(cliente, o["editada"])
        hace(3)
        _entregar(cliente, o["corregida"])
        reloj.desplazamiento = timedelta(0)
        editada = f.ok(cliente.get(f"/api/orders/{o['editada']}"))
        _editar(
            cliente,
            o["editada"],
            ("CORREGIR_INGRESO", {"falla_reportada": "No carga"}),
            (
                "CORREGIR_EJECUCION",
                {
                    "ejecucion_id": editada["ejecuciones"][0]["id"],
                    "campo": "usuario_id",
                    "nuevo": f.TECNICO_B,
                },
            ),
        )
        corregida = f.ok(cliente.get(f"/api/orders/{o['corregida']}"))
        _editar(
            cliente,
            o["corregida"],
            ("CORREGIR_ENTREGA", {"fecha_efectiva": corregida["created_at"]}),
        )
        vaciar_cache()
        contexto = cliente.app.state.contexto
        assert isinstance(contexto.reportes, PostgresReportesRepository)
        yield cliente, contexto, o


@pytest.fixture
def repos(escenario):
    _, contexto, _ = escenario
    nombres = {u.id: u.nombre for u in contexto.catalogos.listar_usuarios()}
    hechos = [d.hechos_de(orden) for orden in contexto.ordenes.listar()]
    referencia = ReportesEnMemoria(lambda: hechos, lambda: nombres)
    return contexto.reportes, referencia, contexto.ahora()


def test_el_cierre_y_el_tecnico_de_las_editadas(escenario, base):
    _, contexto, o = escenario
    hechos = {h.codigo: h for h in map(d.hechos_de, contexto.ordenes.listar())}
    editada = contexto.ordenes.obtener(o["editada"])
    assert editada.ediciones_administrativas
    assert editada.ejecuciones[0].usuario_id == f.TECNICO
    assert hechos[o["editada"]].cerrada_en == editada.entrega.fecha
    assert hechos[o["editada"]].tecnico_ultimo == f.TECNICO_B
    corregida = contexto.ordenes.obtener(o["corregida"])
    assert hechos[o["corregida"]].cerrada_en == corregida.created_at
    # La base no cambia el cierre registrado: lo corrige la lectura.
    ((cerrada_en,),) = tablero._sql(
        base,
        "select cerrada_en from rma.orden where codigo = %s",
        (o["editada"],),
    )
    assert cerrada_en == editada.entrega.fecha


@pytest.mark.parametrize(
    "filtros",
    [
        Filtros(),
        Filtros(tecnico=f.TECNICO),
        Filtros(tecnico=f.TECNICO_B),
        Filtros(tipo=f.BATERIA),
    ],
)
def test_el_sql_coincide_con_la_referencia(repos, filtros):
    sql, ref, ahora = repos
    for columna in (ColumnaOrden.CODIGO, ColumnaOrden.CERRADA_EN):
        argumentos = dict(
            ahora=ahora,
            busqueda=None,
            columna=columna,
            descendente=False,
            limite=None,
            desplazamiento=0,
        )
        assert sql.historico(
            filtros, Profundizacion(), **argumentos
        ) == ref.historico(filtros, Profundizacion(), **argumentos)


def test_api_filtra_por_el_tecnico_vigente(escenario):
    cliente, _, o = escenario

    def codigos(tecnico):
        filas = f.ok(
            cliente.get(
                "/api/reports/dashboard/orders", params={"tecnico": tecnico}
            )
        )["filas"]
        return {fila["codigo"] for fila in filas}

    assert o["editada"] in codigos(f.TECNICO_B)
    assert o["editada"] not in codigos(f.TECNICO)
    assert o["sin_editar"] in codigos(f.TECNICO)
