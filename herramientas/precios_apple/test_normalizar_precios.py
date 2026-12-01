"""Pruebas de la normalizacion de precios Apple, con datos ficticios.

Catalogo y matriz sinteticos: ningun valor es un precio del negocio.
"""

import csv
import io
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))

import normalizar_precios as n  # noqa: E402

CATALOGO = {
    "extraido_en": "2026-12-01T00:00:00Z",
    "modelos": [
        {"codigo": "MOD-0001", "marca": "Apple", "modelo": "iPhone 8",
         "variante": None, "activo": True},
        {"codigo": "MOD-0002", "marca": "Apple", "modelo": "iPhone 8",
         "variante": "Plus", "activo": True},
        {"codigo": "MOD-0003", "marca": "Apple", "modelo": "iPhone 11",
         "variante": None, "activo": True},
        {"codigo": "MOD-0004", "marca": "Apple", "modelo": "iPhone 11",
         "variante": "Pro", "activo": True},
        {"codigo": "MOD-0005", "marca": "Apple", "modelo": "iPhone 12",
         "variante": None, "activo": True},
    ],
    "tipos": [
        {"codigo": "TR-010", "nombre": "Cambio de batería · Apple",
         "activo": True, "precio_por_modelo": True,
         "clase_codigo": "CR-001", "clase_nombre": "Cambio de batería",
         "clase_activa": True, "variante_codigo": "APPLE",
         "variante_nombre": "Apple", "alcance_marca": "APPLE",
         "precios": {},
         "compatibles": ["MOD-0002", "MOD-0003", "MOD-0004", "MOD-0005"]},
        {"codigo": "TR-011", "nombre": "Cambio de batería · Apple-express",
         "activo": True, "precio_por_modelo": True,
         "clase_codigo": "CR-001", "clase_nombre": "Cambio de batería",
         "clase_activa": True, "variante_codigo": "APPLE_EXPRESS",
         "variante_nombre": "Apple-express", "alcance_marca": "APPLE",
         "precios": {}, "compatibles": ["MOD-0003"]},
        {"codigo": "TR-013", "nombre": "Cambio de módulo · Apple",
         "activo": True, "precio_por_modelo": True,
         "clase_codigo": "CR-002", "clase_nombre": "Cambio de módulo",
         "clase_activa": True, "variante_codigo": "APPLE",
         "variante_nombre": "Apple", "alcance_marca": "APPLE",
         "precios": {"MOD-0003": "111.00"},
         "compatibles": ["MOD-0002", "MOD-0003", "MOD-0004", "MOD-0005"]},
        {"codigo": "TR-014", "nombre": "Cambio de módulo · Multimarca",
         "activo": True, "precio_por_modelo": True,
         "clase_codigo": "CR-002", "clase_nombre": "Cambio de módulo",
         "clase_activa": True, "variante_codigo": "MULTIMARCA",
         "variante_nombre": "Multimarca", "alcance_marca": "OTRAS_MARCAS",
         "precios": {}, "compatibles": []},
        {"codigo": "TR-018", "nombre": "Limpieza externa · Apple",
         "activo": True, "precio_por_modelo": True,
         "clase_codigo": "CR-006", "clase_nombre": "Limpieza externa",
         "clase_activa": True, "variante_codigo": "APPLE",
         "variante_nombre": "Apple", "alcance_marca": "APPLE",
         "precios": {}, "compatibles": ["MOD-0003"]},
        {"codigo": "TR-019", "nombre": "Limpieza interna · Apple",
         "activo": True, "precio_por_modelo": True,
         "clase_codigo": "CR-007", "clase_nombre": "Limpieza interna",
         "clase_activa": True, "variante_codigo": "APPLE",
         "variante_nombre": "Apple", "alcance_marca": "APPLE",
         "precios": {}, "compatibles": ["MOD-0003"]},
        {"codigo": "TR-OTROS", "nombre": "Otros · Reparación no tipificada",
         "activo": True, "precio_por_modelo": False, "clase_codigo": None,
         "clase_nombre": None, "clase_activa": True,
         "variante_codigo": None, "variante_nombre": None,
         "alcance_marca": None, "precios": {}, "compatibles": []},
    ],
}

