"""VAL-37 (DEC-AJ-48): usuarios, roles y contrasenas sobre PostgreSQL, con
sesion real.

Supabase Auth esta simulado (``tests/fixtures/cuentas_simuladas.py``):
cuentas en memoria y tokens ES256 con ``amr``, como los del proyecto. La
politica temporal es la de UAT (``123456``) salvo donde se indica.
"""

from dataclasses import dataclass, replace

import pytest

pytest.importorskip("psycopg_pool")

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.contrasenas import PoliticaTemporal  # noqa: E402
from app.storage.postgres.acciones import (  # noqa: E402
    PostgresRegistroDeAcciones,
)
from app.storage.postgres.catalogos import (  # noqa: E402
    PostgresCatalogosRepository,
)
from app.storage.postgres.configuracion import (  # noqa: E402
    PostgresConfiguracionRepository,
)
from app.storage.postgres.usuarios import (  # noqa: E402
    PostgresUsuariosRepository,
)
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures.cuentas_simuladas import (  # noqa: E402
    CuentasSimuladas,
    autenticacion,
    identidad,
    token,
)
from tests.postgres import test_ordenes_postgres as ordenes  # noqa: E402
from tests.postgres.test_ordenes_postgres import _sql  # noqa: E402

armar = ordenes.armar
base = ordenes.base
corpus = ordenes.corpus
plantilla = ordenes.plantilla

PERSONAL = "Personal-Clave-1"
NUEVA = "Taller-Rosario-26"


@dataclass
class Sistema:
    app: object
    cliente: TestClient
    cuentas: CuentasSimuladas
    base: str

    def politica(self, politica: PoliticaTemporal) -> None:
        self.app.state.contexto = replace(
            self.app.state.contexto, politica_temporal=politica
        )

    def sesion(self, usuario: str, contrasena: str, *, hace_s=0) -> dict:
        valor = self.cuentas.iniciar_sesion(
            identidad(usuario), contrasena, hace_s=hace_s
        )
        assert valor is not None, f"{usuario} no pudo iniciar sesion"
        return {"Authorization": f"Bearer {valor}"}

    def admin(self) -> dict:
        return self.sesion("administracion", PERSONAL)


@pytest.fixture
def sistema(armar, base, tmp_path):
    f.sembrar(tmp_path)
    app = create_app(Settings(data_dir=tmp_path))
    repo, unidad = armar(pool_max=6)
    cuentas = CuentasSimuladas()
    app.state.contexto = replace(
        app.state.contexto,
        ordenes=repo,
        catalogos=PostgresCatalogosRepository(unidad),
        unidad_de_trabajo=unidad,
        acciones=PostgresRegistroDeAcciones(unidad),
        configuracion=PostgresConfiguracionRepository(unidad),
        usuarios=PostgresUsuariosRepository(unidad),
        cuentas=cuentas,
        acceso_real=True,
        politica_temporal=PoliticaTemporal(fija=True),
    )
    # Usuarios actuales con cuenta vinculada y contrasena personal (como los
    # cuatro de UAT): la migracion no les cambia nada.
    for codigo, usuario in (
        (f.ADMINISTRADOR, "administracion"),
        (f.RECEPCION, "recepcion"),
    ):
        cuenta = cuentas.crear(identidad(usuario), PERSONAL)
        _sql(
            base,
            "update rma.usuario set auth_user_id = %s, email = %s "
            "where codigo = %s returning codigo",
            (cuenta, identidad(usuario), codigo),
        )
    app.state.autenticacion = autenticacion()
    with TestClient(app) as cliente:
        yield Sistema(app, cliente, cuentas, base)


def _alta(sistema, usuario="jperez", roles=("RECEPCION",), **cambios):
    return sistema.cliente.post(
        "/api/admin/users",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "nombre": "Juan Pérez",
            "usuario_acceso": usuario,
            "roles": list(roles),
            **cambios,
        },
        headers=sistema.admin(),
    )


def _cambiar(sistema, encabezados, actual, nueva, confirmacion=None):
    return sistema.cliente.post(
        "/api/me/password",
        json={
            "actual": actual,
            "nueva": nueva,
            "confirmacion": nueva if confirmacion is None else confirmacion,
        },
        headers=encabezados,
    )


