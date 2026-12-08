"""DEC-AJ-74: conciliacion parcial automatica, en el motor.

Lo valido se ajusta; lo dudoso queda en excepcion, con su motivo y sin
ajuste, y no impide el resto. Nunca se lleva a cero un producto cuya
cantidad no se puede determinar, ni se corrige dos veces lo mismo.
"""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from app.services.conciliacion_inventario import (
    BLOQUEANTES,
    ConciliacionPrevia,
    EstadoLinea,
    Excepcion,
    ExclusionVigente,
    IngresoInicial,
    planificar,
    planificar_carga_inicial,
    posibles_coincidencias,
)
from tests.test_conciliacion_inventario import (
    AHORA,
    CORTE,
    ZONA,
    codigos,
    linea,
    plan,
    producto,
    recuento,
    sin_ajuste,
)


def parcial(leido, productos, coexistencias=(), **otros):
    return planificar(
        leido,
        corte=CORTE,
        corte_motivo=None,
        generado_en=CORTE,
        productos=list(productos),
        exclusiones=otros.get("exclusiones", []),
        previas=otros.get("previas", []),
        carga_inicial_sin_registrar=0,
        ahora=AHORA,
        coexistencias=coexistencias,
    )


def ajustes(resultado):
    return {
        x.producto_id: x.diferencia
        for x in resultado.lineas
        if x.estado in ("AJUSTE_POSITIVO", "AJUSTE_NEGATIVO")
    }


# --- Validos y excepciones juntos --------------------------------------------


def test_cada_excepcion_deja_sin_ajustar_solo_lo_suyo():
    productos = [
        producto("OK", 5),
        producto("IGUAL", 3),
        producto("INACTIVO", 4, activo=False),
        producto("LOTE", 4, control="LOTE"),
        producto("RESERVADO", 9, reservado=3),
        producto("DUP", 8),
        producto("AMB1", 6, sku="amb"),
        producto("AMB2", 6, sku="AMB"),
        producto("EXCL", 2),
        producto("MANUAL", 7, posteriores=-3),
    ]
    productos[-1] = replace(productos[-1], ajustes_posteriores=1)
    resultado = parcial(
        recuento(
            ("SKU-OK", 2),
            ("SKU-IGUAL", 3),
            ("SKU-INACTIVO", 1),
            ("SKU-LOTE", 1),
            ("SKU-RESERVADO", 1),
            ("SKU-DUP", 1),
            ("sku-dup", 2),
            ("AMB", 1),
            ("SKU-EXCL", 1),
            ("SKU-MANUAL", 7),
            ("NUEVO", 11),
            ("SRV", 1),
        ),
        productos,
        exclusiones=[
            ExclusionVigente("e1", "srv", "SERVICIO", "Servicio"),
            ExclusionVigente("e2", "SKU-EXCL", "SERVICIO", "Servicio"),
        ],
    )
    assert resultado.aplicable
    assert ajustes(resultado) == {"OK": Decimal(-3)}
    assert linea(resultado, "IGUAL").estado == EstadoLinea.SIN_DIFERENCIA
    for clave in (
        "INACTIVO",
        "LOTE",
        "RESERVADO",
        "DUP",
        "AMB1",
        "AMB2",
        "EXCL",
        "MANUAL",
    ):
        sin_ajuste(resultado, clave)
    assert linea(resultado, "DUP").excepciones == (Excepcion.SKU_DUPLICADO,)
    pendientes = [
        (x.sku_archivo, x.contada)
        for x in resultado.lineas
        if x.estado == "EXCEPCION" and x.producto_id is None
    ]
    # Lo que informo cada fila dudosa, tal como figura.
    assert pendientes == [
        ("SKU-DUP", 1),
        ("sku-dup", 2),
        ("AMB", 1),
        ("NUEVO", 11),
    ]
    assert [x.estado for x in resultado.lineas].count("EXCLUIDA") == 1


@pytest.mark.parametrize("cantidades", [(4, 6), (5, 5), (0, 0)])
def test_un_sku_repetido_nunca_ajusta_ni_lleva_a_cero(cantidades):
    a, b = cantidades
    resultado = parcial(
        recuento(("SKU-A", a), ("SKU-A", b), ("SKU-B", 1)),
        [producto("A", 10), producto("B", 1)],
    )
    x = sin_ajuste(resultado, "A")
    assert (x.contada, x.diferencia, x.cero_por_ausencia) == (
        None,
        None,
        False,
    )


