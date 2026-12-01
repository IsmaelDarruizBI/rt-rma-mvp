"""Importacion del catalogo normalizado: el plan (DEC-AJ-55), sin base.

Datos ficticios: no es el archivo del negocio (que todavia no se recibio).
"""

import json

import pytest

from app.application.importacion_productos import leer_reglas, planificar
from app.domain.models import (
    CategoriaInsumo,
    ClaseProducto,
    FabricanteRepuesto,
    Insumo,
    ModeloEquipo,
)
from scripts import carga_entorno
from scripts.catalogo_productos import REGLAS, _contexto

MODELOS = [
    ModeloEquipo(id="MOD-0001", marca="Apple", modelo="iPhone 12"),
    ModeloEquipo(
        id="MOD-0002", marca="Apple", modelo="iPhone 12", variante="Pro"
    ),
    ModeloEquipo(id="MOD-0003", marca="Samsung", modelo="Galaxy A13"),
    ModeloEquipo(id="MOD-0004", marca="Samsung", modelo="Galaxy A13 5G"),
    ModeloEquipo(id="MOD-0005", marca="Samsung", modelo="Galaxy A23"),
]
CATEGORIAS = [CategoriaInsumo(id="CAT-001", nombre="Baterías")]
FABRICANTES = [FabricanteRepuesto(id="FAB-001", nombre="Ampsentrix")]
EXISTENTE = Insumo(
    id="INS-050",
    codigo="INS-050",
    nombre="Batería iPhone 12",
    stock_fisico=0,
    categoria_id="CAT-001",
    fabricante_id="FAB-001",
)


def _fila(**datos) -> dict:
    return {
        "descripcion_original": datos.pop("descripcion_original", "orig"),
        "clase": "REPUESTO",
        "categoria": "Baterías",
        **datos,
    }


def _plan(filas, productos=(EXISTENTE,)):
    return planificar(
        filas,
        productos=list(productos),
        categorias=CATEGORIAS,
        fabricantes=FABRICANTES,
        modelos=MODELOS,
        reglas=leer_reglas(json.loads(REGLAS.read_text(encoding="utf-8"))),
    )


def test_cada_fila_con_su_decision_y_los_conteos():
    plan = _plan(
        [
            _fila(
                descripcion_original="BAT IPH 12 AMPS",
                nombre="Batería iPhone 12",
                marca_fabricante="Ampsentrix",
                marca_equipo="Apple",
                modelos="iPhone 12",
            ),
            _fila(
                descripcion_original="Modulo A13",
                categoria="Módulos",
                nombre="Módulo Galaxy A13",
                marca_equipo="Samsung",
                modelos="Galaxy A13; Galaxy A13 5G; Galaxy A23",
            ),
            _fila(
                descripcion_original="modulo a13 (otra escritura)",
                categoria="modulos",
                nombre="modulo galaxy a13",
                marca_equipo="Samsung",
                modelos="MOD-0003",
            ),
            _fila(
                descripcion_original="Adhesivo B7000",
                clase="INSUMO",
                categoria="Adhesivos",
                nombre="Adhesivo B-7000",
                marca_fabricante="Zhanlida",
                unidad="ml",
                cantidad="10",
                precio="1500",
            ),
            _fila(descripcion_original="X", clase="REPUESTOS", nombre="X"),
            _fila(descripcion_original="Sin cat", categoria="", nombre="Y"),
            _fila(
                descripcion_original="Soldador",
                clase="HERRAMIENTA",
                categoria="Soldadura",
                nombre="Soldador",
                modelos="iPhone 12",
            ),
            _fila(
                descripcion_original="Flex raro",
                nombre="Flex",
                marca_equipo="Apple",
                modelos="iPhone 99",
            ),
        ]
    )
    decisiones = [(f.numero, f.decision) for f in plan.filas]
    assert decisiones == [
        (2, "YA_EXISTE"),
        (3, "NUEVO"),
        (4, "DUPLICADO"),
        (5, "NUEVO"),
        (6, "RECHAZADO"),
        (7, "RECHAZADO"),
        (8, "RECHAZADO"),
        (9, "NUEVO"),
    ]
    conteos = plan.conteos()
    assert conteos["nuevos"] == 3 and conteos["rechazados"] == 3
    assert conteos["duplicados_en_archivo"] == 1 and conteos["ya_existen"] == 1
    assert conteos["con_datos_de_compra_ignorados"] == 1
    # Categorias y marcas a crear, sin inventar: las del archivo.
    assert {(c["clase"], c["nombre"]) for c in plan.categorias_a_crear} == {
        ("REPUESTO", "Módulos"),
        ("INSUMO", "Adhesivos"),
    }
    assert plan.marcas_a_crear == ["Zhanlida"]
    informe = plan.json()
    assert informe["modelos_no_reconocidos"] == {"iPhone 99": 1}
    # La descripcion original se conserva en cada fila del informe.
    assert informe["filas"][0]["descripcion_original"] == "BAT IPH 12 AMPS"


