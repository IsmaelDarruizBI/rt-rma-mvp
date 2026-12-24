"""P-50 (REQ007.6) sobre PostgreSQL: el ingreso con el precio pendiente.

El precio indefinido es el de siempre, ``origen_precio = 'PENDIENTE'``
con ``precio = 0`` en ``rma.detalle_version`` (la base ya impide un
pendiente con importe). La migracion ``20261217000100`` solo reemplaza la
vista ``v_orden_saldo`` (un saldo 0 con precios pendientes no es PAGADO) y
dos comentarios. La Orden de Recepcion guarda en su
``contenido`` (jsonb) las reparaciones con «Precio pendiente de
definicion» y se relee igual. Definir el precio despues agrega la
version ``solo_precio`` y no toca la matriz ``rma.precio_tipo_modelo``.
"""

import json
from decimal import Decimal
from pathlib import Path

import pytest

pytest.importorskip("psycopg_pool")

from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_precio_por_modelo_postgres as precios  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402

armar = precios.armar
base = precios.base
corpus = precios.corpus
plantilla = precios.plantilla
api = precios.api
admin = precios.admin

pytestmark = pytest.mark.v14_evaluacion

TIPO = precios.TIPO
CON_PRECIO = precios.CON_PRECIO
SIN_PRECIO = precios.SIN_PRECIO


def _alta(admin, trabajos):
    return admin.post(
        "/api/orders",
        json={
            "usuario_id": f.RECEPCION,
            "cliente": {"nombre_apellido": "Ana", "telefono": "341-1"},
            "equipo": {
                "modelo_tecnico_id": SIN_PRECIO,
                "falla_reportada": "No enciende.",
                "imei": "356789012345678",
            },
            "recepcion": {
                "estado_fisico": "Sin golpes.",
                "funcionalidades_verificadas": True,
            },
            "ingreso_completo": True,
            "trabajos": trabajos,
        },
    )


def _matriz(base):
    return _sql(
        base,
        """
        select m.codigo, p.precio, p.activo from rma.precio_tipo_modelo p
          join rma.modelo_equipo m on m.id = p.modelo_equipo_id
          join rma.tipo_reparacion t on t.id = p.tipo_reparacion_id
         where t.codigo = %s order by m.codigo
        """,
        (TIPO,),
    )


@pytest.mark.usefixtures("autorizacion_anterior_a_dec_aj_98")
def test_ingreso_con_precio_pendiente_se_guarda_y_se_relee(admin, base):
    precios._tipo_por_modelo(admin, base)
    f.ok(precios._precios(admin, (CON_PRECIO, "50000")))
    matriz = _matriz(base)

    orden = f.ok(
        _alta(
            admin,
            [
                {"tipo_reparacion_id": "TR-001"},
                {"tipo_reparacion_id": TIPO},
            ],
        )
    )
    orden_id = orden["id"]
    # Se relee de la base.
    orden = f.ok(admin.get(f"/api/orders/{orden_id}"))
    bateria, modulo = orden["reparaciones_detail"]
    assert bateria["estado_autorizacion"] == "AUTORIZADO"
    assert (modulo["origen_precio"], modulo["precio"]) == ("PENDIENTE", "0")
    assert modulo["precio_pendiente"] is True
    assert modulo["estado_autorizacion"] == "PENDIENTE"
    assert orden["prioridad"] == 4
    assert orden["resumen"]["estado_pago"] == "PENDIENTE"
    assert _sql(
        base,
        """
        select v.numero, v.origen_precio, v.precio
          from rma.detalle_version v
          join rma.detalle d on d.id = v.detalle_id
          join rma.orden o on o.id = d.orden_id
         where o.codigo = %s and d.codigo = 'DET-002'
        """,
        (orden_id,),
    ) == [(1, "PENDIENTE", Decimal("0"))]

    # La Orden de Recepcion guardada, con el pendiente aparte del total.
    ((contenido,),) = _sql(
        base,
        """
        select e.contenido from rma.documento_emitido e
          join rma.orden o on o.id = e.orden_id
         where o.codigo = %s and e.tipo = 'COMPROBANTE_INGRESO'
        """,
        (orden_id,),
    )
    assert [t["detalle_id"] for t in contenido["trabajos"]] == ["DET-001"]
    assert [
        t["detalle_id"] for t in contenido["trabajos_precio_pendiente"]
    ] == ["DET-002"]
    assert Decimal(contenido["total"]) == Decimal(bateria["precio"])
    documentos = f.ok(admin.get(f"/api/orders/{orden_id}/documents"))
    (ingreso,) = [
        d for d in documentos["emitidos"] if d["tipo"] == "COMPROBANTE_INGRESO"
    ]
    pdf = admin.get(f"/api/orders/{orden_id}/documents/{ingreso['id']}/pdf")
    assert pdf.status_code == 200, pdf.text
    assert b"Total estimado parcial" in pdf.content

    # Definir el precio despues: version solo_precio, sin tocar la matriz.
    orden = f.ok(
        admin.post(
            f"/api/orders/{orden_id}/details/DET-002/price",
            json={
                "usuario_id": f.COORDINADOR,
                "precio": "70000",
                "motivo": "Cotizado con el proveedor",
            },
        )
    )
    modulo = f.detalle(orden, "DET-002")
    assert (modulo["origen_precio"], modulo["precio"]) == ("MANUAL", "70000")
    # P-19 (DEC-AJ-97): definir el precio no lo autoriza; espera al cliente.
    assert modulo["estado_autorizacion"] == "PENDIENTE"
    assert _sql(
        base,
        """
        select v.numero, v.origen_precio, v.precio, v.solo_precio
          from rma.detalle_version v
          join rma.detalle d on d.id = v.detalle_id
          join rma.orden o on o.id = d.orden_id
         where o.codigo = %s and d.codigo = 'DET-002' order by v.numero
        """,
        (orden_id,),
    ) == [
        (1, "PENDIENTE", Decimal("0"), False),
        (2, "MANUAL", Decimal("70000"), True),
    ]
    assert _matriz(base) == matriz
    # El cliente lo autoriza con el circuito de siempre; se relee de la base.
    f.ok(f.decidir(admin, orden_id, {"DET-002": "AUTORIZADO"}))
    releida = f.ok(admin.get(f"/api/orders/{orden_id}"))
    assert f.detalle(releida, "DET-002")["estado_autorizacion"] == "AUTORIZADO"
    # El documento emitido no cambio.
    ((despues,),) = _sql(
        base,
        """
        select e.contenido from rma.documento_emitido e
          join rma.orden o on o.id = e.orden_id
         where o.codigo = %s and e.tipo = 'COMPROBANTE_INGRESO'
        """,
        (orden_id,),
    )
    assert despues == contenido


