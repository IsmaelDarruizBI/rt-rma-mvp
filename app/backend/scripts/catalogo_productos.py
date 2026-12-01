# ruff: noqa: E501  (mensajes largos)
"""Importacion del catalogo de productos normalizado (DEC-AJ-55).

Desde ``app/backend``::

    python -m scripts.catalogo_productos vista-previa --entorno rma_validacion \\
        --archivo catalogo_normalizado.csv [--informe vista_previa.json]
    python -m scripts.catalogo_productos importar --entorno rma_validacion \\
        --archivo catalogo_normalizado.csv --usuario ADMIN-… \\
        --huella H --autorizacion REF [--respaldo R]

- **Solo entornos locales por ahora:** un entorno remoto (UAT) se rechaza
  antes de conectarse; habilitarlo es una decision aparte. El entorno y la
  URL (``RMA_CARGA_DATABASE_URL``) se validan como en
  ``scripts.carga_entorno``.
- **Vista previa obligatoria:** conteos, filas rechazadas, duplicados,
  modelos no reconocidos, compatibilidades pendientes, categorias y marcas
  a crear, y la huella. Corre en una transaccion de solo lectura.
- **Importar** exige la huella de la vista previa y la autorizacion (y el
  respaldo, si el entorno lo pide). Una transaccion SERIALIZABLE, todo o
  nada; la huella se recalcula adentro. Idempotente: repetida, no crea nada.
- **No inventa:** las categorias, marcas y compatibilidades salen del
  archivo normalizado (revisado con el negocio); las compras historicas no
  se importan.

Conciliacion con las compras y Excel para el negocio (solo lectura)::

    python -m scripts.catalogo_productos conciliar --entorno rma_validacion \
        --archivo tabla_maestra.csv --compras compras.csv --excel revision.xlsx

Saldos iniciales (despues de importar el catalogo; nunca las compras)::

    python -m scripts.catalogo_productos saldos --entorno E --archivo tabla_maestra.csv
    python -m scripts.catalogo_productos registrar-saldos --entorno E \
        --archivo tabla_maestra.csv --usuario ADMIN-… --huella H \
        --autorizacion REF --respaldo R

``registrar-saldos`` registra un INGRESO auditado por producto (referencia
``INV-INICIAL-<fecha>``, idempotente) solo si el producto no tiene stock ni
movimientos; el resto queda para conciliar.

VAL-41 (DEC-AJ-56), depuracion del catalogo heredado::

    python -m scripts.catalogo_productos inventario-heredado --entorno E \
        [--informe inventario.json]
    python -m scripts.catalogo_productos depurar-heredado --entorno E \
        --usuario ADMIN-… --huella H --autorizacion REF --respaldo R

``inventario-heredado`` es de solo lectura. ``depurar-heredado`` exige la
huella del inventario, la autorizacion y el respaldo previo, en una
transaccion SERIALIZABLE con verificacion de integridad; idempotente. Solo
entornos locales: nunca una eliminacion real en UAT ni en produccion.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from app.application.conciliacion_catalogo import (
    COLUMNAS_COMPRAS,
    conciliar,
    escribir_excel,
)
from app.application.depuracion_productos import (
    DepuracionRechazada,
    depurar,
    inventario,
)
from app.application.importacion_productos import (
    COLUMNAS,
    ImportacionRechazada,
    importar,
    leer_categorias_base,
    leer_reglas,
    registrar_saldos,
    vista_previa,
    vista_previa_saldos,
)

from . import carga_entorno as entorno_mod

DATOS = (
    Path(__file__).resolve().parents[1]
    / "app"
    / "datos"
    / "catalogo_productos"
)
REGLAS = DATOS / "compatibilidades_compartidas.json"
CATEGORIAS_BASE = DATOS / "categorias_base.json"
OBLIGATORIAS = ("clase", "categoria")
# Una de las dos: el nombre original del inventario (tabla maestra) o la
# descripcion original (formato anterior).
ORIGEN = ("nombre_original", "descripcion_original")


def _leer_csv(ruta: Path) -> tuple[list[str], list[dict]]:
    texto = ruta.read_text(encoding="utf-8-sig")
    lector = csv.DictReader(io.StringIO(texto))
    return list(lector.fieldnames or []), [dict(fila) for fila in lector]


def leer_archivo(ruta: Path) -> list[dict]:
    columnas, filas = _leer_csv(ruta)
    faltan = [c for c in OBLIGATORIAS if c not in columnas]
    if not any(c in columnas for c in ORIGEN):
        faltan.append(" o ".join(ORIGEN))
    if faltan:
        raise entorno_mod.Rechazo(
            f"El archivo no tiene las columnas {', '.join(faltan)} (formato normalizado: {', '.join(COLUMNAS)})."
        )
    return filas


def leer_compras(ruta: Path) -> list[dict]:
    columnas, filas = _leer_csv(ruta)
    faltan = [
        c for c in ("sku", "descripcion", "cantidad") if c not in columnas
    ]
    if faltan:
        raise entorno_mod.Rechazo(
            f"Las compras no tienen las columnas {', '.join(faltan)} (formato normalizado: {', '.join(COLUMNAS_COMPRAS)})."
        )
    return filas


def reglas():
    return leer_reglas(json.loads(REGLAS.read_text(encoding="utf-8")))


def categorias_base():
    return leer_categorias_base(
        json.loads(CATEGORIAS_BASE.read_text(encoding="utf-8"))
    )


def _contexto(nombre: str):
    from app.application import construir_contexto

    entorno = entorno_mod.entorno_permitido(
        nombre, entorno_mod.leer_entornos()
    )
    if entorno.solo_lectura:
        raise entorno_mod.Rechazo(f"«{entorno.nombre}» es solo de lectura.")
    if entorno.remoto and not (
        entorno.exige_respaldo and entorno.exige_usuario_vinculado
    ):
        # Remoto solo con respaldo y usuario vinculado obligatorios (el UAT).
        raise entorno_mod.Rechazo(
            f"«{entorno.nombre}» es remoto sin respaldo ni usuario vinculado obligatorios: no se habilita."
        )
    url = entorno_mod.url_del_entorno()
    entorno_mod.verificar_url(entorno, url)
    if entorno.remoto:
        # Antes de cualquier escritura: el servidor es el del entorno.
        with entorno_mod.conexion_lectura(entorno, url) as conexion:
            entorno_mod.identificar(conexion, entorno)
            conexion.rollback()
    return (
        entorno,
        url,
        construir_contexto(entorno_mod._settings(entorno, url)),
    )


def _comprobar_operador(entorno, url: str, usuario: str) -> None:
    """Quien escribe es un Administrador activo (con cuenta vinculada si el
    entorno lo exige). De solo lectura, antes de la transaccion."""
    with entorno_mod.conexion_lectura(entorno, url) as conexion:
        entorno_mod.comprobar_usuario(conexion, usuario, entorno)
        entorno_mod.comprobar_administracion(conexion, usuario)


def _auditoria(entorno, url: str, args) -> dict:
    import hashlib

    return {
        "herramienta": f"scripts.catalogo_productos {args.comando}",
        "entorno": entorno.nombre,
        "destino": entorno_mod.describir(url),
        "autorizacion": args.autorizacion.strip(),
        "respaldo": (args.respaldo or "").strip() or None,
        "archivo": args.archivo.name,
        "archivo_sha256": hashlib.sha256(
            args.archivo.read_bytes()
        ).hexdigest(),
    }


def _entorno_local(nombre: str):
    entorno = entorno_mod.entorno_permitido(
        nombre, entorno_mod.leer_entornos()
    )
    if entorno.remoto:
        raise entorno_mod.Rechazo(
            f"«{entorno.nombre}» es remoto: VAL-41 no se ejecuta fuera de las bases locales o descartables."
        )
    url = entorno_mod.url_del_entorno()
    entorno_mod.verificar_url(entorno, url)
    return entorno, url


def _val41(args) -> dict:
    import psycopg

    entorno, url = _entorno_local(args.entorno)
    with psycopg.connect(url, autocommit=True) as conexion:
        if args.comando == "inventario-heredado":
            return {
                "entorno": entorno.nombre,
                "destino": entorno_mod.describir(url),
                **inventario(conexion),
            }
        return {
            "entorno": entorno.nombre,
            "autorizacion": args.autorizacion,
            "respaldo": args.respaldo,
            **depurar(
                conexion,
                usuario=args.usuario,
                autorizacion=args.autorizacion,
                respaldo=args.respaldo,
                huella_autorizada=args.huella,
            ),
            "verificacion": {
                "inventario_posterior": inventario(conexion)["por_estado"],
            },
        }


def _reiniciar(args) -> dict:
    """La reinicializacion del inventario heredado: el unico comando que
    admite un entorno remoto, y solo con «inicializacion»: true."""
    from .reinicializacion_inventario import reiniciar

    entorno = entorno_mod.entorno_permitido(
        args.entorno, entorno_mod.leer_entornos()
    )
    return reiniciar(
        entorno,
        entorno_mod.url_del_entorno(),
        usuario=args.usuario,
        aplicar=args.aplicar,
        huella=args.huella,
        autorizacion=args.autorizacion,
        respaldo=args.respaldo,
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="scripts.catalogo_productos")
    sub = parser.add_subparsers(dest="comando", required=True)
    r = sub.add_parser(
        "reiniciar-inventario-heredado",
        help="elimina el historial de prueba de los productos heredados y los productos (VAL-41); solo entornos de inicializacion",
    )
    r.add_argument("--entorno", required=True)
    r.add_argument("--usuario", required=True)
    r.add_argument("--informe", type=Path)
    r.add_argument("--aplicar", action="store_true")
    r.add_argument("--huella")
    r.add_argument("--autorizacion")
    r.add_argument("--respaldo")
    for nombre in ("inventario-heredado", "depurar-heredado"):
        p = sub.add_parser(nombre)
        p.add_argument("--entorno", required=True)
        p.add_argument("--informe", type=Path)
        if nombre == "depurar-heredado":
            p.add_argument("--usuario", required=True)
            p.add_argument("--huella", required=True)
            p.add_argument("--autorizacion", required=True)
            p.add_argument("--respaldo", required=True)
    for nombre in (
        "vista-previa",
        "importar",
        "conciliar",
        "saldos",
        "registrar-saldos",
    ):
        p = sub.add_parser(nombre)
        p.add_argument("--entorno", required=True)
        p.add_argument("--archivo", required=True, type=Path)
        p.add_argument("--informe", type=Path)
        if nombre == "conciliar":
            p.add_argument("--compras", required=True, type=Path)
            p.add_argument("--excel", required=True, type=Path)
        if nombre in ("importar", "registrar-saldos"):
            p.add_argument("--usuario", required=True)
            p.add_argument("--huella", required=True)
            p.add_argument("--autorizacion", required=True)
            p.add_argument("--respaldo")
    args = parser.parse_args(argv)
    if args.comando == "reiniciar-inventario-heredado":
        try:
            informe = _reiniciar(args)
        except entorno_mod.Rechazo as error:
            print(f"Rechazado: {error}", file=sys.stderr)
            return 2
        salida = json.dumps(informe, ensure_ascii=False, indent=1, default=str)
        if args.informe:
            args.informe.write_text(salida, encoding="utf-8")
            print(f"Informe: {args.informe}")
        resumen = informe.get("informe") or {}
        print(
            json.dumps(
                {
                    "heredados": [
                        h["clave"] for h in resumen.get("heredados", [])
                    ],
                    "marcadas": resumen.get("marcadas"),
                    "compras": resumen.get("compras"),
                    "sin_cambios": resumen.get("sin_cambios"),
                },
                ensure_ascii=False,
            )
        )
        print(f"Huella: {informe.get('huella', '-')}")
        if informe.get("aplicada"):
            print(
                f"Aplicada. Verificación: {'CORRECTA' if (informe.get('verificacion') or {}).get('correcta') else 'REVISAR'}. Repetida: {'sin cambios' if informe.get('repeticion_sin_cambios') else 'REVISAR'}"
            )
        return 0
    if args.comando in ("inventario-heredado", "depurar-heredado"):
        try:
            informe = _val41(args)
        except (entorno_mod.Rechazo, DepuracionRechazada) as error:
            print(f"Rechazado: {error}", file=sys.stderr)
            return 2
        salida = json.dumps(informe, ensure_ascii=False, indent=1, default=str)
        if args.informe:
            args.informe.write_text(salida, encoding="utf-8")
            print(f"Informe: {args.informe}")
        print(
            json.dumps(
                informe.get("por_estado") or informe.get("aplicado"),
                ensure_ascii=False,
            )
        )
        print(f"Huella: {informe.get('huella', '-')}")
        return 0
    try:
        filas = leer_archivo(args.archivo)
        entorno, url, contexto = _contexto(args.entorno)
        try:
            base = categorias_base()
            if args.comando == "vista-previa":
                informe = {
                    "entorno": entorno.nombre,
                    "destino": entorno_mod.describir(url),
                    "archivo": args.archivo.name,
                    **vista_previa(
                        contexto,
                        filas=filas,
                        reglas=reglas(),
                        categorias_base=base,
                    ).json(),
                }
            elif args.comando == "conciliar":
                plan = vista_previa(
                    contexto,
                    filas=filas,
                    reglas=reglas(),
                    categorias_base=base,
                )
                conciliacion = conciliar(
                    filas, leer_compras(args.compras), plan
                )
                escribir_excel(conciliacion, args.excel)
                informe = {
                    "entorno": entorno.nombre,
                    "archivo": args.archivo.name,
                    "compras": args.compras.name,
                    "excel": str(args.excel),
                    "conteos": conciliacion["resumen"],
                    "huella": plan.huella,
                }
            elif args.comando == "saldos":
                informe = {
                    "entorno": entorno.nombre,
                    "destino": entorno_mod.describir(url),
                    "archivo": args.archivo.name,
                    **vista_previa_saldos(
                        contexto,
                        filas=filas,
                        reglas=reglas(),
                        categorias_base=base,
                    ),
                }
            elif args.comando == "registrar-saldos":
                if not args.autorizacion.strip():
                    raise entorno_mod.Rechazo("Falta la autorizacion.")
                _comprobar_operador(entorno, url, args.usuario)
                if not (args.respaldo or "").strip():
                    raise entorno_mod.Rechazo(
                        "Los saldos iniciales exigen --respaldo (el previo a la carga)."
                    )
                resultado = registrar_saldos(
                    contexto,
                    usuario_id=args.usuario,
                    filas=filas,
                    reglas=reglas(),
                    categorias_base=base,
                    huella=args.huella,
                    auditoria=_auditoria(entorno, url, args),
                )
                repetidos = vista_previa_saldos(
                    contexto,
                    filas=filas,
                    reglas=reglas(),
                    categorias_base=base,
                )
                informe = {
                    "entorno": entorno.nombre,
                    "autorizacion": args.autorizacion,
                    "respaldo": args.respaldo,
                    **resultado,
                    "verificacion": {
                        "repeticion_sin_registros": repetidos["conteos"].get(
                            "REGISTRAR", 0
                        )
                        == 0,
                        "conteos": repetidos["conteos"],
                    },
                }
            else:
                if not args.autorizacion.strip():
                    raise entorno_mod.Rechazo("Falta la autorizacion.")
                if (
                    entorno.exige_respaldo
                    and not (args.respaldo or "").strip()
                ):
                    raise entorno_mod.Rechazo("El entorno exige --respaldo.")
                _comprobar_operador(entorno, url, args.usuario)
                resultado = importar(
                    contexto,
                    usuario_id=args.usuario,
                    filas=filas,
                    reglas=reglas(),
                    huella=args.huella,
                    categorias_base=base,
                    auditoria=_auditoria(entorno, url, args),
                )
                repetida = vista_previa(
                    contexto,
                    filas=filas,
                    reglas=reglas(),
                    categorias_base=base,
                )
                informe = {
                    "entorno": entorno.nombre,
                    "autorizacion": args.autorizacion,
                    "respaldo": args.respaldo,
                    **resultado,
                    "verificacion": {
                        "repeticion_sin_nuevos": repetida.conteos()["nuevos"]
                        == 0,
                        "conteos": repetida.conteos(),
                    },
                }
        finally:
            if contexto.cerrar:
                contexto.cerrar()
    except (entorno_mod.Rechazo, ImportacionRechazada) as error:
        print(f"Rechazado: {error}", file=sys.stderr)
        return 2
    salida = json.dumps(informe, ensure_ascii=False, indent=1, default=str)
    if args.informe:
        args.informe.write_text(salida, encoding="utf-8")
        print(f"Informe: {args.informe}")
    print(
        json.dumps(
            informe.get("conteos") or informe.get("plan"), ensure_ascii=False
        )
    )
    print(f"Huella: {informe.get('huella', '-')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
