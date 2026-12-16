# ruff: noqa: E501  (SQL)
"""REQ015 y REQ007.3 (DEC-AJ-93 y 94) sobre PostgreSQL.

Migracion ``20261216000100_req015_garantia_orden.sql``:

* aditiva: sobre una base con Ordenes anteriores, todas quedan
  POR_DETALLE, sin garantia de Orden, con sus trabajos y documentos
  intactos; los check-in anteriores quedan con ``resultado`` nulo;
* repetirla no cambia nada (idempotente) y no toca permisos;
* integridad: modelo inmutable, POR_DETALLE sin campos de Orden, 0..730,
  resultado coherente con ``realizado`` y ajustes inalterables;
* el backend anterior (sin las columnas nuevas) sigue insertando Ordenes y
  check-in: los valores por omision son los del modelo anterior.

Y su uso con el backend nuevo: ida y vuelta de la garantia de la Orden, sus
ajustes y el resultado del check-in; copia sincronizada en los trabajos;
GARANTIA_AJUSTAR configurable para Administracion (sin migracion).
"""

import os
from urllib.parse import urlsplit

import pytest

pytest.importorskip("psycopg_pool")

import psycopg  # noqa: E402

from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_configuracion_postgres as config  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.base_local import (  # noqa: E402
    VARIABLE,
    archivos_sql,
    borrar_base,
    crear_base,
    url_admin_local,
)
from tests.postgres.test_ordenes_postgres import _ejecutar, _sql  # noqa: E402

pytestmark = pytest.mark.postgres

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api
admin = config.admin

MIGRACION = "20261216000100_req015_garantia_orden.sql"
MOTIVO = "Acuerdo comercial con el cliente."


# --- La migracion sobre datos anteriores -------------------------------------


def _admin() -> str:
    url = os.environ.get(VARIABLE)
    if not url:
        pytest.skip(f"{VARIABLE} no esta definida: sin PostgreSQL local.")
    return url_admin_local(url)


def _migracion() -> str:
    archivo = next(a for a in archivos_sql() if a.name == MIGRACION)
    return archivo.read_text(encoding="utf-8")


@pytest.fixture
def anterior():
    """Una base con todo lo anterior a REQ015 (migraciones y semillas)."""
    admin = _admin()
    url = crear_base(
        admin,
        [
            a
            for a in archivos_sql()
            if not ("migrations" in a.parts and a.name >= MIGRACION)
        ],
    )
    with psycopg.connect(url, autocommit=True) as conexion:
        yield conexion
    borrar_base(admin, urlsplit(url).path.lstrip("/"))


def _una(conexion, consulta, parametros=None):
    with conexion.cursor() as cursor:
        cursor.execute(consulta, parametros or None)
        return cursor.fetchall()


