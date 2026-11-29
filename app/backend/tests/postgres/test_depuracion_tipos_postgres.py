# ruff: noqa: E501  (SQL largas)
"""VAL-35 (DEC-AJ-42): depuracion de Tipos de Reparacion heredados.

Migracion ``20261130000100_depuracion_tipos_heredados.sql`` y la
herramienta aislada (``scripts/carga_entorno.py``, ``depurar-tipos``) sobre
PostgreSQL local descartable:

- el diagnostico separa la configuracion propia (Mesas, compatibilidades,
  precios por modelo, requisitos, insumos previstos) del historial;
- un Tipo con historial, clasificado o reservado queda BLOQUEADO; pedir uno
  bloqueado no elimina ninguno (sin borrados parciales);
- la depuracion exige vista previa, huella, autorizacion y respaldo; borra
  todo o nada, sin cascada, audita, conserva el historial de precios y la
  auditoria, y es idempotente;
- los precios por modelo y los requisitos siguen sin poder borrarse fuera
  de la depuracion de su propio Tipo.
"""

import json
from dataclasses import replace

import pytest

pytest.importorskip("psycopg_pool")

import psycopg  # noqa: E402

from app.storage.postgres.catalogos import (  # noqa: E402
    PostgresCatalogosRepository,
)
from app.storage.postgres.configuracion import (  # noqa: E402
    PostgresConfiguracionRepository,
)
from app.storage.postgres.modelos_equipo import (  # noqa: E402
    PostgresModelosEquipoRepository,
)
from app.storage.postgres.operativa import (  # noqa: E402
    PostgresConfiguracionOperativa,
)
from scripts import carga_entorno as ce  # noqa: E402
from scripts import catalogo_reparaciones as carga  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_carga_entorno_postgres as tce  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.test_ordenes_postgres import _ejecutar, _sql  # noqa: E402

pytestmark = pytest.mark.postgres

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api
huella = tce.huella

IPHONE_13 = "MOD-0010"
IPHONE_15 = "MOD-0018"
HEREDADO = "TR-920"
AUTORIZACION = "PRUEBA-VAL35"
RESPALDO = "local/prueba-val35"


@pytest.fixture
def admin(api):
    app, cliente = api
    contexto = app.state.contexto
    unidad = contexto.unidad_de_trabajo
    app.state.contexto = replace(
        contexto,
        catalogos=PostgresCatalogosRepository(unidad),
        operativa=PostgresConfiguracionOperativa(unidad),
        configuracion=PostgresConfiguracionRepository(unidad),
        modelos_equipo=PostgresModelosEquipoRepository(unidad),
    )
    return cliente


def _heredado(cliente, base, codigo=HEREDADO):
    """Un Tipo sin clasificar con toda su configuracion propia: dos precios
    por modelo, un requisito, un insumo previsto y una Mesa."""
    f.ok(
        cliente.post(
            "/api/admin/repair-types",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "codigo": codigo,
                "nombre": f"Cambio de flex (anterior {codigo})",
                "precio": "1",
                "puntaje": 3,
                "precio_por_modelo": True,
            },
        )
    )
    f.ok(
        cliente.put(
            f"/api/admin/repair-types/{codigo}/model-prices",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "precios": [
                    {"modelo_equipo_id": IPHONE_13, "precio": "40000"},
                    {"modelo_equipo_id": IPHONE_15, "precio": "45000"},
                ],
            },
        )
    )
    if not _sql(base, "select 1 from rma.categoria_insumo"):
        f.ok(
            cliente.post(
                "/api/admin/supply-categories",
                json={"usuario_id": f.ADMINISTRADOR, "nombre": "Flex"},
            )
        )
    ((categoria,),) = _sql(base, "select codigo from rma.categoria_insumo order by codigo limit 1")
    f.ok(
        cliente.put(
            f"/api/admin/repair-types/{codigo}/supplies",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "insumos": [{"insumo_id": f.INSUMO_BATERIA, "cantidad": "1"}],
                "requisitos": [{"categoria_id": categoria, "cantidad": "1"}],
            },
        )
    )
    ((mesa,),) = _sql(base, "select codigo from rma.mesa_trabajo order by codigo limit 1")
    habilitados = [
        t
        for (t,) in _sql(
            base,
            "select t.codigo from rma.mesa_tipo_reparacion x join rma.tipo_reparacion t on t.id = x.tipo_reparacion_id "
            "join rma.mesa_trabajo m on m.id = x.mesa_trabajo_id where m.codigo = %s",
            (mesa,),
        )
    ]
    f.ok(
        cliente.put(
            f"/api/admin/stations/{mesa}/repair-types",
            json={"usuario_id": f.ADMINISTRADOR, "tipos": [*habilitados, codigo]},
        )
    )
    return codigo


