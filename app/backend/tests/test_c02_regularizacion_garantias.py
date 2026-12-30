"""C-02 (PO, 29/12/2026): check-in OK 180 y NO OK 30 para las Ordenes nuevas
y para las abiertas cuya garantia todavia no se otorgo.

- Las nuevas copian el parametro vigente (DEC-AJ-93, sin cambios aca).
- Las abiertas, con la regularizacion: vista previa de solo lectura por
  defecto; aplicada, copia los plazos vigentes y recalcula la garantia con la
  regla del check-in, con ACC-REP-090 en el historial. Idempotente.
- Quedan como estan: las entregadas, las que tienen un ajuste manual, las
  Garantias RMA y los documentos emitidos.
"""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.application import regularizacion_garantias as regularizacion
from app.core.config import Settings
from app.domain.garantia import ParametrosGarantia
from app.main import create_app
from app.services import garantia_orden
from scripts import regularizar_garantias
from tests.fixtures.api_salidas import (
    ADMINISTRADOR,
    BATERIA,
    RECEPCION,
    agregar,
    ok,
    sembrar,
)
from tests.fixtures.custodia import RECEPTOR
from tests.fixtures.ingreso_inicial import crear_con_recepcion, ingresada
from tests.test_documentos_custodia_entrega import INICIO, Reloj
from tests.test_garantia_checkin import _lista, _notificar_y_pagar
from tests.test_garantia_orden import _ajustar, _checkin, _copias
from tests.test_reunion_2212 import _rma_en_revision

NUEVOS = ParametrosGarantia(dias_ok=180, dias_no_ok=30)


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    sembrar(tmp_path, "10")
    app = create_app(Settings(data_dir=tmp_path))
    app.state.contexto = replace(app.state.contexto, ahora=Reloj(INICIO))
    # En el modo JSON la configuracion es de solo lectura: el parametro
    # vigente (180) se fija aca. Sobre PostgreSQL se cambia con la pantalla
    # de siempre (tests/postgres/test_reunion_2212_postgres.py).
    monkeypatch.setattr(
        regularizacion, "parametros_garantia", lambda contexto: NUEVOS
    )
    with TestClient(app) as test_client:
        yield test_client


def _contexto(cliente):
    return cliente.app.state.contexto


def _orden(cliente, orden_id):
    contexto = _contexto(cliente)
    with contexto.lectura():
        return contexto.ordenes.obtener(orden_id)


def _regularizar(cliente, aplicar=False):
    return regularizacion.regularizar_plazos_de_garantia(
        _contexto(cliente), usuario_id=ADMINISTRADOR, aplicar=aplicar
    )


def _escenario(cliente) -> dict[str, str]:
    a_definir = crear_con_recepcion(cliente)
    agregar(cliente, a_definir, BATERIA)

    con_ok = crear_con_recepcion(cliente)
    agregar(cliente, con_ok, BATERIA)
    ok(_checkin(cliente, con_ok, "OK"))

    con_no_ok = crear_con_recepcion(cliente)
    agregar(cliente, con_no_ok, BATERIA)
    ok(_checkin(cliente, con_no_ok, "FALLA"))

    ajustada = ingresada(cliente, BATERIA)
    ok(_ajustar(cliente, ajustada, 120))

    entregada = ingresada(cliente, BATERIA)
    _lista(cliente, entregada, BATERIA)
    _notificar_y_pagar(cliente, entregada)
    ok(
        cliente.post(
            f"/api/orders/{entregada}/deliver",
            json={
                "usuario_id": RECEPCION,
                "checkin_resultado": "OK",
                **RECEPTOR,
            },
        )
    )
    _, rma = _rma_en_revision(cliente)
    return {
        "a_definir": a_definir,
        "con_ok": con_ok,
        "con_no_ok": con_no_ok,
        "ajustada": ajustada,
        "entregada": entregada,
        "rma": rma,
    }


def test_c02_vista_previa_sin_cambios(cliente):
    ordenes = _escenario(cliente)
    antes = {clave: _orden(cliente, id_) for clave, id_ in ordenes.items()}

    resultado = _regularizar(cliente)

    assert resultado.aplicada is False
    assert resultado.parametros == NUEVOS
    por_orden = {o.orden_id: o for o in resultado.ordenes}
    assert set(por_orden) == {
        ordenes["a_definir"],
        ordenes["con_ok"],
        ordenes["con_no_ok"],
    }
    assert (
        por_orden[ordenes["con_ok"]].dias,
        por_orden[ordenes["con_ok"]].dias_nuevos,
    ) == (90, 180)
    assert (
        por_orden[ordenes["con_no_ok"]].dias,
        por_orden[ordenes["con_no_ok"]].dias_nuevos,
    ) == (30, 30)
    assert (
        por_orden[ordenes["a_definir"]].dias,
        por_orden[ordenes["a_definir"]].dias_nuevos,
    ) == (None, None)
    # Solo lectura.
    for clave, id_ in ordenes.items():
        assert _orden(cliente, id_) == antes[clave]