def _auditoria(base, clave):
    return _sql(
        base,
        """
        select c.campo, c.valor_anterior, c.valor_nuevo, u.codigo
          from rma.cambio_configuracion c
          join rma.usuario u on u.id = c.usuario_id
         where c.entidad = 'USUARIO' and c.clave = %s
         order by c.secuencia
        """,
        (clave,),
    )


def _sin_secretos(base, *secretos):
    """Ningun secreto en la auditoria ni en la tabla de usuarios."""
    filas = _sql(
        base,
        "select coalesce(string_agg(concat_ws('|', campo, valor_anterior, "
        "valor_nuevo), '#'), '') from rma.cambio_configuracion",
    )[0][0] + str(_sql(base, "select * from rma.usuario"))
    for secreto in secretos:
        assert secreto not in filas


def _estado(base, codigo):
    return _sql(
        base,
        """
        select debe_cambiar_contrasena, contrasena_temporal_hasta is not null,
               sesiones_desde is not null, intentos_contrasena,
               contrasena_bloqueada_hasta is not null
          from rma.usuario where codigo = %s
        """,
        (codigo,),
    )[0]


# --- Administracion ----------------------------------------------------------


def test_alta_con_rol_recepcion_y_temporal_de_uat(sistema):
    respuesta = _alta(sistema)
    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.headers["cache-control"] == "no-store"
    assert "123456" not in respuesta.text
    datos = respuesta.json()
    usuario = datos["usuario"]
    assert datos["contrasena_temporal"] == {"tipo": "FIJA_UAT"}
    assert usuario["id"].startswith("USR-")
    assert (usuario["rol"], usuario["roles"]) == ("RECEPCION", ["RECEPCION"])
    assert usuario["usuario_acceso"] == "jperez"
    assert usuario["con_acceso"] and usuario["debe_cambiar_contrasena"]
    assert usuario["contrasena_temporal_hasta"]
    assert sistema.cuentas.contrasena_de(identidad("jperez")) == "123456"
    assert _sql(
        sistema.base,
        "select email, auth_user_id::text from rma.usuario where codigo = %s",
        (usuario["id"],),
    ) == [
        (identidad("jperez"), sistema.cuentas.cuenta_de(identidad("jperez")))
    ]
    assert _auditoria(sistema.base, usuario["id"]) == [
        ("alta", None, "Juan Pérez", f.ADMINISTRADOR),
        ("roles", None, "RECEPCION", f.ADMINISTRADOR),
        ("acceso", None, "jperez", f.ADMINISTRADOR),
        ("contrasena", None, "TEMPORAL_FIJA_UAT", f.ADMINISTRADOR),
    ]
    _sin_secretos(sistema.base, "123456")
    listado = {
        u["id"]: u
        for u in f.ok(
            sistema.cliente.get("/api/admin/users", headers=sistema.admin())
        )
    }
    assert listado[usuario["id"]]["debe_cambiar_contrasena"] is True
    assert listado[f.ADMINISTRADOR]["debe_cambiar_contrasena"] is False


def test_alta_con_rol_tecnico_y_temporal_aleatoria(sistema):
    sistema.politica(PoliticaTemporal(fija=False))
    datos = f.ok(_alta(sistema, "mgomez", roles=("TECNICO",)))
    temporal = datos["contrasena_temporal"]
    assert temporal["tipo"] == "ALEATORIA" and len(temporal["valor"]) == 16
    assert (
        sistema.cuentas.contrasena_de(identidad("mgomez")) == temporal["valor"]
    )
    assert datos["usuario"]["roles"] == ["TECNICO"]
    assert _auditoria(sistema.base, datos["usuario"]["id"])[-1][2] == (
        "TEMPORAL_ALEATORIA"
    )
    _sin_secretos(sistema.base, temporal["valor"])
    # El listado nunca la vuelve a mostrar.
    assert (
        temporal["valor"]
        not in sistema.cliente.get(
            "/api/admin/users", headers=sistema.admin()
        ).text
    )


