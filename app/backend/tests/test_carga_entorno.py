# ruff: noqa: E501  (SQL y URLs largas)
"""Herramienta de carga aislada del catalogo (scripts/carga_entorno.py),
sin base: entornos permitidos, URL del destino y analisis del inventario."""

import json

import pytest

from scripts import carga_entorno as ce
from scripts import catalogo_reparaciones as carga

UAT = "postgresql://rma_api.pcdnmhzwhzymznojndrn:{clave}@aws-0-sa-east-1.pooler.supabase.com:6543/postgres"


def test_la_lista_de_entornos_solo_tiene_rma_validacion_y_uat():
    entornos = ce.leer_entornos()
    assert set(entornos) == {
        "rma_validacion",
        "uat",
        "uat-lectura",
        "uat-inicializacion",
        "ensayo-inicializacion",
    }
    # DEC-AJ-44: solo esos dos admiten la inicializacion; nunca
    # rma_validacion.
    assert {n for n, e in entornos.items() if e.inicializacion} == {
        "uat-inicializacion",
        "ensayo-inicializacion",
    }
    inicializacion = entornos["uat-inicializacion"]
    assert inicializacion.remoto and inicializacion.exige_respaldo
    assert inicializacion.exige_usuario_vinculado
    assert inicializacion.rol_servidor == "postgres"
    assert entornos["ensayo-inicializacion"].base != "rma_validacion"
    lectura = entornos["uat-lectura"]
    assert lectura.solo_lectura and lectura.rol_servidor == "rma_respaldo"
    with pytest.raises(ce.Rechazo, match="solo para el inventario"):
        ce.cargar_base(
            lectura, "postgresql://x@h/y", archivos=carga.leer(), usuario="X"
        )
    uat = entornos["uat"]
    assert uat.remoto and uat.exige_respaldo and uat.exige_usuario_vinculado
    assert uat.rol_servidor == "rma_api"
    assert not entornos["rma_validacion"].remoto
    for nombre in ("produccion", "prod", "UAT", ""):
        with pytest.raises(ce.Rechazo, match="no está en la lista"):
            ce.entorno_permitido(nombre, entornos)


def test_un_entorno_mal_declarado_no_se_acepta(tmp_path):
    ruta = tmp_path / "entornos.json"
    entorno = {
        "solo_lectura": False,
        "nombre": "x",
        "descripcion": "",
        "host": "127.0.0.1",
        "puerto": 5432,
        "base": "x",
        "usuario_db": None,
        "rol_servidor": None,
        "remoto": True,
        "exige_respaldo": False,
        "exige_usuario_vinculado": False,
    }
    ruta.write_text(json.dumps({"entornos": [entorno]}), encoding="utf-8")
    with pytest.raises(ValueError, match="remoto"):
        ce.leer_entornos(ruta)


@pytest.mark.parametrize(
    "url, distinto",
    [
        (UAT.replace(":6543", ":5432"), "puerto 5432"),
        (UAT.replace("/postgres", "/otra"), "base «otra»"),
        (
            UAT.replace(
                "rma_api.pcdnmhzwhzymznojndrn", "rma_api.otroproyecto"
            ),
            "usuario",
        ),
        (
            UAT.replace(
                "rma_api.pcdnmhzwhzymznojndrn", "postgres.pcdnmhzwhzymznojndrn"
            ),
            "usuario",
        ),
        (UAT.replace("aws-0-sa-east-1", "aws-0-us-west-2"), "host"),
        (
            "postgresql://postgres:{clave}@127.0.0.1:54329/rma_validacion",
            "host 127.0.0.1",
        ),
    ],
)
def test_una_url_que_no_es_la_del_uat_se_rechaza_sin_conectarse(url, distinto):
    url = url.format(clave="clave-muy-secreta")
    with pytest.raises(ce.Rechazo) as error:
        ce.verificar_url(ce.leer_entornos()["uat"], url)
    assert distinto in str(error.value)
    assert "No se conectó a nada" in str(error.value)
    assert "clave-muy-secreta" not in str(error.value)


def test_la_url_del_uat_se_acepta_y_se_describe_sin_contrasena():
    url = UAT.format(clave="clave-muy-secreta")
    ce.verificar_url(ce.leer_entornos()["uat"], url)
    assert ce.describir(url) == (
        "rma_api.pcdnmhzwhzymznojndrn@aws-0-sa-east-1.pooler.supabase.com:6543/postgres"
    )


