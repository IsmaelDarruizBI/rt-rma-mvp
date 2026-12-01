# ruff: noqa: E501  (SQL y mensajes largos)
"""Ensayo LOCAL de la limpieza integral del UAT (01/12/2026, DESPLIEGUE_UAT.md §15).

Solo contra un PostgreSQL local y descartable (``rma_ensayo_inicializacion``,
entorno ``ensayo-inicializacion``; nunca ``rma_validacion`` ni Supabase):

1. Base como el UAT: las 65 migraciones, las cargas, la inicialización de
   UAT 1 ya aplicada (catálogo de reparaciones) y los productos existentes
   heredados; la Mesa activa con todos los Tipos activos habilitados.
2. Datos de prueba como los del UAT, por la API: un ingreso directo, una
   solicitud descartada, dos compras recibidas del producto con stock,
   Órdenes de Cliente Externo (con DNI y trabajo de Recepción, una
   cancelada), Clientes sin Órdenes y un producto heredado sin historial.
3. ``inicializar-uat --ordenes-a-eliminar`` con una lista cerrada (como las
   8 del UAT) y Órdenes fuera de ella (como ``OR-000020`` y ``OR-000021``),
   una con un Cliente de prueba compartido y otra con un Equipo compartido:
   vista previa con las eliminadas y las conservadas, rechazos (sin huella,
   otra cantidad, un cambio en una Orden de la lista), una Orden nueva
   creada después de la vista previa que no la bloquea, aplicación y
   repetición sin cambios.
4. ``reiniciar-inventario-heredado`` (la CLI): vista previa con el alcance
   exacto, rechazos (sin huella, huella distinta) y una compra mixta
   rechazada sin escribir; aplicación, verificación y repetición sin
   cambios.
5. Lo conservado: Mesa con sus Tipos, usuarios, permisos, catálogo de
   reparaciones, modelos, configuración y migraciones, con los mismos
   conteos; integridad sin problemas; el backend lee y crea un producto.

    app/backend/.venv/Scripts/python supabase/scripts/validacion_uat/ensayar_limpieza_integral_uat.py --admin-url postgresql://postgres@127.0.0.1:54329/postgres

Datos ficticios. Sin credenciales.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ensayar_despliegue_uat1 as u1  # noqa: E402
import ensayar_migracion_integral as em  # noqa: E402
from probar_macro_v14 import EQUIPO  # noqa: E402

em.PRIMERA_NUEVA = "99999999"  # todas las migraciones antes de las cargas
em.BASE = "rma_ensayo_inicializacion"
anotar = em.anotar
ENTORNO = "ensayo-inicializacion"
CONSERVADAS = (
    "usuario", "usuario_rol", "rol", "permiso", "empresa", "texto_legal", "plantilla_mensaje",
    "medio_pago", "motivo_operativo", "motivo_ajuste", "parametro", "mesa_trabajo",
    "mesa_tipo_reparacion", "tipo_reparacion", "clase_reparacion", "variante_reparacion",
    "compatibilidad_reparacion", "modelo_equipo", "proveedor", "categoria_insumo",
)


def cli(url: str, modulo: str, comando: str, *extra: str) -> tuple[int, dict, str]:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as archivo:
        informe = Path(archivo.name)
    informe.unlink()
    r = subprocess.run(
        [sys.executable, "-m", modulo, comando, "--entorno", ENTORNO, "--usuario", "ADMIN-001", "--informe", str(informe), *extra],
        cwd=em.BACKEND, env={**os.environ, "RMA_CARGA_DATABASE_URL": url},
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    datos = json.loads(informe.read_text(encoding="utf-8")) if informe.exists() else {}
    return r.returncode, datos, (r.stdout + r.stderr)[-1500:]


def conteos(url: str, tablas) -> dict:
    return {t: em.filas(url, f"select count(*) from rma.{t}")[0][0] for t in tablas}


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--admin-url", default="postgresql://postgres@127.0.0.1:54329/postgres")
    p.add_argument("--puerto", type=int, default=8797)
    p.add_argument("--informe")
    a = p.parse_args()
    registro = Path(tempfile.mkdtemp(prefix="rma-ensayo-limpieza-")) / "registro.txt"
    try:
        import httpx

        url = em.preparar_base(a.admin_url)
        url_admin = em.url_base(a.admin_url, em.BASE)
        url_api = em.url_base(a.admin_url, em.BASE, usuario=em.ROL_API)
        # Como el UAT: los productos de antes de la migración son heredados.
        em.ejecutar(url, "update rma.insumo set heredado = true")
        anotar("1", "65 migraciones", em.filas(url, "select count(*) from supabase_migrations.schema_migrations") == [(65,)])
        # La inicialización de UAT 1 del 30/11 (sin Órdenes).
        codigo, previa, salida = u1.inicializar(url_admin)
        codigo, aplicada, salida = u1.inicializar(url_admin, "--aplicar", "--huella", previa.get("huella", ""), "--ordenes-descartables", "0", "--autorizacion", "ENSAYO-UAT1", "--respaldo", "local/ensayo")
        anotar("1", "UAT 1 inicializado (catálogo de reparaciones cargado)", codigo == 0 and aplicada.get("aplicada") is True, salida[-300:])

        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            def post(ruta, cuerpo, **kw):
                r = httpx.post(f"{api}{ruta}", json=cuerpo, timeout=60, **kw)
                if r.status_code >= 300:
                    raise RuntimeError(f"{ruta}: HTTP {r.status_code} {r.text[:300]}")
                return r.json()

            catalogo = httpx.get(f"{api}/api/admin/catalog", timeout=60).json()
            mesa = next(m for m in catalogo["mesas"] if m.get("activa", True))
            tipos = sorted(t["id"] for t in catalogo["tipos"] if t.get("activo", True) and t["id"] != "TR-OTROS")
            r = httpx.put(f"{api}/api/admin/stations/{mesa['id']}/repair-types", json={"usuario_id": "ADMIN-001", "tipos": tipos}, timeout=60)
            anotar("1", f"Mesa {mesa['id']} con los {len(tipos)} Tipos activos", r.status_code == 200, r.text[:200])

            # 2. Datos de prueba como los del UAT.
            insumo = em.filas(url, "select clave from rma.insumo where heredado and stock_fisico >= 0 order by clave limit 1")[0][0]
            post(f"/api/inventory/{insumo}/receipts", {"usuario_id": "ADMIN-001", "cantidad": "10", "motivo": "Ingreso inicial (ensayo)"})
            sc = post("/api/purchases/requests", {"usuario_id": "RECEP-001", "insumo_id": insumo, "cantidad": "10", "motivo": "ensayo"})
            post(f"/api/purchases/requests/{sc['id']}/discard", {"usuario_id": "RECEP-001", "motivo": "quedan 5"})
            proveedor = post("/api/admin/suppliers", {"usuario_id": "ADMIN-001", "nombre": "Proveedor Ficticio Limpieza", "telefono": "000-0000"})["id"]
            for n in (1, 2):
                oc = post("/api/purchases/orders", {"usuario_id": "RECEP-001", "proveedor_id": proveedor, "items": [{"insumo_id": insumo, "cantidad": "10", "costo_unitario": "1000"}], "solicitudes": []})
                post(f"/api/purchases/orders/{oc['id']}/confirm", {"usuario_id": "COORD-001"})
                post(f"/api/purchases/orders/{oc['id']}/receipts", {"usuario_id": "RECEP-001", "lineas": [{"insumo_id": insumo, "cantidad": "10", "costo_unitario": "1000"}], "remito": f"ENSAYO-{n}"}, headers={"Idempotency-Key": f"ensayo-limpieza-{n}"})
            def orden(cliente: dict) -> str:
                return post("/api/orders", {"usuario_id": "RECEP-001", "cliente": cliente, "equipo": {**EQUIPO, "marca": "Apple", "modelo": "iPhone 13", "modelo_tecnico_id": "MOD-0010"}})["id"]

            def cliente_de(o: str) -> str:
                return em.filas(url, f"select c.codigo from rma.orden o join rma.cliente c on c.id = o.cliente_id where o.codigo = '{o}'")[0][0]

            # La lista cerrada (como las 8 del UAT) y sus Clientes de prueba.
            lista = [orden({"nombre_apellido": f"Cliente Ficticio Limpieza {n}", "telefono": f"341-000000{n}", **({"dni": d} if d else {})}) for n, d in ((1, "30111222"), (2, "30111333"), (3, None))]
            tipo_bateria = next(t["id"] for t in catalogo["tipos"] if t.get("clase_id") == "CR-001" and t.get("variante_id") == "APPLE")
            post(f"/api/orders/{lista[0]}/details", {"usuario_id": "RECEP-001", "tipo_reparacion_id": tipo_bateria})
            cancelada = httpx.post(f"{api}/api/orders/{lista[1]}/cancel", json={"usuario_id": "COORD-001", "motivo": "Ensayo de cancelación"}, timeout=60)
            anotar("2", f"una Orden cancelada (HTTP {cancelada.status_code}; informativo)", True, cancelada.text[:200])
            clientes = [cliente_de(o) for o in lista]
            # Como OR-000020 y OR-000021: fuera de la lista. La segunda reutiliza el
            # Cliente de la primera de la lista (compartido) y usa el Equipo de la
            # segunda (compartido).
            fuera = [orden({"nombre_apellido": "Persona Real Ensayo", "telefono": "341-0000004"}), orden({"id": clientes[0], "nombre_apellido": "Cliente Ficticio Limpieza 1", "telefono": "341-0000001"})]
            em.ejecutar(url, f"""
                alter table rma.orden disable trigger user;
                update rma.orden set equipo_id = (select equipo_id from rma.orden where codigo = '{lista[1]}') where codigo = '{fuera[1]}';
                alter table rma.orden enable trigger user;
            """)
            equipo_compartido = em.filas(url, f"select e.id::text from rma.orden o join rma.equipo e on e.id = o.equipo_id where o.codigo = '{lista[1]}'")[0][0]
            # Como FAC-010 e INS-011 a INS-013 del UAT: heredados sin historial (uno inactivo).
            cat = post("/api/admin/supply-categories", {"usuario_id": "ADMIN-001", "nombre": "Heredada (ensayo)"})["id"]
            for nombre, activo in (("Face-ID (ensayo)", True), ("Ficticio E2E Insumo (ensayo)", False)):
                post("/api/admin/products", {"usuario_id": "ADMIN-001", "nombre": nombre, "clase": "REPUESTO", "categoria_id": cat, "activo": activo})
            em.ejecutar(url, "update rma.insumo set heredado = true")
            anotar("2", f"datos de prueba: lista {lista}, fuera de la lista {fuera}, Clientes de prueba {clientes} (el primero, compartido)", cliente_de(fuera[1]) == clientes[0])
        antes = conteos(url, CONSERVADAS)
        relaciones = em.filas(url, "select count(*) from rma.mesa_tipo_reparacion")[0][0]
        heredados = [c for (c,) in em.filas(url, "select clave from rma.insumo where heredado order by clave")]
        stock_heredado = em.filas(url, "select coalesce(sum(stock_fisico), 0) from rma.insumo where heredado")[0][0]
        movimientos = em.filas(url, "select count(*) from rma.movimiento_inventario")[0][0]
        anotar("2", f"productos heredados {heredados}, stock {stock_heredado}", heredados != [] and stock_heredado > 0)

        # 3. Órdenes de la lista cerrada y Clientes de prueba exclusivos.
        INICIALIZAR = ("scripts.catalogo_reparaciones", "inicializar-uat", "--ordenes-a-eliminar", *lista, "--clientes-de-prueba", *clientes)
        APLICAR = ("--ordenes-descartables", str(len(lista)), "--autorizacion", "ENSAYO", "--respaldo", "local/ensayo")
        huella_orden = "select md5((to_jsonb(o) - 'modificado_en' - 'version')::text) from rma.orden o where codigo = '{}'"
        huellas_fuera = {o: em.filas(url, huella_orden.format(o))[0][0] for o in fuera}
        total = em.filas(url, "select count(*) from rma.orden")[0][0]
        lista_sql = ",".join(f"'{o}'" for o in lista)
        equipos_exclusivos = [e for (e,) in em.filas(url, f"select distinct e.id::text from rma.equipo e join rma.orden o on o.equipo_id = e.id where o.codigo in ({lista_sql}) and not exists (select 1 from rma.orden x where x.equipo_id = e.id and x.codigo not in ({lista_sql}))")]
        codigo, previa, salida = cli(url_admin, *INICIALIZAR)
        informe = previa.get("informe") or {}
        anotar(
            "3",
            "vista previa: muestra las Órdenes a eliminar y las conservadas, y el Cliente compartido se conserva y se informa",
            codigo == 0 and previa.get("aplicada") is False
            and (informe.get("ordenes") or {}).get("codigos") == sorted(lista)
            and informe.get("ordenes_conservadas") == sorted(fuera)
            and [c["cliente"] for c in informe.get("clientes_conservados") or []] == [clientes[0]]
            and (informe.get("clientes_conservados") or [{}])[0].get("ordenes_conservadas") == [fuera[1]]
            and (informe.get("eliminadas") or {}).get("orden") == len(lista)
            and (informe.get("eliminadas") or {}).get("cliente") == len(clientes) - 1,
            json.dumps({k: informe.get(k) for k in ("ordenes", "ordenes_conservadas", "clientes_conservados", "clientes_de_prueba")} | {"eliminadas": {k: v for k, v in (informe.get("eliminadas") or {}).items() if k in ("orden", "cliente", "equipo")}, "lista": lista, "fuera": fuera, "clientes": clientes}, ensure_ascii=False) + " | " + salida[-200:],
        )
        codigo, _, salida = cli(url_admin, *INICIALIZAR, "--aplicar", *APLICAR)
        anotar("3", "sin la huella no se aplica", codigo == 2 and em.filas(url, "select count(*) from rma.orden")[0][0] == total, salida[-200:])
        codigo, _, salida = cli(url_admin, *INICIALIZAR, "--aplicar", "--huella", previa.get("huella", ""), "--ordenes-descartables", str(len(lista) + 1), "--autorizacion", "ENSAYO", "--respaldo", "local/ensayo")
        anotar("3", "con otra cantidad de Órdenes no se aplica", codigo == 2 and em.filas(url, "select count(*) from rma.orden")[0][0] == total, salida[-200:])
        # Un cambio en una Orden de la lista invalida la huella.
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            r = httpx.post(f"{api}/api/orders/{lista[2]}/details", json={"usuario_id": "RECEP-001", "tipo_reparacion_id": tipo_bateria}, timeout=60)
        codigo, _, salida = cli(url_admin, *INICIALIZAR, "--aplicar", "--huella", previa.get("huella", ""), *APLICAR)
        anotar("3", "cambió una Orden de la lista: la huella anterior ya no aplica", r.status_code == 200 and codigo == 2 and "huella" in salida and em.filas(url, "select count(*) from rma.orden")[0][0] == total, salida[-300:])
        codigo, previa, salida = cli(url_admin, *INICIALIZAR)
        # Una Orden nueva fuera de la lista, después de la vista previa, no la bloquea.
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            nueva = httpx.post(f"{api}/api/orders", json={"usuario_id": "RECEP-001", "cliente": {"nombre_apellido": "Persona Nueva Ensayo", "telefono": "341-0000005"}, "equipo": EQUIPO}, timeout=60).json()["id"]
        huellas_fuera[nueva] = em.filas(url, huella_orden.format(nueva))[0][0]
        codigo, aplicada, salida = cli(url_admin, *INICIALIZAR, "--aplicar", "--huella", previa.get("huella", ""), *APLICAR)
        anotar("3", f"con la Orden nueva {nueva} creada después de la vista previa: aplicada, verificada y repetida sin cambios", codigo == 0 and aplicada.get("aplicada") is True and (aplicada.get("verificacion") or {}).get("correcta") is True and aplicada.get("repeticion_sin_cambios") is True, salida[-500:])
        quedan = sorted(c for (c,) in em.filas(url, "select codigo from rma.orden"))
        anotar("3", f"se eliminaron solo las {len(lista)} de la lista; quedan {quedan}, intactas", quedan == sorted([*fuera, nueva]) and all(em.filas(url, huella_orden.format(o))[0][0] == h for o, h in huellas_fuera.items()))
        anotar("3", "Clientes: los de prueba exclusivos eliminados; el compartido y los de las Órdenes conservadas, conservados", em.filas(url, f"select count(*) from rma.cliente where codigo in ('{clientes[1]}', '{clientes[2]}')") == [(0,)] and em.filas(url, f"select count(*) from rma.cliente where codigo = '{clientes[0]}'") == [(1,)] and em.filas(url, "select count(*) from rma.orden o where not exists (select 1 from rma.cliente c where c.id = o.cliente_id)") == [(0,)])
        anotar("3", "Equipos: el compartido se conserva; los exclusivos de la lista, eliminados", em.filas(url, f"select count(*) from rma.equipo where id::text = '{equipo_compartido}'") == [(1,)] and equipos_exclusivos != [] and em.filas(url, "select count(*) from rma.equipo where id::text = any(%s)".replace("%s", "array[" + ",".join(f"'{e}'" for e in equipos_exclusivos) + "]")) == [(0,)] and em.filas(url, "select count(*) from rma.orden o where not exists (select 1 from rma.equipo e where e.id = o.equipo_id)") == [(0,)], str(equipos_exclusivos))
        anotar("3", "el stock y las compras no cambian", em.filas(url, "select coalesce(sum(stock_fisico), 0) from rma.insumo where heredado")[0][0] == stock_heredado and em.filas(url, "select count(*) from rma.orden_compra") == [(2,)])

        # 4. Productos heredados y su historial de prueba.
        R = "scripts.catalogo_productos"
        codigo, previa, salida = cli(url_admin, R, "reiniciar-inventario-heredado")
        inf = previa.get("informe") or {}
        anotar("4", f"vista previa: {inf.get('marcadas')} y compras {inf.get('compras')}", codigo == 0 and previa.get("aplicada") is False and len(inf.get("heredados", [])) == len(heredados) and (inf.get("marcadas") or {}).get("orden_compra") == 2 and (inf.get("marcadas") or {}).get("movimiento_inventario") == movimientos and (previa.get("verificacion") or {}).get("correcta") is True, salida[-400:])
        anotar("4", "la vista previa no escribe", em.filas(url, "select count(*) from rma.insumo where heredado")[0][0] == len(heredados) and em.filas(url, "select count(*) from rma.movimiento_inventario") == [(movimientos,)])
        codigo, _, salida = cli(url_admin, R, "reiniciar-inventario-heredado", "--aplicar", "--autorizacion", "ENSAYO", "--respaldo", "local/ensayo")
        anotar("4", "sin la huella no se aplica", codigo == 2, salida[-200:])
        codigo, _, salida = cli(url_admin, R, "reiniciar-inventario-heredado", "--aplicar", "--huella", "0" * 64, "--autorizacion", "ENSAYO", "--respaldo", "local/ensayo")
        anotar("4", "con otra huella no se aplica", codigo == 2 and "huella" in salida and em.filas(url, "select count(*) from rma.insumo where heredado")[0][0] == len(heredados), salida[-200:])
        # Una compra mixta (un producto nuevo y uno heredado) se rechaza sin escribir.
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            categoria = httpx.post(f"{api}/api/admin/supply-categories", json={"usuario_id": "ADMIN-001", "nombre": "Ensayo mixto"}, timeout=60).json()["id"]
            nuevo = httpx.post(f"{api}/api/admin/products", json={"usuario_id": "ADMIN-001", "nombre": "Producto nuevo (ensayo)", "clase": "REPUESTO", "categoria_id": categoria}, timeout=60).json()["producto"]["id"]
            oc = httpx.post(f"{api}/api/purchases/orders", json={"usuario_id": "RECEP-001", "proveedor_id": proveedor, "items": [{"insumo_id": insumo, "cantidad": "1", "costo_unitario": "1"}, {"insumo_id": nuevo, "cantidad": "1", "costo_unitario": "1"}], "solicitudes": []}, timeout=60).json()
            codigo, mixta, salida = cli(url_admin, R, "reiniciar-inventario-heredado")
            anotar("4", "una compra mixta se rechaza sin escribir", codigo == 2 and "no son heredados" in salida, salida[-300:])
            httpx.post(f"{api}/api/purchases/orders/{oc['id']}/cancel", json={"usuario_id": "COORD-001", "motivo": "ensayo"}, timeout=60)
        # Se deshace la compra mixta y el producto nuevo para seguir como el UAT.
        em.ejecutar(url, """
            alter table rma.orden_compra_item disable trigger user; alter table rma.orden_compra disable trigger user; alter table rma.insumo disable trigger user;
            delete from rma.orden_compra_item where orden_compra_id = (select id from rma.orden_compra order by codigo desc limit 1);
            delete from rma.orden_compra where id = (select id from rma.orden_compra order by codigo desc limit 1);
            delete from rma.insumo where nombre = 'Producto nuevo (ensayo)';
            alter table rma.orden_compra_item enable trigger user; alter table rma.orden_compra enable trigger user; alter table rma.insumo enable trigger user;
            select set_config('rma.borrado_catalogo', 'permitido', false); delete from rma.categoria_insumo where nombre = 'Ensayo mixto';
        """)
        codigo, previa, salida = cli(url_admin, R, "reiniciar-inventario-heredado")
        codigo, aplicada, salida = cli(url_admin, R, "reiniciar-inventario-heredado", "--aplicar", "--huella", previa.get("huella", ""), "--autorizacion", "ENSAYO", "--respaldo", "local/ensayo")
        anotar("4", "aplicada, verificada y repetida sin cambios", codigo == 0 and aplicada.get("aplicada") is True and (aplicada.get("verificacion") or {}).get("correcta") is True and aplicada.get("repeticion_sin_cambios") is True, salida[-500:])
        anotar("4", "VAL-41 eliminó cada producto heredado", [d.get("aplicado") for d in aplicada.get("depurados", [])] == ["eliminado"] * len(heredados), str(aplicada.get("depurados")))
        anotar(
            "4",
            "0 productos heredados, 0 stock, 0 movimientos, 0 compras, 0 solicitudes, 0 lotes",
            em.filas(url, "select (select count(*) from rma.insumo where heredado), (select coalesce(sum(stock_fisico), 0) from rma.insumo), (select count(*) from rma.movimiento_inventario), (select count(*) from rma.orden_compra), (select count(*) from rma.solicitud_compra), (select count(*) from rma.lote_insumo), (select count(*) from rma.recepcion_compra)") == [(0, 0, 0, 0, 0, 0, 0)],
        )
        anotar("4", "auditada: una acción y la eliminación de cada producto por VAL-41", em.filas(url, "select count(*) from rma.accion_usuario where operacion = 'REINICIO_INVENTARIO_HEREDADO'") == [(1,)] and em.filas(url, "select count(*) from rma.cambio_configuracion where entidad = 'INSUMO' and campo = 'registro' and valor_nuevo like 'eliminado (VAL-41%'")[0][0] == len(heredados))

        # 5. Lo conservado.
        despues = conteos(url, CONSERVADAS)
        anotar("5", "lo conservado, con los mismos conteos (salvo el producto y la categoría del caso mixto)", {k: v for k, v in despues.items() if k != "categoria_insumo"} == {k: v for k, v in antes.items() if k != "categoria_insumo"}, str({k: (antes[k], despues[k]) for k in antes if antes[k] != despues[k]}))
        anotar("5", f"la Mesa conserva sus {relaciones} Tipos", em.filas(url, "select count(*), count(distinct (mesa_trabajo_id, tipo_reparacion_id)) from rma.mesa_tipo_reparacion") == [(relaciones, relaciones)])
        anotar("5", "65 migraciones e integridad sin problemas", em.filas(url, "select count(*) from supabase_migrations.schema_migrations") == [(65,)] and em.filas(url, "select count(*) from rma.verificar_integridad()") == [(0,)])
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            lista_api = httpx.get(f"{api}/api/orders", timeout=60)
            productos = httpx.get(f"{api}/api/admin/products", timeout=60)
            anotar("5", f"el backend lista solo las Órdenes conservadas {quedan} y 0 productos", lista_api.status_code == 200 and sorted(o["id"] for o in lista_api.json()) == quedan and productos.status_code == 200 and productos.json()["productos"] == [])
            anotar("5", "y abre cada una con sus finanzas", all(httpx.get(f"{api}/api/orders/{o}", timeout=60).status_code == 200 and httpx.get(f"{api}/api/orders/{o}/finances", timeout=60).status_code == 200 for o in quedan))
            categoria = httpx.post(f"{api}/api/admin/supply-categories", json={"usuario_id": "ADMIN-001", "nombre": "Batería"}, timeout=60)
            alta = httpx.post(f"{api}/api/admin/products", json={"usuario_id": "ADMIN-001", "nombre": "Batería iPhone 13 (ensayo)", "clase": "REPUESTO", "categoria_id": categoria.json().get("id")}, timeout=60)
            anotar("5", "y da de alta un producto nuevo (no heredado)", alta.status_code == 200 and alta.json()["producto"].get("heredado") in (False, None), alta.text[:200])
            o = httpx.post(f"{api}/api/orders", json={"usuario_id": "RECEP-001", "cliente": {"nombre_apellido": "Persona Nueva", "telefono": "341-0000009"}, "equipo": EQUIPO}, timeout=60)
            anotar("5", "y crea una Orden nueva (la numeración sigue)", o.status_code < 300, o.text[:200])
    except Exception:
        anotar("x", "excepción", False, traceback.format_exc())
    fallas = [x for x in em.resultados if not x["ok"]]
    for x in em.resultados:
        print(f"  {'OK   ' if x['ok'] else 'FALLA'} [{x['paso']}] {x['comprobacion']}" + (f" — {x['detalle'][:500]}" if not x["ok"] else ""))
    print(f"\nRESULTADO: {'OK' if not fallas else f'{len(fallas)} FALLAS'} ({len(em.resultados)} comprobaciones). Registros: {registro.parent}")
    if a.informe:
        Path(a.informe).write_text(json.dumps(em.resultados, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if not fallas else 1


if __name__ == "__main__":
    sys.exit(main())