def test_alta_duplicada_y_datos_invalidos(sistema):
    f.ok(_alta(sistema))
    for usuario in ("jperez", "JPerez"):
        assert (
            f.conflicto(_alta(sistema, usuario), "USUARIO_ACCESO_EN_USO")
            == "Ya hay un usuario con ese usuario de acceso."
        )
    # Una cuenta de Supabase sin usuario de RMA (huerfana) tambien choca.
    sistema.cuentas.crear(identidad("huerfana"), "Otra-Clave-12")
    f.conflicto(_alta(sistema, "huerfana"), "USUARIO_ACCESO_EN_USO")
    for usuario in ("ab", "Juan Perez", "-x-y", None):
        assert _alta(sistema, usuario).status_code == 409
    assert _alta(sistema, "otro", roles=()).status_code == 422
    assert _sql(
        sistema.base,
        "select count(*) from rma.usuario where codigo like 'USR-%%'",
    ) == [(1,)]
    assert [c["email"] for c in sistema.cuentas.cuentas.values()].count(
        identidad("huerfana")
    ) == 1


def test_modificar_el_rol_y_los_datos(sistema):
    codigo = f.ok(_alta(sistema))["usuario"]["id"]
    usuario = f.ok(
        sistema.cliente.put(
            f"/api/admin/users/{codigo}/roles",
            json={"usuario_id": f.ADMINISTRADOR, "roles": ["TECNICO"]},
            headers=sistema.admin(),
        )
    )
    assert usuario["roles"] == ["TECNICO"]
    usuario = f.ok(
        sistema.cliente.put(
            f"/api/admin/users/{codigo}",
            json={"usuario_id": f.ADMINISTRADOR, "nombre": "Juan A. Pérez"},
            headers=sistema.admin(),
        )
    )
    assert usuario["nombre"] == "Juan A. Pérez"
    assert _auditoria(sistema.base, codigo)[-2:] == [
        ("roles", "RECEPCION", "TECNICO", f.ADMINISTRADOR),
        ("nombre", "Juan Pérez", "Juan A. Pérez", f.ADMINISTRADOR),
    ]
    sin_cambios = sistema.cliente.put(
        f"/api/admin/users/{codigo}",
        json={"usuario_id": f.ADMINISTRADOR, "nombre": "Juan A. Pérez"},
        headers=sistema.admin(),
    )
    assert "no hay cambios" in f.conflicto(sin_cambios)


def test_desactivar_y_activar(sistema):
    recepcion = sistema.sesion("recepcion", PERSONAL)
    assert sistema.cliente.get("/api/me", headers=recepcion).status_code == 200

    def estado(activo):
        return sistema.cliente.put(
            f"/api/admin/users/{f.RECEPCION}",
            json={"usuario_id": f.ADMINISTRADOR, "activo": activo},
            headers=sistema.admin(),
        )

    assert f.ok(estado(False))["activo"] is False
    respuesta = sistema.cliente.get("/api/me", headers=recepcion)
    assert respuesta.status_code == 403
    assert respuesta.json()["error"]["codigo"] == "USUARIO_INACTIVO"
    assert f.ok(estado(True))["activo"] is True
    assert sistema.cliente.get("/api/me", headers=recepcion).status_code == 200
    assert _auditoria(sistema.base, f.RECEPCION) == [
        ("activo", "ACTIVO", "INACTIVO", f.ADMINISTRADOR),
        ("activo", "INACTIVO", "ACTIVO", f.ADMINISTRADOR),
    ]


def test_nunca_sin_administrador_activo(sistema):
    # Ni a si mismo ni quitandose el rol, siendo el unico.
    propio = sistema.cliente.put(
        f"/api/admin/users/{f.ADMINISTRADOR}",
        json={"usuario_id": f.ADMINISTRADOR, "activo": False},
        headers=sistema.admin(),
    )
    assert "propio usuario" in f.conflicto(propio)
    sin_rol = sistema.cliente.put(
        f"/api/admin/users/{f.ADMINISTRADOR}/roles",
        json={"usuario_id": f.ADMINISTRADOR, "roles": ["RECEPCION"]},
        headers=sistema.admin(),
    )
    assert "sin un Administrador" in f.conflicto(sin_rol)
    # Con un segundo Administrador, el primero puede desactivarlo; y el
    # segundo, al primero (queda uno).
    segundo = f.ok(_alta(sistema, "admin2", roles=("ADMINISTRADOR",)))
    codigo = segundo["usuario"]["id"]
    _sql(
        sistema.base,
        "update rma.usuario set debe_cambiar_contrasena = false, "
        "contrasena_temporal_hasta = null where codigo = %s returning codigo",
        (codigo,),
    )
    sesion_segundo = sistema.sesion("admin2", "123456")
    f.ok(
        sistema.cliente.put(
            f"/api/admin/users/{f.ADMINISTRADOR}",
            json={"usuario_id": codigo, "activo": False},
            headers=sesion_segundo,
        )
    )
    activos = _sql(
        sistema.base,
        """
        select count(*) from rma.usuario u
          join rma.usuario_rol ur on ur.usuario_id = u.id
          join rma.rol r on r.id = ur.rol_id
         where u.activo and r.codigo = 'ADMINISTRADOR'
        """,
    )
    assert activos == [(1,)]
    propio = sistema.cliente.put(
        f"/api/admin/users/{codigo}",
        json={"usuario_id": codigo, "activo": False},
        headers=sesion_segundo,
    )
    assert "propio usuario" in f.conflicto(propio)


