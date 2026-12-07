"""Motor de la conciliacion de inventario (DEC-AJ-59 a 67), sin base.

El recuento se arma directamente (``RecuentoLeido``), sin PDF: el motor no
depende del formato de origen (DEC-AJ-59). Formulas: T = F - M, D = C - T,
F' = C + M; un producto ausente cuenta C = 0.
"""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.domain.models.recuento import FilaRecuento, RecuentoLeido
from app.services.conciliacion_inventario import (
    ConciliacionPrevia,
    EstadoLinea,
    Excepcion,
    ExclusionVigente,
    ProductoAlCorte,
    planificar,
)

ZONA = timezone(timedelta(hours=-3))
CORTE = datetime(2026, 11, 30, 19, 40, 8, tzinfo=ZONA)
AHORA = CORTE + timedelta(days=1)
ANTES = CORTE - timedelta(days=10)


def producto(
    clave: str,
    fisico: int | str = 0,
    *,
    sku: str | None = None,
    posteriores: int | str = 0,
    reservado: int | str = 0,
    activo: bool = True,
    control: str = "SIN_LOTE",
    creado_en: datetime = ANTES,
    categoria: str | None = "Batería",
    subcategoria: str | None = None,
) -> ProductoAlCorte:
    return ProductoAlCorte(
        id=clave,
        codigo=sku or f"SKU-{clave}",
        nombre=f"Producto {clave}",
        activo=activo,
        control=control,
        clase="REPUESTO",
        categoria=categoria,
        subcategoria=subcategoria,
        marca_fabricante="FABRICA",
        creado_en=creado_en,
        fisico=Decimal(fisico),
        reservado=Decimal(reservado),
        posteriores=Decimal(posteriores),
    )


def recuento(*filas: tuple[str, int], huella: str = "a" * 64) -> RecuentoLeido:
    return RecuentoLeido(
        fuente="PDF_RECUENTO",
        formato="LISTA_DE_PRECIOS",
        huella=huella,
        bytes=100,
        paginas=1,
        generado_en=CORTE.replace(tzinfo=None),
        filas=tuple(
            FilaRecuento(i, 1, sku, f"Nombre {sku}", "CAT", cantidad)
            for i, (sku, cantidad) in enumerate(filas, 1)
        ),
    )


def plan(
    leido,
    productos,
    *,
    exclusiones=(),
    previas=(),
    corte=CORTE,
    motivo=None,
    generado=CORTE,
    iniciales=0,
    ahora=AHORA,
):
    return planificar(
        leido,
        corte=corte,
        corte_motivo=motivo,
        generado_en=generado,
        productos=list(productos),
        exclusiones=list(exclusiones),
        previas=list(previas),
        carga_inicial_sin_registrar=iniciales,
        ahora=ahora,
    )


def linea(resultado, clave):
    (encontrada,) = [x for x in resultado.lineas if x.producto_id == clave]
    return encontrada


def sin_ajuste(resultado, clave):
    """DEC-AJ-74: el producto queda en excepcion, con su motivo, sin ajuste,
    y no impide aplicar el resto."""
    x = linea(resultado, clave)
    assert x.estado == EstadoLinea.EXCEPCION
    assert x.fisico_despues is None
    assert x.excepciones and len(x.motivos) == len(x.excepciones)
    assert all(not e.bloqueante for e in resultado.excepciones)
    assert resultado.aplicable
    return x


def codigos(resultado):
    return sorted(e.codigo for e in resultado.excepciones)


# --- Conciliacion normal -----------------------------------------------------


def test_sin_diferencias():
    resultado = plan(
        recuento(("SKU-A", 5), ("SKU-B", 0)),
        [producto("A", 5), producto("B", 0)],
    )
    assert resultado.aplicable
    assert resultado.excepciones == []
    assert {x.estado for x in resultado.lineas} == {"SIN_DIFERENCIA"}
    assert resultado.indicadores["exactitud_por_producto"] == Decimal("100.00")
    assert len(resultado.huella) == 64


