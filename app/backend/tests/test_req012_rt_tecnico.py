"""REQ012 (DEC-AJ-87): el Tecnico crea y define Ordenes de Equipos RT.

- ORDEN_RT_CREAR (Recepcion y Tecnico por defecto) habilita el alta de
  Ordenes RT_INTERNO; ORDEN_CREAR queda solo para clientes externos.
- En una Orden RT en REQUERIMIENTO, el Tecnico agrega los trabajos y
  finaliza la definicion con sus permisos predeterminados; en una de
  cliente externo, en el ingreso, no.
- La bandeja DEFINICION_RT le muestra al Tecnico solo Ordenes RT; un
  usuario que tambien es Recepcion no la ve repetida.
- Los dos permisos se configuran por separado (Roles y permisos).
- Al habilitarse, la Orden RT entra sola a la cola con prioridad 4, sin
  comprobante de ingreso y sin que el Tecnico tenga PRIORIDAD_DEFINIR
  (ampliacion aprobada el 11/12).

La migracion que copia la configuracion vigente esta probada sobre
PostgreSQL en ``tests/postgres/test_req012_migracion_postgres.py``.
"""

import json

import pytest
from fastapi.testclient import TestClient

from app.application.cola import encolar_si_ingreso_automatico
from app.core.config import Settings
from app.domain.models import (
    EstadoWorkflow,
    OrdenReparacion,
    OrigenOrden,
    RolUsuario,
    Usuario,
)
from app.main import create_app
from app.services import (
    habilitar_orden,
    permisos,
    validar_factibilidad_detalles,
)
from app.services.autorizacion import validar_alguno_de
from app.services.exceptions import PrecondicionInvalidaError
from app.services.workflow import registrar_paso
from tests import test_api_exc_rep_001 as exc
from tests import test_autenticacion as auth
from tests.fixtures import api_salidas as f
from tests.fixtures import flujo_mvp_rt as flujo_rt
from tests.fixtures.custodia import enviar_a_revision

app_supabase = auth.app_supabase
TECH = Usuario(id="TECH-001", nombre="T", rol=RolUsuario.TECNICO)
RECEP = Usuario(id="RECEP-001", nombre="R", rol=RolUsuario.RECEPCION)
COORD = Usuario(id="COORD-001", nombre="C", rol=RolUsuario.COORDINADOR_RMA)
ADMIN = Usuario(id="ADMIN-001", nombre="A", rol=RolUsuario.ADMINISTRADOR)


def _app(directorio, *, doble: bool = False) -> TestClient:
    f.sembrar(directorio, "10")
    if doble:
        ruta = directorio / "catalogs" / "usuarios.json"
        usuarios = json.loads(ruta.read_text("utf-8"))
        for usuario in usuarios:
            if usuario["id"] == f.TECNICO:
                usuario["roles"] = ["TECNICO", "RECEPCION"]
        ruta.write_text(json.dumps(usuarios), "utf-8")
    return TestClient(create_app(Settings(data_dir=directorio)))


@pytest.fixture
def cliente(tmp_path):
    with _app(tmp_path) as test_client:
        yield test_client


def _alta_rt(cliente, usuario_id, referencia="RT-0001"):
    return cliente.post(
        "/api/orders/rt-interno",
        json={
            "usuario_id": usuario_id,
            "equipo": {
                "marca": "Apple",
                "modelo": "iPhone 13",
                "falla_reportada": "No enciende.",
            },
            "referencia_rt": referencia,
        },
    )


def _alta_externa(cliente, usuario_id):
    return cliente.post(
        "/api/orders",
        json={
            "usuario_id": usuario_id,
            "cliente": {"nombre_apellido": "Cliente", "telefono": "341-1"},
            "equipo": {
                "marca": "Apple",
                "modelo": "iPhone 14",
                "falla_reportada": "No carga.",
            },
        },
    )


