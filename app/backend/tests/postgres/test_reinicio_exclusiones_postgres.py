"""Exclusiones de la conciliacion en el reinicio y la limpieza del UAT
(DEC-AJ-71, opcion A): son operativas. Se vacian, se respaldan y se
restauran junto con su auditoria (``cambio_configuracion``) y con las
conciliaciones que las usan; nunca queda una exclusion sin la traza de su
autorizacion ni se fabrica una auditoria.

Corre los scripts reales de ``supabase/scripts/reinicio_uat`` en modo
``aplicar`` sobre una base descartable (nunca sobre el UAT). Datos
ficticios y PDF sinteticos.
"""

from pathlib import Path

import pytest

pytest.importorskip("psycopg_pool")
pytest.importorskip("pdfplumber")

import psycopg  # noqa: E402

from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures.recuento_pdf import fila, pdf_recuento  # noqa: E402
from tests.postgres.test_conciliacion_aplicar_postgres import (  # noqa: E402
    _aplicar,
    _ok,
    entorno,
)
from tests.postgres.test_conciliacion_inventario_postgres import (  # noqa: E402
    _corte,
    _filas,
    _inventario,
    _vista,
)
from tests.postgres.test_ordenes_postgres import _ejecutar, _sql  # noqa: E402
from tests.postgres.test_requisitos_pieza_postgres import (  # noqa: E402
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
    "admin", "api", "armar", "base", "catalogo", "corpus", "entorno",
    "plantilla",
]

pytestmark = pytest.mark.postgres

SCRIPTS = (
    Path(__file__).resolve().parents[4]
    / "supabase" / "scripts" / "reinicio_uat"
)
SQL_EXCLUSIONES = (
    "select id::text, sku, motivo, activo from rma.inventario_exclusion "
    "order by sku"
)
SQL_AUDITORIA = (
    "select secuencia, clave, campo, valor_anterior, valor_nuevo "
    "from rma.cambio_configuracion where entidad = 'INVENTARIO_EXCLUSION' "
    "order by secuencia"
)
SQL_LINEAS_EXCLUIDAS = (
    "select l.exclusion_id::text, l.exclusion_sku "
    "from rma.conciliacion_inventario_linea l "
    "where l.estado = 'EXCLUIDA' order by l.exclusion_sku"
)


@pytest.fixture(autouse=True)
def _lectura_en_proceso(monkeypatch):
    monkeypatch.setenv("RMA_PDF_LECTURA_AISLADA", "0")


def _script(nombre: str, **reemplazos: str) -> str:
    texto = (SCRIPTS / nombre).read_text(encoding="utf-8")
    for viejo, nuevo in reemplazos.items():
        assert texto.count(viejo) == 1, viejo
        texto = texto.replace(viejo, nuevo)
    return texto


def _correr(base: str, texto: str) -> list[str]:
    avisos: list[str] = []
    with psycopg.connect(base, autocommit=True) as conexion:
        conexion.add_notice_handler(lambda d: avisos.append(d.message_primary))
        conexion.execute(texto)
    return avisos


def _como_supabase(base: str) -> None:
    """Lo que los scripts leen de Supabase y una base local no tiene: el
    registro de migraciones y las cuentas de Auth de los usuarios de RMA,
    activos y vinculados (como en ensayar_migracion_integral.py)."""
    versiones = ", ".join(
        f"('{m.name.split('_')[0]}')"
        for m in sorted((SCRIPTS.parents[1] / "migrations").glob("*.sql"))
    )
    _ejecutar(
        base,
        "create schema if not exists supabase_migrations; "
        "create table if not exists supabase_migrations.schema_migrations "
        "(version text primary key); "
        "insert into supabase_migrations.schema_migrations values "
        f"{versiones} "
        "on conflict do nothing; "
        "create schema if not exists auth; "
        "create table if not exists auth.users "
        "(id uuid primary key, email text); "
        "update rma.usuario set auth_user_id = gen_random_uuid() "
        "where auth_user_id is null; "
        "insert into auth.users (id, email) "
        "select auth_user_id, codigo || '@usuarios.rma.invalid' "
        "from rma.usuario on conflict do nothing",
    )


