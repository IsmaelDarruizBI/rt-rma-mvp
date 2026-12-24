"""P-50 (DEC-AJ-98, opcion B): regularizacion de las Ordenes abiertas que
todavia esperan la decision del cliente.

Desde ``app/backend``, con la persistencia del entorno configurada como la
de la app (``RMA_PERSISTENCIA``, ``RMA_DATABASE_URL``...)::

    python -m scripts.regularizar_autorizaciones --usuario USR-...
    python -m scripts.regularizar_autorizaciones --usuario USR-... --aplicar

Sin ``--aplicar`` es una vista previa de solo lectura: cuantas Ordenes y
trabajos se autorizarian (con precio) y cuantos quedan pendientes de la
definicion del precio. Con ``--aplicar`` autoriza con origen AUTOMATICA y
continua el flujo de cada Orden, cada una en su transaccion. Idempotente.

Solo con autorizacion expresa y despues de un respaldo
(docs/DESPLIEGUE_UAT.md, seccion 36). Imprime codigos de Orden y de
trabajo, nunca datos de clientes.
"""

import argparse
import sys

from app.application.contexto import construir_contexto
from app.application.regularizacion_autorizaciones import (
    regularizar_autorizaciones_pendientes,
)
from app.core.config import get_settings
from app.domain.politicas import configurar_autorizacion_automatica


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--usuario", required=True)
    parser.add_argument("--aplicar", action="store_true")
    args = parser.parse_args(argv)
    settings = get_settings()
    # La contingencia de DEC-AJ-98 (RMA_AUTORIZACION_AUTOMATICA), como en
    # el arranque de la app: con false la regularizacion se niega.
    configurar_autorizacion_automatica(settings.autorizacion_automatica)
    contexto = construir_contexto(settings)
    try:
        resultado = regularizar_autorizaciones_pendientes(
            contexto, usuario_id=args.usuario, aplicar=args.aplicar
        )
    finally:
        if contexto.cerrar is not None:
            contexto.cerrar()
    modo = "APLICADA" if resultado.aplicada else "VISTA PREVIA (sin cambios)"
    print(f"Regularizacion P-50: {modo}")
    print(f"Ordenes: {len(resultado.ordenes)}")
    print(f"Con precio, a autorizar: {resultado.trabajos_con_precio}")
    print(f"Sin precio, quedan pendientes: {resultado.trabajos_sin_precio}")
    for orden_id, error in resultado.errores.items():
        print(f"  {orden_id}: NO se regularizo ({error})")
    for orden in resultado.ordenes:
        autorizados = resultado.autorizados.get(orden.orden_id, ())
        detalle = (
            f", autorizados {list(autorizados)}" if resultado.aplicada else ""
        )
        print(
            f"  {orden.orden_id}: con precio {list(orden.con_precio)}, "
            f"sin precio {list(orden.sin_precio)}{detalle}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
