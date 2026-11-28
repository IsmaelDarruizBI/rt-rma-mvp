# ruff: noqa: E501  (SQL y URLs largas)
"""Herramienta de carga aislada del catalogo en un entorno
(scripts/carga_entorno.py) sobre PostgreSQL local descartable.

Protege contra destinos incorrectos, exige la vista previa y su huella, la
autorizacion y el respaldo; aplica todo o nada, es idempotente, audita y
verifica despues; el inventario y la vista previa no escriben (READ ONLY).
"""

import json
from dataclasses import replace
from urllib.parse import urlsplit

import pytest

pytest.importorskip("psycopg_pool")

import psycopg  # noqa: E402

from app.application.catalogo_reparaciones import (  # noqa: E402
    PlanCarga,
    VistaPreviaDistintaError,
    aplicar_carga,
)
from app.services.exceptions import DomainError  # noqa: E402
from app.storage.postgres.configuracion import (  # noqa: E402
    PostgresConfiguracionRepository,
)
from scripts import carga_entorno as ce  # noqa: E402
from scripts import catalogo_reparaciones as carga  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402

pytestmark = pytest.mark.postgres

base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
ADMIN = "ADMIN-001"
RECEPCION = "RECEP-001"
AUTORIZACION = "PRUEBA-AUT-001"
RESPALDO = "local/prueba"


def _entorno(url, **cambios):
    partes = urlsplit(url)
    entorno = ce.Entorno(
        nombre="prueba",
        descripcion="Base descartable de la prueba.",
        host="127.0.0.1",
        puerto=partes.port,
        base=partes.path.lstrip("/"),
        usuario_db=None,
        rol_servidor=None,
        remoto=False,
        exige_respaldo=True,
        exige_usuario_vinculado=False,
    )
    return replace(entorno, **cambios)


def _cargar(url, entorno=None, **datos):
    return ce.cargar_base(
        entorno or _entorno(url),
        url,
        archivos=carga.leer(),
        usuario=datos.pop("usuario", ADMIN),
        **datos,
    )


def _aplicar(url, entorno=None, **datos):
    """Vista previa y aplicacion con su huella (los vinculos son parte de
    la huella: van en las dos)."""
    previa = _cargar(url, entorno, vinculos=datos.get("vinculos"))
    return _cargar(
        url,
        entorno,
        aplicar=True,
        huella=previa["huella_vista_previa"],
        autorizacion=AUTORIZACION,
        respaldo=RESPALDO,
        **datos,
    )


def _filas(url, sql, parametros=()):
    with psycopg.connect(url) as conexion:
        return conexion.execute(sql, parametros).fetchall()


def huella(url) -> dict:
    """Cada tabla de rma (todo su contenido) y cada secuencia."""
    with psycopg.connect(url) as conexion:
        tablas = [
            t
            for (t,) in conexion.execute(
                "select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace"
                " where n.nspname = 'rma' and c.relkind = 'r' order by 1"
            )
        ]
        salida = {
            t: conexion.execute(
                f"select md5(coalesce(string_agg(x::text, '|' order by x::text), '')) from rma.{t} x"
            ).fetchone()[0]
            for t in tablas
        }
        for (s,) in conexion.execute(
            "select sequencename from pg_sequences where schemaname = 'rma'"
        ).fetchall():
            salida["secuencia " + s] = conexion.execute(
                f"select last_value, is_called from rma.{s}"
            ).fetchone()
    return salida


def _conteos(url):
    ((clases, variantes, cargas, tipos, compat),) = _filas(
        url,
        "select (select count(*) from rma.clase_reparacion), (select count(*) from rma.variante_reparacion),"
        " (select count(*) from rma.carga_catalogo_reparaciones), (select count(*) from rma.tipo_reparacion),"
        " (select count(*) from rma.compatibilidad_reparacion)",
    )
    return {
        "clases": clases,
        "variantes": variantes,
        "cargas": cargas,
        "tipos": tipos,
        "compat": compat,
    }


# --- Destino --------------------------------------------------------------


def test_una_url_de_otra_base_se_rechaza_antes_de_conectarse(base):
    entorno = _entorno(base)
    otra = base.replace(f"/{entorno.base}", "/rma_validacion")
    with pytest.raises(ce.Rechazo, match="no es la base del entorno"):
        _cargar(otra, entorno)
    # Un puerto donde no escucha nada: si se conectara, fallaria distinto.
    with pytest.raises(ce.Rechazo, match="puerto 1 "):
        _cargar(base.replace(f":{entorno.puerto}/", ":1/"), entorno)
    with pytest.raises(ce.Rechazo, match="host localhost"):
        _cargar(base.replace("127.0.0.1", "localhost"), entorno)