def test_una_url_con_varios_servidores_o_destino_redefinido_se_rechaza():
    entorno = ce.leer_entornos()["uat"]
    for url in (
        UAT.format(clave="x").replace(
            "supabase.com:6543", "supabase.com:6543,otro:5432"
        ),
        UAT.format(clave="x") + "?host=otro",
    ):
        with pytest.raises(ce.Rechazo):
            ce.verificar_url(entorno, url)


def test_la_url_solo_sale_de_la_variable(monkeypatch):
    monkeypatch.delenv(ce.VARIABLE_URL, raising=False)
    with pytest.raises(ce.Rechazo, match=ce.VARIABLE_URL):
        ce.url_del_entorno()
    monkeypatch.setenv(ce.VARIABLE_URL, " postgresql://x@127.0.0.1/y ")
    assert ce.url_del_entorno() == "postgresql://x@127.0.0.1/y"
    # La URL del secreto del respaldo nombra la CA del Job: se quita.
    monkeypatch.setenv(
        ce.VARIABLE_URL,
        "postgresql://rma_respaldo.ref:c@h:5432/postgres?sslmode=verify-full&sslrootcert=/respaldos/ca.crt",
    )
    assert (
        ce.url_del_entorno()
        == "postgresql://rma_respaldo.ref:c@h:5432/postgres?sslmode=verify-full"
    )


def _tipo(codigo, nombre, **datos):
    return {
        "codigo": codigo,
        "nombre": nombre,
        "activo": True,
        "precio": 0,
        "precio_por_modelo": True,
        "clasificado": False,
        "versiones": 0,
        "ordenes": 0,
        "insumos_previstos": [],
        "mesas": [],
        "precios_modelo": [],
        "requisitos": 0,
        **datos,
    }


def _analisis(*tipos):
    modelos = [
        {
            "codigo": "MOD-0014",
            "marca": "Apple",
            "modelo": "iPhone 14",
            "variante": None,
            "activo": True,
        },
        {
            "codigo": "MOD-0023",
            "marca": "Apple",
            "modelo": "iPhone 16e",
            "variante": None,
            "activo": True,
        },
    ]
    filas = ce.analizar(
        {"tipos": list(tipos), "modelos": modelos}, carga.leer()
    )
    return {f["codigo"]: f for f in filas}


def test_el_analisis_propone_correspondencias_sin_aprobarlas():
    filas = _analisis(
        _tipo("TR-010", "Cambio de batería"),
        _tipo("TR-011", "Cambio de bateria express"),
        _tipo("TR-012", "Diagnóstico"),
        _tipo("TR-013", "Cambio de módulo multimarca"),
    )
    assert filas["TR-013"]["candidatos"][0]["variante"] == "MULTIMARCA"
    assert filas["TR-010"]["estado"] == "POSIBLE"
    assert filas["TR-010"]["candidatos"] == [
        {"clase": "CR-001", "variante": "APPLE", "nombre": "Cambio de batería"}
    ]
    assert filas["TR-011"]["candidatos"][0]["variante"] == "APPLE_EXPRESS"
    # VAL-35: Diagnostico ya esta en el catalogo (CR-016), pero sin marca
    # la variante no se elige sola y no se propone (ABI-54).
    assert filas["TR-012"]["estado"] == "NO_VINCULAR"
    assert filas["TR-012"]["candidatos"][0]["clase"] == "CR-016"
    assert any("ABI-54" in c for c in filas["TR-012"]["conflictos"])


def test_val35_diagnostico_y_limpieza_solo_con_evidencia_de_marca():
    filas = _analisis(
        _tipo("TR-007", "Diagnóstico", precio=15000, precio_por_modelo=False),
        _tipo("TR-008", "Limpieza y mantenimiento"),
        _tipo("TR-030", "Diagnóstico iPhone"),
        _tipo("TR-031", "Diagnóstico multimarca"),
        _tipo(
            "TR-032",
            "Limpieza y mantenimiento",
            precios_modelo=["MOD-0014"],
        ),
    )
    for codigo, clase in (("TR-007", "CR-016"), ("TR-008", "CR-017")):
        assert filas[codigo]["estado"] == "NO_VINCULAR"
        assert filas[codigo]["candidatos"][0]["clase"] == clase
    assert filas["TR-030"]["candidatos"][0]["variante"] == "APPLE"
    assert filas["TR-031"]["candidatos"][0]["variante"] == "MULTIMARCA"
    assert filas["TR-032"]["candidatos"][0]["variante"] == "APPLE"
    entorno = ce.leer_entornos()["uat"]
    propuestos = {
        v["tipo"]
        for v in ce.propuesta_de_vinculos(entorno, list(filas.values()))["vinculos"]
    }
    assert {"TR-007", "TR-008"}.isdisjoint(propuestos)


