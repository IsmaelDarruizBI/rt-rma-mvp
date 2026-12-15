"""Medicion local de la vista global de movimientos (REQ020, P-47).

No es parte de la suite (el nombre no empieza con ``test_``): se ejecuta a
mano, contra la base descartable local de ``tests/postgres`` (datos
ficticios; nunca un servidor remoto). Genera Ordenes con el flujo real de
la API (alta, ingreso, cola, toma y ejecucion con consumo de una bateria)
y las replica con el repositorio de PostgreSQL (``guardar``: las mismas
tablas y triggers que una Orden real, con codigos nuevos y los movimientos
repartidos en el ultimo año), y mide ``GET /api/inventory/movements`` de
punta a punta en cada escala. Generarlas todas por la API llevaba unos 2 s
por Orden.

Uso, desde ``app/backend``::

    RMA_TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:54329/postgres \\
    RMA_MEDICION_ESCALAS=100,1000,3600 \\
        .venv/Scripts/python -m pytest -s -p no:cacheprovider \\
        tests/postgres/medicion_movimientos_inventario.py

Escalas: Ordenes con movimientos acumuladas (por defecto 100, 1000 y 3600,
un año a 300 Ordenes por mes, la hipotesis de P2-37).
"""

import os
import random
import re
import statistics
import time
from datetime import date, timedelta

import psycopg
import pytest

pytest.importorskip("psycopg_pool")

from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres.sembrado import fijar_stock  # noqa: E402
from tests.postgres.test_requisitos_pieza_postgres import (  # noqa: E402
    admin,
    api,
    armar,
    base,
    corpus,
    plantilla,
)

__all__ = ["admin", "api", "armar", "base", "corpus", "plantilla"]

REPETICIONES = 15
# Ordenes reales generadas por la API que se replican.
PLANTILLAS = int(os.environ.get("RMA_MEDICION_PLANTILLAS", "20"))
PROPIOS = re.compile(r'"((?:TOM|EJE|MOV)-[0-9a-f]+)"')
ESCALAS = [
    int(n)
    for n in os.environ.get("RMA_MEDICION_ESCALAS", "100,1000,3600").split(",")
]


def _orden_con_consumo(cliente) -> str:
    orden_id = f.definida(cliente, f.BATERIA)
    f.tomada(cliente, orden_id)
    f.ejecutar(cliente, orden_id)
    return orden_id


def _replicar(ordenes, plantilla, numero: int, azar) -> None:
    """Una copia de la Orden con codigo nuevo y sus movimientos movidos a
    un dia del ultimo año. Los codigos propios de la Orden (los de sus
    documentos, toma, ejecucion y movimientos, y las referencias
    entre ellos) se renombran; los de catalogos y usuarios, no."""
    corrimiento = timedelta(
        days=azar.randrange(365), minutes=azar.randrange(1440)
    )
    movidos = plantilla.model_copy(
        update={
            "movimientos_insumo": [
                m.model_copy(update={"fecha": m.fecha - corrimiento})
                for m in plantilla.movimientos_insumo
            ]
        }
    )
    codigo = ordenes.reservar_codigo()
    texto = movidos.model_dump_json().replace(f'"{plantilla.id}', f'"{codigo}')
    texto = PROPIOS.sub(lambda m: f'"{m.group(1)}-M{numero}"', texto)
    ordenes.guardar(type(plantilla).model_validate_json(texto))


def _medir(cliente, params) -> tuple[float, float, int]:
    tiempos = []
    cantidad = 0
    for vuelta in range(REPETICIONES + 1):
        inicio = time.perf_counter()
        respuesta = cliente.get("/api/inventory/movements", params=params)
        ms = (time.perf_counter() - inicio) * 1000
        assert respuesta.status_code == 200, respuesta.text[:300]
        cantidad = len(respuesta.json())
        if vuelta:  # la primera calienta
            tiempos.append(ms)
    tiempos.sort()
    p95 = tiempos[max(0, round(0.95 * len(tiempos)) - 1)]
    return statistics.median(tiempos), p95, cantidad


def test_medir_movimientos(admin, base):
    _, cliente = admin
    with psycopg.connect(base, autocommit=True) as conexion:
        fijar_stock(conexion, f.INSUMO_BATERIA, 1_000_000)
    hoy = date.today()
    consultas = [
        (
            "Últimos 30 días (predeterminado)",
            {
                "desde": (hoy - timedelta(days=29)).isoformat(),
                "hasta": hoy.isoformat(),
            },
        ),
        ("Sin período", {}),
        ("Un producto", {"insumo_id": f.INSUMO_BATERIA}),
        (
            "Un tipo y 7 días",
            {
                "tipo": "CONSUMO",
                "desde": (hoy - timedelta(days=6)).isoformat(),
                "hasta": hoy.isoformat(),
            },
        ),
    ]
    contexto = admin[0].state.contexto
    azar = random.Random(20261215)
    inicio = time.perf_counter()
    plantillas_ids = [_orden_con_consumo(cliente) for _ in range(PLANTILLAS)]
    with contexto.lectura():
        plantillas = [contexto.ordenes.obtener(i) for i in plantillas_ids]
    generadas = PLANTILLAS
    for escala in ESCALAS:
        for numero in range(generadas, escala):
            with contexto.unidad_de_trabajo.transaccion():
                _replicar(
                    contexto.ordenes,
                    plantillas[numero % PLANTILLAS],
                    numero,
                    azar,
                )
        generadas = max(generadas, escala)
        # La reposicion: un ingreso de stock por escala.
        with psycopg.connect(base, autocommit=True) as conexion:
            fijar_stock(conexion, f.INSUMO_BATERIA, 1_000_000)
        carga = time.perf_counter() - inicio
        inicio = time.perf_counter()
        with psycopg.connect(base, autocommit=True) as conexion:
            movimientos = conexion.execute(
                "select count(*) from rma.movimiento_inventario"
            ).fetchone()[0]
            ordenes = conexion.execute(
                "select count(*) from rma.orden"
            ).fetchone()[0]
            conexion.execute("analyze")
        print(
            f"\n## {ordenes} Órdenes, {movimientos} movimientos en el libro "
            f"(generación {carga:.0f} s)"
        )
        print("| Consulta | Mediana (ms) | p95 (ms) | Movimientos devueltos |")
        print("|---|---|---|---|")
        for etiqueta, params in consultas:
            mediana, p95, cantidad = _medir(cliente, params)
            print(f"| {etiqueta} | {mediana:.0f} | {p95:.0f} | {cantidad} |")