# Matriz ficticia: columna B batería (ambigua: Apple y Apple-express),
# C módulo, D limpieza (ambigua), E notas.
FILAS = [
    ["Modelo", "Cambio de batería", "Cambio de módulo", "Limpieza",
     "Notas"],
    ["iPhone 8", 100, 200, None, None],
    ["iPhone 11", "CONSULTAR", 111, "$ 50", "ver"],
    ["iPhone 11 Pro", "NO HAY", "$ 1.000", None, None],
    ["iPhone 12", "falta", 0, None, None],
    ["iPhone 8 Plus / iPhone 12", "300", "-", None, None],
    ["iPhone 99", 400, None, None, None],
]


@pytest.fixture
def entradas(tmp_path: Path) -> dict[str, Path]:
    catalogo = tmp_path / "catalogo.json"
    catalogo.write_text(
        json.dumps({"rows": [{"catalogo": CATALOGO}]}), encoding="utf-8"
    )
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Precios"
    for fila in FILAS:
        hoja.append(fila)
    # Celda combinada de precio: C6:C7 (el agrupado y el iPhone 99).
    matriz = tmp_path / "matriz.xlsx"
    libro.save(matriz)
    return {
        "catalogo": catalogo,
        "matriz": matriz,
        "correspondencias": tmp_path / "correspondencias",
        "salida": tmp_path / "salida",
    }


def _leer(ruta: Path) -> list[dict[str, str]]:
    return n.leer_csv(ruta)


def _escribir(ruta: Path, campos, filas) -> None:
    n.escribir_tabla(ruta, campos, filas)


def _base(entradas) -> list[str]:
    return [
        "--matriz", str(entradas["matriz"]),
        "--catalogo", str(entradas["catalogo"]),
    ]


# --- Estado comercial --------------------------------------------------------


@pytest.mark.parametrize(
    ("valor", "estado", "precio"),
    [
        (Decimal("85000"), n.PRECIO, Decimal("85000.00")),
        ("$ 85.000", n.PRECIO, Decimal("85000.00")),
        ("85.000,50", n.PRECIO, Decimal("85000.50")),
        ("CONSULTAR", n.CONSULTAR, None),
        ("consultar ", n.CONSULTAR, None),
        ("No hay", n.NO_HAY, None),
        ("FALTA", n.FALTA, None),
        (None, n.VACIO, None),
        ("   ", n.VACIO, None),
        (Decimal("0"), n.CERO, Decimal("0.00")),
        ("0", n.CERO, Decimal("0.00")),
        ("-", n.NO_RECONOCIDO, None),
        ("1000 / 1200", n.NO_RECONOCIDO, None),
        ("80,000", n.NO_RECONOCIDO, None),
        ("consultar precio", n.NO_RECONOCIDO, None),
    ],
)
def test_clasificar_no_convierte_textos_en_cero(valor, estado, precio):
    resultado = n.clasificar(valor)
    assert resultado.estado == estado
    assert resultado.precio == precio


def test_valor_original_se_conserva():
    assert n.texto_original(Decimal("85000.0")) == "85000"
    assert n.texto_original(Decimal("85000.5")) == "85000.5"
    assert n.texto_original("  NO HAY ") == "NO HAY"


# --- Propuesta de correspondencias -------------------------------------------


def test_proponer_solo_coincidencias_exactas(entradas):
    codigo = n.main(
        ["proponer", *_base(entradas), "--salida",
         str(entradas["correspondencias"])]
    )
    assert codigo == 0
    modelos = {
        m["etiqueta_matriz"]: m
        for m in _leer(entradas["correspondencias"] / n.ARCHIVO_MODELOS)
    }
    assert modelos["iPhone 11"]["modelo_codigo"] == "MOD-0003"
    assert modelos["iPhone 11"]["estado"] == n.PROPUESTA_EXACTA
    assert modelos["iPhone 11 Pro"]["modelo_codigo"] == "MOD-0004"
    agrupado = modelos["iPhone 8 Plus / iPhone 12"]
    assert agrupado["estado"] == n.PENDIENTE
    assert agrupado["modelo_codigo"] == ""
    assert "agrupado" in agrupado["nota"]
    assert modelos["iPhone 99"]["estado"] == n.PENDIENTE

    columnas = {
        c["columna"]: c
        for c in _leer(entradas["correspondencias"] / n.ARCHIVO_COLUMNAS)
    }
    # Batería tiene dos variantes importables: no se elige ninguna.
    assert columnas["B"]["estado"] == n.PENDIENTE
    assert columnas["B"]["tipo_codigo"] == ""
    assert "TR-010" in columnas["B"]["nota"]
    assert "TR-011" in columnas["B"]["nota"]
    # Módulo: una sola variante importable (Multimarca no se importa).
    assert columnas["C"]["tipo_codigo"] == "TR-013"
    assert columnas["C"]["estado"] == n.PROPUESTA_EXACTA
    # «Limpieza» no coincide con externa ni interna: no se inventa.
    assert columnas["D"]["estado"] == n.PENDIENTE
    assert columnas["D"]["tipo_codigo"] == ""
    assert (entradas["correspondencias"] / "catalogo_referencia.csv").exists()


