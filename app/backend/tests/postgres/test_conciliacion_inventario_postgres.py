"""Vista previa de la conciliacion de inventario sobre PostgreSQL
(DEC-AJ-59 a 67, etapa 2). Datos ficticios y PDF sinteticos.

- el universo es todo ``rma.insumo`` y un ausente cuenta cero;
- los movimientos registrados despues del corte se respetan (M), salvo los
  vinculados a una conciliacion aplicada, cuya fecha efectiva es su corte;
- los ingresos de la carga inicial sin registrar como CONC-0000 bloquean (y
  procesar el PDF ya aplicado no duplica el stock inicial);
- la vista previa no escribe nada y exige INVENTARIO_CONCILIAR.

Las filas de ``conciliacion_inventario`` que necesitan estas pruebas se
insertan con SQL (contrato de la etapa 3, que todavia no escribe).
"""

import time
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

pytest.importorskip("psycopg_pool")
pytest.importorskip("pdfplumber")

from app.domain.models.recuento import huella_de  # noqa: E402
from app.storage.postgres.conciliaciones import (  # noqa: E402
    PostgresConciliacionesRepository,
)
from tests.fixtures import api_salidas as f  # noqa: E402
from tests.fixtures.recuento_pdf import fila, pdf_recuento  # noqa: E402
from tests.postgres.test_ordenes_postgres import _ejecutar, _sql  # noqa: E402
from tests.postgres.test_requisitos_pieza_postgres import (  # noqa: E402
    _elegir,
    _iniciar,
    _orden,
    admin,
    api,
    armar,
    base,
    catalogo,
    corpus,
    plantilla,
)

__all__ = ["admin", "api", "armar", "base", "catalogo", "corpus", "plantilla"]

RUTA = "/api/inventory/reconciliations/preview"


@pytest.fixture
def cliente(admin):
    app, cliente = admin
    contexto = app.state.contexto
    app.state.contexto = replace(
        contexto,
        conciliaciones=PostgresConciliacionesRepository(
            contexto.unidad_de_trabajo
        ),
    )
    return cliente


MOTIVO_MANUAL = "Recuento de prueba con fecha manual"


def _vista(cliente, contenido, usuario=f.ADMINISTRADOR, **params):
    # DEC-AJ-68: una fecha manual (los PDF de prueba no tienen la de
    # generacion, porque el corte tiene que ser posterior a la base) exige
    # motivo. Sin motivo explicito, el de la prueba.
    if "corte" in params and "motivo_corte" not in params:
        params["motivo_corte"] = MOTIVO_MANUAL
    return cliente.post(
        RUTA,
        params={"usuario_id": usuario, "nombre": "recuento.pdf", **params},
        content=contenido,
        headers={"content-type": "application/pdf"},
    )


def _ok(respuesta) -> dict:
    assert respuesta.status_code == 200, respuesta.text
    return respuesta.json()


def _inventario(base) -> dict[str, tuple]:
    return {
        clave: (codigo, fisico, reservado, control, activo)
        for clave, codigo, fisico, reservado, control, activo in _sql(
            base,
            "select clave, codigo, stock_fisico, stock_reservado, control, "
            "activo from rma.insumo order by clave",
        )
    }


def _filas(inventario, *, cambios=None, sin=()):
    """Una fila por producto con su fisico actual (o el cambiado)."""
    cambios = cambios or {}
    return [
        fila(codigo, cambios.get(clave, int(fisico)))
        for clave, (codigo, fisico, *_resto) in inventario.items()
        if clave not in sin
    ]


def _corte(base) -> datetime:
    """Un corte posterior a todo lo registrado hasta ahora; vuelve cuando
    ya paso, asi lo que se registre despues es posterior al corte."""
    ((ahora,),) = _sql(base, "select now()")
    corte = ahora + timedelta(milliseconds=200)
    time.sleep(0.5)
    return corte


def _linea(vista, clave) -> dict:
    (encontrada,) = [x for x in vista["lineas"] if x["producto_id"] == clave]
    return encontrada


def _codigos(vista) -> list[str]:
    return sorted(e["codigo"] for e in vista["excepciones"])


def _libre(inventario) -> list[str]:
    """Productos sin reservas y sin control por lote, para mover stock."""
    return [
        clave
        for clave, (_c, _f, reservado, control, activo) in inventario.items()
        if not reservado and control == "SIN_LOTE" and activo
    ]


