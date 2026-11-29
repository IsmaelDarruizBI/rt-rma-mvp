"""Cuentas de acceso en Supabase Auth, desde el backend (VAL-37).

Supabase Auth sigue siendo el unico que autentica y el unico que guarda
contrasenas (bcrypt). Este modulo es el mismo uso de su API de
administracion que ya hacia ``supabase/scripts/cuentas_rma.py``, ahora
detras de Configuracion -> Usuarios: crear una cuenta confirmada, fijar
una contrasena, verificar la actual y eliminar una cuenta recien creada si
el alta no se pudo completar.

La clave secreta del proyecto (``RMA_AUTH_SUPABASE_SECRET_KEY``) vive en el
servidor: nunca va en una respuesta, un error ni un log. Los errores de
Supabase se traducen sin su cuerpo (que podria repetir el pedido).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any, Protocol

from pydantic import SecretStr


class CuentasError(Exception):
    """Un problema con la cuenta de acceso (sin secretos en el mensaje)."""


class CuentaExistenteError(CuentasError):
    """Ya hay una cuenta de Supabase Auth con esa identidad."""


class ContrasenaRechazadaError(CuentasError):
    """Supabase Auth rechazo la contrasena (su politica minima)."""


class CuentasNoDisponiblesError(CuentasError):
    """Supabase Auth no respondio o la configuracion no lo permite (503)."""


class ProveedorCuentas(Protocol):
    def crear(self, identidad: str, contrasena: str) -> str:
        """Cuenta confirmada; devuelve su id (``auth_user_id``)."""

    def fijar_contrasena(self, cuenta_id: str, contrasena: str) -> None: ...

    def verificar(self, identidad: str, contrasena: str) -> bool:
        """Si la contrasena es la de la cuenta. No deja sesion abierta."""

    def eliminar(self, cuenta_id: str) -> None: ...


Respuesta = tuple[int, Any]
Transporte = Callable[
    [str, str, dict[str, Any] | None, dict[str, str]], Respuesta
]
"""(metodo, ruta bajo /auth/v1, cuerpo, encabezados) -> (estado, JSON)."""


def transporte_http(url: str, *, timeout_s: float = 15.0) -> Transporte:
    base = url.rstrip("/") + "/auth/v1"

    def enviar(metodo, ruta, cuerpo, encabezados) -> Respuesta:
        datos = None if cuerpo is None else json.dumps(cuerpo).encode()
        pedido = urllib.request.Request(
            base + ruta,
            data=datos,
            method=metodo,
            headers={"Content-Type": "application/json", **encabezados},
        )
        try:
            with urllib.request.urlopen(pedido, timeout=timeout_s) as r:
                texto = r.read().decode() or "null"
                return r.status, json.loads(texto)
        except urllib.error.HTTPError as error:
            try:
                detalle = json.loads(error.read().decode() or "null")
            except ValueError:
                detalle = None
            return error.code, detalle
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise CuentasNoDisponiblesError(
                "No se pudo contactar a Supabase Auth."
            ) from error

    return enviar


def _codigo(detalle: Any) -> str:
    if isinstance(detalle, dict):
        for campo in ("error_code", "code", "error"):
            valor = detalle.get(campo)
            if isinstance(valor, str):
                return valor
    return ""


class CuentasSupabase:
    """La API de administracion de Supabase Auth (``/auth/v1/admin``)."""

    def __init__(
        self,
        url: str,
        clave_secreta: SecretStr,
        *,
        transporte: Transporte | None = None,
    ) -> None:
        if not url.startswith("https://") and transporte is None:
            raise CuentasNoDisponiblesError(
                "La URL de Supabase Auth debe usar https."
            )
        self._clave = clave_secreta
        self._enviar = transporte or transporte_http(url)

    def __repr__(self) -> str:
        return "CuentasSupabase()"

    def _admin(self) -> dict[str, str]:
        clave = self._clave.get_secret_value()
        return {"apikey": clave, "Authorization": f"Bearer {clave}"}

    def _pedir(self, metodo, ruta, cuerpo=None, encabezados=None):
        estado, detalle = self._enviar(
            metodo, ruta, cuerpo, encabezados or self._admin()
        )
        if estado >= 500 or estado in (401, 403):
            # 401/403 con la clave secreta: la configuracion esta mal.
            raise CuentasNoDisponiblesError(
                f"Supabase Auth respondio {estado}."
            )
        return estado, detalle

    def crear(self, identidad: str, contrasena: str) -> str:
        estado, detalle = self._pedir(
            "POST",
            "/admin/users",
            {
                "email": identidad,
                "password": contrasena,
                "email_confirm": True,
            },
        )
        codigo = _codigo(detalle)
        if estado == 422 and codigo in ("email_exists", "user_already_exists"):
            raise CuentaExistenteError(
                "Ya existe una cuenta de acceso con ese usuario."
            )
        if estado == 422 and codigo == "weak_password":
            raise ContrasenaRechazadaError(
                "Supabase Auth rechazo la contrasena por su politica."
            )
        if estado >= 400 or not isinstance(detalle, dict):
            raise CuentasError(f"No se pudo crear la cuenta ({estado}).")
        cuenta_id = detalle.get("id")
        if not isinstance(cuenta_id, str) or not cuenta_id:
            raise CuentasError("Supabase Auth no devolvio la cuenta creada.")
        return cuenta_id

    def fijar_contrasena(self, cuenta_id: str, contrasena: str) -> None:
        estado, detalle = self._pedir(
            "PUT",
            f"/admin/users/{urllib.parse.quote(cuenta_id, safe='')}",
            {"password": contrasena},
        )
        if estado == 422 and _codigo(detalle) == "weak_password":
            raise ContrasenaRechazadaError(
                "Supabase Auth rechazo la contrasena por su politica."
            )
        if estado == 404:
            raise CuentasError("La cuenta de acceso ya no existe.")
        if estado >= 400:
            raise CuentasError(f"No se pudo fijar la contrasena ({estado}).")

    def verificar(self, identidad: str, contrasena: str) -> bool:
        clave = self._clave.get_secret_value()
        estado, detalle = self._pedir(
            "POST",
            "/token?grant_type=password",
            {"email": identidad, "password": contrasena},
            {"apikey": clave},
        )
        if estado == 429:
            raise CuentasNoDisponiblesError(
                "Supabase Auth limito los intentos: probá en unos minutos."
            )
        if estado >= 400:
            return False
        # La verificacion abrio una sesion: se cierra enseguida.
        token = (
            detalle.get("access_token") if isinstance(detalle, dict) else None
        )
        if isinstance(token, str) and token:
            try:
                self._enviar(
                    "POST",
                    "/logout?scope=local",
                    None,
                    {"apikey": clave, "Authorization": f"Bearer {token}"},
                )
            except CuentasNoDisponiblesError:
                pass  # vence sola; RMA ya la rechaza por ``sesiones_desde``
        return True

    def eliminar(self, cuenta_id: str) -> None:
        estado, _ = self._pedir(
            "DELETE",
            f"/admin/users/{urllib.parse.quote(cuenta_id, safe='')}",
        )
        if estado >= 400 and estado != 404:
            raise CuentasError(f"No se pudo eliminar la cuenta ({estado}).")