def test_proponer_no_pisa_correspondencias_revisadas(entradas):
    args = ["proponer", *_base(entradas), "--salida",
            str(entradas["correspondencias"])]
    assert n.main(args) == 0
    assert n.main(args) == 2


def test_salida_dentro_del_repositorio_se_rechaza(entradas):
    destino = n.RAIZ_REPO / "salida_precios_prueba"
    codigo = n.main(["proponer", *_base(entradas), "--salida", str(destino)])
    assert codigo == 2
    assert not destino.exists()


# --- Normalizacion -----------------------------------------------------------


def _confirmar(entradas, *, columna_b: str | None = None) -> None:
    carpeta = entradas["correspondencias"]
    carpeta.mkdir(parents=True, exist_ok=True)
    _escribir(
        carpeta / n.ARCHIVO_MODELOS,
        n.CAMPOS_MODELOS,
        [
            {"etiqueta_matriz": "iPhone 8", "modelo_codigo": "MOD-0001",
             "estado": n.CONFIRMADA},
            {"etiqueta_matriz": "iPhone 11", "modelo_codigo": "MOD-0003",
             "estado": n.CONFIRMADA},
            {"etiqueta_matriz": "iPhone 11 Pro", "modelo_codigo": "MOD-0004",
             "estado": n.CONFIRMADA},
            {"etiqueta_matriz": "iPhone 12", "modelo_codigo": "MOD-0005",
             "estado": n.PROPUESTA_EXACTA},
            # Agrupado: cada MOD confirmado por separado.
            {"etiqueta_matriz": "iPhone 8 Plus / iPhone 12",
             "modelo_codigo": "MOD-0002", "estado": n.CONFIRMADA},
            {"etiqueta_matriz": "iPhone 8 Plus / iPhone 12",
             "modelo_codigo": "MOD-0005", "estado": n.CONFIRMADA},
            {"etiqueta_matriz": "iPhone 99", "estado": n.PENDIENTE},
        ],
    )
    _escribir(
        carpeta / n.ARCHIVO_COLUMNAS,
        n.CAMPOS_COLUMNAS,
        [
            {"columna": "B", "encabezado_matriz": "Cambio de batería",
             "tipo_codigo": columna_b or "",
             "estado": n.CONFIRMADA if columna_b else n.PENDIENTE},
            {"columna": "C", "encabezado_matriz": "Cambio de módulo",
             "tipo_codigo": "TR-013", "estado": n.CONFIRMADA},
            {"columna": "D", "encabezado_matriz": "Limpieza",
             "estado": n.PENDIENTE},
            {"columna": "E", "encabezado_matriz": "Notas",
             "estado": n.IGNORAR},
        ],
    )


def _normalizar(entradas) -> int:
    return n.main(
        ["normalizar", *_base(entradas),
         "--correspondencias", str(entradas["correspondencias"]),
         "--salida", str(entradas["salida"])]
    )


def _registros(entradas, archivo="precios_normalizados.csv"):
    return {
        (r["celda"], r["modelo_codigo"]): r
        for r in _leer(entradas["salida"] / archivo)
    }


