# ruff: noqa: E501  (SQL y mensajes largos)
"""Reinicializacion del inventario heredado de un entorno de prueba (UAT).

Desde ``app/backend``, con la URL SOLO en ``RMA_CARGA_DATABASE_URL``::

    python -m scripts.catalogo_productos reiniciar-inventario-heredado \\
        --entorno uat-inicializacion --usuario USR-… [--informe ARCHIVO]
    python -m scripts.catalogo_productos reiniciar-inventario-heredado \\
        --entorno uat-inicializacion --usuario USR-… --aplicar \\
        --huella H --autorizacion REF --respaldo REF

VAL-41 (``rma.depurar_producto_heredado``) no elimina un producto con
historial, por diseño. En un entorno de prueba ese historial es de prueba:
esta operacion especifica lo elimina y despues deja que VAL-41 elimine
cada producto, ya sin historial, con su propia auditoria. Nunca en
``rma_validacion`` ni en produccion: solo entornos con
``"inicializacion": true``.

En UNA transaccion ``SERIALIZABLE``:

1. **Alcance cerrado.** Las semillas son los productos heredados. Se marcan
   sus movimientos de stock, lotes, items y lineas de compra y solicitudes,
   y las compras y recepciones a las que pertenecen, hasta el punto fijo.
   Se rechaza (sin escribir) si una compra o recepcion mezcla productos que
   no son heredados, o si algo fuera de esas tablas referencia lo marcado
   (por ejemplo, el historial de una Orden: primero ``inicializar-uat``).
2. **Borrado** hijas antes que padres, sin cascada y con las claves
   foraneas activas; los triggers propios de cada tabla (inmutabilidad) se
   desactivan solo durante su DELETE (el mismo mecanismo de DEC-AJ-44).
3. **Stock** de vuelta al libro (sin movimientos: cero).
4. **VAL-41** elimina cada producto heredado; si alguno no queda
   ELIMINABLE, no se aplica nada.
5. **Verificacion** en la misma transaccion: cero productos heredados,
   cada tabla borrada con exactamente sus filas no marcadas, el resto de
   las tablas igual (salvo la auditoria y la configuracion propia de los
   productos, que elimina VAL-41) e integridad sin problemas.

Vista previa exacta (hace todo y revierte). ``--aplicar`` exige la huella,
la autorizacion y, si el entorno lo pide, el respaldo; la huella se
recalcula dentro de la transaccion. Auditada (``accion_usuario``,
operacion ``REINICIO_INVENTARIO_HEREDADO``). Idempotente: repetida, no
encuentra nada. Las secuencias (codigos INS, OC, SC) no retroceden.
"""

from __future__ import annotations

import json

from scripts import carga_entorno as ce
from scripts.inicializacion_uat import (
    BASES_PROHIBIDAS,
    _conteos,
    _stock,
    _tablas,
    _union,
    borrar,
    claves_foraneas,
    huella,
    orden_de_borrado,
)

HERRAMIENTA = "scripts.catalogo_productos reiniciar-inventario-heredado"
OPERACION = "REINICIO_INVENTARIO_HEREDADO"
# El historial de prueba de los productos heredados que esta operacion borra.
BORRABLES = frozenset(
    {
        "movimiento_inventario",
        "lote_insumo",
        "orden_compra",
        "orden_compra_item",
        "recepcion_compra",
        "recepcion_compra_linea",
        "solicitud_compra",
    }
)
# La configuracion propia de cada producto: la elimina VAL-41, auditada.
CONFIGURACION = frozenset({"insumo_compatibilidad", "tipo_reparacion_insumo"})
# Cambian por diseño, ademas de las borradas.
CAMBIAN = frozenset({"insumo", "cambio_configuracion"}) | CONFIGURACION


class _Revertir(Exception):
    """Termina la vista previa revirtiendo la transaccion."""


def _marcadas(cx, tabla: str) -> str:
    return f"(select fila from inicializacion_borrar where tabla = '{tabla}')"