def test_sin_permiso_administrativo_ni_por_la_api(sistema):
    codigo = f.ok(_alta(sistema))["usuario"]["id"]
    recepcion = sistema.sesion("recepcion", PERSONAL)
    pedidos = [
        (
            "post",
            "/api/admin/users",
            {
                "usuario_id": f.RECEPCION,
                "nombre": "X",
                "usuario_acceso": "xx1",
                "roles": ["ADMINISTRADOR"],
            },
        ),
        (
            "put",
            f"/api/admin/users/{codigo}",
            {
                "usuario_id": f.RECEPCION,
                "activo": False,
            },
        ),
        (
            "put",
            f"/api/admin/users/{codigo}/roles",
            {
                "usuario_id": f.RECEPCION,
                "roles": ["ADMINISTRADOR"],
            },
        ),
        (
            "post",
            f"/api/admin/users/{codigo}/password-reset",
            {
                "usuario_id": f.RECEPCION,
            },
        ),
        (
            "post",
            f"/api/admin/users/{f.COORDINADOR}/access",
            {
                "usuario_id": f.RECEPCION,
                "usuario_acceso": "coordinacion",
            },
        ),
        ("get", "/api/admin/users", None),
    ]
    for metodo, ruta, cuerpo in pedidos:
        argumentos = {"headers": recepcion}
        if cuerpo is not None:
            argumentos["json"] = cuerpo
        respuesta = getattr(sistema.cliente, metodo)(ruta, **argumentos)
        assert respuesta.status_code == 403, (ruta, respuesta.text)
        assert respuesta.json()["error"]["codigo"] == "ROL_NO_AUTORIZADO"
        # Otro usuario_id que el de la sesion tampoco pasa.
        if cuerpo is not None:
            ajeno = {**cuerpo, "usuario_id": f.ADMINISTRADOR}
            respuesta = getattr(sistema.cliente, metodo)(
                ruta, json=ajeno, headers=recepcion
            )
            assert respuesta.status_code == 403
    assert _sql(
        sistema.base,
        "select count(*) from rma.usuario where codigo like 'USR-%%'",
    ) == [(1,)]
    assert _estado(sistema.base, codigo)[0] is True


