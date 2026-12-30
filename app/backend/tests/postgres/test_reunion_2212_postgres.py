"""Reunion del 22/12/2026 sobre PostgreSQL (migraciones 20261228000100 y
20261228000200).

- REQ024 (DEC-AJ-100): ``rma.orden.es_garantia`` se guarda y se relee; el
  filtro de reportes deriva el indicador de las Garantias RMA sin
  completar la columna.
- REQ025 (DEC-AJ-101): la reclasificacion cambia el origen en la MISMA fila,
  conserva ``orden_origen_id`` y sus Detalles de origen, y deja la fila
  inmutable de ``rma.reclasificacion_orden``. Sin esa fila en la misma
  transaccion, la base rechaza cualquier cambio de origen; y una
  reclasificacion sin el cambio de origen se rechaza al confirmar (sin
  huerfanas).
- C-02: el parametro de 180 dias rige para las Ordenes nuevas y la
  regularizacion lo copia a las abiertas (ACC-REP-090, EV-REP-055).
- Los scripts de reinicio, restauracion y limpieza del UAT llevan la
  reclasificacion junto con su Orden (operativa).
"""

from dataclasses import replace

import psycopg
import pytest

pytest.importorskip("psycopg_pool")

from app.application.regularizacion_garantias import (  # noqa: E402
    regularizar_plazos_de_garantia,
)
from app.storage.postgres.catalogos import (  # noqa: E402
    PostgresCatalogosRepository,
)
from app.storage.postgres.operativa import (  # noqa: E402
    PostgresConfiguracionOperativa,
)
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402
from tests.postgres.test_reinicio_exclusiones_postgres import (  # noqa: E402
    SCRIPTS,
    _como_supabase,
    _correr,
    _reinicio,
    _script,
)
from tests.test_reunion_2212 import _rma_en_revision  # noqa: E402

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api


def _crear(cliente, es_garantia):
    return f.ok(
        cliente.post(
            "/api/orders",
            json={
                "usuario_id": f.RECEPCION,
                "cliente": {"nombre_apellido": "Cliente", "telefono": "341-1"},
                "equipo": {
                    "marca": "Apple",
                    "modelo": "iPhone 14",
                    "falla_reportada": "No carga.",
                },
                "es_garantia": es_garantia,
            },
        )
    )["id"]


def _fila(url, codigo):
    ((origen, orden_origen, es_garantia),) = _sql(
        url,
        "select o.origen, oo.codigo, o.es_garantia from rma.orden o "
        "left join rma.orden oo on oo.id = o.orden_origen_id "
        "where o.codigo = %s",
        (codigo,),
    )
    return origen, orden_origen, es_garantia


def test_req024_se_guarda_se_relee_y_filtra(api, base):
    _, cliente = api
    marcada = _crear(cliente, True)
    comun = _crear(cliente, False)
    assert _fila(base, marcada)[2] is True
    assert _fila(base, comun)[2] is False

    orden = f.ok(
        cliente.put(
            f"/api/orders/{comun}/warranty-indicator",
            json={"usuario_id": f.RECEPCION, "es_garantia": True},
        )
    )
    assert orden["es_garantia"] is True
    assert _fila(base, comun)[2] is True
    assert f.ok(cliente.get(f"/api/orders/{comun}"))["es_garantia"] is True

    f.ok(
        cliente.put(
            f"/api/orders/{comun}/warranty-indicator",
            json={"usuario_id": f.RECEPCION, "es_garantia": False},
        )
    )
    filas = f.ok(
        cliente.get(
            "/api/reports/dashboard/orders", params={"garantia": "true"}
        )
    )["filas"]
    assert {r["codigo"] for r in filas} == {marcada}
    assert all(r["indicador_garantia"] for r in filas)