def _otros(base):
    """«Otros» (TR-OTROS), como en los entornos; el corpus no lo trae."""
    _ejecutar(
        base,
        "insert into rma.tipo_reparacion (codigo, nombre, precio, puntaje, garantia_dias) "
        "select 'TR-OTROS', 'Otros · Reparación no tipificada', 0, 0, 30 "
        "where not exists (select 1 from rma.tipo_reparacion where codigo = 'TR-OTROS')",
    )


def _diagnostico(base, codigo):
    ((valor,),) = _sql(base, "select rma.diagnosticar_tipo_heredado(%s)", (codigo,))
    return valor


def _depurar(url, codigos, entorno=None, **datos):
    return ce.depurar_tipos(
        entorno or tce._entorno(url),
        url,
        codigos=codigos,
        usuario=datos.pop("usuario", f.ADMINISTRADOR),
        **datos,
    )


def _aplicar(url, codigos, entorno=None):
    previa = _depurar(url, codigos, entorno)
    return _depurar(
        url,
        codigos,
        entorno,
        aplicar=True,
        huella=previa["huella_vista_previa"],
        autorizacion=AUTORIZACION,
        respaldo=RESPALDO,
    )


def _cargar_archivos(url, archivos):
    """La carga aislada (vista previa y aplicacion) con estos archivos."""
    entorno = tce._entorno(url)
    datos = {"archivos": archivos, "usuario": f.ADMINISTRADOR}
    previa = ce.cargar_base(entorno, url, **datos)
    return {
        **ce.cargar_base(
            entorno,
            url,
            **datos,
            aplicar=True,
            huella=previa["huella_vista_previa"],
            autorizacion=AUTORIZACION,
            respaldo=RESPALDO,
        ),
        "vista_previa": previa["vista_previa"],
    }


def _orden_con_trabajo(cliente, tipo):
    orden_id = f.ok(
        cliente.post(
            "/api/orders",
            json={
                "usuario_id": f.RECEPCION,
                "cliente": {"nombre_apellido": "Ana", "telefono": "341-1"},
                "equipo": {"modelo_tecnico_id": IPHONE_13, "falla_reportada": "No carga."},
                "recepcion": {"estado_fisico": "Sin golpes."},
            },
        )
    )["id"]
    f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/details",
            json={"usuario_id": f.RECEPCION, "tipo_reparacion_id": tipo},
        )
    )
    return orden_id


# --- Migracion ---------------------------------------------------------------


def test_precios_y_requisitos_siguen_sin_borrarse_fuera_de_la_depuracion(admin, base):
    _heredado(admin, base)
    _otros(base)
    privilegios = _sql(
        base,
        """
        select has_table_privilege('rma_backend', 'rma.precio_tipo_modelo', 'DELETE'),
               has_table_privilege('rma_backend', 'rma.tipo_reparacion_requisito', 'DELETE'),
               has_function_privilege('rma_backend', 'rma.diagnosticar_tipo_heredado(text)', 'EXECUTE'),
               has_function_privilege('rma_backend', 'rma.depurar_tipo_heredado(text, text, text)', 'EXECUTE')
        """,
    )
    assert privilegios == [(False, False, True, True)]
    for tabla in ("precio_tipo_modelo", "tipo_reparacion_requisito"):
        with pytest.raises(psycopg.errors.RestrictViolation):
            _ejecutar(base, f"delete from rma.{tabla}")
        # Ni con la marca de la eliminacion de catalogos (VAL-11)...
        with pytest.raises(psycopg.errors.RestrictViolation):
            _ejecutar(
                base,
                f"select set_config('rma.borrado_catalogo', 'permitido', true); delete from rma.{tabla}",
            )
        # ...ni con la de la depuracion de OTRO Tipo.
        with pytest.raises(psycopg.errors.RestrictViolation):
            _ejecutar(
                base,
                "select set_config('rma.depuracion_tipo', (select id::text from rma.tipo_reparacion where codigo = 'TR-OTROS'), true); "
                f"delete from rma.{tabla}",
            )
    assert _diagnostico(base, HEREDADO)["configuracion"]["precio_tipo_modelo"] == 2


