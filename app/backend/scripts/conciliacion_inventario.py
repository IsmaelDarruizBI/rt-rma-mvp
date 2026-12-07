# ruff: noqa: E501  (mensajes largos)
"""Conciliacion de inventario desde la linea de comandos (DEC-AJ-59 a 68).

Desde ``app/backend``::

    python -m scripts.conciliacion_inventario vista-previa --entorno E \\
        --pdf recuento.pdf --usuario ADMIN-… [--corte ISO --motivo M] \\
        [--informe plan.json]
    python -m scripts.conciliacion_inventario carga-inicial --entorno E \\
        --pdf recuento.pdf --usuario ADMIN-… --corte ISO+ZONA [--motivo M] \\
        [--informe plan.json]
    python -m scripts.conciliacion_inventario registrar-carga-inicial \\
        --entorno E --pdf recuento.pdf --sha256 S --usuario ADMIN-… \\
        --corte ISO+ZONA [--motivo M] --huella H --autorizacion REF \\
        --respaldo R (--almacen-dir DIR | --confirmar E/registrar-carga-inicial)

- ``vista-previa``: el plan de una conciliacion comun, de solo lectura.
- ``carga-inicial``: el plan de CONC-0000, de solo lectura (la vista previa
  es lo que se hace por defecto). La fecha efectiva (``--corte``) es
  obligatoria, explicita y con zona horaria. El resumen reconstruye la
  situacion AL CORTE (lo contado, el teorico al corte con los ingresos
  iniciales llevados al corte, y el efecto de los movimientos posteriores),
  separada del stock actual.
- ``registrar-carga-inicial``: registra CONC-0000 sin crear, modificar ni
  eliminar movimientos y sin generar saldos: vincula los ingresos
  ``INV-INICIAL-…`` existentes, verificando su origen y que el stock al
  corte coincida con el recuento producto por producto. Exige el SHA-256
  del PDF, la huella de la vista previa, la autorizacion y el respaldo.
  Todo o nada, auditado en la misma transaccion, e idempotente: repetido
  con el mismo PDF, no cambia nada.

**Entornos remotos (E5-B.1).** Solo los de ``entornos.json`` marcados con
``conciliacion_remota`` (hoy, el UAT; produccion no esta). Antes de
escribir, en este orden, y sin escribir nada si algo falla:

1. el entorno exige respaldo y usuario vinculado, no es de solo lectura y
   tiene sus buckets de documentos y de respaldos;
2. la URL (``RMA_CARGA_DATABASE_URL``) es exactamente la del entorno, y el
   servidor confirma la base y el rol con una conexion de solo lectura;
3. ``--confirmar <entorno>/registrar-carga-inicial``, escrito a mano;
4. el PDF coincide con ``--sha256``;
5. el operador es un Administrador activo y vinculado (y el caso de uso
   exige ``INVENTARIO_CONCILIAR``);
6. el respaldo ``--respaldo <prefijo><AAAAMMDDTHHMMSSZ>`` existe en el
   bucket de respaldos del entorno, sus tres archivos coinciden con
   ``SHA256SUMS``, tiene menos de 24 h y las tablas del inventario y su
   configuracion tienen los mismos conteos que su manifiesto (nada cambio
   desde la copia); se repite dentro de la transaccion, con el cerrojo;
7. el bucket de documentos del entorno tiene versionado (P2-11);
8. el plan de hoy es el de ``--huella`` y es aplicable (antes de subir el
   PDF; se repite dentro de la transaccion).

En remoto no se admiten variables ``PG*`` de libpq en la sesion.

El PDF se guarda en ese bucket (``conciliaciones/<sha256>.pdf``), nunca en
un directorio local. El token de Cloud Storage sale de la sesion de
``gcloud`` del operador y queda solo en memoria.

El PDF y el informe contienen datos comerciales: van fuera del repositorio.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from app.application.conciliacion_inventario import (
    OPERACION_CARGA_INICIAL,
    preparar_recuento,
    previsualizar_carga_inicial,
    previsualizar_conciliacion,
    registrar_carga_inicial,
)
from app.application.medicion_conciliacion import MedicionConciliacion
from app.core import correlacion
from app.services import DomainError
from app.storage import AlmacenFotosDirectorio
from app.storage.fotos import AlmacenFotosGcs
from app.storage.postgres.conciliaciones import TABLAS_INVENTARIO

from . import carga_entorno as entorno_mod

HERRAMIENTA = "scripts.conciliacion_inventario"
REGISTRAR = "registrar-carga-inicial"
MAX_ANTIGUEDAD_RESPALDO = timedelta(hours=24)
ARCHIVOS_RESPALDO = ("manifiesto.json", "rma.dump.age", "auth.dump.age")
_MARCA = re.compile(r"^[0-9]{8}T[0-9]{6}Z$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_API = "https://storage.googleapis.com/storage/v1/b/{bucket}"

Abrir = Callable[..., object]


# --- Credencial de Cloud Storage del operador --------------------------------


def token_gcloud() -> str:
    """El token de acceso de la sesion de ``gcloud`` del operador. Solo en
    memoria: nunca se imprime ni se guarda."""
    ejecutable = shutil.which("gcloud")
    if not ejecutable:
        raise entorno_mod.Rechazo(
            "No se encontró gcloud: el respaldo y el bucket se verifican con la sesión de gcloud del operador."
        )
    # En Windows, which busca primero en el directorio actual: un gcloud
    # dejado ahi no se ejecuta.
    if Path(ejecutable).resolve().parent == Path.cwd().resolve():
        raise entorno_mod.Rechazo(
            "gcloud se resolvió al directorio actual: no se ejecuta. Usar el gcloud instalado."
        )
    try:
        salida = subprocess.run(  # noqa: S603 - ejecutable resuelto, sin shell
            [ejecutable, "auth", "print-access-token"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        raise entorno_mod.Rechazo("gcloud no respondió.") from None
    token = salida.stdout.strip()
    if salida.returncode != 0 or not token:
        raise entorno_mod.Rechazo(
            "La sesión de gcloud no es válida (gcloud auth login)."
        )
    return token


class CloudStorage:
    """Lecturas de Cloud Storage (API JSON) con el token del operador,
    pedido una sola vez y solo cuando hace falta."""

    def __init__(
        self,
        token: Callable[[], str],
        abrir: Abrir = urllib.request.urlopen,
    ) -> None:
        self._token = token
        self._abrir = abrir
        self._valor: str | None = None

    def token(self) -> str:
        if self._valor is None:
            self._valor = self._token()
        return self._valor

    def _get(self, url: str) -> bytes | None:
        pedido = urllib.request.Request(
            url, headers={"Authorization": f"Bearer {self.token()}"}
        )
        try:
            with self._abrir(pedido, timeout=60) as respuesta:
                return respuesta.read()
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise entorno_mod.Rechazo(
                f"Cloud Storage respondió {error.code}: no se sigue."
            ) from None
        except (urllib.error.URLError, OSError):
            raise entorno_mod.Rechazo(
                "Cloud Storage no respondió: no se sigue."
            ) from None

    def versionado(self, bucket: str) -> bool:
        datos = self._get(f"{_API.format(bucket=bucket)}?fields=versioning")
        if datos is None:
            raise entorno_mod.Rechazo(f"No existe el bucket {bucket}.")
        try:
            return json.loads(datos).get("versioning", {}).get("enabled") is True
        except (ValueError, AttributeError):
            raise entorno_mod.Rechazo(
                f"Respuesta inesperada del bucket {bucket}."
            ) from None

    def objeto(self, bucket: str, nombre: str) -> bytes | None:
        clave = urllib.parse.quote(nombre, safe="")
        return self._get(f"{_API.format(bucket=bucket)}/o/{clave}?alt=media")


class AlmacenDocumentosOperador(AlmacenFotosGcs):
    """El bucket de documentos del entorno, con el token del operador en
    lugar del servidor de metadatos de Cloud Run. Sube sin pisar
    (``ifGenerationMatch=0``), como el backend."""

    def __init__(self, bucket: str, gcs: CloudStorage, abrir: Abrir) -> None:
        super().__init__(bucket, abrir=abrir)
        self._gcs = gcs

    def _access_token(self) -> str:
        return self._gcs.token()


# --- Entorno -------------------------------------------------------------------


def _entorno(nombre: str):
    """El entorno y su URL. Uno remoto solo si admite CONC-0000 remota; el
    servidor confirma la base y el rol antes de cualquier otra cosa."""
    entorno = entorno_mod.entorno_permitido(
        nombre, entorno_mod.leer_entornos()
    )
    if entorno.solo_lectura:
        raise entorno_mod.Rechazo(f"«{entorno.nombre}» es solo de lectura.")
    if entorno.remoto:
        if not entorno.conciliacion_remota:
            raise entorno_mod.Rechazo(
                f"«{entorno.nombre}» es remoto y no admite la conciliación por línea de comandos."
            )
        if not (entorno.exige_respaldo and entorno.exige_usuario_vinculado):
            raise entorno_mod.Rechazo(
                f"«{entorno.nombre}» es remoto sin respaldo ni usuario vinculado obligatorios: no se habilita."
            )
        if not (
            entorno.documentos_bucket
            and entorno.respaldos_bucket
            and entorno.respaldos_prefijo
        ):
            raise entorno_mod.Rechazo(
                f"«{entorno.nombre}» no tiene bucket de documentos ni de respaldos: no se habilita."
            )
        # libpq tambien toma variables PG* (opciones, TLS, servicio): en
        # remoto, solo cuenta la URL verificada.
        libpq = sorted(k for k in os.environ if k.upper().startswith("PG"))
        if libpq:
            raise entorno_mod.Rechazo(
                f"Hay variables de libpq en la sesión ({', '.join(libpq)}): en un entorno remoto no se admiten. Quitarlas y repetir."
            )
    url = entorno_mod.url_del_entorno()
    entorno_mod.verificar_url(entorno, url)
    if entorno.remoto:
        with entorno_mod.conexion_lectura(entorno, url) as conexion:
            entorno_mod.identificar(conexion, entorno)
    return entorno, url


@contextmanager
def _contexto(entorno, url, almacen=None):
    """El contexto de la aplicacion; al salir cierra sus conexiones, tambien
    si algo falla."""
    from app.application import construir_contexto

    contexto = construir_contexto(entorno_mod._settings(entorno, url))
    try:
        yield contexto if almacen is None else replace(contexto, fotos=almacen)
    finally:
        if contexto.cerrar:
            contexto.cerrar()


def _corte(valor: str | None, *, con_zona: bool) -> datetime | None:
    if not valor:
        return None
    try:
        corte = datetime.fromisoformat(valor)
    except ValueError:
        raise entorno_mod.Rechazo(
            f"--corte no es una fecha ISO válida: {valor}."
        ) from None
    if con_zona and corte.tzinfo is None:
        raise entorno_mod.Rechazo(
            "--corte tiene que llevar la zona horaria (por ejemplo 2026-11-30T19:40:00-03:00): la fecha efectiva de CONC-0000 no puede ser ambigua."
        )
    return corte


# --- Respaldo previo -------------------------------------------------------------


def verificar_respaldo(
    entorno, respaldo: str, gcs: CloudStorage, conexion, ahora: datetime
) -> dict:
    """El respaldo existe, esta integro, es reciente y nada del inventario
    cambio desde que se tomo. De solo lectura."""
    prefijo = entorno.respaldos_prefijo or ""
    marca = respaldo.removeprefix(prefijo)
    if not prefijo or not respaldo.startswith(prefijo) or not _MARCA.fullmatch(marca):
        raise entorno_mod.Rechazo(
            f"--respaldo tiene que ser {prefijo}<AAAAMMDDTHHMMSSZ> (la copia del Job de respaldo de «{entorno.nombre}»)."
        )
    bucket = entorno.respaldos_bucket
    sumas = gcs.objeto(bucket, f"{respaldo}/SHA256SUMS")
    if not sumas:
        raise entorno_mod.Rechazo(
            f"No existe el respaldo {respaldo} (falta SHA256SUMS): no se registra nada."
        )
    esperadas = {}
    for linea in sumas.decode("utf-8", "replace").splitlines():
        partes = linea.split()
        if len(partes) == 2 and _SHA256.fullmatch(partes[0]):
            esperadas[partes[1].lstrip("*")] = partes[0]
    contenidos = {}
    for nombre in ARCHIVOS_RESPALDO:
        datos = gcs.objeto(bucket, f"{respaldo}/{nombre}")
        if not datos:
            raise entorno_mod.Rechazo(
                f"El respaldo {respaldo} no tiene {nombre}: no se registra nada."
            )
        if esperadas.get(nombre) != hashlib.sha256(datos).hexdigest():
            raise entorno_mod.Rechazo(
                f"{nombre} del respaldo {respaldo} no coincide con SHA256SUMS: no se registra nada."
            )
        contenidos[nombre] = datos
    try:
        manifiesto = json.loads(contenidos["manifiesto.json"])["respaldo"]
        creado = datetime.fromisoformat(manifiesto["creado_en"])
        tablas = dict(manifiesto["tablas"])
    except (ValueError, KeyError, TypeError):
        raise entorno_mod.Rechazo(
            f"El manifiesto del respaldo {respaldo} no se puede leer."
        ) from None
    if creado.tzinfo is None:
        creado = creado.replace(tzinfo=UTC)
    antiguedad = ahora - creado
    if antiguedad < timedelta(0) or antiguedad > MAX_ANTIGUEDAD_RESPALDO:
        raise entorno_mod.Rechazo(
            f"El respaldo {respaldo} es del {creado.isoformat()}: tiene que ser de las últimas {int(MAX_ANTIGUEDAD_RESPALDO.total_seconds() // 3600)} h. Tomar otro con su ensayo."
        )
    actuales = {}
    for tabla in TABLAS_INVENTARIO:
        (actuales[tabla],) = conexion.execute(
            f"select count(*) from rma.{tabla}"  # noqa: S608 - nombres fijos
        ).fetchone()
    conexion.rollback()
    distintas = {
        t: (tablas.get(t), actuales[t])
        for t in TABLAS_INVENTARIO
        if tablas.get(t) != actuales[t]
    }
    if distintas:
        detalle = ", ".join(
            f"{t}: {a} en el respaldo y {b} ahora"
            for t, (a, b) in distintas.items()
        )
        raise entorno_mod.Rechazo(
            f"El inventario cambió después del respaldo {respaldo} ({detalle}): tomar otro respaldo con su ensayo, inmediatamente antes."
        )
    return {
        "respaldo": respaldo,
        "creado_en": creado.isoformat(),
        "conteos_respaldo": {t: tablas.get(t) for t in TABLAS_INVENTARIO},
        "tablas_inventario": actuales,
        "sha256_manifiesto": esperadas["manifiesto.json"],
    }


def _sin_secretos(error: BaseException) -> str:
    """El tipo del error y, solo para los propios, su mensaje (que no
    lleva la URL ni el token); de los demas, nunca el detalle."""
    from app.repositories.exceptions import PersistenciaError
    from app.storage.documentos import DocumentoNoDisponibleError

    if isinstance(error, (PersistenciaError, DocumentoNoDisponibleError)):
        return f"{type(error).__name__}: {error}"
    return f"{type(error).__name__} (sin detalle: puede citar la conexión)"


# --- Resumenes ---------------------------------------------------------------


def _resumen(plan: dict) -> dict:
    return {
        "aplicable": plan["aplicable"],
        "conciliacion_aplicada": plan.get("conciliacion_aplicada"),
        "corte": plan["corte"],
        "excepciones": plan["indicadores"].get("excepciones")
        if plan.get("indicadores")
        else sorted({e["codigo"] for e in plan["excepciones"]}),
        "productos": plan["indicadores"].get("productos_conciliados")
        if plan.get("indicadores")
        else None,
        "ausencias": plan.get("ausencias"),
        "huella": plan["huella"],
    }


def reconstruccion(plan: dict) -> dict:
    """La situacion al corte que registra CONC-0000, separada del stock
    actual: lo contado, el teorico al corte (con los ingresos iniciales
    llevados al corte), el stock de hoy y el efecto de los movimientos
    posteriores que explica la diferencia entre ambos. Solo totales."""

    def suma(lineas, campo):
        total = sum(
            (Decimal(str(x.get(campo) or 0)) for x in lineas), Decimal(0)
        )
        return format(total.normalize(), "f") if total else "0"

    lineas = plan.get("lineas", [])
    productos = [x for x in lineas if x.get("producto_id")]
    pendientes = [
        x
        for x in lineas
        if x.get("estado") == "EXCEPCION" and not x.get("producto_id")
    ]
    return {
        "productos": len(productos),
        "productos_en_el_recuento": sum(
            1 for x in productos if x.get("presente_en_archivo")
        ),
        "productos_creados_despues_del_corte": sum(
            1 for x in productos if x.get("creado_despues_del_corte")
        ),
        "filas_excluidas": sum(1 for x in lineas if x.get("estado") == "EXCLUIDA"),
        # DEC-AJ-74: SKU del recuento sin producto, registrados sin incorporar.
        "filas_pendientes": len(pendientes),
        "unidades_pendientes": suma(pendientes, "contada"),
        "ingresos_iniciales_vinculados": sum(
            len(x.get("movimientos_vinculados") or ()) for x in productos
        ),
        "unidades_contadas": suma(productos, "contada"),
        "unidades_teoricas_al_corte": suma(productos, "teorico_al_corte"),
        "unidades_actuales": suma(productos, "fisico_antes"),
        "efecto_de_los_movimientos_posteriores": suma(
            productos, "movimientos_posteriores"
        ),
        "productos_con_diferencia": sum(
            1 for x in productos if Decimal(str(x.get("diferencia") or 0))
        ),
    }


# --- Linea de comandos -----------------------------------------------------------


def _argumentos(argv):
    parser = argparse.ArgumentParser(prog=HERRAMIENTA)
    sub = parser.add_subparsers(dest="comando", required=True)
    for nombre in ("vista-previa", "carga-inicial", REGISTRAR):
        p = sub.add_parser(nombre)
        p.add_argument("--entorno", required=True)
        p.add_argument("--pdf", required=True, type=Path)
        p.add_argument("--usuario", required=True)
        p.add_argument("--corte", required=nombre != "vista-previa")
        p.add_argument("--motivo")
        p.add_argument("--informe", type=Path)
        if nombre == REGISTRAR:
            p.add_argument("--sha256", required=True)
            p.add_argument("--huella", required=True)
            p.add_argument("--autorizacion", required=True)
            p.add_argument("--respaldo", required=True)
            p.add_argument("--almacen-dir", type=Path)
            p.add_argument("--confirmar")
    return parser.parse_args(argv)


def main(
    argv=None,
    *,
    token: Callable[[], str] = token_gcloud,
    abrir: Abrir = urllib.request.urlopen,
) -> int:
    args = _argumentos(argv)
    try:
        entorno, url = _entorno(args.entorno)
        contenido = args.pdf.read_bytes()
        corte = _corte(args.corte, con_zona=args.comando != "vista-previa")
        if args.comando == "vista-previa":
            with _contexto(entorno, url) as contexto:
                vista = previsualizar_conciliacion(
                    contexto,
                    usuario_id=args.usuario,
                    contenido=contenido,
                    nombre_archivo=args.pdf.name,
                    corte=corte,
                    corte_motivo=args.motivo,
                ).json()
            informe = {"entorno": entorno.nombre, **vista}
            resumen = _resumen(vista)
        elif args.comando == "carga-inicial":
            with _contexto(entorno, url) as contexto:
                vista = previsualizar_carga_inicial(
                    contexto,
                    usuario_id=args.usuario,
                    contenido=contenido,
                    nombre_archivo=args.pdf.name,
                    corte=corte,
                    corte_motivo=args.motivo,
                ).json()
            situacion = reconstruccion(vista)
            informe = {
                "entorno": entorno.nombre,
                "reconstruccion_al_corte": situacion,
                **vista,
            }
            resumen = {
                **_resumen(vista),
                "archivo_sha256": hashlib.sha256(contenido).hexdigest(),
                "reconstruccion_al_corte": situacion,
            }
        else:
            informe, resumen = _registrar(
                args, entorno, url, contenido, corte, token, abrir
            )
    except (entorno_mod.Rechazo, DomainError, OSError, ValueError) as error:
        codigo = getattr(error, "codigo", None)
        print(
            f"Rechazado{f' ({codigo})' if codigo else ''}: {error}",
            file=sys.stderr,
        )
        return 2
    except Exception as error:  # noqa: BLE001 - nunca un traceback con la URL
        print(f"Error: {_sin_secretos(error)}", file=sys.stderr)
        return 1
    # Primero el resultado: si el informe no se puede escribir, lo hecho
    # ya quedo informado.
    print(json.dumps(resumen, ensure_ascii=False, default=str))
    if args.informe:
        try:
            args.informe.write_text(
                json.dumps(informe, ensure_ascii=False, indent=1, default=str),
                encoding="utf-8",
            )
        except OSError as error:
            print(
                f"No se pudo escribir el informe ({type(error).__name__}); el resultado es el de arriba.",
                file=sys.stderr,
            )
            return 0
        print(f"Informe: {args.informe}")
    return 0


def _registrar(args, entorno, url, contenido, corte, token, abrir):
    """Los controles, en orden, y despues el registro. Nada se escribe si
    alguno falla."""
    if not args.autorizacion.strip() or not args.respaldo.strip():
        raise entorno_mod.Rechazo(
            "Registrar CONC-0000 exige --autorizacion y --respaldo."
        )
    if entorno.remoto:
        esperada = f"{entorno.nombre}/{REGISTRAR}"
        if args.confirmar != esperada:
            raise entorno_mod.Rechazo(
                f"«{entorno.nombre}» es remoto: registrar CONC-0000 exige --confirmar {esperada}."
            )
        if args.almacen_dir is not None:
            raise entorno_mod.Rechazo(
                "En un entorno remoto el PDF va a su bucket privado: --almacen-dir no se admite."
            )
    elif args.almacen_dir is None:
        raise entorno_mod.Rechazo(
            "En un entorno local, --almacen-dir es obligatorio (el PDF original)."
        )
    sha256 = args.sha256.strip().lower()
    if not _SHA256.fullmatch(sha256):
        raise entorno_mod.Rechazo("--sha256 tiene que tener 64 hexadecimales.")
    if hashlib.sha256(contenido).hexdigest() != sha256:
        raise entorno_mod.Rechazo(
            "El PDF no coincide con --sha256: no es el archivo revisado."
        )

    verificado = None
    gcs = CloudStorage(token, abrir) if entorno.remoto else None
    with entorno_mod.conexion_lectura(entorno, url) as conexion:
        entorno_mod.comprobar_usuario(conexion, args.usuario, entorno)
        entorno_mod.comprobar_administracion(conexion, args.usuario)
        if gcs is not None:
            verificado = verificar_respaldo(
                entorno, args.respaldo.strip(), gcs, conexion, datetime.now(UTC)
            )
    if gcs is not None:
        if not gcs.versionado(entorno.documentos_bucket):
            raise entorno_mod.Rechazo(
                f"El bucket {entorno.documentos_bucket} no tiene versionado (P2-11): no se guarda el PDF."
            )
        almacen = AlmacenDocumentosOperador(entorno.documentos_bucket, gcs, abrir)
    else:
        almacen = AlmacenFotosDirectorio(args.almacen_dir)
    with _contexto(entorno, url, almacen) as contexto:
        return _registrar_con(
            contexto, args, entorno, url, contenido, corte, verificado
        )


def _registrar_con(contexto, args, entorno, url, contenido, corte, verificado):
    # Antes de guardar el PDF: el plan de hoy tiene que ser el revisado y
    # aplicable (salvo que ya este registrado: la repeticion no cambia
    # nada). Asi un plan cambiado o con excepciones no deja el archivo en
    # el bucket. Se vuelve a comprobar dentro de la transaccion.
    plan = previsualizar_carga_inicial(
        contexto,
        usuario_id=args.usuario,
        contenido=contenido,
        nombre_archivo=args.pdf.name,
        corte=corte,
        corte_motivo=args.motivo,
    ).plan
    if plan.conciliacion_aplicada is None:
        if plan.huella != args.huella:
            raise entorno_mod.Rechazo(
                "El plan de hoy no es el de --huella (el inventario cambió o la vista previa es otra): repetir la vista previa. No se guardó nada."
            )
        if not plan.aplicable:
            raise entorno_mod.Rechazo(
                "El plan tiene excepciones que bloquean: no se registra ni se guarda el PDF."
            )

    auditoria = {
        "herramienta": f"{HERRAMIENTA} {REGISTRAR}",
        "entorno": entorno.nombre,
        "destino": entorno_mod.describir(url),
        "respaldo": args.respaldo.strip(),
        "respaldo_verificado": verificado,
        "archivo_nombre": args.pdf.name,
    }
    # B7: la medicion de CONC-0000, con su correlacion; la transaccion es
    # del caso de uso, que la confirma.
    correlacion.fijar(correlacion.desde_encabezados({}))
    medicion = MedicionConciliacion(OPERACION_CARGA_INICIAL)
    try:
        preparado = preparar_recuento(
            contexto,
            usuario_id=args.usuario,
            contenido=contenido,
            nombre_archivo=args.pdf.name,
            corte=corte,
            corte_motivo=args.motivo,
            medicion=medicion,
        )
        aplicada = registrar_carga_inicial(
            contexto,
            preparado,
            huella_plan=args.huella,
            autorizacion=args.autorizacion.strip(),
            medicion=medicion,
            auditoria=auditoria,
            conteos_esperados=(
                verificado["conteos_respaldo"] if verificado else None
            ),
        )
    except BaseException as error:
        medicion.emitir(error=error)
        raise
    if medicion.transaccion_iniciada:
        medicion.marcar("confirmada")
    medicion.emitir()
    resultado = aplicada.json()
    situacion = reconstruccion(aplicada.plan.json())
    informe = {
        "entorno": entorno.nombre,
        "autorizacion": args.autorizacion,
        "respaldo": args.respaldo,
        "respaldo_verificado": verificado,
        "reconstruccion_al_corte": situacion,
        **resultado,
    }
    resumen = {
        "codigo": resultado["codigo"],
        "ya_registrada": resultado["ya_registrada"],
        # Ingresos INV-INICIAL vinculados: CONC-0000 no crea movimientos.
        "movimientos": resultado["movimientos"],
        "huella": resultado["huella"],
        "reconstruccion_al_corte": situacion,
    }
    return informe, resumen


if __name__ == "__main__":
    raise SystemExit(main())
