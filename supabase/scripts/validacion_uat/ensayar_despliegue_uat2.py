# ruff: noqa: E501  (SQL y mensajes largos)
"""Ensayo LOCAL de la publicación de ``uat2-rc1`` sobre el UAT real (01/12/2026).

El UAT ya tiene UAT 1 y VAL-38 (63 migraciones, revisión ``00047-hey`` con
``3e598b0``, inicializado el 30/11/2026) y Órdenes en uso, una de ellas con
un trabajo de Recepción. Faltan solo las dos migraciones del catálogo de
productos. Sin inicialización ni eliminación de datos.

Solo contra un PostgreSQL local y descartable (``rma_ensayo_inicializacion``;
nunca ``rma_validacion`` ni Supabase):

1. Base como el UAT: las 63 migraciones, las cargas y, con el backend
   publicado (``3e598b0``), una Orden de Cliente Externo con un trabajo
   agregado por Recepción y un insumo dado de alta por la ruta anterior.
2. Con ese backend en marcha se aplican las 2 migraciones nuevas: los
   datos no cambian, los productos existentes quedan Repuestos heredados y
   el backend publicado sigue listando y leyendo Órdenes, finanzas e
   insumos, y dando de alta insumos.
3. Backend nuevo: lee todo, lista Productos (los heredados) y crea una
   Orden con un trabajo de Recepción.
4. Vuelta atrás a ``3e598b0``: lee todas las Órdenes, también las que creó
   la versión nueva, y lista los insumos.
5. VAL-41 de solo lectura sobre esos datos: nada con stock, reservas o
   historial es eliminable.

    app/backend/.venv/Scripts/python supabase/scripts/validacion_uat/ensayar_despliegue_uat2.py --admin-url postgresql://postgres@127.0.0.1:54329/postgres

Datos ficticios. Sin credenciales: el servidor local confía en las
conexiones locales.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import traceback
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ensayar_despliegue_uat1 as u1  # noqa: E402
import ensayar_despliegue_ux as eux  # noqa: E402
import ensayar_limpieza_e2e as el  # noqa: E402
import ensayar_migracion_integral as em  # noqa: E402
from probar_macro_v14 import EQUIPO  # noqa: E402

em.PRIMERA_NUEVA = "20261203000100"
em.BASE = "rma_ensayo_inicializacion"
anotar = em.anotar
PUBLICADO = "3e598b0"  # rt-rma-uat-api-00047-hey (VAL-38)
ANTERIORES = 63
NUEVAS = 2


def orden_con_trabajo_de_recepcion(api: str, quien: str) -> str:
    """Orden de Cliente Externo y un trabajo agregado por Recepción."""
    import httpx

    r = httpx.post(
        f"{api}/api/orders",
        json={"usuario_id": "RECEP-001", "cliente": {"nombre_apellido": f"Persona {quien}", "telefono": "341-0000002"}, "equipo": EQUIPO},
        timeout=60,
    )
    orden = r.json().get("id", "") if r.status_code < 300 else ""
    tipo = next(t["id"] for t in httpx.get(f"{api}/api/catalogs/repair-types", timeout=60).json() if t["id"] != "TR-OTROS" and t.get("activo", True))
    d = httpx.post(f"{api}/api/orders/{orden}/details", json={"usuario_id": "RECEP-001", "tipo_reparacion_id": tipo}, timeout=60)
    anotar("x", f"{quien}: Orden {orden} con un trabajo de Recepción ({tipo})", r.status_code < 300 and d.status_code == 200, f"{r.status_code} {d.status_code} {d.text[:200]}")
    return orden


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--admin-url", default="postgresql://postgres@127.0.0.1:54329/postgres")
    p.add_argument("--publicado", default=PUBLICADO, help="commit del backend publicado")
    p.add_argument("--puerto", type=int, default=8795)
    p.add_argument("--informe")
    a = p.parse_args()
    carpeta = Path(tempfile.mkdtemp(prefix="rma-ensayo-uat2-"))
    registro = carpeta / "registro.txt"
    try:
        import httpx

        publicado = eux.exportar(a.publicado, carpeta / "publicado")
        url = em.preparar_base(a.admin_url)
        url_api = em.url_base(a.admin_url, em.BASE, usuario=em.ROL_API)
        url_admin = em.url_base(a.admin_url, em.BASE)
        v = el.verificar(url)
        anotar("1", f"base como el UAT: {ANTERIORES} migraciones", v["migraciones"] == ANTERIORES, str(v))
        nuevas = [x.name for x in em.archivos_nuevos()]
        anotar("1", f"las {NUEVAS} migraciones nuevas", nuevas == ["20261203000100_catalogo_productos.sql", "20261203000200_val41_depuracion_productos.sql"], str(nuevas))

        with em.servidor(publicado, url_api, a.puerto + 1, registro) as viejo:
            previa = orden_con_trabajo_de_recepcion(viejo, "publicado, antes de migrar")
            alta = httpx.post(f"{viejo}/api/admin/supplies", json={"usuario_id": "ADMIN-001", "nombre": "Insumo previo (ensayo)", "unidad": "unidad"}, timeout=60)
            anotar("1", "el backend publicado da de alta un insumo (ruta anterior)", alta.status_code == 200, alta.text[:200])
            bloquean = {c for (c,) in em.filas(url, u1.BLOQUEAN_VUELTA_ATRAS)}
            anotar("1", "como en el UAT: una Orden con trabajo de Recepción", previa in bloquean, str(sorted(bloquean)))
            huella_antes = el.huella(url)

            # 2. Las dos migraciones con el backend publicado en marcha.
            for archivo in em.archivos_nuevos():
                em.ejecutar(url, archivo.read_text(encoding="utf-8"))
            versiones = ", ".join(f"('{x.name.split('_')[0]}')" for x in em.archivos_nuevos())
            em.ejecutar(url, f"insert into supabase_migrations.schema_migrations values {versiones}")
            v = el.verificar(url)
            anotar("2", f"{ANTERIORES + NUEVAS} migraciones", v["migraciones"] == ANTERIORES + NUEVAS, str(v))
            anotar("2", "verificar_integridad() vacío", em.filas(url, "select * from rma.verificar_integridad()") == [])
            cambios = el.diferencias(huella_antes, el.huella(url))
            anotar("2", "las Órdenes y sus datos no cambian (solo insumo, por las columnas nuevas)", set(cambios) <= {"insumo"}, str(cambios)[:400])
            anotar("2", "los productos existentes quedan Repuestos heredados", em.filas(url, "select count(*) from rma.insumo where not heredado or clase <> 'REPUESTO'") == [(0,)])
            u1.leer_todo(viejo, "2", "el backend publicado, con las 65 migraciones,")
            lista = httpx.get(f"{viejo}/api/admin/supplies", timeout=60)
            anotar("2", "el backend publicado lista los insumos", lista.status_code == 200, f"HTTP {lista.status_code}")
            otra = httpx.post(f"{viejo}/api/admin/supplies", json={"usuario_id": "ADMIN-001", "nombre": "Insumo durante la convivencia (ensayo)", "unidad": "unidad"}, timeout=60)
            anotar("2", "y da de alta un insumo durante la convivencia (queda Repuesto)", otra.status_code == 200 and em.filas(url, "select clase from rma.insumo where nombre = 'Insumo durante la convivencia (ensayo)'") == [("REPUESTO",)], otra.text[:200])

        # 3. Backend nuevo.
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            u1.leer_todo(api, "3", "el backend nuevo")
            productos = httpx.get(f"{api}/api/admin/products", timeout=60)
            cantidad = len(productos.json().get("productos", [])) if productos.status_code == 200 else -1
            anotar("3", f"Configuración → Productos lista los existentes ({cantidad})", productos.status_code == 200 and cantidad == em.filas(url, "select count(*) from rma.insumo")[0][0])
            nueva = orden_con_trabajo_de_recepcion(api, "versión nueva")

        # 4. Vuelta atrás a la revisión publicada.
        with em.servidor(publicado, url_api, a.puerto + 2, registro) as viejo:
            u1.leer_todo(viejo, "4", "vuelta atrás: el backend publicado")
            codigos = {o["id"] for o in httpx.get(f"{viejo}/api/orders", timeout=60).json()}
            anotar("4", "lee también las Órdenes de la versión nueva", {previa, nueva} <= codigos, str(sorted(codigos)))
            lista = httpx.get(f"{viejo}/api/admin/supplies", timeout=60)
            anotar("4", "y lista los insumos", lista.status_code == 200, f"HTTP {lista.status_code}")

        # 5. VAL-41 de solo lectura.
        codigo, inv, salida = u1.cli_productos(url_admin, "inventario-heredado")
        productos = inv.get("productos") or []
        con_algo = [d for d in productos if d.get("estado") == "ELIMINABLE" and (Decimal(str(d.get("stock_fisico") or 0)) != 0 or Decimal(str(d.get("stock_reservado") or 0)) > 0 or d.get("historial"))]
        anotar("5", f"VAL-41 de solo lectura: {inv.get('por_estado')}", codigo == 0 and productos != [], salida[-300:])
        anotar("5", "nada con stock, reservas o historial es eliminable", con_algo == [], str([d.get("clave") for d in con_algo]))
        anotar("5", "el inventario no escribió", em.filas(url, "select count(*) from rma.cambio_configuracion where valor_nuevo like '%VAL-41%'") == [(0,)])
    except Exception:
        anotar("x", "excepción", False, traceback.format_exc())
    fallas = [x for x in em.resultados if not x["ok"]]
    for x in em.resultados:
        print(f"  {'OK   ' if x['ok'] else 'FALLA'} [{x['paso']}] {x['comprobacion']}" + (f" — {x['detalle'][:400]}" if not x["ok"] else ""))
    print(f"\nRESULTADO: {'OK' if not fallas else f'{len(fallas)} FALLAS'} ({len(em.resultados)} comprobaciones). Registros: {carpeta}")
    if a.informe:
        Path(a.informe).write_text(json.dumps(em.resultados, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if not fallas else 1


if __name__ == "__main__":
    sys.exit(main())
