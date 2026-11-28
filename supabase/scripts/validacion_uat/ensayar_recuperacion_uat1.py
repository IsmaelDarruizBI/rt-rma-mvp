# ruff: noqa: E501  (SQL y mensajes largos)
"""Ensayo LOCAL de la recuperación de UAT 1 (docs/DESPLIEGUE_UAT.md,
sección 13.2), sobre bases descartables (nunca rma_validacion ni Supabase).

1. Despliegue como en el UAT: 42 migraciones y una Orden PREVIA del backend
   publicado (0b63047); las 16 nuevas; carga del catálogo; E2E de UX con su
   limpieza. La consulta de bloqueo da cero.
2. Punto de recuperación: el respaldo POSTERIOR al despliegue (58
   migraciones, sin Órdenes de Recepción). Aquí una copia completa de la
   base: el respaldo real lo hace el Job y lo restaura restaurar.sh, ya
   ensayados aparte (docs/RESPALDOS.md).
3. Uso posterior (la pasada manual): Órdenes de Cliente Externo con trabajos
   de Recepción. La versión nueva las lee todas (corrección hacia
   adelante); 0b63047 no lista ninguna.
4. Diagnóstico, en copias: qué más no lee 0b63047. Con el canal de las
   autorizaciones completado, siguen fallando las Órdenes cuyo comprobante
   emitido (inmutable) guarda un trabajo sin canal; con las dos cosas
   completadas, lee todo. Corregir datos para volver atrás exigiría alterar
   documentos emitidos: no se hace.
5. Lo que se perdería: 04_posteriores_al_respaldo.sql frente a la diferencia
   real con el punto de recuperación.
6. Restauración del punto de recuperación: la base vuelve exacta, la
   consulta da cero y las dos versiones leen todo (la vuelta atrás ya es
   segura).

    app/backend/.venv/Scripts/python supabase/scripts/validacion_uat/ensayar_recuperacion_uat1.py --admin-url postgresql://postgres@127.0.0.1:54329/postgres
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ensayar_despliegue_uat1 as uat1  # noqa: E402
import ensayar_despliegue_ux as eux  # noqa: E402
import ensayar_limpieza_e2e as el  # noqa: E402
import ensayar_migracion_integral as em  # noqa: E402
from probar_macro_v14 import EQUIPO  # noqa: E402

em.PRIMERA_NUEVA = "20261123000100"
em.BASE = "rma_ensayo_recuperacion"
RESPALDO = em.BASE + "_respaldo"
DIAGNOSTICO = em.BASE + "_diagnostico"
anotar = em.anotar
PREVIA = el.PREVIA
SQL_POSTERIORES = em.RAIZ / "supabase" / "scripts" / "catalogo_uat" / "04_posteriores_al_respaldo.sql"


def copiar(admin: str, origen: str, destino: str) -> str:
    """Copia completa (CREATE DATABASE … TEMPLATE): sin conexiones abiertas."""
    psycopg = em._psycopg()
    with psycopg.connect(admin, autocommit=True) as conexion:
        conexion.execute(f"drop database if exists {destino} with (force)")
        conexion.execute(f"create database {destino} template {origen}")
    return em.url_base(admin, destino)


def borrar(admin: str, *nombres: str) -> None:
    psycopg = em._psycopg()
    with psycopg.connect(admin, autocommit=True) as conexion:
        for nombre in nombres:
            conexion.execute(f"drop database if exists {nombre} with (force)")


def lee_cada_una(api: str, codigos: list[str]) -> dict[str, int]:
    import httpx

    return {
        c: max(
            httpx.get(f"{api}/api/orders/{c}", timeout=60).status_code,
            httpx.get(f"{api}/api/orders/{c}/finances", timeout=60).status_code,
        )
        for c in codigos
    }


def codigos(url: str) -> list[str]:
    return [c for (c,) in em.filas(url, "select codigo from rma.orden order by codigo")]


def bloquean(url: str) -> set[str]:
    return {c for (c,) in em.filas(url, uat1.BLOQUEAN_VUELTA_ATRAS)}


def posteriores(url: str, corte: str) -> dict:
    texto = SQL_POSTERIORES.read_text(encoding="utf-8").replace("2000-01-01 00:00:00+00", corte)
    ((valor,),) = em.filas(url, texto)
    return json.loads(valor)


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--admin-url", default="postgresql://postgres@127.0.0.1:54329/postgres")
    p.add_argument("--anterior", default="0b63047")
    p.add_argument("--puerto", type=int, default=8794)
    p.add_argument("--informe")
    a = p.parse_args()
    carpeta = Path(tempfile.mkdtemp(prefix="rma-ensayo-recuperacion-"))
    registro = carpeta / "registro.txt"
    try:
        import httpx

        anterior = eux.exportar(a.anterior, carpeta / "anterior")
        url = em.preparar_base(a.admin_url)
        url_api = em.url_base(a.admin_url, em.BASE, usuario=em.ROL_API)

        # 1. Despliegue.
        with em.servidor(anterior, url_api, a.puerto + 1, registro) as viejo:
            r = httpx.post(
                f"{viejo}/api/orders",
                json={"usuario_id": "RECEP-001", "cliente": {"nombre_apellido": "Persona Previa", "telefono": "341-0000000"}, "equipo": EQUIPO},
                timeout=30,
            )
            anotar("1", f"Orden previa {PREVIA} con {a.anterior}", r.status_code < 300, r.text[:200])
        for archivo in em.archivos_nuevos():
            em.ejecutar(url, archivo.read_text(encoding="utf-8"))
        em.ejecutar(url, "insert into supabase_migrations.schema_migrations values " + ", ".join(f"('{x.name.split('_')[0]}')" for x in em.archivos_nuevos()))
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            uat1.cargar_catalogo(api, "--aplicar")
            anotar("1", "catálogo cargado", em.filas(url, "select count(*) from rma.compatibilidad_reparacion where activo") == [(379,)])
            eux.ciclo("1", "probar_ux_recepcion.py", url, api, el.huella(url), registro)
        anotar("1", "después del despliegue la consulta de bloqueo da cero", bloquean(url) == set())

        # 2. Punto de recuperación (respaldo posterior al despliegue).
        ((corte,),) = em.filas(url, "select to_char(now() at time zone 'utc', 'YYYY-MM-DD HH24:MI:SS.US') || '+00'")
        copiar(a.admin_url, em.BASE, RESPALDO)
        huella_respaldo = el.huella(url)
        ordenes_respaldo = codigos(url)
        anotar("2", f"punto de recuperación: 58 migraciones y solo {PREVIA}", em.filas(url, "select count(*) from supabase_migrations.schema_migrations") == [(58,)] and ordenes_respaldo == [PREVIA], str(ordenes_respaldo))

        # 3. Uso posterior.
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            el.e2e("3", "probar_ux_recepcion.py", api, carpeta / "3-uso.txt", "--escribir", "--ordenes-previas", PREVIA)
            todas = codigos(url)
            nueva = lee_cada_una(api, todas)
            anotar("3", f"la versión nueva lee las {len(todas)} Órdenes (corrección hacia adelante)", httpx.get(f"{api}/api/orders", timeout=60).status_code == 200 and set(nueva.values()) == {200}, str(nueva))
        bloqueo = bloquean(url)
        anotar("3", f"el uso posterior deja Órdenes que bloquean la vuelta atrás ({len(bloqueo)})", bloqueo != set(), str(sorted(bloqueo)))
        with em.servidor(anterior, url_api, a.puerto + 1, registro) as viejo:
            listado = httpx.get(f"{viejo}/api/orders", timeout=60).status_code
            no_lee = {c for c, s in lee_cada_una(viejo, todas).items() if s != 200}
        anotar("3", f"{a.anterior} no lista ninguna (500) y no lee exactamente las bloqueantes", listado == 500 and no_lee == bloqueo, f"listado {listado}; no lee {sorted(no_lee)}")

        # 4. Diagnóstico, en copias descartables: ¿qué más no lee 0b63047?
        url_diagnostico = copiar(a.admin_url, em.BASE, DIAGNOSTICO)
        url_diagnostico_api = em.url_base(a.admin_url, DIAGNOSTICO, usuario=em.ROL_API)
        con_documento = {
            c
            for (c,) in em.filas(
                url_diagnostico,
                """select distinct o.codigo from rma.documento_emitido d join rma.orden o on o.id = d.orden_id
                    where d.contenido::text like '%"canal": null%'""",
            )
        }
        # 4a. Solo las autorizaciones con el canal completado.
        em.ejecutar(
            url_diagnostico,
            "set session_replication_role = replica; "
            "alter table rma.decision_cliente drop constraint decision_cliente_canal_segun_origen; "
            "update rma.decision_cliente set canal = 'PRESENCIAL' where canal is null",
        )
        with em.servidor(anterior, url_diagnostico_api, a.puerto + 2, registro) as viejo:
            no_lee = {c for c, s in lee_cada_una(viejo, todas).items() if s != 200}
        anotar(
            "4",
            "con el canal de las autorizaciones completado, siguen sin leerse exactamente las Órdenes cuyo comprobante emitido (inmutable) guarda un trabajo sin canal",
            no_lee == con_documento and no_lee != set(),
            f"no lee {sorted(no_lee)}; con documento {sorted(con_documento)}",
        )
        # 4b. Tambien el contenido de los documentos (solo para el diagnostico).
        em.ejecutar(
            url_diagnostico,
            "set session_replication_role = replica; "
            """update rma.documento_emitido set contenido = replace(contenido::text, '"canal": null', '"canal": "PRESENCIAL"')::jsonb
                where contenido::text like '%"canal": null%'""",
        )
        with em.servidor(anterior, url_diagnostico_api, a.puerto + 2, registro) as viejo:
            listado = httpx.get(f"{viejo}/api/orders", timeout=60).status_code
            lee = lee_cada_una(viejo, todas)
        anotar("4", f"con las dos completadas, {a.anterior} lista y lee todas: no hay una tercera incompatibilidad", listado == 200 and set(lee.values()) == {200}, f"listado {listado}; {lee}")
        borrar(a.admin_url, DIAGNOSTICO)

        # 5. Lo que se perdería al restaurar.
        informe = posteriores(url, corte)
        despues = el.huella(url)
        cambiadas = {t for t in despues if not t.startswith("secuencia") and despues[t] != huella_respaldo.get(t)}
        informadas = {t["tabla"] for t in informe["tablas_con_cambios"]}
        sin_tiempo = {t["tabla"] for t in informe["sin_columna_de_tiempo"]}
        anotar("5", "04 informa cada tabla que cambió (o la lista como sin columna de tiempo)", cambiadas <= informadas | sin_tiempo, f"no informadas: {sorted(cambiadas - informadas - sin_tiempo)}")
        anotar("5", "04 lista las Órdenes posteriores", set(informe["ordenes_posteriores"]) == set(todas) - set(ordenes_respaldo), str(informe["ordenes_posteriores"]))
        anotar("5", "04 lista las que bloquean la vuelta atrás", set(informe["bloquean_vuelta_atras"]) == bloqueo)
        sin_tiempo_cambiadas = sorted(cambiadas & sin_tiempo)
        anotar("5", f"tablas sin columna de tiempo que cambiaron (se comparan con el manifiesto): {sin_tiempo_cambiadas}", True)

        # 6. Restauración del punto de recuperación.
        borrar(a.admin_url, em.BASE)
        copiar(a.admin_url, RESPALDO, em.BASE)
        anotar("6", "la base restaurada es idéntica al punto de recuperación", el.huella(url) == huella_respaldo)
        anotar("6", "la consulta de bloqueo da cero", bloquean(url) == set())
        anotar("6", "verificar_integridad() vacío", em.filas(url, "select * from rma.verificar_integridad()") == [])
        with em.servidor(anterior, url_api, a.puerto + 1, registro) as viejo:
            uat1.leer_todo(viejo, "6", f"{a.anterior} (vuelta atrás, después de restaurar)")
        with em.servidor(em.BACKEND, url_api, a.puerto, registro) as api:
            uat1.leer_todo(api, "6", "la versión nueva (después de restaurar)")
    except Exception:
        anotar("x", "excepción", False, traceback.format_exc())
    finally:
        borrar(a.admin_url, DIAGNOSTICO, RESPALDO, em.BASE)
    fallas = [x for x in em.resultados if not x["ok"]]
    for x in em.resultados:
        print(f"  {'OK   ' if x['ok'] else 'FALLA'} [{x['paso']}] {x['comprobacion']}" + (f" — {x['detalle'][:400]}" if not x["ok"] else ""))
    print(f"\nRESULTADO: {'OK' if not fallas else f'{len(fallas)} FALLAS'} ({len(em.resultados)} comprobaciones). Registros: {carpeta}")
    if a.informe:
        Path(a.informe).write_text(json.dumps(em.resultados, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if not fallas else 1


if __name__ == "__main__":
    sys.exit(main())
