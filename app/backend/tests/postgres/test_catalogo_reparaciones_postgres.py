"""Catalogo de reparaciones sobre PostgreSQL (DEC-AJ-31 a 34).

Migracion ``20261127000100_catalogo_reparaciones.sql`` y su uso:

- aditiva: los Tipos existentes quedan sin clasificar y siguen igual;
- la carga inicial (archivos versionados -> plan -> API) en vista previa,
  aplicacion todo o nada, idempotente y sin sobrescribir lo manual;
- la compatibilidad Tipo + Variante + Modelo decide que trabajos se
  ofrecen en «+ Trabajo» (con el precio de la combinacion o pendiente);
- Configuracion: Tipos de nivel 1, variantes y compatibilidades
  auditadas, y la integridad de lo ya registrado.
"""

from dataclasses import replace

import pytest

pytest.importorskip("psycopg_pool")

import psycopg  # noqa: E402

from app.storage.postgres.configuracion import (  # noqa: E402
    PostgresConfiguracionRepository,
)
from app.storage.postgres.modelos_equipo import (  # noqa: E402
    PostgresModelosEquipoRepository,
)
from scripts import catalogo_reparaciones as carga  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres import test_idempotencia_postgres as idem  # noqa: E402
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.test_ordenes_postgres import _ejecutar, _sql  # noqa: E402

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla
api = idem.api

IPHONE_13 = "MOD-0010"
IPHONE_16E = "MOD-0023"  # no esta en los 27 modelos del catalogo inicial


@pytest.fixture
def admin(api):
    app, cliente = api
    contexto = app.state.contexto
    unidad = contexto.unidad_de_trabajo
    app.state.contexto = replace(
        contexto,
        configuracion=PostgresConfiguracionRepository(unidad),
        modelos_equipo=PostgresModelosEquipoRepository(unidad),
    )
    return cliente


def _plan():
    return carga.construir_plan(carga.leer())


def _cargar(admin, *, aplicar=True, plan=None, usuario=f.ADMINISTRADOR):
    ruta = "/api/admin/repair-catalog/load"
    return admin.post(
        ruta if aplicar else ruta + "/preview",
        json={"usuario_id": usuario, "plan": plan or _plan()},
    )


def _tipo_de(admin, clase, variante):
    (tipo,) = [
        t
        for t in f.ok(admin.get("/api/catalogs/repair-types"))
        if t["clase_id"] == clase and t["variante_id"] == variante
    ]
    return tipo


def _crear(admin, **equipo):
    return f.ok(
        admin.post(
            "/api/orders",
            json={
                "usuario_id": f.RECEPCION,
                "cliente": {"nombre_apellido": "Ana", "telefono": "341-1"},
                "equipo": {"falla_reportada": "No enciende.", **equipo},
                "recepcion": {
                    "estado_fisico": "Sin golpes.",
                    "funcionalidades_verificadas": True,
                },
            },
        )
    )["id"]


def _trabajo(admin, orden_id, tipo_id):
    return admin.post(
        f"/api/orders/{orden_id}/details",
        json={"usuario_id": f.RECEPCION, "tipo_reparacion_id": tipo_id},
    )


# --- Migracion ---------------------------------------------------------------