def test_normalizar_separa_importables_y_decisiones(entradas):
    _confirmar(entradas, columna_b="TR-010")
    assert _normalizar(entradas) == 0
    r = _registros(entradas)

    # Precio con compatibilidad: importable, con todos los datos.
    bateria_agrupado = r[("B6", "MOD-0002")]
    assert bateria_agrupado["estado_validacion"] == n.IMPORTABLE
    assert bateria_agrupado["tipo_codigo"] == "TR-010"
    assert bateria_agrupado["tipo_reparacion"] == "Cambio de batería"
    assert bateria_agrupado["variante"] == "Apple"
    assert bateria_agrupado["valor_original"] == "300"
    assert bateria_agrupado["precio"] == "300,00"
    assert bateria_agrupado["estado_comercial"] == n.PRECIO
    assert bateria_agrupado["compatibilidad_activa"] == "SI"
    assert "agrupado" in bateria_agrupado["motivo"]
    assert r[("B6", "MOD-0005")]["estado_validacion"] == n.IMPORTABLE

    # Sin compatibilidad activa: no se importa ni se crea nada.
    sin_compat = r[("B2", "MOD-0001")]
    assert sin_compat["estado_validacion"] == n.REQUIERE_DECISION
    assert sin_compat["compatibilidad_activa"] == "NO"
    assert "D6" in sin_compat["motivo"]

    # Estados especiales: se conservan, nunca son un precio.
    for celda, estado in (("B3", n.CONSULTAR), ("B4", n.NO_HAY)):
        registro = next(v for k, v in r.items() if k[0] == celda)
        assert registro["estado_comercial"] == estado
        assert registro["precio"] == ""
        assert registro["estado_validacion"] == n.REQUIERE_DECISION
    cero = r[("C5", "")]
    assert cero["estado_comercial"] == n.CERO
    assert cero["estado_validacion"] == n.REQUIERE_DECISION

    # Igual al precio vigente: sin cambio.
    assert r[("C3", "MOD-0003")]["estado_validacion"] == n.SIN_CAMBIO
    assert r[("C4", "MOD-0004")]["precio"] == "1000,00"
    assert r[("C4", "MOD-0004")]["estado_validacion"] == n.IMPORTABLE

    # Modelo solo propuesto (iPhone 12) y modelo desconocido: decisión.
    assert "sin correspondencia confirmada" in r[("B5", "")]["motivo"]
    assert r[("B7", "")]["estado_validacion"] == n.REQUIERE_DECISION

    # Columna pendiente (Limpieza): no se asigna a externa ni interna.
    limpieza = r[("D3", "MOD-0003")]
    assert limpieza["estado_validacion"] == n.REQUIERE_DECISION
    assert limpieza["tipo_codigo"] == ""
    # Columna ignorada: no aparece.
    assert not any(k[0].startswith("E") for k in r)
    # Celda vacía: sin efecto.
    assert r[("D2", "MOD-0001")]["estado_validacion"] == n.SIN_EFECTO

    importables = _registros(entradas, "importables.csv")
    decisiones = _registros(entradas, "requieren_decision.csv")
    assert set(importables).isdisjoint(decisiones)
    assert {v["estado_validacion"] for v in importables.values()} == {
        n.IMPORTABLE, n.SIN_CAMBIO
    }


def test_matriz_importable_pasa_la_vista_previa_del_importador(entradas):
    _confirmar(entradas, columna_b="TR-010")
    assert _normalizar(entradas) == 0
    resumen = json.loads(
        (entradas["salida"] / "resumen.json").read_text(encoding="utf-8")
    )
    verificacion = resumen["verificacion_importador"]
    assert verificacion["errores"] == []
    assert resumen["lista_para_vista_previa_uat"] is True
    importables = [
        v for v in _registros(entradas, "importables.csv").values()
        if v["estado_validacion"] == n.IMPORTABLE
    ]
    assert verificacion["nuevos"] + verificacion["actualizados"] == len(
        importables
    )
    assert verificacion["sin_cambio"] == 1
    # La matriz solo lleva códigos MOD y TR, y ningún estado especial.
    texto = (entradas["salida"] / "matriz_importable.csv").read_bytes()
    filas = list(
        csv.reader(io.StringIO(texto.decode("utf-8-sig")), delimiter=";")
    )
    assert filas[0][:2] == ["Modelo", "Nombre del modelo"]
    assert all(c.startswith("TR-") for c in filas[0][2:])
    assert all(f[0].startswith("MOD-") for f in filas[1:])
    contenido = texto.decode("utf-8-sig").upper()
    assert "CONSULTAR" not in contenido and "NO HAY" not in contenido


def test_columna_ambigua_sin_confirmar_no_se_importa(entradas):
    _confirmar(entradas, columna_b=None)
    assert _normalizar(entradas) == 0
    r = _registros(entradas)
    assert all(
        v["estado_validacion"] != n.IMPORTABLE
        for k, v in r.items()
        if k[0].startswith("B")
    )


def test_tr_en_dos_columnas_es_ambiguo(entradas):
    _confirmar(entradas, columna_b="TR-013")
    assert _normalizar(entradas) == 0
    r = _registros(entradas)
    assert "varias columnas" in r[("C4", "MOD-0004")]["motivo"]
    assert all(
        v["estado_validacion"] != n.IMPORTABLE
        for k, v in r.items()
        if k[0][0] in "BC"
    )