def test_restablecer_cierra_sesiones_y_exige_cambio(sistema):
    anterior = sistema.sesion("recepcion", PERSONAL, hace_s=60)
    # Iniciada un segundo antes del restablecimiento: tambien se cierra.
    reciente = sistema.sesion("recepcion", PERSONAL, hace_s=1)
    renovada = {
        "Authorization": "Bearer "
        + token(
            sistema.cuentas.cuenta_de(identidad("recepcion")),
            hace_s=60,
            renovado=True,
        )
    }
    for sesion in (anterior, renovada, reciente):
        assert (
            sistema.cliente.get("/api/me", headers=sesion).status_code == 200
        )
    respuesta = sistema.cliente.post(
        f"/api/admin/users/{f.RECEPCION}/password-reset",
        json={"usuario_id": f.ADMINISTRADOR},
        headers=sistema.admin(),
    )
    datos = f.ok(respuesta)
    assert respuesta.headers["cache-control"] == "no-store"
    assert datos["contrasena_temporal"] == {"tipo": "FIJA_UAT"}
    assert datos["usuario"]["debe_cambiar_contrasena"] is True
    assert sistema.cuentas.contrasena_de(identidad("recepcion")) == "123456"
    # Las sesiones anteriores (tambien renovadas) se cierran: 401.
    for sesion in (anterior, renovada, reciente):
        respuesta = sistema.cliente.get("/api/me", headers=sesion)
        assert respuesta.status_code == 401, respuesta.text
    # La contrasena anterior ya no sirve.
    assert (
        sistema.cuentas.iniciar_sesion(identidad("recepcion"), PERSONAL)
        is None
    )
    temporal = sistema.sesion("recepcion", "123456")
    assert f.ok(sistema.cliente.get("/api/me", headers=temporal))[
        "debe_cambiar_contrasena"
    ]
    assert _auditoria(sistema.base, f.RECEPCION) == [
        ("contrasena", None, "RESTABLECIDA_TEMPORAL_FIJA_UAT", f.ADMINISTRADOR)
    ]
    _sin_secretos(sistema.base, "123456", PERSONAL)
    # Sin cuenta de acceso no hay que restablecer.
    sin_acceso = sistema.cliente.post(
        f"/api/admin/users/{f.TECNICO}/password-reset",
        json={"usuario_id": f.ADMINISTRADOR},
        headers=sistema.admin(),
    )
    f.conflicto(sin_acceso, "USUARIO_SIN_ACCESO")


# --- Contrasenas -------------------------------------------------------------


def test_primer_ingreso_con_temporal_y_cambio_obligatorio(sistema):
    codigo = f.ok(_alta(sistema))["usuario"]["id"]
    temporal = sistema.sesion("jperez", "123456", hace_s=30)
    me = f.ok(sistema.cliente.get("/api/me", headers=temporal))
    assert (me["id"], me["debe_cambiar_contrasena"]) == (codigo, True)
    # Nada mas responde: ni Ordenes ni Configuracion ni los catalogos.
    for ruta in ("/api/orders", "/api/catalogs/users", "/api/admin/users"):
        respuesta = sistema.cliente.get(ruta, headers=temporal)
        assert respuesta.status_code == 403, ruta
        assert (
            respuesta.json()["error"]["codigo"]
            == "CAMBIO_CONTRASENA_REQUERIDO"
        )
    alta = sistema.cliente.post(
        "/api/orders",
        json={"usuario_id": codigo, "cliente": {}, "equipo": {}},
        headers=temporal,
    )
    assert alta.status_code == 403

    # Rechazos: debil, la temporal como permanente, sin coincidir,
    # actual incorrecta.
    debil = _cambiar(sistema, temporal, "123456", "corta")
    assert f.conflicto(debil, "CONTRASENA_DEBIL").startswith(
        "La contraseña nueva no es segura"
    )
    f.conflicto(
        _cambiar(sistema, temporal, "123456", "123456"), "CONTRASENA_DEBIL"
    )
    f.conflicto(
        _cambiar(sistema, temporal, "123456", NUEVA, NUEVA + "x"),
        "CONFIRMACION_NO_COINCIDE",
    )
    f.conflicto(
        _cambiar(sistema, temporal, "654321", NUEVA),
        "CONTRASENA_ACTUAL_INCORRECTA",
    )
    assert _estado(sistema.base, codigo)[:4] == (True, True, False, 1)

    usuario = f.ok(_cambiar(sistema, temporal, "123456", NUEVA))
    assert usuario["debe_cambiar_contrasena"] is False
    assert _estado(sistema.base, codigo) == (False, False, True, 0, False)
    assert sistema.cuentas.contrasena_de(identidad("jperez")) == NUEVA
    # La sesion de la temporal queda cerrada; la temporal ya no sirve.
    assert sistema.cliente.get("/api/me", headers=temporal).status_code == 401
    assert (
        sistema.cuentas.iniciar_sesion(identidad("jperez"), "123456") is None
    )
    nueva = sistema.sesion("jperez", NUEVA)
    assert sistema.cliente.get("/api/orders", headers=nueva).status_code == 200
    assert _auditoria(sistema.base, codigo)[-1] == (
        "contrasena",
        None,
        "CAMBIADA_POR_EL_USUARIO",
        codigo,
    )
    _sin_secretos(sistema.base, NUEVA, "123456")


