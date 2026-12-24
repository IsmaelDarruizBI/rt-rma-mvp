"""Conciliacion de inventario sobre PostgreSQL (etapas 2 y 3).

Migracion ``20261204000100_conciliacion_inventario.sql``. El efecto de un
movimiento en el fisico es el mismo que suma ``v_conciliacion_inventario``.
Los movimientos vinculados a una conciliacion aplicada
(``conciliacion_inventario_movimiento``) tienen como fecha efectiva el
corte de esa conciliacion, anterior a cualquier corte nuevo (los cortes
son estrictamente crecientes): nunca cuentan como posteriores (§4.3).

Concurrencia (etapa 3): ``tomar_cerrojo`` bloquea en exclusiva la fila
unica ``conciliacion_inventario_cerrojo`` y la actualiza; ``bloquear_universo``
bloquea todos los productos en orden. Las altas de productos, los cambios de
exclusiones y los ingresos de la carga inicial toman la misma fila
compartida (triggers de la migracion): esperan a que la conciliacion
termine, o la conciliacion los espera a ellos y despues los ve. Las
consultas registradas no admiten bloqueos advisory ni ``LOCK TABLE``.
"""

import json
import uuid
from datetime import timezone
from decimal import Decimal

from app.domain.models import MovimientoStock
from app.repositories.conciliaciones import (
    PREFIJO_CARGA_INICIAL,
    DocumentoRegistrado,
    Exclusion,
    LineaRegistrada,
    MovimientoRegistrado,
    NuevaConciliacion,
    ResumenConciliacion,
)
from app.repositories.exceptions import PersistenciaError
from app.services.conciliacion_inventario import (
    ConciliacionPrevia,
    EstadoLinea,
    ExclusionVigente,
    IngresoInicial,
    ProductoAlCorte,
)

from .acciones import accion_del_comando
from .consultas import ESCRITURA, LECTURA, consulta
from .transaccion import UnidadDeTrabajoPostgres

ENTIDAD_EXCLUSION = "INVENTARIO_EXCLUSION"

# --- Lecturas del plan -------------------------------------------------------

