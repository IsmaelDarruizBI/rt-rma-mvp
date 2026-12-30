"""C-02: los plazos de garantia vigentes en las Ordenes abiertas cuya
garantia todavia no se otorgo.

Desde ``app/backend``, con la persistencia del entorno configurada como la
de la app (``RMA_PERSISTENCIA``, ``RMA_DATABASE_URL``...)::

    python -m scripts.regularizar_garantias --usuario USR-...
    python -m scripts.regularizar_garantias --usuario USR-... --aplicar

Sin ``--aplicar`` es una vista previa de solo lectura (el diagnostico):
los plazos vigentes y cada Orden abierta de Cliente Externo, sin entregar
ni ajuste manual, que copio otros, con su garantia actual y la que tendria.
Con ``--aplicar`` copia los plazos vigentes y recalcula la garantia de cada
Orden, cada una en su transaccion, con la accion ACC-REP-090 en el
historial. Idempotente.

Solo con autorizacion expresa, despues de cambiar el parametro desde
Configuracion y de un respaldo (docs/DESPLIEGUE_UAT.md, seccion 37).
Imprime codigos de Orden, nunca datos de clientes.
"""

import argparse
import sys

from app.application.contexto import construir_contexto
from app.application.regularizacion_garantias import (
    regularizar_plazos_de_garantia,
)
from app.core.config import get_settings


def _dias(dias: int | None) -> str:
    return "a definir" if dias is None else str(dias)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--usuario", required=True)
    parser.add_argument("--aplicar", action="store_true")
    args = parser.parse_args(argv)
    contexto = construir_contexto(get_settings())
    try:
        resultado = regularizar_plazos_de_garantia(
            contexto, usuario_id=args.usuario, aplicar=args.aplicar
        )
    finally:
        if contexto.cerrar is not None:
            contexto.cerrar()
    modo = "APLICADA" if resultado.aplicada else "VISTA PREVIA (sin cambios)"
    parametros = resultado.parametros
    print(f"Regularizacion C-02: {modo}")
    print(
        f"Plazos vigentes: check-in OK {parametros.dias_ok}, "
        f"NO OK {parametros.dias_no_ok}"
    )
    print(f"Ordenes: {len(resultado.ordenes)}")
    if resultado.aplicada:
        print(f"Actualizadas: {len(resultado.actualizadas)}")
    for orden_id, error in resultado.errores.items():
        print(f"  {orden_id}: NO se actualizo ({error})")
    for orden in resultado.ordenes:
        print(
            f"  {orden.orden_id}: OK {orden.dias_ok}, NO OK {orden.dias_no_ok}"
            f", garantia {_dias(orden.dias)} -> {_dias(orden.dias_nuevos)}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