def test_la_migracion_es_aditiva_e_idempotente(anterior):
    antes_orden = _una(
        anterior,
        "select count(*), md5(coalesce(string_agg(t::text, '' order by id), '')) from rma.orden t",
    )
    antes_detalle = _una(
        anterior,
        "select md5(coalesce(string_agg(t::text, '' order by id), '')) from rma.detalle t",
    )
    antes_documentos = _una(
        anterior,
        "select md5(coalesce(string_agg(t::text, '' order by id), '')) from rma.documento_emitido t",
    )
    antes_permisos = _una(
        anterior,
        "select md5(coalesce(string_agg(t::text, '' order by t::text), '')) from rma.permiso t",
    )
    antes_checkin = _una(anterior, "select count(*) from rma.checkin")

    _ejecutar_en(anterior, _migracion())
    _ejecutar_en(anterior, _migracion())  # idempotente

    # Las Ordenes anteriores: POR_DETALLE, sin garantia de Orden.
    assert _una(
        anterior,
        """
        select count(*) from rma.orden
         where modelo_garantia <> 'POR_DETALLE'
            or garantia_dias is not null or garantia_dias_ok is not null
            or garantia_dias_no_ok is not null
            or garantia_dias_sugeridos is not null
            or garantia_vence_referencia is not null
        """,
    ) == [(0,)]
    assert _una(
        anterior, "select count(*) from rma.orden"
    )[0][0] == antes_orden[0][0]
    # Trabajos, documentos y permisos intactos.
    assert _una(
        anterior,
        "select md5(coalesce(string_agg(t::text, '' order by id), '')) from rma.detalle t",
    ) == antes_detalle
    assert _una(
        anterior,
        "select md5(coalesce(string_agg(t::text, '' order by id), '')) from rma.documento_emitido t",
    ) == antes_documentos
    assert _una(
        anterior,
        "select md5(coalesce(string_agg(t::text, '' order by t::text), '')) from rma.permiso t",
    ) == antes_permisos
    # Check-in anteriores: resultado nulo, conservan su significado.
    assert _una(
        anterior, "select count(*) from rma.checkin where resultado is not null"
    ) == [(0,)]
    assert _una(anterior, "select count(*) from rma.checkin") == antes_checkin
    # Los parametros, una sola vez.
    assert _una(
        anterior,
        """
        select clave, valor from rma.parametro
         where clave like 'GARANTIA_CHECKIN_%' order by clave
        """,
    ) == [
        ("GARANTIA_CHECKIN_NO_OK_DIAS", "30"),
        ("GARANTIA_CHECKIN_OK_DIAS", "90"),
    ]
    # Columnas nuevas nulas (o con el valor del modelo anterior).
    columnas = dict(
        _una(
            anterior,
            """
            select column_name, is_nullable from information_schema.columns
             where table_schema = 'rma' and table_name = 'orden'
               and column_name like 'garantia%'
            """,
        )
    )
    assert set(columnas.values()) == {"YES"}


def test_la_migracion_no_pisa_un_parametro_ya_configurado(anterior):
    _ejecutar_en(
        anterior,
        "insert into rma.parametro (clave, valor) values ('GARANTIA_CHECKIN_OK_DIAS', '120')",
    )
    _ejecutar_en(anterior, _migracion())
    assert _una(
        anterior,
        "select valor from rma.parametro where clave = 'GARANTIA_CHECKIN_OK_DIAS'",
    ) == [("120",)]


def _ejecutar_en(conexion, sql_texto):
    with conexion.cursor() as cursor:
        cursor.execute(sql_texto)


# --- Integridad --------------------------------------------------------------


def _crear(cliente, **extra) -> dict:
    return f.ok(
        cliente.post(
            "/api/orders",
            json={
                "usuario_id": f.RECEPCION,
                "cliente": {"nombre_apellido": "Ana", "telefono": "341-1"},
                "equipo": {
                    "marca": "Apple",
                    "modelo": "iPhone 14",
                    "falla_reportada": "No enciende.",
                },
                "recepcion": {"estado_fisico": "Sin golpes."},
                **extra,
            },
        )
    )


def test_integridad_de_la_garantia_de_la_orden(api, base):
    _, cliente = api
    codigo = _crear(cliente)["id"]
    # POR_DETALLE no admite campos de Orden (la restriccion existe).
    assert _sql(
        base,
        """
        select count(*) from pg_constraint
         where conname = 'orden_garantia_por_detalle_check'
        """,
    ) == [(1,)]
    # El modelo no cambia.
    with pytest.raises(psycopg.errors.RestrictViolation):
        _ejecutar(
            base,
            "update rma.orden set modelo_garantia = 'POR_DETALLE' where codigo = %s",
            (codigo,),
        )
    # POR_ORDEN siempre con los plazos de OK y NO OK.
    with pytest.raises(psycopg.errors.CheckViolation):
        _ejecutar(
            base,
            "update rma.orden set garantia_dias_ok = null where codigo = %s",
            (codigo,),
        )
    with pytest.raises(psycopg.errors.CheckViolation):
        _ejecutar(
            base,
            "update rma.orden set garantia_dias_no_ok = null where codigo = %s",
            (codigo,),
        )
    # 0..730.
    with pytest.raises(psycopg.errors.CheckViolation):
        _ejecutar(
            base,
            "update rma.orden set garantia_dias = 731 where codigo = %s",
            (codigo,),
        )
    # Resultado coherente con realizado.
    with pytest.raises(psycopg.errors.CheckViolation):
        _ejecutar(
            base,
            """
            insert into rma.checkin (orden_id, realizado, resultado, usuario_id, posicion)
            select o.id, true, 'FALLA', u.id, 99
              from rma.orden o, rma.usuario u where o.codigo = %s limit 1
            """,
            (codigo,),
        )