_PRODUCTOS_AL_CORTE = consulta(
    "conciliaciones.productos_al_corte",
    """
    WITH posteriores AS (
        SELECT m.insumo_id,
               count(*) FILTER (
                 WHERE m.tipo IN ('AJUSTE_POSITIVO', 'AJUSTE_NEGATIVO')
                   AND m.orden_id IS NULL) AS ajustes,
               count(*) FILTER (
                 WHERE m.tipo IN
                       ('INGRESO', 'AJUSTE_POSITIVO', 'DEVOLUCION',
                        'CONSUMO', 'CONSUMO_POR_CORRECCION', 'DESPERDICIO',
                        'AJUSTE_NEGATIVO')
               ) AS operaciones,
               SUM(CASE
                     WHEN m.tipo IN
                          ('INGRESO', 'AJUSTE_POSITIVO', 'DEVOLUCION')
                       THEN m.cantidad
                     WHEN m.tipo IN
                          ('CONSUMO', 'CONSUMO_POR_CORRECCION',
                           'DESPERDICIO', 'AJUSTE_NEGATIVO')
                       THEN -m.cantidad
                     ELSE 0
                   END) AS efecto
          FROM rma.movimiento_inventario m
         WHERE m.registrado_en > %(corte)s
           AND NOT EXISTS (
                 SELECT 1 FROM rma.conciliacion_inventario_movimiento cm
                  WHERE cm.movimiento_id = m.id)
         GROUP BY m.insumo_id
    )
    SELECT i.clave, i.codigo, i.nombre, i.activo, i.control, i.clase,
           i.creado_en, i.stock_fisico, i.stock_reservado,
           c.nombre AS categoria, p.nombre AS categoria_padre,
           f.nombre AS fabricante,
           COALESCE(po.efecto, 0) AS posteriores,
           COALESCE(po.ajustes, 0) AS ajustes_posteriores,
           COALESCE(po.operaciones, 0) AS operaciones_posteriores
      FROM rma.insumo i
      LEFT JOIN rma.categoria_insumo c ON c.id = i.categoria_id
      LEFT JOIN rma.categoria_insumo p ON p.id = c.padre_id
      LEFT JOIN rma.fabricante_repuesto f ON f.id = i.fabricante_id
      LEFT JOIN posteriores po ON po.insumo_id = i.id
     ORDER BY i.clave COLLATE "C"
    """,
    modo=LECTURA,
)
_EXCLUSIONES = consulta(
    "conciliaciones.exclusiones_vigentes",
    """
    SELECT e.id::text AS id, e.sku, e.tipo, e.motivo
      FROM rma.inventario_exclusion e
     WHERE e.activo
     ORDER BY lower(e.sku)
    """,
    modo=LECTURA,
)
_PREVIAS = consulta(
    "conciliaciones.previas",
    """
    SELECT c.codigo, c.corte, c.archivo_sha256
      FROM rma.conciliacion_inventario c
     ORDER BY c.corte
    """,
    modo=LECTURA,
)
# DEC-AJ-74: evidencia de que un SKU desconocido no es un producto: los dos
# figuraron, como filas distintas, en el recuento de una conciliacion
# aplicada. El producto tiene que conservar el codigo con que figuro, y su
# fila tiene que haberlo identificado sin dudas (con cantidad), y nunca
# haberse conciliado como ese SKU.
_COEXISTENCIAS = consulta(
    "conciliaciones.coexistencias",
    """
    SELECT DISTINCT lower(btrim(r.sku_archivo)) AS sku, i.clave
      FROM rma.conciliacion_inventario_linea r
      JOIN rma.conciliacion_inventario_linea p
        ON p.conciliacion_id = r.conciliacion_id
      JOIN rma.insumo i ON i.id = p.insumo_id
     WHERE r.estado = 'EXCEPCION'
       AND r.insumo_id IS NULL
       AND r.excepciones @> '[{"codigo": "SKU_DESCONOCIDO"}]'::jsonb
       AND lower(btrim(r.sku_archivo)) = ANY(%(skus)s)
       AND i.clave = ANY(%(productos)s)
       AND p.presente_en_archivo
       AND p.contada IS NOT NULL
       AND lower(btrim(p.producto_codigo)) = lower(btrim(i.codigo))
       AND NOT EXISTS (
             SELECT 1 FROM rma.conciliacion_inventario_linea q
              WHERE q.insumo_id = i.id
                AND lower(btrim(q.producto_codigo))
                    = lower(btrim(r.sku_archivo)))
    """,
    modo=LECTURA,
)
# E5-B.1: las tablas que cambian con el inventario o su configuracion. La
# herramienta de CONC-0000 las compara con el manifiesto del respaldo
# previo dentro de la transaccion (nada cambio desde la copia).
TABLAS_INVENTARIO = (
    "insumo",
    "movimiento_inventario",
    "inventario_exclusion",
    "conciliacion_inventario",
    "conciliacion_inventario_linea",
    "conciliacion_inventario_movimiento",
    "cambio_configuracion",
)
_CONTEOS_INVENTARIO = consulta(
    "conciliaciones.conteos_inventario",
    "SELECT "
    + ", ".join(
        f"(SELECT count(*) FROM rma.{t}) AS {t}" for t in TABLAS_INVENTARIO
    ),
    modo=LECTURA,
)
_INICIALES_SIN_CONCILIACION = consulta(
    "conciliaciones.iniciales_sin_conciliacion",
    """
    SELECT count(*) AS cantidad
      FROM rma.movimiento_inventario m
     WHERE m.tipo = 'INGRESO'
       AND m.referencia ILIKE %(prefijo)s
       AND NOT EXISTS (
             SELECT 1 FROM rma.conciliacion_inventario_movimiento cm
              WHERE cm.movimiento_id = m.id)
    """,
    modo=LECTURA,
)
_INICIALES = consulta(
    "conciliaciones.iniciales",
    """
    SELECT m.codigo, i.clave, m.cantidad, m.referencia, m.motivo_texto,
           m.registrado_en, l.codigo AS lote
      FROM rma.movimiento_inventario m
      JOIN rma.insumo i ON i.id = m.insumo_id
      LEFT JOIN rma.lote_insumo l ON l.id = m.lote_id
     WHERE m.tipo = 'INGRESO'
       AND m.referencia ILIKE %(prefijo)s
       AND NOT EXISTS (
             SELECT 1 FROM rma.conciliacion_inventario_movimiento cm
              WHERE cm.movimiento_id = m.id)
     ORDER BY m.codigo
    """,
    modo=LECTURA,
)

# --- Cerrojo y bloqueos ------------------------------------------------------

_CERROJO = consulta(
    "conciliaciones.cerrojo",
    """
    SELECT id FROM rma.conciliacion_inventario_cerrojo
     WHERE id = 1
       FOR UPDATE
    """,
    modo=ESCRITURA,
)
# Actualizar la fila hace que una transaccion SERIALIZABLE que la bloquee
# despues (un alta de productos, un ingreso de la carga inicial) falle por
# serializacion en vez de seguir con datos viejos.
_MARCAR_CERROJO = consulta(
    "conciliaciones.marcar_cerrojo",
    """
    UPDATE rma.conciliacion_inventario_cerrojo
       SET actualizado_en = clock_timestamp()
     WHERE id = 1
    """,
    modo=ESCRITURA,
)
_CERROJO_COMPARTIDO = consulta(
    "conciliaciones.cerrojo_compartido",
    """
    SELECT id FROM rma.conciliacion_inventario_cerrojo
     WHERE id = 1
       FOR KEY SHARE
    """,
    modo=ESCRITURA,
)
_BLOQUEAR_UNIVERSO = consulta(
    "conciliaciones.bloquear_universo",
    """
    SELECT clave FROM rma.insumo
     ORDER BY clave COLLATE "C"
       FOR NO KEY UPDATE
    """,
    modo=ESCRITURA,
)
_ULTIMO_CODIGO = consulta(
    "conciliaciones.ultimo_codigo",
    """
    SELECT COALESCE(MAX(substring(codigo FROM 6)::integer), 0) AS ultimo
      FROM rma.conciliacion_inventario
    """,
    modo=ESCRITURA,
)

# --- Escritura ---------------------------------------------------------------

