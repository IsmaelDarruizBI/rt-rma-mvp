"""Supabase Auth simulado para las pruebas de VAL-37.

``CuentasSimuladas`` cumple ``ProveedorCuentas`` (cuentas en memoria) y
emite tokens como los de Supabase: ES256 con una clave de prueba, ``sub``
= id de la cuenta y ``amr`` con el momento del inicio de sesion. Nunca usa
el proyecto real.
"""

from __future__ import annotations

import time
import uuid

import jwt
from cryptography.hazmat.primitives.asymmetric import ec

from app.api.seguridad import Autenticacion
from app.core.autenticacion import VerificadorDeTokens, parametros_de
from app.core.config import Settings
from app.integraciones.cuentas_auth import (
    CuentaExistenteError,
    CuentasNoDisponiblesError,
)

PROYECTO = "https://proyecto-prueba.supabase.co"
CLAVE = ec.generate_private_key(ec.SECP256R1())
DOMINIO = "usuarios.rma.invalid"


class CuentasSimuladas:
    def __init__(self) -> None:
        self.cuentas: dict[str, dict] = {}
        self.caida = False
        self.verificaciones = 0

    def _exigir(self) -> None:
        if self.caida:
            raise CuentasNoDisponiblesError("Supabase Auth respondio 503.")

    # --- ProveedorCuentas ---

    def crear(self, identidad: str, contrasena: str) -> str:
        self._exigir()
        if any(c["email"] == identidad for c in self.cuentas.values()):
            raise CuentaExistenteError(
                "Ya existe una cuenta de acceso con ese usuario."
            )
        cuenta_id = str(uuid.uuid4())
        self.cuentas[cuenta_id] = {
            "email": identidad,
            "contrasena": contrasena,
        }
        return cuenta_id

    def fijar_contrasena(self, cuenta_id: str, contrasena: str) -> None:
        self._exigir()
        self.cuentas[cuenta_id]["contrasena"] = contrasena

    def verificar(self, identidad: str, contrasena: str) -> bool:
        self._exigir()
        self.verificaciones += 1
        return self.iniciar_sesion(identidad, contrasena) is not None

    def eliminar(self, cuenta_id: str) -> None:
        self._exigir()
        self.cuentas.pop(cuenta_id, None)

    # --- Lo que hace el navegador ---

    def cuenta_de(self, identidad: str) -> str | None:
        return next(
            (i for i, c in self.cuentas.items() if c["email"] == identidad),
            None,
        )

    def contrasena_de(self, identidad: str) -> str | None:
        cuenta = self.cuenta_de(identidad)
        return None if cuenta is None else self.cuentas[cuenta]["contrasena"]

    def iniciar_sesion(
        self, identidad: str, contrasena: str, *, hace_s: int = 0
    ) -> str | None:
        """El token de un inicio de sesion (``hace_s`` segundos atras)."""
        cuenta = self.cuenta_de(identidad)
        if cuenta is None or self.cuentas[cuenta]["contrasena"] != contrasena:
            return None
        return token(cuenta, hace_s=hace_s)


def token(cuenta_id: str, *, hace_s: int = 0, renovado: bool = False) -> str:
    """Un token de Supabase: ``amr`` es el inicio de sesion; renovado, el
    ``iat`` es de ahora pero el ``amr`` conserva el inicio."""
    ahora = int(time.time())
    inicio = ahora - hace_s
    return jwt.encode(
        {
            "sub": cuenta_id,
            "iss": f"{PROYECTO}/auth/v1",
            "aud": "authenticated",
            "role": "authenticated",
            "iat": ahora if renovado else inicio,
            "exp": ahora + 3600,
            "amr": [{"method": "password", "timestamp": inicio}],
        },
        CLAVE,
        algorithm="ES256",
    )


def autenticacion() -> Autenticacion:
    settings = Settings(auth_modo="supabase", auth_supabase_url=PROYECTO)
    return Autenticacion(
        VerificadorDeTokens(
            parametros_de(settings), lambda _: CLAVE.public_key()
        )
    )


def identidad(usuario: str) -> str:
    return f"{usuario}@{DOMINIO}"