def _productos(base, *claves) -> None:
    """Productos ficticios sin stock ni movimientos."""
    for clave in claves:
        _ejecutar(
            base,
            "insert into rma.insumo (clave, codigo, nombre) "
            "values (%s, %s, %s)",
            (clave, f"TST-{clave}", f"Producto ficticio {clave}"),
        )


def _ingreso(cliente, clave, cantidad, referencia=None):
    respuesta = cliente.post(
        f"/api/inventory/{clave}/receipts",
        json={
            "usuario_id": f.ADMINISTRADOR,
            "cantidad": str(cantidad),
            "motivo": "Compra ficticia",
            "referencia": referencia,
        },
    )
    assert respuesta.status_code == 200, respuesta.text


def _ingreso_inicial(cliente, clave, cantidad, referencia):
    """Un ingreso de la carga inicial, como lo registra ``registrar_saldos``:
    la referencia INV-INICIAL esta reservada a esa herramienta (DEC-AJ-68)."""
    from decimal import Decimal

    from app.application.inventario import registrar_ingreso_stock

    registrar_ingreso_stock(
        cliente.app.state.contexto,
        insumo_id=clave,
        usuario_id=f.ADMINISTRADOR,
        cantidad=Decimal(cantidad),
        motivo="Saldo inicial ficticio",
        referencia=referencia,
        carga_inicial=True,
    )


def _huella_de_la_base(base) -> tuple:
    """Todo lo que la vista previa no puede cambiar."""
    return tuple(
        _sql(base, sql)[0]
        for sql in (
            "select count(*) from rma.movimiento_inventario",
            "select count(*) from rma.accion_usuario",
            "select count(*) from rma.cambio_configuracion",
            "select count(*) from rma.conciliacion_inventario",
            "select count(*) from rma.conciliacion_inventario_linea",
            "select count(*) from rma.inventario_exclusion",
            "select md5(string_agg(clave || ':' || stock_fisico || ':' || "
            "stock_reservado || ':' || activo, ',' order by clave)) "
            "from rma.insumo",
        )
    )


def _conc_0000(base, *, corte, contenido, movimientos=()):
    """CONC-0000 como la registrara la etapa 3: la conciliacion, una linea
    por movimiento vinculado y el vinculo. Sin tocar los movimientos."""
    _ejecutar(
        base,
        """
        with accion as (
          insert into rma.accion_usuario
            (usuario_id, rol_codigo, operacion, resultado)
          select u.id, 'ADMINISTRADOR', 'CONCILIACION_INVENTARIO',
                 'CONFIRMADA'
            from rma.usuario u where u.codigo = %(usuario)s
          returning id, usuario_id
        )
        insert into rma.conciliacion_inventario
          (codigo, fuente, archivo_nombre, archivo_sha256, objeto_clave,
           archivo_bytes, archivo_paginas, generado_en, corte,
           filas_archivo, unidades_archivo, indicadores, huella_plan,
           recuento_completo_confirmado, usuario_id, accion_id)
        select 'CONC-0000', 'CARGA_INICIAL', 'inventario.pdf', %(huella)s,
               'conciliaciones/' || %(huella)s || '.pdf', %(bytes)s, 1,
               %(corte)s, %(corte)s, 0, 0, '{}'::jsonb, %(plan)s,
               true, a.usuario_id, a.id
          from accion a
        """,
        {
            "usuario": f.ADMINISTRADOR,
            "huella": huella_de(contenido),
            "bytes": len(contenido),
            "corte": corte,
            "plan": "0" * 64,
        },
    )
    for numero, codigo in enumerate(movimientos, 1):
        _ejecutar(
            base,
            """
            with linea as (
              insert into rma.conciliacion_inventario_linea
                (conciliacion_id, numero, presente_en_archivo, fila_archivo,
                 insumo_id, contada, teorico_al_corte, diferencia,
                 movimientos_posteriores, fisico_antes, reservado,
                 disponible_antes, fisico_despues, estado)
              select c.id, %s, true, %s, m.insumo_id, m.cantidad,
                     m.cantidad, 0, i.stock_fisico - m.cantidad,
                     i.stock_fisico, i.stock_reservado,
                     i.stock_fisico - i.stock_reservado, i.stock_fisico,
                     'SIN_DIFERENCIA'
                from rma.conciliacion_inventario c,
                     rma.movimiento_inventario m
                join rma.insumo i on i.id = m.insumo_id
               where c.codigo = 'CONC-0000' and m.codigo = %s
              returning id, insumo_id
            )
            insert into rma.conciliacion_inventario_movimiento
              (linea_id, movimiento_id)
            select l.id, m.id from linea l
              join rma.movimiento_inventario m on m.codigo = %s
            """,
            (numero, numero, codigo, codigo),
        )


