# ruff: noqa: E501  (SQL y mensajes largos)
"""Ensayo LOCAL del despliegue de UAT 1 (ajustes funcionales, catálogo de
reparaciones y catálogo maestro de modelos).

Solo contra un PostgreSQL local y descartable (la base ``rma_ensayo_uat1``;
nunca ``rma_validacion`` ni Supabase):

1. Base «anterior»: las 42 migraciones que tiene São Paulo, las cargas y una
   Orden PREVIA creada con el backend publicado (``0b63047``).
2. Con el backend anterior en marcha se aplican las 17 migraciones nuevas:
   la Orden previa no cambia y el backend anterior sigue listándola.
3. Backend nuevo (el árbol actual): la carga del catálogo de reparaciones
   (vista previa, aplicación y repetición sin cambios) y las equivalencias;
   después ``probar_ux_recepcion.py``, ``probar_macro_v14.py`` y
   ``probar_macro_integral.py``, cada uno con su línea de base, limpieza en
   ensayo y aplicada, y comparación.
4. Vuelta atrás: el backend anterior lista y lee las Órdenes que crea la
   versión nueva, con el catálogo ya cargado.

    app/backend/.venv/Scripts/python supabase/scripts/validacion_uat/ensayar_despliegue_uat1.py --admin-url postgresql://postgres@127.0.0.1:54329/postgres --anterior 0b63047

Datos ficticios. Sin credenciales: el servidor local confía en las
conexiones locales.
"""

from __future__ import annotations

import argparse
import json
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
em.BASE = "rma_ensayo_uat1"
anotar = em.anotar
PREVIA = el.PREVIA
NUEVAS = 17
ANTERIORES = 42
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
    a = p.parse_args()
    carpeta = Path(tempfile.mkdtemp(prefix="rma-ensayo-uat1-"))
    registro = carpeta / "registro.txt"
    try:
        anterior = eux.exportar(a.anterior, carpeta / "anterior")
        url = em.preparar_base(a.admin_url)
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
            leer_todo(api_anterior, "2", "el backend anterior, con el esquema nuevo,")

        # 3. Backend nuevo.
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            previa = cargar_catalogo(api)
            vp = previa.get("vista_previa") or {}
            anotar(
                "3",
                "vista previa: 15 Tipos, 18 combinaciones y 379 compatibilidades, sin errores",
                vp.get("clases", {}).get("nuevas") == 15
                and vp.get("tipos_variante", {}).get("nuevas") == 18
                and vp.get("compatibilidades", {}).get("nuevas") == 379
                and vp.get("errores") == [],
                str({k: vp.get(k) for k in ("clases", "tipos_variante", "compatibilidades", "errores")}),
            )
            anotar("3", "la vista previa no escribe", em.filas(url, "select count(*) from rma.clase_reparacion") == [(0,)])
            aplicada = cargar_catalogo(api, "--aplicar")
            anotar("3", "carga aplicada", (aplicada.get("carga") or {}).get("aplicada") is True, str(aplicada.get("carga"))[:300])
            repetida = cargar_catalogo(api, "--aplicar")
            anotar("3", "repetirla no cambia nada", (repetida.get("carga") or {}).get("aplicada") is False, str(repetida.get("carga"))[:300])
            anotar(
                "3",
                "en la base: 15, 18 y 379; ningún precio ni puntaje nuevo",
                em.filas(
                    url,
                    """select (select count(*) from rma.clase_reparacion),
                              (select count(*) from rma.tipo_reparacion where clase_reparacion_id is not null),
                              (select count(*) from rma.compatibilidad_reparacion where activo),
                              (select count(*) from rma.precio_tipo_modelo p join rma.tipo_reparacion t on t.id = p.tipo_reparacion_id where t.clase_reparacion_id is not null),
                              (select count(*) from rma.tipo_reparacion where clase_reparacion_id is not null and puntaje > 0)""",
                )
                == [(15, 18, 379, 0, 0)],
            )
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

        # 4. Vuelta atrás después de la limpieza, con el catálogo cargado.
        with em.servidor(anterior, url_api, a.puerto + 2, registro) as viejo:
            leer_todo(viejo, "4", "el backend anterior, después de la limpieza y con el catálogo,")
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
