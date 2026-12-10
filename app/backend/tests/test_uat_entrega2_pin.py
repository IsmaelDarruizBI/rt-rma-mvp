"""REQ002 (DEC-AJ-85): PIN o clave de desbloqueo del equipo.

Modo JSON con la clave de demostracion (``auth_modo=demo``). Cada prueba
busca el valor del PIN en todo lo que la API devuelve de la Orden y en los
archivos guardados: nunca debe aparecer fuera de ``unlock-pin/value``.
"""

import base64
import json

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.pin_desbloqueo import CifradorPin, PinNoDisponibleError
from tests.fixtures import api_salidas as f
from tests.fixtures.iteracion1 import entregada

PIN = "Clave 7391-xq"


@pytest.fixture
def directorio(tmp_path):
    f.sembrar(tmp_path)
    return tmp_path


@pytest.fixture
def cliente(directorio):
    with TestClient(create_app(Settings(data_dir=directorio))) as http:
        yield http


def _estado(cliente, orden_id, usuario=f.RECEPCION):
    return cliente.get(
        f"/api/orders/{orden_id}/unlock-pin", params={"usuario_id": usuario}
    )


def _valor(cliente, orden_id, usuario=f.RECEPCION):
    return cliente.get(
        f"/api/orders/{orden_id}/unlock-pin/value",
        params={"usuario_id": usuario},
    )


def _guardar(cliente, orden_id, pin=PIN, usuario=f.RECEPCION):
    return cliente.put(
        f"/api/orders/{orden_id}/unlock-pin",
        json={"usuario_id": usuario, "pin": pin},
    )


def _eliminar(cliente, orden_id, usuario=f.RECEPCION):
    return cliente.delete(
        f"/api/orders/{orden_id}/unlock-pin", params={"usuario_id": usuario}
    )


def _sin_rastros(cliente, directorio, orden_id, pin=PIN) -> None:
    """El PIN no aparece en la Orden, sus documentos, la lista ni en ningun
    archivo guardado (solo cifrado)."""
    for ruta in (
        f"/api/orders/{orden_id}",
        f"/api/orders/{orden_id}/documents",
        f"/api/orders/{orden_id}/custody",
        "/api/orders",
        "/api/work/inbox",
        "/api/work/workshop",
        "/api/reports/operational",
    ):
        assert pin not in cliente.get(ruta).text, ruta
    for archivo in directorio.rglob("*.json"):
        assert pin not in archivo.read_text(encoding="utf-8"), archivo


def test_recepcion_carga_ve_modifica_y_elimina(cliente, directorio):
    orden_id = f.crear(cliente)
    estado = f.ok(_estado(cliente, orden_id))
    assert estado["registrado"] is False
    assert estado["puede_gestionar"] is True
    assert estado["equipo_en_servicio"] is True
    assert f.ok(_valor(cliente, orden_id)) == {"pin": None}

    estado = f.ok(_guardar(cliente, orden_id, f"  {PIN}  "))
    assert (estado["registrado"], estado["actualizado_por"]) == (
        True,
        f.RECEPCION,
    )
    respuesta = _valor(cliente, orden_id)
    assert respuesta.json() == {"pin": PIN}
    assert respuesta.headers["cache-control"] == "no-store"
    _sin_rastros(cliente, directorio, orden_id)

    f.ok(_guardar(cliente, orden_id, "1234", usuario=f.TECNICO))
    assert f.ok(_valor(cliente, orden_id, f.COORDINADOR)) == {"pin": "1234"}
    estado = f.ok(_eliminar(cliente, orden_id, usuario=f.COORDINADOR))
    assert estado["registrado"] is False
    assert f.ok(_valor(cliente, orden_id)) == {"pin": None}

    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    pasos = [
        (p["usuario_id"], p["observacion"])
        for p in orden["historial"]
        if p["accion"] == "PIN_DESBLOQUEO"
    ]
    assert pasos == [
        (f.RECEPCION, "PIN de desbloqueo cargado"),
        (f.TECNICO, "PIN de desbloqueo modificado"),
        (f.COORDINADOR, "PIN de desbloqueo eliminado"),
    ]
    assert "1234" not in json.dumps(orden)