def _reinicio(base: str) -> str:
    ordenes = [
        o
        for (o,) in _sql(base, "select codigo from rma.orden order by codigo")
    ]
    texto = (SCRIPTS / "01_reiniciar.sql").read_text(encoding="utf-8")
    inicio = texto.index("v_ordenes constant text[] := array[")
    fin = texto.index("];", inicio) + 2
    texto = (
        texto[:inicio]
        + "v_ordenes constant text[] := array["
        + ", ".join(f"'{o}'" for o in ordenes)
        + "]::text[];"
        + texto[fin:]
    )
    # Sin el insumo de demostracion del UAT: todo el stock vuelve a cero.
    stock = (
        "v_stock constant jsonb := '[{\"clave\": \"INS-001\", "
        "\"codigo\": \"BAT-IP14\", \"cantidad\": 10}]';"
    )
    assert texto.count(stock) == 1
    texto = texto.replace(stock, "v_stock constant jsonb := '[]';")
    # Los usuarios: el UAT tiene 4; la base de prueba, los de sus cargas.
    ((usuarios,),) = _sql(base, "select count(*) from rma.usuario")
    guarda = "if v_n <> 4 or (select count(*) from rma.usuario) <> 4 then"
    assert texto.count(guarda) == 1
    texto = texto.replace(
        guarda,
        f"if v_n <> {usuarios} or "
        f"(select count(*) from rma.usuario) <> {usuarios} then",
    )
    vinculos = "  if v_n <> 4 then"
    assert texto.count(vinculos) == 1
    texto = texto.replace(vinculos, f"  if v_n <> {usuarios} then")
    return texto.replace(
        "v_modo constant text := 'ensayo';",
        "v_modo constant text := 'aplicar';",
    )


def _exclusion(cliente, sku: str, motivo: str) -> dict:
    return _ok(
        cliente.post(
            "/api/inventory/exclusions",
            json={"usuario_id": f.ADMINISTRADOR, "sku": sku, "motivo": motivo},
        ),
        201,
    )


def _conciliacion_con_exclusion(base, cliente) -> None:
    """Una exclusion auditada (alta y un cambio) usada por CONC-0001."""
    creada = _exclusion(cliente, "SRV-REINICIO", "Servicio ficticio")
    _ok(
        cliente.put(
            f"/api/inventory/exclusions/{creada['id']}",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "motivo": "Servicio ficticio, motivo revisado",
                "activo": True,
            },
        )
    )
    inventario = _inventario(base)
    corte = _corte(base)
    contenido = pdf_recuento(
        _filas(inventario) + [fila("srv-reinicio", 2)], generado=None
    )
    vista = _ok(_vista(cliente, contenido, corte=corte.isoformat()))
    _ok(
        _aplicar(cliente, contenido, vista["huella"], corte=corte.isoformat()),
        201,
    )


