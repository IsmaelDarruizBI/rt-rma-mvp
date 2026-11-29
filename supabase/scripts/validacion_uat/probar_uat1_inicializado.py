# ruff: noqa: E501  (mensajes largos)
"""Humo de UAT 1 después de la inicialización limpia (DEC-AJ-44 a 48).

Reemplaza, para después de inicializar, a los E2E que usan TR-001 y TR-002
(V1.4, UX e integral): esos se corren ANTES de inicializar (DESPLIEGUE_UAT.md,
sección 13, paso 9). Este no depende de códigos TR fijos: resuelve las
combinaciones por Categoría y Variante, y los modelos por marca y nombre.

Sin ``--escribir`` es de solo lectura:

- sesión de las cuatro cuentas, ``/api/me`` sin cambio obligatorio;
- catálogo: 17 Categorías, 22 combinaciones con Categoría, 433
  compatibilidades activas, Diagnóstico y Limpieza · Multimarca con la
  compatibilidad general, y ningún Tipo sin Categoría salvo TR-OTROS;
- Órdenes: exactamente las declaradas (``--ordenes-previas``; por defecto,
  ninguna);
- permisos: Configuración → Usuarios responde a Administración y 403 a los
  demás roles; sin token, 401.

Con ``--escribir`` (autorización aparte: crea datos ficticios que quedan en
el UAT) Recepción crea dos Órdenes de Cliente Externo con datos ficticios:

- un iPhone 13: Batería · Apple sí, Diagnóstico · Multimarca no;
- un Motorola sin modelo técnico: Diagnóstico · Multimarca sí y Diagnóstico ·
  Apple no;
- y registra el Check-in del iPhone.

    $env:SUPABASE_PUBLISHABLE_KEY = "<clave publicable de São Paulo>"
    app/backend/.venv/Scripts/python supabase/scripts/validacion_uat/probar_uat1_inicializado.py [--escribir] [--informe humo.json]

Local, contra una API en modo demo: ``--api http://127.0.0.1:PUERTO --sin-autenticacion``.
Las contraseñas se piden sin eco; nunca se guardan ni se muestran.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx  # noqa: E402
import probar_macro_v14 as base  # noqa: E402
from probar_macro_v14 import f  # noqa: E402

anotar = base.anotar
CLIENTE = {"nombre_apellido": "Cliente Ficticio Humo UAT1", "telefono": "000-0000"}
creadas: list[str] = []


def _combinaciones(c) -> dict[tuple[str, str], dict]:
    return {
        (t["clase_id"], t["variante_id"]): t
        for t in f.ok(c.get("/api/catalogs/repair-types"))
        if t.get("clase_id")
    }


def catalogo(c) -> dict[tuple[str, str], dict]:
    tipos = f.ok(c.get("/api/catalogs/repair-types"))
    sueltos = sorted(t["id"] for t in tipos if not t.get("clase_id") and t["id"] != "TR-OTROS")
    anotar("1", "ningún Tipo sin Categoría (salvo TR-OTROS)", sueltos == [], str(sueltos))
    combinaciones = _combinaciones(c)
    anotar("1", "22 combinaciones con Categoría", len(combinaciones) == 22, str(len(combinaciones)))
    with c.como(f.ADMINISTRADOR):
        vista = f.ok(c.get("/api/admin/repair-catalog"))
    activas = [x for x in vista["compatibilidades"] if x.get("activo", True)]
    anotar("1", "17 Categorías", len(vista["clases"]) == 17, str(len(vista["clases"])))
    anotar("1", "433 compatibilidades activas", len(activas) == 433, str(len(activas)))
    generales = {
        clave for clave, t in combinaciones.items() if t.get("compatibilidad_general") == "MARCAS_NO_APPLE"
    }
    anotar(
        "1",
        "Diagnóstico y Limpieza · Multimarca, con la compatibilidad general",
        generales == {("CR-016", "MULTIMARCA"), ("CR-017", "MULTIMARCA")},
        str(sorted(generales)),
    )
    return combinaciones


def permisos(c, api: str, autenticado: bool) -> None:
    for usuario in (f.RECEPCION, f.TECNICO, f.COORDINADOR, f.ADMINISTRADOR):
        with c.como(usuario):
            if autenticado:
                yo = f.ok(c.get("/api/me"))
                anotar("2", f"{usuario}: sin cambio obligatorio", yo.get("debe_cambiar_contrasena") is False, str(yo.get("debe_cambiar_contrasena")))
            r = c.get("/api/admin/users")
        if usuario == f.ADMINISTRADOR:
            anotar("2", "Administración ve Configuración → Usuarios", r.status_code == 200, f"HTTP {r.status_code}")
        elif autenticado:
            anotar("2", f"{usuario}: Usuarios responde 403", r.status_code == 403, f"HTTP {r.status_code}")
    if autenticado:
        sin_token = httpx.post(f"{api}/api/admin/users", json={}, timeout=60)
        anotar("2", "alta de usuario sin token: 401", sin_token.status_code == 401, f"HTTP {sin_token.status_code}")


def ordenes_nuevas(c, combinaciones) -> None:
    modelos = f.ok(c.get("/api/catalogs/device-models"))
    iphone = next(
        (m for m in modelos if m["marca"] == "Apple" and m["modelo"] == "iPhone 13" and not m.get("variante")),
        None,
    )
    if not anotar("3", "modelo técnico Apple iPhone 13", iphone is not None):
        return

    def orden(**equipo) -> str:
        r = c.post(
            "/api/orders",
            json={
                "usuario_id": f.RECEPCION,
                "cliente": CLIENTE,
                "equipo": {"falla_reportada": "Humo UAT1: no enciende.", **equipo},
            },
        )
        anotar("3", f"Orden de Cliente Externo ({equipo.get('marca')})", r.status_code < 300, r.text[:200])
        codigo = r.json().get("id", "") if r.status_code < 300 else ""
        if codigo:
            creadas.append(codigo)
        return codigo

    def trabajo(orden_id: str, clave: tuple[str, str]) -> int:
        return c.post(
            f"/api/orders/{orden_id}/details",
            json={"usuario_id": f.RECEPCION, "tipo_reparacion_id": combinaciones[clave]["id"]},
        ).status_code

    apple = orden(marca="Apple", modelo="iPhone 13", modelo_tecnico_id=iphone["id"])
    if apple:
        anotar(
            "3",
            "iPhone 13: Batería · Apple sí, Diagnóstico · Multimarca no",
            trabajo(apple, ("CR-001", "APPLE")) == 200 and trabajo(apple, ("CR-016", "MULTIMARCA")) == 409,
        )
        checkin = c.post(
            f"/api/orders/{apple}/checkin",
            json={"usuario_id": f.RECEPCION, "realizado": True, "observaciones": "Humo UAT1."},
        )
        anotar("3", "Check-in registrado", checkin.status_code == 200, checkin.text[:200])
    otro = orden(marca="Motorola", modelo="Moto Humo UAT1")
    if otro:
        anotar(
            "3",
            "Motorola sin modelo: Diagnóstico · Multimarca sí, Diagnóstico · Apple no",
            trabajo(otro, ("CR-016", "MULTIMARCA")) == 200 and trabajo(otro, ("CR-016", "APPLE")) == 409,
        )


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--api", default=base.API_UAT)
    p.add_argument("--supabase-url", default=base.SUPABASE_UAT)
    p.add_argument("--sin-autenticacion", action="store_true", help="API local en modo demo")
    p.add_argument("--escribir", action="store_true", help="crea dos Órdenes ficticias (autorización aparte)")
    base.agregar_ordenes_previas(p)
    p.add_argument("--informe", help="JSON con los resultados (sin tokens ni contraseñas)")
    a = p.parse_args()
    api = a.api.rstrip("/")
    local = api.startswith(("http://127.0.0.1", "http://localhost"))
    if a.sin_autenticacion != local or (not local and (api != base.API_UAT or a.supabase_url.rstrip("/") != base.SUPABASE_UAT)):
        print("Destino no permitido: la API pública del UAT con São Paulo, o una API local con --sin-autenticacion.")
        return 2
    tokens = None
    if not a.sin_autenticacion:
        publicable = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")
        if not publicable.startswith("sb_publishable_"):
            print("Falta SUPABASE_PUBLISHABLE_KEY (la clave publicable de São Paulo).")
            return 2
        tokens = base.iniciar_sesiones(a.supabase_url.rstrip("/"), publicable, api)
        if tokens is None:
            return _fin(a, 1)
    c = base.ClienteApi(api, tokens)
    try:
        print("\nPrecondiciones:")
        if not base.ordenes_previas_coinciden(c, a.ordenes_previas):
            return _fin(a, 1)
        print("\n1. Catálogo:")
        combinaciones = catalogo(c)
        print("\n2. Permisos:")
        permisos(c, api, tokens is not None)
        if a.escribir:
            print("\n3. Órdenes nuevas:")
            ordenes_nuevas(c, combinaciones)
    finally:
        c.cerrar()
        if tokens:
            tokens.clear()
    print(f"\nÓrdenes creadas: {', '.join(creadas) or 'ninguna'}")
    return _fin(a, 0)


def _fin(a, codigo: int) -> int:
    fallas = [x for x in base.resultados if not x["ok"]]
    print(f"\nRESULTADO: {'OK' if not fallas else f'{len(fallas)} FALLAS'} ({len(base.resultados)} comprobaciones)")
    if a.informe:
        Path(a.informe).write_text(
            json.dumps({"api": a.api, "comprobaciones": base.resultados, "ordenes_creadas": creadas}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return codigo if codigo else (1 if fallas else 0)


if __name__ == "__main__":
    sys.exit(main())
