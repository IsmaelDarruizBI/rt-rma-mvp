"""``EquivalenciasModeloRepository`` sobre PostgreSQL (DEC-AJ-36).

Lee las copias de Gestion RT (``catalogo_producto`` y ``producto_rt``) y
escribe solo ``equivalencia_modelo``. Las versiones son inmutables: una
correccion deja la anterior no vigente y agrega otra, en la transaccion
del comando.
"""

import json
from collections.abc import Sequence

from app.domain.models import (
    EquivalenciaModelo,
    FuenteEquivalencia,
    OrigenProducto,
)
from app.repositories.exceptions import (
    ConflictoDeEscrituraError,
    PersistenciaError,
)

from .consultas import ESCRITURA, LECTURA, consulta
from .transaccion import UnidadDeTrabajoPostgres

_COLUMNAS = """
    SELECT e.id::text AS id, e.fuente, e.clave_origen,
           e.denominacion_original, e.marca_origen, e.modelo_origen,
           e.variante_origen, e.valores_origen, m.codigo AS modelo,
           e.estado, e.metodo, e.motivo, e.candidatos, e.vigente,
           e.reemplaza_a::text AS reemplaza_a, u.codigo AS usuario,
           e.registrada_en
      FROM rma.equivalencia_modelo e
      LEFT JOIN rma.modelo_equipo m ON m.id = e.modelo_equipo_id
      JOIN rma.usuario u ON u.id = e.usuario_id
"""
_VIGENTES = consulta(
    "equivalencias.vigentes",
    _COLUMNAS + " WHERE e.vigente ORDER BY e.fuente, e.clave_origen",
    modo=LECTURA,
)
_VIGENTE = consulta(
    "equivalencias.vigente",
    _COLUMNAS
    + " WHERE e.vigente AND e.fuente = %(fuente)s"
    " AND e.clave_origen = %(clave)s",
    modo=LECTURA,
)
_HISTORIAL = consulta(
    "equivalencias.historial",
    _COLUMNAS
    + " WHERE e.fuente = %(fuente)s AND e.clave_origen = %(clave)s"
    " ORDER BY e.registrada_en, e.vigente",
    modo=LECTURA,
)
# Un producto por tp_id: el del catalogo de Ventas (marca, modelo y
# variante ya deducidos) y, si no esta ahi, el de los Productos RT (el
# modelo con su variante, como texto). Los generadores de Ventas no son
# equipos. Nunca capacidad ni color.
_ORIGENES = consulta(
    "equivalencias.origenes",
    """
    SELECT c.tipo_producto_id AS clave, c.descripcion AS denominacion,
           c.marca, c.modelo, c.variante, c.categoria,
           c.valores_origen - 'tp_gb' - 'tp_color' AS valores,
           'CATALOGO_VENTAS' AS copia
      FROM rma.catalogo_producto c
     WHERE c.vigente
       AND coalesce(c.motivo_no_seleccionable, '') <> 'GENERADOR'
    UNION ALL
    SELECT DISTINCT ON (p.tipo_producto_id)
           p.tipo_producto_id, coalesce(p.descripcion_tipo, p.modelo),
           NULL, p.modelo, NULL, p.categoria, '{}'::jsonb, 'PRODUCTOS_RT'
      FROM rma.producto_rt p
     WHERE p.tipo_producto_id IS NOT NULL
       AND p.tipo_producto_encontrado
       AND coalesce(p.descripcion_tipo, p.modelo) IS NOT NULL
       AND NOT EXISTS (
           SELECT 1 FROM rma.catalogo_producto c
            WHERE c.tipo_producto_id = p.tipo_producto_id AND c.vigente)
     ORDER BY 1
    """,
    modo=LECTURA,
)
_DEJAR_NO_VIGENTES = consulta(
    "equivalencias.dejar_no_vigentes",
    """
    UPDATE rma.equivalencia_modelo SET vigente = false
     WHERE id = ANY(%(ids)s::uuid[]) AND vigente
    """,
    modo=ESCRITURA,
)
_INSERTAR = consulta(
    "equivalencias.insertar",
    """
    INSERT INTO rma.equivalencia_modelo
        (id, fuente, clave_origen, denominacion_original, marca_origen,
         modelo_origen, variante_origen, valores_origen, modelo_equipo_id,
         estado, metodo, motivo, candidatos, vigente, reemplaza_a,
         usuario_id, registrada_en)
    SELECT %(id)s::uuid, %(fuente)s, %(clave)s, %(denominacion)s,
           %(marca)s, %(modelo_origen)s, %(variante)s,
           %(valores)s::jsonb,
           (SELECT id FROM rma.modelo_equipo WHERE codigo = %(modelo)s),
           %(estado)s, %(metodo)s, %(motivo)s, %(candidatos)s::text[], true,
           %(reemplaza_a)s::uuid, u.id, %(fecha)s
      FROM rma.usuario u WHERE u.codigo = %(usuario)s
    """,
    modo=ESCRITURA,
)