def test_cambio_voluntario_desde_el_perfil(sistema):
    sesion = sistema.sesion("recepcion", PERSONAL, hace_s=30)
    f.conflicto(
        _cambiar(sistema, sesion, PERSONAL, PERSONAL), "CONTRASENA_REPETIDA"
    )
    con_usuario = _cambiar(sistema, sesion, PERSONAL, "recepcion-2026!")
    assert "tu usuario" in f.conflicto(con_usuario, "CONTRASENA_DEBIL")
    f.ok(_cambiar(sistema, sesion, PERSONAL, NUEVA))
    assert sistema.cliente.get("/api/me", headers=sesion).status_code == 401
    assert (
        sistema.cuentas.iniciar_sesion(identidad("recepcion"), PERSONAL)
        is None
    )
    assert (
        sistema.cliente.get(
            "/api/me", headers=sistema.sesion("recepcion", NUEVA)
        ).status_code
        == 200
    )
    assert _sql(
        sistema.base,
        "select contrasena_cambiada_en is not null from rma.usuario "
        "where codigo = %s",
        (f.RECEPCION,),
    ) == [(True,)]


def test_proteccion_frente_a_intentos_repetidos(sistema):
    sesion = sistema.sesion("recepcion", PERSONAL)
    for _ in range(4):
        f.conflicto(
            _cambiar(sistema, sesion, "Incorrecta-1", NUEVA),
            "CONTRASENA_ACTUAL_INCORRECTA",
        )
    quinto = _cambiar(sistema, sesion, "Incorrecta-1", NUEVA)
    assert quinto.status_code == 429, quinto.text
    assert quinto.json()["error"]["codigo"] == "DEMASIADOS_INTENTOS"
    verificaciones = sistema.cuentas.verificaciones
    # Bloqueado: ni con la correcta, y sin volver a preguntarle a Supabase.
    correcta = _cambiar(sistema, sesion, PERSONAL, NUEVA)
    assert correcta.status_code == 429
    assert sistema.cuentas.verificaciones == verificaciones
    assert sistema.cuentas.contrasena_de(identidad("recepcion")) == PERSONAL
    assert _estado(sistema.base, f.RECEPCION)[3:] == (0, True)
    # Vencido el bloqueo, vuelve a poder.
    _sql(
        sistema.base,
        "update rma.usuario set contrasena_bloqueada_hasta = now() - "
        "interval '1 minute' where codigo = %s returning codigo",
        (f.RECEPCION,),
    )
    f.ok(_cambiar(sistema, sesion, PERSONAL, NUEVA))


def test_la_temporal_vence(sistema):
    f.ok(_alta(sistema))
    temporal = sistema.sesion("jperez", "123456")
    _sql(
        sistema.base,
        "update rma.usuario set contrasena_temporal_hasta = now() - "
        "interval '1 minute' where email = %s returning codigo",
        (identidad("jperez"),),
    )
    for respuesta in (
        sistema.cliente.get("/api/me", headers=temporal),
        _cambiar(sistema, temporal, "123456", NUEVA),
    ):
        assert respuesta.status_code == 403
        assert (
            respuesta.json()["error"]["codigo"]
            == "CONTRASENA_TEMPORAL_VENCIDA"
        )


def test_si_supabase_falla_no_queda_nada_a_medias(sistema, monkeypatch):
    sistema.cuentas.caida = True
    caida = _alta(sistema)
    assert caida.status_code == 503
    assert caida.json()["error"]["codigo"] == "CUENTAS_NO_DISPONIBLES"
    restablecer = sistema.cliente.post(
        f"/api/admin/users/{f.RECEPCION}/password-reset",
        json={"usuario_id": f.ADMINISTRADOR},
        headers=sistema.admin(),
    )
    assert restablecer.status_code == 503
    assert _sql(
        sistema.base,
        "select count(*) from rma.usuario where codigo like 'USR-%%'",
    ) == [(0,)]
    assert _estado(sistema.base, f.RECEPCION)[0] is False
    assert _sql(
        sistema.base,
        "select count(*) from rma.cambio_configuracion "
        "where entidad = 'USUARIO'",
    ) == [(0,)]
    sistema.cuentas.caida = False

    # La cuenta se creo, pero RMA fallo despues: se elimina.
    def falla(*_, **__):
        raise RuntimeError("falla de la base")

    monkeypatch.setattr(PostgresUsuariosRepository, "vincular", falla)
    with pytest.raises(RuntimeError):
        _alta(sistema)
    assert sistema.cuentas.cuenta_de(identidad("jperez")) is None
    assert _sql(
        sistema.base,
        "select count(*) from rma.usuario where codigo like 'USR-%%'",
    ) == [(0,)]