def test_el_servidor_tiene_que_confirmar_la_base_y_el_rol(base):
    antes = huella(base)
    with pytest.raises(ce.Rechazo, match="rol «postgres», no «rma_api»"):
        _cargar(base, _entorno(base, rol_servidor="rma_api"))
    with ce.conexion_lectura(_entorno(base), base) as conexion:
        with pytest.raises(ce.Rechazo, match="base"):
            ce.identificar(conexion, _entorno(base, base="otra"))
    assert huella(base) == antes


# --- Solo lectura -----------------------------------------------------------


def test_la_vista_previa_no_escribe_nada(base):
    antes = huella(base)
    informe = _cargar(base)
    assert "carga" not in informe
    previa = informe["vista_previa"]
    assert previa["clases"]["nuevas"] == 15
    assert previa["tipos_variante"]["nuevas"] == 18
    assert previa["compatibilidades"]["nuevas"] == 379
    assert previa["errores"] == []
    assert len(informe["huella_vista_previa"]) == 64
    assert informe["identidad"]["solo_lectura"] is True
    assert huella(base) == antes
    # Repetirla da la misma huella: no depende de la ejecucion.
    assert (
        _cargar(base)["huella_vista_previa"] == informe["huella_vista_previa"]
    )


def test_la_transaccion_de_solo_lectura_rechaza_la_escritura(base):
    """Aunque el codigo intente aplicar dentro de la vista previa, la base
    lo rechaza (READ ONLY) y no queda nada."""
    from app.application import construir_contexto

    antes = huella(base)
    entorno = _entorno(base)
    plan = PlanCarga.model_validate(carga.construir_plan(carga.leer()))
    contexto = construir_contexto(ce._settings(entorno, base))
    try:
        with pytest.raises(
            Exception, match="SQLSTATE 25006"
        ):  # read_only_sql_transaction
            with contexto.transaccion():
                contexto.unidad_de_trabajo.restringir_transaccion(
                    solo_lectura=True
                )
                aplicar_carga(
                    contexto, usuario_id=ADMIN, plan=plan, aplicar=True
                )
    finally:
        contexto.cerrar()
    assert huella(base) == antes


def test_la_conexion_de_lectura_no_admite_escrituras(base):
    with ce.conexion_lectura(_entorno(base), base) as conexion:
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            conexion.execute(
                "update rma.tipo_reparacion set puntaje = puntaje + 1"
            )


def test_el_inventario_es_de_solo_lectura_y_no_aprueba_nada(base, tmp_path):
    antes = huella(base)
    entorno = _entorno(base)
    resultado = ce.inventario(entorno, base, carga.leer())
    assert huella(base) == antes
    assert resultado["identidad"]["solo_lectura"] is True
    assert resultado["catalogo_cargado"] is True
    tipos = {t["codigo"]: t for t in resultado["tipos"]}
    assert {"TR-001", "TR-002"} <= set(tipos)
    for clave in (
        "precios_modelo",
        "requisitos",
        "insumos_previstos",
        "mesas",
        "precio_por_modelo",
    ):
        assert clave in tipos["TR-001"]
    analisis = {f["codigo"]: f for f in resultado["analisis"]}
    assert analisis["TR-001"]["candidatos"][0]["clase"] == "CR-001"
    propuesta = tmp_path / "propuesta.json"
    propuesta.write_text(
        json.dumps(ce.propuesta_de_vinculos(entorno, resultado["analisis"])),
        encoding="utf-8",
    )
    with pytest.raises(ce.Rechazo, match="no está aprobado"):
        _cargar(base, vinculos=propuesta)
    assert huella(base) == antes


# --- Aplicacion -------------------------------------------------------------