def test_un_sku_ambiguo_no_lleva_a_cero_a_sus_candidatos():
    """Antes, la fila no se asignaba a ninguno y los dos parecian ausentes."""
    resultado = parcial(
        recuento(("abc", 5), ("SKU-B", 1)),
        [
            producto("A1", 5, sku="abc"),
            producto("A2", 5, sku="ABC"),
            producto("B", 1),
        ],
    )
    assert ajustes(resultado) == {}
    for clave in ("A1", "A2"):
        assert not sin_ajuste(resultado, clave).cero_por_ausencia


def test_un_servicio_repetido_sigue_siendo_un_servicio():
    resultado = parcial(
        recuento(("SRV", 1), ("srv", 1), ("SKU-A", 1)),
        [producto("A", 1)],
        exclusiones=[ExclusionVigente("e1", "SRV", "SERVICIO", "Servicio")],
    )
    assert resultado.excepciones == []
    assert [x.estado for x in resultado.lineas].count("EXCLUIDA") == 2


def test_las_generales_siguen_bloqueando_todo():
    previa = ConciliacionPrevia("CONC-0003", CORTE, "b" * 64)
    resultado = plan(
        recuento(("SKU-A", 1), ("NUEVO", 1)),
        [producto("A", 1)],
        previas=[previa],
    )
    assert not resultado.aplicable
    bloqueos = {e.codigo: e.bloqueante for e in resultado.excepciones}
    assert bloqueos == {"CORTE_NO_POSTERIOR": True, "SKU_DESCONOCIDO": False}
    # Ninguna de producto o de fila es general por error.
    assert not BLOQUEANTES & {
        Excepcion.SKU_DESCONOCIDO,
        Excepcion.SKU_DUPLICADO,
        Excepcion.SKU_AMBIGUO,
        Excepcion.EXCLUSION_CON_PRODUCTO,
        Excepcion.FISICO_FINAL_NEGATIVO,
        Excepcion.FISICO_FINAL_BAJO_RESERVADO,
        Excepcion.PRODUCTO_INACTIVO_CON_DIFERENCIA,
        Excepcion.REQUIERE_DETALLE_DE_LOTE,
        Excepcion.AUSENTE_SIN_EVIDENCIA,
        Excepcion.AJUSTE_MANUAL_POSTERIOR,
    }


# --- Ausentes ----------------------------------------------------------------


def test_ausente_sin_desconocidos_cuenta_cero():
    resultado = parcial(
        recuento(("SKU-B", 1)), [producto("A", 5), producto("B", 1)]
    )
    assert ajustes(resultado) == {"A": Decimal(-5)}


def test_ausente_con_un_desconocido_sin_evidencia_no_va_a_cero():
    resultado = parcial(
        recuento(("SKU-B", 1), ("NUEVO", 5)),
        [producto("A", 5), producto("B", 1)],
    )
    x = sin_ajuste(resultado, "A")
    assert x.excepciones == (Excepcion.AUSENTE_SIN_EVIDENCIA,)
    assert "NUEVO" in x.motivos[0]
    assert resultado.ausencias["productos_ausentes"] == 0
    assert resultado.ausencias["ausentes_en_excepcion"] == 1


def test_la_evidencia_tiene_que_cubrir_todos_los_desconocidos():
    leido = recuento(("SKU-B", 1), ("P-1", 2), ("P-2", 3))
    productos = [producto("A", 5), producto("B", 1)]
    una = parcial(leido, productos, {("p-1", "A")})
    assert "P-2" in sin_ajuste(una, "A").motivos[0]
    assert "P-1" not in linea(una, "A").motivos[0]
    todas = parcial(leido, productos, {("p-1", "A"), ("p-2", "A")})
    assert ajustes(todas) == {"A": Decimal(-5)}
    # La evidencia de otro producto no sirve.
    ajena = parcial(leido, productos, {("p-1", "B"), ("p-2", "B")})
    sin_ajuste(ajena, "A")
    assert len({una.huella, todas.huella, ajena.huella}) == 3


def test_un_ausente_que_ya_estaba_en_cero_no_es_una_excepcion():
    resultado = parcial(
        recuento(("SKU-B", 1), ("NUEVO", 5)),
        [producto("A", 0), producto("B", 1)],
    )
    assert linea(resultado, "A").estado == EstadoLinea.SIN_DIFERENCIA


