# ruff: noqa: E501  (consultas largas)
"""VAL-41 (DEC-AJ-56): inventario y depuracion controlada del catalogo de
productos heredado.

Sobre una conexion ``psycopg`` directa (como la depuracion de Tipos de
VAL-35): las reglas viven en la base (``rma.diagnosticar_producto_heredado``
y ``rma.depurar_producto_heredado``, migracion
``20261203000200_val41_depuracion_productos.sql``).

- ``inventario``: primera etapa, de solo lectura. Productos, categorias,
  stock, movimientos, compras y lotes, reservas, consumos por Detalle,
  relaciones con los Tipos de Reparacion y referencias historicas, con el
  diagnostico de cada producto heredado y la huella.
- ``depurar``: segunda etapa. Exige la huella del inventario, la
  autorizacion y la referencia del respaldo previo; una transaccion
  SERIALIZABLE que recalcula la huella, depura cada producto, verifica la
  integridad y, ante cualquier problema, no deja nada. Idempotente.
"""

from __future__ import annotations

import hashlib
import json

# Conteos de control (las Ordenes y su historial no cambian con VAL-41).
_CONTROL = {
    "ordenes": "select count(*) from rma.orden",
    "detalles": "select count(*) from rma.detalle",
    "movimientos": "select count(*) from rma.movimiento_inventario",
    "consumos_por_detalle": "select count(*) from rma.ejecucion_insumo",
    "piezas_elegidas": "select count(*) from rma.detalle_pieza",
    "lotes": "select count(*) from rma.lote_insumo",
    "ordenes_de_compra": "select count(*) from rma.orden_compra",
    "recepciones": "select count(*) from rma.recepcion_compra_linea",
}

_RESUMEN = {
    "productos": "select count(*) filter (where heredado), count(*) filter (where not heredado) from rma.insumo",
    "productos_por_clase": "select clase, heredado, count(*) from rma.insumo group by 1, 2 order by 1, 2",
    "categorias": "select c.clase, c.codigo, c.nombre, c.padre_id is not null, c.activo, (select count(*) from rma.insumo i where i.categoria_id = c.id), (select count(*) from rma.tipo_reparacion_requisito r where r.categoria_id = c.id) from rma.categoria_insumo c order by 1, 2",
    "stock_heredado": "select coalesce(sum(stock_fisico), 0), coalesce(sum(stock_reservado), 0) from rma.insumo where heredado",
    "movimientos_por_tipo": "select m.tipo, count(*) from rma.movimiento_inventario m join rma.insumo i on i.id = m.insumo_id where i.heredado group by 1 order by 1",
    "reservas_activas": "select count(*) from rma.insumo where heredado and stock_reservado > 0",
    "compras": "select count(distinct it.orden_compra_id), count(*) from rma.orden_compra_item it join rma.insumo i on i.id = it.insumo_id where i.heredado",
    "lotes": "select count(*) from rma.lote_insumo l join rma.insumo i on i.id = l.insumo_id where i.heredado",
    "consumos_por_detalle": "select count(*) from rma.ejecucion_insumo e join rma.insumo i on i.id = e.insumo_id where i.heredado",
    "previstos_en_tipos": "select count(*) from rma.tipo_reparacion_insumo x join rma.insumo i on i.id = x.insumo_id where i.heredado",
    "piezas_elegidas": "select count(*) from rma.detalle_pieza p join rma.insumo i on i.id = p.insumo_id where i.heredado",
}


class DepuracionRechazada(Exception):
    """No se depuro nada."""


def _filas(conexion, sql: str) -> list[list]:
    return [
        [float(v) if hasattr(v, "is_finite") else v for v in fila]
        for fila in conexion.execute(sql).fetchall()
    ]


def diagnosticos(conexion) -> list[dict]:
    claves = [
        fila[0]
        for fila in conexion.execute(
            'select clave from rma.insumo where heredado order by clave collate "C"'
        ).fetchall()
    ]
    return [
        conexion.execute(
            "select rma.diagnosticar_producto_heredado(%s)", (clave,)
        ).fetchone()[0]
        for clave in claves
    ]


def huella(lista: list[dict]) -> str:
    return hashlib.sha256(
        json.dumps(
            lista, sort_keys=True, ensure_ascii=False, default=str
        ).encode("utf-8")
    ).hexdigest()


def control(conexion) -> dict:
    return {
        nombre: conexion.execute(sql).fetchone()[0]
        for nombre, sql in _CONTROL.items()
    }


def inventario(conexion) -> dict:
    """Primera etapa: solo lectura (la transaccion se revierte)."""
    with conexion.transaction(force_rollback=True):
        conexion.execute("set transaction read only")
        lista = diagnosticos(conexion)
        por_estado: dict[str, int] = {}
        for d in lista:
            por_estado[d["estado"]] = por_estado.get(d["estado"], 0) + 1
        return {
            "resumen": {
                nombre: _filas(conexion, sql)
                for nombre, sql in _RESUMEN.items()
            },
            "control": control(conexion),
            "por_estado": dict(sorted(por_estado.items())),
            "productos": lista,
            "huella": huella(lista),
            "integridad": _filas(
                conexion, "select * from rma.verificar_integridad()"
            ),
        }


def depurar(
    conexion,
    *,
    usuario: str,
    autorizacion: str,
    respaldo: str,
    huella_autorizada: str,
) -> dict:
    """Segunda etapa: todo o nada. Los productos que requieren tratamiento
    quedan como estan (la huella aprobada ya los incluye)."""
    if not (autorizacion or "").strip():
        raise DepuracionRechazada("Falta la autorizacion explicita.")
    if not (respaldo or "").strip():
        raise DepuracionRechazada("Falta la referencia del respaldo previo.")
    motivo = f"{autorizacion.strip()}; respaldo {respaldo.strip()}"
    with conexion.transaction():
        conexion.execute("set transaction isolation level serializable")
        antes = control(conexion)
        lista = diagnosticos(conexion)
        actual = huella(lista)
        if actual != huella_autorizada:
            raise DepuracionRechazada(
                f"El inventario actual tiene la huella {actual} y la autorizada es "
                f"{huella_autorizada}: cambio la base. No se depuro nada."
            )
        resultados = []
        for d in lista:
            if d["estado"] in ("ELIMINABLE", "CONSERVAR_INACTIVO"):
                resultados.append(
                    conexion.execute(
                        "select rma.depurar_producto_heredado(%s, %s, %s)",
                        (d["clave"], usuario, motivo),
                    ).fetchone()[0]
                )
        problemas = conexion.execute(
            "select * from rma.verificar_integridad()"
        ).fetchall()
        despues = control(conexion)
        if problemas:
            raise DepuracionRechazada(
                f"verificar_integridad() informa {len(problemas)} problemas: no se depuro nada."
            )
        if antes != despues:
            raise DepuracionRechazada(
                f"Los conteos de control cambiaron ({antes} -> {despues}): no se depuro nada."
            )
    aplicado: dict[str, list[str]] = {}
    for r in resultados:
        aplicado.setdefault(r["aplicado"], []).append(r["clave"])
    return {
        "aplicado": aplicado,
        "sin_tocar": [
            {
                "clave": d["clave"],
                "estado": d["estado"],
                "tratamiento": d["tratamiento"],
            }
            for d in lista
            if d["estado"] == "REQUIERE_TRATAMIENTO"
        ],
        "control": despues,
    }


__all__ = [
    "DepuracionRechazada",
    "depurar",
    "diagnosticos",
    "huella",
    "inventario",
]
