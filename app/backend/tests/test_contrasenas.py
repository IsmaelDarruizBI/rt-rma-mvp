"""VAL-37 (DEC-AJ-48): politica de contrasenas, contrasena temporal,
cliente de la API de administracion de Supabase Auth y momento del inicio
de sesion del token. Sin base de datos ni red.
"""

import json
import time
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from pydantic import SecretStr

from app.core.autenticacion import (
    ConfiguracionAutenticacionError,
    VerificadorDeTokens,
    exigir_politica_contrasenas,
    parametros_de,
)
from app.core.config import Settings
from app.integraciones.cuentas_auth import (
    ContrasenaRechazadaError,
    CuentaExistenteError,
    CuentasError,
    CuentasNoDisponiblesError,
    CuentasSupabase,
)
from app.services.contrasenas import (
    CONTRASENA_TEMPORAL_UAT,
    PoliticaTemporal,
    TipoTemporal,
    generar_contrasena_temporal,
    motivos_contrasena_debil,
)

CASOS = json.loads(
    (Path(__file__).parent / "fixtures" / "contrasenas_casos.json").read_text(
        "utf-8"
    )
)["casos"]
SECRETO = "clave-administrativa-ficticia-de-prueba"


@pytest.mark.parametrize(
    "caso", CASOS, ids=[f"{i}" for i in range(len(CASOS))]
)
def test_tabla_de_casos_compartida_con_el_frontend(caso):
    motivos = motivos_contrasena_debil(
        caso["contrasena"], usuario_acceso=caso["usuario"]
    )
    assert [m.value for m in motivos] == caso["motivos"]


def test_la_temporal_de_uat_nunca_sirve_como_personal():
    assert motivos_contrasena_debil(CONTRASENA_TEMPORAL_UAT)
    assert motivos_contrasena_debil("123456" * 2)


def test_temporal_aleatoria_y_fija():
    valores = {generar_contrasena_temporal() for _ in range(50)}
    assert len(valores) == 50
    for valor in valores:
        assert len(valor) == 16 and valor.isalnum()
        assert any(c.isdigit() for c in valor)
        assert any(c.isalpha() for c in valor)
    aleatoria = PoliticaTemporal().nueva()
    assert aleatoria.tipo is TipoTemporal.ALEATORIA
    assert aleatoria.valor not in repr(aleatoria)
    fija = PoliticaTemporal(fija=True).nueva()
    assert (fija.tipo, fija.valor) == (TipoTemporal.FIJA_UAT, "123456")
    assert "123456" not in repr(fija)


@pytest.mark.parametrize("entorno", ["desarrollo", "produccion"])
def test_la_temporal_fija_solo_arranca_en_uat(entorno):
    with pytest.raises(ConfiguracionAutenticacionError, match="UAT"):
        exigir_politica_contrasenas(
            Settings(contrasena_temporal_fija=True, entorno=entorno)
        )
    exigir_politica_contrasenas(Settings(entorno=entorno))
    exigir_politica_contrasenas(
        Settings(contrasena_temporal_fija=True, entorno="uat")
    )


def test_la_clave_secreta_no_aparece_en_la_configuracion():
    settings = Settings(auth_supabase_secret_key=SECRETO)
    assert SECRETO not in repr(settings)
    assert SECRETO not in str(settings.model_dump())


