"""Cierre del catalogo: tabla maestra (SKU y nombre originales), categorias
base «Batería» / «Batería autoprogramable», servicios excluidos, estado de
validacion, posibles duplicados, saldos iniciales y conciliacion con las
compras.

Datos ficticios: no son los archivos del negocio (que no se recibieron).
"""

import json
from decimal import Decimal
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from app.application.conciliacion_catalogo import conciliar, escribir_excel
from app.application.importacion_productos import (
    leer_categorias_base,
    leer_reglas,
    planificar,
    planificar_saldos,
)
from app.domain.models import (
    CategoriaInsumo,
    ClaseProducto,
    FabricanteRepuesto,
    Insumo,
    ModeloEquipo,
)
from app.domain.models.enums import TipoMovimientoInsumo
from scripts import carga_entorno
from scripts.catalogo_productos import (
    CATEGORIAS_BASE,
    REGLAS,
    leer_archivo,
    leer_compras,
)

MODELOS = [
    ModeloEquipo(id="MOD-0001", marca="Apple", modelo="iPhone 11"),
    ModeloEquipo(id="MOD-0002", marca="Apple", modelo="iPhone 12"),
    ModeloEquipo(id="MOD-0003", marca="Samsung", modelo="Galaxy A13"),
    ModeloEquipo(id="MOD-0004", marca="Samsung", modelo="Galaxy A23"),
]
BATERIA = CategoriaInsumo(id="CAT-001", nombre="Batería")
FABRICANTES = [
    FabricanteRepuesto(id="FAB-001", nombre="BEEWAN"),
    FabricanteRepuesto(id="FAB-002", nombre="JCID"),
]
BASE = leer_categorias_base(
    json.loads(CATEGORIAS_BASE.read_text(encoding="utf-8"))
)


def _fila(sku, original, **datos) -> dict:
    return {
        "sku_original": sku,
        "nombre_original": original,
        "clase": "REPUESTO",
        "categoria": "Batería",
        "marca_equipo": "Apple",
        "estado_validacion": "VALIDADO",
        **datos,
    }


def _plan(filas, productos=(), categorias=(BATERIA,)):
    return planificar(
        filas,
        productos=list(productos),
        categorias=list(categorias),
        fabricantes=FABRICANTES,
        modelos=MODELOS,
        reglas=leer_reglas(json.loads(REGLAS.read_text(encoding="utf-8"))),
        categorias_base=BASE,
    )


def test_las_categorias_base_estan_versionadas():
    assert {(c.clase, c.nombre) for c in BASE} == {
        ("REPUESTO", "Batería"),
        ("REPUESTO", "Batería autoprogramable"),
    }