_INSERTAR_MOVIMIENTO = consulta(
    "conciliaciones.insertar_movimiento",
    """
    INSERT INTO rma.movimiento_inventario
        (codigo, tipo, insumo_id, cantidad, motivo_texto, referencia,
         operacion_id, usuario_id, accion_id, registrado_en)
    SELECT %(codigo)s, %(tipo)s, i.id, %(cantidad)s, %(motivo)s,
           %(referencia)s, %(operacion)s, u.id, %(accion)s, %(fecha)s
      FROM rma.insumo i, rma.usuario u
     WHERE i.clave = %(insumo)s AND u.codigo = %(usuario)s
    """,
    modo=ESCRITURA,
)
_MOVIMIENTOS_INSERTADOS = consulta(
    "conciliaciones.movimientos_insertados",
    """
    SELECT m.codigo, m.stock_fisico_anterior, m.stock_fisico_resultante,
           m.stock_reservado_resultante
      FROM rma.movimiento_inventario m
     WHERE m.codigo = ANY(%(codigos)s)
    """,
    modo=ESCRITURA,
)
_USUARIO = consulta(
    "conciliaciones.usuario",
    "SELECT id FROM rma.usuario WHERE codigo = %(codigo)s",
    modo=ESCRITURA,
)
_INSERTAR_CONCILIACION = consulta(
    "conciliaciones.insertar",
    """
    INSERT INTO rma.conciliacion_inventario
        (codigo, fuente, archivo_nombre, archivo_sha256, objeto_clave,
         archivo_bytes, archivo_paginas, generado_en, corte, corte_motivo,
         filas_archivo, unidades_archivo, indicadores, valorizacion,
         huella_plan, recuento_completo_confirmado, usuario_id, accion_id,
         aplicada_en)
    VALUES
        (%(codigo)s, %(fuente)s, %(nombre)s, %(sha256)s, %(objeto)s,
         %(bytes)s, %(paginas)s, %(generado)s, %(corte)s, %(motivo)s,
         %(filas)s, %(unidades)s, %(indicadores)s::jsonb, NULL,
         %(huella)s, true, %(usuario)s, %(accion)s, %(aplicada)s)
    RETURNING id
    """,
    modo=ESCRITURA,
)
_INSERTAR_LINEA = consulta(
    "conciliaciones.insertar_linea",
    """
    INSERT INTO rma.conciliacion_inventario_linea
        (conciliacion_id, numero, presente_en_archivo, fila_archivo,
         sku_archivo, nombre_archivo, categoria_archivo, exclusion_id,
         exclusion_sku, exclusion_motivo, insumo_id, producto_codigo,
         producto_nombre, clase, categoria, subcategoria, marca_fabricante,
         activo, control, creado_despues_del_corte, contada,
         teorico_al_corte, diferencia, movimientos_posteriores, fisico_antes,
         reservado, disponible_antes, fisico_despues, estado, excepciones)
    VALUES
        (%(conciliacion)s, %(numero)s, %(presente)s, %(fila)s, %(sku)s,
         %(nombre)s, %(categoria_archivo)s, %(exclusion)s::uuid,
         %(exclusion_sku)s, %(exclusion_motivo)s,
         (SELECT id FROM rma.insumo WHERE clave = %(insumo)s),
         %(producto_codigo)s, %(producto_nombre)s, %(clase)s, %(categoria)s,
         %(subcategoria)s, %(marca)s, %(activo)s, %(control)s,
         %(creado_despues)s, %(contada)s, %(teorico)s, %(diferencia)s,
         %(posteriores)s, %(fisico_antes)s, %(reservado)s,
         %(disponible_antes)s, %(fisico_despues)s, %(estado)s,
         %(excepciones)s::jsonb)
    """,
    modo=ESCRITURA,
)
_VINCULAR = consulta(
    "conciliaciones.vincular",
    """
    INSERT INTO rma.conciliacion_inventario_movimiento
        (linea_id, movimiento_id)
    SELECT l.id, m.id
      FROM rma.conciliacion_inventario_linea l
      JOIN rma.movimiento_inventario m ON m.insumo_id = l.insumo_id
     WHERE l.conciliacion_id = %(conciliacion)s
       AND l.numero = %(numero)s
       AND m.codigo = %(movimiento)s
    """,
    modo=ESCRITURA,
)
_CONTAR_REGISTRADO = consulta(
    "conciliaciones.contar_registrado",
    """
    SELECT (SELECT count(*) FROM rma.conciliacion_inventario_linea l
             WHERE l.conciliacion_id = %(conciliacion)s) AS lineas,
           (SELECT count(*) FROM rma.conciliacion_inventario_movimiento cm
              JOIN rma.conciliacion_inventario_linea l ON l.id = cm.linea_id
             WHERE l.conciliacion_id = %(conciliacion)s) AS vinculos
    """,
    modo=ESCRITURA,
)
_DESCUADRADOS = consulta(
    "conciliaciones.descuadrados",
    """
    SELECT i.clave
      FROM rma.v_conciliacion_inventario v
      JOIN rma.insumo i ON i.id = v.insumo_id
     WHERE NOT v.concilia
     ORDER BY i.clave COLLATE "C"
    """,
    modo=ESCRITURA,
)
_AUDITAR = consulta(
    "conciliaciones.auditar",
    """
    INSERT INTO rma.accion_usuario
        (usuario_id, operacion, resultado, motivo_rechazo, respuesta)
    SELECT u.id, %(operacion)s, %(resultado)s, %(rechazo)s,
           %(respuesta)s::jsonb
      FROM rma.usuario u WHERE u.codigo = %(usuario)s
    """,
    modo=ESCRITURA,
)

