# ruff: noqa: E501  (SQL y mensajes largos)
"""Inicializacion de un entorno NUEVO y vacio: produccion
(docs/DESPLIEGUE_PRODUCCION.md).

Desde ``app/backend``, con la URL SOLO en ``RMA_CARGA_DATABASE_URL``::

    python -m scripts.inicializacion_produccion referencia \\
        --entorno produccion-inicializacion [--aplicar --autorizacion REF]
    python -m scripts.inicializacion_produccion administrador \\
        --entorno produccion-inicializacion --nombre "..." --usuario-acceso x \\
        [--aplicar --autorizacion REF]
    python -m scripts.inicializacion_produccion verificar \\
        --entorno produccion-inicializacion [--con-catalogo]

``referencia`` aplica ``supabase/seeds/referencia_operativa`` (nunca la
carga de desarrollo; ``supabase db push --include-seed`` si la cargaria).
``administrador`` crea el primer usuario, que el alta de la aplicacion no
puede crear porque exige un Administrador: cuenta en Supabase Auth con
contrasena temporal ALEATORIA, que se muestra una sola vez, y cambio
obligatorio en el primer ingreso. Necesita ademas
``RMA_AUTH_SUPABASE_URL`` y ``RMA_AUTH_SUPABASE_SECRET_KEY``.
``verificar`` es de solo lectura. El catalogo de reparaciones se carga
despues con ``scripts.catalogo_reparaciones cargar-base``.

Guardas: solo los entornos de ``PERMITIDOS`` que ademas figuren en
``entornos.json`` (hasta que exista el proyecto de produccion, su entrada no
esta y todo se rechaza); la URL y el servidor se verifican como en
``carga_entorno``; nunca un proyecto de Supabase del UAT; ``referencia``
exige una base sin Ordenes y ``administrador``, una base sin usuarios. Sin
``--aplicar`` no escribe.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import SecretStr

from scripts import carga_entorno as ce

PERMITIDOS = ("produccion-inicializacion", "ensayo-inicializacion")
# Proyectos de Supabase del UAT (Sao Paulo y Oregon): nunca produccion.
PROYECTOS_UAT = frozenset({"pcdnmhzwhzymznojndrn", "okcscsglnujnxtgobjfw"})
SEEDS = Path(__file__).resolve().parents[3] / "supabase" / "seeds" / "referencia_operativa"

_TABLAS_REFERENCIA = ("medio_pago", "empresa", "texto_legal", "modelo_equipo", "motivo_ajuste", "tipo_reparacion")


def _ref_de_usuario(usuario_db: str | None) -> str | None:
    partes = (usuario_db or "").split(".", 1)
    return partes[1] if len(partes) == 2 else None


def exigir_fuera_del_uat(entorno: ce.Entorno, auth_url: str | None = None) -> None:
    """Ni la base ni Auth pueden ser del UAT, y tienen que ser el mismo proyecto."""
    ref = _ref_de_usuario(entorno.usuario_db)
    if ref in PROYECTOS_UAT:
        raise ce.Rechazo(f"«{entorno.nombre}» apunta a un proyecto del UAT.")
    if auth_url is None:
        return
    host = urlsplit(auth_url).hostname or ""
    ref_auth = host.split(".", 1)[0]
    if ref_auth in PROYECTOS_UAT:
        raise ce.Rechazo("RMA_AUTH_SUPABASE_URL es de un proyecto del UAT.")
    if entorno.remoto and ref_auth != ref:
        raise ce.Rechazo(
            "RMA_AUTH_SUPABASE_URL y la base no son del mismo proyecto de Supabase."
        )


# --- Cargas de referencia -----------------------------------------------------


class _Revertir(Exception):
    pass


def _conteos(conexion) -> dict[str, int]:
    return {
        t: conexion.execute(f"select count(*) from rma.{t}").fetchone()[0]
        for t in _TABLAS_REFERENCIA
    }


def aplicar_referencia(entorno: ce.Entorno, url: str, *, aplicar: bool = False) -> dict:
    """Las cargas de referencia en UNA transaccion; sin ``aplicar`` se revierte."""
    exigir_fuera_del_uat(entorno)
    ce.verificar_url(entorno, url)
    with ce.conexion_lectura(entorno, url) as lectura:
        ce.identificar(lectura, entorno)
    archivos = sorted(SEEDS.glob("*.sql"))
    informe: dict = {"archivos": [a.name for a in archivos], "aplicado": False}
    conexion = ce._conexion_escritura(entorno, url)
    try:
        try:
            with conexion.transaction():
                ordenes = conexion.execute("select count(*) from rma.orden").fetchone()[0]
                if ordenes:
                    raise ce.Rechazo(
                        f"La base tiene {ordenes} Órdenes: las cargas de referencia son solo para un entorno nuevo."
                    )
                informe["antes"] = _conteos(conexion)
                for archivo in archivos:
                    conexion.execute(archivo.read_text(encoding="utf-8"))
                informe["despues"] = _conteos(conexion)
                if not aplicar:
                    raise _Revertir
            informe["aplicado"] = True
        except _Revertir:
            pass
    finally:
        conexion.close()
    return informe


# --- Primer Administrador -----------------------------------------------------


def crear_primer_administrador(contexto, *, nombre: str, usuario_acceso: str):
    """El primer usuario de una base sin usuarios: rol Administracion, cuenta
    de acceso con contrasena temporal aleatoria y cambio obligatorio. Las
    mismas escrituras y auditoria que el alta de Configuracion -> Usuarios; el
    actor es el propio usuario, porque no hay otro."""
    from app.application import usuarios as caso
    from app.domain.models import RolUsuario
    from app.repositories.usuarios import NuevoUsuario
    from app.services.contrasenas import PoliticaTemporal
    from app.services.roles import CAMPO_ROLES, texto_roles

    repo = caso._repositorio(contexto)
    cuentas = caso._cuentas(contexto)
    nombre = (nombre or "").strip()
    if not nombre:
        raise ce.Rechazo("El nombre es obligatorio.")
    identidad = caso.identidad_de_acceso(contexto, usuario_acceso)
    # Siempre aleatoria, sea cual sea la configuracion del entorno.
    temporal = PoliticaTemporal(fija=False).nueva()
    roles = (RolUsuario.ADMINISTRADOR,)
    fecha = contexto.ahora()
    cuenta_id = None
    try:
        with contexto.transaccion():
            existentes = contexto.catalogos.listar_usuarios()
            if existentes:
                raise ce.Rechazo(
                    f"La base ya tiene {len(existentes)} usuarios: los siguientes se crean desde Configuración → Usuarios."
                )
            codigo = repo.siguiente_codigo()
            repo.insertar(
                NuevoUsuario(
                    codigo=codigo,
                    nombre=nombre,
                    email=identidad,
                    roles=roles,
                    contrasena_temporal_hasta=fecha + contexto.politica_temporal.vigencia,
                ),
                actor=codigo,
                fecha=fecha,
            )
            repo.auditar(
                [
                    caso._cambio(codigo, campo, None, valor, actor=codigo, fecha=fecha)
                    for campo, valor in (
                        (caso.CAMPO_ALTA, nombre),
                        (CAMPO_ROLES, texto_roles(roles)),
                        (caso.CAMPO_ACCESO, identidad.split("@", 1)[0]),
                        (caso.CAMPO_CONTRASENA, caso._texto_temporal(temporal)),
                    )
                ]
            )
            cuenta_id = cuentas.crear(identidad, temporal.valor)
            repo.vincular(codigo, cuenta_id=cuenta_id, email=identidad)
    except Exception:
        if cuenta_id is not None:
            caso._eliminar_cuenta(cuentas, cuenta_id)
        raise
    return codigo, temporal.valor


def contexto_de_alta(entorno: ce.Entorno, url: str, *, auth_url: str, clave: SecretStr):
    from app.application import construir_contexto

    settings = ce._settings(entorno, url).model_copy(
        update={
            "auth_modo": "supabase",
            "auth_supabase_url": auth_url,
            "auth_supabase_secret_key": clave,
            "entorno": "produccion",
            "contrasena_temporal_fija": False,
        }
    )
    return construir_contexto(settings)


# --- Verificacion de solo lectura ---------------------------------------------

# (nombre, consulta de UN valor, valor esperado)
_COMPROBACIONES = (
    ("sin Órdenes", "select count(*) from rma.orden", 0),
    ("sin Clientes", "select count(*) from rma.cliente", 0),
    ("sin Equipos", "select count(*) from rma.equipo", 0),
    ("sin usuarios de demostración", "select count(*) from rma.usuario where codigo in ('RECEP-001','COORD-001','TECH-001','ADMIN-001')", 0),
    ("sin Tipos ni Mesas de demostración", "select (select count(*) from rma.tipo_reparacion where nombre in ('Cambio bateria iPhone 14','Cambio de placa iPhone 14')) + (select count(*) from rma.mesa_trabajo where nombre = 'Mesa tecnica 1')", 0),
    ("un Administrador activo con acceso", "select count(*) > 0 from rma.usuario u join rma.usuario_rol ur on ur.usuario_id = u.id join rma.rol r on r.id = ur.rol_id where r.codigo = 'ADMINISTRADOR' and u.activo and u.auth_user_id is not null", True),
    ("Tipo reservado «Otros»", "select count(*) from rma.tipo_reparacion where codigo = 'TR-OTROS' and activo", 1),
    ("cinco medios de pago", "select count(*) from rma.medio_pago", 5),
    ("recargo de Transferencia 2 %", "select recargo_porcentaje::int from rma.medio_pago where codigo = 'TRANSFERENCIA'", 2),
    ("empresa cargada", "select count(*) from rma.empresa", 1),
    ("Términos y Condiciones versiones 1 y 2", "select count(*) from rma.texto_legal where tipo = 'TERMINOS_CONDICIONES_ENTREGA' and version in (1, 2)", 2),
    ("motivos de ajuste de stock", "select count(*) from rma.motivo_ajuste", 4),
    ("catálogo de modelos cargado", "select count(*) >= 27 from rma.modelo_equipo where activo", True),
    ("cuatro roles", "select count(*) from rma.rol", 4),
    ("integridad sin problemas", "select count(*) from rma.verificar_integridad()", 0),
    ("anon y authenticated sin acceso a rma", "select bool_or(has_schema_privilege(r, 'rma', 'usage')) from unnest(array['anon','authenticated','service_role']) r", False),
)
_DE_CATALOGO = (
    ("17 Categorías", "select count(*) from rma.clase_reparacion", 17),
    ("3 Variantes", "select count(*) from rma.variante_reparacion", 3),
    ("22 Tipos + Variante", "select count(*) from rma.tipo_reparacion where clase_reparacion_id is not null", 22),
    ("433 compatibilidades activas", "select count(*) from rma.compatibilidad_reparacion where activo", 433),
    ("2 compatibilidades generales Multimarca", "select count(*) from rma.tipo_reparacion where compatibilidad_general is not null", 2),
    ("ningún Tipo sin Categoría", "select count(*) from rma.tipo_reparacion where clase_reparacion_id is null and codigo <> 'TR-OTROS'", 0),
)
# Lo que define el negocio desde la aplicacion: se informa, no se exige.
_A_CONFIGURAR = (
    ("usuarios", "select count(*) from rma.usuario"),
    ("Mesas", "select count(*) from rma.mesa_trabajo"),
    ("precios por modelo", "select count(*) from rma.precio_tipo_modelo"),
    ("insumos", "select count(*) from rma.insumo"),
    ("proveedores", "select count(*) from rma.proveedor"),
    ("equivalencias de modelos", "select count(*) from rma.equivalencia_modelo"),
)


def verificar(entorno: ce.Entorno, url: str, *, con_catalogo: bool = False) -> dict:
    ce.verificar_url(entorno, url)
    comprobaciones = _COMPROBACIONES + (_DE_CATALOGO if con_catalogo else ())
    with ce.conexion_lectura(entorno, url) as conexion:
        ce.identificar(conexion, entorno)
        resultados = []
        for nombre, consulta, esperado in comprobaciones:
            valor = conexion.execute(consulta).fetchone()[0]
            resultados.append({"nombre": nombre, "valor": valor, "esperado": esperado, "ok": valor == esperado})
        a_configurar = {n: conexion.execute(c).fetchone()[0] for n, c in _A_CONFIGURAR}
        conexion.rollback()
    return {
        "correcta": all(r["ok"] for r in resultados),
        "comprobaciones": resultados,
        "a_configurar": a_configurar,
    }


# --- Linea de comandos ---------------------------------------------------------


def _argumentos(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="comando", required=True)
    for nombre in ("referencia", "administrador", "verificar"):
        p = sub.add_parser(nombre)
        p.add_argument("--entorno", required=True)
        if nombre == "verificar":
            p.add_argument("--con-catalogo", action="store_true")
        else:
            p.add_argument("--aplicar", action="store_true")
            p.add_argument("--autorizacion", help="Referencia de la autorización explícita.")
        if nombre == "administrador":
            p.add_argument("--nombre", required=True)
            p.add_argument("--usuario-acceso", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _argumentos(argv)
    try:
        if args.entorno not in PERMITIDOS:
            raise ce.Rechazo(
                f"«{args.entorno}» no admite esta herramienta (solo {', '.join(PERMITIDOS)}). No se conectó a nada."
            )
        entorno = ce.entorno_permitido(args.entorno, ce.leer_entornos())
        if getattr(args, "aplicar", False) and not (args.autorizacion or "").strip():
            raise ce.Rechazo("--aplicar exige --autorizacion con la referencia de la autorización explícita.")
        url = ce.url_del_entorno()
        print(f"Entorno: {entorno.nombre}\nDestino: {ce.describir(url)}")
        if args.comando == "referencia":
            print(json.dumps(aplicar_referencia(entorno, url, aplicar=args.aplicar), ensure_ascii=False, indent=2))
            return 0
        if args.comando == "verificar":
            informe = verificar(entorno, url, con_catalogo=args.con_catalogo)
            print(json.dumps(informe, ensure_ascii=False, indent=2))
            return 0 if informe["correcta"] else 1
        auth_url = os.environ.get("RMA_AUTH_SUPABASE_URL", "").strip()
        clave = os.environ.get("RMA_AUTH_SUPABASE_SECRET_KEY", "").strip()
        if not auth_url or not clave:
            raise ce.Rechazo("Faltan RMA_AUTH_SUPABASE_URL o RMA_AUTH_SUPABASE_SECRET_KEY en la sesión.")
        exigir_fuera_del_uat(entorno, auth_url)
        ce.verificar_url(entorno, url)
        with ce.conexion_lectura(entorno, url) as conexion:
            ce.identificar(conexion, entorno)
            usuarios = conexion.execute("select count(*) from rma.usuario").fetchone()[0]
            conexion.rollback()
        if usuarios:
            raise ce.Rechazo(f"La base ya tiene {usuarios} usuarios: no se crea otro con esta herramienta.")
        if not args.aplicar:
            print("Se puede crear el primer Administrador. No se creó nada: falta --aplicar --autorizacion.")
            return 0
        contexto = contexto_de_alta(entorno, url, auth_url=auth_url, clave=SecretStr(clave))
        try:
            codigo, temporal = crear_primer_administrador(
                contexto, nombre=args.nombre, usuario_acceso=args.usuario_acceso
            )
        finally:
            if contexto.cerrar is not None:
                contexto.cerrar()
        print(f"Creado {codigo} (Administración).")
        print(f"Contraseña temporal (se muestra UNA sola vez; cambio obligatorio al ingresar): {temporal}")
        return 0
    except ce.Rechazo as error:
        print(f"RECHAZADO: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
