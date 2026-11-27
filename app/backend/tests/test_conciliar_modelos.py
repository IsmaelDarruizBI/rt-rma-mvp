# ruff: noqa: E501  (datos de prueba en una linea)
"""Conciliacion de modelos con el catalogo maestro (diagnostico)."""

import csv

from scripts import conciliar_modelos as c


def _m(id_, marca, modelo, variante=None, activo=True):
    return c.Maestro(id_, marca, modelo, variante, activo)


MAESTRO = [
    _m("MOD-0018", "Apple", "iPhone 15"),
    _m("MOD-0019", "Apple", "iPhone 15", "Plus"),
    _m("MOD-0020", "Apple", "iPhone 15", "Pro"),
    _m("MOD-0021", "Apple", "iPhone 15", "Pro Max"),
    _m("MOD-0002", "Apple", "iPhone 8", "Plus"),
    _m("MOD-0040", "Samsung", "Galaxy A14 4G"),
    _m("MOD-0041", "Samsung", "Galaxy A14 5G"),
]


def test_reconoce_formas_distintas_de_escribir_el_mismo_modelo():
    for modelo, variante in (
        ("IPHONE 15 PRO", None),
        ("iPhone 15 Pro", None),
        ("Iphone 15Pro", None),
        ("iPhone 15", "Pro"),
        ("15 pro 256GB", None),
    ):
        accion, equivalente, _ = c.conciliar_uno(
            "Apple", modelo, variante, MAESTRO
        )
        assert (accion, equivalente) == (c.REUTILIZAR, "MOD-0020"), modelo
    assert c.conciliar_uno("apple", "iPhone 8+", None, MAESTRO)[1] == "MOD-0002"
    assert (
        c.conciliar_uno("Samsung", "SAM A14 4G", None, MAESTRO)[1]
        == "MOD-0040"
    )


def test_distingue_los_modelos_que_no_son_el_mismo():
    assert c.conciliar_uno("Apple", "iPhone 15", None, MAESTRO)[1] == "MOD-0018"
    assert (
        c.conciliar_uno("Apple", "iPhone 15 Plus", None, MAESTRO)[1]
        == "MOD-0019"
    )
    assert (
        c.conciliar_uno("Apple", "iPhone 15 ProMax", None, MAESTRO)[1]
        == "MOD-0021"
    )
    assert (
        c.conciliar_uno("Samsung", "Galaxy A14 5G", None, MAESTRO)[1]
        == "MOD-0041"
    )


def test_lo_ambiguo_o_con_datos_de_mas_queda_para_revisar():
    accion, equivalente, motivo = c.conciliar_uno(
        "Samsung", "A14", None, MAESTRO
    )
    assert (accion, equivalente) == (c.REVISAR, "")
    assert "MOD-0040" in motivo and "MOD-0041" in motivo
    accion, equivalente, motivo = c.conciliar_uno(
        "Apple", "iPhone 15 Pro Black Titanium", None, MAESTRO
    )
    assert (accion, equivalente) == (c.REVISAR, "MOD-0020")
    assert "datos de más" in motivo
    # Otra marca nunca es equivalente; sin equivalente se propone crear.
    assert c.conciliar_uno("Samsung", "iPhone 15", None, MAESTRO)[0] == c.CREAR
    assert c.conciliar_uno("Apple", "iPhone 18", None, MAESTRO)[0] == c.CREAR


def test_dos_equivalentes_en_el_maestro_no_se_fusionan():
    duplicado = [*MAESTRO, _m("MOD-0099", "Apple", "iPhone 15Pro")]
    accion, _, motivo = c.conciliar_uno("Apple", "iPhone 15 Pro", None, duplicado)
    assert accion == c.REVISAR
    assert "varios equivalentes" in motivo
    filas = c.filas_maestro(duplicado, set())
    revisar = {f["id_actual"] for f in filas if "duplicado" in f["motivo"]}
    assert revisar == {"MOD-0020", "MOD-0099"}


def test_los_27_modelos_apple_reutilizan_el_maestro_existente():
    filas = c.conciliar(c.leer_maestro())
    catalogo = [f for f in filas if f["fuente"] == "CATALOGO_REPARACIONES"]
    assert len(catalogo) == 27
    assert {f["accion"] for f in catalogo} == {c.REUTILIZAR}
    ids = {f["modelo_equivalente_id"] for f in catalogo}
    assert len(ids) == 27
    # XR y XS Max con otra escritura que la del maestro.
    xr = next(f for f in catalogo if f["denominacion_original"] == "iPhone XR")
    assert (xr["modelo_equivalente_id"], xr["motivo"]) == (
        "MOD-0034",
        "Equivalente normalizado de «Apple iPhone Xr».",
    )
    fuera = [
        f["id_actual"]
        for f in filas
        if f["fuente"] == "MAESTRO_MODELO_EQUIPO" and f["accion"] == c.REVISAR
    ]
    assert len(fuera) == 9


def test_el_archivo_versionado_es_reproducible(tmp_path):
    salida = tmp_path / "conciliacion.csv"
    c.escribir(c.conciliar(c.leer_maestro()), salida)
    assert salida.read_bytes() == c.SALIDA.read_bytes()


def test_tipo_producto_agrupa_capacidad_y_color_en_un_modelo(tmp_path):
    ruta = tmp_path / "tipo_producto.csv"
    columnas = (
        "tp_id",
        "tp_categoria",
        "tp_generator",
        "tp_modelo",
        "tp_number",
        "tp_promaxness",
        "tp_gb",
        "tp_color",
    )
    filas = [
        ("TP-1", "IPHONE", "FALSE", "iPhone 15 Pro 128gb black", "15", "Pro", "128gb", "black"),
        ("TP-2", "IPHONE", "FALSE", "iPhone 15 Pro 256gb blue", "15", "Pro", "256gb", "blue"),
        ("TP-3", "IPHONE", "FALSE", "iPhone 15 128gb", "15", "Nada", "128gb", "black"),
        ("TP-4", "IPHONE", "TRUE", "iPhone 15 (generador)", "15", "Nada", "", ""),
        ("TP-5", "ACCESORIOS", "FALSE", "Cargador", "", "", "", ""),
    ]
    with ruta.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(columnas)
        escritor.writerows(filas)
    resultado = c.filas_tipo_producto(MAESTRO, ruta)
    por_id = {f["id_actual"]: f for f in resultado}
    assert por_id["TP-1|TP-2"]["modelo_equivalente_id"] == "MOD-0020"
    assert por_id["TP-1|TP-2"]["accion"] == c.REUTILIZAR
    assert por_id["TP-3"]["modelo_equivalente_id"] == "MOD-0018"
    assert por_id["TP-5"]["accion"] == c.REVISAR
    assert "TP-4" not in por_id