def test_aplicar_exige_huella_autorizacion_y_respaldo(base):
    antes = huella(base)
    h = _cargar(base)["huella_vista_previa"]
    for datos, motivo in (
        ({"autorizacion": AUTORIZACION, "respaldo": RESPALDO}, "--huella"),
        (
            {
                "huella": "abc",
                "autorizacion": AUTORIZACION,
                "respaldo": RESPALDO,
            },
            "--huella",
        ),
        ({"huella": h, "respaldo": RESPALDO}, "--autorizacion"),
        (
            {"huella": h, "autorizacion": "  ", "respaldo": RESPALDO},
            "--autorizacion",
        ),
        ({"huella": h, "autorizacion": AUTORIZACION}, "--respaldo"),
        (
            {
                "huella": "0" * 64,
                "autorizacion": AUTORIZACION,
                "respaldo": RESPALDO,
            },
            "No se aplicó nada",
        ),
    ):
        with pytest.raises(ce.Rechazo, match=motivo):
            _cargar(base, aplicar=True, **datos)
    assert huella(base) == antes
    # Un entorno que no exige respaldo aplica sin el.
    informe = _cargar(
        base,
        _entorno(base, exige_respaldo=False),
        aplicar=True,
        huella=h,
        autorizacion=AUTORIZACION,
    )
    assert informe["carga"]["aplicada"] is True


def test_si_la_base_cambia_la_huella_aprobada_ya_no_sirve(base):
    h = _cargar(base)["huella_vista_previa"]
    with psycopg.connect(base, autocommit=True) as conexion:
        conexion.execute(
            "insert into rma.variante_reparacion (codigo, nombre, alcance_marca) values ('APPLE', 'Apple (manual)', 'APPLE')"
        )
    antes = huella(base)
    with pytest.raises(ce.Rechazo, match="cambió la base"):
        _cargar(
            base,
            aplicar=True,
            huella=h,
            autorizacion=AUTORIZACION,
            respaldo=RESPALDO,
        )
    assert huella(base) == antes


def test_la_huella_se_comprueba_otra_vez_dentro_de_la_transaccion(base):
    """Si la base cambia entre la vista previa y la escritura, la misma
    transaccion lo detecta antes de escribir."""
    from app.application import construir_contexto

    antes = huella(base)
    plan = PlanCarga.model_validate(carga.construir_plan(carga.leer()))
    contexto = construir_contexto(ce._settings(_entorno(base), base))
    try:
        with pytest.raises(VistaPreviaDistintaError):
            aplicar_carga(
                contexto,
                usuario_id=ADMIN,
                plan=plan,
                aplicar=True,
                vista_previa_aprobada="f" * 64,
            )
    finally:
        contexto.cerrar()
    assert huella(base) == antes


def test_aplicar_audita_y_verifica_despues(base):
    informe = _aplicar(base)
    carga_ = informe["carga"]
    assert carga_["aplicada"] is True
    verificacion = informe["verificacion"]
    assert verificacion["correcta"] is True
    assert verificacion["repeticion_sin_cambios"] is True
    assert verificacion["control_igual"] is True
    assert verificacion["sql"]["compatibilidades"] == 379
    ((resumen, huella_plan, usuario),) = _filas(
        base,
        "select g.resumen, g.huella, u.codigo from rma.carga_catalogo_reparaciones g join rma.usuario u on u.id = g.usuario_id",
    )
    datos = resumen if isinstance(resumen, dict) else json.loads(resumen)
    ejecucion = datos["ejecucion"]
    assert ejecucion["autorizacion"] == AUTORIZACION
    assert ejecucion["respaldo"] == RESPALDO
    assert ejecucion["entorno"] == "prueba"
    assert ejecucion["herramienta"] == ce.HERRAMIENTA
    assert ejecucion["huella_vista_previa"] == informe["huella_vista_previa"]
    assert "@127.0.0.1:" in ejecucion["destino"]
    assert huella_plan == informe["plan"]["huella"] and usuario == ADMIN
    ((cambios,),) = _filas(
        base,
        "select count(*) from rma.cambio_configuracion where usuario_id = (select id from rma.usuario where codigo = %s)",
        (ADMIN,),
    )
    assert cambios > 379


def test_repetir_la_carga_no_cambia_nada(base):
    _aplicar(base)
    antes = huella(base)
    informe = _aplicar(base)
    assert informe["carga"]["aplicada"] is False
    assert informe["verificacion"]["correcta"] is True
    assert huella(base) == antes
    assert _conteos(base)["cargas"] == 1