def _agregar(cliente, orden_id, usuario_id, tipo=f.BATERIA):
    return cliente.post(
        f"/api/orders/{orden_id}/details",
        json={"usuario_id": usuario_id, "tipo_reparacion_id": tipo},
    )


def _finalizar(cliente, orden_id, usuario_id):
    return cliente.post(
        f"/api/orders/{orden_id}/definition/finalize",
        json={"usuario_id": usuario_id},
    )


def _codigos(orden: dict) -> set[str]:
    return {a["codigo"] for a in orden["acciones_disponibles"]}


def _bandejas(cliente, usuario_id) -> dict[str, dict]:
    datos = f.ok(
        cliente.get("/api/work/inbox", params={"usuario_id": usuario_id})
    )
    return {b["codigo"]: b for b in datos["bandejas"]}


def _ids(bandeja: dict) -> list[str]:
    return [item["orden"]["id"] for item in bandeja["ordenes"]]


# --- Permisos predeterminados y configuracion ---


def test_predeterminados_separan_rt_de_clientes_externos():
    assert set(permisos.ORDEN_RT_CREAR) == {
        RolUsuario.RECEPCION,
        RolUsuario.TECNICO,
    }
    # ORDEN_CREAR conserva su predeterminado.
    assert permisos.ORDEN_CREAR == (RolUsuario.RECEPCION,)
    assert RolUsuario.TECNICO in permisos.PRODUCTOS_RT_CONSULTAR
    # Sincronizar productos sigue sin el Tecnico.
    assert RolUsuario.TECNICO not in permisos.PRODUCTOS_RT_SINCRONIZAR
    registro = permisos.REGISTRO["ORDEN_RT_CREAR"]
    assert registro.configurable
    assert registro.grupo == permisos.REGISTRO["ORDEN_CREAR"].grupo


def test_los_dos_permisos_se_configuran_por_separado():
    politica = {
        "ORDEN_RT_CREAR": (RolUsuario.COORDINADOR_RMA,),
        "ORDEN_CREAR": (RolUsuario.TECNICO,),
    }
    with permisos.politica_vigente(lambda: politica):
        validar_alguno_de(COORD, permisos.ORDEN_RT_CREAR)
        with pytest.raises(PrecondicionInvalidaError):
            validar_alguno_de(TECH, permisos.ORDEN_RT_CREAR)
        validar_alguno_de(TECH, permisos.ORDEN_CREAR)
    # Sin politica vuelven los predeterminados.
    validar_alguno_de(TECH, permisos.ORDEN_RT_CREAR)
    with pytest.raises(PrecondicionInvalidaError):
        validar_alguno_de(TECH, permisos.ORDEN_CREAR)


def test_el_catalogo_de_permisos_lista_orden_rt_crear(cliente):
    catalogo = f.ok(cliente.get("/api/admin/permissions"))
    rt = next(p for p in catalogo if p["codigo"] == "ORDEN_RT_CREAR")
    assert rt["configurable"] is True
    assert set(rt["vigentes"]) == {"RECEPCION", "TECNICO"}
    externo = next(p for p in catalogo if p["codigo"] == "ORDEN_CREAR")
    assert "TECNICO" not in externo["vigentes"]
    assert "externos" in externo["descripcion"]


def test_mis_permisos_del_tecnico(cliente):
    usuarios = {u["id"]: u for u in f.ok(cliente.get("/api/catalogs/users"))}
    propios = set(usuarios[f.TECNICO]["permisos"])
    assert {"ORDEN_RT_CREAR", "PRODUCTOS_RT_CONSULTAR"} <= propios
    assert "ORDEN_CREAR" not in propios
    assert "PRODUCTOS_RT_SINCRONIZAR" not in propios