def test_bateria_y_bateria_autoprogramable_son_categorias_distintas():
    plan = _plan(
        [
            _fila(
                "SKU-1",
                "BATERIA IPHONE 11 BEEWAN",
                nombre="Batería iPhone 11",
                marca_fabricante="BEEWAN",
                modelos="iPhone 11",
            ),
            _fila(
                "SKU-2",
                "BATERIA IPHONE 11 AUTOPROGRAMABLE JCID",
                categoria="Batería autoprogramable",
                nombre="Batería iPhone 11",
                marca_fabricante="JCID",
                modelos="iPhone 11",
            ),
            # «Autoprogramable» como caracteristica de «Batería»: mal
            # clasificada.
            _fila(
                "SKU-3",
                "BATERIA IPHONE 12 JCID",
                nombre="Batería iPhone 12",
                caracteristicas="Autoprogramable",
                marca_fabricante="JCID",
                modelos="iPhone 12",
            ),
            _fila(
                "SKU-4",
                "BAT AUTOPROGRAMABLE IP12",
                nombre="Batería iPhone 12 autoprogramable",
                modelos="iPhone 12",
            ),
        ]
    )
    decisiones = [(f.sku, f.decision) for f in plan.filas]
    assert decisiones == [
        ("SKU-1", "NUEVO"),
        ("SKU-2", "NUEVO"),
        ("SKU-3", "RECHAZADO"),
        ("SKU-4", "RECHAZADO"),
    ]
    assert "Clasificacion incorrecta" in plan.filas[2].motivo
    # La categoria base que falta se crea (la otra ya existe: CAT-001).
    assert plan.categorias_a_crear == [
        {
            "ref": "NUEVA-1",
            "clase": "REPUESTO",
            "nombre": "Batería autoprogramable",
            "padre": None,
        }
    ]
    uno, dos = plan.filas[0].producto, plan.filas[1].producto
    assert uno["categoria"] == "CAT-001" and dos["categoria"] == "NUEVA-1"
    # La marca del fabricante es independiente de la categoria.
    assert (uno["fabricante"], dos["fabricante"]) == ("FAB-001", "FAB-002")
    # El SKU es el codigo; sin «nombre», el nombre original.
    assert uno["codigo"] == "SKU-1"
    # Mismo nombre en otra categoria: no se fusiona, se informa.
    assert plan.nombres_parecidos == [
        {
            "nombre": "bateria iphone 11",
            "filas": [2, 3],
            "skus": ["SKU-1", "SKU-2"],
        }
    ]


def test_sin_categorias_creadas_se_crean_las_dos_base():
    plan = _plan([], categorias=())
    assert {c["nombre"] for c in plan.categorias_a_crear} == {
        "Batería",
        "Batería autoprogramable",
    }


def test_servicios_revision_skus_y_duplicados():
    existente = Insumo(
        id="INS-050",
        codigo="SKU-50",
        nombre="Batería iPhone 12",
        stock_fisico=Decimal(0),
        categoria_id="CAT-001",
        fabricante_id="FAB-001",
    )
    plan = _plan(
        [
            _fila(
                "SRV-1", "CAMBIO DE BATERIA (mano de obra)", clase="SERVICIO"
            ),
            _fila("SKU-1", "BAT IP11", estado_validacion="EN REVISION"),
            _fila("SKU-2", "Bateria iPhone 11 X"),
            _fila("sku-2", "otra escritura con el mismo SKU"),
            _fila("SKU-3", "bateria iphone 11 x"),  # mismos datos, otro SKU
            _fila(
                "SKU-50",
                "BAT IP12 BEEWAN",
                nombre="Batería iPhone 12",
                marca_fabricante="BEEWAN",
            ),
            _fila(
                "SKU-50B",
                "BAT IP12",
                nombre="Batería iPhone 12",
                marca_fabricante="BEEWAN",
            ),
            _fila("SKU-50", "OTRO PRODUCTO CON ESE SKU", categoria="Módulo"),
            _fila("SKU-6", "BAT IP11 PLUS", cantidad_inicial="x"),
            _fila("SKU-7", "BAT IP11 MINI", cantidad_inicial="3"),
            _fila(
                "SKU-8",
                "BAT IP11 PRO",
                cantidad_inicial="4",
                fecha_inventario="30/11/2026",
            ),
        ],
        productos=(existente,),
    )
    assert [f.decision for f in plan.filas] == [
        "EXCLUIDO_SERVICIO",
        "PENDIENTE_REVISION",
        "NUEVO",
        "DUPLICADO",  # SKU repetido
        "POSIBLE_DUPLICADO",  # misma identidad, otro SKU
        "YA_EXISTE",  # mismo SKU y misma identidad
        "POSIBLE_DUPLICADO",  # identidad de INS-050 con otro SKU
        "DUPLICADO",  # el SKU-50 ya se uso en el archivo
        "RECHAZADO",  # cantidad invalida
        "RECHAZADO",  # cantidad sin fecha
        "NUEVO",
    ]
    assert plan.filas[5].existente == "INS-050"
    assert plan.filas[10].producto["fecha_inventario"] == "2026-11-30"
    assert plan.filas[10].producto["cantidad_inicial"] == "4"
    conteos = plan.conteos()
    assert conteos["servicios_excluidos"] == 1
    assert conteos["pendientes_de_revision"] == 1
    assert conteos["posibles_duplicados"] == 2
    revisar = {r["fila"]: r["decision"] for r in plan.json()["para_revisar"]}
    assert (
        revisar[2] == "EXCLUIDO_SERVICIO"
        and revisar[3] == "PENDIENTE_REVISION"
    )