# --- Plan ------------------------------------------------------------------


def test_fecha_manual_sin_motivo_bloquea(cliente, base):
    """DEC-AJ-68: sin fecha en el PDF, la fecha manual exige motivo."""
    inventario = _inventario(base)
    corte = _corte(base)
    vista = _ok(
        _vista(
            cliente,
            pdf_recuento(_filas(inventario), generado=None),
            corte=corte.isoformat(),
            motivo_corte="",
        )
    )
    assert not vista["aplicable"]
    assert _codigos(vista) == ["CORTE_SIN_JUSTIFICACION"]


def test_sin_diferencias_y_sin_escrituras(cliente, base):
    inventario = _inventario(base)
    corte = _corte(base)
    antes = _huella_de_la_base(base)
    vista = _ok(
        _vista(
            cliente,
            pdf_recuento(_filas(inventario), generado=None),
            corte=corte.isoformat(),
        )
    )
    assert _huella_de_la_base(base) == antes
    assert vista["aplicable"], vista["excepciones"]
    assert len(vista["lineas"]) == len(inventario)
    assert {x["estado"] for x in vista["lineas"]} == {"SIN_DIFERENCIA"}
    assert vista["ausencias"]["productos_ausentes"] == 0
    assert vista["archivo"]["filas"] == len(inventario)
    assert vista["requiere_confirmar_recuento_completo"] is True
    assert len(vista["huella"]) == 64
    # La misma vista previa da la misma huella (nada cambio).
    otra = _ok(
        _vista(
            cliente,
            pdf_recuento(_filas(inventario), generado=None),
            corte=corte.isoformat(),
        )
    )
    assert otra["huella"] == vista["huella"]


def test_movimientos_posteriores_y_ausentes(cliente, base):
    inventario = _inventario(base)
    a, b = _libre(inventario)[:2]
    _ingreso(cliente, b, 3)  # B tiene stock al corte
    inventario = _inventario(base)
    corte = _corte(base)
    _ingreso(cliente, a, 5)  # despues del corte
    contenido = pdf_recuento(_filas(inventario, sin={b}), generado=None)
    vista = _ok(_vista(cliente, contenido, corte=corte.isoformat()))

    fisico_a = inventario[a][1]
    linea_a = _linea(vista, a)
    assert linea_a["movimientos_posteriores"] == "5"
    assert linea_a["estado"] == "SIN_DIFERENCIA"
    assert float(linea_a["fisico_despues"]) == float(fisico_a) + 5

    linea_b = _linea(vista, b)
    assert linea_b["cero_por_ausencia"] and not linea_b["presente_en_archivo"]
    assert linea_b["estado"] == "AJUSTE_NEGATIVO"
    assert linea_b["fisico_despues"] == "0"
    assert vista["ausencias"]["productos_ausentes"] == 1
    assert vista["ausencias"]["ausentes_con_ajuste_negativo"] == 1
    assert vista["ausencias"]["ausentes_que_quedan_en_cero"] == 1
    assert vista["aplicable"]


def test_carga_inicial_no_se_duplica(cliente, base):
    inventario = _inventario(base)
    (a,) = _libre(inventario)[:1]
    corte_inicial = _corte(base)
    original = pdf_recuento(
        _filas(inventario, cambios={a: int(inventario[a][1]) + 7}),
        generado=None,
    )
    corte_nuevo = _corte(base)
    # La carga inicial se registra despues de los dos cortes, como en el UAT.
    _ingreso_inicial(cliente, a, 7, "INV-INICIAL-2026-11-30")
    nuevo = pdf_recuento(
        _filas(inventario, cambios={a: int(inventario[a][1]) + 7})
        + [fila("ZZZ-NADA", 0)],
        generado=None,
    )

    bloqueada = _ok(_vista(cliente, nuevo, corte=corte_nuevo.isoformat()))
    assert "CARGA_INICIAL_SIN_REGISTRAR" in _codigos(bloqueada)
    # Sin CONC-0000, el ingreso cuenta como posterior: duplicaria.
    assert _linea(bloqueada, a)["diferencia"] == "7"

    ((movimiento,),) = _sql(
        base,
        "select codigo from rma.movimiento_inventario "
        "where referencia = 'INV-INICIAL-2026-11-30'",
    )
    _conc_0000(
        base,
        corte=corte_inicial,
        contenido=original,
        movimientos=[movimiento],
    )
    repetida = _ok(_vista(cliente, original, corte=corte_inicial.isoformat()))
    assert _codigos(repetida) == ["ARCHIVO_YA_APLICADO"]
    assert repetida["conciliacion_aplicada"] == "CONC-0000"
    assert repetida["lineas"] == []

    vista = _ok(_vista(cliente, nuevo, corte=corte_nuevo.isoformat()))
    linea_a = _linea(vista, a)
    assert linea_a["movimientos_posteriores"] == "0"
    assert linea_a["diferencia"] == "0"
    assert "CARGA_INICIAL_SIN_REGISTRAR" not in _codigos(vista)

    anterior = _ok(
        _vista(
            cliente,
            pdf_recuento(_filas(inventario), generado=None),
            corte=(corte_inicial - timedelta(seconds=1)).isoformat(),
        )
    )
    assert "CORTE_NO_POSTERIOR" in _codigos(anterior)