# --- Diagnostico ---------------------------------------------------------------


def test_el_diagnostico_separa_configuracion_e_historial(admin, base):
    _heredado(admin, base)
    diagnostico = _diagnostico(base, HEREDADO)
    assert diagnostico["estado"] == "ELIMINABLE"
    assert diagnostico["clasificado"] is False
    assert diagnostico["configuracion"] == {
        "mesa_tipo_reparacion": 1,
        "precio_tipo_modelo": 2,
        "tipo_reparacion_insumo": 1,
        "tipo_reparacion_requisito": 1,
    }
    assert diagnostico["historial"] == {}
    assert _diagnostico(base, "tr-999") == {"codigo": "TR-999", "estado": "NO_EXISTE"}
    _otros(base)
    reservado = _diagnostico(base, "TR-OTROS")
    assert reservado["estado"] == "BLOQUEADO"
    assert "reservado" in reservado["motivos"][0]

    # Con un trabajo en una Orden: historial, bloqueado.
    _orden_con_trabajo(admin, HEREDADO)
    bloqueado = _diagnostico(base, HEREDADO)
    assert bloqueado["estado"] == "BLOQUEADO"
    assert bloqueado["historial"] == {"detalle_version": 1}
    assert "historial" in bloqueado["motivos"][0]


def test_un_tipo_del_catalogo_no_es_heredado(admin, base):
    with psycopg.connect(base) as conexion:
        conexion.execute(
            "insert into rma.variante_reparacion (codigo, nombre, alcance_marca) values ('APPLE', 'Apple', 'APPLE');"
            "insert into rma.clase_reparacion (codigo, nombre) values ('CR-001', 'Cambio de batería');"
        )
    _heredado(admin, base, "TR-921")
    _ejecutar(
        base,
        "update rma.tipo_reparacion set clase_reparacion_id = (select id from rma.clase_reparacion), "
        "variante_reparacion_id = (select id from rma.variante_reparacion) where codigo = 'TR-921'",
    )
    diagnostico = _diagnostico(base, "TR-921")
    assert diagnostico["estado"] == "BLOQUEADO"
    assert diagnostico["clasificado"] is True
    with pytest.raises(psycopg.errors.RestrictViolation):
        _sql(base, "select rma.depurar_tipo_heredado('TR-921', %s, 'prueba')", (f.ADMINISTRADOR,))


# --- Herramienta ---------------------------------------------------------------


def test_la_vista_previa_no_escribe_y_da_la_huella(admin, base):
    _heredado(admin, base)
    antes = huella(base)
    informe = _depurar(base, [HEREDADO, "TR-999", "tr-920"])
    assert huella(base) == antes
    assert informe["por_estado"] == {
        "ELIMINABLE": [HEREDADO],
        "BLOQUEADO": [],
        "NO_EXISTE": ["TR-999"],
    }
    assert len(informe["huella_vista_previa"]) == 64
    assert informe["identidad"]["solo_lectura"] is True
    assert "depuracion" not in informe


def test_aplicar_borra_todo_audita_y_verifica(admin, base):
    _heredado(admin, base)
    ((historial_antes,),) = _sql(
        base, "select count(*) from rma.historial_precio where tipo_reparacion = %s", (HEREDADO,)
    )
    assert historial_antes > 0
    informe = _aplicar(base, [HEREDADO])
    assert informe["depuracion"]["eliminados"] == [HEREDADO]
    assert informe["depuracion"]["borradas"] == {
        HEREDADO: {
            "mesa_tipo_reparacion": 1,
            "precio_tipo_modelo": 2,
            "tipo_reparacion_insumo": 1,
            "tipo_reparacion_requisito": 1,
        }
    }
    verificacion = informe["verificacion"]
    assert verificacion["correcta"] is True, verificacion
    assert verificacion["control_distinto"] == {}
    assert _sql(base, "select count(*) from rma.tipo_reparacion where codigo = %s", (HEREDADO,)) == [(0,)]
    assert _sql(base, "select * from rma.verificar_integridad()") == []
    # Sin huerfanos en la configuracion.
    for tabla in ("mesa_tipo_reparacion", "compatibilidad_reparacion", "precio_tipo_modelo", "tipo_reparacion_requisito", "tipo_reparacion_insumo"):
        assert _sql(
            base,
            f"select count(*) from rma.{tabla} x where not exists (select 1 from rma.tipo_reparacion t where t.id = x.tipo_reparacion_id)",
        ) == [(0,)]
    # La auditoria y el historial de precios se conservan; la baja queda.
    assert _sql(
        base, "select count(*) from rma.historial_precio where tipo_reparacion = %s", (HEREDADO,)
    ) == [(historial_antes,)]
    ((anterior, nuevo, usuario),) = _sql(
        base,
        "select c.valor_anterior, c.valor_nuevo, u.codigo from rma.cambio_configuracion c join rma.usuario u on u.id = c.usuario_id "
        "where c.entidad = 'TIPO_REPARACION' and c.clave = %s and c.campo = 'registro' order by c.secuencia desc limit 1",
        (HEREDADO,),
    )
    assert usuario == f.ADMINISTRADOR
    assert "heredado" in anterior and "precio_tipo_modelo" in anterior
    assert "VAL-35" in nuevo and AUTORIZACION in nuevo and RESPALDO in nuevo