def test_ida_y_vuelta_de_la_garantia_y_sus_ajustes(api, base):
    _, cliente = api
    orden = _crear(cliente)
    codigo = orden["id"]
    assert orden["modelo_garantia"] == "POR_ORDEN"
    assert orden["garantia"]["pendiente"] is True
    f.agregar(cliente, codigo, f.BATERIA)

    orden = f.ok(
        cliente.post(
            f"/api/orders/{codigo}/checkin",
            json={"usuario_id": f.RECEPCION, "resultado": "FALLA"},
        )
    )
    assert orden["garantia"]["dias"] == 30
    orden = f.ok(
        cliente.post(
            f"/api/orders/{codigo}/warranty",
            json={"usuario_id": f.RECEPCION, "dias": 200, "motivo": MOTIVO},
        )
    )
    assert orden["garantia"]["dias"] == 200

    releida = f.ok(cliente.get(f"/api/orders/{codigo}"))
    assert releida["garantia"] == orden["garantia"]
    assert releida["recepcion"]["registros_checkin"][0]["resultado"] == "FALLA"
    assert {d["garantia_dias"] for d in releida["reparaciones_detail"]} == {200}
    assert _sql(
        base,
        """
        select o.modelo_garantia, o.garantia_dias_ok, o.garantia_dias_no_ok,
               o.garantia_dias_sugeridos, o.garantia_dias
          from rma.orden o where o.codigo = %s
        """,
        (codigo,),
    ) == [("POR_ORDEN", 90, 30, 30, 200)]
    assert _sql(
        base,
        """
        select a.dias_anteriores, a.dias_nuevos, a.motivo, a.posicion
          from rma.ajuste_garantia_orden a join rma.orden o on o.id = a.orden_id
         where o.codigo = %s
        """,
        (codigo,),
    ) == [(30, 200, MOTIVO, 1)]
    # Copia sincronizada en el trabajo. Con el ajuste, los dos plazos y el
    # sugerido son los dias ajustados: un backend anterior recalcula 200.
    assert _sql(
        base,
        """
        select d.garantia_dias, d.garantia_dias_sugerida,
               d.garantia_con_checkin, d.garantia_sin_checkin
          from rma.detalle d join rma.orden o on o.id = d.orden_id
         where o.codigo = %s
        """,
        (codigo,),
    ) == [(200, 200, 200, 200)]
    # Los ajustes no se modifican ni se borran.
    with pytest.raises(psycopg.errors.RestrictViolation):
        _ejecutar(base, "update rma.ajuste_garantia_orden set dias_nuevos = 1")
    with pytest.raises(psycopg.errors.RestrictViolation):
        _ejecutar(base, "delete from rma.ajuste_garantia_orden")
    assert _sql(
        base,
        """
        select c.resultado, c.realizado from rma.checkin c
          join rma.orden o on o.id = c.orden_id where o.codigo = %s
        """,
        (codigo,),
    ) == [("FALLA", False)]