def test_el_analisis_marca_los_conflictos_de_reutilizacion():
    filas = _analisis(
        _tipo("TR-OTROS", "Otros (cambio de batería)"),
        _tipo("TR-004", "Cambio de bateria Ficticio E2E 5F5920", activo=False),
        _tipo(
            "TR-001",
            "Cambio bateria iPhone 14",
            precio=80000,
            precio_por_modelo=False,
        ),
        _tipo(
            "TR-003",
            "Cambio de módulo",
            precios_modelo=["MOD-0014", "MOD-0023"],
        ),
        _tipo("TR-005", "Cambio de módulo y batería"),
        _tipo("TR-006", "Cambio de pantalla", clasificado=True),
    )
    assert filas["TR-OTROS"]["estado"] == "NO_VINCULAR"
    assert any("sistema" in c for c in filas["TR-OTROS"]["conflictos"])
    assert filas["TR-004"]["estado"] == "NO_VINCULAR"
    assert any("Inactivo" in c for c in filas["TR-004"]["conflictos"])
    assert any("prueba del E2E" in c for c in filas["TR-004"]["conflictos"])
    # Un modelo en el nombre y precio unico: se revisa, no se propone solo.
    assert filas["TR-001"]["estado"] in ("REVISAR", "NO_VINCULAR")
    textos = " ".join(filas["TR-001"]["conflictos"])
    assert "MOD-0014" in textos and "Precio único" in textos
    # Precios de modelos que la combinacion no tiene (iPhone 16e).
    assert any("MOD-0023" in c for c in filas["TR-003"]["conflictos"])
    # Dos Tipos del catalogo para un mismo nombre.
    assert filas["TR-005"]["estado"] == "NO_VINCULAR"
    assert any("varios Tipos" in c for c in filas["TR-005"]["conflictos"])
    assert filas["TR-006"]["estado"] in ("NO_VINCULAR", "SIN_CORRESPONDENCIA")


def test_dos_tipos_para_la_misma_combinacion_no_se_proponen():
    filas = _analisis(
        _tipo("TR-010", "Cambio de batería"),
        _tipo("TR-020", "Cambio de bateria"),
    )
    for codigo in ("TR-010", "TR-020"):
        assert filas[codigo]["estado"] == "NO_VINCULAR"
        assert any("elegir uno" in c for c in filas[codigo]["conflictos"])


def test_la_propuesta_no_esta_aprobada_y_la_carga_la_rechaza(tmp_path):
    entorno = ce.leer_entornos()["uat"]
    filas = list(_analisis(_tipo("TR-010", "Cambio de batería")).values())
    propuesta = ce.propuesta_de_vinculos(entorno, filas)
    assert propuesta["estado"] == "PROPUESTA" and "aprobacion" not in propuesta
    assert propuesta["vinculos"][0]["tipo"] == "TR-010"
    ruta = tmp_path / "uat.json"
    ruta.write_text(json.dumps(propuesta), encoding="utf-8")
    with pytest.raises(ce.Rechazo, match="no está aprobado"):
        ce.leer_vinculos_aprobados(ruta, entorno)


def test_los_vinculos_de_otro_entorno_se_rechazan():
    with pytest.raises(ce.Rechazo, match="rma_validacion"):
        ce.leer_vinculos_aprobados(
            carga.DIRECTORIO / "vinculos" / "rma_validacion.json",
            ce.leer_entornos()["uat"],
        )
    vinculos = ce.leer_vinculos_aprobados(
        carga.DIRECTORIO / "vinculos" / "rma_validacion.json",
        ce.leer_entornos()["rma_validacion"],
    )
    assert [v["tipo"] for v in vinculos] == ["TR-003", "TR-004"]


def test_una_combinacion_que_ya_tiene_su_tipo_no_se_vincula():
    """Con el catalogo ya cargado: los Tipos de la carga ocupan su
    combinacion y un Tipo anterior no compite con ellos."""
    filas = _analisis(
        _tipo(
            "TR-010",
            "Cambio de batería · Apple",
            clasificado=True,
            combinacion="CR-001/APPLE",
        ),
        _tipo("TR-020", "Cambio de bateria"),
    )
    assert filas["TR-020"]["estado"] == "NO_VINCULAR"
    assert any(
        "ya tiene su Tipo (TR-010)" in c for c in filas["TR-020"]["conflictos"]
    )
    assert not any("elegir uno" in c for c in filas["TR-010"]["conflictos"])