def test_un_sku_de_otro_producto_con_otra_clasificacion_va_a_revision():
    existente = Insumo(
        id="INS-050",
        codigo="SKU-50",
        nombre="Módulo Galaxy A13",
        stock_fisico=Decimal(0),
    )
    plan = _plan([_fila("SKU-50", "BAT IP11")], productos=(existente,))
    fila = plan.filas[0]
    assert fila.decision == "PENDIENTE_REVISION"
    assert "INS-050" in fila.motivo


def _producto(id_, sku, stock="0", **datos) -> Insumo:
    return Insumo(
        id=id_,
        codigo=sku,
        nombre=f"Batería {sku}",
        stock_fisico=Decimal(stock),
        categoria_id="CAT-001",
        **datos,
    )


def test_saldos_iniciales_nunca_suman_compras_ni_pisan_stock():
    productos = [
        _producto("INS-001", "S1"),
        _producto("INS-002", "S2"),
        _producto("INS-003", "S3", stock="5"),
        _producto("INS-004", "S4"),
        _producto("INS-005", "S5"),
    ]
    movimientos = [
        SimpleNamespace(
            insumo_id="INS-002",
            tipo=TipoMovimientoInsumo.INGRESO,
            referencia="INV-INICIAL-2026-11-30",
        ),
        SimpleNamespace(
            insumo_id="INS-004",
            tipo=TipoMovimientoInsumo.AJUSTE_NEGATIVO,
            referencia=None,
        ),
    ]
    filas = [
        _fila(
            f"S{n}",
            f"Batería S{n}",
            nombre=f"Batería S{n}",
            cantidad_inicial=cantidad,
            fecha_inventario="2026-11-30",
            # Las compras del formato anterior se ignoran.
            cantidad="99",
        )
        for n, cantidad in ((1, "7"), (2, "3"), (3, "2"), (4, "1"), (5, "0"))
    ] + [
        _fila(
            "S9",
            "Batería S9 (no cargada)",
            cantidad_inicial="4",
            fecha_inventario="2026-11-30",
        )
    ]
    plan = _plan(filas, productos=productos)
    saldos = planificar_saldos(plan, productos, movimientos)
    acciones = {linea["sku"]: linea["accion"] for linea in saldos["lineas"]}
    assert acciones == {
        "S1": "REGISTRAR",
        "S2": "YA_REGISTRADO",
        "S3": "CONCILIAR",  # tiene stock
        "S4": "CONCILIAR",  # tiene movimientos
        "S5": "CERO",
        "S9": "SIN_PRODUCTO",  # el catalogo no esta cargado
    }
    registrar = next(x for x in saldos["lineas"] if x["sku"] == "S1")
    assert registrar["declarada"] == "7"  # nunca las 99 compradas
    assert registrar["referencia"] == "INV-INICIAL-2026-11-30"
    conciliar_ = next(x for x in saldos["lineas"] if x["sku"] == "S3")
    assert (conciliar_["declarada"], conciliar_["actual"]) == ("2", "5")
    # La huella depende del estado: otro stock, otra huella.
    otro = planificar_saldos(
        plan,
        [
            *productos[:2],
            _producto("INS-003", "S3", stock="2"),
            *productos[3:],
        ],
        movimientos,
    )
    assert otro["huella"] != saldos["huella"]