def test_la_migracion_es_aditiva(base):
    assert _sql(
        base,
        "select count(*) from rma.tipo_reparacion "
        "where clase_reparacion_id is not null",
    ) == [(0,)]
    assert _sql(base, "select rma.siguiente_codigo('CR')") == [("CR-001",)]
    privilegios = _sql(
        base,
        """
        select has_table_privilege('rma_backend',
                   'rma.compatibilidad_reparacion', 'INSERT'),
               has_column_privilege('rma_backend',
                   'rma.compatibilidad_reparacion', 'activo', 'UPDATE'),
               has_column_privilege('rma_backend',
                   'rma.compatibilidad_reparacion', 'origen', 'UPDATE'),
               has_table_privilege('rma_backend', 'rma.clase_reparacion',
                   'DELETE'),
               has_table_privilege('rma_backend',
                   'rma.carga_catalogo_reparaciones', 'UPDATE')
        """,
    )
    assert privilegios == [(True, True, False, False, False)]
    # Clase y variante juntas; «Otros» nunca se clasifica.
    _ejecutar(
        base,
        """
        insert into rma.variante_reparacion (codigo, nombre, alcance_marca)
        values ('APPLE', 'Apple', 'APPLE');
        insert into rma.clase_reparacion (codigo, nombre)
        values ('CR-001', 'Cambio de batería');
        """,
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        _ejecutar(
            base,
            "update rma.tipo_reparacion set clase_reparacion_id = "
            "(select id from rma.clase_reparacion) where codigo = 'TR-001'",
        )
    with pytest.raises(psycopg.errors.UniqueViolation):
        _ejecutar(
            base,
            "insert into rma.clase_reparacion (codigo, nombre) "
            "values ('CR-002', ' cambio de batería ')",
        )
    with pytest.raises(psycopg.errors.RestrictViolation):
        _ejecutar(base, "delete from rma.clase_reparacion")


# --- Carga inicial -----------------------------------------------------------


def test_carga_vista_previa_aplicacion_e_idempotencia(admin, base):
    previa = f.ok(_cargar(admin, aplicar=False))
    assert previa["aplicada"] is False
    assert previa["errores"] == []
    assert previa["variantes"] == {"nuevas": 3, "existentes": 0}
    assert previa["clases"] == {"nuevas": 17, "existentes": 0}
    assert previa["tipos_variante"] == {"nuevas": 22, "existentes": 0}
    # Los 27 modelos Apple ya estaban en el catalogo tecnico.
    assert previa["modelos"] == {"nuevas": 0, "existentes": 27}
    # 459 menos las 26 de Botón home excluidas (incluir=no); VAL-35 suma
    # las 54 de Diagnóstico y Limpieza y mantenimiento.
    assert previa["compatibilidades"] == {"nuevas": 433, "existentes": 0}
    # La vista previa no escribe.
    assert _sql(base, "select count(*) from rma.clase_reparacion") == [(0,)]

    aplicada = f.ok(_cargar(admin))
    assert aplicada["aplicada"] is True
    assert _sql(
        base,
        """
        select (select count(*) from rma.variante_reparacion),
               (select count(*) from rma.clase_reparacion),
               (select count(*) from rma.tipo_reparacion
                 where clase_reparacion_id is not null),
               (select count(*) from rma.compatibilidad_reparacion
                 where activo and origen = 'GENERADA_APPLE'),
               (select count(*) from rma.modelo_equipo),
               (select count(*) from rma.carga_catalogo_reparaciones),
               (select count(*) from rma.precio_tipo_modelo)
        """,
    ) == [(3, 17, 22, 433, 36, 1, 0)]
    # Sin precios, puntajes ni garantias inventados.
    bateria = _tipo_de(admin, "CR-001", "APPLE_EXPRESS")
    assert bateria["nombre"] == "Cambio de batería · Apple-express"
    assert bateria["precio_por_modelo"] is True
    assert bateria["precios_modelo"] == {}
    assert bateria["puntaje"] == 0
    assert len(bateria["modelos_compatibles"]) == 27
    assert IPHONE_16E not in bateria["modelos_compatibles"]
    # Apple-express solo donde el Tipo la tiene.
    assert _sql(
        base,
        """
        select c.codigo, v.codigo from rma.tipo_reparacion t
          join rma.clase_reparacion c on c.id = t.clase_reparacion_id
          join rma.variante_reparacion v on v.id = t.variante_reparacion_id
         order by c.codigo, v.posicion
        """,
    ) == [
        ("CR-001", "APPLE"),
        ("CR-001", "APPLE_EXPRESS"),
        ("CR-001", "MULTIMARCA"),
        ("CR-002", "APPLE"),
        ("CR-002", "MULTIMARCA"),
        *((f"CR-{n:03d}", "APPLE") for n in range(3, 15)),
        ("CR-015", "MULTIMARCA"),
        ("CR-016", "APPLE"),
        ("CR-016", "MULTIMARCA"),
        ("CR-017", "APPLE"),
        ("CR-017", "MULTIMARCA"),
    ]
    auditados = _sql(
        base,
        "select entidad, count(*) from rma.cambio_configuracion "
        "where entidad in ('CLASE_REPARACION', 'VARIANTE_REPARACION', "
        "'COMPATIBILIDAD_REPARACION') group by entidad order by entidad",
    )
    assert auditados == [
        ("CLASE_REPARACION", 34),
        ("COMPATIBILIDAD_REPARACION", 433),
        ("VARIANTE_REPARACION", 12),
    ]

    # Otra vez: nada nuevo, no se duplica ni se registra otra carga.
    otra = f.ok(_cargar(admin))
    assert otra["aplicada"] is False
    assert otra["clases"] == {"nuevas": 0, "existentes": 17}
    assert otra["compatibilidades"] == {"nuevas": 0, "existentes": 433}
    assert _sql(
        base,
        "select (select count(*) from rma.compatibilidad_reparacion), "
        "(select count(*) from rma.carga_catalogo_reparaciones)",
    ) == [(433, 1)]


def test_la_carga_no_sobrescribe_lo_configurado_a_mano(admin, base):
    f.ok(_cargar(admin))
    f.ok(
        admin.put(
            "/api/admin/repair-classes/CR-001",
            json={"usuario_id": f.ADMINISTRADOR, "nombre": "Batería"},
        )
    )
    tipo = _tipo_de(admin, "CR-001", "APPLE")
    f.ok(
        admin.put(
            f"/api/admin/repair-types/{tipo['id']}/compatible-models",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "cambios": [{"modelo_equipo_id": IPHONE_13, "activo": False}],
            },
        )
    )
    otra = f.ok(_cargar(admin))
    assert otra["aplicada"] is False
    assert any(
        "CR-001" in a and "no se modifica" in a for a in otra["advertencias"]
    )
    assert any(
        f"{tipo['id']}/{IPHONE_13}" in a and "no se reactiva" in a
        for a in otra["advertencias"]
    )
    assert _sql(
        base, "select nombre from rma.clase_reparacion where codigo = 'CR-001'"
    ) == [("Batería",)]
    tipo = _tipo_de(admin, "CR-001", "APPLE")
    assert IPHONE_13 not in tipo["modelos_compatibles"]