def test_encabezado_cambiado_invalida_la_correspondencia(entradas):
    _confirmar(entradas, columna_b="TR-010")
    columnas = entradas["correspondencias"] / n.ARCHIVO_COLUMNAS
    filas = _leer(columnas)
    filas[1]["encabezado_matriz"] = "Cambio de pantalla"
    _escribir(columnas, n.CAMPOS_COLUMNAS, filas)
    assert _normalizar(entradas) == 0
    assert "encabezado cambio" in _registros(entradas)[("C4", "MOD-0004")][
        "motivo"
    ]


def test_codigo_confirmado_inexistente_detiene(entradas):
    _confirmar(entradas, columna_b="TR-999")
    assert _normalizar(entradas) == 2


def test_celda_combinada_requiere_revision(tmp_path, entradas):
    libro = Workbook()
    hoja = libro.active
    for fila in FILAS[:4]:
        hoja.append(fila)
    hoja.merge_cells("C3:C4")
    libro.save(entradas["matriz"])
    _confirmar(entradas, columna_b="TR-010")
    assert _normalizar(entradas) == 0
    r = _registros(entradas)
    for clave in (("C3", "MOD-0003"), ("C4", "MOD-0004")):
        assert r[clave]["estado_validacion"] == n.REQUIERE_DECISION
        assert "celda combinada" in r[clave]["motivo"]


# --- Formato miles-coma (la hoja de Google del negocio) ----------------------


@pytest.mark.parametrize(
    ("valor", "estado", "precio"),
    [
        ("$67,800", n.PRECIO, Decimal("67800.00")),
        ("$38,400.00", n.PRECIO, Decimal("38400.00")),
        ("$ 1,234,567.5", n.PRECIO, Decimal("1234567.50")),
        ("115000", n.PRECIO, Decimal("115000.00")),
        ("$189", n.PRECIO, Decimal("189.00")),
        (Decimal("85000"), n.PRECIO, Decimal("85000.00")),
        ("$0.00", n.CERO, Decimal("0.00")),
        # Otros formatos no se reinterpretan: quedan sin precio.
        ("80.000", n.NO_RECONOCIDO, None),
        ("1.000,50", n.NO_RECONOCIDO, None),
        ("80,00", n.NO_RECONOCIDO, None),
        ("1,2345", n.NO_RECONOCIDO, None),
        ("$67,800.123", n.NO_RECONOCIDO, None),
        ("$-5", n.NO_RECONOCIDO, None),
        ("1000 / 1200", n.NO_RECONOCIDO, None),
        ("NO TIENEN", n.NO_TIENEN, None),
        ("CONSULTAR", n.CONSULTAR, None),
        ("", n.VACIO, None),
    ],
)
def test_clasificar_miles_coma(valor, estado, precio):
    resultado = n.clasificar(valor, n.FORMATO_MILES_COMA)
    assert resultado.estado == estado
    assert resultado.precio == precio


def test_sin_elegir_el_formato_la_coma_de_miles_se_rechaza():
    assert n.clasificar("$67,800").estado == n.NO_RECONOCIDO
    assert n.clasificar("$38,400.00").estado == n.NO_RECONOCIDO
    assert n.clasificar("no tienen").estado == n.NO_TIENEN


def test_formato_desconocido_falla():
    with pytest.raises(ValueError):
        n.clasificar("$1,000", "otro")