def test_un_sku_repetido_tampoco_deja_llevar_un_ausente_a_cero():
    """Una de las dos filas puede ser el ausente, mal codificado. Ni siquiera
    la evidencia sobre ese SKU alcanza."""
    productos = [producto("A", 5), producto("B", 1), producto("C", 1)]
    resultado = parcial(
        recuento(("SKU-B", 1), ("SKU-B", 5), ("SKU-C", 1)), productos
    )
    assert ajustes(resultado) == {}
    assert "SKU-B" in sin_ajuste(resultado, "A").motivos[0]
    desconocido = parcial(
        recuento(("P-1", 1), ("P-1", 5), ("SKU-B", 1), ("SKU-C", 1)),
        productos,
        {("p-1", "A")},
    )
    sin_ajuste(desconocido, "A")


def test_un_ausente_con_el_codigo_excluido_no_va_a_cero():
    resultado = parcial(
        recuento(("SKU-B", 1)),
        [producto("A", 9), producto("B", 1)],
        exclusiones=[ExclusionVigente("e1", "sku-a", "SERVICIO", "Servicio")],
    )
    assert sin_ajuste(resultado, "A").excepciones == (
        Excepcion.EXCLUSION_CON_PRODUCTO,
    )


def test_posibles_coincidencias():
    leido = recuento(("SKU-B", 1), (" Nuevo ", 5), ("srv", 1))
    assert posibles_coincidencias(
        leido,
        [producto("A", 5), producto("B", 1)],
        [ExclusionVigente("e1", "SRV", "SERVICIO", "Servicio")],
    ) == (["nuevo"], ["A"])


# --- Ajustes manuales posteriores al recuento --------------------------------


def test_no_se_corrige_dos_veces_lo_que_ya_se_ajusto_a_mano():
    """El defecto reproducido: el sistema decia 10, se contaron 7 y alguien
    lo ajusto a mano a 7 antes de aplicar el PDF. Quedaba en 4."""
    corregido = replace(
        producto("A", 7, posteriores=-3), ajustes_posteriores=1
    )
    x = sin_ajuste(parcial(recuento(("SKU-A", 7)), [corregido]), "A")
    assert x.excepciones == (Excepcion.AJUSTE_MANUAL_POSTERIOR,)
    assert x.fisico_antes == 7


def test_los_movimientos_ordinarios_posteriores_si_se_respetan():
    # Los mismos -3, pero por consumos: la diferencia es real y se aplica.
    consumido = producto("A", 7, posteriores=-3)
    resultado = parcial(recuento(("SKU-A", 9)), [consumido])
    assert ajustes(resultado) == {"A": Decimal(-1)}
    assert linea(resultado, "A").fisico_despues == 6


def test_un_ajuste_posterior_sin_diferencia_al_corte_no_es_excepcion():
    # Se contaron los 10 que decia el sistema; despues se rompio uno.
    roto = replace(producto("A", 9, posteriores=-1), ajustes_posteriores=1)
    x = linea(parcial(recuento(("SKU-A", 10)), [roto]), "A")
    assert (x.estado, x.fisico_despues) == ("SIN_DIFERENCIA", 9)


def test_un_alta_posterior_con_stock_cargado_no_se_duplica():
    """Un SKU desconocido con 6: se da de alta y se le cargan las 6 con un
    ingreso, y se aplica el mismo PDF. Quedaba en 12."""
    despues = CORTE + timedelta(hours=1)
    cargado = producto("A", 6, posteriores=6, creado_en=despues)
    x = sin_ajuste(parcial(recuento(("SKU-A", 6)), [cargado]), "A")
    assert x.excepciones == (Excepcion.ALTA_POSTERIOR_CON_STOCK,)
    # Dado de alta sin stock, la conciliacion incorpora lo contado.
    vacio = producto("A", 0, creado_en=despues)
    assert ajustes(parcial(recuento(("SKU-A", 6)), [vacio])) == {"A": 6}
    # Y si no figura en el recuento, su stock nuevo se respeta.
    resultado = parcial(recuento(("SKU-B", 1)), [cargado, producto("B", 1)])
    assert linea(resultado, "A").estado == "SIN_DIFERENCIA"


