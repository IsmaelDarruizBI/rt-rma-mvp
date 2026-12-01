# ruff: noqa: E501  (SQL y mensajes largos)
"""Ensayo LOCAL del despliegue de UAT 1 (ajustes funcionales, catálogo de
reparaciones y catálogo maestro de modelos).

Solo contra un PostgreSQL local y descartable (la base
``rma_ensayo_inicializacion``, la del entorno ``ensayo-inicializacion``;
nunca ``rma_validacion`` ni Supabase):

1. Base «anterior», como el UAT: las 42 migraciones que tiene São Paulo, las
   cargas, Tipos heredados (los de desarrollo y los «Ficticio E2E»,
   inactivos) y una Orden PREVIA creada con el backend publicado
   (``0b63047``).
2. Con el backend anterior en marcha se aplican las 23 migraciones nuevas
   (la 21, VAL-37: el estado de la credencial de los usuarios; la 22 y la
   23, el catálogo de productos v2 y VAL-41): la Orden previa no cambia, el
   backend anterior sigue listándola y listando los insumos, los usuarios
   existentes quedan sin cambio obligatorio ni sesiones cerradas y los
   productos existentes quedan Repuestos heredados.
3. Backend nuevo (el árbol actual) sobre los datos anteriores, sin el
   catálogo: ``probar_ux_recepcion.py``, ``probar_macro_v14.py`` y
   ``probar_macro_integral.py`` (usan TR-001 y TR-002, que la
   inicialización elimina), cada uno con su línea de base, limpieza en
   ensayo y aplicada, y comparación; la vuelta atrás con lo que crea la
   versión nueva.
5. DEC-AJ-44: ``inicializar-uat`` (la CLI, con el backend detenido): vista
   previa sin escribir, aplicación con la huella y la cantidad de Órdenes
   confirmada, verificación y repetición sin cambios. Cero Órdenes, cero
   Tipos sin Categoría, 17 Categorías, 22 combinaciones, 433
   compatibilidades, la compatibilidad general y lo demás conservado.
6. Vuelta atrás inmediatamente después: el backend anterior lista las
   Órdenes (ninguna) y los Tipos.
7. Backend nuevo después de inicializar: Órdenes nuevas con trabajos
   compatibles (Apple por modelo; Diagnóstico y Limpieza Multimarca para un
   Samsung con modelo técnico y uno sin modelo), el Check-in, una Mesa
   editada con los Tipos nuevos y el catálogo cargado otra vez sin cambios.

8. Catálogo de productos v2 (despliegue conjunto con VAL-39 y VAL-40):
   VAL-41 de solo lectura (ningún producto con stock, reservas o historial
   es eliminable) y, con ``--tabla-maestra``, la carga del archivo
   definitivo (vista previa, importación, repetición), los saldos iniciales
   (vista previa, registro, repetición) y la edición desde Productos, que
   conserva SKU, ID, stock e historial. El archivo de la carga real vive
   fuera del repositorio: el ensayo solo informa conteos.

    app/backend/.venv/Scripts/python supabase/scripts/validacion_uat/ensayar_despliegue_uat1.py --admin-url postgresql://postgres@127.0.0.1:54329/postgres --anterior 0b63047 [--tabla-maestra <ruta fuera del repositorio>]

Datos ficticios. Sin credenciales: el servidor local confía en las
conexiones locales.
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

import ensayar_despliegue_ux as eux  # noqa: E402
import ensayar_limpieza_e2e as el  # noqa: E402
import ensayar_migracion_integral as em  # noqa: E402
from probar_macro_v14 import EQUIPO  # noqa: E402

em.PRIMERA_NUEVA = "20261123000100"
# DEC-AJ-44: la base del entorno ``ensayo-inicializacion`` (entornos.json).
em.BASE = "rma_ensayo_inicializacion"
anotar = em.anotar
PREVIA = el.PREVIA
NUEVAS = 23
ANTERIORES = 42
ENTORNO = "ensayo-inicializacion"
# La vista previa ejecuta la depuracion y la revierte: solo la secuencia de
# la auditoria (no transaccional) queda adelantada, con huecos sin efecto.
SECUENCIA_AUDITORIA = "secuencia cambio_configuracion_secuencia_seq"
# Como el UAT: Tipos «Ficticio E2E» inactivos de pruebas anteriores.
HEREDADOS_E2E = """
insert into rma.tipo_reparacion (codigo, nombre, precio, puntaje, garantia_dias, activo) values
  ('TR-004', 'Ficticio E2E 1', 1000, 1, 30, false),
  ('TR-005', 'Ficticio E2E 2', 1000, 1, 30, false)
