# ruff: noqa: E501  (mensajes largos)
"""Conciliacion de inventario desde la linea de comandos (DEC-AJ-59 a 68).

Desde ``app/backend``::

    python -m scripts.conciliacion_inventario vista-previa --entorno E \\
        --pdf recuento.pdf --usuario ADMIN-… [--corte ISO --motivo M] \\
        [--informe plan.json]
    python -m scripts.conciliacion_inventario carga-inicial --entorno E \\
        --pdf recuento.pdf --usuario ADMIN-… --corte ISO [--motivo M] \\
        [--informe plan.json]
    python -m scripts.conciliacion_inventario registrar-carga-inicial \\
        --entorno E --pdf recuento.pdf --usuario ADMIN-… --corte ISO \\
        [--motivo M] --huella H --autorizacion REF --respaldo R \\
        --almacen-dir DIR

- **Solo entornos locales:** un entorno remoto (UAT, produccion) se rechaza
  antes de conectarse. Registrar CONC-0000 en el UAT es la etapa 5, con su
  propia autorizacion (fecha efectiva verificada, P2-11 y R-1).
- ``vista-previa``: el plan de una conciliacion comun, de solo lectura.
- ``carga-inicial``: el plan de CONC-0000, de solo lectura. La fecha
  efectiva (``--corte``) es obligatoria y explicita.
- ``registrar-carga-inicial``: registra CONC-0000 sin crear, modificar ni
  eliminar movimientos: vincula los ingresos ``INV-INICIAL-…`` existentes,
  verificando su origen y que coincidan con el recuento producto por
  producto. Exige la huella de la vista previa, la autorizacion y el
  respaldo; el PDF original se guarda en ``--almacen-dir`` (local). Es
  idempotente: repetido con el mismo PDF, no cambia nada.

El PDF y el informe contienen datos comerciales: van fuera del repositorio.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from app.application.conciliacion_inventario import (
    OPERACION_CARGA_INICIAL,
    preparar_recuento,
    previsualizar_carga_inicial,
    previsualizar_conciliacion,
    registrar_carga_inicial,
)
from app.application.medicion_conciliacion import MedicionConciliacion
from app.core import correlacion
from app.services import DomainError
from app.storage import AlmacenFotosDirectorio

from . import carga_entorno as entorno_mod


def _entorno_local(nombre: str):
    entorno = entorno_mod.entorno_permitido(
        nombre, entorno_mod.leer_entornos()
    )
    if entorno.remoto:
        raise entorno_mod.Rechazo(
            f"«{entorno.nombre}» es remoto: la conciliacion por linea de comandos solo corre en bases locales o descartables."
        )
    if entorno.solo_lectura:
        raise entorno_mod.Rechazo(f"«{entorno.nombre}» es solo de lectura.")
    url = entorno_mod.url_del_entorno()
    entorno_mod.verificar_url(entorno, url)
    return entorno, url


def _contexto(entorno, url, almacen_dir: Path | None):
    from app.application import construir_contexto

    contexto = construir_contexto(entorno_mod._settings(entorno, url))
    if almacen_dir is not None:
        contexto = replace(contexto, fotos=AlmacenFotosDirectorio(almacen_dir))
    return contexto


def _corte(valor: str | None) -> datetime | None:
    return datetime.fromisoformat(valor) if valor else None


def _resumen(plan: dict) -> dict:
    return {
        "aplicable": plan["aplicable"],
        "conciliacion_aplicada": plan.get("conciliacion_aplicada"),
        "corte": plan["corte"],
        "excepciones": plan["indicadores"].get("excepciones")
        if plan.get("indicadores")
        else sorted({e["codigo"] for e in plan["excepciones"]}),
        "productos": plan["indicadores"].get("productos_conciliados")
        if plan.get("indicadores")
        else None,
        "ausencias": plan.get("ausencias"),
        "huella": plan["huella"],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="scripts.conciliacion_inventario")
    sub = parser.add_subparsers(dest="comando", required=True)
    for nombre in ("vista-previa", "carga-inicial", "registrar-carga-inicial"):
        p = sub.add_parser(nombre)
        p.add_argument("--entorno", required=True)
        p.add_argument("--pdf", required=True, type=Path)
        p.add_argument("--usuario", required=True)
        p.add_argument("--corte", required=nombre != "vista-previa")
        p.add_argument("--motivo")
        p.add_argument("--informe", type=Path)
        if nombre == "registrar-carga-inicial":
            p.add_argument("--huella", required=True)
            p.add_argument("--autorizacion", required=True)
            p.add_argument("--respaldo", required=True)
            p.add_argument("--almacen-dir", required=True, type=Path)
    args = parser.parse_args(argv)

    try:
        entorno, url = _entorno_local(args.entorno)
        contenido = args.pdf.read_bytes()
        corte = _corte(args.corte)
        contexto = _contexto(
            entorno, url, getattr(args, "almacen_dir", None)
        )
        if args.comando == "vista-previa":
            vista = previsualizar_conciliacion(
                contexto,
                usuario_id=args.usuario,
                contenido=contenido,
                nombre_archivo=args.pdf.name,
                corte=corte,
                corte_motivo=args.motivo,
            ).json()
            informe = {"entorno": entorno.nombre, **vista}
            resumen = _resumen(vista)
        elif args.comando == "carga-inicial":
            vista = previsualizar_carga_inicial(
                contexto,
                usuario_id=args.usuario,
                contenido=contenido,
                nombre_archivo=args.pdf.name,
                corte=corte,
                corte_motivo=args.motivo,
            ).json()
            informe = {"entorno": entorno.nombre, **vista}
            resumen = _resumen(vista)
        else:
            if not args.autorizacion.strip() or not args.respaldo.strip():
                raise entorno_mod.Rechazo(
                    "Registrar CONC-0000 exige --autorizacion y --respaldo."
                )
            with entorno_mod.conexion_lectura(entorno, url) as conexion:
                entorno_mod.comprobar_usuario(conexion, args.usuario, entorno)
                entorno_mod.comprobar_administracion(conexion, args.usuario)
            # B7: la medicion de CONC-0000, con su correlacion; la
            # transaccion es del caso de uso, que la confirma.
            correlacion.fijar(correlacion.desde_encabezados({}))
            medicion = MedicionConciliacion(OPERACION_CARGA_INICIAL)
            try:
                preparado = preparar_recuento(
                    contexto,
                    usuario_id=args.usuario,
                    contenido=contenido,
                    nombre_archivo=args.pdf.name,
                    corte=corte,
                    corte_motivo=args.motivo,
                    medicion=medicion,
                )
                resultado = registrar_carga_inicial(
                    contexto,
                    preparado,
                    huella_plan=args.huella,
                    autorizacion=f"{args.autorizacion.strip()} (respaldo: {args.respaldo.strip()})",
                    medicion=medicion,
                ).json()
            except BaseException as error:
                medicion.emitir(error=error)
                raise
            if medicion.transaccion_iniciada:
                medicion.marcar("confirmada")
            medicion.emitir()
            informe = {
                "entorno": entorno.nombre,
                "autorizacion": args.autorizacion,
                "respaldo": args.respaldo,
                **resultado,
            }
            resumen = {
                k: resultado[k]
                for k in ("codigo", "ya_registrada", "movimientos", "huella")
            }
    except (entorno_mod.Rechazo, DomainError, OSError, ValueError) as error:
        codigo = getattr(error, "codigo", None)
        print(
            f"Rechazado{f' ({codigo})' if codigo else ''}: {error}",
            file=sys.stderr,
        )
        return 2
    if args.informe:
        args.informe.write_text(
            json.dumps(informe, ensure_ascii=False, indent=1, default=str),
            encoding="utf-8",
        )
        print(f"Informe: {args.informe}")
    print(json.dumps(resumen, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
