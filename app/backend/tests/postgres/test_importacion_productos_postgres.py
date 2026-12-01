"""Importacion del catalogo normalizado sobre PostgreSQL (DEC-AJ-55).

Vista previa de solo lectura, importacion todo o nada con la huella
autorizada, idempotencia y auditoria. Datos ficticios.
"""

import pytest

pytest.importorskip("psycopg_pool")

from app.application.importacion_productos import (  # noqa: E402
    ImportacionRechazada,
    importar,
    vista_previa,
)
from scripts.catalogo_productos import reglas  # noqa: E402
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402
from tests.postgres.test_requisitos_pieza_postgres import (  # noqa: E402
    IPHONE_8,
    IPHONE_11,
    admin,
    api,
    armar,
    base,
    corpus,
    plantilla,
)

__all__ = ["admin", "api", "armar", "base", "corpus", "plantilla"]

FILAS = [
    {
        "descripcion_original": "BAT IP8 AMPS (ficticio)",
        "clase": "REPUESTO",
        "categoria": "Baterías",
        "nombre": "Batería iPhone 8",
        "marca_fabricante": "Ampsentrix",
        "marca_equipo": "Apple",
        "modelos": IPHONE_8,
        "cantidad": "12",
    },
    {
        "descripcion_original": "BAT IP11 (ficticio)",
        "clase": "REPUESTO",
        "categoria": "Baterías",
        "nombre": "Batería iPhone 11",
        "marca_equipo": "Apple",
        "modelos": IPHONE_11,
        "modelos_pendientes": IPHONE_8,
    },
    {
        "descripcion_original": "ADH B7000 (ficticio)",
        "clase": "INSUMO",
        "categoria": "Adhesivos",
        "nombre": "Adhesivo B-7000",
        "unidad": "ml",
    },
    {
        "descripcion_original": "ESTACION 858D (ficticio)",
        "clase": "HERRAMIENTA",
        "categoria": "Soldadura",
        "subcategoria": "Aire caliente",
        "nombre": "Estación 858D",
    },
]


def test_vista_previa_importacion_e_idempotencia(admin, base):
    app, _ = admin
    contexto = app.state.contexto
    antes = _sql(base, "select count(*) from rma.insumo")[0][0]

    plan = vista_previa(contexto, filas=FILAS, reglas=reglas())
    assert plan.conteos()["nuevos"] == 4
    assert len(plan.categorias_a_crear) == 4  # 3 categorias y 1 subcategoria
    assert plan.marcas_a_crear == ["Ampsentrix"]
    # La vista previa no escribe nada.
    assert _sql(base, "select count(*) from rma.insumo")[0][0] == antes

    with pytest.raises(ImportacionRechazada, match="huella"):
        importar(
            contexto,
            usuario_id=f.ADMINISTRADOR,
            filas=FILAS,
            reglas=reglas(),
            huella="0" * 64,
        )
    assert _sql(base, "select count(*) from rma.insumo")[0][0] == antes

    resultado = importar(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        filas=FILAS,
        reglas=reglas(),
        huella=plan.huella,
    )
    assert len(resultado["creados"]["productos"]) == 4
    assert _sql(
        base,
        """
        select i.nombre, i.clase, c.nombre, c.clase, i.heredado
          from rma.insumo i
          join rma.categoria_insumo c on c.id = i.categoria_id
         where i.clave = any(%s) order by i.nombre
        """,
        (resultado["creados"]["productos"],),
    ) == [
        ("Adhesivo B-7000", "INSUMO", "Adhesivos", "INSUMO", False),
        ("Batería iPhone 11", "REPUESTO", "Baterías", "REPUESTO", False),
        ("Batería iPhone 8", "REPUESTO", "Baterías", "REPUESTO", False),
        (
            "Estación 858D",
            "HERRAMIENTA",
            "Aire caliente",
            "HERRAMIENTA",
            False,
        ),
    ]
    assert _sql(
        base,
        """
        select m.codigo, x.estado from rma.insumo_compatibilidad x
          join rma.insumo i on i.id = x.insumo_id
          join rma.modelo_equipo m on m.id = x.modelo_equipo_id
         where i.nombre = 'Batería iPhone 11' order by m.codigo
        """,
    ) == [(IPHONE_8, "PENDIENTE"), (IPHONE_11, "APROBADA")]
    # Las compras no se importan: sin stock ni movimientos.
    creados = resultado["creados"]["productos"]
    assert _sql(
        base,
        "select coalesce(sum(stock_fisico), 0) from rma.insumo "
        "where clave = any(%s)",
        (creados,),
    ) == [(0,)]
    assert _sql(
        base,
        "select count(*) from rma.movimiento_inventario m "
        "join rma.insumo i on i.id = m.insumo_id where i.clave = any(%s)",
        (creados,),
    ) == [(0,)]
    # Auditado como cualquier alta.
    assert (
        _sql(
            base,
            "select count(*) from rma.cambio_configuracion "
            "where entidad = 'INSUMO' and campo = 'clase'",
        )[0][0]
        >= 2
    )

    # Repetida: nada nuevo y nada cambia.
    repetida = vista_previa(contexto, filas=FILAS, reglas=reglas())
    assert repetida.conteos()["nuevos"] == 0
    assert repetida.conteos()["ya_existen"] == 4
    segunda = importar(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        filas=FILAS,
        reglas=reglas(),
        huella=repetida.huella,
    )
    assert segunda["creados"] == {
        "renombradas": [],
        "categorias": [],
        "marcas": [],
        "productos": [],
        "actualizados": [],
    }