# --- Historial ---------------------------------------------------------------

_RESUMENES = consulta(
    "conciliaciones.resumenes",
    """
    SELECT c.codigo, c.fuente, c.archivo_nombre, c.archivo_sha256,
           c.archivo_bytes, c.archivo_paginas, c.generado_en, c.corte,
           c.corte_motivo, c.filas_archivo, c.unidades_archivo,
           c.indicadores, c.huella_plan, u.codigo AS usuario_codigo,
           u.nombre AS usuario_nombre, c.aplicada_en,
           (SELECT count(*) FROM rma.conciliacion_inventario_linea l
             WHERE l.conciliacion_id = c.id) AS lineas,
           (SELECT count(*) FROM rma.conciliacion_inventario_movimiento cm
              JOIN rma.conciliacion_inventario_linea l ON l.id = cm.linea_id
             WHERE l.conciliacion_id = c.id) AS movimientos
      FROM rma.conciliacion_inventario c
      JOIN rma.usuario u ON u.id = c.usuario_id
     WHERE %(codigo)s::text IS NULL OR c.codigo = %(codigo)s
     ORDER BY c.corte DESC
    """,
    modo=LECTURA,
)
_LINEAS = consulta(
    "conciliaciones.lineas",
    """
    SELECT l.numero, l.estado, l.presente_en_archivo, l.fila_archivo,
           l.sku_archivo, l.nombre_archivo, l.categoria_archivo,
           i.clave AS producto_id, l.producto_codigo, l.producto_nombre,
           l.clase, l.categoria, l.subcategoria, l.marca_fabricante,
           l.activo, l.control, l.creado_despues_del_corte, l.contada,
           l.teorico_al_corte, l.diferencia, l.movimientos_posteriores,
           l.fisico_antes, l.reservado, l.disponible_antes, l.fisico_despues,
           l.exclusion_sku, l.exclusion_motivo, l.excepciones,
           COALESCE(
             array_agg(m.codigo ORDER BY m.codigo)
               FILTER (WHERE m.codigo IS NOT NULL),
             '{}') AS movimientos
      FROM rma.conciliacion_inventario c
      JOIN rma.conciliacion_inventario_linea l ON l.conciliacion_id = c.id
      LEFT JOIN rma.insumo i ON i.id = l.insumo_id
      LEFT JOIN rma.conciliacion_inventario_movimiento cm
             ON cm.linea_id = l.id
      LEFT JOIN rma.movimiento_inventario m ON m.id = cm.movimiento_id
     WHERE c.codigo = %(codigo)s
     GROUP BY l.id, i.clave
     ORDER BY l.numero
    """,
    modo=LECTURA,
)
_MOVIMIENTOS = consulta(
    "conciliaciones.movimientos",
    """
    SELECT l.numero AS linea, m.codigo, m.tipo, i.clave, m.cantidad,
           m.stock_fisico_anterior, m.stock_fisico_resultante,
           m.stock_reservado_resultante, m.referencia, m.motivo_texto,
           m.registrado_en
      FROM rma.conciliacion_inventario c
      JOIN rma.conciliacion_inventario_linea l ON l.conciliacion_id = c.id
      JOIN rma.conciliacion_inventario_movimiento cm ON cm.linea_id = l.id
      JOIN rma.movimiento_inventario m ON m.id = cm.movimiento_id
      JOIN rma.insumo i ON i.id = m.insumo_id
     WHERE c.codigo = %(codigo)s
     ORDER BY l.numero, m.codigo
    """,
    modo=LECTURA,
)
_DOCUMENTO = consulta(
    "conciliaciones.documento",
    """
    SELECT codigo, archivo_nombre, archivo_sha256, objeto_clave
      FROM rma.conciliacion_inventario
     WHERE codigo = %(codigo)s
    """,
    modo=LECTURA,
)
_CLAVES_DOCUMENTOS = consulta(
    "conciliaciones.claves_documentos",
    "SELECT objeto_clave FROM rma.conciliacion_inventario",
    modo=LECTURA,
)

_RESPALDO_REINICIO = consulta(
    "conciliaciones.respaldo_reinicio",
    "SELECT to_regnamespace('rma_respaldo_reinicio') IS NOT NULL AS hay",
    modo=LECTURA,
)

# --- Exclusiones -------------------------------------------------------------

