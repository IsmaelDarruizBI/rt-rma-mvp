# ruff: noqa: E501  (mensajes largos)
"""Inventario y carga aislada del catalogo de reparaciones en un entorno,
sin HTTP (docs/catalogo-reparaciones.md, seccion 13).

Desde ``app/backend``::

    python -m scripts.catalogo_reparaciones inventario --entorno uat \\
        [--informe ARCHIVO] [--propuesta ARCHIVO]
    python -m scripts.catalogo_reparaciones cargar-base --entorno uat \\
        --usuario USR-… [--vinculos ARCHIVO] [--informe ARCHIVO]
    python -m scripts.catalogo_reparaciones cargar-base --entorno uat \\
        --usuario USR-… [--vinculos ARCHIVO] --aplicar --huella H \\
        --autorizacion REF --respaldo uat/<marca>

Garantias:

- **Sin endpoint HTTP:** usa la misma aplicacion (``aplicar_carga``) con
  una conexion directa a la base; nunca la ruta de importacion.
- **Entornos permitidos:** solo los de ``entornos.json`` (versionado). La
  URL se lee SOLO de ``RMA_CARGA_DATABASE_URL`` (nunca de un argumento ni
  de un archivo) y tiene que coincidir con el entorno en host, puerto,
  base y usuario; el servidor tiene que responder con la base y el rol
  esperados. Remoto, solo con TLS ``verify-full``. Nada se conecta antes de
  esas comprobaciones, y ningun mensaje incluye la URL ni la contrasena.
- **Solo lectura:** el inventario, el control previo y la vista previa
  corren en transacciones ``READ ONLY`` (la base rechaza cualquier
  escritura) y la vista previa ademas se revierte.
- **Vista previa obligatoria y huella:** ``--aplicar`` exige la huella de
  la vista previa (el plan y todo lo que haria en la base). Si la vista
  previa actual no coincide, no se aplica; y se vuelve a comprobar dentro
  de la transaccion, antes de escribir.
- **Autorizacion y respaldo:** ``--autorizacion`` (referencia) y, donde el
  entorno lo exige, ``--respaldo`` (la copia previa); quedan en el registro
  inmutable de la carga junto con el entorno y la huella.
- **Usuario:** de Administracion (``CONFIGURACION_ADMINISTRAR``), activo y,
  donde el entorno lo exige, con su cuenta vinculada.
- **Transaccional e idempotente:** todo o nada en una transaccion
  ``SERIALIZABLE``; repetida, responde «Sin cambios» y no registra otra
  carga.
- **No sobrescribe:** la carga solo crea lo que falta; un Tipo existente
  solo se reutiliza desde un archivo de vinculos APROBADO del mismo
  entorno.
- **Verificacion posterior:** vista previa repetida sin cambios, conteos de
  control iguales (Ordenes, trabajos, precios por modelo), integridad y
  ``03_verificacion_carga.sql``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from pydantic import SecretStr

from scripts import catalogo_reparaciones as catalogo

VARIABLE_URL = "RMA_CARGA_DATABASE_URL"
ENTORNOS = catalogo.DIRECTORIO / "entornos.json"
SQL = (
    Path(__file__).resolve().parents[3]
    / "supabase"
    / "scripts"
    / "catalogo_uat"
)
HOSTS_LOCALES = {"127.0.0.1", "localhost", "::1"}
HERRAMIENTA = "scripts.catalogo_reparaciones cargar-base"
_HUELLA = re.compile(r"^[0-9a-f]{64}$")


class Rechazo(Exception):
    """La herramienta se niega. No se escribio nada. El mensaje nunca
    incluye la URL ni la contrasena."""


# --- Entornos permitidos ------------------------------------------------------


@dataclass(frozen=True)
class Entorno:
    nombre: str
    descripcion: str
    host: str
    puerto: int
    base: str
    usuario_db: str | None
    rol_servidor: str | None
    remoto: bool
    exige_respaldo: bool
    exige_usuario_vinculado: bool
    # Solo el inventario (un rol sin escritura): la carga lo rechaza.
    solo_lectura: bool = False
    # DEC-AJ-44: solo los entornos marcados admiten la inicializacion de
    # UAT 1 (scripts/inicializacion_uat.py); nunca rma_validacion.
    inicializacion: bool = False
    # E5-B.1: CONC-0000 en un entorno remoto, solo si esta marcado. El PDF
    # va a su bucket privado (versionado exigido) y el respaldo previo se
    # verifica en su bucket de respaldos, bajo su prefijo.
    conciliacion_remota: bool = False
    documentos_bucket: str | None = None
    respaldos_bucket: str | None = None
    respaldos_prefijo: str | None = None


def leer_entornos(ruta: Path = ENTORNOS) -> dict[str, Entorno]:
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    entornos = {}
    for e in datos["entornos"]:
        entorno = Entorno(**e)
        if entorno.remoto == (entorno.host in HOSTS_LOCALES):
            raise ValueError(
                f"Entorno {entorno.nombre}: «remoto» no coincide con su host."
            )
        entornos[entorno.nombre] = entorno
    return entornos


def entorno_permitido(nombre: str, entornos: dict[str, Entorno]) -> Entorno:
    if nombre not in entornos:
        raise Rechazo(
            f"El entorno «{nombre}» no está en la lista de entornos permitidos "
            f"({', '.join(sorted(entornos))}). No se conectó a nada."
        )
    return entornos[nombre]


def url_del_entorno() -> str:
    """La URL de ``RMA_CARGA_DATABASE_URL``, sin ``sslrootcert``: la CA la
    fija siempre la aplicacion (``RMA_DB_SSLROOTCERT``, por defecto la
    incluida), asi que sirve tal cual la URL del secreto del respaldo, que
    nombra la CA montada en el Job."""
    url = os.environ.get(VARIABLE_URL, "").strip()
    if not url:
        raise Rechazo(
            f"Falta {VARIABLE_URL}: la URL de la base se toma solo de esa "
            "variable de la sesión (nunca de un argumento ni de un archivo)."
        )
    partes = urlsplit(url)
    parametros = [
        (k, v)
        for k, v in parse_qsl(partes.query, keep_blank_values=True)
        if k != "sslrootcert"
    ]
    return partes._replace(query=urlencode(parametros)).geturl()


def describir(url: str) -> str:
    """El destino sin contrasena: ``usuario@host:puerto/base``."""
    partes = urlsplit(url)
    usuario = unquote(partes.username or "")
    return f"{usuario}@{partes.hostname}:{partes.port or 5432}/{unquote(partes.path.lstrip('/'))}"


def verificar_url(entorno: Entorno, url: str) -> None:
    """La URL tiene que ser exactamente la del entorno. Sin conectarse."""
    from app.storage.postgres.conexion import servidor_unico

    try:
        host = servidor_unico(url)
        partes = urlsplit(url)
        puerto = partes.port or 5432
    except ValueError as error:
        raise Rechazo(f"{VARIABLE_URL} {error}") from None
    base = unquote(partes.path.lstrip("/"))
    usuario = unquote(partes.username or "")
    distintos = []
    if host != entorno.host:
        distintos.append(f"host {host} (se espera {entorno.host})")
    if puerto != entorno.puerto:
        distintos.append(f"puerto {puerto} (se espera {entorno.puerto})")
    if base != entorno.base:
        distintos.append(f"base «{base}» (se espera «{entorno.base}»)")
    if entorno.usuario_db is not None and usuario != entorno.usuario_db:
        distintos.append(
            f"usuario «{usuario}» (se espera «{entorno.usuario_db}»)"
        )
    if distintos:
        raise Rechazo(
            f"{VARIABLE_URL} no es la base del entorno «{entorno.nombre}»: "
            + "; ".join(distintos)
            + ". No se conectó a nada."
        )


def _settings(entorno: Entorno, url: str):
    from app.core.config import Settings

    # Todo explicito: ninguna variable RMA_* de la sesion ni un .env cambia
    # el destino ni enciende sincronizaciones o almacenamiento de fotos.
    predeterminado = Settings.model_fields
    return Settings(
        _env_file=None,
        # La zona del negocio y la CA, fijas: ninguna variable de la sesion
        # las cambia (la zona decide el dia de la carga inicial).
        utc_offset_horas=predeterminado["utc_offset_horas"].default,
        db_sslrootcert=predeterminado["db_sslrootcert"].default,
        persistencia="postgres",
        database_url=SecretStr(url),
        db_remoto_habilitado=entorno.remoto,
        catalogo_origen="ninguno",
        productos_rt_origen="ninguno",
        fotos_bucket=None,
        fotos_dir=None,
    )


@contextmanager
def conexion_lectura(entorno: Entorno, url: str) -> Iterator:
    """Una conexion cuyas transacciones son todas READ ONLY y se revierten."""
    from app.storage.postgres.conexion import conectar, configuracion_postgres

    configuracion = configuracion_postgres(_settings(entorno, url))
    conexion = conectar(configuracion)
    conexion.read_only = True
    try:
        yield conexion
    finally:
        try:
            conexion.rollback()
        finally:
            conexion.close()


def identificar(conexion, entorno: Entorno) -> dict:
    """El servidor confirma el destino y que la transaccion es de lectura."""
    base, rol, solo_lectura, rma = conexion.execute(
        "select current_database(), current_user, "
        "current_setting('transaction_read_only'), "
        "to_regclass('rma.tipo_reparacion') is not null"
    ).fetchone()
    conexion.rollback()
    if base != entorno.base:
        raise Rechazo(
            f"El servidor responde con la base «{base}», no «{entorno.base}» ({entorno.nombre})."
        )
    if entorno.rol_servidor is not None and rol != entorno.rol_servidor:
        raise Rechazo(
            f"El servidor responde con el rol «{rol}», no «{entorno.rol_servidor}» ({entorno.nombre})."
        )
    if solo_lectura != "on":
        raise Rechazo(
            "La conexión de lectura no quedó en READ ONLY: no se sigue."
        )
    if not rma:
        raise Rechazo(
            f"La base de «{entorno.nombre}» no tiene el esquema rma."
        )
    return {"base": base, "rol": rol, "solo_lectura": True}


def consulta_sql(conexion, nombre: str) -> dict:
    """Uno de los SQL de solo lectura de ``supabase/scripts/catalogo_uat``
    (una sola SELECT que devuelve un documento JSON)."""
    ((valor,),) = conexion.execute(
        (SQL / nombre).read_text(encoding="utf-8")
    ).fetchall()
    conexion.rollback()
    return json.loads(valor)


# --- Inventario y analisis ----------------------------------------------------

_VACIAS = {"de", "del", "la", "el", "los", "las", "y", "e"}


def tokens(texto: str | None) -> set[str]:
    sin_tildes = "".join(
        c
        for c in unicodedata.normalize("NFKD", texto or "")
        if not unicodedata.combining(c)
    )
    return {
        t
        for t in re.split(r"[^0-9a-z]+", sin_tildes.casefold())
        if t and t not in _VACIAS
    }


def _compatibles(
    archivos: catalogo.Archivos, modelos: list[dict]
) -> dict[tuple, set[str]]:
    """Por combinacion, los codigos de modelo del entorno que el catalogo
    hace compatibles (por la misma clave de equivalencia que la carga)."""
    por_clave = {
        catalogo.clave_modelo(m["marca"], m["modelo"], m.get("variante")): m[
            "codigo"
        ]
        for m in modelos
    }
    salida: dict[tuple, set[str]] = {}
    for f in archivos.compatibilidades or []:
        if f["incluir"] != "si":
            continue
        codigo = por_clave.get(
            catalogo.clave_modelo(
                f["marca"], f["modelo"], f["variante_modelo"] or None
            )
        )
        salida.setdefault((f["tipo"], f["variante"]), set())
        if codigo:
            salida[(f["tipo"], f["variante"])].add(codigo)
    return salida


_NO_VINCULAR = (
    "sistema",
    "inactivo",
    "prueba",
    "clasificado",
    "ambiguo",
    "compartido",
    "ocupada",
    "variante",
)


def analizar(inventario: dict, archivos: catalogo.Archivos) -> list[dict]:
    """Correspondencias posibles y conflictos de reutilizacion de cada Tipo
    del entorno. Nunca aprueba nada: es lo que hay que revisar."""
    clases = archivos.tipos.get("tipos", [])
    compatibles = _compatibles(archivos, inventario["modelos"])
    nombres_modelo = [
        (m["codigo"], tokens(m["modelo"]) | tokens(m.get("variante")))
        for m in inventario["modelos"]
    ]
    marcas = {
        m["codigo"]: (m.get("marca") or "").strip().lower()
        for m in inventario["modelos"]
    }
    # Las combinaciones que ya tienen su Tipo (clasificado): no se vinculan.
    ocupadas = {
        t["combinacion"]: t["codigo"]
        for t in inventario["tipos"]
        if t.get("combinacion")
    }
    filas = []
    for t in inventario["tipos"]:
        propios = tokens(t["nombre"])
        conflictos: list[tuple[str, str]] = []
        candidatos = []
        # VAL-35 (ABI-54): en un Tipo «sin variante por defecto» (Diagnostico,
        # Limpieza y mantenimiento), Apple solo con evidencia: la marca en el
        # nombre o precios de modelos Apple. Sin ella, no se elige sola.
        evidencia_apple = bool({"apple", "iphone"} & propios) or any(
            marcas.get(codigo) == "apple"
            for codigo in t.get("precios_modelo") or []
        )
        for c in clases:
            claves = [
                tokens(c["nombre"]),
                tokens(c.get("denominacion_origen")),
            ]
            if any(k and k <= propios for k in claves):
                if "express" in propios and "APPLE_EXPRESS" in c.get(
                    "variantes", []
                ):
                    variante = "APPLE_EXPRESS"
                elif "multimarca" in propios and "MULTIMARCA" in c.get(
                    "variantes", []
                ):
                    variante = "MULTIMARCA"
                elif (
                    c.get("sin_variante_por_defecto")
                    and "MULTIMARCA" in c.get("variantes", [])
                    and not evidencia_apple
                ):
                    variante = "?"
                    conflictos.append(
                        (
                            "variante",
                            f"{c['codigo']} se ofrece en Apple y en Multimarca y nada indica la marca: la variante no se elige sola (ABI-54).",
                        )
                    )
                elif "APPLE" in c.get("variantes", []):
                    variante = "APPLE"
                else:
                    variante = c.get("variantes", ["?"])[0]
                candidatos.append(
                    {
                        "clase": c["codigo"],
                        "variante": variante,
                        "nombre": c["nombre"],
                    }
                )
        if t["codigo"] == "TR-OTROS":
            conflictos.append(
                ("sistema", "Tipo del sistema («Otros»): no se vincula.")
            )
        if not t["activo"]:
            conflictos.append(("inactivo", "Inactivo: no se vincula."))
        if "ficticio" in propios and "e2e" in propios:
            conflictos.append(
                ("prueba", "Catálogo de prueba del E2E: no se vincula.")
            )
        if t.get("clasificado"):
            conflictos.append(
                (
                    "clasificado",
                    f"Ya está clasificado ({t.get('combinacion') or 'combinación'}).",
                )
            )
        else:
            for c in candidatos:
                propia = ocupadas.get(f"{c['clase']}/{c['variante']}")
                if propia:
                    conflictos.append(
                        (
                            "ocupada",
                            f"{c['clase']}/{c['variante']} ya tiene su Tipo ({propia}): no se puede vincular.",
                        )
                    )
        if len(candidatos) > 1:
            conflictos.append(
                (
                    "ambiguo",
                    "Corresponde a varios Tipos del catálogo: "
                    + ", ".join(c["clase"] for c in candidatos)
                    + ".",
                )
            )
        nombrados = [
            codigo
            for codigo, k in nombres_modelo
            if k and len(k) > 1 and k <= propios
        ]
        if nombrados:
            conflictos.append(
                (
                    "modelo",
                    f"Nombra un modelo ({', '.join(nombrados)}): la combinación cubre todos sus modelos compatibles.",
                )
            )
        if candidatos and t.get("precio_por_modelo") is not True:
            antes = (
                " (el esquema todavía no tiene precios por modelo)"
                if t.get("precio_por_modelo") is None
                else ""
            )
            conflictos.append(
                (
                    "precio_unico",
                    f"Precio único ({t['precio']}){antes}: la combinación cobra por modelo.",
                )
            )
        if len(candidatos) == 1 and t.get("precios_modelo"):
            fuera = sorted(
                set(t["precios_modelo"])
                - compatibles.get(
                    (candidatos[0]["clase"], candidatos[0]["variante"]), set()
                )
            )
            if fuera:
                conflictos.append(
                    (
                        "precios_fuera",
                        f"{len(fuera)} precios de modelos fuera de los compatibles ({', '.join(fuera)}): quedan guardados sin uso.",
                    )
                )
        filas.append(
            {
                "codigo": t["codigo"],
                "nombre": t["nombre"],
                "activo": t["activo"],
                "uso": {"ordenes": t["ordenes"], "versiones": t["versiones"]},
                "precio": t["precio"],
                "precio_por_modelo": t.get("precio_por_modelo"),
                "precios_modelo": len(t.get("precios_modelo") or []),
                "insumos_previstos": t["insumos_previstos"],
                "requisitos": t.get("requisitos"),
                "mesas": t["mesas"],
                "candidatos": candidatos,
                "conflictos": conflictos,
            }
        )
    # Dos Tipos para la misma combinacion: ninguno se propone solo.
    por_combinacion: dict[tuple, list[dict]] = {}
    for fila, tipo in zip(filas, inventario["tipos"]):
        if len(fila["candidatos"]) == 1 and not tipo.get("clasificado"):
            c = fila["candidatos"][0]
            por_combinacion.setdefault((c["clase"], c["variante"]), []).append(
                fila
            )
    for (clase, variante), grupo in por_combinacion.items():
        if len(grupo) > 1:
            for fila in grupo:
                otros = ", ".join(f["codigo"] for f in grupo if f is not fila)
                fila["conflictos"].append(
                    (
                        "compartido",
                        f"{otros} también corresponde a {clase}/{variante}: elegir uno.",
                    )
                )
    for fila in filas:
        tipos_conflicto = {k for k, _ in fila["conflictos"]}
        if not fila["candidatos"]:
            fila["estado"] = "SIN_CORRESPONDENCIA"
        elif tipos_conflicto & set(_NO_VINCULAR):
            fila["estado"] = "NO_VINCULAR"
        elif tipos_conflicto:
            fila["estado"] = "REVISAR"
        else:
            fila["estado"] = "POSIBLE"
        fila["conflictos"] = [texto for _, texto in fila["conflictos"]]
    return filas


def inventario(
    entorno: Entorno, url: str, archivos: catalogo.Archivos
) -> dict:
    """Solo lectura: verifica el destino, lee ``01_inventario_tipos.sql`` en
    una transaccion READ ONLY y agrega el analisis."""
    verificar_url(entorno, url)
    with conexion_lectura(entorno, url) as conexion:
        identidad = identificar(conexion, entorno)
        datos = consulta_sql(conexion, "01_inventario_tipos.sql")
    return {
        "entorno": entorno.nombre,
        "destino": describir(url),
        "identidad": identidad,
        **datos,
        "analisis": analizar(datos, archivos),
    }


def propuesta_de_vinculos(entorno: Entorno, analisis: list[dict]) -> dict:
    """Un archivo de vinculos SIN aprobacion (la carga lo rechaza hasta que
    alguien lo revise y le agregue ``aprobacion``)."""
    return {
        "entorno": entorno.nombre,
        "estado": "PROPUESTA",
        "descripcion": "Propuesta generada por el inventario: revisar cada vínculo. La carga la rechaza mientras no tenga «aprobacion».",
        "vinculos": [
            {
                "clase": f["candidatos"][0]["clase"],
                "variante": f["candidatos"][0]["variante"],
                "tipo": f["codigo"],
                "nombre_actual": f["nombre"],
                "motivo": "; ".join(f["conflictos"])
                or "Sin conflictos detectados.",
            }
            for f in analisis
            if f["estado"] in ("POSIBLE", "REVISAR")
        ],
    }


# --- Carga aislada ------------------------------------------------------------


def leer_vinculos_aprobados(ruta: Path | None, entorno: Entorno) -> list[dict]:
    """DEC-AJ-38: solo un archivo APROBADO y del mismo entorno."""
    if ruta is None:
        return []
    datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    if datos.get("entorno") != entorno.nombre:
        raise Rechazo(
            f"El archivo de vínculos es del entorno «{datos.get('entorno')}», no de «{entorno.nombre}»."
        )
    if not (datos.get("aprobacion") or {}).get("referencia"):
        raise Rechazo(
            "El archivo de vínculos no está aprobado (falta «aprobacion»): una propuesta no se aplica."
        )
    return catalogo.leer_vinculos(Path(ruta))


def comprobar_usuario(conexion, usuario: str, entorno: Entorno) -> None:
    fila = conexion.execute(
        "select activo, auth_user_id is not null from rma.usuario where codigo = %s",
        (usuario,),
    ).fetchone()
    conexion.rollback()
    if fila is None:
        raise Rechazo(f"El usuario {usuario} no existe en «{entorno.nombre}».")
    activo, vinculado = fila
    if not activo:
        raise Rechazo(f"El usuario {usuario} está inactivo.")
    if entorno.exige_usuario_vinculado and not vinculado:
        raise Rechazo(
            f"El usuario {usuario} no tiene una cuenta vinculada: «{entorno.nombre}» lo exige."
        )


class _Revertir(Exception):
    """Termina la transaccion de la vista previa revirtiendola."""


def _vista_previa(contexto, usuario: str, plan) -> tuple:
    from app.application.catalogo_reparaciones import (
        aplicar_carga,
        huella_vista_previa,
    )

    resultado = None
    try:
        with contexto.transaccion():
            contexto.unidad_de_trabajo.restringir_transaccion(
                solo_lectura=True
            )
            resultado = aplicar_carga(
                contexto, usuario_id=usuario, plan=plan, aplicar=False
            )
            raise _Revertir
    except _Revertir:
        pass
    return resultado, huella_vista_previa(plan, resultado)


def _aplicar(contexto, usuario: str, plan, huella: str, ejecucion: dict):
    from app.application.catalogo_reparaciones import aplicar_carga

    with contexto.transaccion():
        contexto.unidad_de_trabajo.restringir_transaccion(serializable=True)
        return aplicar_carga(
            contexto,
            usuario_id=usuario,
            plan=plan,
            aplicar=True,
            vista_previa_aprobada=huella,
            ejecucion=ejecucion,
        )


_CONTROL = (
    "ordenes",
    "versiones_trabajos",
    "precios_por_modelo",
    "problemas_integridad",
)


def cargar_base(
    entorno: Entorno,
    url: str,
    *,
    archivos: catalogo.Archivos,
    usuario: str,
    vinculos: Path | None = None,
    aplicar: bool = False,
    huella: str | None = None,
    autorizacion: str | None = None,
    respaldo: str | None = None,
) -> dict:
    """Vista previa (sin ``aplicar``) o aplicacion verificada. Devuelve el
    informe; ``Rechazo`` si algo no se cumple (sin escribir nada)."""
    from app.application import construir_contexto
    from app.application.catalogo_reparaciones import PlanCarga

    # 1. Todo lo que se comprueba sin conectarse.
    if entorno.solo_lectura:
        raise Rechazo(
            f"«{entorno.nombre}» es solo para el inventario: la carga no se conecta con ese rol."
        )
    verificar_url(entorno, url)
    informe_archivos = catalogo.validar(archivos)
    lista = leer_vinculos_aprobados(vinculos, entorno)
    if lista:
        catalogo.validar_vinculos(archivos, lista, informe_archivos)
    if not informe_archivos.valido:
        raise Rechazo(
            f"Los archivos del catálogo tienen errores: {informe_archivos.errores[:3]}"
        )
    if aplicar:
        if not huella or not _HUELLA.match(huella):
            raise Rechazo(
                "--aplicar exige --huella con la huella de la vista previa autorizada (64 hexadecimales)."
            )
        if not (autorizacion or "").strip():
            raise Rechazo(
                "--aplicar exige --autorizacion con la referencia de la autorización explícita."
            )
        if entorno.exige_respaldo and not (respaldo or "").strip():
            raise Rechazo(
                f"«{entorno.nombre}» exige --respaldo con la copia previa (por ejemplo uat/<marca>)."
            )
    plan = PlanCarga.model_validate(catalogo.construir_plan(archivos, lista))

    # 2. El destino y el usuario, en solo lectura.
    with conexion_lectura(entorno, url) as conexion:
        identidad = identificar(conexion, entorno)
        comprobar_usuario(conexion, usuario, entorno)
        control_antes = consulta_sql(conexion, "02_preflight_carga.sql")
    if control_antes["problemas_integridad"]:
        raise Rechazo(
            f"verificar_integridad() tiene {control_antes['problemas_integridad']} problemas: no se carga."
        )

    informe = {
        "entorno": entorno.nombre,
        "destino": describir(url),
        "identidad": identidad,
        "plan": {
            "huella": plan.huella,
            "vinculos": [v.model_dump() for v in plan.vinculos],
        },
        "control_antes": control_antes,
    }
    contexto = construir_contexto(_settings(entorno, url))
    try:
        # 3. Vista previa (READ ONLY y revertida).
        previa, huella_actual = _vista_previa(contexto, usuario, plan)
        informe["vista_previa"] = previa.json()
        informe["huella_vista_previa"] = huella_actual
        if not aplicar:
            return informe
        if previa.errores:
            raise Rechazo("La vista previa tiene errores: no se aplica.")
        if huella_actual != huella:
            raise Rechazo(
                f"La vista previa actual tiene la huella {huella_actual} y la autorizada es {huella}: "
                "cambió la base, el plan o los vínculos. No se aplicó nada."
            )

        # 4. Aplicacion: una transaccion SERIALIZABLE, verificada antes de escribir.
        ejecucion = {
            "herramienta": HERRAMIENTA,
            "entorno": entorno.nombre,
            "destino": describir(url),
            "autorizacion": autorizacion.strip(),
            "respaldo": (respaldo or "").strip() or None,
            "huella_vista_previa": huella,
            "vinculos": Path(vinculos).name if vinculos else None,
        }
        resultado = _aplicar(contexto, usuario, plan, huella, ejecucion)
        informe["carga"] = resultado.json()

        # 5. Verificacion posterior.
        repetida, _ = _vista_previa(contexto, usuario, plan)
    finally:
        if contexto.cerrar:
            contexto.cerrar()
    with conexion_lectura(entorno, url) as conexion:
        control_despues = consulta_sql(conexion, "02_preflight_carga.sql")
        verificacion = consulta_sql(conexion, "03_verificacion_carga.sql")
    iguales = {
        k: (control_antes[k], control_despues[k])
        for k in _CONTROL
        if control_antes[k] != control_despues[k]
    }
    informe["verificacion"] = {
        "repeticion_sin_cambios": not repetida.hay_cambios,
        "control_igual": not iguales,
        "control_distinto": iguales,
        "sql": {
            k: v
            for k, v in verificacion.items()
            if k not in ("tipos_vinculados", "carga")
        },
        "tipos_vinculados": verificacion.get("tipos_vinculados"),
        "correcta": (not repetida.hay_cambios)
        and not iguales
        and verificacion.get("correcta") is True,
    }
    return informe


# --- VAL-35: depuracion de Tipos heredados -----------------------------------

HERRAMIENTA_DEPURACION = "scripts.catalogo_reparaciones depurar-tipos"
_CODIGO_TIPO = re.compile(r"^TR-[0-9A-Z]+$")


def _codigos_a_depurar(codigos: list[str]) -> list[str]:
    """Los codigos pedidos, normalizados y sin repetir. Nunca se asume que
    son los mismos en otro entorno: el diagnostico informa el nombre de
    cada uno y la huella lo incluye."""
    vistos: list[str] = []
    for codigo in codigos:
        normal = (codigo or "").strip().upper()
        if not _CODIGO_TIPO.match(normal):
            raise Rechazo(f"«{codigo}» no es un código de Tipo de Reparación (TR-…).")
        if normal == "TR-OTROS":
            raise Rechazo("TR-OTROS está reservado: no se depura.")
        if normal not in vistos:
            vistos.append(normal)
    if not vistos:
        raise Rechazo("--tipos no nombra ningún Tipo.")
    return vistos


def diagnosticar_tipos(conexion, codigos: list[str]) -> list[dict]:
    """``rma.diagnosticar_tipo_heredado`` de cada codigo (solo lectura)."""
    return [
        conexion.execute(
            "select rma.diagnosticar_tipo_heredado(%s)", (codigo,)
        ).fetchone()[0]
        for codigo in codigos
    ]


def huella_depuracion(entorno: Entorno, diagnostico: list[dict]) -> str:
    """La huella de lo que se va a borrar: entorno y cada Tipo con su nombre,
    estado, configuracion e historial. Si cambia algo, cambia la huella."""
    contenido = json.dumps(
        {"entorno": entorno.nombre, "tipos": diagnostico},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(contenido.encode("utf-8")).hexdigest()


def comprobar_administracion(conexion, usuario: str) -> None:
    """Como la carga: solo un usuario de Administracion."""
    (es_admin,) = conexion.execute(
        "select exists (select 1 from rma.usuario u "
        "join rma.usuario_rol ur on ur.usuario_id = u.id "
        "join rma.rol r on r.id = ur.rol_id "
        "where u.codigo = %s and r.codigo = 'ADMINISTRADOR')",
        (usuario,),
    ).fetchone()
    conexion.rollback()
    if not es_admin:
        raise Rechazo(f"El usuario {usuario} no es de Administración.")


def _conexion_escritura(entorno: Entorno, url: str):
    from psycopg import IsolationLevel

    from app.storage.postgres.conexion import conectar, configuracion_postgres

    conexion = conectar(configuracion_postgres(_settings(entorno, url)))
    conexion.isolation_level = IsolationLevel.SERIALIZABLE
    return conexion


def depurar_tipos(
    entorno: Entorno,
    url: str,
    *,
    codigos: list[str],
    usuario: str,
    aplicar: bool = False,
    huella: str | None = None,
    autorizacion: str | None = None,
    respaldo: str | None = None,
) -> dict:
    """VAL-35 (DEC-AJ-42): vista previa (sin ``aplicar``) o depuracion
    verificada de Tipos heredados. Todo o nada: si alguno de los pedidos
    esta BLOQUEADO no se borra ninguno. Uno que ya no existe se informa y no
    cambia nada (idempotente)."""
    if entorno.solo_lectura:
        raise Rechazo(
            f"«{entorno.nombre}» es solo para el inventario: la depuración no se conecta con ese rol."
        )
    codigos = _codigos_a_depurar(codigos)
    verificar_url(entorno, url)
    if aplicar:
        if not huella or not _HUELLA.match(huella):
            raise Rechazo(
                "--aplicar exige --huella con la huella de la vista previa autorizada (64 hexadecimales)."
            )
        if not (autorizacion or "").strip():
            raise Rechazo(
                "--aplicar exige --autorizacion con la referencia de la autorización explícita."
            )
        if entorno.exige_respaldo and not (respaldo or "").strip():
            raise Rechazo(
                f"«{entorno.nombre}» exige --respaldo con la copia previa (por ejemplo uat/<marca>)."
            )

    # 1. Destino, usuario, control y diagnostico, en solo lectura.
    with conexion_lectura(entorno, url) as conexion:
        identidad = identificar(conexion, entorno)
        comprobar_usuario(conexion, usuario, entorno)
        comprobar_administracion(conexion, usuario)
        control_antes = consulta_sql(conexion, "02_preflight_carga.sql")
        diagnostico = diagnosticar_tipos(conexion, codigos)
        conexion.rollback()
    if control_antes["problemas_integridad"]:
        raise Rechazo(
            f"verificar_integridad() tiene {control_antes['problemas_integridad']} problemas: no se depura."
        )
    huella_actual = huella_depuracion(entorno, diagnostico)
    por_estado = {
        estado: [d["codigo"] for d in diagnostico if d["estado"] == estado]
        for estado in ("ELIMINABLE", "BLOQUEADO", "NO_EXISTE")
    }
    informe: dict = {
        "entorno": entorno.nombre,
        "destino": describir(url),
        "identidad": identidad,
        "control_antes": control_antes,
        "diagnostico": diagnostico,
        "por_estado": por_estado,
        "huella_vista_previa": huella_actual,
    }
    if not aplicar:
        return informe
    if por_estado["BLOQUEADO"]:
        raise Rechazo(
            f"Hay Tipos bloqueados ({', '.join(por_estado['BLOQUEADO'])}): no se elimina ninguno "
            "(sin borrados parciales). Sacarlos de --tipos o resolver antes su historial."
        )
    if huella_actual != huella:
        raise Rechazo(
            f"La vista previa actual tiene la huella {huella_actual} y la autorizada es {huella}: "
            "cambió la base o los Tipos pedidos. No se aplicó nada."
        )

    # 2. Depuracion: una transaccion SERIALIZABLE que vuelve a diagnosticar
    #    antes de escribir.
    motivo = (
        f"autorización {autorizacion.strip()}; "
        f"respaldo {(respaldo or '').strip() or 'no exigido'}; "
        f"huella {huella}; {HERRAMIENTA_DEPURACION} en {entorno.nombre}"
    )
    resultados = []
    conexion = _conexion_escritura(entorno, url)
    try:
        actual = diagnosticar_tipos(conexion, codigos)
        if huella_depuracion(entorno, actual) != huella:
            raise Rechazo(
                "La base cambió entre la vista previa y la depuración: no se aplicó nada."
            )
        for codigo in por_estado["ELIMINABLE"]:
            resultados.append(
                conexion.execute(
                    "select rma.depurar_tipo_heredado(%s, %s, %s)",
                    (codigo, usuario, motivo),
                ).fetchone()[0]
            )
        conexion.commit()
    except BaseException:
        conexion.rollback()
        raise
    finally:
        conexion.close()
    informe["depuracion"] = {
        "aplicada": bool(resultados),
        "eliminados": [r["codigo"] for r in resultados if r.get("eliminado")],
        "borradas": {r["codigo"]: r.get("borradas", {}) for r in resultados},
        "ejecucion": {
            "herramienta": HERRAMIENTA_DEPURACION,
            "autorizacion": autorizacion.strip(),
            "respaldo": (respaldo or "").strip() or None,
        },
    }

    # 3. Verificacion posterior.
    with conexion_lectura(entorno, url) as conexion:
        control_despues = consulta_sql(conexion, "02_preflight_carga.sql")
        repetido = diagnosticar_tipos(conexion, codigos)
        conexion.rollback()
    precios_borrados = sum(
        b.get("precio_tipo_modelo", 0)
        for b in informe["depuracion"]["borradas"].values()
    )
    esperados = {
        "ordenes": control_antes["ordenes"],
        "versiones_trabajos": control_antes["versiones_trabajos"],
        "precios_por_modelo": control_antes["precios_por_modelo"] - precios_borrados,
        "problemas_integridad": 0,
    }
    distintos = {
        k: {"esperado": v, "actual": control_despues[k]}
        for k, v in esperados.items()
        if control_despues[k] != v
    }
    quedan = [d["codigo"] for d in repetido if d["estado"] != "NO_EXISTE"]
    informe["verificacion"] = {
        "control_despues": control_despues,
        "control_distinto": distintos,
        "quedan": quedan,
        "repeticion_sin_cambios": not quedan,
        "correcta": not distintos and not quedan,
    }
    return informe
