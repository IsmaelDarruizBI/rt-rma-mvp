"""Cierre del catalogo sobre PostgreSQL: tabla maestra con SKU, categorias
base «Batería» / «Batería autoprogramable» y saldos iniciales como INGRESO
auditados, con huella e idempotentes. Datos ficticios.
"""

from decimal import Decimal

import pytest

pytest.importorskip("psycopg_pool")

from app.application.importacion_productos import (  # noqa: E402
    ImportacionRechazada,
    importar,
    registrar_saldos,
    vista_previa,
    vista_previa_saldos,
)
from scripts.catalogo_productos import categorias_base, reglas  # noqa: E402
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

FECHA = "2026-11-30"


def _fila(sku, original, **datos):
    return {
        "sku_original": sku,
        "nombre_original": original,
        "clase": "REPUESTO",
        "marca_equipo": "Apple",
        "fecha_inventario": "30/11/2026",
        "estado_validacion": "VALIDADO",
        **datos,
    }


FILAS = [
    _fila(
        "TST-BAT-8",
        "BATERIA IP8 BEEWAN (ficticio)",
        categoria="Batería",
        nombre="Batería iPhone 8",
        marca_fabricante="BEEWAN",
        modelos=IPHONE_8,
        cantidad_inicial="6",
    ),
    _fila(
        "TST-BAT-8-AP",
        "BATERIA IP8 AUTOPROGRAMABLE JCID (ficticio)",
        categoria="Batería autoprogramable",
        nombre="Batería iPhone 8",
        marca_fabricante="JCID",
        modelos=IPHONE_8,
        cantidad_inicial="2",
    ),
    _fila(
        "TST-BAT-11",
        "BATERIA IP11 (ficticio)",
        categoria="Batería",
        nombre="Batería iPhone 11",
        modelos=IPHONE_11,
        cantidad_inicial="0",
    ),
    _fila(
        "TST-SRV-1",
        "CAMBIO DE BATERIA (ficticio)",
        clase="SERVICIO",
        cantidad_inicial="1",
    ),
]


def _contar(base, sql, *params):
    return _sql(base, sql, params or None)[0][0]