def test_con_sesion_el_tecnico_entra_a_equipos_rt(app_supabase):
    cliente = TestClient(app_supabase)
    tecnico = auth.sesion(f.TECNICO)
    yo = f.ok(cliente.get("/api/me", headers=tecnico))
    assert {"ORDEN_RT_CREAR", "PRODUCTOS_RT_CONSULTAR"} <= set(yo["permisos"])
    assert "ORDEN_CREAR" not in yo["permisos"]
    # El listado de Equipos RT (PRODUCTOS_RT_CONSULTAR en la ruta) ya no
    # le responde 403; sincronizar, si.
    assert cliente.get("/api/rt-products", headers=tecnico).status_code != 403
    auth._error(
        cliente.post("/api/rt-products/sync", json={}, headers=tecnico),
        403,
        "ROL_NO_AUTORIZADO",
    )
    # Equipo RT sin IMEI: el identificador provisional (ORDEN_RT_CREAR).
    assert (
        cliente.post(
            "/api/equipment/provisional-identifier", headers=tecnico
        ).status_code
        == 200
    )
    # Por la API directa tampoco crea Ordenes de clientes externos.
    externa = cliente.post(
        "/api/orders",
        json={
            "usuario_id": f.TECNICO,
            "cliente": {"nombre_apellido": "Cliente", "telefono": "341-1"},
            "equipo": {
                "marca": "Apple",
                "modelo": "iPhone 14",
                "falla_reportada": "No carga.",
            },
        },
        headers=tecnico,
    )
    assert externa.status_code in (403, 409), externa.text
    assert f.ok(cliente.get("/api/orders", headers=tecnico)) == []


# --- Alta ---


def test_el_tecnico_crea_rt_pero_no_ordenes_de_clientes(cliente):
    orden = f.ok(_alta_rt(cliente, f.TECNICO))
    assert orden["origen"] == "RT_INTERNO"
    assert orden["estado_workflow"] == "REQUERIMIENTO"
    assert orden["historial"][0]["usuario_id"] == f.TECNICO

    f.conflicto(_alta_externa(cliente, f.TECNICO))
    assert len(f.ok(cliente.get("/api/orders"))) == 1


def test_el_tecnico_crea_rt_con_un_trabajo_inicial(cliente):
    respuesta = cliente.post(
        "/api/orders/rt-interno",
        json={
            "usuario_id": f.TECNICO,
            "equipo": {
                "marca": "Apple",
                "modelo": "iPhone 13",
                "falla_reportada": "No enciende.",
            },
            "referencia_rt": "RT-0002",
            "trabajo_inicial": f.BATERIA,
        },
    )
    orden = f.ok(respuesta)
    assert [d["tipo_reparacion_id"] for d in orden["reparaciones_detail"]] == [
        f.BATERIA
    ]


def test_recepcion_sigue_creando_las_dos(cliente):
    f.ok(_alta_rt(cliente, f.RECEPCION))
    f.ok(_alta_externa(cliente, f.RECEPCION))


@pytest.mark.parametrize("usuario", [f.COORDINADOR, f.ADMINISTRADOR])
def test_los_demas_roles_no_cambian(cliente, usuario):
    # Sin politica configurada ninguno de los dos permisos los incluye
    # (en UAT la migracion conserva lo configurado en ORDEN_CREAR).
    f.conflicto(_alta_rt(cliente, usuario))
    f.conflicto(_alta_externa(cliente, usuario))


# --- Definicion por el Tecnico ---