# --- Revision del PO: saldo, migracion y «Otros» -----------------------------

MIGRACION = (
    Path(__file__).resolve().parents[4]
    / "supabase"
    / "migrations"
    / "20261217000100_p50_precio_pendiente.sql"
)
HUELLA = """
    select c.relname, md5(coalesce((xpath('/row/h/text()', query_to_xml(format(
      'select string_agg(t::text, ''|'' order by t::text) as h from rma.%I t',
      c.relname), false, true, '')))[1]::text, ''))
      from pg_class c join pg_namespace n on n.oid = c.relnamespace
     where n.nspname = 'rma' and c.relkind = 'r' order by 1
"""


def _saldo_sql(base, orden_id):
    ((fila),) = _sql(
        base,
        "select s.total, s.saldo, s.estado_pago from rma.v_orden_saldo s "
        "join rma.orden o on o.id = s.orden_id where o.codigo = %s",
        (orden_id,),
    )
    return fila


def _pagar(admin, orden_id, monto):
    return f.ok(
        admin.post(
            f"/api/orders/{orden_id}/payments",
            json={
                "usuario_id": f.RECEPCION,
                "monto": monto,
                "metodo": "EFECTIVO",
            },
        )
    )


def test_la_vista_de_saldo_coincide_con_la_aplicacion(admin, base):
    """``v_orden_saldo`` no da PAGADO con precios pendientes (migracion
    ``20261217000100``), igual que ``estado_pago`` del backend."""
    precios._tipo_por_modelo(admin, base)
    f.ok(precios._precios(admin, (CON_PRECIO, "50000")))

    mixta = f.ok(
        _alta(
            admin,
            [{"tipo_reparacion_id": "TR-001"}, {"tipo_reparacion_id": TIPO}],
        )
    )
    _pagar(admin, mixta["id"], mixta["resumen"]["total"])
    resumen = f.ok(admin.get(f"/api/orders/{mixta['id']}"))["resumen"]
    assert Decimal(resumen["saldo"]) == 0
    assert resumen["estado_pago"] == "PARCIAL"
    assert resumen["situacion_financiera"] == "SALDO_PARCIAL_CERO"
    total, saldo, estado = _saldo_sql(base, mixta["id"])
    assert (saldo, estado) == (Decimal("0"), "PARCIAL")
    assert total == Decimal(resumen["total"])

    ninguna = f.ok(_alta(admin, [{"tipo_reparacion_id": TIPO}]))
    resumen = f.ok(admin.get(f"/api/orders/{ninguna['id']}"))["resumen"]
    assert resumen["estado_pago"] == "PENDIENTE"
    assert resumen["situacion_financiera"] == "SIN_MOVIMIENTOS"
    assert _saldo_sql(base, ninguna["id"])[1:] == (Decimal("0"), "PENDIENTE")

    # Sin precios pendientes, como siempre: pagada del todo es PAGADO.
    definida = f.ok(_alta(admin, [{"tipo_reparacion_id": "TR-001"}]))
    _pagar(admin, definida["id"], definida["resumen"]["total"])
    resumen = f.ok(admin.get(f"/api/orders/{definida['id']}"))["resumen"]
    assert resumen["estado_pago"] == "PAGADO"
    assert resumen["situacion_financiera"] == "SALDADA"
    assert _saldo_sql(base, definida["id"])[2] == "PAGADO"


