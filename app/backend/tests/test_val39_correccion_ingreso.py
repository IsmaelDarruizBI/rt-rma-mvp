"""VAL-39 (DEC-AJ-49, P-29): corregir el ingreso de una Orden de Equipo RT
sin observacion.

- Una Orden de Equipo RT (``RT_INTERNO``) se corrige sin falla declarada:
  queda vacia, sin inventar un texto (como al crearla, VAL-39).
- Cliente Externo y Garantia RMA, exactamente como antes: la falla es
  obligatoria y la respuesta es la misma (422 ``REQUEST_INVALIDO``).
"""

import pytest

from app.application.custodia import registrar_recepcion
from app.domain.models import DatosRecepcion
from app.services import PrecondicionInvalidaError
from tests.fixtures import api_salidas as f
from tests.fixtures import iteracion1 as it

# La respuesta de siempre (``EquipoIn``, antes de VAL-39) a una falla vacia.
MENSAJE_SIN_FALLA = (
    "Los datos enviados no son validos. equipo.falla_reportada: "
    "String should have at least 1 character"
)
MOTIVO = "Correccion de prueba."


@pytest.fixture
def cliente(tmp_path):
    with f.cliente_http(tmp_path, "10") as test_client:
        yield test_client


def _orden_rt(cliente) -> str:
    return f.ok(
        cliente.post(
            "/api/orders/rt-interno",
            json={
                "usuario_id": f.RECEPCION,
                "equipo": {
                    "marca": "Apple",
                    "modelo": "iPhone 13",
                    "falla_reportada": "No enciende.",
                },
                "referencia_rt": "RT-PRUEBA-0001",
            },
        )
    )["id"]


def _corregir(cliente, orden_id, falla, **extra):
    return cliente.put(
        f"/api/orders/{orden_id}/reception",
        json={
            "usuario_id": f.RECEPCION,
            "motivo": MOTIVO,
            "observaciones": None,
            "observaciones_unificadas": True,
            "equipo": {
                "marca": "Apple",
                "modelo": "iPhone 13",
                "falla_reportada": falla,
                **extra,
            },
        },
    )


def _sin_falla(respuesta) -> None:
    assert respuesta.status_code == 422, respuesta.text
    assert respuesta.json() == {
        "error": {"codigo": "REQUEST_INVALIDO", "mensaje": MENSAJE_SIN_FALLA}
    }


@pytest.mark.parametrize("falla", ["", "   "])
def test_equipo_rt_se_corrige_sin_observacion(cliente, falla):
    orden_id = _orden_rt(cliente)

    orden = f.ok(_corregir(cliente, orden_id, falla, numero_serie="SERIE-1"))

    assert orden["origen"] == "RT_INTERNO"
    assert orden["equipo"]["falla_reportada"] == ""
    assert orden["equipo"]["numero_serie"] == "SERIE-1"
    assert orden["recepcion"]["datos"]["observaciones"] is None
    leida = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert leida["equipo"]["falla_reportada"] == ""


def test_equipo_rt_con_texto_se_corrige_como_antes(cliente):
    orden_id = _orden_rt(cliente)

    orden = f.ok(_corregir(cliente, orden_id, "Pantalla con lineas."))

    assert orden["equipo"]["falla_reportada"] == "Pantalla con lineas."


def test_cliente_externo_sigue_exigiendo_la_falla(cliente):
    orden_id = f.crear(cliente)
    antes = f.ok(cliente.get(f"/api/orders/{orden_id}"))

    for falla in ("", "   "):
        if falla:
            # Con espacios ya pasaba el esquema: lo frena el servicio.
            assert f.conflicto(_corregir(cliente, orden_id, falla)) == (
                "El equipo no puede quedar sin falla_reportada."
            )
        else:
            _sin_falla(_corregir(cliente, orden_id, falla))

    despues = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert despues["equipo"] == antes["equipo"]
    assert despues["recepcion"] == antes["recepcion"]


def test_garantia_rma_sigue_exigiendo_la_falla(cliente):
    orden_id = it.recorrido_garantia_vigente(cliente)
    antes = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert antes["origen"] == "RMA_GARANTIA_REPARACION"

    _sin_falla(_corregir(cliente, orden_id, ""))

    despues = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert despues["equipo"] == antes["equipo"]


def test_el_servicio_exige_la_falla_fuera_de_equipos_rt(cliente):
    """La misma regla dentro de la aplicacion, para cualquier llamador."""
    orden_id = f.crear(cliente)
    contexto = cliente.app.state.contexto
    orden = contexto.ordenes.obtener(orden_id)

    with pytest.raises(PrecondicionInvalidaError, match="sin falla_reportada"):
        registrar_recepcion(
            contexto,
            orden_id=orden_id,
            usuario_id=f.RECEPCION,
            datos=DatosRecepcion(),
            equipo=orden.equipo.model_copy(update={"falla_reportada": " "}),
            motivo=MOTIVO,
        )