def test_tabla_maestra_y_saldos_iniciales(admin, base):
    app, _ = admin
    contexto = app.state.contexto
    base_cat = categorias_base()

    # Antes de cargar el catalogo, los saldos no tienen producto.
    antes = vista_previa_saldos(
        contexto, filas=FILAS, reglas=reglas(), categorias_base=base_cat
    )
    assert antes["conteos"] == {"SIN_PRODUCTO": 3}

    plan = vista_previa(
        contexto, filas=FILAS, reglas=reglas(), categorias_base=base_cat
    )
    conteos = plan.conteos()
    assert conteos["nuevos"] == 3 and conteos["servicios_excluidos"] == 1
    importar(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        filas=FILAS,
        reglas=reglas(),
        categorias_base=base_cat,
        huella=plan.huella,
    )
    # El SKU original es el codigo; dos categorias de Repuestos distintas.
    assert _sql(
        base,
        """
        select i.codigo, c.nombre, c.clase, fab.nombre, i.stock_fisico
          from rma.insumo i
          join rma.categoria_insumo c on c.id = i.categoria_id
          left join rma.fabricante_repuesto fab on fab.id = i.fabricante_id
         where i.codigo like 'TST-%%' order by i.codigo
        """,
    ) == [
        ("TST-BAT-11", "Batería", "REPUESTO", None, Decimal(0)),
        ("TST-BAT-8", "Batería", "REPUESTO", "BEEWAN", Decimal(0)),
        (
            "TST-BAT-8-AP",
            "Batería autoprogramable",
            "REPUESTO",
            "JCID",
            Decimal(0),
        ),
    ]
    # El servicio no es inventario fisico: no se importo.
    assert (
        _contar(
            base, "select count(*) from rma.insumo where codigo = 'TST-SRV-1'"
        )
        == 0
    )

    saldos = vista_previa_saldos(
        contexto, filas=FILAS, reglas=reglas(), categorias_base=base_cat
    )
    assert saldos["conteos"] == {"CERO": 1, "REGISTRAR": 2}
    with pytest.raises(ImportacionRechazada, match="huella"):
        registrar_saldos(
            contexto,
            usuario_id=f.ADMINISTRADOR,
            filas=FILAS,
            reglas=reglas(),
            categorias_base=base_cat,
            huella="0" * 64,
        )
    assert (
        _contar(
            base,
            "select count(*) from rma.movimiento_inventario "
            "where referencia = %s",
            f"INV-INICIAL-{FECHA}",
        )
        == 0
    )

    resultado = registrar_saldos(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        filas=FILAS,
        reglas=reglas(),
        categorias_base=base_cat,
        huella=saldos["huella"],
    )
    assert len(resultado["registrados"]) == 2
    # Un INGRESO auditado por producto, con la referencia del inventario;
    # el stock es el declarado (nunca las compras).
    assert _sql(
        base,
        """
        select i.codigo, m.tipo, m.cantidad, m.usuario_id is not null,
               i.stock_fisico
          from rma.movimiento_inventario m
          join rma.insumo i on i.id = m.insumo_id
         where m.referencia = %s order by i.codigo
        """,
        (f"INV-INICIAL-{FECHA}",),
    ) == [
        ("TST-BAT-8", "INGRESO", Decimal(6), True, Decimal(6)),
        ("TST-BAT-8-AP", "INGRESO", Decimal(2), True, Decimal(2)),
    ]

    # Repetido: ya registrado, no se duplica.
    repetido = vista_previa_saldos(
        contexto, filas=FILAS, reglas=reglas(), categorias_base=base_cat
    )
    assert repetido["conteos"] == {"CERO": 1, "YA_REGISTRADO": 2}
    otra_vez = registrar_saldos(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        filas=FILAS,
        reglas=reglas(),
        categorias_base=base_cat,
        huella=repetido["huella"],
    )
    assert otra_vez["registrados"] == []
    assert (
        _contar(
            base,
            "select count(*) from rma.movimiento_inventario "
            "where referencia = %s",
            f"INV-INICIAL-{FECHA}",
        )
        == 2
    )


def test_la_heredada_baterias_se_renombra_sin_romper_referencias(admin, base):
    app, cliente = admin
    contexto = app.state.contexto
    heredada = f.categoria_repuesto(cliente, nombre="Baterías")
    producto = f.ok(
        cliente.post(
            "/api/admin/supplies",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "nombre": "Batería heredada (ficticio)",
                "unidad": "unidad",
                "categoria_id": heredada,
            },
        )
    )["id"]
    filas = [FILAS[0]]
    plan = vista_previa(
        contexto,
        filas=filas,
        reglas=reglas(),
        categorias_base=categorias_base(),
    )
    assert [c["id"] for c in plan.categorias_a_renombrar] == [heredada]
    resultado = importar(
        contexto,
        usuario_id=f.ADMINISTRADOR,
        filas=filas,
        reglas=reglas(),
        categorias_base=categorias_base(),
        huella=plan.huella,
    )
    assert resultado["creados"]["renombradas"] == [heredada]
    # Mismo ID: el producto heredado y el nuevo quedan en «Batería».
    assert _sql(
        base,
        """
        select i.clave, c.codigo, c.nombre from rma.insumo i
          join rma.categoria_insumo c on c.id = i.categoria_id
         where i.clave = %s or i.codigo = 'TST-BAT-8' order by i.clave
        """,
        (producto,),
    ) == sorted(
        [(producto, heredada, "Batería")]
        + [
            (
                _sql(
                    base,
                    "select clave from rma.insumo where codigo = 'TST-BAT-8'",
                )[0][0],
                heredada,
                "Batería",
            )
        ]
    )
    assert (
        _contar(
            base,
            "select count(*) from rma.categoria_insumo "
            "where nombre in ('Batería', 'Baterías') and padre_id is null",
        )
        == 1
    )