def test_la_migracion_es_idempotente_y_no_cambia_datos(admin, base):
    f.ok(_alta(admin, [{"tipo_reparacion_id": "TR-001"}]))
    import psycopg

    with psycopg.connect(base, autocommit=True) as conexion:
        antes = conexion.execute(HUELLA).fetchall()
        conexion.execute(MIGRACION.read_text("utf-8"))
        conexion.execute(MIGRACION.read_text("utf-8"))
        assert conexion.execute(HUELLA).fetchall() == antes
        (comentario,) = conexion.execute(
            "select col_description('rma.detalle_version'::regclass, "
            "(select attnum from pg_attribute where attrelid = "
            "'rma.detalle_version'::regclass and attname = 'origen_precio'))"
        ).fetchone()
    assert "bloquea" not in comentario
    assert "P-50" in comentario


ANTERIOR = MIGRACION.with_name("20261124000100_ajuste_comercial_reversion.sql")
FIRMA_VISTA = """
    select c.relowner::regrole::text, c.relacl::text, c.reloptions::text,
           obj_description(c.oid, 'pg_class'),
           (select json_agg(json_build_array(a.attnum, a.attname,
                    format_type(a.atttypid, a.atttypmod),
                    col_description(c.oid, a.attnum)) order by a.attnum)
              from pg_attribute a
             where a.attrelid = c.oid and a.attnum > 0
               and not a.attisdropped)::text
      from pg_class c
     where c.oid = 'rma.v_orden_saldo'::regclass
"""


def _vista_anterior() -> str:
    """El ``create or replace view rma.v_orden_saldo`` de la migracion que
    la definio por ultima vez antes de P-50 (la vuelta atras)."""
    texto = ANTERIOR.read_text("utf-8")
    inicio = texto.index("create or replace view rma.v_orden_saldo")
    return texto[inicio : texto.index(";\n", inicio) + 1]


def test_la_migracion_conserva_columnas_permisos_y_vuelta_atras(admin, base):
    """Columnas, orden, tipos, dueno, permisos, opciones y comentarios de la
    vista no cambian entre la definicion anterior y la de P-50; ir y volver
    no toca datos. Lo que cambia es solo ``estado_pago`` con precios
    pendientes."""
    f.ok(
        _alta(
            admin,
            [{"tipo_reparacion_id": "TR-OTROS", "descripcion": "Tornillos"}],
        )
    )
    import psycopg

    with psycopg.connect(base, autocommit=True) as conexion:
        datos = conexion.execute(HUELLA).fetchall()
        actual = conexion.execute(FIRMA_VISTA).fetchone()
        conexion.execute(_vista_anterior())
        anterior = conexion.execute(FIRMA_VISTA).fetchone()
        conexion.execute(MIGRACION.read_text("utf-8"))
        nueva = conexion.execute(FIRMA_VISTA).fetchone()
        assert conexion.execute(HUELLA).fetchall() == datos
        (backend,) = conexion.execute(
            "select exists (select 1 from pg_roles "
            "where rolname = 'rma_backend')"
        ).fetchone()
        if backend:
            (lee,) = conexion.execute(
                "select has_table_privilege('rma_backend', "
                "'rma.v_orden_saldo', 'SELECT')"
            ).fetchone()
            assert lee
    dueno, permisos, opciones, comentario, columnas = nueva
    assert nueva == actual
    # El comentario de estado_pago es lo unico que la migracion reescribe.
    assert anterior[:4] == (dueno, permisos, opciones, comentario)
    previas = [c[:3] for c in json.loads(anterior[4])]
    assert previas == [c[:3] for c in json.loads(columnas)]
    assert [c[1] for c in json.loads(columnas)] == [
        "orden_id",
        "subtotal",
        "descuento_aplicado",
        "total",
        "pagado",
        "devuelto",
        "saldo",
        "estado_pago",
    ]


