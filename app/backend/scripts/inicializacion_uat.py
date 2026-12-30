# ruff: noqa: E501  (SQL y mensajes largos)
"""Inicializacion limpia de UAT 1 (DEC-AJ-44, docs/UAT1_PREPARACION.md).

Desde ``app/backend``, con la URL SOLO en ``RMA_CARGA_DATABASE_URL``::

    python -m scripts.catalogo_reparaciones inicializar-uat \\
        --entorno uat-inicializacion --usuario USR-… [--informe ARCHIVO]
    python -m scripts.catalogo_reparaciones inicializar-uat \\
        --entorno uat-inicializacion --usuario USR-… \\
        --ordenes-descartables N --aplicar --huella H \\
        --autorizacion REF --respaldo REF

Una operacion especifica (no un borrado generico), en UNA transaccion
``SERIALIZABLE`` sobre la conexion de la carga del catalogo:

1. **Datos operativos.** Elimina TODAS las Ordenes, o solo la lista
   cerrada de ``--ordenes-a-eliminar`` (las demas, existentes o creadas
   despues, se conservan con sus Clientes y Equipos), y lo que depende de
   ellas: el cierre de claves foraneas desde ``rma.orden``, revisado en
   ``TABLAS_DEPENDIENTES`` (si el esquema tiene otra tabla dependiente, se
   rechaza antes de borrar). En las tablas mixtas (acciones, eventos,
   movimientos de stock) solo las filas que referencian lo eliminado. Los
   Equipos que solo esas Ordenes referenciaban. Los Clientes se conservan,
   salvo los de prueba aprobados por codigo (``--clientes-de-prueba``). El
   stock vuelve al libro de los movimientos que se conservan (sin las
   reservas ni los consumos de las Ordenes eliminadas).
2. **Catalogo heredado.** Depura cada Tipo sin Categoria (DEC-AJ-45),
   salvo ``TR-OTROS``, con ``rma.depurar_tipo_heredado`` (configuracion
   propia incluida, auditado). Si alguno conserva historial ajeno a las
   Ordenes, no se aplica nada.
3. **Catalogo aprobado.** La carga de ``app/datos/catalogo_reparaciones``
   SIN vinculos: no reutiliza Tipos ni codigos TR anteriores (la secuencia
   de codigos no retrocede).
4. **Verificacion en la misma transaccion,** antes de confirmar: cero
   Ordenes y cero filas dependientes, cero Tipos sin Categoria,
   ``03_verificacion_carga.sql`` correcta (17, 3, 22, 433 y la
   compatibilidad general), integridad y lo conservado igual (usuarios,
   permisos, clientes, modelos con sus codigos, insumos, compras, copias
   de Ventas y de Productos RT, configuracion). Si algo falla, se revierte
   todo.

Garantias (ademas de las de ``carga_entorno``: entorno de la lista, URL
verificada sin conectarse, servidor identificado, sin credenciales en los
mensajes):

- Solo entornos con ``"inicializacion": true`` en ``entornos.json``, y
  nunca la base ``rma_validacion`` (sus Ordenes se conservan).
- Vista previa EXACTA: hace todo lo anterior y revierte la transaccion.
  ``--aplicar`` exige su huella, la cantidad de Ordenes descartables
  confirmada, la autorizacion y el respaldo; la huella se recalcula dentro
  de la transaccion antes de confirmar.
- Auditoria: una accion (``accion_usuario``, operacion
  ``INICIALIZACION_UAT1``) con el resumen, la huella, la autorizacion y el
  respaldo; la depuracion de cada Tipo (``cambio_configuracion``) y el
  registro de la carga (``carga_catalogo_reparaciones``).
- Con ``--ordenes-a-eliminar`` la huella protege el alcance: las Ordenes
  de la lista, el contenido de cada fila a eliminar, los Clientes y los
  Equipos. Una Orden nueva fuera de la lista no la cambia; cualquier
  cambio en lo que se elimina, si. Un Cliente de prueba con una Orden
  fuera de la lista se conserva y se informa.
- Idempotente: repetida, no encuentra nada que eliminar ni cargar y no
  escribe (ni otra auditoria). Despues de aplicar se repite la vista
  previa y tiene que dar «sin cambios».
- Sin endpoint HTTP. Los archivos de fotos y PDF del almacenamiento no se
  tocan: el informe dice cuantos quedan sin Orden.
- Las secuencias (numero de Orden, codigos) no se reinician.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path

from scripts import carga_entorno as ce
from scripts import catalogo_reparaciones as catalogo

HERRAMIENTA = "scripts.catalogo_reparaciones inicializar-uat"
OPERACION = "INICIALIZACION_UAT1"
# Sus Ordenes son la validacion manual local: nunca se inicializa.
BASES_PROHIBIDAS = frozenset({"rma_validacion"})

# El cierre de claves foraneas desde rma.orden (revisado el 29/11/2026).
# Una migracion que agregue otra tabla dependiente detiene la herramienta
# hasta revisarla (tests/postgres/test_inicializacion_uat_postgres.py).
TABLAS_DEPENDIENTES = frozenset({
    "accion_usuario", "ajuste_garantia", "auditoria_tecnica", "checkin",
    "checklist_registro", "comunicacion_cliente", "comunicacion_confirmacion",
    "control_tecnico", "correccion_vinculo_equipo", "decision_cliente",
    "descuento", "descuento_recalculo", "detalle", "detalle_pieza",
    "detalle_version", "devolucion_dinero", "documento_emitido", "ejecucion",
    "ejecucion_insumo", "evaluacion_tecnica", "evento_negocio",
    "firma_documento", "foto", "informacion_faltante_confirmacion",
    "movimiento_inventario", "orden", "orden_detalle_origen", "override_insumo",
    "override_recursos", "pago", "recepcion", "recepcion_nota",
    "recepcion_version", "reclamo_garantia", "salida", "seguimiento_retiro",
    "toma",
    # DEC-AJ-59 a 67 (revisado el 02/12/2026): el cierre las alcanza por
    # movimiento_inventario y accion_usuario, pero sus filas nunca son de una
    # Orden (ajustes e ingresos sin Orden, y una accion propia). Son
    # inmutables: si alguna quedara marcada, su trigger rechaza el borrado y
    # no se aplica nada.
    "conciliacion_inventario", "conciliacion_inventario_linea",
    "conciliacion_inventario_movimiento",
    # DEC-AJ-85 (revisado el 10/12/2026): el PIN cifrado de cada Orden.
    "orden_pin_desbloqueo",
    # DEC-AJ-93 (revisado el 15/12/2026): los ajustes manuales de la garantia
    # de cada Orden (REQ015).
    "ajuste_garantia_orden",
    # DEC-AJ-99 (revisado el 20/12/2026): las ediciones administrativas de
    # las Ordenes entregadas (REQ023) y sus correcciones de la entrega. Son
    # inmutables: se borran solo junto con su Orden.
    "edicion_administrativa", "correccion_entrega",
    # DEC-AJ-101 (revisado el 30/12/2026): la reclasificacion de una Orden de
    # Garantia RMA como Cliente Externo (REQ025). Inmutable: se borra solo
    # junto con su Orden.
    "reclasificacion_orden",
})
# En algunas (acciones, eventos, movimientos de stock, auditoria tecnica,
# comunicaciones) hay filas que no son de ninguna Orden: se conservan. La
# verificacion exige que en cada tabla tocada queden exactamente las filas
# no marcadas.
# Los Clientes de prueba aprobados arrastran solo esto (y sus Ordenes).
TABLAS_DE_CLIENTE = frozenset({
    "cliente", "documento_cliente", "consentimiento_comunicacion",
})
# Cambian por diseño: el catalogo de reparaciones (depuracion y carga), su
# auditoria, los Equipos de las Ordenes y el stock (mismas filas).
CAMBIAN = frozenset({
    "tipo_reparacion", "mesa_tipo_reparacion", "compatibilidad_reparacion",
    "precio_tipo_modelo", "tipo_reparacion_requisito",
    "tipo_reparacion_insumo", "clase_reparacion", "variante_reparacion",
    "carga_catalogo_reparaciones", "cambio_configuracion", "equipo",
    "modelo_equipo",
})


class _Revertir(Exception):
    """Termina la vista previa revirtiendo la transaccion."""


# --- Esquema -----------------------------------------------------------------


def claves_foraneas(cx) -> list[tuple[str, str, list[tuple[str, str]]]]:
    """(hija, padre, [(columna_hija, columna_padre), ...]) del esquema rma."""
    filas = cx.execute(
        """
        select h.relname, p.relname,
               array_agg(ah.attname order by k.n), array_agg(ap.attname order by k.n)
          from pg_constraint c
          join pg_class h on h.oid = c.conrelid
          join pg_class p on p.oid = c.confrelid
          join pg_namespace n on n.oid = h.relnamespace
          cross join lateral unnest(c.conkey, c.confkey) with ordinality as k(hijo, referido, n)
          join pg_attribute ah on ah.attrelid = c.conrelid and ah.attnum = k.hijo
          join pg_attribute ap on ap.attrelid = c.confrelid and ap.attnum = k.referido
         where c.contype = 'f' and n.nspname = 'rma'
         group by c.oid, h.relname, p.relname
         order by p.relname, h.relname, c.oid
        """
    ).fetchall()
    return [(f[0], f[1], list(zip(f[2], f[3]))) for f in filas]


def cierre(claves: Iterable[tuple], raiz: str) -> set[str]:
    """Las tablas que dependen (por claves foraneas) de ``raiz``."""
    hijas: dict[str, set[str]] = {}
    for hija, padre, _ in claves:
        hijas.setdefault(padre, set()).add(hija)
    vistas, pendientes = {raiz}, [raiz]
    while pendientes:
        for hija in hijas.get(pendientes.pop(), ()):
            if hija not in vistas:
                vistas.add(hija)
                pendientes.append(hija)
    return vistas


def orden_de_borrado(tablas: set[str], claves: Iterable[tuple]) -> list[str]:
    """Hijas antes que padres (las autorreferencias se borran juntas)."""
    padres_de: dict[str, set[str]] = {t: set() for t in tablas}
    hijas_de: dict[str, set[str]] = {t: set() for t in tablas}
    for hija, padre, _ in claves:
        if hija in tablas and padre in tablas and hija != padre:
            padres_de[hija].add(padre)
            hijas_de[padre].add(hija)
    salida: list[str] = []
    libres = sorted(t for t in tablas if not hijas_de[t])
    while libres:
        tabla = libres.pop(0)
        salida.append(tabla)
        for padre in sorted(padres_de[tabla]):
            hijas_de[padre].discard(tabla)
            if not hijas_de[padre] and padre not in salida and padre not in libres:
                libres.append(padre)
        libres.sort()
    if len(salida) != len(tablas):
        raise ce.Rechazo(
            "Las tablas a limpiar tienen un ciclo de claves foráneas: "
            + ", ".join(sorted(tablas - set(salida)))
            + ". No se borra nada."
        )
    return salida


# --- Marcar y borrar -----------------------------------------------------------


def _union(pares: list[tuple[str, str]]) -> str:
    return " and ".join(f"h.{h} = p.{p}" for h, p in pares)


def marcar(cx, claves: list[tuple], semillas: dict[str, str]) -> dict[str, int]:
    """Marca (por ``ctid``, en una tabla temporal) las filas semilla y todas
    las que las referencian, hasta el punto fijo. Devuelve cuantas por
    tabla. Una fila con la clave foranea en NULL no se marca."""
    cx.execute(
        "create temp table if not exists inicializacion_borrar"
        " (tabla text not null, fila tid not null, primary key (tabla, fila))"
        " on commit drop"
    )
    cx.execute("truncate inicializacion_borrar")
    for tabla, condicion in semillas.items():
        cx.execute(
            f"insert into inicializacion_borrar select %s, ctid from rma.{tabla} where {condicion}",
            (tabla,),
        )
    while True:
        agregadas = 0
        for hija, padre, pares in claves:
            cursor = cx.execute(
                f"""
                insert into inicializacion_borrar (tabla, fila)
                select %s, h.ctid from rma.{hija} h join rma.{padre} p on {_union(pares)}
                 where p.ctid = any (array(select fila from inicializacion_borrar where tabla = %s))
                on conflict do nothing
                """,
                (hija, padre),
            )
            agregadas += cursor.rowcount
        if not agregadas:
            break
    return {
        tabla: cantidad
        for tabla, cantidad in cx.execute(
            "select tabla, count(*) from inicializacion_borrar group by tabla order by tabla"
        ).fetchall()
    }


def borrar(cx, orden: list[str], marcadas: dict[str, int]) -> dict[str, int]:
    """Borra lo marcado, tabla por tabla, hijas antes que padres. Los
    triggers propios de la tabla («sin borrado», inmutabilidad) se
    desactivan solo durante su DELETE y dentro de esta transaccion; las
    claves foraneas siguen controlando (sin cascada)."""
    borradas = {}
    for tabla in orden:
        if not marcadas.get(tabla):
            continue
        cx.execute(f"alter table rma.{tabla} disable trigger user")
        cursor = cx.execute(
            f"delete from rma.{tabla} where ctid = any (array(select fila from inicializacion_borrar where tabla = %s))",
            (tabla,),
        )
        cx.execute(f"alter table rma.{tabla} enable trigger user")
        if cursor.rowcount != marcadas[tabla]:
            raise ce.Rechazo(
                f"{tabla}: se marcaron {marcadas[tabla]} filas y se borraron {cursor.rowcount}. No se aplica nada."
            )
        borradas[tabla] = cursor.rowcount
    return borradas


# --- Estado antes y despues ----------------------------------------------------


def _tablas(cx) -> list[str]:
    return [
        t
        for (t,) in cx.execute(
            "select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace"
            " where n.nspname = 'rma' and c.relkind in ('r', 'p') order by 1"
        ).fetchall()
    ]


def _conteos(cx, tablas: Iterable[str]) -> dict[str, int]:
    return {
        t: cx.execute(f"select count(*) from rma.{t}").fetchone()[0]
        for t in sorted(tablas)
    }


def _modelos(cx) -> list[list[str]]:
    return [
        [str(i), c]
        for i, c in cx.execute(
            "select id, codigo from rma.modelo_equipo order by codigo"
        ).fetchall()
    ]


def _stock(cx) -> dict[str, tuple[str, str]]:
    return {
        codigo: (str(fisico), str(reservado))
        for codigo, fisico, reservado in cx.execute(
            "select codigo, stock_fisico, stock_reservado from rma.insumo order by codigo"
        ).fetchall()
    }


def huella(informe: dict) -> str:
    contenido = json.dumps(
        informe, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
    )
    return hashlib.sha256(contenido.encode("utf-8")).hexdigest()


# --- La operacion --------------------------------------------------------------


def _ejecutar(
    contexto,
    entorno: ce.Entorno,
    *,
    usuario: str,
    plan,
    clientes_de_prueba: list[str],
    aplicar: bool,
    autorizada: str | None,
    ejecucion: dict | None,
    ordenes_a_eliminar: list[str] | None = None,
) -> dict:
    """Todo en una transaccion. Sin ``aplicar`` (o con nada que hacer)
    revierte; con ``aplicar``, confirma solo si la huella es la autorizada
    y la verificacion es correcta."""
    from app.application.catalogo_reparaciones import (
        aplicar_carga,
        huella_vista_previa,
    )

    unidad = contexto.unidad_de_trabajo
    resultado: dict = {}
    try:
        with contexto.transaccion():
            unidad.restringir_transaccion(serializable=True)
            # Herramienta administrativa: la misma conexion que la carga.
            cx = unidad._conexion_actual()
            base, rol = cx.execute("select current_database(), current_user").fetchone()
            if base != entorno.base or (entorno.rol_servidor and rol != entorno.rol_servidor):
                raise ce.Rechazo(f"El servidor responde con {rol}@{base}: no es «{entorno.nombre}».")

            claves = claves_foraneas(cx)
            dependientes = cierre(claves, "orden")
            if dependientes != TABLAS_DEPENDIENTES:
                raise ce.Rechazo(
                    "Las tablas que dependen de las Órdenes no son las revisadas: "
                    f"nuevas {sorted(dependientes - TABLAS_DEPENDIENTES)}, "
                    f"ausentes {sorted(TABLAS_DEPENDIENTES - dependientes)}. No se borra nada."
                )
            tablas = _tablas(cx)
            # Lista cerrada: nunca se eligen Ordenes por fecha, estado o numero.
            lista = sorted({c.strip().upper() for c in ordenes_a_eliminar or [] if c.strip()})
            presentes = [c for (c,) in cx.execute(
                "select upper(codigo) from rma.orden where upper(codigo) = any(%s) order by 1", (lista,)
            ).fetchall()] if lista else []
            ya_eliminadas = sorted(set(lista) - set(presentes))
            if lista and aplicar and ya_eliminadas:
                raise ce.Rechazo(f"Órdenes de la lista que ya no existen: {', '.join(ya_eliminadas)}. No se aplica nada.")
            fuera_de_lista = [c for (c,) in cx.execute(
                "select codigo from rma.orden where upper(codigo) <> all(%s) order by codigo", (lista,)
            ).fetchall()] if lista else []
            clientes = sorted({c.strip().upper() for c in clientes_de_prueba if c.strip()})
            clientes_conservados = []
            if clientes and lista:
                # Un Cliente de prueba con una Orden fuera de la lista se conserva.
                for codigo, ordenes_fuera in cx.execute(
                    "select c.codigo, string_agg(o.codigo, ',' order by o.codigo)"
                    " from rma.cliente c join rma.orden o on o.cliente_id = c.id"
                    " where upper(c.codigo) = any(%s) and upper(o.codigo) <> all(%s)"
                    " group by 1 order by 1",
                    (clientes, lista),
                ).fetchall():
                    clientes_conservados.append({"cliente": codigo, "ordenes_conservadas": ordenes_fuera.split(",")})
                conservados = {c["cliente"].upper() for c in clientes_conservados}
                clientes = [c for c in clientes if c not in conservados]
            if clientes:
                existentes = {
                    c for (c,) in cx.execute(
                        "select upper(codigo) from rma.cliente where upper(codigo) = any(%s)", (clientes,)
                    ).fetchall()
                }
                if faltan := sorted(set(clientes) - existentes):
                    raise ce.Rechazo(f"Clientes de prueba inexistentes: {', '.join(faltan)}.")
                alcanzadas = cierre(claves, "cliente")
                if fuera := sorted(alcanzadas - TABLAS_DEPENDIENTES - TABLAS_DE_CLIENTE - {"evento_negocio"}):
                    raise ce.Rechazo(f"Los Clientes tienen dependencias sin revisar: {', '.join(fuera)}.")
            conservadas = sorted(
                set(tablas) - TABLAS_DEPENDIENTES - CAMBIAN - (TABLAS_DE_CLIENTE if clientes else set())
            )
            antes = {
                "conservadas": _conteos(cx, conservadas),
                "modelos": _modelos(cx),
                "stock": _stock(cx),
            }
            ordenes = [c for (c,) in cx.execute(
                "select codigo from rma.orden" + (" where upper(codigo) = any(%s)" if lista else "") + " order by codigo",
                (presentes,) if lista else (),
            ).fetchall()]
            # Lo que queda en el almacenamiento sin su Orden: se borra por
            # nombre (nunca por prefijo), aparte y con autorizacion.
            archivos_sin_orden = {
                "fotos": [c for (c,) in cx.execute(
                    "select objeto_clave from rma.foto order by objeto_clave"
                ).fetchall()],
                "documentos": [c for (c,) in cx.execute(
                    "select archivo_clave from rma.documento_emitido"
                    " where archivo_clave is not null order by archivo_clave"
                ).fetchall()],
            }

            # 1. Datos operativos.
            semillas = {"orden": (
                "upper(codigo) = any(array[" + ",".join("'" + c.replace("'", "''") + "'" for c in presentes) + "]::text[])"
                if presentes else "false"
            ) if lista else "true"}
            if clientes:
                semillas["cliente"] = "upper(codigo) = any(array[" + ",".join(
                    "'" + c.replace("'", "''") + "'" for c in clientes) + "])"
            marcadas = marcar(cx, claves, semillas)
            if lista and (alcanzadas := cx.execute(
                "select o.codigo from inicializacion_borrar b join rma.orden o on o.ctid = b.fila"
                " where b.tabla = 'orden' and upper(o.codigo) <> all(%s) order by 1", (lista,)
            ).fetchall()):
                # Nunca se elimina una Orden fuera de la lista (por ejemplo, una
                # que referencia a una de la lista): no se borra nada.
                raise ce.Rechazo(
                    "Órdenes fuera de la lista alcanzadas por las dependencias: "
                    + ", ".join(c for (c,) in alcanzadas) + ". No se borra nada."
                )
            # Los Equipos de las Ordenes que se eliminan, si ninguna otra los usa.
            cx.execute(
                "insert into inicializacion_borrar select 'equipo', e.ctid from rma.equipo e"
                " where exists (select 1 from rma.orden o where o.equipo_id = e.id"
                + (" and upper(o.codigo) = any(%s))"
                   " and not exists (select 1 from rma.orden o where o.equipo_id = e.id and upper(o.codigo) <> all(%s))"
                   if lista else ")")
                + " on conflict do nothing",
                (presentes, lista) if lista else (),
            )
            equipos = cx.execute(
                "select count(*) from inicializacion_borrar where tabla = 'equipo'"
            ).fetchone()[0]
            if equipos:
                marcadas["equipo"] = equipos
            tocadas = set(marcadas)
            if fuera := sorted(tocadas - TABLAS_DEPENDIENTES - TABLAS_DE_CLIENTE - {"equipo"}):
                raise ce.Rechazo(f"Se marcaron filas de tablas no revisadas: {', '.join(fuera)}.")
            revisadas = TABLAS_DEPENDIENTES | {"equipo"} | (TABLAS_DE_CLIENTE if clientes else set())
            quedan = {
                t: n - marcadas.get(t, 0) for t, n in _conteos(cx, revisadas).items()
            }
            integridad_antes = cx.execute("select count(*) from rma.verificar_integridad()").fetchone()[0]
            # El alcance exacto (contenido de cada fila a eliminar), antes de borrar.
            filas_alcance = {
                tabla: cx.execute(
                    f"select md5(coalesce(string_agg(h, ',' order by h), '')) from ("
                    f"select md5(to_jsonb(t)::text) as h from rma.{tabla} t"
                    " where t.ctid = any (array(select fila from inicializacion_borrar where tabla = %s))) x",
                    (tabla,),
                ).fetchone()[0]
                for tabla in sorted(tocadas)
            }
            borradas = borrar(cx, orden_de_borrado(tocadas, claves), marcadas)

            # El stock vuelve al libro de los movimientos que quedan.
            ajustes = cx.execute(
                """
                update rma.insumo i
                   set stock_fisico = c.stock_fisico_libro, stock_reservado = c.stock_reservado_libro
                  from rma.v_conciliacion_inventario c
                 where c.insumo_id = i.id and not c.concilia
                returning i.codigo
                """
            ).fetchall()
            stock_despues = _stock(cx)
            stock = [
                {"insumo": codigo, "antes": antes["stock"][codigo], "despues": stock_despues[codigo]}
                for (codigo,) in sorted(ajustes)
            ]

            # 2. Catalogo heredado.
            heredados = [c for (c,) in cx.execute(
                "select codigo from rma.v_tipo_reparacion_sin_categoria order by codigo"
            ).fetchall()]
            diagnostico = [
                cx.execute("select rma.diagnosticar_tipo_heredado(%s)", (c,)).fetchone()[0]
                for c in heredados
            ]
            bloqueados = [d["codigo"] for d in diagnostico if d["estado"] != "ELIMINABLE"]
            # Los codigos depurados no se vuelven a asignar: la secuencia TR
            # queda despues del mayor (uno cargado a mano puede estar mas
            # alla de la secuencia, que solo saltea los existentes).
            ultimo, llamado = cx.execute(
                "select last_value, is_called from rma.codigo_tr_seq"
            ).fetchone()
            secuencia_tr = {
                "ultimo_asignado": ultimo if llamado else ultimo - 1,
                "mayor_depurado": max(
                    (int(c[3:]) for c in heredados if c[3:].isdigit() and c.startswith("TR-")),
                    default=0,
                ),
            }
            motivo = (
                f"{OPERACION}: autorización {(ejecucion or {}).get('autorizacion') or 'vista previa'}; "
                f"respaldo {(ejecucion or {}).get('respaldo') or 'vista previa'}; {HERRAMIENTA} en {entorno.nombre}"
            )
            if not bloqueados:
                for c in heredados:
                    cx.execute("select rma.depurar_tipo_heredado(%s, %s, %s)", (c, usuario, motivo))

            # 3. Catalogo aprobado (vista previa sobre la base ya limpia).
            previa = aplicar_carga(contexto, usuario_id=usuario, plan=plan, aplicar=False)
            huella_carga = huella_vista_previa(plan, previa)

            informe = {
                "entorno": entorno.nombre,
                "base": base,
                "rol": rol,
                "ordenes": {"cantidad": len(ordenes), "codigos": ordenes},
                "eliminadas": borradas,
                # Las filas que no son de ninguna Orden (se conservan).
                "quedan": quedan,
                "integridad_antes": integridad_antes,
                "clientes_de_prueba": clientes,
                "ordenes_a_eliminar": lista or None,
                "ordenes_conservadas": fuera_de_lista if lista else None,
                "ordenes_ya_eliminadas": ya_eliminadas if lista else None,
                "clientes_conservados": clientes_conservados if lista else None,
                "stock": stock,
                "tipos_heredados": diagnostico,
                "bloqueados": bloqueados,
                "catalogo": {"vista_previa": previa.json(), "huella": huella_carga},
                "secuencia_tr": secuencia_tr,
                "conservadas": antes["conservadas"],
                "modelos": len(antes["modelos"]),
                "archivos_sin_orden": archivos_sin_orden,
            }
            informe["sin_cambios"] = not (borradas or stock or heredados or previa.hay_cambios)
            if lista:
                # La huella protege el alcance, no el resto de la base: una
                # Orden nueva fuera de la lista no la cambia.
                informe["alcance"] = {
                    "ordenes_a_eliminar": presentes,
                    "clientes_a_eliminar": clientes,
                    "eliminadas": borradas,
                    "filas": filas_alcance,
                    "stock": stock,
                    "tipos_heredados": [d["codigo"] for d in diagnostico],
                    "catalogo": huella_carga,
                }
                resultado = {"informe": informe, "huella": huella(informe["alcance"])}
            else:
                resultado = {"informe": informe, "huella": huella(informe)}
            if bloqueados:
                resultado["aplicable"] = False
                if aplicar:
                    raise ce.Rechazo(
                        f"Hay Tipos heredados con historial ajeno a las Órdenes ({', '.join(bloqueados)}): "
                        "no se aplicó nada (todo o nada)."
                    )
                raise _Revertir
            resultado["aplicable"] = not previa.errores
            if not aplicar or informe["sin_cambios"]:
                raise _Revertir
            if resultado["huella"] != autorizada:
                raise ce.Rechazo(
                    f"La vista previa actual tiene la huella {resultado['huella']} y la autorizada es {autorizada}: "
                    "cambió la base. No se aplicó nada."
                )
            if previa.errores:
                raise ce.Rechazo(f"La carga del catálogo tiene errores: {previa.errores[:3]}. No se aplicó nada.")

            if secuencia_tr["mayor_depurado"] > secuencia_tr["ultimo_asignado"]:
                cx.execute(
                    "select setval('rma.codigo_tr_seq', %s, true)",
                    (secuencia_tr["mayor_depurado"],),
                )
            carga = aplicar_carga(
                contexto,
                usuario_id=usuario,
                plan=plan,
                aplicar=True,
                vista_previa_aprobada=huella_carga,
                ejecucion={**(ejecucion or {}), "huella_inicializacion": resultado["huella"]},
            )
            resultado["carga"] = carga.json()

            # 4. Verificacion, antes de confirmar.
            verificacion = _verificar(cx, conservadas, antes, quedan, fuera_de_lista if lista else [])
            resultado["verificacion"] = verificacion
            if not verificacion["correcta"]:
                raise ce.Rechazo(
                    "La verificación dentro de la transacción falló: no se aplicó nada. "
                    + json.dumps(verificacion["problemas"], ensure_ascii=False)
                )
            resumen = {
                "herramienta": HERRAMIENTA,
                "entorno": entorno.nombre,
                "huella": resultado["huella"],
                "autorizacion": (ejecucion or {}).get("autorizacion"),
                "respaldo": (ejecucion or {}).get("respaldo"),
                "ordenes": len(ordenes),
                "eliminadas": borradas,
                "tipos_depurados": heredados,
                "carga": resultado["carga"].get("carga_id"),
            }
            cx.execute(
                "insert into rma.accion_usuario (usuario_id, rol_codigo, operacion, resultado, respuesta, huella)"
                " select u.id, 'ADMINISTRADOR', %s, 'CONFIRMADA', %s::jsonb, %s from rma.usuario u where u.codigo = %s",
                (OPERACION, json.dumps(resumen, ensure_ascii=False, default=str), resultado["huella"], usuario),
            )
            resultado["aplicada"] = True
    except _Revertir:
        resultado["aplicada"] = False
    return resultado


def _verificar(cx, conservadas: list[str], antes: dict, quedan: dict, esperadas: list[str] | None = None) -> dict:
    problemas: list[str] = []
    quedan_ordenes = [c for (c,) in cx.execute("select codigo from rma.orden order by codigo").fetchall()]
    if quedan_ordenes != sorted(esperadas or []):
        problemas.append(f"quedan las Órdenes {quedan_ordenes}; se esperaban {sorted(esperadas or [])}")
    # Exactamente lo no marcado: ni una fila de mas ni de menos. Con cero
    # Ordenes y las claves foraneas, no queda nada que las referencie.
    ahora_revisadas = _conteos(cx, quedan)
    if distintas := {t: (quedan[t], ahora_revisadas[t]) for t in quedan if ahora_revisadas[t] != quedan[t]}:
        problemas.append(f"tablas dependientes con otras filas que las esperadas: {distintas}")
    sin_categoria = cx.execute("select count(*) from rma.v_tipo_reparacion_sin_categoria").fetchone()[0]
    if sin_categoria:
        problemas.append(f"quedan {sin_categoria} Tipos sin Categoría")
    integridad = cx.execute("select count(*) from rma.verificar_integridad()").fetchone()[0]
    if integridad:
        problemas.append(f"verificar_integridad() informa {integridad} problemas")
    ahora = _conteos(cx, conservadas)
    if distintas := {t: (antes["conservadas"][t], ahora[t]) for t in conservadas if ahora[t] != antes["conservadas"][t]}:
        problemas.append(f"cambiaron tablas que se conservan: {distintas}")
    modelos = {tuple(m) for m in _modelos(cx)}
    if perdidos := [m for m in antes["modelos"] if tuple(m) not in modelos]:
        problemas.append(f"modelos que cambiaron o faltan: {perdidos[:5]}")
    ((carga,),) = cx.execute(
        (ce.SQL / "03_verificacion_carga.sql").read_text(encoding="utf-8")
    ).fetchall()
    carga = json.loads(carga)
    if carga.get("correcta") is not True:
        problemas.append("03_verificacion_carga.sql no es correcta")
    return {
        "correcta": not problemas,
        "problemas": problemas,
        "catalogo": {k: v for k, v in carga.items() if k not in ("carga", "tipos_vinculados")},
    }


def inicializar(
    entorno: ce.Entorno,
    url: str,
    *,
    usuario: str,
    clientes_de_prueba: list[str] | None = None,
    ordenes_descartables: int | None = None,
    ordenes_a_eliminar: list[str] | None = None,
    aplicar: bool = False,
    huella: str | None = None,
    autorizacion: str | None = None,
    respaldo: str | None = None,
    archivos: catalogo.Archivos | None = None,
) -> dict:
    """Vista previa (sin ``aplicar``) o inicializacion verificada. Devuelve
    el informe; ``Rechazo`` si algo no se cumple (sin escribir nada)."""
    from app.application import construir_contexto
    from app.application.catalogo_reparaciones import PlanCarga

    # 1. Todo lo que se comprueba sin conectarse.
    if not getattr(entorno, "inicializacion", False):
        raise ce.Rechazo(
            f"«{entorno.nombre}» no admite la inicialización (falta «inicializacion»: true en entornos.json). No se conectó a nada."
        )
    if entorno.base in BASES_PROHIBIDAS:
        raise ce.Rechazo(f"La base «{entorno.base}» conserva sus Órdenes: no se inicializa.")
    if entorno.solo_lectura:
        raise ce.Rechazo(f"«{entorno.nombre}» es de solo lectura.")
    ce.verificar_url(entorno, url)
    archivos = archivos or catalogo.leer()
    informe_archivos = catalogo.validar(archivos)
    if not informe_archivos.valido:
        raise ce.Rechazo(f"Los archivos del catálogo tienen errores: {informe_archivos.errores[:3]}")
    if aplicar:
        if not huella or not ce._HUELLA.match(huella):
            raise ce.Rechazo("--aplicar exige --huella con la huella de la vista previa autorizada (64 hexadecimales).")
        if ordenes_descartables is None:
            raise ce.Rechazo("--aplicar exige --ordenes-descartables con la cantidad de Órdenes que se confirmó descartable.")
        if not (autorizacion or "").strip():
            raise ce.Rechazo("--aplicar exige --autorizacion con la referencia de la autorización explícita.")
        if entorno.exige_respaldo and not (respaldo or "").strip():
            raise ce.Rechazo(f"«{entorno.nombre}» exige --respaldo con el respaldo completo verificado.")
    # Sin vinculos: no se reutiliza ningun Tipo anterior (DEC-AJ-44).
    plan = PlanCarga.model_validate(catalogo.construir_plan(archivos, []))

    # 2. Destino y usuario, en solo lectura.
    with ce.conexion_lectura(entorno, url) as conexion:
        identidad = ce.identificar(conexion, entorno)
        ce.comprobar_usuario(conexion, usuario, entorno)
        ce.comprobar_administracion(conexion, usuario)
        migraciones = conexion.execute(
            "select to_regprocedure('rma.depurar_tipo_heredado(text, text, text)') is not null,"
            " to_regclass('rma.v_tipo_reparacion_sin_categoria') is not null,"
            " exists (select 1 from information_schema.columns where table_schema = 'rma'"
            "   and table_name = 'tipo_reparacion' and column_name = 'compatibilidad_general')"
        ).fetchone()
        conexion.rollback()
    if not all(migraciones):
        raise ce.Rechazo(
            "Faltan migraciones de UAT 1 (20261130000100, 20261201000100 y 20261201000200): migrar el esquema primero."
        )
    if aplicar:
        with ce.conexion_lectura(entorno, url) as conexion:
            lista = sorted({c.strip().upper() for c in ordenes_a_eliminar or [] if c.strip()})
            if lista:
                (cantidad,) = conexion.execute(
                    "select count(*) from rma.orden where upper(codigo) = any(%s)", (lista,)
                ).fetchone()
                if cantidad != len(lista):
                    raise ce.Rechazo(
                        f"De las {len(lista)} Órdenes de la lista existen {cantidad}. No se aplicó nada."
                    )
            else:
                (cantidad,) = conexion.execute("select count(*) from rma.orden").fetchone()
            conexion.rollback()
        if cantidad != ordenes_descartables:
            raise ce.Rechazo(
                f"El entorno tiene {cantidad} Órdenes y se confirmaron {ordenes_descartables} descartables. No se aplicó nada."
            )

    ejecucion = None
    if aplicar:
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
            plan=plan,
            clientes_de_prueba=list(clientes_de_prueba or []),
            ordenes_a_eliminar=list(ordenes_a_eliminar or []),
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
            # Repetida: no queda nada que hacer (idempotente).
            repetida = _ejecutar(
                contexto,
                entorno,
                usuario=usuario,
                plan=plan,
                clientes_de_prueba=[],
                ordenes_a_eliminar=list(ordenes_a_eliminar or []),
                aplicar=False,
                autorizada=None,
                ejecucion=None,
            )
            salida["repeticion_sin_cambios"] = repetida["informe"]["sin_cambios"]
    finally:
        if contexto.cerrar:
            contexto.cerrar()
    return salida


# --- Inventario de solo lectura (antes de migrar) ------------------------------
#
# Lo que la inicializacion eliminaria y conservaria, calculado con la misma
# marca (cierre de claves foraneas desde la Orden, hasta el punto fijo) pero
# en memoria: una transaccion READ ONLY no admite la tabla temporal. Sirve
# con el esquema que tenga el entorno (el UAT de hoy, 42 migraciones): lo que
# todavia no existe se informa como ausente. No escribe nada.


def marcar_en_lectura(cx, claves: list[tuple], tablas: set[str]) -> dict[str, set[str]]:
    """Como ``marcar``, sin escribir: los ``ctid`` marcados de cada tabla."""
    marcadas: dict[str, set[str]] = {
        "orden": {c for (c,) in cx.execute("select ctid::text from rma.orden").fetchall()}
    }
    while True:
        agregadas = 0
        for hija, padre, pares in claves:
            if hija not in tablas or not marcadas.get(padre):
                continue
            filas = cx.execute(
                f"select h.ctid::text from rma.{hija} h join rma.{padre} p on {_union(pares)}"
                " where p.ctid = any (%s::tid[])",
                (sorted(marcadas[padre]),),
            ).fetchall()
            nuevas = {c for (c,) in filas} - marcadas.get(hija, set())
            if nuevas:
                marcadas.setdefault(hija, set()).update(nuevas)
                agregadas += len(nuevas)
        if not agregadas:
            return marcadas


def _existe(cx, tabla: str) -> bool:
    return cx.execute("select to_regclass(%s) is not null", (f"rma.{tabla}",)).fetchone()[0]


def _columna(cx, tabla: str, columna: str) -> bool:
    return cx.execute(
        "select exists (select 1 from information_schema.columns"
        " where table_schema = 'rma' and table_name = %s and column_name = %s)",
        (tabla, columna),
    ).fetchone()[0]


def _historial_de_tipos(cx, claves: list[tuple], marcadas: dict[str, set[str]]) -> list[dict]:
    """Cada Tipo con su configuracion y lo que lo referencia fuera de las
    Ordenes (el historial que, despues de limpiar, bloquearia depurarlo; la
    misma regla que ``rma.diagnosticar_tipo_heredado``)."""
    configuracion = {
        "mesa_tipo_reparacion", "compatibilidad_reparacion", "precio_tipo_modelo",
        "tipo_reparacion_requisito", "tipo_reparacion_insumo",
    }
    clasificado = (
        "t.clase_reparacion_id is not null" if _columna(cx, "tipo_reparacion", "clase_reparacion_id")
        else "false"
    )
    tipos = {
        str(i): {"codigo": c, "nombre": n, "activo": a, "categoria": k, "configuracion": {}, "historial": {}}
        for i, c, n, a, k in cx.execute(
            f"select t.id, t.codigo, t.nombre, t.activo, {clasificado} from rma.tipo_reparacion t order by t.codigo"
        ).fetchall()
    }
    for hija, padre, pares in claves:
        if padre != "tipo_reparacion" and padre not in configuracion:
            continue
        columna = "p.id" if padre == "tipo_reparacion" else "p.tipo_reparacion_id"
        filas = cx.execute(
            f"select {columna}::text, h.ctid::text from rma.{hija} h join rma.{padre} p on {_union(pares)}"
        ).fetchall()
        fuera = {}
        for tipo_id, ctid in filas:
            if ctid in marcadas.get(hija, set()):
                continue
            fuera[tipo_id] = fuera.get(tipo_id, 0) + 1
        for tipo_id, cantidad in fuera.items():
            tipo = tipos.get(tipo_id)
            if tipo is None:
                continue
            if padre == "tipo_reparacion" and hija in configuracion:
                tipo["configuracion"][hija] = tipo["configuracion"].get(hija, 0) + cantidad
            else:
                clave = hija if padre == "tipo_reparacion" else f"{hija} (por {padre})"
                tipo["historial"][clave] = tipo["historial"].get(clave, 0) + cantidad
    salida = []
    for tipo in tipos.values():
        if tipo["codigo"].upper() == "TR-OTROS":
            destino = "SE_CONSERVA (reservado)"
        elif tipo["categoria"]:
            destino = "SE_CONSERVA (combinación del catálogo)"
        elif tipo["historial"]:
            destino = "BLOQUEA (historial fuera de las Órdenes)"
        else:
            destino = "SE_ELIMINA"
        salida.append({**tipo, "destino": destino})
    return salida


def inventario_uat1(entorno, url: str) -> dict:
    """Solo lectura: lo que habria en juego en la inicializacion de UAT 1.

    Usa el entorno de lectura (``uat-lectura``: ``rma_respaldo``, sin
    escritura). Todo en una transaccion READ ONLY y REPEATABLE READ (una sola
    foto) que se revierte. Sin datos personales: codigos y conteos."""
    ce.verificar_url(entorno, url)
    with ce.conexion_lectura(entorno, url) as cx:
        identidad = ce.identificar(cx, entorno)
        cx.execute("set transaction isolation level repeatable read")
        migraciones = None
        if cx.execute("select to_regclass('supabase_migrations.schema_migrations') is not null").fetchone()[0]:
            cantidad, ultima = cx.execute(
                "select count(*), max(version) from supabase_migrations.schema_migrations"
            ).fetchone()
            migraciones = {"cantidad": cantidad, "ultima": ultima}
        tablas = _tablas(cx)
        conteos = _conteos(cx, tablas)
        claves = claves_foraneas(cx)
        dependientes = cierre(claves, "orden")
        marcadas = marcar_en_lectura(cx, claves, dependientes)
        equipos = {
            c for (c,) in cx.execute(
                "select e.ctid::text from rma.equipo e"
                " where exists (select 1 from rma.orden o where o.equipo_id = e.id)"
            ).fetchall()
        }
        if equipos:
            marcadas["equipo"] = equipos
        eliminar = {t: len(s) for t, s in sorted(marcadas.items()) if s}
        tocadas = set(eliminar)
        tipos = _historial_de_tipos(cx, claves, marcadas)
        bloqueos = []
        if fuera := sorted(dependientes - TABLAS_DEPENDIENTES):
            bloqueos.append(f"Tablas que dependen de las Órdenes sin revisar: {', '.join(fuera)}.")
        if fuera := sorted(tocadas - TABLAS_DEPENDIENTES - {"equipo"}):
            bloqueos.append(f"Se marcarían filas de tablas no revisadas: {', '.join(fuera)}.")
        for tipo in tipos:
            if tipo["destino"].startswith("BLOQUEA"):
                bloqueos.append(f"{tipo['codigo']} tiene historial fuera de las Órdenes: {tipo['historial']}.")
        ordenes = [c for (c,) in cx.execute("select codigo from rma.orden order by codigo").fetchall()]
        usuarios = [
            {"codigo": c, "activo": a, "con_acceso": v, "roles": list(r)}
            for c, a, v, r in cx.execute(
                """
                select u.codigo, u.activo, u.auth_user_id is not null,
                       coalesce(array_agg(r.codigo order by r.codigo) filter (where r.codigo is not null), '{}')
                  from rma.usuario u
                  left join rma.usuario_rol ur on ur.usuario_id = u.id
                  left join rma.rol r on r.id = ur.rol_id
                 group by u.codigo, u.activo, u.auth_user_id order by u.codigo
                """
            ).fetchall()
        ]
        stock = cx.execute(
            "select count(*), coalesce(sum(stock_fisico), 0)::text, coalesce(sum(stock_reservado), 0)::text"
            " from rma.insumo"
        ).fetchone()
        sin_conciliar = None
        if cx.execute("select to_regclass('rma.v_conciliacion_inventario') is not null").fetchone()[0]:
            sin_conciliar = cx.execute(
                "select count(*) from rma.v_conciliacion_inventario where not concilia"
            ).fetchone()[0]
        reservas_de_ordenes = 0
        if marcadas.get("movimiento_inventario"):
            reservas_de_ordenes = len(marcadas["movimiento_inventario"])
        # ``rma_respaldo`` (el rol de lectura del UAT) no ejecuta funciones
        # de ``rma``: sin permiso, la integridad queda sin verificar (None).
        integridad = None
        if cx.execute(
            "select has_function_privilege('rma.verificar_integridad()', 'execute')"
        ).fetchone()[0]:
            integridad = cx.execute("select count(*) from rma.verificar_integridad()").fetchone()[0]
        candidatos = _candidatos_b_d(cx)
        archivos = {
            "fotos": conteos.get("foto", 0),
            "documentos_con_archivo": cx.execute(
                "select count(*) from rma.documento_emitido where archivo_clave is not null"
            ).fetchone()[0] if "documento_emitido" in conteos else 0,
        }
        cx.rollback()
    return {
        "entorno": entorno.nombre,
        "destino": ce.describir(url),
        "identidad": identidad,
        "migraciones": migraciones,
        "tablas": len(tablas),
        "ordenes": ordenes,
        "eliminar": eliminar,
        "conservar": {t: conteos[t] - eliminar.get(t, 0) for t in sorted(conteos)},
        "dependientes_ausentes": sorted(TABLAS_DEPENDIENTES - dependientes),
        "tipos": tipos,
        "categorias": conteos.get("clase_reparacion"),
        "variantes": conteos.get("variante_reparacion"),
        "modelos": conteos.get("modelo_equipo"),
        "clientes": conteos.get("cliente"),
        "usuarios": usuarios,
        "insumos": {
            "cantidad": stock[0],
            "stock_fisico": stock[1],
            "stock_reservado": stock[2],
            "sin_conciliar": sin_conciliar,
            "movimientos_de_ordenes": reservas_de_ordenes,
        },
        "ventas": {
            "productos": conteos.get("catalogo_producto"),
            "sincronizaciones": conteos.get("sincronizacion_origen"),
        },
        "productos_rt": conteos.get("producto_rt"),
        "equivalencias_modelo": conteos.get("equivalencia_modelo"),
        "archivos": archivos,
        "integridad": integridad,
        "candidatos_escenarios": candidatos,
        "bloqueos": bloqueos,
    }


def _candidatos_b_d(cx) -> dict | None:
    """Productos RT en reparacion para los escenarios B y D de UAT 1, sin
    IMEI ni datos de clientes: codigo, modelo y la equivalencia vigente de
    su tipo de producto. Solo despues de migrar y sincronizar (sin
    ``equivalencia_modelo``, ``None``).

    - B: equivalencia APROBADA con un modelo que tiene compatibilidades.
    - D: sin equivalencia aprobada (PENDIENTE, AMBIGUA o ninguna)."""
    if not (_existe(cx, "equivalencia_modelo") and _existe(cx, "compatibilidad_reparacion")):
        return None
    filas = cx.execute(
        """
        select p.producto_id, p.modelo, e.estado, m.codigo,
               exists (select 1 from rma.compatibilidad_reparacion c
                        where c.modelo_equipo_id = m.id and c.activo) as compatible
          from rma.producto_rt p
          left join rma.equivalencia_modelo e
            on e.vigente and e.fuente = 'VENTAS_TIPO_PRODUCTO' and e.clave_origen = p.tipo_producto_id
          left join rma.modelo_equipo m on m.id = e.modelo_equipo_id
         where p.en_reparacion and p.presente_en_origen and not p.eliminado_en_origen
         order by p.producto_id
        """
    ).fetchall()
    b = [
        {"producto": i, "modelo": mo, "modelo_tecnico": c}
        for i, mo, e, c, compatible in filas
        if e == "APROBADA" and compatible
    ]
    d = [
        {"producto": i, "modelo": mo, "equivalencia": e or "SIN_EQUIVALENCIA"}
        for i, mo, e, c, compatible in filas
        if e != "APROBADA"
    ]
    return {"b": b[:10], "d": d[:10], "total_b": len(b), "total_d": len(d)}


def guardar(ruta: str | None, datos: dict) -> None:
    if ruta:
        Path(ruta).write_text(
            json.dumps(datos, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