def test_conciliacion_con_compras_y_excel(tmp_path):
    maestra = [
        _fila(
            "SKU-1",
            "BAT IP11 BEEWAN",
            marca_fabricante="BEEWAN",
            modelos="iPhone 11",
            cantidad_inicial="3",
            fecha_inventario="2026-11-30",
        ),
        _fila(
            "SKU-2",
            "BAT IP12 AUTOPROG JCID",
            categoria="Batería autoprogramable",
            marca_fabricante="JCID",
            modelos="iPhone 12",
            cantidad_inicial="2",
            fecha_inventario="2026-11-30",
        ),
        _fila(
            "SKU-3",
            "MODULO A13",
            categoria="Módulo",
            marca_equipo="Samsung",
            modelos="Galaxy A13; Galaxy A23",
            cantidad_inicial="1",
            fecha_inventario="2026-11-30",
        ),
        _fila("SKU-4", "BAT IP12 X", caracteristicas="autoprogramable"),
        _fila("SRV-1", "CAMBIO DE MODULO", clase="SERVICIO"),
        _fila(
            "SKU-5", "FLEX IPHONE 99", categoria="Flex", modelos="iPhone 99"
        ),
    ]
    compras = [
        {
            "sku": "SKU-1",
            "descripcion": "BATERIA IP11",
            "cantidad": "10",
            "fecha": "2026-05-01",
        },
        {
            "sku": "SKU-1",
            "descripcion": "BATERIA IP11",
            "cantidad": "5",
            "fecha": "2026-08-01",
        },
        {
            "sku": "SKU-9",
            "descripcion": "PANTALLA IP13",
            "cantidad": "2",
            "fecha": "2026-06-01",
        },
        {
            "sku": "",
            "descripcion": "TORNILLOS VARIOS",
            "cantidad": "?",
            "fecha": "",
        },
    ]
    plan = _plan(maestra)
    resultado = conciliar(maestra, compras, plan)
    resumen = resultado["resumen"]
    assert resumen["filas_tabla_maestra"] == 6
    assert resumen["listos_para_importar"] == 4  # SKU-1, 2, 3 y 5
    assert resumen["servicios_excluidos"] == 1
    assert resumen["mal_clasificados"] == 1
    assert [x["sku_original"] for x in resultado["en_ambos"]] == ["SKU-1"]
    assert resultado["en_ambos"][0]["compras_cantidad"] == "15"
    assert {x["sku"] for x in resultado["solo_compras"]} == {"SKU-9", ""}
    assert "SKU-1" not in {
        x["sku_original"] for x in resultado["solo_inventario"]
    }
    assert "SRV-1" not in {
        x["sku_original"] for x in resultado["solo_inventario"]
    }
    assert [
        x["sku_original"] for x in resultado["modelos_no_reconocidos"]
    ] == ["SKU-5"]
    # Grupo Samsung A13/A23 pendiente hasta aprobarlo.
    assert [
        x["sku_original"] for x in resultado["compatibilidades_pendientes"]
    ] == ["SKU-3"]
    # El saldo de referencia es el declarado (3 + 2 + 1), nunca + compras.
    assert resumen["cantidad_inicial_declarada_importable"] == "6"

    ruta = escribir_excel(resultado, tmp_path / "revision.xlsx")
    libro = load_workbook(ruta)
    assert libro.sheetnames[:4] == [
        "Resumen",
        "Tabla maestra",
        "En ambos",
        "Solo inventario",
    ]
    encabezados = [c.value for c in libro["Tabla maestra"][1]]
    for columna in (
        "SKU original",
        "Nombre original del inventario",
        "Clase",
        "Categoría RMA",
        "Marca fabricante",
        "Marca del equipo",
        "Modelos compatibles",
        "Cantidad inicial",
        "Fecha de inventario",
        "Estado de validación",
    ):
        assert columna in encabezados
    assert libro["Tabla maestra"].max_row == 7
    assert libro["Mal clasificados"]["A2"].value == 5


