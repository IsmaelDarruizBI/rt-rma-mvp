"""VAL-01 (DEC-AJ-15): identificador provisional del equipo.

- Se genera con forma de IMEI (15 digitos) pero nunca es un IMEI: prefijo
  ``00`` y control de Luhn invalido.
- Va separado del IMEI real (``equipo.identificador_provisional``), se marca
  como provisional, es unico y no cambia; el IMEI real se registra (o
  corrige) despues, con motivo, usuario y fecha.
- No se usa como IMEI: ni en la identificacion ni en los antecedentes; un
  numero con su forma no se acepta como IMEI real.

Modo JSON, por HTTP.
"""

import pytest

from app.domain.identificador_provisional import (
    es_identificador_provisional,
    generar_identificador_provisional,
    luhn_valido,
)
from tests.fixtures import api_salidas as f
from tests.test_imei_no_disponible import _registrar_imei
from tests.test_ingreso_sin_trabajos import (
    IMEI_REAL,
    MOTIVO_IMEI,
    _emitidos,
    _ingreso,
    _orden,
    _pdf,
)

IMEI_VALIDO = "490154203237518"  # cumple Luhn


@pytest.fixture
def cliente(tmp_path):
    with f.cliente_http(tmp_path, "10") as test_client:
        yield test_client


def _generar(cliente) -> str:
    respuesta = f.ok(cliente.post("/api/equipment/provisional-identifier"))
    assert respuesta["provisional"] is True
    return respuesta["identificador"]


def _crear(
    cliente,
    *,
    provisional=None,
    imei=None,
    imei_no_disponible=True,
    trabajo_inicial=f.BATERIA,
):
    equipo = {
        "marca": "Apple",
        "modelo": "iPhone 13",
        "falla_reportada": "No carga.",
        "imei": imei,
        "identificador_provisional": provisional,
    }
    cuerpo = {
        "usuario_id": f.RECEPCION,
        "cliente": {"nombre_apellido": "Ana Gomez", "telefono": "341-555"},
        "equipo": equipo,
        "recepcion": {
            "observaciones": "No carga.",
            "observaciones_unificadas": True,
            "funcionalidades_verificadas": True,
            "imei_no_disponible": imei_no_disponible,
        },
    }
    respuesta = cliente.post("/api/orders", json=cuerpo)
    if not trabajo_inicial or respuesta.status_code >= 300:
        return respuesta
    # VAL-21 (DEC-AJ-30): el alta no crea trabajos; se agrega desde la Orden.
    return cliente.post(
        f"/api/orders/{respuesta.json()['id']}/details",
        json={
            "usuario_id": f.RECEPCION,
            "tipo_reparacion_id": trabajo_inicial,
        },
    )


# --- La regla del identificador -------------------------------------------


def test_el_generado_tiene_forma_de_imei_pero_nunca_es_un_imei():
    for _ in range(500):
        valor = generar_identificador_provisional()
        assert len(valor) == 15 and valor.isdigit()
        assert valor.startswith("00")
        assert not luhn_valido(valor)
        assert es_identificador_provisional(valor)
    assert luhn_valido(IMEI_VALIDO)
    assert not es_identificador_provisional(IMEI_VALIDO)
    assert not es_identificador_provisional(None)


def test_el_alta_lo_guarda_aparte_del_imei(cliente):
    provisional = _generar(cliente)

    orden = f.ok(_crear(cliente, provisional=provisional))

    equipo = orden["equipo"]
    assert equipo["imei"] is None
    assert equipo["identificador_provisional"] == provisional
    assert equipo["identificador_principal"] == provisional
    assert equipo["identificado_por_provisional"] is True
    # El interno sigue para las relaciones.
    assert equipo["id"].startswith("EQP-")
    (resumen,) = f.ok(cliente.get("/api/orders"))
    assert resumen["identificador_provisional"] == provisional
    assert resumen["imei"] is None


def test_es_unico_en_la_aplicacion(cliente, tmp_path):
    provisional = _generar(cliente)
    f.ok(_crear(cliente, provisional=provisional))

    respuesta = _crear(cliente, provisional=provisional)

    assert "otro equipo" in f.conflicto(respuesta, "IDENTIFICADOR_EN_USO")
    assert len(list((tmp_path / "ordenes").glob("*.json"))) == 1
    # El generador no devuelve uno ya usado.
    assert _generar(cliente) != provisional