def test_el_backend_anterior_sigue_escribiendo(api, base):
    """Vuelta atras: un INSERT sin las columnas nuevas (como el backend
    anterior) crea una Orden POR_DETALLE y un check-in sin resultado."""
    _, cliente = api
    codigo = _crear(cliente)["id"]
    _ejecutar(
        base,
        """
        insert into rma.checkin (orden_id, realizado, usuario_id, posicion)
        select o.id, true, u.id, 1 from rma.orden o, rma.usuario u
         where o.codigo = %s limit 1
        """,
        (codigo,),
    )
    assert _sql(
        base,
        """
        select c.resultado from rma.checkin c join rma.orden o on o.id = c.orden_id
         where o.codigo = %s
        """,
        (codigo,),
    ) == [(None,)]
    columnas = _sql(
        base,
        """
        select column_default from information_schema.columns
         where table_schema = 'rma' and table_name = 'orden'
           and column_name = 'modelo_garantia'
        """,
    )
    assert "POR_DETALLE" in columnas[0][0]


def test_garantia_ajustar_configurable_para_administracion(admin, base):
    """D-G7: la migracion no da GARANTIA_AJUSTAR a Administracion; se
    configura desde Permisos (ensayo local, con la autorizacion del PO) y
    el backend lo respeta desde el pedido siguiente."""
    codigo = _crear(admin)["id"]
    assert _sql(
        base, "select count(*) from rma.permiso where codigo = 'GARANTIA_AJUSTAR'"
    ) == [(0,)]
    cuerpo = {"usuario_id": f.ADMINISTRADOR, "dias": 60, "motivo": MOTIVO}
    respuesta = admin.post(f"/api/orders/{codigo}/warranty", json=cuerpo)
    assert respuesta.status_code == 403, respuesta.text
    assert respuesta.json()["error"]["codigo"] == "PERMISO_INSUFICIENTE"

    vista = f.ok(
        admin.put(
            "/api/admin/permissions/GARANTIA_AJUSTAR",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "roles": ["RECEPCION", "COORDINADOR_RMA", "ADMINISTRADOR"],
            },
        )
    )
    assert "ADMINISTRADOR" in vista["vigentes"]

    orden = f.ok(admin.post(f"/api/orders/{codigo}/warranty", json=cuerpo))
    assert orden["garantia"]["dias"] == 60
    assert orden["garantia"]["ajustes"][0]["usuario_id"] == f.ADMINISTRADOR


# --- Ordenes anteriores (POR_DETALLE) con el backend nuevo -------------------


def _huellas(base) -> list:
    return [
        _sql(
            base,
            f"select md5(coalesce(string_agg(t::text, '' order by t::text), '')) from rma.{tabla} t",
        )
        for tabla in ("orden", "detalle", "documento_emitido", "checkin")
    ]


def _huellas_de(base, codigo) -> list:
    """Las huellas de las filas de UNA Orden: ella, sus trabajos, sus
    documentos, sus check-in y sus ajustes por trabajo."""
    por_orden = "join rma.orden o on o.id = t.orden_id where o.codigo = %s"
    consultas = [
        "select md5(coalesce(string_agg(t::text, '' order by t::text), '')) from rma.orden t where t.codigo = %s",
        f"select md5(coalesce(string_agg(t::text, '' order by t::text), '')) from rma.detalle t {por_orden}",
        f"select md5(coalesce(string_agg(t::text, '' order by t::text), '')) from rma.documento_emitido t {por_orden}",
        f"select md5(coalesce(string_agg(t::text, '' order by t::text), '')) from rma.checkin t {por_orden}",
        """
        select md5(coalesce(string_agg(t::text, '' order by t::text), ''))
          from rma.ajuste_garantia t join rma.detalle d on d.id = t.detalle_id
          join rma.orden o on o.id = d.orden_id where o.codigo = %s
        """,
    ]
    return [_sql(base, consulta, (codigo,)) for consulta in consultas]