def test_exclusiones_y_skus_desconocidos(cliente, base):
    inventario = _inventario(base)
    _ejecutar(
        base,
        "insert into rma.inventario_exclusion (sku, motivo, creado_por) "
        "select 'SRV-01', 'Servicio de reparación', id from rma.usuario "
        "where codigo = %s",
        (f.ADMINISTRADOR,),
    )
    corte = _corte(base)
    excluida = _ok(
        _vista(
            cliente,
            pdf_recuento(
                _filas(inventario) + [fila("srv-01", 2)], generado=None
            ),
            corte=corte.isoformat(),
        )
    )
    assert excluida["aplicable"]
    (linea,) = [x for x in excluida["lineas"] if x["estado"] == "EXCLUIDA"]
    assert (linea["sku_archivo"], linea["contada"]) == ("srv-01", "2")
    pendiente = _ok(
        _vista(
            cliente,
            pdf_recuento(
                _filas(inventario) + [fila("PEND-01", 4)], generado=None
            ),
            corte=corte.isoformat(),
        )
    )
    # DEC-AJ-74: queda pendiente y no impide aplicar el resto.
    assert _codigos(pendiente) == ["SKU_DESCONOCIDO"]
    assert pendiente["aplicable"]


def test_inactivos_lotes_y_creados_despues_del_corte(cliente, base):
    _productos(base, "INS-901", "INS-902", "INS-903")
    inactivo, lote, nuevo = "INS-901", "INS-902", "INS-903"
    _ingreso(cliente, inactivo, 2)
    _ingreso(cliente, lote, 2)
    _ejecutar(
        base,
        "update rma.insumo set activo = false where clave = %s",
        (inactivo,),
    )
    _ejecutar(
        base,
        "update rma.insumo set control = 'LOTE' where clave = %s",
        (lote,),
    )
    inventario = _inventario(base)
    corte = _corte(base)
    _ejecutar(
        base,
        "update rma.insumo set creado_en = now() where clave = %s",
        (nuevo,),
    )
    _ingreso(cliente, nuevo, 4)

    iguales = _ok(
        _vista(
            cliente,
            pdf_recuento(_filas(inventario), generado=None),
            corte=corte.isoformat(),
        )
    )
    assert "PRODUCTO_INACTIVO_CON_DIFERENCIA" not in _codigos(iguales)
    assert "REQUIERE_DETALLE_DE_LOTE" not in _codigos(iguales)

    distintos = _ok(
        _vista(
            cliente,
            pdf_recuento(
                _filas(
                    inventario,
                    cambios={lote: 1, nuevo: 4},
                    sin={inactivo},
                ),
                generado=None,
            ),
            corte=corte.isoformat(),
        )
    )
    assert _codigos(distintos) == [
        "ALTA_POSTERIOR_CON_STOCK",
        "PRODUCTO_INACTIVO_CON_DIFERENCIA",
        "REQUIERE_DETALLE_DE_LOTE",
    ]
    linea = _linea(distintos, nuevo)
    assert linea["creado_despues_del_corte"]
    # DEC-AJ-74: el ingreso posterior puede ser el mismo stock contado; sumar
    # ambos lo duplicaria (4 + 4). Queda en excepcion, sin ajuste.
    assert linea["estado"] == "EXCEPCION"
    assert linea["teorico_al_corte"] == "0"
    assert linea["fisico_despues"] is None


