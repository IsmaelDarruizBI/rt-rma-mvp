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
        "tipos": 15,
        "variantes": 3,
        "tipos_variante": 7,
        "modelos": 27,
        "modelos_apple_inicial": 27,
        "compatibilidades": 108,
        "compatibilidades_excluidas": 0,
        "compatibilidades_apple": 108,
        "compatibilidades_listado": 0,
        "equivalencias": 3,
        "equivalencias_aprobadas": 0,
        "pendientes_de_normalizar": 3,
    }
    # Los 11 Tipos sin variantes quedan advertidos, no inventados.
    assert sum("no tiene variantes" in a for a in informe.advertencias) == 11
    assert [p["estado"] for p in informe.pendientes] == [
        "REVISAR",
        "REVISAR",
        "AMBIGUA",
    ]


def test_apple_express_solo_donde_el_tipo_la_tiene():
    filas = carga.generar_compatibilidades(carga.leer())
    por_combinacion = {}
    for fila in filas:
        clave = (fila["tipo"], fila["variante"])
        por_combinacion[clave] = por_combinacion.get(clave, 0) + 1
    assert por_combinacion == {
        ("CR-001", "APPLE"): 27,
        ("CR-001", "APPLE_EXPRESS"): 27,
        ("CR-002", "APPLE"): 27,
        ("CR-003", "APPLE"): 27,
    }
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
    ]


def test_el_plan_lleva_solo_lo_incluido():
    plan = carga.construir_plan(carga.leer())
    assert len(plan["clases"]) == 15
    assert len(plan["compatibilidades"]) == 108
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
        e.startswith("Modelo repetido: apple iphone xr") for e in errores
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
    carga.escribir_compatibilidades(
        carga.generar_compatibilidades(carga.leer(copia)), copia
    )
    informe = carga.validar(carga.leer(copia))
    assert informe.errores == []
    assert informe.cantidades["compatibilidades_listado"] == 4
    assert informe.cantidades["compatibilidades_excluidas"] == 1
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