def test_el_tecnico_define_su_orden_rt_y_sigue_el_circuito(cliente):
    orden_id = f.ok(_alta_rt(cliente, f.TECNICO))["id"]
    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    assert "AGREGAR_DETALLE" in _codigos(orden)

    orden = f.ok(_agregar(cliente, orden_id, f.TECNICO))
    finalizar = next(
        a
        for a in orden["acciones_disponibles"]
        if a["codigo"] == "FINALIZAR_DEFINICION"
    )
    assert "TECNICO" in finalizar["roles"]
    orden = f.ok(_finalizar(cliente, orden_id, f.TECNICO))
    detalle = orden["reparaciones_detail"][0]
    assert detalle["estado"] != "PENDIENTE_AUTORIZACION"
    # Entra sola a la cola con la prioridad predeterminada.
    assert orden["estado_workflow"] == "EN_COLA"
    assert orden["prioridad"] == 4

    # Sigue el circuito habitual: toma, ejecucion.
    assert orden_id in _ids(_bandejas(cliente, f.TECNICO)["COLA"])
    f.tomar(cliente, orden_id)
    ejecucion = f.iniciar(cliente, orden_id)
    orden = f.ok(f.cerrar_ejecucion(cliente, orden_id, ejecucion))
    assert orden["reparaciones_detail"][0]["estado"] == "COMPLETO"


# --- Ingreso automatico a la cola ---


def _paso(orden: dict, proceso: str) -> list[dict]:
    return [p for p in orden["historial"] if p["process_id"] == proceso]


def test_recorrido_completo_solo_con_el_tecnico(cliente):
    """Alta, definicion, cola, toma y ejecucion con un usuario que solo es
    Tecnico: nadie de Recepcion ni de Coordinacion interviene."""
    assert RolUsuario.TECNICO not in permisos.PRIORIDAD_DEFINIR
    orden_id = f.ok(_alta_rt(cliente, f.TECNICO))["id"]
    f.ok(_agregar(cliente, orden_id, f.TECNICO))
    orden = f.ok(_finalizar(cliente, orden_id, f.TECNICO))
    assert orden["estado_workflow"] == "EN_COLA"
    assert orden["prioridad"] == 4
    (prioridad,) = _paso(orden, "PROC-REP-150")
    assert prioridad["observacion"] == "4 (predeterminada)"
    assert "ENCOLAR" not in _codigos(orden)
    # No queda esperando prioridad en ninguna bandeja.
    for usuario in (f.RECEPCION, f.COORDINADOR):
        priorizar = _bandejas(cliente, usuario).get("PRIORIZAR")
        assert priorizar is None or orden_id not in _ids(priorizar)

    f.tomar(cliente, orden_id)
    ejecucion = f.iniciar(cliente, orden_id)
    orden = f.ok(f.cerrar_ejecucion(cliente, orden_id, ejecucion))
    assert orden["reparaciones_detail"][0]["estado"] == "COMPLETO"
    actores = {p.get("usuario_id") for p in orden["historial"]} - {None}
    assert actores == {f.TECNICO}


def test_la_orden_rt_creada_por_recepcion_tambien_entra_sola(cliente):
    orden_id = f.ok(_alta_rt(cliente, f.RECEPCION))["id"]
    f.ok(_agregar(cliente, orden_id, f.RECEPCION))
    orden = f.ok(_finalizar(cliente, orden_id, f.RECEPCION))
    assert orden["estado_workflow"] == "EN_COLA"
    assert orden["prioridad"] == 4


def test_la_prioridad_automatica_no_se_repite_y_se_puede_cambiar(cliente):
    orden_id = f.ok(_alta_rt(cliente, f.TECNICO))["id"]
    f.ok(_agregar(cliente, orden_id, f.TECNICO))
    f.ok(_finalizar(cliente, orden_id, f.TECNICO))
    # Priorizar de nuevo se rechaza: la prioridad se asigna una sola vez.
    f.conflicto(
        cliente.post(
            f"/api/orders/{orden_id}/queue",
            json={"usuario_id": f.COORDINADOR, "prioridad": 1},
        )
    )
    # El Tecnico conserva el cambio de prioridad (PRIORIDAD_CAMBIAR).
    orden = f.ok(
        cliente.post(
            f"/api/orders/{orden_id}/priority",
            json={"usuario_id": f.TECNICO, "prioridad": 2},
        )
    )
    assert orden["prioridad"] == 2
    assert len(_paso(orden, "PROC-REP-150")) == 1
    assert len(_paso(orden, "PROC-REP-170")) == 1