def test_ajustes_positivos_y_negativos():
    resultado = plan(
        recuento(("SKU-A", 8), ("SKU-B", 1)),
        [producto("A", 5), producto("B", 4)],
    )
    a, b = linea(resultado, "A"), linea(resultado, "B")
    assert (a.estado, a.diferencia, a.fisico_despues) == (
        EstadoLinea.AJUSTE_POSITIVO,
        Decimal(3),
        Decimal(8),
    )
    assert (b.estado, b.diferencia, b.fisico_despues) == (
        EstadoLinea.AJUSTE_NEGATIVO,
        Decimal(-3),
        Decimal(1),
    )
    assert resultado.aplicable


def test_producto_ausente_cuenta_cero_al_corte():
    resultado = plan(
        recuento(("SKU-A", 5)), [producto("A", 5), producto("B", 7)]
    )
    b = linea(resultado, "B")
    assert not b.presente_en_archivo and b.cero_por_ausencia
    assert not b.cero_explicito
    assert (b.contada, b.teorico_al_corte, b.diferencia, b.fisico_despues) == (
        Decimal(0),
        Decimal(7),
        Decimal(-7),
        Decimal(0),
    )
    assert resultado.ausencias == {
        "productos_ausentes": 1,
        "ausentes_con_ajuste_negativo": 1,
        "unidades_por_ausencia": Decimal(7),
        "ausentes_que_quedan_en_cero": 1,
        "productos_que_quedan_en_cero": 1,
        "ceros_explicitos": 0,
        "ceros_por_ausencia": 1,
        "ausentes_en_excepcion": 0,
    }
    assert resultado.aplicable


def test_ausente_con_un_ingreso_posterior_al_corte():
    # Sin stock al corte; despues ingresaron 5: el ingreso se respeta.
    resultado = plan(
        recuento(("SKU-A", 1)),
        [producto("A", 1), producto("B", 5, posteriores=5)],
    )
    b = linea(resultado, "B")
    assert (b.teorico_al_corte, b.diferencia, b.fisico_despues) == (
        Decimal(0),
        Decimal(0),
        Decimal(5),
    )
    assert b.estado == EstadoLinea.SIN_DIFERENCIA
    assert resultado.ausencias["ausentes_con_ajuste_negativo"] == 0


def test_cero_explicito_y_cero_por_ausencia_se_distinguen():
    resultado = plan(
        recuento(("SKU-A", 0)), [producto("A", 2), producto("B", 2)]
    )
    a, b = linea(resultado, "A"), linea(resultado, "B")
    assert a.cero_explicito and not a.cero_por_ausencia
    assert b.cero_por_ausencia and not b.cero_explicito
    assert a.diferencia == b.diferencia == Decimal(-2)
    assert resultado.ausencias["ceros_explicitos"] == 1
    assert resultado.ausencias["ceros_por_ausencia"] == 1


def test_movimientos_posteriores_se_respetan():
    # Al corte habia 12 (hoy 9 tras consumir 3); el recuento dice 10.
    resultado = plan(
        recuento(("SKU-A", 10)), [producto("A", 9, posteriores=-3)]
    )
    a = linea(resultado, "A")
    assert (a.teorico_al_corte, a.diferencia, a.fisico_despues) == (
        Decimal(12),
        Decimal(-2),
        Decimal(7),
    )