def marcar(cx, claves: list[tuple]) -> dict[str, int]:
    """Marca el historial de los productos heredados hasta el punto fijo:
    hacia abajo (lo que referencia algo marcado o a un heredado) y hacia
    arriba (la compra o recepcion de un item o linea marcada)."""
    cx.execute(
        "create temp table if not exists inicializacion_borrar"
        " (tabla text not null, fila tid not null, primary key (tabla, fila))"
        " on commit drop"
    )
    cx.execute("truncate inicializacion_borrar")
    cx.execute(
        "create temp table if not exists reinicio_heredados (id uuid primary key) on commit drop"
    )
    cx.execute("truncate reinicio_heredados")
    cx.execute(
        "insert into reinicio_heredados select id from rma.insumo where heredado"
    )
    while True:
        agregadas = 0
        for hija, padre, pares in claves:
            if hija not in BORRABLES:
                continue
            if padre == "insumo":
                origen = "p.id in (select id from reinicio_heredados)"
            elif padre in BORRABLES:
                origen = f"p.ctid = any (array{_marcadas(cx, padre)})"
            else:
                continue
            agregadas += cx.execute(
                f"insert into inicializacion_borrar select %s, h.ctid from rma.{hija} h"
                f" join rma.{padre} p on {_union(pares)} where {origen}"
                " on conflict do nothing",
                (hija,),
            ).rowcount
        # Hacia arriba: la compra o la recepcion a la que pertenece lo marcado.
        for hija, padre, pares in claves:
            if hija in BORRABLES and padre in (
                "orden_compra",
                "recepcion_compra",
            ):
                agregadas += cx.execute(
                    f"insert into inicializacion_borrar select %s, p.ctid from rma.{padre} p"
                    f" join rma.{hija} h on {_union(pares)}"
                    f" where h.ctid = any (array{_marcadas(cx, hija)})"
                    " on conflict do nothing",
                    (padre,),
                ).rowcount
        if not agregadas:
            break
    return {
        tabla: cantidad
        for tabla, cantidad in cx.execute(
            "select tabla, count(*) from inicializacion_borrar group by tabla order by tabla"
        ).fetchall()
    }


def comprobar_alcance(cx, claves: list[tuple]) -> list[str]:
    """Lo que impide aplicar: lineas marcadas de productos que no son
    heredados (compras mixtas) y referencias desde fuera del alcance."""
    problemas = []
    for tabla in sorted(BORRABLES):
        tiene_insumo = cx.execute(
            "select 1 from information_schema.columns where table_schema = 'rma'"
            " and table_name = %s and column_name = 'insumo_id'",
            (tabla,),
        ).fetchone()
        if not tiene_insumo:
            continue
        (ajenas,) = cx.execute(
            f"select count(*) from rma.{tabla} where ctid = any (array{_marcadas(cx, tabla)})"
            " and insumo_id is not null and insumo_id not in (select id from reinicio_heredados)"
        ).fetchone()
        if ajenas:
            problemas.append(
                f"{tabla}: {ajenas} fila(s) de productos que no son heredados en una compra o recepción a borrar"
            )
    for hija, padre, pares in claves:
        if hija in BORRABLES or (padre == "insumo" and hija in CONFIGURACION):
            continue
        if padre == "insumo":
            origen = "p.id in (select id from reinicio_heredados)"
        elif padre in BORRABLES:
            origen = f"p.ctid = any (array{_marcadas(cx, padre)})"
        else:
            continue
        (cantidad,) = cx.execute(
            f"select count(*) from rma.{hija} h join rma.{padre} p on {_union(pares)} where {origen}"
        ).fetchone()
        if cantidad:
            problemas.append(
                f"{hija} referencia {cantidad} fila(s) de {padre} (fuera del alcance: primero inicializar-uat o revisar)"
            )
    return problemas


def _heredados(cx) -> list[dict]:
    return [
        {
            "clave": c,
            "codigo": k,
            "nombre": n,
            "activo": a,
            "stock_fisico": str(s),
            "stock_reservado": str(r),
        }
        for c, k, n, a, s, r in cx.execute(
            "select clave, codigo, nombre, activo, stock_fisico, stock_reservado"
            " from rma.insumo where heredado order by clave"
        ).fetchall()
    ]


def _compras(cx) -> dict[str, list[str]]:
    salida = {}
    for tabla in ("orden_compra", "solicitud_compra"):
        salida[tabla] = [
            c
            for (c,) in cx.execute(
                f"select codigo from rma.{tabla} where ctid = any (array{_marcadas(cx, tabla)}) order by codigo"
            ).fetchall()
        ]
    return salida