@pytest.mark.usefixtures("autorizacion_anterior_a_dec_aj_98")
def test_otros_sin_precio_se_guarda_y_se_define_despues(admin, base):
    orden = f.ok(
        _alta(
            admin,
            [{"tipo_reparacion_id": "TR-OTROS", "descripcion": "Tornillos"}],
        )
    )
    orden_id = orden["id"]
    assert f.detalle(orden, "DET-001")["origen_precio"] == "PENDIENTE"
    f.ok(
        admin.post(
            f"/api/orders/{orden_id}/details/DET-001/price",
            json={"usuario_id": f.RECEPCION, "precio": "5000"},
        )
    )
    releida = f.ok(admin.get(f"/api/orders/{orden_id}"))
    detalle = f.detalle(releida, "DET-001")
    assert (detalle["precio"], detalle["origen_precio"]) == ("5000", "OTROS")
    assert detalle["descripcion"] == "Tornillos"
    assert detalle["estado_autorizacion"] == "PENDIENTE"
    assert _sql(
        base,
        """
        select v.numero, v.origen_precio, v.precio, v.descripcion
          from rma.detalle_version v
          join rma.detalle d on d.id = v.detalle_id
          join rma.orden o on o.id = d.orden_id
         where o.codigo = %s and d.codigo = 'DET-001' order by v.numero
        """,
        (orden_id,),
    ) == [
        (1, "PENDIENTE", Decimal("0"), "Tornillos"),
        (2, "OTROS", Decimal("5000"), "Tornillos"),
    ]


def test_dec_aj_98_definir_el_precio_lo_autoriza_y_se_relee(admin, base):
    """DEC-AJ-98: con la regla vigente, definir el precio de un trabajo que
    ingreso sin precio lo deja autorizado solo. La autorizacion se guarda
    sin canal (lo agrego Recepcion: TRABAJO_DE_RECEPCION) y se relee de
    la base."""
    orden = f.ok(
        _alta(
            admin,
            [{"tipo_reparacion_id": "TR-OTROS", "descripcion": "Tornillos"}],
        )
    )
    orden_id = orden["id"]
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "PENDIENTE"
    f.ok(
        admin.post(
            f"/api/orders/{orden_id}/details/DET-001/price",
            json={"usuario_id": f.RECEPCION, "precio": "5000"},
        )
    )
    releida = f.ok(admin.get(f"/api/orders/{orden_id}"))
    assert f.detalle(releida, "DET-001")["estado_autorizacion"] == "AUTORIZADO"
    assert _sql(
        base,
        """
        select c.origen, c.canal, c.resultado
          from rma.decision_cliente c
          join rma.detalle_version v on v.id = c.detalle_version_id
          join rma.detalle d on d.id = v.detalle_id
          join rma.orden o on o.id = d.orden_id
         where o.codigo = %s and d.codigo = 'DET-001'
        """,
        (orden_id,),
    ) == [("TRABAJO_DE_RECEPCION", None, "AUTORIZADO")]


@pytest.mark.usefixtures("autorizacion_anterior_a_dec_aj_98")
def test_agregado_despues_sin_precio_espera_al_cliente(admin, base):
    """DEC-AJ-97 ampliada (validaciones finales del PO): «+ Trabajo» sin
    precio con la carga cerrada. La primera version guardada (PENDIENTE)
    decide: definido el precio, espera la decision del cliente."""
    orden = f.ok(
        _alta(
            admin,
            [
                {
                    "tipo_reparacion_id": "TR-OTROS",
                    "descripcion": "Funda",
                    "precio": "1000",
                }
            ],
        )
    )
    orden_id = orden["id"]
    assert f.detalle(orden, "DET-001")["estado_autorizacion"] == "AUTORIZADO"
    agregado = f.ok(
        admin.post(
            f"/api/orders/{orden_id}/details/reception",
            json={
                "usuario_id": f.RECEPCION,
                "tipo_reparacion_id": "TR-OTROS",
                "descripcion": "Tornillos",
            },
        )
    )
    nuevo = agregado["reparaciones_detail"][-1]["id"]
    f.ok(
        admin.post(
            f"/api/orders/{orden_id}/details/{nuevo}/price",
            json={"usuario_id": f.RECEPCION, "precio": "5000"},
        )
    )
    releida = f.ok(admin.get(f"/api/orders/{orden_id}"))
    detalle = f.detalle(releida, nuevo)
    assert (detalle["precio"], detalle["origen_precio"]) == ("5000", "OTROS")
    assert detalle["estado_autorizacion"] == "PENDIENTE"
    assert detalle["autorizaciones"] == []
    orden = f.ok(f.decidir(admin, orden_id, {nuevo: "AUTORIZADO"}))
    releida = f.ok(admin.get(f"/api/orders/{orden_id}"))
    assert f.detalle(releida, nuevo)["estado_autorizacion"] == "AUTORIZADO"