def test_producto_creado_despues_del_corte():
    # Stock cero al corte y se respetan sus movimientos posteriores (ABI-57):
    # todos sus movimientos son posteriores, asi que la base da M = F.
    nuevo = producto(
        "N", 4, posteriores=4, creado_en=CORTE + timedelta(hours=2)
    )
    presente = plan(recuento(("SKU-N", 4)), [nuevo])
    n = linea(presente, "N")
    assert n.creado_despues_del_corte
    assert (n.teorico_al_corte, n.movimientos_posteriores, n.diferencia) == (
        Decimal(0),
        Decimal(4),
        Decimal(4),
    )
    # DEC-AJ-74: los 4 cargados despues pueden ser los 4 contados. Antes
    # quedaba en 8; ahora no se ajusta.
    assert sin_ajuste(presente, "N").excepciones == (
        Excepcion.ALTA_POSTERIOR_CON_STOCK,
    )
    ausente = plan(recuento(("SKU-X", 1)), [nuevo, producto("X", 1)])
    n = linea(ausente, "N")
    assert (n.diferencia, n.fisico_despues) == (Decimal(0), Decimal(4))
    assert ausente.aplicable


def test_creado_despues_con_ingreso_de_una_conciliacion_previa():
    """QA M-1: la carga inicial (alta del producto e ingreso vinculado a
    CONC-0000) se ejecuto despues del corte nuevo. El ingreso tiene como
    fecha efectiva el corte de CONC-0000: no es posterior y no se duplica."""
    cargado = producto(
        "N", 7, posteriores=0, creado_en=CORTE + timedelta(hours=2)
    )
    resultado = plan(recuento(("SKU-N", 7)), [cargado])
    n = linea(resultado, "N")
    assert n.creado_despues_del_corte
    assert (n.teorico_al_corte, n.diferencia, n.fisico_despues) == (
        Decimal(7),
        Decimal(0),
        Decimal(7),
    )
    assert resultado.aplicable


def test_ausente_que_ya_estaba_en_cero_cuenta_como_que_queda_en_cero():
    """QA m-4: «ausentes cuyo fisico final es 0», con o sin ajuste."""
    resultado = plan(
        recuento(("SKU-A", 1)),
        [producto("A", 1), producto("B", 3), producto("C", 0)],
    )
    assert resultado.ausencias["productos_ausentes"] == 2
    assert resultado.ausencias["ausentes_con_ajuste_negativo"] == 1
    assert resultado.ausencias["ausentes_que_quedan_en_cero"] == 2


def test_subcategoria_y_snapshot_del_producto():
    resultado = plan(
        recuento(("SKU-A", 1)),
        [producto("A", 1, categoria="Batería", subcategoria="Premium")],
    )
    a = linea(resultado, "A")
    assert (a.categoria, a.subcategoria, a.clase, a.marca_fabricante) == (
        "Batería",
        "Premium",
        "REPUESTO",
        "FABRICA",
    )
    assert (a.fisico_antes, a.reservado, a.disponible_antes) == (
        Decimal(1),
        Decimal(0),
        Decimal(1),
    )


# --- Universo (ABI-57) -------------------------------------------------------


def test_inactivo_sin_diferencia_no_bloquea():
    resultado = plan(
        recuento(("SKU-A", 1)),
        [producto("A", 1), producto("I", 0, activo=False)],
    )
    assert resultado.aplicable


def test_inactivo_con_diferencia_queda_en_excepcion():
    resultado = plan(
        recuento(("SKU-A", 1)),
        [producto("A", 1), producto("I", 3, activo=False)],
    )
    assert codigos(resultado) == [Excepcion.PRODUCTO_INACTIVO_CON_DIFERENCIA]
    sin_ajuste(resultado, "I")


@pytest.mark.parametrize("control", ["LOTE", "SERIE"])
def test_lote_o_serie_sin_diferencia_no_bloquea(control):
    resultado = plan(
        recuento(("SKU-L", 2)), [producto("L", 2, control=control)]
    )
    assert resultado.aplicable


@pytest.mark.parametrize("control", ["LOTE", "SERIE"])
def test_lote_o_serie_con_diferencia_queda_en_excepcion(control):
    resultado = plan(
        recuento(("SKU-L", 1)), [producto("L", 2, control=control)]
    )
    assert codigos(resultado) == [Excepcion.REQUIERE_DETALLE_DE_LOTE]
    sin_ajuste(resultado, "L")