def _ejecutar(
    contexto,
    entorno: ce.Entorno,
    *,
    usuario: str,
    motivo: str,
    aplicar: bool,
    autorizada: str | None,
    ejecucion: dict | None,
) -> dict:
    unidad = contexto.unidad_de_trabajo
    resultado: dict = {}
    try:
        with contexto.transaccion():
            unidad.restringir_transaccion(serializable=True)
            cx = unidad._conexion_actual()
            base, rol = cx.execute(
                "select current_database(), current_user"
            ).fetchone()
            if base != entorno.base or (
                entorno.rol_servidor and rol != entorno.rol_servidor
            ):
                raise ce.Rechazo(
                    f"El servidor responde con {rol}@{base}: no es «{entorno.nombre}»."
                )
            claves = claves_foraneas(cx)
            heredados = _heredados(cx)
            tablas = _tablas(cx)
            antes = _conteos(cx, tablas)
            stock_antes = _stock(cx)
            marcadas = marcar(cx, claves)
            if fuera := sorted(set(marcadas) - BORRABLES):
                raise ce.Rechazo(
                    f"Se marcaron filas de tablas no revisadas: {', '.join(fuera)}."
                )
            if problemas := comprobar_alcance(cx, claves):
                raise ce.Rechazo(
                    "Fuera del alcance (no se aplica nada): "
                    + "; ".join(problemas)
                )
            compras = _compras(cx)
            informe = {
                "herramienta": HERRAMIENTA,
                "entorno": entorno.nombre,
                "heredados": heredados,
                "marcadas": marcadas,
                "compras": compras,
                "sin_cambios": not heredados and not marcadas,
            }
            resultado["informe"] = informe
            resultado["huella"] = huella(informe)
            if informe["sin_cambios"]:
                raise _Revertir
            integridad_antes = cx.execute(
                "select count(*) from rma.verificar_integridad()"
            ).fetchone()[0]
            borradas = borrar(
                cx, orden_de_borrado(set(marcadas), claves), marcadas
            )
            # El stock vuelve al libro (sin movimientos: cero).
            cx.execute(
                """
                update rma.insumo i
                   set stock_fisico = c.stock_fisico_libro, stock_reservado = c.stock_reservado_libro
                  from rma.v_conciliacion_inventario c
                 where c.insumo_id = i.id and not c.concilia
                """
            )
            # VAL-41: cada producto, ya sin historial, se elimina con su auditoria.
            depurados = []
            for h in heredados:
                (d,) = cx.execute(
                    "select rma.depurar_producto_heredado(%s, %s, %s)",
                    (h["clave"], usuario, motivo),
                ).fetchone()
                depurados.append(
                    {
                        "clave": h["clave"],
                        "estado": d.get("estado"),
                        "aplicado": d.get("aplicado"),
                    }
                )
                if d.get("aplicado") != "eliminado":
                    raise ce.Rechazo(
                        f"VAL-41 no eliminó {h['clave']} ({d.get('estado')}): no se aplica nada."
                    )
            despues = _conteos(cx, tablas)
            problemas = []
            if quedan := cx.execute(
                "select count(*) from rma.insumo where heredado"
            ).fetchone()[0]:
                problemas.append(f"quedan {quedan} productos heredados")
            for tabla in sorted(BORRABLES):
                esperado = antes[tabla] - marcadas.get(tabla, 0)
                if despues[tabla] != esperado:
                    problemas.append(
                        f"{tabla}: {despues[tabla]} filas, se esperaban {esperado}"
                    )
            if despues["insumo"] != antes["insumo"] - len(heredados):
                problemas.append(
                    "insumo: no se eliminaron exactamente los heredados"
                )
            for tabla in tablas:
                if (
                    tabla not in BORRABLES
                    and tabla not in CAMBIAN
                    and despues[tabla] != antes[tabla]
                ):
                    problemas.append(
                        f"{tabla} cambió ({antes[tabla]} → {despues[tabla]})"
                    )
            integridad = cx.execute(
                "select count(*) from rma.verificar_integridad()"
            ).fetchone()[0]
            if integridad > integridad_antes or integridad:
                problemas.append(
                    f"verificar_integridad(): {integridad} problemas"
                )
            resultado.update(
                borradas=borradas,
                depurados=depurados,
                stock_antes={
                    h["clave"]: stock_antes.get(h["codigo"]) for h in heredados
                },
                verificacion={
                    "correcta": not problemas,
                    "problemas": problemas,
                    "conteos_despues": {
                        t: despues[t] for t in sorted(BORRABLES | CAMBIAN)
                    },
                },
            )
            if problemas:
                raise ce.Rechazo(
                    "La verificación dentro de la transacción falló: no se aplicó nada. "
                    + json.dumps(problemas, ensure_ascii=False)
                )
            if not aplicar:
                raise _Revertir
            if resultado["huella"] != autorizada:
                raise ce.Rechazo(
                    f"La huella actual es {resultado['huella']} y la autorizada es {autorizada}: la base cambió. No se aplicó nada."
                )
            resumen = {
                **(ejecucion or {}),
                "heredados": [h["clave"] for h in heredados],
                "borradas": borradas,
                "compras": compras,
            }
            cx.execute(
                "insert into rma.accion_usuario (usuario_id, rol_codigo, operacion, resultado, respuesta, huella)"
                " select u.id, 'ADMINISTRADOR', %s, 'CONFIRMADA', %s::jsonb, %s from rma.usuario u where u.codigo = %s",
                (
                    OPERACION,
                    json.dumps(resumen, ensure_ascii=False, default=str),
                    resultado["huella"],
                    usuario,
                ),
            )
            resultado["aplicada"] = True
    except _Revertir:
        resultado["aplicada"] = False
    return resultado


