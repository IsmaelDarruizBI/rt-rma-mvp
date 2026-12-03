# ruff: noqa: E501  (mensajes largos)
"""Validación de la conciliación de inventario por la API (E5-A, B1).

Reutilizable para el UAT y, con una decisión aparte, para producción. Por
defecto **solo lee**: salud, permisos con las cuentas reales de cada rol,
vista previa de un PDF (que no escribe) y el informe de documentos
huérfanos (sin ``aplicar``). Las escrituras se piden una por una y con
confirmación explícita.

    SUPABASE_PUBLISHABLE_KEY=<clave publicable> \\
    app/backend/.venv/Scripts/python supabase/scripts/validacion_uat/validar_conciliacion.py \\
        --destino uat --backend https://conc---rt-rma-uat-api-....run.app \\
        --salida <fuera del repositorio>/e5a.json \\
        [--cuentas administracion,coordinacion,recepcion,tecnico] \\
        [--pdf-vista-previa RUTA] [--repeticiones 3] \\
        [--escritura almacenamiento --confirmar uat/almacenamiento] \\
        [--escritura limpieza --recursos RESULTADO_ANTERIOR.json --confirmar uat/limpieza] \\
        [--verificar-limpieza RESULTADO_ANTERIOR.json]

Garantías:

- **Destino explícito:** solo los de ``destinos_validacion.json``
  (versionado). El backend tiene que ser HTTPS, sin usuario, puerto, ruta
  ni consulta, y su host exactamente uno de los del destino o una etiqueta
  de Cloud Run de ese host. Nada se conecta antes de esa comprobación.
- **Credenciales:** las contraseñas se piden sin eco, una por cuenta, y
  nunca se aceptan por argumento, variable ni archivo. Los tokens quedan
  en memoria. Ningún mensaje, consola ni archivo de resultados lleva
  contraseñas, tokens ni la clave publicable. La clave de servicio
  (``sb_secret_``) se rechaza.
- **Lectura por defecto:** cada operación está clasificada como lectura o
  escritura en el resultado. Las escrituras son:
  - ``almacenamiento``: guarda **un PDF sintético** con la confirmación de
    recuento completo en falso: el backend lo guarda y rechaza con
    ``CONFIRMACION_REQUERIDA`` antes de abrir la transacción. No crea
    conciliaciones, ajustes ni movimientos (se verifica);
  - ``limpieza``: borra los PDF sintéticos de un resultado anterior con la
    limpieza de huérfanos, **solo si** todos los huérfanos borrables son
    de ese resultado (nunca uno ajeno).
  Cada una exige ``--confirmar <destino>/<escritura>`` y que el destino la
  permita. En un destino de producción, además, ``--autorizacion-produccion``
  igual a ``RMA_VALIDACION_AUTORIZACION``.
- **Nunca** aplica una conciliación (``recuento_completo`` siempre en
  falso), nunca registra ``CONC-0000`` y nunca crea exclusiones (no se
  pueden borrar).
- **Recursos sintéticos identificados:** cada PDF sintético lleva SKU
  ficticios con el identificador de la corrida; el resultado guarda su
  clave (``conciliaciones/<sha256>.pdf``), su SHA-256 y la hora.
- **Resultados estructurados:** un JSON con cada operación (tipo, cuenta,
  esperado, obtenido, código de error, tiempo, correlación), sin cuerpos de
  respuesta: la vista previa y los rechazos pueden citar SKU, nombres o
  cantidades, y solo se guardan conteos y códigos. El archivo no se puede
  escribir dentro del repositorio.
- **Correlación:** cada pedido lleva ``X-Request-ID`` (``val-<corrida>-<n>``):
  el backend lo usa en el registro de la lectura del PDF.

Códigos de salida: 0 todo como se esperaba; 1 alguna comprobación falló;
2 la herramienta se negó (destino, URL, confirmación o credenciales).
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit

AQUI = Path(__file__).resolve().parent
REPOSITORIO = AQUI.parents[2]
BACKEND = REPOSITORIO / "app" / "backend"
DESTINOS = AQUI / "destinos_validacion.json"
HERRAMIENTA = "validar_conciliacion"
VERSION = 1

ESCRITURAS = ("almacenamiento", "limpieza")
PERMISO_CONCILIAR = "INVENTARIO_CONCILIAR"
PERMISO_ADMINISTRAR = "CONFIGURACION_ADMINISTRAR"
# La politica predeterminada (DEC-AJ-68): solo informativa, porque los
# permisos son configurables; lo que se exige es que la API coincida con
# los permisos que informa /api/me.
ROLES_CONCILIAN_PREDETERMINADO = {"ADMINISTRADOR", "COORDINADOR_RMA"}
HUELLA_FICTICIA = "0" * 64
CODIGO_INEXISTENTE = "CONC-999999"
_ETIQUETA = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$")
_CUENTA = re.compile(r"^[a-z0-9._-]{1,64}$")


class Rechazo(Exception):
    """La herramienta se niega. No se conecto o no se escribio nada. El
    mensaje nunca incluye credenciales."""


# --- Destinos ----------------------------------------------------------------


@dataclass(frozen=True)
class Destino:
    nombre: str
    backend_hosts: tuple[str, ...]
    permitir_etiquetas: bool
    supabase_url: str
    dominio_cuentas: str
    cuentas: tuple[str, ...]
    documentacion_publica: bool
    produccion: bool
    escrituras_permitidas: tuple[str, ...]


def cargar_destinos(ruta: Path = DESTINOS) -> dict[str, Destino]:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    destinos: dict[str, Destino] = {}
    for d in datos["destinos"]:
        escrituras = tuple(d.get("escrituras_permitidas", ()))
        if set(escrituras) - set(ESCRITURAS):
            raise Rechazo(f"Destino {d['nombre']}: escritura desconocida.")
        destinos[d["nombre"]] = Destino(
            nombre=d["nombre"],
            backend_hosts=tuple(h.lower() for h in d["backend_hosts"]),
            permitir_etiquetas=bool(d.get("permitir_etiquetas", False)),
            supabase_url=d["supabase_url"].rstrip("/"),
            dominio_cuentas=d["dominio_cuentas"],
            cuentas=tuple(d["cuentas"]),
            documentacion_publica=bool(d.get("documentacion_publica", False)),
            produccion=bool(d.get("produccion", False)),
            escrituras_permitidas=escrituras,
        )
    return destinos


def validar_backend(destino: Destino, url: str) -> str:
    """La URL base del backend, o ``Rechazo``. Antes de conectarse."""
    partes = urlsplit(url.strip())
    if partes.scheme != "https":
        raise Rechazo("El backend tiene que ser HTTPS.")
    if partes.username or partes.password or "@" in partes.netloc:
        raise Rechazo("La URL del backend no puede llevar usuario.")
    if partes.port not in (None, 443):
        raise Rechazo("La URL del backend no puede llevar otro puerto.")
    if partes.path not in ("", "/") or partes.query or partes.fragment:
        raise Rechazo("La URL del backend no puede llevar ruta ni consulta.")
    host = (partes.hostname or "").lower()
    if host in destino.backend_hosts:
        return f"https://{host}"
    etiqueta, separador, resto = host.partition("---")
    if (
        destino.permitir_etiquetas
        and separador
        and resto in destino.backend_hosts
        and _ETIQUETA.match(etiqueta)
    ):
        return f"https://{host}"
    raise Rechazo(
        f"El backend no es del destino {destino.nombre}: se rechaza sin "
        "conectarse."
    )


def validar_salida(ruta: Path) -> Path:
    """El archivo de resultados nunca va dentro del repositorio."""
    destino = ruta.resolve()
    if destino == REPOSITORIO or REPOSITORIO in destino.parents:
        raise Rechazo(
            "El archivo de resultados no puede estar dentro del repositorio."
        )
    return destino


def validar_escrituras(
    destino: Destino,
    escrituras: Iterable[str],
    confirmaciones: Iterable[str],
    autorizacion_produccion: str | None,
    entorno: Mapping[str, str],
) -> tuple[str, ...]:
    pedidas = tuple(dict.fromkeys(escrituras))
    confirmadas = set(confirmaciones)
    for escritura in pedidas:
        if escritura not in ESCRITURAS:
            raise Rechazo(f"Escritura desconocida: {escritura}.")
        if escritura not in destino.escrituras_permitidas:
            raise Rechazo(
                f"El destino {destino.nombre} no permite la escritura "
                f"{escritura}."
            )
        if f"{destino.nombre}/{escritura}" not in confirmadas:
            raise Rechazo(
                f"La escritura {escritura} exige --confirmar "
                f"{destino.nombre}/{escritura}."
            )
    if pedidas and destino.produccion:
        esperada = entorno.get("RMA_VALIDACION_AUTORIZACION", "")
        if not autorizacion_produccion or autorizacion_produccion != esperada:
            raise Rechazo(
                "Producción: cada escritura exige --autorizacion-produccion "
                "igual a RMA_VALIDACION_AUTORIZACION."
            )
    return pedidas


# --- Transporte y sesiones ---------------------------------------------------


@dataclass(frozen=True)
class Respuesta:
    estado: int
    cuerpo: bytes
    encabezados: Mapping[str, str] = field(default_factory=dict)

    def json(self):
        try:
            return json.loads(self.cuerpo or b"null")
        except ValueError:
            return None

    def codigo_error(self) -> str | None:
        datos = self.json()
        if isinstance(datos, dict) and isinstance(datos.get("error"), dict):
            codigo = datos["error"].get("codigo")
            return codigo if isinstance(codigo, str) else None
        return None


class _SinRedirecciones(urllib.request.HTTPRedirectHandler):
    """Una redireccion podria llevar el token a otro host: no se siguen."""

    def redirect_request(self, *_):
        return None


class TransporteHttp:
    def __init__(self, timeout: float = 90.0) -> None:
        self._abrir = urllib.request.build_opener(_SinRedirecciones()).open
        self.timeout = timeout

    def __call__(
        self,
        metodo: str,
        url: str,
        encabezados: Mapping[str, str],
        cuerpo: bytes | None,
    ) -> Respuesta:
        pedido = urllib.request.Request(
            url, data=cuerpo, method=metodo, headers=dict(encabezados)
        )
        try:
            with self._abrir(pedido, timeout=self.timeout) as r:
                return Respuesta(r.status, r.read(), dict(r.headers))
        except urllib.error.HTTPError as e:
            return Respuesta(e.code, e.read() or b"", dict(e.headers or {}))


Transporte = Callable[[str, str, Mapping[str, str], bytes | None], Respuesta]


class Sesion:
    """El token de una cuenta, solo en memoria; nunca se muestra."""

    __slots__ = ("cuenta", "_token", "usuario_id", "roles", "permisos")

    def __init__(self, cuenta: str, token: str) -> None:
        self.cuenta = cuenta
        self._token = token
        self.usuario_id = ""
        self.roles: list[str] = []
        self.permisos: list[str] = []

    def encabezado(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"}

    def __repr__(self) -> str:
        return f"Sesion({self.cuenta})"


def iniciar_sesion(
    transporte: Transporte,
    destino: Destino,
    cuenta: str,
    clave_publicable: str,
    pedir_contrasena: Callable[[str], str],
) -> Sesion:
    if not _CUENTA.match(cuenta) or cuenta not in destino.cuentas:
        raise Rechazo(f"Cuenta desconocida para {destino.nombre}: {cuenta}.")
    contrasena = pedir_contrasena(
        f"Contraseña de '{cuenta}' en {destino.nombre} (no se muestra): "
    )
    try:
        cuerpo = json.dumps(
            {
                "email": f"{cuenta}@{destino.dominio_cuentas}",
                "password": contrasena,
            }
        ).encode()
    finally:
        del contrasena
    respuesta = transporte(
        "POST",
        f"{destino.supabase_url}/auth/v1/token?grant_type=password",
        {"Content-Type": "application/json", "apikey": clave_publicable},
        cuerpo,
    )
    del cuerpo
    datos = respuesta.json() if respuesta.estado == 200 else None
    token = datos.get("access_token") if isinstance(datos, dict) else None
    if not isinstance(token, str) or not token:
        raise Rechazo(
            f"No se pudo iniciar sesión con '{cuenta}' (HTTP "
            f"{respuesta.estado})."
        )
    return Sesion(cuenta, token)


# --- PDF sinteticos ----------------------------------------------------------


def pdf_sintetico(corrida: str, filas: int = 3) -> bytes:
    """Un recuento con SKU ficticios marcados con la corrida: su huella es
    unica y lo identifica sin ambiguedad. Usa el mismo generador que las
    pruebas del lector (``tests/fixtures/recuento_pdf.py``)."""
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    from tests.fixtures.recuento_pdf import fila, pdf_recuento

    marca = re.sub(r"[^A-Z0-9]", "", corrida.upper())[:12]
    return pdf_recuento(
        [
            fila(f"VAL-{marca}-{i:03d}", i, nombre="Producto sintetico")
            for i in range(1, filas + 1)
        ]
    )


def clave_documento(contenido: bytes) -> str:
    return f"conciliaciones/{hashlib.sha256(contenido).hexdigest()}.pdf"


# --- La validacion -----------------------------------------------------------


def _ahora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Validacion:
    def __init__(
        self,
        transporte: Transporte,
        destino: Destino,
        backend: str,
        corrida: str,
    ) -> None:
        self.transporte = transporte
        self.destino = destino
        self.backend = backend
        self.corrida = corrida
        self.operaciones: list[dict] = []
        self.recursos: list[dict] = []
        self._n = 0

    # Un pedido al backend, medido y con correlacion.
    def pedir(
        self,
        metodo: str,
        ruta: str,
        *,
        sesion: Sesion | None = None,
        consulta: Mapping[str, str] | None = None,
        cuerpo: bytes | None = None,
        tipo_contenido: str | None = None,
        con_usuario: bool = True,
    ) -> tuple[Respuesta, int, str]:
        self._n += 1
        correlacion = f"val-{self.corrida}-{self._n:04d}"
        encabezados = {"X-Request-ID": correlacion}
        if sesion is not None:
            encabezados.update(sesion.encabezado())
            if con_usuario:
                consulta = {"usuario_id": sesion.usuario_id, **(consulta or {})}
        if tipo_contenido:
            encabezados["Content-Type"] = tipo_contenido
        url = self.backend + ruta
        if consulta:
            url += "?" + urlencode(consulta)
        inicio = time.perf_counter()
        try:
            respuesta = self.transporte(metodo, url, encabezados, cuerpo)
        except (OSError, urllib.error.URLError) as error:
            respuesta = Respuesta(0, b"", {"x-error": type(error).__name__})
        ms = round((time.perf_counter() - inicio) * 1000)
        return respuesta, ms, correlacion

    def registrar(
        self,
        nombre: str,
        tipo: str,
        *,
        cuenta: str | None,
        esperado: Iterable[int],
        respuesta: Respuesta,
        ms: int,
        correlacion: str,
        codigo_esperado: str | None = None,
        detalle: Mapping | None = None,
    ) -> bool:
        esperado = tuple(esperado)
        codigo = respuesta.codigo_error()
        ok = respuesta.estado in esperado and (
            codigo_esperado is None or codigo == codigo_esperado
        )
        self.operaciones.append(
            {
                "nombre": nombre,
                "tipo": tipo,
                "cuenta": cuenta,
                "esperado": list(esperado),
                "codigo_esperado": codigo_esperado,
                "estado": respuesta.estado,
                "codigo": codigo,
                "ok": ok,
                "ms": ms,
                "correlacion": correlacion,
                **({"detalle": dict(detalle)} if detalle else {}),
            }
        )
        return ok

    def verificar(self, nombre: str, ok: bool, detalle: Mapping) -> bool:
        """Una comprobacion sin pedido propio (sobre lo ya obtenido)."""
        self.operaciones.append(
            {
                "nombre": nombre,
                "tipo": "comprobacion",
                "cuenta": None,
                "ok": ok,
                "detalle": dict(detalle),
            }
        )
        return ok

    # --- Lectura ---------------------------------------------------------

    def salud(self) -> None:
        r, ms, c = self.pedir("GET", "/health")
        self.registrar("salud", "lectura", cuenta=None, esperado=(200,),
                       respuesta=r, ms=ms, correlacion=c)
        r, ms, c = self.pedir("GET", "/api/inventory/reconciliations")
        self.registrar("sin_sesion_rechazado", "lectura", cuenta=None,
                       esperado=(401,), respuesta=r, ms=ms, correlacion=c)
        if not self.destino.documentacion_publica:
            r, ms, c = self.pedir("GET", "/docs")
            self.registrar("documentacion_oculta", "lectura", cuenta=None,
                           esperado=(404,), respuesta=r, ms=ms,
                           correlacion=c)

    def identificar(self, sesion: Sesion) -> bool:
        # /api/me no lleva usuario_id: lo devuelve.
        r, ms, correlacion = self.pedir(
            "GET", "/api/me", sesion=sesion, con_usuario=False
        )
        datos = r.json() if r.estado == 200 else None
        if isinstance(datos, dict):
            sesion.usuario_id = str(datos.get("id", ""))
            sesion.roles = [str(x) for x in datos.get("roles", [])]
            sesion.permisos = [str(x) for x in datos.get("permisos", [])]
        concilia = PERMISO_CONCILIAR in sesion.permisos
        return self.registrar(
            "sesion_me", "lectura", cuenta=sesion.cuenta, esperado=(200,),
            respuesta=r, ms=ms, correlacion=correlacion,
            detalle={
                "usuario_id": sesion.usuario_id,
                "roles": sesion.roles,
                "concilia": concilia,
                "como_el_predeterminado": concilia == bool(
                    set(sesion.roles) & ROLES_CONCILIAN_PREDETERMINADO
                ),
            },
        )

    def permisos(self, sesion: Sesion, pdf: bytes) -> None:
        concilia = PERMISO_CONCILIAR in sesion.permisos
        audita = concilia or PERMISO_ADMINISTRAR in sesion.permisos
        si, no = (200,), (403,)
        casos = (
            ("historial", "GET", "/api/inventory/reconciliations", None,
             si if concilia else no),
            ("exclusiones", "GET", "/api/inventory/exclusions", None,
             si if concilia else no),
            ("auditoria_exclusiones", "GET", "/api/admin/config-changes",
             {"entidad": "INVENTARIO_EXCLUSION"}, si if audita else no),
            ("informe_huerfanos", "POST",
             "/api/inventory/reconciliations/orphan-documents", None,
             si if concilia else no),
            ("descarga_inexistente", "GET",
             f"/api/inventory/reconciliations/{CODIGO_INEXISTENTE}/document",
             None, (404,) if concilia else no),
        )
        for nombre, metodo, ruta, consulta, esperado in casos:
            r, ms, c = self.pedir(metodo, ruta, sesion=sesion,
                                  consulta=consulta)
            self.registrar(f"permiso_{nombre}", "lectura",
                           cuenta=sesion.cuenta, esperado=esperado,
                           respuesta=r, ms=ms, correlacion=c)
        r, ms, c = self.pedir(
            "POST", "/api/inventory/reconciliations/preview", sesion=sesion,
            cuerpo=pdf, tipo_contenido="application/pdf",
        )
        self.registrar("permiso_vista_previa", "lectura",
                       cuenta=sesion.cuenta, esperado=si if concilia else no,
                       respuesta=r, ms=ms, correlacion=c)

    def vista_previa(
        self, sesion: Sesion, nombre: str, pdf: bytes, repeticiones: int
    ) -> None:
        """Tiempos de la vista previa (no escribe). Solo conteos: nunca las
        filas, los SKU ni las cantidades."""
        tiempos = []
        for _ in range(repeticiones):
            r, ms, c = self.pedir(
                "POST", "/api/inventory/reconciliations/preview",
                sesion=sesion, cuerpo=pdf, tipo_contenido="application/pdf",
            )
            datos = r.json() if r.estado == 200 else None
            self.registrar(
                f"vista_previa_{nombre}", "lectura", cuenta=sesion.cuenta,
                esperado=(200,), respuesta=r, ms=ms, correlacion=c,
                detalle=_resumen_vista_previa(datos),
            )
            tiempos.append(ms)
        self.verificar(
            f"tiempos_vista_previa_{nombre}", True,
            {"mediana_ms": statistics.median(tiempos),
             "maximo_ms": max(tiempos), "repeticiones": repeticiones},
        )

    def _conciliaciones(self, sesion: Sesion) -> int | None:
        r, _, _ = self.pedir("GET", "/api/inventory/reconciliations",
                             sesion=sesion)
        datos = r.json() if r.estado == 200 else None
        return len(datos) if isinstance(datos, list) else None

    def _huerfanos(self, sesion: Sesion, aplicar: bool = False):
        consulta = {"aplicar": "true"} if aplicar else None
        r, ms, c = self.pedir(
            "POST", "/api/inventory/reconciliations/orphan-documents",
            sesion=sesion, consulta=consulta,
        )
        return r, ms, c, (r.json() if r.estado == 200 else None)

    # --- Escritura -------------------------------------------------------

    def almacenamiento(self, sesion: Sesion) -> None:
        """Guarda un PDF sintetico y verifica que la base no cambio."""
        pdf = pdf_sintetico(self.corrida)
        clave = clave_documento(pdf)
        antes = self._conciliaciones(sesion)
        r, ms, c = self.pedir(
            "POST", "/api/inventory/reconciliations", sesion=sesion,
            consulta={"huella": HUELLA_FICTICIA,
                      "recuento_completo": "false",
                      "nombre": f"sintetico-{self.corrida}.pdf"},
            cuerpo=pdf, tipo_contenido="application/pdf",
        )
        guardado = self.registrar(
            "almacenamiento_sin_confirmar", "escritura", cuenta=sesion.cuenta,
            esperado=(409,), codigo_esperado="CONFIRMACION_REQUERIDA",
            respuesta=r, ms=ms, correlacion=c,
        )
        self.recursos.append(
            {"tipo": "objeto", "clave": clave,
             "sha256": hashlib.sha256(pdf).hexdigest(), "bytes": len(pdf),
             "corrida": self.corrida, "creado": _ahora(),
             "confirmado_por_la_api": guardado}
        )
        r, ms, c, informe = self._huerfanos(sesion)
        visto = isinstance(informe, dict) and clave in (
            informe.get("recientes_conservados", [])
            + informe.get("huerfanos", [])
        )
        self.registrar(
            "almacenamiento_objeto_guardado", "lectura", cuenta=sesion.cuenta,
            esperado=(200,), respuesta=r, ms=ms, correlacion=c,
            detalle={"objeto_listado": visto},
        )
        self.verificar("almacenamiento_objeto_guardado_y_sin_referencia",
                       bool(visto), {"clave": clave})
        despues = self._conciliaciones(sesion)
        self.verificar(
            "almacenamiento_sin_conciliaciones_nuevas",
            antes is not None and antes == despues,
            {"antes": antes, "despues": despues},
        )

    def limpieza(self, sesion: Sesion, claves: list[str]) -> None:
        """Borra solo PDF sinteticos de un resultado anterior, y solo si son
        los unicos huerfanos borrables: la limpieza de la API borra todos
        los huerfanos de mas de 24 h, y nunca debe tocar uno ajeno."""
        propias = set(claves)
        r, ms, c, informe = self._huerfanos(sesion)
        self.registrar("limpieza_informe_previo", "lectura",
                       cuenta=sesion.cuenta, esperado=(200,), respuesta=r,
                       ms=ms, correlacion=c)
        if not isinstance(informe, dict):
            self.verificar("limpieza", False, {"motivo": "sin informe"})
            return
        borrables = set(informe.get("huerfanos", []))
        recientes = set(informe.get("recientes_conservados", []))
        ajenos = borrables - propias
        if ajenos:
            self.verificar(
                "limpieza", False,
                {"motivo": "hay huerfanos ajenos a la prueba: no se aplica; "
                           "borrar los propios por su clave exacta",
                 "ajenos": len(ajenos)},
            )
            return
        if propias & recientes:
            self.verificar(
                "limpieza", False,
                {"motivo": "los sinteticos tienen menos de 24 h: esperar",
                 "recientes": sorted(propias & recientes)},
            )
            return
        if not borrables:
            self.verificar("limpieza", True,
                           {"motivo": "nada que borrar", "eliminados": []})
            return
        r, ms, c, resultado = self._huerfanos(sesion, aplicar=True)
        eliminados = set(
            resultado.get("eliminados", []) if isinstance(resultado, dict)
            else []
        )
        self.registrar("limpieza_aplicada", "escritura", cuenta=sesion.cuenta,
                       esperado=(200,), respuesta=r, ms=ms, correlacion=c,
                       detalle={"eliminados": sorted(eliminados)})
        self.verificar(
            "limpieza_solo_sinteticos", eliminados <= propias,
            {"eliminados": len(eliminados), "propios": len(propias)},
        )
        self.verificar_limpieza(sesion, claves)

    def verificar_limpieza(self, sesion: Sesion, claves: list[str]) -> None:
        r, ms, c, informe = self._huerfanos(sesion)
        presentes = []
        if isinstance(informe, dict):
            listados = set(informe.get("huerfanos", [])) | set(
                informe.get("recientes_conservados", [])
            )
            presentes = sorted(set(claves) & listados)
        self.registrar("limpieza_verificada", "lectura", cuenta=sesion.cuenta,
                       esperado=(200,), respuesta=r, ms=ms, correlacion=c,
                       detalle={"sinteticos_presentes": presentes})
        self.verificar("limpieza_sin_sinteticos", not presentes,
                       {"presentes": presentes})


def _resumen_vista_previa(datos) -> dict:
    """Solo conteos y codigos: nunca filas, SKU, nombres ni cantidades."""
    if not isinstance(datos, dict):
        return {}
    resumen: dict = {}
    for clave, valor in datos.items():
        if isinstance(valor, list):
            resumen[f"{clave}_cantidad"] = len(valor)
    excepciones = datos.get("excepciones")
    if isinstance(excepciones, list):
        codigos: dict[str, int] = {}
        for e in excepciones:
            if isinstance(e, dict) and isinstance(e.get("codigo"), str):
                codigos[e["codigo"]] = codigos.get(e["codigo"], 0) + 1
        resumen["excepciones_por_codigo"] = codigos
    return resumen


def _claves_de(resultado: Path) -> list[str]:
    datos = json.loads(resultado.read_text(encoding="utf-8"))
    if datos.get("herramienta") != HERRAMIENTA:
        raise Rechazo("El archivo de recursos no es de esta herramienta.")
    claves = [
        r["clave"]
        for r in datos.get("recursos_sinteticos", [])
        if r.get("tipo") == "objeto"
        and re.fullmatch(r"conciliaciones/[0-9a-f]{64}\.pdf", r.get("clave", ""))
    ]
    if not claves:
        raise Rechazo("El archivo no tiene recursos sinteticos.")
    return claves


# --- Linea de comandos -------------------------------------------------------


def _argumentos(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--destino", required=True)
    p.add_argument("--backend", required=True)
    p.add_argument("--salida", required=True, type=Path)
    p.add_argument("--cuentas", default=None,
                   help="separadas por coma; por defecto, todas las del destino")
    p.add_argument("--pdf-vista-previa", type=Path, action="append",
                   default=[], help="PDF para medir la vista previa (no se guarda)")
    p.add_argument("--repeticiones", type=int, default=3)
    p.add_argument("--escritura", action="append", default=[],
                   choices=ESCRITURAS)
    p.add_argument("--confirmar", action="append", default=[])
    p.add_argument("--recursos", type=Path,
                   help="resultado anterior con los PDF sinteticos (limpieza)")
    p.add_argument("--verificar-limpieza", type=Path)
    p.add_argument("--autorizacion-produccion")
    p.add_argument("--destinos", type=Path, default=DESTINOS,
                   help=argparse.SUPPRESS)
    return p.parse_args(argv)


def main(
    argv: list[str] | None = None,
    *,
    transporte: Transporte | None = None,
    pedir_contrasena: Callable[[str], str] = getpass.getpass,
    entorno: Mapping[str, str] = os.environ,
    salida_consola=print,
) -> int:
    a = _argumentos(argv)
    try:
        destinos = cargar_destinos(a.destinos)
        if a.destino not in destinos:
            raise Rechazo(f"Destino desconocido: {a.destino}.")
        destino = destinos[a.destino]
        backend = validar_backend(destino, a.backend)
        salida = validar_salida(a.salida)
        escrituras = validar_escrituras(
            destino, a.escritura, a.confirmar, a.autorizacion_produccion,
            entorno,
        )
        if a.repeticiones < 1 or a.repeticiones > 10:
            raise Rechazo("--repeticiones entre 1 y 10.")
        claves_limpieza: list[str] = []
        if "limpieza" in escrituras:
            if not a.recursos:
                raise Rechazo("La limpieza exige --recursos.")
            claves_limpieza = _claves_de(a.recursos)
        claves_verificar = (
            _claves_de(a.verificar_limpieza) if a.verificar_limpieza else []
        )
        pdfs = []
        for ruta in a.pdf_vista_previa:
            contenido = ruta.read_bytes()
            pdfs.append((f"archivo{len(pdfs) + 1}", contenido))
        cuentas = (
            [c.strip() for c in a.cuentas.split(",") if c.strip()]
            if a.cuentas else list(destino.cuentas)
        )
        clave_publicable = entorno.get("SUPABASE_PUBLISHABLE_KEY", "")
        if clave_publicable.startswith("sb_secret_"):
            raise Rechazo("Se recibió una clave secreta: se rechaza.")
        if not clave_publicable.startswith("sb_publishable_"):
            raise Rechazo("Falta SUPABASE_PUBLISHABLE_KEY (la publicable).")
        transporte = transporte or TransporteHttp()
        sesiones = [
            iniciar_sesion(transporte, destino, cuenta, clave_publicable,
                           pedir_contrasena)
            for cuenta in cuentas
        ]
    except Rechazo as rechazo:
        salida_consola(f"RECHAZADO: {rechazo}")
        return 2

    corrida = datetime.now(UTC).strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:6]
    v = Validacion(transporte, destino, backend, corrida)
    inicio = _ahora()
    sintetico = pdf_sintetico(corrida + "lectura")
    v.salud()
    for sesion in sesiones:
        if v.identificar(sesion):
            v.permisos(sesion, sintetico)
    administrador = next(
        (s for s in sesiones if PERMISO_CONCILIAR in s.permisos), None
    )
    if administrador is not None:
        v.vista_previa(administrador, "sintetico", sintetico, a.repeticiones)
        for nombre, contenido in pdfs:
            v.vista_previa(administrador, nombre, contenido, a.repeticiones)
        if "almacenamiento" in escrituras:
            v.almacenamiento(administrador)
        if "limpieza" in escrituras:
            v.limpieza(administrador, claves_limpieza)
        if claves_verificar:
            v.verificar_limpieza(administrador, claves_verificar)
    elif pdfs or escrituras or claves_verificar:
        v.verificar("cuenta_que_concilia", False,
                    {"motivo": "ninguna cuenta tiene INVENTARIO_CONCILIAR"})

    fallidas = [o for o in v.operaciones if not o["ok"]]
    resultado = {
        "herramienta": HERRAMIENTA,
        "version": VERSION,
        "destino": destino.nombre,
        "produccion": destino.produccion,
        "backend": backend,
        "corrida": corrida,
        "inicio": inicio,
        "fin": _ahora(),
        "escrituras": list(escrituras),
        "cuentas": cuentas,
        "operaciones": v.operaciones,
        "recursos_sinteticos": v.recursos,
        "resumen": {
            "operaciones": len(v.operaciones),
            "fallidas": len(fallidas),
            "escrituras": sum(o["tipo"] == "escritura" for o in v.operaciones),
        },
    }
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    for o in v.operaciones:
        marca = "OK " if o["ok"] else "MAL"
        salida_consola(
            f"{marca} {o['tipo']:<12} {o['nombre']:<44} "
            f"{o.get('cuenta') or '-':<14} {o.get('estado', '-')!s:>4} "
            f"{o.get('ms', '-')!s:>6} ms"
        )
    for r in v.recursos:
        salida_consola(f"Recurso sintetico: {r['clave']} ({r['creado']})")
    salida_consola(
        f"{len(v.operaciones) - len(fallidas)} de {len(v.operaciones)} como "
        f"se esperaba. Resultado: {salida}"
    )
    return 1 if fallidas else 0


if __name__ == "__main__":
    sys.exit(main())