# --- Stock fisico y reservado ------------------------------------------------


def test_fisico_final_bajo_lo_reservado_queda_en_excepcion():
    resultado = plan(recuento(("SKU-A", 2)), [producto("A", 5, reservado=3)])
    assert codigos(resultado) == [Excepcion.FISICO_FINAL_BAJO_RESERVADO]
    sin_ajuste(resultado, "A")


def test_fisico_final_igual_a_lo_reservado_no_bloquea():
    resultado = plan(recuento(("SKU-A", 3)), [producto("A", 5, reservado=3)])
    assert resultado.aplicable


def test_fisico_final_negativo_queda_en_excepcion():
    # Un consumo posterior con override dejo el fisico en -2.
    resultado = plan(
        recuento(("SKU-A", 0)), [producto("A", -2, posteriores=-2)]
    )
    assert codigos(resultado) == [Excepcion.FISICO_FINAL_NEGATIVO]
    sin_ajuste(resultado, "A")


# --- Correspondencia y exclusiones -------------------------------------------


def test_sku_desconocido_queda_pendiente_y_no_se_excluye_solo():
    # DEC-AJ-74: los 15 SKU pendientes no impiden conciliar el resto.
    resultado = plan(
        recuento(("SKU-A", 1), ("PENDIENTE-1", 4)), [producto("A", 1)]
    )
    assert codigos(resultado) == [Excepcion.SKU_DESCONOCIDO]
    (error,) = resultado.excepciones
    assert (error.fila, error.sku) == (2, "PENDIENTE-1")
    assert error.sugerencia and not error.bloqueante
    assert resultado.aplicable
    (fila,) = [x for x in resultado.lineas if x.estado == "EXCEPCION"]
    assert (fila.producto_id, fila.sku_archivo, fila.contada) == (
        None,
        "PENDIENTE-1",
        Decimal(4),
    )


def test_sku_duplicado_deja_el_producto_en_excepcion():
    resultado = plan(
        recuento(("SKU-A", 1), ("sku-a", 1), ("SKU-B", 2)),
        [producto("A", 1), producto("B", 2)],
    )
    assert codigos(resultado) == [Excepcion.SKU_DUPLICADO] * 2
    assert sin_ajuste(resultado, "A").contada is None


def test_sin_ninguna_fila_bien_identificada_no_se_aplica():
    """Solo filas dudosas: el resto del inventario pareceria ausente."""
    resultado = plan(
        recuento(("SKU-A", 1), ("sku-a", 1)), [producto("A", 1), producto("B")]
    )
    assert Excepcion.SIN_COINCIDENCIAS in codigos(resultado)
    assert not resultado.aplicable


def test_sku_ambiguo_bloquea_si_es_lo_unico():
    resultado = plan(
        recuento(("ABC", 1)),
        [producto("A", 1, sku="ABC"), producto("B", 1, sku="abc")],
    )
    assert Excepcion.SKU_AMBIGUO in codigos(resultado)


def test_comparacion_sin_mayusculas_ni_espacios():
    resultado = plan(recuento((" sku-a ", 5)), [producto("A", 5)])
    assert resultado.aplicable
    assert linea(resultado, "A").presente_en_archivo


def test_servicio_excluido_no_bloquea():
    resultado = plan(
        recuento(("SKU-A", 1), ("SRV-1", 3)),
        [producto("A", 1)],
        exclusiones=[ExclusionVigente("e1", "srv-1", "SERVICIO", "Servicio")],
    )
    assert resultado.aplicable
    (excluida,) = [x for x in resultado.lineas if x.estado == "EXCLUIDA"]
    assert (excluida.exclusion_id, excluida.contada) == ("e1", Decimal(3))
    assert resultado.indicadores["filas_excluidas"] == 1
    assert resultado.indicadores["unidades_excluidas"] == Decimal(3)