def test_una_carga_con_errores_no_aplica_nada(admin, base):
    plan = _plan()
    plan["compatibilidades"].append(
        {
            "clase": "CR-003",
            "variante": "APPLE",
            "marca": "Samsung",
            "modelo": "Galaxy A35",
            "variante_modelo": None,
            "origen": "LISTADO_ORIGEN",
        }
    )
    previa = f.ok(_cargar(admin, aplicar=False, plan=plan))
    assert len(previa["errores"]) == 1
    assert "Galaxy A35" in previa["errores"][0]
    assert "no se aplico nada" in f.conflicto(
        _cargar(admin, plan=plan), "CARGA_CON_ERRORES"
    )
    assert _sql(base, "select count(*) from rma.clase_reparacion") == [(0,)]


def test_la_carga_es_solo_de_administracion(admin):
    respuesta = _cargar(admin, usuario=f.RECEPCION)
    assert respuesta.status_code in (403, 409), respuesta.text


# --- «+ Trabajo»: compatibilidad y precio ------------------------------------


def test_solo_se_agregan_trabajos_compatibles_con_el_modelo(admin, base):
    f.ok(_cargar(admin))
    bateria = _tipo_de(admin, "CR-001", "APPLE")
    multimarca = _tipo_de(admin, "CR-001", "MULTIMARCA")

    iphone = _crear(admin, modelo_tecnico_id=IPHONE_13)
    orden = f.ok(_trabajo(admin, iphone, bateria["id"]))
    detalle = f.detalle(orden, "DET-001")
    # Sin precio de la combinacion: queda pendiente (circuito de DEC-AJ-12).
    assert detalle["origen_precio"] == "PENDIENTE"
    assert detalle["nombre_trabajo"] == "Cambio de batería · Apple"
    assert "TRABAJO_INCOMPATIBLE" in _trabajo(
        admin, iphone, multimarca["id"]
    ).text
    # Un tipo sin clasificar se sigue ofreciendo para cualquier modelo.
    f.ok(_trabajo(admin, iphone, "TR-001"))

    # Un modelo Apple fuera de las compatibilidades no lo admite.
    otro = _crear(admin, modelo_tecnico_id=IPHONE_16E)
    respuesta = _trabajo(admin, otro, bateria["id"])
    assert respuesta.status_code == 409
    assert "no es compatible" in respuesta.text

    # Sin modelo tecnico: circuito explicito, segun la marca de la Variante.
    sin_modelo = _crear(admin, marca="Samsung", modelo="Galaxy sin catalogar")
    assert "otra marca" in _trabajo(admin, sin_modelo, bateria["id"]).text
    orden = f.ok(_trabajo(admin, sin_modelo, multimarca["id"]))
    assert f.detalle(orden, "DET-001")["origen_precio"] == "PENDIENTE"


