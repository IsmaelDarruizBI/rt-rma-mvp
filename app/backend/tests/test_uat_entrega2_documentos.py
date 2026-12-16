"""Entrega 2 del UAT, D7 (REQ004, DEC-AJ-84): la Orden de Recepcion.

Los comprobantes de recepcion y de ingreso que se emiten desde ahora son
la «Orden de Recepcion»: el check-in del ingreso, la garantia de cada
trabajo, la sena y el saldo, con firmas. El comprobante de autorizacion ya
no se emite ni se ofrece (los emitidos se conservan). Una version nueva de
la Orden de Recepcion conserva las anteriores. Los documentos emitidos
antes no cambian ni pasan a ser distintos por el formato nuevo.
"""

from decimal import Decimal

import pytest

from app.domain.models import (
    FORMATO_ORDEN_RECEPCION,
    ContenidoComprobanteIngreso,
)
from app.services.documentos import mismo_contenido
from tests.fixtures.api_salidas import (
    BATERIA,
    RECEPCION,
    agregar,
    cliente_http,
    conflicto,
    ok,
)
from tests.fixtures.ingreso_inicial import (
    crear_con_recepcion,
    del_tipo,
    generar_ingreso,
)


@pytest.fixture
def cliente(tmp_path):
    with cliente_http(tmp_path) as test_client:
        yield test_client


def _orden(cliente, orden_id) -> dict:
    return ok(cliente.get(f"/api/orders/{orden_id}"))


def _checkin(cliente, orden_id, realizado=True):
    # DEC-AJ-94: una Orden con garantia unica exige el resultado explicito.
    orden = ok(cliente.get(f"/api/orders/{orden_id}"))
    cuerpo = (
        {"resultado": "OK" if realizado else "NO_COMPROBABLE"}
        if orden.get("modelo_garantia") == "POR_ORDEN"
        else {"realizado": realizado}
    )
    return ok(
        cliente.post(
            f"/api/orders/{orden_id}/checkin",
            json={"usuario_id": RECEPCION, **cuerpo},
        )
    )


def _pagar(cliente, orden_id, monto):
    return ok(
        cliente.post(
            f"/api/orders/{orden_id}/payments",
            json={
                "usuario_id": RECEPCION,
                "monto": monto,
                "metodo": "EFECTIVO",
            },
        )
    )


def _reemitir(cliente, orden_id, motivo=None):
    return cliente.post(
        f"/api/orders/{orden_id}/documents/reception-receipt",
        json={"usuario_id": RECEPCION, "motivo": motivo},
    )


def _con_sena(cliente) -> str:
    orden_id = crear_con_recepcion(cliente)
    agregar(cliente, orden_id, BATERIA)
    _checkin(cliente, orden_id)
    _pagar(cliente, orden_id, "1000")
    ok(generar_ingreso(cliente, orden_id))
    return orden_id


def test_la_orden_de_recepcion_lleva_checkin_garantia_sena_y_saldo(cliente):
    orden_id = _con_sena(cliente)

    (ingreso,) = del_tipo(cliente, orden_id, "COMPROBANTE_INGRESO")
    contenido = ingreso["contenido"]
    assert contenido["formato"] == FORMATO_ORDEN_RECEPCION
    assert contenido["checkin"] is True
    (trabajo,) = contenido["trabajos"]
    assert trabajo["garantia_dias"] == 90
    total = Decimal(contenido["total"])
    assert Decimal(contenido["pagado"]) == Decimal("1000")
    assert Decimal(contenido["saldo"]) == total - Decimal("1000")
    # Nunca el PIN (D8): el contenido no lo tiene.
    assert "pin" not in str(contenido).lower()