def test_exclusion_que_es_un_producto_queda_en_excepcion():
    resultado = plan(
        recuento(("SKU-A", 1)),
        [producto("A", 1)],
        exclusiones=[ExclusionVigente("e1", "SKU-A", "SERVICIO", "Servicio")],
    )
    assert codigos(resultado) == [Excepcion.EXCLUSION_CON_PRODUCTO]
    sin_ajuste(resultado, "A")


def test_ningun_sku_coincide():
    resultado = plan(recuento(("OTRO-1", 1)), [producto("A", 1)])
    assert Excepcion.SIN_COINCIDENCIAS in codigos(resultado)


# --- Corte, archivo y carga inicial ------------------------------------------


def test_archivo_ya_aplicado_no_se_planifica():
    resultado = plan(
        recuento(("SKU-A", 1)),
        [producto("A", 1)],
        previas=[ConciliacionPrevia("CONC-0000", CORTE, "a" * 64)],
    )
    assert codigos(resultado) == [Excepcion.ARCHIVO_YA_APLICADO]
    assert resultado.conciliacion_aplicada == "CONC-0000"
    assert resultado.lineas == []
    assert not resultado.aplicable


def test_corte_anterior_o_igual_a_la_ultima_conciliacion():
    previa = ConciliacionPrevia("CONC-0003", CORTE, "b" * 64)
    resultado = plan(
        recuento(("SKU-A", 1)), [producto("A", 1)], previas=[previa]
    )
    assert codigos(resultado) == [Excepcion.CORTE_NO_POSTERIOR]
    posterior = plan(
        recuento(("SKU-A", 1)),
        [producto("A", 1)],
        previas=[replace(previa, corte=CORTE - timedelta(seconds=1))],
    )
    assert posterior.aplicable


def test_corte_futuro():
    resultado = plan(
        recuento(("SKU-A", 1)),
        [producto("A", 1)],
        ahora=CORTE - timedelta(minutes=1),
    )
    assert codigos(resultado) == [Excepcion.CORTE_FUTURO]


def test_corte_corregido_exige_motivo():
    corregido = CORTE - timedelta(hours=3)
    sin = plan(recuento(("SKU-A", 1)), [producto("A", 1)], corte=corregido)
    assert codigos(sin) == [Excepcion.CORTE_SIN_JUSTIFICACION]
    con = plan(
        recuento(("SKU-A", 1)),
        [producto("A", 1)],
        corte=corregido,
        motivo="El conteo terminó a las 16:40.",
    )
    assert (
        con.aplicable and con.corte_motivo == "El conteo terminó a las 16:40."
    )


def test_carga_inicial_sin_registrar_bloquea():
    resultado = plan(recuento(("SKU-A", 1)), [producto("A", 1)], iniciales=239)
    assert codigos(resultado) == [Excepcion.CARGA_INICIAL_SIN_REGISTRAR]


# --- Indicadores (DEC-AJ-64) -------------------------------------------------


def test_indicadores_no_cuentan_los_productos_sin_existencias():
    productos = [
        producto("A", 10),  # sin diferencia
        producto("B", 4),  # -1
        producto("C", 0),  # +2 (sin stock teorico)
        producto("Z1", 0),  # sin existencias (T = 0, C = 0)
        producto("Z2", 0),
    ]
    resultado = plan(
        recuento(("SKU-A", 10), ("SKU-B", 3), ("SKU-C", 2)), productos
    )
    i = resultado.indicadores
    assert i["productos_conciliados"] == 5
    assert i["productos_sin_existencias"] == 2
    assert i["productos_relevantes"] == 3
    assert i["productos_sin_diferencias"] == 1
    assert i["exactitud_por_producto"] == Decimal("33.33")
    assert i["exactitud_incluyendo_sin_existencias"] == Decimal("60.00")
    assert i["productos_con_diferencias"] == 2
    assert i["porcentaje_con_diferencias"] == Decimal("66.67")
    assert (
        i["productos_con_ajuste_positivo"],
        i["productos_con_ajuste_negativo"],
    ) == (1, 1)
    assert (i["unidades_ajuste_positivo"], i["unidades_ajuste_negativo"]) == (
        Decimal(2),
        Decimal(1),
    )
    assert (i["diferencia_neta"], i["diferencia_absoluta"]) == (
        Decimal(1),
        Decimal(3),
    )
    assert i["unidades_teoricas"] == Decimal(14)
    assert i["exactitud_en_unidades"] == Decimal("78.57")
    assert i["valorizacion"] is None