def test_una_falla_a_mitad_de_la_carga_no_deja_nada(base, monkeypatch):
    """Todo o nada: los datos quedan identicos. Solo las secuencias de
    codigos (no transaccionales en PostgreSQL) pueden haber avanzado: esos
    codigos se saltean y no se reutilizan."""
    antes = huella(base)

    def falla(self, filas, auditoria):
        raise RuntimeError("falla simulada al guardar las compatibilidades")

    monkeypatch.setattr(
        PostgresConfiguracionRepository, "guardar_compatibilidades", falla
    )
    with pytest.raises(RuntimeError, match="falla simulada"):
        _aplicar(base)
    despues = huella(base)
    datos = {k for k in antes if not k.startswith("secuencia ")}
    assert {k: despues[k] for k in datos} == {k: antes[k] for k in datos}
    assert _conteos(base)["cargas"] == 0 and _conteos(base)["clases"] == 0
    assert _conteos(base)["variantes"] == 0 and _conteos(base)["compat"] == 0


# --- Vinculos y configuracion existente ---------------------------------------


def _vinculos(tmp_path, entorno="prueba", aprobado=True):
    datos = {
        "entorno": entorno,
        "vinculos": [
            {"clase": "CR-001", "variante": "APPLE", "tipo": "TR-001"}
        ],
    }
    if aprobado:
        datos["aprobacion"] = {
            "referencia": "PRUEBA-VINCULO",
            "fecha": "2026-11-28",
        }
    ruta = tmp_path / f"{entorno}.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return ruta


def test_solo_se_reutiliza_un_tipo_desde_vinculos_aprobados_del_entorno(
    base, tmp_path
):
    antes = huella(base)
    with pytest.raises(ce.Rechazo, match="no está aprobado"):
        _cargar(base, vinculos=_vinculos(tmp_path, aprobado=False))
    with pytest.raises(ce.Rechazo, match="es del entorno «uat»"):
        _cargar(base, vinculos=_vinculos(tmp_path, entorno="uat"))
    assert huella(base) == antes
    ((tipo_antes,),) = _filas(
        base,
        "select to_jsonb(t) - 'clase_reparacion_id' - 'variante_reparacion_id' - 'modificado_en' from rma.tipo_reparacion t where codigo = 'TR-001'",
    )
    informe = _aplicar(base, vinculos=_vinculos(tmp_path))
    assert informe["verificacion"]["correcta"] is True
    assert [
        t["codigo"] for t in informe["verificacion"]["tipos_vinculados"]
    ] == ["TR-001"]
    ((tipo_despues,),) = _filas(
        base,
        "select to_jsonb(t) - 'clase_reparacion_id' - 'variante_reparacion_id' - 'modificado_en' from rma.tipo_reparacion t where codigo = 'TR-001'",
    )
    assert tipo_despues == tipo_antes


def test_la_carga_no_modifica_la_configuracion_existente(base):
    """Sin vinculos, los Tipos existentes (con su precio, puntaje e
    insumos) no cambian aunque se parezcan a una combinacion."""
    consulta = "select codigo, to_jsonb(t) - 'modificado_en' from rma.tipo_reparacion t order by codigo"
    insumos = "select * from rma.tipo_reparacion_insumo order by 1"
    antes = (_filas(base, consulta), _filas(base, insumos))
    _aplicar(base)
    despues = _filas(base, consulta)
    codigos_antes = {c for c, _ in antes[0]}
    assert [f for f in despues if f[0] in codigos_antes] == antes[0]
    assert _filas(base, insumos) == antes[1]


# --- Usuario ------------------------------------------------------------------


def test_el_usuario_tiene_que_existir_estar_activo_y_tener_permiso(base):
    antes = huella(base)
    with pytest.raises(ce.Rechazo, match="no existe"):
        _cargar(base, usuario="NADIE-999")
    with pytest.raises(ce.Rechazo, match="cuenta vinculada"):
        _cargar(base, _entorno(base, exige_usuario_vinculado=True))
    with pytest.raises(DomainError):
        _cargar(base, usuario=RECEPCION)
    with psycopg.connect(base, autocommit=True) as conexion:
        conexion.execute(
            "update rma.usuario set activo = false where codigo = %s",
            (RECEPCION,),
        )
    with pytest.raises(ce.Rechazo, match="inactivo"):
        _cargar(base, usuario=RECEPCION)
    huella_actual = huella(base)
    assert {k: v for k, v in huella_actual.items() if k != "usuario"} == {
        k: v for k, v in antes.items() if k != "usuario"
    }
