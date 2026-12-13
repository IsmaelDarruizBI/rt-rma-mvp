"""Medición local del buscador (REQ013) con volumen sintético.

Para cada escala: base descartable en PostgreSQL local, carga masiva por SQL
(datos ficticios), ANALYZE y tiempos de GET /api/clients/search de punta a
punta (TestClient). La base se borra al terminar. Nunca toca un servidor
remoto (url_admin_local lo rechaza).

Uso, desde app/backend (P-46 y DEUDA_TECNICA.md, P2-37):

    .venv/Scripts/python.exe \
        ../../supabase/scripts/validacion_local/medir_buscador_clientes.py \
        postgresql://postgres@127.0.0.1:54329/postgres
"""

import statistics
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import psycopg

sys.path.insert(0, ".")
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.postgres.base_local import (  # noqa: E402
    borrar_base,
    crear_base,
    url_admin_local,
)

ESCALAS = [
    ("UAT (~100 Órdenes)", 60, 100),
    ("Operación estimada (10.000 Órdenes)", 6_000, 10_000),
    ("Estrés (100.000 Órdenes)", 60_000, 100_000),
]
REPETICIONES = 15

CARGA = """
SET session_replication_role = replica;
INSERT INTO rma.cliente (codigo, nombre, telefono, creado_en, modificado_en)
SELECT 'CLI-P' || lpad(i::text, 7, '0'),
       (ARRAY['Ana','Bruno','Lucía','Martín','Sofía','José','María','Iñaki',
              'Valentina','Julián'])[1 + (i * 7) % 10] || ' ' ||
       (ARRAY['Gómez','Pérez','Fernández','Rodríguez','López','Martínez',
              'García','Sánchez','Romero','Díaz','Núñez','Álvarez'])
           [1 + (i * 13) % 12] || ' ' || i,
       '341-555-' || i, now() - make_interval(days => i % 1000), now()
  FROM generate_series(1, %(nc)s) i;

INSERT INTO rma.documento_cliente (cliente_id, tipo_documento_id,
       exige_unicidad, numero_ingresado, numero_normalizado)
SELECT c.id, (SELECT id FROM rma.tipo_documento WHERE codigo = 'DNI'), true,
       (20000000 + substr(c.codigo, 6)::int)::text,
       (20000000 + substr(c.codigo, 6)::int)::text
  FROM rma.cliente c WHERE c.codigo LIKE 'CLI-P%%';

INSERT INTO rma.equipo (codigo, imei, numero_serie, color)
SELECT 'EQP-P' || lpad(i::text, 7, '0'),
       '35' || lpad(i::text, 13, '0'),
       CASE WHEN i %% 10 = 0 THEN 'SN' || i END, 'Negro'
  FROM generate_series(1, %(no)s) i;

INSERT INTO rma.orden (codigo, origen, estado_workflow, posicion_proceso,
       cliente_id, equipo_id, cliente_tipo_persona, cliente_nombre,
       cliente_documento_tipo, cliente_documento_numero, cliente_telefono,
       equipo_marca, equipo_modelo, equipo_color, equipo_imei,
       equipo_numero_serie, falla_reportada, creada_en, modificado_en,
       cerrada_en)
SELECT 'OR-' || lpad(i::text, 6, '0'), 'CLIENTE_EXTERNO',
       CASE WHEN i %% 5 = 0 THEN 'REQUERIMIENTO' ELSE 'ENTREGADA' END,
       CASE WHEN i %% 5 = 0 THEN 'PROC-REP-040' ELSE 'EVT-REP-999' END,
       c.id, e.id, 'FISICA', c.nombre, 'DNI',
       (20000000 + substr(c.codigo, 6)::int)::text, c.telefono,
       'Apple', 'iPhone 13', 'Negro', e.imei, e.numero_serie,
       'Falla ficticia.', now() - make_interval(hours => i),
       now(), CASE WHEN i %% 5 = 0 THEN NULL ELSE now() END
  FROM generate_series(1, %(no)s) i
  JOIN rma.cliente c
    ON c.codigo = 'CLI-P' || lpad((((i - 1) %% %(nc)s) + 1)::text, 7, '0')
  JOIN rma.equipo e ON e.codigo = 'EQP-P' || lpad(i::text, 7, '0');
SET session_replication_role = DEFAULT;
ANALYZE rma.cliente; ANALYZE rma.documento_cliente;
ANALYZE rma.equipo; ANALYZE rma.orden;
"""


def medir(api, q):
    tiempos = []
    cantidad = None
    for vuelta in range(REPETICIONES + 1):
        inicio = time.perf_counter()
        r = api.get(
            "/api/clients/search",
            params={"q": q, "usuario_id": "RECEP-001"},
        )
        ms = (time.perf_counter() - inicio) * 1000
        assert r.status_code == 200, r.text[:300]
        cantidad = len(r.json()["clientes"])
        if vuelta:  # la primera calienta
            tiempos.append(ms)
    tiempos.sort()
    p95 = tiempos[max(0, int(round(0.95 * len(tiempos))) - 1)]
    return statistics.median(tiempos), p95, cantidad


def main():
    admin = url_admin_local(sys.argv[1])
    for nombre, nc, no in ESCALAS:
        base = crear_base(admin)
        try:
            with psycopg.connect(base, autocommit=True) as c:
                inicio = time.perf_counter()
                sql = (
                    CARGA.replace("%(nc)s", str(nc))
                    .replace("%(no)s", str(no))
                    .replace("%%", "%")
                )
                c.execute(sql.encode(), prepare=False)
                carga = time.perf_counter() - inicio
                n_o = c.execute("select count(*) from rma.orden").fetchone()[0]
                n_c = c.execute(
                    "select count(*) from rma.cliente"
                ).fetchone()[0]
            carpeta = Path(tempfile.mkdtemp(prefix="rma-perf-"))
            ajustes = Settings(
                _env_file=None,
                data_dir=carpeta,
                fotos_dir=carpeta / "fotos",
                persistencia="postgres",
                database_url=base,
            )
            consultas = [
                ("DNI", str(20000000 + nc // 2)),
                ("IMEI", "35" + str(no // 2).rjust(13, "0")),
                ("Nombre amplio («gomez»)", "gomez"),
                ("Nombre y apellido («valentina romero»)", "valentina romero"),
                ("Sin resultados («zzzz»)", "zzzz"),
            ]
            print(
                f"\n## {nombre}: {n_c} clientes, {n_o} Órdenes "
                f"(carga {carga:.1f} s)"
            )
            print("| Búsqueda | Mediana (ms) | p95 (ms) | Resultados |")
            print("|---|---|---|---|")
            with TestClient(create_app(ajustes)) as api:
                for etiqueta, q in consultas:
                    mediana, p95, cant = medir(api, q)
                    print(
                        f"| {etiqueta} | {mediana:.0f} | {p95:.0f} | {cant} |"
                    )
        finally:
            borrar_base(admin, urlsplit(base).path.lstrip("/"))


if __name__ == "__main__":
    main()