def reiniciar(
    entorno: ce.Entorno,
    url: str,
    *,
    usuario: str,
    aplicar: bool = False,
    huella: str | None = None,
    autorizacion: str | None = None,
    respaldo: str | None = None,
) -> dict:
    """Vista previa (sin ``aplicar``) o reinicializacion verificada."""
    from app.application import construir_contexto

    if not getattr(entorno, "inicializacion", False):
        raise ce.Rechazo(
            f"«{entorno.nombre}» no admite la reinicialización (falta «inicializacion»: true en entornos.json). No se conectó a nada."
        )
    if entorno.base in BASES_PROHIBIDAS:
        raise ce.Rechazo(
            f"La base «{entorno.base}» conserva sus datos: no se reinicializa."
        )
    if entorno.solo_lectura:
        raise ce.Rechazo(f"«{entorno.nombre}» es de solo lectura.")
    ce.verificar_url(entorno, url)
    if aplicar:
        if not huella or not ce._HUELLA.match(huella):
            raise ce.Rechazo(
                "--aplicar exige --huella con la huella de la vista previa autorizada (64 hexadecimales)."
            )
        if not (autorizacion or "").strip():
            raise ce.Rechazo(
                "--aplicar exige --autorizacion con la referencia de la autorización explícita."
            )
        if entorno.exige_respaldo and not (respaldo or "").strip():
            raise ce.Rechazo(
                f"«{entorno.nombre}» exige --respaldo con el respaldo completo verificado."
            )
    with ce.conexion_lectura(entorno, url) as conexion:
        identidad = ce.identificar(conexion, entorno)
        ce.comprobar_usuario(conexion, usuario, entorno)
        ce.comprobar_administracion(conexion, usuario)
        (val41,) = conexion.execute(
            "select to_regprocedure('rma.depurar_producto_heredado(text, text, text)') is not null"
        ).fetchone()
        conexion.rollback()
    if not val41:
        raise ce.Rechazo(
            "Falta la migración de VAL-41 (20261203000200): migrar el esquema primero."
        )
    ejecucion = None
    motivo = "vista previa"
    if aplicar:
        motivo = f"{autorizacion.strip()} (reinicialización del inventario heredado; respaldo {(respaldo or '').strip() or '-'})"
        ejecucion = {
            "herramienta": HERRAMIENTA,
            "entorno": entorno.nombre,
            "destino": ce.describir(url),
            "autorizacion": autorizacion.strip(),
            "respaldo": (respaldo or "").strip() or None,
            "huella_vista_previa": huella,
        }
    contexto = construir_contexto(ce._settings(entorno, url))
    try:
        resultado = _ejecutar(
            contexto,
            entorno,
            usuario=usuario,
            motivo=motivo,
            aplicar=aplicar,
            autorizada=huella,
            ejecucion=ejecucion,
        )
        salida = {
            "entorno": entorno.nombre,
            "destino": ce.describir(url),
            "identidad": identidad,
            **resultado,
        }
        if resultado.get("aplicada"):
            otra = _ejecutar(
                contexto,
                entorno,
                usuario=usuario,
                motivo="vista previa",
                aplicar=False,
                autorizada=None,
                ejecucion=None,
            )
            salida["repeticion_sin_cambios"] = bool(
                (otra.get("informe") or {}).get("sin_cambios")
            )
        return salida
    finally:
        if contexto.cerrar:
            contexto.cerrar()


__all__ = ["BORRABLES", "OPERACION", "reiniciar"]