def test_una_orden_anterior_conserva_su_modelo_y_sus_documentos(
    api, base, monkeypatch
):
    """D-G15: una Orden anterior (POR_DETALLE, como la dejo el backend
    previo) sigue con la garantia por trabajo; repetir la migracion no
    cambia sus datos ni sus documentos emitidos."""
    from app.application import ingreso

    _, cliente = api
    monkeypatch.setattr(ingreso, "parametros_garantia", lambda contexto: None)
    orden = _crear(cliente)
    codigo = orden["id"]
    f.agregar(cliente, codigo, f.BATERIA)
    f.generar_ingreso(cliente, codigo)
    monkeypatch.undo()
    orden = f.ok(
        cliente.post(
            f"/api/orders/{codigo}/checkin",
            json={"usuario_id": f.RECEPCION, "realizado": False},
        )
    )
    assert orden["modelo_garantia"] == "POR_DETALLE"
    assert orden["garantia"] is None
    assert orden["reparaciones_detail"][0]["garantia_dias"] == 30
    assert _sql(
        base,
        "select count(*) from rma.documento_emitido d join rma.orden o on o.id = d.orden_id where o.codigo = %s",
        (codigo,),
    ) != [(0,)]
    antes = _huellas(base)
    huellas_orden = _huellas_de(base, codigo)

    with psycopg.connect(base, autocommit=True) as conexion:
        conexion.execute(_migracion())

    assert _huellas(base) == antes
    # Leerla y operar sobre otra Orden con el backend nuevo tampoco la toca.
    leida = f.ok(cliente.get(f"/api/orders/{codigo}"))
    assert leida["reparaciones_detail"][0]["garantia_dias"] == 30
    nueva = _crear(cliente)["id"]
    f.agregar(cliente, nueva, f.BATERIA)
    assert _huellas_de(base, codigo) == huellas_orden
    # El ajuste por trabajo de siempre sigue disponible para ella.
    orden = f.ok(
        cliente.post(
            f"/api/orders/{codigo}/details/DET-001/warranty",
            json={"usuario_id": f.RECEPCION, "dias": 45, "motivo": MOTIVO},
        )
    )
    assert orden["reparaciones_detail"][0]["garantia_dias"] == 45
    assert orden["modelo_garantia"] == "POR_DETALLE"
    f.conflicto(
        cliente.post(
            f"/api/orders/{codigo}/warranty",
            json={"usuario_id": f.RECEPCION, "dias": 45, "motivo": MOTIVO},
        )
    )


# --- Vuelta atras al backend anterior y nuevo despliegue --------------------
#
# Con la migracion aplicada, el backend anterior escribe en una Orden
# POR_ORDEN con su propio SQL: no conoce las columnas nuevas de rma.orden
# (su UPDATE no las nombra), agrega check-in sin ``resultado``, ajusta por
# trabajo (rma.ajuste_garantia) y recalcula la copia de cada trabajo. Al
# volver a desplegar el backend nuevo, la Orden se reconcilia al leerla y
# queda guardada en el proximo cambio.

MOTIVO_ANTERIOR = "Ajuste cargado con el backend anterior."


def _checkin_del_backend_anterior(base, codigo, realizado: bool) -> None:
    """El INSERT de rma.checkin del backend anterior (sin ``resultado``) y
    su recalculo de la garantia sugerida de cada trabajo."""
    _ejecutar(
        base,
        """
        insert into rma.checkin
            (orden_id, realizado, usuario_id, registrado_en, posicion, motivo,
             observaciones)
        select o.id, %s, u.id, now(),
               (select count(*) + 1 from rma.checkin c where c.orden_id = o.id),
               null, null
          from rma.orden o, rma.usuario u
         where o.codigo = %s
         limit 1
        """,
        (realizado, codigo),
    )
    columna = "garantia_con_checkin" if realizado else "garantia_sin_checkin"
    _ejecutar(
        base,
        f"""
        update rma.detalle d
           set garantia_dias = d.{columna}, garantia_dias_sugerida = d.{columna}
          from rma.orden o
         where o.id = d.orden_id and o.codigo = %s
           and not exists (select 1 from rma.ajuste_garantia a where a.detalle_id = d.id)
        """,
        (codigo,),
    )
    _ejecutar(
        base,
        "update rma.orden set version = version + 1, actualizado_en = now() where codigo = %s",
        (codigo,),
    )


