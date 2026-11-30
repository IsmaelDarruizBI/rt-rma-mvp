# ruff: noqa: E501  (mensajes largos)
"""Ensayo LOCAL de la inicializacion de produccion desde una base vacia
(docs/DESPLIEGUE_PRODUCCION.md).

Crea ``rma_ensayo_produccion`` en el PostgreSQL local, aplica las
migraciones, las cargas de referencia, el primer Administrador y el
catalogo con las mismas herramientas que produccion, arranca la API con la
configuracion de produccion y recorre una Orden. El backend entra con un rol
miembro de ``rma_backend`` (como ``rma_api``). Al terminar borra la base y
el rol.

    app/backend/.venv/Scripts/python supabase/scripts/produccion/ensayar_produccion.py [--informe ARCHIVO]

Simulado, y por lo tanto NO verificado: Supabase Auth (cuentas y tokens de
prueba), las planillas de Gestion RT (CSV ficticios), Cloud Run, Vercel, el
bucket de fotos (carpeta local) y el navegador. Solo se conecta a
127.0.0.1: no toca el UAT ni Gestion RT.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit

RAIZ = Path(__file__).resolve().parents[3]
BACKEND = RAIZ / "app" / "backend"
sys.path.insert(0, str(BACKEND))

BASE = "rma_ensayo_produccion"
ROL = "rma_ensayo_prod_api"
ADMIN_URL = "postgresql://postgres@127.0.0.1:54329/postgres"
PUERTO_API = 8765

resultados: list[dict] = []


def anotar(paso: str, comprobacion: str, ok: bool, detalle: str = "") -> bool:
    resultados.append({"paso": paso, "comprobacion": comprobacion, "ok": bool(ok), "detalle": str(detalle)[:400]})
    print(f"  {'OK   ' if ok else 'FALLA'} [{paso}] {comprobacion}" + ("" if ok else f" — {str(detalle)[:400]}"), flush=True)
    return bool(ok)


def _estado(url: str, ruta: str) -> int:
    try:
        with urllib.request.urlopen(url + ruta, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as error:
        return error.code


def arranque_real(url_api_db: str, carpeta: Path) -> None:
    """Un proceso uvicorn de verdad, con las variables de produccion."""
    from tests.fixtures import cuentas_simuladas as sim

    entorno = {k: v for k, v in os.environ.items() if not k.startswith("RMA_")}
    entorno |= {
        "RMA_PERSISTENCIA": "postgres",
        "RMA_DATABASE_URL": url_api_db,
        "RMA_AUTH_MODO": "supabase",
        "RMA_AUTH_SUPABASE_URL": sim.PROYECTO,
        "RMA_AUTH_SUPABASE_SECRET_KEY": "clave-ficticia-de-ensayo",
        "RMA_ENTORNO": "produccion",
        "RMA_CORS_ALLOW_ORIGINS": '["https://produccion.example.invalid"]',
        "RMA_FOTOS_DIR": str(carpeta / "fotos"),
    }
    comando = [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PUERTO_API), "--host", "127.0.0.1"]
    api = f"http://127.0.0.1:{PUERTO_API}"
    with (carpeta / "uvicorn.log").open("w", encoding="utf-8") as log:
        proceso = subprocess.Popen(comando, cwd=BACKEND, env=entorno, stdout=log, stderr=subprocess.STDOUT)
        try:
            arriba = False
            for _ in range(60):
                if proceso.poll() is not None:
                    break
                try:
                    arriba = _estado(api, "/health") == 200
                    break
                except OSError:
                    time.sleep(0.5)
            anotar("arranque", "el backend arranca con la configuracion de produccion y /health da 200", arriba, (carpeta / "uvicorn.log").read_text(encoding="utf-8")[-400:])
            if arriba:
                anotar("arranque", "401 sin token", _estado(api, "/api/me") == 401 and _estado(api, "/api/orders") == 401)
                anotar("arranque", "/docs, /redoc y /openapi.json no se publican", all(_estado(api, r) == 404 for r in ("/docs", "/redoc", "/openapi.json")))
        finally:
            proceso.terminate()
            proceso.wait(timeout=30)
    for nombre, cambio in (
        ("con la temporal fija de UAT no arranca", {"RMA_CONTRASENA_TEMPORAL_FIJA": "true"}),
        ("en modo demo con base remota habilitada no arranca", {"RMA_AUTH_MODO": "demo", "RMA_DB_REMOTO_HABILITADO": "true"}),
    ):
        r = subprocess.run([sys.executable, "-c", "import app.main"], cwd=BACKEND, env=entorno | cambio, capture_output=True, text=True, timeout=60)
        anotar("arranque", nombre, r.returncode != 0 and "ConfiguracionAutenticacionError" in r.stderr, r.stderr[-300:])


def recorrido(url_api_db: str, carpeta: Path, cuentas, admin: tuple[str, str]) -> None:
    """La API completa con las cuentas simuladas, desde el primer ingreso."""
    from fastapi.testclient import TestClient

    from app.core.config import Settings
    from app.main import create_app
    from tests.fixtures import catalogo_ventas, productos_rt
    from tests.fixtures import cuentas_simuladas as sim

    ventas = catalogo_ventas.escribir_csv(carpeta / "ventas.csv")
    productos = productos_rt.escribir_csv(carpeta / "producto.csv")
    tipos_rt = productos_rt.escribir_tipos(carpeta / "tipo_producto.csv")
    settings = Settings(
        _env_file=None,
        persistencia="postgres",
        database_url=url_api_db,
        data_dir=carpeta / "datos",
        auth_modo="supabase",
        auth_supabase_url=sim.PROYECTO,
        entorno="produccion",
        catalogo_origen="archivo",
        catalogo_archivo=ventas,
        productos_rt_origen="archivo",
        productos_rt_archivo=productos,
        productos_rt_tipos_archivo=tipos_rt,
        fotos_dir=carpeta / "fotos",
    )
    app = create_app(settings)
    app.state.contexto = replace(app.state.contexto, cuentas=cuentas)
    app.state.autenticacion = sim.autenticacion()

    with TestClient(app) as c:

        def pedir(sesion, metodo, ruta, **kw):
            return c.request(metodo, ruta, headers={"Authorization": f"Bearer {sesion['token']}"}, **kw)

        def ok(r):
            assert r.status_code < 300, f"{r.request.method} {r.request.url.path} → {r.status_code}: {r.text[:300]}"
            return r.json()

        def primer_ingreso(usuario: str, temporal: str) -> dict:
            identidad = sim.identidad(usuario)
            token = cuentas.iniciar_sesion(identidad, temporal)
            s = {"token": token}
            r = pedir(s, "GET", "/api/orders")
            anotar("auth", f"{usuario}: con la temporal solo puede cambiarla (403)", r.status_code == 403 and "CAMBIO_CONTRASENA_REQUERIDO" in r.text, r.text)
            nueva = "Clave-" + secrets.token_urlsafe(12) + "7"
            ok(pedir(s, "POST", "/api/me/password", json={"actual": temporal, "nueva": nueva, "confirmacion": nueva}))
            s = {"token": cuentas.iniciar_sesion(identidad, nueva)}
            s["id"] = ok(pedir(s, "GET", "/api/me"))["id"]
            return s

        administracion = primer_ingreso("admin.ensayo", admin[1])
        anotar("auth", "el primer Administrador entra con su contrasena personal", administracion["id"] == admin[0], administracion["id"])

        sesiones = {"ADMINISTRADOR": administracion}
        for rol, usuario in (("RECEPCION", "recepcion.ensayo"), ("COORDINADOR_RMA", "coordinacion.ensayo"), ("TECNICO", "tecnico.ensayo")):
            alta = ok(pedir(administracion, "POST", "/api/admin/users", json={"usuario_id": administracion["id"], "nombre": f"Ensayo {rol}", "usuario_acceso": usuario, "roles": [rol]}))
            temporal = alta["contrasena_temporal"]
            anotar("usuarios", f"Administracion crea {rol} con temporal aleatoria", temporal["tipo"] == "ALEATORIA" and len(temporal["valor"]) >= 16 and temporal["valor"] != "123456", temporal["tipo"])
            sesiones[rol] = primer_ingreso(usuario, temporal["valor"])
        recepcion, coordinacion, tecnico = (sesiones[r] for r in ("RECEPCION", "COORDINADOR_RMA", "TECNICO"))
        r = pedir(recepcion, "POST", "/api/admin/users", json={"usuario_id": recepcion["id"], "nombre": "x", "usuario_acceso": "otro", "roles": ["ADMINISTRADOR"]})
        anotar("usuarios", "Recepcion no puede crear usuarios (403)", r.status_code == 403, r.status_code)

        # Origenes de Gestion RT (archivos ficticios, solo lectura).
        huellas = {p: p.read_bytes() for p in (ventas, productos, tipos_rt)}
        s = ok(pedir(administracion, "POST", "/api/catalogs/equipment/sync", params={"usuario_id": administracion["id"]}))
        anotar("origenes", "sincronizacion inicial de Ventas EXITOSA", s.get("resultado") == "EXITOSA", s)
        s = ok(pedir(administracion, "POST", "/api/rt-products/sync", params={"usuario_id": administracion["id"]}))
        anotar("origenes", "sincronizacion inicial de Productos RT EXITOSA", s.get("resultado") == "EXITOSA", s)
        anotar("origenes", "los archivos de origen no cambian", all(p.read_bytes() == h for p, h in huellas.items()))
        anotar("origenes", "la sincronizacion no crea Ordenes", ok(pedir(recepcion, "GET", "/api/orders")) in ([], {"items": []}))

        # Mesa y compatibilidades de la Mesa (se configuran en produccion).
        tipos = ok(pedir(recepcion, "GET", "/api/catalogs/repair-types"))
        anotar("catalogo", "22 Tipos + Variante ofrecidos y ninguno heredado", len(tipos) == 22 and all(t.get("clase_id") for t in tipos), len(tipos))
        mesa = ok(pedir(administracion, "POST", "/api/admin/stations", json={"usuario_id": administracion["id"], "nombre": "Mesa ficticia de ensayo"}))
        mesa_id = mesa.get("id") or mesa.get("codigo")
        ok(pedir(administracion, "PUT", f"/api/admin/stations/{mesa_id}/repair-types", json={"usuario_id": administracion["id"], "tipos": [t["id"] for t in tipos]}))
        anotar("mesas", "Administracion crea una Mesa y le habilita los Tipos", True)

        # Orden de Cliente Externo, iPhone 14 (MOD-0014).
        modelos = ok(pedir(recepcion, "GET", "/api/catalogs/device-models"))
        lista = modelos["modelos"] if isinstance(modelos, dict) else modelos
        anotar("orden", "el selector ofrece el modelo tecnico MOD-0014", any(m.get("id", m.get("codigo")) == "MOD-0014" for m in lista), str(lista[:2]))
        orden = ok(pedir(recepcion, "POST", "/api/orders", json={
            "usuario_id": recepcion["id"],
            "cliente": {"nombre_apellido": "Cliente Ficticio Ensayo", "telefono": "341-0000001"},
            "equipo": {"modelo_tecnico_id": "MOD-0014", "falla_reportada": "Ensayo (ficticia)."},
            "recepcion": {"observaciones": "Ensayo (ficticia).", "observaciones_unificadas": True, "funcionalidades_verificadas": True},
        }))
        oid = orden["id"]
        orden = ok(pedir(recepcion, "POST", f"/api/orders/{oid}/reception/intake", json={"usuario_id": recepcion["id"]}))
        anotar("orden", "primera Orden OR-000001 con modelo tecnico identificado", oid == "OR-000001" and orden["equipo"].get("modelo_tecnico_id") == "MOD-0014", f"{oid} {orden['equipo']}")

        ofrecidos = [t for t in tipos if "MOD-0014" in (t.get("modelos_compatibles") or [])]
        variantes = {t["variante_id"] for t in ofrecidos if t["clase_id"] == "CR-001"}
        anotar("orden", "ofrece los Tipos compatibles (bateria Apple y Apple-express, sin Multimarca)", variantes == {"APPLE", "APPLE_EXPRESS"}, variantes)
        de = {(t["clase_id"], t["variante_id"]): t["id"] for t in tipos}
        r = pedir(recepcion, "POST", f"/api/orders/{oid}/details", json={"usuario_id": recepcion["id"], "tipo_reparacion_id": de["CR-001", "MULTIMARCA"]})
        anotar("orden", "rechaza un Tipo incompatible", r.status_code == 409 and "TRABAJO_INCOMPATIBLE" in r.text, r.text)
        orden = ok(pedir(recepcion, "POST", f"/api/orders/{oid}/details", json={"usuario_id": recepcion["id"], "tipo_reparacion_id": de["CR-001", "APPLE"]}))
        (detalle,) = orden["reparaciones_detail"]
        anotar("orden", "sin precios cargados, el trabajo nace con precio pendiente", detalle.get("origen_precio") == "PENDIENTE", detalle.get("origen_precio"))
        r = pedir(recepcion, "POST", f"/api/orders/{oid}/details", json={"usuario_id": recepcion["id"], "tipo_reparacion_id": "TR-OTROS", "descripcion": "Trabajo ficticio", "precio": "1000"})
        anotar("orden", "se puede agregar «Otros — Reparacion no tipificada»", r.status_code < 300, f"{r.status_code} {r.text}")

        r = pedir(recepcion, "POST", f"/api/orders/{oid}/checkin", json={"usuario_id": recepcion["id"], "realizado": True, "observaciones": "Ensayo"})
        anotar("orden", "Recepcion registra el Check-in", r.status_code < 300, f"{r.status_code} {r.text}")

        ok(pedir(coordinacion, "POST", f"/api/orders/{oid}/details/{detalle['id']}/price", json={"usuario_id": coordinacion["id"], "precio": "50000", "motivo": "Ensayo (precio ficticio)"}))
        orden = ok(pedir(recepcion, "POST", f"/api/orders/{oid}/documents/intake-receipt", json={"usuario_id": recepcion["id"], "canal": "PRESENCIAL"}))
        anotar("orden", "finaliza la definicion con el comprobante y queda en cola", orden["estado_workflow"] == "EN_COLA", f"{orden['estado_workflow']} {orden.get('situacion')}")
        r = pedir(tecnico, "POST", f"/api/orders/{oid}/take", json={"usuario_id": tecnico["id"], "estacion_id": mesa_id})
        anotar("orden", "el Tecnico la toma en la Mesa", r.status_code < 300, f"{r.status_code} {r.text}")
        r = pedir(recepcion, "GET", f"/api/orders/{oid}/finances")
        anotar("orden", "sus finanzas se leen", r.status_code == 200, r.text)


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--informe", type=Path)
    parser.add_argument("--url-admin", default=ADMIN_URL)
    args = parser.parse_args()

    import psycopg
    from psycopg import sql

    from scripts import carga_entorno as ce
    from scripts import catalogo_reparaciones as catalogo
    from scripts import inicializacion_produccion as produccion
    from tests.fixtures import cuentas_simuladas as sim
    from tests.postgres.base_local import (
        ROLES_SUPABASE,
        url_admin_local,
        url_de_base,
    )

    admin_url = url_admin_local(args.url_admin)
    partes = urlsplit(admin_url)
    with psycopg.connect(admin_url, autocommit=True) as cx:
        if cx.execute("select 1 from pg_database where datname = %s", (BASE,)).fetchone():
            sys.exit(f"Ya existe «{BASE}»: revisarla y borrarla a mano antes de repetir el ensayo.")
        if cx.execute("select 1 from pg_roles where rolname = %s", (ROL,)).fetchone():
            sys.exit(f"Ya existe el rol «{ROL}»: revisarlo y borrarlo a mano.")
        for rol in ROLES_SUPABASE:
            if not cx.execute("select 1 from pg_roles where rolname = %s", (rol,)).fetchone():
                cx.execute(sql.SQL("create role {} nologin").format(sql.Identifier(rol)))
        cx.execute(sql.SQL("create database {}").format(sql.Identifier(BASE)))

    url = url_de_base(admin_url, BASE)
    url_api = f"postgresql://{ROL}@{partes.hostname}:{partes.port}/{BASE}"
    entorno = ce.Entorno(
        nombre="ensayo-produccion", descripcion="Base local descartable.", host=partes.hostname,
        puerto=partes.port, base=BASE, usuario_db=None, rol_servidor=None, remoto=False,
        exige_respaldo=False, exige_usuario_vinculado=True,
    )
    try:
        with tempfile.TemporaryDirectory(prefix="rma-ensayo-prod-") as temporal_dir:
            carpeta = Path(temporal_dir)
            migraciones = sorted((RAIZ / "supabase" / "migrations").glob("*.sql"))
            with psycopg.connect(url, autocommit=True) as cx:
                for archivo in migraciones:
                    # Cada archivo en su transaccion, como ``db push``.
                    with cx.transaction():
                        cx.execute(archivo.read_text(encoding="utf-8"))
                tablas = cx.execute("select count(*) from information_schema.tables where table_schema = 'rma' and table_type = 'BASE TABLE'").fetchone()[0]
            anotar("esquema", f"{len(migraciones)} migraciones desde cero sobre una base vacia ({tablas} tablas)", True)
            with psycopg.connect(admin_url, autocommit=True) as cx:
                cx.execute(sql.SQL("create role {} login in role rma_backend").format(sql.Identifier(ROL)))

            previa = produccion.aplicar_referencia(entorno, url)
            anotar("referencia", "la vista previa no escribe", not previa["aplicado"] and produccion.aplicar_referencia(entorno, url)["antes"] == previa["antes"], previa)
            produccion.aplicar_referencia(entorno, url, aplicar=True)
            repetida = produccion.aplicar_referencia(entorno, url, aplicar=True)
            anotar("referencia", "aplicada y repetida sin cambios", repetida["antes"] == repetida["despues"], repetida)

            antes = produccion.verificar(entorno, url)
            faltan = [c["nombre"] for c in antes["comprobaciones"] if not c["ok"]]
            anotar("referencia", "antes del alta solo falta el Administrador", faltan == ["un Administrador activo con acceso"], faltan)

            cuentas = sim.CuentasSimuladas()
            contexto = produccion.contexto_de_alta(entorno, url_api, auth_url=sim.PROYECTO, clave=__import__("pydantic").SecretStr("ficticia"))
            contexto = replace(contexto, cuentas=cuentas)
            try:
                admin = produccion.crear_primer_administrador(contexto, nombre="Administracion Ensayo", usuario_acceso="admin.ensayo")
                anotar("administrador", "primer Administrador con temporal aleatoria de 16 o mas", len(admin[1]) >= 16 and admin[1] != "123456", admin[0])
                try:
                    produccion.crear_primer_administrador(contexto, nombre="Otro", usuario_acceso="otro.admin")
                    anotar("administrador", "un segundo «primer Administrador» se rechaza", False)
                except ce.Rechazo:
                    anotar("administrador", "un segundo «primer Administrador» se rechaza sin crear la cuenta", len(cuentas.cuentas) == 1)
            finally:
                contexto.cerrar()

            archivos = catalogo.leer()
            previa = ce.cargar_base(entorno, url_api, archivos=archivos, usuario=admin[0])
            aplicada = ce.cargar_base(entorno, url_api, archivos=archivos, usuario=admin[0], aplicar=True, huella=previa["huella_vista_previa"], autorizacion="ensayo local")
            anotar("catalogo", "carga del catalogo aprobado sin vinculos, verificada", aplicada["verificacion"]["correcta"], aplicada["verificacion"])
            otra = ce.cargar_base(entorno, url_api, archivos=archivos, usuario=admin[0])
            otra = ce.cargar_base(entorno, url_api, archivos=archivos, usuario=admin[0], aplicar=True, huella=otra["huella_vista_previa"], autorizacion="ensayo local")
            anotar("catalogo", "repetida, sin cambios", not otra["carga"]["aplicada"], otra["carga"])

            informe = produccion.verificar(entorno, url, con_catalogo=True)
            anotar("verificacion", "entorno inicializado: todas las comprobaciones", informe["correcta"], [c for c in informe["comprobaciones"] if not c["ok"]])

            arranque_real(url_api, carpeta)
            try:
                recorrido(url_api, carpeta, cuentas, admin)
            except Exception as error:  # el ensayo informa y limpia
                anotar("recorrido", "el recorrido termina sin errores", False, repr(error))
            with psycopg.connect(url, autocommit=True) as cx:
                anotar("verificacion", "integridad sin problemas despues del recorrido", cx.execute("select count(*) from rma.verificar_integridad()").fetchone()[0] == 0)
    finally:
        with psycopg.connect(admin_url, autocommit=True) as cx:
            cx.execute(sql.SQL("drop database if exists {} with (force)").format(sql.Identifier(BASE)))
            cx.execute(sql.SQL("drop role if exists {}").format(sql.Identifier(ROL)))

    fallas = [x for x in resultados if not x["ok"]]
    print(f"\nRESULTADO: {'OK' if not fallas else f'{len(fallas)} FALLAS'} ({len(resultados)} comprobaciones)")
    if args.informe:
        args.informe.write_text(json.dumps(resultados, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