def test_el_reinicio_y_la_restauracion_llevan_exclusiones_con_su_auditoria(
    entorno, base
):
    _, cliente, _ = entorno
    _conciliacion_con_exclusion(base, cliente)
    # Una Orden ficticia: la guarda del reinicio compara las Ordenes
    # existentes con las revisadas, y con ninguna no se puede comparar.
    _orden(cliente)
    exclusiones = _sql(base, SQL_EXCLUSIONES)
    auditoria = _sql(base, SQL_AUDITORIA)
    lineas = _sql(base, SQL_LINEAS_EXCLUIDAS)
    assert len(exclusiones) == 1
    assert len(auditoria) >= 3  # alta, motivo inicial y su cambio
    assert lineas == [(exclusiones[0][0], "SRV-REINICIO")]
    _como_supabase(base)

    avisos = _correr(base, _reinicio(base))
    assert any("REINICIO APLICADO" in a for a in avisos), avisos

    # Ninguna exclusion sobrevive sin su auditoria, y no se fabrica auditoria.
    assert _sql(base, SQL_EXCLUSIONES) == []
    assert _sql(base, SQL_AUDITORIA) == []
    assert _sql(
        base, "select count(*) from rma.conciliacion_inventario"
    ) == [(0,)]
    assert _sql(base, "select count(*) from rma.orden") == [(0,)]
    # El respaldo las guarda juntas.
    assert _sql(
        base, "select count(*) from rma_respaldo_reinicio.inventario_exclusion"
    ) == [(1,)]
    # La fila del cerrojo es maestra: sigue ahi y la proxima conciliacion
    # puede tomarla.
    assert _sql(
        base, "select count(*) from rma.conciliacion_inventario_cerrojo"
    ) == [(1,)]
    assert _sql(
        base, "select count(*) from rma.verificar_integridad()"
    ) == [(0,)]

    avisos = _correr(base, _script("02_restaurar.sql"))
    assert any("Restaurado" in a for a in avisos), avisos
    assert _sql(base, SQL_EXCLUSIONES) == exclusiones
    assert _sql(base, SQL_AUDITORIA) == auditoria
    assert _sql(base, SQL_LINEAS_EXCLUIDAS) == lineas
    assert _sql(base, "select count(*) from rma.orden") == [(1,)]
    assert _sql(
        base, "select count(*) from rma.verificar_integridad()"
    ) == [(0,)]
    assert _sql(
        base, "select bool_and(concilia) from rma.v_conciliacion_inventario"
    ) == [(True,)]
    # Restauradas, siguen protegidas: no se borran.
    with pytest.raises(psycopg.Error):
        _ejecutar(base, "delete from rma.inventario_exclusion")


def _limpieza(base: str) -> list[str]:
    return _correr(
        base,
        _script(
            "06_limpiar_e2e.sql",
            **{
                "v_modo constant text := 'ensayo';": (
                    "v_modo constant text := 'aplicar';"
                )
            },
        ),
    )


def test_la_limpieza_del_e2e_borra_las_exclusiones_nuevas_con_su_auditoria(
    entorno, base
):
    _, cliente, _ = entorno
    _exclusion(cliente, "SRV-PREVIO", "Servicio previo al E2E")
    exclusiones = _sql(base, SQL_EXCLUSIONES)
    auditoria = _sql(base, SQL_AUDITORIA)
    _como_supabase(base)
    _correr(base, _script("05_linea_base_e2e.sql"))

    # Lo que haria un E2E: una exclusion nueva, auditada.
    _exclusion(cliente, "SRV-E2E", "Servicio ficticio del E2E")
    assert len(_sql(base, SQL_EXCLUSIONES)) == 2

    _limpieza(base)
    assert _sql(base, SQL_EXCLUSIONES) == exclusiones
    assert _sql(base, SQL_AUDITORIA) == auditoria


def test_la_limpieza_no_borra_nada_si_cambio_una_exclusion_previa(
    entorno, base
):
    """Como con cualquier fila operativa previa: la limpieza selectiva no
    la puede devolver a su estado, asi que aborta sin borrar."""
    _, cliente, _ = entorno
    previa = _exclusion(cliente, "SRV-PREVIO", "Servicio previo al E2E")
    _como_supabase(base)
    _correr(base, _script("05_linea_base_e2e.sql"))
    _ok(
        cliente.put(
            f"/api/inventory/exclusions/{previa['id']}",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "motivo": "Servicio previo al E2E",
                "activo": False,
            },
        )
    )
    exclusiones = _sql(base, SQL_EXCLUSIONES)
    auditoria = _sql(base, SQL_AUDITORIA)
    with pytest.raises(psycopg.Error, match="inventario_exclusion"):
        _limpieza(base)
    assert _sql(base, SQL_EXCLUSIONES) == exclusiones
    assert _sql(base, SQL_AUDITORIA) == auditoria