@pytest.mark.parametrize(
    ("fisico", "operaciones"),
    [(0, 2), (2, 3), (6, 1), (6, 3)],
    ids=["consumido_todo", "consumido_parte", "sin_consumir", "repuesto"],
)
def test_un_alta_posterior_con_movimientos_queda_en_excepcion(
    fisico, operaciones
):
    """El defecto del UAT (08/12/2026): se cargo y se consumio todo despues
    del recuento; con neto cero se sumaba de nuevo lo contado."""
    nuevo = replace(
        producto(
            "A",
            fisico,
            posteriores=fisico,
            creado_en=CORTE + timedelta(hours=1),
        ),
        operaciones_posteriores=operaciones,
    )
    resultado = parcial(
        recuento(("SKU-A", 6), ("SKU-B", 2)), [nuevo, producto("B", 5)]
    )
    x = sin_ajuste(resultado, "A")
    assert x.excepciones == (Excepcion.ALTA_POSTERIOR_CON_STOCK,)
    # No impide ajustar el resto.
    assert resultado.aplicable
    assert ajustes(resultado) == {"B": Decimal(-3)}
    # Lo que no se concilio no cuenta como cubierto.
    assert resultado.indicadores["cobertura_por_producto"] == Decimal("50.00")
    assert resultado.indicadores["unidades_en_excepcion"] == Decimal(6)


def test_un_alta_posterior_con_neto_cero_sin_diferencia_no_es_excepcion():
    nuevo = replace(
        producto("A", 0, creado_en=CORTE + timedelta(hours=1)),
        operaciones_posteriores=2,
    )
    contado_cero = parcial(recuento(("SKU-A", 0)), [nuevo])
    assert linea(contado_cero, "A").estado == "SIN_DIFERENCIA"
    ausente = parcial(recuento(("SKU-B", 1)), [nuevo, producto("B", 1)])
    assert linea(ausente, "A").estado == "SIN_DIFERENCIA"


@pytest.mark.parametrize("posteriores", [-3, 0, 4])
def test_un_producto_existente_con_movimientos_se_ajusta_como_siempre(
    posteriores,
):
    """Dado de alta antes del recuento: sus movimientos posteriores se
    respetan, tambien con neto cero, y la diferencia se aplica."""
    existente = replace(
        producto("A", 10, posteriores=posteriores), operaciones_posteriores=2
    )
    contado = 10 - posteriores - 1
    resultado = parcial(recuento(("SKU-A", contado)), [existente])
    assert ajustes(resultado) == {"A": Decimal(-1)}
    assert linea(resultado, "A").fisico_despues == 9


# --- Indicadores y cobertura -------------------------------------------------


def test_la_exactitud_se_informa_con_su_cobertura():
    """Sacar los problemas no puede parecer exactitud perfecta."""
    resultado = parcial(
        recuento(("SKU-A", 10), ("SKU-I", 2), ("SKU-L", 3), ("NUEVO", 5)),
        [
            producto("A", 10),
            producto("I", 6, activo=False),
            producto("L", 5, control="LOTE"),
            producto("Z", 0),
        ],
    )
    i = resultado.indicadores
    assert i["exactitud_por_producto"] == Decimal("100.00")
    assert i["productos_del_inventario"] == 4
    assert i["productos_conciliados"] == 2  # A y Z
    assert i["productos_en_excepcion"] == 2
    # 1 de 4: A, los dos en excepcion y el SKU sin producto.
    assert i["cobertura_por_producto"] == Decimal("25.00")
    assert i["exactitud_minima"] == Decimal("25.00")
    assert (i["filas_pendientes"], i["unidades_pendientes"]) == (1, Decimal(5))
    # Lo que dice el sistema, que es mas que lo contado: 6 y 5.
    assert i["unidades_en_excepcion"] == Decimal(11)
    assert i["cobertura_en_unidades"] == Decimal("38.46")  # 10 de 26
    assert i["version_formulas"] == 2


def test_la_cobertura_cuenta_los_sku_sin_producto_y_los_ausentes():
    resultado = parcial(
        recuento(("SKU-A", 10), ("N-1", 0), ("N-2", 0)),
        [producto("A", 10), producto("B", 500)],
    )
    i = resultado.indicadores
    assert i["cobertura_por_producto"] == Decimal("25.00")  # A, B, N-1 y N-2
    assert i["cobertura_en_unidades"] == Decimal("1.96")  # 10 de 510