def test_el_trabajo_toma_el_precio_de_la_combinacion(admin):
    f.ok(_cargar(admin))
    bateria = _tipo_de(admin, "CR-001", "APPLE")
    f.ok(
        admin.put(
            f"/api/admin/repair-types/{bateria['id']}/model-prices",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "precios": [
                    {"modelo_equipo_id": IPHONE_13, "precio": "45000"}
                ],
            },
        )
    )
    orden_id = _crear(admin, modelo_tecnico_id=IPHONE_13)
    orden = f.ok(_trabajo(admin, orden_id, bateria["id"]))
    detalle = f.detalle(orden, "DET-001")
    assert (detalle["precio"], detalle["origen_precio"]) == (
        "45000",
        "CATALOGO_MODELO",
    )


def test_el_trabajo_informa_tipo_variante_y_modelo(admin):
    """VAL-32: el trabajo muestra la combinacion que fijo su precio (Tipo,
    Variante y el modelo tecnico de su copia); el equipo, el nombre de su
    modelo tecnico. Sin modelo identificado, el modelo queda vacio."""
    f.ok(_cargar(admin))
    bateria = _tipo_de(admin, "CR-001", "APPLE")
    express = _tipo_de(admin, "CR-001", "APPLE_EXPRESS")
    orden_id = _crear(admin, modelo_tecnico_id=IPHONE_13)
    f.ok(_trabajo(admin, orden_id, bateria["id"]))
    orden = f.ok(_trabajo(admin, orden_id, express["id"]))
    assert orden["equipo"]["modelo_tecnico_nombre"] == "Apple iPhone 13"
    combinaciones = [
        (
            d["tipo_nombre"],
            d["variante_nombre"],
            d["modelo_equipo_id"],
            d["modelo_equipo_nombre"],
        )
        for d in orden["reparaciones_detail"]
    ]
    assert combinaciones == [
        ("Cambio de batería", "Apple", IPHONE_13, "Apple iPhone 13"),
        ("Cambio de batería", "Apple-express", IPHONE_13, "Apple iPhone 13"),
    ]
    # Sin modelo identificado: se admite por marca y el modelo queda vacio.
    manual = _crear(admin, marca="Apple", modelo="iPhone Sin Catalogo")
    orden = f.ok(_trabajo(admin, manual, bateria["id"]))
    assert orden["equipo"]["modelo_tecnico_nombre"] is None
    (detalle,) = orden["reparaciones_detail"]
    assert (detalle["variante_nombre"], detalle["modelo_equipo_nombre"]) == (
        "Apple",
        None,
    )


def test_lo_registrado_no_cambia_al_excluir_un_modelo(admin):
    f.ok(_cargar(admin))
    bateria = _tipo_de(admin, "CR-001", "APPLE")
    orden_id = _crear(admin, modelo_tecnico_id=IPHONE_13)
    f.ok(_trabajo(admin, orden_id, bateria["id"]))
    f.ok(
        admin.put(
            f"/api/admin/repair-types/{bateria['id']}/compatible-models",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "cambios": [{"modelo_equipo_id": IPHONE_13, "activo": False}],
            },
        )
    )
    orden = f.ok(admin.get(f"/api/orders/{orden_id}"))
    detalle = f.detalle(orden, "DET-001")
    assert detalle["tipo_reparacion_id"] == bateria["id"]
    assert detalle["nombre_trabajo"] == "Cambio de batería · Apple"
    assert _trabajo(admin, orden_id, bateria["id"]).status_code == 409


# --- Configuracion -----------------------------------------------------------