_EXCLUSIONES_TODAS = consulta(
    "conciliaciones.exclusiones",
    """
    SELECT e.id::text AS id, e.sku, e.tipo, e.motivo, e.activo,
           u.codigo AS creado_por, e.creado_en, e.modificado_en
      FROM rma.inventario_exclusion e
      JOIN rma.usuario u ON u.id = e.creado_por
     WHERE %(id)s::uuid IS NULL OR e.id = %(id)s::uuid
     ORDER BY lower(e.sku)
    """,
    modo=LECTURA,
)
_PRODUCTOS_CON_SKU = consulta(
    "conciliaciones.productos_con_sku",
    """
    SELECT clave FROM rma.insumo
     WHERE lower(btrim(codigo)) = lower(btrim(%(sku)s))
     ORDER BY clave COLLATE "C"
    """,
    modo=LECTURA,
)
_CREAR_EXCLUSION = consulta(
    "conciliaciones.crear_exclusion",
    """
    INSERT INTO rma.inventario_exclusion
        (sku, tipo, motivo, activo, creado_por, creado_en, modificado_en)
    SELECT %(sku)s, 'SERVICIO', %(motivo)s, true, u.id, %(fecha)s,
           %(fecha)s
      FROM rma.usuario u WHERE u.codigo = %(usuario)s
    RETURNING id::text AS id
    """,
    modo=ESCRITURA,
)
_MODIFICAR_EXCLUSION = consulta(
    "conciliaciones.modificar_exclusion",
    """
    UPDATE rma.inventario_exclusion
       SET motivo = %(motivo)s, activo = %(activo)s
     WHERE id = %(id)s::uuid
    """,
    modo=ESCRITURA,
)
_AUDITAR_EXCLUSION = consulta(
    "conciliaciones.auditar_exclusion",
    """
    INSERT INTO rma.cambio_configuracion
        (entidad, clave, campo, valor_anterior, valor_nuevo, usuario_id,
         registrado_en)
    SELECT 'INVENTARIO_EXCLUSION', %(clave)s, %(campo)s, %(anterior)s,
           %(nuevo)s, u.id, %(fecha)s
      FROM rma.usuario u WHERE u.codigo = %(usuario)s
    """,
    modo=ESCRITURA,
)


def _utc(momento):
    return momento.astimezone(timezone.utc) if momento else None


def _uuid_o_none(valor: str | None) -> str | None:
    if valor is None:
        return None
    try:
        return str(uuid.UUID(valor))
    except ValueError:
        return None


def _excepciones(linea) -> str | None:
    """Los motivos de una linea EXCEPCION (DEC-AJ-74)."""
    if linea.estado != EstadoLinea.EXCEPCION:
        return None
    return json.dumps(
        [
            {"codigo": codigo, "motivo": motivo}
            for codigo, motivo in zip(
                linea.excepciones, linea.motivos, strict=True
            )
        ],
        ensure_ascii=False,
    )