def test_factibilidad_parcial_entra_a_la_cola(tmp_path):
    with _app(tmp_path) as cliente:
        exc._fijar_stock(tmp_path, **{f.INSUMO_PANTALLA: 0})
        orden_id = f.ok(_alta_rt(cliente, f.TECNICO))["id"]
        f.ok(_agregar(cliente, orden_id, f.TECNICO, f.BATERIA))
        f.ok(_agregar(cliente, orden_id, f.TECNICO, f.PANTALLA))
        orden = f.ok(_finalizar(cliente, orden_id, f.TECNICO))
        assert orden["estado_workflow"] == "EN_COLA"
        assert orden["prioridad"] == 4
        condiciones = {d["condicion"] for d in orden["reparaciones_detail"]}
        assert "BLOQUEADO_POR_RECURSOS" in condiciones


def test_sin_recursos_espera_y_entra_al_revalidar(tmp_path):
    with _app(tmp_path) as cliente:
        exc._fijar_stock(tmp_path, **{f.INSUMO_BATERIA: 0})
        orden_id = f.ok(_alta_rt(cliente, f.TECNICO))["id"]
        f.ok(_agregar(cliente, orden_id, f.TECNICO))
        orden = f.ok(_finalizar(cliente, orden_id, f.TECNICO))
        assert orden["estado_workflow"] != "EN_COLA"
        assert not _paso(orden, "PROC-REP-150")

        exc._fijar_stock(tmp_path, **{f.INSUMO_BATERIA: 5})
        f.ok(exc._esperar(cliente, orden_id))
        orden = f.ok(exc._revalidar(cliente, orden_id))
        assert orden["estado_workflow"] == "EN_COLA"
        assert orden["prioridad"] == 4
        assert len(_paso(orden, "PROC-REP-150")) == 1


def test_una_orden_rt_ya_habilitada_sin_prioridad_no_entra_sola():
    """Las Ordenes RT que quedaron habilitadas y esperando prioridad antes
    del cambio no entran solas: solo entra la que se habilita en el mismo
    comando (el ultimo paso es PROC-REP-140)."""
    orden = _orden_rt_habilitada()
    assert (
        encolar_si_ingreso_automatico(
            orden, fecha=flujo_rt.t(30)
        ).estado_workflow
        is EstadoWorkflow.EN_COLA
    )

    # La misma Orden con un paso posterior a la habilitacion (por ejemplo,
    # una reevaluacion) ya no es una habilitacion de este comando.
    orden = registrar_paso(
        _orden_rt_habilitada(),
        process_id="PROC-REP-211",
        accion="EVALUAR",
        fecha=flujo_rt.t(30),
    )
    sigue = encolar_si_ingreso_automatico(orden, fecha=flujo_rt.t(30))
    assert sigue.estado_workflow is EstadoWorkflow.HABILITADA
    assert sigue.historial == orden.historial


def test_el_circuito_de_cliente_externo_no_cambia():
    """Sin comprobante de ingreso, una Orden de cliente externo recien
    habilitada sigue esperando la priorizacion manual."""
    orden = _orden_rt_habilitada()
    orden.origen = OrigenOrden.CLIENTE_EXTERNO
    sigue = encolar_si_ingreso_automatico(orden, fecha=flujo_rt.t(30))
    assert sigue.estado_workflow is EstadoWorkflow.HABILITADA


def _orden_rt_habilitada() -> OrdenReparacion:
    """Orden RT con la factibilidad aprobada, recien habilitada."""
    orden, _ = validar_factibilidad_detalles(
        flujo_rt.orden_rt_con_detalle(),
        insumos=flujo_rt.INSUMOS,
        insumos_previstos=flujo_rt.INSUMOS_PREVISTOS,
        fecha=flujo_rt.t(15),
    )
    return habilitar_orden(orden, fecha=flujo_rt.t(20))