def test_tipos_variantes_y_compatibilidades_auditadas(admin, base):
    f.ok(_cargar(admin))
    nueva = f.ok(
        admin.post(
            "/api/admin/repair-classes",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": "Conector de audio",
            },
        )
    )
    assert nueva["id"] == "CR-018"
    assert "Ya existe el Tipo CR-018" in f.conflicto(
        admin.post(
            "/api/admin/repair-classes",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": "conector  de AUDIO",
            },
        )
    )
    tipo = f.ok(
        admin.post(
            "/api/admin/repair-classes/CR-018/variants",
            json={"usuario_id": f.ADMINISTRADOR, "variante_id": "APPLE"},
        )
    )
    assert tipo["clase_id"] == "CR-018"
    assert tipo["modelos_compatibles"] == []
    assert "ya tiene la variante" in f.conflicto(
        admin.post(
            "/api/admin/repair-classes/CR-018/variants",
            json={"usuario_id": f.ADMINISTRADOR, "variante_id": "APPLE"},
        )
    )
    modelo = f.ok(
        admin.post(
            "/api/admin/device-models",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "marca": "Samsung",
                "modelo": "Galaxy A35",
            },
        )
    )
    ruta = f"/api/admin/repair-types/{tipo['id']}/compatible-models"
    # La variante Apple no admite un Samsung: no se guarda nada.
    assert "no corresponde" in f.conflicto(
        admin.put(
            ruta,
            json={
                "usuario_id": f.ADMINISTRADOR,
                "cambios": [
                    {"modelo_equipo_id": IPHONE_13, "activo": True},
                    {"modelo_equipo_id": modelo["id"], "activo": True},
                ],
            },
        )
    )
    resultado = f.ok(
        admin.put(
            ruta,
            json={
                "usuario_id": f.ADMINISTRADOR,
                "cambios": [{"modelo_equipo_id": IPHONE_13, "activo": True}],
            },
        )
    )
    assert resultado["tipo"]["modelos_compatibles"] == [IPHONE_13]
    f.ok(
        admin.put(
            ruta,
            json={
                "usuario_id": f.ADMINISTRADOR,
                "cambios": [{"modelo_equipo_id": IPHONE_13, "activo": False}],
            },
        )
    )
    cambios = f.ok(
        admin.get(
            "/api/admin/config-changes",
            params={
                "entidad": "COMPATIBILIDAD_REPARACION",
                "clave": f"{tipo['id']}/{IPHONE_13}",
            },
        )
    )
    assert [(c["valor_anterior"], c["valor_nuevo"]) for c in cambios] == [
        (None, "true"),
        ("true", "false"),
    ]
    vista = f.ok(admin.get("/api/admin/repair-catalog"))
    assert [v["id"] for v in vista["variantes"]] == [
        "APPLE",
        "APPLE_EXPRESS",
        "MULTIMARCA",
    ]
    (fila,) = [
        c
        for c in vista["compatibilidades"]
        if c["tipo_reparacion_id"] == tipo["id"]
    ]
    assert (fila["activo"], fila["origen"]) == (False, "MANUAL")
    # Solo quien edita Tipos de reparacion.
    respuesta = admin.put(
        ruta,
        json={
            "usuario_id": f.RECEPCION,
            "cambios": [{"modelo_equipo_id": IPHONE_13, "activo": True}],
        },
    )
    assert respuesta.status_code in (403, 409), respuesta.text

    # Un Tipo + Variante sin historial se elimina con sus compatibilidades.
    f.ok(
        admin.delete(
            f"/api/admin/catalog-items/repair-types/{tipo['id']}",
            params={"usuario_id": f.ADMINISTRADOR},
        )
    )
    assert _sql(
        base,
        "select count(*) from rma.tipo_reparacion where codigo = %s",
        (tipo["id"],),
    ) == [(0,)]


def test_un_tipo_desactivado_no_ofrece_sus_variantes(admin):
    f.ok(_cargar(admin))
    bateria = _tipo_de(admin, "CR-001", "APPLE")
    f.ok(
        admin.put(
            "/api/admin/repair-classes/CR-001",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": "Cambio de batería",
                "activo": False,
            },
        )
    )
    orden_id = _crear(admin, modelo_tecnico_id=IPHONE_13)
    respuesta = _trabajo(admin, orden_id, bateria["id"])
    assert "no esta activo" in f.conflicto(respuesta)