@pytest.mark.parametrize(
    "usuario", [f.TECNICO, f.COORDINADOR, f.ADMINISTRADOR]
)
def test_tecnico_coordinacion_y_administracion_gestionan(  # DEC-AJ-85
    cliente, directorio, usuario
):
    orden_id = f.crear(cliente)
    estado = f.ok(_guardar(cliente, orden_id, usuario=usuario))
    assert estado["actualizado_por"] == usuario
    assert f.ok(_valor(cliente, orden_id, usuario)) == {"pin": PIN}
    f.ok(_guardar(cliente, orden_id, "Otro 55", usuario=usuario))
    assert f.ok(_valor(cliente, orden_id, usuario)) == {"pin": "Otro 55"}
    assert f.ok(_eliminar(cliente, orden_id, usuario))["registrado"] is False
    assert f.ok(_valor(cliente, orden_id, usuario)) == {"pin": None}
    _sin_rastros(cliente, directorio, orden_id, "Otro 55")


def test_el_pin_no_aparece_en_los_logs(cliente, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    orden_id = f.crear(cliente)
    f.ok(_guardar(cliente, orden_id))
    f.ok(_valor(cliente, orden_id))
    f.ok(_guardar(cliente, orden_id, "Clave 2"))
    f.ok(_eliminar(cliente, orden_id))
    assert caplog.records, "la prueba no capturo ningun registro"
    assert PIN not in caplog.text
    assert "Clave 2" not in caplog.text


def test_con_el_equipo_entregado_no_se_muestra_aunque_quede_la_fila(
    cliente, directorio, monkeypatch
):
    """Vuelta atras: una entrega registrada por la version anterior no
    borraba el PIN. La version nueva no lo muestra con el equipo fuera del
    local."""
    from app.application import cierre
    from tests.fixtures import api_salidas

    original = api_salidas.notificar_pagar_entregar

    def con_pin(cliente_, orden_id):
        f.ok(_guardar(cliente_, orden_id))
        return original(cliente_, orden_id)

    monkeypatch.setattr(api_salidas, "notificar_pagar_entregar", con_pin)
    monkeypatch.setattr(cierre, "retirar_pin", lambda _c, orden, **_k: orden)
    orden_id = entregada(cliente)
    cifrados = [
        archivo
        for archivo in directorio.rglob("*.json")
        if "v1:" in archivo.read_text(encoding="utf-8")
    ]
    assert cifrados, "la fila del PIN deberia seguir guardada"
    assert f.ok(_estado(cliente, orden_id))["registrado"] is False
    assert f.ok(_valor(cliente, orden_id)) == {"pin": None}
    assert f.ok(_valor(cliente, orden_id, f.ADMINISTRADOR)) == {"pin": None}


def test_el_mismo_pin_no_registra_otra_modificacion(cliente):
    orden_id = f.crear(cliente)
    f.ok(_guardar(cliente, orden_id))
    f.ok(_guardar(cliente, orden_id))
    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert [
        p["observacion"]
        for p in orden["historial"]
        if p["accion"] == "PIN_DESBLOQUEO"
    ] == ["PIN de desbloqueo cargado"]


def test_administracion_gestiona_el_pin_de_otro_rol(cliente):
    """DEC-AJ-85 (10/12/2026): Administracion, solo con su rol, tambien
    modifica y elimina el PIN que cargo Recepcion."""
    orden_id = f.crear(cliente)
    f.ok(_guardar(cliente, orden_id))
    estado = f.ok(_estado(cliente, orden_id, f.ADMINISTRADOR))
    assert estado["puede_ver"] is True
    assert estado["puede_gestionar"] is True
    assert f.ok(_valor(cliente, orden_id, f.ADMINISTRADOR)) == {"pin": PIN}
    f.ok(_guardar(cliente, orden_id, "9", f.ADMINISTRADOR))
    assert f.ok(_valor(cliente, orden_id)) == {"pin": "9"}
    eliminado = f.ok(_eliminar(cliente, orden_id, f.ADMINISTRADOR))
    assert eliminado["registrado"] is False


def test_un_pin_vacio_o_demasiado_largo_se_rechaza(cliente):
    orden_id = f.crear(cliente)
    assert _guardar(cliente, orden_id, "   ").status_code == 409
    assert _guardar(cliente, orden_id, "x" * 65).status_code == 409
    assert _guardar(cliente, orden_id, "12\n34").status_code == 409
    assert f.ok(_estado(cliente, orden_id))["registrado"] is False


def test_se_modifica_con_el_trabajo_en_ejecucion(cliente):
    orden_id = f.definida(cliente, f.BATERIA)
    f.tomada(cliente, orden_id)
    f.iniciar(cliente, orden_id)
    f.ok(_guardar(cliente, orden_id, "4321", usuario=f.TECNICO))
    assert f.ok(_valor(cliente, orden_id, f.TECNICO)) == {"pin": "4321"}


def test_se_elimina_al_entregar(cliente, directorio, monkeypatch):
    from tests.fixtures import api_salidas

    original = api_salidas.notificar_pagar_entregar

    def con_pin(cliente_, orden_id):
        f.ok(_guardar(cliente_, orden_id))
        return original(cliente_, orden_id)

    monkeypatch.setattr(api_salidas, "notificar_pagar_entregar", con_pin)
    orden_id = entregada(cliente)
    assert f.ok(_estado(cliente, orden_id))["registrado"] is False
    assert f.ok(_valor(cliente, orden_id)) == {"pin": None}
    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert orden["historial"][-1]["observacion"] == (
        "PIN de desbloqueo eliminado al retirar el equipo"
    )
    assert f.ok(_estado(cliente, orden_id))["equipo_en_servicio"] is False
    # Ya entregado, no se vuelve a cargar.
    assert _guardar(cliente, orden_id).status_code == 409
    _sin_rastros(cliente, directorio, orden_id)


def test_anulada_con_el_equipo_en_el_local_lo_conserva_hasta_devolver(
    cliente,
):
    orden_id = f.definida(cliente, f.BATERIA)
    f.ok(_guardar(cliente, orden_id))
    f.ok(f.cancelar_orden(cliente, orden_id))
    assert f.ok(_valor(cliente, orden_id)) == {"pin": PIN}
    f.ok(f.devolver(cliente, orden_id, recibido_por="Ana"))
    assert f.ok(_valor(cliente, orden_id)) == {"pin": None}


def test_se_elimina_si_el_equipo_no_se_recibio(cliente, directorio):
    """Cargado con la recepcion sin confirmar: «Equipo no recibido» lo
    borra (no queda un PIN que nadie pueda eliminar)."""
    from tests.fixtures.custodia import no_recibido

    orden_id = f.crear(cliente)
    f.ok(_guardar(cliente, orden_id))
    f.ok(f.cancelar_orden(cliente, orden_id))
    f.ok(no_recibido(cliente, orden_id))
    assert f.ok(_valor(cliente, orden_id)) == {"pin": None}
    assert f.ok(_estado(cliente, orden_id))["registrado"] is False
    _sin_rastros(cliente, directorio, orden_id)


def test_sin_clave_con_sesion_real_no_esta_disponible(directorio):
    from app.application.contexto import cifrador_pin

    assert cifrador_pin(Settings(_env_file=None, auth_modo="supabase")) is None
    clave = base64.b64encode(bytes(range(32))).decode()
    assert isinstance(
        cifrador_pin(Settings(_env_file=None, pin_clave=clave)), CifradorPin
    )


def test_el_cifrado_esta_atado_a_su_orden():
    cifrador = CifradorPin(bytes(range(32)))
    cifrado = cifrador.cifrar("OR-000001", PIN)
    assert PIN not in cifrado
    assert cifrador.cifrar("OR-000001", PIN) != cifrado  # nonce aleatorio
    assert cifrador.descifrar("OR-000001", cifrado) == PIN
    with pytest.raises(PinNoDisponibleError):
        cifrador.descifrar("OR-000002", cifrado)
    with pytest.raises(PinNoDisponibleError):
        CifradorPin(bytes(32)).descifrar("OR-000001", cifrado)
