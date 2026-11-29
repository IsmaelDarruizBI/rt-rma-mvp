"""Catalogo de reparaciones: archivos de carga y compatibilidad (DEC-AJ-31
a 33). Sin base: la aplicacion de la carga se prueba en
``tests/postgres/test_catalogo_reparaciones_postgres.py``."""

import csv
import json
import shutil
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.domain.models import AlcanceMarca, TipoReparacion
from app.services.compatibilidad import (
    TrabajoIncompatibleError,
    compatibilidad_verificada,
    es_compatible,
    tipos_compatibles,
)
from scripts import catalogo_reparaciones as carga


@pytest.fixture
def copia(tmp_path):
    """Los archivos versionados, copiados para poder romperlos."""
    destino = tmp_path / "catalogo"
    shutil.copytree(carga.DIRECTORIO, destino)
    return destino


def _filas(ruta):
    with ruta.open(encoding="utf-8", newline="") as archivo:
        return list(csv.DictReader(archivo))


def _escribir(ruta, filas, columnas):
    with ruta.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, columnas, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(filas)


# --- Archivos versionados ----------------------------------------------------


def test_los_archivos_versionados_son_validos():
    informe = carga.validar(carga.leer())
    assert informe.errores == []
    assert informe.cantidades == {
        "tipos": 17,
        "variantes": 3,
        "tipos_variante": 22,
        "modelos": 27,
        "modelos_apple_inicial": 27,
        "compatibilidades": 433,
        "compatibilidades_excluidas": 26,
        "compatibilidades_apple": 433,
        "compatibilidades_listado": 0,
        "equivalencias": 5,
        "equivalencias_aprobadas": 0,
        "pendientes_de_normalizar": 5,
        "equivalencias_por_marca": {
            "LG": 1,
            "Motorola": 1,
            "Samsung": 2,
            "Xiaomi": 1,
        },
        "modelos_propuestos_unicos": 12,
        "modelos_aprobados_unicos": 0,
        "modelos_en_varios_registros": 0,
        "posibles_duplicados": 0,
    }
    # Matriz aprobada completa: ningun Tipo queda sin variantes.
    assert informe.advertencias == []
    assert [p["estado"] for p in informe.pendientes] == [
        "REVISAR",
        "REVISAR",
        "AMBIGUA",
        "REVISAR",
        "REVISAR",
    ]


def test_la_matriz_aprobada_y_su_denominacion_de_origen():
    tipos = carga.leer().tipos["tipos"]
    assert len(tipos) == 17
    combinaciones = [(t["codigo"], v) for t in tipos for v in t["variantes"]]
    assert len(combinaciones) == 22
    assert len(set(combinaciones)) == 22
    flex = next(t for t in tipos if t["codigo"] == "CR-012")
    # El origen se conserva; el nombre canonico ya existia.
    assert flex["denominacion_origen"] == "FLEW BOTON VOLUMEN"
    assert flex["nombre"] == "Flex botón volumen"


def test_apple_express_solo_donde_el_tipo_la_tiene():
    filas = carga.generar_compatibilidades(carga.leer())
    por_combinacion = {}
    for fila in filas:
        clave = (fila["tipo"], fila["variante"])
        por_combinacion[clave] = por_combinacion.get(clave, 0) + 1
    # 17 combinaciones Apple o Apple-express por 27 modelos: 459 (VAL-35
    # suma Diagnostico y Limpieza y mantenimiento).
    assert len(por_combinacion) == 17
    assert set(por_combinacion.values()) == {27}
    assert len(filas) == 459
    assert ("CR-001", "APPLE_EXPRESS") in por_combinacion
    express = [t for (t, v) in por_combinacion if v == "APPLE_EXPRESS"]
    assert express == ["CR-001"]
    # Multimarca nunca sale de un producto: sin equivalencias aprobadas,
    # ninguna compatibilidad Multimarca.
    assert not any(f["variante"] == "MULTIMARCA" for f in filas)


def test_las_descripciones_originales_se_conservan():
    originales = [
        f["descripcion_original"] for f in carga.leer().equivalencias
    ]
    assert originales == [
        "SAM A35 INCELL C/MARCO",
        "MOTO G04/G04S/G24/E14 PREMIUM c/MARCO",
        "XIAOMI REDMI NOTE 11 4G/11S SVC OLED C/MARCO",
        "SAMSUNG A32 4G A325F SVC OLED c/MARCO",
        "LG K42/ K52/ K62/ K62 PLUS ORI",
    ]
    # Son los ejemplos de los pedidos, tal como se recibieron.
    ejemplos = (
        carga.DIRECTORIO / "origen" / "ejemplos_modulos_multimarca.txt"
    )
    assert sorted(carga.leer_origen(ejemplos)) == sorted(originales)