def test_sin_excepciones_la_cobertura_es_total():
    i = plan(recuento(("SKU-A", 1)), [producto("A", 2)]).indicadores
    assert i["cobertura_por_producto"] == Decimal("100.00")
    assert i["cobertura_en_unidades"] == Decimal("100.00")
    assert i["exactitud_minima"] == i["exactitud_por_producto"] == Decimal(0)


# --- CONC-0000 ---------------------------------------------------------------


def carga(leido, productos, ingresos):
    return planificar_carga_inicial(
        leido,
        corte=CORTE,
        corte_motivo=None,
        generado_en=CORTE,
        productos=productos,
        exclusiones=[],
        previas=[],
        ingresos=[
            IngresoInicial(
                f"MST-{clave}",
                clave,
                Decimal(cantidad),
                "INV-INICIAL-2026-11-30",
                "Saldo inicial",
                CORTE + timedelta(hours=12),
            )
            for clave, cantidad in ingresos
        ],
        ahora=AHORA,
        zona=ZONA,
    )


def test_conc_0000_registra_los_desconocidos_como_pendientes():
    resultado = carga(
        recuento(("SKU-A", 7), ("PEND-1", 43), ("PEND-2", 0)),
        [producto("A", 7, posteriores=7)],
        [("A", 7)],
    )
    assert resultado.aplicable
    assert linea(resultado, "A").movimientos_vinculados == ("MST-A",)
    pendientes = [x for x in resultado.lineas if x.estado == "EXCEPCION"]
    assert [(x.sku_archivo, x.contada) for x in pendientes] == [
        ("PEND-1", 43),
        ("PEND-2", 0),
    ]
    assert all(
        x.producto_id is None and not x.movimientos_vinculados
        for x in pendientes
    )
    assert resultado.indicadores["unidades_pendientes"] == 43


@pytest.mark.parametrize(
    ("consumido", "operaciones"), [(0, 1), (3, 2), (7, 2)]
)
def test_conc_0000_reconoce_la_carga_inicial_consumida(consumido, operaciones):
    """Dado de alta con la carga inicial, despues del recuento: se vincula
    sin diferencia aunque se haya consumido en parte o por completo."""
    quedan = 7 - consumido
    cargado = replace(
        producto(
            "A",
            quedan,
            posteriores=quedan,
            creado_en=CORTE + timedelta(hours=1),
        ),
        operaciones_posteriores=operaciones,
    )
    resultado = carga(recuento(("SKU-A", 7)), [cargado], [("A", 7)])
    assert resultado.aplicable and codigos(resultado) == []
    x = linea(resultado, "A")
    assert (x.estado, x.teorico_al_corte) == ("SIN_DIFERENCIA", 7)
    assert x.movimientos_vinculados == ("MST-A",)
    # Si no coincide con lo contado, la duda es de la carga inicial: su propio
    # ingreso no cuenta como un alta posterior.
    if not consumido:
        distinto = carga(recuento(("SKU-A", 6)), [cargado], [("A", 7)])
        assert codigos(distinto) == ["CARGA_INICIAL_INCONSISTENTE"]
    # El mismo stock cargado con un ingreso comun no es la carga inicial.
    comun = carga(
        recuento(("SKU-A", 7), ("SKU-B", 1)),
        [cargado, producto("B", 1, posteriores=1)],
        [("B", 1)],
    )
    assert not comun.aplicable
    assert "ALTA_POSTERIOR_CON_STOCK" in codigos(comun)


@pytest.mark.parametrize(
    ("leido", "productos"),
    [
        (recuento(("SKU-A", 6)), [producto("A", 7, posteriores=7)]),
        (
            recuento(("SKU-A", 7), ("sku-a", 7), ("SKU-B", 0)),
            [producto("A", 7, posteriores=7), producto("B", 0)],
        ),
        (
            recuento(("SKU-B", 0), ("OTRO", 7)),
            [producto("A", 7, posteriores=7), producto("B", 0)],
        ),
        (
            recuento(("SKU-A", 7)),
            [producto("A", 7, posteriores=7, reservado=9)],
        ),
    ],
    ids=["no_coincide", "repetido", "ausente", "bajo_lo_reservado"],
)
def test_conc_0000_bloquea_ante_cualquier_duda_de_un_producto(
    leido, productos
):
    resultado = carga(leido, productos, [("A", 7)])
    assert not resultado.aplicable, codigos(resultado)
    assert any(e.bloqueante for e in resultado.excepciones)