def test_diferencia_porcentual_sin_stock_teorico():
    resultado = plan(
        recuento(("SKU-A", 2), ("SKU-B", 3)),
        [producto("A", 0), producto("B", 4)],
    )
    assert linea(resultado, "A").diferencia_porcentual is None
    assert linea(resultado, "B").diferencia_porcentual == Decimal("-25.00")


def test_sin_productos_relevantes_la_exactitud_no_se_calcula():
    resultado = plan(recuento(("SKU-A", 0)), [producto("A", 0)])
    assert resultado.indicadores["exactitud_por_producto"] is None
    assert resultado.indicadores["exactitud_en_unidades"] is None


def test_excepciones_por_codigo_en_los_indicadores():
    resultado = plan(
        recuento(("X-1", 1), ("X-2", 1), ("SKU-A", 1)), [producto("A", 1)]
    )
    assert resultado.indicadores["excepciones"] == {"SKU_DESCONOCIDO": 2}


# --- Huella del plan ---------------------------------------------------------


def test_huella_estable_y_sensible_a_cada_dato():
    base = dict(
        leido=recuento(("SKU-A", 1)),
        productos=[producto("A", 1)],
    )
    original = plan(**base).huella
    assert plan(**base).huella == original
    variantes = [
        plan(recuento(("SKU-A", 1), huella="c" * 64), base["productos"]),
        plan(base["leido"], [producto("A", 2)]),
        plan(base["leido"], [producto("A", 1, reservado=1)]),
        plan(base["leido"], [producto("A", 1, posteriores=1)]),
        plan(base["leido"], [producto("A", 1, activo=False)]),
        plan(base["leido"], [producto("A", 1, categoria="Otra")]),
        plan(base["leido"], [producto("A", 1), producto("B", 0)]),
        plan(
            base["leido"],
            base["productos"],
            exclusiones=[ExclusionVigente("e1", "S", "SERVICIO", "m")],
        ),
        plan(
            base["leido"],
            base["productos"],
            previas=[ConciliacionPrevia("CONC-0000", ANTES, "d" * 64)],
        ),
        plan(
            base["leido"],
            base["productos"],
            corte=CORTE - timedelta(seconds=1),
            motivo="m",
        ),
    ]
    huellas = {v.huella for v in variantes}
    assert original not in huellas
    assert len(huellas) == len(variantes)


def test_el_plan_se_serializa_a_json():
    datos = plan(recuento(("SKU-A", 2)), [producto("A", 1)]).json()
    (unica,) = datos["lineas"]
    assert unica["diferencia"] == "1"
    assert unica["contada"] == "2"
    assert datos["corte"] == CORTE.isoformat()
    # Los decimales viajan como texto normalizado: "0", "33.33", "5".
    assert datos["indicadores"]["exactitud_por_producto"] == "0"


def test_huella_igual_para_el_mismo_instante_en_otra_zona():
    """QA O-1: el corte se normaliza a UTC en la huella."""
    leido, productos = recuento(("SKU-A", 1)), [producto("A", 1)]
    local = plan(leido, productos)
    utc = plan(
        leido,
        productos,
        corte=CORTE.astimezone(timezone.utc),
        generado=CORTE.astimezone(timezone.utc),
    )
    assert utc.huella == local.huella