def test_repetir_la_depuracion_no_cambia_nada(admin, base):
    _heredado(admin, base)
    _aplicar(base, [HEREDADO])
    antes = huella(base)
    otra = _aplicar(base, [HEREDADO])
    assert otra["por_estado"]["NO_EXISTE"] == [HEREDADO]
    assert otra["depuracion"]["aplicada"] is False
    assert otra["verificacion"]["correcta"] is True
    assert huella(base) == antes


def test_con_uno_bloqueado_no_se_elimina_ninguno(admin, base):
    _heredado(admin, base)
    _heredado(admin, base, "TR-922")
    _orden_con_trabajo(admin, "TR-922")
    previa = _depurar(base, [HEREDADO, "TR-922"])
    assert previa["por_estado"]["BLOQUEADO"] == ["TR-922"]
    antes = huella(base)
    with pytest.raises(ce.Rechazo, match="no se elimina ninguno"):
        _depurar(
            base,
            [HEREDADO, "TR-922"],
            aplicar=True,
            huella=previa["huella_vista_previa"],
            autorizacion=AUTORIZACION,
            respaldo=RESPALDO,
        )
    assert huella(base) == antes
    # La funcion de la base tambien lo rechaza (y la clave foranea, sin
    # cascada, es la ultima barrera).
    with pytest.raises(psycopg.errors.RestrictViolation):
        _sql(base, "select rma.depurar_tipo_heredado('TR-922', %s, 'prueba')", (f.ADMINISTRADOR,))
    assert huella(base) == antes


def test_un_cambio_despues_de_la_vista_previa_rechaza_la_aplicacion(admin, base):
    _heredado(admin, base)
    previa = _depurar(base, [HEREDADO])
    # Un precio mas: cambia lo que se borraria.
    f.ok(
        admin.put(
            f"/api/admin/repair-types/{HEREDADO}/model-prices",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "precios": [
                    {"modelo_equipo_id": IPHONE_13, "precio": "40000"},
                    {"modelo_equipo_id": IPHONE_15, "precio": "45000"},
                    {"modelo_equipo_id": "MOD-0001", "precio": "30000"},
                ],
            },
        )
    )
    antes = huella(base)
    with pytest.raises(ce.Rechazo, match="huella"):
        _depurar(
            base,
            [HEREDADO],
            aplicar=True,
            huella=previa["huella_vista_previa"],
            autorizacion=AUTORIZACION,
            respaldo=RESPALDO,
        )
    assert huella(base) == antes


def test_exige_autorizacion_respaldo_administracion_y_escritura(admin, base):
    _heredado(admin, base)
    previa = _depurar(base, [HEREDADO])
    antes = huella(base)
    datos = {"aplicar": True, "huella": previa["huella_vista_previa"], "autorizacion": AUTORIZACION, "respaldo": RESPALDO}
    with pytest.raises(ce.Rechazo, match="--autorizacion"):
        _depurar(base, [HEREDADO], **{**datos, "autorizacion": " "})
    with pytest.raises(ce.Rechazo, match="--respaldo"):
        _depurar(base, [HEREDADO], **{**datos, "respaldo": None})
    with pytest.raises(ce.Rechazo, match="--huella"):
        _depurar(base, [HEREDADO], **{**datos, "huella": "abc"})
    with pytest.raises(ce.Rechazo, match="no es de Administración"):
        _depurar(base, [HEREDADO], usuario=f.RECEPCION, **datos)
    with pytest.raises(ce.Rechazo, match="solo para el inventario"):
        _depurar(base, [HEREDADO], tce._entorno(base, solo_lectura=True), **datos)
    with pytest.raises(ce.Rechazo, match="reservado"):
        _depurar(base, ["TR-OTROS"])
    with pytest.raises(ce.Rechazo, match="no es la base del entorno"):
        _depurar(base.replace(f"/{tce._entorno(base).base}", "/rma_validacion"), [HEREDADO], tce._entorno(base))
    assert huella(base) == antes


