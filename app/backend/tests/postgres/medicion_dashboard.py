"""Medicion local del dashboard operativo (REQ022, P-49).

No es parte de la suite (el nombre no empieza con ``test_``): se ejecuta a
mano, contra la base descartable local de ``tests/postgres`` (datos
ficticios; nunca un servidor remoto). Genera Ordenes plantilla con el flujo
real de la API (entregadas, canceladas y devueltas, y abiertas en distintas
etapas) y las replica con el repositorio de PostgreSQL (``guardar``: las
mismas tablas y triggers que una Orden real), con codigos nuevos y todas
sus fechas corridas al azar: las cerradas, dentro del ultimo año; las
abiertas, dentro de los ultimos 60 dias. Mide cada endpoint del dashboard
de punta a punta en cada escala. Es el mismo enfoque que
``medicion_movimientos_inventario.py`` de la Entrega 3.

Uso, desde ``app/backend``::

    RMA_TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:54329/postgres \\
    RMA_MEDICION_ESCALAS=100,1000,3600 \\
        .venv/Scripts/python -m pytest -s -p no:cacheprovider \\
        tests/postgres/medicion_dashboard.py

Escalas: Ordenes acumuladas (por defecto 100, 1000 y 3600, un año a 300
Ordenes por mes, la hipotesis de P2-37). Con ``RMA_MEDICION_INDICES=1``
crea, antes de medir la ultima escala, los indices candidatos y vuelve a
medir (para decidir si la migracion se justifica).
"""

import os
import random
import re
import statistics
import time
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

pytest.importorskip("psycopg_pool")

from app.application.reporting.dashboard import vaciar_cache  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures import iteracion1 as it1  # noqa: E402
from tests.postgres.sembrado import fijar_stock  # noqa: E402
from tests.postgres.test_reportes_dashboard_postgres import (  # noqa: E402
    _como_rol,
    base,
    plantilla,
)

__all__ = ["base", "plantilla"]

REPETICIONES = 15
ESCALAS = [
    int(n)
    for n in os.environ.get("RMA_MEDICION_ESCALAS", "100,1000,3600").split(",")
]
# Proporcion de Ordenes abiertas entre las replicas (con 300 por mes, unas
# 70 a 300 abiertas a la vez, P2-37).
ABIERTAS = float(os.environ.get("RMA_MEDICION_ABIERTAS", "0.06"))
PROPIOS = re.compile(
    r'"((?:TOM|EJE|MOV|PAG|DOC|COM|DEV|CHK|FOT|SEG|AJ|REC|ENT)-[0-9A-Za-z]+)"'
)
FECHA = re.compile(
    r'"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2}))"'
)
INDICES = (
    "create index if not exists medicion_orden_creada "
    "on rma.orden (creada_en)",
    "create index if not exists medicion_orden_cerrada "
    "on rma.orden (cerrada_en) where cerrada_en is not null",
)


def _plantillas(cliente) -> tuple[list[str], list[str]]:
    """Cerradas (entregadas y una cancelada devuelta) y abiertas en
    distintas etapas."""
    cerradas, abiertas = [], []
    for _ in range(6):
        cerradas.append(it1.entregada(cliente))
    cancelada = f.definida(cliente, f.PANTALLA)
    f.ok(f.cancelar_orden(cliente, cancelada))
    f.ok(f.devolver(cliente, cancelada))
    cerradas.append(cancelada)
    abiertas.append(f.crear(cliente))
    abiertas.append(f.definida(cliente, f.BATERIA))
    tomada = f.definida(cliente, f.BATERIA)
    f.tomada(cliente, tomada)
    abiertas.append(tomada)
    en_curso = f.definida(cliente, f.BATERIA)
    f.tomada(cliente, en_curso)
    f.ejecutar(cliente, en_curso)
    abiertas.append(en_curso)
    lista = f.definida(cliente, f.BATERIA)
    f.tomada(cliente, lista)
    f.ejecutar(cliente, lista)
    f.ok(f.aprobar(cliente, lista, "DET-001"))
    abiertas.append(lista)
    anulada = f.definida(cliente, f.PANTALLA)
    f.ok(f.cancelar_orden(cliente, anulada))
    abiertas.append(anulada)
    return cerradas, abiertas


def _replicar(ordenes, plantilla, numero: int, corrimiento: timedelta) -> None:
    codigo = ordenes.reservar_codigo()
    texto = plantilla.model_dump_json().replace(
        f'"{plantilla.id}', f'"{codigo}'
    )
    texto = PROPIOS.sub(lambda m: f'"{m.group(1)}-M{numero}"', texto)

    def correr(m):
        instante = datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
        return '"' + (instante - corrimiento).isoformat() + '"'

    texto = FECHA.sub(correr, texto)
    copia = type(plantilla).model_validate_json(texto)
    if copia.esta_cerrada:
        # La base no admite insertar una Orden ya cerrada (la raiz se cierra
        # al final de un guardar sobre una Orden existente): primero se
        # guarda abierta, sin la salida, y despues se cierra.
        abierta = copia.model_copy(
            update={
                "estado_workflow": plantilla_previa(copia),
                "current_process": "PROC-REP-260",
                "entrega": None,
                "devolucion": None,
            }
        )
        ordenes.guardar(abierta)
    ordenes.guardar(copia)


