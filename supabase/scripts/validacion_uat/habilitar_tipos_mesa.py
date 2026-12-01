# ruff: noqa: E501  (mensajes largos)
"""Habilita todos los Tipos de reparación activos en la Mesa de trabajo
activa, por la API administrativa y con la sesión de quien lo ejecuta
(auditado en ``cambio_configuracion`` con su usuario).

    $env:SUPABASE_PUBLISHABLE_KEY = "sb_publishable_…"   # la clave publicable
    app/backend/.venv/Scripts/python supabase/scripts/validacion_uat/habilitar_tipos_mesa.py \\
        --backend https://rt-rma-uat-api-nszqooxxla-rj.a.run.app \\
        --supabase-url https://pcdnmhzwhzymznojndrn.supabase.co \\
        --usuario <usuario de acceso> --esperados 22 --informe mesa.json [--aplicar]

- Sin ``--aplicar`` solo informa (no escribe): la Mesa, sus Tipos
  habilitados y los que faltan.
- Exige exactamente UNA Mesa activa y la cantidad de Tipos activos
  esperada (``TR-OTROS`` no se habilita: no restringe Mesas). Si no, no
  hace nada.
- Conserva lo que la Mesa ya tenía habilitado y no toca otras Mesas ni
  los Tipos.
- Después de aplicar verifica: la Mesa con todos los Tipos activos, sin
  duplicados, y el resto del catálogo igual que antes.
- El informe guarda el estado inicial y el final (sin tokens ni
  contraseñas). La contraseña se pide sin eco.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

DOMINIO = "usuarios.rma.invalid"
SIN_MESA = "TR-OTROS"


def pedir(url: str, token: str | None = None, cuerpo=None, metodo: str | None = None, apikey: str | None = None):
    encabezados = {"Content-Type": "application/json"}
    if token:
        encabezados["Authorization"] = f"Bearer {token}"
    if apikey:
        encabezados["apikey"] = apikey
    pedido = urllib.request.Request(
        url,
        data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
        method=metodo or ("POST" if cuerpo is not None else "GET"),
        headers=encabezados,
    )
    try:
        with urllib.request.urlopen(pedido, timeout=60) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except ValueError:
            return e.code, None


def foto(catalogo: dict) -> dict:
    """Lo que no tiene que cambiar, salvo los Tipos de la Mesa elegida."""
    return {
        "tipos": sorted((t["id"], json.dumps(t, sort_keys=True)) for t in catalogo["tipos"]),
        "mesas": sorted((m["id"], json.dumps({k: v for k, v in m.items() if k != "tipos"}, sort_keys=True)) for m in catalogo["mesas"]),
        "habilitados": {m["id"]: m["tipos"] for m in catalogo["mesas"]},
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--backend", required=True)
    p.add_argument("--supabase-url", required=True)
    p.add_argument("--usuario", default="administracion", help="usuario de acceso (sin el dominio)")
    p.add_argument("--esperados", type=int, required=True, help="Tipos activos esperados (sin TR-OTROS)")
    p.add_argument("--informe", required=True)
    p.add_argument("--aplicar", action="store_true")
    p.add_argument("--sin-autenticacion", metavar="USUARIO_ID", help="solo para un backend local en modo demo")
    a = p.parse_args()
    backend = a.backend.rstrip("/")
    if a.sin_autenticacion:
        if not backend.startswith(("http://127.0.0.1", "http://localhost")):
            print("--sin-autenticacion es solo para un backend local.")
            return 2
        return ejecutar(a, backend, None, a.sin_autenticacion)
    publicable = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
    if not publicable.startswith("sb_publishable_"):
        print("Falta SUPABASE_PUBLISHABLE_KEY (la clave publicable del proyecto).")
        return 2
    clave = getpass.getpass(f"Contraseña de '{a.usuario}' (no se muestra): ")
    estado, datos = pedir(
        a.supabase_url.rstrip("/") + "/auth/v1/token?grant_type=password",
        cuerpo={"email": f"{a.usuario}@{DOMINIO}", "password": clave},
        apikey=publicable,
    )
    del clave
    token = (datos or {}).get("access_token") if estado == 200 else None
    if not token:
        print(f"No se pudo iniciar sesión (HTTP {estado}).")
        return 1
    estado, yo = pedir(backend + "/api/me", token)
    if estado != 200:
        print(f"/api/me respondió {estado}.")
        return 1
    return ejecutar(a, backend, token, yo["id"])


def ejecutar(a, backend: str, token: str | None, usuario_id: str) -> int:
    estado, antes = pedir(backend + "/api/admin/catalog", token)
    if estado != 200:
        print(f"/api/admin/catalog respondió {estado}: ¿la cuenta es de Administración?")
        return 1
    activas = [m for m in antes["mesas"] if m.get("activa", True)]
    tipos = sorted(t["id"] for t in antes["tipos"] if t.get("activo", True) and t["id"] != SIN_MESA)
    informe = {
        "momento": datetime.now(timezone.utc).isoformat(),
        "usuario": usuario_id,
        "backend": backend,
        "estado_inicial": {m["id"]: {"nombre": m["nombre"], "activa": m.get("activa", True), "tipos": m["tipos"]} for m in antes["mesas"]},
        "tipos_activos": tipos,
    }
    print(f"Sesión: {usuario_id}. Mesas: {len(antes['mesas'])} (activas: {len(activas)}). Tipos activos sin {SIN_MESA}: {len(tipos)}.")
    if len(activas) != 1:
        print("Tiene que haber exactamente una Mesa activa: no se hace nada.")
        return 2
    if len(tipos) != a.esperados:
        print(f"Se esperaban {a.esperados} Tipos activos y hay {len(tipos)}: no se hace nada.")
        return 2
    mesa = activas[0]
    faltan = sorted(set(tipos) - set(mesa["tipos"]))
    print(f"Mesa {mesa['id']} «{mesa['nombre']}»: {len(mesa['tipos'])} habilitados, faltan {len(faltan)}.")
    informe.update(mesa=mesa["id"], faltan=faltan, aplicado=False)
    if not a.aplicar or not faltan:
        informe["resultado"] = "VISTA_PREVIA" if not a.aplicar else "SIN_CAMBIOS"
        open(a.informe, "w", encoding="utf-8").write(json.dumps(informe, ensure_ascii=False, indent=1))
        print("Sin --aplicar: no se escribió nada." if not a.aplicar else "Nada que habilitar.")
        return 0

    nuevos = sorted(set(mesa["tipos"]) | set(tipos))
    estado, cambio = pedir(f"{backend}/api/admin/stations/{mesa['id']}/repair-types", token, {"usuario_id": usuario_id, "tipos": nuevos}, metodo="PUT")
    informe["respuesta"] = {"http": estado, "cambio": cambio}
    estado_final, despues = pedir(backend + "/api/admin/catalog", token)
    final = next(m for m in despues["mesas"] if m["id"] == mesa["id"]) if estado_final == 200 else {"tipos": []}
    f0, f1 = foto(antes), foto(despues) if estado_final == 200 else None
    controles = {
        "PUT 200": estado == 200,
        f"la Mesa con los {len(tipos)} Tipos activos": set(tipos) <= set(final["tipos"]),
        "sin duplicados": len(final["tipos"]) == len(set(final["tipos"])),
        "conserva lo que ya tenía": set(mesa["tipos"]) <= set(final["tipos"]),
        "sin Tipos extra": set(final["tipos"]) == set(nuevos),
        "Tipos sin cambios": f1 is not None and f0["tipos"] == f1["tipos"],
        "Mesas sin cambios (salvo sus Tipos)": f1 is not None and f0["mesas"] == f1["mesas"],
        "otras Mesas con los mismos Tipos": f1 is not None and all(f0["habilitados"][k] == f1["habilitados"].get(k) for k in f0["habilitados"] if k != mesa["id"]),
    }
    informe.update(aplicado=estado == 200, estado_final={m["id"]: m["tipos"] for m in despues.get("mesas", [])}, controles=controles)
    informe["resultado"] = "CORRECTO" if all(controles.values()) else "REVISAR"
    open(a.informe, "w", encoding="utf-8").write(json.dumps(informe, ensure_ascii=False, indent=1))
    for nombre, ok in controles.items():
        print(f"  {'OK   ' if ok else 'FALLA'} {nombre}")
    print(f"RESULTADO: {informe['resultado']} — Mesa {mesa['id']} con {len(final['tipos'])} Tipos. Informe: {a.informe}")
    return 0 if informe["resultado"] == "CORRECTO" else 1


if __name__ == "__main__":
    sys.exit(main())