def test_req025_reclasifica_en_la_misma_fila(api, base):
    _, cliente = api
    origen, rma = _rma_en_revision(cliente)
    ((orden_uuid,),) = _sql(
        base, "select id from rma.orden where codigo = %s", (rma,)
    )
    origenes_antes = _sql(
        base,
        "select detalle_id from rma.orden_detalle_origen where orden_id = %s",
        (orden_uuid,),
    )
    # Garantia RMA historica: el indicador sale del origen, sin la columna.
    assert _fila(base, rma) == ("RMA_GARANTIA_REPARACION", origen, False)

    orden = f.ok(
        cliente.post(
            f"/api/orders/{rma}/reclassification",
            json={"usuario_id": f.COORDINADOR, "motivo": "No cubierto."},
        )
    )

    assert orden["origen"] == "CLIENTE_EXTERNO"
    assert _fila(base, rma) == ("CLIENTE_EXTERNO", origen, False)
    assert (
        _sql(
            base,
            "select detalle_id from rma.orden_detalle_origen "
            "where orden_id = %s",
            (orden_uuid,),
        )
        == origenes_antes
    )
    ((anterior, nuevo, motivo, cancelados),) = _sql(
        base,
        "select origen_anterior, origen_nuevo, motivo, detalles_cancelados "
        "from rma.reclasificacion_orden where orden_id = %s",
        (orden_uuid,),
    )
    assert (anterior, nuevo, motivo) == (
        "RMA_GARANTIA_REPARACION",
        "CLIENTE_EXTERNO",
        "No cubierto.",
    )
    assert cancelados == ["DET-001"]
    ((eventos,),) = _sql(
        base,
        "select count(*) from rma.evento_negocio ev "
        "join rma.tipo_evento t on t.id = ev.tipo_evento_id "
        "where ev.orden_id = %s and t.codigo = 'EV-REP-054'",
        (orden_uuid,),
    )
    assert eventos == 1
    # Se relee igual.
    releida = f.ok(cliente.get(f"/api/orders/{rma}"))
    assert releida["reclasificaciones"] == orden["reclasificaciones"]
    assert releida["orden_origen_id"] == origen
    # Una segunda vez no.
    f.conflicto(
        cliente.post(
            f"/api/orders/{rma}/reclassification",
            json={"usuario_id": f.COORDINADOR},
        )
    )


def _rechaza(url, texto, parametros=(), mensaje=None):
    """Rechazada por la base; con ``mensaje``, por ESE motivo."""
    with pytest.raises(psycopg.errors.DatabaseError) as error:
        with psycopg.connect(url, autocommit=True) as conexion:
            conexion.execute(texto, parametros)
    if mensaje is not None:
        assert mensaje in str(error.value), str(error.value)


def test_req025_la_base_protege_el_origen(api, base):
    _, cliente = api
    origen, rma = _rma_en_revision(cliente)

    # Sin reclasificacion en la misma transaccion, el origen no cambia.
    _rechaza(
        base,
        "update rma.orden set origen = 'CLIENTE_EXTERNO' where codigo = %s",
        (rma,),
        mensaje="solo cambia al reclasificar",
    )
    # La Orden de origen nunca cambia.
    _rechaza(
        base,
        "update rma.orden set orden_origen_id = null where codigo = %s",
        (rma,),
        mensaje="no cambia",
    )
    # Ninguna Orden de Cliente Externo cambia a otro origen.
    _rechaza(
        base,
        "update rma.orden set origen = 'RMA_GARANTIA_REPARACION' "
        "where codigo = %s",
        (origen,),
    )
    # Sin huerfanas: una reclasificacion sin el cambio de origen se rechaza
    # al confirmar la transaccion.
    _rechaza(
        base,
        "insert into rma.reclasificacion_orden (codigo, orden_id, "
        "origen_anterior, origen_nuevo, usuario_id) "
        "select 'REC-HUERFANA', o.id, 'RMA_GARANTIA_REPARACION', "
        "'CLIENTE_EXTERNO', (select id from rma.usuario limit 1) "
        "from rma.orden o where o.codigo = %s",
        (rma,),
        mensaje="no cambió el origen de su Orden",
    )
    assert _sql(base, "select count(*) from rma.reclasificacion_orden") == [
        (0,)
    ]
    assert _fila(base, rma)[0] == "RMA_GARANTIA_REPARACION"

    f.ok(
        cliente.post(
            f"/api/orders/{rma}/reclassification",
            json={"usuario_id": f.RECEPCION},
        )
    )
    # La reclasificacion es inmutable.
    _rechaza(base, "delete from rma.reclasificacion_orden")
    _rechaza(base, "update rma.reclasificacion_orden set motivo = 'otro'")
    # Y no se registra otra sobre una Orden que ya no es Garantia RMA.
    _rechaza(
        base,
        "insert into rma.reclasificacion_orden (codigo, orden_id, "
        "origen_anterior, origen_nuevo, usuario_id) "
        "select 'REC-X', o.id, 'RMA_GARANTIA_REPARACION', 'CLIENTE_EXTERNO', "
        "(select id from rma.usuario limit 1) "
        "from rma.orden o where o.codigo = %s",
        (origen,),
    )