def _ajuste_del_backend_anterior(base, codigo, dias: int) -> None:
    """El ajuste por trabajo del backend anterior (DET-001)."""
    _ejecutar(
        base,
        """
        insert into rma.ajuste_garantia
            (detalle_id, dias_anteriores, dias_nuevos, motivo, usuario_id,
             registrado_en)
        select d.id, d.garantia_dias, %s, %s, u.id, now() + interval '1 minute'
          from rma.detalle d join rma.orden o on o.id = d.orden_id,
               rma.usuario u
         where o.codigo = %s and d.codigo = 'DET-001'
         limit 1
        """,
        (dias, MOTIVO_ANTERIOR, codigo),
    )
    _ejecutar(
        base,
        """
        update rma.detalle d set garantia_dias = %s
          from rma.orden o
         where o.id = d.orden_id and o.codigo = %s and d.codigo = 'DET-001'
        """,
        (dias, codigo),
    )
    # Un trabajo con la copia que dejo el backend anterior (plazos del Tipo).
    _ejecutar(
        base,
        """
        update rma.detalle d set garantia_con_checkin = 120, garantia_sin_checkin = 45
          from rma.orden o
         where o.id = d.orden_id and o.codigo = %s and d.codigo = 'DET-002'
        """,
        (codigo,),
    )
    _ejecutar(
        base,
        "update rma.orden set version = version + 1, actualizado_en = now() where codigo = %s",
        (codigo,),
    )


def _garantia_guardada(base, codigo):
    return _sql(
        base,
        """
        select o.garantia_dias_sugeridos, o.garantia_dias
          from rma.orden o where o.codigo = %s
        """,
        (codigo,),
    )


def test_vuelta_atras_y_nuevo_despliegue(api, base):
    _, cliente = api
    orden = _crear(cliente)
    codigo = orden["id"]
    f.agregar(cliente, codigo, f.BATERIA)
    f.agregar(cliente, codigo, f.BATERIA)

    # 1. Vuelta atras: el backend anterior registra el check-in (NO OK).
    _checkin_del_backend_anterior(base, codigo, realizado=False)
    assert _garantia_guardada(base, codigo) == [(None, None)]

    # 2. Nuevo despliegue: el check-in sin resultado no define la garantia
    #    (DEC-AJ-94, punto 5): sigue a definir y no se reescribe nada.
    leida = f.ok(cliente.get(f"/api/orders/{codigo}"))
    assert leida["garantia"]["dias"] is None
    assert leida["garantia"]["dias_sugeridos"] is None
    assert leida["garantia"]["pendiente"] is True
    assert _garantia_guardada(base, codigo) == [(None, None)]

    # 3. Otra vuelta atras: ajuste por trabajo y la copia de otro trabajo.
    _ajuste_del_backend_anterior(base, codigo, 200)
    for _ in range(2):  # leerla dos veces no duplica el ajuste
        leida = f.ok(cliente.get(f"/api/orders/{codigo}"))
        assert leida["garantia"]["dias"] == 200
        (ajuste,) = leida["garantia"]["ajustes"]
        assert (ajuste["dias_anteriores"], ajuste["dias_nuevos"]) == (None, 200)
        assert ajuste["motivo"] == MOTIVO_ANTERIOR
        assert {d["garantia_dias"] for d in leida["reparaciones_detail"]} == {200}

    # 4. Un cambio con el backend nuevo (el resultado explicito, que no
    #    contradice el «no realizado» anterior): se guarda todo reconciliado
    #    y el ajuste manual no se pisa.
    orden = f.ok(
        cliente.post(
            f"/api/orders/{codigo}/checkin",
            json={
                "usuario_id": f.RECEPCION,
                "resultado": "NO_COMPROBABLE",
                "motivo": MOTIVO,
            },
        )
    )
    assert orden["garantia"]["dias"] == 200
    assert _garantia_guardada(base, codigo) == [(30, 200)]
    assert _sql(
        base,
        """
        select a.dias_anteriores, a.dias_nuevos, a.motivo
          from rma.ajuste_garantia_orden a join rma.orden o on o.id = a.orden_id
         where o.codigo = %s
        """,
        (codigo,),
    ) == [(None, 200, MOTIVO_ANTERIOR)]
    assert _sql(
        base,
        """
        select d.codigo, d.garantia_dias, d.garantia_dias_sugerida,
               d.garantia_con_checkin, d.garantia_sin_checkin
          from rma.detalle d join rma.orden o on o.id = d.orden_id
         where o.codigo = %s order by d.codigo
        """,
        (codigo,),
    ) == [("DET-001", 200, 200, 200, 200), ("DET-002", 200, 200, 200, 200)]
    assert _sql(
        base,
        """
        select c.resultado, c.realizado from rma.checkin c
          join rma.orden o on o.id = c.orden_id
         where o.codigo = %s order by c.posicion
        """,
        (codigo,),
    ) == [(None, False), ("NO_COMPROBABLE", False)]
    # Un trabajo agregado ahora hereda la garantia de la Orden (D-G10).
    orden = f.agregar(cliente, codigo, f.BATERIA)
    assert {d["garantia_dias"] for d in orden["reparaciones_detail"]} == {200}
    assert len(f.ok(cliente.get(f"/api/orders/{codigo}"))["garantia"]["ajustes"]) == 1