def plantilla_previa(orden):
    from app.domain.models import EstadoWorkflow

    if orden.estado_workflow is EstadoWorkflow.CANCELADA:
        return EstadoWorkflow.CANCELADA
    return EstadoWorkflow.REPARACION_LISTA


def _medir(cliente, ruta, params, *, sin_cache=False):
    tiempos = []
    for vuelta in range(REPETICIONES + 1):
        if sin_cache:
            vaciar_cache()
        inicio = time.perf_counter()
        respuesta = cliente.get(ruta, params=params)
        ms = (time.perf_counter() - inicio) * 1000
        assert respuesta.status_code == 200, respuesta.text[:300]
        if vuelta:  # la primera calienta
            tiempos.append(ms)
    tiempos.sort()
    p95 = tiempos[max(0, round(0.95 * len(tiempos)) - 1)]
    return statistics.median(tiempos), p95


def _consultas(hoy):
    r = "/api/reports/dashboard"
    return [
        ("summary (cache de situaciones vacío)", f"{r}/summary", {}, True),
        ("summary (cache vigente)", f"{r}/summary", {}, False),
        ("stages (cache vigente)", f"{r}/stages", {}, False),
        ("series 30 días", f"{r}/series", {}, False),
        (
            "series 90 días",
            f"{r}/series",
            {"desde": (hoy - timedelta(89)).isoformat()},
            False,
        ),
        (
            "series 365 días",
            f"{r}/series",
            {"desde": (hoy - timedelta(364)).isoformat()},
            False,
        ),
        (
            "series 30 días, un técnico",
            f"{r}/series",
            {"tecnico": f.TECNICO},
            False,
        ),
        ("orders página 1", f"{r}/orders", {}, False),
        (
            "orders, ordenadas por resolución",
            f"{r}/orders",
            {"orden": "resolucion"},
            False,
        ),
        (
            "orders, drill de una etapa",
            f"{r}/orders",
            {"drill": "codigos", "etapa": "COLA"},
            False,
        ),
        ("orders.csv (todas)", f"{r}/orders.csv", {}, False),
    ]


def test_medir_dashboard(base, tmp_path):
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app

    with psycopg.connect(base, autocommit=True) as conexion:
        fijar_stock(conexion, "INS-001", 1_000_000)
    ajustes = Settings(
        _env_file=None,
        data_dir=tmp_path,
        fotos_dir=tmp_path / "fotos",
        persistencia="postgres",
        database_url=_como_rol(base),
    )
    azar = random.Random(20261217)
    with TestClient(create_app(ajustes)) as cliente:
        contexto = cliente.app.state.contexto
        inicio = time.perf_counter()
        cerradas_ids, abiertas_ids = _plantillas(cliente)
        with contexto.lectura():
            cerradas = [contexto.ordenes.obtener(i) for i in cerradas_ids]
            abiertas = [contexto.ordenes.obtener(i) for i in abiertas_ids]
        generadas = len(cerradas) + len(abiertas)
        hoy = datetime.now(timezone.utc).date()
        for posicion, escala in enumerate(ESCALAS):
            for numero in range(generadas, escala):
                if azar.random() < ABIERTAS:
                    plantilla_ = abiertas[numero % len(abiertas)]
                    dias = azar.randrange(60)
                else:
                    plantilla_ = cerradas[numero % len(cerradas)]
                    dias = 1 + azar.randrange(364)
                corrimiento = timedelta(
                    days=dias, minutes=azar.randrange(1440)
                )
                with contexto.unidad_de_trabajo.transaccion():
                    _replicar(
                        contexto.ordenes, plantilla_, numero, corrimiento
                    )
            generadas = max(generadas, escala)
            with psycopg.connect(base, autocommit=True) as conexion:
                fijar_stock(conexion, "INS-001", 1_000_000)
                conexion.execute("analyze")
                ordenes, abiertas_n, eventos = conexion.execute(
                    "select count(*),"
                    " count(*) filter (where cerrada_en is null),"
                    " (select count(*) from rma.evento_negocio) from rma.orden"
                ).fetchone()
            carga = time.perf_counter() - inicio
            vueltas = [False]
            if posicion == len(ESCALAS) - 1 and os.environ.get(
                "RMA_MEDICION_INDICES"
            ):
                vueltas.append(True)
            for con_indices in vueltas:
                if con_indices:
                    with psycopg.connect(base, autocommit=True) as conexion:
                        for sentencia in INDICES:
                            conexion.execute(sentencia)
                        conexion.execute("analyze")
                print(
                    f"\n## {ordenes} Órdenes ({abiertas_n} abiertas), "
                    f"{eventos} eventos (generación {carga:.0f} s)"
                    + (" — CON índices candidatos" if con_indices else "")
                )
                print("| Consulta | Mediana (ms) | p95 (ms) |")
                print("|---|---|---|")
                for etiqueta, ruta, params, sin_cache in _consultas(hoy):
                    mediana, p95 = _medir(
                        cliente, ruta, params, sin_cache=sin_cache
                    )
                    print(f"| {etiqueta} | {mediana:.0f} | {p95:.0f} |")
            inicio = time.perf_counter()