class PostgresConciliacionesRepository:
    def __init__(self, unidad: UnidadDeTrabajoPostgres) -> None:
        self._unidad = unidad

    # --- Lecturas del plan -------------------------------------------------

    def productos_al_corte(self, corte) -> list[ProductoAlCorte]:
        with self._unidad.lectura() as lector:
            filas = lector.filas(_PRODUCTOS_AL_CORTE, {"corte": corte})
        return [
            ProductoAlCorte(
                id=f.clave,
                codigo=f.codigo,
                nombre=f.nombre,
                activo=f.activo,
                control=f.control,
                clase=f.clase,
                # Una subcategoria cuelga de su categoria (un solo nivel).
                categoria=f.categoria_padre or f.categoria,
                subcategoria=f.categoria if f.categoria_padre else None,
                marca_fabricante=f.fabricante,
                creado_en=f.creado_en.astimezone(timezone.utc),
                fisico=Decimal(f.stock_fisico),
                reservado=Decimal(f.stock_reservado),
                posteriores=Decimal(f.posteriores),
                ajustes_posteriores=int(f.ajustes_posteriores),
                operaciones_posteriores=int(f.operaciones_posteriores),
            )
            for f in filas
        ]

    def exclusiones_vigentes(self) -> list[ExclusionVigente]:
        with self._unidad.lectura() as lector:
            filas = lector.filas(_EXCLUSIONES)
        return [ExclusionVigente(f.id, f.sku, f.tipo, f.motivo) for f in filas]

    def conciliaciones_previas(self) -> list[ConciliacionPrevia]:
        with self._unidad.lectura() as lector:
            filas = lector.filas(_PREVIAS)
        return [
            ConciliacionPrevia(
                f.codigo, f.corte.astimezone(timezone.utc), f.archivo_sha256
            )
            for f in filas
        ]

    def coexistencias(
        self, skus: list[str], productos: list[str]
    ) -> set[tuple[str, str]]:
        if not skus or not productos:
            return set()
        with self._unidad.lectura() as lector:
            filas = lector.filas(
                _COEXISTENCIAS, {"skus": skus, "productos": productos}
            )
        return {(f.sku, f.clave) for f in filas}

    def conteos_inventario(self) -> dict[str, int]:
        with self._unidad.lectura() as lector:
            fila = lector.fila(_CONTEOS_INVENTARIO, {})
        return {t: int(getattr(fila, t)) for t in TABLAS_INVENTARIO}

    def ingresos_iniciales_sin_conciliacion(self) -> int:
        with self._unidad.lectura() as lector:
            fila = lector.fila(
                _INICIALES_SIN_CONCILIACION,
                {"prefijo": PREFIJO_CARGA_INICIAL + "%"},
            )
        return int(fila.cantidad)

    def ingresos_iniciales(self) -> list[IngresoInicial]:
        with self._unidad.lectura() as lector:
            filas = lector.filas(
                _INICIALES, {"prefijo": PREFIJO_CARGA_INICIAL + "%"}
            )
        return [
            IngresoInicial(
                movimiento=f.codigo,
                producto_id=f.clave,
                cantidad=Decimal(f.cantidad),
                referencia=f.referencia,
                motivo=f.motivo_texto,
                registrado_en=f.registrado_en.astimezone(timezone.utc),
                lote=f.lote,
            )
            for f in filas
        ]

    # --- Escritura ---------------------------------------------------------

    def _ejecutor(self):
        if not self._unidad.en_curso():
            raise PersistenciaError(
                "La conciliacion se escribe dentro de una transaccion."
            )
        return self._unidad.ejecutor()

    def tomar_cerrojo(self) -> None:
        ejecutor = self._ejecutor()
        if ejecutor.fila(_CERROJO) is None:
            raise PersistenciaError(
                "Falta la fila de conciliacion_inventario_cerrojo: revisar "
                "la migracion de la conciliacion."
            )
        ejecutor.ejecutar(_MARCAR_CERROJO)

    def esperar_conciliaciones(self) -> None:
        self._ejecutor().filas(_CERROJO_COMPARTIDO)

    def bloquear_universo(self) -> None:
        self._ejecutor().filas(_BLOQUEAR_UNIVERSO)

    def siguiente_codigo(self) -> str:
        fila = self._ejecutor().fila(_ULTIMO_CODIGO)
        return f"CONC-{int(fila.ultimo) + 1:04d}"

    def _accion(self, ejecutor, operacion: str, usuario_codigo: str):
        usuario = ejecutor.fila(_USUARIO, {"codigo": usuario_codigo})
        if usuario is None:
            raise PersistenciaError(
                f"El usuario {usuario_codigo} no existe en la base."
            )
        accion = accion_del_comando(
            self._unidad,
            ejecutor,
            operacion=operacion,
            usuario=usuario.id,
            orden=None,
        )
        return usuario.id, accion

    def insertar_movimientos(self, movimientos: list[MovimientoStock]) -> None:
        if not movimientos:
            return
        ejecutor = self._ejecutor()
        _, accion = self._accion(
            ejecutor, "CONCILIAR_INVENTARIO", movimientos[0].usuario_id
        )
        ejecutor.ejecutar_lote(
            _INSERTAR_MOVIMIENTO,
            [
                {
                    "codigo": m.id,
                    "tipo": m.tipo.value,
                    "insumo": m.insumo_id,
                    "cantidad": m.cantidad,
                    "motivo": m.motivo,
                    "referencia": m.referencia,
                    "operacion": m.operacion_id,
                    "usuario": m.usuario_id,
                    "accion": accion,
                    "fecha": m.fecha,
                }
                for m in movimientos
            ],
        )
        filas = {
            f.codigo: f
            for f in ejecutor.filas(
                _MOVIMIENTOS_INSERTADOS,
                {"codigos": [m.id for m in movimientos]},
            )
        }
        for m in movimientos:
            fila = filas.get(m.id)
            if fila is None:
                raise PersistenciaError(
                    f"El ajuste {m.id} de {m.insumo_id} no quedo en el libro."
                )
            libro = (
                fila.stock_fisico_anterior,
                fila.stock_fisico_resultante,
                fila.stock_reservado_resultante,
            )
            dominio = (m.stock_anterior, m.stock_resultante, m.reservado)
            if libro != dominio:
                raise PersistenciaError(
                    f"El ajuste {m.id} deja en el libro (fisico anterior, "
                    f"resultante, reservado) {libro} y el service calculo "
                    f"{dominio} (DI-1)."
                )

    def registrar(self, conciliacion: NuevaConciliacion) -> None:
        c = conciliacion
        ejecutor = self._ejecutor()
        usuario, accion = self._accion(ejecutor, c.operacion, c.usuario_id)
        fila = ejecutor.fila(
            _INSERTAR_CONCILIACION,
            {
                "codigo": c.codigo,
                "fuente": c.fuente,
                "nombre": c.archivo_nombre,
                "sha256": c.archivo_sha256,
                "objeto": c.objeto_clave,
                "bytes": c.archivo_bytes,
                "paginas": c.archivo_paginas,
                "generado": c.generado_en,
                "corte": c.corte,
                "motivo": c.corte_motivo,
                "filas": c.filas_archivo,
                "unidades": c.unidades_archivo,
                "indicadores": json.dumps(
                    c.indicadores, default=str, ensure_ascii=False
                ),
                "huella": c.huella_plan,
                "usuario": usuario,
                "accion": accion,
                "aplicada": c.aplicada_en,
            },
        )
        conciliacion_id = fila.id
        if c.lineas:
            ejecutor.ejecutar_lote(
                _INSERTAR_LINEA,
                [
                    {
                        "conciliacion": conciliacion_id,
                        "numero": linea.numero,
                        "presente": linea.presente_en_archivo,
                        "fila": linea.fila_archivo,
                        "sku": linea.sku_archivo,
                        "nombre": linea.nombre_archivo,
                        "categoria_archivo": linea.categoria_archivo,
                        "exclusion": linea.exclusion_id,
                        "exclusion_sku": linea.exclusion_sku,
                        "exclusion_motivo": linea.exclusion_motivo,
                        "insumo": linea.producto_id,
                        "producto_codigo": linea.producto_codigo,
                        "producto_nombre": linea.producto_nombre,
                        "clase": linea.clase,
                        "categoria": linea.categoria,
                        "subcategoria": linea.subcategoria,
                        "marca": linea.marca_fabricante,
                        "activo": linea.activo,
                        "control": linea.control,
                        "creado_despues": linea.creado_despues_del_corte,
                        "contada": linea.contada,
                        "teorico": linea.teorico_al_corte,
                        "diferencia": linea.diferencia,
                        "posteriores": linea.movimientos_posteriores,
                        "fisico_antes": linea.fisico_antes,
                        "reservado": linea.reservado,
                        "disponible_antes": linea.disponible_antes,
                        "fisico_despues": linea.fisico_despues,
                        "estado": linea.estado,
                        "excepciones": _excepciones(linea),
                    }
                    for linea in c.lineas
                ],
            )
        vinculos = [
            {"conciliacion": conciliacion_id, "numero": n, "movimiento": m}
            for n, codigos in sorted(c.movimientos.items())
            for m in codigos
        ]
        if vinculos:
            ejecutor.ejecutar_lote(_VINCULAR, vinculos)
        cuenta = ejecutor.fila(
            _CONTAR_REGISTRADO, {"conciliacion": conciliacion_id}
        )
        if (cuenta.lineas, cuenta.vinculos) != (len(c.lineas), len(vinculos)):
            raise PersistenciaError(
                f"La conciliacion {c.codigo} quedo con {cuenta.lineas} lineas "
                f"y {cuenta.vinculos} movimientos vinculados; se esperaban "
                f"{len(c.lineas)} y {len(vinculos)}."
            )

    def saldos_descuadrados(self) -> list[str]:
        return [f.clave for f in self._ejecutor().filas(_DESCUADRADOS)]

    def auditar(
        self,
        *,
        usuario_id: str,
        operacion: str,
        respuesta: dict,
        rechazo: str | None = None,
    ) -> None:
        self._ejecutor().ejecutar(
            _AUDITAR,
            {
                "usuario": usuario_id,
                "operacion": operacion,
                "resultado": "RECHAZADA" if rechazo else "CONFIRMADA",
                "rechazo": rechazo,
                "respuesta": json.dumps(
                    respuesta, default=str, ensure_ascii=False
                ),
            },
        )

    # --- Historial ---------------------------------------------------------

    def _resumenes(self, codigo: str | None) -> list[ResumenConciliacion]:
        with self._unidad.lectura() as lector:
            filas = lector.filas(_RESUMENES, {"codigo": codigo})
        return [
            ResumenConciliacion(
                codigo=f.codigo,
                fuente=f.fuente,
                archivo_nombre=f.archivo_nombre,
                archivo_sha256=f.archivo_sha256,
                archivo_bytes=f.archivo_bytes,
                archivo_paginas=f.archivo_paginas,
                generado_en=_utc(f.generado_en),
                corte=_utc(f.corte),
                corte_motivo=f.corte_motivo,
                filas_archivo=f.filas_archivo,
                unidades_archivo=Decimal(f.unidades_archivo),
                indicadores=f.indicadores,
                huella_plan=f.huella_plan,
                usuario_id=f.usuario_codigo,
                usuario_nombre=f.usuario_nombre,
                aplicada_en=_utc(f.aplicada_en),
                lineas=f.lineas,
                movimientos=f.movimientos,
            )
            for f in filas
        ]

    def listar(self) -> list[ResumenConciliacion]:
        return self._resumenes(None)

    def obtener(self, codigo: str) -> ResumenConciliacion | None:
        encontradas = self._resumenes(codigo)
        return encontradas[0] if encontradas else None

    def lineas(self, codigo: str) -> list[LineaRegistrada]:
        with self._unidad.lectura() as lector:
            filas = lector.filas(_LINEAS, {"codigo": codigo})
        return [
            LineaRegistrada(
                numero=f.numero,
                estado=f.estado,
                presente_en_archivo=f.presente_en_archivo,
                fila_archivo=f.fila_archivo,
                sku_archivo=f.sku_archivo,
                nombre_archivo=f.nombre_archivo,
                categoria_archivo=f.categoria_archivo,
                producto_id=f.producto_id,
                producto_codigo=f.producto_codigo,
                producto_nombre=f.producto_nombre,
                clase=f.clase,
                categoria=f.categoria,
                subcategoria=f.subcategoria,
                marca_fabricante=f.marca_fabricante,
                activo=f.activo,
                control=f.control,
                creado_despues_del_corte=f.creado_despues_del_corte,
                contada=f.contada,
                teorico_al_corte=f.teorico_al_corte,
                diferencia=f.diferencia,
                movimientos_posteriores=f.movimientos_posteriores,
                fisico_antes=f.fisico_antes,
                reservado=f.reservado,
                disponible_antes=f.disponible_antes,
                fisico_despues=f.fisico_despues,
                exclusion_sku=f.exclusion_sku,
                exclusion_motivo=f.exclusion_motivo,
                movimientos=tuple(f.movimientos),
                excepciones=tuple(e["codigo"] for e in f.excepciones or ()),
                motivos=tuple(e["motivo"] for e in f.excepciones or ()),
            )
            for f in filas
        ]

    def movimientos(self, codigo: str) -> list[MovimientoRegistrado]:
        with self._unidad.lectura() as lector:
            filas = lector.filas(_MOVIMIENTOS, {"codigo": codigo})
        return [
            MovimientoRegistrado(
                linea=f.linea,
                codigo=f.codigo,
                tipo=f.tipo,
                producto_id=f.clave,
                cantidad=Decimal(f.cantidad),
                fisico_anterior=Decimal(f.stock_fisico_anterior),
                fisico_resultante=Decimal(f.stock_fisico_resultante),
                reservado=Decimal(f.stock_reservado_resultante),
                referencia=f.referencia,
                motivo=f.motivo_texto,
                registrado_en=_utc(f.registrado_en),
            )
            for f in filas
        ]

    def documento(self, codigo: str) -> DocumentoRegistrado | None:
        with self._unidad.lectura() as lector:
            fila = lector.fila(_DOCUMENTO, {"codigo": codigo})
        if fila is None:
            return None
        return DocumentoRegistrado(
            fila.codigo, fila.archivo_nombre, fila.archivo_sha256,
            fila.objeto_clave,
        )

    def claves_de_documentos(self) -> set[str]:
        with self._unidad.lectura() as lector:
            return {f.objeto_clave for f in lector.filas(_CLAVES_DOCUMENTOS)}

    def respaldo_de_reinicio_presente(self) -> bool:
        with self._unidad.lectura() as lector:
            return bool(lector.fila(_RESPALDO_REINICIO).hay)

    # --- Exclusiones -------------------------------------------------------

    def _exclusiones(self, exclusion_id: str | None) -> list[Exclusion]:
        with self._unidad.lectura() as lector:
            filas = lector.filas(_EXCLUSIONES_TODAS, {"id": exclusion_id})
        return [
            Exclusion(
                id=f.id,
                sku=f.sku,
                tipo=f.tipo,
                motivo=f.motivo,
                activo=f.activo,
                creado_por=f.creado_por,
                creado_en=_utc(f.creado_en),
                modificado_en=_utc(f.modificado_en),
            )
            for f in filas
        ]

    def listar_exclusiones(self) -> list[Exclusion]:
        return self._exclusiones(None)

    def obtener_exclusion(self, exclusion_id: str) -> Exclusion | None:
        valido = _uuid_o_none(exclusion_id)
        if valido is None:
            return None
        encontradas = self._exclusiones(valido)
        return encontradas[0] if encontradas else None

    def productos_con_sku(self, sku: str) -> list[str]:
        with self._unidad.lectura() as lector:
            return [
                f.clave for f in lector.filas(_PRODUCTOS_CON_SKU, {"sku": sku})
            ]

    def _auditar_exclusion(
        self, ejecutor, *, clave, campo, anterior, nuevo, usuario_id, fecha
    ) -> None:
        ejecutor.ejecutar(
            _AUDITAR_EXCLUSION,
            {
                "clave": clave,
                "campo": campo,
                "anterior": anterior,
                "nuevo": nuevo,
                "usuario": usuario_id,
                "fecha": fecha,
            },
        )

    def crear_exclusion(
        self, *, sku: str, motivo: str, usuario_id: str, fecha
    ) -> str:
        ejecutor = self._ejecutor()
        fila = ejecutor.fila(
            _CREAR_EXCLUSION,
            {
                "sku": sku,
                "motivo": motivo,
                "usuario": usuario_id,
                "fecha": fecha,
            },
        )
        if fila is None:
            raise PersistenciaError(f"El usuario {usuario_id} no existe.")
        for campo, valor in (("alta", "SERVICIO"), ("motivo", motivo)):
            self._auditar_exclusion(
                ejecutor,
                clave=sku,
                campo=campo,
                anterior=None,
                nuevo=valor,
                usuario_id=usuario_id,
                fecha=fecha,
            )
        return fila.id

    def modificar_exclusion(
        self,
        exclusion: Exclusion,
        *,
        motivo: str,
        activo: bool,
        usuario_id: str,
        fecha,
    ) -> None:
        ejecutor = self._ejecutor()
        cambiados = ejecutor.ejecutar(
            _MODIFICAR_EXCLUSION,
            {"id": exclusion.id, "motivo": motivo, "activo": activo},
        )
        if cambiados != 1:
            raise PersistenciaError(
                f"No se encontro la exclusion {exclusion.id}."
            )
        for campo, anterior, nuevo in (
            ("motivo", exclusion.motivo, motivo),
            ("activo", str(exclusion.activo).lower(), str(activo).lower()),
        ):
            if anterior != nuevo:
                self._auditar_exclusion(
                    ejecutor,
                    clave=exclusion.sku,
                    campo=campo,
                    anterior=anterior,
                    nuevo=nuevo,
                    usuario_id=usuario_id,
                    fecha=fecha,
                )


__all__ = ["ENTIDAD_EXCLUSION", "PostgresConciliacionesRepository"]