def test_el_plan_lleva_solo_lo_incluido():
    plan = carga.construir_plan(carga.leer())
    assert len(plan["clases"]) == 17
    assert sum(len(c["variantes"]) for c in plan["clases"]) == 22
    # Botón home: 26 excluidas (solo el iPhone 8 Plus tiene botón home).
    assert len(plan["compatibilidades"]) == 433
    assert len(plan["huella"]) == 64


# --- Validaciones ------------------------------------------------------------


def test_detecta_codigos_y_modelos_repetidos(copia):
    tipos = json.loads((copia / carga.TIPOS).read_text(encoding="utf-8"))
    tipos["tipos"].append(dict(tipos["tipos"][0], nombre="Otro"))
    (copia / carga.TIPOS).write_text(json.dumps(tipos), encoding="utf-8")
    modelos = _filas(copia / carga.MODELOS)
    modelos.append(dict(modelos[2], denominacion="iPhone XR bis"))
    modelos.append(
        {
            "marca": "Samsung",
            "modelo": "A35 INCELL C/MARCO",
            "variante": "",
            "denominacion": "",
            "grupo": "",
        }
    )
    _escribir(copia / carga.MODELOS, modelos, carga.COLUMNAS_MODELOS)
    errores = carga.validar(carga.leer(copia)).errores
    assert "Tipo repetido: CR-001." in errores
    assert any(
        e.startswith("Modelo repetido: apple xr") for e in errores
    )
    assert any("parece una descripcion de repuesto" in e for e in errores)


def test_detecta_combinaciones_repetidas_y_sin_respaldo(copia):
    filas = _filas(copia / carga.COMPATIBILIDADES)
    filas.append(dict(filas[0]))
    filas.append(
        dict(
            filas[0],
            tipo="CR-002",
            variante="MULTIMARCA",
            marca="Apple",
            origen=carga.ORIGEN_LISTADO,
            referencia="inventada",
        )
    )
    _escribir(
        copia / carga.COMPATIBILIDADES, filas, carga.COLUMNAS_COMPATIBILIDADES
    )
    errores = carga.validar(carga.leer(copia)).errores
    assert any(
        e.startswith("Combinacion repetida: CR-001/APPLE") for e in errores
    )
    assert any("la variante no admite esa marca" in e for e in errores)
    assert any("sin una equivalencia aprobada" in e for e in errores)
    assert any("no coincide con lo que generan" in e for e in errores)


def test_detecta_registros_de_origen_repetidos_y_referencias(copia):
    filas = _filas(copia / carga.EQUIVALENCIAS)
    filas.append(dict(filas[0]))
    filas.append(
        dict(
            filas[1],
            descripcion_original="MOTO G04 C/MARCO",
            estado="APROBADA",
            modelos="Moto G04",
        )
    )
    _escribir(copia / carga.EQUIVALENCIAS, filas, carga.COLUMNAS_EQUIVALENCIAS)
    errores = carga.validar(carga.leer(copia)).errores
    repetido = "Registro repetido en el origen: «SAM A35 INCELL C/MARCO»."
    assert repetido in errores
    # Aprobada, pero el modelo normalizado no esta en modelos.csv.
    assert any("«Moto G04» no esta en modelos.csv" in e for e in errores)


def test_una_equivalencia_aprobada_genera_sus_compatibilidades(copia):
    modelos = _filas(copia / carga.MODELOS)
    for nombre in ("Moto G04", "Moto G04s", "Moto G24", "Moto E14"):
        modelos.append(
            {
                "marca": "Motorola",
                "modelo": nombre,
                "variante": "",
                "denominacion": "",
                "grupo": "MULTIMARCA",
            }
        )
    _escribir(copia / carga.MODELOS, modelos, carga.COLUMNAS_MODELOS)
    filas = _filas(copia / carga.EQUIVALENCIAS)
    filas[1]["estado"] = "APROBADA"
    _escribir(copia / carga.EQUIVALENCIAS, filas, carga.COLUMNAS_EQUIVALENCIAS)
    archivos = carga.leer(copia)
    # Excluir a mano un modelo Apple: se conserva al regenerar.
    compat = archivos.compatibilidades
    compat[0]["incluir"] = "no"
    carga.escribir_compatibilidades(compat, copia)
    carga.generar_archivos(copia)
    informe = carga.validar(carga.leer(copia))
    assert informe.errores == []
    assert informe.cantidades["compatibilidades_listado"] == 4
    assert informe.cantidades["compatibilidades_excluidas"] == 27
    # Un registro con cuatro modelos: cuatro compatibilidades, la misma
    # referencia original.
    listado = [
        f
        for f in _filas(copia / carga.COMPATIBILIDADES)
        if f["origen"] == carga.ORIGEN_LISTADO
    ]
    assert {f["referencia"] for f in listado} == {
        "MOTO G04/G04S/G24/E14 PREMIUM c/MARCO"
    }
    # Regenerar otra vez no cambia nada (idempotente).
    antes = (copia / carga.COMPATIBILIDADES).read_text(encoding="utf-8")
    carga.escribir_compatibilidades(
        carga.generar_compatibilidades(carga.leer(copia)), copia
    )
    despues = (copia / carga.COMPATIBILIDADES).read_text(encoding="utf-8")
    assert despues == antes


