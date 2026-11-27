# ruff: noqa: E501  (mensajes largos)
"""Verificación POR API de los escenarios de UAT 1 (docs/UAT1_PREPARACION.md,
sección 6) contra un backend LOCAL con el catálogo de reparaciones cargado.

No reemplaza la pasada en el navegador: comprueba las reglas que la pantalla
usa (el filtro de «+ Trabajo», los precios, la finalización y la toma), no
la pantalla. Crea Órdenes de clientes ficticios: correrlo sobre una copia
descartable de ``rma_validacion``, no sobre la base que se valida a mano.

    app/backend/.venv/Scripts/python supabase/scripts/validacion_local/verificar_escenarios_uat1.py --api http://127.0.0.1:8002

Escenario B (Equipo RT) no se cubre: necesita copias de Productos RT, que
``rma_validacion`` no tiene; lo cubren las pruebas de PostgreSQL de C1 a C4.
"""

from __future__ import annotations

import argparse
import json
import sys
from urllib.parse import urlparse

import httpx

RECEPCION, COORDINACION, TECNICO = "RECEP-001", "COORD-001", "TECH-001"
MESA = "EST-001"
CLIENTE = {"nombre_apellido": "Cliente Ficticio UAT1", "telefono": "341-0000001"}
resultados: list[dict] = []