def _matriz_miles_coma(entradas) -> None:
    """CSV como el de la exportacion de Google, con importes ficticios."""
    destino = entradas["matriz"].with_suffix(".csv")
    with open(destino, "w", encoding="utf-8", newline="") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(["TITULO", "", "", "", ""])
        escritor.writerow(
            ["MODELOS:", "Cambio de batería", "Cambio de módulo",
             "Limpieza externa", ""]
        )
        escritor.writerow(
            ["iPhone 11", "$1,000", "$2,500.00", "NO TIENEN", "nota x"]
        )
        escritor.writerow(
            ["iPhone 11 Pro", "$1,200", "1.000", "NO TIENEN", ""]
        )
    entradas["matriz"] = destino
    carpeta = entradas["correspondencias"]
    carpeta.mkdir(parents=True, exist_ok=True)
    _escribir(
        carpeta / n.ARCHIVO_MODELOS,
        n.CAMPOS_MODELOS,
        [
            {"etiqueta_matriz": "iPhone 11", "modelo_codigo": "MOD-0003",
             "estado": n.CONFIRMADA},
            {"etiqueta_matriz": "iPhone 11 Pro", "modelo_codigo": "MOD-0004",
             "estado": n.CONFIRMADA},
        ],
    )
    _escribir(
        carpeta / n.ARCHIVO_COLUMNAS,
        n.CAMPOS_COLUMNAS,
        [
            {"columna": "B", "encabezado_matriz": "Cambio de batería",
             "tipo_codigo": "TR-010", "estado": n.CONFIRMADA},
            {"columna": "C", "encabezado_matriz": "Cambio de módulo",
             "tipo_codigo": "TR-013", "estado": n.CONFIRMADA},
            {"columna": "D", "encabezado_matriz": "Limpieza externa",
             "tipo_codigo": "TR-018", "estado": n.CONFIRMADA},
            {"columna": "E", "encabezado_matriz": "", "estado": n.IGNORAR},
        ],
    )


def _normalizar_miles_coma(entradas, *formato: str) -> int:
    return n.main(
        ["normalizar", *_base(entradas), "--fila-encabezado", "2",
         "--correspondencias", str(entradas["correspondencias"]),
         "--salida", str(entradas["salida"]), *formato]
    )


def test_normalizar_miles_coma_conserva_el_original(entradas):
    _matriz_miles_coma(entradas)
    codigo = _normalizar_miles_coma(
        entradas, "--formato-importes", n.FORMATO_MILES_COMA
    )
    assert codigo == 0
    r = _registros(entradas)

    bateria = r[("B3", "MOD-0003")]
    assert bateria["valor_original"] == "$1,000"
    assert bateria["precio"] == "1000,00"
    assert bateria["estado_validacion"] == n.IMPORTABLE
    assert r[("C3", "MOD-0003")]["valor_original"] == "$2,500.00"
    assert r[("C3", "MOD-0003")]["precio"] == "2500,00"
    # «1.000» no sigue el formato elegido: no se adivina.
    punto = r[("C4", "MOD-0004")]
    assert punto["estado_comercial"] == n.NO_RECONOCIDO
    assert punto["precio"] == ""
    assert punto["estado_validacion"] == n.REQUIERE_DECISION

    # NO TIENEN sin compatibilidad: sin efecto. Con compatibilidad: revisar.
    sin_compat = r[("D4", "MOD-0004")]
    assert sin_compat["estado_comercial"] == n.NO_TIENEN
    assert sin_compat["estado_validacion"] == n.SIN_EFECTO
    assert sin_compat["precio"] == ""
    con_compat = r[("D3", "MOD-0003")]
    assert con_compat["estado_validacion"] == n.REQUIERE_DECISION
    assert "compatibilidad activa" in con_compat["motivo"]

    # La columna ignorada no se importa, pero su contenido se conserva.
    assert not any(k[0].startswith("E") for k in r)
    ignoradas = _leer(entradas["salida"] / "celdas_ignoradas.csv")
    assert [(i["celda"], i["valor_original"]) for i in ignoradas] == [
        ("E3", "nota x")
    ]

    resumen = json.loads(
        (entradas["salida"] / "resumen.json").read_text(encoding="utf-8")
    )
    assert resumen["matriz"]["formato_importes"] == n.FORMATO_MILES_COMA
    assert resumen["importables_sin_compatibilidad_activa"] == []
    assert resumen["lista_para_vista_previa_uat"] is True
    verificacion = resumen["verificacion_importador"]
    assert verificacion["errores"] == []
    assert verificacion["nuevos"] + verificacion["actualizados"] == 3


def test_misma_matriz_sin_el_formato_no_importa_nada(entradas):
    _matriz_miles_coma(entradas)
    assert _normalizar_miles_coma(entradas) == 0
    r = _registros(entradas)
    # Con las reglas del importador la coma de miles es ambigua: sin precio.
    for clave in (("B3", "MOD-0003"), ("C3", "MOD-0003"), ("B4", "MOD-0004")):
        assert r[clave]["estado_comercial"] == n.NO_RECONOCIDO
        assert r[clave]["estado_validacion"] == n.REQUIERE_DECISION
    # «1.000» si es un importe del importador (punto de miles).
    assert r[("C4", "MOD-0004")]["precio"] == "1000,00"