def test_reservas_existentes_limitan_el_ajuste(catalogo, cliente, base):
    """Una pieza reservada por un trabajo en ejecucion: el recuento la
    incluye (DEC-AJ-60). Si el fisico final queda por debajo de lo
    reservado, bloquea; las reservas no cambian."""
    _, _, acme, _, _ = catalogo
    orden_id = _orden(cliente)
    f.ok(_elegir(cliente, orden_id, acme))
    _iniciar(cliente, orden_id)
    inventario = _inventario(base)
    assert inventario[acme][1:3] == (2, 1)  # fisico 2, reservado 1
    corte = _corte(base)

    def vista(contada):
        return _ok(
            _vista(
                cliente,
                pdf_recuento(
                    _filas(inventario, cambios={acme: contada}), generado=None
                ),
                corte=corte.isoformat(),
            )
        )

    bajo = vista(0)
    assert _codigos(bajo) == ["FISICO_FINAL_BAJO_RESERVADO"]
    (error,) = bajo["excepciones"]
    assert error["producto"] == acme
    cubre = vista(1)
    assert cubre["aplicable"], cubre["excepciones"]
    linea = _linea(cubre, acme)
    assert (linea["diferencia"], linea["fisico_despues"]) == ("-1", "1")
    assert linea["reservado"] == "1"
    assert _inventario(base)[acme] == inventario[acme]


def test_fecha_del_pdf_y_correccion_justificada(cliente, base):
    inventario = _inventario(base)
    corte = _corte(base)
    zona = cliente.app.state.contexto.zona_horaria
    local = (corte.astimezone(zona) + timedelta(seconds=1)).replace(
        microsecond=0
    )
    time.sleep(1.2)
    contenido = pdf_recuento(
        _filas(inventario), generado=local.strftime("%d/%m/%Y %H:%M:%S")
    )
    vista = _ok(_vista(cliente, contenido))
    assert vista["aplicable"], vista["excepciones"]
    assert datetime.fromisoformat(vista["corte"]) == local
    assert (
        vista["archivo"]["generado_en"]
        == local.replace(tzinfo=None).isoformat()
    )

    corregido = (local - timedelta(seconds=1)).isoformat()
    sin_motivo = _ok(
        _vista(cliente, contenido, corte=corregido, motivo_corte="")
    )
    assert _codigos(sin_motivo) == ["CORTE_SIN_JUSTIFICACION"]
    con_motivo = _ok(
        _vista(
            cliente,
            contenido,
            corte=corregido,
            motivo_corte="El conteo terminó antes.",
        )
    )
    assert con_motivo["aplicable"], con_motivo["excepciones"]
    assert con_motivo["corte_motivo"] == "El conteo terminó antes."


# --- Archivo y permisos -----------------------------------------------------


def test_pdf_invalido_se_rechaza_con_su_codigo(cliente, base):
    inventario = _inventario(base)
    filas = _filas(inventario) * 3
    incompleto = pdf_recuento(filas, filas_por_pagina=5, omitir_paginas=[2])
    respuesta = _vista(cliente, incompleto)
    assert respuesta.status_code == 409
    assert respuesta.json()["error"]["codigo"] == "PDF_INCOMPLETO"
    respuesta = _vista(cliente, b"no soy un PDF")
    assert respuesta.status_code == 409
    assert respuesta.json()["error"]["codigo"] == "PDF_ILEGIBLE"


def test_sin_fecha_y_sin_corte(cliente, base):
    respuesta = _vista(cliente, pdf_recuento([fila("X-1", 1)], generado=None))
    assert respuesta.status_code == 409
    assert respuesta.json()["error"]["codigo"] == "SIN_FECHA_DE_GENERACION"


@pytest.mark.parametrize("usuario", [f.TECNICO, f.RECEPCION])
def test_sin_permiso_de_conciliar(cliente, base, usuario):
    """Sin sesion real la ruta deja pasar y el caso de uso rechaza (409),
    antes de leer el archivo; con sesion real, ``exigir_rol`` responde 403
    (la matriz de permisos lo verifica)."""
    antes = _huella_de_la_base(base)
    respuesta = _vista(cliente, b"no se llega a leer", usuario)
    assert respuesta.status_code == 409
    assert "requiere el rol" in respuesta.json()["error"]["mensaje"]
    assert _huella_de_la_base(base) == antes


def test_coordinacion_puede_previsualizar(cliente, base):
    inventario = _inventario(base)
    corte = _corte(base)
    respuesta = _vista(
        cliente,
        pdf_recuento(_filas(inventario), generado=None),
        f.COORDINADOR,
        corte=corte.isoformat(),
    )
    assert respuesta.status_code == 200, respuesta.text