def test_grupo_compartido_pendiente_y_aprobado():
    plan = _plan(
        [
            _fila(
                descripcion_original="Modulo A13/A23",
                categoria="Módulos",
                nombre="Módulo A13 A23",
                marca_equipo="Samsung",
                modelos="Galaxy A13; Galaxy A23",
            ),
            _fila(
                descripcion_original="Tapa 12/12 Pro",
                categoria="Tapas",
                nombre="Tapa iPhone 12 / 12 Pro",
                marca_equipo="Apple",
                modelos="iPhone 12; iPhone 12 Pro",
            ),
        ],
        productos=(),
    )
    samsung, apple = (f.producto for f in plan.filas)
    assert samsung["modelos_compatibles"] == []
    assert samsung["modelos_pendientes"] == ["MOD-0003", "MOD-0005"]
    assert plan.filas[0].grupo_compartido.startswith("Modulo Samsung")
    assert apple["modelos_compatibles"] == ["MOD-0001", "MOD-0002"]
    assert apple["modelos_pendientes"] == []
    assert plan.json()["compatibilidades_pendientes"][0]["fila"] == 2


def test_la_huella_cambia_con_el_archivo_o_la_base():
    filas = [_fila(nombre="Batería iPhone 12 Pro", modelos="iPhone 12 Pro")]
    assert _plan(filas).huella == _plan(filas).huella
    otra = [_fila(nombre="Batería iPhone 12 Pro Max", modelos="iPhone 12 Pro")]
    assert _plan(filas).huella != _plan(otra).huella


def test_el_uat_exige_la_url_exacta_antes_de_conectarse(monkeypatch):
    """01/12/2026: el importador se habilita para el UAT, pero sin la URL
    de la sesion o con la de otro destino se rechaza sin conectarse."""
    monkeypatch.delenv("RMA_CARGA_DATABASE_URL", raising=False)
    with pytest.raises(carga_entorno.Rechazo, match="RMA_CARGA_DATABASE_URL"):
        _contexto("uat")
    monkeypatch.setenv(
        "RMA_CARGA_DATABASE_URL",
        "postgresql://rma_api.otroproyecto:x@aws-0-sa-east-1.pooler.supabase.com:5432/postgres",
    )
    with pytest.raises(carga_entorno.Rechazo, match="usuario"):
        _contexto("uat")


def test_un_entorno_de_solo_lectura_se_rechaza():
    with pytest.raises(carga_entorno.Rechazo, match="solo de lectura"):
        _contexto("uat-lectura")


def test_un_remoto_sin_respaldo_ni_usuario_vinculado_no_se_habilita(
    monkeypatch,
):
    from dataclasses import replace

    entornos = carga_entorno.leer_entornos()
    flojo = replace(
        entornos["uat"],
        nombre="remoto-flojo",
        exige_respaldo=False,
        exige_usuario_vinculado=False,
    )
    monkeypatch.setattr(
        carga_entorno,
        "leer_entornos",
        lambda *a, **k: {**entornos, "remoto-flojo": flojo},
    )
    with pytest.raises(carga_entorno.Rechazo, match="sin respaldo"):
        _contexto("remoto-flojo")


def test_las_reglas_versionadas_tienen_los_grupos_aprobados():
    grupos = {
        g.nombre: g.estado
        for g in leer_reglas(json.loads(REGLAS.read_text(encoding="utf-8")))
    }
    assert grupos["Modulo Motorola G60/G60S/G51/G40 Fusion"] == "PENDIENTE"
    assert grupos["Camara trasera iPhone 13 Pro/13 Pro Max"] == "PENDIENTE"
    assert (
        grupos["Repuestos compartidos iPhone 12 / iPhone 12 Pro"] == "APROBADA"
    )
    assert ClaseProducto("REPUESTO")