def test_habilitar_el_acceso_de_un_usuario_existente(sistema):
    datos = f.ok(
        sistema.cliente.post(
            f"/api/admin/users/{f.COORDINADOR}/access",
            json={
                "usuario_id": f.ADMINISTRADOR,
                "usuario_acceso": "coordinacion",
            },
            headers=sistema.admin(),
        )
    )
    usuario = datos["usuario"]
    assert (usuario["id"], usuario["con_acceso"]) == (f.COORDINADOR, True)
    assert usuario["debe_cambiar_contrasena"] is True
    assert usuario["roles"] == ["COORDINADOR_RMA"]
    temporal = sistema.sesion("coordinacion", "123456")
    assert f.ok(sistema.cliente.get("/api/me", headers=temporal))["id"] == (
        f.COORDINADOR
    )
    otra_vez = sistema.cliente.post(
        f"/api/admin/users/{f.COORDINADOR}/access",
        json={"usuario_id": f.ADMINISTRADOR, "usuario_acceso": "coord2"},
        headers=sistema.admin(),
    )
    assert "ya tiene cuenta" in f.conflicto(otra_vez)
    ocupado = sistema.cliente.post(
        f"/api/admin/users/{f.TECNICO}/access",
        json={"usuario_id": f.ADMINISTRADOR, "usuario_acceso": "recepcion"},
        headers=sistema.admin(),
    )
    f.conflicto(ocupado, "USUARIO_ACCESO_EN_USO")


# --- Compatibilidad ----------------------------------------------------------


def test_los_usuarios_actuales_siguen_igual(sistema):
    """Transicion: la migracion no exige cambio ni cierra sesiones."""
    estados = _sql(
        sistema.base,
        """
        select codigo, debe_cambiar_contrasena, sesiones_desde,
               contrasena_temporal_hasta, intentos_contrasena
          from rma.usuario order by codigo
        """,
    )
    assert estados and all(
        fila[1:] == (False, None, None, 0) for fila in estados
    )
    for usuario in ("administracion", "recepcion"):
        sesion = sistema.sesion(usuario, PERSONAL, hace_s=3600)
        assert (
            sistema.cliente.get("/api/orders", headers=sesion).status_code
            == 200
        )
    # El selector de usuarios (sesion) no muestra el estado del acceso.
    usuarios = f.ok(
        sistema.cliente.get("/api/catalogs/users", headers=sistema.admin())
    )
    assert all("debe_cambiar_contrasena" not in u for u in usuarios)


def test_en_modo_demo_no_hay_contrasenas(sistema):
    sistema.app.state.autenticacion = type(sistema.app.state.autenticacion)(
        None
    )
    sistema.app.state.contexto = replace(
        sistema.app.state.contexto, acceso_real=False, cuentas=None
    )
    alta = sistema.cliente.post(
        "/api/admin/users",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "nombre": "Usuaria Demo",
            "roles": ["TECNICO"],
        },
    )
    datos = f.ok(alta)
    assert datos["contrasena_temporal"] is None
    assert datos["usuario"]["con_acceso"] is False
    assert datos["usuario"]["debe_cambiar_contrasena"] is False
    restablecer = sistema.cliente.post(
        f"/api/admin/users/{datos['usuario']['id']}/password-reset",
        json={"usuario_id": f.ADMINISTRADOR},
    )
    f.conflicto(restablecer, "SIN_AUTENTICACION_REAL")
    cambio = sistema.cliente.post(
        "/api/me/password",
        json={"actual": "a", "nueva": NUEVA, "confirmacion": NUEVA},
    )
    f.conflicto(cambio, "SIN_AUTENTICACION_REAL")
    # Sin sesion, el caso de uso valida igual el rol.
    sin_permiso = sistema.cliente.post(
        "/api/admin/users",
        json={
            "usuario_id": f.TECNICO,
            "nombre": "Otra",
            "roles": ["ADMINISTRADOR"],
        },
    )
    assert sin_permiso.status_code == 409