def test_una_variante_no_lleva_precio_de_un_modelo_de_otra_marca(admin):
    f.ok(_cargar(admin))
    multimarca = _tipo_de(admin, "CR-001", "MULTIMARCA")
    respuesta = admin.put(
        f"/api/admin/repair-types/{multimarca['id']}/model-prices",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "precios": [{"modelo_equipo_id": IPHONE_13, "precio": "1000"}],
        },
    )
    assert "es de otra marca" in f.conflicto(respuesta)


# --- Reutilizar Tipos existentes (DEC-AJ-38) ---------------------------------


def _tipo_anterior(admin, codigo="TR-910"):
    f.ok(
        admin.post(
            "/api/admin/repair-types",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "codigo": codigo,
                "nombre": "Cambio de batería (anterior)",
                "precio": "1",
                "puntaje": 7,
                "precio_por_modelo": True,
            },
        )
    )
    f.ok(
        admin.put(
            f"/api/admin/repair-types/{codigo}/model-prices",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "precios": [
                    {"modelo_equipo_id": IPHONE_13, "precio": "50000"},
                    {"modelo_equipo_id": IPHONE_16E, "precio": "55000"},
                ],
            },
        )
    )
    return codigo


def test_un_tipo_existente_se_reutiliza_con_su_configuracion(admin, base):
    anterior = _tipo_anterior(admin)
    orden_id = _crear(admin, modelo_tecnico_id=IPHONE_16E)
    f.ok(_trabajo(admin, orden_id, anterior))
    vinculos = [{"clase": "CR-001", "variante": "APPLE", "tipo": anterior}]
    plan = carga.construir_plan(carga.leer(), vinculos)
    previa = f.ok(_cargar(admin, aplicar=False, plan=plan))
    assert previa["errores"] == []
    assert previa["tipos_variante"] == {
        "nuevas": 21,
        "existentes": 0,
        "vinculadas": 1,
    }
    (vista,) = previa["vinculos"]
    assert (vista["tipo"], vista["combinacion"], vista["precios_modelo"]) == (
        anterior,
        "CR-001/APPLE",
        2,
    )
    assert vista["referencias"]["detalle_version"] == 1
    f.ok(_cargar(admin, plan=plan))
    tipo = _tipo_de(admin, "CR-001", "APPLE")
    # El mismo Tipo, con su nombre, precios y puntaje; no se crea otro.
    assert tipo["id"] == anterior
    assert tipo["nombre"] == "Cambio de batería (anterior)"
    assert tipo["puntaje"] == 7
    assert tipo["precios_modelo"] == {IPHONE_13: "50000", IPHONE_16E: "55000"}
    assert len(tipo["modelos_compatibles"]) == 27
    assert _sql(
        base,
        "select count(*) from rma.tipo_reparacion "
        "where clase_reparacion_id is not null",
    ) == [(22,)]
    # El trabajo registrado no cambia; el modelo fuera de los 27 ya no lo
    # ofrece para trabajos nuevos.
    orden = f.ok(admin.get(f"/api/orders/{orden_id}"))
    assert f.detalle(orden, "DET-001")["tipo_reparacion_id"] == anterior
    assert _trabajo(admin, orden_id, anterior).status_code == 409
    # Otra vez: sin cambios.
    assert f.ok(_cargar(admin, plan=plan))["aplicada"] is False


def test_un_vinculo_invalido_no_aplica_nada(admin, base):
    anterior = _tipo_anterior(admin)
    plan = carga.construir_plan(
        carga.leer(),
        [
            {"clase": "CR-001", "variante": "APPLE", "tipo": anterior},
            {"clase": "CR-002", "variante": "APPLE", "tipo": anterior},
            {"clase": "CR-003", "variante": "APPLE", "tipo": "TR-999"},
        ],
    )
    previa = f.ok(_cargar(admin, aplicar=False, plan=plan))
    assert any("se vincula a otra" in e for e in previa["errores"])
    assert any("TR-999" in e for e in previa["errores"])
    assert "no se aplico nada" in f.conflicto(
        _cargar(admin, plan=plan), "CARGA_CON_ERRORES"
    )
    assert _sql(base, "select count(*) from rma.clase_reparacion") == [(0,)]