def test_propone_sin_aprobar_y_marca_lo_ambiguo():
    def p(texto):
        return carga.proponer(
            texto, tipo="CR-002", variante="MULTIMARCA", repuesto="Módulo"
        )

    samsung = p("SAM A35 INCELL C/MARCO")
    assert (samsung["marca"], samsung["modelos"], samsung["calidad"]) == (
        "Samsung",
        "Galaxy A35",
        "INCELL",
    )
    assert (samsung["marco"], samsung["estado"]) == ("Con marco", "REVISAR")
    moto = p("MOTO G04/G04S/G24/E14 PREMIUM c/MARCO")
    assert moto["modelos"] == "Moto G04|Moto G04S|Moto G24|Moto E14"
    original = "MOTO G04/G04S/G24/E14 PREMIUM c/MARCO"
    assert moto["descripcion_original"] == original
    xiaomi = p("XIAOMI REDMI NOTE 11 4G/11S SVC OLED C/MARCO")
    assert xiaomi["modelos"] == "Redmi Note 11 4G|Redmi Note 11S"
    assert xiaomi["calidad"] == "SVC OLED"
    assert xiaomi["estado"] == "AMBIGUA"
    assert p("NOKIA 3310 ORIGINAL")["estado"] == "AMBIGUA"


def test_samsung_con_numero_de_modelo_y_lg_con_espacios():
    samsung = carga.proponer(
        "SAMSUNG A32 4G A325F SVC OLED c/MARCO",
        tipo="CR-002",
        variante="MULTIMARCA",
        repuesto="Módulo",
    )
    # El numero de modelo aclara la red: no es ambiguo.
    assert (samsung["modelos"], samsung["numeros_modelo"]) == (
        "Galaxy A32 4G",
        "A325F",
    )
    assert (samsung["calidad"], samsung["estado"]) == ("SVC OLED", "REVISAR")
    lg = carga.proponer(
        "LG K42/ K52/ K62/ K62 PLUS ORI",
        tipo="CR-002",
        variante="MULTIMARCA",
        repuesto="Módulo",
    )
    assert lg["modelos"] == "K42|K52|K62|K62 Plus"
    assert (lg["calidad"], lg["marco"], lg["insumo_id"]) == ("ORI", "", "")


def test_el_listado_se_lee_sin_modificar_en_txt_csv_y_xlsx(tmp_path):
    import openpyxl  # noqa: PLC0415

    textos = ["SAM A35 INCELL C/MARCO ", "LG K42/ K52/ K62/ K62 PLUS ORI"]
    txt = tmp_path / "origen.txt"
    txt.write_text("\n".join(textos) + "\n\n", encoding="utf-8")
    assert carga.leer_origen(txt) == textos
    csv_ = tmp_path / "origen.csv"
    _escribir(
        csv_,
        [{"codigo": "1", "descripcion": t} for t in textos],
        ("codigo", "descripcion"),
    )
    assert carga.leer_origen(csv_) == textos
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.append(["Articulo", "Detalle del producto"])
    for i, texto in enumerate(textos):
        hoja.append([i, texto])
    xlsx = tmp_path / "origen.xlsx"
    libro.save(xlsx)
    assert carga.leer_origen(xlsx, "Detalle del producto") == textos
    with pytest.raises(ValueError):
        carga.leer_origen(xlsx, "No existe")


