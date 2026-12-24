"""REQ023 (DEC-AJ-99): permisos de la edicion administrativa con sesion real
(JWT de prueba, como ``test_autenticacion_postgres``) sobre PostgreSQL.

- Administracion y Recepcion hacen la edicion integral aprobada;
- quien no puede consultar la Orden no la ve ni la edita por una llamada
  directa (la vista previa tampoco);
- los dos permisos se configuran por separado, sin inconsistencias;
- el override no amplia permisos fuera de la Orden entregada ni fuera de
  la edicion.
"""

from dataclasses import replace

import pytest

pytest.importorskip("psycopg_pool")

from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures import iteracion1 as it  # noqa: E402
from tests.postgres import test_autenticacion_postgres as auth  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402

armar = auth.armar
base = auth.base
corpus = auth.corpus
plantilla = auth.plantilla
api = auth.api
_sesion = auth._sesion

URL = "/api/orders/{}/administrative-edit"


def _con_configuracion(app) -> None:
    from app.storage.postgres.configuracion import (
        PostgresConfiguracionRepository,
    )

    contexto = app.state.contexto
    app.state.contexto = replace(
        contexto,
        configuracion=PostgresConfiguracionRepository(
            contexto.unidad_de_trabajo
        ),
    )


def _orden(cliente, orden_id, usuario=f.ADMINISTRADOR):
    return f.ok(
        cliente.get(f"/api/orders/{orden_id}", headers=_sesion(usuario))
    )


def _editar(cliente, orden_id, usuario, *operaciones, preview=False):
    orden = _orden(cliente, orden_id)
    return cliente.post(
        URL.format(orden_id) + ("/preview" if preview else ""),
        json={
            "usuario_id": usuario,
            # Una Orden abierta no tiene version de edicion: se manda
            # una cualquiera para probar el rechazo por estado.
            "version_esperada": orden["version_edicion"] or "sin-version",
            "operaciones": [
                {"tipo": tipo, "datos": datos} for tipo, datos in operaciones
            ],
        },
        headers=_sesion(usuario),
    )


def _permiso(cliente, codigo, *roles):
    respuesta = cliente.put(
        f"/api/admin/permissions/{codigo}",
        json={"usuario_id": f.ADMINISTRADOR, "roles": list(roles)},
        headers=_sesion(f.ADMINISTRADOR),
    )
    assert respuesta.status_code == 200, respuesta.text


def _ediciones(url) -> int:
    return _sql(url, "select count(*) from rma.edicion_administrativa")[0][0]


def _rechazada(respuesta) -> None:
    assert respuesta.status_code in (403, 409), respuesta.text
    assert '"ediciones_administrativas"' not in respuesta.text


@pytest.mark.parametrize("usuario", [f.ADMINISTRADOR, f.RECEPCION])
def test_administracion_y_recepcion_hacen_la_edicion_integral(
    api, base, usuario
):
    app, cliente, verificador = api
    orden_id = it.entregada(cliente)
    auth._activar(app, verificador)
    orden = _orden(cliente, orden_id)
    pago = orden["pagos"][0]
    primera = (
        (
            "EDITAR_CLIENTE",
            {"nombre_apellido": "Ana Correcta", "telefono": "1155550000"},
        ),
        ("CORREGIR_INGRESO", {"falla_reportada": "No carga"}),
        ("ANULAR_PAGO", {"pago_id": pago["id"]}),
        ("REGISTRAR_PAGO", {"monto": pago["monto"], "metodo": pago["metodo"]}),
        ("REGISTRAR_TRABAJO_REALIZADO", {"tipo_reparacion_id": f.BATERIA}),
        (
            "REGISTRAR_REPUESTO",
            {
                "detalle_id": "DET-001",
                "insumo_id": f.INSUMO_BATERIA,
                "cantidad": "1",
            },
        ),
        ("AJUSTAR_GARANTIA_ORDEN", {"dias": 60}),
        ("CORREGIR_ENTREGA", {"fecha_efectiva": orden["created_at"]}),
    )
    previa = _editar(cliente, orden_id, usuario, *primera, preview=True)
    assert previa.status_code == 200, previa.text
    assert _ediciones(base) == 0
    guardada = _editar(cliente, orden_id, usuario, *primera)
    assert guardada.status_code == 200, guardada.text
    nuevo = guardada.json()["orden"]["reparaciones_detail"][-1]["id"]
    segunda = (
        ("ANULAR_TRABAJO", {"detalle_id": nuevo}),
        ("REEMITIR_COMPROBANTE_ENTREGA", {}),
    )
    guardada = _editar(cliente, orden_id, usuario, *segunda)
    assert guardada.status_code == 200, guardada.text
    leida = _orden(cliente, orden_id, usuario)
    assert leida["estado_workflow"] == "ENTREGADA"
    assert [e["usuario_id"] for e in leida["ediciones_administrativas"]] == [
        usuario,
        usuario,
    ]
    assert _ediciones(base) == 2