class Transporte:
    """La API de Supabase Auth simulada: registra cada pedido."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.pedidos = []

    def __call__(self, metodo, ruta, cuerpo, encabezados):
        self.pedidos.append((metodo, ruta, cuerpo, encabezados))
        respuesta = self.respuestas.pop(0)
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta


def _cuentas(*respuestas):
    transporte = Transporte(*respuestas)
    return (
        CuentasSupabase(
            "https://p.supabase.co", SecretStr(SECRETO), transporte=transporte
        ),
        transporte,
    )


def test_crear_una_cuenta_confirmada():
    cuentas, transporte = _cuentas((200, {"id": "cuenta-1"}))
    assert cuentas.crear("jperez@usuarios.rma.invalid", "123456") == "cuenta-1"
    metodo, ruta, cuerpo, encabezados = transporte.pedidos[0]
    assert (metodo, ruta) == ("POST", "/admin/users")
    assert cuerpo == {
        "email": "jperez@usuarios.rma.invalid",
        "password": "123456",
        "email_confirm": True,
    }
    assert encabezados["apikey"] == SECRETO
    assert SECRETO not in repr(cuentas)


@pytest.mark.parametrize(
    ("respuesta", "error"),
    [
        ((422, {"error_code": "email_exists"}), CuentaExistenteError),
        ((422, {"code": "user_already_exists"}), CuentaExistenteError),
        ((422, {"error_code": "weak_password"}), ContrasenaRechazadaError),
        ((500, None), CuentasNoDisponiblesError),
        ((401, None), CuentasNoDisponiblesError),
        ((400, {"msg": "otro"}), CuentasError),
        ((200, {}), CuentasError),
    ],
)
def test_errores_al_crear(respuesta, error):
    cuentas, _ = _cuentas(respuesta)
    with pytest.raises(error) as fallo:
        cuentas.crear("jperez@usuarios.rma.invalid", "Clave-Segura-1")
    assert SECRETO not in str(fallo.value)
    assert "Clave-Segura-1" not in str(fallo.value)


def test_fijar_contrasena_y_eliminar():
    cuentas, transporte = _cuentas((200, {}), (404, None), (200, {}))
    cuentas.fijar_contrasena("c/1", "Nueva-Clave-9")
    assert transporte.pedidos[0][:3] == (
        "PUT",
        "/admin/users/c%2F1",
        {"password": "Nueva-Clave-9"},
    )
    with pytest.raises(CuentasError):
        cuentas.fijar_contrasena("c-2", "Nueva-Clave-9")
    cuentas.eliminar("c-3")
    assert transporte.pedidos[2][:2] == ("DELETE", "/admin/users/c-3")


def test_verificar_cierra_la_sesion_que_abre():
    cuentas, transporte = _cuentas(
        (200, {"access_token": "token-de-la-verificacion"}),
        (204, None),
        (400, {"error_code": "invalid_credentials"}),
        (429, None),
    )
    assert cuentas.verificar("jperez@usuarios.rma.invalid", "Actual-1")
    assert transporte.pedidos[0][1] == "/token?grant_type=password"
    assert transporte.pedidos[1][1] == "/logout?scope=local"
    assert (
        transporte.pedidos[1][3]["Authorization"]
        == "Bearer token-de-la-verificacion"
    )
    assert not cuentas.verificar("jperez@usuarios.rma.invalid", "Otra-1")
    with pytest.raises(CuentasNoDisponiblesError):
        cuentas.verificar("jperez@usuarios.rma.invalid", "Otra-1")


def test_solo_https_sin_transporte_de_prueba():
    with pytest.raises(CuentasNoDisponiblesError):
        CuentasSupabase("http://p.supabase.co", SecretStr(SECRETO))


PROYECTO = "https://proyecto-prueba.supabase.co"
CLAVE = ec.generate_private_key(ec.SECP256R1())


def _verificador():
    settings = Settings(auth_modo="supabase", auth_supabase_url=PROYECTO)
    return VerificadorDeTokens(
        parametros_de(settings), lambda _: CLAVE.public_key()
    )


def _token(**cambios) -> str:
    ahora = int(time.time())
    datos = {
        "sub": "cuenta-1",
        "iss": f"{PROYECTO}/auth/v1",
        "aud": "authenticated",
        "role": "authenticated",
        "iat": ahora,
        "exp": ahora + 600,
    }
    datos.update(cambios)
    return jwt.encode(datos, CLAVE, algorithm="ES256")


def test_el_inicio_de_sesion_es_el_de_amr_y_si_no_el_iat():
    ahora = int(time.time())
    renovado = _token(
        amr=[
            {"method": "password", "timestamp": ahora - 900},
            {"method": "otp", "timestamp": ahora - 600},
        ]
    )
    identidad = _verificador().verificar(renovado)
    assert (identidad.sub, identidad.autenticado_en) == (
        "cuenta-1",
        ahora - 600,
    )
    assert _verificador().identidad(renovado) == "cuenta-1"
    sin_amr = _verificador().verificar(_token(iat=ahora - 5))
    assert sin_amr.autenticado_en == ahora - 5
    invalido = _verificador().verificar(_token(amr=[{"method": "password"}]))
    assert invalido.autenticado_en == int(
        jwt.decode(_token(), options={"verify_signature": False})["iat"]
    )
