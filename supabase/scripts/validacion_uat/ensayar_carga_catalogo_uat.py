# ruff: noqa: E501  (SQL y mensajes largos)
"""Ensayo LOCAL de la carga del catálogo de productos y sus saldos iniciales
en el UAT después de la limpieza integral (01/12/2026, DESPLIEGUE_UAT.md §16).

Solo contra un PostgreSQL local y descartable (``rma_ensayo_inicializacion``,
entorno ``ensayo-inicializacion``; nunca ``rma_validacion`` ni Supabase):

1. Base como el UAT después de la limpieza: 65 migraciones, UAT 1
   inicializado, la Mesa con sus Tipos, dos Órdenes en uso y 0 productos
   (los heredados eliminados con ``reiniciar-inventario-heredado``).
2. Carga del archivo definitivo (``--tabla-maestra``, fuera del
   repositorio) por la CLI: vista previa, rechazos (sin autorización,
   huella distinta), importación auditada y repetición sin duplicar.
3. Saldos iniciales: vista previa, registro auditado (INGRESO por
   producto), repetición sin duplicar; el stock es el declarado.
4. Lo conservado: las dos Órdenes intactas, la Mesa, usuarios y
   configuración; integridad; el backend lista los productos.

    app/backend/.venv/Scripts/python supabase/scripts/validacion_uat/ensayar_carga_catalogo_uat.py --tabla-maestra <ruta fuera del repositorio>
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
import traceback
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ensayar_despliegue_uat1 as u1  # noqa: E402
import ensayar_migracion_integral as em  # noqa: E402
from probar_macro_v14 import EQUIPO  # noqa: E402

em.PRIMERA_NUEVA = "99999999"
em.BASE = "rma_ensayo_inicializacion"
anotar = em.anotar
CONSERVADAS = ("usuario", "usuario_rol", "permiso", "empresa", "mesa_trabajo", "mesa_tipo_reparacion", "tipo_reparacion", "clase_reparacion", "compatibilidad_reparacion", "modelo_equipo", "orden", "cliente", "equipo", "detalle", "recepcion")
HUELLA_ORDEN = "select codigo, md5((to_jsonb(o) - 'modificado_en' - 'version')::text) from rma.orden o order by codigo"


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--admin-url", default="postgresql://postgres@127.0.0.1:54329/postgres")
    p.add_argument("--tabla-maestra", required=True)
    p.add_argument("--puerto", type=int, default=8796)
    a = p.parse_args()
    registro = Path(tempfile.mkdtemp(prefix="rma-ensayo-carga-")) / "registro.txt"
    ruta = str(Path(a.tabla_maestra).resolve())
    filas = list(csv.DictReader(open(ruta, encoding="utf-8-sig")))
    validas = [f for f in filas if f["estado_validacion"] == "VALIDADO" and f["clase"] != "SERVICIO"]
    con_saldo = [f for f in validas if Decimal(f["cantidad_inicial"] or 0) > 0]
    declarado = sum((Decimal(f["cantidad_inicial"] or 0) for f in validas), Decimal(0))
    try:
        import httpx

        url = em.preparar_base(a.admin_url)
        url_admin = em.url_base(a.admin_url, em.BASE)
        url_api = em.url_base(a.admin_url, em.BASE, usuario=em.ROL_API)
        em.ejecutar(url, "update rma.insumo set heredado = true")
        codigo, previa, _ = u1.inicializar(url_admin)
        u1.inicializar(url_admin, "--aplicar", "--huella", previa.get("huella", ""), "--ordenes-descartables", "0", "--autorizacion", "ENSAYO", "--respaldo", "local/ensayo")
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            catalogo = httpx.get(f"{api}/api/admin/catalog", timeout=60).json()
            mesa = next(m for m in catalogo["mesas"] if m.get("activa", True))
            tipos = sorted(t["id"] for t in catalogo["tipos"] if t.get("activo", True) and t["id"] != "TR-OTROS")
            httpx.put(f"{api}/api/admin/stations/{mesa['id']}/repair-types", json={"usuario_id": "ADMIN-001", "tipos": tipos}, timeout=60)
            for n in (1, 2):
                httpx.post(f"{api}/api/orders", json={"usuario_id": "RECEP-001", "cliente": {"nombre_apellido": f"Persona Ensayo {n}", "telefono": f"341-000010{n}"}, "equipo": EQUIPO}, timeout=60)
        codigo, previa, _ = u1.cli_productos(url_admin, "reiniciar-inventario-heredado", "--usuario", "ADMIN-001")
        codigo, aplicada, salida = u1.cli_productos(url_admin, "reiniciar-inventario-heredado", "--usuario", "ADMIN-001", "--aplicar", "--huella", previa.get("huella", ""), "--autorizacion", "ENSAYO", "--respaldo", "local/ensayo")
        estado = em.filas(url, "select (select count(*) from rma.insumo), (select count(*) from rma.movimiento_inventario), (select count(*) from rma.orden), (select count(*) from rma.mesa_tipo_reparacion)")[0]
        anotar("1", f"base como el UAT después de la limpieza (insumos, movimientos, Órdenes, Mesa): {estado}", codigo == 0 and estado[0] == 0 and estado[1] == 0 and estado[2] == 2 and estado[3] == len(tipos), salida[-300:])
        antes = {t: em.filas(url, f"select count(*) from rma.{t}")[0][0] for t in CONSERVADAS}
        ordenes_antes = em.filas(url, HUELLA_ORDEN)

        # 2. Catálogo.
        codigo, previa, salida = u1.cli_productos(url_admin, "vista-previa", "--archivo", ruta)
        c = previa.get("conteos") or {}
        anotar("2", f"vista previa: {len(validas)} nuevos y 0 rechazados ({c})", codigo == 0 and c.get("nuevos") == len(validas) and c.get("rechazados") == 0 and c.get("ya_existen") == 0, salida[-300:])
        anotar("2", "la vista previa no escribe", em.filas(url, "select count(*) from rma.insumo") == [(0,)])
        codigo, _, salida = u1.cli_productos(url_admin, "importar", "--archivo", ruta, "--usuario", "ADMIN-001", "--huella", previa.get("huella", ""), "--autorizacion", " ", "--respaldo", "local/ensayo")
        anotar("2", "sin autorización no se importa", codigo == 2 and em.filas(url, "select count(*) from rma.insumo") == [(0,)], salida[-200:])
        codigo, _, salida = u1.cli_productos(url_admin, "importar", "--archivo", ruta, "--usuario", "ADMIN-001", "--huella", "0" * 64, "--autorizacion", "ENSAYO", "--respaldo", "local/ensayo")
        anotar("2", "con otra huella no se importa", codigo == 2 and "huella" in salida and em.filas(url, "select count(*) from rma.insumo") == [(0,)], salida[-200:])
        codigo, carga, salida = u1.cli_productos(url_admin, "importar", "--archivo", ruta, "--usuario", "ADMIN-001", "--huella", previa.get("huella", ""), "--autorizacion", "ENSAYO-CATALOGO", "--respaldo", "local/ensayo")
        anotar("2", f"importado: {len(validas)} productos, todo o nada", codigo == 0 and len((carga.get("creados") or {}).get("productos", [])) == len(validas) and em.filas(url, "select count(*) from rma.insumo") == [(len(validas),)], salida[-300:])
        auditoria = em.filas(url, "select respuesta from rma.accion_usuario where operacion = 'IMPORTACION_CATALOGO_PRODUCTOS'")
        datos = auditoria[0][0] if auditoria else {}
        anotar("2", "auditado: una acción con la autorización, el respaldo, la huella y el SHA-256 del archivo", len(auditoria) == 1 and datos.get("autorizacion") == "ENSAYO-CATALOGO" and datos.get("respaldo") == "local/ensayo" and len(datos.get("archivo_sha256", "")) == 64)
        anotar("2", "cada alta auditada en la configuración", em.filas(url, "select count(distinct clave) from rma.cambio_configuracion where entidad = 'INSUMO' and campo = 'codigo'")[0][0] == len(validas))
        codigo, otra, salida = u1.cli_productos(url_admin, "vista-previa", "--archivo", ruta)
        codigo2, repetida, salida2 = u1.cli_productos(url_admin, "importar", "--archivo", ruta, "--usuario", "ADMIN-001", "--huella", otra.get("huella", ""), "--autorizacion", "ENSAYO-REPETIDA", "--respaldo", "local/ensayo")
        anotar("2", "repetida: 0 nuevos y ningún producto duplicado", (otra.get("conteos") or {}).get("nuevos") == 0 and (otra.get("conteos") or {}).get("ya_existen") == len(validas) and codigo2 == 0 and (repetida.get("creados") or {}).get("productos") == [] and em.filas(url, "select count(*) from rma.insumo") == [(len(validas),)], salida2[-300:])
        anotar("2", "categorías: Batería y Batería autoprogramable, los dos flex nuevos, sin duplicar", em.filas(url, "select count(*), count(distinct (clase, lower(nombre))) from rma.categoria_insumo where padre_id is null")[0][0] == em.filas(url, "select count(distinct (clase, lower(nombre))) from rma.categoria_insumo where padre_id is null")[0][0] and em.filas(url, "select count(*) from rma.categoria_insumo where nombre in ('Batería', 'Batería autoprogramable', 'Flex de Power y Volumen', 'Flex de Parlante y Sensor')") == [(4,)])

        # 3. Saldos iniciales.
        codigo, saldos, salida = u1.cli_productos(url_admin, "saldos", "--archivo", ruta)
        sc = saldos.get("conteos") or {}
        anotar("3", f"vista previa de saldos: {sc}", codigo == 0 and sc.get("REGISTRAR") == len(con_saldo) and sc.get("CERO") == len(validas) - len(con_saldo), salida[-300:])
        codigo, reg, salida = u1.cli_productos(url_admin, "registrar-saldos", "--archivo", ruta, "--usuario", "ADMIN-001", "--huella", saldos.get("huella", ""), "--autorizacion", "ENSAYO-SALDOS", "--respaldo", "local/ensayo")
        anotar("3", f"registrados {len(con_saldo)} INGRESO, auditados", codigo == 0 and len(reg.get("registrados") or []) == len(con_saldo) and em.filas(url, "select count(*) from rma.movimiento_inventario where tipo = 'INGRESO' and referencia like 'INV-INICIAL-%' and usuario_id is not null") == [(len(con_saldo),)] and em.filas(url, "select count(*) from rma.accion_usuario where operacion = 'SALDOS_INICIALES_CATALOGO'") == [(1,)], salida[-300:])
        anotar("3", f"el stock es el declarado ({declarado}), nunca las compras", em.filas(url, "select coalesce(sum(stock_fisico), 0) from rma.insumo")[0][0] == declarado)
        codigo, otra, _ = u1.cli_productos(url_admin, "saldos", "--archivo", ruta)
        codigo2, repetido, salida2 = u1.cli_productos(url_admin, "registrar-saldos", "--archivo", ruta, "--usuario", "ADMIN-001", "--huella", otra.get("huella", ""), "--autorizacion", "ENSAYO-REPETIDA", "--respaldo", "local/ensayo")
        anotar("3", "repetidos: ya registrados y ningún saldo duplicado", (otra.get("conteos") or {}).get("YA_REGISTRADO") == len(con_saldo) and codigo2 == 0 and repetido.get("registrados") == [] and em.filas(url, "select count(*) from rma.movimiento_inventario") == [(len(con_saldo),)] and em.filas(url, "select coalesce(sum(stock_fisico), 0) from rma.insumo")[0][0] == declarado, salida2[-300:])

        # 4. Lo conservado.
        despues = {t: em.filas(url, f"select count(*) from rma.{t}")[0][0] for t in CONSERVADAS}
        anotar("4", "Órdenes, Mesa, usuarios y configuración sin cambios", despues == antes and em.filas(url, HUELLA_ORDEN) == ordenes_antes, str({k: (antes[k], despues[k]) for k in antes if antes[k] != despues[k]}))
        anotar("4", "integridad sin problemas y stock conciliado", em.filas(url, "select count(*) from rma.verificar_integridad()") == [(0,)] and em.filas(url, "select count(*) from rma.v_conciliacion_inventario where not concilia") == [(0,)])
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            productos = httpx.get(f"{api}/api/admin/products", timeout=60).json()["productos"]
            anotar("4", f"el backend lista los {len(validas)} productos (SKU exacto como código)", len(productos) == len(validas) and {x["codigo"] for x in productos} == {f["sku_original"] for f in validas})
    except Exception:
        anotar("x", "excepción", False, traceback.format_exc())
    fallas = [x for x in em.resultados if not x["ok"]]
    for x in em.resultados:
        print(f"  {'OK   ' if x['ok'] else 'FALLA'} [{x['paso']}] {x['comprobacion']}" + (f" — {x['detalle'][:500]}" if not x["ok"] else ""))
    print(f"\nRESULTADO: {'OK' if not fallas else f'{len(fallas)} FALLAS'} ({len(em.resultados)} comprobaciones). Registros: {registro.parent}")
    return 0 if not fallas else 1


if __name__ == "__main__":
    json.dumps({})
    sys.exit(main())