# --- Definicion: lo que no cambia ---


def test_el_tecnico_no_define_en_el_ingreso_de_un_cliente(cliente):
    orden_id = f.crear(cliente)
    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    tecnico = {
        a["codigo"]
        for a in orden["acciones_disponibles"]
        if "TECNICO" in a["roles"]
    }
    assert "AGREGAR_DETALLE" not in tecnico
    assert "FINALIZAR_DEFINICION" not in tecnico
    f.conflicto(_agregar(cliente, orden_id, f.TECNICO))
    f.ok(_agregar(cliente, orden_id, f.RECEPCION))
    f.conflicto(_finalizar(cliente, orden_id, f.TECNICO))


def test_la_situacion_rt_no_deriva_a_recepcion(cliente):
    orden_id = f.ok(_alta_rt(cliente, f.TECNICO))["id"]
    orden = f.ok(cliente.get(f"/api/orders/{orden_id}"))
    situacion = orden["situacion"]
    texto = f"{situacion['titulo']} {situacion['descripcion']}".lower()
    assert "recepci" not in texto
    roles = {
        rol
        for tarea in situacion["tareas"]
        for accion in tarea["acciones"]
        for rol in accion["roles"]
    }
    assert "TECNICO" in roles
    for tarea in situacion["tareas"]:
        assert "recepci" not in tarea["motivo"].lower(), tarea


# --- Bandeja ---


def test_la_bandeja_del_tecnico_muestra_solo_ordenes_rt(cliente):
    rt = f.ok(_alta_rt(cliente, f.TECNICO))["id"]
    externa = f.crear(cliente)
    bandejas = _bandejas(cliente, f.TECNICO)
    assert _ids(bandejas["DEFINICION_RT"]) == [rt]
    assert externa not in _ids(bandejas["DEFINICION_RT"])
    # Recepcion las sigue viendo en su bandeja de definicion.
    recepcion = _bandejas(cliente, f.RECEPCION)
    assert "DEFINICION_RT" not in recepcion
    assert {rt, externa} <= set(_ids(recepcion["DEFINICION"]))

    # Al finalizar la definicion sale de la bandeja.
    f.ok(_agregar(cliente, rt, f.TECNICO))
    f.ok(_finalizar(cliente, rt, f.TECNICO))
    assert _ids(_bandejas(cliente, f.TECNICO)["DEFINICION_RT"]) == []


def test_la_bandeja_rt_es_solo_del_ingreso(cliente):
    """En revision tecnica, la Orden RT esta en «Revisiones técnicas»."""
    rt = f.ok(_alta_rt(cliente, f.RECEPCION))["id"]
    f.ok(enviar_a_revision(cliente, rt))
    bandejas = _bandejas(cliente, f.TECNICO)
    assert _ids(bandejas["DEFINICION_RT"]) == []
    assert rt in _ids(bandejas["REVISIONES"])


def test_usuario_tecnico_y_recepcion(tmp_path):
    with _app(tmp_path, doble=True) as cliente:
        rt = f.ok(_alta_rt(cliente, f.TECNICO))["id"]
        externa = f.ok(_alta_externa(cliente, f.TECNICO))["id"]
        datos = f.ok(
            cliente.get("/api/work/inbox", params={"usuario_id": f.TECNICO})
        )
        codigos = [b["codigo"] for b in datos["bandejas"]]
        assert len(codigos) == len(set(codigos))
        # Con la bandeja de Recepcion no se repite la de Equipos RT.
        assert "DEFINICION" in codigos
        assert "DEFINICION_RT" not in codigos
        definicion = next(
            b for b in datos["bandejas"] if b["codigo"] == "DEFINICION"
        )
        assert {rt, externa} <= set(_ids(definicion))
        # Y puede definir las dos.
        f.ok(_agregar(cliente, rt, f.TECNICO))
        f.ok(_agregar(cliente, externa, f.TECNICO))