def test_tecnico_no_edita_ni_con_llamada_directa(api, base):
    app, cliente, verificador = api
    orden_id = it.entregada(cliente)
    auth._activar(app, verificador)
    operacion = ("CORREGIR_INGRESO", {"falla_reportada": "x"})
    _rechazada(_editar(cliente, orden_id, f.TECNICO, operacion, preview=True))
    _rechazada(_editar(cliente, orden_id, f.TECNICO, operacion))
    assert _ediciones(base) == 0


def test_sin_consulta_no_la_ve_ni_la_edita(api, base):
    """Sin ORDENES_CONSULTAR (DC27B), Recepcion no ve la Orden ni la edita,
    aunque conserve ORDEN_ENTREGADA_EDITAR; restringir la consulta no exige
    revocar antes la edicion."""
    app, cliente, verificador = api
    _con_configuracion(app)
    orden_id = it.entregada(cliente)
    auth._activar(app, verificador)
    _permiso(cliente, "ORDENES_CONSULTAR", "ADMINISTRADOR")

    vista = cliente.get(
        f"/api/orders/{orden_id}", headers=_sesion(f.RECEPCION)
    )
    assert vista.status_code == 403, vista.text
    operacion = ("CORREGIR_INGRESO", {"falla_reportada": "x"})
    _rechazada(
        _editar(cliente, orden_id, f.RECEPCION, operacion, preview=True)
    )
    _rechazada(_editar(cliente, orden_id, f.RECEPCION, operacion))
    assert _ediciones(base) == 0
    # Administracion sigue editando.
    respuesta = _editar(cliente, orden_id, f.ADMINISTRADOR, operacion)
    assert respuesta.status_code == 200, respuesta.text
    assert _ediciones(base) == 1


def test_los_permisos_se_configuran_por_separado(api, base):
    """Quitar la edicion a Recepcion no toca su consulta (sigue viendo la
    Orden) y devolverla tampoco; la configuracion no queda inconsistente."""
    app, cliente, verificador = api
    _con_configuracion(app)
    orden_id = it.entregada(cliente)
    auth._activar(app, verificador)
    operacion = ("CORREGIR_INGRESO", {"falla_reportada": "x"})

    _permiso(cliente, "ORDEN_ENTREGADA_EDITAR", "ADMINISTRADOR")
    assert _orden(cliente, orden_id, f.RECEPCION)["estado_workflow"] == (
        "ENTREGADA"
    )
    _rechazada(_editar(cliente, orden_id, f.RECEPCION, operacion))

    _permiso(cliente, "ORDEN_ENTREGADA_EDITAR", "ADMINISTRADOR", "RECEPCION")
    respuesta = _editar(cliente, orden_id, f.RECEPCION, operacion)
    assert respuesta.status_code == 200, respuesta.text
    # Y la consulta se restringe y se devuelve sin tocar la edicion.
    _permiso(cliente, "ORDENES_CONSULTAR", "ADMINISTRADOR")
    _permiso(
        cliente,
        "ORDENES_CONSULTAR",
        "ADMINISTRADOR",
        "RECEPCION",
        "TECNICO",
        "COORDINADOR_RMA",
    )
    otra = ("CORREGIR_INGRESO", {"falla_reportada": "y"})
    respuesta = _editar(cliente, orden_id, f.RECEPCION, otra)
    assert respuesta.status_code == 200, respuesta.text


def test_el_override_no_amplia_permisos_fuera_de_la_edicion(api, base):
    """Recepcion no tiene PAGO_ANULAR: dentro de la edicion de una Orden
    entregada anula el pago (16.1); fuera de ella no, ni en esa Orden ni en
    una abierta."""
    app, cliente, verificador = api
    entregada = it.entregada(cliente)
    abierta = f.definida(cliente, f.BATERIA)
    f.ok(
        cliente.post(
            f"/api/orders/{abierta}/payments",
            json={
                "usuario_id": f.RECEPCION,
                "monto": "1000",
                "metodo": "EFECTIVO",
            },
        )
    )
    auth._activar(app, verificador)
    for orden_id in (entregada, abierta):
        pago = _orden(cliente, orden_id)["pagos"][0]
        directa = cliente.post(
            f"/api/orders/{orden_id}/payments/{pago['id']}/void",
            json={"usuario_id": f.RECEPCION, "motivo": "Por error."},
            headers=_sesion(f.RECEPCION),
        )
        assert directa.status_code in (403, 409), directa.text
        assert _orden(cliente, orden_id)["pagos"][0]["vigente"] is True
    # La edicion de la Orden abierta no existe.
    pago = _orden(cliente, abierta)["pagos"][0]
    anular = ("ANULAR_PAGO", {"pago_id": pago["id"]})
    _rechazada(_editar(cliente, abierta, f.RECEPCION, anular))
    # En la Orden entregada, dentro de la edicion, si.
    pago = _orden(cliente, entregada)["pagos"][0]
    anular = ("ANULAR_PAGO", {"pago_id": pago["id"]})
    respuesta = _editar(cliente, entregada, f.RECEPCION, anular)
    assert respuesta.status_code == 200, respuesta.text
    assert _orden(cliente, entregada)["pagos"][0]["vigente"] is False