def test_procesar_detecta_repetidos_y_posibles_duplicados():
    archivos = carga.leer()
    resultado = carga.procesar_origen(
        archivos,
        [
            "SAM A35 INCELL C/MARCO",  # ya estaba
            "MOTO G84 OLED C/MARCO",
            "MOTO G84 OLED C/MARCO",  # repetido en el listado
            "moto g84  oled c / marco",  # posible duplicado: no se fusiona
            "NOKIA 3310 ORIGINAL",
        ],
        tipo="CR-002",
        variante="MULTIMARCA",
        repuesto="Módulo",
    )
    resumen = resultado["resumen"]
    assert resumen["procesadas"] == 5
    assert resumen["ya_estaban"] == 1
    assert resumen["repetidas_en_el_listado"] == 1
    assert resumen["propuestas_nuevas"] == 3
    assert resumen["posibles_duplicados"] == 1
    assert resumen["por_marca"] == {"(sin marca)": 1, "Motorola": 2}
    assert resumen["por_estado"] == {"AMBIGUA": 1, "REVISAR": 2}
    observaciones = [f["observacion"] for f in resultado["nuevas"]]
    assert sum("Posible duplicado" in o for o in observaciones) == 2
    # Nunca se aprueba sola.
    assert all(f["estado"] != "APROBADA" for f in resultado["nuevas"])


def test_el_archivo_de_pendientes_se_regenera_y_se_valida(copia):
    filas = _filas(copia / carga.EQUIVALENCIAS)
    casi = "sam a35  incell c/marco"
    filas.append(dict(filas[0], descripcion_original=casi))
    _escribir(copia / carga.EQUIVALENCIAS, filas, carga.COLUMNAS_EQUIVALENCIAS)
    informe = carga.validar(carga.leer(copia))
    no_coincide = "no coincide con las equivalencias"
    assert any(no_coincide in e for e in informe.errores)
    assert any("Posible registro repetido" in a for a in informe.advertencias)
    archivos = carga.leer(copia)
    carga.escribir_csv(
        copia / carga.PENDIENTES,
        carga.generar_pendientes(archivos),
        carga.COLUMNAS_PENDIENTES,
    )
    informe = carga.validar(carga.leer(copia))
    assert informe.errores == []
    pendientes = _filas(copia / carga.PENDIENTES)
    assert len(pendientes) == 6
    assert "Posible duplicado" in pendientes[0]["motivo"]


def test_un_insumo_futuro_se_valida_sin_crearlo(copia):
    filas = _filas(copia / carga.EQUIVALENCIAS)
    filas[0]["insumo_id"] = "SKU-1"
    _escribir(copia / carga.EQUIVALENCIAS, filas, carga.COLUMNAS_EQUIVALENCIAS)
    errores = carga.validar(carga.leer(copia)).errores
    assert any("insumo_id 'SKU-1' invalido" in e for e in errores)


def test_la_carga_solo_contra_un_backend_local(capsys):
    assert carga.host_local("http://127.0.0.1:8000")
    assert not carga.host_local("https://rt-rma-uat.run.app")
    assert carga.main(["cargar", "--api", "https://ejemplo.com"]) == 2
    assert "solo se aplica contra un backend local" in capsys.readouterr().err


# --- Regla de compatibilidad -------------------------------------------------


def _tipo(**datos):
    return TipoReparacion(
        id="TR-010",
        nombre="Cambio de batería · Apple",
        precio=Decimal("0"),
        puntaje=0,
        garantia_dias=90,
        **datos,
    )


CLASIFICADO = {
    "clase_id": "CR-001",
    "variante_id": "APPLE",
    "alcance_marca": AlcanceMarca.APPLE,
    "modelos_compatibles": ("MOD-0010",),
}


def test_un_tipo_sin_clasificar_se_ofrece_para_cualquier_modelo():
    tipo = _tipo()
    assert es_compatible(tipo, modelo_equipo_id="MOD-0099")
    assert es_compatible(tipo, modelo_equipo_id=None, marca="Samsung")
    assert compatibilidad_verificada(tipo, None)


def test_un_tipo_clasificado_solo_con_sus_modelos():
    tipo = _tipo(**CLASIFICADO)
    assert es_compatible(tipo, modelo_equipo_id="MOD-0010")
    assert not es_compatible(tipo, modelo_equipo_id="MOD-0023")
    # Sin modelo identificado: segun la marca de la Variante, sin
    # verificar compatibilidad.
    assert es_compatible(tipo, modelo_equipo_id=None, marca="apple")
    assert not es_compatible(tipo, modelo_equipo_id=None, marca="Samsung")
    assert not compatibilidad_verificada(tipo, None)


def test_la_clasificacion_va_completa():
    with pytest.raises(ValueError):
        _tipo(clase_id="CR-001")