on conflict (codigo) do nothing
"""
HUELLA_PREVIA = f"select to_jsonb(o) - 'modificado_en' - 'version' from rma.orden o where codigo = '{PREVIA}'"
# Órdenes que la versión anterior no puede leer (docs/DESPLIEGUE_UAT.md).
BLOQUEAN_VUELTA_ATRAS = """
select distinct o.codigo
  from rma.decision_cliente dc
  join rma.detalle_version dv on dv.id = dc.detalle_version_id
  join rma.detalle d on d.id = dv.detalle_id
  join rma.orden o on o.id = d.orden_id
 where dc.origen = 'TRABAJO_DE_RECEPCION'
"""


def cargar_catalogo(api: str, *extra: str) -> dict:
    """``scripts.catalogo_reparaciones cargar`` contra el backend del ensayo
    (local); devuelve el informe (vista previa y, con --aplicar, carga)."""
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as archivo:
        informe = Path(archivo.name)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.catalogo_reparaciones",
            "cargar",
            "--api",
            api,
            "--informe",
            str(informe),
            *extra,
        ],
        cwd=em.BACKEND,
        capture_output=True,
        check=False,
    )
    return json.loads(informe.read_text(encoding="utf-8"))


def inicializar(url: str, *extra: str) -> tuple[int, dict, str]:
    """``scripts.catalogo_reparaciones inicializar-uat`` (la CLI) contra la
    base del ensayo; la URL, solo en la variable de la sesión."""
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as archivo:
        informe = Path(archivo.name)
    informe.unlink()
    r = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.catalogo_reparaciones",
            "inicializar-uat",
            "--entorno",
            ENTORNO,
            "--usuario",
            "ADMIN-001",
            "--informe",
            str(informe),
            *extra,
        ],
        cwd=em.BACKEND,
        env={**os.environ, "RMA_CARGA_DATABASE_URL": url},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    datos = json.loads(informe.read_text(encoding="utf-8")) if informe.exists() else {}
    return r.returncode, datos, (r.stdout + r.stderr)[-1500:]


def cli_productos(url: str, *argumentos: str) -> tuple[int, dict, str]:
    """``scripts.catalogo_productos`` (la CLI) contra la base del ensayo."""
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as archivo:
        informe = Path(archivo.name)
    informe.unlink()
    r = subprocess.run(
        [sys.executable, "-m", "scripts.catalogo_productos", argumentos[0], "--entorno", ENTORNO, "--informe", str(informe), *argumentos[1:]],
        cwd=em.BACKEND,
        env={**os.environ, "RMA_CARGA_DATABASE_URL": url},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    datos = json.loads(informe.read_text(encoding="utf-8")) if informe.exists() else {}
    return r.returncode, datos, (r.stdout + r.stderr)[-1500:]


def _sin_auditoria(huella: dict) -> dict:
    return {k: v for k, v in huella.items() if k != SECUENCIA_AUDITORIA}


def _buscar(valor, clave):
    """Los valores de ``clave`` en cualquier nivel de una respuesta JSON."""
    if isinstance(valor, dict):
        for k, v in valor.items():
            if k == clave:
                yield v
            yield from _buscar(v, clave)
    elif isinstance(valor, list):
        for v in valor:
            yield from _buscar(v, clave)


def leer_todo(api: str, paso: str, que: str) -> None:
    """El backend indicado lista las Órdenes y lee cada una y sus finanzas."""
    import httpx

    listado = httpx.get(f"{api}/api/orders", timeout=60)
    anotar(paso, f"{que} lista las Órdenes", listado.status_code == 200, f"HTTP {listado.status_code}")
    codigos = [o["id"] for o in listado.json()] if listado.status_code == 200 else []
    errores = [
        c
        for c in codigos
        if httpx.get(f"{api}/api/orders/{c}", timeout=60).status_code != 200
        or httpx.get(f"{api}/api/orders/{c}/finances", timeout=60).status_code != 200
    ]
    anotar(paso, f"{que} lee cada una y sus finanzas ({len(codigos)})", codigos != [] and errores == [], str(errores))
    tipos = httpx.get(f"{api}/api/catalogs/repair-types", timeout=60)
    anotar(paso, f"{que} lista los tipos de reparación", tipos.status_code == 200, f"HTTP {tipos.status_code}")


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--admin-url", default="postgresql://postgres@127.0.0.1:54329/postgres")
    p.add_argument("--anterior", default="0b63047", help="commit del backend publicado")
    p.add_argument("--puerto", type=int, default=8791)
    p.add_argument("--informe")
    p.add_argument("--tabla-maestra", help="archivo definitivo de la carga del catálogo de productos (fuera del repositorio)")
    a = p.parse_args()
    carpeta = Path(tempfile.mkdtemp(prefix="rma-ensayo-uat1-"))
    registro = carpeta / "registro.txt"
    try:
        anterior = eux.exportar(a.anterior, carpeta / "anterior")
        url = em.preparar_base(a.admin_url)
        em.ejecutar(url, HEREDADOS_E2E)
        v = el.verificar(url)
        anotar("1", f"base anterior con {ANTERIORES} migraciones", v["migraciones"] == ANTERIORES and v["ordenes"] == 0, str(v))
        nuevas = [x.name for x in em.archivos_nuevos()]
        anotar("1", f"las {NUEVAS} migraciones nuevas, en orden", len(nuevas) == NUEVAS and nuevas == sorted(nuevas), str(nuevas))
        url_api = em.url_base(a.admin_url, em.BASE, usuario=em.ROL_API)

        import httpx

        with em.servidor(anterior, url_api, a.puerto + 1, registro) as api_anterior:
            r = httpx.post(
                f"{api_anterior}/api/orders",
                json={
                    "usuario_id": "RECEP-001",
                    "cliente": {"nombre_apellido": "Persona Previa", "telefono": "341-0000000"},
                    "equipo": EQUIPO,
                },
                timeout=30,
            )
            anotar("1", f"Orden previa {PREVIA} con el backend anterior", r.status_code < 300 and r.json().get("id") == PREVIA, r.text[:200])
            ((huella_previa,),) = em.filas(url, HUELLA_PREVIA)

            # 2. Las migraciones nuevas, con el backend anterior en marcha.
            for archivo in em.archivos_nuevos():
                em.ejecutar(url, archivo.read_text(encoding="utf-8"))
            versiones = ", ".join(f"('{x.name.split('_')[0]}')" for x in em.archivos_nuevos())
            em.ejecutar(url, f"insert into supabase_migrations.schema_migrations values {versiones}")
            v = el.verificar(url)
            anotar("2", f"{ANTERIORES + NUEVAS} migraciones, la Orden previa intacta", v["migraciones"] == ANTERIORES + NUEVAS and v["ordenes"] == 1, str(v))
            ((ahora,),) = em.filas(url, HUELLA_PREVIA)
            anotar(
                "2",
                "la Orden previa no cambió (las columnas nuevas, con su valor por defecto)",
                {k: ahora.get(k) for k in huella_previa} == huella_previa,
                str({k: (v, ahora.get(k)) for k, v in huella_previa.items() if ahora.get(k) != v})[:300],
            )
            anotar("2", "verificar_integridad() vacío", em.filas(url, "select * from rma.verificar_integridad()") == [])
            # VAL-37: la migración de usuarios no exige cambio ni cierra sesiones.
            anotar(
                "2",
                "los usuarios existentes, sin cambio obligatorio ni sesiones cerradas",
                em.filas(
                    url,
                    "select count(*) from rma.usuario where debe_cambiar_contrasena "
                    "or sesiones_desde is not null or contrasena_temporal_hasta is not null",
                ) == [(0,)],
            )
            leer_todo(api_anterior, "2", "el backend anterior, con el esquema nuevo,")
            insumos_viejo = httpx.get(f"{api_anterior}/api/admin/supplies", timeout=60)
            anotar("2", "el backend anterior lista los insumos con el catálogo v2", insumos_viejo.status_code == 200, f"HTTP {insumos_viejo.status_code}")
            anotar(
                "2",
                "catálogo v2: los productos existentes quedan Repuestos heredados",
                em.filas(url, "select count(*) from rma.insumo where not heredado or clase <> 'REPUESTO'") == [(0,)]
                and em.filas(url, "select count(*) from rma.insumo")[0][0] > 0,
            )

        # 3. Backend nuevo, sobre los datos anteriores (sin el catálogo).
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            anotar("3", "el catálogo todavía no está cargado", em.filas(url, "select count(*) from rma.clase_reparacion") == [(0,)])
            propuesta = httpx.post(f"{api}/api/admin/model-equivalences/propose", json={"usuario_id": "ADMIN-001"}, timeout=60)
            anotar("3", "las equivalencias se proponen (sin copias: ninguna)", propuesta.status_code == 200 and propuesta.json().get("productos") == 0, propuesta.text[:200])
            antes = el.huella(url)

            def vuelta_atras() -> None:
                """Con lo que creó la versión nueva: el backend anterior no lee
                una Orden con un trabajo de Recepción autorizado sin canal
                (DEC-AJ-29 y 30) y lee todas las demás. La consulta previa de
                la vuelta atrás las detecta a todas."""
                import httpx

                bloquean = {c for (c,) in em.filas(url, BLOQUEAN_VUELTA_ATRAS)}
                codigos = [o["id"] for o in httpx.get(f"{api}/api/orders", timeout=60).json()]
                with em.servidor(anterior, url_api, a.puerto + 2, registro) as viejo:
                    no_lee = {c for c in codigos if httpx.get(f"{viejo}/api/orders/{c}", timeout=60).status_code != 200}
                    listado = httpx.get(f"{viejo}/api/orders", timeout=60).status_code
                anotar(
                    "4",
                    f"el backend anterior no lee exactamente las Órdenes que detecta la consulta previa ({len(no_lee)} de {len(codigos)})",
                    no_lee == bloquean and bloquean != set(),
                    f"no lee {sorted(no_lee)}; la consulta detecta {sorted(bloquean)}",
                )
                anotar("4", "y con ellas no lista las Órdenes (500)", listado == 500, f"HTTP {listado}")

            eux.ciclo("3a", "probar_ux_recepcion.py", url, api, antes, registro, durante=vuelta_atras)
            eux.ciclo("3b", "probar_macro_v14.py", url, api, antes, registro)
            eux.ciclo("3c", "probar_macro_integral.py", url, api, antes, registro)
            v = el.verificar(url)
            anotar("3", "al final: la Orden previa y el stock conciliado", v["ordenes"] == 1 and all("concilia" in s for s in v["stock"]), str(v))
            anotar("4", "después de la limpieza, la consulta previa da cero", em.filas(url, BLOQUEAN_VUELTA_ATRAS) == [])

        # 4. Vuelta atrás después de la limpieza de los E2E.
        with em.servidor(anterior, url_api, a.puerto + 2, registro) as viejo:
            leer_todo(viejo, "4", "el backend anterior, después de la limpieza,")

        # 5. DEC-AJ-44: la inicialización de UAT 1 (backend detenido).
        url_admin = em.url_base(a.admin_url, em.BASE)
        tipos_antes = {c for (c,) in em.filas(url, "select codigo from rma.v_tipo_reparacion_sin_categoria")}
        clientes_antes = em.filas(url, "select codigo from rma.cliente order by codigo")
        modelos_antes = em.filas(url, "select id::text, codigo from rma.modelo_equipo order by codigo")
        usuarios_antes = em.filas(url, "select codigo, activo from rma.usuario order by codigo")
        ordenes_antes = em.filas(url, "select count(*) from rma.orden")[0][0]
        huella_base = el.huella(url)
        codigo, previa, salida = inicializar(url_admin)
        informe = previa.get("informe") or {}
        cat = (informe.get("catalogo") or {}).get("vista_previa") or {}
        anotar("5", "vista previa: termina bien", codigo == 0 and previa.get("aplicada") is False, salida)
        anotar("5", f"vista previa: las {ordenes_antes} Órdenes y sus datos", (informe.get("ordenes") or {}).get("cantidad") == ordenes_antes and (informe.get("eliminadas") or {}).get("orden") == ordenes_antes, str(informe.get("eliminadas"))[:300])
        anotar("5", f"vista previa: los {len(tipos_antes)} Tipos heredados, todos eliminables", {d["codigo"] for d in informe.get("tipos_heredados", [])} == tipos_antes and not informe.get("bloqueados"), str([(d["codigo"], d["estado"]) for d in informe.get("tipos_heredados", [])]))
        anotar(
            "5",
            "vista previa del catálogo: 17, 22, 433 y 2 generales, sin vínculos ni errores",
            cat.get("clases", {}).get("nuevas") == 17
            and cat.get("tipos_variante", {}).get("nuevas") == 22
            and cat.get("compatibilidades", {}).get("nuevas") == 433
            and cat.get("compatibilidad_general", {}).get("nuevas") == 2
            and cat.get("vinculos") == []
            and cat.get("errores") == [],
            str({k: cat.get(k) for k in ("clases", "tipos_variante", "compatibilidades", "compatibilidad_general", "errores")}),
        )
        despues_previa = el.huella(url)
        anotar("5", "la vista previa no escribe (solo adelanta la secuencia de la auditoría)", _sin_auditoria(despues_previa) == _sin_auditoria(huella_base) and em.filas(url, "select count(*) from rma.orden")[0][0] == ordenes_antes, str(el.diferencias(huella_base, despues_previa)))
        huella_base = _sin_auditoria(despues_previa)
        codigo, sin_huella, salida = inicializar(url_admin, "--aplicar", "--ordenes-descartables", str(ordenes_antes), "--autorizacion", "ENSAYO-DEC-AJ-44", "--respaldo", "local/ensayo")
        anotar("5", "sin la huella no se aplica", codigo == 2 and _sin_auditoria(el.huella(url)) == huella_base, salida[-300:])
        codigo, mal_contada, salida = inicializar(url_admin, "--aplicar", "--huella", previa.get("huella", ""), "--ordenes-descartables", str(ordenes_antes + 1), "--autorizacion", "ENSAYO-DEC-AJ-44", "--respaldo", "local/ensayo")
        anotar("5", "con otra cantidad de Órdenes no se aplica", codigo == 2 and _sin_auditoria(el.huella(url)) == huella_base, salida[-300:])
        codigo, aplicada, salida = inicializar(url_admin, "--aplicar", "--huella", previa.get("huella", ""), "--ordenes-descartables", str(ordenes_antes), "--autorizacion", "ENSAYO-DEC-AJ-44", "--respaldo", "local/ensayo")
        anotar("5", "aplicada, verificada en la transacción y repetida sin cambios", codigo == 0 and aplicada.get("aplicada") is True and (aplicada.get("verificacion") or {}).get("correcta") is True and aplicada.get("repeticion_sin_cambios") is True, salida)
        anotar(
            "5",
            "en la base: 0 Órdenes, 0 sin Categoría (solo TR-OTROS), 17, 3, 22, 433 y 2 generales",
            em.filas(
                url,
                """select (select count(*) from rma.orden), (select count(*) from rma.v_tipo_reparacion_sin_categoria),
                          (select string_agg(codigo, ',') from rma.tipo_reparacion where clase_reparacion_id is null),
                          (select count(*) from rma.clase_reparacion), (select count(*) from rma.variante_reparacion),
                          (select count(*) from rma.tipo_reparacion where clase_reparacion_id is not null),
                          (select count(*) from rma.compatibilidad_reparacion where activo),
                          (select count(*) from rma.tipo_reparacion where compatibilidad_general = 'MARCAS_NO_APPLE')""",
            )
            == [(0, 0, "TR-OTROS", 17, 3, 22, 433, 2)],
        )
        anotar(
            "5",
            "sin precios, puntajes ni insumos en las combinaciones nuevas",
            em.filas(
                url,
                """select (select count(*) from rma.precio_tipo_modelo p join rma.tipo_reparacion t on t.id = p.tipo_reparacion_id where t.clase_reparacion_id is not null),
                          (select count(*) from rma.tipo_reparacion where clase_reparacion_id is not null and puntaje > 0),
                          (select count(*) from rma.tipo_reparacion_insumo x join rma.tipo_reparacion t on t.id = x.tipo_reparacion_id where t.clase_reparacion_id is not null),
                          (select count(*) from rma.tipo_reparacion_requisito x join rma.tipo_reparacion t on t.id = x.tipo_reparacion_id where t.clase_reparacion_id is not null)""",
            )
            == [(0, 0, 0, 0)],
        )
        anotar("5", "Clientes, usuarios y modelos (con sus códigos) conservados", em.filas(url, "select codigo from rma.cliente order by codigo") == clientes_antes and em.filas(url, "select codigo, activo from rma.usuario order by codigo") == usuarios_antes and set(modelos_antes) <= set(em.filas(url, "select id::text, codigo from rma.modelo_equipo order by codigo")))
        nuevos = {c for (c,) in em.filas(url, "select codigo from rma.tipo_reparacion where clase_reparacion_id is not null")}
        anotar("5", "los códigos TR depurados no se reutilizan", not nuevos & tipos_antes, str(sorted(nuevos & tipos_antes)))
        anotar("5", "integridad y stock conciliado", em.filas(url, "select count(*) from rma.verificar_integridad()") == [(0,)] and all("concilia" in s for s in el.verificar(url)["stock"]))
        anotar("5", "auditada: una acción, la depuración de cada Tipo y la carga", em.filas(url, "select count(*) from rma.accion_usuario where operacion = 'INICIALIZACION_UAT1'") == [(1,)] and em.filas(url, "select count(*) from rma.cambio_configuracion where valor_nuevo like '%INICIALIZACION_UAT1%'") == [(len(tipos_antes),)] and em.filas(url, "select count(*) from rma.carga_catalogo_reparaciones") == [(1,)])
        codigo, otra, salida = inicializar(url_admin)
        anotar("5", "repetida: sin cambios", codigo == 0 and (otra.get("informe") or {}).get("sin_cambios") is True, salida[-300:])

        # 6. Vuelta atrás inmediatamente después de inicializar.
        with em.servidor(anterior, url_api, a.puerto + 2, registro) as viejo:
            listado = httpx.get(f"{viejo}/api/orders", timeout=60)
            anotar("6", "el backend anterior lista las Órdenes (ninguna)", listado.status_code == 200 and listado.json() == [], f"HTTP {listado.status_code}")
            tipos_viejo = httpx.get(f"{viejo}/api/catalogs/repair-types", timeout=60)
            listados = {t["id"] for t in tipos_viejo.json()} if tipos_viejo.status_code == 200 else set()
            anotar("6", "y los Tipos: las 22 combinaciones nuevas", tipos_viejo.status_code == 200 and nuevos <= listados, f"HTTP {tipos_viejo.status_code}; faltan {sorted(nuevos - listados)}")

        # 7. Backend nuevo después de inicializar.
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            tipos = {(t["clase_id"], t["variante_id"]): t for t in httpx.get(f"{api}/api/catalogs/repair-types", timeout=60).json() if t.get("clase_id")}
            anotar("7", "22 combinaciones; Diagnóstico y Limpieza Multimarca, generales", len(tipos) == 22 and tipos[("CR-016", "MULTIMARCA")]["compatibilidad_general"] == "MARCAS_NO_APPLE" and tipos[("CR-017", "MULTIMARCA")]["compatibilidad_general"] == "MARCAS_NO_APPLE")

            def orden(**equipo) -> str:
                r = httpx.post(
                    f"{api}/api/orders",
                    json={"usuario_id": "RECEP-001", "cliente": {"nombre_apellido": "Persona Ensayo", "telefono": "341-0000001"}, "equipo": {"falla_reportada": "No enciende.", **equipo}},
                    timeout=60,
                )
                anotar("7", f"Orden nueva de Cliente Externo ({equipo.get('marca') or equipo.get('modelo_tecnico_id')})", r.status_code < 300, r.text[:200])
                return r.json().get("id", "")

            def trabajo(orden_id: str, clave: tuple) -> int:
                return httpx.post(f"{api}/api/orders/{orden_id}/details", json={"usuario_id": "RECEP-001", "tipo_reparacion_id": tipos[clave]["id"]}, timeout=60).status_code

            iphone = orden(marca="Apple", modelo="iPhone 13", modelo_tecnico_id="MOD-0010")
            anotar("7", "iPhone 13: Batería y Diagnóstico Apple sí, Diagnóstico Multimarca no", trabajo(iphone, ("CR-001", "APPLE")) == 200 and trabajo(iphone, ("CR-016", "APPLE")) == 200 and trabajo(iphone, ("CR-016", "MULTIMARCA")) == 409)
            modelo = httpx.post(f"{api}/api/admin/device-models", json={"usuario_id": "ADMIN-001", "marca": "Samsung", "modelo": "Galaxy A54"}, timeout=60)
            anotar("7", "Administración da de alta un modelo Samsung", modelo.status_code == 200, modelo.text[:200])
            samsung = orden(marca="Samsung", modelo="Galaxy A54", modelo_tecnico_id=modelo.json().get("id"))
            anotar("7", "Samsung con modelo: Diagnóstico y Limpieza Multimarca sí, Batería Multimarca no", trabajo(samsung, ("CR-016", "MULTIMARCA")) == 200 and trabajo(samsung, ("CR-017", "MULTIMARCA")) == 200 and trabajo(samsung, ("CR-001", "MULTIMARCA")) == 409)
            motorola = orden(marca="Motorola", modelo="Moto sin catalogar")
            anotar("7", "Motorola sin modelo: Diagnóstico Multimarca sí, Diagnóstico Apple no", trabajo(motorola, ("CR-016", "MULTIMARCA")) == 200 and trabajo(motorola, ("CR-016", "APPLE")) == 409)
            checkin = httpx.post(f"{api}/api/orders/{iphone}/checkin", json={"usuario_id": "RECEP-001", "realizado": True, "observaciones": "Enciende (ensayo)."}, timeout=60)
            registros = [r for v in _buscar(checkin.json() if checkin.status_code == 200 else {}, "registros_checkin") for r in v]
            anotar("7", "el Check-in se registra con usuario y fecha", checkin.status_code == 200 and len(registros) == 1, checkin.text[:200])
            catalogo = httpx.get(f"{api}/api/admin/catalog", timeout=60).json()
            mesa = next(m for m in catalogo["mesas"] if m["id"] == "EST-001")
            nuevos_mesa = sorted({*mesa["tipos"], tipos[("CR-001", "APPLE")]["id"], tipos[("CR-016", "MULTIMARCA")]["id"]})
            r = httpx.put(f"{api}/api/admin/stations/EST-001/repair-types", json={"usuario_id": "ADMIN-001", "tipos": nuevos_mesa}, timeout=60)
            existentes = {t["id"] for t in httpx.get(f"{api}/api/catalogs/repair-types", timeout=60).json()}
            anotar("7", "la Mesa se edita con los Tipos nuevos, sin referencias inválidas", r.status_code == 200 and set(mesa["tipos"]) <= existentes, f"HTTP {r.status_code} {r.text[:200]}")
            otra_vez = cargar_catalogo(api)
            vp = otra_vez.get("vista_previa") or {}
            anotar("7", "el catálogo se carga otra vez sin duplicados ni cambios", vp.get("errores") == [] and not any((vp.get(k) or {}).get("nuevas") for k in ("clases", "variantes", "tipos_variante", "modelos", "compatibilidades", "compatibilidad_general")), str({k: vp.get(k) for k in ("tipos_variante", "compatibilidades", "compatibilidad_general")}))
        paso_8_catalogo_productos(a, url, url_admin, url_api)
    except Exception:
        anotar("x", "excepción", False, traceback.format_exc())
    fallas = [x for x in em.resultados if not x["ok"]]
    for x in em.resultados:
        print(f"  {'OK   ' if x['ok'] else 'FALLA'} [{x['paso']}] {x['comprobacion']}" + (f" — {x['detalle'][:400]}" if not x["ok"] else ""))
    print(f"\nRESULTADO: {'OK' if not fallas else f'{len(fallas)} FALLAS'} ({len(em.resultados)} comprobaciones). Registros: {carpeta}")
    if a.informe:
        Path(a.informe).write_text(json.dumps(em.resultados, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if not fallas else 1


def paso_8_catalogo_productos(a, url: str, url_admin: str, url_api: str) -> None:
    """VAL-41 de solo lectura y, con ``--tabla-maestra``, la carga del
    catálogo, los saldos iniciales y la edición desde Productos."""
    import csv
    from decimal import Decimal

    import httpx

    codigo, inv, salida = cli_productos(url_admin, "inventario-heredado")
    productos = inv.get("productos") or []
    con_algo = [d for d in productos if d.get("estado") == "ELIMINABLE" and (Decimal(str(d.get("stock_fisico") or 0)) != 0 or Decimal(str(d.get("stock_reservado") or 0)) > 0 or d.get("historial"))]
    anotar("8", f"VAL-41 (solo lectura): {inv.get('por_estado')}", codigo == 0 and productos != [], salida[-300:])
    anotar("8", "VAL-41: ningún producto con stock, reservas o historial es eliminable", con_algo == [], str([d.get("clave") for d in con_algo]))
    anotar("8", "VAL-41: lo que tiene stock requiere tratamiento", all(d.get("estado") == "REQUIERE_TRATAMIENTO" for d in productos if Decimal(str(d.get("stock_fisico") or 0)) != 0))
    if not a.tabla_maestra:
        return
    filas_archivo = list(csv.DictReader(open(a.tabla_maestra, encoding="utf-8-sig")))
    validas = [f for f in filas_archivo if f["estado_validacion"] == "VALIDADO" and f["clase"] != "SERVICIO"]
    declarado = sum((Decimal(f["cantidad_inicial"] or 0) for f in validas), Decimal(0))
    con_saldo = [f for f in validas if Decimal(f["cantidad_inicial"] or 0) > 0]
    ruta = str(Path(a.tabla_maestra).resolve())
    codigo, previa, salida = cli_productos(url_admin, "vista-previa", "--archivo", ruta)
    conteos = previa.get("conteos") or {}
    anotar("8", f"carga: vista previa con {len(validas)} productos nuevos y ninguno rechazado", codigo == 0 and conteos.get("nuevos") == len(validas) and conteos.get("rechazados") == 0, str(conteos))
    codigo, carga, salida = cli_productos(url_admin, "importar", "--archivo", ruta, "--usuario", "ADMIN-001", "--huella", previa.get("huella", ""), "--autorizacion", "ENSAYO-CATALOGO", "--respaldo", "local/ensayo")
    anotar("8", "carga: importada, todo o nada, con la huella", codigo == 0 and len((carga.get("creados") or {}).get("productos", [])) == len(validas), salida[-400:])
    codigo, otra, salida = cli_productos(url_admin, "vista-previa", "--archivo", ruta)
    anotar("8", "carga: repetida, sin nuevos", codigo == 0 and (otra.get("conteos") or {}).get("nuevos") == 0 and (otra.get("conteos") or {}).get("ya_existen") == len(validas), str(otra.get("conteos")))
    categorias = {(c, n) for c, n in em.filas(url, "select clase, nombre from rma.categoria_insumo where padre_id is null")}
    anotar("8", "categorías: Batería, Batería autoprogramable y los dos flex nuevos, sin «Baterías» duplicada", {("REPUESTO", "Batería"), ("REPUESTO", "Batería autoprogramable"), ("REPUESTO", "Flex de Power y Volumen"), ("REPUESTO", "Flex de Parlante y Sensor")} <= categorias and not {("REPUESTO", "Batería"), ("REPUESTO", "Baterías")} <= categorias, str(sorted(categorias)))
    skus = {f["sku_original"] for f in validas}
    en_base = {c: s for c, s in em.filas(url, "select codigo, stock_fisico from rma.insumo") if c in skus}
    anotar("8", "carga: cada SKU exacto como código, sin stock todavía", set(en_base) == skus and all(s == 0 for s in en_base.values()), f"faltan {sorted(skus - set(en_base))[:5]}")
    codigo, saldos, salida = cli_productos(url_admin, "saldos", "--archivo", ruta)
    sc = saldos.get("conteos") or {}
    anotar("8", f"saldos: vista previa {sc}", codigo == 0 and sc.get("REGISTRAR") == len(con_saldo) and sc.get("CERO") == len(validas) - len(con_saldo), salida[-300:])
    codigo, registro, salida = cli_productos(url_admin, "registrar-saldos", "--archivo", ruta, "--usuario", "ADMIN-001", "--huella", saldos.get("huella", ""), "--autorizacion", "ENSAYO-SALDOS", "--respaldo", "local/ensayo")
    anotar("8", "saldos: registrados como INGRESO auditados", codigo == 0 and len(registro.get("registrados") or []) == len(con_saldo), salida[-400:])
    en_base = {c: s for c, s in em.filas(url, "select codigo, stock_fisico from rma.insumo") if c in skus}
    anotar("8", f"saldos: el stock es el declarado ({declarado}), nunca las compras", sum(en_base.values(), Decimal(0)) == declarado, str(sum(en_base.values(), Decimal(0))))
    codigo, otra, salida = cli_productos(url_admin, "saldos", "--archivo", ruta)
    anotar("8", "saldos: repetidos, ya registrados", codigo == 0 and (otra.get("conteos") or {}).get("YA_REGISTRADO") == len(con_saldo) and "REGISTRAR" not in (otra.get("conteos") or {}), str(otra.get("conteos")))
    anotar("8", "integridad y stock conciliado después de la carga", em.filas(url, "select count(*) from rma.verificar_integridad()") == [(0,)] and all("concilia" in s for s in el.verificar(url)["stock"]))
    # Edición desde Configuración → Productos: conserva SKU, ID, stock e historial.
    with em.servidor(em.BACKEND, url_api, a.puerto, Path(tempfile.mkdtemp()) / "registro.txt") as api:
        lista = httpx.get(f"{api}/api/admin/products", timeout=60).json()["productos"]
        producto = next(x for x in lista if x["codigo"] == con_saldo[0]["sku_original"])
        clave = producto["id"]
        movimientos = em.filas(url, f"select count(*) from rma.movimiento_inventario m join rma.insumo i on i.id = m.insumo_id where i.clave = '{clave}'")
        cuerpo = {
            "usuario_id": "ADMIN-001",
            "nombre": producto["nombre"],
            "clase": producto["clase"],
            "categoria_id": producto["categoria_id"],
            "fabricante_id": producto["fabricante_id"],
            "caracteristicas": "Editado en el ensayo",
            "unidad": producto.get("unidad"),
            "marca_equipo": producto.get("marca_equipo"),
            "modelos_compatibles": producto.get("modelos_compatibles", []),
            "modelos_pendientes": producto.get("modelos_pendientes", []),
            "activo": True,
        }
        r = httpx.put(f"{api}/api/admin/products/{clave}", json=cuerpo, timeout=60)
        editado = r.json().get("producto", {}) if r.status_code == 200 else {}
        anotar(
            "8",
            "edición desde Productos: conserva SKU, ID y stock",
            r.status_code == 200 and editado.get("id") == clave and editado.get("codigo") == producto["codigo"] and Decimal(str(editado.get("stock_fisico"))) == Decimal(str(producto["stock_fisico"])) and editado.get("variante") == "Editado en el ensayo",
            r.text[:300],
        )
        anotar("8", "edición: el historial de movimientos no cambia y queda auditada", em.filas(url, f"select count(*) from rma.movimiento_inventario m join rma.insumo i on i.id = m.insumo_id where i.clave = '{clave}'") == movimientos and em.filas(url, f"select count(*) from rma.cambio_configuracion where entidad = 'INSUMO' and clave = '{clave}' and campo = 'variante'") == [(1,)])


if __name__ == "__main__":
    sys.exit(main())