def test_c02_aplicada_actualiza_solo_las_abiertas_sin_otorgar(cliente):
    ordenes = _escenario(cliente)
    antes = {clave: _orden(cliente, id_) for clave, id_ in ordenes.items()}

    resultado = _regularizar(cliente, aplicar=True)

    assert resultado.errores == {}
    assert set(resultado.actualizadas) == {
        ordenes["a_definir"],
        ordenes["con_ok"],
        ordenes["con_no_ok"],
    }
    con_ok = ok(cliente.get(f"/api/orders/{ordenes['con_ok']}"))
    assert con_ok["garantia"]["dias"] == 180
    assert (
        con_ok["garantia"]["dias_ok"],
        con_ok["garantia"]["dias_no_ok"],
    ) == (180, 30)
    assert _copias(con_ok) == {180}
    con_no_ok = ok(cliente.get(f"/api/orders/{ordenes['con_no_ok']}"))
    assert con_no_ok["garantia"]["dias"] == 30
    assert con_no_ok["garantia"]["dias_ok"] == 180
    a_definir = ok(cliente.get(f"/api/orders/{ordenes['a_definir']}"))
    assert a_definir["garantia"]["pendiente"] is True
    assert a_definir["garantia"]["dias_ok"] == 180
    # Un check-in posterior ya usa el plazo nuevo.
    con_checkin = ok(_checkin(cliente, ordenes["a_definir"], "OK"))
    assert con_checkin["garantia"]["dias"] == 180

    # Auditoria: la accion en el historial, con los plazos anteriores.
    paso = _orden(cliente, ordenes["con_ok"]).historial[-1]
    assert paso.referencia_id == "ACC-REP-090"
    assert paso.usuario_id == ADMINISTRADOR
    assert "OK 90 -> 180" in paso.observacion
    assert "Garantía: 90 días -> 180 días" in paso.observacion

    # Sin cambios: entregada, ajuste manual, Garantia RMA.
    for clave in ("ajustada", "entregada", "rma"):
        assert _orden(cliente, ordenes[clave]) == antes[clave], clave
    # Los documentos emitidos quedan como estaban.
    for clave in ("con_ok", "a_definir"):
        assert (
            _orden(cliente, ordenes[clave]).documentos
            == antes[clave].documentos
        )

    # Idempotente.
    otra = _regularizar(cliente, aplicar=True)
    assert otra.ordenes == [] and otra.actualizadas == []


def test_c02_la_regla_del_servicio(cliente):
    ordenes = _escenario(cliente)
    actuales = ParametrosGarantia(dias_ok=90, dias_no_ok=30)
    abierta = _orden(cliente, ordenes["con_ok"])
    # Con los plazos que ya tiene, nada que actualizar.
    assert not garantia_orden.plazos_actualizables(abierta, actuales)
    assert garantia_orden.actualizar_plazos(abierta, actuales) is abierta
    assert garantia_orden.plazos_actualizables(abierta, NUEVOS)
    for clave in ("ajustada", "entregada", "rma"):
        orden = _orden(cliente, ordenes[clave])
        assert not garantia_orden.plazos_actualizables(orden, NUEVOS), clave


def test_c02_el_script_es_vista_previa_por_omision(
    cliente, monkeypatch, capsys
):
    ordenes = _escenario(cliente)
    antes = _orden(cliente, ordenes["con_ok"])
    contexto = _contexto(cliente)
    monkeypatch.setattr(
        regularizar_garantias,
        "construir_contexto",
        lambda settings: replace(contexto, cerrar=None),
    )

    assert regularizar_garantias.main(["--usuario", ADMINISTRADOR]) == 0

    salida = capsys.readouterr().out
    assert "VISTA PREVIA" in salida
    assert "Ordenes: 3" in salida
    assert (
        f"{ordenes['con_ok']}: OK 90, NO OK 30, garantia 90 -> 180" in salida
    )
    assert _orden(cliente, ordenes["con_ok"]) == antes


def test_c02_solo_quien_administra_los_parametros(cliente):
    """Cambia la garantia de Ordenes reales: Recepcion no puede, ni en la
    vista previa."""
    from app.services.exceptions import PrecondicionInvalidaError

    _escenario(cliente)
    with pytest.raises(PrecondicionInvalidaError, match="ADMINISTRADOR"):
        regularizacion.regularizar_plazos_de_garantia(
            _contexto(cliente), usuario_id=RECEPCION
        )