def test_la_carga_de_val35_y_la_depuracion_juntas(admin, base):
    """El orden del despliegue: cargar el catálogo (con Diagnóstico y
    Limpieza y mantenimiento) y depurar los heredados; repetidos, no
    cambian nada."""
    _heredado(admin, base)
    carga_ = tce._aplicar(base)
    assert carga_["verificacion"]["correcta"] is True, json.dumps(carga_["verificacion"], ensure_ascii=False)[:500]
    depuracion = _aplicar(base, [HEREDADO])
    assert depuracion["verificacion"]["correcta"] is True
    assert _sql(
        base,
        "select c.codigo, v.codigo, count(x.*) from rma.tipo_reparacion t join rma.clase_reparacion c on c.id = t.clase_reparacion_id "
        "join rma.variante_reparacion v on v.id = t.variante_reparacion_id left join rma.compatibilidad_reparacion x on x.tipo_reparacion_id = t.id and x.activo "
        "where c.codigo in ('CR-016', 'CR-017') group by 1, 2 order by 1, 2",
    ) == [
        ("CR-016", "APPLE", 27),
        ("CR-016", "MULTIMARCA", 0),
        ("CR-017", "APPLE", 27),
        ("CR-017", "MULTIMARCA", 0),
    ]
    assert _sql(base, "select count(*) from rma.compatibilidad_reparacion where activo") == [(433,)]
    antes = huella(base)
    assert tce._aplicar(base)["carga"]["aplicada"] is False
    assert _aplicar(base, [HEREDADO])["depuracion"]["aplicada"] is False
    assert huella(base) == antes
    assert carga.validar(carga.leer()).cantidades["compatibilidades"] == 433


def test_la_carga_incremental_sobre_un_catalogo_ya_cargado(admin, base, tmp_path):
    """Como en rma_validacion: primero el catálogo de 15 Tipos generales
    (379 compatibilidades) y después el de VAL-35, que suma solo lo que
    falta y lo verifica (la segunda carga registrada)."""
    import shutil

    anterior = tmp_path / "catalogo"
    shutil.copytree(carga.DIRECTORIO, anterior)
    ruta = anterior / "tipos_reparacion.json"
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos["tipos"] = [t for t in datos["tipos"] if t["codigo"] not in ("CR-016", "CR-017")]
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    carga.generar_archivos(anterior)
    primera = _cargar_archivos(base, carga.leer(anterior))
    assert primera["vista_previa"]["compatibilidades"]["nuevas"] == 379
    ((huella_379,),) = _sql(
        base,
        "select md5(string_agg(x.id::text || x.tipo_reparacion_id::text || x.modelo_equipo_id::text || x.activo::text, '|' order by x.id)) "
        "from rma.compatibilidad_reparacion x",
    )
    segunda = _cargar_archivos(base, carga.leer())
    assert segunda["vista_previa"]["clases"] == {"nuevas": 2, "existentes": 15}
    assert segunda["vista_previa"]["tipos_variante"] == {"nuevas": 4, "existentes": 18}
    assert segunda["vista_previa"]["compatibilidades"] == {"nuevas": 54, "existentes": 379}
    assert segunda["verificacion"]["correcta"] is True, segunda["verificacion"]
    assert segunda["verificacion"]["sql"]["cargas"] == 2
    # Las 379 anteriores, intactas.
    assert _sql(
        base,
        "select md5(string_agg(x.id::text || x.tipo_reparacion_id::text || x.modelo_equipo_id::text || x.activo::text, '|' order by x.id)) "
        "from rma.compatibilidad_reparacion x join rma.tipo_reparacion t on t.id = x.tipo_reparacion_id "
        "join rma.clase_reparacion c on c.id = t.clase_reparacion_id where c.codigo < 'CR-016'",
    ) == [(huella_379,)]