def anotar(escenario: str, comprobacion: str, ok: bool, detalle: str = "") -> None:
    resultados.append({"escenario": escenario, "comprobacion": comprobacion, "ok": bool(ok), "detalle": detalle})


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--api", default="http://127.0.0.1:8002")
    p.add_argument("--informe")
    a = p.parse_args()
    if urlparse(a.api).hostname not in ("127.0.0.1", "localhost"):
        sys.exit("Solo contra un backend local.")
    c = httpx.Client(base_url=a.api, timeout=60)

    def ok(r: httpx.Response) -> dict:
        assert r.status_code < 300, f"HTTP {r.status_code}: {r.text[:300]}"
        return r.json()

    def nueva_orden(equipo: dict) -> dict:
        o = ok(c.post("/api/orders", json={
            "usuario_id": RECEPCION, "cliente": CLIENTE, "equipo": {**equipo, "falla_reportada": "Prueba UAT 1 (ficticia)."},
            "recepcion": {"observaciones": "Prueba UAT 1 (ficticia).", "observaciones_unificadas": True, "funcionalidades_verificadas": True},
        }))
        return ok(c.post(f"/api/orders/{o['id']}/reception/intake", json={"usuario_id": RECEPCION}))

    def finalizar(orden_id: str) -> httpx.Response:
        """«Finalizar la definición» de Cliente Externo (VAL-17 y 18): emite el
        comprobante de ingreso y autorización y deja la Orden en la cola."""
        return c.post(f"/api/orders/{orden_id}/documents/intake-receipt", json={"usuario_id": RECEPCION, "canal": "PRESENCIAL"})

    def agregar(orden_id: str, tipo: str) -> httpx.Response:
        return c.post(f"/api/orders/{orden_id}/details", json={"usuario_id": RECEPCION, "tipo_reparacion_id": tipo})

    tipos = ok(c.get("/api/catalogs/repair-types"))
    combinacion = {(t.get("clase_id"), t.get("variante_id")): t for t in tipos if t.get("clase_id")}
    bateria = combinacion.get(("CR-001", "APPLE"))
    express = combinacion.get(("CR-001", "APPLE_EXPRESS"))
    multimarca = combinacion.get(("CR-001", "MULTIMARCA"))
    anotar("Prep", "catálogo cargado: Cambio de batería en Apple, Apple-express y Multimarca", all((bateria, express, multimarca)))
    if not all((bateria, express, multimarca)):
        return informe(a)
    anotar("Prep", "Cambio de batería · Apple es el TR-003 reutilizado", bateria["id"] == "TR-003", bateria["id"])

    def ofrecidos(modelo: str) -> list[dict]:
        """El filtro de «+ Trabajo» (features/ordenes-reparacion/compatibilidad.ts):
        sin clasificar se ofrece; clasificado, solo con el modelo compatible."""
        return [t for t in tipos if t.get("activo", True) and (not t.get("clase_id") or modelo in (t.get("modelos_compatibles") or []))]

    # A. Cliente Externo, iPhone 15 (MOD-0018).
    try:
        o = nueva_orden({"modelo_tecnico_id": "MOD-0018"})
        anotar("A", "la Orden queda con el modelo técnico MOD-0018", o["equipo"].get("modelo_tecnico_id") == "MOD-0018", str(o["equipo"])[:200])
        anotar("A", "y en «Requiere agregar trabajos», sin trabajos", o["reparaciones_detail"] == [] and (o.get("situacion") or {}).get("codigo") == "REQUIERE_AGREGAR_TRABAJOS", str(o.get("situacion"))[:200])
        de_bateria = {t["variante_id"] for t in ofrecidos("MOD-0018") if t.get("clase_id") == "CR-001"}
        anotar("A", "«+ Trabajo» ofrece Cambio de batería Apple y Apple-express, sin Multimarca", de_bateria == {"APPLE", "APPLE_EXPRESS"}, str(de_bateria))
        anotar("A", "ninguna variante Multimarca para el iPhone 15", not [t for t in ofrecidos("MOD-0018") if t.get("variante_id") == "MULTIMARCA"])
        r = agregar(o["id"], multimarca["id"])
        anotar("A", "el backend rechaza Multimarca (TRABAJO_INCOMPATIBLE)", r.status_code == 409 and "TRABAJO_INCOMPATIBLE" in r.text, f"HTTP {r.status_code}")
        o = ok(agregar(o["id"], bateria["id"]))
        (d,) = o["reparaciones_detail"]
        anotar("A", "Cambio de batería · Apple toma el precio del modelo", d.get("origen_precio") == "CATALOGO_MODELO" and float(d["precio"]) > 0, f"{d.get('origen_precio')} {d['precio']}")
        o = ok(finalizar(o["id"]))
        tipos_doc = [x["tipo"] for x in o.get("documentos_emitidos", [])]
        anotar("A", "«Finalizar la definición» emite el comprobante de ingreso", "COMPROBANTE_INGRESO" in tipos_doc, str(tipos_doc))
        # Sin una batería compatible en stock la Orden espera repuestos (en
        # rma_validacion no hay del iPhone 15); con stock, queda en cola.
        situacion = (o.get("situacion") or {}).get("codigo")
        anotar("A", "y deja la Orden en cola o, sin la batería en stock, esperando repuestos", o["estado_workflow"] == "EN_COLA" or situacion == "ESPERANDO_RECURSOS", f"{o['estado_workflow']} {situacion}")
    except AssertionError as e:
        anotar("A", "el escenario terminó sin errores", False, str(e))

    # A (sin precio) y C. Apple-express: una combinación nueva, sin precio.
    try:
        o = nueva_orden({"modelo_tecnico_id": "MOD-0014"})
        o = ok(agregar(o["id"], bateria["id"]))
        o = ok(agregar(o["id"], express["id"]))
        dets = {d["tipo_reparacion_id"]: d for d in o["reparaciones_detail"]}
        anotar("C", "Apple y Apple-express son dos trabajos distintos, con código y nombre propios", set(dets) == {bateria["id"], express["id"]} and len({d["tipo_reparacion_nombre"] for d in dets.values()}) == 2, str({k: v["tipo_reparacion_nombre"] for k, v in dets.items()}))
        pendiente = dets[express["id"]]
        anotar("C", "Apple-express nace sin precio (PENDIENTE)", pendiente.get("origen_precio") == "PENDIENTE", str(pendiente.get("origen_precio")))
        r = finalizar(o["id"])
        anotar("A", "con un precio pendiente, «Finalizar la definición» se rechaza", r.status_code in (409, 422) and "precio" in r.text.lower(), f"HTTP {r.status_code} {r.text[:200]}")
        r = c.post(f"/api/orders/{o['id']}/details/{pendiente['id']}/price", json={"usuario_id": RECEPCION, "precio": "50000", "motivo": "Prueba UAT 1"})
        anotar("A", "Recepción no puede definir un precio manual", r.status_code in (403, 409), f"HTTP {r.status_code}")
        o = ok(c.post(f"/api/orders/{o['id']}/details/{pendiente['id']}/price", json={"usuario_id": COORDINACION, "precio": "50000", "motivo": "Prueba UAT 1 (precio ficticio)"}))
        d = next(x for x in o["reparaciones_detail"] if x["id"] == pendiente["id"])
        anotar("A", "Coordinación define el precio manual con motivo", d.get("origen_precio") == "MANUAL" and float(d["precio"]) == 50000, f"{d.get('origen_precio')} {d['precio']}")
        o = ok(finalizar(o["id"]))
        anotar("A", "con el precio definido se finaliza y queda en cola (iPhone 14, con batería en stock)", o["estado_workflow"] == "EN_COLA", o["estado_workflow"])
        r = c.post(f"/api/orders/{o['id']}/take", json={"usuario_id": TECNICO, "estacion_id": MESA})
        anotar("A", f"el Técnico la toma en {MESA}", r.status_code < 300 and (r.json().get("situacion") or {}).get("codigo") == "TOMADA", f"HTTP {r.status_code} {r.text[:200]}")
    except AssertionError as e:
        anotar("C", "el escenario terminó sin errores", False, str(e))

    # D. Modelo sin identificar (Cliente Externo, cargado a mano).
    try:
        o = nueva_orden({"marca": "Apple", "modelo": "iPhone Ficticio Sin Identificar"})
        anotar("D", "la Orden se crea con el modelo como texto, sin MOD-…", o["equipo"].get("modelo_tecnico_id") is None, str(o["equipo"])[:200])
        r = agregar(o["id"], multimarca["id"])
        anotar("D", "Multimarca sigue sin admitirse para un Apple", r.status_code == 409 and "TRABAJO_INCOMPATIBLE" in r.text, f"HTTP {r.status_code}")
        o = ok(agregar(o["id"], bateria["id"]))
        (d,) = o["reparaciones_detail"]
        anotar("D", "por marca se admite la variante Apple, con el precio pendiente", d.get("origen_precio") == "PENDIENTE", str(d.get("origen_precio")))
    except AssertionError as e:
        anotar("D", "el escenario terminó sin errores", False, str(e))

    # E. Integridad histórica: OR-000010 (TR-001 y TR-003).
    try:
        o = ok(c.get("/api/orders/OR-000010"))
        trabajos = {d["tipo_reparacion_id"]: d["tipo_reparacion_nombre"] for d in o["reparaciones_detail"]}
        anotar("E", "OR-000010 se lee, en reparación, con TR-001 y TR-003", o["estado_workflow"] == "EN_REPARACION" and {"TR-001", "TR-003"} <= set(trabajos), f"{o['estado_workflow']} {trabajos}")
        anotar("E", "el trabajo de TR-003 conserva su nombre", (trabajos.get("TR-003") or "").startswith("Cambio de bater"), str(trabajos.get("TR-003")))
        ok(c.get("/api/orders/OR-000010/finances"))
        anotar("E", "sus finanzas se leen", True)
    except AssertionError as e:
        anotar("E", "el escenario terminó sin errores", False, str(e))
    return informe(a)


def informe(a) -> int:
    fallas = [x for x in resultados if not x["ok"]]
    for x in resultados:
        print(f"  {'OK   ' if x['ok'] else 'FALLA'} [{x['escenario']}] {x['comprobacion']}" + (f" — {x['detalle'][:300]}" if not x["ok"] else ""))
    print(f"\nRESULTADO: {'OK' if not fallas else f'{len(fallas)} FALLAS'} ({len(resultados)} comprobaciones)")
    if a.informe:
        with open(a.informe, "w", encoding="utf-8") as archivo:
            json.dump(resultados, archivo, ensure_ascii=False, indent=2)
    return 0 if not fallas else 1


if __name__ == "__main__":
    sys.exit(main())