class PostgresEquivalenciasModeloRepository:
    def __init__(self, unidad: UnidadDeTrabajoPostgres) -> None:
        self._unidad = unidad

    def listar(self) -> list[EquivalenciaModelo]:
        with self._unidad.lectura() as lector:
            return [_equivalencia(f) for f in lector.filas(_VIGENTES)]

    def vigente(
        self, fuente: FuenteEquivalencia, clave_origen: str
    ) -> EquivalenciaModelo | None:
        with self._unidad.lectura() as lector:
            fila = lector.fila(
                _VIGENTE, {"fuente": fuente.value, "clave": clave_origen}
            )
        return _equivalencia(fila) if fila is not None else None

    def historial(
        self, fuente: FuenteEquivalencia, clave_origen: str
    ) -> list[EquivalenciaModelo]:
        with self._unidad.lectura() as lector:
            return [
                _equivalencia(f)
                for f in lector.filas(
                    _HISTORIAL,
                    {"fuente": fuente.value, "clave": clave_origen},
                )
            ]

    def origenes(self) -> list[OrigenProducto]:
        with self._unidad.lectura() as lector:
            return [
                OrigenProducto(
                    clave_origen=f.clave,
                    denominacion_original=f.denominacion,
                    marca=f.marca,
                    modelo=f.modelo,
                    variante=f.variante,
                    categoria=f.categoria,
                    valores_origen={
                        k: str(v) for k, v in (f.valores or {}).items()
                    },
                    copia=f.copia,
                )
                for f in lector.filas(_ORIGENES)
            ]

    def guardar(
        self,
        nuevas: Sequence[EquivalenciaModelo],
        reemplazadas: Sequence[str],
    ) -> None:
        if not self._unidad.en_curso():
            raise PersistenciaError(
                "Guardar equivalencias exige una transaccion en curso."
            )
        ejecutor = self._unidad.ejecutor()
        if reemplazadas:
            cambiadas = ejecutor.ejecutar(
                _DEJAR_NO_VIGENTES, {"ids": list(reemplazadas)}
            )
            if cambiadas != len(reemplazadas):
                raise ConflictoDeEscrituraError(
                    "Otra sincronización o decisión cambió las "
                    "equivalencias: volvé a cargarlas."
                )
        if nuevas:
            ejecutor.ejecutar_lote(_INSERTAR, [_parametros(e) for e in nuevas])


def _parametros(e: EquivalenciaModelo) -> dict:
    return {
        "id": e.id,
        "fuente": e.fuente.value,
        "clave": e.clave_origen,
        "denominacion": e.denominacion_original,
        "marca": e.marca_origen,
        "modelo_origen": e.modelo_origen,
        "variante": e.variante_origen,
        "valores": json.dumps(e.valores_origen, ensure_ascii=False),
        "modelo": e.modelo_equipo_id,
        "estado": e.estado.value,
        "metodo": e.metodo.value,
        "motivo": e.motivo,
        "candidatos": list(e.candidatos),
        "reemplaza_a": e.reemplaza_a,
        "usuario": e.usuario_id,
        "fecha": e.registrada_en,
    }


def _equivalencia(f) -> EquivalenciaModelo:
    return EquivalenciaModelo(
        id=f.id,
        fuente=f.fuente,
        clave_origen=f.clave_origen,
        denominacion_original=f.denominacion_original,
        marca_origen=f.marca_origen,
        modelo_origen=f.modelo_origen,
        variante_origen=f.variante_origen,
        valores_origen={
            k: str(v) for k, v in (f.valores_origen or {}).items()
        },
        modelo_equipo_id=f.modelo,
        estado=f.estado,
        metodo=f.metodo,
        motivo=f.motivo,
        candidatos=tuple(f.candidatos or ()),
        vigente=f.vigente,
        reemplaza_a=f.reemplaza_a,
        usuario_id=f.usuario,
        registrada_en=f.registrada_en,
    )