def test_el_script_lee_la_tabla_maestra_y_exige_las_columnas_de_compras(
    tmp_path,
):
    maestra = tmp_path / "maestra.csv"
    maestra.write_text(
        "sku_original,nombre_original,clase,categoria\n"
        "S1,BAT IP11,REPUESTO,Batería\n",
        encoding="utf-8",
    )
    assert leer_archivo(maestra)[0]["sku_original"] == "S1"
    sin_origen = tmp_path / "sin_origen.csv"
    sin_origen.write_text(
        "clase,categoria\nREPUESTO,Batería\n", encoding="utf-8"
    )
    with pytest.raises(carga_entorno.Rechazo, match="nombre_original"):
        leer_archivo(sin_origen)
    compras = tmp_path / "compras.csv"
    compras.write_text("descripcion,cantidad\nX,1\n", encoding="utf-8")
    with pytest.raises(carga_entorno.Rechazo, match="sku"):
        leer_compras(compras)
    assert ClaseProducto("REPUESTO")


BATERIAS = CategoriaInsumo(id="CAT-009", nombre="Baterías")


def test_la_heredada_baterias_se_renombra_a_bateria_con_el_mismo_id():
    plan = _plan(
        [
            _fila("SKU-1", "BAT IP11", categoria="Baterías"),
            _fila("SKU-2", "BAT IP12", nombre="Batería iPhone 12"),
        ],
        categorias=(BATERIAS,),
    )
    assert plan.categorias_a_renombrar == [
        {"id": "CAT-009", "de": "Baterías", "a": "Batería", "activo": True}
    ]
    # Ninguna fila crea una «Batería» nueva: las dos van a CAT-009.
    assert {f.producto["categoria"] for f in plan.filas} == {"CAT-009"}
    assert [c["nombre"] for c in plan.categorias_a_crear] == [
        "Batería autoprogramable"
    ]
    assert plan.categorias_a_unificar == []


def test_si_existen_bateria_y_baterias_se_informa_para_unificar():
    plan = _plan(
        [_fila("SKU-1", "BAT IP11", categoria="Baterías")],
        categorias=(BATERIA, BATERIAS),
    )
    assert plan.categorias_a_renombrar == []
    assert [
        (c["base"], c["heredada"]) for c in plan.categorias_a_unificar
    ] == [("CAT-001", "CAT-009")]
    assert plan.filas[0].producto["categoria"] == "CAT-001"
    resultado = conciliar(
        [_fila("SKU-1", "BAT IP11", categoria="Baterías")], [], plan
    )
    assert resultado["categorias_a_unificar"][0]["categoria_id"] == "CAT-009"


def test_intervencion_manual_y_motivos_de_rechazo(tmp_path):
    maestra = [
        _fila("SKU-1", "BAT IP11"),
        _fila("SKU-2", "BAT IP12", caracteristicas="autoprogramable"),
        _fila("SKU-3", "BAT IP13", cantidad_inicial="x"),
        _fila("SKU-4", "BAT IP14", estado_validacion="DUDOSO"),
        _fila("SKU-5", "FLEX", categoria="Flex", modelos="iPhone 99"),
    ]
    resultado = conciliar(maestra, [], _plan(maestra))
    assert [x["sku_original"] for x in resultado["intervencion_manual"]] == [
        "SKU-2",
        "SKU-3",
        "SKU-4",
        "SKU-5",
    ]
    assert resultado["motivos_de_rechazo"] == {
        "Cantidad inicial invalida": 1,
        "Clasificacion incorrecta": 1,
    }
    libro = load_workbook(escribir_excel(resultado, tmp_path / "r.xlsx"))
    assert "Intervención manual" in libro.sheetnames
    assert "Categorías a unificar" in libro.sheetnames
    valores = [c.value for c in libro["Resumen"]["A"]]
    assert "Motivos de rechazo" in valores
    assert "Clasificacion incorrecta" in valores