def test_no_convive_con_un_imei_ni_se_acepta_uno_inventado(cliente):
    provisional = _generar(cliente)
    assert "uno de los dos" in f.conflicto(
        _crear(
            cliente,
            provisional=provisional,
            imei=IMEI_VALIDO,
            imei_no_disponible=False,
        )
    )
    # Un IMEI valido no pasa por provisional.
    assert "generado por RMA" in f.conflicto(
        _crear(cliente, provisional=IMEI_VALIDO)
    )
    # Y un provisional no pasa por IMEI real.
    assert "no un IMEI" in f.conflicto(
        _crear(cliente, imei=provisional, imei_no_disponible=False)
    )


def test_no_se_usa_para_identificar_ni_en_antecedentes(cliente):
    provisional = _generar(cliente)
    f.ok(_crear(cliente, provisional=provisional))

    identificacion = f.ok(
        cliente.get("/api/equipment/identify", params={"imei": provisional})
    )
    assert identificacion["candidatos"] == []
    antecedentes = f.ok(
        cliente.get("/api/equipment/history", params={"imei": provisional})
    )
    assert antecedentes["ordenes"] == []


def test_el_imei_real_lo_reemplaza_con_auditoria(cliente):
    provisional = _generar(cliente)
    orden_id = f.ok(_crear(cliente, provisional=provisional))["id"]
    f.ok(_ingreso(cliente, orden_id))

    # Copiar el provisional como IMEI real se rechaza.
    assert "no un IMEI" in f.conflicto(
        _registrar_imei(cliente, orden_id, imei=provisional)
    )
    orden = f.ok(_registrar_imei(cliente, orden_id, imei=IMEI_REAL))

    equipo = orden["equipo"]
    assert equipo["imei"] == IMEI_REAL
    assert equipo["identificador_principal"] == IMEI_REAL
    assert equipo["identificado_por_provisional"] is False
    # El provisional queda como antecedente, sin cambios.
    assert equipo["identificador_provisional"] == provisional
    version = orden["recepcion"]["versiones_anteriores"][-1]
    assert version["motivo"] == MOTIVO_IMEI
    assert version["reemplazado_por"] == f.RECEPCION
    assert version["reemplazado_en"]
    assert version["equipo"]["identificador_provisional"] == provisional
    assert version["cambios"] == [
        {"campo": "equipo.imei", "anterior": None, "nuevo": IMEI_REAL}
    ]


def test_la_correccion_del_ingreso_lo_conserva(cliente):
    provisional = _generar(cliente)
    orden_id = f.ok(
        _crear(cliente, provisional=provisional, trabajo_inicial=None)
    )["id"]

    orden = f.ok(
        cliente.put(
            f"/api/orders/{orden_id}/reception",
            json={
                "usuario_id": f.RECEPCION,
                "observaciones": "No carga. Pantalla rayada.",
                "observaciones_unificadas": True,
                "funcionalidades_verificadas": True,
                "imei_no_disponible": True,
                "equipo": {
                    "marca": "Apple",
                    "modelo": "iPhone 13",
                    "falla_reportada": "No carga. Pantalla rayada.",
                },
                "motivo": "Faltaba la pantalla.",
            },
        )
    )
    assert orden["equipo"]["identificador_provisional"] == provisional
    leida = _orden(cliente, orden_id)
    assert leida["equipo"]["identificador_provisional"] == provisional


def test_el_comprobante_lo_muestra_como_provisorio(cliente):
    provisional = _generar(cliente)
    orden_id = f.ok(_crear(cliente, provisional=provisional))["id"]
    f.ok(_ingreso(cliente, orden_id))
    (ingreso,) = _emitidos(cliente, orden_id, "COMPROBANTE_INGRESO")

    assert ingreso["contenido"]["equipo"]["identificador_provisional"] == (
        provisional
    )
    texto = _pdf(cliente, orden_id, ingreso["id"])
    assert provisional in texto
    assert "provisorio no es un IMEI" in texto
    # El interno no es el identificador que se muestra.
    assert _orden(cliente, orden_id)["equipo"]["id"] not in texto