CONTROL_VUELTA_ATRAS = (
    SCRIPTS.parents[0] / "validacion_uat" / "control_vuelta_atras_00077.sql"
)


def _control_vuelta_atras(url) -> dict:
    texto = CONTROL_VUELTA_ATRAS.read_text(encoding="utf-8")
    consulta = texto[texto.index("select") : texto.rindex(";\ncommit")]
    with psycopg.connect(url) as conexion:
        cursor = conexion.execute(consulta)
        nombres = [c.name for c in cursor.description]
        return dict(zip(nombres, cursor.fetchone(), strict=True))


def test_req025_control_de_vuelta_atras_a_00077(api, base):
    """37.3: los siete controles (las cuatro consultas de 36.3 y las tres de
    REQ025) dan 0 sin datos nuevos y detectan una reclasificacion."""
    _, cliente = api
    antes = _control_vuelta_atras(base)
    assert len(antes) == 7
    assert set(antes.values()) == {0}, antes

    _reclasificada(cliente)

    despues = _control_vuelta_atras(base)
    assert despues["reclasificaciones"] == 1
    assert despues["ordenes_reclasificadas"] == 1
    assert despues["eventos_de_reclasificacion"] == 1


def test_req025_funciones_trigger_sin_ejecucion_publica(base):
    """Privilegios minimos: como las demas funciones trigger de rma, las
    nuevas no se ejecutan desde PUBLIC ni desde el backend; los triggers
    siguen funcionando (las pruebas de arriba los disparan)."""
    funciones = (
        "reclasificacion_orden_validar",
        "reclasificacion_orden_sin_huerfanas",
        "orden_origen_validar",
    )
    filas = _sql(
        base,
        "select p.proname, p.proacl is not null, "
        "exists (select 1 from aclexplode(p.proacl) a "
        "        where a.grantee = 0 and a.privilege_type = 'EXECUTE'), "
        "has_function_privilege('rma_backend', p.oid, 'EXECUTE') "
        "from pg_proc p join pg_namespace n on n.oid = p.pronamespace "
        "where n.nspname = 'rma' and p.proname = any(%s) order by p.proname",
        (list(funciones),),
    )
    assert sorted(f for f, *_ in filas) == sorted(funciones)
    for nombre, con_acl, publica, backend in filas:
        assert con_acl, nombre
        assert not publica, nombre
        assert not backend, nombre


@pytest.fixture
def cliente_pg(api):
    """Con los parametros sobre PostgreSQL (en el modo JSON son de solo
    lectura)."""
    app, cliente = api
    contexto = app.state.contexto
    unidad = contexto.unidad_de_trabajo
    app.state.contexto = replace(
        contexto,
        catalogos=PostgresCatalogosRepository(unidad),
        operativa=PostgresConfiguracionOperativa(unidad),
    )
    return cliente


def test_c02_ordenes_nuevas_y_regularizacion_de_las_abiertas(
    api, base, cliente_pg
):
    """C-02 (PO, 29/12/2026): pasar el check-in OK a 180 dias con la
    pantalla de parametros de siempre. La Orden nueva copia 180/30; la
    abierta conserva su copia hasta la regularizacion, que le copia los
    plazos vigentes y deja ACC-REP-090 (EV-REP-055) en el historial. Una
    Garantia RMA no cambia. Idempotente."""
    app, _ = api
    cliente = cliente_pg
    abierta = _crear(cliente, False)
    _, rma = _rma_en_revision(cliente)
    rma_antes = f.ok(cliente.get(f"/api/orders/{rma}"))["garantia"]
    f.ok(
        cliente.put(
            "/api/admin/parameters/GARANTIA_CHECKIN_OK_DIAS",
            json={"usuario_id": f.ADMINISTRADOR, "valor": "180"},
        )
    )
    nueva = _crear(cliente, False)
    previa = f.ok(cliente.get(f"/api/orders/{abierta}"))["garantia"]
    posterior = f.ok(cliente.get(f"/api/orders/{nueva}"))["garantia"]
    assert (previa["dias_ok"], previa["dias_no_ok"]) == (90, 30)
    assert (posterior["dias_ok"], posterior["dias_no_ok"]) == (180, 30)
    assert f.ok(cliente.get("/api/orders/warranty-parameters")) == {
        "dias_ok": 180,
        "dias_no_ok": 30,
    }

    contexto = app.state.contexto
    vista = regularizar_plazos_de_garantia(
        contexto, usuario_id=f.ADMINISTRADOR
    )
    assert [o.orden_id for o in vista.ordenes] == [abierta]
    assert f.ok(cliente.get(f"/api/orders/{abierta}"))["garantia"] == previa

    aplicada = regularizar_plazos_de_garantia(
        contexto, usuario_id=f.ADMINISTRADOR, aplicar=True
    )
    assert aplicada.actualizadas == [abierta] and aplicada.errores == {}
    actual = f.ok(cliente.get(f"/api/orders/{abierta}"))["garantia"]
    assert (actual["dias_ok"], actual["dias_no_ok"]) == (180, 30)
    assert f.ok(cliente.get(f"/api/orders/{rma}"))["garantia"] == rma_antes
    ((eventos,),) = _sql(
        base,
        "select count(*) from rma.evento_negocio ev "
        "join rma.tipo_evento t on t.id = ev.tipo_evento_id "
        "join rma.orden o on o.id = ev.orden_id "
        "where o.codigo = %s and t.codigo = 'EV-REP-055'",
        (abierta,),
    )
    assert eventos == 1
    otra = regularizar_plazos_de_garantia(
        contexto, usuario_id=f.ADMINISTRADOR, aplicar=True
    )
    assert otra.ordenes == [] and otra.actualizadas == []