def test_sin_sena_no_hay_pagado_y_el_saldo_es_el_total(cliente):
    orden_id = crear_con_recepcion(cliente)
    agregar(cliente, orden_id, BATERIA)
    ok(generar_ingreso(cliente, orden_id))

    (ingreso,) = del_tipo(cliente, orden_id, "COMPROBANTE_INGRESO")
    contenido = ingreso["contenido"]
    assert contenido["pagado"] is None
    assert contenido["checkin"] is None
    assert Decimal(contenido["saldo"]) == Decimal(contenido["total"])


def test_el_comprobante_de_autorizacion_ya_no_se_ofrece_ni_se_emite(
    cliente,
):
    orden_id = _con_sena(cliente)

    orden = _orden(cliente, orden_id)
    codigos = [a["codigo"] for a in orden["acciones_autorizacion"]]
    assert "EMITIR_COMPROBANTE_AUTORIZACION" not in codigos
    respuesta = cliente.post(
        f"/api/orders/{orden_id}/documents/authorization-receipt",
        json={"usuario_id": RECEPCION},
    )
    assert "ya no se emite" in conflicto(respuesta)
    assert del_tipo(cliente, orden_id, "COMPROBANTE_AUTORIZACION") == []


def test_una_version_nueva_conserva_la_anterior(cliente):
    orden_id = _con_sena(cliente)
    (v1,) = del_tipo(cliente, orden_id, "COMPROBANTE_INGRESO")

    # Sin cambios: no se crea otra version.
    ok(_reemitir(cliente, orden_id, "Reimpresion"))
    assert len(del_tipo(cliente, orden_id, "COMPROBANTE_INGRESO")) == 1

    # Otro pago cambia la sena y el saldo: version nueva con motivo.
    _pagar(cliente, orden_id, "500")
    assert "motivo" in conflicto(_reemitir(cliente, orden_id))
    ok(_reemitir(cliente, orden_id, "El cliente sumo una sena."))

    v1_despues, v2 = del_tipo(cliente, orden_id, "COMPROBANTE_INGRESO")
    assert v1_despues["contenido"] == v1["contenido"]
    assert v1_despues["id"] == v1["id"]
    assert v2["version"] == 2
    assert v2["reemplaza_a"] == v1["id"]
    assert v2["motivo"] == "El cliente sumo una sena."
    assert Decimal(v2["contenido"]["pagado"]) == Decimal("1500")


def test_el_pdf_es_la_orden_de_recepcion(cliente):
    orden_id = _con_sena(cliente)
    (ingreso,) = del_tipo(cliente, orden_id, "COMPROBANTE_INGRESO")

    respuesta = cliente.get(
        f"/api/orders/{orden_id}/documents/{ingreso['id']}/pdf"
    )

    assert respuesta.status_code == 200, respuesta.text
    pdf = respuesta.content
    for texto in (
        "ORDEN DE RECEPCIÓN",
        "REPARACIONES",
        "Garantía",
        "90 días",
        "Seña",
        "Saldo",
        "Check-in",
        "Conformidad del cliente",
        "Recibió por el local",
    ):
        assert texto.encode("cp1252") in pdf, texto


def test_un_documento_anterior_no_cambia_por_el_formato(cliente):
    """Emitido antes de DEC-AJ-84 (sin formato ni sena): el mismo contenido
    con los datos nuevos no cuenta como otra version."""
    orden_id = _con_sena(cliente)
    (ingreso,) = del_tipo(cliente, orden_id, "COMPROBANTE_INGRESO")
    nuevo = ContenidoComprobanteIngreso.model_validate(ingreso["contenido"])
    anterior = nuevo.model_copy(
        update={
            "formato": None,
            "plantilla": None,
            "checkin": None,
            "pagado": None,
            "saldo": None,
            "trabajos": [
                t.model_copy(update={"garantia_dias": None})
                for t in nuevo.trabajos
            ],
        }
    )

    assert mismo_contenido(anterior, nuevo)
    # Con el formato, si cuenta: otra sena es otro documento.
    otro = nuevo.model_copy(update={"pagado": Decimal("1")})
    assert not mismo_contenido(nuevo, otro)