def test_tipos_compatibles_filtra_por_el_equipo_de_la_orden():
    # Solo lee el equipo de la Orden.
    orden = SimpleNamespace(
        equipo=SimpleNamespace(marca="Apple", modelo_tecnico_id="MOD-0010")
    )
    compatible = _tipo(**CLASIFICADO)
    otro = _tipo(**{**CLASIFICADO, "modelos_compatibles": ("MOD-0001",)})
    inactivo = _tipo(**CLASIFICADO, activo=False)
    sin_clase = _tipo(**CLASIFICADO, clase_activa=False)
    libre = _tipo()
    assert tipos_compatibles(
        [compatible, otro, inactivo, sin_clase, libre], orden
    ) == [compatible, libre]
    assert issubclass(TrabajoIncompatibleError, Exception)


def test_la_importacion_de_precios_no_incluye_variantes_multimarca():
    from app.services.importacion_precios import (  # noqa: PLC0415
        es_tipo_importable,
    )

    apple = _tipo(**CLASIFICADO, precio_por_modelo=True)
    multimarca = _tipo(
        **{**CLASIFICADO, "alcance_marca": AlcanceMarca.OTRAS_MARCAS},
        precio_por_modelo=True,
    )
    assert es_tipo_importable(apple)
    assert not es_tipo_importable(multimarca)


def test_boton_home_solo_para_el_iphone_8_plus():
    filas = [
        f
        for f in carga.leer().compatibilidades
        if f["tipo"] == "CR-014" and f["variante"] == "APPLE"
    ]
    assert len(filas) == 27
    incluidas = [
        (f["modelo"], f["variante_modelo"])
        for f in filas
        if f["incluir"] == "si"
    ]
    assert incluidas == [("iPhone 8", "Plus")]


def test_los_vinculos_se_validan_sin_conexion(tmp_path):
    archivos = carga.leer()
    vinculos = carga.leer_vinculos(
        carga.DIRECTORIO / "vinculos" / "rma_validacion.json"
    )
    assert vinculos == [
        {"clase": "CR-001", "variante": "APPLE", "tipo": "TR-003"},
        {"clase": "CR-002", "variante": "APPLE", "tipo": "TR-004"},
    ]
    informe = carga.Informe()
    carga.validar_vinculos(archivos, vinculos, informe)
    assert informe.errores == []
    malos = [
        *vinculos,
        {"clase": "CR-003", "variante": "APPLE", "tipo": "TR-003"},
        {"clase": "CR-015", "variante": "APPLE", "tipo": "TR-009"},
    ]
    informe = carga.Informe()
    carga.validar_vinculos(archivos, malos, informe)
    assert "El Tipo TR-003 se vincula dos veces." in informe.errores
    assert any("CR-015/APPLE" in e for e in informe.errores)
    # La huella cambia con los vinculos del entorno.
    assert carga.construir_plan(archivos)["huella"] != carga.construir_plan(
        archivos, vinculos
    )["huella"]


# --- VAL-35: Diagnostico y Limpieza y mantenimiento --------------------------


def test_val35_diagnostico_y_limpieza_con_apple_y_multimarca():
    tipos = {t["codigo"]: t for t in carga.leer().tipos["tipos"]}
    for codigo, nombre in (
        ("CR-016", "Diagnóstico"),
        ("CR-017", "Limpieza y mantenimiento"),
    ):
        assert tipos[codigo]["nombre"] == nombre
        assert tipos[codigo]["variantes"] == ["APPLE", "MULTIMARCA"]
        assert tipos[codigo]["variantes_confirmadas"] is True


def test_val35_las_27_compatibilidades_apple_de_cada_uno_sin_multimarca():
    filas = carga.leer().compatibilidades
    for codigo in ("CR-016", "CR-017"):
        apple = [
            f for f in filas if f["tipo"] == codigo and f["incluir"] == "si"
        ]
        assert len(apple) == 27
        assert {f["variante"] for f in apple} == {"APPLE"}
        assert {f["referencia"] for f in apple} == {"APPLE_INICIAL"}
        # Multimarca no inventa compatibilidades: sin equivalencias
        # aprobadas, ninguna fila.
        assert not any(
            f["tipo"] == codigo and f["variante"] == "MULTIMARCA"
            for f in filas
        )


def test_val35_las_379_compatibilidades_anteriores_no_cambian():
    filas = carga.leer().compatibilidades
    anteriores = [
        f
        for f in filas
        if f["tipo"] not in ("CR-016", "CR-017") and f["incluir"] == "si"
    ]
    assert len(anteriores) == 379
    # El archivo solo agrega filas al final: las 405 anteriores quedan en el
    # mismo orden (Cambio de modulo y de bateria incluidos).
    assert [f["tipo"] for f in filas[:405]] == [
        f["tipo"] for f in filas[:405] if f["tipo"] < "CR-016"
    ]
    assert len(filas) == 459