def test_payloads_del_frontend_anterior(api, base):
    """Frontend anterior en cache: alta y check-in sin ``resultado``. En una
    Orden con garantia unica «realizado» solo no se interpreta (DEC-AJ-94,
    punto 4): 422 sin escribir, salvo el reintento de un resultado
    explicito vigente."""
    from tests.test_uat_entrega2_alta import _cuerpo

    _, cliente = api
    antes = _sql(base, "select count(*) from rma.orden")
    f.invalido(
        cliente.post(
            "/api/orders",
            json=_cuerpo(
                trabajos=[{"tipo_reparacion_id": f.BATERIA}],
                checkin={"realizado": True},
            ),
        )
    )
    assert _sql(base, "select count(*) from rma.orden") == antes
    alta = f.ok(
        cliente.post(
            "/api/orders",
            json=_cuerpo(
                trabajos=[{"tipo_reparacion_id": f.BATERIA}],
                checkin={"resultado": "OK"},
            ),
        )
    )
    codigo = alta["id"]
    assert alta["modelo_garantia"] == "POR_ORDEN"
    assert alta["garantia"]["dias"] == 90
    assert _sql(
        base,
        """
        select c.resultado, c.realizado from rma.checkin c
          join rma.orden o on o.id = c.orden_id where o.codigo = %s
        """,
        (codigo,),
    ) == [("OK", True)]

    # NO OK con causa desde el frontend nuevo; el anterior repite «no».
    f.ok(
        cliente.post(
            f"/api/orders/{codigo}/checkin",
            json={"usuario_id": f.RECEPCION, "resultado": "FALLA", "motivo": MOTIVO},
        )
    )
    repetido = f.ok(
        cliente.post(
            f"/api/orders/{codigo}/checkin",
            json={"usuario_id": f.RECEPCION, "realizado": False},
        )
    )
    assert repetido["garantia"]["dias"] == 30
    assert _sql(
        base,
        """
        select c.resultado from rma.checkin c
          join rma.orden o on o.id = c.orden_id
         where o.codigo = %s order by c.posicion
        """,
        (codigo,),
    ) == [("OK",), ("FALLA",)]

    # NO OK sin causa en el alta: no queda nada.
    antes = _sql(base, "select count(*) from rma.orden")
    f.invalido(
        cliente.post(
            "/api/orders",
            json=_cuerpo(
                trabajos=[{"tipo_reparacion_id": f.BATERIA}],
                checkin={"realizado": False},
            ),
        )
    )
    assert _sql(base, "select count(*) from rma.orden") == antes