SQL_RECLASIFICADA = (
    "select o.codigo, o.origen, oo.codigo, r.codigo, r.detalles_cancelados "
    "from rma.reclasificacion_orden r join rma.orden o on o.id = r.orden_id "
    "left join rma.orden oo on oo.id = o.orden_origen_id order by r.codigo"
)


def _reclasificada(cliente):
    _, rma = _rma_en_revision(cliente)
    f.ok(
        cliente.post(
            f"/api/orders/{rma}/reclassification",
            json={"usuario_id": f.COORDINADOR},
        )
    )
    return rma


def test_req025_reinicio_y_restauracion_del_uat_con_una_reclasificacion(
    api, base
):
    """La tabla es operativa: el reinicio la vacia con sus Ordenes, el
    respaldo la guarda y la restauracion devuelve la Orden reclasificada
    (Cliente Externo con Orden de origen) y su fila tal como estaban."""
    _, cliente = api
    _reclasificada(cliente)
    antes = _sql(base, SQL_RECLASIFICADA)
    assert len(antes) == 1
    _como_supabase(base)

    avisos = _correr(base, _reinicio(base))
    assert any("REINICIO APLICADO" in a for a in avisos), avisos
    assert _sql(base, "select count(*) from rma.reclasificacion_orden") == [
        (0,)
    ]
    assert _sql(
        base,
        "select count(*) from rma_respaldo_reinicio.reclasificacion_orden",
    ) == [(1,)]
    assert _sql(
        base, "select count(*) from rma.verificar_integridad()"
    ) == [(0,)]

    avisos = _correr(base, _script("02_restaurar.sql"))
    assert any("Restaurado" in a for a in avisos), avisos
    assert _sql(base, SQL_RECLASIFICADA) == antes
    assert _sql(
        base, "select count(*) from rma.verificar_integridad()"
    ) == [(0,)]
    # Restaurada, sigue protegida.
    _rechaza(base, "delete from rma.reclasificacion_orden")


class _ClienteE2E:
    """Como el E2E: las Ordenes nuevas llevan un cliente con la marca que la
    limpieza exige para borrarlas."""

    def __init__(self, cliente):
        self._cliente = cliente

    def post(self, ruta, json=None, **kwargs):
        if ruta == "/api/orders" and json and "cliente" in json:
            json = {
                **json,
                "cliente": {
                    "nombre_apellido": "Cliente Ficticio E2E Reclasificacion",
                    "telefono": "341-9",
                },
            }
        return self._cliente.post(ruta, json=json, **kwargs)

    def __getattr__(self, nombre):
        return getattr(self._cliente, nombre)


def test_req025_la_limpieza_del_e2e_borra_la_reclasificacion_nueva(api, base):
    _, cliente = api
    _reclasificada(cliente)
    previa = _sql(base, SQL_RECLASIFICADA)
    _como_supabase(base)
    _correr(base, _script("05_linea_base_e2e.sql"))

    # Lo que haria un E2E: otra reclasificacion, con el cliente marcado.
    _reclasificada(_ClienteE2E(cliente))
    assert len(_sql(base, SQL_RECLASIFICADA)) == 2

    _correr(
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
    assert _sql(base, SQL_RECLASIFICADA) == previa
    assert _sql(
        base, "select count(*) from rma.verificar_integridad()"
    ) == [(0,)]
